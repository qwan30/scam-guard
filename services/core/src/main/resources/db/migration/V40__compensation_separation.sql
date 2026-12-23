CREATE OR REPLACE FUNCTION compensation_verified(x reconciliation_exceptions, fresh reconciliation_runs)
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
    IF NOT EXISTS (
        SELECT FROM ledger_postings p
        JOIN transfer_intents i ON (i.tenant_id,i.id)=(p.tenant_id,p.transfer_id)
        JOIN decision_dependencies dep ON (dep.tenant_id,dep.decision_id)=(i.tenant_id,i.current_decision_id)
        JOIN ledger_entries l ON (l.tenant_id,l.posting_id)=(p.tenant_id,p.id)
        JOIN accounts a ON (a.tenant_id,a.id)=(l.tenant_id,l.account_id)
        WHERE p.tenant_id=x.tenant_id AND p.id=x.posting_id AND l.direction='CREDIT'
          AND dep.resource_type='RECIPIENT' AND dep.resource_id=i.recipient_ref::text
          AND dep.destination_account_id=a.id AND dep.destination_owner_id=a.owner_id
    ) THEN RETURN false; END IF;
    -- Account ownership is checked under the same locks as the balance control.
    IF EXISTS (
        SELECT FROM ledger_entries l
        JOIN accounts a ON (a.tenant_id,a.id)=(l.tenant_id,l.account_id)
        WHERE l.tenant_id=x.tenant_id AND l.posting_id=x.posting_id
          AND a.owner_id IN (operator_id,x.proposed_by,x.reviewer)
    ) THEN RETURN false; END IF;
    IF EXISTS (SELECT FROM derived_balance_drift(x.tenant_id))
       OR data->'postings' IS DISTINCT FROM to_jsonb((SELECT count(*) FROM ledger_postings WHERE tenant_id=x.tenant_id))
       THEN RETURN false; END IF;
    RETURN watermark>=clock_timestamp()-interval '5 minutes';
END $$;
REVOKE ALL ON FUNCTION compensation_verified FROM PUBLIC;

CREATE OR REPLACE FUNCTION exception_access(sid uuid, jwt_expiry timestamptz,e uuid,approving boolean) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    u uuid := current_setting('app.user_id')::uuid;
    until_time timestamptz;
BEGIN
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    PERFORM FROM users WHERE tenant_id=t AND id=u AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    SELECT least(expires_at,jwt_expiry) INTO until_time FROM wallet_sessions
      WHERE tenant_id=t AND user_id=u AND id=sid AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND OR jwt_expiry IS NULL OR until_time<=clock_timestamp() THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    PERFORM FROM role_grants WHERE tenant_id=t AND user_id=u AND role=CASE WHEN approving THEN 'REVIEWER' ELSE 'ANALYST' END AND scope='RECONCILIATION'
        AND granted_at<=clock_timestamp() AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM FROM reconciliation_exceptions WHERE tenant_id=t AND id=e
        AND (CASE WHEN approving THEN assigned_reviewer ELSE assigned_analyst END)=u
        AND (NOT approving OR proposed_by IS DISTINCT FROM u);
    IF NOT FOUND OR approving IS NULL THEN RETURN 'FORBIDDEN'; END IF;
    IF EXISTS (
        SELECT FROM reconciliation_exceptions x
        JOIN ledger_postings p ON (p.tenant_id,p.id)=(x.tenant_id,x.posting_id)
        JOIN transfer_intents i ON (i.tenant_id,i.id)=(p.tenant_id,p.transfer_id)
        JOIN decision_dependencies dep ON (dep.tenant_id,dep.decision_id)=(i.tenant_id,i.current_decision_id)
        WHERE x.tenant_id=t AND x.id=e AND dep.resource_type='RECIPIENT'
          AND u IN (i.principal_id,dep.destination_owner_id)
    ) THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM set_config('app.valid_until',until_time::text,true);
    RETURN 'OK';
END $$;
