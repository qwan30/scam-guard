CREATE INDEX deletion_owner_history ON deletion_requests
    (tenant_id,owner,requested_at DESC,id DESC) WHERE purpose='EVIDENCE_CHECK';

CREATE FUNCTION wallet_receipt_page(after_id uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    cutoff timestamptz:='infinity';
    ids uuid[];
    result jsonb;
BEGIN
    IF after_id IS NOT NULL THEN
        SELECT requested_at INTO cutoff FROM deletion_requests
            WHERE tenant_id=t AND owner=u AND id=after_id AND purpose='EVIDENCE_CHECK';
        IF NOT FOUND THEN RETURN NULL; END IF;
    END IF;
    ids:=ARRAY(SELECT id FROM deletion_requests
        WHERE tenant_id=t AND owner=u AND purpose='EVIDENCE_CHECK'
          AND (requested_at,id)<(cutoff,after_id)
        ORDER BY requested_at DESC,id DESC LIMIT 6);
    SELECT jsonb_build_object('items',coalesce(jsonb_agg(r.representation ORDER BY x.n),'[]'::jsonb),
        'next_cursor',CASE WHEN cardinality(ids)>5 THEN ids[5] END)
    INTO result FROM unnest(ids[1:5]) WITH ORDINALITY x(id,n)
        CROSS JOIN LATERAL wallet_receipt(x.id) r
        WHERE r.result='OK';
    RETURN result;
END $$;
REVOKE ALL ON FUNCTION wallet_receipt_page(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_receipt_page(uuid) TO sentinel_wallet;
