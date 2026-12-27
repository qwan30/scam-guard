DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_tag') THEN
        CREATE ROLE sentinel_tag NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_tag'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_tag'::regrole) THEN
        RAISE EXCEPTION 'unsafe tag role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sentinel_tag;
ALTER TABLE risk_tags ADD COLUMN source_version revision_number,
    ADD COLUMN owner_epoch revision_number, ADD COLUMN correction_reason text;
CREATE UNIQUE INDEX tag_report_revision ON risk_tags(tenant_id,source_ref,source_version)
    WHERE source_type='REPORT' AND source_version IS NOT NULL;
CREATE INDEX tag_due ON risk_tags(tenant_id,expires_at,id) WHERE status IN ('CANDIDATE','VERIFIED');

-- Unmapped or historical subjects stay ineligible. Never reconstruct their owner from today's directory.
CREATE TABLE tag_subjects (
    tenant_id uuid NOT NULL, kind text NOT NULL, subject_id uuid NOT NULL,
    recipient_id uuid NOT NULL, entity_ref uuid NOT NULL, owner_epoch revision_number NOT NULL,
    PRIMARY KEY(tenant_id,kind,subject_id),
    FOREIGN KEY(tenant_id,entity_ref) REFERENCES canonical_entities,
    FOREIGN KEY(tenant_id,recipient_id) REFERENCES recipients
);
ALTER TABLE tag_subjects ENABLE ROW LEVEL SECURITY;
ALTER TABLE tag_subjects FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON tag_subjects USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE FUNCTION tag_capture_subject() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    transfer uuid;
BEGIN
    IF TG_TABLE_NAME='reports' THEN transfer:=NEW.transaction_id; END IF;
    IF transfer IS NOT NULL THEN
        INSERT INTO tag_subjects
        SELECT tenant_id,'reports',NEW.id,recipient_id,entity_ref,owner_epoch FROM tag_subjects
        WHERE tenant_id=NEW.tenant_id AND kind='transfer_intents' AND subject_id=transfer;
    ELSE
        INSERT INTO tag_subjects
        SELECT p.tenant_id,TG_TABLE_NAME,NEW.id,p.id,a.id,a.owner_epoch
        FROM recipients p JOIN payee_directory d
          ON (d.tenant_id,d.recipient_id,d.destination_ref)=(p.tenant_id,p.id,p.destination_ref)
        JOIN canonical_entities a ON (a.tenant_id,a.id,a.owner_epoch)=(d.tenant_id,d.canonical_id,d.owner_epoch)
        WHERE p.tenant_id=NEW.tenant_id AND p.id=NEW.recipient_ref
          AND NOT d.unavailable AND a.status='ACTIVE' AND a.source_authority='MOCK_DIRECTORY'
          AND a.valid_from<=NEW.created_at AND least(d.valid_until,a.valid_to)>NEW.created_at;
    END IF;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION tag_capture_subject FROM PUBLIC;
CREATE TRIGGER tag_transfer_subject AFTER INSERT ON transfer_intents FOR EACH ROW EXECUTE FUNCTION tag_capture_subject();
CREATE TRIGGER tag_report_subject AFTER INSERT ON reports FOR EACH ROW EXECUTE FUNCTION tag_capture_subject();

CREATE VIEW tag_source AS
SELECT r.tenant_id,r.id AS report_id,r.version AS source_version,r.reporter_id,
    p.id AS recipient_id,d.canonical_id AS entity_ref,d.owner_epoch,c.id AS consent_id,
    e.id AS evidence_id,h.source_revision,least(d.valid_until,a.valid_to,e.retention_until) AS live_until
FROM reports r
JOIN tag_subjects captured ON (captured.tenant_id,captured.kind,captured.subject_id)=(r.tenant_id,'reports',r.id)
JOIN report_history h ON (h.tenant_id,h.report_id,h.version)=(r.tenant_id,r.id,r.version)
JOIN report_evidence_items l ON (l.tenant_id,l.report_id,l.evidence_id,l.revision)=
    (h.tenant_id,h.report_id,h.source_id,h.source_revision)
JOIN evidence_items e ON (e.tenant_id,e.id,e.owner_id)=(l.tenant_id,l.evidence_id,r.reporter_id)
JOIN evidence_results x ON (x.tenant_id,x.evidence_id,x.revision)=(l.tenant_id,l.evidence_id,l.revision)
JOIN consents c ON (c.tenant_id,c.id,c.principal_id)=(e.tenant_id,e.consent_id,e.owner_id)
JOIN recipients p ON p.tenant_id=r.tenant_id AND p.owner_id=r.reporter_id
    AND p.id=coalesce(r.recipient_ref,(SELECT i.recipient_ref FROM transfer_intents i
        WHERE (i.tenant_id,i.id,i.principal_id)=(r.tenant_id,r.transaction_id,r.reporter_id)))
JOIN payee_directory d ON (d.tenant_id,d.recipient_id,d.destination_ref)=(p.tenant_id,p.id,p.destination_ref)
JOIN canonical_entities a ON (a.tenant_id,a.id,a.owner_epoch)=(d.tenant_id,d.canonical_id,d.owner_epoch)
WHERE r.tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid
  AND (p.id,a.id,a.owner_epoch)=(captured.recipient_id,captured.entity_ref,captured.owner_epoch)
  AND r.status='VERIFIED' AND h.action='verify' AND h.reason_code='CORROBORATED'
  AND c.purpose='EVIDENCE_CHECK' AND c.policy_version='1' AND c.version=1
  AND c.withdrawn_at IS NULL AND c.granted_at<=clock_timestamp()
  AND e.state='READY' AND e.scan_state='CLEAN' AND e.object_key IS NOT NULL
  AND x.availability_at<=clock_timestamp() AND NOT EXISTS(SELECT FROM evidence_results y
      WHERE (y.tenant_id,y.evidence_id)=(e.tenant_id,e.id) AND y.revision>x.revision)
  AND NOT d.unavailable AND a.status='ACTIVE' AND a.source_authority='MOCK_DIRECTORY'
  AND a.valid_from<=clock_timestamp() AND least(d.valid_until,a.valid_to,e.retention_until)>clock_timestamp()
  AND NOT EXISTS(SELECT FROM canonical_entities newer WHERE newer.tenant_id=a.tenant_id
      AND newer.institution=a.institution AND newer.account_key=a.account_key
      AND newer.owner_epoch>a.owner_epoch AND newer.valid_from<=clock_timestamp());

CREATE FUNCTION tag_live(tid uuid) RETURNS boolean LANGUAGE sql
SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT EXISTS(SELECT FROM risk_tags g JOIN tag_source s
        ON (s.tenant_id,s.report_id,s.source_version,s.entity_ref,s.owner_epoch)=
           (g.tenant_id,g.source_ref,g.source_version,g.entity_ref,g.owner_epoch)
        WHERE g.id=tid AND g.status='VERIFIED' AND g.scope='PAYMENT' AND g.source_type='REPORT'
          AND g.reviewer_id IS NOT NULL AND g.revoked_at IS NULL AND g.issued_at<=clock_timestamp()
          AND least(g.expires_at,s.live_until)>clock_timestamp())
$$;
REVOKE ALL ON FUNCTION tag_live FROM PUBLIC;

CREATE FUNCTION tag_service(t uuid) RETURNS boolean LANGUAGE plpgsql
SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF t IS NULL OR session_user::text<>'sg_tag_'||t::text THEN RETURN false; END IF;
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    RETURN FOUND;
END $$;
REVOKE ALL ON FUNCTION tag_service FROM PUBLIC;

CREATE FUNCTION tag_fence(t uuid,kind text,ref uuid) RETURNS void LANGUAGE plpgsql
SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended(t::text||'/'||kind||'/'||ref::text,0));
    PERFORM FROM authority_epochs WHERE tenant_id=t AND resource_type=kind AND resource_id=ref::text FOR UPDATE;
END $$;
REVOKE ALL ON FUNCTION tag_fence FROM PUBLIC;

CREATE FUNCTION tag_emit(g risk_tags,who uuid,verb text,trace text,prior text) RETURNS void
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    aid uuid:=gen_random_uuid();
BEGIN
    INSERT INTO authority_epochs(tenant_id,id,resource_type,resource_id,resource_version,epoch,scope)
        VALUES(g.tenant_id,gen_random_uuid(),'TAG_SET',g.entity_ref::text,1,1,'PAYMENT')
        ON CONFLICT(tenant_id,resource_type,resource_id) DO UPDATE SET
            epoch=authority_epochs.epoch+1,resource_version=authority_epochs.resource_version+1,updated_at=g.updated_at;
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
        VALUES(g.tenant_id,aid,who,'risk_tag.'||verb,g.id,
            CASE WHEN prior IS NOT NULL THEN contract_digest(jsonb_build_array(g.id,prior,g.version-1)) END,
            contract_digest(jsonb_build_array(g.id,g.status,g.version,g.source_ref,g.source_version,
                g.entity_ref,g.owner_epoch,g.confidence,g.expires_at,g.correction_reason,who)),trace,g.updated_at,'OPERATIONAL');
    INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,event_type,
            schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
        VALUES(g.tenant_id,'/sentinel/core','risk_tag',g.id,g.version,'risk.tag.changed.v1',1,
            format('["%s","%s"]',g.tenant_id,g.entity_ref),aid,g.source_ref,trace,
            jsonb_build_object('entity_ref',g.entity_ref,'resource_ref',g.id,'status',g.status),g.updated_at,g.updated_at);
END $$;
REVOKE ALL ON FUNCTION tag_emit FROM PUBLIC;

CREATE FUNCTION tag_propose(tid uuid,rid uuid,expected bigint,confidence numeric,deadline timestamptz,trace text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=nullif(current_setting('app.tenant_id',true),'')::uuid;
    src tag_source%ROWTYPE;
    entity uuid;
    g risk_tags%ROWTYPE;
    stamp timestamptz;
BEGIN
    IF NOT tag_service(t) THEN RETURN 'FORBIDDEN'; END IF;
    IF expected IS NULL THEN RETURN 'PRECONDITION_REQUIRED'; END IF;
    IF tid IS NULL OR rid IS NULL OR confidence IS NULL OR confidence NOT BETWEEN 0 AND 1
        OR deadline IS NULL OR NOT isfinite(deadline) OR coalesce(trace,'') !~ '^[a-f0-9]{32}$'
        THEN RETURN 'MALFORMED_REQUEST'; END IF;
    IF current_setting('transaction_isolation')<>'read committed' THEN RETURN 'STATE_CONFLICT'; END IF;
    PERFORM tag_fence(t,'REPORT',rid);
    IF EXISTS(SELECT FROM reports WHERE tenant_id=t AND id=rid AND version<>expected) THEN RETURN 'VERSION_CONFLICT'; END IF;
    SELECT entity_ref INTO entity FROM tag_source WHERE tenant_id=t AND report_id=rid AND source_version=expected;
    IF NOT FOUND THEN RETURN 'STATE_CONFLICT'; END IF;
    PERFORM tag_fence(t,'TAG_SET',entity);
    SELECT * INTO src FROM tag_source WHERE tenant_id=t AND report_id=rid AND source_version=expected
        AND entity_ref=entity FOR SHARE;
    IF NOT FOUND THEN RETURN 'STATE_CONFLICT'; END IF;
    SELECT * INTO g FROM risk_tags WHERE tenant_id=t AND id=tid FOR UPDATE;
    IF FOUND THEN
        RETURN CASE WHEN g.source_type='REPORT' AND g.source_ref=rid AND g.source_version=expected
            AND g.entity_ref=entity AND g.owner_epoch=src.owner_epoch AND g.confidence=confidence AND g.expires_at=deadline
            THEN 'OK' ELSE 'STATE_CONFLICT' END;
    END IF;
    stamp:=clock_timestamp();
    IF least(deadline,src.live_until)<=stamp THEN RETURN 'RESOURCE_EXPIRED'; END IF;
    IF deadline>stamp+interval '30 days' THEN RETURN 'MALFORMED_REQUEST'; END IF;
    INSERT INTO risk_tags(tenant_id,id,entity_ref,source_type,source_ref,status,confidence,scope,issued_at,
            expires_at,version,source_version,owner_epoch,created_at,updated_at)
        VALUES(t,tid,entity,'REPORT',rid,'CANDIDATE',confidence,'PAYMENT',stamp,
            deadline,1,expected,src.owner_epoch,stamp,stamp)
        ON CONFLICT DO NOTHING RETURNING * INTO g;
    IF NOT FOUND THEN RETURN 'STATE_CONFLICT'; END IF;
    PERFORM tag_emit(g,md5(session_user::text)::uuid,'propose',trace,NULL);
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION tag_propose FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tag_propose TO sentinel_tag;

CREATE FUNCTION tag_verify(sid uuid,expiry timestamptz,tid uuid,expected bigint,trace text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    auth text:=review_authorize(sid,expiry,true);
    g risk_tags%ROWTYPE;
    src tag_source%ROWTYPE;
    stamp timestamptz;
BEGIN
    IF auth IS DISTINCT FROM 'OK' THEN RETURN auth; END IF;
    IF expected IS NULL THEN RETURN 'PRECONDITION_REQUIRED'; END IF;
    IF coalesce(trace,'') !~ '^[a-f0-9]{32}$' THEN RETURN 'MALFORMED_REQUEST'; END IF;
    IF current_setting('transaction_isolation')<>'read committed' THEN RETURN 'STATE_CONFLICT'; END IF;
    SELECT * INTO g FROM risk_tags WHERE tenant_id=t AND id=tid AND source_type='REPORT';
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    PERFORM tag_fence(t,'REPORT',g.source_ref);
    PERFORM tag_fence(t,'TAG_SET',g.entity_ref);
    SELECT * INTO src FROM tag_source WHERE tenant_id=t AND report_id=g.source_ref AND source_version=g.source_version
        AND entity_ref=g.entity_ref AND owner_epoch=g.owner_epoch FOR SHARE;
    IF NOT FOUND THEN RETURN 'STATE_CONFLICT'; END IF;
    IF src.reporter_id=u OR EXISTS(SELECT FROM report_history WHERE tenant_id=t AND report_id=g.source_ref AND actor=u)
        THEN RETURN 'FORBIDDEN'; END IF;
    SELECT * INTO STRICT g FROM risk_tags WHERE tenant_id=t AND id=tid FOR UPDATE;
    stamp:=clock_timestamp();
    IF current_setting('app.valid_until')::timestamptz<=stamp THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    IF expected=1 AND g.reviewer_id=u THEN RETURN 'OK'; END IF;
    IF expected<>g.version THEN RETURN 'VERSION_CONFLICT'; END IF;
    IF g.status<>'CANDIDATE' THEN RETURN 'STATE_CONFLICT'; END IF;
    IF least(g.expires_at,src.live_until)<=stamp THEN RETURN 'RESOURCE_EXPIRED'; END IF;
    UPDATE risk_tags SET status='VERIFIED',reviewer_id=u,version=version+1,updated_at=stamp
        WHERE tenant_id=t AND id=tid RETURNING * INTO STRICT g;
    PERFORM tag_emit(g,u,'verify',trace,'CANDIDATE');
    IF current_setting('app.valid_until')::timestamptz<=clock_timestamp() THEN RAISE EXCEPTION 'AUTHENTICATION_REQUIRED'; END IF;
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION tag_verify FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tag_verify TO sentinel_wallet;

CREATE FUNCTION tag_revoke(tid uuid,expected bigint,source_version bigint,reason text,trace text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=nullif(current_setting('app.tenant_id',true),'')::uuid;
    g risk_tags%ROWTYPE;
    prior text;
BEGIN
    IF NOT tag_service(t) THEN RETURN 'FORBIDDEN'; END IF;
    IF expected IS NULL OR source_version IS NULL THEN RETURN 'PRECONDITION_REQUIRED'; END IF;
    IF coalesce(reason,'') NOT IN ('SOURCE_REVOKED','SOURCE_CORRECTED') OR coalesce(trace,'') !~ '^[a-f0-9]{32}$'
        THEN RETURN 'MALFORMED_REQUEST'; END IF;
    IF current_setting('transaction_isolation')<>'read committed' THEN RETURN 'STATE_CONFLICT'; END IF;
    SELECT * INTO g FROM risk_tags WHERE tenant_id=t AND id=tid AND source_type='REPORT';
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    PERFORM tag_fence(t,'REPORT',g.source_ref);
    PERFORM tag_fence(t,'TAG_SET',g.entity_ref);
    SELECT * INTO STRICT g FROM risk_tags WHERE tenant_id=t AND id=tid FOR UPDATE;
    IF g.source_version IS DISTINCT FROM source_version THEN RETURN 'VERSION_CONFLICT'; END IF;
    IF g.status='REVOKED' AND expected=g.version-1 AND g.correction_reason=reason THEN RETURN 'OK'; END IF;
    IF g.version<>expected THEN RETURN 'VERSION_CONFLICT'; END IF;
    IF g.status NOT IN ('CANDIDATE','VERIFIED') THEN RETURN 'STATE_CONFLICT'; END IF;
    prior:=g.status;
    UPDATE risk_tags SET status='REVOKED',version=version+1,updated_at=clock_timestamp(),
        revoked_at=clock_timestamp(),correction_reason=reason WHERE tenant_id=t AND id=tid RETURNING * INTO STRICT g;
    PERFORM tag_emit(g,md5(session_user::text)::uuid,'revoke',trace,prior);
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION tag_revoke FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tag_revoke TO sentinel_tag;

CREATE FUNCTION tag_expire(batch integer) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=nullif(current_setting('app.tenant_id',true),'')::uuid;
    due uuid[];
    entity uuid;
    g risk_tags%ROWTYPE;
    prior text;
    n integer:=0;
BEGIN
    IF NOT tag_service(t) OR batch IS NULL OR batch NOT BETWEEN 1 AND 100 THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    IF current_setting('transaction_isolation')<>'read committed' THEN RAISE EXCEPTION 'STATE_CONFLICT'; END IF;
    due:=ARRAY(SELECT id FROM risk_tags WHERE tenant_id=t AND status IN ('CANDIDATE','VERIFIED')
        AND expires_at<=statement_timestamp() ORDER BY expires_at,id LIMIT batch);
    FOR entity IN SELECT DISTINCT entity_ref FROM risk_tags WHERE tenant_id=t AND id=ANY(due) ORDER BY entity_ref LOOP
        PERFORM tag_fence(t,'TAG_SET',entity);
    END LOOP;
    FOR g IN SELECT * FROM risk_tags WHERE tenant_id=t AND id=ANY(due) AND status IN ('CANDIDATE','VERIFIED')
        AND expires_at<=clock_timestamp() ORDER BY entity_ref,id FOR UPDATE SKIP LOCKED
    LOOP
        prior:=g.status;
        UPDATE risk_tags SET status='EXPIRED',version=version+1,updated_at=clock_timestamp()
            WHERE tenant_id=t AND id=g.id RETURNING * INTO STRICT g;
        PERFORM tag_emit(g,md5(session_user::text)::uuid,'expire',replace(gen_random_uuid()::text,'-',''),prior);
        n:=n+1;
    END LOOP;
    RETURN n;
END $$;
REVOKE ALL ON FUNCTION tag_expire FROM PUBLIC;
GRANT EXECUTE ON FUNCTION tag_expire TO sentinel_tag;
