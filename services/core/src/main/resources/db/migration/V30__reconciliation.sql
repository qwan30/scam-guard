DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_reconcile') THEN
        CREATE ROLE sentinel_reconcile NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_reconcile'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_reconcile'::regrole) THEN
        RAISE EXCEPTION 'unsafe reconciliation role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sentinel_reconcile;

CREATE FUNCTION reconcile_core(t uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE result jsonb;
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_reconcile_'||t::text THEN
        RAISE EXCEPTION 'FORBIDDEN';
    END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    IF NOT EXISTS (SELECT FROM tenants WHERE id=t) THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    WITH entries AS (
        SELECT e.*, CASE WHEN e.direction=a.normal_side THEN e.amount_minor ELSE -e.amount_minor END delta
        FROM ledger_entries e JOIN accounts a ON (a.tenant_id,a.id)=(e.tenant_id,e.account_id)
        WHERE e.tenant_id=t
    ), balances AS (
        SELECT account_id,currency,count(DISTINCT account_posting_seq) n,max(account_posting_seq) last_seq,sum(delta) amount
        FROM entries GROUP BY account_id,currency
    ), broken AS (
        SELECT a.id FROM accounts a
        LEFT JOIN account_balance_snapshots s ON (s.tenant_id,s.account_id,s.currency)=(t,a.id,a.currency)
        LEFT JOIN balances b ON (b.account_id,b.currency)=(a.id,a.currency)
        WHERE a.tenant_id=t AND (s.account_id IS NULL OR s.reconciliation_status<>'HEALTHY'
            OR s.as_of_posting_seq<>a.ledger_seq OR coalesce(b.n,0)<>a.ledger_seq
            OR coalesce(b.last_seq,0)<>a.ledger_seq OR coalesce(b.amount,0)<>s.materialized_balance_minor
            OR (a.account_type='WALLET' AND b.amount<0))
    ), sides AS (
        SELECT posting_id,count(*) n,min(currency) currency,count(DISTINCT currency) units,
            sum(amount_minor) FILTER(WHERE direction='DEBIT') debit,
            sum(amount_minor) FILTER(WHERE direction='CREDIT') credit,
            max(account_id::text) FILTER(WHERE direction='DEBIT') payer,
            max(account_id::text) FILTER(WHERE direction='CREDIT') recipient
        FROM entries GROUP BY posting_id
    ), journals AS (
        SELECT p.*,coalesce(p.transfer_id,p.operation_ref) op,s.n,s.currency,s.units,s.debit,s.credit,s.payer,s.recipient
        FROM ledger_postings p LEFT JOIN sides s ON s.posting_id=p.id WHERE p.tenant_id=t
    ), consumed AS (
        SELECT intent_id,count(*) n FROM payment_authorizations WHERE tenant_id=t AND consumed_at IS NOT NULL GROUP BY intent_id
    ), receipts AS (
        SELECT transfer_id,count(*) n,max(response->>'receipt_id') receipt,
            max(principal_id::text) principal,max(response::text)::jsonb body FROM wallet_results
        WHERE tenant_id=t AND response ? 'receipt_id' GROUP BY transfer_id
    ), audits AS (
        SELECT resource_ref,count(*) n FROM audit_log WHERE tenant_id=t AND action='payments.posted.v1' GROUP BY resource_ref
    ), payment_errors AS (
        SELECT i.id FROM transfer_intents i
        LEFT JOIN journals j ON j.transfer_id=i.id
        LEFT JOIN consumed c ON c.intent_id=i.id
        LEFT JOIN payment_authorizations a ON a.tenant_id=t AND a.decision_id=i.current_decision_id AND a.consumed_at IS NOT NULL
        LEFT JOIN receipts r ON r.transfer_id=i.id
        LEFT JOIN audits l ON l.resource_ref=i.id
        WHERE i.tenant_id=t AND ((i.state='POSTED')<>(j.id IS NOT NULL)
            OR (j.id IS NULL AND (c.n IS NOT NULL OR r.n IS NOT NULL OR l.n IS NOT NULL))
            OR (j.id IS NOT NULL AND (c.n IS DISTINCT FROM 1 OR a.intent_id IS DISTINCT FROM i.id
                OR a.intent_hash<>i.intent_hash OR a.intent_version<>i.intent_version OR a.invalidated_at IS NOT NULL
                OR a.consumed_at>=a.expires_at OR i.amount_minor IS DISTINCT FROM j.debit
                OR i.currency IS DISTINCT FROM j.currency OR i.payer_account_id::text IS DISTINCT FROM j.payer
                OR NOT EXISTS (SELECT FROM decision_dependencies d WHERE d.tenant_id=t
                    AND d.decision_id=i.current_decision_id AND d.resource_type='RECIPIENT'
                    AND d.resource_id=i.recipient_ref::text AND d.destination_account_id::text=j.recipient)
                OR r.principal IS DISTINCT FROM i.principal_id::text
                OR NOT (r.body @> jsonb_build_object('transfer_id',i.id,'state','POSTED','intent_version',i.intent_version,
                    'state_version',i.state_version,'amount_minor',i.amount_minor,'currency',i.currency))
                OR r.n IS DISTINCT FROM 1 OR r.receipt IS DISTINCT FROM j.id::text OR l.n IS DISTINCT FROM 1)))
    ), expected AS (
        SELECT 'payments.posted.v1' topic,op aggregate_id,op correlation_id,
            coalesce(i.state_version,1) seq,format('["%s","%s"]',t,op) routing,
            jsonb_build_object('transfer_or_operation_id',op,'posting_id',j.id,'amount_minor',debit,
                'currency',j.currency,'payer_ref',j.payer,'recipient_ref',j.recipient) payload FROM journals j
        LEFT JOIN transfer_intents i ON i.tenant_id=t AND i.id=j.transfer_id
        UNION ALL
        SELECT 'account.ledger.changed.v1',e.account_id,j.op,e.account_posting_seq,format('["%s","%s"]',t,e.account_id),
            jsonb_build_object('posting_id',e.posting_id,'account_id',e.account_id,'account_posting_seq',e.account_posting_seq,
                'net_delta_minor',e.delta,'currency',e.currency)
        FROM entries e JOIN journals j ON j.id=e.posting_id
    ), actual AS (
        SELECT event_type,aggregate_id,correlation_id,aggregate_version,partition_key,payload FROM outbox
        WHERE tenant_id=t AND event_type IN ('payments.posted.v1','account.ledger.changed.v1')
    ), changes AS (
        SELECT account_id,posting_id,account_posting_seq,currency,net_delta_minor FROM account_ledger_changes WHERE tenant_id=t
    ), movements AS (
        SELECT account_id,posting_id,account_posting_seq,currency,delta FROM entries
    ), totals AS (
        SELECT currency,count(*) entries,sum(amount_minor) FILTER(WHERE direction='DEBIT') debit,
            sum(amount_minor) FILTER(WHERE direction='CREDIT') credit FROM entries GROUP BY currency
    )
    SELECT jsonb_build_object('tenant_id',t,'cutoff',transaction_timestamp(),'snapshot',pg_current_snapshot()::text,
        'accounts',(SELECT count(*) FROM accounts WHERE tenant_id=t),'postings',(SELECT count(*) FROM journals),
        'payments',(SELECT count(*) FROM journals WHERE transfer_id IS NOT NULL),
        'totals',coalesce((SELECT jsonb_agg(to_jsonb(totals) ORDER BY currency) FROM totals),'[]'::jsonb),
        'errors',jsonb_build_object(
            'balances',(SELECT count(*) FROM broken),
            'journals',(SELECT count(*) FROM journals WHERE n IS DISTINCT FROM 2 OR units<>1 OR payer=recipient
                OR debit IS NULL OR credit IS NULL OR debit<>credit),
            'payments',(SELECT count(*) FROM payment_errors),
            'missing_changes',(SELECT count(*) FROM (TABLE movements EXCEPT ALL TABLE changes) x),
            'extra_changes',(SELECT count(*) FROM (TABLE changes EXCEPT ALL TABLE movements) x),
            'missing_events',(SELECT count(*) FROM (TABLE expected EXCEPT ALL TABLE actual) x),
            'extra_events',(SELECT count(*) FROM (TABLE actual EXCEPT ALL TABLE expected) x))) INTO result;
    RETURN result;
END $$;
REVOKE ALL ON FUNCTION reconcile_core(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION reconcile_core(uuid) TO sentinel_reconcile;
