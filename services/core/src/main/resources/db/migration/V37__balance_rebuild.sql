CREATE FUNCTION derived_balance_drift(t uuid)
RETURNS TABLE(account_id uuid,currency text,seq bigint,amount bigint,valid boolean,prior_hash text)
LANGUAGE sql STABLE SET search_path=pg_catalog,public,pg_temp AS $$
    WITH balances AS (
        SELECT e.account_id,e.currency,count(DISTINCT e.account_posting_seq) n,
            max(e.account_posting_seq) last_seq,
            sum(CASE WHEN e.direction=a.normal_side THEN e.amount_minor ELSE -e.amount_minor END) amount
        FROM ledger_entries e JOIN accounts a ON (a.tenant_id,a.id)=(e.tenant_id,e.account_id)
        WHERE e.tenant_id=t GROUP BY e.account_id,e.currency
    )
    SELECT a.id,a.currency::text,a.ledger_seq,coalesce(b.amount,0)::bigint,
        coalesce(b.n,0)=a.ledger_seq AND coalesce(b.last_seq,0)=a.ledger_seq
        AND (a.account_type<>'WALLET' OR coalesce(b.amount,0)>=0),
        contract_digest(jsonb_build_array(s.account_id,s.materialized_balance_minor,s.as_of_posting_seq,
            s.reconciliation_status,s.updated_at))
    FROM accounts a LEFT JOIN balances b ON (b.account_id,b.currency)=(a.id,a.currency)
    LEFT JOIN account_balance_snapshots s ON (s.tenant_id,s.account_id,s.currency)=(t,a.id,a.currency)
    WHERE a.tenant_id=t AND (s.account_id IS NULL OR s.reconciliation_status<>'HEALTHY'
        OR s.as_of_posting_seq<>a.ledger_seq OR coalesce(b.n,0)<>a.ledger_seq
        OR coalesce(b.last_seq,0)<>a.ledger_seq OR coalesce(b.amount,0)<>s.materialized_balance_minor
        OR (a.account_type='WALLET' AND b.amount<0))
$$;
REVOKE ALL ON FUNCTION derived_balance_drift FROM PUBLIC;

CREATE FUNCTION balance_rebuild_plan(t uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF t IS NULL OR session_user::text NOT IN ('sg_reconcile_'||t::text,'sg_observer_'||t::text)
        THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    PERFORM set_config('TimeZone','UTC',true);
    IF NOT EXISTS (SELECT FROM tenants WHERE id=t AND status='ACTIVE') THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    RETURN (SELECT jsonb_build_object('count',count(*),'valid',bool_and(valid),
        'digest',contract_digest(jsonb_agg(to_jsonb(d) ORDER BY account_id))) FROM derived_balance_drift(t) d);
END $$;
REVOKE ALL ON FUNCTION balance_rebuild_plan FROM PUBLIC;
GRANT EXECUTE ON FUNCTION balance_rebuild_plan TO sentinel_reconcile;

CREATE FUNCTION rebuild_balances(t uuid,e uuid,expected bigint,command_key text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    x reconciliation_exceptions%ROWTYPE;
    r reconciliation_runs%ROWTYPE;
    prior exception_outcomes%ROWTYPE;
    digest_key text:=contract_digest(jsonb_build_array(session_user,'rebuild_balances',command_key));
    request_hash text:=contract_digest(jsonb_build_array(t,e,expected));
    outcome text:='STATE_CONFLICT';
    plan jsonb;
    pin text;
    changed bigint;
    stamp timestamptz;
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_observer_'||t::text THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'FORBIDDEN'; END IF;
    IF command_key IS NULL OR command_key !~ '^[!-~]{16,128}$' THEN RETURN 'IDEMPOTENCY_KEY_REQUIRED'; END IF;
    IF current_setting('transaction_isolation')<>'read committed' THEN RETURN 'STATE_CONFLICT'; END IF;
    SELECT * INTO x FROM reconciliation_exceptions WHERE tenant_id=t AND id=e FOR UPDATE;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    SELECT * INTO prior FROM exception_outcomes WHERE tenant_id=t AND exception_id=e AND key_digest=digest_key;
    IF FOUND THEN
        IF prior.fingerprint<>request_hash THEN RETURN 'IDEMPOTENCY_CONFLICT'; END IF;
        IF prior.replay_until<=clock_timestamp() THEN RETURN 'IDEMPOTENCY_REPLAY_EXPIRED'; END IF;
        RETURN prior.result;
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('reconciliation/'||t::text,0));
    SELECT * INTO r FROM reconciliation_runs WHERE tenant_id=t AND id=x.run_id FOR SHARE;
    pin:=exception_source(t,x.run_id);
    IF x.version IS DISTINCT FROM expected THEN outcome:='VERSION_CONFLICT';
    ELSIF x.state='APPROVED' AND x.difference_type='BALANCES' AND x.resolution='REBUILD_BALANCES'
        AND x.proposed_by=x.assigned_analyst AND x.reviewer=x.assigned_reviewer AND x.proposed_by<>x.reviewer
        AND x.approval->>'sha256'=x.proposal_digest AND x.proposal->>'resolution_code'=x.resolution
        AND x.proposal->'evidence_refs'=jsonb_build_array(x.run_id)
        AND pin IS NOT NULL AND r.scope='ADMIN_INTEGRATED'
        AND x.proposal_digest=contract_digest(jsonb_build_array(t,e,x.version-1,x.run_id,pin,x.proposed_by,x.proposal))
        AND NOT EXISTS (SELECT FROM reconciliation_runs WHERE tenant_id=t AND id<>r.id AND cutoff>=r.cutoff)
        AND (r.totals->'errors')-'balances'::text='{"journals":0,"payments":0,"missing_changes":0,"extra_changes":0,
            "missing_events":0,"extra_events":0,"unpublished":0,"missing_inbox":0,"extra_inbox":0,
            "projection_mismatch":0,"provider":0}'::jsonb
        AND NOT EXISTS (SELECT FROM exception_outcomes WHERE tenant_id=t AND exception_id=e
            AND result='OK' AND decision->>'action'='rebuild_balances' AND resulting_version=expected)
    THEN
        PERFORM FROM accounts WHERE tenant_id=t ORDER BY id FOR UPDATE;
        PERFORM FROM account_balance_snapshots WHERE tenant_id=t ORDER BY account_id FOR UPDATE;
        plan:=balance_rebuild_plan(t);
        IF plan=r.totals->'balance_rebuild' AND plan->'valid'='true'::jsonb
            AND plan->'count'=r.totals#>'{errors,balances}' AND (plan->>'count')::bigint>0
            AND r.totals->'postings'=to_jsonb((SELECT count(*) FROM ledger_postings WHERE tenant_id=t))
            AND NOT EXISTS (SELECT FROM ledger_postings p LEFT JOIN ledger_entries l
                ON (p.tenant_id,p.id)=(l.tenant_id,l.posting_id) WHERE p.tenant_id=t GROUP BY p.id
                HAVING count(l.id)<>2 OR count(DISTINCT l.currency)<>1 OR count(DISTINCT l.account_id)<>2
                    OR sum(CASE WHEN l.direction='DEBIT' THEN l.amount_minor ELSE -l.amount_minor END)<>0)
        THEN
            stamp:=clock_timestamp();
            INSERT INTO account_balance_snapshots(tenant_id,account_id,currency,materialized_balance_minor,
                as_of_posting_seq,reconciliation_status,reconciled_at,updated_at)
            SELECT t,d.account_id,d.currency,d.amount,d.seq,'HEALTHY',stamp,stamp FROM derived_balance_drift(t) d
            ON CONFLICT(tenant_id,account_id,currency) DO UPDATE SET
                materialized_balance_minor=excluded.materialized_balance_minor,
                as_of_posting_seq=excluded.as_of_posting_seq,reconciliation_status='HEALTHY',
                reconciled_at=stamp,updated_at=stamp;
            GET DIAGNOSTICS changed=ROW_COUNT;
            IF changed<>(plan->>'count')::bigint OR EXISTS (SELECT FROM derived_balance_drift(t))
                THEN RAISE EXCEPTION 'REBUILD_INCOMPLETE'; END IF;
            INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
            VALUES(t,gen_random_uuid(),md5(session_user::text)::uuid,'BALANCES_REBUILT',e,plan->>'digest',
                contract_digest(jsonb_build_array(pin,changed,x.proposal_digest)),replace(e::text,'-',''),stamp,'FINANCIAL');
            outcome:='OK';
        END IF;
    END IF;
    INSERT INTO exception_outcomes VALUES(t,e,digest_key,request_hash,outcome,x.version,x.run_id,pin,
        jsonb_build_object('action','rebuild_balances','plan',plan,'approval',x.approval,'reviewer',x.reviewer),
        clock_timestamp()+interval '168 hours');
    RETURN outcome;
END $$;
REVOKE ALL ON FUNCTION rebuild_balances FROM PUBLIC;
GRANT EXECUTE ON FUNCTION rebuild_balances TO sentinel_observer;
