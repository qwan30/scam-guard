DO $$ BEGIN
    ASSERT (SELECT count(*) = 2 FROM ledger_postings);
    ASSERT (SELECT count(*) = 4 FROM ledger_entries);
    ASSERT (SELECT count(*) = 6 FROM outbox);
    ASSERT (SELECT count(*) = 1 FROM audit_tombstones);
    ASSERT NOT EXISTS (SELECT FROM audit_log);
    ASSERT NOT EXISTS (SELECT FROM ledger_entries GROUP BY tenant_id,posting_id,currency
       HAVING sum(CASE WHEN direction='DEBIT' THEN amount_minor ELSE -amount_minor END) <> 0);
    ASSERT NOT EXISTS (SELECT FROM account_balance_snapshots WHERE materialized_balance_minor <> 0);
    ASSERT NOT EXISTS (SELECT FROM information_schema.columns WHERE table_schema='public'
        AND table_name='reports' AND column_name='case_id');
END $$;
SET ROLE sentinel_core;
DO $$ BEGIN ASSERT NOT EXISTS (SELECT FROM users); END $$;
