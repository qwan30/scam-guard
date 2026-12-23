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
