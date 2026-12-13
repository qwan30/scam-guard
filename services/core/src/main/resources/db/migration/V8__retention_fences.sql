REVOKE UPDATE ON idempotency_keys FROM sentinel_core;
GRANT UPDATE (state,response_status,response_ref,completed_at,lease_until,fence_token,updated_at)
    ON idempotency_keys TO sentinel_core;
ALTER TABLE idempotency_keys ADD CONSTRAINT result_lifecycle CHECK (
    (state='IN_PROGRESS' AND lease_until IS NOT NULL AND completed_at IS NULL
        AND response_status IS NULL AND response_ref IS NULL)
    OR (state='DONE' AND completed_at IS NOT NULL AND response_status IS NOT NULL
        AND response_ref IS NOT NULL AND lease_until IS NULL AND replay_until = completed_at + interval '168 hours')
);

CREATE FUNCTION protect_claim() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.state='DONE' OR (NEW.state='DONE' AND (NEW.fence_token <> OLD.fence_token
        OR OLD.lease_until <= clock_timestamp()))
        OR (NEW.state='IN_PROGRESS' AND (NEW.lease_until <= clock_timestamp()
            OR NEW.lease_until <= OLD.lease_until
            OR NEW.lease_until > clock_timestamp()+interval '30 seconds'
            OR NEW.fence_token <> OLD.fence_token + (OLD.lease_until <= clock_timestamp())::int)) THEN
        RAISE EXCEPTION 'expired or completed claim' USING ERRCODE='23514';
    END IF;
    IF NEW.state='DONE' THEN
        NEW.completed_at := clock_timestamp();
        NEW.replay_until := NEW.completed_at+interval '168 hours';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER protect_claim BEFORE UPDATE ON idempotency_keys FOR EACH ROW EXECUTE FUNCTION protect_claim();

CREATE FUNCTION protect_deletion_proof() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    parent_state text;
BEGIN
    IF TG_OP='UPDATE' AND (OLD.tenant_id,OLD.request_id,OLD.artifact_type,OLD.artifact_ref,OLD.action)
        IS DISTINCT FROM (NEW.tenant_id,NEW.request_id,NEW.artifact_type,NEW.artifact_ref,NEW.action) THEN
        RAISE EXCEPTION 'immutable impact identity' USING ERRCODE='23514';
    END IF;
    SELECT state INTO STRICT parent_state FROM deletion_requests
        WHERE tenant_id=NEW.tenant_id AND id=NEW.request_id FOR UPDATE;
    IF parent_state='COMPLETED' OR (parent_state='COMPLETED_ONLINE' AND
        (TG_OP='INSERT' OR NEW.action <> 'BACKUP_PENDING' OR NEW.status <> 'VERIFIED')) THEN
        RAISE EXCEPTION 'immutable deletion proof' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER protect_deletion_proof BEFORE INSERT OR UPDATE ON deletion_impacts
    FOR EACH ROW EXECUTE FUNCTION protect_deletion_proof();

CREATE FUNCTION protect_completed_request() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.state='COMPLETED' OR (OLD.state='COMPLETED_ONLINE' AND NEW.state NOT IN ('COMPLETED','BLOCKED','PARTIAL'))
        OR (OLD.source_ref,OLD.source_revision,OLD.owner,OLD.backup_expires_at)
            IS DISTINCT FROM (NEW.source_ref,NEW.source_revision,NEW.owner,NEW.backup_expires_at) THEN
        RAISE EXCEPTION 'immutable deletion receipt' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER protect_completed_request BEFORE UPDATE ON deletion_requests
    FOR EACH ROW EXECUTE FUNCTION protect_completed_request();
