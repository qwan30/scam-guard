CREATE TABLE IF NOT EXISTS stream.principals (
  worker name PRIMARY KEY,
  tenant uuid NOT NULL REFERENCES public.tenants(id),
  scope text NOT NULL CHECK (scope = 'live' OR scope ~ '^replay-[a-z0-9]{1,40}$'),
  projects boolean NOT NULL
);

ALTER TABLE stream.principals ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS worker_identity ON stream.principals;
CREATE POLICY worker_identity ON stream.principals
  FOR SELECT USING (worker = current_user);

ALTER VIEW stream.accounts SET (security_invoker=true);
ALTER TABLE stream.inbox ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS worker_inbox ON stream.inbox;
CREATE POLICY worker_inbox ON stream.inbox USING (EXISTS (
  SELECT 1 FROM stream.principals p
  WHERE p.worker = current_user AND p.projects AND p.scope = inbox.scope AND p.tenant::text = inbox.tenant
));
ALTER TABLE stream.dlq ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS worker_dlq ON stream.dlq;
CREATE POLICY worker_dlq ON stream.dlq USING (writer = current_user AND EXISTS (
  SELECT 1 FROM stream.principals p WHERE p.worker = current_user AND p.projects AND p.scope = dlq.scope
));

ALTER TABLE stream.replays ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS worker_replay ON stream.replays;
CREATE POLICY worker_replay ON stream.replays FOR SELECT USING (operator = current_user AND EXISTS (
  SELECT 1 FROM stream.principals p
  WHERE p.worker = current_user AND p.scope = replays.scope AND p.tenant = replays.tenant
));

DROP POLICY IF EXISTS stream_worker_tenant ON public.outbox;
CREATE POLICY stream_worker_tenant ON public.outbox AS RESTRICTIVE TO sentinel_relay,sentinel_replay
  USING (EXISTS (
    SELECT 1 FROM stream.principals p WHERE p.worker = current_user AND p.tenant = outbox.tenant_id
  ));

GRANT USAGE ON SCHEMA stream TO sentinel_relay,sentinel_replay;
GRANT SELECT ON stream.principals TO sentinel_relay,sentinel_replay;
GRANT SELECT ON stream.accounts,stream.replays TO sentinel_replay;
GRANT SELECT,INSERT ON stream.inbox,stream.dlq TO sentinel_replay;

CREATE OR REPLACE FUNCTION stream.reconcile_live(t uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,public,pg_temp SET timezone='UTC' AS $$
DECLARE result jsonb;
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_reconcile_'||t::text THEN
        RAISE EXCEPTION 'FORBIDDEN';
    END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    IF NOT EXISTS(SELECT FROM public.tenants WHERE id=t) THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    WITH financial AS (
        SELECT o.*,to_jsonb(o)-ARRAY['partition_key','aggregate_type','published_at','created_at'] envelope
        FROM public.outbox o WHERE tenant_id=t
            AND event_type IN ('account.ledger.changed.v1','payments.posted.v1')
    ), expected AS (
        SELECT producer_source,event_id::text,event_type,aggregate_id::text,aggregate_version,
            CASE WHEN event_type='account.ledger.changed.v1' THEN payload->>'posting_id' END posting,
            CASE WHEN event_type='account.ledger.changed.v1' THEN (payload->>'net_delta_minor')::bigint END delta,
            envelope || jsonb_build_object(
                'occurred_at',replace(envelope->>'occurred_at','+00:00','Z'),
                'available_at',replace(envelope->>'available_at','+00:00','Z')) body
        FROM financial
    ), actual AS (
        SELECT source,event_id,topic,aggregate_id,seq,posting,delta,body
        FROM stream.inbox WHERE tenant=t::text AND scope='live' AND consumer_name='projection'
            AND (topic IN ('account.ledger.changed.v1','payments.posted.v1') OR posting IS NOT NULL OR delta IS NOT NULL)
    ), ledger AS (
        SELECT e.account_id::text account_id,max(e.account_posting_seq) seq,
            sum(CASE WHEN e.direction=a.normal_side THEN e.amount_minor ELSE -e.amount_minor END) movement
        FROM public.ledger_entries e JOIN public.accounts a ON (a.tenant_id,a.id)=(e.tenant_id,e.account_id)
        WHERE e.tenant_id=t GROUP BY e.account_id
    ), projected AS (
        SELECT aggregate_id,high_water,ready,net_minor FROM stream.accounts
        WHERE tenant=t::text AND scope='live' AND consumer_name='projection'
    )
    SELECT jsonb_build_object('expected',(SELECT count(*) FROM expected),'observed',(SELECT count(*) FROM actual),
        'errors',jsonb_build_object(
            'unpublished',(SELECT count(*) FROM financial WHERE published_at IS NULL),
            'missing_inbox',(SELECT count(*) FROM (TABLE expected EXCEPT ALL TABLE actual) x),
            'extra_inbox',(SELECT count(*) FROM (TABLE actual EXCEPT ALL TABLE expected) x),
            'projection_mismatch',(SELECT count(*) FROM ledger l FULL JOIN projected p ON p.aggregate_id=l.account_id
                WHERE p.ready IS DISTINCT FROM true OR l.seq IS DISTINCT FROM p.high_water
                OR l.movement IS DISTINCT FROM p.net_minor))) INTO result;
    RETURN result;
END $$;
REVOKE ALL ON FUNCTION stream.reconcile_live(uuid) FROM PUBLIC;
GRANT USAGE ON SCHEMA stream TO sentinel_reconcile;
GRANT EXECUTE ON FUNCTION stream.reconcile_live(uuid) TO sentinel_reconcile;

CREATE OR REPLACE FUNCTION stream.capture_dlq_tenant() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    SELECT tenant INTO NEW.tenant_at_capture FROM stream.principals
      WHERE worker=session_user AND scope=NEW.scope AND projects;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN' USING ERRCODE='42501'; END IF;
    IF NEW.scope='live' AND NEW.consumer_name='projection' THEN
        PERFORM pg_advisory_xact_lock(hashtextextended('stream-recovery/'||NEW.tenant_at_capture::text,0));
    END IF;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION stream.capture_dlq_tenant() FROM PUBLIC;
CREATE OR REPLACE TRIGGER capture_dlq_tenant BEFORE INSERT ON stream.dlq
    FOR EACH ROW EXECUTE FUNCTION stream.capture_dlq_tenant();

CREATE OR REPLACE FUNCTION stream.can_repair() RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    SELECT coalesce((SELECT stream.recovery_clear(p.tenant) FROM stream.principals p
        WHERE p.worker=session_user AND p.scope='live' AND p.projects),false)
$$;
REVOKE ALL ON FUNCTION stream.can_repair() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION stream.can_repair() TO sentinel_replay;

CREATE OR REPLACE FUNCTION stream.missing_financial(batch_size integer)
RETURNS TABLE(source text, missing_id uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE t uuid;
BEGIN
    SELECT p.tenant INTO t FROM stream.principals p
    WHERE p.worker=session_user AND p.scope='live' AND NOT p.projects FOR SHARE;
    IF t IS NULL OR current_setting('app.tenant_id',true)::uuid IS DISTINCT FROM t
        THEN RAISE EXCEPTION 'FORBIDDEN' USING ERRCODE='42501'; END IF;
    IF NOT stream.recovery_clear(t) THEN
        RAISE EXCEPTION 'QUARANTINE_REVIEW_REQUIRED' USING ERRCODE='42501';
    END IF;
    IF batch_size IS NULL OR batch_size NOT BETWEEN 1 AND 512 THEN RAISE EXCEPTION 'BAD_BATCH'; END IF;
    PERFORM FROM public.tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN' USING ERRCODE='42501'; END IF;
    RETURN QUERY
        SELECT o.producer_source,o.event_id FROM public.outbox o
        WHERE o.tenant_id=t AND o.event_type IN ('account.ledger.changed.v1','payments.posted.v1')
          AND o.published_at IS NOT NULL AND o.available_at<=now()
          AND NOT EXISTS (
            SELECT FROM stream.inbox i WHERE i.scope='live' AND i.consumer_name='projection'
              AND i.tenant=t::text AND i.source=o.producer_source AND i.event_id=o.event_id::text)
        ORDER BY o.aggregate_id,o.aggregate_version,o.producer_source,o.event_id LIMIT batch_size;
END $$;
REVOKE ALL ON FUNCTION stream.missing_financial(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION stream.missing_financial(integer) TO sentinel_relay;
