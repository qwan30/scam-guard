CREATE TABLE wallet_sessions (
    tenant_id uuid NOT NULL,
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    PRIMARY KEY (tenant_id,id),
    FOREIGN KEY (tenant_id,user_id) REFERENCES users
);

CREATE TABLE wallet_proofs (
    tenant_id uuid NOT NULL,
    proof_digest sha256_hex NOT NULL,
    session_id uuid NOT NULL,
    decision_id uuid NOT NULL,
    expires_at timestamptz NOT NULL,
    used_at timestamptz,
    PRIMARY KEY (tenant_id,proof_digest),
    FOREIGN KEY (tenant_id,decision_id) REFERENCES risk_decisions,
    FOREIGN KEY (tenant_id,session_id) REFERENCES wallet_sessions
);

CREATE TABLE wallet_keys (
    tenant_id uuid NOT NULL,
    principal_id uuid NOT NULL,
    operation_scope text NOT NULL,
    key_digest sha256_hex NOT NULL,
    request_hash sha256_hex NOT NULL,
    claim_digest sha256_hex NOT NULL,
    PRIMARY KEY (tenant_id,principal_id,operation_scope,key_digest),
    FOREIGN KEY (tenant_id,principal_id) REFERENCES users
);

ALTER TABLE idempotency_keys ADD COLUMN wallet_target uuid;
CREATE TABLE wallet_results (
    tenant_id uuid NOT NULL,
    id uuid NOT NULL,
    principal_id uuid NOT NULL,
    transfer_id uuid,
    response jsonb,
    error_code text,
    nonce_context text,
    version bigint NOT NULL,
    CHECK ((response IS NULL) <> (error_code IS NULL)),
    PRIMARY KEY (tenant_id,id),
    FOREIGN KEY (tenant_id,principal_id) REFERENCES users,
    FOREIGN KEY (tenant_id,transfer_id) REFERENCES transfer_intents
);

DO $$
DECLARE tab text;
BEGIN
    FOREACH tab IN ARRAY ARRAY['wallet_sessions','wallet_proofs','wallet_keys','wallet_results'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',tab);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',tab);
        EXECUTE format('CREATE POLICY tenant_scope ON %I USING (tenant_id=nullif(current_setting(''app.tenant_id'',true),'''')::uuid)',tab);
    END LOOP;
END $$;
GRANT INSERT,SELECT ON wallet_keys,wallet_results TO sentinel_wallet;
GRANT SELECT,UPDATE(used_at) ON wallet_proofs TO sentinel_wallet;
GRANT INSERT(wallet_target) ON idempotency_keys TO sentinel_wallet;

CREATE FUNCTION wallet_authorize(sid uuid, jwt_expiry timestamptz) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    u uuid := current_setting('app.user_id')::uuid;
    until_time timestamptz;
BEGIN
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    PERFORM FROM users WHERE tenant_id=t AND id=u AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    SELECT least(expires_at,jwt_expiry) INTO until_time FROM wallet_sessions
      WHERE tenant_id=t AND user_id=u AND id=sid AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND OR jwt_expiry IS NULL OR until_time<=clock_timestamp() THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    PERFORM FROM role_grants WHERE tenant_id=t AND user_id=u AND role='CONSUMER' AND scope='WALLET'
        AND granted_at<=clock_timestamp() AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM set_config('app.valid_until',until_time::text,true);
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION wallet_authorize FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_authorize TO sentinel_wallet;

-- Called by the trusted review adapter in the transaction that issues the grant.
CREATE FUNCTION wallet_queue_review(t uuid, operation uuid, grant_id uuid) RETURNS void
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    i transfer_intents%ROWTYPE;
BEGIN
    PERFORM wallet_lock_plan(operation);
    SELECT * INTO STRICT i FROM transfer_intents WHERE tenant_id=t AND id=operation AND state='HELD' FOR UPDATE;
    IF NOT wallet_valid_grant(t,operation,grant_id) OR NOT EXISTS (
        SELECT FROM review_grants g JOIN risk_decisions d ON d.tenant_id=g.tenant_id AND d.id=i.current_decision_id
        WHERE g.tenant_id=t AND g.id=grant_id AND d.action='HOLD'
          AND g.request_id::text=d.envelope#>>'{review_scope,review_request_id}'
          AND to_jsonb(g.reason_instance_ids)=d.envelope->'reason_instance_ids'
          AND g.dependency_versions=d.envelope->'authority_epochs'
    ) THEN RAISE EXCEPTION 'REEVALUATION_REQUIRED'; END IF;
    UPDATE transfer_intents SET state='EVALUATING',state_version=state_version+1,updated_at=clock_timestamp()
        WHERE tenant_id=t AND id=operation;
    INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
        event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
    VALUES (t,'/sentinel/core','transfer',operation,i.state_version+1,'payments.status.v1',1,
        format('["%s","%s"]',t,operation),grant_id,operation,operation,
        jsonb_build_object('resource_ref',operation,'status','EVALUATING','intent_id',operation),
        clock_timestamp(),clock_timestamp());
END $$;
REVOKE ALL ON FUNCTION wallet_queue_review FROM PUBLIC;
