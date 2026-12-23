CREATE FUNCTION reconciliation_compensations(t uuid)
RETURNS TABLE(original uuid,posting uuid,posted timestamptz)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_reconcile_'||t::text THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    RETURN QUERY SELECT reversal_of,id,posted_at FROM ledger_postings
        WHERE tenant_id=t AND posting_type='COMPENSATION';
END $$;
REVOKE ALL ON FUNCTION reconciliation_compensations FROM PUBLIC;
GRANT EXECUTE ON FUNCTION reconciliation_compensations TO sentinel_reconcile;

CREATE FUNCTION compensation_verified(x reconciliation_exceptions, fresh reconciliation_runs)
RETURNS boolean LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    data jsonb:=fresh.totals;
    provider jsonb:=data->'provider';
    watermark timestamptz:=(provider->>'watermark')::timestamptz;
    pin text:=exception_source(x.tenant_id,x.run_id);
    operator_id uuid:=(fresh.source_watermarks->>'requested_by')::uuid;
BEGIN
    IF x.state<>'APPROVED'
       OR x.proposed_by IS NULL OR x.reviewer IS NULL OR x.proposed_by=x.reviewer
       OR x.assigned_analyst IS DISTINCT FROM x.proposed_by OR x.assigned_reviewer IS DISTINCT FROM x.reviewer
       OR pin IS NULL OR x.proposal_digest IS NULL OR x.approval->>'sha256' IS DISTINCT FROM x.proposal_digest::text
       OR x.proposal_digest IS DISTINCT FROM contract_digest(jsonb_build_array(x.tenant_id,x.id,x.version-1,
            x.run_id,pin,x.proposed_by,x.proposal)) THEN RETURN false; END IF;
    IF fresh.scope<>'ADMIN_INTEGRATED' OR fresh.state<>'COMPLETED' OR fresh.tenant_id<>x.tenant_id
       OR fresh.cutoff<=x.updated_at OR watermark IS NULL OR watermark<=x.updated_at
       OR watermark NOT BETWEEN clock_timestamp()-interval '5 minutes' AND fresh.cutoff
       OR fresh.cutoff>clock_timestamp() OR data->>'tenant_id' IS DISTINCT FROM x.tenant_id::text
       OR (data->>'cutoff')::timestamptz IS DISTINCT FROM fresh.cutoff
       OR exception_source(x.tenant_id,fresh.id) IS NULL
       OR EXISTS (SELECT FROM reconciliation_runs r WHERE r.tenant_id=x.tenant_id AND r.id<>fresh.id
           AND r.cutoff>=fresh.cutoff AND r.scope IN ('ADMIN_INTEGRATED','INTEGRATED_OBSERVATION'))
       OR EXISTS (
           SELECT FROM (
               SELECT totals AS report FROM reconciliation_runs
               WHERE tenant_id=x.tenant_id AND scope='INTEGRATED_OBSERVATION'
               UNION ALL
               SELECT report FROM reconciliation_sources WHERE tenant_id=x.tenant_id
           ) sources
           WHERE (report#>>'{provider,watermark}')::timestamptz>watermark
              OR ((report#>>'{provider,watermark}')::timestamptz=watermark
                  AND report#>>'{provider,statement_sha256}' IS DISTINCT FROM provider->>'statement_sha256'))
       THEN RETURN false; END IF;
    IF x.difference_type<>'FAILED' OR x.resolution IS DISTINCT FROM 'COMPENSATE'
       OR x.proposal->>'resolution_code' IS DISTINCT FROM x.resolution
       OR x.approval->>'reason_code' IS DISTINCT FROM 'APPROVE_COMPENSATION'
       OR x.proposal->'evidence_refs' IS DISTINCT FROM jsonb_build_array(x.run_id)
       OR x.provider_reference IS DISTINCT FROM x.posting_id::text OR x.posting_id IS NULL
       OR operator_id IS NULL OR operator_id IN (x.proposed_by,x.reviewer)
       OR data->'errors' IS DISTINCT FROM '{"balances":0,"journals":0,"payments":0,"missing_changes":0,
            "extra_changes":0,"missing_events":0,"extra_events":0,"unpublished":0,"missing_inbox":0,
            "extra_inbox":0,"projection_mismatch":0,"provider":1}'::jsonb
       OR provider->'issues' IS DISTINCT FROM '{"FAILED":1}'::jsonb
       OR provider#>>'{exceptions,0,reference}' IS DISTINCT FROM x.provider_reference
       OR provider#>>'{exceptions,0,provider_status}' IS DISTINCT FROM 'FAILED'
       OR provider#>>'{exceptions,0,reason}' IS DISTINCT FROM 'FAILED'
       OR jsonb_array_length(provider->'exceptions') IS DISTINCT FROM 1
       OR EXISTS (SELECT FROM ledger_postings WHERE tenant_id=x.tenant_id AND reversal_of=x.posting_id)
       OR NOT EXISTS (SELECT FROM reconciliation_runs WHERE tenant_id=x.tenant_id AND id=x.run_id
           AND scope='ADMIN_INTEGRATED' AND totals#>>'{provider,statement_sha256}'<>provider->>'statement_sha256')
       THEN RETURN false; END IF;
    PERFORM FROM role_grants g JOIN users u ON (u.tenant_id,u.id)=(g.tenant_id,g.user_id)
        WHERE g.tenant_id=x.tenant_id AND g.user_id=operator_id AND g.role='ADMIN' AND g.scope='RECONCILIATION'
        AND u.status='ACTIVE' AND g.revoked_at IS NULL AND g.granted_at<=fresh.created_at FOR SHARE;
    IF NOT FOUND THEN RETURN false; END IF;
    PERFORM FROM accounts WHERE tenant_id=x.tenant_id ORDER BY id FOR UPDATE;
    PERFORM FROM account_balance_snapshots WHERE tenant_id=x.tenant_id ORDER BY account_id FOR UPDATE;
    IF EXISTS (SELECT FROM derived_balance_drift(x.tenant_id))
       OR data->'postings' IS DISTINCT FROM to_jsonb((SELECT count(*) FROM ledger_postings WHERE tenant_id=x.tenant_id))
       THEN RETURN false; END IF;
    RETURN watermark>=clock_timestamp()-interval '5 minutes';
END $$;
REVOKE ALL ON FUNCTION compensation_verified FROM PUBLIC;

CREATE TABLE compensation_operators (
    login name PRIMARY KEY,
    tenant_id uuid NOT NULL,
    user_id uuid NOT NULL,
    FOREIGN KEY(tenant_id,user_id) REFERENCES users,
    UNIQUE(tenant_id,user_id)
);
ALTER TABLE compensation_operators ENABLE ROW LEVEL SECURITY;
ALTER TABLE compensation_operators FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON compensation_operators USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_compensator') THEN
        CREATE ROLE sentinel_compensator NOLOGIN NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_compensator'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_compensator'::regrole) THEN
        RAISE EXCEPTION 'unsafe compensation role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sentinel_compensator;

CREATE UNIQUE INDEX compensation_reference ON exception_outcomes
    (tenant_id,(decision->>'operator'),(decision->>'client_reference'))
    WHERE decision->>'action'='compensate';

CREATE FUNCTION compensate_payment(t uuid,e uuid,expected bigint,evidence uuid,command_key text,client_reference uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    x reconciliation_exceptions%ROWTYPE;
    fresh reconciliation_runs%ROWTYPE;
    prior exception_outcomes%ROWTYPE;
    digest_key text;
    request_hash text:=contract_digest(jsonb_build_array(t,e,expected,evidence,client_reference));
    outcome text:='STATE_CONFLICT';
    receipt uuid;
    executor uuid;
    original record;
    trace text:=replace(gen_random_uuid()::text,'-','');
BEGIN
    IF t IS NULL THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN '{"result":"FORBIDDEN"}'; END IF;
    IF command_key IS NULL OR command_key !~ '^[!-~]{16,128}$' THEN RETURN '{"result":"IDEMPOTENCY_KEY_REQUIRED"}'; END IF;
    IF current_setting('transaction_isolation')<>'read committed' THEN RETURN '{"result":"STATE_CONFLICT"}'; END IF;
    SELECT o.user_id INTO executor FROM compensation_operators o
      JOIN users u ON (u.tenant_id,u.id)=(o.tenant_id,o.user_id)
      JOIN role_grants g ON (g.tenant_id,g.user_id)=(o.tenant_id,o.user_id)
      WHERE o.tenant_id=t AND o.login=session_user AND u.status='ACTIVE'
        AND g.role='ADMIN' AND g.scope='COMPENSATION' AND g.revoked_at IS NULL
        AND g.granted_at<=clock_timestamp() FOR SHARE;
    IF NOT FOUND THEN RETURN '{"result":"FORBIDDEN"}'; END IF;
    IF client_reference IS NULL THEN RETURN '{"result":"CLIENT_REFERENCE_REQUIRED"}'; END IF;
    digest_key:=contract_digest(jsonb_build_array(t,executor,'compensate',e,command_key));
    SELECT * INTO x FROM reconciliation_exceptions WHERE tenant_id=t AND id=e FOR UPDATE;
    IF NOT FOUND THEN RETURN '{"result":"RESOURCE_NOT_FOUND"}'; END IF;
    SELECT * INTO prior FROM exception_outcomes WHERE tenant_id=t AND exception_id=e AND key_digest=digest_key;
    IF FOUND THEN
        IF prior.decision->>'operator' IS DISTINCT FROM executor::text OR prior.fingerprint<>request_hash THEN RETURN '{"result":"IDEMPOTENCY_CONFLICT"}'; END IF;
        RETURN jsonb_build_object('result',CASE WHEN prior.replay_until<=clock_timestamp()
            THEN 'IDEMPOTENCY_REPLAY_EXPIRED' ELSE prior.result END,'posting_id',prior.decision->'posting_id');
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('reconciliation/'||t::text,0));
    SELECT * INTO prior FROM exception_outcomes WHERE tenant_id=t
        AND decision->>'action'='compensate' AND decision->>'operator'=executor::text
        AND decision->>'client_reference'=client_reference::text;
    IF FOUND THEN
        IF prior.fingerprint<>request_hash THEN RETURN '{"result":"CLIENT_REFERENCE_CONFLICT"}'; END IF;
        INSERT INTO exception_outcomes VALUES(t,e,digest_key,request_hash,prior.result,prior.resulting_version,
            prior.evidence_run,prior.evidence_digest,prior.decision || '{"action":"compensation_replay"}'::jsonb,prior.replay_until);
        RETURN jsonb_build_object('result',CASE WHEN prior.replay_until<=clock_timestamp()
            THEN 'IDEMPOTENCY_REPLAY_EXPIRED' ELSE prior.result END,'posting_id',prior.decision->'posting_id');
    END IF;
    SELECT * INTO fresh FROM reconciliation_runs WHERE tenant_id=t AND id=evidence FOR SHARE;
    IF NOT FOUND THEN RETURN '{"result":"RESOURCE_NOT_FOUND"}'; END IF;
    IF x.version IS DISTINCT FROM expected THEN outcome:='VERSION_CONFLICT';
    ELSIF executor=(fresh.source_watermarks->>'requested_by')::uuid AND compensation_verified(x,fresh) THEN
        SELECT d.account_id payer,c.account_id payee,i.amount_minor,i.currency INTO original
        FROM ledger_postings p JOIN transfer_intents i ON (i.tenant_id,i.id)=(p.tenant_id,p.transfer_id)
        JOIN ledger_entries d ON (d.tenant_id,d.posting_id)=(p.tenant_id,p.id) AND d.direction='DEBIT'
        JOIN ledger_entries c ON (c.tenant_id,c.posting_id)=(p.tenant_id,p.id) AND c.direction='CREDIT'
        WHERE p.tenant_id=t AND p.id=x.posting_id AND p.posting_type='PAYMENT' AND i.state='POSTED'
          AND i.payer_account_id=d.account_id AND i.amount_minor=d.amount_minor AND i.amount_minor=c.amount_minor
          AND i.currency=d.currency AND i.currency=c.currency
          AND fresh.totals#>'{provider,exceptions,0,provider_amount_minor}'=to_jsonb(i.amount_minor)
          AND fresh.totals#>>'{provider,exceptions,0,provider_currency}'=i.currency
          AND fresh.totals#>>'{provider,exceptions,0,provider_transfer_id}'=i.id::text;
        IF FOUND THEN
            BEGIN
                receipt:=gen_random_uuid();
                PERFORM post_journal(receipt,'COMPENSATION',e,original.payee,original.payer,
                    original.amount_minor,original.currency,trace,x.posting_id);
                IF (fresh.totals#>>'{provider,watermark}')::timestamptz<clock_timestamp()-interval '5 minutes'
                    THEN RAISE EXCEPTION 'EXPIRED_PROOF' USING ERRCODE='23514'; END IF;
                INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
                VALUES(t,gen_random_uuid(),(fresh.source_watermarks->>'requested_by')::uuid,'PAYMENT_COMPENSATED',e,
                    x.proposal_digest,contract_digest(jsonb_build_array(receipt,x.posting_id,evidence)),trace,clock_timestamp(),'FINANCIAL');
                outcome:='OK';
            EXCEPTION WHEN check_violation THEN
                IF SQLERRM NOT IN ('INSUFFICIENT_FUNDS','EXPIRED_PROOF') THEN RAISE; END IF;
                receipt:=NULL;
                outcome:=CASE WHEN SQLERRM='INSUFFICIENT_FUNDS' THEN 'INSUFFICIENT_FUNDS' ELSE 'STATE_CONFLICT' END;
            END;
        END IF;
    END IF;
    INSERT INTO exception_outcomes VALUES(t,e,digest_key,request_hash,outcome,x.version,evidence,exception_source(t,evidence),
        jsonb_build_object('action','compensate','posting_id',receipt,'original',x.posting_id,'approval',x.approval,
            'reviewer',x.reviewer,'operator',executor,'client_reference',client_reference),clock_timestamp()+interval '168 hours');
    RETURN jsonb_build_object('result',outcome,'posting_id',receipt);
END $$;
REVOKE ALL ON FUNCTION compensate_payment FROM PUBLIC;
GRANT EXECUTE ON FUNCTION compensate_payment TO sentinel_compensator;

CREATE OR REPLACE FUNCTION settlement_verified(x reconciliation_exceptions, fresh reconciliation_runs)
RETURNS boolean LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    data jsonb:=fresh.totals;
    provider jsonb:=data->'provider';
    watermark timestamptz:=(provider->>'watermark')::timestamptz;
    pin text:=exception_source(x.tenant_id,x.run_id);
    exact jsonb;
    verified boolean;
BEGIN
    IF x.state<>'APPROVED'
       OR x.proposed_by IS NULL OR x.reviewer IS NULL OR x.proposed_by=x.reviewer
       OR x.assigned_analyst IS DISTINCT FROM x.proposed_by OR x.assigned_reviewer IS DISTINCT FROM x.reviewer
       OR pin IS NULL OR x.proposal_digest IS NULL OR x.approval->>'sha256' IS DISTINCT FROM x.proposal_digest::text
       OR x.proposal_digest IS DISTINCT FROM contract_digest(jsonb_build_array(x.tenant_id,x.id,x.version-1,
            x.run_id,pin,x.proposed_by,x.proposal)) THEN RETURN false; END IF;
    IF fresh.scope<>'ADMIN_INTEGRATED' OR fresh.state<>'COMPLETED' OR fresh.tenant_id<>x.tenant_id
       OR fresh.cutoff<=x.updated_at OR watermark IS NULL OR watermark<=x.updated_at
       OR watermark NOT BETWEEN clock_timestamp()-interval '5 minutes' AND fresh.cutoff
       OR fresh.cutoff>clock_timestamp() OR data->>'tenant_id' IS DISTINCT FROM x.tenant_id::text
       OR (data->>'cutoff')::timestamptz IS DISTINCT FROM fresh.cutoff
       OR exception_source(x.tenant_id,fresh.id) IS NULL
       OR EXISTS (SELECT FROM reconciliation_runs r WHERE r.tenant_id=x.tenant_id AND r.id<>fresh.id
           AND r.cutoff>=fresh.cutoff AND r.scope IN ('ADMIN_INTEGRATED','INTEGRATED_OBSERVATION'))
       OR EXISTS (
           SELECT FROM (
               SELECT totals AS report FROM reconciliation_runs
               WHERE tenant_id=x.tenant_id AND scope='INTEGRATED_OBSERVATION'
               UNION ALL
               SELECT report FROM reconciliation_sources WHERE tenant_id=x.tenant_id
           ) sources
           WHERE (report#>>'{provider,watermark}')::timestamptz>watermark
              OR ((report#>>'{provider,watermark}')::timestamptz=watermark
                  AND report#>>'{provider,statement_sha256}' IS DISTINCT FROM provider->>'statement_sha256'))
       OR EXISTS (SELECT FROM reconciliation_exceptions WHERE tenant_id=x.tenant_id AND run_id=fresh.id)
       THEN RETURN false; END IF;
    IF data->'errors' IS DISTINCT FROM '{"balances":0,"journals":0,"payments":0,"missing_changes":0,
        "extra_changes":0,"missing_events":0,"extra_events":0,"unpublished":0,"missing_inbox":0,
        "extra_inbox":0,"projection_mismatch":0,"provider":0}'::jsonb
       OR provider->'exceptions' IS DISTINCT FROM '[]'::jsonb
       OR (provider->>'matched')::bigint+coalesce((provider->>'compensated')::bigint,0) IS DISTINCT FROM (data->>'payments')::bigint
       OR coalesce((provider->>'compensated')::bigint,0)<>(SELECT count(*) FROM ledger_postings
           WHERE tenant_id=x.tenant_id AND posting_type='COMPENSATION')
       OR data#>'{live,expected}' IS DISTINCT FROM data#>'{live,observed}'
       OR coalesce((data#>>'{live,expected}')::bigint,0)<=0
       OR data->'postings' IS DISTINCT FROM to_jsonb((SELECT count(*) FROM ledger_postings WHERE tenant_id=x.tenant_id))
       OR data->'payments' IS DISTINCT FROM to_jsonb((SELECT count(*) FROM ledger_postings
           WHERE tenant_id=x.tenant_id AND posting_type='PAYMENT'))
       OR data->'totals' IS DISTINCT FROM (SELECT jsonb_agg(to_jsonb(v) ORDER BY currency) FROM (
           SELECT currency,count(*) entries,sum(amount_minor) FILTER(WHERE direction='DEBIT') debit,
               sum(amount_minor) FILTER(WHERE direction='CREDIT') credit FROM ledger_entries WHERE tenant_id=x.tenant_id
               GROUP BY currency) v)
       OR EXISTS (SELECT FROM jsonb_array_elements(data->'totals') v WHERE v->'debit' IS DISTINCT FROM v->'credit')
       THEN RETURN false; END IF;
    PERFORM FROM accounts WHERE tenant_id=x.tenant_id ORDER BY id FOR SHARE;
    PERFORM FROM account_balance_snapshots WHERE tenant_id=x.tenant_id ORDER BY account_id FOR SHARE;
    IF EXISTS (SELECT FROM derived_balance_drift(x.tenant_id))
       OR data->'postings' IS DISTINCT FROM to_jsonb((SELECT count(*) FROM ledger_postings WHERE tenant_id=x.tenant_id))
       THEN RETURN false; END IF;
    IF x.difference_type='BALANCES' THEN
        verified:=x.resolution='REBUILD_BALANCES' AND x.proposal->>'resolution_code'=x.resolution
            AND x.posting_id IS NULL AND x.provider_reference IS NULL
            AND EXISTS (
                SELECT FROM exception_outcomes o
                JOIN reconciliation_runs original ON (original.tenant_id,original.id)=(o.tenant_id,o.evidence_run)
                JOIN audit_log a ON (a.tenant_id,a.resource_ref)=(o.tenant_id,o.exception_id)
                WHERE o.tenant_id=x.tenant_id AND o.exception_id=x.id AND o.result='OK'
                  AND o.resulting_version=x.version AND o.evidence_run=x.run_id AND o.evidence_digest=pin
                  AND o.decision->>'action'='rebuild_balances' AND o.decision->'approval'=x.approval
                  AND o.decision->>'reviewer'=x.reviewer::text
                  AND o.decision->'plan'=original.totals->'balance_rebuild'
                  AND a.action='BALANCES_REBUILT' AND a.before_hash=o.decision#>>'{plan,digest}'
                  AND a.after_hash=contract_digest(jsonb_build_array(pin,(o.decision#>>'{plan,count}')::bigint,x.proposal_digest))
                  AND a.at>=x.updated_at AND a.at<fresh.cutoff AND a.at<watermark);
    ELSIF x.resolution='COMPENSATE' THEN
        verified:=x.difference_type='FAILED' AND x.provider_reference=x.posting_id::text AND EXISTS (
            SELECT FROM ledger_postings p
            JOIN transfer_intents i ON (i.tenant_id,i.id)=(p.tenant_id,p.transfer_id)
            JOIN ledger_postings c ON (c.tenant_id,c.reversal_of)=(p.tenant_id,p.id)
            JOIN exception_outcomes o ON (o.tenant_id,o.exception_id)=(c.tenant_id,c.operation_ref)
            JOIN reconciliation_exceptions parent ON (parent.tenant_id,parent.id)=(o.tenant_id,o.exception_id)
            JOIN audit_log a ON (a.tenant_id,a.resource_ref)=(o.tenant_id,o.exception_id)
            WHERE p.tenant_id=x.tenant_id AND p.id=x.posting_id AND p.posting_type='PAYMENT'
              AND c.posting_type='COMPENSATION' AND c.posted_at<watermark
              AND parent.posting_id=x.posting_id AND parent.resolution='COMPENSATE'
              AND (parent.id=x.id OR (parent.state='RECONCILED' AND o.evidence_run=x.run_id))
              AND x.proposal->>'resolution_code'=x.resolution
              AND x.proposal->'evidence_refs'=jsonb_build_array(x.run_id)
              AND o.result='OK' AND o.decision->>'action'='compensate' AND o.decision->>'posting_id'=c.id::text
              AND a.action='PAYMENT_COMPENSATED' AND a.actor_ref::text=o.decision->>'operator'
              AND a.before_hash=parent.proposal_digest AND a.at<watermark
              AND a.after_hash=contract_digest(jsonb_build_array(c.id,p.id,o.evidence_run))
              AND provider->'compensation'=jsonb_build_object('reference',p.id,'transfer_id',p.transfer_id,
                  'amount_minor',i.amount_minor,'currency',i.currency,'status','FAILED','posting_id',c.id));
    ELSE
        IF x.posting_id IS NULL OR x.provider_reference IS DISTINCT FROM x.posting_id::text THEN RETURN false; END IF;
        SELECT jsonb_build_object('reference',p.id,'transfer_id',p.transfer_id,'amount_minor',i.amount_minor,
            'currency',i.currency,'status','SETTLED') INTO exact
        FROM ledger_postings p JOIN transfer_intents i ON (i.tenant_id,i.id)=(p.tenant_id,p.transfer_id)
        WHERE p.tenant_id=x.tenant_id AND p.id=x.posting_id AND p.posting_type='PAYMENT' AND p.posted_at<=watermark;
        verified:=exact IS NOT NULL AND provider->'settlement' IS NOT DISTINCT FROM exact;
    END IF;
    RETURN verified AND watermark>=clock_timestamp()-interval '5 minutes';
END $$;
REVOKE ALL ON FUNCTION settlement_verified FROM PUBLIC;
