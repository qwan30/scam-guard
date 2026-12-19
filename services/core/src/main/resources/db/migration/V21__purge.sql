DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_purge') THEN
        CREATE ROLE sentinel_purge NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_purge'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_purge'::regrole) THEN
        RAISE EXCEPTION 'unsafe purge role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sentinel_purge;

ALTER TABLE evidence_items ADD COLUMN purge_not_before timestamptz;
UPDATE evidence_items SET purge_not_before=updated_at+interval '60 seconds'
    WHERE state='DELETED' AND attempts>0;

CREATE FUNCTION preserve_evidence_deadline() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    NEW.purge_not_before:=OLD.lease_until;
    RETURN NEW;
END $$;
CREATE TRIGGER preserve_evidence_deadline BEFORE UPDATE OF state ON evidence_items
    FOR EACH ROW WHEN (OLD.state<>'DELETED' AND NEW.state='DELETED')
    EXECUTE FUNCTION preserve_evidence_deadline();

CREATE INDEX evidence_expiry ON evidence_items(tenant_id,retention_until,id) WHERE state<>'DELETED';

ALTER TABLE evidence_items ADD COLUMN purged_result_id uuid;
CREATE INDEX purged_result_ref ON evidence_items(tenant_id,purged_result_id) WHERE purged_result_id IS NOT NULL;

CREATE FUNCTION protect_evidence_tombstone() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF OLD.object_key IS NULL
        OR (to_jsonb(OLD)-ARRAY['object_key','sha256','updated_at','purged_result_id'])
            IS DISTINCT FROM (to_jsonb(NEW)-ARRAY['object_key','sha256','updated_at','purged_result_id'])
        OR NEW.object_key IS NOT NULL OR NEW.sha256<>repeat('0',64)
        OR NOT EXISTS (SELECT FROM deletion_requests d WHERE d.tenant_id=OLD.tenant_id
            AND d.source_ref=OLD.id AND d.state='VERIFYING' AND d.source_revision=OLD.version-1
            AND d.checkpoint->>'purge_xid'=pg_current_xact_id()::text)
    THEN RAISE EXCEPTION 'SOURCE_REVOKED' USING ERRCODE='23514'; END IF;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION protect_evidence_tombstone FROM PUBLIC;
CREATE TRIGGER protect_evidence_tombstone BEFORE UPDATE ON evidence_items
    FOR EACH ROW WHEN (OLD.state='DELETED') EXECUTE FUNCTION protect_evidence_tombstone();

CREATE FUNCTION guard_purged_source() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    refs uuid[];
    ref uuid;
    source_id uuid;
    item evidence_items%ROWTYPE;
BEGIN
    CASE TG_TABLE_NAME
        WHEN 'case_group_members' THEN refs:=NEW.evidence_refs;
        WHEN 'decision_dependencies' THEN
            IF NEW.resource_type<>'EVIDENCE' OR NEW.resource_id !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
                THEN RETURN NEW; END IF;
            refs:=ARRAY[NEW.resource_id::uuid];
        WHEN 'case_evidence','decision_reasons' THEN refs:=ARRAY[NEW.evidence_ref];
        WHEN 'evidence_bindings','evidence_results' THEN refs:=ARRAY[NEW.evidence_id];
        ELSE refs:=ARRAY[NEW.source_ref];
    END CASE;
    FOR ref IN SELECT DISTINCT x FROM unnest(refs) x WHERE x IS NOT NULL ORDER BY x LOOP
        SELECT evidence_id INTO source_id FROM evidence_results WHERE tenant_id=NEW.tenant_id AND id=ref;
        SELECT * INTO item FROM evidence_items WHERE tenant_id=NEW.tenant_id
            AND (id=ref OR id=source_id OR purged_result_id=ref) FOR SHARE;
        IF FOUND AND item.state='DELETED' AND (
            (TG_TABLE_NAME NOT IN ('artifact_lineage','retention_exceptions')
                AND NOT (TG_TABLE_NAME='evidence_bindings' AND TG_OP='UPDATE'
                    AND to_jsonb(NEW)->>'binding_status'='REVOKED'))
            OR item.object_key IS NULL OR EXISTS (
            SELECT FROM deletion_requests WHERE tenant_id=item.tenant_id AND source_ref=item.id
                AND state IN ('PURGING','VERIFYING','COMPLETED_ONLINE','COMPLETED')
        )) THEN RAISE EXCEPTION 'SOURCE_REVOKED' USING ERRCODE='23514'; END IF;
    END LOOP;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION guard_purged_source FROM PUBLIC;
DO $$
DECLARE
    relation_name text;
BEGIN
    FOREACH relation_name IN ARRAY ARRAY['retention_exceptions','artifact_lineage','case_group_members',
        'risk_tags','decision_dependencies','case_evidence','decision_reasons','evidence_bindings','evidence_results'] LOOP
        EXECUTE format('CREATE TRIGGER guard_purged_source BEFORE INSERT OR UPDATE ON %I
            FOR EACH ROW EXECUTE FUNCTION guard_purged_source()',relation_name);
    END LOOP;
END $$;

CREATE FUNCTION purge_pending() RETURNS SETOF uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    eid uuid;
BEGIN
    IF t IS NULL OR session_user::text<>('sg_purge_'||t::text) THEN RETURN; END IF;
    FOR eid IN SELECT id FROM evidence_items WHERE tenant_id=t AND state<>'DELETED'
        AND retention_until<=statement_timestamp() ORDER BY retention_until,id LIMIT 32 FOR UPDATE SKIP LOCKED LOOP
        PERFORM deletion_expire(eid);
    END LOOP;
    RETURN QUERY SELECT d.id FROM deletion_requests d JOIN evidence_items e
        ON (e.tenant_id,e.id,e.owner_id)=(d.tenant_id,d.source_ref,d.owner)
        WHERE d.tenant_id=t AND d.purpose='EVIDENCE_CHECK' AND e.state='DELETED'
          AND (e.purge_not_before IS NULL OR e.purge_not_before<=clock_timestamp())
          AND (d.state IN ('ACCESS_REVOKED','PARTIAL','PURGING')
            OR (d.state='BLOCKED' AND NOT deletion_blocked(d.source_ref)))
        ORDER BY d.updated_at,d.id LIMIT 32 FOR UPDATE OF d SKIP LOCKED;
END $$;

CREATE FUNCTION purge_step(rid uuid,op text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := nullif(current_setting('app.tenant_id',true),'')::uuid;
    d deletion_requests%ROWTYPE;
    e evidence_items%ROWTYPE;
    proof uuid;
    stamp timestamptz;
BEGIN
    IF t IS NULL OR session_user::text<>('sg_purge_'||t::text) THEN RETURN '{"status":"REVOKED"}'; END IF;
    IF op IS NULL OR op NOT IN ('prepare','failed','verified') THEN RETURN '{"status":"STALE"}'; END IF;
    SELECT * INTO d FROM deletion_requests WHERE tenant_id=t AND id=rid AND purpose='EVIDENCE_CHECK' FOR UPDATE;
    IF NOT FOUND THEN RETURN '{"status":"REVOKED"}'; END IF;
    IF d.state IN ('COMPLETED','COMPLETED_ONLINE') THEN RETURN jsonb_build_object('status',d.state); END IF;
    SELECT * INTO e FROM evidence_items WHERE tenant_id=t AND id=d.source_ref AND owner_id=d.owner FOR UPDATE;
    IF NOT FOUND OR e.state<>'DELETED' OR e.version<>d.source_revision+1
        OR e.worker_token IS NOT NULL OR e.lease_until IS NOT NULL THEN RETURN '{"status":"STALE"}'; END IF;
    IF e.purge_not_before>clock_timestamp() THEN RETURN '{"status":"BUSY"}'; END IF;
    IF op='prepare' THEN
        IF d.state NOT IN ('ACCESS_REVOKED','PARTIAL','BLOCKED','PURGING') THEN
            RETURN jsonb_build_object('status',d.state);
        END IF;
        PERFORM FROM evidence_results WHERE tenant_id=t AND evidence_id=e.id ORDER BY id FOR UPDATE;
        IF deletion_blocked(e.id) OR e.object_key IS NULL
            OR (e.stored_at IS NULL AND e.object_key<>format('%s/EVIDENCE_CHECK/%s/1',t,e.id))
            OR (e.stored_at IS NOT NULL AND e.object_key !~ format(
                '^%s/EVIDENCE_CHECK/%s/1/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',t,e.id))
            OR NOT EXISTS (
            SELECT FROM deletion_journal WHERE tenant_id=t AND request_id=rid AND source_ref=e.id
                AND source_revision=d.source_revision AND effective_at=d.effective_at
        ) OR EXISTS (
            SELECT FROM deletion_impacts WHERE tenant_id=t AND request_id=rid AND
                (artifact_ref<>e.id OR (artifact_type,action) NOT IN (
                    ('RAW_OBJECT','DELETE'),('EVIDENCE_RESULTS','DELETE'),
                    ('EXTERNAL_JOURNAL','RETAIN_MINIMAL'),('BACKUP','BACKUP_PENDING')))
        ) THEN
            IF d.state='PARTIAL' THEN PERFORM deletion_transition(rid,'ENUMERATING',NULL); END IF;
            PERFORM deletion_transition(rid,'BLOCKED','REVIEW_REQUIRED');
            RETURN '{"status":"BLOCKED"}';
        END IF;
        IF d.state<>'PURGING' THEN PERFORM deletion_transition(rid,'ENUMERATING',NULL); END IF;
        INSERT INTO deletion_impacts(tenant_id,id,request_id,artifact_type,artifact_ref,action,status,retry_count)
        SELECT t,gen_random_uuid(),rid,kind,e.id,task,'PENDING',0 FROM (VALUES
            ('RAW_OBJECT','DELETE'),('EVIDENCE_RESULTS','DELETE'),
            ('EXTERNAL_JOURNAL','RETAIN_MINIMAL'),('BACKUP','BACKUP_PENDING')
        ) AS inventory(kind,task)
        ON CONFLICT(tenant_id,request_id,artifact_type,artifact_ref) DO NOTHING;
        PERFORM deletion_transition(rid,'PURGING',NULL);
        UPDATE deletion_requests SET checkpoint=jsonb_build_object('purge_xid',pg_current_xact_id()::text)
            WHERE tenant_id=t AND id=rid;
        RETURN jsonb_build_object('status','PURGING','source_ref',e.id,'source_revision',d.source_revision,
            'request_id',rid,'effective_at',to_char(d.effective_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
            'stored',e.stored_at IS NOT NULL,'object_key',e.object_key);
    END IF;
    IF d.state<>'PURGING' OR d.checkpoint->>'purge_xid' IS DISTINCT FROM pg_current_xact_id()::text THEN
        RETURN '{"status":"STALE"}';
    END IF;
    IF op='failed' THEN
        UPDATE deletion_impacts SET status='FAILED',retry_count=retry_count+1,updated_at=clock_timestamp()
            WHERE tenant_id=t AND request_id=rid AND action<>'BACKUP_PENDING' AND status<>'VERIFIED';
        PERFORM deletion_transition(rid,'PARTIAL','PURGE_PENDING');
        RETURN '{"status":"PARTIAL"}';
    END IF;
    IF deletion_blocked(e.id) THEN
        PERFORM deletion_transition(rid,'BLOCKED','REVIEW_REQUIRED');
        RETURN '{"status":"BLOCKED"}';
    END IF;
    PERFORM deletion_transition(rid,'VERIFYING',NULL);
    UPDATE evidence_items SET object_key=NULL,sha256=repeat('0',64),updated_at=clock_timestamp(),purged_result_id=(
        SELECT id FROM evidence_results WHERE tenant_id=t AND evidence_id=e.id AND revision=1)
        WHERE tenant_id=t AND id=e.id;
    DELETE FROM evidence_results WHERE tenant_id=t AND evidence_id=e.id;
    IF EXISTS (SELECT FROM evidence_results WHERE tenant_id=t AND evidence_id=e.id)
        OR NOT EXISTS (SELECT FROM evidence_items WHERE tenant_id=t AND id=e.id AND object_key IS NULL
            AND sha256=repeat('0',64) AND state='DELETED') THEN RAISE EXCEPTION 'STATE_CONFLICT'; END IF;
    SELECT id INTO STRICT proof FROM deletion_journal WHERE tenant_id=t AND request_id=rid;
    stamp:=clock_timestamp();
    UPDATE deletion_impacts SET status='VERIFIED',verified_at=stamp,evidence_ref=proof,updated_at=stamp
        WHERE tenant_id=t AND request_id=rid AND artifact_ref=e.id
          AND artifact_type IN ('RAW_OBJECT','EVIDENCE_RESULTS','EXTERNAL_JOURNAL');
    d:=deletion_transition(rid,'COMPLETED_ONLINE',NULL);
    RETURN jsonb_build_object('status',d.state);
END $$;

REVOKE ALL ON FUNCTION preserve_evidence_deadline,purge_pending,purge_step FROM PUBLIC;
GRANT EXECUTE ON FUNCTION purge_pending,purge_step TO sentinel_purge;
