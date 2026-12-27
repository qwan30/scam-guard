REVOKE ALL ON FUNCTION wallet_payee FROM sentinel_wallet;
CREATE FUNCTION wallet_payee_current(p_intent uuid,p_consent uuid)
RETURNS TABLE(canonical_id uuid,owner_epoch bigint,expected_name text,registered_name text,
              available boolean,deadline timestamptz,generation uuid)
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
 SELECT d.canonical_id,d.owner_epoch::bigint,d.expected_name,d.registered_name,
        NOT d.unavailable AND d.valid_until>clock_timestamp() AND e.owner_epoch=d.owner_epoch
        AND binding_hash(i,i.intent_version)=i.intent_hash
        AND e.canonical_type='ACCOUNT' AND a.epoch=d.owner_epoch
        AND e.status='ACTIVE' AND e.source_authority='MOCK_DIRECTORY'
        AND e.valid_from<=clock_timestamp() AND (e.valid_to IS NULL OR e.valid_to>clock_timestamp())
        AND NOT EXISTS(SELECT 1 FROM canonical_entities newer WHERE newer.tenant_id=e.tenant_id
         AND newer.institution=e.institution AND newer.account_key=e.account_key
         AND newer.owner_epoch>e.owner_epoch AND newer.valid_from<=clock_timestamp()),
        CASE WHEN NOT d.unavailable AND d.valid_until>clock_timestamp()
          AND e.valid_from<=clock_timestamp() AND (e.valid_to IS NULL OR e.valid_to>clock_timestamp())
          THEN least(d.valid_until,e.valid_to,i.expires_at,clock_timestamp()+interval '5 minutes')
          ELSE clock_timestamp()+interval '5 minutes' END,d.generation
 FROM transfer_intents i
 JOIN recipients r ON (r.tenant_id,r.id,r.owner_id)=(i.tenant_id,i.recipient_ref,i.principal_id)
 JOIN payee_directory d ON (d.tenant_id,d.recipient_id,d.destination_ref)=(r.tenant_id,r.id,r.destination_ref)
 JOIN canonical_entities e ON (e.tenant_id,e.id)=(d.tenant_id,d.canonical_id)
 JOIN consents c ON (c.tenant_id,c.principal_id,c.id)=(i.tenant_id,i.principal_id,p_consent)
 JOIN authority_epochs a ON a.tenant_id=i.tenant_id AND a.resource_type='RECIPIENT'
     AND a.resource_id=i.recipient_ref::text AND a.scope='PAYMENT'
 JOIN authority_epochs ca ON ca.tenant_id=c.tenant_id AND ca.resource_type='CONSENT'
     AND ca.resource_id=c.id::text AND ca.scope=c.purpose AND ca.resource_version=c.version AND ca.epoch=1
 WHERE i.tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid
 AND i.principal_id=nullif(current_setting('app.user_id',true),'')::uuid AND i.id=p_intent
 AND c.purpose='PAYEE_CHECK' AND c.withdrawn_at IS NULL AND c.granted_at<=clock_timestamp()
 AND c.version=1 AND c.policy_version='1'
 FOR SHARE OF a,ca,r,d,e,c
$$;
REVOKE ALL ON FUNCTION wallet_payee_current FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_payee_current TO sentinel_wallet;

CREATE FUNCTION wallet_lock_payee(cid uuid) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
BEGIN
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RETURN false; END IF;
    PERFORM FROM authority_epochs a JOIN consents c
        ON c.tenant_id=a.tenant_id AND c.id=cid AND c.principal_id=u AND c.purpose=a.scope
        AND c.withdrawn_at IS NULL AND c.version=1 AND c.policy_version='1'
        WHERE a.tenant_id=t AND a.resource_type='CONSENT' AND a.resource_id=cid::text
            AND a.scope='PAYEE_CHECK' AND a.epoch=1 AND a.resource_version=1 FOR SHARE OF a;
    RETURN FOUND;
END $$;
REVOKE ALL ON FUNCTION wallet_lock_payee FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_lock_payee TO sentinel_wallet;

CREATE FUNCTION wallet_payee_consent() RETURNS uuid
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT id FROM consents
    WHERE tenant_id=current_setting('app.tenant_id')::uuid
        AND principal_id=current_setting('app.user_id')::uuid
        AND purpose='PAYEE_CHECK' AND withdrawn_at IS NULL
    FOR SHARE
$$;
REVOKE ALL ON FUNCTION wallet_payee_consent FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_payee_consent TO sentinel_wallet;
