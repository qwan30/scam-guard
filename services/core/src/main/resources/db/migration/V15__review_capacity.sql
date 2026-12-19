CREATE TABLE review_capacity_history (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    kind text NOT NULL CHECK (kind IN ('USER','GRANT','REQUEST')),
    resource uuid NOT NULL,
    observed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    sequence bigint GENERATED ALWAYS AS IDENTITY,
    actor uuid,
    state text NOT NULL,
    effective_at timestamptz,
    until_time timestamptz,
    PRIMARY KEY (tenant_id,kind,resource,sequence)
);
CREATE INDEX capacity_cutoff ON review_capacity_history
    (tenant_id,kind,resource,observed_at DESC,sequence DESC);

INSERT INTO review_capacity_history(tenant_id,kind,resource,state)
    SELECT tenant_id,'USER',id,status FROM users;
INSERT INTO review_capacity_history(tenant_id,kind,resource,actor,state,effective_at,until_time)
    SELECT tenant_id,'GRANT',id,user_id,'REVIEWER',granted_at,revoked_at FROM role_grants
    WHERE role='REVIEWER' AND scope='CASE_QUEUE';
INSERT INTO review_capacity_history(tenant_id,kind,resource,actor,state,until_time)
    SELECT tenant_id,'REQUEST',id,assigned_reviewer,status,expires_at FROM review_requests
    WHERE status IN ('OPEN','PROPOSED');

ALTER TABLE review_capacity_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE review_capacity_history FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON review_capacity_history
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE FUNCTION record_review_capacity() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF TG_TABLE_NAME='users' THEN
        INSERT INTO review_capacity_history(tenant_id,kind,resource,state)
            VALUES(NEW.tenant_id,'USER',NEW.id,NEW.status);
    ELSIF TG_TABLE_NAME='role_grants' THEN
        IF NEW.role='REVIEWER' AND NEW.scope='CASE_QUEUE' THEN
            INSERT INTO review_capacity_history(tenant_id,kind,resource,actor,state,effective_at,until_time)
                VALUES(NEW.tenant_id,'GRANT',NEW.id,NEW.user_id,'REVIEWER',NEW.granted_at,NEW.revoked_at);
        ELSIF TG_OP='UPDATE' AND OLD.role='REVIEWER' AND OLD.scope='CASE_QUEUE' THEN
            INSERT INTO review_capacity_history(tenant_id,kind,resource,state)
                VALUES(NEW.tenant_id,'GRANT',NEW.id,'REMOVED');
        END IF;
    ELSE
        INSERT INTO review_capacity_history(tenant_id,kind,resource,actor,state,until_time)
            VALUES(NEW.tenant_id,'REQUEST',NEW.id,NEW.assigned_reviewer,NEW.status,NEW.expires_at);
    END IF;
    RETURN NULL;
END $$;
REVOKE ALL ON FUNCTION record_review_capacity FROM PUBLIC;
CREATE TRIGGER capacity_users AFTER INSERT OR UPDATE OF status ON users
    FOR EACH ROW EXECUTE FUNCTION record_review_capacity();
CREATE TRIGGER capacity_roles AFTER INSERT OR UPDATE ON role_grants
    FOR EACH ROW EXECUTE FUNCTION record_review_capacity();
CREATE TRIGGER capacity_requests AFTER INSERT OR UPDATE OF status,assigned_reviewer,expires_at ON review_requests
    FOR EACH ROW EXECUTE FUNCTION record_review_capacity();

CREATE FUNCTION review_capacity(cutoff timestamptz, filter_status text)
RETURNS TABLE(observed timestamptz,slots bigint,waiting bigint)
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    WITH latest AS MATERIALIZED (
        SELECT DISTINCT ON (kind,resource) kind,resource,actor,state,effective_at,until_time
        FROM review_capacity_history
        WHERE tenant_id=current_setting('app.tenant_id')::uuid AND observed_at<=cutoff
        ORDER BY kind,resource,observed_at DESC,sequence DESC
    ), pending AS (
        SELECT * FROM latest WHERE kind='REQUEST' AND state IN ('OPEN','PROPOSED') AND until_time>cutoff
    ), staffed AS (
        SELECT DISTINCT g.actor FROM latest g JOIN latest u ON u.kind='USER' AND u.resource=g.actor
        WHERE g.kind='GRANT' AND g.state='REVIEWER' AND u.state='ACTIVE'
          AND g.effective_at<=cutoff AND (g.until_time IS NULL OR g.until_time>cutoff)
    )
    SELECT cutoff,
        (SELECT count(*) FROM staffed s WHERE NOT EXISTS
            (SELECT FROM pending p WHERE p.actor=s.actor AND p.state='PROPOSED')),
        (SELECT count(*) FROM pending WHERE filter_status IS NULL OR state=filter_status)
$$;
REVOKE ALL ON FUNCTION review_capacity FROM PUBLIC;
GRANT EXECUTE ON FUNCTION review_capacity TO sentinel_wallet;
