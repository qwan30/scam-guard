package sentinel;

import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.JsonNodeFactory;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.time.Instant;
import java.util.UUID;

record RiskInput(UUID tenant, UUID intent, UUID payer, UUID recipient, String destination,
                 long amount, long version, long stateVersion, String hash, UUID prior,
                 Instant deadline, long ownerEpoch, long ownerVersion, long policyEpoch,
                 long policyVersion, ReviewGrant grant, ArrayNode evidence, String tagSnapshot, RiskSignal signal) {

    record ReviewGrant(UUID id, UUID request, UUID reason, long version, Instant expiry) {}

    ObjectNode facts() {
        return facts(tenant, intent, version, payer, recipient, amount, ownerEpoch)
            .set("evidence_revisions", evidence.deepCopy());
    }

    static ObjectNode facts(UUID tenant, UUID intent, long version, UUID payer, UUID recipient,
                            long amount, long ownerEpoch) {
        var facts = JsonNodeFactory.instance.objectNode()
            .put("tenant_id", tenant.toString()).put("intent_id", intent.toString())
            .put("intent_version", version).put("payer_account_id", payer.toString())
            .put("recipient_id", recipient.toString()).put("amount_minor", amount)
            .put("currency", "VND").put("destination_owner_epoch", ownerEpoch);
        facts.putArray("evidence_revisions");
        return facts;
    }

    ArrayNode epochs() {
        var epochs = JsonNodeFactory.instance.arrayNode();
        epochs.addObject().put("resource_type", "POLICY").put("resource_id", "sandbox")
            .put("epoch", policyEpoch);
        epochs.addObject().put("resource_type", "RECIPIENT").put("resource_id", recipient.toString())
            .put("epoch", ownerEpoch);
        return epochs;
    }
}
