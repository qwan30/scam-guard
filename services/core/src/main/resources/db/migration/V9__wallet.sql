DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_wallet') THEN
        CREATE ROLE sentinel_wallet NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_wallet'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_wallet'::regrole) THEN
        RAISE EXCEPTION 'unsafe wallet role';
    END IF;
END $$;

GRANT USAGE ON SCHEMA public TO sentinel_wallet;
GRANT SELECT ON tenants,users,role_grants,accounts,recipients,transfer_intents,idempotency_keys,
    risk_decisions,decision_dependencies,authority_epochs,feature_snapshots,decision_reasons,interventions,
    review_grants,review_requests,cases,case_intents,payment_authorizations,ledger_postings,ledger_entries,
    account_ledger_changes,account_balance_snapshots TO sentinel_wallet;
GRANT INSERT ON transfer_intents,idempotency_keys,interventions,audit_log,decision_reasons,feature_snapshots,
    cases,case_intents,review_requests,outbox TO sentinel_wallet;
GRANT UPDATE (state,state_version,current_decision_id,hold_deadline,updated_at) ON transfer_intents TO sentinel_wallet;
GRANT UPDATE (state,response_status,response_ref,completed_at,lease_until,fence_token,updated_at)
    ON idempotency_keys TO sentinel_wallet;

CREATE POLICY wallet_events ON outbox AS RESTRICTIVE FOR INSERT TO sentinel_wallet
    WITH CHECK (event_type NOT IN ('payments.posted.v1','account.ledger.changed.v1'));
CREATE POLICY wallet_reviews ON review_requests AS RESTRICTIVE FOR INSERT TO sentinel_wallet
    WITH CHECK (status='OPEN' AND proposed_by IS NULL AND approved_by IS NULL);

ALTER TABLE decision_dependencies
    ADD COLUMN destination_account_id uuid,
    ADD COLUMN destination_owner_id uuid;

CREATE INDEX wallet_requests ON review_requests(tenant_id,intent_id,id);
CREATE INDEX wallet_grants ON review_grants(tenant_id,intent_id,id);
CREATE INDEX wallet_interventions ON interventions(tenant_id,decision_id,actor);

CREATE FUNCTION wallet_lock_plan(p_intent uuid, p_recipient uuid DEFAULT NULL) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    u uuid := nullif(current_setting('app.user_id',true),'')::uuid;
    recipient uuid;
    revision bigint;
    requests uuid[];
    grants uuid[];
    links uuid[];
BEGIN
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    PERFORM FROM users WHERE tenant_id=t AND id=u AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    PERFORM FROM role_grants WHERE tenant_id=t AND user_id=u AND role='CONSUMER' AND scope='WALLET'
        AND granted_at<=clock_timestamp() AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;

    SELECT recipient_ref,state_version INTO recipient,revision FROM transfer_intents
        WHERE tenant_id=t AND id=p_intent AND principal_id=u;
    recipient := coalesce(recipient,p_recipient);
    PERFORM FROM authority_epochs WHERE tenant_id=t AND
        ((resource_type='POLICY' AND resource_id='sandbox') OR
         (resource_type='RECIPIENT' AND resource_id=recipient::text))
        ORDER BY resource_type,resource_id FOR SHARE;
    IF revision IS NULL THEN RETURN; END IF;
    SELECT array_agg(id ORDER BY id) INTO requests FROM review_requests WHERE tenant_id=t AND intent_id=p_intent;
    SELECT array_agg(id ORDER BY id) INTO grants FROM review_grants WHERE tenant_id=t AND intent_id=p_intent;
    SELECT array_agg(id ORDER BY id) INTO links FROM case_intents
        WHERE tenant_id=t AND intent_id=p_intent AND role='HOLD_REVIEW' AND active;
    PERFORM FROM cases WHERE tenant_id=t AND id IN (
        SELECT case_id FROM review_requests WHERE tenant_id=t AND id=ANY(requests)
    ) ORDER BY id FOR SHARE;
    PERFORM FROM case_intents WHERE tenant_id=t AND intent_id=p_intent AND role='HOLD_REVIEW' AND active
        ORDER BY id FOR UPDATE;
    PERFORM FROM review_requests WHERE tenant_id=t AND id=ANY(requests) ORDER BY id FOR UPDATE;
    PERFORM FROM review_grants WHERE tenant_id=t AND id=ANY(grants) ORDER BY id FOR UPDATE;
    PERFORM FROM transfer_intents WHERE tenant_id=t AND id=p_intent AND principal_id=u
        AND state_version=revision AND recipient_ref=recipient FOR UPDATE;
    IF NOT FOUND OR links IS DISTINCT FROM
        (SELECT array_agg(id ORDER BY id) FROM case_intents WHERE tenant_id=t AND intent_id=p_intent
            AND role='HOLD_REVIEW' AND active)
        OR requests IS DISTINCT FROM
        (SELECT array_agg(id ORDER BY id) FROM review_requests WHERE tenant_id=t AND intent_id=p_intent)
        OR grants IS DISTINCT FROM
        (SELECT array_agg(id ORDER BY id) FROM review_grants WHERE tenant_id=t AND intent_id=p_intent) THEN
        RAISE EXCEPTION 'lock plan changed' USING ERRCODE='40001';
    END IF;
END $$;

CREATE FUNCTION wallet_epochs(t uuid, recipient uuid) RETURNS jsonb
LANGUAGE sql STABLE SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT jsonb_agg(jsonb_build_object('resource_type',resource_type,'resource_id',resource_id,'epoch',epoch)
                     ORDER BY resource_type,resource_id)
    FROM authority_epochs WHERE tenant_id=t AND scope='PAYMENT' AND
        ((resource_type='POLICY' AND resource_id='sandbox') OR
         (resource_type='RECIPIENT' AND resource_id=recipient::text))
    HAVING count(*)=2
$$;

CREATE FUNCTION wallet_valid_grant(t uuid, p_intent uuid, p_grant uuid) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT EXISTS (
        SELECT FROM review_grants g
        JOIN review_requests r ON (r.tenant_id,r.id)=(g.tenant_id,g.request_id)
        JOIN cases c ON (c.tenant_id,c.id)=(g.tenant_id,g.case_id)
        JOIN transfer_intents i ON (i.tenant_id,i.id)=(g.tenant_id,g.intent_id)
        WHERE t=nullif(current_setting('app.tenant_id',true),'')::uuid AND g.tenant_id=t
          AND i.principal_id=nullif(current_setting('app.user_id',true),'')::uuid
          AND g.intent_id=p_intent AND g.id=p_grant AND g.status='ISSUED' AND g.consumed_at IS NULL
          AND g.intent_hash=i.intent_hash AND g.intent_version=i.intent_version AND c.version=g.case_revision
          AND (SELECT count(*)=1 AND bool_and(l.case_id=g.case_id AND l.linked_reason=ANY(g.reason_instance_ids::text[]))
               FROM case_intents l WHERE l.tenant_id=t AND l.intent_id=i.id
                 AND l.role='HOLD_REVIEW' AND l.active)
          AND r.status='APPROVED' AND g.proposed_by=r.proposed_by AND g.approved_by=r.approved_by
          AND g.reason_instance_ids=r.reason_instance_ids AND cardinality(g.reason_instance_ids)>0
          AND g.dependency_versions=r.dependency_versions AND g.dependency_versions=wallet_epochs(t,i.recipient_ref)
          AND i.hold_deadline IS NOT NULL
          AND least(i.expires_at,i.hold_deadline,r.expires_at,g.expires_at)>clock_timestamp()
    )
$$;

CREATE FUNCTION wallet_invalidate(p_intent uuid, p_target text DEFAULT 'RETRY_REQUIRED') RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    stamp timestamptz;
BEGIN
    PERFORM wallet_lock_plan(p_intent);
    IF NOT EXISTS (SELECT FROM transfer_intents WHERE tenant_id=t AND id=p_intent
        AND principal_id=nullif(current_setting('app.user_id',true),'')::uuid
        AND state NOT IN ('POSTED','EXPIRED','CANCELLED','DENIED')) THEN
        RAISE EXCEPTION 'STATE_CONFLICT';
    END IF;
    stamp := clock_timestamp();
    UPDATE review_requests SET status=CASE WHEN p_target='EXPIRED' OR expires_at<=stamp THEN 'EXPIRED'
        WHEN p_target='CANCELLED' OR status<>'APPROVED' THEN 'CANCELLED' ELSE 'REVOKED' END,
        version=version+1,updated_at=stamp
        WHERE tenant_id=t AND intent_id=p_intent AND status IN ('OPEN','PROPOSED','APPROVED');
    UPDATE review_grants SET status=CASE WHEN p_target='EXPIRED' OR expires_at<=stamp THEN 'EXPIRED' ELSE 'REVOKED' END,
        version=version+1,updated_at=stamp
        WHERE tenant_id=t AND intent_id=p_intent AND status='ISSUED' AND consumed_at IS NULL;
    UPDATE case_intents SET active=false,intent_resolution=p_target,updated_at=stamp
        WHERE tenant_id=t AND intent_id=p_intent AND role='HOLD_REVIEW' AND active;
    UPDATE payment_authorizations SET invalidated_at=stamp,updated_at=stamp
        WHERE tenant_id=t AND intent_id=p_intent AND consumed_at IS NULL AND invalidated_at IS NULL;
END $$;

CREATE FUNCTION wallet_decide(e jsonb, trusted jsonb) RETURNS void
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
    IF i.state<>'EVALUATING' OR i.current_decision_id IS DISTINCT FROM (e->>'supersedes')::uuid THEN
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

CREATE FUNCTION wallet_post(p_intent uuid, p_decision uuid, p_version bigint, p_state_version bigint,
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
        OR i.intent_hash<>contract_digest(jsonb_build_object('tenant_id',t,'intent_id',i.id,
            'intent_version',i.intent_version,'payer_account_id',i.payer_account_id,'recipient_id',i.recipient_ref,
            'amount_minor',i.amount_minor,'currency',i.currency,'destination_owner_epoch',epochs#>'{1,epoch}',
            'evidence_revisions','[]'::jsonb)) THEN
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

REVOKE ALL ON FUNCTION wallet_epochs,wallet_lock_plan,wallet_valid_grant,wallet_invalidate,wallet_decide,wallet_post FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_lock_plan,wallet_valid_grant,wallet_invalidate,wallet_decide,wallet_post TO sentinel_wallet;
