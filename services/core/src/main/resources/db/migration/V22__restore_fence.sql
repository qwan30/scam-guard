DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_restore') THEN
        CREATE ROLE sentinel_restore NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_restore'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_restore'::regrole) THEN
        RAISE EXCEPTION 'unsafe restore role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sentinel_restore;

CREATE FUNCTION deletion_fence(e evidence_items,actor uuid,trace text,rid uuid,effective timestamptz) RETURNS uuid
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    d deletion_requests%ROWTYPE;
    stamp timestamptz := effective;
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
    VALUES(e.tenant_id,rid,e.id,e.version,'EVIDENCE_CHECK','erase','1',stamp,stamp,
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

REVOKE ALL ON FUNCTION deletion_fence(evidence_items,uuid,text,uuid,timestamptz) FROM PUBLIC;
CREATE OR REPLACE FUNCTION deletion_fence(e evidence_items,actor uuid,trace text) RETURNS uuid
LANGUAGE sql SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT deletion_fence(e,actor,trace,gen_random_uuid(),clock_timestamp())
$$;

CREATE FUNCTION restore_scope(clone_only boolean) RETURNS uuid
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
BEGIN
    IF t IS NULL OR session_user::text<>('sg_restore_'||t::text)
        OR NOT pg_has_role(session_user,'sentinel_restore','MEMBER')
        OR (clone_only AND current_database() !~ '^sg_restore_.+')
        OR NOT EXISTS (SELECT FROM tenants WHERE id=t) THEN
        RAISE EXCEPTION 'FORBIDDEN' USING ERRCODE='42501';
    END IF;
    RETURN t;
END $$;

CREATE FUNCTION restore_manifest() RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := restore_scope(false);
BEGIN
    RETURN jsonb_build_object(
        'deletions',coalesce((
            SELECT jsonb_agg(jsonb_build_object('request_id',j.request_id,'source_ref',j.source_ref,
                'source_revision',j.source_revision,'owner',d.owner,
                'effective_at',to_char(j.effective_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'))
                ORDER BY j.request_id)
            FROM deletion_journal j JOIN deletion_requests d ON d.tenant_id=j.tenant_id AND d.id=j.request_id
            WHERE j.tenant_id=t AND d.purpose='EVIDENCE_CHECK'
        ),'[]'::jsonb),
        'withdrawals',coalesce((
            SELECT jsonb_agg(jsonb_build_object('id',id,'version',version,'owner',principal_id,
                'withdrawn_at',to_char(withdrawn_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'))
                ORDER BY id)
            FROM consents WHERE tenant_id=t AND withdrawn_at IS NOT NULL
        ),'[]'::jsonb));
END $$;

CREATE FUNCTION restore_consistent(manifest jsonb,require_purge boolean) RETURNS boolean
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := restore_scope(true);
BEGIN
    IF manifest IS DISTINCT FROM restore_manifest() THEN RETURN false; END IF;
    RETURN NOT EXISTS (
        SELECT FROM deletion_requests d
        LEFT JOIN deletion_journal j ON j.tenant_id=d.tenant_id AND j.request_id=d.id
        LEFT JOIN evidence_items e ON e.tenant_id=d.tenant_id AND e.id=d.source_ref
        LEFT JOIN authority_epochs a ON a.tenant_id=d.tenant_id AND a.resource_type='EVIDENCE'
            AND a.resource_id=d.source_ref::text
        WHERE d.tenant_id=t AND d.purpose='EVIDENCE_CHECK' AND (
            j.id IS NULL OR (j.source_ref,j.source_revision,j.effective_at)
                IS DISTINCT FROM (d.source_ref,d.source_revision,d.effective_at)
            OR e.id IS NULL OR e.owner_id<>d.owner OR e.version<>d.source_revision+1 OR e.state<>'DELETED'
            OR e.worker_token IS NOT NULL OR e.lease_until IS NOT NULL OR a.id IS NULL
            OR a.resource_version<>e.version OR a.scope<>'EVIDENCE_CHECK'
            OR EXISTS (SELECT FROM evidence_bindings b WHERE b.tenant_id=t AND b.evidence_id=e.id AND b.binding_status='ACTIVE')
            OR (require_purge AND (d.state NOT IN ('COMPLETED_ONLINE','COMPLETED')
                OR e.object_key IS NOT NULL OR e.sha256<>repeat('0',64) OR deletion_blocked(e.id)
                OR EXISTS (SELECT FROM evidence_results r WHERE r.tenant_id=t AND r.evidence_id=e.id)
                OR (SELECT count(*) FROM deletion_impacts p WHERE p.tenant_id=t AND p.request_id=d.id
                    AND p.artifact_ref=e.id AND p.status='VERIFIED' AND p.evidence_ref=j.id
                    AND p.artifact_type IN ('RAW_OBJECT','EVIDENCE_RESULTS','EXTERNAL_JOURNAL'))<>3))
        )
    ) AND NOT EXISTS (
        SELECT FROM evidence_items e WHERE e.tenant_id=t AND e.state='DELETED'
        AND NOT EXISTS (SELECT FROM deletion_requests d WHERE d.tenant_id=t AND d.source_ref=e.id
            AND d.purpose='EVIDENCE_CHECK')
    ) AND NOT EXISTS (
        SELECT FROM consents c LEFT JOIN authority_epochs a ON a.tenant_id=c.tenant_id
            AND a.resource_type='CONSENT' AND a.resource_id=c.id::text
        WHERE c.tenant_id=t AND c.withdrawn_at IS NOT NULL AND (
            a.id IS NULL OR a.resource_version<>c.version OR a.epoch<c.version OR a.scope<>c.purpose
            OR EXISTS (SELECT FROM evidence_items e WHERE e.tenant_id=t AND e.consent_id=c.id AND e.state<>'DELETED')
        )
    );
END $$;

CREATE FUNCTION restore_apply(manifest jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := restore_scope(true);
    item record;
    e evidence_items%ROWTYPE;
    c consents%ROWTYPE;
    service_actor constant uuid := '179b2334-4f43-4a31-b005-03df3055bb70';
    trace text;
    stamp timestamptz;
BEGIN
    IF jsonb_typeof(manifest->'deletions') IS DISTINCT FROM 'array'
        OR jsonb_typeof(manifest->'withdrawals') IS DISTINCT FROM 'array' THEN
        RAISE EXCEPTION 'INVALID_MANIFEST';
    END IF;
    LOCK TABLE consents,evidence_items,deletion_requests,deletion_journal,authority_epochs
        IN SHARE ROW EXCLUSIVE MODE;
    FOR item IN SELECT * FROM jsonb_to_recordset(manifest->'deletions') AS x(
        request_id uuid,source_ref uuid,source_revision bigint,effective_at timestamptz,owner uuid)
        ORDER BY source_ref LOOP
        SELECT * INTO e FROM evidence_items WHERE tenant_id=t AND id=item.source_ref FOR UPDATE;
        IF NOT FOUND OR e.owner_id IS DISTINCT FROM item.owner OR item.request_id IS NULL
            OR item.effective_at IS NULL OR NOT isfinite(item.effective_at)
            OR item.effective_at<e.created_at OR item.effective_at>clock_timestamp()
            OR item.source_revision IS DISTINCT FROM (CASE WHEN e.state='DELETED' THEN e.version-1 ELSE e.version END)
            THEN RAISE EXCEPTION 'RESTORE_SOURCE_MISMATCH'; END IF;
        IF e.state<>'DELETED' THEN
            PERFORM deletion_fence(e,service_actor,replace(gen_random_uuid()::text,'-',''),item.request_id,item.effective_at);
        END IF;
    END LOOP;
    FOR item IN SELECT * FROM jsonb_to_recordset(manifest->'withdrawals') AS x(
        id uuid,withdrawn_at timestamptz,version bigint,owner uuid) ORDER BY id LOOP
        SELECT * INTO c FROM consents WHERE tenant_id=t AND id=item.id FOR UPDATE;
        IF NOT FOUND OR c.principal_id IS DISTINCT FROM item.owner OR item.withdrawn_at IS NULL
            OR NOT isfinite(item.withdrawn_at) OR item.withdrawn_at<c.granted_at OR item.withdrawn_at>clock_timestamp()
            OR item.version IS DISTINCT FROM (CASE WHEN c.withdrawn_at IS NULL THEN c.version+1 ELSE c.version END)
            OR EXISTS (SELECT FROM evidence_items WHERE tenant_id=t AND consent_id=item.id AND state<>'DELETED')
            THEN RAISE EXCEPTION 'RESTORE_CONSENT_MISMATCH'; END IF;
        IF c.withdrawn_at IS NOT NULL THEN CONTINUE; END IF;
        stamp:=clock_timestamp();
        trace:=replace(gen_random_uuid()::text,'-','');
        UPDATE consents SET withdrawn_at=item.withdrawn_at,version=item.version,updated_at=stamp
            WHERE tenant_id=t AND id=c.id;
        UPDATE authority_epochs SET epoch=epoch+1,resource_version=item.version,updated_at=stamp
            WHERE tenant_id=t AND resource_type='CONSENT' AND resource_id=c.id::text
                AND resource_version=c.version AND scope=c.purpose;
        IF NOT FOUND THEN RAISE EXCEPTION 'RESTORE_AUTHORITY_MISMATCH'; END IF;
        INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,after_hash,trace_id,at,retention_class,purge_after)
        VALUES(t,gen_random_uuid(),service_actor,'CONSENT_WITHDRAWN',c.id,
            contract_digest(to_jsonb(item)),trace,stamp,'NONFINANCIAL',stamp+interval '90 days');
        PERFORM review_event('consent',c.id,item.version,'consent.status.v1',
            jsonb_build_object('resource_ref',c.id,'status','WITHDRAWN'),c.id,c.id,trace);
    END LOOP;
    IF NOT restore_consistent(manifest,false) THEN RAISE EXCEPTION 'RESTORE_INVENTORY_MISMATCH'; END IF;
    RETURN '{"status":"FENCED"}';
END $$;

CREATE FUNCTION restore_verify(manifest jsonb) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT restore_consistent(manifest,true)
$$;

REVOKE ALL ON FUNCTION restore_scope,restore_manifest,restore_consistent,restore_apply,restore_verify FROM PUBLIC;
GRANT EXECUTE ON FUNCTION restore_manifest,restore_apply,restore_verify TO sentinel_restore;
