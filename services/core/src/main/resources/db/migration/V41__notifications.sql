DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_notification') THEN
        CREATE ROLE sentinel_notification NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_notification'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_notification'::regrole) THEN
        RAISE EXCEPTION 'unsafe notification role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sentinel_notification;

REVOKE INSERT,UPDATE ON customer_notifications FROM sentinel_core;
ALTER TABLE customer_notifications
    ADD COLUMN version revision_number NOT NULL DEFAULT 1,
    ADD COLUMN acknowledged_at timestamptz,
    ADD COLUMN next_attempt_at timestamptz DEFAULT clock_timestamp(),
    ADD COLUMN deliver_before timestamptz NOT NULL DEFAULT clock_timestamp()+interval '24 hours',
    ADD CHECK (delivery_status IN ('PENDING','FAILED','DELIVERED')),
    ADD CHECK (attempt BETWEEN 0 AND 3),
    ADD UNIQUE (tenant_id,resource_ref,revision,channel);

CREATE INDEX notification_page ON customer_notifications(tenant_id,owner,created_at DESC,id DESC);
CREATE INDEX notification_due ON customer_notifications(tenant_id,next_attempt_at,id)
    WHERE next_attempt_at IS NOT NULL;

CREATE TABLE notification_deliveries (
    tenant_id uuid NOT NULL,
    notification_id uuid NOT NULL,
    delivered_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(tenant_id,notification_id),
    FOREIGN KEY(tenant_id,notification_id) REFERENCES customer_notifications
);
ALTER TABLE notification_deliveries ENABLE ROW LEVEL SECURITY;
ALTER TABLE notification_deliveries FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON notification_deliveries
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE VIEW wallet_notifications WITH (security_barrier=true) AS
SELECT tenant_id,owner,id,version,delivery_status AS status,template AS template_key,
       acknowledged_at,created_at
FROM customer_notifications
WHERE tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid
  AND owner=nullif(current_setting('app.user_id',true),'')::uuid
  AND channel='IN_APP'
  AND nullif(current_setting('app.valid_until',true),'')::timestamptz>clock_timestamp();
GRANT SELECT ON wallet_notifications TO sentinel_wallet;

CREATE FUNCTION notification_event() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    stamp timestamptz:=clock_timestamp();
    aid uuid:=gen_random_uuid();
    trace text:=replace(aid::text,'-','');
    verb text:=CASE WHEN TG_OP='INSERT' THEN 'enqueue'
        WHEN NEW.acknowledged_at IS DISTINCT FROM OLD.acknowledged_at THEN 'ack'
        WHEN NEW.delivery_status='PENDING' THEN 'retry'
        WHEN NEW.delivery_status='DELIVERED' THEN 'deliver' ELSE 'fail' END;
BEGIN
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
    VALUES(NEW.tenant_id,aid,CASE WHEN verb='ack' THEN NEW.owner ELSE md5(session_user::text)::uuid END,
        'notification.'||verb,NEW.id,
        CASE WHEN TG_OP='UPDATE' THEN contract_digest(jsonb_build_array(OLD.version,OLD.delivery_status,
            OLD.attempt,OLD.acknowledged_at IS NOT NULL)) END,
        contract_digest(jsonb_build_array(NEW.version,NEW.delivery_status,NEW.attempt,NEW.acknowledged_at IS NOT NULL)),
        trace,stamp,'OPERATIONAL');
    INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
        event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
    VALUES(NEW.tenant_id,'/sentinel/core','notification',NEW.id,NEW.version,
        CASE WHEN TG_OP='INSERT' THEN 'notifications.requested.v1' ELSE 'notifications.status.v1' END,1,
        format('["%s","%s"]',NEW.tenant_id,NEW.id),aid,NEW.resource_ref,trace,
        jsonb_build_object('resource_ref',NEW.resource_ref,'status',NEW.delivery_status),stamp,stamp);
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION notification_event() FROM PUBLIC;
CREATE TRIGGER notification_event AFTER INSERT OR UPDATE OF version ON customer_notifications
    FOR EACH ROW EXECUTE FUNCTION notification_event();

CREATE FUNCTION notify_transfer() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    INSERT INTO customer_notifications(tenant_id,id,owner,resource_ref,revision,channel,
        delivery_status,template,locale,attempt,dedup_key,created_at,updated_at)
    VALUES(NEW.tenant_id,gen_random_uuid(),NEW.principal_id,NEW.id,NEW.state_version,'IN_APP',
        'PENDING',CASE WHEN NEW.state='ALLOW_READY' THEN 'TRANSFER_READY' ELSE 'TRANSFER_'||NEW.state END,
        'vi-VN',0,contract_digest(jsonb_build_array(NEW.tenant_id,NEW.id,NEW.state_version,'IN_APP')),
        clock_timestamp(),clock_timestamp())
    ON CONFLICT (tenant_id,resource_ref,revision,channel) DO NOTHING;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION notify_transfer() FROM PUBLIC;
CREATE TRIGGER notify_transfer AFTER UPDATE OF state ON transfer_intents
    FOR EACH ROW WHEN (OLD.state IS DISTINCT FROM NEW.state AND
        NEW.state IN ('HELD','ALLOW_READY','POSTED','EXPIRED','DENIED','CANCELLED'))
    EXECUTE FUNCTION notify_transfer();

CREATE FUNCTION wallet_notification_ack(nid uuid,expected bigint) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=nullif(current_setting('app.tenant_id',true),'')::uuid;
    u uuid:=nullif(current_setting('app.user_id',true),'')::uuid;
    row_notice customer_notifications%ROWTYPE;
BEGIN
    SELECT * INTO row_notice FROM customer_notifications
        WHERE tenant_id=t AND owner=u AND id=nid AND channel='IN_APP' FOR UPDATE;
    IF NOT coalesce(nullif(current_setting('app.valid_until',true),'')::timestamptz>clock_timestamp(),false)
        THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    IF expected IS DISTINCT FROM row_notice.version THEN RETURN 'VERSION_CONFLICT'; END IF;
    IF row_notice.acknowledged_at IS NOT NULL THEN RETURN 'STATE_CONFLICT'; END IF;
    UPDATE customer_notifications SET acknowledged_at=clock_timestamp(),version=version+1,
        updated_at=clock_timestamp() WHERE tenant_id=t AND id=nid;
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION wallet_notification_ack(uuid,bigint) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_notification_ack(uuid,bigint) TO sentinel_wallet;

-- A row lock is the delivery lease. The local provider receipt, status and events
-- commit together. An interrupted batch leaves no external effects to reconcile.
CREATE FUNCTION notification_dispatch(batch_size integer) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=nullif(current_setting('app.tenant_id',true),'')::uuid;
    n customer_notifications%ROWTYPE;
    processed integer:=0;
    delivered boolean;
    stamp timestamptz;
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_notify_'||t::text THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    IF batch_size IS NULL OR batch_size NOT BETWEEN 1 AND 100 THEN RAISE EXCEPTION 'MALFORMED_REQUEST'; END IF;
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    FOR n IN SELECT * FROM customer_notifications
        WHERE tenant_id=t AND channel='IN_APP' AND next_attempt_at<=statement_timestamp()
          AND delivery_status IN ('PENDING','FAILED') AND attempt<3
        ORDER BY next_attempt_at,id LIMIT batch_size FOR UPDATE SKIP LOCKED
    LOOP
        IF n.delivery_status='FAILED' THEN
            UPDATE customer_notifications SET delivery_status='PENDING',version=version+1,
                updated_at=clock_timestamp() WHERE tenant_id=t AND id=n.id;
        END IF;
        delivered:=false;
        PERFORM FROM users u JOIN role_grants g ON (g.tenant_id,g.user_id)=(u.tenant_id,u.id)
            WHERE u.tenant_id=t AND u.id=n.owner AND u.status='ACTIVE'
              AND g.role='CONSUMER' AND g.scope='WALLET' AND g.revoked_at IS NULL
              AND g.granted_at<=clock_timestamp() FOR SHARE OF u,g;
        IF FOUND AND clock_timestamp()<n.deliver_before THEN
            BEGIN
                INSERT INTO notification_deliveries(tenant_id,notification_id)
                    VALUES(t,n.id) ON CONFLICT DO NOTHING;
                delivered:=true;
            EXCEPTION WHEN raise_exception THEN
                IF SQLERRM <> 'DELIVERY_UNAVAILABLE' THEN RAISE; END IF;
            END;
        END IF;
        stamp:=clock_timestamp();
        UPDATE customer_notifications
        SET delivery_status=CASE WHEN delivered THEN 'DELIVERED' ELSE 'FAILED' END,
            attempt=attempt+1,version=version+1,updated_at=stamp,
            next_attempt_at=CASE WHEN NOT delivered AND attempt<2 AND deliver_before>stamp
                THEN least(deliver_before,stamp+interval '30 seconds'*(attempt+1)) END
        WHERE tenant_id=t AND id=n.id;
        processed:=processed+1;
    END LOOP;
    RETURN processed;
END $$;
REVOKE ALL ON FUNCTION notification_dispatch(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION notification_dispatch(integer) TO sentinel_notification;
