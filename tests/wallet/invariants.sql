DO $$
BEGIN
    ASSERT NOT EXISTS (
        SELECT FROM ledger_postings p LEFT JOIN ledger_entries e ON (p.tenant_id,p.id)=(e.tenant_id,e.posting_id)
        GROUP BY p.tenant_id,p.id,e.currency HAVING count(e.id)<>2 OR
            sum(CASE WHEN direction='CREDIT' THEN amount_minor ELSE -amount_minor END)<>0
    );
    ASSERT NOT EXISTS (
        SELECT FROM accounts a LEFT JOIN account_balance_snapshots s
           ON (s.tenant_id,s.account_id,s.currency)=(a.tenant_id,a.id,a.currency)
        LEFT JOIN ledger_entries e ON (a.tenant_id,a.id,a.currency)=(e.tenant_id,e.account_id,e.currency)
        GROUP BY a.tenant_id,a.id,a.ledger_seq,a.normal_side,s.as_of_posting_seq,s.materialized_balance_minor,s.reconciliation_status
        HAVING s.reconciliation_status IS DISTINCT FROM 'HEALTHY'
            OR coalesce(sum(CASE WHEN e.direction=a.normal_side THEN e.amount_minor ELSE -e.amount_minor END),0)
            IS DISTINCT FROM s.materialized_balance_minor OR s.materialized_balance_minor<0 OR s.as_of_posting_seq<>a.ledger_seq
            OR count(distinct e.account_posting_seq)<>a.ledger_seq OR coalesce(max(e.account_posting_seq),0)<>a.ledger_seq
    ), 'account balance invariant failed';
    ASSERT NOT EXISTS (
        SELECT FROM transfer_intents i LEFT JOIN ledger_postings p
          ON (i.tenant_id,i.id)=(p.tenant_id,p.transfer_id)
        WHERE (i.state='POSTED')<>(p.id IS NOT NULL)
    );
    ASSERT NOT EXISTS (
        SELECT FROM ledger_postings p WHERE posting_type='PAYMENT' AND (
          (SELECT count(*) FROM payment_authorizations a WHERE a.tenant_id=p.tenant_id
            AND a.intent_id=p.transfer_id AND a.consumed_at IS NOT NULL)<>1 OR
          (SELECT count(*) FROM outbox o WHERE o.tenant_id=p.tenant_id AND o.correlation_id=p.transfer_id
            AND o.event_type='payments.posted.v1')<>1 OR
          (SELECT count(*) FROM wallet_results r WHERE r.tenant_id=p.tenant_id AND r.transfer_id=p.transfer_id
            AND r.response->>'receipt_id'=p.id::text)<>1 OR
          (SELECT count(*) FROM audit_log l WHERE l.tenant_id=p.tenant_id AND l.resource_ref=p.transfer_id
            AND l.action='payments.posted.v1')<>1)
    );
    ASSERT NOT EXISTS (
        SELECT FROM ledger_entries e WHERE (SELECT count(*) FROM outbox o WHERE
            (o.tenant_id,o.aggregate_id,o.aggregate_version)=(e.tenant_id,e.account_id,e.account_posting_seq)
            AND o.event_type='account.ledger.changed.v1' AND o.payload->>'posting_id'=e.posting_id::text)<>1
    );
END $$;
