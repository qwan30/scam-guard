ALTER TABLE reconciliation_exceptions
    ADD COLUMN assigned_analyst uuid,
    ADD COLUMN assigned_reviewer uuid,
    ADD COLUMN proposal jsonb,
    ADD COLUMN proposal_digest sha256_hex,
    ADD COLUMN approval jsonb,
    ADD FOREIGN KEY (tenant_id,assigned_analyst) REFERENCES users,
    ADD FOREIGN KEY (tenant_id,assigned_reviewer) REFERENCES users,
    ADD CHECK (assigned_analyst<>assigned_reviewer);

CREATE FUNCTION exception_event() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    stamp timestamptz:=clock_timestamp();
    aid uuid:=gen_random_uuid();
    actor uuid:=CASE NEW.state WHEN 'RESOLUTION_PROPOSED' THEN NEW.proposed_by
        WHEN 'APPROVED' THEN NEW.reviewer ELSE md5(session_user::text)::uuid END;
    trace text:=coalesce(nullif(current_setting('app.exception_trace',true),''),replace(aid::text,'-',''));
BEGIN
    INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,before_hash,after_hash,trace_id,at,retention_class)
    VALUES(NEW.tenant_id,aid,actor,'EXCEPTION_'||NEW.state,NEW.id,
        contract_digest(jsonb_build_array(OLD.state,OLD.version,OLD.proposal_digest)),
        contract_digest(jsonb_build_array(NEW.state,NEW.version,NEW.run_id,NEW.assigned_analyst,
            NEW.assigned_reviewer,NEW.proposal_digest,NEW.approval)),trace,stamp,'FINANCIAL');
    INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
        event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
    VALUES(NEW.tenant_id,'/sentinel/core','reconciliation',NEW.id,NEW.version,
        CASE WHEN TG_OP='INSERT' THEN 'reconciliation.exception.v1' ELSE 'reconciliation.status.v1' END,1,
        format('["%s","%s"]',NEW.tenant_id,NEW.id),aid,NEW.id,trace,
        jsonb_build_object('resource_ref',NEW.id,'status',NEW.state),stamp,stamp);
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION exception_event FROM PUBLIC;
CREATE TRIGGER exception_history AFTER INSERT OR UPDATE OF state ON reconciliation_exceptions
FOR EACH ROW EXECUTE FUNCTION exception_event();

CREATE FUNCTION exception_source(t uuid,r uuid) RETURNS text
LANGUAGE sql STABLE SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT encode(sha256(convert_to(totals::text,'UTF8')),'hex') FROM reconciliation_runs
    WHERE tenant_id=t AND id=r AND state='COMPLETED'
      AND scope IN ('ADMIN_INTEGRATED','INTEGRATED_OBSERVATION')
      AND coalesce(source_watermarks->>'source_digest',source_watermarks->>'digest')
          =encode(sha256(convert_to(totals::text,'UTF8')),'hex')
$$;
REVOKE ALL ON FUNCTION exception_source FROM PUBLIC;

CREATE TABLE investigation_receipts (
    tenant_id uuid NOT NULL,
    exception_id uuid NOT NULL,
    key_digest sha256_hex NOT NULL,
    fingerprint sha256_hex NOT NULL,
    result text NOT NULL,
    replay_until timestamptz NOT NULL,
    PRIMARY KEY(tenant_id,exception_id,key_digest),
    FOREIGN KEY(tenant_id,exception_id) REFERENCES reconciliation_exceptions
);
ALTER TABLE investigation_receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE investigation_receipts FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON investigation_receipts
USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE FUNCTION investigate_exception(t uuid,e uuid,expected bigint,analyst uuid,checker uuid,command_key text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE x reconciliation_exceptions%ROWTYPE; eligible integer;
    prior investigation_receipts%ROWTYPE;
    digest_key text:=contract_digest(jsonb_build_array(session_user,command_key));
    request_hash text:=contract_digest(jsonb_build_array(t,e,expected,analyst,checker));
    outcome text;
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_observer_'||t::text THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND OR analyst IS NOT DISTINCT FROM checker THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM FROM role_grants g JOIN users u ON (g.tenant_id,g.user_id)=(u.tenant_id,u.id)
        WHERE g.tenant_id=t AND u.status='ACTIVE' AND g.scope='RECONCILIATION'
          AND g.revoked_at IS NULL AND g.granted_at<=clock_timestamp()
          AND ((g.role='ANALYST' AND g.user_id=analyst) OR (g.role='REVIEWER' AND g.user_id=checker))
        ORDER BY g.user_id FOR SHARE;
    GET DIAGNOSTICS eligible = ROW_COUNT;
    IF eligible<>2 THEN RETURN 'FORBIDDEN'; END IF;
    SELECT * INTO x FROM reconciliation_exceptions WHERE tenant_id=t AND id=e FOR UPDATE;
    IF NOT FOUND THEN RETURN 'RESOURCE_NOT_FOUND'; END IF;
    IF command_key IS NULL OR command_key !~ '^[!-~]{16,128}$' THEN RETURN 'IDEMPOTENCY_KEY_REQUIRED'; END IF;
    SELECT * INTO prior FROM investigation_receipts
        WHERE tenant_id=t AND exception_id=e AND key_digest=digest_key;
    IF FOUND THEN
        IF prior.fingerprint<>request_hash THEN RETURN 'IDEMPOTENCY_CONFLICT'; END IF;
        IF prior.replay_until<=clock_timestamp() THEN RETURN 'IDEMPOTENCY_REPLAY_EXPIRED'; END IF;
        RETURN prior.result;
    END IF;
    IF x.version IS DISTINCT FROM expected THEN
        outcome:='VERSION_CONFLICT';
    ELSIF x.state NOT IN ('OPEN','UNRESOLVED') OR exception_source(t,x.run_id) IS NULL THEN
        outcome:='STATE_CONFLICT';
    ELSE
        UPDATE reconciliation_exceptions SET assigned_analyst=analyst,assigned_reviewer=checker,
            proposed_by=NULL,reviewer=NULL,proposal=NULL,proposal_digest=NULL,approval=NULL,resolution=NULL,
            state='INVESTIGATING',version=version+1,updated_at=clock_timestamp() WHERE tenant_id=t AND id=e;
        outcome:='OK';
    END IF;
    INSERT INTO investigation_receipts VALUES(t,e,digest_key,request_hash,outcome,clock_timestamp()+interval '168 hours');
    RETURN outcome;
END $$;
REVOKE ALL ON FUNCTION investigate_exception FROM PUBLIC;
GRANT EXECUTE ON FUNCTION investigate_exception TO sentinel_observer;
CREATE FUNCTION exception_access(sid uuid, jwt_expiry timestamptz,e uuid,approving boolean) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    u uuid := current_setting('app.user_id')::uuid;
    until_time timestamptz;
BEGIN
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    PERFORM FROM users WHERE tenant_id=t AND id=u AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    SELECT least(expires_at,jwt_expiry) INTO until_time FROM wallet_sessions
      WHERE tenant_id=t AND user_id=u AND id=sid AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND OR jwt_expiry IS NULL OR until_time<=clock_timestamp() THEN RETURN 'AUTHENTICATION_REQUIRED'; END IF;
    PERFORM FROM role_grants WHERE tenant_id=t AND user_id=u AND role=CASE WHEN approving THEN 'REVIEWER' ELSE 'ANALYST' END AND scope='RECONCILIATION'
        AND granted_at<=clock_timestamp() AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM FROM reconciliation_exceptions WHERE tenant_id=t AND id=e
        AND (CASE WHEN approving THEN assigned_reviewer ELSE assigned_analyst END)=u
        AND (NOT approving OR proposed_by IS DISTINCT FROM u);
    IF NOT FOUND OR approving IS NULL THEN RETURN 'FORBIDDEN'; END IF;
    PERFORM set_config('app.valid_until',until_time::text,true);
    RETURN 'OK';
END $$;
REVOKE ALL ON FUNCTION exception_access FROM PUBLIC;
GRANT EXECUTE ON FUNCTION exception_access TO sentinel_wallet;

CREATE FUNCTION decide_exception(sid uuid,expiry timestamptz,e uuid,approving boolean,
    expected bigint,body jsonb,trace text)
RETURNS TABLE(result text,new_state text,difference text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    x reconciliation_exceptions%ROWTYPE;
    pin text;
BEGIN
    result:=exception_access(sid,expiry,e,approving);
    IF result<>'OK' THEN RETURN NEXT; RETURN; END IF;
    SELECT * INTO x FROM reconciliation_exceptions WHERE tenant_id=t AND id=e FOR UPDATE;
    IF NOT FOUND OR (CASE WHEN approving THEN x.assigned_reviewer ELSE x.assigned_analyst END)
        IS DISTINCT FROM u THEN result:='FORBIDDEN'; RETURN NEXT; RETURN; END IF;
    IF x.version IS DISTINCT FROM expected THEN result:='VERSION_CONFLICT'; RETURN NEXT; RETURN; END IF;
    pin:=exception_source(t,x.run_id);
    result:='STATE_CONFLICT';
    IF pin IS NULL OR body IS NULL THEN RETURN NEXT; RETURN; END IF;
    PERFORM set_config('app.exception_trace',trace,true);
    IF approving THEN
        IF x.state<>'RESOLUTION_PROPOSED' OR x.proposed_by IS DISTINCT FROM x.assigned_analyst
           OR x.proposed_by=u OR x.proposal_digest IS NULL
           OR x.proposal_digest IS DISTINCT FROM contract_digest(jsonb_build_array(t,e,expected,x.run_id,pin,x.proposed_by,x.proposal))
           OR body->>'sha256' IS DISTINCT FROM x.proposal_digest::text
           OR coalesce(body->>'reason_code','') !~ '^[a-zA-Z0-9_-]{1,128}$' THEN RETURN NEXT; RETURN; END IF;
        new_state:='APPROVED';
        UPDATE reconciliation_exceptions SET state=new_state,version=version+1,reviewer=u,approval=body,
            updated_at=clock_timestamp() WHERE tenant_id=t AND id=e;
    ELSE
        IF x.state<>'INVESTIGATING' OR body->'evidence_refs' IS DISTINCT FROM jsonb_build_array(x.run_id)
           OR coalesce(body->>'resolution_code','') !~ '^[a-zA-Z0-9_-]{1,128}$' THEN RETURN NEXT; RETURN; END IF;
        new_state:='RESOLUTION_PROPOSED';
        UPDATE reconciliation_exceptions SET state=new_state,version=version+1,proposed_by=u,proposal=body,
            proposal_digest=contract_digest(jsonb_build_array(t,e,expected+1,x.run_id,pin,u,body)),
            resolution=body->>'resolution_code',updated_at=clock_timestamp() WHERE tenant_id=t AND id=e;
    END IF;
    difference:=x.difference_type;
    result:='OK';
    RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION decide_exception FROM PUBLIC;
GRANT EXECUTE ON FUNCTION decide_exception TO sentinel_wallet;

CREATE FUNCTION exception_packet(t uuid,e uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF t IS NULL OR session_user::text <> 'sg_observer_'||t::text THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    PERFORM set_config('app.tenant_id',t::text,true);
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    RETURN (SELECT jsonb_build_object('id',id,'version',version,'state',state,'run_id',run_id,
        'source_digest',exception_source(t,run_id),'difference_type',difference_type,
        'analyst',assigned_analyst,'reviewer',assigned_reviewer,'proposal',proposal,'sha256',proposal_digest)
        FROM reconciliation_exceptions WHERE tenant_id=t AND id=e AND exception_source(t,run_id) IS NOT NULL);
END $$;
REVOKE ALL ON FUNCTION exception_packet FROM PUBLIC;
GRANT EXECUTE ON FUNCTION exception_packet TO sentinel_observer;
