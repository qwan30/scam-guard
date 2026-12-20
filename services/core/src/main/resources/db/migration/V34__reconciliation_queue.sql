CREATE TABLE reconciliation_sources (
    tenant_id uuid NOT NULL REFERENCES tenants,
    source_ref text NOT NULL CHECK (source_ref ~ '^[a-zA-Z0-9_-]{1,128}$'),
    cutoff timestamptz NOT NULL,
    report jsonb NOT NULL,
    digest sha256_hex NOT NULL,
    run_id uuid,
    PRIMARY KEY(tenant_id,source_ref),
    UNIQUE(tenant_id,run_id),
    UNIQUE(tenant_id,digest),
    FOREIGN KEY(tenant_id,run_id) REFERENCES reconciliation_runs
);
ALTER TABLE reconciliation_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE reconciliation_sources FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON reconciliation_sources
USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE FUNCTION stage_reconciliation(t uuid, ref text, report jsonb) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    pin text:=encode(sha256(convert_to(report::text,'UTF8')),'hex');
    observed timestamptz:=(report->>'cutoff')::timestamptz;
    watermark timestamptz:=(report#>>'{provider,watermark}')::timestamptz;
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_observer_'||t::text THEN
        RAISE EXCEPTION 'FORBIDDEN';
    END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    IF report->>'tenant_id' IS DISTINCT FROM t::text
       OR report->>'scope' IS DISTINCT FROM 'core_and_live_projection_and_provider'
       OR observed IS NULL OR observed>clock_timestamp() OR watermark IS NULL
       OR watermark NOT BETWEEN observed-interval '5 minutes' AND observed
       OR coalesce(report#>>'{provider,statement_sha256}','') !~ '^[a-f0-9]{64}$'
       OR jsonb_typeof(report->'errors') IS DISTINCT FROM 'object'
       OR jsonb_typeof(report#>'{provider,exceptions}') IS DISTINCT FROM 'array'
       OR jsonb_array_length(report#>'{provider,exceptions}') IS DISTINCT FROM (report#>>'{errors,provider}')::int
       OR NOT EXISTS (SELECT FROM tenants WHERE id=t AND status='ACTIVE') THEN
        RAISE EXCEPTION 'INVALID_REPORT';
    END IF;
    INSERT INTO reconciliation_sources(tenant_id,source_ref,cutoff,report,digest)
    VALUES(t,ref,observed,report,pin) ON CONFLICT DO NOTHING;
    IF NOT EXISTS (SELECT FROM reconciliation_sources WHERE tenant_id=t AND source_ref=ref AND digest=pin)
        THEN RAISE EXCEPTION 'SOURCE_CONFLICT'; END IF;
    RETURN pin;
END $$;
REVOKE ALL ON FUNCTION stage_reconciliation FROM PUBLIC;
GRANT EXECUTE ON FUNCTION stage_reconciliation TO sentinel_observer;

CREATE FUNCTION reconciliation_event(t uuid,r uuid,actor uuid,trace text,prior text,next_state text,v bigint)
RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE stamp timestamptz:=clock_timestamp(); aid uuid:=gen_random_uuid();
BEGIN
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
    VALUES(t,aid,actor,'RECONCILIATION_'||next_state,r,
        contract_digest(jsonb_build_array(prior,v-1)),contract_digest(jsonb_build_array(next_state,v)),trace,stamp,'FINANCIAL');
    INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
        event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
    VALUES(t,'/sentinel/core','reconciliation_run',r,v,'reconciliation_run.status.v1',1,
        format('["%s","%s"]',t,r),aid,r,trace,jsonb_build_object('resource_ref',r,'status',next_state),stamp,stamp);
END $$;
REVOKE ALL ON FUNCTION reconciliation_event FROM PUBLIC;

CREATE FUNCTION enqueue_reconciliation(sid uuid,expiry timestamptz,r uuid,ref text,asof timestamptz,trace text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    code text:=reconciliation_authorize(sid,expiry);
    src reconciliation_sources%ROWTYPE;
BEGIN
    IF code<>'OK' THEN RETURN code; END IF;
    SELECT * INTO src FROM reconciliation_sources WHERE tenant_id=t AND source_ref=ref FOR UPDATE;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    IF src.run_id IS NOT NULL OR src.cutoff IS DISTINCT FROM asof THEN RETURN 'STATE_CONFLICT'; END IF;
    INSERT INTO reconciliation_runs(tenant_id,id,cutoff,source_watermarks,totals,scope,state,version)
    VALUES(t,r,asof,jsonb_build_object('source_ref',ref,'source_digest',src.digest,'trace',trace,'requested_by',u),
           '{}','ADMIN_INTEGRATED','QUEUED',1);
    UPDATE reconciliation_sources SET run_id=r WHERE tenant_id=t AND source_ref=ref;
    PERFORM reconciliation_event(t,r,u,trace,'-','QUEUED',1);
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION enqueue_reconciliation FROM PUBLIC;
GRANT EXECUTE ON FUNCTION enqueue_reconciliation TO sentinel_wallet;

CREATE FUNCTION process_reconciliation(t uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    job reconciliation_runs%ROWTYPE;
    run uuid;
    report jsonb;
    item jsonb;
    worker uuid:=md5(session_user::text)::uuid;
    trace text;
    outcome text:='COMPLETED';
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_observer_'||t::text THEN
        RAISE EXCEPTION 'FORBIDDEN';
    END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    SELECT * INTO job FROM reconciliation_runs WHERE tenant_id=t AND scope='ADMIN_INTEGRATED' AND state='QUEUED'
        ORDER BY created_at,id LIMIT 1 FOR UPDATE SKIP LOCKED;
    IF NOT FOUND THEN RETURN NULL; END IF;
    run:=job.id;
    trace:=job.source_watermarks->>'trace';
    UPDATE reconciliation_runs SET state='RUNNING',version=version+1,updated_at=clock_timestamp()
        WHERE tenant_id=t AND id=run;
    PERFORM reconciliation_event(t,run,worker,trace,'QUEUED','RUNNING',job.version+1);
    BEGIN
        SELECT s.report INTO report FROM reconciliation_sources s
        WHERE s.tenant_id=t AND s.run_id=run AND s.cutoff=job.cutoff
          AND s.source_ref=job.source_watermarks->>'source_ref'
          AND s.digest=job.source_watermarks->>'source_digest'
          AND s.digest=encode(sha256(convert_to(s.report::text,'UTF8')),'hex');
        IF NOT FOUND THEN RAISE EXCEPTION 'INVALID_SOURCE'; END IF;
        FOR item IN SELECT value FROM jsonb_array_elements(report#>'{provider,exceptions}') LOOP
            IF item->>'reason' IS NULL OR item->>'reason' NOT IN
               ('AFTER_WATERMARK','NOT_FOUND','DETAIL_MISMATCH','UNKNOWN','FAILED','PROVIDER_ONLY')
               OR item->>'reference' IS NULL THEN RAISE EXCEPTION 'INVALID_EXCEPTION'; END IF;
            INSERT INTO reconciliation_exceptions(tenant_id,id,run_id,posting_id,provider_reference,difference_type,state,version)
            VALUES(t,gen_random_uuid(),run,CASE WHEN item->>'reason'<>'PROVIDER_ONLY' THEN (item->>'reference')::uuid END,
                   (item->>'reference')::uuid::text,item->>'reason','OPEN',1);
        END LOOP;
        INSERT INTO reconciliation_exceptions(tenant_id,id,run_id,difference_type,state,version)
        SELECT t,gen_random_uuid(),run,upper(key),'OPEN',1 FROM jsonb_each_text(report->'errors')
        WHERE key<>'provider' AND value::bigint>0;
    EXCEPTION WHEN raise_exception OR integrity_constraint_violation OR data_exception THEN
        outcome:='FAILED';
        report:='{}';
    END;
    UPDATE reconciliation_runs SET state=outcome,version=version+1,totals=report,updated_at=clock_timestamp()
        WHERE tenant_id=t AND id=run;
    PERFORM reconciliation_event(t,run,worker,trace,'RUNNING',outcome,job.version+2);
    RETURN jsonb_build_object('id',run,'status',outcome,'version',job.version+2);
END $$;
REVOKE ALL ON FUNCTION process_reconciliation FROM PUBLIC;
GRANT EXECUTE ON FUNCTION process_reconciliation TO sentinel_observer;
