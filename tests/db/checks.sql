DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='r' AND relname <> 'flyway_schema_history'
               AND NOT (relrowsecurity AND relforcerowsecurity)) THEN
        RAISE EXCEPTION 'missing forced RLS';
    END IF;
    IF EXISTS (SELECT FROM pg_constraint c JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=c.conkey[1]
               WHERE c.connamespace='public'::regnamespace AND c.contype IN ('p','u','f')
                 AND c.conrelid NOT IN ('tenants'::regclass,'flyway_schema_history'::regclass)
                 AND a.attname <> 'tenant_id') THEN
        RAISE EXCEPTION 'unscoped key';
    END IF;
END
$$;

SET ROLE sentinel_core;
BEGIN;
SET LOCAL app.tenant_id='00000000-0000-7000-8000-000000000001';
DO $$
DECLARE
    tenant uuid := current_setting('app.tenant_id');
    other uuid := '00000000-0000-7000-8000-000000000002';
    owner uuid := '00000000-0000-7000-8000-000000000003';
    wallet uuid := '00000000-0000-7000-8000-000000000004';
    contra uuid := gen_random_uuid();
    recipient uuid := gen_random_uuid();
    item uuid;
    earlier uuid;
    later uuid;
    operation uuid := gen_random_uuid();
    first_post uuid := gen_random_uuid();
BEGIN
    ASSERT (SELECT count(*)=1 AND min(external_subject)='alpha' FROM users);
    ASSERT (SELECT count(*)=1 AND min(materialized_balance_minor)=0 FROM account_balance_snapshots);
    UPDATE users SET status='DENIED' WHERE tenant_id=other;
    ASSERT NOT FOUND;
    BEGIN
        INSERT INTO users(tenant_id,id,external_subject,status) VALUES(other,gen_random_uuid(),'wrong','ACTIVE');
        RAISE EXCEPTION 'cross-tenant write';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    INSERT INTO recipients(tenant_id,id,owner_id,destination_ref) VALUES(tenant,recipient,owner,'other-wallet');
    FOR item IN SELECT gen_random_uuid() FROM generate_series(1,3) LOOP
        INSERT INTO transfer_intents(tenant_id,id,payer_account_id,recipient_ref,principal_id,amount_minor,
                                     currency,intent_hash,state,expires_at,client_reference)
        VALUES(tenant,item,wallet,recipient,owner,1,'VND',repeat('a',64),'CREATED',now()+interval '1 hour',item);
    END LOOP;
    SELECT id INTO later FROM transfer_intents ORDER BY created_at DESC,id DESC LIMIT 1;
    SELECT id INTO earlier FROM transfer_intents WHERE (created_at,id) < (now(),later)
        ORDER BY created_at DESC,id DESC LIMIT 1;
    ASSERT earlier < later AND (SELECT count(*)=1 FROM transfer_intents WHERE (created_at,id) < (now(),earlier));
    BEGIN
        UPDATE transfer_intents SET amount_minor=999;
        RAISE EXCEPTION 'mutable intent';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    BEGIN
        UPDATE transfer_intents SET state='POSTED',state_version=state_version+1;
        RAISE EXCEPTION 'unbacked posting';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO risk_decisions(tenant_id,id,intent_id,intent_version,intent_hash,schema_version,action,
            operational_status,policy_version,evaluated_at,expires_at,decision_envelope_hash,envelope)
        VALUES(tenant,gen_random_uuid(),later,1,repeat('a',64),1,'ALLOW','RETRY_REQUIRED','p1',
               now(),now()+interval '1 hour',repeat('b',64),'{}');
        RAISE EXCEPTION 'bad decision';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    INSERT INTO accounts(tenant_id,id,pseudonymous_ref,currency,account_type,normal_side,status)
        VALUES(tenant,contra,'funding','VND','FUNDING_CONTRA','DEBIT','ACTIVE');
    ASSERT NOT has_function_privilege(current_user, 'post_journal'::regproc, 'execute');
    RESET ROLE;
    PERFORM post_journal(first_post,'FUNDING',operation,contra,wallet,100,'VND','test');
    ASSERT (SELECT materialized_balance_minor=100 FROM account_balance_snapshots WHERE tenant_id=tenant AND account_id=wallet);
    BEGIN
        PERFORM post_journal(gen_random_uuid(),'FUNDING',operation,contra,wallet,100,'VND','duplicate');
        RAISE EXCEPTION 'duplicate posting';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    BEGIN
        PERFORM post_journal(gen_random_uuid(),'FUNDING',gen_random_uuid(),contra,gen_random_uuid(),1,'VND','missing');
        RAISE EXCEPTION 'unbalanced posting';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    PERFORM post_journal(gen_random_uuid(),'COMPENSATION',gen_random_uuid(),wallet,contra,100,'VND','reverse',first_post);
    SET ROLE sentinel_core;
    ASSERT (SELECT count(*)=6 FROM outbox);
    ASSERT (SELECT count(*)=2 FROM account_balance_snapshots WHERE materialized_balance_minor=0 AND as_of_posting_seq=2);
    BEGIN
        UPDATE account_balance_snapshots SET materialized_balance_minor=99;
        RAISE EXCEPTION 'direct snapshot write';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    BEGIN
        DELETE FROM ledger_entries;
        RAISE EXCEPTION 'mutable ledger';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,trace_id,at,retention_class,purge_after)
    VALUES(tenant,gen_random_uuid(),owner,'READ',wallet,'test',now()-interval '91 days','NONFINANCIAL',now());
    BEGIN
        DELETE FROM audit_log;
        RAISE EXCEPTION 'mutable audit';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
END
$$;
COMMIT;
DO $$ BEGIN ASSERT NOT EXISTS (SELECT FROM users); END $$;
BEGIN;
SET LOCAL app.tenant_id='00000000-0000-7000-8000-000000000002';
DO $$
BEGIN
    ASSERT (SELECT count(*)=1 AND min(external_subject)='beta' AND min(status)='ACTIVE' FROM users);
    ASSERT NOT EXISTS (SELECT FROM ledger_entries);
    BEGIN
        INSERT INTO case_intents(tenant_id,id,case_id,intent_id,role,linked_reason,linked_at,active)
        VALUES(current_setting('app.tenant_id')::uuid,gen_random_uuid(),gen_random_uuid(),gen_random_uuid(),'HOLD_REVIEW','reason',now(),true);
        RAISE EXCEPTION 'dangling reference';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
END
$$;
COMMIT;
RESET ROLE;
BEGIN;
SET LOCAL app.tenant_id='00000000-0000-7000-8000-000000000001';
SELECT id AS audit_id FROM audit_log LIMIT 1 \gset
SET LOCAL ROLE sentinel_retention;
SELECT purge_audit(:'audit_id',gen_random_uuid());
COMMIT;
