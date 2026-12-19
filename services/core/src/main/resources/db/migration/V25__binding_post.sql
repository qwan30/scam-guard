CREATE OR REPLACE FUNCTION wallet_decide(e jsonb, trusted jsonb) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    transfer uuid := (e->>'intent_id')::uuid;
    i transfer_intents%ROWTYPE;
    epochs jsonb;
    deadline timestamptz;
    stamp timestamptz;
BEGIN
    PERFORM wallet_lock_plan(transfer);
    SELECT * INTO i FROM transfer_intents WHERE tenant_id=t AND id=transfer
        AND principal_id=nullif(current_setting('app.user_id',true),'')::uuid;
    IF NOT FOUND OR t IS DISTINCT FROM (e->>'tenant_id')::uuid THEN
        RAISE EXCEPTION 'RESOURCE_NOT_FOUND';
    END IF;
    IF NOT (i.state='EVALUATING' OR (i.state='HELD' AND i.current_decision_id IS NULL
            AND i.evidence_revision>0 AND (e->>'action') IS NOT DISTINCT FROM 'HOLD'))
        OR i.current_decision_id IS DISTINCT FROM (e->>'supersedes')::uuid THEN
        RAISE EXCEPTION 'STATE_CONFLICT';
    END IF;
    stamp := clock_timestamp();
    deadline := least(i.expires_at,i.hold_deadline);
    IF deadline<=stamp THEN RAISE EXCEPTION 'RESOURCE_EXPIRED'; END IF;
    epochs := wallet_epochs(t,i.recipient_ref);
    IF e->>'action' IS NOT NULL AND (epochs IS NULL OR e->'authority_epochs' IS DISTINCT FROM epochs
        OR trusted#>'{facts,destination_owner_epoch}' IS DISTINCT FROM epochs#>'{1,epoch}'
        OR e->>'policy_version' IS DISTINCT FROM 'sandbox-v1') THEN
        RAISE EXCEPTION 'REEVALUATION_REQUIRED';
    END IF;
    IF trusted#>'{facts,evidence_revisions}' IS DISTINCT FROM wallet_evidence_revisions(i.id)
        OR binding_hash(i,i.intent_version) IS DISTINCT FROM i.intent_hash THEN
        RAISE EXCEPTION 'REEVALUATION_REQUIRED';
    END IF;
    PERFORM persist_decision(e,trusted || jsonb_build_object('now',stamp,'deadline',deadline,'prior',i.current_decision_id));
    INSERT INTO decision_dependencies(tenant_id,id,decision_id,resource_type,resource_id,epoch,
                                      resource_version,scope,feature_snapshot_id,destination_account_id,destination_owner_id)
        SELECT t,gen_random_uuid(),(e->>'decision_id')::uuid,a.resource_type,a.resource_id,a.epoch,
               a.resource_version,a.scope,(e->>'feature_snapshot_id')::uuid,credit.id,credit.owner_id
        FROM jsonb_array_elements(e->'authority_epochs') dep
        JOIN authority_epochs a ON a.tenant_id=t AND a.resource_type=dep->>'resource_type'
            AND a.resource_id=dep->>'resource_id' AND a.epoch=(dep->>'epoch')::bigint
        LEFT JOIN recipients r ON r.tenant_id=t AND r.id=i.recipient_ref AND a.resource_type='RECIPIENT'
        LEFT JOIN accounts credit ON credit.tenant_id=t AND credit.pseudonymous_ref=r.destination_ref;
END $$;

CREATE OR REPLACE FUNCTION wallet_post(p_intent uuid, p_decision uuid, p_version bigint, p_state_version bigint,
                            p_nonce text, p_completions jsonb, p_trace text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    u uuid := nullif(current_setting('app.user_id',true),'')::uuid;
    i transfer_intents%ROWTYPE;
    d risk_decisions%ROWTYPE;
    g review_grants%ROWTYPE;
    acct accounts%ROWTYPE;
    credit uuid;
    receipt uuid := gen_random_uuid();
    grant_id uuid;
    expiry timestamptz;
    stamp timestamptz;
    control jsonb;
    completed interventions%ROWTYPE;
    refs jsonb := '[]';
    count_accounts int := 0;
    epochs jsonb;
BEGIN
    PERFORM wallet_lock_plan(p_intent);
    SELECT * INTO i FROM transfer_intents WHERE tenant_id=t AND id=p_intent AND principal_id=u;
    IF NOT FOUND THEN RAISE EXCEPTION 'RESOURCE_NOT_FOUND'; END IF;
    IF i.state_version IS DISTINCT FROM p_state_version OR i.intent_version IS DISTINCT FROM p_version THEN
        RAISE EXCEPTION 'VERSION_CONFLICT';
    END IF;
    IF i.state NOT IN ('ALLOW_READY','WARN_PENDING','STEP_UP_PENDING') THEN
        RAISE EXCEPTION 'STATE_CONFLICT';
    END IF;
    SELECT * INTO d FROM risk_decisions WHERE tenant_id=t AND id=i.current_decision_id AND id=p_decision
        AND intent_id=i.id AND intent_version=i.intent_version AND intent_hash=i.intent_hash;
    IF NOT FOUND OR d.action IS DISTINCT FROM (CASE i.state WHEN 'ALLOW_READY' THEN 'ALLOW'
        WHEN 'WARN_PENDING' THEN 'WARN' ELSE 'STEP_UP' END)
        OR d.operational_status NOT IN ('OK','DEGRADED')
        OR d.decision_envelope_hash<>contract_digest(d.envelope-'decision_envelope_hash') THEN
        RAISE EXCEPTION 'REEVALUATION_REQUIRED';
    END IF;

    SELECT a.id INTO credit FROM recipients r
        JOIN accounts a ON (a.tenant_id,a.pseudonymous_ref)=(r.tenant_id,r.destination_ref)
        WHERE r.tenant_id=t AND r.id=i.recipient_ref AND r.owner_id=u AND a.id<>i.payer_account_id
        FOR SHARE OF r;
    IF NOT FOUND THEN RAISE EXCEPTION 'INVALID_RECIPIENT'; END IF;
    FOR acct IN SELECT * FROM accounts WHERE tenant_id=t AND id IN (i.payer_account_id,credit)
        ORDER BY id FOR UPDATE LOOP
        IF acct.status<>'ACTIVE' OR acct.currency<>i.currency OR acct.account_type<>'WALLET'
            OR acct.normal_side<>'CREDIT' OR (acct.id=i.payer_account_id AND acct.owner_id<>u) THEN
            RAISE EXCEPTION 'INVALID_RECIPIENT';
        END IF;
        IF acct.id=credit AND NOT EXISTS (
            SELECT FROM decision_dependencies dep WHERE dep.tenant_id=t AND dep.decision_id=d.id
                AND dep.resource_type='RECIPIENT' AND dep.resource_id=i.recipient_ref::text
                AND dep.destination_account_id=acct.id AND dep.destination_owner_id=acct.owner_id
        ) THEN RAISE EXCEPTION 'REEVALUATION_REQUIRED'; END IF;
        count_accounts := count_accounts+1;
    END LOOP;
    IF count_accounts<>2 THEN RAISE EXCEPTION 'INVALID_RECIPIENT'; END IF;
    PERFORM FROM account_balance_snapshots WHERE tenant_id=t AND account_id IN (i.payer_account_id,credit)
        ORDER BY account_id FOR UPDATE;
    PERFORM FROM payment_authorizations WHERE tenant_id=t AND (decision_id=d.id OR nonce_hash=p_nonce)
        ORDER BY id FOR UPDATE;
    IF FOUND OR p_nonce IS NULL OR p_nonce !~ '^[a-f0-9]{64}$'
        OR jsonb_typeof(p_completions) IS DISTINCT FROM 'array' THEN
        RAISE EXCEPTION 'CONTROL_INCOMPLETE';
    END IF;
    PERFORM FROM interventions WHERE tenant_id=t AND (decision_id=d.id OR nonce_hash=p_nonce)
        ORDER BY id FOR SHARE;

    stamp := clock_timestamp();
    expiry := nullif(current_setting('app.valid_until',true),'')::timestamptz;
    IF expiry IS NULL OR expiry<=stamp THEN RAISE EXCEPTION 'AUTHENTICATION_REQUIRED'; END IF;
    IF least(i.expires_at,i.hold_deadline)<=stamp THEN RAISE EXCEPTION 'RESOURCE_EXPIRED'; END IF;
    expiry := least(expiry,i.expires_at,i.hold_deadline,d.expires_at);
    epochs := wallet_epochs(t,i.recipient_ref);
    IF d.evaluated_at>stamp OR d.expires_at<=stamp OR d.envelope->'authority_epochs' IS DISTINCT FROM epochs
        OR (SELECT count(*) FROM decision_dependencies dep JOIN authority_epochs a
            USING (tenant_id,resource_type,resource_id,epoch,resource_version,scope)
            WHERE dep.tenant_id=t AND dep.decision_id=d.id AND dep.feature_snapshot_id IS NOT DISTINCT FROM d.feature_snapshot_id
            AND epochs @> jsonb_build_array(jsonb_build_object('resource_type',dep.resource_type,'resource_id',dep.resource_id)))<>2
        OR binding_hash(i,i.intent_version) IS DISTINCT FROM i.intent_hash
        OR EXISTS (
            SELECT FROM evidence_bindings b
            LEFT JOIN evidence_items ev ON (ev.tenant_id,ev.id,ev.owner_id)=(t,b.evidence_id,u)
            LEFT JOIN evidence_results er ON (er.tenant_id,er.evidence_id,er.revision)=(t,ev.id,b.evidence_revision)
            LEFT JOIN consents c ON (c.tenant_id,c.id,c.principal_id)=(t,ev.consent_id,u)
            LEFT JOIN authority_epochs a ON a.tenant_id=t AND a.resource_type='CONSENT'
                AND a.resource_id=c.id::text AND a.scope='EVIDENCE_CHECK'
            WHERE b.tenant_id=t AND b.intent_id=i.id AND b.binding_status='ACTIVE' AND (
                b.intent_hash<>i.intent_hash OR b.intent_version<>i.intent_version OR b.linked_by<>u
                OR b.valid_to IS NULL OR b.valid_to<=stamp OR b.linked_at>stamp OR b.scope<>'EVIDENCE_CHECK'
                OR ev.state IS DISTINCT FROM 'READY' OR ev.retention_until<=stamp OR ev.object_key IS NULL
                OR ev.scan_state IS DISTINCT FROM 'CLEAN' OR er.id IS NULL OR er.availability_at>d.evaluated_at
                OR c.purpose IS DISTINCT FROM 'EVIDENCE_CHECK' OR c.withdrawn_at IS NOT NULL
                OR c.granted_at>stamp OR c.version<>1 OR c.policy_version<>'1'
                OR a.resource_version IS DISTINCT FROM c.version OR a.epoch IS DISTINCT FROM 1
            )) THEN
        RAISE EXCEPTION 'REEVALUATION_REQUIRED';
    END IF;

    grant_id := (d.envelope#>>'{review_scope,review_grant_id}')::uuid;
    IF (i.hold_deadline IS NOT NULL AND grant_id IS NULL)
        OR (grant_id IS NOT NULL)<>(d.envelope->'required_controls' @> '[{"type":"REVIEW_GRANT"}]') THEN
        RAISE EXCEPTION 'REEVALUATION_REQUIRED';
    END IF;
    IF grant_id IS NOT NULL THEN
        SELECT * INTO g FROM review_grants WHERE tenant_id=t AND id=grant_id;
        IF NOT wallet_valid_grant(t,i.id,grant_id)
            OR g.request_id::text IS DISTINCT FROM d.envelope#>>'{review_scope,review_request_id}'
            OR to_jsonb(g.reason_instance_ids) IS DISTINCT FROM d.envelope#>'{review_scope,reason_instance_ids}' THEN
            RAISE EXCEPTION 'REEVALUATION_REQUIRED';
        END IF;
        expiry := least(expiry,g.expires_at,(SELECT expires_at FROM review_requests WHERE tenant_id=t AND id=g.request_id));
    END IF;

    IF EXISTS (SELECT FROM interventions WHERE tenant_id=t AND nonce_hash=p_nonce)
       OR NOT d.envelope->'required_controls' @> '[{"type":"NORMAL_CONFIRM"}]' THEN
        RAISE EXCEPTION 'CONTROL_INCOMPLETE';
    END IF;
    FOR control IN SELECT value FROM jsonb_array_elements(d.envelope->'required_controls') LOOP
        IF control->>'type' IN ('NORMAL_CONFIRM','REVIEW_GRANT') THEN CONTINUE; END IF;
        SELECT * INTO completed FROM interventions WHERE tenant_id=t AND decision_id=d.id AND actor=u
            AND action=control->>'type' AND state='COMPLETED' AND outcome='SUCCESS'
            AND completed_at BETWEEN d.evaluated_at AND stamp AND due_at>stamp
            AND p_completions ? id::text AND NOT refs ? id::text;
        IF NOT FOUND OR completed.action NOT IN ('WARN_ACK','IDENTITY_CHALLENGE') THEN
            RAISE EXCEPTION 'CONTROL_INCOMPLETE';
        END IF;
        expiry := least(expiry,completed.due_at);
        refs := refs || jsonb_build_array(completed.id);
    END LOOP;
    IF jsonb_array_length(refs)<>jsonb_array_length(p_completions) THEN
        RAISE EXCEPTION 'CONTROL_INCOMPLETE';
    END IF;

    expiry:=least(expiry,(SELECT min(least(b.valid_to,ev.retention_until))
        FROM evidence_bindings b JOIN evidence_items ev ON (ev.tenant_id,ev.id)=(b.tenant_id,b.evidence_id)
        WHERE b.tenant_id=t AND b.intent_id=i.id AND b.binding_status='ACTIVE'));
    INSERT INTO payment_authorizations(tenant_id,id,intent_id,intent_version,intent_hash,decision_id,
        decision_envelope_hash,control_completion_refs,authority_epoch_hash,review_grant_id,nonce_hash,expires_at)
    VALUES (t,gen_random_uuid(),i.id,i.intent_version,i.intent_hash,d.id,d.decision_envelope_hash,
            refs,contract_digest(epochs),grant_id,p_nonce,expiry);
    PERFORM post_journal(receipt,'PAYMENT',i.id,i.payer_account_id,credit,i.amount_minor,i.currency,p_trace);
    IF grant_id IS NOT NULL THEN
        stamp := clock_timestamp();
        IF stamp>=expiry THEN RAISE EXCEPTION 'REEVALUATION_REQUIRED'; END IF;
        UPDATE case_intents SET active=false,intent_resolution='POSTED',updated_at=stamp
            WHERE tenant_id=t AND intent_id=i.id AND case_id=g.case_id AND role='HOLD_REVIEW' AND active;
        IF NOT FOUND THEN RAISE EXCEPTION 'REEVALUATION_REQUIRED'; END IF;
        UPDATE review_requests SET status='CONSUMED',updated_at=stamp,version=version+1
            WHERE tenant_id=t AND id=g.request_id;
        UPDATE review_grants SET status='CONSUMED',consumed_at=stamp,updated_at=stamp,version=version+1
            WHERE tenant_id=t AND id=grant_id;
    END IF;
    RETURN receipt;
EXCEPTION
    WHEN check_violation THEN
        IF SQLERRM='INSUFFICIENT_FUNDS' AND grant_id IS NOT NULL THEN
            RAISE EXCEPTION 'INSUFFICIENT_FUNDS_AFTER_REVIEW';
        ELSIF SQLERRM='missing authorization' THEN
            RAISE EXCEPTION 'REEVALUATION_REQUIRED';
        END IF;
        RAISE;
END $$;
