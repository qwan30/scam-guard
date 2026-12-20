CREATE FUNCTION reconciliation_authorize(sid uuid, jwt_expiry timestamptz) RETURNS text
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
    PERFORM FROM role_grants WHERE tenant_id=t AND user_id=u AND role='ADMIN' AND scope='RECONCILIATION'
        AND granted_at<=clock_timestamp() AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM set_config('app.valid_until',until_time::text,true);
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION reconciliation_authorize FROM PUBLIC;
GRANT EXECUTE ON FUNCTION reconciliation_authorize TO sentinel_wallet;

GRANT SELECT (tenant_id,id,cutoff,state,version) ON reconciliation_runs TO sentinel_wallet;
GRANT SELECT (tenant_id,id,run_id,state,version,difference_type) ON reconciliation_exceptions TO sentinel_wallet;
CREATE INDEX reconciliation_by_run ON reconciliation_exceptions(tenant_id,run_id);
