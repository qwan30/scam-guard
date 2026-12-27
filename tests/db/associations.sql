BEGIN;
DO $$
DECLARE
    relation text;
BEGIN
    FOREACH relation IN ARRAY ARRAY['reports','case_reports','risk_tags'] LOOP
        ASSERT NOT has_table_privilege('sentinel_core',relation,'INSERT,UPDATE');
    END LOOP;
END $$;
-- Fixture-only writes under existing tenant RLS. ROLLBACK also undoes these grants.
GRANT INSERT ON reports TO sentinel_core;
GRANT INSERT,UPDATE ON case_reports TO sentinel_core;
SET LOCAL ROLE sentinel_core;
SET LOCAL app.tenant_id='00000000-0000-7000-8000-000000000001';
DO $$
DECLARE
    tenant uuid := current_setting('app.tenant_id');
    owner uuid := '00000000-0000-7000-8000-000000000003';
    report uuid := gen_random_uuid();
    first_case uuid := gen_random_uuid();
    second_case uuid := gen_random_uuid();
    corrected_at timestamptz := now()+interval '1 second';
BEGIN
    ASSERT NOT EXISTS (
        SELECT FROM pg_attribute WHERE attrelid='reports'::regclass AND attname='case_id' AND NOT attisdropped
    );
    ASSERT NOT EXISTS (
        SELECT FROM pg_constraint WHERE conrelid='reports'::regclass AND confrelid='cases'::regclass AND contype='f'
    );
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
    UPDATE case_reports SET valid_to=corrected_at WHERE report_id=report;
    INSERT INTO case_reports(tenant_id,id,case_id,report_id,source,revision,valid_from)
        VALUES(tenant,gen_random_uuid(),second_case,report,'correction',2,corrected_at);
    ASSERT (
        SELECT array_agg(cr.case_id ORDER BY cut.at)=ARRAY[first_case,second_case]
           AND array_agg(cr.revision::bigint ORDER BY cut.at)=ARRAY[1,2]::bigint[]
        FROM (VALUES (now()),(corrected_at)) cut(at)
        JOIN case_reports cr ON cr.tenant_id=tenant AND cr.report_id=report
            AND cr.valid_from<=cut.at AND (cr.valid_to IS NULL OR cut.at<cr.valid_to)
    ), 'report membership cannot be rebuilt at correction boundary';
    ASSERT (SELECT array_agg(case_id)=ARRAY[second_case] FROM case_reports WHERE report_id=report AND valid_to IS NULL);
    ASSERT (SELECT count(*)=2 FROM case_reports WHERE report_id=report);
    RAISE NOTICE 'PASS RC-T09 report membership rebuilt from versioned junction before and at correction';
END $$;
ROLLBACK;
