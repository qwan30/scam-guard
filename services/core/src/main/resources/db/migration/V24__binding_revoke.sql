CREATE TABLE binding_tombstones (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    intent_id uuid NOT NULL,
    evidence_id uuid NOT NULL,
    evidence_revision revision_number NOT NULL,
    binding_version revision_number NOT NULL,
    disposition text NOT NULL CHECK (disposition IN ('EXPIRED','REVOKED')),
    ended_at timestamptz NOT NULL,
    PRIMARY KEY(tenant_id,id),
    FOREIGN KEY(tenant_id,intent_id) REFERENCES transfer_intents,
    FOREIGN KEY(tenant_id,evidence_id) REFERENCES evidence_items
);
ALTER TABLE binding_tombstones ENABLE ROW LEVEL SECURITY;
ALTER TABLE binding_tombstones FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON binding_tombstones USING
    (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
CREATE INDEX binding_by_source ON evidence_bindings(tenant_id,evidence_id,intent_id,id);
CREATE INDEX binding_due ON evidence_bindings(tenant_id,valid_to,id) WHERE binding_status='ACTIVE';

-- Retention must still invalidate a disabled owner's intent. No payment or wallet role
-- is granted here. Callers hold the evidence row and cannot select an arbitrary transfer.
CREATE FUNCTION detach_source(e evidence_items, disposition text) RETURNS integer
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    prior text := current_setting('app.user_id',true);
    b evidence_bindings%ROWTYPE;
    i transfer_intents%ROWTYPE;
    stamp timestamptz := clock_timestamp();
    n integer := 0;
BEGIN
    IF t IS DISTINCT FROM e.tenant_id OR disposition NOT IN ('REVOKED','EXPIRED') THEN
        RAISE EXCEPTION 'FORBIDDEN';
    END IF;
    PERFORM set_config('app.user_id',e.owner_id::text,true);
    FOR b IN SELECT * FROM evidence_bindings WHERE tenant_id=t AND evidence_id=e.id
        AND binding_status='ACTIVE' AND (disposition='REVOKED' OR valid_to<=stamp)
        ORDER BY intent_id,id LOOP
        SELECT * INTO STRICT i FROM transfer_intents WHERE tenant_id=t AND id=b.intent_id AND principal_id=e.owner_id;
        IF i.state NOT IN ('POSTED','CANCELLED','DENIED','EXPIRED') THEN
            PERFORM FROM authority_epochs WHERE tenant_id=t AND
                ((resource_type='POLICY' AND resource_id='sandbox')
                 OR (resource_type='RECIPIENT' AND resource_id=i.recipient_ref::text))
                ORDER BY resource_type,resource_id FOR SHARE;
            PERFORM FROM cases WHERE tenant_id=t AND id IN (
                SELECT case_id FROM review_requests WHERE tenant_id=t AND intent_id=i.id
                UNION SELECT case_id FROM case_intents WHERE tenant_id=t AND intent_id=i.id
                    AND role='HOLD_REVIEW' AND active
            ) ORDER BY id FOR SHARE;
            PERFORM FROM case_intents WHERE tenant_id=t AND intent_id=i.id AND role='HOLD_REVIEW' AND active
                ORDER BY id FOR UPDATE;
            PERFORM FROM review_requests WHERE tenant_id=t AND intent_id=i.id ORDER BY id FOR UPDATE;
            PERFORM FROM review_grants WHERE tenant_id=t AND intent_id=i.id ORDER BY id FOR UPDATE;
            PERFORM FROM transfer_intents WHERE tenant_id=t AND id=i.id AND state_version=i.state_version FOR UPDATE;
            IF NOT FOUND THEN RAISE EXCEPTION 'lock plan changed' USING ERRCODE='40001'; END IF;
        END IF;
        PERFORM binding_detach(b.id,disposition,replace(gen_random_uuid()::text,'-',''));
        n:=n+1;
    END LOOP;
    PERFORM set_config('app.user_id',coalesce(prior,''),true);
    RETURN n;
END $$;

CREATE FUNCTION revoke_source_bindings() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    PERFORM detach_source(OLD,'REVOKED');
    IF EXISTS (SELECT FROM evidence_bindings WHERE tenant_id=OLD.tenant_id AND evidence_id=OLD.id
            AND binding_status NOT IN ('REVOKED','EXPIRED')) THEN
        RAISE EXCEPTION 'STATE_CONFLICT';
    END IF;
    INSERT INTO binding_tombstones(tenant_id,id,intent_id,evidence_id,evidence_revision,binding_version,disposition,ended_at)
    SELECT tenant_id,id,intent_id,evidence_id,evidence_revision,binding_version,binding_status,valid_to
        FROM evidence_bindings WHERE tenant_id=OLD.tenant_id AND evidence_id=OLD.id;
    DELETE FROM evidence_bindings WHERE tenant_id=OLD.tenant_id AND evidence_id=OLD.id;
    RETURN NEW;
END $$;
CREATE TRIGGER revoke_source_bindings BEFORE UPDATE OF state ON evidence_items
    FOR EACH ROW WHEN (OLD.state<>'DELETED' AND NEW.state='DELETED')
    EXECUTE FUNCTION revoke_source_bindings();

CREATE FUNCTION expire_bindings() RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    e evidence_items%ROWTYPE;
    n integer := 0;
BEGIN
    IF t IS NULL OR session_user::text<>('sg_purge_'||t::text) THEN RETURN 0; END IF;
    FOR e IN SELECT * FROM evidence_items s WHERE s.tenant_id=t AND s.state<>'DELETED'
        AND s.retention_until>statement_timestamp() AND EXISTS (
            SELECT FROM evidence_bindings b WHERE b.tenant_id=t AND b.evidence_id=s.id
                AND b.binding_status='ACTIVE' AND b.valid_to<=statement_timestamp())
        ORDER BY s.id LIMIT 32 FOR UPDATE SKIP LOCKED LOOP
        n:=n+detach_source(e,'EXPIRED');
    END LOOP;
    RETURN n;
END $$;
REVOKE ALL ON FUNCTION expire_bindings,detach_source,revoke_source_bindings FROM PUBLIC;
GRANT EXECUTE ON FUNCTION expire_bindings TO sentinel_purge;
