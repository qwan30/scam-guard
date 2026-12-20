DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_observer') THEN
        CREATE ROLE sentinel_observer NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_observer'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_observer'::regrole) THEN
        RAISE EXCEPTION 'unsafe observer role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sentinel_observer;
REVOKE INSERT,UPDATE,DELETE ON reconciliation_runs,reconciliation_exceptions FROM sentinel_core;

CREATE FUNCTION record_observation(t uuid,run uuid,report jsonb) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    pin text:=encode(sha256(convert_to(report::text,'UTF8')),'hex');
    prior text;
    item jsonb;
    observed timestamptz:=(report->>'cutoff')::timestamptz;
    watermark timestamptz:=(report#>>'{provider,watermark}')::timestamptz;
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_observer_'||t::text THEN
        RAISE EXCEPTION 'FORBIDDEN';
    END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    IF (report->>'tenant_id') IS DISTINCT FROM t::text OR run IS NULL
       OR report->>'scope' IS DISTINCT FROM 'core_and_live_projection_and_provider'
       OR observed IS NULL OR observed>clock_timestamp() OR watermark IS NULL
       OR watermark NOT BETWEEN observed-interval '5 minutes' AND observed
       OR (report#>>'{provider,statement_sha256}') IS NULL
       OR report#>>'{provider,statement_sha256}' !~ '^[a-f0-9]{64}$'
       OR jsonb_typeof(report->'errors') IS DISTINCT FROM 'object'
       OR jsonb_typeof(report#>'{provider,exceptions}') IS DISTINCT FROM 'array'
       OR jsonb_array_length(report#>'{provider,exceptions}') IS DISTINCT FROM (report#>>'{errors,provider}')::int
       OR NOT EXISTS (SELECT FROM tenants WHERE id=t AND status='ACTIVE') THEN
        RAISE EXCEPTION 'INVALID_REPORT';
    END IF;
    INSERT INTO reconciliation_runs(tenant_id,id,cutoff,source_watermarks,totals,scope,state,version)
    VALUES(t,run,observed,jsonb_build_object('provider',watermark,'snapshot',report->>'snapshot',
           'statement_sha256',report#>>'{provider,statement_sha256}','digest',pin,'observer',session_user),
           report,'INTEGRATED_OBSERVATION','COMPLETED',1)
    ON CONFLICT(tenant_id,id) DO NOTHING;
    IF NOT FOUND THEN
        SELECT source_watermarks->>'digest' INTO prior FROM reconciliation_runs WHERE tenant_id=t AND id=run;
        IF prior IS DISTINCT FROM pin THEN RAISE EXCEPTION 'RUN_CONFLICT'; END IF;
        RETURN pin;
    END IF;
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
    RETURN pin;
END $$;
REVOKE ALL ON FUNCTION record_observation(uuid,uuid,jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION record_observation(uuid,uuid,jsonb) TO sentinel_observer;

CREATE FUNCTION read_observation(t uuid,run uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE prior reconciliation_runs%ROWTYPE;
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_observer_'||t::text THEN
        RAISE EXCEPTION 'FORBIDDEN';
    END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    IF NOT EXISTS (SELECT FROM tenants WHERE id=t AND status='ACTIVE') THEN
        RAISE EXCEPTION 'FORBIDDEN';
    END IF;
    SELECT * INTO prior FROM reconciliation_runs WHERE tenant_id=t AND id=run AND scope='INTEGRATED_OBSERVATION';
    IF NOT FOUND THEN RETURN NULL; END IF;
    IF prior.source_watermarks->>'digest' IS DISTINCT FROM encode(sha256(convert_to(prior.totals::text,'UTF8')),'hex') THEN
        RAISE EXCEPTION 'INVALID_REPORT';
    END IF;
    RETURN prior.totals || jsonb_build_object('observation',jsonb_build_object('id',run,'digest',prior.source_watermarks->>'digest'));
END $$;
REVOKE ALL ON FUNCTION read_observation(uuid,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION read_observation(uuid,uuid) TO sentinel_observer;
