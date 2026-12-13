-- Rebuilt from this template and the same vectors consumed by Java, Python and TypeScript.
BEGIN;

DO $test$
DECLARE
    rows jsonb := $data$/*VECTORS*/$data$;
    v jsonb;
    outcome text;
    e jsonb := rows#>'{decisions,0,envelope}';
    tenant uuid := (e->>'tenant_id')::uuid;
    owner uuid := '00000000-0000-7000-8000-000000000003';
    facts jsonb := rows#>'{decisions,0,context,facts}';
BEGIN
    INSERT INTO recipients(tenant_id,id,owner_id,destination_ref)
        VALUES(tenant,(facts->>'recipient_id')::uuid,owner,'decision-sandbox');
    INSERT INTO transfer_intents(tenant_id,id,payer_account_id,recipient_ref,principal_id,amount_minor,
                                 currency,intent_hash,state,expires_at,client_reference)
        VALUES(tenant,(e->>'intent_id')::uuid,(facts->>'payer_account_id')::uuid,(facts->>'recipient_id')::uuid,
               owner,1500000,'VND',e->>'intent_hash','CREATED',now()+interval '1 hour','decision-sandbox');
    INSERT INTO feature_snapshots(tenant_id,id,schema_version,as_of,values,availability_timestamps,missing_flags,hash)
        VALUES(tenant,(e->>'feature_snapshot_id')::uuid,1,now(),'{}','{}','[]',repeat('a',64));
    FOR v IN SELECT jsonb_array_elements(rows->'decisions') LOOP
        e := v->'envelope';
        BEGIN
            PERFORM persist_decision(e, v->'context');
            IF NOT (v->>'accept')::boolean OR NOT EXISTS (
                SELECT FROM risk_decisions WHERE tenant_id=tenant AND envelope=e
            ) THEN RAISE EXCEPTION 'invalid persistence %', v->>'name'; END IF;
            DELETE FROM risk_decisions WHERE tenant_id=tenant AND id=(e->>'decision_id')::uuid;
        EXCEPTION WHEN check_violation THEN
            IF (v->>'accept')::boolean THEN RAISE; END IF;
        END;
        IF contract_valid_decision(v->'envelope', v->'context') IS DISTINCT FROM (v->>'accept')::boolean THEN
            RAISE EXCEPTION 'decision mismatch %', v->>'name';
        END IF;
    END LOOP;
    FOR v IN SELECT jsonb_array_elements(rows->'replays') LOOP
        outcome := CASE
            WHEN v->>'status' = 'REVOKED' THEN 'RESOURCE_NOT_FOUND'
            WHEN v->'scope' <> v->'stored_scope' THEN 'MISS'
            WHEN contract_digest(v->'request') <> v->>'stored_hash' THEN 'IDEMPOTENCY_CONFLICT'
            WHEN v->>'status' = 'DONE' THEN 'REPLAY'
            WHEN v->>'status' = 'EXPIRED' THEN 'IDEMPOTENCY_REPLAY_EXPIRED'
            WHEN v->>'status' = 'IN_PROGRESS' THEN 'OPERATION_IN_PROGRESS' END;
        IF outcome IS DISTINCT FROM v->>'expected' THEN RAISE EXCEPTION 'replay mismatch %', v; END IF;
    END LOOP;
    RAISE NOTICE 'PostgreSQL passed % decisions and % replays', jsonb_array_length(rows->'decisions'),
        jsonb_array_length(rows->'replays');
END $test$;
ROLLBACK;
