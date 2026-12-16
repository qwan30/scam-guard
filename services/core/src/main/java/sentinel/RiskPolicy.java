package sentinel;

import java.util.List;
import java.util.UUID;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionSynchronizationManager;

interface RiskAdvisory {
    RiskSignal assess(UUID recipient) throws InterruptedException;
}

enum RiskSignal {
    CLEAR, NEW_RECIPIENT, CHECK_IDENTITY, REVIEW, RESTRICTED, MISSING, PARTIAL, OFFLINE;

    static RiskSignal fixture(UUID recipient) {
        return switch (recipient.toString().substring(32)) {
            case "0002" -> NEW_RECIPIENT;
            case "0003" -> CHECK_IDENTITY;
            case "0004" -> REVIEW;
            case "0005" -> RESTRICTED;
            case "0006" -> MISSING;
            case "0007" -> PARTIAL;
            case "0008" -> OFFLINE;
            default -> CLEAR;
        };
    }
}

@Component
class RiskSandbox implements RiskAdvisory {
    public RiskSignal assess(UUID recipient) throws InterruptedException {
        var signal = RiskSignal.fixture(recipient);
        if (signal == RiskSignal.OFFLINE) Thread.sleep(1000);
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
    private final RiskAdvisory advisory;

    RiskPolicy(RiskAdvisory advisory) {
        this.advisory = advisory;
    }

    RiskResult evaluate(UUID recipient, boolean reviewed) {
        if (TransactionSynchronizationManager.isActualTransactionActive()) {
            throw new IllegalStateException("Risk requires a transaction-free caller");
        }
        var call = new FutureTask<>(() -> advisory.assess(recipient));
        Thread.startVirtualThread(call);
        try {
            var signal = call.get(250, TimeUnit.MILLISECONDS);
            if (signal != RiskSignal.fixture(recipient)) return RiskResult.RETRY;
            return switch (signal) {
                case CLEAR -> RiskResult.ALLOW;
                case NEW_RECIPIENT -> RiskResult.WARN;
                case CHECK_IDENTITY -> RiskResult.STEP_UP;
                case REVIEW -> reviewed ? RiskResult.ALLOW : RiskResult.HOLD;
                case RESTRICTED -> RiskResult.DENY;
                case MISSING -> RiskResult.RETRY;
                case PARTIAL -> RiskResult.DEGRADED;
                case OFFLINE -> RiskResult.UNAVAILABLE;
            };
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return RiskResult.UNAVAILABLE;
        } catch (ExecutionException | TimeoutException e) {
            return RiskResult.UNAVAILABLE;
        } finally {
            call.cancel(true);
        }
    }
}
