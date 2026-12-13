BEGIN;
SET LOCAL ROLE sentinel_core;
SET LOCAL app.tenant_id='00000000-0000-7000-8000-000000000001';
DO $$
DECLARE
    tenant uuid := current_setting('app.tenant_id');
    owner uuid := '00000000-0000-7000-8000-000000000003';
    report uuid := gen_random_uuid();
    first_case uuid := gen_random_uuid();
    second_case uuid := gen_random_uuid();
BEGIN
    INSERT INTO reports(tenant_id,id,reporter_id,report_type,status,version,dedup_key)
        VALUES(tenant,report,owner,'SCAM','RECEIVED',1,repeat('a',64));
    INSERT INTO cases(tenant_id,id,correlation_key,priority,status,version,sla_due_at)
        VALUES(tenant,first_case,'one',1,'OPEN',1,now()), (tenant,second_case,'two',1,'OPEN',1,now());
    INSERT INTO case_reports(tenant_id,id,case_id,report_id,source,revision,valid_from)
        VALUES(tenant,gen_random_uuid(),first_case,report,'test',1,now());
    BEGIN
        INSERT INTO case_reports(tenant_id,id,case_id,report_id,source,revision,valid_from)
            VALUES(tenant,gen_random_uuid(),first_case,report,'test',1,now());
        RAISE EXCEPTION 'duplicate association';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    UPDATE case_reports SET valid_to=clock_timestamp() WHERE report_id=report;
    INSERT INTO case_reports(tenant_id,id,case_id,report_id,source,revision,valid_from)
        VALUES(tenant,gen_random_uuid(),second_case,report,'correction',2,clock_timestamp());
    ASSERT (SELECT array_agg(case_id)=ARRAY[second_case] FROM case_reports WHERE report_id=report AND valid_to IS NULL);
    ASSERT (SELECT count(*)=2 FROM case_reports WHERE report_id=report);
END $$;
ROLLBACK;
