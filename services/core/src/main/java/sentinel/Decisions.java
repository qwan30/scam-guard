package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.networknt.schema.JsonSchema;
import com.networknt.schema.JsonSchemaFactory;
import com.networknt.schema.SpecVersion;
import java.io.IOException;
import java.sql.Timestamp;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.UUID;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.ConnectionCallback;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

@Service
class Decisions {
    private final JdbcTemplate db;
    private final ObjectMapper json;
    private final RiskPolicy policy;
    private final boolean shadow;
    private final JsonSchema envelopeSchema;
    private final JsonSchema consumerSchema;

    Decisions(JdbcTemplate db, ObjectMapper json, RiskPolicy policy,
              @org.springframework.beans.factory.annotation.Value("${wallet.shadow.capture:false}") boolean shadow) throws IOException {
        this.db = db;
        this.json = json;
        this.policy = policy;
        this.shadow = shadow;
        envelopeSchema = schema("decision-envelope");
        consumerSchema = schema("consumer-decision");
    }

    private static JsonSchema schema(String name) throws IOException {
        var path = "contracts/model-schemas/" + name + ".schema.json";
        try (var stream = new ClassPathResource(path).getInputStream()) {
            return JsonSchemaFactory.getInstance(SpecVersion.VersionFlag.V202012).getSchema(stream);
        }
    }

    String intentHash(Actor actor, UUID id, UUID payer, UUID recipient, long amount) {
        var epochs = db.queryForList("""
            SELECT epoch FROM authority_epochs
            WHERE tenant_id=? AND resource_type='RECIPIENT' AND resource_id=? AND scope='PAYMENT'
            """, Long.class, actor.tenant(), recipient.toString());
        if (epochs.isEmpty()) throw new Fault("REEVALUATION_REQUIRED");
        return digest(RiskInput.facts(actor.tenant(), id, 1, payer, recipient, amount, epochs.getFirst()));
    }

    private String digest(ObjectNode value) {
        return db.queryForObject("SELECT contract_digest(?::jsonb)", String.class, value.toString());
    }

    boolean hasGrant(Actor actor, UUID intent) {
        return grant(actor, intent) != null;
    }

    private RiskInput.ReviewGrant grant(Actor actor, UUID intent) {
        var grants = db.query("""
            SELECT g.id, g.request_id, g.reason_instance_ids[1] reason, g.version,
                   least(g.expires_at, r.expires_at) expires_at
            FROM transfer_intents i
            JOIN risk_decisions d ON (d.tenant_id,d.id)=(i.tenant_id,i.current_decision_id)
            JOIN review_grants g ON (g.tenant_id,g.intent_id)=(i.tenant_id,i.id)
            JOIN review_requests r ON (r.tenant_id,r.id)=(g.tenant_id,g.request_id)
            WHERE i.tenant_id=? AND i.principal_id=? AND i.id=?
              AND (d.action='HOLD' OR
                  (d.action IN ('ALLOW','WARN') AND g.id::text=d.envelope#>>'{review_scope,review_grant_id}'))
              AND g.request_id::text=d.envelope#>>'{review_scope,review_request_id}'
              AND cardinality(g.reason_instance_ids)=1
              AND to_jsonb(g.reason_instance_ids)=d.envelope#>'{review_scope,reason_instance_ids}'
              AND g.dependency_versions=d.envelope->'authority_epochs'
              AND wallet_valid_grant(i.tenant_id,i.id,g.id)
            """, (rs,n) -> new RiskInput.ReviewGrant(rs.getObject("id", UUID.class),
                rs.getObject("request_id", UUID.class), rs.getObject("reason", UUID.class),
                rs.getLong("version"), rs.getTimestamp("expires_at").toInstant()),
            actor.tenant(), actor.user(), intent);
        return grants.isEmpty() ? null : grants.getFirst();
    }

    private com.fasterxml.jackson.databind.node.ArrayNode revisions(String data) {
        try {
            return (com.fasterxml.jackson.databind.node.ArrayNode)json.readTree(data);
        } catch (IOException invalid) {
            throw new IllegalStateException(invalid);
        }
    }

    RiskInput capture(Actor actor, UUID intent) {
        var grant = grant(actor, intent);
        var rows = db.query("""
            SELECT i.*, wallet_evidence_revisions(i.id) revisions, least(i.expires_at,i.hold_deadline) deadline, r.destination_ref,
                   wallet_tag_signal(i.id) sandbox_signal, wallet_tag_snapshot(i.id) tag_snapshot,
                   a.epoch owner_epoch, a.resource_version owner_version,
                   p.epoch policy_epoch, p.resource_version policy_version
            FROM transfer_intents i
            JOIN recipients r ON (r.tenant_id,r.id,r.owner_id)=(i.tenant_id,i.recipient_ref,i.principal_id)
            JOIN authority_epochs a ON a.tenant_id=i.tenant_id AND a.scope='PAYMENT'
                AND a.resource_type='RECIPIENT' AND a.resource_id=i.recipient_ref::text
            JOIN authority_epochs p ON p.tenant_id=i.tenant_id AND p.scope='PAYMENT'
                AND p.resource_type='POLICY' AND p.resource_id='sandbox'
            WHERE i.tenant_id=? AND i.principal_id=? AND i.id=? AND (i.state='EVALUATING'
              OR (i.state='HELD' AND i.current_decision_id IS NULL AND i.evidence_revision>0))
              AND i.currency='VND'
              AND least(i.expires_at,i.hold_deadline)>clock_timestamp()
            """, (rs,n) -> new RiskInput(actor.tenant(), intent, rs.getObject("payer_account_id", UUID.class),
                rs.getObject("recipient_ref", UUID.class), rs.getString("destination_ref"),
                rs.getLong("amount_minor"), rs.getLong("intent_version"), rs.getLong("state_version"),
                rs.getString("intent_hash"), rs.getObject("current_decision_id", UUID.class),
                rs.getTimestamp("deadline").toInstant(), rs.getLong("owner_epoch"),
                rs.getLong("owner_version"), rs.getLong("policy_epoch"), rs.getLong("policy_version"), grant,
                revisions(rs.getString("revisions")), rs.getString("tag_snapshot"), RiskSignal.valueOf(rs.getString("sandbox_signal"))),
            actor.tenant(), actor.user(), intent);
        if (rows.isEmpty()) throw new Fault("REEVALUATION_REQUIRED");
        var input = rows.getFirst();
        if (!input.hash().equals(digest(input.facts()))) throw new Fault("REEVALUATION_REQUIRED");
        return input;
    }

    RiskResult evaluate(RiskInput input) {
        return policy.evaluate(input.signal(), input.grant() != null);
    }

    void finish(Actor actor, RiskInput input, RiskResult result, String trace) {
        try {
            if (!input.equals(capture(actor, input.intent()))) result = RiskResult.RETRY;
        } catch (Fault stale) {
            if (!"REEVALUATION_REQUIRED".equals(stale.code())) throw stale;
            result = RiskResult.RETRY;
        }
        var now = db.queryForObject("SELECT clock_timestamp()", Timestamp.class)
            .toInstant().truncatedTo(ChronoUnit.MILLIS);
        var decision = DecisionEnvelope.create(input, result, now);
        var value = decision.value();
        value.put("decision_envelope_hash", digest(value));
        if (!envelopeSchema.validate(value).isEmpty()) throw new IllegalStateException("Invalid decision");
        if (input.prior() != null && (result == RiskResult.HOLD || result.action == null)) {
            db.queryForMap("SELECT wallet_invalidate(?,?)", input.intent(), result.state);
        }
        snapshot(input, decision, now);
        if (shadow) captureShadow(input.intent(), actor.session(), decision.snapshot());
        db.queryForObject("SELECT wallet_decide(?::jsonb,?::jsonb)", Object.class,
            value.toString(), decision.context().put("tag_snapshot",input.tagSnapshot()).toString());
        if (input.grant() == null || result != RiskResult.ALLOW) {
            var reason = value.at("/risk_assessment/reason_instances/0");
            db.update("""
                INSERT INTO decision_reasons(tenant_id,id,decision_id,reason_code,source,source_revision,
                    field_authority,visibility,epistemic_status) VALUES (?,?,?,?,?,?,'RECIPIENT','INTERNAL',?)
                """, actor.tenant(), decision.reason(), decision.id(), reason.path("reason_code").asText(),
                input.recipient().toString(), input.ownerVersion(), reason.path("kind").asText());
        }
        if (result == RiskResult.HOLD) openHold(input, decision, trace);
        int updated = db.update("""
            UPDATE transfer_intents SET state=?, state_version=state_version+1, current_decision_id=?,
                hold_deadline=coalesce(hold_deadline,?), updated_at=clock_timestamp()
            WHERE tenant_id=? AND principal_id=? AND id=? AND (state='EVALUATING' OR (state='HELD' AND current_decision_id IS NULL
                  AND evidence_revision>0 AND ?='HELD')) AND state_version=?
              AND intent_version=? AND intent_hash=? AND clock_timestamp()<?
            """, result.state, decision.id(), result == RiskResult.HOLD ? Timestamp.from(decision.deadline()) : null,
            actor.tenant(), actor.user(), input.intent(), result.state, input.stateVersion(), input.version(),
            input.hash(), Timestamp.from(decision.deadline()));
        if (updated != 1) throw new Fault("REEVALUATION_REQUIRED");
        var payload = json.createObjectNode();
        for (String key : List.of("decision_id", "decision_envelope_hash", "intent_id", "intent_version",
                                  "policy_version", "operational_status", "action")) {
            payload.set(key, value.get(key));
        }
        event(input, "transfer", input.intent(), input.stateVersion()+1, "risk.decision.v1", payload, trace);
    }

    boolean shadowEnabled() { return shadow; }

    private void captureShadow(UUID intent, UUID session, UUID snapshot) {
        db.execute((ConnectionCallback<Void>) conn -> {
            var point = conn.setSavepoint();
            try (var sql = conn.createStatement();
                 var capture = conn.prepareStatement("SELECT capture_shadow(?,?,?)")) {
                sql.execute("SET LOCAL lock_timeout='50ms'; SET LOCAL statement_timeout='500ms'");
                capture.setObject(1,intent);
                capture.setObject(2,session);
                capture.setObject(3,snapshot);
                capture.execute();
                sql.execute("SET LOCAL lock_timeout='5s'; SET LOCAL statement_timeout='10s'");
            } catch (java.sql.SQLException failure) {
                conn.rollback(point);
                System.getLogger(Decisions.class.getName()).log(System.Logger.Level.WARNING,
                    "Shadow capture skipped, SQL state {0}",failure.getSQLState());
            }
            conn.releaseSavepoint(point);
            return null;
        });
    }

    private void snapshot(RiskInput input, DecisionEnvelope decision, Instant now) {
        var values = input.facts().put("policy_epoch", input.policyEpoch());
        if (input.tagSnapshot()!=null) values.put("tag_snapshot",input.tagSnapshot());
        var timestamps = json.createObjectNode().put("request", now.toString());
        var missing = decision.value().at("/risk_assessment/quality_flags");
        db.update("""
            INSERT INTO feature_snapshots(tenant_id,id,schema_version,as_of,values,availability_timestamps,
                missing_flags,hash,sandbox_signal) VALUES (?,?,1,?,?::jsonb,?::jsonb,?::jsonb,?,?)
            """, input.tenant(), decision.snapshot(), Timestamp.from(now), values.toString(),
            timestamps.toString(), missing.toString(), digest(values), input.signal().name());
    }

    private void openHold(RiskInput input, DecisionEnvelope decision, String trace) {
        var caseId = UUID.randomUUID();
        var end = Timestamp.from(decision.deadline());
        db.update("""
            INSERT INTO cases(tenant_id,id,correlation_key,priority,status,version,sla_due_at)
            VALUES (?,?,?,1,'OPEN',1,?)
            """, input.tenant(), caseId, input.intent().toString(), end);
        db.update("""
            INSERT INTO case_intents(tenant_id,id,case_id,intent_id,role,linked_reason,linked_at,active)
            VALUES (?,gen_random_uuid(),?,?,'HOLD_REVIEW',?,clock_timestamp(),true)
            """, input.tenant(), caseId, input.intent(), decision.reason().toString());
        db.update("""
            INSERT INTO review_requests(tenant_id,id,intent_id,case_id,intent_version,case_revision,
                reason_instance_ids,dependency_versions,expires_at,status,version)
            VALUES (?,?,?,?,?,1,ARRAY[?::uuid],?::jsonb,?,'OPEN',1)
            """, input.tenant(), decision.request(), input.intent(), caseId, input.version(),
            decision.reason(), input.epochs().toString(), end);
        event(input, "case", caseId, 1, "cases.status.v1", json.createObjectNode()
            .put("case_id", caseId.toString()).put("resource_ref", caseId.toString()).put("status", "OPEN"), trace);
        event(input, "review_request", decision.request(), 1, "reviews.status.v1", json.createObjectNode()
            .put("resource_ref", decision.request().toString()).put("status", "OPEN"), trace);
    }

    private void event(RiskInput input, String type, UUID aggregate, long version, String topic,
                       ObjectNode payload, String trace) {
        db.update("""
            INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
                event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,
                payload,occurred_at,available_at)
            VALUES (?,'/sentinel/core',?,?,?,?,1,?,?,?,?,?::jsonb,statement_timestamp(),statement_timestamp())
            """, input.tenant(), type, aggregate, version, topic, json.valueToTree(List.of(input.tenant(), aggregate)).toString(),
            input.intent(), input.intent(), trace, payload.toString());
    }

    ObjectNode project(Actor actor, UUID intent) {
        var rows = db.query("""
            SELECT i.state,i.state_version,i.intent_version,d.id,d.action,d.operational_status,d.expires_at
            FROM transfer_intents i
            JOIN risk_decisions d ON (d.tenant_id,d.id)=(i.tenant_id,i.current_decision_id)
            WHERE i.tenant_id=? AND i.principal_id=? AND i.id=?
            """, (rs,n) -> {
                var expiry = rs.getTimestamp("expires_at");
                return json.createObjectNode().put("transfer_id", intent.toString())
                    .put("decision_id", rs.getString("id")).put("state", rs.getString("state"))
                    .put("state_version", rs.getLong("state_version")).put("intent_version", rs.getLong("intent_version"))
                    .put("action", rs.getString("action")).put("operational_status", rs.getString("operational_status"))
                    .put("expires_at", expiry == null ? null : expiry.toInstant().toString());
            }, actor.tenant(), actor.user(), intent);
        if (rows.isEmpty()) throw new Fault("RESOURCE_NOT_FOUND");
        var response = rows.getFirst();
        var result = switch (response.path("operational_status").asText()) {
            case "RETRY_REQUIRED" -> RiskResult.RETRY;
            case "UNAVAILABLE" -> RiskResult.UNAVAILABLE;
            case "DEGRADED" -> RiskResult.DEGRADED;
            default -> RiskResult.valueOf(response.path("action").asText());
        };
        if (!result.state.equals(response.path("state").asText())) throw new Fault("REEVALUATION_REQUIRED");
        result.next.forEach(response.putArray("allowed_actions")::add);
        var notice = response.putObject("user_notice").put("message_key", "transfer." + result.name());
        var steps = notice.putArray("recommended_next_steps");
        switch (result) {
            case ALLOW -> {
                notice.put("title", "Kiểm tra thông tin trước khi xác nhận chuyển tiền");
                steps.add("CONFIRM");
            }
            case WARN, DEGRADED -> {
                notice.put("title", result == RiskResult.WARN ? "Hãy xác minh người nhận qua kênh độc lập trước khi chuyển tiền"
                    : "Thông tin còn thiếu. Hãy xác minh người nhận qua kênh khác");
                steps.add("VERIFY_INDEPENDENTLY").add("CANCEL");
            }
            case STEP_UP -> {
                notice.put("title", "Xác minh danh tính trước khi xác nhận chuyển tiền");
                steps.add("STEP_UP");
            }
            case HOLD -> {
                notice.put("title", "Tiền chưa chuyển. Số dư chưa bị giữ và sẽ được kiểm tra lại khi xác nhận");
                steps.add("STATUS").add("CANCEL");
            }
            case DENY -> {
                notice.put("title", "Không thể chuyển đến người nhận này. Tiền chưa chuyển");
                steps.add("CONTACT_SUPPORT");
            }
            case RETRY, UNAVAILABLE -> {
                notice.put("title", "Chưa thể kiểm tra giao dịch. Tiền chưa chuyển");
                steps.add("RETRY").add("CANCEL");
            }
        }
        if (!consumerSchema.validate(response).isEmpty()) throw new IllegalStateException("Invalid projection");
        return response;
    }
}
