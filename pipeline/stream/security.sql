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
    NEW.resolved_at:=NULL;
    NEW.writer:=session_user;
    NEW.owner_team:='data-engineering';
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

CREATE TABLE IF NOT EXISTS stream.redrive_owners (
    login name PRIMARY KEY, tenant uuid NOT NULL REFERENCES public.tenants,
    team text NOT NULL, grant_id uuid NOT NULL UNIQUE DEFAULT gen_random_uuid()
);
CREATE TABLE IF NOT EXISTS stream.redrives (
    id uuid PRIMARY KEY, tenant uuid NOT NULL, writer name NOT NULL, ref text NOT NULL,
    source text NOT NULL,event_id uuid NOT NULL,pin text NOT NULL, partition_key text NOT NULL,
    approver name NOT NULL, grant_id uuid NOT NULL, approved_at timestamptz NOT NULL,
    dispatched_at timestamptz,relay name, confirmed_at timestamptz,
    superseded_at timestamptz
);
ALTER TABLE stream.redrives ADD COLUMN IF NOT EXISTS retry_of uuid UNIQUE REFERENCES stream.redrives(id);
CREATE UNIQUE INDEX IF NOT EXISTS active_redrive ON stream.redrives(tenant,writer,ref)
    WHERE superseded_at IS NULL;
REVOKE ALL ON stream.redrive_owners,stream.redrives FROM PUBLIC;

CREATE OR REPLACE FUNCTION stream.original_event(o public.outbox) RETURNS jsonb
LANGUAGE sql STABLE SET timezone='UTC' SET search_path=pg_catalog,pg_temp AS $$
    SELECT (to_jsonb(o)-ARRAY['partition_key','aggregate_type','published_at','created_at'])
        || jsonb_build_object('occurred_at',replace(to_jsonb(o)->>'occurred_at','+00:00','Z'),
            'available_at',replace(to_jsonb(o)->>'available_at','+00:00','Z'))
$$;
REVOKE ALL ON FUNCTION stream.original_event(public.outbox) FROM PUBLIC;

CREATE OR REPLACE FUNCTION stream.approve_redrive(t uuid,w name,r text,s text,e uuid,command_id uuid)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE owner_row stream.redrive_owners; old stream.redrives; fingerprint text; k text;
BEGIN
    PERFORM set_config('app.tenant_id',t::text,true);
    SELECT * INTO owner_row FROM stream.redrive_owners WHERE login=session_user AND tenant=t FOR SHARE;
    IF NOT FOUND OR EXISTS(SELECT FROM stream.principals WHERE worker=session_user)
       OR pg_has_role(session_user,'sentinel_replay','MEMBER') OR pg_has_role(session_user,'sentinel_relay','MEMBER')
       THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM stream.recovery_clear(t);
    SELECT * INTO old FROM stream.redrives WHERE id=command_id;
    IF FOUND THEN
        IF old.superseded_at IS NOT NULL OR (old.tenant,old.writer,old.ref,old.source,old.event_id,old.grant_id,old.approver)
            IS DISTINCT FROM (t,w,r,s,e,owner_row.grant_id,session_user) THEN RETURN 'CONFLICT'; END IF;
        RETURN 'APPROVED';
    END IF;
    SELECT * INTO old FROM stream.redrives WHERE (tenant,writer,ref)=(t,w,r) AND superseded_at IS NULL FOR UPDATE;
    IF FOUND AND (old.dispatched_at IS NOT NULL OR EXISTS(
        SELECT FROM stream.redrive_owners g WHERE g.tenant=t AND g.login=old.approver
            AND g.grant_id=old.grant_id AND g.team=owner_row.team)) THEN RETURN 'CONFLICT'; END IF;
    SELECT q.body_hash,o.partition_key INTO fingerprint,k FROM stream.dlq q
        JOIN outbox o ON (o.tenant_id,o.producer_source,o.event_id)=(t,s,e)
        WHERE q.scope='live' AND q.consumer_name='projection' AND q.writer=w AND q.ref=r
          AND q.tenant_at_capture=t AND q.owner_team=owner_row.team AND q.resolved_at IS NULL
          AND o.published_at IS NOT NULL AND o.available_at<=now()
          AND o.event_type IN ('account.ledger.changed.v1','payments.posted.v1')
          AND q.body_hash=contract_digest(stream.original_event(o));
    IF NOT FOUND THEN RETURN 'EVIDENCE_MISMATCH'; END IF;
    UPDATE stream.redrives SET superseded_at=clock_timestamp() WHERE id=old.id;
    INSERT INTO stream.redrives(id,tenant,writer,ref,source,event_id,pin,partition_key,approver,grant_id,approved_at)
        VALUES(command_id,t,w,r,s,e,fingerprint,k,session_user,owner_row.grant_id,clock_timestamp())
        ;
    RETURN 'APPROVED';
EXCEPTION WHEN unique_violation THEN RETURN 'CONFLICT';
END $$;
REVOKE ALL ON FUNCTION stream.approve_redrive FROM PUBLIC;

CREATE OR REPLACE FUNCTION stream.claim_redrive(command_id uuid)
RETURNS TABLE(envelope jsonb,route text,digest text) LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE t uuid; a stream.redrives;
BEGIN
    SELECT tenant INTO t FROM stream.principals WHERE worker=session_user AND scope='live' AND NOT projects FOR SHARE;
    IF t IS NULL OR current_setting('app.tenant_id',true)::uuid IS DISTINCT FROM t THEN
        RAISE EXCEPTION 'FORBIDDEN' USING ERRCODE='42501'; END IF;
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN' USING ERRCODE='42501'; END IF;
    PERFORM stream.recovery_clear(t);
    SELECT * INTO a FROM stream.redrives WHERE tenant=t AND id=command_id AND superseded_at IS NULL FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN' USING ERRCODE='42501'; END IF;
    IF a.dispatched_at IS NOT NULL THEN RETURN; END IF;
    PERFORM FROM stream.redrive_owners g JOIN stream.dlq q ON q.tenant_at_capture=g.tenant AND q.owner_team=g.team
        WHERE g.login=a.approver AND g.grant_id=a.grant_id AND g.tenant=t
          AND q.scope='live' AND q.consumer_name='projection' AND q.writer=a.writer AND q.ref=a.ref
          AND q.body_hash=a.pin AND q.resolved_at IS NULL FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN' USING ERRCODE='42501'; END IF;
    SELECT stream.original_event(o),o.partition_key,a.pin INTO envelope,route,digest FROM outbox o
        WHERE (o.tenant_id,o.producer_source,o.event_id)=(t,a.source,a.event_id)
          AND o.partition_key=a.partition_key AND o.published_at IS NOT NULL AND o.available_at<=now()
          AND contract_digest(stream.original_event(o))=a.pin FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'EVIDENCE_MISMATCH'; END IF;
    UPDATE stream.redrives SET dispatched_at=clock_timestamp(),relay=session_user WHERE id=a.id;
    RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION stream.claim_redrive FROM PUBLIC;
GRANT EXECUTE ON FUNCTION stream.claim_redrive TO sentinel_relay;

CREATE OR REPLACE FUNCTION stream.confirm_redrive(command_id uuid)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE t uuid; a stream.redrives;
BEGIN
    SELECT tenant INTO t FROM stream.principals WHERE worker=session_user AND scope='live' AND projects FOR SHARE;
    IF t IS NULL OR current_setting('app.tenant_id',true)::uuid IS DISTINCT FROM t THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM stream.recovery_clear(t);
    SELECT * INTO a FROM stream.redrives WHERE tenant=t AND id=command_id AND writer=session_user AND superseded_at IS NULL FOR UPDATE;
    IF NOT FOUND THEN RETURN 'FORBIDDEN'; END IF;
    IF a.confirmed_at IS NOT NULL THEN RETURN 'CONFIRMED'; END IF;
    IF a.dispatched_at IS NULL OR NOT EXISTS (
        SELECT FROM stream.inbox i WHERE i.scope='live' AND i.consumer_name='projection'
          AND (i.tenant,i.source,i.event_id)=(t::text,a.source,a.event_id::text)
          AND contract_digest(i.body)=a.pin AND i.topic=i.body->>'event_type'
          AND i.aggregate_id=i.body->>'aggregate_id' AND i.seq=(i.body->>'aggregate_version')::bigint
          AND (i.topic='payments.posted.v1' AND i.posting IS NULL AND i.delta IS NULL OR i.topic='account.ledger.changed.v1' AND
              (i.posting,i.delta)=(i.body#>>'{payload,posting_id}',(i.body#>>'{payload,net_delta_minor}')::bigint))
    ) THEN RETURN 'PENDING'; END IF;
    UPDATE stream.dlq SET resolved_at=clock_timestamp() WHERE tenant_at_capture=t AND writer=a.writer
        AND scope='live' AND consumer_name='projection' AND ref=a.ref AND body_hash=a.pin AND resolved_at IS NULL;
    IF NOT FOUND THEN RETURN 'CONFLICT'; END IF;
    UPDATE stream.redrives SET confirmed_at=clock_timestamp() WHERE id=a.id;
    RETURN 'CONFIRMED';
END $$;
REVOKE ALL ON FUNCTION stream.confirm_redrive FROM PUBLIC;
GRANT EXECUTE ON FUNCTION stream.confirm_redrive TO sentinel_replay;


CREATE OR REPLACE FUNCTION stream.approve_missing_delivery(t uuid,previous_id uuid,command_id uuid)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE prior stream.redrives; result text; g stream.redrive_owners;
BEGIN
    IF command_id IS NULL OR command_id=previous_id THEN RETURN 'CONFLICT'; END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    SELECT * INTO g FROM stream.redrive_owners WHERE login=session_user AND tenant=t FOR SHARE;
    IF NOT FOUND OR EXISTS(SELECT FROM stream.principals WHERE worker=session_user)
       OR pg_has_role(session_user,'sentinel_replay','MEMBER') OR pg_has_role(session_user,'sentinel_relay','MEMBER')
       THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM stream.recovery_clear(t);
    SELECT * INTO prior FROM stream.redrives WHERE tenant=t AND id=previous_id FOR UPDATE;
    IF NOT FOUND OR NOT EXISTS (
        SELECT FROM stream.dlq q WHERE q.tenant_at_capture=t AND q.owner_team=g.team
          AND q.scope='live' AND q.consumer_name='projection' AND q.writer=prior.writer
          AND q.ref=prior.ref AND q.body_hash=prior.pin
    ) THEN RETURN 'FORBIDDEN'; END IF;
    IF EXISTS (SELECT FROM stream.redrives WHERE tenant=t AND retry_of=previous_id AND id=command_id
        AND grant_id=g.grant_id AND approver=session_user AND superseded_at IS NULL) THEN RETURN 'APPROVED'; END IF;
    IF prior.dispatched_at IS NULL OR prior.superseded_at IS NOT NULL OR prior.confirmed_at IS NOT NULL
       OR EXISTS (SELECT FROM stream.redrives WHERE id=command_id)
       OR EXISTS (SELECT FROM stream.inbox WHERE tenant=t::text AND scope='live' AND consumer_name='projection'
          AND source=prior.source AND event_id=prior.event_id::text)
       THEN RETURN 'CONFLICT'; END IF;
    UPDATE stream.redrives SET superseded_at=clock_timestamp() WHERE id=previous_id;
    result:=stream.approve_redrive(t,prior.writer,prior.ref,prior.source,prior.event_id,command_id);
    IF result<>'APPROVED' THEN
        RAISE EXCEPTION 'RETRY_CONFLICT' USING ERRCODE='P0041';
    END IF;
    UPDATE stream.redrives SET retry_of=previous_id WHERE id=command_id;
    RETURN result;
EXCEPTION WHEN SQLSTATE 'P0041' THEN RETURN 'CONFLICT';
END $$;
REVOKE ALL ON FUNCTION stream.approve_missing_delivery FROM PUBLIC;
