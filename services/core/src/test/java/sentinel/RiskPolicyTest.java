package sentinel;

import static org.junit.jupiter.api.Assertions.*;

import java.util.concurrent.CountDownLatch;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

class RiskPolicyTest {
    @ParameterizedTest
    @CsvSource({"CLEAR,ALLOW", "NEW_RECIPIENT,WARN", "CHECK_IDENTITY,STEP_UP", "REVIEW,HOLD", "RESTRICTED,DENY",
        "MISSING,RETRY", "PARTIAL,DEGRADED", "OFFLINE,UNAVAILABLE"})
    void sandboxScenarios(RiskSignal signal, RiskResult expected) {
        var policy = new RiskPolicy(new RiskSandbox());
        assertEquals(expected, policy.evaluate(signal, false));
    }

    @Test
    void grantCanResolveOnlyTheReviewedHold() {
        var policy = new RiskPolicy(new RiskSandbox());
        assertEquals(RiskResult.ALLOW, policy.evaluate(RiskSignal.REVIEW, true));
        assertEquals(RiskResult.DENY, policy.evaluate(RiskSignal.RESTRICTED, true));
        assertEquals(RiskResult.STEP_UP, policy.evaluate(RiskSignal.CHECK_IDENTITY, true));
    }

    @Test
    void contradictoryAdvisoryCannotAuthorizeOrDeny() {
        assertEquals(RiskResult.RETRY, new RiskPolicy(id -> RiskSignal.CLEAR)
            .evaluate(RiskSignal.REVIEW, false));
        assertEquals(RiskResult.RETRY, new RiskPolicy(id -> RiskSignal.RESTRICTED)
            .evaluate(RiskSignal.CLEAR, false));
    }

    @Test
    void failedAndTimedOutAssessmentsAreNonActionable() {
        var failed = new RiskPolicy(id -> { throw new IllegalStateException(); });
        assertEquals(RiskResult.UNAVAILABLE, failed.evaluate(RiskSignal.CLEAR, false));
        var blocked = new RiskPolicy(id -> {
            new CountDownLatch(1).await();
            return RiskSignal.CLEAR;
        });
        assertTimeoutPreemptively(java.time.Duration.ofSeconds(3), () ->
            assertEquals(RiskResult.UNAVAILABLE, blocked.evaluate(RiskSignal.CLEAR, false)));
    }
}
