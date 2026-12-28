DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_investigator') THEN
        CREATE ROLE sentinel_investigator NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_investigator'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication)) THEN
        RAISE EXCEPTION 'unsafe investigator role';
    END IF;
END $$;

ALTER TABLE investigation_runs ADD COLUMN snapshot_hash sha256_hex;

CREATE TABLE investigation_run_leases (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    run_id uuid NOT NULL,
    worker_token uuid,
    lease_until timestamptz,
    heartbeat_at timestamptz,
    attempt smallint NOT NULL DEFAULT 0 CHECK (attempt BETWEEN 0 AND 3),
    fence_token bigint NOT NULL DEFAULT 0 CHECK (fence_token >= 0),
    status text NOT NULL DEFAULT 'QUEUED'
        CHECK (status IN ('QUEUED','RUNNING','COMPLETED','PARTIAL','ABSTAINED','FAILED',
                          'CANCELLED','TIMED_OUT','STALE')),
    last_checkpoint_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id,run_id),
    FOREIGN KEY (tenant_id,run_id) REFERENCES investigation_runs,
    CHECK ((status='RUNNING')=(worker_token IS NOT NULL AND lease_until IS NOT NULL)),
    CHECK (status<>'RUNNING' OR heartbeat_at IS NOT NULL)
);

CREATE TABLE investigation_checkpoints (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    run_id uuid NOT NULL,
    sequence bigint NOT NULL CHECK (sequence>0),
    stage text NOT NULL CHECK (stage IN ('SNAPSHOT_READY','PLANNED','RUNNING','VERIFYING')),
    snapshot_hash sha256_hex NOT NULL,
    source_refs jsonb NOT NULL,
    typed_output jsonb NOT NULL,
    input_hash sha256_hex NOT NULL,
    verified boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id,id),
    UNIQUE (tenant_id,run_id,sequence),
    UNIQUE (tenant_id,run_id,id),
    FOREIGN KEY (tenant_id,run_id) REFERENCES investigation_runs
);

ALTER TABLE investigation_run_leases
    ADD CONSTRAINT investigation_last_checkpoint_fk
    FOREIGN KEY (tenant_id,run_id,last_checkpoint_id)
        REFERENCES investigation_checkpoints(tenant_id,run_id,id);

CREATE TABLE investigation_tasks (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    run_id uuid NOT NULL,
    task text NOT NULL CHECK (length(task) BETWEEN 1 AND 128),
    input_hash sha256_hex NOT NULL,
    task_version text NOT NULL CHECK (length(task_version) BETWEEN 1 AND 128),
    status text NOT NULL CHECK (status IN ('COMPLETED','FAILED')),
    result_checkpoint_id uuid,
    fence_token bigint NOT NULL CHECK (fence_token>0),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id,id),
    UNIQUE (tenant_id,run_id,task,input_hash,task_version),
    FOREIGN KEY (tenant_id,run_id) REFERENCES investigation_runs,
    FOREIGN KEY (tenant_id,run_id,result_checkpoint_id)
        REFERENCES investigation_checkpoints(tenant_id,run_id,id)
);

CREATE INDEX investigation_lease_queue
    ON investigation_run_leases(tenant_id,status,updated_at,run_id);
CREATE INDEX investigation_checkpoint_run
    ON investigation_checkpoints(tenant_id,run_id,sequence);

ALTER TABLE investigation_run_leases ENABLE ROW LEVEL SECURITY;
ALTER TABLE investigation_run_leases FORCE ROW LEVEL SECURITY;
ALTER TABLE investigation_checkpoints ENABLE ROW LEVEL SECURITY;
ALTER TABLE investigation_checkpoints FORCE ROW LEVEL SECURITY;
ALTER TABLE investigation_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE investigation_tasks FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_scope ON investigation_run_leases
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
CREATE POLICY tenant_scope ON investigation_checkpoints
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
CREATE POLICY tenant_scope ON investigation_tasks
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE FUNCTION valid_investigation_checkpoint(
    expected_hash sha256_hex, actual_hash sha256_hex, refs jsonb, output jsonb
) RETURNS boolean LANGUAGE plpgsql IMMUTABLE SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    item jsonb;
BEGIN
    IF expected_hash IS DISTINCT FROM actual_hash OR octet_length(refs::text)>16384
        OR octet_length(output::text)>32768 OR jsonb_typeof(refs)<>'array'
        OR jsonb_typeof(output)<>'object' THEN RETURN false; END IF;
    IF output-ARRAY['claim_type','claim','epistemic_status','verification_status',
                    'recommended_action','unknowns']<>'{}'::jsonb THEN RETURN false; END IF;
    IF output ? 'claim_type' AND (jsonb_typeof(output->'claim_type')<>'string'
        OR output->>'claim_type' NOT IN ('EVIDENCE_BINDING_MISMATCH')) THEN RETURN false; END IF;
    IF output ? 'claim' AND (jsonb_typeof(output->'claim')<>'string'
        OR length(output->>'claim')>4096) THEN RETURN false; END IF;
    IF output ? 'epistemic_status' AND (jsonb_typeof(output->'epistemic_status')<>'string'
        OR output->>'epistemic_status' NOT IN ('OBSERVED')) THEN RETURN false; END IF;
    IF output ? 'verification_status' AND (jsonb_typeof(output->'verification_status')<>'string'
        OR output->>'verification_status' NOT IN
        ('PENDING','SUPPORTED','UNSUPPORTED','CONFLICTING','UNAVAILABLE','STALE')) THEN RETURN false; END IF;
    IF output ? 'recommended_action' AND (jsonb_typeof(output->'recommended_action')<>'string'
        OR output->>'recommended_action' NOT IN ('REQUEST_CLARIFICATION')) THEN RETURN false; END IF;
    IF output ? 'unknowns' AND (jsonb_typeof(output->'unknowns')<>'array'
        OR jsonb_array_length(output->'unknowns')>32) THEN RETURN false; END IF;
    IF output ? 'unknowns' THEN
        FOR item IN SELECT value FROM jsonb_array_elements(output->'unknowns') LOOP
            IF jsonb_typeof(item)<>'string' OR length(item #>> '{}') NOT BETWEEN 1 AND 512 THEN RETURN false; END IF;
        END LOOP;
    END IF;
    FOR item IN SELECT value FROM jsonb_array_elements(refs) LOOP
        IF jsonb_typeof(item)<>'object' OR item-ARRAY['source_id','revision','field']<>'{}'::jsonb
            OR jsonb_typeof(item->'source_id')<>'string' OR length(item->>'source_id') NOT BETWEEN 1 AND 256
            OR jsonb_typeof(item->'revision')<>'number' OR item->>'revision' !~ '^[0-9]+$'
            OR (item->>'revision')::numeric<1
            OR jsonb_typeof(item->'field')<>'string' OR length(item->>'field') NOT BETWEEN 1 AND 256 THEN
            RETURN false;
        END IF;
    END LOOP;
    RETURN true;
EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN
    RETURN false;
END $$;

CREATE FUNCTION investigation_claim(p_run uuid, p_worker uuid, p_lease_seconds integer)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    r investigation_run_leases%ROWTYPE;
    run_status text;
    stamp timestamptz := clock_timestamp();
BEGIN
    IF t IS NULL OR p_run IS NULL OR p_worker IS NULL OR p_lease_seconds NOT BETWEEN 1 AND 300 THEN
        RETURN '{"status":"MALFORMED_REQUEST"}';
    END IF;
    SELECT status INTO run_status FROM investigation_runs
        WHERE tenant_id=t AND id=p_run AND snapshot_hash IS NOT NULL FOR UPDATE;
    IF NOT FOUND THEN RETURN '{"status":"UNAVAILABLE"}'; END IF;
    IF run_status IN ('COMPLETED','PARTIAL','ABSTAINED','FAILED','CANCELLED','TIMED_OUT','STALE')
        THEN RETURN jsonb_build_object('status','TERMINAL','run_id',p_run,'state',run_status); END IF;
    INSERT INTO investigation_run_leases(tenant_id,run_id)
    VALUES(t,p_run)
    ON CONFLICT (tenant_id,run_id) DO NOTHING;
    SELECT * INTO r FROM investigation_run_leases
        WHERE tenant_id=t AND run_id=p_run FOR UPDATE;
    IF r.status IN ('COMPLETED','PARTIAL','ABSTAINED','FAILED','CANCELLED','TIMED_OUT','STALE')
        THEN RETURN jsonb_build_object('status','TERMINAL','run_id',p_run,'state',r.status); END IF;
    IF r.status='RUNNING' AND r.lease_until>stamp THEN RETURN jsonb_build_object('status','BUSY','run_id',p_run); END IF;
    IF r.attempt>=3 THEN
        UPDATE investigation_run_leases SET status='TIMED_OUT',worker_token=NULL,lease_until=NULL,
            heartbeat_at=stamp,updated_at=stamp WHERE tenant_id=t AND run_id=p_run;
        UPDATE investigation_runs SET status='TIMED_OUT',updated_at=stamp WHERE tenant_id=t AND id=p_run;
        RETURN jsonb_build_object('status','TIMED_OUT','run_id',p_run);
    END IF;
    UPDATE investigation_run_leases SET status='RUNNING',worker_token=p_worker,
        lease_until=stamp+make_interval(secs=>p_lease_seconds),heartbeat_at=stamp,
        attempt=attempt+1,fence_token=fence_token+1,updated_at=stamp
        WHERE tenant_id=t AND run_id=p_run
        RETURNING * INTO r;
    UPDATE investigation_runs SET status='RUNNING',updated_at=stamp WHERE tenant_id=t AND id=p_run;
    RETURN jsonb_build_object('status','RUNNING','run_id',p_run,'worker_token',r.worker_token,
        'fence_token',r.fence_token,'attempt',r.attempt,'last_checkpoint_id',r.last_checkpoint_id);
END $$;

CREATE FUNCTION investigation_heartbeat(p_run uuid, p_worker uuid, p_fence bigint, p_lease_seconds integer)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    stamp timestamptz := clock_timestamp();
BEGIN
    IF p_lease_seconds NOT BETWEEN 1 AND 300 THEN RETURN '{"status":"MALFORMED_REQUEST"}'; END IF;
    UPDATE investigation_run_leases SET lease_until=stamp+make_interval(secs=>p_lease_seconds),
        heartbeat_at=stamp,updated_at=stamp
        WHERE tenant_id=t AND run_id=p_run AND status='RUNNING' AND worker_token=p_worker
          AND fence_token=p_fence AND lease_until>stamp;
    IF NOT FOUND THEN RETURN '{"status":"STALE"}'; END IF;
    RETURN jsonb_build_object('status','RUNNING','run_id',p_run,'fence_token',p_fence);
END $$;

CREATE FUNCTION investigation_checkpoint(
    p_run uuid, p_worker uuid, p_fence bigint, p_task text, p_input_hash sha256_hex,
    p_task_version text, p_stage text, p_snapshot_hash sha256_hex, p_source_refs jsonb, p_output jsonb
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    l investigation_run_leases%ROWTYPE;
    prior investigation_tasks%ROWTYPE;
    seq bigint;
    checkpoint uuid;
BEGIN
    IF p_task IS NULL OR p_input_hash IS NULL OR p_snapshot_hash IS NULL OR p_source_refs IS NULL OR p_output IS NULL
        OR length(p_task) NOT BETWEEN 1 AND 128 OR p_task_version IS NULL
        OR length(p_task_version) NOT BETWEEN 1 AND 128 OR p_stage NOT IN
        ('SNAPSHOT_READY','PLANNED','RUNNING','VERIFYING')
        OR NOT valid_investigation_checkpoint(p_snapshot_hash,p_snapshot_hash,p_source_refs,p_output) THEN
        RETURN '{"status":"MALFORMED_REQUEST"}';
    END IF;
    SELECT * INTO l FROM investigation_run_leases WHERE tenant_id=t AND run_id=p_run FOR UPDATE;
    IF NOT FOUND OR l.status<>'RUNNING' OR l.worker_token IS DISTINCT FROM p_worker
        OR l.fence_token IS DISTINCT FROM p_fence OR l.lease_until<=clock_timestamp() THEN
        RETURN '{"status":"STALE"}';
    END IF;
    IF NOT EXISTS (SELECT FROM investigation_runs WHERE tenant_id=t AND id=p_run
                   AND snapshot_hash=p_snapshot_hash) THEN RETURN '{"status":"STALE"}'; END IF;
    SELECT * INTO prior FROM investigation_tasks WHERE tenant_id=t AND run_id=p_run
        AND task=p_task AND input_hash=p_input_hash AND task_version=p_task_version FOR UPDATE;
    IF FOUND AND prior.status='COMPLETED' THEN
        RETURN jsonb_build_object('status','IDEMPOTENT','checkpoint_id',prior.result_checkpoint_id);
    END IF;
    SELECT coalesce(max(sequence),0)+1 INTO seq FROM investigation_checkpoints
        WHERE tenant_id=t AND run_id=p_run;
    checkpoint:=gen_random_uuid();
    INSERT INTO investigation_checkpoints(tenant_id,id,run_id,sequence,stage,snapshot_hash,source_refs,typed_output,input_hash)
        VALUES(t,checkpoint,p_run,seq,p_stage,p_snapshot_hash,p_source_refs,p_output,p_input_hash);
    INSERT INTO investigation_tasks(tenant_id,id,run_id,task,input_hash,task_version,status,result_checkpoint_id,fence_token)
        VALUES(t,gen_random_uuid(),p_run,p_task,p_input_hash,p_task_version,'COMPLETED',checkpoint,p_fence);
    UPDATE investigation_run_leases SET last_checkpoint_id=checkpoint,heartbeat_at=clock_timestamp(),updated_at=clock_timestamp()
        WHERE tenant_id=t AND run_id=p_run;
    RETURN jsonb_build_object('status','CHECKPOINTED','checkpoint_id',checkpoint,'sequence',seq);
EXCEPTION WHEN unique_violation THEN
    SELECT result_checkpoint_id INTO checkpoint FROM investigation_tasks WHERE tenant_id=t AND run_id=p_run
        AND task=p_task AND input_hash=p_input_hash AND task_version=p_task_version;
    RETURN jsonb_build_object('status','IDEMPOTENT','checkpoint_id',checkpoint);
END $$;

CREATE FUNCTION investigation_finish(p_run uuid, p_worker uuid, p_fence bigint, p_status text)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    stamp timestamptz := clock_timestamp();
BEGIN
    IF p_status NOT IN ('COMPLETED','PARTIAL','ABSTAINED','FAILED','CANCELLED','TIMED_OUT','STALE') THEN
        RETURN '{"status":"MALFORMED_REQUEST"}';
    END IF;
    UPDATE investigation_run_leases SET status=p_status,worker_token=NULL,lease_until=NULL,
        heartbeat_at=stamp,updated_at=stamp
        WHERE tenant_id=t AND run_id=p_run AND status='RUNNING' AND worker_token=p_worker
          AND fence_token=p_fence AND lease_until>stamp;
    IF NOT FOUND THEN RETURN '{"status":"STALE"}'; END IF;
    UPDATE investigation_runs SET status=p_status,updated_at=stamp WHERE tenant_id=t AND id=p_run;
    RETURN jsonb_build_object('status',p_status,'run_id',p_run,'fence_token',p_fence);
END $$;

CREATE FUNCTION investigation_terminal_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status IN ('COMPLETED','PARTIAL','ABSTAINED','FAILED','CANCELLED','TIMED_OUT','STALE')
        AND NEW IS DISTINCT FROM OLD THEN RAISE EXCEPTION 'terminal investigation is immutable' USING ERRCODE='check_violation'; END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER investigation_terminal_guard BEFORE UPDATE ON investigation_run_leases
    FOR EACH ROW EXECUTE FUNCTION investigation_terminal_guard();

CREATE FUNCTION investigation_run_terminal_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.snapshot_hash IS NOT NULL AND NEW.snapshot_hash IS DISTINCT FROM OLD.snapshot_hash
        THEN RAISE EXCEPTION 'investigation snapshot is immutable' USING ERRCODE='check_violation'; END IF;
    IF OLD.status IN ('COMPLETED','PARTIAL','ABSTAINED','FAILED','CANCELLED','TIMED_OUT','STALE')
        AND NEW IS DISTINCT FROM OLD THEN RAISE EXCEPTION 'terminal investigation is immutable' USING ERRCODE='check_violation'; END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER investigation_run_terminal_guard BEFORE UPDATE ON investigation_runs
    FOR EACH ROW EXECUTE FUNCTION investigation_run_terminal_guard();

CREATE FUNCTION investigation_append_only_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'investigation history is append-only' USING ERRCODE='check_violation';
END $$;
CREATE TRIGGER investigation_checkpoint_append_only BEFORE UPDATE OR DELETE ON investigation_checkpoints
    FOR EACH ROW EXECUTE FUNCTION investigation_append_only_guard();
CREATE TRIGGER investigation_task_append_only BEFORE UPDATE OR DELETE ON investigation_tasks
    FOR EACH ROW EXECUTE FUNCTION investigation_append_only_guard();

REVOKE ALL ON investigation_run_leases,investigation_checkpoints,investigation_tasks FROM PUBLIC;
REVOKE INSERT,UPDATE,DELETE ON investigation_checkpoints,investigation_tasks FROM sentinel_core,sentinel_investigator;
REVOKE UPDATE ON investigation_runs FROM sentinel_core;
REVOKE ALL ON FUNCTION investigation_claim,investigation_heartbeat,investigation_checkpoint,investigation_finish FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO sentinel_investigator;
GRANT SELECT ON investigation_run_leases,investigation_checkpoints,investigation_tasks TO sentinel_investigator;
GRANT EXECUTE ON FUNCTION investigation_claim,investigation_heartbeat,investigation_checkpoint,investigation_finish
    TO sentinel_investigator;
