CREATE OR REPLACE FUNCTION review_act(rid uuid, approval boolean, expected bigint, body jsonb, trace text)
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
        -- Serialize dispatch only within this tenant. Re-read committed workload after the wait.
        PERFORM pg_advisory_xact_lock(hashtextextended('review-dispatch/' || t::text,0));
        stamp:=clock_timestamp();
        IF expiry<=stamp THEN result:='AUTHENTICATION_REQUIRED'; RETURN NEXT; RETURN; END IF;
        IF least(i.expires_at,i.hold_deadline,r.expires_at)<=stamp THEN
            result:='RESOURCE_EXPIRED'; RETURN NEXT; RETURN;
        END IF;
        SELECT a.id INTO reviewer_id FROM users a JOIN role_grants g ON (g.tenant_id,g.user_id)=(a.tenant_id,a.id)
            WHERE a.tenant_id=t AND a.id NOT IN (u,i.principal_id) AND a.status='ACTIVE'
              AND g.role='REVIEWER' AND g.scope='CASE_QUEUE' AND g.revoked_at IS NULL AND g.granted_at<=stamp
            ORDER BY (SELECT count(*) FROM review_requests queued
                WHERE queued.tenant_id=t AND queued.assigned_reviewer=a.id
                  AND queued.status='PROPOSED' AND queued.expires_at>stamp),
                a.id LIMIT 1 FOR SHARE OF a,g;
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
