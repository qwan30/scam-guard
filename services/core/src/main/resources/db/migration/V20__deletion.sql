CREATE INDEX evidence_consent_owner ON evidence_items(tenant_id,consent_id,owner_id,id);

CREATE FUNCTION deletion_blocked(eid uuid) RETURNS boolean
LANGUAGE sql SET search_path=pg_catalog,public,pg_temp AS $$
    WITH ctx AS (SELECT current_setting('app.tenant_id')::uuid AS t),
    sources AS (
        SELECT eid AS ref UNION ALL
        SELECT id FROM evidence_results,ctx WHERE tenant_id=t AND evidence_id=eid
    )
    SELECT EXISTS (SELECT FROM retention_exceptions WHERE tenant_id=t AND source_ref IN (SELECT ref FROM sources)
                       AND expires_at>clock_timestamp())
        OR EXISTS (SELECT FROM artifact_lineage WHERE tenant_id=t AND source_ref IN (SELECT ref FROM sources))
        OR EXISTS (SELECT FROM evidence_results WHERE tenant_id=t AND evidence_id=eid
                       AND (revision<>1 OR classifier_version<>'ocr-rules-v1' OR sanitized_text_ref IS NOT NULL))
        OR EXISTS (SELECT FROM evidence_bindings WHERE tenant_id=t AND evidence_id=eid)
        OR EXISTS (SELECT FROM case_evidence WHERE tenant_id=t AND evidence_ref=eid)
        OR EXISTS (SELECT FROM case_group_members WHERE tenant_id=t AND eid=ANY(evidence_refs))
        OR EXISTS (SELECT FROM decision_reasons WHERE tenant_id=t AND evidence_ref=eid)
        OR EXISTS (SELECT FROM decision_dependencies WHERE tenant_id=t AND resource_type='EVIDENCE'
                       AND resource_id=eid::text)
        OR EXISTS (SELECT FROM risk_tags WHERE tenant_id=t AND source_ref IN (SELECT ref FROM sources))
    FROM ctx
$$;

CREATE FUNCTION deletion_event(d deletion_requests, actor uuid, trace text) RETURNS void
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    event_data jsonb := jsonb_build_object('resource_ref',d.id,'status',d.state);
    audit_id uuid := gen_random_uuid();
BEGIN
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,after_hash,trace_id,at,retention_class,purge_after)
    VALUES(d.tenant_id,audit_id,actor,'DELETION_'||d.state,d.id,contract_digest(event_data),
        trace,d.updated_at,'NONFINANCIAL',d.updated_at+interval '90 days');
    PERFORM review_event('deletion_request',d.id,d.version,'deletion.status.v1',event_data,audit_id,d.id,trace);
END $$;

CREATE FUNCTION deletion_transition(rid uuid,target text,reason_code text) RETURNS deletion_requests
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    d deletion_requests%ROWTYPE;
    remaining bigint;
BEGIN
    SELECT * INTO STRICT d FROM deletion_requests WHERE tenant_id=t AND id=rid FOR UPDATE;
    IF d.state=target THEN RETURN d; END IF;
    IF NOT coalesce(CASE target
        WHEN 'ACCESS_REVOKED' THEN d.state='RECEIVED'
        WHEN 'ENUMERATING' THEN d.state IN ('ACCESS_REVOKED','PARTIAL','BLOCKED')
        WHEN 'PURGING' THEN d.state='ENUMERATING'
        WHEN 'VERIFYING' THEN d.state='PURGING'
        WHEN 'COMPLETED_ONLINE' THEN d.state='VERIFYING'
        WHEN 'COMPLETED' THEN d.state='COMPLETED_ONLINE'
        WHEN 'PARTIAL' THEN d.state IN ('ACCESS_REVOKED','ENUMERATING','PURGING','VERIFYING','COMPLETED_ONLINE')
        WHEN 'BLOCKED' THEN d.state IN ('RECEIVED','ACCESS_REVOKED','ENUMERATING','PURGING','VERIFYING','COMPLETED_ONLINE')
    END,false) THEN RAISE EXCEPTION 'STATE_CONFLICT'; END IF;
    IF target IN ('COMPLETED_ONLINE','COMPLETED') AND deletion_blocked(d.source_ref) THEN
        target:='BLOCKED';
        reason_code:='REVIEW_REQUIRED';
    END IF;
    SELECT count(*) INTO remaining FROM deletion_impacts WHERE tenant_id=t AND request_id=rid
        AND status<>'VERIFIED' AND (action<>'BACKUP_PENDING' OR target='COMPLETED');
    UPDATE deletion_requests SET state=target,version=version+1,updated_at=clock_timestamp(),
        unresolved_count=CASE WHEN target IN ('PARTIAL','BLOCKED') THEN greatest(remaining,1) ELSE remaining END,
        reason=CASE WHEN target IN ('PARTIAL','BLOCKED') THEN coalesce(reason_code,'REVIEW_REQUIRED') END
        WHERE tenant_id=t AND id=rid RETURNING * INTO d;
    PERFORM deletion_event(d,'f033a179-878d-4662-b799-164e84f356b1',replace(gen_random_uuid()::text,'-',''));
    RETURN d;
END $$;

CREATE FUNCTION wallet_receipt(rid uuid) RETURNS TABLE(result text,representation jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    d deletion_requests%ROWTYPE;
BEGIN
    SELECT * INTO d FROM deletion_requests WHERE tenant_id=current_setting('app.tenant_id')::uuid
        AND owner=current_setting('app.user_id')::uuid AND id=rid AND purpose='EVIDENCE_CHECK';
    IF NOT FOUND THEN result:='RESOURCE_NOT_FOUND'; RETURN NEXT; RETURN; END IF;
    result:='OK';
    representation:=jsonb_build_object('id',d.id,'status',d.state,'version',d.version,
        'updated_at',to_char(d.updated_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'eligible_completion_at',CASE WHEN d.state='COMPLETED_ONLINE' THEN
            to_char(d.backup_expires_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"') END,
        'exception_code',CASE d.state WHEN 'PARTIAL' THEN 'PURGE_PENDING' WHEN 'BLOCKED' THEN 'REVIEW_REQUIRED'
            WHEN 'COMPLETED_ONLINE' THEN 'BACKUP_PENDING' END);
    RETURN NEXT;
END $$;

CREATE FUNCTION deletion_fence(e evidence_items,actor uuid,trace text) RETURNS uuid
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    d deletion_requests%ROWTYPE;
    stamp timestamptz := clock_timestamp();
    event_data jsonb := jsonb_build_object('resource_ref',e.id,'status','DELETED');
BEGIN
    IF e.tenant_id IS DISTINCT FROM current_setting('app.tenant_id')::uuid THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    IF e.state='DELETED' THEN
        SELECT * INTO STRICT d FROM deletion_requests WHERE tenant_id=e.tenant_id AND source_ref=e.id
            AND purpose='EVIDENCE_CHECK' AND owner=e.owner_id AND source_revision=e.version-1;
        RETURN d.id;
    END IF;
    INSERT INTO deletion_requests(tenant_id,id,source_ref,source_revision,purpose,policy,policy_version,
        requested_at,effective_at,state,due_at,owner,unresolved_count,checkpoint,backup_expires_at,version,created_at,updated_at)
    VALUES(e.tenant_id,gen_random_uuid(),e.id,e.version,'EVIDENCE_CHECK','erase','1',stamp,stamp,
        'RECEIVED',stamp+interval '24 hours',e.owner_id,0,'{}',stamp+interval '7 days',1,stamp,stamp)
    RETURNING * INTO d;
    PERFORM deletion_event(d,actor,trace);
    INSERT INTO deletion_journal(tenant_id,id,source_ref,source_revision,effective_at,request_id)
    VALUES(e.tenant_id,gen_random_uuid(),e.id,e.version,stamp,d.id);
    INSERT INTO authority_epochs(tenant_id,id,resource_type,resource_id,resource_version,epoch,scope)
    VALUES(e.tenant_id,gen_random_uuid(),'EVIDENCE',e.id::text,e.version+1,1,'EVIDENCE_CHECK')
    ON CONFLICT(tenant_id,resource_type,resource_id) DO UPDATE SET
        epoch=authority_epochs.epoch+1,resource_version=excluded.resource_version,updated_at=stamp;
    UPDATE evidence_items SET state='DELETED',version=version+1,worker_token=NULL,lease_until=NULL,updated_at=stamp
        WHERE tenant_id=e.tenant_id AND id=e.id AND version=e.version;
    IF NOT FOUND THEN RAISE EXCEPTION 'VERSION_CONFLICT'; END IF;
    UPDATE evidence_bindings SET binding_status='REVOKED',valid_to=stamp,updated_at=stamp
        WHERE tenant_id=e.tenant_id AND evidence_id=e.id AND binding_status='ACTIVE';
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,after_hash,trace_id,at,retention_class,purge_after)
    VALUES(e.tenant_id,gen_random_uuid(),actor,'EVIDENCE_DELETED',e.id,contract_digest(event_data),
        trace,stamp,'NONFINANCIAL',stamp+interval '90 days');
    PERFORM review_event('evidence',e.id,e.version+1,'evidence.status.v1',event_data,d.id,d.id,trace);
    PERFORM deletion_transition(d.id,'ACCESS_REVOKED',NULL);
    IF deletion_blocked(e.id) THEN PERFORM deletion_transition(d.id,'BLOCKED','REVIEW_REQUIRED'); END IF;
    RETURN d.id;
END $$;

CREATE FUNCTION wallet_delete(eid uuid,expected bigint,trace text) RETURNS TABLE(result text,representation jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    u uuid := current_setting('app.user_id')::uuid;
    e evidence_items%ROWTYPE;
    rid uuid;
BEGIN
    PERFORM FROM authority_epochs WHERE tenant_id=t AND resource_type='EVIDENCE' AND resource_id=eid::text FOR UPDATE;
    SELECT * INTO e FROM evidence_items WHERE tenant_id=t AND owner_id=u AND id=eid FOR UPDATE;
    IF NOT FOUND THEN result:='RESOURCE_NOT_FOUND'; RETURN NEXT; RETURN; END IF;
    IF expected IS DISTINCT FROM (CASE WHEN e.state='DELETED' THEN e.version-1 ELSE e.version END) THEN
        result:='VERSION_CONFLICT'; RETURN NEXT; RETURN;
    END IF;
    rid:=deletion_fence(e,u,trace);
    RETURN QUERY SELECT * FROM wallet_receipt(rid);
END $$;

CREATE FUNCTION deletion_expire(eid uuid) RETURNS uuid
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    e evidence_items%ROWTYPE;
BEGIN
    PERFORM FROM authority_epochs WHERE tenant_id=t AND resource_type='EVIDENCE' AND resource_id=eid::text FOR UPDATE;
    SELECT * INTO e FROM evidence_items WHERE tenant_id=t AND id=eid AND retention_until<=clock_timestamp() FOR UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    RETURN deletion_fence(e,'f033a179-878d-4662-b799-164e84f356b1',replace(gen_random_uuid()::text,'-',''));
END $$;

CREATE FUNCTION deletion_withdrawal() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    e evidence_items%ROWTYPE;
    previous_tenant text := current_setting('app.tenant_id',true);
BEGIN
    PERFORM set_config('app.tenant_id',NEW.tenant_id::text,true);
    FOR e IN SELECT * FROM evidence_items WHERE tenant_id=NEW.tenant_id AND consent_id=NEW.id
        AND owner_id=NEW.principal_id AND state<>'DELETED' ORDER BY id LOOP
        PERFORM FROM authority_epochs WHERE tenant_id=e.tenant_id AND resource_type='EVIDENCE'
            AND resource_id=e.id::text FOR UPDATE;
        SELECT * INTO STRICT e FROM evidence_items WHERE tenant_id=NEW.tenant_id AND id=e.id FOR UPDATE;
        PERFORM deletion_fence(e,NEW.principal_id,replace(gen_random_uuid()::text,'-',''));
    END LOOP;
    PERFORM set_config('app.tenant_id',coalesce(previous_tenant,''),true);
    RETURN NEW;
END $$;

REVOKE ALL ON FUNCTION deletion_blocked,deletion_event,deletion_transition,deletion_fence,
    deletion_expire,deletion_withdrawal,wallet_delete,wallet_receipt FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_delete,wallet_receipt TO sentinel_wallet;
CREATE TRIGGER withdraw_evidence AFTER UPDATE OF withdrawn_at ON consents
    FOR EACH ROW WHEN (OLD.withdrawn_at IS NULL AND NEW.withdrawn_at IS NOT NULL AND NEW.purpose='EVIDENCE_CHECK')
    EXECUTE FUNCTION deletion_withdrawal();
