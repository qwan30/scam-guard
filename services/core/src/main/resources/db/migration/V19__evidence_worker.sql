DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_evidence') THEN
        CREATE ROLE sentinel_evidence NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_evidence'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_evidence'::regrole) THEN
        RAISE EXCEPTION 'unsafe evidence role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sentinel_evidence;

ALTER TABLE evidence_items
    ADD COLUMN attempts smallint NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 3),
    ADD COLUMN worker_token uuid,
    ADD COLUMN lease_until timestamptz,
    ADD CHECK ((worker_token IS NULL)=(lease_until IS NULL));
ALTER TABLE evidence_results ADD COLUMN uncertain boolean NOT NULL DEFAULT true;
CREATE INDEX evidence_work_queue ON evidence_items(tenant_id,updated_at,id)
    WHERE state IN ('UPLOADED','FAILED','QUARANTINED','PROCESSING');

CREATE FUNCTION evidence_pending() RETURNS SETOF uuid
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT e.id FROM evidence_items e
    JOIN consents c ON (c.tenant_id,c.id,c.principal_id)=(e.tenant_id,e.consent_id,e.owner_id)
    JOIN authority_epochs a ON a.tenant_id=c.tenant_id AND a.resource_type='CONSENT' AND a.resource_id=c.id::text
    JOIN tenants t ON t.id=e.tenant_id AND t.status='ACTIVE'
    JOIN users u ON u.tenant_id=e.tenant_id AND u.id=e.owner_id AND u.status='ACTIVE'
    WHERE e.tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid
      AND session_user::text=('sg_evidence_'||e.tenant_id::text)
      AND e.retention_until>statement_timestamp() AND e.stored_at IS NOT NULL
      AND e.object_key ~ format('^%s/EVIDENCE_CHECK/%s/1/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',e.tenant_id,e.id)
      AND c.purpose='EVIDENCE_CHECK' AND c.policy_version='1' AND c.withdrawn_at IS NULL
      AND c.granted_at<=statement_timestamp() AND a.scope=c.purpose AND c.version=1 AND a.resource_version=c.version AND a.epoch=1
      AND ((e.state IN ('UPLOADED','FAILED') AND e.attempts<3)
        OR (e.state IN ('QUARANTINED','PROCESSING') AND e.lease_until<=statement_timestamp()))
    ORDER BY e.updated_at,e.id
$$;

CREATE FUNCTION valid_evidence_result(d jsonb) RETURNS boolean
LANGUAGE plpgsql IMMUTABLE SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    item jsonb;
    coordinate jsonb;
BEGIN
    IF jsonb_typeof(d) IS DISTINCT FROM 'object' OR octet_length(d::text)>32768 THEN RETURN false; END IF;
    IF d-ARRAY['classifier_version','confidence','uncertain','spans','entities'] <> '{}'::jsonb
        OR d->>'classifier_version' IS DISTINCT FROM 'ocr-rules-v1'
        OR jsonb_typeof(d->'confidence') IS DISTINCT FROM 'number'
        OR jsonb_typeof(d->'uncertain') IS DISTINCT FROM 'boolean'
        OR jsonb_typeof(d->'spans') IS DISTINCT FROM 'array'
        OR jsonb_typeof(d->'entities') IS DISTINCT FROM 'array' THEN RETURN false; END IF;
    IF (d->>'confidence')::numeric NOT BETWEEN 0 AND 1 OR jsonb_array_length(d->'spans')>64
        OR jsonb_array_length(d->'entities')>16 THEN RETURN false; END IF;
    FOR item IN SELECT value FROM jsonb_array_elements(d->'spans') LOOP
        IF jsonb_typeof(item)<>'object' THEN RETURN false; END IF;
        IF item-ARRAY['code','box','confidence'] <> '{}'::jsonb
            OR coalesce(item->>'code','') NOT IN ('OTP','PASSWORD','TRANSFER','URGENCY','LINK')
            OR jsonb_typeof(item->'box') IS DISTINCT FROM 'array'
            OR jsonb_typeof(item->'confidence') IS DISTINCT FROM 'number' THEN RETURN false; END IF;
        IF jsonb_array_length(item->'box')<>4 OR (item->>'confidence')::numeric NOT BETWEEN 0 AND 1
            THEN RETURN false; END IF;
        FOR coordinate IN SELECT value FROM jsonb_array_elements(item->'box') LOOP
            IF jsonb_typeof(coordinate)<>'number' OR coordinate::text !~ '^[0-9]{1,8}$' THEN RETURN false; END IF;
            IF coordinate::text::integer>16000000 THEN RETURN false; END IF;
        END LOOP;
    END LOOP;
    FOR item IN SELECT value FROM jsonb_array_elements(d->'entities') LOOP
        IF jsonb_typeof(item)<>'object' THEN RETURN false; END IF;
        IF item-ARRAY['source','reputation','digest'] <> '{}'::jsonb
            OR coalesce(item->>'source','') NOT IN ('QR','LINK')
            OR coalesce(item->>'reputation','') NOT IN ('UNKNOWN','FLAGGED','LISTED')
            OR jsonb_typeof(item->'digest') IS DISTINCT FROM 'string'
            OR item->>'digest' !~ '^[0-9a-f]{64}$' THEN RETURN false; END IF;
    END LOOP;
    RETURN true;
END $$;

CREATE FUNCTION evidence_job(eid uuid, op text, token uuid, detail jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    e evidence_items%ROWTYPE;
    cid uuid;
    owner_ref uuid;
    stamp timestamptz;
    target text;
    event_data jsonb;
    worker_actor constant uuid := '52eb18a9-a09d-4b49-bb0d-d8cc9f29dd14';
    audit_id uuid;
    trace text;
BEGIN
    IF session_user::text IS DISTINCT FROM ('sg_evidence_'||t::text) THEN
        RETURN '{"status":"REVOKED"}';
    END IF;
    SELECT consent_id,owner_id INTO cid,owner_ref FROM evidence_items WHERE tenant_id=t AND id=eid;
    IF NOT FOUND THEN RETURN '{"status":"REVOKED"}'; END IF;
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN '{"status":"REVOKED"}'; END IF;
    PERFORM FROM users WHERE tenant_id=t AND id=owner_ref AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN '{"status":"REVOKED"}'; END IF;
    PERFORM FROM authority_epochs WHERE tenant_id=t AND resource_type='CONSENT' AND resource_id=cid::text
        AND scope='EVIDENCE_CHECK' AND resource_version=1 AND epoch=1 FOR SHARE;
    IF NOT FOUND THEN RETURN '{"status":"REVOKED"}'; END IF;
    PERFORM FROM consents WHERE tenant_id=t AND id=cid AND principal_id=owner_ref AND withdrawn_at IS NULL
        AND purpose='EVIDENCE_CHECK' AND policy_version='1' AND version=1 AND granted_at<=clock_timestamp() FOR SHARE;
    IF NOT FOUND THEN RETURN '{"status":"REVOKED"}'; END IF;
    SELECT * INTO e FROM evidence_items WHERE tenant_id=t AND id=eid AND consent_id=cid AND owner_id=owner_ref FOR UPDATE;
    stamp:=clock_timestamp();
    IF NOT FOUND OR e.state='DELETED' OR e.retention_until<=stamp OR e.stored_at IS NULL
        OR e.object_key IS NULL OR e.object_key !~ format('^%s/EVIDENCE_CHECK/%s/1/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',t,eid) THEN
        RETURN '{"status":"REVOKED"}';
    END IF;
    IF e.state IN ('READY','REJECTED') THEN RETURN jsonb_build_object('status',e.state); END IF;
    IF op='claim' THEN
        IF e.state IN ('QUARANTINED','PROCESSING') THEN
            IF e.lease_until>stamp THEN RETURN '{"status":"BUSY"}'; END IF;
            target:='FAILED';
        ELSIF e.state IN ('UPLOADED','FAILED') THEN
            IF e.attempts>=3 THEN RETURN '{"status":"EXHAUSTED"}'; END IF;
            target:='QUARANTINED';
        ELSE RETURN '{"status":"STALE"}';
        END IF;
    ELSE
        IF e.worker_token IS NULL OR e.worker_token IS DISTINCT FROM token OR e.lease_until<=stamp
            OR e.state NOT IN ('QUARANTINED','PROCESSING') THEN RETURN '{"status":"STALE"}'; END IF;
        target:=CASE
            WHEN op='scan_clean' AND e.state='QUARANTINED' THEN 'PROCESSING'
            WHEN op='ready' AND e.state='PROCESSING' AND valid_evidence_result(detail) THEN 'READY'
            WHEN op='reject' THEN 'REJECTED'
            WHEN op='fail' THEN 'FAILED' END;
        IF target IS NULL THEN RETURN '{"status":"STALE"}'; END IF;
    END IF;

    LOOP
        stamp:=clock_timestamp();
        IF e.retention_until<=stamp THEN RETURN '{"status":"REVOKED"}'; END IF;
        IF op<>'claim' AND e.lease_until<=stamp THEN RETURN '{"status":"STALE"}'; END IF;
        UPDATE evidence_items SET state=target,version=version+1,updated_at=stamp,
            scan_state=CASE WHEN target IN ('PROCESSING','READY') THEN 'CLEAN' ELSE target END,
            attempts=attempts+CASE WHEN target='QUARANTINED' THEN 1 ELSE 0 END,
            worker_token=CASE WHEN target='QUARANTINED' THEN gen_random_uuid() WHEN target='PROCESSING' THEN worker_token END,
            lease_until=CASE WHEN target='QUARANTINED' THEN stamp+interval '60 seconds' WHEN target='PROCESSING' THEN lease_until END
            WHERE tenant_id=t AND id=eid RETURNING * INTO e;
        event_data:=jsonb_build_object('resource_ref',eid,'status',target);
        IF target='READY' THEN
            INSERT INTO evidence_results(tenant_id,id,evidence_id,revision,extracted_entities,classifier_version,
                confidence,spans,availability_at,uncertain)
            VALUES(t,gen_random_uuid(),eid,1,convert_to((detail->'entities')::text,'UTF8'),detail->>'classifier_version',
                (detail->>'confidence')::numeric,detail->'spans',stamp,(detail->>'uncertain')::boolean);
            event_data:=event_data||jsonb_build_object('evidence_id',eid);
        END IF;
        audit_id:=gen_random_uuid();
        trace:=replace(audit_id::text,'-','');
        INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,after_hash,trace_id,at,retention_class,purge_after)
        VALUES(t,audit_id,worker_actor,'EVIDENCE_'||target,eid,contract_digest(event_data),
            trace,stamp,'NONFINANCIAL',stamp+interval '90 days');
        PERFORM review_event('evidence',eid,e.version,
            CASE WHEN target='READY' THEN 'evidence.ready.v1' ELSE 'evidence.status.v1' END,
            event_data,audit_id,eid,trace);
        EXIT WHEN op<>'claim' OR target<>'FAILED';
        IF e.attempts>=3 THEN RETURN '{"status":"EXHAUSTED"}'; END IF;
        target:='QUARANTINED';
    END LOOP;
    IF op='claim' THEN
        RETURN jsonb_build_object('status',e.state,'id',eid,'token',e.worker_token,'attempts',e.attempts,
            'object_key',e.object_key,'sha256',e.sha256,'media_type',e.media_type,'size_bytes',e.size_bytes);
    END IF;
    RETURN jsonb_build_object('status',e.state);
END $$;

REVOKE ALL ON FUNCTION evidence_pending,evidence_job,valid_evidence_result FROM PUBLIC;
GRANT EXECUTE ON FUNCTION evidence_pending,evidence_job TO sentinel_evidence;
