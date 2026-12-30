CREATE ROLE sandbox_api LOGIN PASSWORD :'app_password' IN ROLE sentinel_wallet;
DO $$
DECLARE
    t uuid;
    payer uuid := '10000000-0000-4000-8000-000000000001';
    seller uuid := '10000000-0000-4000-8000-000000000002';
    src uuid := '20000000-0000-4000-8000-000000000001';
    dst uuid;
    contra uuid := '20000000-0000-4000-8000-000000000099';
    recipient uuid;
BEGIN
    FOREACH t IN ARRAY ARRAY['00000000-0000-4000-8000-000000000001'::uuid,
                             '00000000-0000-4000-8000-000000000002'::uuid] LOOP
        PERFORM set_config('app.tenant_id',t::text,true);
        INSERT INTO tenants(id,slug,status,config_version) VALUES(t,t,'ACTIVE',1);
        INSERT INTO users(tenant_id,id,external_subject,status) VALUES
          (t,payer,'payer','ACTIVE'),(t,seller,'seller','ACTIVE');
        INSERT INTO wallet_sessions(tenant_id,id,user_id,expires_at)
          SELECT t,id,id,now()+interval '2 hours' FROM users WHERE tenant_id=t;
        INSERT INTO role_grants(tenant_id,id,user_id,role,scope,granted_at)
          SELECT t,gen_random_uuid(),id,'CONSUMER','WALLET',clock_timestamp() FROM users WHERE tenant_id=t;
        INSERT INTO accounts(tenant_id,id,owner_id,pseudonymous_ref,currency,account_type,normal_side,status)
          VALUES(t,src,payer,src,'VND','WALLET','CREDIT','ACTIVE'),
            (t,contra,NULL,contra,'VND','OPENING_CONTRA','DEBIT','ACTIVE');
        PERFORM post_journal(gen_random_uuid(),'OPENING',gen_random_uuid(),contra,src,10000000,'VND','opening');
        INSERT INTO authority_epochs(tenant_id,id,resource_type,resource_id,resource_version,epoch,scope,sandbox_signal)
          VALUES (t,gen_random_uuid(),'POLICY','sandbox',1,1,'PAYMENT','MISSING');
        FOR n IN 1..8 LOOP
            dst := ('30000000-0000-4000-8000-00000000000'||n)::uuid;
            recipient := ('40000000-0000-4000-8000-00000000000'||n)::uuid;
            INSERT INTO accounts(tenant_id,id,owner_id,pseudonymous_ref,currency,account_type,normal_side,status)
                VALUES(t,dst,seller,dst,'VND','WALLET','CREDIT','ACTIVE');
            INSERT INTO recipients(tenant_id,id,owner_id,destination_ref) VALUES(t,recipient,payer,dst);
            INSERT INTO authority_epochs(tenant_id,id,resource_type,resource_id,resource_version,epoch,scope,sandbox_signal)
              VALUES (t,gen_random_uuid(),'RECIPIENT',recipient,1,1,'PAYMENT',
                (ARRAY['CLEAR','NEW_RECIPIENT','CHECK_IDENTITY','REVIEW','RESTRICTED','MISSING','PARTIAL','OFFLINE'])[n]);
        END LOOP;
        FOR n IN 101..132 LOOP
            DECLARE
                parallel_payer uuid := format('50000000-0000-4000-8000-%s', lpad(n::text,12,'0'))::uuid;
                parallel_dst uuid := format('70000000-0000-4000-8000-%s', lpad(n::text,12,'0'))::uuid;
                parallel_recipient uuid := format('60000000-0000-4000-8000-%s', lpad(n::text,12,'0'))::uuid;
                parallel_contra uuid := format('80000000-0000-4000-8000-%s', lpad(n::text,12,'0'))::uuid;
            BEGIN
                INSERT INTO accounts(tenant_id,id,owner_id,pseudonymous_ref,currency,account_type,normal_side,status)
                    VALUES(t,parallel_payer,payer,parallel_payer,'VND','WALLET','CREDIT','ACTIVE'),
                          (t,parallel_dst,seller,parallel_dst,'VND','WALLET','CREDIT','ACTIVE'),
                          (t,parallel_contra,NULL,parallel_contra,'VND','OPENING_CONTRA','DEBIT','ACTIVE');
                PERFORM post_journal(gen_random_uuid(),'OPENING',gen_random_uuid(),parallel_contra,parallel_payer,5000000,'VND','capacity-fixture');
                INSERT INTO recipients(tenant_id,id,owner_id,destination_ref)
                    VALUES(t,parallel_recipient,payer,parallel_dst);
                INSERT INTO authority_epochs(tenant_id,id,resource_type,resource_id,resource_version,epoch,scope,sandbox_signal)
                    VALUES(t,gen_random_uuid(),'RECIPIENT',parallel_recipient,1,1,'PAYMENT','CLEAR');
            END;
        END LOOP;
    END LOOP;
END $$;
