CREATE TABLE payee_directory (
 tenant_id uuid NOT NULL, recipient_id uuid NOT NULL, destination_ref text NOT NULL,
 canonical_id uuid NOT NULL, owner_epoch revision_number NOT NULL,
 expected_name text NOT NULL CHECK (length(expected_name) BETWEEN 1 AND 160),
 registered_name text NOT NULL CHECK (length(registered_name) BETWEEN 1 AND 160),
 valid_until timestamptz NOT NULL, unavailable boolean NOT NULL,
 PRIMARY KEY(tenant_id,recipient_id),
 FOREIGN KEY(tenant_id,recipient_id) REFERENCES recipients,
 FOREIGN KEY(tenant_id,canonical_id) REFERENCES canonical_entities
);
ALTER TABLE payee_directory ENABLE ROW LEVEL SECURITY;
ALTER TABLE payee_directory FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON payee_directory USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

ALTER TABLE recipient_verifications ADD COLUMN intent_version revision_number;
CREATE FUNCTION wallet_payee(p_intent uuid,p_consent uuid)
RETURNS TABLE(canonical_id uuid,owner_epoch bigint,expected_name text,registered_name text,
              available boolean,deadline timestamptz)
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT d.canonical_id,d.owner_epoch::bigint,d.expected_name,d.registered_name,
        NOT d.unavailable AND d.valid_until>clock_timestamp() AND e.owner_epoch=d.owner_epoch
        AND e.status='ACTIVE' AND e.source_authority='MOCK_DIRECTORY'
        AND e.valid_from<=clock_timestamp() AND (e.valid_to IS NULL OR e.valid_to>clock_timestamp())
        AND NOT EXISTS(SELECT 1 FROM canonical_entities newer WHERE newer.tenant_id=e.tenant_id
         AND newer.institution=e.institution AND newer.account_key=e.account_key
         AND newer.owner_epoch>e.owner_epoch AND newer.valid_from<=clock_timestamp()),
        CASE WHEN NOT d.unavailable AND d.valid_until>clock_timestamp()
          AND e.valid_from<=clock_timestamp() AND (e.valid_to IS NULL OR e.valid_to>clock_timestamp())
          THEN least(d.valid_until,e.valid_to,i.expires_at,clock_timestamp()+interval '5 minutes')
          ELSE clock_timestamp()+interval '5 minutes' END
 FROM transfer_intents i
 JOIN recipients r ON (r.tenant_id,r.id,r.owner_id)=(i.tenant_id,i.recipient_ref,i.principal_id)
 JOIN payee_directory d ON (d.tenant_id,d.recipient_id,d.destination_ref)=(r.tenant_id,r.id,r.destination_ref)
 JOIN canonical_entities e ON (e.tenant_id,e.id)=(d.tenant_id,d.canonical_id)
 JOIN consents c ON (c.tenant_id,c.principal_id,c.id)=(i.tenant_id,i.principal_id,p_consent)
 WHERE i.tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid
 AND i.principal_id=nullif(current_setting('app.user_id',true),'')::uuid AND i.id=p_intent
 AND c.purpose='PAYEE_CHECK' AND c.withdrawn_at IS NULL AND c.granted_at<=clock_timestamp()
 FOR SHARE OF r,d,e,c
$$;
REVOKE ALL ON FUNCTION wallet_payee FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_payee TO sentinel_wallet;
GRANT SELECT,INSERT ON recipient_verifications TO sentinel_wallet;
CREATE POLICY payee_owner ON recipient_verifications AS RESTRICTIVE TO sentinel_wallet
 USING (EXISTS(SELECT 1 FROM transfer_intents i WHERE i.tenant_id=recipient_verifications.tenant_id
 AND i.id=recipient_verifications.intent_id AND i.principal_id=nullif(current_setting('app.user_id',true),'')::uuid));
