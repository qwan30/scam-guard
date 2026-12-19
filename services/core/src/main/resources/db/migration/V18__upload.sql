ALTER TABLE evidence_items
    ADD COLUMN size_bytes integer CHECK (size_bytes BETWEEN 1 AND 10000000),
    ADD COLUMN upload_expires_at timestamptz,
    ADD COLUMN stored_at timestamptz,
    ADD CHECK (stored_at IS NULL OR (upload_expires_at IS NOT NULL AND stored_at < upload_expires_at));

CREATE FUNCTION wallet_evidence(eid uuid, op text, payload jsonb, expected bigint, trace text)
RETURNS TABLE(result text,representation jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    u uuid := current_setting('app.user_id')::uuid;
    cid uuid;
    e evidence_items%ROWTYPE;
    consent consents%ROWTYPE;
    stamp timestamptz;
BEGIN
    result:='OK';
    IF eid IS NULL OR op IS NULL OR op NOT IN ('upload','inspect','store','verify','complete','read','replay','reconcile') THEN
        result:='MALFORMED_REQUEST'; RETURN NEXT; RETURN;
    END IF;
    IF op='reconcile' THEN
        SELECT * INTO e FROM evidence_items WHERE tenant_id=t AND id=eid AND owner_id=u FOR UPDATE;
        IF NOT FOUND THEN result:='RESOURCE_NOT_FOUND'; RETURN NEXT; RETURN; END IF;
        representation:=jsonb_build_object('published',e.stored_at IS NOT NULL AND e.object_key=payload->>'object_key');
        RETURN NEXT; RETURN;
    END IF;
    IF op='upload' THEN
        IF (payload->>'consent_id') IS NULL OR (payload->>'consent_id') !~*
                '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
            OR coalesce(payload->>'media_type','') NOT IN ('image/png','image/jpeg')
            OR coalesce(payload->>'sha256','') !~ '^[0-9a-f]{64}$'
            OR jsonb_typeof(payload->'size_bytes') IS DISTINCT FROM 'number'
            OR (payload->>'size_bytes') !~ '^[1-9][0-9]{0,7}$' THEN
            result:='MALFORMED_REQUEST'; RETURN NEXT; RETURN;
        END IF;
        IF (payload->>'size_bytes')::integer>10000000 THEN
            result:='MALFORMED_REQUEST'; RETURN NEXT; RETURN;
        END IF;
        cid:=(payload->>'consent_id')::uuid;
    ELSE
        SELECT consent_id INTO cid FROM evidence_items WHERE tenant_id=t AND id=eid AND owner_id=u;
        IF NOT FOUND THEN result:='RESOURCE_NOT_FOUND'; RETURN NEXT; RETURN; END IF;
    END IF;

    PERFORM FROM authority_epochs WHERE tenant_id=t AND resource_type='CONSENT'
        AND resource_id=cid::text FOR SHARE;
    SELECT * INTO consent FROM consents WHERE tenant_id=t AND id=cid AND principal_id=u FOR SHARE;
    IF NOT FOUND THEN result:='RESOURCE_NOT_FOUND'; RETURN NEXT; RETURN; END IF;
    IF consent.purpose<>'EVIDENCE_CHECK' OR consent.withdrawn_at IS NOT NULL
        OR consent.granted_at>clock_timestamp() OR consent.policy_version<>'1' THEN
        result:='FORBIDDEN'; RETURN NEXT; RETURN;
    END IF;

    IF op='upload' THEN
        stamp:=clock_timestamp();
        INSERT INTO evidence_items(tenant_id,id,owner_id,consent_id,media_type,object_key,sha256,
            scan_state,retention_until,state,version,size_bytes,upload_expires_at,created_at,updated_at)
        VALUES(t,eid,u,cid,payload->>'media_type',format('%s/EVIDENCE_CHECK/%s/1',t,eid),
            payload->>'sha256','PENDING',stamp+interval '7 days','INITIATED',1,
            (payload->>'size_bytes')::integer,stamp+interval '5 minutes',stamp,stamp)
        RETURNING * INTO e;
    ELSE
        SELECT * INTO e FROM evidence_items WHERE tenant_id=t AND id=eid AND owner_id=u
            AND consent_id=cid FOR UPDATE;
        IF NOT FOUND OR e.state='DELETED' THEN result:='RESOURCE_NOT_FOUND'; RETURN NEXT; RETURN; END IF;
        stamp:=clock_timestamp();
        result:=CASE
            WHEN e.retention_until<=stamp THEN 'RESOURCE_EXPIRED'
            WHEN op='read' THEN 'OK'
            WHEN op='complete' AND e.version IS DISTINCT FROM expected THEN 'VERSION_CONFLICT'
            WHEN op='replay' AND e.upload_expires_at>stamp THEN 'OK'
            WHEN op='replay' THEN 'RESOURCE_EXPIRED'
            WHEN e.state<>'INITIATED' OR e.upload_expires_at IS NULL THEN 'STATE_CONFLICT'
            WHEN e.upload_expires_at<=stamp THEN 'RESOURCE_EXPIRED'
            WHEN op IN ('inspect','store') AND e.stored_at IS NOT NULL THEN 'STATE_CONFLICT'
            WHEN op IN ('verify','complete') AND e.stored_at IS NULL THEN 'STATE_CONFLICT'
            WHEN op='complete' AND e.sha256 IS DISTINCT FROM (payload->>'sha256') THEN 'STATE_CONFLICT'
            ELSE 'OK' END;
        IF result<>'OK' THEN RETURN NEXT; RETURN; END IF;
        IF op='store' THEN
            UPDATE evidence_items SET stored_at=stamp,updated_at=stamp,
                object_key=object_key||'/'||gen_random_uuid()::text
                WHERE tenant_id=t AND id=eid RETURNING * INTO e;
        ELSIF op='complete' THEN
            UPDATE evidence_items SET state='UPLOADED',version=version+1,updated_at=stamp
                WHERE tenant_id=t AND id=eid RETURNING * INTO e;
        END IF;
    END IF;

    representation:=jsonb_build_object('id',eid,'status',e.state,'version',e.version);
    IF op NOT IN ('complete','read') THEN
        representation:=representation || jsonb_build_object('consent_id',cid,'media_type',e.media_type,
            'sha256',e.sha256,'size_bytes',e.size_bytes,
            'expires_at',to_char(e.upload_expires_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));
    END IF;
    IF op='replay' THEN
        representation:=representation || jsonb_build_object('version',1,'status','INITIATED');
    END IF;
    IF op IN ('store','verify') THEN
        representation:=representation || jsonb_build_object('object_key',e.object_key);
    END IF;
    IF op IN ('upload','complete','store') THEN
        INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,after_hash,trace_id,at,retention_class,purge_after)
        VALUES(t,gen_random_uuid(),u,CASE WHEN op='store' THEN 'EVIDENCE_STORED' ELSE 'EVIDENCE_'||e.state END,
            eid,contract_digest(representation),trace,stamp,'NONFINANCIAL',stamp+interval '90 days');
    END IF;
    IF op='upload' THEN
        PERFORM review_event('evidence',eid,e.version,'evidence.status.v1',
            jsonb_build_object('resource_ref',eid,'status',e.state),eid,eid,trace);
    ELSIF op='complete' THEN
        PERFORM review_event('evidence',eid,e.version,'evidence.submitted.v1',
            jsonb_build_object('resource_ref',eid,'status',e.state,'evidence_id',eid),eid,eid,trace);
    END IF;
    RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION wallet_evidence FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_evidence TO sentinel_wallet;
