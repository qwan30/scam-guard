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
