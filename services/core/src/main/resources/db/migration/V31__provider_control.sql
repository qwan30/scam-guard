CREATE FUNCTION reconciliation_payments(t uuid)
RETURNS TABLE(reference uuid,transfer_id uuid,amount_minor bigint,currency text,posted_at timestamptz)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_reconcile_'||t::text THEN
        RAISE EXCEPTION 'FORBIDDEN';
    END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    RETURN QUERY
        SELECT p.id,p.transfer_id,i.amount_minor::bigint,i.currency::text,p.posted_at
        FROM ledger_postings p JOIN transfer_intents i ON (i.tenant_id,i.id)=(p.tenant_id,p.transfer_id)
        WHERE p.tenant_id=t AND p.posting_type='PAYMENT' ORDER BY p.id;
END $$;
REVOKE ALL ON FUNCTION reconciliation_payments(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION reconciliation_payments(uuid) TO sentinel_reconcile;
