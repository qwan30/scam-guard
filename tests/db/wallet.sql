DO $$
BEGIN
    ASSERT EXISTS (SELECT FROM pg_indexes WHERE schemaname='public' AND indexname='transfer_owner_lookup');
END
$$;

BEGIN;
DO $$
DECLARE
    t uuid := gen_random_uuid();
    payer uuid := gen_random_uuid();
    payee uuid := gen_random_uuid();
    debit uuid := gen_random_uuid();
    credit uuid := gen_random_uuid();
    funding uuid := gen_random_uuid();
    recipient uuid := gen_random_uuid();
    transfer uuid := gen_random_uuid();
    decision uuid := gen_random_uuid();
    completion uuid := gen_random_uuid();
    receipt uuid;
    expiry timestamptz := now()+interval '2 minutes';
    facts jsonb;
    epochs jsonb;
    envelope jsonb;
    nonce text := repeat('a',64);
BEGIN
    PERFORM set_config('app.tenant_id', t::text, true);
    PERFORM set_config('app.user_id', payer::text, true);
    PERFORM set_config('app.valid_until', expiry::text, true);
    INSERT INTO tenants(id,slug,status,config_version) VALUES (t,t,'ACTIVE',1);
    INSERT INTO users(tenant_id,id,external_subject,status) VALUES (t,payer,'payer','ACTIVE'),(t,payee,'payee','ACTIVE');
    INSERT INTO role_grants(tenant_id,id,user_id,role,scope,granted_at)
        VALUES (t,gen_random_uuid(),payer,'CONSUMER','WALLET',now());
    INSERT INTO accounts(tenant_id,id,owner_id,pseudonymous_ref,currency,account_type,normal_side,status)
        VALUES (t,debit,payer,debit,'VND','WALLET','CREDIT','ACTIVE'),
               (t,credit,payee,credit,'VND','WALLET','CREDIT','ACTIVE'),
               (t,funding,NULL,funding,'VND','FUNDING_CONTRA','DEBIT','ACTIVE');
    INSERT INTO recipients(tenant_id,id,owner_id,destination_ref) VALUES (t,recipient,payer,credit);
    INSERT INTO authority_epochs(tenant_id,id,resource_type,resource_id,resource_version,epoch,scope,sandbox_signal)
        VALUES (t,gen_random_uuid(),'POLICY','sandbox',1,1,'PAYMENT','MISSING'),
               (t,gen_random_uuid(),'RECIPIENT',recipient,1,1,'PAYMENT','NEW_RECIPIENT');
    SET LOCAL ROLE sentinel_wallet;
    ASSERT NOT has_function_privilege(current_user,'post_journal'::regproc,'execute');
    ASSERT NOT has_function_privilege(current_user,'persist_wallet_decision'::regproc,'execute');
    ASSERT NOT has_function_privilege(current_user,'persist_decision'::regproc,'execute');
    ASSERT NOT has_any_column_privilege(current_user,'accounts','UPDATE');
    ASSERT NOT has_any_column_privilege(current_user,'authority_epochs','UPDATE');
    ASSERT NOT has_any_column_privilege(current_user,'ledger_postings','INSERT');
    ASSERT NOT has_any_column_privilege(current_user,'payment_authorizations','INSERT');
    facts := jsonb_build_object('tenant_id',t,'intent_id',transfer,'intent_version',1,'payer_account_id',debit,
        'recipient_id',recipient,'amount_minor',42,'currency','VND','destination_owner_epoch',1,'evidence_revisions','[]'::jsonb);
    epochs := jsonb_build_array(jsonb_build_object('resource_type','POLICY','resource_id','sandbox','epoch',1),
                              jsonb_build_object('resource_type','RECIPIENT','resource_id',recipient,'epoch',1));
    PERFORM wallet_lock_plan(transfer,recipient);
    INSERT INTO transfer_intents(tenant_id,id,payer_account_id,recipient_ref,principal_id,amount_minor,
        currency,intent_hash,state,expires_at,client_reference)
    VALUES (t,transfer,debit,recipient,payer,42,'VND',contract_digest(facts),'CREATED',expiry,transfer);
    UPDATE transfer_intents SET state='EVALUATING',state_version=2 WHERE id=transfer;
    envelope := jsonb_build_object('schema_version',1,'tenant_id',t,'decision_id',decision,
        'intent_id',transfer,'intent_version',1,'intent_hash',contract_digest(facts),'action','WARN',
        'operational_status','OK','risk_assessment',NULL,'feature_snapshot_id',NULL,'model_version',NULL,
        'policy_version','sandbox-v1','fallback_rule_id',NULL,'reason_instance_ids','[]'::jsonb,
        'required_controls',jsonb_build_array(
            jsonb_build_object('type','NORMAL_CONFIRM','expires_at',expiry,'reason_instance_ids','[]'::jsonb),
            jsonb_build_object('type','WARN_ACK','expires_at',expiry,'reason_instance_ids','[]'::jsonb)),
        'review_scope',NULL,'authority_epochs',epochs,'evaluated_at',now(),'expires_at',expiry,
        'allowed_next_actions','["WARN_ACK"]'::jsonb,'supersedes',NULL);
    envelope := envelope || jsonb_build_object('decision_envelope_hash',contract_digest(envelope));
    BEGIN
        PERFORM wallet_decide(envelope || '{"action":"ALLOW"}'::jsonb,'{}'::jsonb);
        RAISE EXCEPTION 'weaker decision accepted';
    EXCEPTION WHEN raise_exception THEN ASSERT SQLERRM='REEVALUATION_REQUIRED',SQLERRM;
    END;
    BEGIN
        PERFORM wallet_decide(envelope || '{"action":"DENY"}'::jsonb,'{"deny_supported":true}'::jsonb);
        RAISE EXCEPTION 'unsupported denial accepted';
    EXCEPTION WHEN raise_exception THEN ASSERT SQLERRM='REEVALUATION_REQUIRED',SQLERRM;
    END;
    PERFORM wallet_decide(envelope,jsonb_build_object('facts',facts,'decision',decision,'prior',NULL,'now',now(),
        'deadline',expiry,'policy','sandbox-v1','epochs',epochs,'reasons','[]'::jsonb,'snapshot',NULL,'model',NULL));
    UPDATE transfer_intents SET state='WARN_PENDING',state_version=3,current_decision_id=decision WHERE id=transfer;
    BEGIN
        PERFORM wallet_post(transfer,decision,1,3,nonce,'[]','test');
        RAISE EXCEPTION 'missing acknowledgment accepted';
    EXCEPTION WHEN raise_exception THEN ASSERT SQLERRM='CONTROL_INCOMPLETE',SQLERRM;
    END;
    INSERT INTO interventions(tenant_id,id,decision_id,action,state,nonce_hash,due_at,completed_at,outcome,actor)
        VALUES (t,completion,decision,'WARN_ACK','COMPLETED',repeat('b',64),expiry,clock_timestamp(),'SUCCESS',payer);
    BEGIN
        PERFORM wallet_post(transfer,decision,1,3,nonce,jsonb_build_array(completion),'test');
        RAISE EXCEPTION 'overdraft accepted';
    EXCEPTION WHEN OTHERS THEN ASSERT SQLERRM='INSUFFICIENT_FUNDS',SQLERRM;
    END;
    ASSERT NOT EXISTS (SELECT FROM payment_authorizations);
    ASSERT NOT EXISTS (SELECT FROM ledger_postings);
    RESET ROLE;
    PERFORM post_journal(gen_random_uuid(),'FUNDING',gen_random_uuid(),funding,debit,100,'VND','test');
    BEGIN
        UPDATE authority_epochs SET epoch=2 WHERE tenant_id=t AND resource_type='RECIPIENT';
        SET LOCAL ROLE sentinel_wallet;
        PERFORM wallet_post(transfer,decision,1,3,nonce,jsonb_build_array(completion),'test');
        RAISE EXCEPTION 'stale authority accepted';
    EXCEPTION WHEN raise_exception THEN ASSERT SQLERRM='REEVALUATION_REQUIRED',SQLERRM;
    END;
    BEGIN
        PERFORM set_config('app.valid_until',now()::text,true);
        SET LOCAL ROLE sentinel_wallet;
        PERFORM wallet_post(transfer,decision,1,3,nonce,jsonb_build_array(completion),'test');
        RAISE EXCEPTION 'expired session accepted';
    EXCEPTION WHEN raise_exception THEN ASSERT SQLERRM='AUTHENTICATION_REQUIRED',SQLERRM;
    END;
    BEGIN
        UPDATE accounts SET owner_id=payer WHERE tenant_id=t AND id=credit;
        SET LOCAL ROLE sentinel_wallet;
        PERFORM wallet_post(transfer,decision,1,3,nonce,jsonb_build_array(completion),'test');
        RAISE EXCEPTION 'replacement owner accepted';
    EXCEPTION WHEN raise_exception THEN ASSERT SQLERRM='REEVALUATION_REQUIRED',SQLERRM;
    END;
    SET LOCAL ROLE sentinel_wallet;
    receipt := wallet_post(transfer,decision,1,3,nonce,jsonb_build_array(completion),'test');
    ASSERT (SELECT state='POSTED' FROM transfer_intents WHERE id=transfer);
    ASSERT (SELECT consumed_at IS NOT NULL AND nonce_hash=nonce FROM payment_authorizations WHERE decision_id=decision);
    ASSERT (SELECT count(*)=2 AND sum(CASE direction WHEN 'CREDIT' THEN amount_minor ELSE -amount_minor END)=0
              FROM ledger_entries WHERE posting_id=receipt);
    ASSERT (SELECT materialized_balance_minor=58 FROM account_balance_snapshots WHERE account_id=debit);
    ASSERT (SELECT materialized_balance_minor=42 FROM account_balance_snapshots WHERE account_id=credit);
    RESET ROLE;
    ASSERT (SELECT count(*)=4
        AND count(*) FILTER (WHERE event_type='payments.posted.v1')=1
        AND count(*) FILTER (WHERE event_type='account.ledger.changed.v1')=2
        AND count(*) FILTER (WHERE event_type='notifications.requested.v1')=1
        FROM outbox WHERE tenant_id=t AND correlation_id=transfer);
END $$;
ROLLBACK;
