package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.sql.Timestamp;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import static sentinel.WalletController.*;

@RestController
@RequestMapping("/api/v1/appeals")
class AppealController {
    private final WalletController inputs;
    private final WalletTx tx;
    private final Claims claims;
    private final JdbcTemplate db;
    private final ObjectMapper json;

    AppealController(WalletController inputs, WalletTx tx, Claims claims,
                       JdbcTemplate db, ObjectMapper json) {
        this.inputs = inputs;
        this.tx = tx;
        this.claims = claims;
        this.db = db;
        this.json = json;
    }

    @PostMapping
    ResponseEntity<ObjectNode> submit(@AuthenticationPrincipal Actor a, HttpServletRequest request) throws IOException {
        var trace = validate(request,false);
        var key = Problems.header(request,"Idempotency-Key");
        if (key == null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        precondition(Problems.header(request,"If-Match"),false);
        var body = inputs.body(request,"appeal-submit");
        target(body.required("resource_ref").asText());
        var cmd = new Command("appeal-submit",null,body,key,null,trace);
        var result = WalletTx.retry(() -> tx.read(a,() -> {
            var claim = claims.begin(a,cmd);
            if (claim.replay() != null) return claim.replay();
            UUID id = claim.key().target();
            var code = db.queryForObject("select wallet_appeal_submit(?,?::jsonb,?)",
                    String.class,id,body.toString(),trace);
            if ("STATE_CONFLICT".equals(code))
                return claims.complete(a,claim.key(),Claims.Result.error(null,code));
            if (!"OK".equals(code)) throw new Fault(code);
            var item = detail(a,id);
            return claims.complete(a,claim.key(),
                    new Claims.Result(null,201,item.path("version").asLong(),item,null,null,false));
        }));
        return response(request,claims.reply(result));
    }

    private ObjectNode detail(Actor a, UUID id) {
        var rows = db.query("select status,version from wallet_appeals where tenant_id=? and owner=? and id=?",
                (r,n) -> json.createObjectNode().put("id",id.toString()).put("version",r.getLong("version"))
                        .put("status",r.getString("status")),a.tenant(),a.user(),id);
        tx.checkTime();
        if (rows.isEmpty()) throw new Fault("RESOURCE_NOT_FOUND");
        return rows.getFirst();
    }

    @GetMapping("/{id}")
    ResponseEntity<ObjectNode> get(@AuthenticationPrincipal Actor a, @PathVariable String id,
                                   HttpServletRequest request) throws IOException {
        validate(request,false);
        return response(request,tx.read(a,() -> {
            var item = detail(a,target(id));
            return new Reply(200,item,item.path("version").asLong(),null,false);
        }));
    }

    @PostMapping("/{id}/reviews")
    ResponseEntity<ObjectNode> review(@AuthenticationPrincipal Actor a, @PathVariable String id,
                                      HttpServletRequest request) throws IOException {
        String trace = validate(request,false);
        String key = Problems.header(request,"Idempotency-Key");
        if (key == null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        UUID appeal = target(id);
        var expected = precondition(Problems.header(request,"If-Match"),true);
        var body = inputs.body(request,"appeal-review");
        var cmd = new Command("appeal-review",appeal,body,key,expected,trace);
        var expiry = Timestamp.from(a.validUntil());
        var result = WalletTx.retry(() -> tx.transact(a,status -> {
            Runnable authorize = () -> {
                var access = db.queryForObject("select appeal_access(?,?,?)",
                        String.class,a.session(),expiry,appeal);
                if (!"OK".equals(access)) throw new Fault(access);
            };
            authorize.run();
            var claim = claims.begin(a,cmd,authorize);
            if (claim.replay() != null) return claim.replay();
            var code = db.queryForObject("select appeal_review(?,?,?,?,?,?)",String.class,
                    a.session(),expiry,appeal,expected,body.required("reason_code").asText(),trace);
            if ("STATE_CONFLICT".equals(code) || "VERSION_CONFLICT".equals(code))
                return claims.complete(a,claim.key(),Claims.Result.error(null,code));
            if (!"OK".equals(code)) throw new Fault(code);
            var item = json.createObjectNode().put("id",appeal.toString()).put("version",expected+1)
                    .put("status","UNDER_REVIEW");
            return claims.complete(a,claim.key(),new Claims.Result(null,200,expected+1,item,null,null,false));
        }));
        return response(request,claims.reply(result));
    }
}
