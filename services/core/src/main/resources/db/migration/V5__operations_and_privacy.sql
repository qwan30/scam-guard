CREATE TABLE correction_jobs (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    source_ref uuid NOT NULL,
    revision revision_number NOT NULL,
    cause text NOT NULL,
    actor uuid NOT NULL,
    state text NOT NULL,
    checkpoint jsonb NOT NULL,
    outcome text,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,actor) REFERENCES users,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE correction_impacts (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    job_id uuid NOT NULL,
    affected_type text NOT NULL,
    affected_id uuid NOT NULL,
    affected_version revision_number NOT NULL,
    checkpoint jsonb NOT NULL,
    outcome text,
    state text NOT NULL,
    FOREIGN KEY (tenant_id,job_id) REFERENCES correction_jobs,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE reconciliation_runs (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    cutoff timestamptz NOT NULL,
    source_watermarks jsonb NOT NULL,
    totals jsonb NOT NULL,
    scope text NOT NULL,
    state text NOT NULL,
    version revision_number NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE reconciliation_exceptions (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    run_id uuid NOT NULL,
    posting_id uuid,
    provider_reference text,
    difference_type text NOT NULL,
    state text NOT NULL,
    proposed_by uuid,
    reviewer uuid,
    resolution text,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,run_id) REFERENCES reconciliation_runs,
    FOREIGN KEY (tenant_id,posting_id) REFERENCES ledger_postings,
    FOREIGN KEY (tenant_id,proposed_by) REFERENCES users,
    FOREIGN KEY (tenant_id,reviewer) REFERENCES users,
    CHECK (reviewer <> proposed_by),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE integration_clients (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    scope jsonb NOT NULL,
    key_version revision_number NOT NULL,
    rotated_at timestamptz NOT NULL,
    permitted_fields jsonb NOT NULL,
    state text NOT NULL,
    version revision_number NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE host_outcomes (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    client_id uuid NOT NULL,
    client_reference text NOT NULL,
    idempotency_digest sha256_hex NOT NULL,
    source_version revision_number NOT NULL,
    host_result text NOT NULL,
    occurred_at timestamptz NOT NULL,
    FOREIGN KEY (tenant_id,client_id) REFERENCES integration_clients,
    UNIQUE (tenant_id,client_id,client_reference,source_version),
    UNIQUE (tenant_id,client_id,idempotency_digest),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE dataset_manifests (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    namespace text NOT NULL,
    artifact_hashes jsonb NOT NULL,
    splits jsonb NOT NULL,
    access_policy jsonb NOT NULL,
    config jsonb NOT NULL,
    owner uuid NOT NULL,
    gate_results jsonb NOT NULL,
    state text NOT NULL,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,owner) REFERENCES users,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE experiment_runs (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    manifest_id uuid NOT NULL,
    namespace text NOT NULL,
    artifact_hashes jsonb NOT NULL,
    config jsonb NOT NULL,
    owner uuid NOT NULL,
    gate_results jsonb NOT NULL,
    state text NOT NULL,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,manifest_id) REFERENCES dataset_manifests,
    FOREIGN KEY (tenant_id,owner) REFERENCES users,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE retention_exceptions (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    source_ref uuid NOT NULL,
    purpose text NOT NULL,
    owner uuid NOT NULL,
    justification text NOT NULL,
    approved_by uuid NOT NULL,
    expires_at timestamptz NOT NULL,
    FOREIGN KEY (tenant_id,owner) REFERENCES users,
    FOREIGN KEY (tenant_id,approved_by) REFERENCES users,
    CHECK (owner <> approved_by),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE artifact_lineage (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    source_type text NOT NULL,
    source_ref uuid NOT NULL,
    source_revision revision_number NOT NULL,
    artifact_type text NOT NULL,
    artifact_ref uuid NOT NULL,
    artifact_revision revision_number NOT NULL,
    UNIQUE (tenant_id,source_type,source_ref,source_revision,artifact_type,artifact_ref,artifact_revision),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE deletion_requests (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    source_ref uuid NOT NULL,
    source_revision revision_number NOT NULL,
    purpose text NOT NULL,
    policy text NOT NULL,
    policy_version text NOT NULL,
    requested_at timestamptz NOT NULL,
    effective_at timestamptz NOT NULL,
    state text NOT NULL,
    due_at timestamptz NOT NULL,
    exception_ref uuid,
    owner uuid NOT NULL,
    unresolved_count bigint NOT NULL,
    reason text,
    checkpoint jsonb NOT NULL,
    backup_expires_at timestamptz NOT NULL,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,exception_ref) REFERENCES retention_exceptions,
    FOREIGN KEY (tenant_id,owner) REFERENCES users,
    UNIQUE (tenant_id,source_ref,source_revision,purpose),
    CHECK (state IN ('RECEIVED','ACCESS_REVOKED','ENUMERATING','PURGING','VERIFYING','PARTIAL','BLOCKED','COMPLETED_ONLINE','COMPLETED')),
    CHECK (unresolved_count >= 0 AND (state NOT IN ('COMPLETED_ONLINE','COMPLETED') OR unresolved_count=0)),
    CHECK (state NOT IN ('PARTIAL','BLOCKED') OR (unresolved_count > 0 AND reason IS NOT NULL)),
    CHECK (due_at >= effective_at AND backup_expires_at >= effective_at),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE INDEX deletion_due ON deletion_requests(tenant_id,state,due_at,id);

CREATE TABLE deletion_impacts (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    request_id uuid NOT NULL,
    artifact_type text NOT NULL,
    artifact_ref uuid NOT NULL,
    action text NOT NULL,
    status text NOT NULL,
    verified_at timestamptz,
    evidence_ref uuid,
    retry_count bigint NOT NULL,
    FOREIGN KEY (tenant_id,request_id) REFERENCES deletion_requests,
    UNIQUE (tenant_id,request_id,artifact_type,artifact_ref),
    CHECK (action IN ('DELETE','REBUILD','INVALIDATE','RETAIN_MINIMAL','BACKUP_PENDING')),
    CHECK (retry_count >= 0),
    CHECK (status <> 'VERIFIED' OR (verified_at IS NOT NULL AND evidence_ref IS NOT NULL)),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE INDEX impacts_pending ON deletion_impacts(tenant_id,request_id,status,id);

CREATE TABLE deletion_journal (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    source_ref uuid NOT NULL,
    source_revision revision_number NOT NULL,
    effective_at timestamptz NOT NULL,
    request_id uuid NOT NULL,
    FOREIGN KEY (tenant_id,request_id) REFERENCES deletion_requests,
    UNIQUE (tenant_id,request_id),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE audit_log (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    actor_ref uuid NOT NULL,
    action text NOT NULL,
    resource_ref uuid NOT NULL,
    before_hash sha256_hex,
    after_hash sha256_hex,
    trace_id text NOT NULL,
    at timestamptz NOT NULL,
    retention_class text NOT NULL,
    purge_after timestamptz,
    CHECK (purge_after >= at),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE audit_tombstones (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    audit_id uuid NOT NULL,
    purged_at timestamptz NOT NULL,
    actor_ref uuid NOT NULL,
    UNIQUE (tenant_id,audit_id),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE FUNCTION purge_audit(audit_id uuid, actor uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    tenant uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
BEGIN
    DELETE FROM audit_log WHERE tenant_id=tenant AND id=audit_id
        AND retention_class='NONFINANCIAL' AND purge_after <= now();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'audit not eligible' USING ERRCODE='23514';
    END IF;
    INSERT INTO audit_tombstones(tenant_id,id,audit_id,purged_at,actor_ref)
    VALUES (tenant,gen_random_uuid(),audit_id,now(),actor);
END
$$;
REVOKE ALL ON FUNCTION purge_audit FROM PUBLIC;

CREATE FUNCTION verify_deletion() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.state IN ('COMPLETED_ONLINE','COMPLETED') AND (
        NOT EXISTS (SELECT FROM deletion_journal WHERE tenant_id=NEW.tenant_id AND request_id=NEW.id
            AND source_ref=NEW.source_ref AND source_revision=NEW.source_revision)
        OR NOT EXISTS (SELECT FROM deletion_impacts WHERE tenant_id=NEW.tenant_id AND request_id=NEW.id)
        OR EXISTS (SELECT FROM deletion_impacts WHERE tenant_id=NEW.tenant_id AND request_id=NEW.id
            AND status <> 'VERIFIED' AND (action <> 'BACKUP_PENDING' OR NEW.state='COMPLETED'))
        OR (NEW.state='COMPLETED' AND NEW.backup_expires_at > clock_timestamp())
    ) THEN
        RAISE EXCEPTION 'unverified deletion' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER verify_deletion BEFORE INSERT OR UPDATE ON deletion_requests
    FOR EACH ROW EXECUTE FUNCTION verify_deletion();
