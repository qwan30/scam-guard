package sentinel;

import java.util.List;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.FutureTask;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.LongSupplier;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionSynchronizationManager;

interface RiskAdvisory {
    RiskSignal assess(RiskSignal signal) throws InterruptedException;
}

enum RiskSignal {
    CLEAR, NEW_RECIPIENT, VERIFIED_TAG, CHECK_IDENTITY, REVIEW, REVIEW_TAG, RESTRICTED, MISSING, PARTIAL, OFFLINE;
}

@Component
class RiskSandbox implements RiskAdvisory {
    public RiskSignal assess(RiskSignal signal) throws InterruptedException {
        if (signal == RiskSignal.OFFLINE || signal == RiskSignal.PARTIAL) Thread.sleep(1000);
        return signal;
    }
}

enum RiskResult {
    ALLOW("ALLOW", "OK", "ALLOW_READY", "CONFIRM", "CANCEL", "STATUS"),
    WARN("WARN", "OK", "WARN_PENDING", "CONFIRM_WARNING", "CANCEL", "STATUS"),
    STEP_UP("STEP_UP", "OK", "STEP_UP_PENDING", "STEP_UP", "CANCEL", "STATUS"),
    HOLD("HOLD", "OK", "HELD", "STATUS", "CANCEL"),
    DENY("DENY", "OK", "DENIED", "STATUS"),
    DEGRADED("WARN", "DEGRADED", "WARN_PENDING", "CONFIRM_WARNING", "CANCEL", "STATUS"),
    RETRY(null, "RETRY_REQUIRED", "RETRY_REQUIRED", "RETRY", "CANCEL", "STATUS"),
    UNAVAILABLE(null, "UNAVAILABLE", "RETRY_REQUIRED", "RETRY", "CANCEL", "STATUS");

    final String action;
    final String status;
    final String state;
    final List<String> next;

    RiskResult(String action, String status, String state, String... next) {
        this.action = action;
        this.status = status;
        this.state = state;
        this.next = List.of(next);
    }
}

@Component
class RiskPolicy {
    private static final long BUDGET = TimeUnit.MILLISECONDS.toNanos(250);
    private final Semaphore slots;
    private final RiskAdvisory advisory;

    @org.springframework.beans.factory.annotation.Autowired
    RiskPolicy(RiskAdvisory advisory) {
        this(advisory, 64);
    }

    RiskPolicy(RiskAdvisory advisory, int capacity) {
        slots = new Semaphore(capacity);
        this.advisory = advisory;
    }

    RiskResult evaluate(RiskSignal authority, boolean reviewed) {
        return evaluate(authority, reviewed, System::nanoTime);
    }

    RiskResult evaluate(RiskSignal authority, boolean reviewed, LongSupplier clock) {
        long start = clock.getAsLong();
        if (TransactionSynchronizationManager.isActualTransactionActive()) {
            throw new IllegalStateException("Risk requires a transaction-free caller");
        }
        var call = new FutureTask<>(() -> advisory.assess(authority));
        if (!slots.tryAcquire()) return RiskResult.UNAVAILABLE;
        try {
            Thread.startVirtualThread(() -> {
                try {
                    call.run();
                } finally {
                    slots.release();
                }
            });
        } catch (java.util.concurrent.RejectedExecutionException rejected) {
            slots.release();
            return RiskResult.UNAVAILABLE;
        }
        try {
            long remaining = BUDGET - (clock.getAsLong() - start);
            if (remaining <= 0) throw new TimeoutException();
            var signal = call.get(remaining, TimeUnit.NANOSECONDS);
            if (clock.getAsLong() - start >= BUDGET) throw new TimeoutException();
            if (signal == null || signal != authority) return RiskResult.RETRY;
            return switch (signal) {
                case CLEAR -> RiskResult.ALLOW;
                case NEW_RECIPIENT, VERIFIED_TAG -> RiskResult.WARN;
                case CHECK_IDENTITY -> RiskResult.STEP_UP;
                case REVIEW_TAG -> reviewed ? RiskResult.WARN : RiskResult.HOLD;
                case REVIEW -> reviewed ? RiskResult.ALLOW : RiskResult.HOLD;
                case RESTRICTED -> RiskResult.DENY;
                case MISSING -> RiskResult.RETRY;
                case PARTIAL -> RiskResult.DEGRADED;
                case OFFLINE -> RiskResult.UNAVAILABLE;
            };
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return RiskResult.UNAVAILABLE;
        } catch (TimeoutException e) {
            // Only the sandbox partial-source scenario carries the warning fallback.
            return authority == RiskSignal.PARTIAL ? RiskResult.DEGRADED : RiskResult.UNAVAILABLE;
        } catch (ExecutionException e) {
            return RiskResult.UNAVAILABLE;
        } finally {
            call.cancel(true);
        }
    }
}
