CREATE SCHEMA IF NOT EXISTS stream;
CREATE TABLE IF NOT EXISTS stream.inbox (
 scope text NOT NULL, consumer_name text NOT NULL, tenant text NOT NULL,
 source text NOT NULL, event_id text NOT NULL, topic text NOT NULL, aggregate_id text NOT NULL,
 seq bigint NOT NULL, posting text, delta bigint, body jsonb NOT NULL,
 PRIMARY KEY(scope,consumer_name,tenant,source,event_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS by_seq ON stream.inbox(scope,consumer_name,tenant,aggregate_id,seq)
 WHERE posting IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS by_posting ON stream.inbox(scope,consumer_name,tenant,aggregate_id,posting)
 WHERE posting IS NOT NULL;

CREATE OR REPLACE VIEW stream.accounts AS
 SELECT scope,consumer_name,tenant,aggregate_id,max(seq) AS high_water,
 count(*)=max(seq) AS ready, CASE WHEN count(*)=max(seq) THEN sum(delta) END AS net_minor
 FROM stream.inbox WHERE posting IS NOT NULL GROUP BY scope,consumer_name,tenant,aggregate_id;

CREATE TABLE IF NOT EXISTS stream.dlq (
 scope text, consumer_name text, ref text, reason text NOT NULL,
 owner_team text NOT NULL DEFAULT 'data-engineering', created_at timestamptz NOT NULL DEFAULT now(),
 writer name NOT NULL DEFAULT current_user,
 PRIMARY KEY(scope,consumer_name,ref,writer)
);
CREATE TABLE IF NOT EXISTS stream.replays (
 scope text PRIMARY KEY CHECK(scope ~ '^replay-[a-z0-9]{1,40}$'), operator name NOT NULL, tenant uuid NOT NULL
);

ALTER TABLE stream.dlq ADD COLUMN IF NOT EXISTS tenant_at_capture uuid;

ALTER TABLE stream.dlq ADD COLUMN IF NOT EXISTS body_hash text;
ALTER TABLE stream.dlq ADD COLUMN IF NOT EXISTS resolved_at timestamptz;
REVOKE INSERT ON stream.dlq FROM PUBLIC;

CREATE OR REPLACE FUNCTION stream.recovery_clear(t uuid) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    IF current_setting('transaction_isolation')<>'read committed' THEN
        RAISE EXCEPTION 'RECOVERY_REQUIRES_READ_COMMITTED';
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('stream-recovery/'||t::text,0));
    RETURN NOT EXISTS (SELECT FROM stream.dlq
        WHERE scope='live' AND consumer_name='projection' AND resolved_at IS NULL
          AND (tenant_at_capture IS NULL OR tenant_at_capture=t));
END $$;
REVOKE ALL ON FUNCTION stream.recovery_clear(uuid) FROM PUBLIC;

CREATE OR REPLACE FUNCTION stream.can_repair() RETURNS boolean
LANGUAGE sql SECURITY INVOKER SET search_path=pg_catalog,pg_temp AS $$
    SELECT stream.recovery_clear(NULL)
$$;
REVOKE ALL ON FUNCTION stream.can_repair() FROM PUBLIC;
