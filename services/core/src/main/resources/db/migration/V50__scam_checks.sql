DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_check') THEN
        CREATE ROLE sentinel_check NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSIF EXISTS (SELECT FROM pg_roles WHERE rolname='sentinel_check'
        AND (rolsuper OR rolbypassrls OR rolcanlogin OR rolcreaterole OR rolcreatedb OR rolreplication))
        OR EXISTS (SELECT FROM pg_auth_members WHERE member='sentinel_check'::regrole) THEN
        RAISE EXCEPTION 'unsafe check role';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO sentinel_check;

CREATE TABLE scam_checks (
    tenant_id uuid NOT NULL,
    id uuid NOT NULL,
    owner_id uuid NOT NULL,
    consent_id uuid NOT NULL,
    status text NOT NULL CHECK (status IN ('QUEUED','PROCESSING','READY','FAILED','CANCELLED','EXPIRED')),
    version revision_number NOT NULL DEFAULT 1,
    deadline timestamptz NOT NULL,
    source_refs jsonb NOT NULL CHECK (jsonb_typeof(source_refs)='array'),
    codes text[] NOT NULL,
    uncertain boolean NOT NULL,
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 3),
    worker_token uuid,
    lease_history uuid[] NOT NULL DEFAULT '{}' CHECK (cardinality(lease_history)<=3),
    lease_until timestamptz,
    label text CHECK (label IN ('SUSPICIOUS','UNCERTAIN','NO_OBVIOUS_SIGNALS')),
    advice_key text CHECK (advice_key IN ('VERIFY_OTP','VERIFY_PASSWORD','VERIFY_TRANSFER','VERIFY_URGENCY',
        'VERIFY_LINK','VERIFY_INDEPENDENTLY','INSUFFICIENT_CONTEXT')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(tenant_id,id),
    FOREIGN KEY(tenant_id,consent_id,owner_id) REFERENCES consents(tenant_id,id,principal_id),
    CHECK ((status='READY')=(label IS NOT NULL) AND (label IS NULL)=(advice_key IS NULL)),
    CHECK ((status='PROCESSING')=(lease_until IS NOT NULL)),
    CHECK (status<>'PROCESSING' OR worker_token IS NOT NULL)
);
ALTER TABLE scam_checks ENABLE ROW LEVEL SECURITY;
ALTER TABLE scam_checks FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON scam_checks USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
CREATE INDEX scam_queue ON scam_checks(tenant_id,created_at,id) WHERE status IN ('QUEUED','PROCESSING');
CREATE INDEX scam_due ON scam_checks(tenant_id,deadline,id) WHERE status IN ('QUEUED','PROCESSING','READY');
CREATE INDEX scam_consent ON scam_checks(tenant_id,consent_id,id) WHERE status IN ('QUEUED','PROCESSING','READY');
CREATE INDEX scam_sources ON scam_checks USING gin(source_refs jsonb_path_ops);
CREATE INDEX scam_lease_history ON scam_checks USING gin(lease_history);
CREATE UNIQUE INDEX scam_worker_token ON scam_checks(tenant_id,worker_token) WHERE worker_token IS NOT NULL;

CREATE FUNCTION scam_emit(j scam_checks,who uuid,verb text,trace text) RETURNS void
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    aid uuid:=gen_random_uuid();
    data jsonb:=jsonb_build_object('resource_ref',j.id,'status',j.status);
BEGIN
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,after_hash,trace_id,at,retention_class,purge_after)
    VALUES(j.tenant_id,aid,who,'scam_check.'||verb,j.id,contract_digest(jsonb_build_array(j.id,j.version,j.status)),
        trace,j.updated_at,'NONFINANCIAL',j.updated_at+interval '90 days');
    PERFORM review_event('scam_check',j.id,j.version,'scamchecks.status.v1',data,aid,j.id,trace);
END $$;

CREATE FUNCTION scam_view(j scam_checks) RETURNS jsonb LANGUAGE sql IMMUTABLE
SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT jsonb_strip_nulls(jsonb_build_object('id',j.id,'version',j.version,'status',j.status,
        'label',j.label,'advice_key',j.advice_key))
$$;

CREATE FUNCTION scam_proof(who uuid,cid uuid,ids uuid[],OUT result text,OUT refs jsonb,OUT valid_until timestamptz)
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
BEGIN
    IF current_setting('transaction_isolation')<>'read committed' THEN result:='STATE_CONFLICT'; RETURN; END IF;
    IF cid IS NULL OR coalesce(array_ndims(ids),1)>1 THEN result:='MALFORMED_REQUEST'; RETURN; END IF;
    IF coalesce(cardinality(ids),0)>0 THEN
        SELECT p.result,p.refs,p.valid_until INTO result,refs,valid_until FROM evidence_request_proof(who,
            jsonb_build_object('consent_id',cid,'evidence_ids',ids)) p;
        IF result<>'OK' THEN RETURN; END IF;
    ELSE
        PERFORM FROM consents WHERE tenant_id=t AND id=cid AND principal_id=who AND purpose='EVIDENCE_CHECK'
            AND version=1 AND policy_version='1' AND withdrawn_at IS NULL AND granted_at<=clock_timestamp() FOR SHARE;
        IF NOT FOUND THEN result:='FORBIDDEN'; RETURN; END IF;
        refs:='[]';
    END IF;
    valid_until:=least(valid_until,clock_timestamp()+interval '24 hours');
    result:=CASE WHEN valid_until<=clock_timestamp() THEN 'RESOURCE_EXPIRED'
        WHEN coalesce(nullif(current_setting('app.valid_until',true),'')::timestamptz<=clock_timestamp(),true)
        THEN 'AUTHENTICATION_REQUIRED' ELSE 'OK' END;
END $$;

CREATE FUNCTION wallet_check_access(cid uuid,ids uuid[]) RETURNS text
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT p.result FROM scam_proof(current_setting('app.user_id')::uuid,cid,ids) p
$$;

CREATE FUNCTION wallet_check_submit(jid uuid,cid uuid,ids uuid[],codes text[],trace text)
RETURNS TABLE(result text,representation jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    j scam_checks%ROWTYPE;
    proof record;
    r evidence_results%ROWTYPE;
    links jsonb;
    signals text[]:=coalesce(codes,'{}');
    ambiguous boolean:='UNCERTAIN'=ANY(signals);
BEGIN
    IF jid IS NULL OR coalesce(trace,'') !~ '^[a-f0-9]{32}$' OR (codes IS NULL AND coalesce(cardinality(ids),0)=0)
        OR coalesce(array_ndims(codes),1)>1 OR cardinality(codes)>64
        OR NOT signals <@ ARRAY['OTP','TRANSFER','PASSWORD','URGENCY','LINK','UNCERTAIN'] THEN
        result:='MALFORMED_REQUEST'; RETURN NEXT; RETURN;
    END IF;
    SELECT * INTO proof FROM scam_proof(u,cid,ids);
    result:=proof.result;
    IF result IS DISTINCT FROM 'OK' THEN RETURN NEXT; RETURN; END IF;
    FOR r IN SELECT x.* FROM jsonb_to_recordset(proof.refs) ref(evidence_id uuid,revision bigint)
        JOIN evidence_results x ON x.tenant_id=t AND (x.evidence_id,x.revision)=(ref.evidence_id,ref.revision)
    LOOP
        IF r.classifier_version<>'ocr-rules-v1' OR r.spans IS NULL OR r.extracted_entities IS NULL THEN
            result:='STATE_CONFLICT'; RETURN NEXT; RETURN;
        END IF;
        links:=convert_from(r.extracted_entities,'UTF8')::jsonb;
        IF NOT valid_evidence_result(jsonb_build_object('classifier_version',r.classifier_version,
            'confidence',r.confidence,'uncertain',r.uncertain,'spans',r.spans,'entities',links)) THEN
            result:='STATE_CONFLICT'; RETURN NEXT; RETURN;
        END IF;
        signals:=signals||ARRAY(SELECT DISTINCT x->>'code' FROM jsonb_array_elements(r.spans) x);
        IF jsonb_array_length(links)>0 THEN signals:=array_append(signals,'LINK'); END IF;
        IF links @> '[{"reputation":"FLAGGED"}]' THEN signals:=array_append(signals,'FLAGGED'); END IF;
        ambiguous:=ambiguous OR r.uncertain OR links @> '[{"reputation":"UNKNOWN"}]';
    END LOOP;
    IF proof.valid_until<=clock_timestamp() THEN result:='RESOURCE_EXPIRED'; RETURN NEXT; RETURN; END IF;
    INSERT INTO scam_checks(tenant_id,id,owner_id,consent_id,status,deadline,source_refs,codes,uncertain)
        VALUES(t,jid,u,cid,'QUEUED',proof.valid_until,proof.refs,
            ARRAY(SELECT DISTINCT c FROM unnest(signals) c WHERE c<>'UNCERTAIN' ORDER BY c),ambiguous)
        RETURNING * INTO STRICT j;
    PERFORM scam_emit(j,u,'submit',trace);
    representation:=scam_view(j);
    RETURN NEXT;
END $$;

CREATE FUNCTION scam_end(j scam_checks,target text,who uuid,trace text,verdict text DEFAULT NULL,advice text DEFAULT NULL)
RETURNS scam_checks LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    UPDATE scam_checks SET status=target,version=version+1,updated_at=clock_timestamp(),
        worker_token=CASE WHEN target IN ('READY','FAILED') THEN worker_token END,lease_until=NULL,
        label=verdict,advice_key=advice,codes='{}',uncertain=false,
        source_refs=CASE WHEN target='READY' THEN source_refs ELSE '[]' END,
        deadline=CASE WHEN target='EXPIRED' THEN least(deadline,clock_timestamp()) ELSE deadline END
        WHERE tenant_id=j.tenant_id AND id=j.id AND version=j.version RETURNING * INTO STRICT j;
    PERFORM scam_emit(j,who,CASE target WHEN 'EXPIRED' THEN 'expire' WHEN 'CANCELLED' THEN 'cancel'
        WHEN 'FAILED' THEN 'fail' WHEN 'READY' THEN 'ready' END,trace);
    RETURN j;
END $$;

CREATE FUNCTION scam_invalidate() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid;
    consent uuid;
    eid uuid;
    j scam_checks%ROWTYPE;
BEGIN
    IF TG_TABLE_NAME='consents' THEN
        t:=NEW.tenant_id;
        consent:=NEW.id;
    ELSIF TG_TABLE_NAME='evidence_items' THEN
        t:=NEW.tenant_id;
        eid:=NEW.id;
    ELSIF TG_OP='DELETE' THEN
        t:=OLD.tenant_id;
        eid:=OLD.evidence_id;
    ELSE
        t:=NEW.tenant_id;
        eid:=NEW.evidence_id;
    END IF;
    FOR j IN SELECT * FROM scam_checks WHERE tenant_id=t AND status IN ('QUEUED','PROCESSING','READY')
        AND (consent_id=consent OR source_refs @> jsonb_build_array(jsonb_build_object('evidence_id',eid)))
        ORDER BY id FOR UPDATE LOOP
        IF t IS DISTINCT FROM current_setting('app.tenant_id')::uuid THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
        PERFORM scam_end(j,'EXPIRED',md5('sg_check_'||t::text)::uuid,replace(gen_random_uuid()::text,'-',''));
    END LOOP;
    RETURN NULL;
END $$;

CREATE TRIGGER scam_withdraw AFTER UPDATE OF withdrawn_at,version,policy_version,purpose ON consents
    FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*) EXECUTE FUNCTION scam_invalidate();
CREATE TRIGGER scam_delete AFTER UPDATE OF state,scan_state,object_key,retention_until,consent_id ON evidence_items
    FOR EACH ROW WHEN (OLD.state='READY' AND OLD.* IS DISTINCT FROM NEW.*) EXECUTE FUNCTION scam_invalidate();
CREATE TRIGGER scam_revision AFTER INSERT OR UPDATE OR DELETE ON evidence_results
    FOR EACH ROW EXECUTE FUNCTION scam_invalidate();

CREATE FUNCTION wallet_check_read(jid uuid) RETURNS TABLE(result text,representation jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    j scam_checks%ROWTYPE;
BEGIN
    SELECT * INTO j FROM scam_checks WHERE tenant_id=t AND owner_id=u AND id=jid FOR SHARE;
    IF NOT FOUND THEN result:='RESOURCE_NOT_FOUND';
    ELSIF coalesce(nullif(current_setting('app.valid_until',true),'')::timestamptz<=clock_timestamp(),true)
        THEN result:='AUTHENTICATION_REQUIRED';
    ELSIF j.status IN ('QUEUED','PROCESSING','READY') AND j.deadline<=clock_timestamp()
        THEN result:='RESOURCE_EXPIRED';
    ELSE result:='OK'; representation:=scam_view(j);
    END IF;
    RETURN NEXT;
END $$;

CREATE FUNCTION wallet_check_cancel(jid uuid,expected bigint,trace text) RETURNS TABLE(result text,representation jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    j scam_checks%ROWTYPE;
BEGIN
    SELECT * INTO j FROM scam_checks WHERE tenant_id=t AND owner_id=u AND id=jid FOR UPDATE;
    IF NOT FOUND THEN result:='RESOURCE_NOT_FOUND';
    ELSIF coalesce(nullif(current_setting('app.valid_until',true),'')::timestamptz<=clock_timestamp(),true)
        THEN result:='AUTHENTICATION_REQUIRED';
    ELSIF expected IS NULL THEN result:='PRECONDITION_REQUIRED';
    ELSIF coalesce(trace,'') !~ '^[a-f0-9]{32}$' THEN result:='MALFORMED_REQUEST';
    ELSIF j.status='CANCELLED' AND expected=j.version-1 THEN result:='OK'; representation:=scam_view(j);
    ELSIF expected<>j.version THEN result:='VERSION_CONFLICT';
    ELSIF j.status NOT IN ('QUEUED','PROCESSING') THEN result:='STATE_CONFLICT';
    ELSIF j.deadline<=clock_timestamp() THEN result:='RESOURCE_EXPIRED';
    ELSE
        result:='OK';
        representation:=scam_view(scam_end(j,'CANCELLED',u,trace));
    END IF;
    RETURN NEXT;
END $$;

CREATE FUNCTION scam_service() RETURNS uuid LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=nullif(current_setting('app.tenant_id',true),'')::uuid;
BEGIN
    IF t IS NULL OR session_user::text<>'sg_check_'||t::text THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    IF current_setting('transaction_isolation')<>'read committed' THEN RAISE EXCEPTION 'STATE_CONFLICT'; END IF;
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    RETURN t;
END $$;

CREATE FUNCTION scam_claim(lease uuid) RETURNS TABLE(job_id uuid,version bigint,codes text[],uncertain boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=scam_service();
    j scam_checks%ROWTYPE;
    actor uuid:=md5(session_user::text)::uuid;
    trace text:=replace(gen_random_uuid()::text,'-','');
    stamp timestamptz;
BEGIN
    IF lease IS NULL THEN RAISE EXCEPTION 'MALFORMED_REQUEST'; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended(t::text||'/scam/'||lease::text,0));
    SELECT * INTO j FROM scam_checks WHERE tenant_id=t AND lease_history @> ARRAY[lease] FOR SHARE;
    IF FOUND THEN
        IF j.worker_token=lease AND j.status='PROCESSING' AND j.lease_until>clock_timestamp() AND j.deadline>clock_timestamp() THEN
            RETURN QUERY SELECT j.id,j.version::bigint,j.codes,j.uncertain;
        END IF;
        RETURN;
    END IF;
    FOR j IN SELECT s.* FROM scam_checks s WHERE s.tenant_id=t AND s.status IN ('QUEUED','PROCESSING')
        AND (s.status='QUEUED' OR s.lease_until<=statement_timestamp()) AND s.deadline>statement_timestamp()
        ORDER BY s.created_at,s.id LIMIT 32 FOR UPDATE SKIP LOCKED LOOP
        stamp:=clock_timestamp();
        IF j.deadline<=stamp THEN CONTINUE; END IF;
        IF j.attempts>=3 THEN
            PERFORM scam_end(j,'FAILED',actor,trace);
            CONTINUE;
        END IF;
        UPDATE scam_checks s SET status='PROCESSING',version=CASE WHEN s.status='QUEUED' THEN s.version+1 ELSE s.version END,
            attempts=s.attempts+1,worker_token=lease,lease_history=array_append(s.lease_history,lease),
            lease_until=least(s.deadline,stamp+interval '30 seconds'),updated_at=stamp
            WHERE s.tenant_id=t AND s.id=j.id RETURNING s.* INTO STRICT j;
        IF j.attempts=1 THEN PERFORM scam_emit(j,actor,'start',trace); END IF;
        RETURN QUERY SELECT j.id,j.version::bigint,j.codes,j.uncertain;
        RETURN;
    END LOOP;
END $$;

CREATE FUNCTION scam_finish(jid uuid,lease uuid,expected bigint,label text,advice text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=scam_service();
    j scam_checks%ROWTYPE;
    target text:=CASE WHEN label IS NULL THEN 'FAILED' ELSE 'READY' END;
BEGIN
    IF lease IS NULL OR expected IS NULL OR (label IS NULL)<>(advice IS NULL)
        OR label NOT IN ('SUSPICIOUS','UNCERTAIN','NO_OBVIOUS_SIGNALS')
        OR advice NOT IN ('VERIFY_OTP','VERIFY_PASSWORD','VERIFY_TRANSFER','VERIFY_URGENCY',
            'VERIFY_LINK','VERIFY_INDEPENDENTLY','INSUFFICIENT_CONTEXT') THEN RETURN 'MALFORMED_REQUEST'; END IF;
    SELECT * INTO j FROM scam_checks WHERE tenant_id=t AND id=jid FOR UPDATE;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    IF j.worker_token IS DISTINCT FROM lease THEN RETURN 'STATE_CONFLICT'; END IF;
    IF j.deadline<=clock_timestamp() THEN RETURN 'RESOURCE_EXPIRED'; END IF;
    IF j.version-1=expected AND j.status=target AND j.label IS NOT DISTINCT FROM label
        AND j.advice_key IS NOT DISTINCT FROM advice THEN RETURN 'OK'; END IF;
    IF expected<>j.version THEN RETURN 'VERSION_CONFLICT'; END IF;
    IF j.status<>'PROCESSING' OR j.lease_until<=clock_timestamp() THEN RETURN 'STATE_CONFLICT'; END IF;
    PERFORM scam_end(j,target,md5(session_user::text)::uuid,replace(gen_random_uuid()::text,'-',''),label,advice);
    RETURN 'OK';
END $$;

CREATE FUNCTION scam_expire(batch integer) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=scam_service();
    j scam_checks%ROWTYPE;
    n integer:=0;
BEGIN
    IF batch IS NULL OR batch NOT BETWEEN 1 AND 100 THEN RAISE EXCEPTION 'MALFORMED_REQUEST'; END IF;
    FOR j IN SELECT * FROM scam_checks WHERE tenant_id=t AND status IN ('QUEUED','PROCESSING','READY')
        AND deadline<=statement_timestamp() ORDER BY deadline,id LIMIT batch FOR UPDATE SKIP LOCKED LOOP
        PERFORM scam_end(j,'EXPIRED',md5(session_user::text)::uuid,replace(gen_random_uuid()::text,'-',''));
        n:=n+1;
    END LOOP;
    RETURN n;
END $$;

REVOKE ALL ON FUNCTION scam_emit,scam_view,scam_proof,scam_end,scam_invalidate,scam_service,
    wallet_check_access,wallet_check_submit,wallet_check_read,wallet_check_cancel,scam_claim,scam_finish,scam_expire FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_check_access,wallet_check_submit,wallet_check_read,wallet_check_cancel TO sentinel_wallet;
GRANT EXECUTE ON FUNCTION scam_claim,scam_finish,scam_expire TO sentinel_check;
