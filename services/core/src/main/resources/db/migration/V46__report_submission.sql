REVOKE INSERT,UPDATE ON reports,case_reports FROM sentinel_core;
CREATE INDEX report_quota ON reports(tenant_id,reporter_id,created_at);
ALTER TABLE reports ADD COLUMN attachment_digest sha256_hex;

CREATE TABLE report_evidence_items (
    tenant_id uuid NOT NULL, report_id uuid NOT NULL, evidence_id uuid NOT NULL, revision revision_number NOT NULL,
    PRIMARY KEY(tenant_id,report_id,evidence_id),
    FOREIGN KEY(tenant_id,report_id) REFERENCES reports,
    FOREIGN KEY(tenant_id,evidence_id,revision) REFERENCES evidence_results(tenant_id,evidence_id,revision) ON DELETE CASCADE
);
CREATE INDEX report_item_purge ON report_evidence_items(tenant_id,evidence_id,revision);
ALTER TABLE report_evidence_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE report_evidence_items FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON report_evidence_items USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE TABLE report_status_history (
    tenant_id uuid NOT NULL, report_id uuid NOT NULL, version revision_number NOT NULL,
    id uuid NOT NULL, actor uuid NOT NULL, verb text NOT NULL, status text NOT NULL, at timestamptz NOT NULL,
    PRIMARY KEY(tenant_id,report_id,version),
    FOREIGN KEY(tenant_id,report_id) REFERENCES reports
);
ALTER TABLE report_status_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE report_status_history FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON report_status_history USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE VIEW wallet_reports WITH (security_barrier=true) AS
SELECT tenant_id,reporter_id,id,version,status FROM reports
WHERE tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid
  AND reporter_id=nullif(current_setting('app.user_id',true),'')::uuid
  AND nullif(current_setting('app.valid_until',true),'')::timestamptz>clock_timestamp();
GRANT SELECT ON wallet_reports TO sentinel_wallet;

CREATE FUNCTION report_emit(item reports,who uuid,verb text,trace text)
RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    aid uuid:=gen_random_uuid();
    stamp timestamptz:=item.updated_at;
BEGIN
    INSERT INTO report_status_history VALUES(item.tenant_id,item.id,item.version,aid,who,verb,item.status,stamp);
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
    VALUES(item.tenant_id,aid,who,'report.'||verb,item.id,
        (SELECT a.after_hash FROM report_status_history h JOIN audit_log a USING(tenant_id,id)
         WHERE h.tenant_id=item.tenant_id AND h.report_id=item.id AND h.version=item.version-1),
        contract_digest(jsonb_build_array(item.id,item.version,item.status,item.dedup_key,item.attachment_digest)),trace,stamp,'OPERATIONAL');
    PERFORM review_event('report',item.id,item.version,'reports.status.v1',
        jsonb_build_object('resource_ref',item.id,'report_id',item.id,'status',item.status),aid,item.id,trace);
    INSERT INTO customer_notifications(tenant_id,id,owner,resource_ref,revision,channel,
        delivery_status,template,locale,attempt,dedup_key,created_at,updated_at,deliver_before)
    VALUES(item.tenant_id,CASE WHEN item.version=1 THEN item.id ELSE gen_random_uuid() END,
        item.reporter_id,item.id,item.version,'IN_APP','PENDING','REPORT_'||item.status,'vi-VN',0,
        contract_digest(jsonb_build_array(item.tenant_id,item.id,item.version,'IN_APP')),stamp,stamp,stamp+interval '24 hours');
END $$;
REVOKE ALL ON FUNCTION report_emit FROM PUBLIC;

CREATE FUNCTION report_guard(body jsonb,OUT result text,OUT txid uuid,OUT recipient uuid,OUT refs jsonb)
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    subject uuid;
    ids uuid[];
    proof record;
    grp record;
    retention timestamptz;
BEGIN
    result:='MALFORMED_REQUEST';
    IF jsonb_typeof(body) IS DISTINCT FROM 'object' OR body-'subject_ref'-'reason_code'-'evidence_ids'<>'{}'::jsonb
       OR coalesce(body->>'reason_code','') NOT IN ('IMPERSONATION','URGENT_PAYMENT','SUSPECTED_SCAM')
       OR jsonb_typeof(body->'subject_ref') IS DISTINCT FROM 'string'
       OR jsonb_typeof(coalesce(body->'evidence_ids','[]'))<>'array' THEN RETURN; END IF;
    IF jsonb_array_length(body->'evidence_ids')>100 THEN RETURN; END IF;
    BEGIN
        subject:=(body->>'subject_ref')::uuid;
        ids:=ARRAY(SELECT DISTINCT x::uuid FROM jsonb_array_elements_text(body->'evidence_ids') x);
    EXCEPTION WHEN invalid_text_representation THEN RETURN;
    END;
    IF cardinality(ids)<>jsonb_array_length(body->'evidence_ids') OR array_position(ids,NULL) IS NOT NULL THEN RETURN; END IF;
    SELECT id INTO txid FROM transfer_intents WHERE tenant_id=t AND principal_id=u AND id=subject FOR SHARE;
    SELECT id INTO recipient FROM recipients WHERE tenant_id=t AND owner_id=u AND id=subject FOR SHARE;
    IF num_nonnulls(txid,recipient)<>1 THEN result:='RESOURCE_NOT_FOUND'; RETURN; END IF;
    refs:='[]';
    FOR grp IN SELECT consent_id,jsonb_agg(id ORDER BY id) AS members FROM evidence_items
        WHERE tenant_id=t AND owner_id=u AND id=ANY(ids) GROUP BY consent_id ORDER BY consent_id LOOP
        SELECT * INTO proof FROM evidence_request_proof(u,jsonb_build_object('consent_id',grp.consent_id,'evidence_ids',grp.members));
        IF proof.result IS DISTINCT FROM 'OK' THEN result:=proof.result; RETURN; END IF;
        refs:=refs||proof.refs;
        retention:=least(retention,proof.valid_until);
    END LOOP;
    IF jsonb_array_length(refs)<>cardinality(ids) THEN result:='RESOURCE_NOT_FOUND'; RETURN; END IF;
    IF retention<=clock_timestamp() THEN result:='RESOURCE_EXPIRED'; RETURN; END IF;
    IF NOT coalesce(nullif(current_setting('app.valid_until',true),'')::timestamptz>clock_timestamp(),false)
        THEN result:='AUTHENTICATION_REQUIRED'; RETURN; END IF;
    result:='OK';
END $$;
REVOKE ALL ON FUNCTION report_guard FROM PUBLIC;

CREATE FUNCTION wallet_report_access(body jsonb) RETURNS text
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT g.result FROM report_guard(body) g
$$;
REVOKE ALL ON FUNCTION wallet_report_access FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_report_access TO sentinel_wallet;

CREATE FUNCTION wallet_report_submit(rid uuid,body jsonb,trace text) RETURNS TABLE(result text,representation jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    item reports%ROWTYPE;
    g record;
    fingerprint text;
    stamp timestamptz;
    cid uuid:=gen_random_uuid();
    aid uuid:=gen_random_uuid();
BEGIN
    IF rid IS NULL OR coalesce(trace,'') !~ '^[a-f0-9]{32}$' THEN result:='MALFORMED_REQUEST'; RETURN NEXT; RETURN; END IF;
    IF current_setting('transaction_isolation')<>'read committed' THEN result:='STATE_CONFLICT'; RETURN NEXT; RETURN; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended(t::text||'/report/'||u::text,0));
    SELECT * INTO g FROM report_guard(body);
    result:=g.result;
    IF result IS DISTINCT FROM 'OK' THEN RETURN NEXT; RETURN; END IF;
    fingerprint:=contract_digest(jsonb_build_array(t,u,g.txid,g.recipient,body->>'reason_code'));
    SELECT * INTO item FROM reports WHERE tenant_id=t AND reporter_id=u AND dedup_key=fingerprint FOR SHARE;
    IF FOUND THEN
        IF item.attachment_digest IS DISTINCT FROM contract_digest(g.refs) THEN result:='STATE_CONFLICT'; RETURN NEXT; RETURN; END IF;
    ELSE
        stamp:=clock_timestamp();
        IF (SELECT count(*) FROM reports WHERE tenant_id=t AND reporter_id=u AND created_at>stamp-interval '1 hour')>=5
            THEN result:='QUOTA_EXCEEDED'; RETURN NEXT; RETURN; END IF;
        INSERT INTO reports(tenant_id,id,reporter_id,transaction_id,recipient_ref,report_type,status,version,
            dedup_key,attachment_digest,created_at,updated_at)
        VALUES(t,rid,u,g.txid,g.recipient,body->>'reason_code','RECEIVED',1,fingerprint,contract_digest(g.refs),stamp,stamp)
        RETURNING * INTO item;
        INSERT INTO report_evidence_items(tenant_id,report_id,evidence_id,revision)
            SELECT t,rid,x.evidence_id,x.revision FROM jsonb_to_recordset(g.refs) x(evidence_id uuid,revision bigint);
        PERFORM report_emit(item,u,'submit',trace);
        INSERT INTO cases(tenant_id,id,correlation_key,priority,status,version,sla_due_at,created_at,updated_at)
        VALUES(t,cid,'report/'||rid::text,2,'OPEN',1,stamp+interval '24 hours',stamp,stamp);
        INSERT INTO case_reports(tenant_id,id,case_id,report_id,source,revision,valid_from)
        VALUES(t,gen_random_uuid(),cid,rid,'CONSUMER_REPORT',1,stamp);
        INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,after_hash,trace_id,at,retention_class)
        VALUES(t,aid,u,'case.open',cid,contract_digest(jsonb_build_array(cid,rid,1,'OPEN')),trace,stamp,'OPERATIONAL');
        PERFORM review_event('case',cid,1,'cases.status.v1',
            jsonb_build_object('case_id',cid,'resource_ref',cid,'status','OPEN'),aid,rid,trace);
    END IF;
    representation:=jsonb_build_object('id',item.id,'status',item.status,'version',item.version);
    RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION wallet_report_submit FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_report_submit TO sentinel_wallet;

CREATE FUNCTION report_case_page(sid uuid,expiry timestamptz,cid uuid,after_id uuid,batch integer)
RETURNS TABLE(result text,representation jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
BEGIN
    result:=case_authorize(sid,expiry);
    IF result IS DISTINCT FROM 'OK' THEN RETURN NEXT; RETURN; END IF;
    IF batch IS NULL OR batch NOT BETWEEN 1 AND 101 THEN result:='MALFORMED_REQUEST'; RETURN NEXT; RETURN; END IF;
    PERFORM FROM cases WHERE tenant_id=t AND id=cid AND assignee=u FOR SHARE;
    IF NOT FOUND THEN result:='RESOURCE_NOT_FOUND'; RETURN NEXT; RETURN; END IF;
    RETURN QUERY SELECT 'OK'::text,jsonb_build_object('id',r.id,'status',r.status,'version',r.version)
        FROM case_reports l JOIN reports r ON (r.tenant_id,r.id)=(l.tenant_id,l.report_id)
        WHERE l.tenant_id=t AND l.case_id=cid AND l.valid_from<=clock_timestamp() AND l.valid_to IS NULL
          AND (after_id IS NULL OR r.id>after_id)
        ORDER BY r.id LIMIT batch FOR SHARE;
END $$;
REVOKE ALL ON FUNCTION report_case_page FROM PUBLIC;
GRANT EXECUTE ON FUNCTION report_case_page TO sentinel_wallet;
