CREATE FUNCTION wallet_consent(cid uuid, op text, purpose_code text, policy text, expected bigint, trace text)
RETURNS TABLE(result text,representation jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    u uuid := current_setting('app.user_id')::uuid;
    c consents%ROWTYPE;
    stamp timestamptz;
    state text;
BEGIN
    result:='OK';
    IF op='consent' THEN
        IF purpose_code IS NULL OR purpose_code NOT IN ('PAYEE_CHECK','EVIDENCE_CHECK')
            OR policy IS DISTINCT FROM '1' THEN result:='STATE_CONFLICT'; RETURN NEXT; RETURN; END IF;
        PERFORM pg_advisory_xact_lock(hashtextextended(t::text||'/consent/'||u::text||'/'||purpose_code,0));
        IF EXISTS (SELECT FROM consents WHERE tenant_id=t AND principal_id=u
                   AND purpose=purpose_code AND withdrawn_at IS NULL) THEN
            result:='STATE_CONFLICT'; RETURN NEXT; RETURN;
        END IF;
        INSERT INTO authority_epochs(tenant_id,id,resource_type,resource_id,resource_version,epoch,scope)
            VALUES(t,gen_random_uuid(),'CONSENT',cid::text,1,1,purpose_code);
        INSERT INTO consents(tenant_id,id,principal_id,purpose,policy_version,granted_at,version)
            VALUES(t,cid,u,purpose_code,policy,clock_timestamp(),1) RETURNING * INTO c;
    ELSIF op='withdraw' THEN
        PERFORM FROM authority_epochs WHERE tenant_id=t AND resource_type='CONSENT'
            AND resource_id=cid::text FOR UPDATE;
        SELECT * INTO c FROM consents WHERE tenant_id=t AND id=cid AND principal_id=u FOR UPDATE;
        IF NOT FOUND THEN result:='RESOURCE_NOT_FOUND'; RETURN NEXT; RETURN; END IF;
        IF c.version IS DISTINCT FROM expected THEN result:='VERSION_CONFLICT'; RETURN NEXT; RETURN; END IF;
        IF c.withdrawn_at IS NOT NULL THEN result:='STATE_CONFLICT'; RETURN NEXT; RETURN; END IF;
        stamp:=clock_timestamp();
        UPDATE consents SET withdrawn_at=stamp,updated_at=stamp,version=version+1
            WHERE tenant_id=t AND id=cid RETURNING * INTO c;
        INSERT INTO authority_epochs(tenant_id,id,resource_type,resource_id,resource_version,epoch,scope)
            VALUES(t,gen_random_uuid(),'CONSENT',cid::text,c.version,c.version,c.purpose)
            ON CONFLICT(tenant_id,resource_type,resource_id) DO UPDATE
            SET resource_version=c.version,epoch=authority_epochs.epoch+1,updated_at=stamp;
    ELSIF op='read' THEN
        SELECT * INTO c FROM consents WHERE tenant_id=t AND id=cid AND principal_id=u FOR SHARE;
        IF NOT FOUND THEN result:='RESOURCE_NOT_FOUND'; RETURN NEXT; RETURN; END IF;
    ELSE
        result:='MALFORMED_REQUEST'; RETURN NEXT; RETURN;
    END IF;
    state:=CASE WHEN c.withdrawn_at IS NULL THEN 'ACTIVE' ELSE 'WITHDRAWN' END;
    representation:=jsonb_strip_nulls(jsonb_build_object('id',cid,'version',c.version,'status',state,
        'purpose',c.purpose,'policy_version',c.policy_version,
        'granted_at',to_char(c.granted_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'withdrawn_at',to_char(c.withdrawn_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"')));
    IF op<>'read' THEN
        stamp:=clock_timestamp();
        INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,after_hash,trace_id,at,retention_class,purge_after)
            VALUES(t,gen_random_uuid(),u,'CONSENT_'||state,cid,contract_digest(representation),trace,
                   stamp,'NONFINANCIAL',stamp+interval '90 days');
        PERFORM review_event('consent',cid,c.version,'consent.status.v1',
            jsonb_build_object('resource_ref',cid,'status',state),cid,cid,trace);
    END IF;
    RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION wallet_consent FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_consent TO sentinel_wallet;
