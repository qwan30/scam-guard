CREATE FUNCTION assigned_decision(sid uuid, jwt_expiry timestamptz, decision uuid, trace text)
RETURNS TABLE (result text, body jsonb)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid := current_setting('app.tenant_id')::uuid;
    u uuid := current_setting('app.user_id')::uuid;
BEGIN
    result := case_authorize(sid,jwt_expiry);
    IF result='OK' THEN
        SELECT d.envelope INTO body FROM risk_decisions d
        JOIN case_intents l ON (l.tenant_id,l.intent_id)=(d.tenant_id,d.intent_id)
        JOIN cases c ON (c.tenant_id,c.id)=(l.tenant_id,l.case_id)
        WHERE d.tenant_id=t AND d.id=decision AND l.active AND c.assignee=u
        ORDER BY c.id LIMIT 1 FOR SHARE OF c,l;
        IF NOT FOUND THEN
            result := 'RESOURCE_NOT_FOUND';
        ELSE
            INSERT INTO audit_log(tenant_id,id,actor_ref,action,resource_ref,after_hash,trace_id,at,retention_class)
            VALUES(t,gen_random_uuid(),u,'DECISION_READ',decision,
                   contract_digest(body),trace,clock_timestamp(),'FINANCIAL');
        END IF;
    END IF;
    RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION assigned_decision FROM PUBLIC;
GRANT EXECUTE ON FUNCTION assigned_decision TO sentinel_wallet;
