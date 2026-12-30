CREATE TABLE feature_snapshots (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    schema_version revision_number NOT NULL,
    as_of timestamptz NOT NULL,
    values jsonb NOT NULL,
    availability_timestamps jsonb NOT NULL,
    missing_flags jsonb NOT NULL,
    hash sha256_hex NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE authority_epochs (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    resource_type text NOT NULL,
    resource_id text NOT NULL,
    resource_version revision_number NOT NULL,
    epoch revision_number NOT NULL,
    scope text NOT NULL,
    UNIQUE (tenant_id,resource_type,resource_id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE model_versions (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    task text NOT NULL,
    version text NOT NULL,
    artifact_uri text NOT NULL,
    sha256 sha256_hex NOT NULL,
    dataset_version text NOT NULL,
    metrics_ref text NOT NULL,
    stage text NOT NULL,
    author uuid NOT NULL,
    approved_by uuid,
    FOREIGN KEY (tenant_id,author) REFERENCES users,
    FOREIGN KEY (tenant_id,approved_by) REFERENCES users,
    UNIQUE (tenant_id,task,version),
    CHECK (author <> approved_by),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE policy_versions (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    version text NOT NULL,
    rules_json jsonb NOT NULL,
    hash sha256_hex NOT NULL,
    activation_at timestamptz,
    state text NOT NULL,
    author uuid NOT NULL,
    approved_by uuid,
    FOREIGN KEY (tenant_id,author) REFERENCES users,
    FOREIGN KEY (tenant_id,approved_by) REFERENCES users,
    UNIQUE (tenant_id,version),
    CHECK (author <> approved_by),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE risk_decisions (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    intent_id uuid NOT NULL,
    intent_version revision_number NOT NULL,
    intent_hash sha256_hex NOT NULL,
    schema_version revision_number NOT NULL,
    action text,
    operational_status text NOT NULL,
    feature_snapshot_id uuid,
    model_version text,
    policy_version text,
    evaluated_at timestamptz NOT NULL,
    expires_at timestamptz,
    supersedes uuid,
    decision_envelope_hash sha256_hex NOT NULL,
    envelope jsonb NOT NULL,
    FOREIGN KEY (tenant_id,intent_id) REFERENCES transfer_intents,
    FOREIGN KEY (tenant_id,feature_snapshot_id) REFERENCES feature_snapshots,
    UNIQUE (tenant_id,intent_id,id),
    UNIQUE (tenant_id,intent_id,intent_version,intent_hash,id),
    UNIQUE (tenant_id,intent_id,intent_version,intent_hash,id,decision_envelope_hash),
    UNIQUE (tenant_id,supersedes),
    FOREIGN KEY (tenant_id,intent_id,supersedes) REFERENCES risk_decisions(tenant_id,intent_id,id),
    CHECK (id <> supersedes),
    CHECK (schema_version=1),
    CHECK (action IN ('ALLOW','WARN','STEP_UP','HOLD','DENY')),
    CHECK (operational_status IN ('OK','DEGRADED','RETRY_REQUIRED','UNAVAILABLE')),
    CHECK ((action IS NOT NULL) = (operational_status IN ('OK','DEGRADED'))),
    CHECK (action IS NULL OR (expires_at IS NOT NULL AND policy_version IS NOT NULL)),
    CHECK (expires_at > evaluated_at),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

ALTER TABLE risk_decisions ADD CONSTRAINT matching_envelope CHECK (
    envelope @> jsonb_build_object(
        'tenant_id',tenant_id, 'decision_id',id, 'intent_id',intent_id,
        'intent_version',intent_version, 'intent_hash',intent_hash,
        'schema_version',schema_version, 'operational_status',operational_status,
        'action',action, 'feature_snapshot_id',feature_snapshot_id, 'model_version',model_version,
        'policy_version',policy_version, 'supersedes',supersedes,
        'decision_envelope_hash',decision_envelope_hash)
    AND envelope ?& ARRAY['evaluated_at','expires_at','fallback_rule_id','risk_assessment',
                          'reason_instance_ids','required_controls','review_scope','authority_epochs','allowed_next_actions']
    AND (envelope->>'evaluated_at')::timestamptz IS NOT DISTINCT FROM evaluated_at
    AND (envelope->>'expires_at')::timestamptz IS NOT DISTINCT FROM expires_at
    AND ((operational_status='DEGRADED') = (envelope->>'fallback_rule_id' IS NOT NULL))
    AND (envelope->>'fallback_rule_id' IS NULL OR btrim(envelope->>'fallback_rule_id') <> '')
    AND jsonb_typeof(envelope->'required_controls')='array'
    AND jsonb_typeof(envelope->'reason_instance_ids')='array'
    AND jsonb_typeof(envelope->'authority_epochs')='array'
    AND jsonb_typeof(envelope->'allowed_next_actions')='array'
);

ALTER TABLE transfer_intents ADD FOREIGN KEY (tenant_id,id,intent_version,intent_hash,current_decision_id)
    REFERENCES risk_decisions(tenant_id,intent_id,intent_version,intent_hash,id);
CREATE INDEX decisions_history ON risk_decisions(tenant_id,intent_id,evaluated_at DESC,id DESC);

CREATE TABLE decision_dependencies (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    decision_id uuid NOT NULL,
    resource_type text NOT NULL,
    resource_id text NOT NULL,
    epoch revision_number NOT NULL,
    resource_version revision_number NOT NULL,
    scope text NOT NULL,
    finding_id uuid,
    feature_snapshot_id uuid,
    FOREIGN KEY (tenant_id,decision_id) REFERENCES risk_decisions,
    FOREIGN KEY (tenant_id,feature_snapshot_id) REFERENCES feature_snapshots,
    FOREIGN KEY (tenant_id,resource_type,resource_id) REFERENCES authority_epochs(tenant_id,resource_type,resource_id),
    UNIQUE (tenant_id,decision_id,resource_type,resource_id),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE decision_reasons (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    decision_id uuid NOT NULL,
    reason_code text NOT NULL,
    evidence_ref uuid,
    source text NOT NULL,
    source_revision revision_number NOT NULL,
    field_authority text NOT NULL,
    visibility text NOT NULL,
    contribution numeric,
    epistemic_status text NOT NULL,
    FOREIGN KEY (tenant_id,decision_id) REFERENCES risk_decisions,
    FOREIGN KEY (tenant_id,evidence_ref) REFERENCES evidence_items,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE interventions (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    decision_id uuid NOT NULL,
    action text NOT NULL,
    state text NOT NULL,
    nonce_hash sha256_hex NOT NULL,
    due_at timestamptz NOT NULL,
    completed_at timestamptz,
    outcome text,
    actor uuid NOT NULL,
    FOREIGN KEY (tenant_id,decision_id) REFERENCES risk_decisions,
    FOREIGN KEY (tenant_id,actor) REFERENCES users,
    UNIQUE (tenant_id,nonce_hash),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE payment_authorizations (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    intent_id uuid NOT NULL,
    intent_version revision_number NOT NULL,
    intent_hash sha256_hex NOT NULL,
    decision_id uuid NOT NULL,
    decision_envelope_hash sha256_hex NOT NULL,
    control_completion_refs jsonb NOT NULL,
    authority_epoch_hash sha256_hex NOT NULL,
    review_grant_id uuid,
    nonce_hash sha256_hex NOT NULL,
    expires_at timestamptz NOT NULL,
    consumed_at timestamptz,
    invalidated_at timestamptz,
    FOREIGN KEY (tenant_id,intent_id,intent_version,intent_hash,decision_id,decision_envelope_hash) REFERENCES risk_decisions(tenant_id,intent_id,intent_version,intent_hash,id,decision_envelope_hash),
    FOREIGN KEY (tenant_id,review_grant_id,intent_id,intent_version,intent_hash) REFERENCES review_grants(tenant_id,id,intent_id,intent_version,intent_hash),
    UNIQUE (tenant_id,nonce_hash),
    CHECK (consumed_at IS NULL OR (invalidated_at IS NULL AND consumed_at < expires_at)),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE UNIQUE INDEX one_live_authorization ON payment_authorizations(tenant_id,decision_id) WHERE invalidated_at IS NULL;

CREATE TABLE alert_records (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    decision_id uuid,
    report_id uuid,
    intent_id uuid,
    escalation_reason text NOT NULL,
    occurred_at timestamptz NOT NULL,
    available_at timestamptz NOT NULL,
    status text NOT NULL,
    rule_id text NOT NULL,
    rule_version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,decision_id) REFERENCES risk_decisions,
    FOREIGN KEY (tenant_id,report_id) REFERENCES reports,
    FOREIGN KEY (tenant_id,intent_id) REFERENCES transfer_intents,
    CHECK (num_nonnulls(decision_id,report_id)=1),
    UNIQUE NULLS NOT DISTINCT (tenant_id,decision_id,report_id,rule_id,rule_version),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE case_group_members (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    group_id uuid NOT NULL,
    case_id uuid,
    alert_id uuid,
    linkage_type text NOT NULL,
    evidence_refs uuid[] NOT NULL,
    confidence numeric CHECK (confidence BETWEEN 0 AND 1) NOT NULL,
    status text NOT NULL,
    valid_from timestamptz NOT NULL,
    valid_to timestamptz,
    FOREIGN KEY (tenant_id,group_id) REFERENCES case_groups,
    FOREIGN KEY (tenant_id,case_id) REFERENCES cases,
    FOREIGN KEY (tenant_id,alert_id) REFERENCES alert_records,
    CHECK (valid_to > valid_from AND num_nonnulls(case_id,alert_id)=1),
    CHECK (num_nonnulls(case_id,alert_id)=1),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE UNIQUE INDEX active_member ON case_group_members(tenant_id,group_id,case_id,alert_id) NULLS NOT DISTINCT WHERE valid_to IS NULL;

CREATE TABLE investigation_summary (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    query_scope text NOT NULL,
    filters jsonb NOT NULL,
    as_of timestamptz NOT NULL,
    distinct_counts jsonb NOT NULL,
    amount_semantics text NOT NULL,
    freshness timestamptz NOT NULL,
    derivation text NOT NULL,
    version revision_number NOT NULL,
    source_cursor text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE relationship_query_result (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    anchor uuid NOT NULL,
    cutoff timestamptz NOT NULL,
    relation_summary jsonb NOT NULL,
    source_refs jsonb NOT NULL,
    authorized_subset jsonb NOT NULL,
    has_more boolean NOT NULL,
    truncated boolean NOT NULL,
    next_cursor text,
    data_quality text NOT NULL,
    FOREIGN KEY (tenant_id,anchor) REFERENCES cases,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE investigation_runs (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    case_id uuid NOT NULL,
    case_revision revision_number NOT NULL,
    cutoff timestamptz NOT NULL,
    route text NOT NULL,
    topology_version text NOT NULL,
    model_version text NOT NULL,
    prompt_version text NOT NULL,
    tool_versions jsonb NOT NULL,
    status text NOT NULL,
    budget_ref uuid NOT NULL,
    tool_log_ref uuid,
    structured_output_ref uuid,
    verifier_status text NOT NULL,
    role text NOT NULL,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,case_id) REFERENCES cases,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE investigation_findings (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    run_id uuid NOT NULL,
    finding_type text NOT NULL,
    provenance jsonb NOT NULL,
    verification text NOT NULL,
    status text NOT NULL,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,run_id) REFERENCES investigation_runs,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

ALTER TABLE decision_dependencies ADD FOREIGN KEY (tenant_id,finding_id) REFERENCES investigation_findings;

CREATE TABLE tool_invocations (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    run_id uuid NOT NULL,
    role text NOT NULL,
    tool_version text NOT NULL,
    budget_reservation bigint NOT NULL,
    status text NOT NULL,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,run_id) REFERENCES investigation_runs,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE FUNCTION check_authorization() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.invalidated_at IS NULL AND NOT EXISTS (
        SELECT FROM risk_decisions d JOIN transfer_intents i
            ON (i.tenant_id,i.current_decision_id)=(d.tenant_id,d.id)
        WHERE (d.tenant_id,d.id)=(NEW.tenant_id,NEW.decision_id)
          AND d.action IN ('ALLOW','STEP_UP','WARN')
          AND NEW.expires_at <= least(i.expires_at,d.expires_at,i.hold_deadline)
    ) THEN
        RAISE EXCEPTION 'decision not eligible' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER check_authorization BEFORE INSERT OR UPDATE ON payment_authorizations
    FOR EACH ROW EXECUTE FUNCTION check_authorization();
