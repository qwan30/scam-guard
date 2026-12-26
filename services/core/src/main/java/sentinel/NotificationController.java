package sentinel;

import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RestController;
import static sentinel.WalletController.*;

@RestController
class NotificationController {
    private final WalletController inputs;
    private final WalletReads reads;
    private final WalletTx tx;
    private final Claims claims;
    private final JdbcTemplate db;

    NotificationController(WalletController inputs, WalletReads reads, WalletTx tx, Claims claims, JdbcTemplate db) {
        this.inputs = inputs;
        this.reads = reads;
        this.tx = tx;
        this.claims = claims;
        this.db = db;
    }

    @PostMapping("/api/v1/me/notifications/{id}/ack")
    ResponseEntity<ObjectNode> ack(@AuthenticationPrincipal Actor a, HttpServletRequest request,
                                   @PathVariable String id) throws IOException {
        String trace = validate(request,false);
        String key = Problems.header(request,"Idempotency-Key");
        if (key == null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        var cmd = new Command("notification-ack",target(id),inputs.body(request,"notification-ack"),key,
                precondition(Problems.header(request,"If-Match"),true),trace);
        var result = WalletTx.retry(() -> tx.read(a, () -> {
            var claim = claims.begin(a,cmd,() -> {
                tx.authorize(a);
                if (!Boolean.TRUE.equals(db.queryForObject(
                        "select exists(select from wallet_notifications where id=?)",Boolean.class,cmd.target())))
                    throw new Fault("RESOURCE_NOT_FOUND");
            });
            if (claim.replay() != null) return claim.replay();
            String code = db.queryForObject("select wallet_notification_ack(?,?)",String.class,
                    cmd.target(),cmd.version());
            if ("VERSION_CONFLICT".equals(code) || "STATE_CONFLICT".equals(code))
                return claims.complete(a,claim.key(),Claims.Result.error(null,code));
            if (!"OK".equals(code)) throw new Fault(code);
            var item = db.queryForObject("select * from wallet_notifications where id=?",
                    (row,n) -> reads.notification(row),cmd.target());
            tx.checkTime();
            return claims.complete(a,claim.key(),
                    new Claims.Result(null,200,item.path("version").asLong(),item,null,null,false));
        }));
        return response(request,claims.reply(result));
    }
}
