-- Payment field observations stay separate from independent directory attestations.
ALTER TABLE payee_directory ADD COLUMN generation uuid NOT NULL DEFAULT gen_random_uuid();
CREATE FUNCTION bump_directory_version() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    NEW.generation:=gen_random_uuid();
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION bump_directory_version FROM PUBLIC;
CREATE TRIGGER version_directory BEFORE INSERT OR UPDATE ON payee_directory
    FOR EACH ROW EXECUTE FUNCTION bump_directory_version();
ALTER TABLE evidence_bindings ADD COLUMN verification_id uuid, ADD COLUMN directory_version uuid,
    ADD FOREIGN KEY (tenant_id,verification_id) REFERENCES recipient_verifications;

CREATE FUNCTION context_verification_live(b evidence_bindings,v recipient_verifications)
RETURNS boolean LANGUAGE sql STABLE SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT EXISTS (
        SELECT FROM transfer_intents i
        JOIN recipients r ON (r.tenant_id,r.id,r.owner_id)=(i.tenant_id,i.recipient_ref,i.principal_id)
        JOIN payee_directory d ON (d.tenant_id,d.recipient_id,d.destination_ref)=(r.tenant_id,r.id,r.destination_ref)
        JOIN canonical_entities k ON (k.tenant_id,k.id,k.owner_epoch)=(d.tenant_id,d.canonical_id,d.owner_epoch)
        JOIN authority_epochs a ON a.tenant_id=i.tenant_id AND a.resource_type='RECIPIENT'
            AND a.resource_id=r.id::text AND a.scope='PAYMENT' AND a.epoch=k.owner_epoch
        JOIN evidence_items e ON (e.tenant_id,e.id,e.owner_id)=(b.tenant_id,b.evidence_id,b.linked_by)
        WHERE (i.tenant_id,i.id,i.principal_id,i.intent_version,i.intent_hash)=
            (b.tenant_id,b.intent_id,b.linked_by,b.intent_version,b.intent_hash)
            AND (v.tenant_id,v.intent_id,v.intent_version,v.canonical_key,v.owner_epoch)=
                (i.tenant_id,i.id,i.intent_version,k.id,k.owner_epoch)
            AND i.state NOT IN ('CANCELLED','DENIED','EXPIRED','POSTED')
            AND v.method='MOCK_DIRECTORY' AND v.provenance='MOCK_DIRECTORY' AND v.scope='PAYEE_CHECK'
            AND v.verified_at>=b.linked_at AND v.verified_at<=clock_timestamp()
            AND b.binding_status='ACTIVE' AND b.scope='EVIDENCE_CHECK' AND b.valid_to IS NOT NULL
            AND least(i.expires_at,i.hold_deadline,v.expires_at,b.valid_to,d.valid_until,k.valid_to,e.retention_until)>clock_timestamp()
            AND e.state='READY' AND e.scan_state='CLEAN' AND e.object_key IS NOT NULL
            AND k.source_authority='MOCK_DIRECTORY' AND k.canonical_type='ACCOUNT' AND k.status='ACTIVE'
            AND k.valid_from<=e.stored_at AND NOT d.unavailable
            AND NOT EXISTS (SELECT FROM canonical_entities newer WHERE newer.tenant_id=k.tenant_id
                AND newer.institution=k.institution AND newer.account_key=k.account_key
                AND newer.owner_epoch>k.owner_epoch AND newer.valid_from<=clock_timestamp())
            AND (SELECT count(*) FROM consents c JOIN authority_epochs ca ON ca.tenant_id=c.tenant_id
                AND ca.resource_type='CONSENT' AND ca.resource_id=c.id::text AND ca.scope=c.purpose
                AND ca.resource_version=c.version AND ca.epoch=1
                WHERE c.tenant_id=i.tenant_id AND c.principal_id=i.principal_id AND c.version=1
                AND c.policy_version='1' AND c.withdrawn_at IS NULL AND c.granted_at<=v.verified_at
                AND ((c.id=e.consent_id AND c.purpose=b.scope) OR (c.id=v.consent_id AND c.purpose=v.scope)))=2)
$$;

CREATE FUNCTION current_binding_context(iid uuid)
RETURNS TABLE(binding_id uuid,relationship text) LANGUAGE sql STABLE SECURITY DEFINER
SET search_path=pg_catalog,public,pg_temp AS $$
    WITH scoped AS (
        SELECT b.id,b.relationship,coalesce(
            b.directory_version=d.generation AND context_verification_live(b,v)
            AND (b.relationship<>'VERIFIED_BINDING' OR v.provider_result='MATCH')
            AND NOT EXISTS(SELECT FROM recipient_verifications later WHERE later.tenant_id=b.tenant_id
                AND later.intent_id=b.intent_id AND later.verified_at>v.verified_at),false) AS live
        FROM evidence_bindings b
        JOIN transfer_intents i ON (i.tenant_id,i.id,i.principal_id)=(b.tenant_id,b.intent_id,b.linked_by)
        LEFT JOIN payee_directory d ON (d.tenant_id,d.recipient_id)=(i.tenant_id,i.recipient_ref)
        LEFT JOIN recipient_verifications v ON (v.tenant_id,v.id)=(b.tenant_id,b.verification_id)
        WHERE b.tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid
            AND b.linked_by=nullif(current_setting('app.user_id',true),'')::uuid
            AND b.intent_id=iid AND b.binding_status='ACTIVE' AND b.valid_to>clock_timestamp()
    )
    SELECT id,CASE WHEN NOT live THEN 'UNAVAILABLE'
        WHEN relationship IN ('VERIFIED_BINDING','MATCHED_CONTEXT') AND bool_or(live AND
            relationship IN ('CONFLICTING','MISMATCH')) OVER () THEN 'CONFLICTING'
        WHEN relationship='VERIFIED_BINDING' AND bool_or(NOT live OR relationship='UNAVAILABLE') OVER ()
            THEN 'UNAVAILABLE' ELSE relationship END FROM scoped
$$;
REVOKE ALL ON FUNCTION current_binding_context FROM PUBLIC;
GRANT EXECUTE ON FUNCTION current_binding_context TO sentinel_wallet;

CREATE FUNCTION assess_payment_context() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    b evidence_bindings%ROWTYPE;
    fields jsonb;
    target text;
    trace text := replace(gen_random_uuid()::text,'-','');
    n int;
    amounts int;
    uncertain boolean;
    agrees boolean;
    generation uuid;
BEGIN
    IF NEW.tenant_id IS DISTINCT FROM current_setting('app.tenant_id')::uuid THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    SELECT d.generation INTO generation FROM transfer_intents i JOIN payee_directory d
        ON (d.tenant_id,d.recipient_id)=(i.tenant_id,i.recipient_ref)
        WHERE i.tenant_id=NEW.tenant_id AND i.id=NEW.intent_id;
    FOR b IN SELECT * FROM evidence_bindings WHERE tenant_id=NEW.tenant_id AND intent_id=NEW.intent_id
        AND linked_by=current_setting('app.user_id')::uuid AND binding_status='ACTIVE'
        AND relationship IN ('CANDIDATE','MATCHED_CONTEXT','VERIFIED_BINDING','UNAVAILABLE') ORDER BY id FOR UPDATE LOOP
        SELECT payment_fields INTO STRICT fields FROM evidence_results WHERE tenant_id=b.tenant_id
            AND evidence_id=b.evidence_id AND revision=b.evidence_revision AND availability_at<=NEW.verified_at;
        IF fields='[]' THEN CONTINUE; END IF;
        SELECT count(DISTINCT (x->>'institution',x->>'account_key')) FILTER (WHERE x->>'status'='OK'),
            count(DISTINCT x->>'amount_minor') FILTER (WHERE x->>'status'='OK'),
            bool_or(x->>'status'<>'OK'),
            bool_and(x->>'institution'=k.institution AND x->>'account_key'=k.account_key
                AND (x->'amount_minor'='null' OR ((x->>'amount_minor')::bigint=i.amount_minor AND x->>'currency'=i.currency)))
        INTO n,amounts,uncertain,agrees
        FROM jsonb_array_elements(fields) x
        JOIN transfer_intents i ON i.tenant_id=b.tenant_id AND i.id=b.intent_id
        JOIN canonical_entities k ON k.tenant_id=i.tenant_id AND k.id=NEW.canonical_key;
        target:=CASE
            WHEN NOT context_verification_live(b,NEW) OR NEW.provider_result='UNAVAILABLE' THEN 'UNAVAILABLE'
            WHEN n>1 OR amounts>1 THEN 'CONFLICTING'
            WHEN uncertain OR n<>1 THEN 'UNAVAILABLE'
            WHEN agrees IS NOT TRUE THEN 'MISMATCH'
            ELSE 'MATCHED_CONTEXT' END;
        IF b.relationship='VERIFIED_BINDING' THEN
            IF target='MATCHED_CONTEXT' AND NEW.provider_result='MATCH' THEN
                UPDATE evidence_bindings SET verification_id=NEW.id,directory_version=generation,
                    binding_version=binding_version+1,updated_at=clock_timestamp()
                    WHERE tenant_id=b.tenant_id AND id=b.id RETURNING * INTO b;
                PERFORM binding_change_event(b,trace);
            END IF;
            CONTINUE;
        END IF;
        IF b.relationship='UNAVAILABLE' AND target<>'UNAVAILABLE' THEN
            UPDATE evidence_bindings SET relationship='CANDIDATE',binding_version=binding_version+1,
                reason='DIRECTORY_RETRY',updated_at=clock_timestamp()
                WHERE tenant_id=b.tenant_id AND id=b.id RETURNING * INTO b;
            PERFORM binding_change_event(b,trace);
        END IF;
        IF b.relationship<>target OR target='MATCHED_CONTEXT' THEN
            UPDATE evidence_bindings SET relationship=target,verification_id=NEW.id,directory_version=generation,binding_version=binding_version+1,
                matched_fields=CASE WHEN target='MATCHED_CONTEXT' THEN jsonb_build_object('destination',true,
                    'amount_present',amounts=1,'owner_epoch',NEW.owner_epoch) ELSE '{}'::jsonb END,
                reason='DIRECTORY_'||target,updated_at=clock_timestamp()
                WHERE tenant_id=b.tenant_id AND id=b.id RETURNING * INTO b;
            PERFORM binding_change_event(b,trace);
        END IF;
        IF target='MATCHED_CONTEXT' AND NEW.provider_result='MATCH' AND context_verification_live(b,NEW) THEN
            UPDATE evidence_bindings SET relationship='VERIFIED_BINDING',verification_id=NEW.id,
                binding_version=binding_version+1,reason='OWNER_AND_DIRECTORY',updated_at=clock_timestamp()
                WHERE tenant_id=b.tenant_id AND id=b.id RETURNING * INTO b;
            PERFORM binding_change_event(b,trace);
        END IF;
    END LOOP;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION context_verification_live,assess_payment_context FROM PUBLIC;
CREATE TRIGGER payment_context AFTER INSERT ON recipient_verifications
    FOR EACH ROW EXECUTE FUNCTION assess_payment_context();
