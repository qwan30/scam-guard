CREATE TABLE decision_tag_snapshots (
    tenant_id uuid NOT NULL,
    decision_id uuid NOT NULL,
    digest sha256_hex NOT NULL,
    dependencies jsonb NOT NULL,
    PRIMARY KEY(tenant_id,decision_id),
    FOREIGN KEY(tenant_id,decision_id) REFERENCES risk_decisions
);
ALTER TABLE decision_tag_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE decision_tag_snapshots FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON decision_tag_snapshots
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);

CREATE FUNCTION tag_dependencies(t uuid,iid uuid) RETURNS jsonb
LANGUAGE sql SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT jsonb_build_object('entity',d.canonical_id,'owner',d.owner_epoch,'generation',d.generation,
        'epoch',coalesce(a.epoch,0),'live',coalesce((
            SELECT jsonb_agg(jsonb_build_array(g.id,g.version,g.source_version) ORDER BY g.id)
            FROM risk_tags g
            WHERE g.tenant_id=t AND g.entity_ref=d.canonical_id AND g.owner_epoch=d.owner_epoch
              AND NOT d.unavailable AND d.valid_until>clock_timestamp()
              AND g.status='VERIFIED' AND tag_live(g.id)
        ),'[]'::jsonb))
    FROM transfer_intents i
    JOIN recipients r ON (r.tenant_id,r.id,r.owner_id)=(i.tenant_id,i.recipient_ref,i.principal_id)
    JOIN payee_directory d ON (d.tenant_id,d.recipient_id,d.destination_ref)=(r.tenant_id,r.id,r.destination_ref)
    LEFT JOIN authority_epochs a ON a.tenant_id=t AND a.resource_type='TAG_SET' AND a.resource_id=d.canonical_id::text
    WHERE i.tenant_id=t AND i.id=iid
$$;

CREATE FUNCTION wallet_tag_snapshot(iid uuid) RETURNS text
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT contract_digest(tag_dependencies(i.tenant_id,i.id))
    FROM transfer_intents i WHERE i.tenant_id=current_setting('app.tenant_id')::uuid
        AND i.id=iid AND i.principal_id=current_setting('app.user_id')::uuid
        AND EXISTS(SELECT FROM payee_directory d JOIN recipients r
            ON (r.tenant_id,r.id,r.destination_ref)=(d.tenant_id,d.recipient_id,d.destination_ref)
            WHERE d.tenant_id=i.tenant_id AND d.recipient_id=i.recipient_ref)
$$;

CREATE FUNCTION wallet_tag_signal(iid uuid) RETURNS text
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT CASE WHEN a.sandbox_signal IN ('CLEAR','NEW_RECIPIENT','REVIEW')
        AND jsonb_array_length(tag_dependencies(i.tenant_id,i.id)->'live')>0
        THEN CASE WHEN a.sandbox_signal='REVIEW' THEN 'REVIEW_TAG' ELSE 'VERIFIED_TAG' END ELSE a.sandbox_signal END
    FROM transfer_intents i JOIN authority_epochs a ON a.tenant_id=i.tenant_id
        AND a.resource_type='RECIPIENT' AND a.scope='PAYMENT' AND a.resource_id=i.recipient_ref::text
    WHERE i.tenant_id=current_setting('app.tenant_id')::uuid AND i.id=iid
        AND i.principal_id=current_setting('app.user_id')::uuid
$$;

CREATE FUNCTION tag_matches(t uuid,iid uuid,did uuid) RETURNS boolean
LANGUAGE sql SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT EXISTS(SELECT FROM risk_decisions d LEFT JOIN decision_tag_snapshots s
        ON (s.tenant_id,s.decision_id)=(d.tenant_id,d.id)
        WHERE d.tenant_id=t AND d.intent_id=iid AND d.id=did
          AND s.dependencies IS NOT DISTINCT FROM tag_dependencies(t,iid))
$$;

CREATE FUNCTION wallet_tag_fresh(iid uuid,did uuid) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT EXISTS(SELECT FROM transfer_intents i WHERE i.tenant_id=current_setting('app.tenant_id')::uuid
        AND i.principal_id=current_setting('app.user_id')::uuid AND i.id=iid AND tag_matches(i.tenant_id,iid,did))
$$;
REVOKE ALL ON FUNCTION tag_dependencies,tag_matches,wallet_tag_fresh,wallet_tag_signal,wallet_tag_snapshot FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_tag_fresh,wallet_tag_signal,wallet_tag_snapshot TO sentinel_wallet;

CREATE FUNCTION lock_tag_authority(t uuid,recipient uuid) RETURNS void
LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    entity uuid;
    locked uuid;
BEGIN
    PERFORM FROM authority_epochs WHERE tenant_id=t AND
        ((resource_type='POLICY' AND resource_id='sandbox') OR
         (resource_type='RECIPIENT' AND resource_id=recipient::text))
        ORDER BY resource_type,resource_id FOR SHARE;
    SELECT canonical_id INTO entity FROM payee_directory WHERE tenant_id=t AND recipient_id=recipient;
    IF entity IS NOT NULL THEN
        PERFORM pg_advisory_xact_lock_shared(hashtextextended(t::text||'/TAG_SET/'||entity::text,0));
        PERFORM FROM authority_epochs WHERE tenant_id=t AND resource_type='TAG_SET'
            AND resource_id=entity::text FOR SHARE;
    END IF;
    SELECT canonical_id INTO locked FROM payee_directory WHERE tenant_id=t AND recipient_id=recipient FOR SHARE;
    IF entity IS DISTINCT FROM locked THEN
        RAISE EXCEPTION 'tag authority changed' USING ERRCODE='40001';
    END IF;
    IF entity IS NOT NULL THEN
        PERFORM FROM canonical_entities WHERE tenant_id=t AND id=entity FOR SHARE;
        PERFORM FROM tag_source s JOIN risk_tags g ON (g.tenant_id,g.source_ref)=(s.tenant_id,s.report_id)
            WHERE g.tenant_id=t AND g.entity_ref=entity AND g.status='VERIFIED'
            ORDER BY s.consent_id,s.evidence_id,s.report_id FOR SHARE;
    END IF;
END $$;
REVOKE ALL ON FUNCTION lock_tag_authority FROM PUBLIC;

ALTER FUNCTION wallet_lock_plan(uuid,uuid) RENAME TO wallet_lock_without_tags;
REVOKE ALL ON FUNCTION wallet_lock_without_tags FROM sentinel_wallet;
CREATE FUNCTION wallet_lock_plan(p_intent uuid,p_recipient uuid DEFAULT NULL) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    u uuid:=current_setting('app.user_id')::uuid;
    recipient uuid;
BEGIN
    PERFORM FROM tenants WHERE id=t AND status='ACTIVE' FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'FORBIDDEN'; END IF;
    SELECT recipient_ref INTO recipient FROM transfer_intents WHERE tenant_id=t AND id=p_intent AND principal_id=u;
    recipient:=coalesce(recipient,p_recipient);
    PERFORM lock_tag_authority(t,recipient);
    PERFORM wallet_lock_without_tags(p_intent,p_recipient);
    IF EXISTS(SELECT FROM transfer_intents WHERE tenant_id=t AND id=p_intent AND principal_id=u
        AND recipient_ref IS DISTINCT FROM recipient) THEN
        RAISE EXCEPTION 'recipient changed' USING ERRCODE='40001';
    END IF;
END $$;
REVOKE ALL ON FUNCTION wallet_lock_plan FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_lock_plan TO sentinel_wallet;

ALTER FUNCTION wallet_valid_grant(uuid,uuid,uuid) RENAME TO wallet_grant_without_tags;
REVOKE ALL ON FUNCTION wallet_grant_without_tags FROM sentinel_wallet;
CREATE FUNCTION wallet_valid_grant(t uuid,p_intent uuid,p_grant uuid) RETURNS boolean
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    SELECT wallet_grant_without_tags(t,p_intent,p_grant) AND EXISTS(
        SELECT FROM review_grants g JOIN review_requests r ON (r.tenant_id,r.id)=(g.tenant_id,g.request_id)
        WHERE g.tenant_id=t AND g.id=p_grant AND g.intent_id=p_intent AND tag_matches(t,p_intent,r.proposal_decision))
$$;
REVOKE ALL ON FUNCTION wallet_valid_grant FROM PUBLIC;
GRANT EXECUTE ON FUNCTION wallet_valid_grant TO sentinel_wallet;

ALTER FUNCTION review_act(uuid,boolean,bigint,jsonb,text) RENAME TO review_without_tags;
REVOKE ALL ON FUNCTION review_without_tags FROM sentinel_wallet;
CREATE FUNCTION review_act(rid uuid,approval boolean,expected bigint,body jsonb,trace text)
RETURNS TABLE(result text,representation jsonb,fingerprint text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    recipient uuid;
BEGIN
    result:=review_access(nullif(current_setting('app.review_sid',true),'')::uuid,
        nullif(current_setting('app.valid_until',true),'')::timestamptz,rid,NULL,approval);
    IF result IS DISTINCT FROM 'OK' THEN RETURN NEXT; RETURN; END IF;
    SELECT i.recipient_ref INTO STRICT recipient FROM transfer_intents i JOIN review_requests r
        ON (i.tenant_id,i.id)=(r.tenant_id,r.intent_id) WHERE r.tenant_id=t AND r.id=rid;
    PERFORM lock_tag_authority(t,recipient);
    RETURN QUERY SELECT * FROM review_without_tags(rid,approval,expected,body,trace);
END $$;
REVOKE ALL ON FUNCTION review_act FROM PUBLIC;
GRANT EXECUTE ON FUNCTION review_act TO sentinel_wallet;

CREATE FUNCTION check_tag_grant() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF NOT EXISTS(SELECT FROM review_requests r WHERE r.tenant_id=NEW.tenant_id AND r.id=NEW.request_id
        AND tag_matches(NEW.tenant_id,NEW.intent_id,r.proposal_decision))
    THEN RAISE EXCEPTION 'REEVALUATION_REQUIRED'; END IF;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION check_tag_grant FROM PUBLIC;
CREATE TRIGGER check_tag_grant BEFORE INSERT ON review_grants FOR EACH ROW EXECUTE FUNCTION check_tag_grant();

CREATE OR REPLACE FUNCTION wallet_decide(e jsonb,trusted jsonb) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
    t uuid:=current_setting('app.tenant_id')::uuid;
    iid uuid:=(e->>'intent_id')::uuid;
    signal text;
    requested text:=e->>'action';
    state_now text;
    deps jsonb;
BEGIN
    PERFORM wallet_lock_plan(iid);
    SELECT wallet_tag_signal(iid),i.state,tag_dependencies(t,iid) INTO signal,state_now,deps
        FROM transfer_intents i WHERE i.tenant_id=t AND i.id=iid AND i.principal_id=current_setting('app.user_id')::uuid;
    IF NOT FOUND OR signal IS NULL OR trusted->>'tag_snapshot' IS DISTINCT FROM contract_digest(deps)
        THEN RAISE EXCEPTION 'REEVALUATION_REQUIRED'; END IF;
    IF requested IS NOT NULL AND NOT (
        CASE signal
            WHEN 'CLEAR' THEN requested='ALLOW'
            WHEN 'NEW_RECIPIENT' THEN requested='WARN' AND e->>'operational_status'='OK'
            WHEN 'VERIFIED_TAG' THEN requested='WARN' AND e->>'operational_status'='OK'
            WHEN 'CHECK_IDENTITY' THEN requested='STEP_UP'
            WHEN 'REVIEW_TAG' THEN requested='HOLD' OR (requested='WARN'
                AND e->>'operational_status'='OK'
                AND wallet_valid_grant(t,iid,(e#>>'{review_scope,review_grant_id}')::uuid)
                AND EXISTS(SELECT FROM jsonb_array_elements(e->'required_controls') c
                    JOIN jsonb_array_elements(e#>'{risk_assessment,reason_instances}') r
                      ON (c->'reason_instance_ids') ? (r->>'reason_instance_id')
                    WHERE c->>'type'='WARN_ACK' AND r->>'reason_code'='VERIFIED_TAG'
                      AND NOT (e#>'{review_scope,reason_instance_ids}') ? (r->>'reason_instance_id')))
            WHEN 'REVIEW' THEN requested='HOLD' OR (requested='ALLOW'
                AND wallet_valid_grant(t,iid,(e#>>'{review_scope,review_grant_id}')::uuid))
            WHEN 'RESTRICTED' THEN requested='DENY'
            WHEN 'PARTIAL' THEN requested='WARN' AND e->>'operational_status'='DEGRADED'
            ELSE false END OR (state_now='HELD' AND requested='HOLD')
    ) IS TRUE THEN RAISE EXCEPTION 'REEVALUATION_REQUIRED'; END IF;
    PERFORM persist_wallet_decision(e,(trusted-'tag_snapshot') || jsonb_build_object('deny_supported',signal='RESTRICTED'));
    IF deps IS NOT NULL THEN
        INSERT INTO decision_tag_snapshots VALUES(t,(e->>'decision_id')::uuid,contract_digest(deps),deps);
    END IF;
END $$;

CREATE FUNCTION check_tag_authorization() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
    IF NOT tag_matches(NEW.tenant_id,NEW.intent_id,NEW.decision_id)
        THEN RAISE EXCEPTION 'REEVALUATION_REQUIRED'; END IF;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION check_tag_authorization FROM PUBLIC;
CREATE TRIGGER check_tag_authorization BEFORE INSERT ON payment_authorizations
    FOR EACH ROW EXECUTE FUNCTION check_tag_authorization();
