CREATE FUNCTION lock_reconciliation_input() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended('reconciliation/'||NEW.tenant_id::text,0));
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION lock_reconciliation_input FROM PUBLIC;
CREATE TRIGGER serialize_observation BEFORE INSERT ON reconciliation_runs
FOR EACH ROW EXECUTE FUNCTION lock_reconciliation_input();
CREATE TRIGGER serialize_source BEFORE INSERT ON reconciliation_sources
FOR EACH ROW EXECUTE FUNCTION lock_reconciliation_input();

CREATE TABLE exception_outcomes (
    tenant_id uuid NOT NULL,
    exception_id uuid NOT NULL,
    key_digest sha256_hex NOT NULL,
    fingerprint sha256_hex NOT NULL,
    result text NOT NULL,
    resulting_version bigint NOT NULL,
    evidence_run uuid NOT NULL,
    evidence_digest sha256_hex,
    decision jsonb NOT NULL,
    replay_until timestamptz NOT NULL,
    PRIMARY KEY(tenant_id,exception_id,key_digest),
    FOREIGN KEY(tenant_id,exception_id) REFERENCES reconciliation_exceptions,
    FOREIGN KEY(tenant_id,evidence_run) REFERENCES reconciliation_runs
);
ALTER TABLE exception_outcomes ENABLE ROW LEVEL SECURITY;
ALTER TABLE exception_outcomes FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON exception_outcomes
USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE FUNCTION settlement_verified(x reconciliation_exceptions, fresh reconciliation_runs)
RETURNS boolean LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    data jsonb:=fresh.totals;
    provider jsonb:=data->'provider';
    watermark timestamptz:=(provider->>'watermark')::timestamptz;
    pin text:=exception_source(x.tenant_id,x.run_id);
    exact jsonb;
BEGIN
    IF x.state<>'APPROVED' OR x.posting_id IS NULL OR x.provider_reference IS DISTINCT FROM x.posting_id::text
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
       OR provider->'matched' IS DISTINCT FROM data->'payments'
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
    IF EXISTS (
    WITH entries AS (
        SELECT e.*, CASE WHEN e.direction=a.normal_side THEN e.amount_minor ELSE -e.amount_minor END delta
        FROM ledger_entries e JOIN accounts a ON (a.tenant_id,a.id)=(e.tenant_id,e.account_id)
        WHERE e.tenant_id=x.tenant_id
    ), balances AS (
        SELECT account_id,currency,count(DISTINCT account_posting_seq) n,max(account_posting_seq) last_seq,sum(delta) amount
        FROM entries GROUP BY account_id,currency
    ), broken AS (
        SELECT a.id FROM accounts a
        LEFT JOIN account_balance_snapshots s ON (s.tenant_id,s.account_id,s.currency)=(x.tenant_id,a.id,a.currency)
        LEFT JOIN balances b ON (b.account_id,b.currency)=(a.id,a.currency)
        WHERE a.tenant_id=x.tenant_id AND (s.account_id IS NULL OR s.reconciliation_status<>'HEALTHY'
            OR s.as_of_posting_seq<>a.ledger_seq OR coalesce(b.n,0)<>a.ledger_seq
            OR coalesce(b.last_seq,0)<>a.ledger_seq OR coalesce(b.amount,0)<>s.materialized_balance_minor
            OR (a.account_type='WALLET' AND b.amount<0))
    ) SELECT FROM broken) THEN RETURN false; END IF;
    SELECT jsonb_build_object('reference',p.id,'transfer_id',p.transfer_id,'amount_minor',i.amount_minor,
        'currency',i.currency,'status','SETTLED') INTO exact
    FROM ledger_postings p JOIN transfer_intents i ON (i.tenant_id,i.id)=(p.tenant_id,p.transfer_id)
    WHERE p.tenant_id=x.tenant_id AND p.id=x.posting_id AND p.posting_type='PAYMENT' AND p.posted_at<=watermark;
    RETURN exact IS NOT NULL AND provider->'settlement' IS NOT DISTINCT FROM exact;
END $$;
REVOKE ALL ON FUNCTION settlement_verified FROM PUBLIC;

CREATE FUNCTION resolve_exception(t uuid,e uuid,expected bigint,action text,evidence uuid,command_key text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    x reconciliation_exceptions%ROWTYPE;
    fresh reconciliation_runs%ROWTYPE;
    prior exception_outcomes%ROWTYPE;
    digest_key text:=contract_digest(jsonb_build_array(session_user,action,command_key));
    request_hash text:=contract_digest(jsonb_build_array(t,e,expected,action,evidence));
    outcome text:='STATE_CONFLICT';
    target text;
    pin text;
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_observer_'||t::text THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'FORBIDDEN'; END IF;
    IF command_key IS NULL OR command_key !~ '^[!-~]{16,128}$' THEN RETURN 'IDEMPOTENCY_KEY_REQUIRED'; END IF;
    IF action IS NULL OR action NOT IN ('escalate','validate_reconciled') THEN RETURN 'MALFORMED_REQUEST'; END IF;
    IF action='validate_reconciled' AND current_setting('transaction_isolation')<>'read committed'
        THEN RETURN 'STATE_CONFLICT'; END IF;
    SELECT * INTO x FROM reconciliation_exceptions WHERE tenant_id=t AND id=e FOR UPDATE;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    SELECT * INTO prior FROM exception_outcomes WHERE tenant_id=t AND exception_id=e AND key_digest=digest_key;
    IF FOUND THEN
        IF prior.fingerprint<>request_hash THEN RETURN 'IDEMPOTENCY_CONFLICT'; END IF;
        IF prior.replay_until<=clock_timestamp() THEN RETURN 'IDEMPOTENCY_REPLAY_EXPIRED'; END IF;
        RETURN prior.result;
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('reconciliation/'||t::text,0));
    SELECT * INTO fresh FROM reconciliation_runs WHERE tenant_id=t AND id=evidence FOR SHARE;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    pin:=exception_source(t,evidence);
    IF x.version IS DISTINCT FROM expected THEN outcome:='VERSION_CONFLICT';
    ELSIF action='escalate' AND x.state IN ('OPEN','INVESTIGATING','RESOLUTION_PROPOSED','APPROVED')
        AND evidence=x.run_id AND pin IS NOT NULL THEN target:='UNRESOLVED';
    ELSIF action='validate_reconciled' AND settlement_verified(x,fresh) THEN target:='RECONCILED';
    END IF;
    IF target IS NOT NULL THEN
        UPDATE reconciliation_exceptions SET state=target,version=version+1,updated_at=clock_timestamp()
            WHERE tenant_id=t AND id=e;
        outcome:='OK';
    END IF;
    INSERT INTO exception_outcomes VALUES(t,e,digest_key,request_hash,outcome,
        x.version+CASE WHEN target IS NULL THEN 0 ELSE 1 END,evidence,pin,
        jsonb_build_object('action',action,'from',x.state,'to',target,'proposal',x.proposal,
            'analyst',x.proposed_by,'reviewer',x.reviewer,'approval',x.approval),clock_timestamp()+interval '168 hours');
    RETURN outcome;
END $$;
REVOKE ALL ON FUNCTION resolve_exception FROM PUBLIC;
GRANT EXECUTE ON FUNCTION resolve_exception TO sentinel_observer;
