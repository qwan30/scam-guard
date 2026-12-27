package sentinel;

import static org.junit.jupiter.api.Assertions.*;

import com.networknt.schema.JsonSchemaFactory;
import com.networknt.schema.SpecVersion;
import java.io.IOException;
import java.time.Instant;
import java.util.UUID;
import org.erdtman.jcs.JsonCanonicalizer;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.EnumSource;

class DecisionEnvelopeTest {
    private static final Instant NOW = Instant.parse("2026-12-16T10:20:30.123Z");

    private RiskInput input(Instant deadline, RiskInput.ReviewGrant grant) {
        return new RiskInput(UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(),
            UUID.fromString("00000000-0000-7000-8000-000000000004"), "destination",
            98765L, 1, 3, "a".repeat(64), UUID.randomUUID(), deadline, 1, 1, 1, 1, grant, com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.arrayNode(), null, RiskSignal.REVIEW);
    }

    @ParameterizedTest
    @EnumSource(RiskResult.class)
    void validateAllShapesAndCapDeadlines(RiskResult result) throws IOException {
        var request = input(NOW.plusSeconds(15), null);
        var envelope = DecisionEnvelope.create(request, result, NOW).value();
        var canonical = new JsonCanonicalizer(envelope.toString()).getEncodedString();
        envelope.put("decision_envelope_hash", WalletHash.digest(canonical));
        var schema = "/contracts/model-schemas/decision-envelope.schema.json";
        try (var stream = getClass().getResourceAsStream(schema)) {
            var errors = JsonSchemaFactory.getInstance(SpecVersion.VersionFlag.V202012)
                .getSchema(stream).validate(envelope);
            assertTrue(errors.isEmpty(), errors::toString);
        }
        assertEquals(request.prior().toString(), envelope.path("supersedes").asText());
        if (result == RiskResult.RETRY || result == RiskResult.UNAVAILABLE) {
            assertTrue(envelope.path("action").isNull());
            assertTrue(envelope.path("required_controls").isEmpty());
            assertTrue(envelope.path("expires_at").isNull());
        } else {
            assertEquals(request.deadline().toString(), envelope.path("expires_at").asText());
        }
    }

    @Test
    void reviewedAllowRequiresFreshGrantWithOriginalHoldReason() {
        var grant = new RiskInput.ReviewGrant(UUID.randomUUID(), UUID.randomUUID(),
            UUID.randomUUID(), 1, NOW.plusSeconds(12));
        var request = input(NOW.plusSeconds(600), grant);
        var e = DecisionEnvelope.create(request, RiskResult.ALLOW, NOW).value();
        assertEquals(grant.id().toString(), e.at("/review_scope/review_grant_id").asText());
        assertEquals(grant.reason().toString(), e.at("/review_scope/reason_instance_ids/0").asText());
        assertEquals("REVIEW_GRANT", e.at("/required_controls/1/type").asText());
        assertEquals(grant.expiry().toString(), e.at("/expires_at").asText());
        assertThrows(Fault.class, () -> DecisionEnvelope.create(request, RiskResult.ALLOW, grant.expiry()));
    }

    @Test
    void holdReviewAndConfirmationHaveDifferentTimeBudgets() {
        var request = input(NOW.plusSeconds(3600), null);
        var e = DecisionEnvelope.create(request, RiskResult.HOLD, NOW).value();
        assertEquals(NOW.plusSeconds(120).toString(), e.at("/expires_at").asText());
        assertEquals(NOW.plusSeconds(1800).toString(), e.at("/review_scope/expires_at").asText());
    }
}
