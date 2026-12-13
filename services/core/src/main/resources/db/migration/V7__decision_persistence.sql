-- JCS subset for these fixtures: ASCII keys, integers and exact short decimal fractions.
CREATE FUNCTION contract_canonical(value jsonb) RETURNS text
LANGUAGE plpgsql IMMUTABLE STRICT AS $$
BEGIN
    CASE jsonb_typeof(value)
        WHEN 'object' THEN
            RETURN (SELECT '{' || coalesce(string_agg(to_jsonb(k)::text || ':' ||
                contract_canonical(v), ',' ORDER BY k COLLATE "C"), '') || '}'
                FROM jsonb_each(value) AS item(k,v));
        WHEN 'array' THEN
            RETURN (SELECT '[' || coalesce(string_agg(contract_canonical(v), ',' ORDER BY n), '') || ']'
                FROM jsonb_array_elements(value) WITH ORDINALITY AS item(v,n));
        ELSE RETURN value::text;
    END CASE;
END $$;

CREATE FUNCTION contract_digest(value jsonb) RETURNS text
LANGUAGE sql IMMUTABLE STRICT AS $$
    SELECT encode(sha256(convert_to(contract_canonical(value), 'UTF8')), 'hex')
$$;

CREATE FUNCTION contract_valid_decision(envelope jsonb, context jsonb) RETURNS boolean
LANGUAGE plpgsql AS $$
DECLARE
    e ALIAS FOR envelope;
    c ALIAS FOR context;
    fields text[] := ARRAY['schema_version','tenant_id','decision_id','intent_id','intent_version','intent_hash',
        'action','operational_status','risk_assessment','feature_snapshot_id','model_version','policy_version',
        'fallback_rule_id','reason_instance_ids','required_controls','review_scope','authority_epochs',
        'evaluated_at','expires_at','allowed_next_actions','supersedes','decision_envelope_hash'];
    facts jsonb := c->'facts';
    risk jsonb := e->'risk_assessment';
    controls jsonb := e->'required_controls';
    amount numeric := (facts->>'amount_minor')::numeric;
    status text := e->>'operational_status';
    action text := e->>'action';
    expiry timestamptz := (e->>'expires_at')::timestamptz;
    observed timestamptz := (c->>'now')::timestamptz;
BEGIN
    IF (e ?& fields AND e-fields = '{}'::jsonb AND e->'schema_version' = '1'::jsonb
        AND NOT EXISTS (SELECT FROM unnest(ARRAY['tenant_id','intent_id','decision_id','supersedes','feature_snapshot_id']) k
            WHERE e->>k IS NOT NULL AND e->>k !~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
        AND amount = trunc(amount) AND amount BETWEEN 1 AND 9007199254740991
        AND e->>'decision_envelope_hash' = contract_digest(e-'decision_envelope_hash')
        AND e->>'intent_hash' = contract_digest(facts)
        AND e->'tenant_id' = facts->'tenant_id' AND e->'intent_id' = facts->'intent_id'
        AND e->'intent_version' = facts->'intent_version'
        AND e->'decision_id' = c->'decision' AND e->'supersedes' = c->'prior') IS NOT TRUE THEN
        RETURN false;
    END IF;

    IF status IN ('RETRY_REQUIRED', 'UNAVAILABLE') THEN
        RETURN action IS NULL AND e->>'fallback_rule_id' IS NULL AND controls = '[]'::jsonb
            AND e->>'review_scope' IS NULL AND e->'allowed_next_actions' <@ '["RETRY","CANCEL","STATUS"]'::jsonb;
    END IF;

    RETURN coalesce(
        ((status = 'OK' AND e->>'fallback_rule_id' IS NULL) OR
         (status = 'DEGRADED' AND e->>'fallback_rule_id' = c->>'fallback'))
        AND e->>'policy_version' = c->>'policy' AND e->'authority_epochs' = c->'epochs'
        AND e->'reason_instance_ids' = c->'reasons' AND e->'feature_snapshot_id' = c->'snapshot'
        AND e->'model_version' = c->'model'
        AND (e->>'evaluated_at')::timestamptz <= observed AND observed < expiry
        AND expiry <= (c->>'deadline')::timestamptz
        AND (controls @> '[{"type":"REVIEW_GRANT"}]') = (e#>>'{review_scope,review_grant_id}' IS NOT NULL)
        AND (e->>'review_scope' IS NULL OR (e->'review_scope' = c->'scope'
            AND (e#>>'{review_scope,expires_at}')::timestamptz >= expiry
            AND e#>'{review_scope,intent_hash}' = e->'intent_hash'
            AND e#>'{review_scope,intent_version}' = e->'intent_version'
            AND (e#>'{review_scope,reason_instance_ids}') <@ (c->'reasons')
            AND (action IN ('HOLD','DENY') OR e#>>'{review_scope,review_grant_id}' IS NOT NULL)))
        AND CASE action
            WHEN 'ALLOW' THEN controls @> '[{"type":"NORMAL_CONFIRM"}]'::jsonb
            WHEN 'WARN' THEN controls @> '[{"type":"NORMAL_CONFIRM"},{"type":"WARN_ACK"}]'::jsonb
            WHEN 'STEP_UP' THEN controls @> '[{"type":"NORMAL_CONFIRM"}]'::jsonb AND
                (controls @> '[{"type":"IDENTITY_CHALLENGE"}]'::jsonb OR
                 controls @> '[{"type":"CONTEXT_VERIFICATION"}]'::jsonb)
            WHEN 'DENY' THEN (c->>'deny_supported')::boolean
            WHEN 'HOLD' THEN e->'review_scope' = c->'scope'
            ELSE false END
        AND NOT EXISTS (SELECT FROM jsonb_array_elements(controls) x
            WHERE ((x->>'expires_at')::timestamptz >= expiry AND (x->'reason_instance_ids') <@ (c->'reasons')
                AND (x->>'type' <> 'REVIEW_GRANT' OR (x->'waivable_reason_ids') <@ (e#>'{review_scope,reason_instance_ids}'))
                AND (x->>'challenge_id' IS NULL OR x->'challenge_id' = c->'challenge')) IS NOT TRUE)
        AND (risk = 'null'::jsonb OR (
            risk->'feature_snapshot_id' = e->'feature_snapshot_id'
            AND CASE risk->>'score_type'
                WHEN 'PROBABILITY' THEN (risk->>'score')::numeric BETWEEN 0 AND 1
                    AND risk->>'calibration_version' IS NOT NULL AND risk->>'task' IS NOT NULL
                WHEN 'HEURISTIC' THEN jsonb_typeof(risk->'score') = 'number'
                WHEN 'NONE' THEN risk->'score' = 'null'::jsonb
                ELSE false END
            AND NOT EXISTS (SELECT FROM jsonb_array_elements(risk->'reason_instances') r
                WHERE r->'source_ref' IS DISTINCT FROM c->'source'
                    OR NOT (c->'reasons' ? (r->>'reason_instance_id'))))), false);
END $$;


REVOKE INSERT ON risk_decisions FROM sentinel_core;

CREATE FUNCTION persist_decision(e jsonb, trusted jsonb) RETURNS void
LANGUAGE plpgsql SET search_path=pg_catalog, public, pg_temp AS $$
BEGIN
    IF contract_valid_decision(e, trusted) IS NOT TRUE OR NOT EXISTS (
        SELECT FROM transfer_intents WHERE tenant_id=(e->>'tenant_id')::uuid AND id=(e->>'intent_id')::uuid
        AND intent_hash=e->>'intent_hash' AND intent_version=(e->>'intent_version')::bigint
        AND amount_minor=(trusted#>>'{facts,amount_minor}')::bigint AND currency=trusted#>>'{facts,currency}'
        AND payer_account_id=(trusted#>>'{facts,payer_account_id}')::uuid
        AND recipient_ref=(trusted#>>'{facts,recipient_id}')::uuid FOR UPDATE
    ) THEN
        RAISE EXCEPTION 'invalid decision' USING ERRCODE='23514';
    END IF;
    INSERT INTO risk_decisions(tenant_id,id,intent_id,intent_version,intent_hash,schema_version,action,
        operational_status,feature_snapshot_id,model_version,policy_version,evaluated_at,expires_at,
        supersedes,decision_envelope_hash,envelope)
    VALUES ((e->>'tenant_id')::uuid,(e->>'decision_id')::uuid,(e->>'intent_id')::uuid,
        (e->>'intent_version')::bigint,e->>'intent_hash',(e->>'schema_version')::int,e->>'action',
        e->>'operational_status',(e->>'feature_snapshot_id')::uuid,e->>'model_version',e->>'policy_version',
        (e->>'evaluated_at')::timestamptz,(e->>'expires_at')::timestamptz,(e->>'supersedes')::uuid,
        e->>'decision_envelope_hash',e);
END $$;
REVOKE ALL ON FUNCTION persist_decision FROM PUBLIC;
