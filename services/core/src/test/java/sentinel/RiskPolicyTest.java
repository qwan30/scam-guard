package sentinel;

import static org.junit.jupiter.api.Assertions.*;

import java.util.concurrent.CountDownLatch;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

class RiskPolicyTest {
    @ParameterizedTest
    @CsvSource({"CLEAR,ALLOW", "NEW_RECIPIENT,WARN", "VERIFIED_TAG,WARN", "CHECK_IDENTITY,STEP_UP", "REVIEW,HOLD", "REVIEW_TAG,HOLD", "RESTRICTED,DENY",
        "MISSING,RETRY", "PARTIAL,DEGRADED", "OFFLINE,UNAVAILABLE"})
    void sandboxScenarios(RiskSignal signal, RiskResult expected) {
        var policy = new RiskPolicy(new RiskSandbox());
        assertEquals(expected, policy.evaluate(signal, false));
    }

    @Test
    void grantCanResolveOnlyTheReviewedHold() {
        var policy = new RiskPolicy(new RiskSandbox());
        assertEquals(RiskResult.ALLOW, policy.evaluate(RiskSignal.REVIEW, true));
        assertEquals(RiskResult.WARN, policy.evaluate(RiskSignal.REVIEW_TAG, true));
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

    @ParameterizedTest
    @CsvSource({"250,250,UNAVAILABLE", "1,250,UNAVAILABLE", "1,249,ALLOW"})
    void deadlineIncludesDispatchAndLateCompletions(long dispatch, long observed, RiskResult expected) {
        var ticks = java.util.List.of(0L, dispatch, observed).iterator();
        var policy = new RiskPolicy(signal -> signal);
        assertEquals(expected, policy.evaluate(RiskSignal.CLEAR, false,
            () -> java.util.concurrent.TimeUnit.MILLISECONDS.toNanos(ticks.next())));
    }

    @Test
    void cancellationDoesNotReleaseCapacityUntilWorkerExits() throws Exception {
        var entered = new CountDownLatch(1);
        var release = new CountDownLatch(1);
        var attempts = new java.util.concurrent.atomic.AtomicInteger();
        var policy = new RiskPolicy(signal -> {
            if (attempts.incrementAndGet() == 1) {
                entered.countDown();
                while (release.getCount() != 0) {
                    try {
                        release.await();
                    } catch (InterruptedException ignored) {
                        // Simulate a provider that does not honor cancellation.
                    }
                }
            }
            return signal;
        }, 1);
        try {
            assertEquals(RiskResult.UNAVAILABLE, policy.evaluate(RiskSignal.CLEAR, false));
            assertTrue(entered.await(1, java.util.concurrent.TimeUnit.SECONDS));
            assertEquals(RiskResult.UNAVAILABLE, policy.evaluate(RiskSignal.CLEAR, false));
            assertEquals(1, attempts.get());
        } finally {
            release.countDown();
        }
        assertTimeoutPreemptively(java.time.Duration.ofSeconds(3), () -> {
            while (policy.evaluate(RiskSignal.CLEAR, false) == RiskResult.UNAVAILABLE) {
                Thread.sleep(1);
            }
            assertEquals(2, attempts.get());
        });
    }

    @Test
    void onlyPartialAuthorityHasTimeoutFallback() {
        var policy = new RiskPolicy(signal -> signal);
        for (RiskSignal signal : RiskSignal.values()) {
            var ticks = java.util.List.of(0L, 250_000_000L).iterator();
            assertEquals(signal == RiskSignal.PARTIAL ? RiskResult.DEGRADED : RiskResult.UNAVAILABLE,
                policy.evaluate(signal, false, ticks::next));
        }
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
