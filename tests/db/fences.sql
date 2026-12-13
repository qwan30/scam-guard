BEGIN;
SET LOCAL ROLE sentinel_core;
SET LOCAL app.tenant_id='00000000-0000-7000-8000-000000000001';
DO $$
DECLARE
    tenant uuid := current_setting('app.tenant_id');
    owner uuid := '00000000-0000-7000-8000-000000000003';
    request uuid := gen_random_uuid();
    source uuid := gen_random_uuid();
BEGIN
    INSERT INTO idempotency_keys(tenant_id,principal_id,operation_scope,key_digest,request_hash,state,
        replay_until,lease_until,fence_token)
    VALUES(tenant,owner,'POST /transfers',repeat('a',64),repeat('b',64),'IN_PROGRESS',
        now()+interval '7 days',now()+interval '10 seconds',1);
    UPDATE idempotency_keys SET lease_until=clock_timestamp()+interval '30 seconds';
    UPDATE idempotency_keys SET state='DONE',response_ref=request,response_status=201,completed_at=now(),lease_until=NULL;
    ASSERT (SELECT replay_until=completed_at+interval '168 hours' FROM idempotency_keys);
    BEGIN
        UPDATE idempotency_keys SET key_digest=repeat('c',64);
        RAISE EXCEPTION 'mutable operation';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    BEGIN
        UPDATE idempotency_keys SET response_status=202;
        RAISE EXCEPTION 'mutable receipt';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    INSERT INTO idempotency_keys(tenant_id,principal_id,operation_scope,key_digest,request_hash,state,
        replay_until,lease_until,fence_token)
    VALUES(tenant,owner,'POST /transfers',repeat('d',64),repeat('e',64),'IN_PROGRESS',
        now()+interval '7 days',now()-interval '1 second',1);
    UPDATE idempotency_keys SET fence_token=2,lease_until=clock_timestamp()+interval '30 seconds'
        WHERE state='IN_PROGRESS';
    BEGIN
        UPDATE idempotency_keys SET state='DONE',response_status=201,response_ref=request,
            lease_until=NULL,fence_token=1 WHERE state='IN_PROGRESS';
        RAISE EXCEPTION 'lost lease committed';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    INSERT INTO deletion_requests(tenant_id,id,source_ref,source_revision,purpose,policy,policy_version,
        requested_at,effective_at,state,due_at,owner,unresolved_count,checkpoint,backup_expires_at,version)
    VALUES(tenant,request,source,1,'evidence','erase','1',now(),now(),'VERIFYING',now(),owner,0,'{}',now(),1);
    INSERT INTO deletion_journal(tenant_id,id,request_id,source_ref,source_revision,effective_at)
    VALUES(tenant,gen_random_uuid(),request,source,1,now());
    INSERT INTO deletion_impacts(tenant_id,id,request_id,artifact_type,artifact_ref,action,status,retry_count)
    VALUES(tenant,gen_random_uuid(),request,'object',source,'DELETE','FAILED',1);
    BEGIN
        UPDATE deletion_requests SET state='COMPLETED_ONLINE';
        RAISE EXCEPTION 'missing deletion';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    UPDATE deletion_impacts SET status='VERIFIED',verified_at=now(),evidence_ref=gen_random_uuid();
    UPDATE deletion_requests SET state='COMPLETED_ONLINE';
    UPDATE deletion_requests SET state='COMPLETED';
    BEGIN
        UPDATE deletion_impacts SET status='FAILED';
        RAISE EXCEPTION 'false completion';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
END $$;
ROLLBACK;
