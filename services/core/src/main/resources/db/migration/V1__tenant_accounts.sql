CREATE DOMAIN money_minor AS bigint CHECK (VALUE BETWEEN 1 AND 9007199254740991);
CREATE DOMAIN currency_code AS text CHECK (VALUE ~ '^[A-Z]{3}$');
CREATE DOMAIN sha256_hex AS text CHECK (VALUE ~ '^[0-9a-f]{64}$');
CREATE DOMAIN revision_number AS bigint CHECK (VALUE > 0);

CREATE TABLE tenants (
    id uuid PRIMARY KEY,
    slug text UNIQUE NOT NULL,
    status text NOT NULL,
    config_version revision_number NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE users (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    external_subject text NOT NULL, status text NOT NULL,
    UNIQUE (tenant_id, external_subject),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE role_grants (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    user_id uuid NOT NULL, role text NOT NULL, scope text NOT NULL,
    granted_at timestamptz NOT NULL, revoked_at timestamptz,
    FOREIGN KEY (tenant_id,user_id) REFERENCES users,
    CHECK (revoked_at >= granted_at),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE UNIQUE INDEX active_grant ON role_grants(tenant_id,user_id,role,scope) WHERE revoked_at IS NULL;

CREATE TABLE accounts (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    owner_id uuid, pseudonymous_ref text NOT NULL, currency currency_code NOT NULL,
    account_type text NOT NULL CHECK (account_type IN ('WALLET','OPENING_CONTRA','FUNDING_CONTRA')),
    normal_side text NOT NULL CHECK (normal_side IN ('CREDIT','DEBIT')),
    ledger_seq bigint NOT NULL DEFAULT 0 CHECK (ledger_seq >= 0),
    version revision_number NOT NULL DEFAULT 1, status text NOT NULL,
    CHECK ((account_type = 'WALLET') = (owner_id IS NOT NULL)),
    FOREIGN KEY (tenant_id,owner_id) REFERENCES users,
    UNIQUE (tenant_id,pseudonymous_ref),
    UNIQUE (tenant_id,id,currency),
    UNIQUE (tenant_id,id,owner_id,currency),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE recipients (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    owner_id uuid NOT NULL, destination_ref text NOT NULL, display_alias bytea, verified_at timestamptz,
    FOREIGN KEY (tenant_id,owner_id) REFERENCES users,
    UNIQUE (tenant_id,owner_id,destination_ref),
    UNIQUE (tenant_id,id,owner_id),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE transfer_intents (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    payer_account_id uuid NOT NULL, recipient_ref uuid NOT NULL, principal_id uuid NOT NULL,
    amount_minor money_minor NOT NULL, currency currency_code NOT NULL,
    intent_hash sha256_hex NOT NULL, intent_version revision_number NOT NULL DEFAULT 1,
    evidence_revision bigint NOT NULL DEFAULT 0 CHECK (evidence_revision >= 0),
    state text NOT NULL CHECK (state IN ('CREATED','EVALUATING','RETRY_REQUIRED','ALLOW_READY','WARN_PENDING','STEP_UP_PENDING','HELD','CANCELLED','EXPIRED','DENIED','POSTED')),
    state_version revision_number NOT NULL DEFAULT 1, current_decision_id uuid,
    expires_at timestamptz NOT NULL, hold_deadline timestamptz, client_reference text NOT NULL,
    UNIQUE (tenant_id,principal_id,client_reference),
    FOREIGN KEY (tenant_id,payer_account_id,principal_id,currency) REFERENCES accounts(tenant_id,id,owner_id,currency),
    FOREIGN KEY (tenant_id,recipient_ref,principal_id) REFERENCES recipients(tenant_id,id,owner_id),
    CHECK (state <> 'HELD' OR hold_deadline IS NOT NULL),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE INDEX transfer_history ON transfer_intents(tenant_id,payer_account_id,created_at DESC,id DESC);
CREATE INDEX transfer_expiry ON transfer_intents(tenant_id,state,expires_at,id);

CREATE TABLE idempotency_keys (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    principal_id uuid NOT NULL, operation_scope text NOT NULL, key_digest sha256_hex NOT NULL,
    request_hash sha256_hex NOT NULL, state text NOT NULL, response_status smallint CHECK (response_status BETWEEN 100 AND 599),
    response_ref uuid, client_reference text, replay_until timestamptz NOT NULL,
    completed_at timestamptz, lease_until timestamptz, fence_token revision_number NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, principal_id,operation_scope,key_digest)
);
