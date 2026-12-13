REVOKE CREATE ON SCHEMA public FROM PUBLIC;

DO $$
DECLARE
    role_name text;
    relation_name text;
    tenant_key text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['sentinel_core','sentinel_retention','sentinel_relay','sentinel_replay'] LOOP
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname=role_name) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN NOSUPERUSER NOBYPASSRLS',role_name);
        ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname=role_name AND (rolsuper OR rolbypassrls OR rolcanlogin)) THEN
            RAISE EXCEPTION 'unsafe role attributes';
        END IF;
    END LOOP;

    FOREACH relation_name IN ARRAY ARRAY[
        'tenants', 'users', 'role_grants', 'accounts',
        'recipients', 'transfer_intents', 'idempotency_keys', 'consents',
        'evidence_items', 'evidence_results', 'evidence_bindings', 'canonical_entities',
        'identity_links', 'recipient_verifications', 'reports', 'risk_tags',
        'cases', 'case_intents', 'case_reports', 'case_evidence',
        'case_actions', 'case_groups', 'review_requests', 'review_grants',
        'incidents', 'incident_intents', 'incident_outcomes', 'appeals',
        'evidence_requests', 'customer_notifications', 'labels', 'threat_feeds',
        'feature_snapshots', 'authority_epochs', 'model_versions', 'policy_versions',
        'risk_decisions', 'decision_dependencies', 'decision_reasons', 'interventions',
        'payment_authorizations', 'alert_records', 'case_group_members', 'investigation_summary',
        'relationship_query_result', 'investigation_runs', 'investigation_findings', 'tool_invocations',
        'account_balance_snapshots', 'ledger_postings', 'account_ledger_changes', 'ledger_entries',
        'outbox', 'processed_events', 'correction_jobs', 'correction_impacts',
        'reconciliation_runs', 'reconciliation_exceptions', 'integration_clients', 'host_outcomes',
        'dataset_manifests', 'experiment_runs', 'retention_exceptions', 'artifact_lineage',
        'deletion_requests', 'deletion_impacts', 'deletion_journal', 'audit_log',
        'audit_tombstones'
    ] LOOP
        tenant_key := CASE WHEN relation_name='tenants' THEN 'id' ELSE 'tenant_id' END;
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',relation_name);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',relation_name);
        EXECUTE format('CREATE POLICY tenant_scope ON %I USING (%I = nullif(current_setting(''app.tenant_id'',true),'''')::uuid)',
            relation_name,tenant_key);
        EXECUTE format('GRANT SELECT ON %I TO sentinel_core',relation_name);
        IF relation_name NOT IN ('tenants','accounts','ledger_entries','ledger_postings','account_balance_snapshots',
                                'account_ledger_changes','audit_tombstones') THEN
            EXECUTE format('GRANT INSERT ON %I TO sentinel_core',relation_name);
        END IF;
        IF relation_name NOT IN ('tenants','transfer_intents','accounts','payment_authorizations',
              'account_balance_snapshots','account_ledger_changes','ledger_entries','ledger_postings',
              'risk_decisions','decision_reasons','audit_log','audit_tombstones','outbox','deletion_journal')
            AND EXISTS (SELECT FROM information_schema.columns WHERE table_schema='public'
                        AND table_name=relation_name AND column_name='updated_at') THEN
            EXECUTE format('GRANT UPDATE ON %I TO sentinel_core',relation_name);
        END IF;
    END LOOP;
END
$$;

GRANT USAGE ON SCHEMA public TO sentinel_core,sentinel_relay,sentinel_retention,sentinel_replay;
GRANT SELECT ON intent_evidence TO sentinel_core;
GRANT INSERT (tenant_id,id,owner_id,pseudonymous_ref,currency,account_type,normal_side,status),
      UPDATE (status,version,updated_at) ON accounts TO sentinel_core;
GRANT UPDATE (intent_version,intent_hash,evidence_revision,state,state_version,current_decision_id,hold_deadline,updated_at)
    ON transfer_intents TO sentinel_core;
GRANT UPDATE (invalidated_at) ON payment_authorizations TO sentinel_core;
-- No application grants for the ledger primitive until the complete Gate B command fence.
GRANT EXECUTE ON FUNCTION purge_audit TO sentinel_retention;
GRANT SELECT ON outbox TO sentinel_replay,sentinel_relay;
GRANT UPDATE (published_at) ON outbox TO sentinel_relay;

CREATE FUNCTION check_intent_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        IF NEW.state <> 'CREATED' THEN
            RAISE EXCEPTION 'invalid initial state' USING ERRCODE='23514';
        END IF;
    ELSIF OLD.state IN ('POSTED','EXPIRED','CANCELLED','DENIED')
        OR (OLD.hold_deadline IS NOT NULL AND NEW.hold_deadline IS DISTINCT FROM OLD.hold_deadline)
        OR NEW.state_version <> OLD.state_version+1
        OR (NEW.intent_hash = OLD.intent_hash AND (NEW.intent_version,NEW.evidence_revision) <> (OLD.intent_version,OLD.evidence_revision))
        OR (NEW.intent_hash <> OLD.intent_hash AND (NEW.intent_version <> OLD.intent_version+1
            OR NEW.evidence_revision <= OLD.evidence_revision OR NEW.current_decision_id IS NOT NULL))
        OR (NEW.state='POSTED' AND NOT EXISTS (
            SELECT FROM ledger_postings WHERE tenant_id=NEW.tenant_id AND transfer_id=NEW.id)) THEN
        RAISE EXCEPTION 'invalid intent revision' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER check_intent_change BEFORE INSERT OR UPDATE ON transfer_intents
    FOR EACH ROW EXECUTE FUNCTION check_intent_change();
