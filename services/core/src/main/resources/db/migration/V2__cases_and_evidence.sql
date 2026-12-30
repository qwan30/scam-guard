CREATE TABLE consents (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    principal_id uuid NOT NULL,
    purpose text NOT NULL,
    policy_version text NOT NULL,
    granted_at timestamptz NOT NULL,
    withdrawn_at timestamptz,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,principal_id) REFERENCES users,
    CHECK (withdrawn_at >= granted_at),
    UNIQUE (tenant_id,id,principal_id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE evidence_items (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    owner_id uuid NOT NULL,
    consent_id uuid NOT NULL,
    media_type text NOT NULL,
    object_key text,
    sha256 sha256_hex NOT NULL,
    scan_state text NOT NULL,
    retention_until timestamptz NOT NULL,
    state text NOT NULL,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,owner_id) REFERENCES users,
    FOREIGN KEY (tenant_id,consent_id,owner_id) REFERENCES consents(tenant_id,id,principal_id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE evidence_results (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    evidence_id uuid NOT NULL,
    revision revision_number NOT NULL,
    sanitized_text_ref text,
    extracted_entities bytea,
    classifier_version text NOT NULL,
    confidence numeric CHECK (confidence BETWEEN 0 AND 1) NOT NULL,
    spans jsonb,
    availability_at timestamptz NOT NULL,
    FOREIGN KEY (tenant_id,evidence_id) REFERENCES evidence_items,
    UNIQUE (tenant_id,evidence_id,revision),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE evidence_bindings (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    intent_id uuid NOT NULL,
    evidence_id uuid NOT NULL,
    evidence_revision revision_number NOT NULL,
    intent_version revision_number NOT NULL,
    intent_hash sha256_hex NOT NULL,
    matched_fields jsonb NOT NULL,
    binding_status text NOT NULL,
    verifier uuid NOT NULL,
    scope text NOT NULL,
    valid_to timestamptz,
    reason text NOT NULL,
    linked_by uuid NOT NULL,
    linked_at timestamptz NOT NULL,
    FOREIGN KEY (tenant_id,intent_id) REFERENCES transfer_intents,
    FOREIGN KEY (tenant_id,evidence_id) REFERENCES evidence_items,
    FOREIGN KEY (tenant_id,verifier) REFERENCES users,
    FOREIGN KEY (tenant_id,linked_by) REFERENCES users,
    FOREIGN KEY (tenant_id,evidence_id,evidence_revision) REFERENCES evidence_results(tenant_id,evidence_id,revision),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE UNIQUE INDEX active_binding ON evidence_bindings(tenant_id,intent_id,evidence_id) WHERE binding_status = 'ACTIVE';

CREATE VIEW intent_evidence WITH (security_invoker=true) AS SELECT tenant_id,intent_id,evidence_id,linked_by,linked_at,evidence_revision AS revision FROM evidence_bindings WHERE binding_status='ACTIVE' AND (valid_to IS NULL OR valid_to > now());

CREATE TABLE canonical_entities (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    canonical_type text NOT NULL,
    institution text NOT NULL,
    account_key sha256_hex NOT NULL,
    owner_epoch revision_number NOT NULL,
    source_authority text NOT NULL,
    valid_from timestamptz NOT NULL,
    valid_to timestamptz,
    status text NOT NULL,
    revision revision_number NOT NULL,
    CHECK (valid_to > valid_from),
    UNIQUE (tenant_id,institution,account_key,owner_epoch),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE identity_links (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    entity_id uuid NOT NULL,
    candidate_ref text NOT NULL,
    source_authority text NOT NULL,
    valid_from timestamptz NOT NULL,
    valid_to timestamptz,
    status text NOT NULL,
    revision revision_number NOT NULL,
    FOREIGN KEY (tenant_id,entity_id) REFERENCES canonical_entities,
    CHECK (valid_to > valid_from),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE recipient_verifications (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    intent_id uuid NOT NULL,
    canonical_key uuid NOT NULL,
    owner_epoch revision_number NOT NULL,
    method text NOT NULL,
    provider_result text NOT NULL,
    provenance text NOT NULL,
    verified_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    consent_id uuid,
    scope text NOT NULL,
    FOREIGN KEY (tenant_id,intent_id) REFERENCES transfer_intents,
    FOREIGN KEY (tenant_id,canonical_key) REFERENCES canonical_entities,
    FOREIGN KEY (tenant_id,consent_id) REFERENCES consents,
    CHECK (expires_at > verified_at),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE reports (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    reporter_id uuid NOT NULL,
    transaction_id uuid,
    recipient_ref uuid,
    report_type text NOT NULL,
    status text NOT NULL,
    version revision_number NOT NULL,
    dedup_key sha256_hex NOT NULL,
    FOREIGN KEY (tenant_id,reporter_id) REFERENCES users,
    FOREIGN KEY (tenant_id,transaction_id) REFERENCES transfer_intents,
    FOREIGN KEY (tenant_id,recipient_ref) REFERENCES recipients,
    UNIQUE (tenant_id,reporter_id,dedup_key),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE risk_tags (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    entity_ref uuid NOT NULL,
    source_type text NOT NULL,
    source_ref uuid NOT NULL,
    status text NOT NULL,
    confidence numeric CHECK (confidence BETWEEN 0 AND 1) NOT NULL,
    scope text NOT NULL,
    issued_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    reviewer_id uuid,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,entity_ref) REFERENCES canonical_entities,
    FOREIGN KEY (tenant_id,reviewer_id) REFERENCES users,
    CHECK (expires_at > issued_at),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE INDEX risk_tag_lookup ON risk_tags(tenant_id,entity_ref,status,expires_at,id);

CREATE TABLE cases (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    correlation_key text NOT NULL,
    priority integer NOT NULL,
    status text NOT NULL,
    assignee uuid,
    version revision_number NOT NULL,
    sla_due_at timestamptz NOT NULL,
    FOREIGN KEY (tenant_id,assignee) REFERENCES users,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE INDEX case_queue ON cases(tenant_id,status,priority,sla_due_at,id);

CREATE TABLE case_intents (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    case_id uuid NOT NULL,
    intent_id uuid NOT NULL,
    role text NOT NULL,
    linked_reason text NOT NULL,
    intent_resolution text,
    linked_at timestamptz NOT NULL,
    active boolean NOT NULL,
    FOREIGN KEY (tenant_id,case_id) REFERENCES cases,
    FOREIGN KEY (tenant_id,intent_id) REFERENCES transfer_intents,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE UNIQUE INDEX active_hold_review ON case_intents(tenant_id,intent_id) WHERE active AND role='HOLD_REVIEW';

CREATE UNIQUE INDEX active_case_intent ON case_intents(tenant_id,case_id,intent_id) WHERE active;

CREATE TABLE case_reports (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    case_id uuid NOT NULL,
    report_id uuid NOT NULL,
    source text NOT NULL,
    revision revision_number NOT NULL,
    valid_from timestamptz NOT NULL,
    valid_to timestamptz,
    FOREIGN KEY (tenant_id,case_id) REFERENCES cases,
    FOREIGN KEY (tenant_id,report_id) REFERENCES reports,
    CHECK (valid_to > valid_from),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE UNIQUE INDEX active_case_report ON case_reports(tenant_id,case_id,report_id) WHERE valid_to IS NULL;

CREATE TABLE case_evidence (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    case_id uuid NOT NULL,
    evidence_ref uuid NOT NULL,
    source_type text NOT NULL,
    source_version revision_number NOT NULL,
    added_by uuid NOT NULL,
    visibility text NOT NULL,
    FOREIGN KEY (tenant_id,case_id) REFERENCES cases,
    FOREIGN KEY (tenant_id,evidence_ref) REFERENCES evidence_items,
    FOREIGN KEY (tenant_id,added_by) REFERENCES users,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE case_actions (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    case_id uuid NOT NULL,
    action text NOT NULL,
    reason text NOT NULL,
    actor uuid NOT NULL,
    reviewer uuid,
    requested_at timestamptz NOT NULL,
    approved_at timestamptz,
    revision revision_number NOT NULL,
    FOREIGN KEY (tenant_id,case_id) REFERENCES cases,
    FOREIGN KEY (tenant_id,actor) REFERENCES users,
    FOREIGN KEY (tenant_id,reviewer) REFERENCES users,
    CHECK (reviewer <> actor AND (approved_at IS NULL OR reviewer IS NOT NULL)),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE case_groups (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    status text NOT NULL,
    correlation_reason text NOT NULL,
    source text NOT NULL,
    as_of timestamptz NOT NULL,
    version revision_number NOT NULL,
    owner uuid,
    FOREIGN KEY (tenant_id,owner) REFERENCES users,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE review_requests (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    intent_id uuid NOT NULL,
    case_id uuid NOT NULL,
    intent_version revision_number NOT NULL,
    case_revision revision_number NOT NULL,
    reason_instance_ids uuid[] NOT NULL,
    dependency_versions jsonb NOT NULL,
    proposed_by uuid,
    approved_by uuid,
    expires_at timestamptz NOT NULL,
    status text NOT NULL,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,intent_id) REFERENCES transfer_intents,
    FOREIGN KEY (tenant_id,case_id) REFERENCES cases,
    FOREIGN KEY (tenant_id,proposed_by) REFERENCES users,
    FOREIGN KEY (tenant_id,approved_by) REFERENCES users,
    CHECK (proposed_by <> approved_by),
    UNIQUE (tenant_id,id,intent_id,intent_version,case_id,case_revision),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE review_grants (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    request_id uuid NOT NULL,
    intent_id uuid NOT NULL,
    case_id uuid NOT NULL,
    intent_version revision_number NOT NULL,
    intent_hash sha256_hex NOT NULL,
    case_revision revision_number NOT NULL,
    reason_instance_ids uuid[] NOT NULL,
    dependency_versions jsonb NOT NULL,
    proposed_by uuid NOT NULL,
    approved_by uuid NOT NULL,
    expires_at timestamptz NOT NULL,
    consumed_at timestamptz,
    status text NOT NULL,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,proposed_by) REFERENCES users,
    FOREIGN KEY (tenant_id,approved_by) REFERENCES users,
    CHECK (proposed_by <> approved_by),
    UNIQUE (tenant_id,request_id),
    UNIQUE (tenant_id,id,intent_id,intent_version,intent_hash),
    FOREIGN KEY (tenant_id,request_id,intent_id,intent_version,case_id,case_revision) REFERENCES review_requests(tenant_id,id,intent_id,intent_version,case_id,case_revision),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE INDEX review_due ON review_requests(tenant_id,status,expires_at,id);

CREATE TABLE incidents (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    owner uuid NOT NULL,
    assignee uuid,
    original_ref uuid NOT NULL,
    deadline timestamptz NOT NULL,
    state text NOT NULL,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,owner) REFERENCES users,
    FOREIGN KEY (tenant_id,assignee) REFERENCES users,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE incident_intents (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    incident_id uuid NOT NULL,
    intent_id uuid NOT NULL,
    source text NOT NULL,
    revision revision_number NOT NULL,
    valid_from timestamptz NOT NULL,
    valid_to timestamptz,
    FOREIGN KEY (tenant_id,incident_id) REFERENCES incidents,
    FOREIGN KEY (tenant_id,intent_id) REFERENCES transfer_intents,
    CHECK (valid_to > valid_from),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE UNIQUE INDEX active_incident_intent ON incident_intents(tenant_id,incident_id,intent_id) WHERE valid_to IS NULL;

CREATE TABLE incident_outcomes (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    incident_id uuid NOT NULL,
    actor uuid NOT NULL,
    assessment text NOT NULL,
    state text NOT NULL,
    revision revision_number NOT NULL,
    FOREIGN KEY (tenant_id,incident_id) REFERENCES incidents,
    FOREIGN KEY (tenant_id,actor) REFERENCES users,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE appeals (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    owner uuid NOT NULL,
    assignee uuid,
    original_ref uuid NOT NULL,
    deadline timestamptz NOT NULL,
    state text NOT NULL,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,owner) REFERENCES users,
    FOREIGN KEY (tenant_id,assignee) REFERENCES users,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE evidence_requests (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    owner uuid NOT NULL,
    assignee uuid,
    case_id uuid NOT NULL,
    original_ref uuid NOT NULL,
    purpose text NOT NULL,
    deadline timestamptz NOT NULL,
    state text NOT NULL,
    version revision_number NOT NULL,
    FOREIGN KEY (tenant_id,owner) REFERENCES users,
    FOREIGN KEY (tenant_id,assignee) REFERENCES users,
    FOREIGN KEY (tenant_id,case_id) REFERENCES cases,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE customer_notifications (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    owner uuid NOT NULL,
    resource_ref uuid NOT NULL,
    revision revision_number NOT NULL,
    channel text NOT NULL,
    delivery_status text NOT NULL,
    template text NOT NULL,
    locale text NOT NULL,
    attempt bigint NOT NULL,
    dedup_key sha256_hex NOT NULL,
    FOREIGN KEY (tenant_id,owner) REFERENCES users,
    UNIQUE (tenant_id,dedup_key),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE labels (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    entity_type text NOT NULL,
    entity_id uuid NOT NULL,
    taxonomy text NOT NULL,
    label text NOT NULL,
    source text NOT NULL,
    confidence numeric CHECK (confidence BETWEEN 0 AND 1) NOT NULL,
    event_time timestamptz NOT NULL,
    known_at timestamptz NOT NULL,
    maturity_at timestamptz NOT NULL,
    reviewer uuid,
    supersedes uuid,
    FOREIGN KEY (tenant_id,reviewer) REFERENCES users,
    FOREIGN KEY (tenant_id,supersedes) REFERENCES labels,
    CHECK (known_at >= event_time),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE INDEX label_history ON labels(tenant_id,entity_id,known_at,id);

CREATE TABLE threat_feeds (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    provider text NOT NULL,
    terms_ref text NOT NULL,
    sync_at timestamptz NOT NULL,
    expiry timestamptz NOT NULL,
    status text NOT NULL,
    scope text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);
