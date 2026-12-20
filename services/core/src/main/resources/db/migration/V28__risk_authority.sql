-- Sandbox signals are operator fixtures. No implicit CLEAR on unprovisioned recipients.
ALTER TABLE authority_epochs ADD COLUMN sandbox_signal text NOT NULL DEFAULT 'MISSING'
    CHECK (sandbox_signal IN ('CLEAR','NEW_RECIPIENT','CHECK_IDENTITY','REVIEW','RESTRICTED','MISSING','PARTIAL','OFFLINE')
        AND (sandbox_signal='MISSING' OR (resource_type='RECIPIENT' AND scope='PAYMENT')));
ALTER TABLE feature_snapshots ADD COLUMN sandbox_signal text;

-- Invalidate earlier UUID-derived decisions and grants, without changing account identity.
SET LOCAL row_security = off;
UPDATE authority_epochs SET epoch=epoch+1,resource_version=resource_version+1,updated_at=clock_timestamp()
    WHERE resource_type='POLICY' AND resource_id='sandbox' AND scope='PAYMENT';

CREATE FUNCTION sandbox_signal_change() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF OLD.sandbox_signal IS DISTINCT FROM NEW.sandbox_signal THEN
        UPDATE authority_epochs SET epoch=epoch+1,resource_version=resource_version+1,updated_at=clock_timestamp()
            WHERE tenant_id=NEW.tenant_id AND resource_type='POLICY' AND resource_id='sandbox' AND scope='PAYMENT';
        IF NOT FOUND THEN RAISE EXCEPTION 'REEVALUATION_REQUIRED'; END IF;
        NEW.resource_version:=OLD.resource_version+1;
        NEW.updated_at:=clock_timestamp();
    END IF;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION sandbox_signal_change FROM PUBLIC;
CREATE TRIGGER sandbox_signal_change BEFORE UPDATE OF sandbox_signal ON authority_epochs
    FOR EACH ROW EXECUTE FUNCTION sandbox_signal_change();

ALTER FUNCTION wallet_decide(jsonb,jsonb) RENAME TO persist_wallet_decision;
REVOKE ALL ON FUNCTION persist_wallet_decision FROM sentinel_wallet;
CREATE FUNCTION wallet_decide(e jsonb, trusted jsonb) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    iid uuid:=(e->>'intent_id')::uuid;
    signal text;
    requested text:=e->>'action';
    state_now text;
BEGIN
    PERFORM wallet_lock_plan(iid);
    SELECT a.sandbox_signal,i.state INTO signal,state_now FROM transfer_intents i
        JOIN authority_epochs a ON a.tenant_id=i.tenant_id AND a.resource_id=i.recipient_ref::text
            AND a.resource_type='RECIPIENT' AND a.scope='PAYMENT'
        WHERE i.tenant_id=t AND i.id=iid AND i.principal_id=current_setting('app.user_id')::uuid;
    IF NOT FOUND THEN RAISE EXCEPTION 'REEVALUATION_REQUIRED'; END IF;
    IF requested IS NOT NULL AND NOT (
        CASE signal
            WHEN 'CLEAR' THEN requested='ALLOW'
            WHEN 'NEW_RECIPIENT' THEN requested='WARN' AND e->>'operational_status'='OK'
            WHEN 'CHECK_IDENTITY' THEN requested='STEP_UP'
            WHEN 'REVIEW' THEN requested='HOLD' OR (requested='ALLOW'
                AND wallet_valid_grant(t,iid,(e#>>'{review_scope,review_grant_id}')::uuid))
            WHEN 'RESTRICTED' THEN requested='DENY'
            WHEN 'PARTIAL' THEN requested='WARN' AND e->>'operational_status'='DEGRADED'
            ELSE false END OR (state_now='HELD' AND requested='HOLD')
    ) IS TRUE THEN RAISE EXCEPTION 'REEVALUATION_REQUIRED'; END IF;
    PERFORM persist_wallet_decision(e,trusted || jsonb_build_object('deny_supported',signal='RESTRICTED'));
END $$;
REVOKE ALL ON FUNCTION wallet_decide FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_decide TO sentinel_wallet;
