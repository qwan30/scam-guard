import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.networknt.schema.JsonSchema;
import com.networknt.schema.JsonSchemaFactory;
import com.networknt.schema.SpecVersion;
import org.erdtman.jcs.JsonCanonicalizer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.*;

class Vectors {
    static String digest(JsonNode value) throws Exception {
        byte[] bytes = new JsonCanonicalizer(value.toString()).getEncodedUTF8();
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
    }

    static Instant time(JsonNode node, String key) {
        return Instant.parse(node.get(key).asText());
    }

    static boolean fresh(JsonNode envelope, JsonNode ctx) throws Exception {
        ObjectNode e = envelope.deepCopy();
        var stored = e.remove("decision_envelope_hash").asText();
        var facts = ctx.get("facts");
        var amount = facts.get("amount_minor");
        if (!amount.isIntegralNumber() || amount.asLong() < 1 || amount.asLong() >= (1L<<53)
            || !digest(e).equals(stored) || !digest(facts).equals(e.get("intent_hash").asText())
            || !e.get("decision_id").equals(ctx.get("decision"))
            || !e.get("supersedes").equals(ctx.get("prior"))) return false;
        for (String key : List.of("tenant_id", "intent_id", "intent_version"))
            if (!e.get(key).equals(facts.get(key))) return false;
        if (e.get("action").isNull()) return true;

        var end = time(e, "expires_at");
        var now = time(ctx, "now");
        var reasons = new HashSet<JsonNode>();
        ctx.get("reasons").forEach(reasons::add);
        var scope = e.get("review_scope");
        boolean grant = false;
        if (!scope.isNull()) {
            if (time(scope, "expires_at").isBefore(end) || !scope.get("intent_hash").equals(e.get("intent_hash"))
                    || !scope.get("intent_version").equals(e.get("intent_version"))) return false;
            for (var ref : scope.get("reason_instance_ids")) if (!reasons.contains(ref)) return false;
        }
        for (var control : e.get("required_controls")) {
            if (control.get("type").asText().equals("REVIEW_GRANT")) {
                grant = true;
                if (scope.isNull()) return false;
                var scoped = new HashSet<JsonNode>();
                scope.get("reason_instance_ids").forEach(scoped::add);
                for (var ref : control.get("waivable_reason_ids"))
                    if (!scoped.contains(ref)) return false;
            }
            if (time(control, "expires_at").isBefore(end) || !control.get("challenge_id").isNull()
                && !control.get("challenge_id").equals(ctx.get("challenge"))) return false;
            for (var ref : control.get("reason_instance_ids"))
                if (!reasons.contains(ref)) return false;
        }
        if (grant != (!scope.isNull() && !scope.get("review_grant_id").isNull())
            || (!scope.isNull() && !grant && !Set.of("HOLD","DENY").contains(e.get("action").asText()))) return false;
        var risk = e.get("risk_assessment");
        if (!risk.isNull()) {
            if (!risk.get("feature_snapshot_id").equals(e.get("feature_snapshot_id"))) return false;
            for (var reason : risk.get("reason_instances"))
                if (!reason.get("source_ref").equals(ctx.get("source"))
                    || !reasons.contains(reason.get("reason_instance_id"))) return false;
        }
        return !time(e, "evaluated_at").isAfter(now) && now.isBefore(end) && !end.isAfter(time(ctx,"deadline"))
            && e.get("policy_version").equals(ctx.get("policy"))
            && e.get("authority_epochs").equals(ctx.get("epochs"))
            && e.get("reason_instance_ids").equals(ctx.get("reasons"))
            && (!e.get("action").asText().equals("DENY") || ctx.get("deny_supported").asBoolean())
            && (e.get("fallback_rule_id").isNull() || e.get("fallback_rule_id").equals(ctx.get("fallback")))
            && (e.get("review_scope").isNull() || e.get("review_scope").equals(ctx.get("scope")))
            && e.get("feature_snapshot_id").equals(ctx.get("snapshot"))
            && e.get("model_version").equals(ctx.get("model"));
    }

    public static void main(String[] args) throws Exception {
        var factory = JsonSchemaFactory.getInstance(SpecVersion.VersionFlag.V202012);
        var validators = new HashMap<String,JsonSchema>();
        for (var name : List.of("decision-envelope","risk-advisory","partner-decision","consumer-decision","problem-details")) {
            var path = name.equals("problem-details") ? args[0] : "contracts/model-schemas/"+name+".schema.json";
            validators.put(name, factory.getSchema(Files.readString(Path.of(path))));
        }
        var rows = new ObjectMapper().readTree(Files.readString(Path.of("contracts/fixtures/decision-vectors.json")));
        for (var v : rows.get("decisions")) {
            var e = v.get("envelope");
            var errors = validators.get("decision-envelope").validate(e);
            if (errors.isEmpty() != v.get("shape").asBoolean()
                || (errors.isEmpty() && fresh(e, v.get("context"))) != v.get("accept").asBoolean())
                throw new AssertionError(v.get("name")+" "+errors);
        }
        for (var v : rows.get("projections")) {
            var errors = validators.get(v.get("schema").asText()).validate(v.get("payload"));
            if (errors.isEmpty() != v.get("accept").asBoolean()) throw new AssertionError(v+" "+errors);
        }
        var results = Map.of("DONE","REPLAY", "EXPIRED","IDEMPOTENCY_REPLAY_EXPIRED",
            "IN_PROGRESS","OPERATION_IN_PROGRESS");
        for (var v : rows.get("replays")) {
            String outcome = v.get("status").asText().equals("REVOKED") ? "RESOURCE_NOT_FOUND"
                : !v.get("scope").equals(v.get("stored_scope")) ? "MISS"
                : digest(v.get("request")).equals(v.get("stored_hash").asText())
                ? results.get(v.get("status").asText()) : "IDEMPOTENCY_CONFLICT";
            if (!v.get("expected").asText().equals(outcome)) throw new AssertionError(v);
        }
        System.out.println("Java / networknt passed shared vectors");
    }
}
