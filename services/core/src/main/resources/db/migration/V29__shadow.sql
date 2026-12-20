-- Device is a tenant-local opaque reference provisioned by the session issuer.
ALTER TABLE wallet_sessions ADD COLUMN device_ref uuid;
ALTER TABLE transfer_intents ADD COLUMN device_ref uuid;
ALTER TABLE recipient_verifications ADD COLUMN directory_generation uuid;

CREATE FUNCTION capture_payee_generation() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    SELECT d.generation INTO NEW.directory_generation FROM transfer_intents i
        JOIN payee_directory d ON (d.tenant_id,d.recipient_id)=(i.tenant_id,i.recipient_ref)
        WHERE i.tenant_id=current_setting('app.tenant_id')::uuid AND i.tenant_id=NEW.tenant_id
        AND i.principal_id=current_setting('app.user_id')::uuid AND i.id=NEW.intent_id
        AND i.intent_version=NEW.intent_version AND d.canonical_id=NEW.canonical_key
        AND d.owner_epoch=NEW.owner_epoch;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION capture_payee_generation FROM PUBLIC;
CREATE TRIGGER capture_payee_generation BEFORE INSERT ON recipient_verifications
    FOR EACH ROW EXECUTE FUNCTION capture_payee_generation();

CREATE INDEX risk_payer_window ON transfer_intents(tenant_id,payer_account_id,created_at)
    INCLUDE (amount_minor,recipient_ref,device_ref);
CREATE INDEX risk_inbound_window ON transfer_intents(tenant_id,recipient_ref,created_at);
CREATE INDEX risk_destination ON recipients(tenant_id,destination_ref,id);
CREATE INDEX risk_verification ON recipient_verifications(tenant_id,intent_id,intent_version,verified_at DESC);

CREATE FUNCTION wallet_device(sid uuid) RETURNS uuid LANGUAGE sql STABLE SECURITY DEFINER
SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT device_ref FROM wallet_sessions WHERE tenant_id=current_setting('app.tenant_id')::uuid
        AND user_id=current_setting('app.user_id')::uuid AND id=sid AND revoked_at IS NULL AND expires_at>statement_timestamp()
$$;

CREATE FUNCTION risk_features(iid uuid,sid uuid,cutoff timestamptz) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    WITH target AS (
        SELECT i.*,r.destination_ref,cutoff stamp,wallet_device(sid) device
        FROM transfer_intents i JOIN recipients r ON (r.tenant_id,r.id)=(i.tenant_id,i.recipient_ref)
        WHERE i.tenant_id=current_setting('app.tenant_id')::uuid AND i.principal_id=current_setting('app.user_id')::uuid
            AND i.id=iid AND i.state='EVALUATING'
            AND EXISTS(SELECT FROM wallet_sessions s WHERE s.tenant_id=i.tenant_id AND s.id=sid
                AND s.user_id=i.principal_id AND s.revoked_at IS NULL AND s.expires_at>statement_timestamp())
    ), verification AS (
        SELECT v.* FROM target i JOIN recipient_verifications v ON
            (v.tenant_id,v.intent_id,v.intent_version)=(i.tenant_id,i.id,i.intent_version)
        WHERE v.verified_at<=i.stamp ORDER BY v.verified_at DESC,v.id LIMIT 1
    ), payee AS (
        SELECT v.provider_result,v.id FROM target i JOIN verification v ON v.tenant_id=i.tenant_id
        JOIN consents c ON (c.tenant_id,c.id,c.principal_id)=(i.tenant_id,v.consent_id,i.principal_id)
        JOIN authority_epochs ca ON ca.tenant_id=i.tenant_id AND ca.resource_type='CONSENT'
            AND ca.resource_id=c.id::text AND ca.scope=c.purpose AND ca.resource_version=c.version AND ca.epoch=1
        JOIN payee_directory d ON (d.tenant_id,d.recipient_id,d.destination_ref)=(i.tenant_id,i.recipient_ref,i.destination_ref)
        JOIN canonical_entities k ON (k.tenant_id,k.id,k.owner_epoch)=(d.tenant_id,d.canonical_id,d.owner_epoch)
        JOIN authority_epochs a ON a.tenant_id=i.tenant_id AND a.resource_type='RECIPIENT'
            AND a.resource_id=i.recipient_ref::text AND a.scope='PAYMENT' AND a.epoch=k.owner_epoch
        WHERE v.directory_generation=d.generation AND v.canonical_key=k.id AND v.owner_epoch=k.owner_epoch
            AND v.expires_at>i.stamp AND v.scope='PAYEE_CHECK' AND v.provenance='MOCK_DIRECTORY'
            AND v.method='MOCK_DIRECTORY' AND c.withdrawn_at IS NULL AND c.purpose=v.scope AND c.granted_at<=v.verified_at
            AND c.policy_version='1' AND c.version=1 AND d.valid_until>i.stamp AND NOT d.unavailable
            AND k.source_authority='MOCK_DIRECTORY' AND k.status='ACTIVE' AND k.canonical_type='ACCOUNT'
            AND k.valid_from<=v.verified_at AND (k.valid_to IS NULL OR k.valid_to>i.stamp)
            AND NOT EXISTS (SELECT FROM canonical_entities newer WHERE newer.tenant_id=k.tenant_id
                AND newer.institution=k.institution AND newer.account_key=k.account_key
                AND newer.owner_epoch>k.owner_epoch AND newer.valid_from<=i.stamp)
            AND v.provider_result IN ('MATCH','CLOSE_MATCH','NO_MATCH')
    )
    SELECT jsonb_build_object('as_of',i.stamp,'verification_id',p.id,'device_missing',i.device IS NULL,
        'features',jsonb_build_array(i.amount_minor,h.n,h.volume,
            (SELECT count(*) FROM recipients r JOIN transfer_intents a ON (a.tenant_id,a.recipient_ref)=(r.tenant_id,r.id)
                WHERE r.tenant_id=i.tenant_id AND r.destination_ref=i.destination_ref AND a.id<>iid
                    AND a.created_at>=i.stamp-interval '24 hours' AND a.created_at<i.stamp),
            h.pair_count,h.seen::int,coalesce((p.provider_result='MATCH')::int,0),
            coalesce((p.provider_result='CLOSE_MATCH')::int,0),coalesce((p.provider_result='NO_MATCH')::int,0),
            (p.id IS NULL)::int,(NOT EXISTS(SELECT FROM transfer_intents a WHERE a.tenant_id=i.tenant_id
                AND a.payer_account_id=i.payer_account_id AND a.id<>iid AND a.created_at<i.stamp))::int))
    FROM target i LEFT JOIN payee p ON true CROSS JOIN LATERAL (
        SELECT count(*) FILTER(WHERE a.created_at>=i.stamp-interval '24 hours') n,
            coalesce(sum(a.amount_minor) FILTER(WHERE a.created_at>=i.stamp-interval '24 hours'),0) volume,
            count(*) FILTER(WHERE a.recipient_ref=i.recipient_ref) pair_count,
            coalesce(bool_or(a.device_ref=i.device),false) seen
        FROM transfer_intents a WHERE a.tenant_id=i.tenant_id AND a.payer_account_id=i.payer_account_id
            AND a.id<>iid AND a.created_at>=i.stamp-interval '720 hours' AND a.created_at<i.stamp
    ) h
$$;
REVOKE ALL ON FUNCTION wallet_device,risk_features FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_device TO sentinel_wallet;

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_shadow') THEN
        CREATE ROLE sentinel_shadow NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_shadow'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_shadow'::regrole) THEN
        RAISE EXCEPTION 'unsafe shadow role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sentinel_shadow;
CREATE TABLE shadow_inputs(
    tenant_id uuid NOT NULL, snapshot_id uuid NOT NULL, input jsonb NOT NULL, input_hash sha256_hex NOT NULL,
    consent_id uuid, purge_after timestamptz NOT NULL,
    PRIMARY KEY(tenant_id,snapshot_id),
    FOREIGN KEY(tenant_id,snapshot_id) REFERENCES feature_snapshots,
    FOREIGN KEY(tenant_id,consent_id) REFERENCES consents,
    CHECK (input_hash=contract_digest(input))
);
CREATE TABLE shadow_scores(
    tenant_id uuid NOT NULL, snapshot_id uuid NOT NULL, model_digest sha256_hex NOT NULL,
    model_name text NOT NULL CHECK(model_name IN ('B0','B1','B2')),
    score double precision CHECK(score BETWEEN 0 AND 1),
    status text NOT NULL CHECK(status IN ('SCORED','MISSING_DEVICE','INVALID_FEATURES')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(tenant_id,snapshot_id,model_digest),
    FOREIGN KEY(tenant_id,snapshot_id) REFERENCES shadow_inputs ON DELETE CASCADE,
    CHECK ((status='SCORED')=(score IS NOT NULL))
);
ALTER TABLE shadow_inputs ENABLE ROW LEVEL SECURITY;
ALTER TABLE shadow_inputs FORCE ROW LEVEL SECURITY;
ALTER TABLE shadow_scores ENABLE ROW LEVEL SECURITY;
ALTER TABLE shadow_scores FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON shadow_inputs USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
CREATE POLICY tenant_scope ON shadow_scores USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
CREATE INDEX shadow_expiry ON shadow_inputs(tenant_id,purge_after);
CREATE INDEX shadow_consent ON shadow_inputs(tenant_id,consent_id) WHERE consent_id IS NOT NULL;

CREATE FUNCTION capture_shadow(iid uuid,sid uuid,snapshot uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    input_data jsonb;
    cid uuid;
BEGIN
    SELECT risk_features(iid,sid,f.as_of) INTO input_data FROM feature_snapshots f
        WHERE f.tenant_id=t AND f.id=snapshot AND f.values->>'intent_id'=iid::text;
    IF input_data IS NULL THEN RETURN; END IF;
    IF input_data->>'verification_id' IS NOT NULL THEN
        SELECT c.id INTO cid FROM recipient_verifications v JOIN consents c
            ON (c.tenant_id,c.id)=(v.tenant_id,v.consent_id)
            WHERE v.tenant_id=t AND v.id=(input_data->>'verification_id')::uuid
                AND c.withdrawn_at IS NULL AND c.principal_id=current_setting('app.user_id')::uuid FOR SHARE OF c;
        IF NOT FOUND THEN RETURN; END IF;
    END IF;
    INSERT INTO shadow_inputs(tenant_id,snapshot_id,input,input_hash,consent_id,purge_after)
    SELECT t,snapshot,input_data,contract_digest(input_data),cid,statement_timestamp()+interval '30 days'
        FROM feature_snapshots f WHERE f.tenant_id=t AND f.id=snapshot AND f.values->>'intent_id'=iid::text;
END $$;
CREATE FUNCTION retract_shadow() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    DELETE FROM shadow_inputs WHERE tenant_id=NEW.tenant_id AND consent_id=NEW.id;
    RETURN NEW;
END $$;
CREATE TRIGGER retract_shadow AFTER UPDATE OF withdrawn_at ON consents
    FOR EACH ROW WHEN (NEW.withdrawn_at IS NOT NULL AND OLD.withdrawn_at IS NULL)
    EXECUTE FUNCTION retract_shadow();

CREATE FUNCTION pending_shadow(t uuid,digest sha256_hex)
RETURNS TABLE(snapshot_id uuid,features text,device_missing boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF t IS NULL OR session_user::text<>'sg_shadow_'||t::text THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    DELETE FROM shadow_inputs q WHERE q.tenant_id=t AND q.purge_after<=statement_timestamp();
    RETURN QUERY SELECT q.snapshot_id,(q.input->'features')::text,(q.input->>'device_missing')::boolean
        FROM shadow_inputs q JOIN tenants a ON a.id=q.tenant_id AND a.status='ACTIVE'
        WHERE q.tenant_id=t AND q.purge_after>statement_timestamp()
            AND NOT EXISTS (SELECT FROM shadow_scores s WHERE (s.tenant_id,s.snapshot_id,s.model_digest)=(t,q.snapshot_id,digest))
        ORDER BY q.purge_after,q.snapshot_id LIMIT 128 FOR UPDATE OF q SKIP LOCKED;
END $$;

CREATE FUNCTION save_shadow(t uuid,snapshot uuid,digest sha256_hex,candidate text,result double precision,outcome text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF t IS NULL OR session_user::text<>'sg_shadow_'||t::text THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN false; END IF;
    INSERT INTO shadow_scores(tenant_id,snapshot_id,model_digest,model_name,score,status)
        SELECT t,snapshot,digest,candidate,result,outcome FROM shadow_inputs q
        WHERE q.tenant_id=t AND q.snapshot_id=snapshot AND q.purge_after>clock_timestamp()
            AND (q.input->>'device_missing')::boolean=(outcome='MISSING_DEVICE')
        ON CONFLICT DO NOTHING;
    RETURN FOUND;
END $$;
REVOKE ALL ON FUNCTION capture_shadow,retract_shadow,pending_shadow,save_shadow,risk_features FROM PUBLIC;
REVOKE ALL ON FUNCTION risk_features FROM sentinel_wallet;
GRANT EXECUTE ON FUNCTION capture_shadow TO sentinel_wallet;
GRANT EXECUTE ON FUNCTION pending_shadow,save_shadow TO sentinel_shadow;
