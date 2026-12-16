package sentinel;

import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/transfers/{id}/recipient-verifications")
final class PayeeController {
    private final WalletController http;
    private final PayeeVerification payees;

    PayeeController(WalletController http, PayeeVerification payees) {
        this.http = http;
        this.payees = payees;
    }

    @PostMapping
    Object create(@AuthenticationPrincipal Actor actor, @PathVariable String id,
                  HttpServletRequest request) throws IOException {
        String trace = WalletController.validate(request, false);
        String key = Problems.header(request, "Idempotency-Key");
        if (key == null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        var version = WalletController.precondition(Problems.header(request, "If-Match"), true);
        var command = new Command("recipient-verifications", WalletController.target(id),
                http.body(request, "verify-recipient"), key, version, trace);
        return WalletController.response(request, payees.create(actor, command));
    }

    @GetMapping("/{verification}")
    Object get(@AuthenticationPrincipal Actor actor, @PathVariable String id,
               @PathVariable String verification, HttpServletRequest request) throws IOException {
        WalletController.validate(request, false);
        return WalletController.response(request, payees.get(actor, WalletController.target(id),
                WalletController.target(verification)));
    }
}
