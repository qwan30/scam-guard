ALTER TABLE evidence_results ADD COLUMN payment_fields jsonb NOT NULL DEFAULT '[]';

CREATE FUNCTION valid_payment_fields(items jsonb) RETURNS boolean
LANGUAGE plpgsql IMMUTABLE SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE f jsonb;
BEGIN
    IF jsonb_typeof(items) IS DISTINCT FROM 'array' THEN RETURN false; END IF;
    IF jsonb_array_length(items)>16 OR octet_length(items::text)>8192 THEN RETURN false; END IF;
    FOR f IN SELECT value FROM jsonb_array_elements(items) LOOP
        IF jsonb_typeof(f)<>'object' OR NOT (f ?& ARRAY['source','parser','box','confidence','status',
            'institution','account_key','amount_minor','currency'])
            OR f-ARRAY['source','parser','box','confidence','status','institution','account_key','amount_minor','currency']<>'{}'
            OR jsonb_typeof(f->'confidence')<>'number'
            OR (f->>'confidence')::numeric NOT BETWEEN 0 AND 1 THEN RETURN false; END IF;
        IF f->>'source'='OCR' AND f->>'parser'='sg-ocr-v1' THEN
            IF jsonb_typeof(f->'box')<>'array' OR jsonb_array_length(f->'box')<>4
                OR EXISTS (SELECT FROM jsonb_array_elements(f->'box') x
                    WHERE jsonb_typeof(x)<>'number' OR x::text !~ '^[0-9]{1,8}$' OR (x::text)::int>16000000)
                THEN RETURN false; END IF;
        ELSIF f->>'source'='QR' AND f->>'parser'='vietqr-v1' AND f->'box'='null' THEN NULL;
        ELSE RETURN false; END IF;
        IF f->>'status'='OK' THEN
            IF (f->>'confidence')::numeric<0.9 OR jsonb_typeof(f->'institution')<>'string'
                OR f->>'institution' NOT IN ('970436','BANK01') OR (f->>'source'='QR' AND f->>'institution'<>'970436')
                OR jsonb_typeof(f->'account_key')<>'string' OR f->>'account_key' !~ '^[0-9a-f]{64}$'
                OR NOT ((f->'amount_minor'='null' AND f->'currency'='null')
                    OR (jsonb_typeof(f->'amount_minor')='number' AND f->>'amount_minor' ~ '^[1-9][0-9]{0,12}$'
                        AND f->'currency'='"VND"')) THEN RETURN false; END IF;
        ELSIF f->>'status' IN ('UNCERTAIN','INVALID') THEN
            IF f->'institution'<>'null' OR f->'account_key'<>'null' OR f->'amount_minor'<>'null'
                OR f->'currency'<>'null' THEN RETURN false; END IF;
        ELSE RETURN false; END IF;
    END LOOP;
    RETURN true;
EXCEPTION WHEN data_exception THEN RETURN false;
END $$;
REVOKE ALL ON FUNCTION valid_payment_fields FROM PUBLIC;
ALTER TABLE evidence_results ADD CONSTRAINT checked_fields CHECK (valid_payment_fields(payment_fields));

CREATE OR REPLACE FUNCTION evidence_job(eid uuid, op text, token uuid, detail jsonb) RETURNS jsonb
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
            WHEN op='ready' AND e.state='PROCESSING' AND valid_evidence_result(detail-'payment_fields')
                AND valid_payment_fields(coalesce(detail->'payment_fields','[]')) THEN 'READY'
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
                confidence,spans,availability_at,uncertain,payment_fields)
            VALUES(t,gen_random_uuid(),eid,1,convert_to((detail->'entities')::text,'UTF8'),detail->>'classifier_version',
                (detail->>'confidence')::numeric,detail->'spans',stamp,(detail->>'uncertain')::boolean,coalesce(detail->'payment_fields','[]'));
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
