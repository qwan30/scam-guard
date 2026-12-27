package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.util.Set;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;
import static sentinel.WalletController.*;

@RestController
class DeletionController {
    private final WalletTx tx;
    private final Claims claims;
    private final JdbcTemplate db;
    private final ObjectMapper json;

    DeletionController(WalletTx tx, Claims claims, JdbcTemplate db, ObjectMapper json) {
        this.tx = tx;
        this.claims = claims;
        this.db = db;
        this.json = json;
    }

    @GetMapping("/internal/protect/deletions")
    ResponseEntity<ObjectNode> history(@AuthenticationPrincipal Actor actor, HttpServletRequest request)
            throws IOException {
        validate(request,Set.of("cursor"));
        String cursor = request.getParameter("cursor");
        if (cursor != null && !cursor.matches("[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")) {
            throw new Fault("MALFORMED_REQUEST");
        }
        UUID after = cursor == null ? null : UUID.fromString(cursor);
        return response(request,tx.read(actor,() -> {
            String raw = db.queryForObject("select wallet_receipt_page(?)",String.class,after);
            tx.checkTime();
            if (raw == null) throw new Fault("RESOURCE_NOT_FOUND");
            return WalletReads.representation(parse(raw));
        }));
    }

    private ObjectNode parse(String raw) {
        try {
            return (ObjectNode)json.readTree(raw);
        } catch (IOException invalid) {
            throw new IllegalStateException(invalid);
        }
    }

    @GetMapping("/api/v1/deletion-requests/{id}")
    ResponseEntity<ObjectNode> receipt(@AuthenticationPrincipal Actor actor, HttpServletRequest request,
                                      @PathVariable String id) throws IOException {
        validate(request,false);
        var result = tx.read(actor,() -> {
            var current = execute(target(id),null);
            tx.checkTime();
            return current;
        });
        return response(request,claims.reply(result));
    }

    @DeleteMapping("/api/v1/evidence/{id}")
    ResponseEntity<ObjectNode> delete(@AuthenticationPrincipal Actor actor, HttpServletRequest request,
                                     @PathVariable String id) throws IOException {
        String trace = validate(request,false);
        String key = Problems.header(request,"Idempotency-Key");
        if (key==null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        var cmd = new Command("delete-evidence",target(id),json.createObjectNode(),key,
                precondition(Problems.header(request,"If-Match"),true),trace);
        var result = WalletTx.retry(() -> tx.transact(actor,status -> {
            var claim = claims.begin(actor,cmd);
            var replay = claim.replay();
            if (replay!=null) {
                if (replay.body()!=null) execute(target(replay.body().required("id").asText()),null);
                tx.checkTime();
                return replay;
            }
            return claims.complete(actor,claim.key(),execute(cmd.target(),cmd));
        }));
        return response(request,claims.reply(result));
    }

    private Claims.Result execute(UUID id, Command cmd) {
        String sql = cmd==null ? "select * from wallet_receipt(?)" : "select * from wallet_delete(?,?,?)";
        Object[] args = cmd==null ? new Object[]{id} : new Object[]{id,cmd.version(),cmd.trace()};
        return db.queryForObject(sql,(row,n) -> {
            String code = row.getString("result");
            if ("VERSION_CONFLICT".equals(code) || "STATE_CONFLICT".equals(code))
                return Claims.Result.error(null,code);
            if (!"OK".equals(code)) throw new Fault(code);
            var body = parse(row.getString("representation"));
            return new Claims.Result(null,cmd==null ? 200 : 202,body.required("version").asLong(),body,null,null,false);
        },args);
    }
}
