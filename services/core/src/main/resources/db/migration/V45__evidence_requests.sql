DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_request') THEN
        CREATE ROLE sentinel_request NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_request'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_request'::regrole) THEN
        RAISE EXCEPTION 'unsafe request role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sentinel_request;
REVOKE INSERT,UPDATE ON evidence_requests FROM sentinel_core;

CREATE UNIQUE INDEX evidence_request_open ON evidence_requests(tenant_id,case_id,owner) WHERE state='OPEN';
CREATE INDEX evidence_request_due ON evidence_requests(tenant_id,deadline,id) WHERE state='OPEN';

CREATE TABLE evidence_request_items (
    tenant_id uuid NOT NULL,
    request_id uuid NOT NULL,
    evidence_id uuid NOT NULL,
    revision revision_number NOT NULL,
    PRIMARY KEY(tenant_id,request_id,evidence_id),
    FOREIGN KEY(tenant_id,request_id) REFERENCES evidence_requests,
    FOREIGN KEY(tenant_id,evidence_id,revision) REFERENCES evidence_results(tenant_id,evidence_id,revision)
        ON DELETE CASCADE
);
CREATE INDEX request_item_purge ON evidence_request_items(tenant_id,evidence_id,revision);
ALTER TABLE evidence_request_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence_request_items FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON evidence_request_items
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE VIEW wallet_evidence_requests WITH (security_barrier=true) AS
SELECT r.tenant_id,r.owner,n.id AS notification_id,r.id,r.purpose,r.deadline,r.version,r.state
FROM wallet_notifications n JOIN customer_notifications raw ON (raw.tenant_id,raw.id)=(n.tenant_id,n.id)
JOIN evidence_requests r ON (r.tenant_id,r.id,r.owner)=(n.tenant_id,raw.resource_ref,n.owner)
WHERE n.template_key='EVIDENCE_REQUEST_OPEN';
GRANT SELECT ON wallet_evidence_requests TO sentinel_wallet;

CREATE FUNCTION evidence_request_emit(item evidence_requests,who uuid,verb text,trace text)
RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    aid uuid:=gen_random_uuid();
    stamp timestamptz:=item.updated_at;
BEGIN
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
    VALUES(item.tenant_id,aid,who,'evidence_request.'||verb,item.id,
        CASE WHEN item.version>1 THEN contract_digest(jsonb_build_array(item.id,1,'OPEN')) END,
        contract_digest(jsonb_build_array(item.id,item.version,item.state)),trace,stamp,'OPERATIONAL');
    PERFORM review_event('evidence_request',item.id,item.version,'evidence.requests.status.v1',
        jsonb_build_object('resource_ref',item.id,'status',item.state),aid,item.id,trace);
    INSERT INTO customer_notifications(tenant_id,id,owner,resource_ref,revision,channel,
        delivery_status,template,locale,attempt,dedup_key,created_at,updated_at,deliver_before)
    VALUES(item.tenant_id,CASE WHEN item.state='OPEN' THEN item.id ELSE gen_random_uuid() END,item.owner,item.id,item.version,'IN_APP',
        'PENDING','EVIDENCE_REQUEST_'||item.state,'vi-VN',0,
        contract_digest(jsonb_build_array(item.tenant_id,item.id,item.version,'IN_APP')),stamp,stamp,
        CASE WHEN item.state='OPEN' THEN item.deadline ELSE stamp+interval '24 hours' END);
END $$;
REVOKE ALL ON FUNCTION evidence_request_emit FROM PUBLIC;

CREATE FUNCTION evidence_request_proof(who uuid,body jsonb,OUT result text,OUT refs jsonb,
        OUT valid_until timestamptz)
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    consent uuid;
    ids uuid[];
    e evidence_items%ROWTYPE;
    proof evidence_results%ROWTYPE;
BEGIN
    result:='MALFORMED_REQUEST';
    IF jsonb_typeof(body->'evidence_ids') IS DISTINCT FROM 'array' OR body-'evidence_ids'-'consent_id'<>'{}'::jsonb
        OR jsonb_typeof(body->'consent_id') IS DISTINCT FROM 'string' THEN RETURN; END IF;
    IF jsonb_array_length(body->'evidence_ids') NOT BETWEEN 1 AND 100 THEN RETURN; END IF;
    BEGIN
        consent:=(body->>'consent_id')::uuid;
        SELECT array_agg(DISTINCT x::uuid) INTO ids FROM jsonb_array_elements_text(body->'evidence_ids') x;
    EXCEPTION WHEN invalid_text_representation THEN RETURN;
    END;
    IF cardinality(ids)<>jsonb_array_length(body->'evidence_ids') OR array_position(ids,NULL) IS NOT NULL THEN RETURN; END IF;
    result:='FORBIDDEN';
    PERFORM FROM consents WHERE tenant_id=t AND id=consent AND principal_id=who AND withdrawn_at IS NULL
        AND purpose='EVIDENCE_CHECK' AND granted_at<=clock_timestamp() AND version=1 AND policy_version='1' FOR SHARE;
    IF NOT FOUND THEN RETURN; END IF;
    refs:='[]';
    FOR e IN SELECT * FROM evidence_items WHERE tenant_id=t AND owner_id=who AND id=ANY(ids) ORDER BY id FOR UPDATE LOOP
        IF e.consent_id<>consent THEN RETURN; END IF;
        valid_until:=least(valid_until,e.retention_until);
        IF e.state<>'READY' OR e.scan_state<>'CLEAN' OR e.object_key IS NULL THEN result:='STATE_CONFLICT'; RETURN; END IF;
        SELECT * INTO proof FROM evidence_results WHERE tenant_id=t AND evidence_id=e.id
            ORDER BY revision DESC LIMIT 1 FOR SHARE;
        IF NOT FOUND OR proof.availability_at>clock_timestamp() THEN result:='STATE_CONFLICT'; RETURN; END IF;
        refs:=refs||jsonb_build_object('evidence_id',e.id,'revision',proof.revision);
    END LOOP;
    IF jsonb_array_length(refs)<>cardinality(ids) THEN result:='RESOURCE_NOT_FOUND'; RETURN; END IF;
    result:='OK';
END $$;
REVOKE ALL ON FUNCTION evidence_request_proof FROM PUBLIC;

CREATE FUNCTION evidence_request_guard(sid uuid,expiry timestamptz,target uuid,verb text,body jsonb,
        OUT result text,OUT item evidence_requests,OUT refs jsonb,OUT current_version bigint)
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    c cases%ROWTYPE;
    cap timestamptz;
    retention timestamptz;
    stamp timestamptz;
    analyst boolean:=verb IN ('request','cancel');
BEGIN
    IF verb IS NULL OR verb NOT IN ('request','fulfill','decline','cancel') THEN result:='FORBIDDEN'; RETURN; END IF;
    result:=CASE WHEN analyst THEN case_authorize(sid,expiry) ELSE wallet_authorize(sid,expiry) END;
    IF result IS DISTINCT FROM 'OK' THEN RETURN; END IF;
    result:='MALFORMED_REQUEST';
    IF jsonb_typeof(body) IS DISTINCT FROM 'object' THEN RETURN; END IF;
    IF verb='request' THEN
        IF body-'purpose'-'owner_ref'-'deadline'<>'{}'::jsonb OR (body->>'owner_ref') IS NULL
            OR coalesce(body->>'deadline','') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]([.][0-9]+)?Z$'
            THEN RETURN; END IF;
        IF body->>'purpose' IS DISTINCT FROM 'EVIDENCE_CHECK' THEN result:='FORBIDDEN'; RETURN; END IF;
        BEGIN
            item.owner:=(body->>'owner_ref')::uuid;
            item.deadline:=(body->>'deadline')::timestamptz;
        EXCEPTION WHEN invalid_text_representation OR datetime_field_overflow OR invalid_datetime_format THEN RETURN;
        END;
        item.case_id:=target;
        item.assignee:=u;
    ELSE
        IF verb<>'fulfill' AND body<>'{}'::jsonb THEN RETURN; END IF;
        SELECT * INTO item FROM evidence_requests WHERE tenant_id=t AND id=target AND (analyst OR owner=u) FOR UPDATE;
        IF NOT FOUND THEN result:='RESOURCE_NOT_FOUND'; RETURN; END IF;
        current_version:=item.version;
        IF verb='fulfill' THEN
            SELECT p.result,p.refs,p.valid_until INTO result,refs,retention FROM evidence_request_proof(u,body) p;
            IF result IS DISTINCT FROM 'OK' THEN RETURN; END IF;
        END IF;
    END IF;
    result:='RESOURCE_NOT_FOUND';
    SELECT * INTO c FROM cases WHERE tenant_id=t AND id=item.case_id FOR SHARE;
    IF NOT FOUND OR (analyst AND c.assignee IS DISTINCT FROM u) THEN RETURN; END IF;
    IF c.assignee=item.owner THEN result:='FORBIDDEN'; RETURN; END IF;
    IF verb='request' THEN current_version:=c.version; END IF;
    IF verb IN ('request','fulfill') THEN
        IF c.status NOT IN ('ASSIGNED','INVESTIGATING') OR c.assignee IS NULL THEN result:='STATE_CONFLICT'; RETURN; END IF;
        SELECT i.id,least(i.hold_deadline,i.expires_at) INTO item.original_ref,cap
            FROM case_intents l JOIN transfer_intents i ON (i.tenant_id,i.id)=(l.tenant_id,l.intent_id)
            WHERE l.tenant_id=t AND l.case_id=c.id AND l.active AND l.role='HOLD_REVIEW'
              AND i.principal_id=item.owner AND i.state='HELD' AND (verb='request' OR i.id=item.original_ref)
            ORDER BY least(i.hold_deadline,i.expires_at),i.id LIMIT 1 FOR SHARE;
        IF NOT FOUND THEN RETURN; END IF;
        IF item.deadline>cap THEN result:='STATE_CONFLICT'; RETURN; END IF;
    END IF;
    stamp:=clock_timestamp();
    result:=CASE
        WHEN current_setting('app.valid_until')::timestamptz<=stamp THEN 'AUTHENTICATION_REQUIRED'
        WHEN retention<=stamp THEN 'RESOURCE_EXPIRED'
        ELSE 'OK' END;
END $$;
REVOKE ALL ON FUNCTION evidence_request_guard FROM PUBLIC;

CREATE FUNCTION evidence_request_access(sid uuid,expiry timestamptz,target uuid,verb text,body jsonb)
RETURNS text LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT g.result FROM evidence_request_guard(sid,expiry,target,verb,body) g
$$;

CREATE FUNCTION evidence_request_act(sid uuid,expiry timestamptz,target uuid,verb text,expected bigint,body jsonb,trace text)
RETURNS TABLE(result text,representation jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    g record;
    item evidence_requests%ROWTYPE;
    stamp timestamptz;
BEGIN
    SELECT * INTO g FROM evidence_request_guard(sid,expiry,target,verb,body);
    result:=g.result;
    IF result IS DISTINCT FROM 'OK' THEN RETURN NEXT; RETURN; END IF;
    IF expected IS NULL THEN result:='PRECONDITION_REQUIRED'; RETURN NEXT; RETURN; END IF;
    IF coalesce(trace,'') !~ '^[a-f0-9]{32}$' THEN result:='MALFORMED_REQUEST'; RETURN NEXT; RETURN; END IF;
    IF (g.item).deadline<=clock_timestamp() THEN result:='RESOURCE_EXPIRED'; RETURN NEXT; RETURN; END IF;
    IF g.current_version<>expected THEN result:='VERSION_CONFLICT'; RETURN NEXT; RETURN; END IF;
    item:=g.item;
    stamp:=clock_timestamp();
    IF verb='request' THEN
        INSERT INTO evidence_requests(tenant_id,id,owner,assignee,case_id,original_ref,purpose,deadline,state,
            version,created_at,updated_at)
        VALUES(t,gen_random_uuid(),item.owner,u,target,item.original_ref,'EVIDENCE_CHECK',item.deadline,'OPEN',1,stamp,stamp)
        ON CONFLICT DO NOTHING RETURNING * INTO item;
        IF NOT FOUND THEN result:='STATE_CONFLICT'; RETURN NEXT; RETURN; END IF;
    ELSE
        IF item.state<>'OPEN' THEN result:='STATE_CONFLICT'; RETURN NEXT; RETURN; END IF;
        UPDATE evidence_requests SET version=version+1,updated_at=stamp,
            state=CASE verb WHEN 'fulfill' THEN 'FULFILLED' WHEN 'decline' THEN 'DECLINED' ELSE 'CANCELLED' END
            WHERE tenant_id=t AND id=target RETURNING * INTO STRICT item;
        IF verb='fulfill' THEN
            INSERT INTO evidence_request_items(tenant_id,request_id,evidence_id,revision)
            SELECT t,target,x.evidence_id,x.revision FROM jsonb_to_recordset(g.refs) x(evidence_id uuid,revision bigint);
        END IF;
    END IF;
    PERFORM evidence_request_emit(item,u,verb,trace);
    representation:=jsonb_build_object('id',item.id,'version',item.version,'status',item.state);
    RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION evidence_request_access,evidence_request_act FROM PUBLIC;
GRANT EXECUTE ON FUNCTION evidence_request_access,evidence_request_act TO sentinel_wallet;

CREATE FUNCTION evidence_request_refs(sid uuid,expiry timestamptz,rid uuid)
RETURNS TABLE(evidence_id uuid,revision bigint)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
BEGIN
    IF case_authorize(sid,expiry) IS DISTINCT FROM 'OK' THEN RETURN; END IF;
    RETURN QUERY SELECT p.evidence_id,p.revision::bigint FROM evidence_requests r
        JOIN cases c ON (c.tenant_id,c.id)=(r.tenant_id,r.case_id)
        JOIN case_intents l ON (l.tenant_id,l.case_id,l.intent_id)=(r.tenant_id,r.case_id,r.original_ref)
        JOIN transfer_intents i ON (i.tenant_id,i.id,i.principal_id)=(r.tenant_id,r.original_ref,r.owner)
        JOIN evidence_request_items p ON (p.tenant_id,p.request_id)=(r.tenant_id,r.id)
        JOIN evidence_items e ON (e.tenant_id,e.id,e.owner_id)=(t,p.evidence_id,r.owner)
        JOIN consents a ON (a.tenant_id,a.id,a.principal_id)=(t,e.consent_id,r.owner)
        WHERE r.tenant_id=t AND r.id=rid AND r.state='FULFILLED' AND r.owner<>u
          AND c.assignee=u AND c.status IN ('ASSIGNED','INVESTIGATING')
          AND l.active AND l.role='HOLD_REVIEW' AND i.state='HELD'
          AND a.withdrawn_at IS NULL AND a.version=1 AND a.policy_version='1' AND a.purpose='EVIDENCE_CHECK'
          AND a.granted_at<=clock_timestamp() AND e.state='READY' AND e.scan_state='CLEAN' AND e.object_key IS NOT NULL
          AND least(e.retention_until,i.expires_at,i.hold_deadline,current_setting('app.valid_until')::timestamptz)>clock_timestamp()
          AND p.revision=(SELECT max(x.revision) FROM evidence_results x WHERE x.tenant_id=t AND x.evidence_id=e.id)
        ORDER BY p.evidence_id FOR SHARE;
END $$;
REVOKE ALL ON FUNCTION evidence_request_refs FROM PUBLIC;
GRANT EXECUTE ON FUNCTION evidence_request_refs TO sentinel_wallet;

CREATE FUNCTION evidence_request_expire(batch_size integer) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=nullif(current_setting('app.tenant_id',true),'')::uuid;
    item evidence_requests%ROWTYPE;
    n integer:=0;
BEGIN
    IF t IS NULL OR session_user::text<>'sg_request_'||t::text OR batch_size IS NULL OR batch_size NOT BETWEEN 1 AND 100
        THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    FOR item IN
        WITH due AS (SELECT id FROM evidence_requests WHERE tenant_id=t AND state='OPEN' AND deadline<=clock_timestamp()
            ORDER BY deadline,id LIMIT batch_size FOR UPDATE SKIP LOCKED)
        UPDATE evidence_requests r SET state='EXPIRED',version=version+1,updated_at=clock_timestamp()
            FROM due WHERE r.tenant_id=t AND r.id=due.id RETURNING r.*
    LOOP
        PERFORM evidence_request_emit(item,md5(session_user::text)::uuid,'expire',replace(gen_random_uuid()::text,'-',''));
        n:=n+1;
    END LOOP;
    RETURN n;
END $$;
REVOKE ALL ON FUNCTION evidence_request_expire FROM PUBLIC;
GRANT EXECUTE ON FUNCTION evidence_request_expire TO sentinel_request;
