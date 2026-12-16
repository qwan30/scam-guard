package sentinel;

import static org.junit.jupiter.api.Assertions.*;

import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

class RiskPolicyTest {
    private UUID recipient(String suffix) {
        return UUID.fromString("00000000-0000-7000-8000-00000000" + suffix);
    }

    @ParameterizedTest
    @CsvSource({"0001,ALLOW", "0002,WARN", "0003,STEP_UP", "0004,HOLD", "0005,DENY",
        "0006,RETRY", "0007,DEGRADED", "0008,UNAVAILABLE"})
    void sandboxScenarios(String suffix, RiskResult expected) {
        var policy = new RiskPolicy(new RiskSandbox());
        assertEquals(expected, policy.evaluate(recipient(suffix), false));
    }

    @Test
    void grantCanResolveOnlyTheReviewedHold() {
        var policy = new RiskPolicy(new RiskSandbox());
        assertEquals(RiskResult.ALLOW, policy.evaluate(recipient("0004"), true));
        assertEquals(RiskResult.DENY, policy.evaluate(recipient("0005"), true));
        assertEquals(RiskResult.STEP_UP, policy.evaluate(recipient("0003"), true));
    }

    @Test
    void contradictoryAdvisoryCannotAuthorizeOrDeny() {
        assertEquals(RiskResult.RETRY, new RiskPolicy(id -> RiskSignal.CLEAR)
            .evaluate(recipient("0004"), false));
        assertEquals(RiskResult.RETRY, new RiskPolicy(id -> RiskSignal.RESTRICTED)
            .evaluate(recipient("0001"), false));
    }

    @Test
    void failedAndTimedOutAssessmentsAreNonActionable() {
        var failed = new RiskPolicy(id -> { throw new IllegalStateException(); });
        assertEquals(RiskResult.UNAVAILABLE, failed.evaluate(recipient("0001"), false));
        var blocked = new RiskPolicy(id -> {
            new CountDownLatch(1).await();
            return RiskSignal.CLEAR;
        });
        assertTimeoutPreemptively(java.time.Duration.ofSeconds(3), () ->
            assertEquals(RiskResult.UNAVAILABLE, blocked.evaluate(recipient("0001"), false)));
    }
}
