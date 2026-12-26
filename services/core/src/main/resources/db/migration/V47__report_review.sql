REVOKE INSERT,UPDATE ON risk_tags FROM sentinel_core;
CREATE INDEX report_tag_dependencies ON risk_tags(tenant_id,source_ref,id)
    WHERE source_type='REPORT' AND status IN ('CANDIDATE','VERIFIED');

CREATE TABLE report_history (
    tenant_id uuid NOT NULL,
    report_id uuid NOT NULL,
    version revision_number NOT NULL,
    actor uuid NOT NULL,
    action text NOT NULL,
    source_id uuid,
    source_revision revision_number,
    reason_code text NOT NULL,
    at timestamptz NOT NULL,
    PRIMARY KEY(tenant_id,report_id,version),
    FOREIGN KEY(tenant_id,report_id) REFERENCES reports,
    FOREIGN KEY(tenant_id,actor) REFERENCES users,
    CHECK ((source_id IS NULL)=(source_revision IS NULL))
);
ALTER TABLE report_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE report_history FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON report_history
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE FUNCTION report_revoke_tags(item reports,who uuid,trace text,locked_tags uuid[]) RETURNS void
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    tag risk_tags%ROWTYPE;
    aid uuid;
    stamp timestamptz;
BEGIN
    FOR tag IN SELECT * FROM risk_tags WHERE tenant_id=item.tenant_id AND source_type='REPORT'
        AND source_ref=item.id AND id=ANY(locked_tags) AND status IN ('CANDIDATE','VERIFIED') ORDER BY entity_ref,id FOR UPDATE
    LOOP
        aid:=gen_random_uuid();
        stamp:=clock_timestamp();
        UPDATE risk_tags SET status='REVOKED',version=version+1,updated_at=stamp,revoked_at=stamp
            WHERE tenant_id=tag.tenant_id AND id=tag.id;
        INSERT INTO authority_epochs(tenant_id,id,resource_type,resource_id,resource_version,epoch,scope)
            VALUES(tag.tenant_id,gen_random_uuid(),'TAG_SET',tag.entity_ref::text,1,1,'PAYMENT')
            ON CONFLICT(tenant_id,resource_type,resource_id) DO UPDATE SET
                epoch=authority_epochs.epoch+1,resource_version=authority_epochs.resource_version+1,updated_at=stamp;
        INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
            VALUES(tag.tenant_id,aid,who,'risk_tag.revoke',tag.id,
                contract_digest(jsonb_build_array(tag.id,tag.status,tag.version)),
                contract_digest(jsonb_build_array(tag.id,'REVOKED',tag.version+1,item.id,item.version,who)),
                trace,stamp,'OPERATIONAL');
        INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,event_type,
                schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
            VALUES(tag.tenant_id,'/sentinel/core','risk_tag',tag.id,tag.version+1,'risk.tag.changed.v1',1,
                format('["%s","%s"]',tag.tenant_id,tag.entity_ref),aid,item.id,trace,
                jsonb_build_object('entity_ref',tag.entity_ref,'resource_ref',tag.id,'status','REVOKED'),stamp,stamp);
    END LOOP;
END $$;
REVOKE ALL ON FUNCTION report_revoke_tags FROM PUBLIC;

CREATE FUNCTION report_act(sid uuid,expiry timestamptz,rid uuid,verb text,expected bigint,
        source uuid,reason text,trace text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    auth text:=review_authorize(sid,expiry,verb<>'triage');
    item reports%ROWTYPE;
    prior report_history%ROWTYPE;
    triage report_history%ROWTYPE;
    assigned uuid;
    planned uuid[];
    locked_tags uuid[]:='{}';
    fence record;
    target text;
    rev bigint;
    retention timestamptz;
    stamp timestamptz;
BEGIN
    IF auth IS DISTINCT FROM 'OK' THEN RETURN auth; END IF;
    IF expected IS NULL THEN RETURN 'PRECONDITION_REQUIRED'; END IF;
    IF expected NOT BETWEEN 1 AND 9007199254740990 OR coalesce(trace,'') !~ '^[a-f0-9]{32}$'
        OR reason IS NULL THEN RETURN 'MALFORMED_REQUEST'; END IF;
    target:=CASE verb WHEN 'triage' THEN 'TRIAGED' WHEN 'verify' THEN 'VERIFIED'
        WHEN 'reject' THEN 'REJECTED' WHEN 'inconclusive' THEN 'INCONCLUSIVE' WHEN 'revoke' THEN 'REVOKED' END;
    IF target IS NULL THEN RETURN 'MALFORMED_REQUEST'; END IF;
    IF current_setting('transaction_isolation')<>'read committed' THEN RETURN 'STATE_CONFLICT'; END IF;
    IF verb IN ('verify','revoke') THEN
        planned:=ARRAY(SELECT DISTINCT entity_ref FROM risk_tags WHERE tenant_id=t AND source_type='REPORT'
            AND source_ref=rid AND status IN ('CANDIDATE','VERIFIED') AND verb='revoke' ORDER BY entity_ref);
        FOR fence IN SELECT 'REPORT' AS kind,rid::text AS ref
            UNION ALL SELECT 'TAG_SET',x::text FROM unnest(planned) x ORDER BY 1,2
        LOOP
            -- Also serialize creation when no epoch exists yet.
            PERFORM pg_advisory_xact_lock(hashtextextended(t::text||'/'||fence.kind||'/'||fence.ref,0));
            PERFORM FROM authority_epochs WHERE tenant_id=t AND resource_type=fence.kind
                AND resource_id=fence.ref FOR UPDATE;
        END LOOP;
    END IF;
    SELECT c.assignee INTO assigned FROM cases c JOIN case_reports l
        ON (l.tenant_id,l.case_id)=(c.tenant_id,c.id)
        WHERE c.tenant_id=t AND l.report_id=rid AND l.valid_to IS NULL
            AND l.valid_from<=clock_timestamp() AND l.source='CONSUMER_REPORT'
            AND (verb='revoke' OR c.status IN ('ASSIGNED','INVESTIGATING'))
            AND (verb<>'triage' OR c.assignee=u)
        ORDER BY c.id LIMIT 1 FOR SHARE;
    IF NOT FOUND AND verb<>'revoke' THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    SELECT * INTO item FROM reports WHERE tenant_id=t AND id=rid FOR UPDATE;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    IF item.reporter_id=u THEN RETURN 'FORBIDDEN'; END IF;
    IF verb='revoke' THEN
        locked_tags:=ARRAY(SELECT id FROM risk_tags WHERE tenant_id=t AND source_type='REPORT'
            AND source_ref=rid AND status IN ('CANDIDATE','VERIFIED') ORDER BY entity_ref,id FOR UPDATE);
        IF planned IS DISTINCT FROM ARRAY(SELECT DISTINCT entity_ref FROM risk_tags WHERE tenant_id=t
                AND id=ANY(locked_tags) ORDER BY entity_ref)
            OR locked_tags IS DISTINCT FROM ARRAY(SELECT id FROM risk_tags WHERE tenant_id=t AND source_type='REPORT'
                AND source_ref=rid AND status IN ('CANDIDATE','VERIFIED') ORDER BY entity_ref,id)
        THEN RAISE EXCEPTION 'report dependencies changed' USING ERRCODE='40001'; END IF;
    END IF;
    SELECT * INTO triage FROM report_history WHERE tenant_id=t AND report_id=rid AND action='triage';
    IF verb<>'triage' AND (assigned=u OR triage.actor=u) THEN RETURN 'FORBIDDEN'; END IF;
    IF current_setting('app.valid_until')::timestamptz<=clock_timestamp() THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    IF expected<>item.version THEN
        SELECT * INTO prior FROM report_history WHERE tenant_id=t AND report_id=rid AND version=expected+1
            AND actor=u AND action=verb;
        IF NOT FOUND THEN RETURN 'VERSION_CONFLICT'; END IF;
        RETURN CASE WHEN prior.source_id IS NOT DISTINCT FROM source AND prior.reason_code=reason
            THEN 'OK' ELSE 'STATE_CONFLICT' END;
    END IF;
    IF item.status='REVOKED' OR (verb='triage' AND item.status<>'RECEIVED')
        OR (verb NOT IN ('triage','revoke') AND item.status<>'TRIAGED') THEN RETURN 'STATE_CONFLICT'; END IF;
    IF reason<>(CASE verb WHEN 'triage' THEN CASE WHEN source IS NULL THEN 'NO_EVIDENCE' ELSE 'SOURCE_CHECKED' END
            WHEN 'verify' THEN 'CORROBORATED' WHEN 'reject' THEN 'CONTRADICTED'
            WHEN 'inconclusive' THEN 'INSUFFICIENT' WHEN 'revoke' THEN 'SOURCE_REVOKED' END)
        OR (source IS NOT NULL AND verb NOT IN ('triage','verify')) THEN RETURN 'MALFORMED_REQUEST'; END IF;
    IF verb='verify' AND (source IS NULL OR triage.source_id IS DISTINCT FROM source)
        THEN RETURN 'STATE_CONFLICT'; END IF;
    IF source IS NOT NULL THEN
        SELECT l.revision,e.retention_until INTO rev,retention FROM report_evidence_items l
            JOIN evidence_items e ON (e.tenant_id,e.id)=(l.tenant_id,l.evidence_id)
            JOIN consents c ON (c.tenant_id,c.id)=(e.tenant_id,e.consent_id)
            JOIN evidence_results r ON (r.tenant_id,r.evidence_id,r.revision)=(l.tenant_id,l.evidence_id,l.revision)
            WHERE l.tenant_id=t AND l.report_id=rid AND l.evidence_id=source AND e.owner_id=item.reporter_id
              AND c.principal_id=item.reporter_id AND c.purpose='EVIDENCE_CHECK' AND c.policy_version='1'
              AND c.version=1 AND c.withdrawn_at IS NULL AND c.granted_at<=clock_timestamp()
              AND e.state='READY' AND e.scan_state='CLEAN' AND e.object_key IS NOT NULL
              AND r.availability_at<=clock_timestamp()
              AND l.revision=(SELECT max(x.revision) FROM evidence_results x WHERE x.tenant_id=t AND x.evidence_id=e.id)
            FOR SHARE;
        IF NOT FOUND OR (verb='verify' AND rev IS DISTINCT FROM triage.source_revision)
            THEN RETURN 'STATE_CONFLICT'; END IF;
    END IF;
    stamp:=clock_timestamp();
    IF current_setting('app.valid_until')::timestamptz<=stamp THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    IF retention<=stamp THEN RETURN 'STATE_CONFLICT'; END IF;
    UPDATE reports SET status=target,version=version+1,updated_at=stamp
        WHERE tenant_id=t AND id=rid RETURNING * INTO STRICT item;
    INSERT INTO report_history(tenant_id,report_id,version,actor,action,source_id,source_revision,reason_code,at)
        VALUES(t,rid,item.version,u,verb,source,rev,reason,stamp);
    IF verb IN ('verify','revoke') THEN
        INSERT INTO authority_epochs(tenant_id,id,resource_type,resource_id,resource_version,epoch,scope)
            VALUES(t,gen_random_uuid(),'REPORT',rid::text,item.version,1,'INVESTIGATION')
            ON CONFLICT(tenant_id,resource_type,resource_id) DO UPDATE SET
                epoch=authority_epochs.epoch+1,resource_version=excluded.resource_version,updated_at=stamp;
    END IF;
    IF verb='revoke' THEN PERFORM report_revoke_tags(item,u,trace,locked_tags); END IF;
    PERFORM report_emit(item,u,verb,trace);
    IF current_setting('app.valid_until')::timestamptz<=clock_timestamp() THEN
        RAISE EXCEPTION 'AUTHENTICATION_REQUIRED';
    END IF;
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION report_act FROM PUBLIC;
GRANT EXECUTE ON FUNCTION report_act TO sentinel_wallet;
