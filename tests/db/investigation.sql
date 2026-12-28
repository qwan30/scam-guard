BEGIN;
SET LOCAL app.tenant_id='00000000-0000-7000-8000-000000000001';
SET LOCAL ROLE sentinel_core;
DO $$
DECLARE
    t uuid := '00000000-0000-7000-8000-000000000001';
    c uuid := '00000000-0000-7000-8000-000000000011';
    r uuid := '00000000-0000-7000-8000-000000000012';
    r2 uuid := '00000000-0000-7000-8000-000000000013';
BEGIN
    INSERT INTO cases(tenant_id,id,correlation_key,priority,status,version,sla_due_at)
    VALUES(t,c,'investigation-fence',1,'OPEN',1,clock_timestamp()+interval '1 hour');
    INSERT INTO investigation_runs(tenant_id,id,case_id,case_revision,cutoff,route,topology_version,
        model_version,prompt_version,tool_versions,status,budget_ref,verifier_status,role,version,snapshot_hash)
    VALUES(t,r,c,1,clock_timestamp(),'DETERMINISTIC','topology-v1','none','prompt-v1','{}','QUEUED',
        gen_random_uuid(),'PENDING','INVESTIGATOR',1,repeat('a',64));
    INSERT INTO investigation_runs(tenant_id,id,case_id,case_revision,cutoff,route,topology_version,
        model_version,prompt_version,tool_versions,status,budget_ref,verifier_status,role,version,snapshot_hash)
    VALUES(t,r2,c,1,clock_timestamp(),'DETERMINISTIC','topology-v1','none','prompt-v1','{}','QUEUED',
        gen_random_uuid(),'PENDING','INVESTIGATOR',1,repeat('a',64));
END $$;
SET LOCAL ROLE sentinel_investigator;
DO $$
DECLARE
    r uuid := '00000000-0000-7000-8000-000000000012';
    worker uuid := '00000000-0000-7000-8000-000000000021';
    other uuid := '00000000-0000-7000-8000-000000000022';
    claim jsonb;
    result jsonb;
    fence bigint;
    checkpoint uuid;
BEGIN
    claim:=investigation_claim(r,worker,30);
    ASSERT claim->>'status'='RUNNING', claim::text;
    fence:=(claim->>'fence_token')::bigint;
    ASSERT (investigation_claim(r,other,30)->>'status')='BUSY';
    ASSERT (investigation_heartbeat(r,other,fence,30)->>'status')='STALE';
    ASSERT (investigation_checkpoint(r,worker,fence,'binding',repeat('b',64),'task-v1','RUNNING',repeat('c',64),
        '[{"source_id":"binding","revision":2,"field":"recipient_ref"}]','{"claim_type":"EVIDENCE_BINDING_MISMATCH"}'::jsonb)->>'status')='STALE';
    result:=investigation_checkpoint(r,worker,fence,'binding',repeat('b',64),'task-v1','RUNNING',repeat('a',64),
        '[{"source_id":"binding","revision":2,"field":"recipient_ref"}]','{"claim_type":"EVIDENCE_BINDING_MISMATCH","verification_status":"PENDING"}'::jsonb);
    ASSERT result->>'status'='CHECKPOINTED', result::text;
    checkpoint:=(result->>'checkpoint_id')::uuid;
    ASSERT (investigation_checkpoint(r,worker,fence,'binding',repeat('b',64),'task-v1','RUNNING',repeat('a',64),
        '[{"source_id":"binding","revision":2,"field":"recipient_ref"}]','{"claim_type":"EVIDENCE_BINDING_MISMATCH"}'::jsonb)->>'status')='IDEMPOTENT';
    ASSERT (investigation_checkpoint(r,worker,fence,'bad',repeat('d',64),'task-v1','RUNNING',repeat('a',64),
        '[{"source_id":"binding","revision":1.5,"field":"recipient_ref"}]','{"unknowns":[1]}'::jsonb)->>'status')='MALFORMED_REQUEST';
    ASSERT (investigation_finish(r,other,fence,'FAILED')->>'status')='STALE';
    ASSERT (investigation_finish(r,worker,fence,'COMPLETED')->>'status')='COMPLETED';
    ASSERT (investigation_heartbeat(r,worker,fence,30)->>'status')='STALE';
    ASSERT (investigation_claim(r,other,30)->>'status')='TERMINAL';
    ASSERT (SELECT count(*)=1 FROM investigation_checkpoints WHERE id=checkpoint);
    claim:=investigation_claim('00000000-0000-7000-8000-000000000013',worker,1);
    ASSERT claim->>'status'='RUNNING' AND (claim->>'attempt')::int=1;
    PERFORM pg_sleep(1.1);
    claim:=investigation_claim('00000000-0000-7000-8000-000000000013',other,1);
    ASSERT claim->>'status'='RUNNING' AND (claim->>'attempt')::int=2;
    PERFORM pg_sleep(1.1);
    claim:=investigation_claim('00000000-0000-7000-8000-000000000013',worker,1);
    ASSERT claim->>'status'='RUNNING' AND (claim->>'attempt')::int=3;
    PERFORM pg_sleep(1.1);
    ASSERT (investigation_claim('00000000-0000-7000-8000-000000000013',other,1)->>'status')='TIMED_OUT';
END $$;
SET LOCAL app.tenant_id='00000000-0000-7000-8000-000000000002';
SET LOCAL ROLE sentinel_investigator;
DO $$
BEGIN
    ASSERT (SELECT count(*)=0 FROM investigation_run_leases
        WHERE run_id='00000000-0000-7000-8000-000000000012');
END $$;
SET LOCAL app.tenant_id='00000000-0000-7000-8000-000000000001';
SET LOCAL ROLE sentinel_core;
DO $$
BEGIN
    BEGIN
        UPDATE investigation_runs SET status='QUEUED'
            WHERE id='00000000-0000-7000-8000-000000000012';
        RAISE EXCEPTION 'terminal run mutated';
    EXCEPTION WHEN insufficient_privilege OR check_violation THEN NULL;
    END;
END $$;
ROLLBACK;
