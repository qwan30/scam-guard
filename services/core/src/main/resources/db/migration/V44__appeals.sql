REVOKE INSERT,UPDATE ON appeals FROM sentinel_core;

ALTER TABLE appeals
    ADD COLUMN decision_ref uuid,
    ADD COLUMN outcome_ref uuid,
    ADD COLUMN reason_digest sha256_hex,
    ADD FOREIGN KEY (tenant_id,decision_ref) REFERENCES risk_decisions,
    ADD FOREIGN KEY (tenant_id,outcome_ref) REFERENCES incident_outcomes,
    ADD UNIQUE (tenant_id,decision_ref),
    ADD UNIQUE (tenant_id,outcome_ref),
    ADD CHECK (num_nonnulls(decision_ref,outcome_ref)=1) NOT VALID;

CREATE TABLE appeal_history (
    tenant_id uuid NOT NULL,
    appeal_id uuid NOT NULL,
    version revision_number NOT NULL,
    id uuid NOT NULL,
    actor uuid NOT NULL,
    action text NOT NULL,
    status text NOT NULL,
    fingerprint sha256_hex NOT NULL,
    evidence_ref uuid,
    at timestamptz NOT NULL,
    PRIMARY KEY(tenant_id,appeal_id,version),
    FOREIGN KEY(tenant_id,appeal_id) REFERENCES appeals
);
ALTER TABLE appeal_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE appeal_history FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON appeal_history
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE VIEW wallet_appeals WITH (security_barrier=true) AS
SELECT tenant_id,owner,id,version,state AS status FROM appeals
WHERE tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid
  AND owner=nullif(current_setting('app.user_id',true),'')::uuid
  AND nullif(current_setting('app.valid_until',true),'')::timestamptz>clock_timestamp();
GRANT SELECT ON wallet_appeals TO sentinel_wallet;

CREATE FUNCTION appeal_emit(item appeals,who uuid,verb text,fingerprint sha256_hex,proof uuid,trace text)
RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    aid uuid:=gen_random_uuid();
    stamp timestamptz:=item.updated_at;
BEGIN
    INSERT INTO appeal_history(tenant_id,appeal_id,version,id,actor,action,status,fingerprint,evidence_ref,at)
    VALUES(item.tenant_id,item.id,item.version,aid,who,verb,item.state,fingerprint,proof,stamp);
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
    VALUES(item.tenant_id,aid,who,'appeal.'||verb,item.id,
        (SELECT after_hash FROM audit_log WHERE tenant_id=item.tenant_id AND id=(
            SELECT id FROM appeal_history WHERE tenant_id=item.tenant_id AND appeal_id=item.id
              AND version=item.version-1)),
        contract_digest(jsonb_build_array(item.version,item.state,fingerprint)),trace,stamp,'OPERATIONAL');
    INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
        event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
    VALUES(item.tenant_id,'/sentinel/core','appeal',item.id,item.version,
        'appeals.status.v1',1,format('["%s","%s"]',item.tenant_id,item.id),aid,item.id,trace,
        jsonb_build_object('resource_ref',item.id,'status',item.state),stamp,stamp);
    IF verb<>'notify' THEN
        INSERT INTO customer_notifications(tenant_id,id,owner,resource_ref,revision,channel,
            delivery_status,template,locale,attempt,dedup_key,created_at,updated_at)
        VALUES(item.tenant_id,gen_random_uuid(),item.owner,item.id,item.version,'IN_APP',
            'PENDING','APPEAL_'||item.state,'vi-VN',0,
            contract_digest(jsonb_build_array(item.tenant_id,item.id,item.version,'IN_APP')),stamp,stamp);
    END IF;
END $$;
REVOKE ALL ON FUNCTION appeal_emit FROM PUBLIC;

CREATE FUNCTION wallet_appeal_submit(iid uuid,body jsonb,trace text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=nullif(current_setting('app.tenant_id',true),'')::uuid;
    u uuid:=nullif(current_setting('app.user_id',true),'')::uuid;
    ref uuid;
    decision uuid;
    outcome uuid;
    current_state text;
    source_version bigint;
    stamp timestamptz;
    item appeals%ROWTYPE;
BEGIN
    IF iid IS NULL OR coalesce(trace,'') !~ '^[a-f0-9]{32}$'
        OR jsonb_typeof(body->'reason_code') IS DISTINCT FROM 'string'
        OR body->>'reason_code' !~ '^[a-zA-Z0-9_-]{1,128}$'
        OR coalesce(body->>'resource_ref','') !~* '^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$'
        OR body-'reason_code'-'resource_ref'<>'{}'::jsonb THEN RETURN 'MALFORMED_REQUEST'; END IF;
    ref:=(body->>'resource_ref')::uuid;
    SELECT state,current_decision_id INTO current_state,decision FROM transfer_intents
        WHERE tenant_id=t AND id=ref AND principal_id=u FOR SHARE;
    IF FOUND THEN
        IF current_state<>'DENIED' OR decision IS NULL THEN RETURN 'STATE_CONFLICT'; END IF;
    ELSE
        SELECT state,version INTO current_state,source_version FROM incidents WHERE tenant_id=t AND id=ref AND owner=u FOR SHARE;
        IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
        IF current_state NOT IN ('OUTCOME_READY','CLOSED') THEN RETURN 'STATE_CONFLICT'; END IF;
        SELECT id INTO outcome FROM incident_outcomes WHERE tenant_id=t AND incident_id=ref
            AND revision=source_version-(current_state='CLOSED')::integer
            AND body->>'reason_code'='INCIDENT_OUTCOME_'||revision::text;
        IF NOT FOUND THEN RETURN 'STATE_CONFLICT'; END IF;
    END IF;
    stamp:=clock_timestamp();
    IF NOT coalesce(nullif(current_setting('app.valid_until',true),'')::timestamptz>stamp,false)
        THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    INSERT INTO appeals(tenant_id,id,owner,original_ref,decision_ref,outcome_ref,reason_digest,
        deadline,state,version,created_at,updated_at)
    VALUES(t,iid,u,ref,decision,outcome,contract_digest(jsonb_build_array(iid,body->>'reason_code')),
        stamp+interval '24 hours','SUBMITTED',1,stamp,stamp)
    ON CONFLICT DO NOTHING RETURNING * INTO item;
    IF NOT FOUND THEN RETURN 'STATE_CONFLICT'; END IF;
    PERFORM appeal_emit(item,u,'submit',contract_digest(body),NULL,trace);
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION wallet_appeal_submit FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_appeal_submit TO sentinel_wallet;

CREATE FUNCTION appeal_guard(item appeals,who uuid) RETURNS text
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=item.tenant_id;
    ids uuid[];
BEGIN
    IF who IS NULL OR who=item.owner OR (item.assignee IS NOT NULL AND item.assignee<>who)
        THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    IF item.decision_ref IS NOT NULL THEN
        PERFORM FROM transfer_intents WHERE tenant_id=t AND id=item.original_ref AND principal_id=item.owner
            AND current_decision_id=item.decision_ref AND state='DENIED' FOR SHARE;
        IF NOT FOUND THEN RETURN 'STATE_CONFLICT'; END IF;
        ids:=ARRAY[item.original_ref];
    ELSIF item.outcome_ref IS NOT NULL THEN
        PERFORM FROM incidents i JOIN incident_outcomes o ON (o.tenant_id,o.incident_id)=(i.tenant_id,i.id)
            WHERE i.tenant_id=t AND i.id=item.original_ref AND i.owner=item.owner
            AND i.state IN ('OUTCOME_READY','CLOSED') AND o.id=item.outcome_ref
            AND o.revision=i.version-(i.state='CLOSED')::integer FOR SHARE;
        IF NOT FOUND THEN RETURN 'STATE_CONFLICT'; END IF;
        IF EXISTS (SELECT FROM incident_history WHERE tenant_id=t AND incident_id=item.original_ref AND actor=who)
            THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
        SELECT array_agg(intent_id) INTO ids FROM incident_intents WHERE tenant_id=t AND incident_id=item.original_ref;
    END IF;
    IF ids IS NULL THEN RETURN 'STATE_CONFLICT'; END IF;
    PERFORM FROM accounts a JOIN transfer_intents i ON i.tenant_id=a.tenant_id
        JOIN decision_dependencies d ON (d.tenant_id,d.decision_id)=(i.tenant_id,i.current_decision_id)
        WHERE i.tenant_id=t AND i.id=ANY(ids) AND d.resource_type='RECIPIENT'
        AND a.id IN (d.destination_account_id,i.payer_account_id) ORDER BY a.id FOR SHARE OF a;
    IF EXISTS (
        SELECT FROM transfer_intents i
        JOIN decision_dependencies d ON (d.tenant_id,d.decision_id)=(i.tenant_id,i.current_decision_id)
        JOIN accounts a ON a.tenant_id=i.tenant_id AND a.id IN (i.payer_account_id,d.destination_account_id)
        WHERE i.tenant_id=t AND i.id=ANY(ids) AND d.resource_type='RECIPIENT'
          AND who IN (i.principal_id,d.destination_owner_id,a.owner_id)
    ) OR EXISTS (
        SELECT FROM review_requests WHERE tenant_id=t AND intent_id=ANY(ids)
          AND who IN (proposed_by,approved_by,assigned_reviewer)
    ) OR EXISTS (
        SELECT FROM case_intents l JOIN cases c ON (c.tenant_id,c.id)=(l.tenant_id,l.case_id)
        LEFT JOIN case_actions a ON (a.tenant_id,a.case_id)=(c.tenant_id,c.id)
        WHERE l.tenant_id=t AND l.intent_id=ANY(ids) AND who IN (c.assignee,a.actor,a.reviewer)
    ) THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    IF NOT coalesce(nullif(current_setting('app.valid_until',true),'')::timestamptz>clock_timestamp(),false)
        THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION appeal_guard FROM PUBLIC;

CREATE FUNCTION appeal_access(sid uuid,expiry timestamptz,iid uuid) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    auth text:=review_authorize(sid,expiry,true);
    item appeals%ROWTYPE;
    u uuid:=current_setting('app.user_id')::uuid;
BEGIN
    IF auth IS DISTINCT FROM 'OK' THEN RETURN auth; END IF;
    SELECT * INTO item FROM appeals WHERE tenant_id=current_setting('app.tenant_id')::uuid
        AND id=iid AND assignee=u FOR UPDATE;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    RETURN appeal_guard(item,u);
END $$;
REVOKE ALL ON FUNCTION appeal_access FROM PUBLIC;
GRANT EXECUTE ON FUNCTION appeal_access TO sentinel_wallet;

CREATE FUNCTION appeal_transition(sid uuid,expiry timestamptz,iid uuid,expected bigint,
        verb text,evidence uuid,reason text,trace text) RETURNS text
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    auth text:=review_authorize(sid,expiry,true);
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    item appeals%ROWTYPE;
    prior appeal_history%ROWTYPE;
    digest text:=contract_digest(jsonb_build_array(verb,evidence,reason));
    target text;
    stamp timestamptz;
BEGIN
    IF auth IS DISTINCT FROM 'OK' THEN RETURN auth; END IF;
    IF expected IS NULL THEN RETURN 'PRECONDITION_REQUIRED'; END IF;
    IF expected NOT BETWEEN 1 AND 9007199254740990 OR coalesce(trace,'') !~ '^[a-f0-9]{32}$'
        OR coalesce(reason,'') !~ '^[a-zA-Z0-9_-]{1,128}$' THEN RETURN 'MALFORMED_REQUEST'; END IF;
    SELECT * INTO item FROM appeals WHERE tenant_id=t AND id=iid FOR UPDATE;
    IF NOT FOUND OR (verb<>'assign' AND item.assignee IS DISTINCT FROM u) THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    auth:=appeal_guard(item,u);
    IF auth IS DISTINCT FROM 'OK' THEN RETURN auth; END IF;
    IF expected<>item.version THEN
        IF verb='review' THEN RETURN 'VERSION_CONFLICT'; END IF;
        SELECT * INTO prior FROM appeal_history WHERE tenant_id=t AND appeal_id=iid
            AND version=expected+1 AND actor=u AND action=verb;
        IF NOT FOUND THEN RETURN 'VERSION_CONFLICT'; END IF;
        RETURN CASE WHEN prior.fingerprint=digest THEN 'OK' ELSE 'STATE_CONFLICT' END;
    END IF;
    target:=CASE
        WHEN verb='assign' AND item.state='SUBMITTED' THEN 'ASSIGNED'
        WHEN verb='review' AND item.state='ASSIGNED' THEN 'UNDER_REVIEW'
        WHEN verb='uphold' AND item.state='UNDER_REVIEW' THEN 'UPHELD'
        WHEN verb='overturn' AND item.state='UNDER_REVIEW' THEN 'OVERTURNED'
        WHEN verb='inconclusive' AND item.state='UNDER_REVIEW' THEN 'INCONCLUSIVE' END;
    IF target IS NULL THEN RETURN 'STATE_CONFLICT'; END IF;
    IF item.state='UNDER_REVIEW' THEN
        IF evidence IS DISTINCT FROM coalesce(item.decision_ref,item.outcome_ref)
            THEN RETURN 'STATE_CONFLICT'; END IF;
    ELSIF evidence IS NOT NULL THEN RETURN 'MALFORMED_REQUEST';
    END IF;
    stamp:=greatest(clock_timestamp(),item.updated_at+interval '1 microsecond');
    UPDATE appeals SET state=target,version=expected+1,updated_at=stamp,
        deadline=stamp+interval '24 hours',assignee=u
        WHERE tenant_id=t AND id=iid RETURNING * INTO item;
    PERFORM appeal_emit(item,u,verb,digest,evidence,trace);
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION appeal_transition FROM PUBLIC;

CREATE FUNCTION appeal_review(sid uuid,expiry timestamptz,iid uuid,expected bigint,reason text,trace text)
RETURNS text LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT appeal_transition(sid,expiry,iid,expected,'review',NULL,reason,trace);
$$;
REVOKE ALL ON FUNCTION appeal_review FROM PUBLIC;
GRANT EXECUTE ON FUNCTION appeal_review TO sentinel_wallet;

CREATE FUNCTION appeal_act(sid uuid,expiry timestamptz,iid uuid,expected bigint,
        verb text,evidence uuid,reason text,trace text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF verb IS NULL OR verb NOT IN ('assign','uphold','overturn','inconclusive') THEN RETURN 'FORBIDDEN'; END IF;
    RETURN appeal_transition(sid,expiry,iid,expected,verb,evidence,reason,trace);
END $$;
REVOKE ALL ON FUNCTION appeal_act FROM PUBLIC;
GRANT EXECUTE ON FUNCTION appeal_act TO sentinel_wallet;

CREATE FUNCTION appeal_delivered() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    item appeals%ROWTYPE;
    stamp timestamptz:=clock_timestamp();
BEGIN
    IF session_user::text<>'sg_notify_'||NEW.tenant_id::text
       OR NOT EXISTS (SELECT FROM notification_deliveries WHERE tenant_id=NEW.tenant_id AND notification_id=NEW.id)
       THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    UPDATE appeals SET state='NOTIFIED',version=version+1,updated_at=stamp,deadline=stamp
        WHERE tenant_id=NEW.tenant_id AND id=NEW.resource_ref AND owner=NEW.owner
        AND version=NEW.revision AND 'APPEAL_'||state=NEW.template
        RETURNING * INTO item;
    IF NOT FOUND THEN RAISE EXCEPTION 'STATE_CONFLICT'; END IF;
    PERFORM appeal_emit(item,md5(session_user::text)::uuid,'notify',contract_digest(jsonb_build_array(NEW.id)),
        NEW.id,replace(gen_random_uuid()::text,'-',''));
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION appeal_delivered FROM PUBLIC;
CREATE TRIGGER appeal_delivered AFTER UPDATE OF delivery_status ON customer_notifications
    FOR EACH ROW WHEN (NEW.delivery_status='DELIVERED' AND OLD.delivery_status='PENDING'
        AND NEW.channel='IN_APP' AND NEW.template IN ('APPEAL_UPHELD','APPEAL_OVERTURNED','APPEAL_INCONCLUSIVE'))
    EXECUTE FUNCTION appeal_delivered();

CREATE INDEX pending_incident_appeals ON appeals(tenant_id,original_ref)
    WHERE outcome_ref IS NOT NULL AND state IN ('SUBMITTED','ASSIGNED','UNDER_REVIEW');

CREATE OR REPLACE FUNCTION incident_service(iid uuid,expected bigint,verb text,trace text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=nullif(current_setting('app.tenant_id',true),'')::uuid;
BEGIN
    IF t IS NULL OR session_user::text<>'sg_incident_'||t::text
       OR verb IS NULL OR verb NOT IN ('close','reopen') THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'FORBIDDEN'; END IF;
    IF verb='reopen' THEN
        IF current_setting('transaction_isolation')<>'read committed' THEN RETURN 'STATE_CONFLICT'; END IF;
        -- Serialize with the source lock in wallet_appeal_submit before checking pending work.
        PERFORM FROM incidents WHERE tenant_id=t AND id=iid FOR UPDATE;
        IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
        IF EXISTS (SELECT FROM incidents WHERE tenant_id=t AND id=iid AND state='CLOSED' AND version=expected)
           AND EXISTS (SELECT FROM appeals WHERE tenant_id=t AND original_ref=iid
                AND outcome_ref IS NOT NULL AND state IN ('SUBMITTED','ASSIGNED','UNDER_REVIEW'))
            THEN RETURN 'STATE_CONFLICT'; END IF;
    END IF;
    RETURN incident_transition(iid,expected,verb,NULL,NULL,trace,md5(session_user::text)::uuid,true);
END $$;
