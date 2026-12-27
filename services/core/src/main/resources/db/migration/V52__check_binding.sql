CREATE FUNCTION wallet_check_link(iid uuid,jid uuid,expected bigint,trace text)
RETURNS TABLE(result text,representation jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    j scam_checks%ROWTYPE;
    i transfer_intents%ROWTYPE;
    eid uuid;
    rev bigint;
BEGIN
    result:='RESOURCE_NOT_FOUND';
    SELECT * INTO j FROM scam_checks WHERE tenant_id=t AND owner_id=u AND id=jid;
    IF NOT FOUND THEN RETURN NEXT; RETURN; END IF;
    SELECT * INTO i FROM transfer_intents WHERE tenant_id=t AND principal_id=u AND id=iid;
    IF NOT FOUND THEN RETURN NEXT; RETURN; END IF;
    IF j.status='EXPIRED' THEN RETURN NEXT; RETURN; END IF;
    IF j.status<>'READY' OR jsonb_array_length(j.source_refs)<>1 THEN
        result:='STATE_CONFLICT'; RETURN NEXT; RETURN;
    END IF;
    IF j.deadline<=clock_timestamp() THEN result:='RESOURCE_EXPIRED'; RETURN NEXT; RETURN; END IF;
    eid:=(j.source_refs->0->>'evidence_id')::uuid;
    rev:=(j.source_refs->0->>'revision')::bigint;
    IF expected IS NULL THEN
        SELECT jsonb_build_object('transfer_id',x.id,'state_version',x.state_version,
            'status',CASE WHEN EXISTS(SELECT FROM evidence_bindings b WHERE b.tenant_id=t
                AND b.intent_id=x.id AND b.linked_by=u AND b.evidence_id=eid AND b.evidence_revision=rev
                AND b.binding_status='ACTIVE' AND b.valid_to>clock_timestamp()
                AND b.intent_hash=x.intent_hash AND b.intent_version=x.intent_version)
            THEN 'LINKED' ELSE 'UNLINKED' END) INTO representation
        FROM transfer_intents x WHERE x.tenant_id=t AND x.principal_id=u AND x.id=iid;
        IF NOT FOUND THEN RETURN NEXT; RETURN; END IF;
        result:='OK';
    ELSE
        IF i.state NOT IN ('ALLOW_READY','WARN_PENDING','STEP_UP_PENDING','RETRY_REQUIRED') THEN
            result:='STATE_CONFLICT'; RETURN NEXT; RETURN;
        END IF;
        SELECT b.result,b.representation INTO result,representation FROM wallet_bind(iid,NULL,
            jsonb_build_object('consent_id',j.consent_id,'evidence_id',eid,'evidence_revision',rev,
                'intent_version',i.intent_version),expected,trace) b;
        IF result<>'OK' THEN RETURN NEXT; RETURN; END IF;
    END IF;
    PERFORM FROM scam_checks WHERE tenant_id=t AND owner_id=u AND id=jid
        AND status='READY' AND version=j.version AND source_refs=j.source_refs FOR SHARE;
    IF NOT FOUND OR j.deadline<=clock_timestamp() THEN RAISE EXCEPTION 'RESOURCE_EXPIRED'; END IF;
    IF coalesce(nullif(current_setting('app.valid_until',true),'')::timestamptz<=clock_timestamp(),true)
        THEN RAISE EXCEPTION 'AUTHENTICATION_REQUIRED'; END IF;
    RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION wallet_check_link FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_check_link TO sentinel_wallet;
