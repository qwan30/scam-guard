ALTER TABLE evidence_bindings
    ADD COLUMN relationship text NOT NULL DEFAULT 'UNLINKED'
        CHECK (relationship IN ('UNLINKED','CANDIDATE','MATCHED_CONTEXT','VERIFIED_BINDING',
            'MISMATCH','CONFLICTING','UNAVAILABLE','REVOKED','EXPIRED')),
    ADD COLUMN binding_version revision_number NOT NULL DEFAULT 1;

CREATE FUNCTION wallet_evidence_revisions(iid uuid) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT coalesce(jsonb_agg(jsonb_build_object('evidence_id',b.evidence_id,
        'evidence_revision',b.evidence_revision) ORDER BY b.evidence_id)
        FILTER (WHERE b.id IS NOT NULL),'[]'::jsonb)
    FROM transfer_intents i LEFT JOIN evidence_bindings b
        ON b.tenant_id=i.tenant_id AND b.intent_id=i.id AND b.binding_status='ACTIVE'
    WHERE i.tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid
      AND i.principal_id=nullif(current_setting('app.user_id',true),'')::uuid AND i.id=iid
    GROUP BY i.id
$$;

CREATE FUNCTION binding_hash(i transfer_intents,revision bigint) RETURNS text
LANGUAGE sql STABLE SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT contract_digest(jsonb_build_object('tenant_id',i.tenant_id,'intent_id',i.id,
        'intent_version',revision,'payer_account_id',i.payer_account_id,'recipient_id',i.recipient_ref,
        'amount_minor',i.amount_minor,'currency',i.currency,'destination_owner_epoch',a.epoch,
        'evidence_revisions',wallet_evidence_revisions(i.id)))
    FROM authority_epochs a WHERE a.tenant_id=i.tenant_id AND a.resource_type='RECIPIENT'
        AND a.resource_id=i.recipient_ref::text AND a.scope='PAYMENT'
$$;

CREATE FUNCTION binding_change_event(b evidence_bindings, trace text) RETURNS void
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    data jsonb := jsonb_build_object('resource_ref',b.id,'status',b.relationship);
    aid uuid := gen_random_uuid();
BEGIN
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,after_hash,trace_id,at,retention_class,purge_after)
        VALUES(b.tenant_id,aid,b.linked_by,'BINDING_'||b.relationship,b.id,contract_digest(data),trace,
            clock_timestamp(),'NONFINANCIAL',clock_timestamp()+interval '90 days');
    PERFORM review_event('evidence_binding',b.id,b.binding_version,'evidence.binding.changed.v1',data,aid,b.intent_id,trace);
END $$;

CREATE FUNCTION binding_revise(i transfer_intents,trace text) RETURNS transfer_intents
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := i.tenant_id;
    stamp timestamptz := clock_timestamp();
    next_state text := CASE WHEN i.state IN ('EVALUATING','ALLOW_READY','WARN_PENDING','STEP_UP_PENDING')
        THEN 'RETRY_REQUIRED' ELSE i.state END;
    updated transfer_intents%ROWTYPE;
    digest text := binding_hash(i,i.intent_version+1);
BEGIN
    IF i.principal_id IS DISTINCT FROM current_setting('app.user_id')::uuid
        OR t IS DISTINCT FROM current_setting('app.tenant_id')::uuid THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    IF i.state IN ('POSTED','CANCELLED','DENIED','EXPIRED') THEN RETURN i; END IF;
    IF digest IS NULL THEN RAISE EXCEPTION 'REEVALUATION_REQUIRED'; END IF;
    UPDATE review_requests SET status=CASE WHEN expires_at<=stamp THEN 'EXPIRED'
        WHEN status='APPROVED' THEN 'REVOKED' ELSE 'CANCELLED' END,
        version=version+1,updated_at=stamp
        WHERE tenant_id=t AND intent_id=i.id AND status IN ('OPEN','PROPOSED','APPROVED');
    UPDATE review_grants SET status=CASE WHEN expires_at<=stamp THEN 'EXPIRED' ELSE 'REVOKED' END,
        version=version+1,updated_at=stamp
        WHERE tenant_id=t AND intent_id=i.id AND status='ISSUED' AND consumed_at IS NULL;
    UPDATE case_intents SET active=false,intent_resolution='RETRY_REQUIRED',updated_at=stamp
        WHERE tenant_id=t AND intent_id=i.id AND role='HOLD_REVIEW' AND active;
    UPDATE payment_authorizations SET invalidated_at=stamp,updated_at=stamp
        WHERE tenant_id=t AND intent_id=i.id AND consumed_at IS NULL AND invalidated_at IS NULL;
    UPDATE transfer_intents SET intent_hash=digest,intent_version=intent_version+1,
        evidence_revision=evidence_revision+1,state=next_state,state_version=state_version+1,
        current_decision_id=NULL,updated_at=stamp
        WHERE tenant_id=t AND id=i.id AND state_version=i.state_version RETURNING * INTO STRICT updated;
    UPDATE evidence_bindings SET intent_version=updated.intent_version,intent_hash=digest,updated_at=stamp
        WHERE tenant_id=t AND intent_id=i.id AND binding_status='ACTIVE';
    PERFORM review_event('transfer',i.id,updated.state_version,'payments.status.v1',
        jsonb_build_object('intent_id',i.id,'resource_ref',i.id,'status',next_state),i.id,i.id,trace);
    RETURN updated;
END $$;

CREATE FUNCTION binding_detach(bid uuid,target text,trace text) RETURNS void
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    b evidence_bindings%ROWTYPE;
    i transfer_intents%ROWTYPE;
BEGIN
    IF target NOT IN ('REVOKED','EXPIRED') THEN RAISE EXCEPTION 'STATE_CONFLICT'; END IF;
    UPDATE evidence_bindings SET relationship=target,binding_status=target,binding_version=binding_version+1,
        valid_to=least(valid_to,clock_timestamp()),updated_at=clock_timestamp()
        WHERE tenant_id=current_setting('app.tenant_id')::uuid AND id=bid AND binding_status='ACTIVE'
        RETURNING * INTO b;
    IF NOT FOUND THEN RETURN; END IF;
    SELECT * INTO STRICT i FROM transfer_intents WHERE tenant_id=b.tenant_id AND id=b.intent_id FOR UPDATE;
    PERFORM binding_revise(i,trace);
    PERFORM binding_change_event(b,trace);
END $$;

CREATE FUNCTION wallet_bind(iid uuid,bid uuid,payload jsonb,expected bigint,trace text)
RETURNS TABLE(result text,representation jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    u uuid := current_setting('app.user_id')::uuid;
    eid uuid;
    cid uuid;
    i transfer_intents%ROWTYPE;
    b evidence_bindings%ROWTYPE;
    e evidence_items%ROWTYPE;
    stamp timestamptz;
BEGIN
    result:='RESOURCE_NOT_FOUND';
    IF bid IS NULL THEN
        BEGIN
            eid:=(payload->>'evidence_id')::uuid;
            cid:=(payload->>'consent_id')::uuid;
        EXCEPTION WHEN invalid_text_representation THEN RETURN NEXT; RETURN; END;
        PERFORM FROM authority_epochs WHERE tenant_id=t AND resource_type='CONSENT'
            AND resource_id=cid::text AND scope='EVIDENCE_CHECK' AND resource_version=1 AND epoch=1 FOR SHARE;
        IF NOT FOUND THEN result:='FORBIDDEN'; RETURN NEXT; RETURN; END IF;
        PERFORM FROM consents WHERE tenant_id=t AND id=cid AND principal_id=u AND withdrawn_at IS NULL
            AND purpose='EVIDENCE_CHECK' AND granted_at<=clock_timestamp() AND version=1 AND policy_version='1' FOR SHARE;
        IF NOT FOUND THEN result:='FORBIDDEN'; RETURN NEXT; RETURN; END IF;
    ELSE
        SELECT evidence_id INTO eid FROM evidence_bindings WHERE tenant_id=t AND id=bid
            AND intent_id=iid AND linked_by=u AND binding_status='ACTIVE';
        IF NOT FOUND THEN RETURN NEXT; RETURN; END IF;
    END IF;
    PERFORM FROM authority_epochs WHERE tenant_id=t AND resource_type='EVIDENCE' AND resource_id=eid::text FOR UPDATE;
    SELECT * INTO e FROM evidence_items WHERE tenant_id=t AND id=eid AND owner_id=u FOR UPDATE;
    IF NOT FOUND THEN RETURN NEXT; RETURN; END IF;
    PERFORM wallet_lock_plan(iid);
    SELECT * INTO i FROM transfer_intents WHERE tenant_id=t AND id=iid AND principal_id=u;
    IF NOT FOUND THEN RETURN NEXT; RETURN; END IF;
    stamp:=clock_timestamp();
    IF expected IS DISTINCT FROM i.state_version OR (bid IS NULL AND
        payload->>'intent_version' IS DISTINCT FROM i.intent_version::text) THEN
        result:='VERSION_CONFLICT'; RETURN NEXT; RETURN;
    END IF;
    IF i.state IN ('POSTED','CANCELLED','DENIED','EXPIRED') THEN
        result:='STATE_CONFLICT'; RETURN NEXT; RETURN;
    END IF;
    IF bid IS NULL THEN
        IF e.consent_id<>cid THEN result:='FORBIDDEN'; RETURN NEXT; RETURN; END IF;
        IF least(e.retention_until,i.expires_at,i.hold_deadline)<=stamp THEN
            result:='RESOURCE_EXPIRED'; RETURN NEXT; RETURN;
        END IF;
        IF e.state<>'READY' OR e.scan_state<>'CLEAN' OR e.object_key IS NULL
            OR NOT EXISTS (SELECT FROM evidence_results WHERE tenant_id=t AND evidence_id=eid
                 AND revision::text=payload->>'evidence_revision' AND availability_at<=stamp)
            OR EXISTS (SELECT FROM evidence_bindings WHERE tenant_id=t AND intent_id=iid
                 AND evidence_id=eid AND binding_status='ACTIVE') THEN
            result:='STATE_CONFLICT'; RETURN NEXT; RETURN;
        END IF;
        IF binding_hash(i,i.intent_version) IS DISTINCT FROM i.intent_hash THEN
            result:='REEVALUATION_REQUIRED'; RETURN NEXT; RETURN;
        END IF;
        INSERT INTO evidence_bindings(tenant_id,id,intent_id,evidence_id,evidence_revision,
            intent_version,intent_hash,matched_fields,binding_status,verifier,scope,valid_to,
            reason,linked_by,linked_at)
        VALUES(t,gen_random_uuid(),iid,eid,(payload->>'evidence_revision')::bigint,
            i.intent_version,i.intent_hash,'{}','ACTIVE',u,'EVIDENCE_CHECK',
            least(e.retention_until,i.expires_at,i.hold_deadline),'OWNER_SUBMITTED',u,stamp)
        RETURNING * INTO b;
        PERFORM binding_change_event(b,trace);
        UPDATE evidence_bindings SET relationship='CANDIDATE',binding_version=2,updated_at=stamp
            WHERE tenant_id=t AND id=b.id RETURNING * INTO b;
        PERFORM binding_change_event(b,trace);
        i:=binding_revise(i,trace);
    ELSE
        SELECT * INTO b FROM evidence_bindings WHERE tenant_id=t AND id=bid AND evidence_id=eid
            AND intent_id=iid AND binding_status='ACTIVE' AND linked_by=u FOR UPDATE;
        IF NOT FOUND THEN RETURN NEXT; RETURN; END IF;
        PERFORM binding_detach(bid,'REVOKED',trace);
        PERFORM deletion_fence(e,u,trace);
        SELECT * INTO STRICT i FROM transfer_intents WHERE tenant_id=t AND id=iid;
    END IF;
    result:='OK';
    representation:=jsonb_build_object('transfer_id',iid,'intent_version',i.intent_version,
        'state_version',i.state_version,'binding_id',b.id,'status',CASE WHEN bid IS NULL THEN 'CANDIDATE' ELSE 'REVOKED' END);
    RETURN NEXT;
END $$;

REVOKE ALL ON FUNCTION wallet_evidence_revisions,binding_hash,binding_change_event,binding_revise,binding_detach,wallet_bind FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_evidence_revisions,wallet_bind TO sentinel_wallet;
