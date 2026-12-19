ALTER TABLE review_requests
    ADD COLUMN proposal_decision uuid,
    ADD COLUMN assigned_reviewer uuid,
    ADD COLUMN disposition text CHECK (disposition IN ('RELEASE','DENY','REQUEST_MORE')),
    ADD COLUMN proposal_reason text,
    ADD COLUMN approval_reason text,
    ADD COLUMN proposal_hash sha256_hex,
    ADD FOREIGN KEY (tenant_id,assigned_reviewer) REFERENCES users,
    ADD CHECK (assigned_reviewer <> proposed_by);

CREATE INDEX reviewer_queue ON review_requests(tenant_id,assigned_reviewer,id) WHERE status='PROPOSED';

CREATE FUNCTION review_authorize(sid uuid, expiry timestamptz, approval boolean) RETURNS text
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    u uuid := current_setting('app.user_id')::uuid;
    until_time timestamptz;
BEGIN
    IF approval IS FALSE THEN RETURN case_authorize(sid,expiry); END IF;
    SELECT least(s.expires_at,expiry) INTO until_time FROM wallet_sessions s
        JOIN users a ON (a.tenant_id,a.id)=(s.tenant_id,s.user_id)
        JOIN tenants b ON b.id=s.tenant_id
        WHERE s.tenant_id=t AND s.user_id=u AND s.id=sid AND s.revoked_at IS NULL
          AND a.status='ACTIVE' AND b.status='ACTIVE' FOR SHARE;
    IF NOT FOUND OR expiry IS NULL OR until_time<=clock_timestamp() THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    PERFORM FROM role_grants WHERE tenant_id=t AND user_id=u AND role='REVIEWER' AND scope='CASE_QUEUE'
        AND granted_at<=clock_timestamp() AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND OR approval IS NULL THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM set_config('app.valid_until',until_time::text,true);
    RETURN 'OK';
END $$;

CREATE FUNCTION review_access(sid uuid, expiry timestamptz, rid uuid, cid uuid, approval boolean)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    u uuid := current_setting('app.user_id')::uuid;
    auth text := review_authorize(sid,expiry,approval);
    item record;
BEGIN
    IF auth<>'OK' THEN RETURN auth; END IF;
    SELECT c.assignee,r.assigned_reviewer,r.proposed_by,i.principal_id INTO item FROM review_requests r
        JOIN cases c ON (c.tenant_id,c.id)=(r.tenant_id,r.case_id)
        JOIN transfer_intents i ON (i.tenant_id,i.id)=(r.tenant_id,r.intent_id)
        WHERE r.tenant_id=t AND r.id=rid AND (cid IS NULL OR r.case_id=cid);
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    IF item.principal_id=u OR (approval AND item.proposed_by=u) THEN RETURN 'FORBIDDEN'; END IF;
    IF (CASE WHEN approval THEN item.assigned_reviewer ELSE item.assignee END) IS DISTINCT FROM u
        THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    PERFORM set_config('app.review_sid',sid::text,true);
    RETURN 'OK';
END $$;

CREATE FUNCTION review_json(r review_requests, h text) RETURNS jsonb
LANGUAGE sql AS $$
    SELECT jsonb_build_object('id',r.id,'version',r.version,'status',r.status,'intent_id',r.intent_id,
        'intent_hash',h,'intent_version',r.intent_version,
        'expires_at',to_char(r.expires_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'))
$$;

CREATE FUNCTION review_list(sid uuid, expiry timestamptz, rid uuid, after_id uuid, page_size int)
RETURNS TABLE(result text,representation jsonb,fingerprint text)
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    result := review_authorize(sid,expiry,true);
    IF result<>'OK' THEN RETURN NEXT; RETURN; END IF;
    RETURN QUERY SELECT 'OK'::text,review_json(r,i.intent_hash) || jsonb_build_object(
        'proposal_hash',r.proposal_hash,'disposition',r.disposition,'reason_code',r.proposal_reason),
        r.proposal_hash::text
        FROM review_requests r JOIN transfer_intents i ON (i.tenant_id,i.id)=(r.tenant_id,r.intent_id)
        JOIN cases c ON (c.tenant_id,c.id)=(r.tenant_id,r.case_id)
        WHERE r.tenant_id=current_setting('app.tenant_id')::uuid AND r.status='PROPOSED'
          AND r.assigned_reviewer=current_setting('app.user_id')::uuid AND r.assigned_reviewer<>i.principal_id
          AND c.status IN ('ASSIGNED','INVESTIGATING','REVIEW_PENDING') AND i.current_decision_id=r.proposal_decision
          AND EXISTS (SELECT FROM case_intents l WHERE l.tenant_id=r.tenant_id AND l.intent_id=i.id
              AND l.case_id=c.id AND l.active AND l.role='HOLD_REVIEW'
              AND l.linked_reason=ANY(r.reason_instance_ids::text[]))
          AND wallet_epochs(r.tenant_id,i.recipient_ref)=r.dependency_versions
          AND c.version=r.case_revision AND c.assignee=r.proposed_by AND i.intent_version=r.intent_version
          AND i.state='HELD' AND least(r.expires_at,i.expires_at,i.hold_deadline)>clock_timestamp()
          AND (rid IS NULL OR r.id=rid) AND (after_id IS NULL OR r.id>after_id)
        ORDER BY r.id LIMIT least(page_size,101);
    IF NOT FOUND AND rid IS NOT NULL THEN result:='RESOURCE_NOT_FOUND'; RETURN NEXT; END IF;
END $$;

CREATE FUNCTION review_pending(sid uuid, expiry timestamptz, rid uuid)
RETURNS TABLE(result text,representation jsonb,fingerprint text)
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT * FROM review_list(sid,expiry,rid,NULL,1) WHERE rid IS NOT NULL
$$;

CREATE FUNCTION review_inbox(sid uuid, expiry timestamptz, after_id uuid, page_size int)
RETURNS TABLE(result text,representation jsonb)
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT l.result,l.representation FROM review_list(sid,expiry,NULL,after_id,page_size) l
$$;

CREATE FUNCTION review_event(kind text, resource uuid, revision bigint, topic text, data jsonb,
    cause uuid, transfer uuid, trace text) RETURNS void LANGUAGE sql AS $$
    INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
        event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
    SELECT t,'/sentinel/core',kind,resource,revision,topic,1,format('["%s","%s"]',t,resource),
        cause,transfer,trace,data,clock_timestamp(),clock_timestamp()
    FROM (SELECT current_setting('app.tenant_id')::uuid AS t) scope
$$;

CREATE FUNCTION review_decide(i transfer_intents,r review_requests,e jsonb,trace text) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    t uuid := i.tenant_id;
    decision uuid := gen_random_uuid();
    next_request uuid := gen_random_uuid();
    target text := 'HELD';
    facts jsonb;
    stamp timestamptz := clock_timestamp();
BEGIN
    IF r.disposition='DENY' THEN
        target := 'DENIED';
        e := e || '{"action":"DENY","allowed_next_actions":["STATUS"],"required_controls":[]}'::jsonb;
        UPDATE case_intents SET active=false,intent_resolution='DENIED',updated_at=stamp
            WHERE tenant_id=t AND intent_id=i.id AND case_id=r.case_id AND role='HOLD_REVIEW' AND active;
    ELSE
        INSERT INTO review_requests(tenant_id,id,intent_id,case_id,intent_version,case_revision,
            reason_instance_ids,dependency_versions,expires_at,status,version)
        VALUES(t,next_request,i.id,r.case_id,r.intent_version,r.case_revision,r.reason_instance_ids,
            r.dependency_versions,r.expires_at,'OPEN',1);
        e := jsonb_set(e,'{review_scope,review_request_id}',to_jsonb(next_request));
        PERFORM review_event('review_request',next_request,1,'reviews.status.v1',
            jsonb_build_object('resource_ref',next_request,'status','OPEN'),r.id,i.id,trace);
    END IF;
    e := (e-'decision_envelope_hash') || jsonb_build_object('decision_id',decision,
        'supersedes',i.current_decision_id,'evaluated_at',to_char(stamp AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'),
        'expires_at',to_char(least(stamp+interval '120 seconds',r.expires_at)
            AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'));
    e := e || jsonb_build_object('decision_envelope_hash',contract_digest(e));
    SELECT s.values-'policy_epoch' INTO STRICT facts FROM feature_snapshots s
        WHERE s.tenant_id=t AND s.id=(e->>'feature_snapshot_id')::uuid;
    PERFORM persist_decision(e,jsonb_build_object('facts',facts,'now',stamp,'deadline',r.expires_at,
        'decision',decision,'prior',i.current_decision_id,'policy','sandbox-v1','fallback',e->'fallback_rule_id',
        'snapshot',e->'feature_snapshot_id','model',e->'model_version','source',i.recipient_ref,
        'epochs',r.dependency_versions,'scope',e->'review_scope','reasons',r.reason_instance_ids,
        'deny_supported',r.disposition='DENY'));
    INSERT INTO decision_dependencies(tenant_id,id,decision_id,resource_type,resource_id,epoch,resource_version,
        scope,finding_id,feature_snapshot_id,destination_account_id,destination_owner_id)
    SELECT t,gen_random_uuid(),decision,resource_type,resource_id,epoch,resource_version,scope,finding_id,
        feature_snapshot_id,destination_account_id,destination_owner_id FROM decision_dependencies
        WHERE tenant_id=t AND decision_id=i.current_decision_id;
    UPDATE transfer_intents SET state=target,current_decision_id=decision,state_version=state_version+1,updated_at=stamp
        WHERE tenant_id=t AND id=i.id;
    PERFORM review_event('transfer',i.id,i.state_version+1,'risk.decision.v1',
        (SELECT jsonb_object_agg(key,value) FROM jsonb_each(e) WHERE key IN ('decision_id','decision_envelope_hash',
            'intent_id','intent_version','policy_version','operational_status','action')),r.id,i.id,trace);
    PERFORM review_event('transfer',i.id,i.state_version+1,'payments.status.v1',
        jsonb_build_object('resource_ref',i.id,'status',target,'intent_id',i.id),r.id,i.id,trace);
END $$;

CREATE FUNCTION review_act(rid uuid, approval boolean, expected bigint, body jsonb, trace text)
RETURNS TABLE(result text,representation jsonb,fingerprint text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    u uuid := current_setting('app.user_id')::uuid;
    sid uuid := nullif(current_setting('app.review_sid',true),'')::uuid;
    expiry timestamptz := nullif(current_setting('app.valid_until',true),'')::timestamptz;
    r review_requests%ROWTYPE;
    c cases%ROWTYPE;
    i transfer_intents%ROWTYPE;
    e jsonb;
    stamp timestamptz;
    reviewer_id uuid;
    grant_id uuid := gen_random_uuid();
    reason text := body->>'reason_code';
    prior jsonb;
    next_status text;
    shared_case boolean;
BEGIN
    result := review_access(sid,expiry,rid,NULL,approval);
    IF result<>'OK' THEN RETURN NEXT; RETURN; END IF;
    SELECT x.* INTO STRICT i FROM transfer_intents x JOIN review_requests q
        ON (x.tenant_id,x.id)=(q.tenant_id,q.intent_id) WHERE q.tenant_id=t AND q.id=rid;
    PERFORM FROM authority_epochs WHERE tenant_id=t AND
        ((resource_type='POLICY' AND resource_id='sandbox') OR
         (resource_type='RECIPIENT' AND resource_id=i.recipient_ref::text))
        ORDER BY resource_type,resource_id FOR SHARE;
    -- Take the case write lock before wallet_lock_plan takes a shared lock to avoid concurrent upgrades.
    PERFORM FROM cases WHERE tenant_id=t AND id IN (
        SELECT case_id FROM review_requests WHERE tenant_id=t AND intent_id=i.id
    ) ORDER BY id FOR UPDATE;
    PERFORM set_config('app.user_id',i.principal_id::text,true);
    PERFORM wallet_lock_plan(i.id);
    PERFORM set_config('app.user_id',u::text,true);
    SELECT * INTO STRICT i FROM transfer_intents WHERE tenant_id=t AND id=i.id;
    SELECT * INTO STRICT r FROM review_requests WHERE tenant_id=t AND id=rid;
    SELECT * INTO STRICT c FROM cases WHERE tenant_id=t AND id=r.case_id;
    SELECT envelope INTO e FROM risk_decisions WHERE tenant_id=t AND id=i.current_decision_id;
    stamp := clock_timestamp();
    SELECT EXISTS (SELECT FROM case_intents l WHERE l.tenant_id=t AND l.case_id=c.id
        AND l.intent_id<>i.id AND l.role='HOLD_REVIEW') INTO shared_case;
    result := CASE
        WHEN expiry<=stamp THEN 'AUTHENTICATION_REQUIRED'
        WHEN (CASE WHEN approval THEN r.assigned_reviewer ELSE c.assignee END) IS DISTINCT FROM u THEN 'RESOURCE_NOT_FOUND'
        WHEN r.version IS DISTINCT FROM expected THEN 'VERSION_CONFLICT'
        WHEN least(i.expires_at,i.hold_deadline,r.expires_at)<=stamp THEN 'RESOURCE_EXPIRED'
        WHEN body->>'review_request_id' IS DISTINCT FROM rid::text OR reason IS NULL
          OR reason !~ '^[a-zA-Z0-9_-]{1,128}$' OR (NOT approval AND
            coalesce(body->>'disposition','') NOT IN ('RELEASE','DENY','REQUEST_MORE')) THEN 'MALFORMED_REQUEST'
        WHEN i.state<>'HELD' OR r.intent_id<>i.id OR c.version<>r.case_revision
          OR (NOT approval AND (r.status<>'OPEN' OR c.status NOT IN ('ASSIGNED','INVESTIGATING')))
          OR (approval AND (r.status<>'PROPOSED' OR (c.status<>'REVIEW_PENDING' AND NOT (shared_case AND c.status IN ('ASSIGNED','INVESTIGATING'))) OR c.assignee IS DISTINCT FROM r.proposed_by
            OR r.proposal_hash IS NULL OR r.proposal_hash IS DISTINCT FROM body->>'proposal_hash')) THEN 'STATE_CONFLICT'
        WHEN (approval AND r.proposal_decision IS DISTINCT FROM i.current_decision_id)
          OR (e#>>'{review_scope,expires_at}')::timestamptz IS DISTINCT FROM r.expires_at
          OR e#>>'{review_scope,intent_hash}' IS DISTINCT FROM i.intent_hash::text
          OR r.intent_version<>i.intent_version OR e->>'action' IS DISTINCT FROM 'HOLD'
          OR e#>>'{review_scope,review_request_id}' IS DISTINCT FROM rid::text
          OR e#>'{review_scope,reason_instance_ids}' IS DISTINCT FROM to_jsonb(r.reason_instance_ids)
          OR e->'reason_instance_ids' IS DISTINCT FROM to_jsonb(r.reason_instance_ids)
          OR e->'authority_epochs' IS DISTINCT FROM r.dependency_versions
          OR wallet_epochs(t,i.recipient_ref) IS DISTINCT FROM r.dependency_versions
          OR NOT EXISTS (SELECT FROM case_intents WHERE tenant_id=t AND intent_id=i.id AND case_id=c.id
            AND active AND role='HOLD_REVIEW' AND linked_reason=ANY(r.reason_instance_ids::text[]))
          THEN 'REEVALUATION_REQUIRED'
        ELSE 'OK' END;
    IF result<>'OK' THEN RETURN NEXT; RETURN; END IF;
    prior := review_json(r,i.intent_hash);
    IF NOT approval THEN
        SELECT a.id INTO reviewer_id FROM users a JOIN role_grants g ON (g.tenant_id,g.user_id)=(a.tenant_id,a.id)
            WHERE a.tenant_id=t AND a.id NOT IN (u,i.principal_id) AND a.status='ACTIVE'
              AND g.role='REVIEWER' AND g.scope='CASE_QUEUE' AND g.revoked_at IS NULL AND g.granted_at<=stamp
            ORDER BY a.id LIMIT 1 FOR SHARE;
        IF NOT FOUND THEN result:='STATE_CONFLICT'; RETURN NEXT; RETURN; END IF;
        r.proposed_by:=u;
        r.proposal_decision:=i.current_decision_id;
        r.assigned_reviewer:=reviewer_id;
        r.proposal_reason:=reason;
        r.disposition:=body->>'disposition';
        r.status:='PROPOSED';
        r.proposal_hash:=contract_digest(jsonb_build_array(t,prior,c.id,c.version,i.current_decision_id,
            r.reason_instance_ids,r.dependency_versions,u,reviewer_id,body));
        next_status:='REVIEW_PENDING';
    ELSE
        PERFORM FROM users a JOIN role_grants g ON (g.tenant_id,g.user_id)=(a.tenant_id,a.id)
            WHERE a.tenant_id=t AND a.id=r.proposed_by AND a.status='ACTIVE' AND g.role='ANALYST'
              AND g.scope='CASE_QUEUE' AND g.revoked_at IS NULL AND g.granted_at<=stamp FOR SHARE;
        IF NOT FOUND THEN result:='FORBIDDEN'; RETURN NEXT; RETURN; END IF;
        r.approved_by:=u;
        r.approval_reason:=reason;
        r.status:=CASE WHEN r.disposition='REQUEST_MORE' THEN 'REJECTED' ELSE 'APPROVED' END;
        next_status:=CASE WHEN r.disposition='REQUEST_MORE' THEN 'INVESTIGATING' ELSE 'RESOLVED' END;
    END IF;
    -- Review revisions belong to the individual intent. A shared case stays open for independent resolution.
    IF shared_case THEN
        UPDATE case_intents SET intent_resolution=CASE WHEN approval THEN r.disposition ELSE 'PROPOSED' END,
            updated_at=stamp WHERE tenant_id=t AND case_id=c.id AND intent_id=i.id AND active AND role='HOLD_REVIEW';
    ELSE
        IF c.status='ASSIGNED' THEN
            c.version:=c.version+1;
            UPDATE cases SET status='INVESTIGATING',version=c.version,updated_at=stamp WHERE tenant_id=t AND id=c.id;
            INSERT INTO case_actions(tenant_id,id,case_id,action,reason,actor,requested_at,revision)
                VALUES(t,gen_random_uuid(),c.id,'INVESTIGATING',reason,u,stamp,c.version);
            PERFORM review_event('case',c.id,c.version,'cases.status.v1',
                jsonb_build_object('resource_ref',c.id,'case_id',c.id,'status','INVESTIGATING'),rid,i.id,trace);
        END IF;
        r.case_revision:=c.version+1;
        UPDATE cases SET status=next_status,version=r.case_revision,updated_at=stamp WHERE tenant_id=t AND id=c.id;
        INSERT INTO case_actions(tenant_id,id,case_id,action,reason,actor,reviewer,requested_at,approved_at,revision)
            VALUES(t,gen_random_uuid(),c.id,next_status,reason,r.proposed_by,r.assigned_reviewer,
                CASE WHEN approval THEN r.updated_at ELSE stamp END,CASE WHEN approval THEN stamp END,r.case_revision);
        PERFORM review_event('case',c.id,r.case_revision,'cases.status.v1',
            jsonb_build_object('resource_ref',c.id,'case_id',c.id,'status',next_status),rid,i.id,trace);
    END IF;
    UPDATE review_requests SET status=r.status,proposed_by=r.proposed_by,approved_by=r.approved_by,
        proposal_decision=r.proposal_decision,assigned_reviewer=r.assigned_reviewer,proposal_hash=r.proposal_hash,proposal_reason=r.proposal_reason,
        approval_reason=r.approval_reason,disposition=r.disposition,case_revision=r.case_revision,
        version=expected+1,updated_at=stamp WHERE tenant_id=t AND id=rid RETURNING * INTO r;
    PERFORM review_event('review_request',rid,r.version,'reviews.status.v1',
        jsonb_build_object('resource_ref',rid,'status',r.status),rid,i.id,trace);
    IF approval AND r.disposition='RELEASE' THEN
        INSERT INTO review_grants(tenant_id,id,request_id,intent_id,case_id,intent_version,intent_hash,
            case_revision,reason_instance_ids,dependency_versions,proposed_by,approved_by,expires_at,status,version)
        VALUES(t,grant_id,rid,i.id,c.id,i.intent_version,i.intent_hash,r.case_revision,r.reason_instance_ids,
            r.dependency_versions,r.proposed_by,u,least(stamp+interval '120 seconds',i.expires_at,i.hold_deadline,r.expires_at),'ISSUED',1);
        PERFORM review_event('review_grant',grant_id,1,'reviews.status.v1',
            jsonb_build_object('resource_ref',grant_id,'status','ISSUED'),rid,i.id,trace);
        PERFORM set_config('app.user_id',i.principal_id::text,true);
        PERFORM wallet_queue_review(t,i.id,grant_id);
        PERFORM set_config('app.user_id',u::text,true);
    ELSIF approval THEN
        PERFORM review_decide(i,r,e,trace);
    END IF;
    representation:=review_json(r,i.intent_hash);
    fingerprint:=r.proposal_hash;
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
        VALUES(t,gen_random_uuid(),u,'REVIEW_'||r.status,rid,contract_digest(prior),
            contract_digest(jsonb_build_array(representation,fingerprint,body)),trace,stamp,'FINANCIAL');
    IF expiry<=clock_timestamp() THEN RAISE EXCEPTION 'AUTHENTICATION_REQUIRED'; END IF;
    IF least(i.expires_at,i.hold_deadline,r.expires_at)<=clock_timestamp() THEN RAISE EXCEPTION 'RESOURCE_EXPIRED'; END IF;
    RETURN NEXT;
END $$;

REVOKE ALL ON FUNCTION review_authorize,review_access,review_json,review_list,review_pending,
    review_inbox,review_event,review_decide,review_act FROM PUBLIC;
GRANT EXECUTE ON FUNCTION review_access,review_pending,review_inbox,review_act TO sentinel_wallet;
