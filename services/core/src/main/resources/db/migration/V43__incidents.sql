REVOKE INSERT,UPDATE ON incidents,incident_intents,incident_outcomes FROM sentinel_core;

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_incident') THEN
        CREATE ROLE sentinel_incident NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_incident'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_incident'::regrole) THEN
        RAISE EXCEPTION 'unsafe incident role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sentinel_incident;

ALTER TABLE incidents ADD COLUMN reason_digest sha256_hex,
    ADD COLUMN support_key text NOT NULL DEFAULT 'OFFICIAL_CHANNEL_ONLY'
        CHECK (support_key='OFFICIAL_CHANNEL_ONLY');
ALTER TABLE incident_outcomes ADD COLUMN posting_id uuid,
    ADD FOREIGN KEY(tenant_id,posting_id) REFERENCES ledger_postings,
    ADD UNIQUE(tenant_id,incident_id,revision);

CREATE TABLE incident_history (
    tenant_id uuid NOT NULL,
    incident_id uuid NOT NULL,
    id uuid NOT NULL,
    version revision_number NOT NULL,
    actor uuid NOT NULL,
    action text NOT NULL,
    fingerprint sha256_hex NOT NULL,
    status text NOT NULL,
    at timestamptz NOT NULL,
    PRIMARY KEY(tenant_id,incident_id,version),
    UNIQUE(tenant_id,id),
    FOREIGN KEY(tenant_id,incident_id) REFERENCES incidents
);
ALTER TABLE incident_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE incident_history FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON incident_history
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE VIEW wallet_incidents WITH (security_barrier=true) AS
SELECT tenant_id,owner,id,version,state AS status FROM incidents
WHERE tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid
  AND owner=nullif(current_setting('app.user_id',true),'')::uuid
  AND nullif(current_setting('app.valid_until',true),'')::timestamptz>clock_timestamp();
CREATE VIEW wallet_incident_timeline WITH (security_barrier=true) AS
SELECT h.tenant_id,i.owner,h.incident_id,h.id,h.version,h.status,h.at
FROM incident_history h JOIN wallet_incidents i ON (i.tenant_id,i.id)=(h.tenant_id,h.incident_id);
GRANT SELECT ON wallet_incidents,wallet_incident_timeline TO sentinel_wallet;

CREATE FUNCTION incident_emit(item incidents, who uuid, verb text, fingerprint sha256_hex, trace text)
RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    aid uuid:=gen_random_uuid();
    stamp timestamptz:=item.updated_at;
BEGIN
    INSERT INTO incident_history(tenant_id,incident_id,id,version,actor,action,fingerprint,status,at)
    VALUES(item.tenant_id,item.id,aid,item.version,who,verb,fingerprint,item.state,stamp);
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
    VALUES(item.tenant_id,aid,who,'incident.'||verb,item.id,
        (SELECT after_hash FROM audit_log WHERE tenant_id=item.tenant_id AND id=(
            SELECT id FROM incident_history WHERE tenant_id=item.tenant_id AND incident_id=item.id
              AND version=item.version-1)),
        contract_digest(jsonb_build_array(item.version,item.state,fingerprint)),trace,stamp,'OPERATIONAL');
    INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
        event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
    VALUES(item.tenant_id,'/sentinel/core','incident',item.id,item.version,
        'incidents.status.v1',1,format('["%s","%s"]',item.tenant_id,item.id),aid,item.id,trace,
        jsonb_build_object('resource_ref',item.id,'status',item.state),stamp,stamp);
    INSERT INTO customer_notifications(tenant_id,id,owner,resource_ref,revision,channel,
        delivery_status,template,locale,attempt,dedup_key,created_at,updated_at)
    VALUES(item.tenant_id,gen_random_uuid(),item.owner,item.id,item.version,'IN_APP',
        'PENDING','INCIDENT_'||item.state,'vi-VN',0,
        contract_digest(jsonb_build_array(item.tenant_id,item.id,item.version,'IN_APP')),stamp,stamp);
END $$;
REVOKE ALL ON FUNCTION incident_emit FROM PUBLIC;

CREATE FUNCTION wallet_incident_submit(iid uuid, body jsonb, trace text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=nullif(current_setting('app.tenant_id',true),'')::uuid;
    u uuid:=nullif(current_setting('app.user_id',true),'')::uuid;
    ids uuid[];
    stamp timestamptz;
    item incidents%ROWTYPE;
BEGIN
    IF iid IS NULL OR coalesce(trace,'') !~ '^[a-f0-9]{32}$'
       OR jsonb_typeof(body->'transfer_ids') IS DISTINCT FROM 'array'
       OR jsonb_typeof(body->'reason_code') IS DISTINCT FROM 'string'
       OR body->>'reason_code' !~ '^[A-Za-z0-9_-]{1,128}$'
       OR body - 'transfer_ids' - 'reason_code' <> '{}'::jsonb THEN RETURN 'MALFORMED_REQUEST'; END IF;
    IF jsonb_array_length(body->'transfer_ids') NOT BETWEEN 1 AND 100
       OR EXISTS (SELECT FROM jsonb_array_elements_text(body->'transfer_ids') x
          WHERE coalesce(x,'') !~* '^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$')
       THEN RETURN 'MALFORMED_REQUEST'; END IF;
    ids:=ARRAY(SELECT x::uuid FROM jsonb_array_elements_text(body->'transfer_ids') x);
    IF (SELECT count(DISTINCT x) FROM unnest(ids) x)<>cardinality(ids) THEN RETURN 'MALFORMED_REQUEST'; END IF;
    PERFORM FROM transfer_intents WHERE tenant_id=t AND principal_id=u AND id=ANY(ids) ORDER BY id FOR SHARE;
    IF (SELECT count(*) FROM transfer_intents WHERE tenant_id=t AND principal_id=u AND id=ANY(ids))
       <>cardinality(ids) THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    IF EXISTS (SELECT FROM transfer_intents i WHERE i.tenant_id=t AND i.id=ANY(ids)
          AND (i.state<>'POSTED' OR NOT EXISTS (SELECT FROM ledger_postings p
              WHERE p.tenant_id=t AND p.transfer_id=i.id AND p.posting_type='PAYMENT')))
       THEN RETURN 'STATE_CONFLICT'; END IF;
    stamp:=clock_timestamp();
    IF NOT coalesce(nullif(current_setting('app.valid_until',true),'')::timestamptz>stamp,false)
       THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    INSERT INTO incidents(tenant_id,id,owner,original_ref,deadline,state,version,created_at,updated_at,reason_digest)
    VALUES(t,iid,u,ids[1],stamp+interval '24 hours','RECEIVED',1,stamp,stamp,
        contract_digest(jsonb_build_array(iid,body->>'reason_code'))) RETURNING * INTO item;
    INSERT INTO incident_intents(tenant_id,id,incident_id,intent_id,source,revision,valid_from)
        SELECT t,gen_random_uuid(),iid,x,'OWNER',1,stamp FROM unnest(ids) x;
    PERFORM incident_emit(item,u,'submit',contract_digest(body),trace);
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION wallet_incident_submit FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_incident_submit TO sentinel_wallet;

CREATE FUNCTION incident_transition(iid uuid,expected bigint,verb text,evidence uuid,
        assessment text,trace text,who uuid,service boolean)
RETURNS text LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=nullif(current_setting('app.tenant_id',true),'')::uuid;
    item incidents%ROWTYPE;
    prior incident_history%ROWTYPE;
    digest text:=contract_digest(jsonb_build_array(verb,evidence,assessment));
    target text;
    stamp timestamptz;
BEGIN
    IF expected IS NULL THEN RETURN 'PRECONDITION_REQUIRED'; END IF;
    IF expected NOT BETWEEN 1 AND 9007199254740990 OR coalesce(trace,'') !~ '^[a-f0-9]{32}$'
       THEN RETURN 'MALFORMED_REQUEST'; END IF;
    SELECT * INTO item FROM incidents WHERE tenant_id=t AND id=iid FOR UPDATE;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    IF NOT service THEN
        IF who=item.owner OR (item.assignee IS NOT NULL AND item.assignee<>who)
           OR EXISTS (SELECT FROM incident_intents l
               JOIN transfer_intents i ON (i.tenant_id,i.id)=(l.tenant_id,l.intent_id)
               JOIN decision_dependencies d ON (d.tenant_id,d.decision_id)=(i.tenant_id,i.current_decision_id)
               WHERE l.tenant_id=t AND l.incident_id=iid AND d.resource_type='RECIPIENT'
                 AND d.destination_owner_id=who)
           OR EXISTS (SELECT FROM incident_intents l
               JOIN ledger_postings p ON (p.tenant_id,p.transfer_id)=(l.tenant_id,l.intent_id)
               JOIN ledger_entries e ON (e.tenant_id,e.posting_id)=(p.tenant_id,p.id)
               JOIN accounts a ON (a.tenant_id,a.id)=(e.tenant_id,e.account_id)
               WHERE l.tenant_id=t AND l.incident_id=iid AND a.owner_id=who FOR SHARE OF a)
           THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
        IF NOT coalesce(nullif(current_setting('app.valid_until',true),'')::timestamptz>clock_timestamp(),false)
           THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    END IF;
    IF expected<>item.version THEN
        SELECT * INTO prior FROM incident_history WHERE tenant_id=t AND incident_id=iid
          AND version=expected+1 AND actor=who AND action=verb;
        IF NOT FOUND THEN RETURN 'VERSION_CONFLICT'; END IF;
        RETURN CASE WHEN prior.fingerprint=digest THEN 'OK' ELSE 'STATE_CONFLICT' END;
    END IF;
    target:=CASE
        WHEN verb='triage' AND item.state='RECEIVED' THEN 'TRIAGED'
        WHEN verb='investigate' AND item.state IN ('TRIAGED','ACTION_REQUIRED') THEN 'INVESTIGATING'
        WHEN verb='request_action' AND item.state='INVESTIGATING' THEN 'ACTION_REQUIRED'
        WHEN verb='record_outcome' AND item.state IN ('INVESTIGATING','ACTION_REQUIRED') THEN 'OUTCOME_READY'
        WHEN verb='close' AND item.state='OUTCOME_READY' THEN 'CLOSED'
        WHEN verb='reopen' AND item.state='CLOSED' THEN 'INVESTIGATING' END;
    IF target IS NULL OR (verb<>'triage' AND item.assignee IS NULL) THEN RETURN 'STATE_CONFLICT'; END IF;
    IF verb='record_outcome' THEN
        -- A ledger posting proves a payment, never fraud or verified loss.
        IF assessment IS DISTINCT FROM 'INCONCLUSIVE' OR NOT EXISTS (
            SELECT FROM incident_intents l JOIN ledger_postings p
            ON (p.tenant_id,p.transfer_id)=(l.tenant_id,l.intent_id)
            WHERE l.tenant_id=t AND l.incident_id=iid AND l.valid_to IS NULL
                AND p.id=evidence AND p.posting_type='PAYMENT') THEN RETURN 'STATE_CONFLICT'; END IF;
        INSERT INTO incident_outcomes(tenant_id,id,incident_id,actor,assessment,state,revision,posting_id)
            VALUES(t,gen_random_uuid(),iid,who,assessment,target,expected+1,evidence);
    ELSIF evidence IS NOT NULL OR assessment IS NOT NULL THEN RETURN 'MALFORMED_REQUEST';
    END IF;
    stamp:=greatest(clock_timestamp(),item.updated_at+interval '1 microsecond');
    UPDATE incidents SET state=target,version=expected+1,updated_at=stamp,
        deadline=CASE WHEN target='CLOSED' THEN stamp ELSE stamp+interval '24 hours' END,
        assignee=coalesce(assignee,who)
        WHERE tenant_id=t AND id=iid RETURNING * INTO item;
    PERFORM incident_emit(item,who,verb,digest,trace);
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION incident_transition FROM PUBLIC;

CREATE FUNCTION incident_act(sid uuid,jwt_expiry timestamptz,iid uuid,expected bigint,
        verb text,evidence uuid,assessment text,trace text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    auth text:=case_authorize(sid,jwt_expiry);
BEGIN
    IF auth IS DISTINCT FROM 'OK' THEN RETURN auth; END IF;
    IF verb IS NULL OR verb NOT IN ('triage','investigate','request_action','record_outcome')
       THEN RETURN 'FORBIDDEN'; END IF;
    RETURN incident_transition(iid,expected,verb,evidence,assessment,trace,
                               current_setting('app.user_id')::uuid,false);
END $$;
REVOKE ALL ON FUNCTION incident_act FROM PUBLIC;
GRANT EXECUTE ON FUNCTION incident_act TO sentinel_wallet;

CREATE FUNCTION incident_service(iid uuid,expected bigint,verb text,trace text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=nullif(current_setting('app.tenant_id',true),'')::uuid;
BEGIN
    IF t IS NULL OR session_user::text<>'sg_incident_'||t::text
       OR verb IS NULL OR verb NOT IN ('close','reopen') THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'FORBIDDEN'; END IF;
    RETURN incident_transition(iid,expected,verb,NULL,NULL,trace,md5(session_user::text)::uuid,true);
END $$;
REVOKE ALL ON FUNCTION incident_service FROM PUBLIC;
GRANT EXECUTE ON FUNCTION incident_service TO sentinel_incident;
