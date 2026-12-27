package sentinel;

import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.JsonNodeFactory;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Objects;
import java.util.UUID;

record DecisionEnvelope(UUID id, UUID snapshot, UUID reason, UUID request, Instant deadline,
                        ObjectNode value, ObjectNode context) {
    static final String POLICY = "sandbox-v1";
    static final String FALLBACK = "sandbox-warn-v1";

    static DecisionEnvelope create(RiskInput input, RiskResult result, Instant now) {
        var id = UUID.randomUUID();
        var grant = (result == RiskResult.ALLOW || result == RiskResult.WARN) ? input.grant() : null;
        var request = result == RiskResult.HOLD ? UUID.randomUUID() : grant == null ? null : grant.request();
        var reason = grant == null || result == RiskResult.WARN ? UUID.randomUUID() : grant.reason();
        var snapshot = UUID.randomUUID();
        var challenge = result == RiskResult.STEP_UP ? id.toString() : null;
        var deadline = input.deadline();
        if (result == RiskResult.HOLD && now.plusSeconds(1800).isBefore(deadline)) {
            deadline = now.plusSeconds(1800);
        }
        if (grant != null && grant.expiry().isBefore(deadline)) deadline = grant.expiry();
        deadline = deadline.truncatedTo(ChronoUnit.MILLIS);
        if (!now.isBefore(deadline)) throw new Fault("REEVALUATION_REQUIRED");
        var expires = now.plusSeconds(120).isBefore(deadline) ? now.plusSeconds(120) : deadline;

        var e = JsonNodeFactory.instance.objectNode().put("schema_version", 1)
            .put("tenant_id", input.tenant().toString()).put("decision_id", id.toString())
            .put("intent_id", input.intent().toString()).put("intent_version", input.version())
            .put("intent_hash", input.hash()).put("action", result.action)
            .put("operational_status", result.status).put("feature_snapshot_id", snapshot.toString())
            .putNull("model_version").put("policy_version", POLICY)
            .put("fallback_rule_id", result == RiskResult.DEGRADED ? FALLBACK : null)
            .put("evaluated_at", now.toString())
            .put("expires_at", result.action == null ? null : expires.toString())
            .put("supersedes", Objects.toString(input.prior(), null));
        e.set("authority_epochs", input.epochs());
        result.next.forEach(e.putArray("allowed_next_actions")::add);
        var reasons = e.putArray("reason_instance_ids").add(reason.toString());
        var warningReasons = reasons.deepCopy();
        var reviewReasons = reasons.deepCopy();
        if (grant != null && result == RiskResult.WARN) {
            reviewReasons.removeAll().add(grant.reason().toString());
            reasons.addAll(reviewReasons);
        }
        var assessment = e.putObject("risk_assessment").put("task", "APP").putNull("score")
            .put("score_type", "NONE").putNull("calibration_version").putNull("coverage")
            .putNull("uncertainty").put("feature_snapshot_id", snapshot.toString());
        var flags = assessment.putArray("quality_flags").add("SYNTHETIC");
        if (result != RiskResult.ALLOW && !result.status.equals("OK")) flags.add(result.status);
        boolean uncertain = result.action == null || result == RiskResult.DEGRADED;
        assessment.putArray("reason_instances").addObject()
            .put("reason_instance_id", reason.toString())
            .put("reason_code", result.action == null ? result.status : input.signal().name())
            .put("kind", uncertain ? "UNCERTAINTY" : "FACT")
            .put("source_ref", input.recipient().toString());

        if (input.signal() == RiskSignal.REVIEW_TAG && result.action != null) {
            var instances = assessment.withArray("reason_instances");
            ((ObjectNode) instances.get(0)).put("reason_code", grant == null ? "REVIEW" : "VERIFIED_TAG");
            if (grant != null) instances.addObject().put("reason_instance_id", grant.reason().toString())
                .put("reason_code", "REVIEW").put("kind", "FACT").put("source_ref", input.recipient().toString());
        }
        var controls = e.putArray("required_controls");
        if (result.action != null && result != RiskResult.HOLD && result != RiskResult.DENY) {
            control(controls, "NORMAL_CONFIRM", "CONFIRMED", null, reasons, expires);
            if (result == RiskResult.WARN || result == RiskResult.DEGRADED) {
                control(controls, "WARN_ACK", "ACKNOWLEDGED", null, warningReasons, expires);
            } else if (result == RiskResult.STEP_UP) {
                control(controls, "IDENTITY_CHALLENGE", "AUTHENTICATED", challenge, reasons, expires);
            }
            if (grant != null) control(controls, "REVIEW_GRANT", "APPROVED", null, reviewReasons, expires);
        }

        e.putNull("review_scope");
        if (request != null) {
            e.putObject("review_scope").put("intent_hash", input.hash()).put("intent_version", input.version())
                .put("review_request_id", request.toString())
                .put("review_grant_id", grant == null ? null : grant.id().toString())
                .put("expires_at", deadline.toString()).set("reason_instance_ids", reviewReasons);
        }

        var context = JsonNodeFactory.instance.objectNode().put("now", now.toString())
            .put("deadline", deadline.toString()).put("decision", id.toString())
            .put("prior", Objects.toString(input.prior(), null)).put("policy", POLICY)
            .put("fallback", FALLBACK).put("challenge", challenge).put("snapshot", snapshot.toString())
            .putNull("model").put("source", input.recipient().toString())
            .put("deny_supported", input.signal() == RiskSignal.RESTRICTED);
        context.set("facts", input.facts());
        context.set("epochs", input.epochs());
        context.set("scope", e.get("review_scope"));
        context.set("reasons", reasons);
        return new DecisionEnvelope(id, snapshot, reason, request, deadline, e, context);
    }

    private static void control(ArrayNode controls, String type, String completion, String challenge,
                                ArrayNode reasons, Instant expires) {
        var item = controls.addObject().put("type", type).put("completion_condition", completion)
            .put("challenge_id", challenge).put("expires_at", expires.toString());
        item.set("reason_instance_ids", reasons);
        item.set("waivable_reason_ids", type.equals("REVIEW_GRANT") ? reasons : item.arrayNode());
    }
}
