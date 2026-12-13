CREATE TABLE account_balance_snapshots (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    account_id uuid NOT NULL, currency currency_code NOT NULL,
    materialized_balance_minor bigint NOT NULL DEFAULT 0 CHECK (materialized_balance_minor BETWEEN -9007199254740991 AND 9007199254740991),
    as_of_posting_seq bigint NOT NULL DEFAULT 0,
    reconciliation_status text NOT NULL DEFAULT 'HEALTHY', reconciled_at timestamptz,
    FOREIGN KEY (tenant_id,account_id,currency) REFERENCES accounts(tenant_id,id,currency),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, account_id,currency)
);

INSERT INTO account_balance_snapshots(tenant_id,account_id,currency) SELECT tenant_id,id,currency FROM accounts;

CREATE FUNCTION open_snapshot() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
BEGIN
    INSERT INTO account_balance_snapshots(tenant_id,account_id,currency) VALUES (NEW.tenant_id,NEW.id,NEW.currency);
    RETURN NEW;
END
$$;
CREATE TRIGGER open_snapshot AFTER INSERT ON accounts FOR EACH ROW EXECUTE FUNCTION open_snapshot();

CREATE TABLE ledger_postings (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    transfer_id uuid,
    posting_type text NOT NULL,
    reversal_of uuid,
    operation_ref uuid,
    posted_at timestamptz NOT NULL,
    FOREIGN KEY (tenant_id,transfer_id) REFERENCES transfer_intents,
    FOREIGN KEY (tenant_id,reversal_of) REFERENCES ledger_postings,
    UNIQUE (tenant_id,transfer_id),
    UNIQUE (tenant_id,operation_ref),
    UNIQUE (tenant_id,reversal_of),
    CHECK ((posting_type = 'PAYMENT' AND transfer_id IS NOT NULL AND operation_ref IS NULL AND reversal_of IS NULL) OR (posting_type IN ('FUNDING','OPENING','COMPENSATION') AND transfer_id IS NULL AND operation_ref IS NOT NULL AND (posting_type='COMPENSATION')=(reversal_of IS NOT NULL))),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE account_ledger_changes (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    account_id uuid NOT NULL, posting_id uuid NOT NULL,
    account_posting_seq revision_number NOT NULL, net_delta_minor bigint NOT NULL, currency currency_code NOT NULL,
    FOREIGN KEY (tenant_id,account_id,currency) REFERENCES accounts(tenant_id,id,currency),
    FOREIGN KEY (tenant_id,posting_id) REFERENCES ledger_postings,
    UNIQUE (tenant_id,account_id,posting_id),
    UNIQUE (tenant_id,account_id,posting_id,account_posting_seq,currency),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, account_id,account_posting_seq)
);

CREATE TABLE ledger_entries (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    id uuid NOT NULL,
    posting_id uuid NOT NULL,
    account_id uuid NOT NULL,
    account_posting_seq revision_number NOT NULL,
    direction text NOT NULL,
    amount_minor money_minor NOT NULL,
    currency currency_code NOT NULL,
    CHECK (direction IN ('DEBIT','CREDIT')),
    FOREIGN KEY (tenant_id,account_id,posting_id,account_posting_seq,currency) REFERENCES account_ledger_changes(tenant_id,account_id,posting_id,account_posting_seq,currency),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
);

CREATE INDEX posting_entries ON ledger_entries(tenant_id,posting_id,account_id);

CREATE INDEX account_history ON ledger_entries(tenant_id,account_id,account_posting_seq);

CREATE TABLE outbox (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    event_id uuid NOT NULL DEFAULT gen_random_uuid(), producer_source text NOT NULL,
    aggregate_type text NOT NULL, aggregate_id uuid NOT NULL, aggregate_version revision_number NOT NULL,
    event_type text NOT NULL, schema_version revision_number NOT NULL, partition_key text NOT NULL,
    causation_id uuid, correlation_id uuid NOT NULL, trace_id text NOT NULL,
    payload jsonb NOT NULL, occurred_at timestamptz NOT NULL, available_at timestamptz NOT NULL,
    published_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, producer_source,event_id)
);

CREATE INDEX relay_pending ON outbox(published_at,created_at,tenant_id,event_id);
CREATE UNIQUE INDEX ledger_occurrences ON outbox(tenant_id,event_type,aggregate_id,aggregate_version)
    WHERE event_type IN ('payments.posted.v1','account.ledger.changed.v1');

CREATE TABLE processed_events (
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    consumer_name text NOT NULL, event_source text NOT NULL, event_id uuid NOT NULL,
    replay_namespace text NOT NULL, processed_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, consumer_name,event_source,event_id,replay_namespace)
);


CREATE FUNCTION post_journal(
    posting uuid, kind text, operation uuid, debit uuid, credit uuid, amount money_minor,
    unit currency_code, trace text, original uuid DEFAULT NULL
) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    tenant uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    acct accounts%ROWTYPE;
    snap account_balance_snapshots%ROWTYPE;
    intent transfer_intents%ROWTYPE;
    side text;
    delta bigint;
    entry_total numeric;
    entry_count bigint;
    stamp timestamptz := clock_timestamp();
BEGIN
    IF tenant IS NULL OR debit = credit OR debit IS NULL OR credit IS NULL THEN
        RAISE EXCEPTION 'invalid accounts' USING ERRCODE='23514';
    END IF;
    IF kind = 'PAYMENT' THEN
        SELECT * INTO STRICT intent FROM transfer_intents
            WHERE tenant_id=tenant AND id=operation FOR UPDATE;
        IF intent.state NOT IN ('ALLOW_READY','WARN_PENDING','STEP_UP_PENDING')
           OR (intent.payer_account_id,intent.amount_minor,intent.currency) <> (debit,amount,unit)
           OR NOT EXISTS (
               SELECT FROM recipients r JOIN accounts a ON (r.tenant_id,r.destination_ref)=(a.tenant_id,a.pseudonymous_ref)
               WHERE r.tenant_id=tenant AND r.id=intent.recipient_ref AND a.id=credit AND a.account_type='WALLET'
           ) THEN
            RAISE EXCEPTION 'payment mismatch' USING ERRCODE='23514';
        END IF;
    ELSIF kind='COMPENSATION' AND NOT EXISTS (
        SELECT FROM ledger_entries WHERE tenant_id=tenant AND posting_id=original
          AND currency=unit AND amount_minor=amount
          AND ((account_id=credit AND direction='DEBIT') OR (account_id=debit AND direction='CREDIT'))
        HAVING count(*)=2
    ) THEN
        RAISE EXCEPTION 'reversal mismatch' USING ERRCODE='23514';
    END IF;
    INSERT INTO ledger_postings(tenant_id,id,transfer_id,posting_type,reversal_of,operation_ref,posted_at)
    VALUES (tenant,posting,intent.id,kind,original,CASE WHEN kind <> 'PAYMENT' THEN operation END,stamp);

    FOR acct IN SELECT * FROM accounts WHERE tenant_id=tenant AND id IN (debit,credit)
        ORDER BY id FOR UPDATE LOOP
        side := CASE WHEN acct.id=debit THEN 'DEBIT' ELSE 'CREDIT' END;
        delta := CASE WHEN side=acct.normal_side THEN amount ELSE -amount END;
        IF acct.status <> 'ACTIVE' OR acct.currency <> unit OR
           (kind IN ('OPENING','FUNDING') AND acct.account_type <>
             CASE WHEN side='DEBIT' THEN kind || '_CONTRA' ELSE 'WALLET' END) THEN
            RAISE EXCEPTION 'invalid account type or currency' USING ERRCODE='23514';
        END IF;
        SELECT * INTO snap FROM account_balance_snapshots
            WHERE tenant_id=tenant AND account_id=acct.id AND currency=unit FOR UPDATE;
        IF NOT FOUND OR snap.reconciliation_status <> 'HEALTHY' OR snap.as_of_posting_seq <> acct.ledger_seq THEN
            RAISE EXCEPTION 'LEDGER_RECONCILIATION_REQUIRED';
        END IF;
        SELECT coalesce(sum(CASE WHEN direction=acct.normal_side THEN amount_minor ELSE -amount_minor END),0),
               count(DISTINCT account_posting_seq) INTO entry_total,entry_count
            FROM ledger_entries WHERE tenant_id=tenant AND account_id=acct.id;
        IF entry_total <> snap.materialized_balance_minor OR entry_count <> acct.ledger_seq THEN
            RAISE EXCEPTION 'LEDGER_RECONCILIATION_REQUIRED';
        END IF;
        IF acct.account_type='WALLET' AND entry_total + delta < 0 THEN
            RAISE EXCEPTION 'INSUFFICIENT_FUNDS' USING ERRCODE='23514';
        END IF;
        UPDATE accounts SET ledger_seq=ledger_seq+1,updated_at=stamp WHERE tenant_id=tenant AND id=acct.id;
        UPDATE account_balance_snapshots SET materialized_balance_minor=entry_total+delta,
            as_of_posting_seq=acct.ledger_seq+1,updated_at=stamp WHERE tenant_id=tenant AND account_id=acct.id;
        INSERT INTO account_ledger_changes(tenant_id,account_id,posting_id,account_posting_seq,net_delta_minor,currency)
            VALUES (tenant,acct.id,posting,acct.ledger_seq+1,delta,unit);
        INSERT INTO ledger_entries(tenant_id,id,posting_id,account_id,account_posting_seq,direction,amount_minor,currency)
            VALUES (tenant,gen_random_uuid(),posting,acct.id,acct.ledger_seq+1,side,amount,unit);
        INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
            event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
        VALUES (tenant,'/sentinel/core','account',acct.id,acct.ledger_seq+1,
            'account.ledger.changed.v1',1,format('["%s","%s"]',tenant,acct.id),operation,operation,trace,
            jsonb_build_object('posting_id',posting,'account_id',acct.id,'account_posting_seq',acct.ledger_seq+1,
                               'net_delta_minor',delta,'currency',unit),stamp,stamp);
    END LOOP;
    IF (SELECT count(*) FROM ledger_entries WHERE tenant_id=tenant AND posting_id=posting) <> 2 THEN
        RAISE EXCEPTION 'missing account' USING ERRCODE='23514';
    END IF;
    IF kind='PAYMENT' THEN
        UPDATE payment_authorizations SET consumed_at=clock_timestamp()
            WHERE tenant_id=tenant AND decision_id=intent.current_decision_id
              AND invalidated_at IS NULL AND consumed_at IS NULL AND expires_at > clock_timestamp();
        IF NOT FOUND THEN
            RAISE EXCEPTION 'missing authorization' USING ERRCODE='23514';
        END IF;
        UPDATE transfer_intents SET state='POSTED',state_version=state_version+1,updated_at=stamp
            WHERE tenant_id=tenant AND id=operation;
    END IF;
    INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
        event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
    VALUES (tenant,'/sentinel/core','transfer',operation,coalesce(intent.state_version+1,1),
        'payments.posted.v1',1,format('["%s","%s"]',tenant,operation),operation,operation,trace,
        jsonb_build_object('transfer_or_operation_id',operation,'posting_id',posting,'amount_minor',amount,'currency',unit,
                           'payer_ref',debit,'recipient_ref',credit),stamp,stamp);
END
$$;
REVOKE ALL ON FUNCTION post_journal FROM PUBLIC;
