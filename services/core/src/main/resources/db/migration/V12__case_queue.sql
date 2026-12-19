CREATE FUNCTION case_authorize(sid uuid, jwt_expiry timestamptz) RETURNS text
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
    PERFORM FROM role_grants WHERE tenant_id=t AND user_id=u AND role='ANALYST' AND scope='CASE_QUEUE'
        AND granted_at<=clock_timestamp() AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM set_config('app.valid_until',until_time::text,true);
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION case_authorize FROM PUBLIC;
GRANT EXECUTE ON FUNCTION case_authorize TO sentinel_wallet;

GRANT SELECT ON case_actions TO sentinel_wallet;
GRANT UPDATE(updated_at) ON cases TO sentinel_wallet;
CREATE POLICY case_locks_only ON cases AS RESTRICTIVE FOR UPDATE TO sentinel_wallet
    USING (true) WITH CHECK (false);

CREATE FUNCTION case_assign(cid uuid, assignee_id uuid, expected bigint, trace text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    u uuid := current_setting('app.user_id')::uuid;
    c cases%ROWTYPE;
    stamp timestamptz;
    action_id uuid := gen_random_uuid();
BEGIN
    SELECT * INTO c FROM cases WHERE tenant_id=t AND id=cid AND
        (assignee=u OR (assignee IS NULL AND status IN ('OPEN','REOPENED'))) FOR UPDATE;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    IF c.version IS DISTINCT FROM expected THEN RETURN 'VERSION_CONFLICT'; END IF;
    IF c.status NOT IN ('OPEN','REOPENED','ASSIGNED','INVESTIGATING') THEN RETURN 'STATE_CONFLICT'; END IF;

    PERFORM FROM users WHERE tenant_id=t AND id=assignee_id AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    PERFORM FROM role_grants WHERE tenant_id=t AND user_id=assignee_id AND role='ANALYST'
        AND scope='CASE_QUEUE' AND granted_at<=clock_timestamp() AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    PERFORM FROM review_requests WHERE tenant_id=t AND case_id=cid AND status='OPEN' ORDER BY id FOR UPDATE;
    stamp := clock_timestamp();
    IF NOT coalesce(nullif(current_setting('app.valid_until',true),'')::timestamptz>stamp,false)
        THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;

    UPDATE cases SET status='ASSIGNED',assignee=assignee_id,version=expected+1,updated_at=stamp
        WHERE tenant_id=t AND id=cid;
    UPDATE review_requests SET case_revision=expected+1,version=version+1,updated_at=stamp
        WHERE tenant_id=t AND case_id=cid AND status='OPEN' AND case_revision=expected;
    INSERT INTO case_actions(tenant_id,id,case_id,action,reason,actor,requested_at,revision)
        VALUES(t,action_id,cid,'ASSIGNED','ANALYST_ASSIGNMENT',u,stamp,expected+1);
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
        VALUES(t,gen_random_uuid(),u,'CASE_ASSIGNED',cid,
            contract_digest(jsonb_build_array(c.status,c.assignee,c.version)),
            contract_digest(jsonb_build_array('ASSIGNED',assignee_id,expected+1)),trace,stamp,'FINANCIAL');
    INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
        event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
    VALUES(t,'/sentinel/core','case',cid,expected+1,'cases.status.v1',1,
        format('["%s","%s"]',t,cid),action_id,cid,trace,
        jsonb_build_object('case_id',cid,'resource_ref',cid,'status','ASSIGNED'),stamp,stamp);
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION case_assign FROM PUBLIC;
GRANT EXECUTE ON FUNCTION case_assign TO sentinel_wallet;
