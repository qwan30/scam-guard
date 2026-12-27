package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RestController;
import static sentinel.WalletController.*;

@RestController
class ConsentController {
    private final WalletController inputs;
    private final WalletTx tx;
    private final Claims claims;
    private final JdbcTemplate db;
    private final ObjectMapper json;

    ConsentController(WalletController inputs, WalletTx tx, Claims claims, JdbcTemplate db, ObjectMapper json) {
        this.inputs = inputs;
        this.tx = tx;
        this.claims = claims;
        this.db = db;
        this.json = json;
    }

    @GetMapping("/internal/protect/payee-consent")
    ResponseEntity<ObjectNode> currentPayee(@AuthenticationPrincipal Actor a, HttpServletRequest request)
            throws IOException {
        validate(request,false);
        return response(request,WalletTx.retry(() -> tx.read(a,() -> {
            var id = db.queryForObject("select wallet_payee_consent()",UUID.class);
            var value = json.createObjectNode().put("active",id!=null);
            if (id!=null) value.put("id",id.toString());
            tx.checkTime();
            return new Reply(200,value,1,null,false);
        })));
    }

    @GetMapping("/api/v1/consents/{id}")
    ResponseEntity<ObjectNode> get(@AuthenticationPrincipal Actor a, HttpServletRequest request,
                                   @PathVariable String id) throws IOException {
        validate(request,false);
        var result = tx.read(a,() -> {
            var current = execute(target(id),null);
            tx.checkTime();
            return current;
        });
        return response(request,claims.reply(result));
    }

    @PostMapping({"/api/v1/consents","/api/v1/consents/{id}/withdraw"})
    ResponseEntity<ObjectNode> change(@AuthenticationPrincipal Actor a, HttpServletRequest request,
                                      @PathVariable(required=false) String id) throws IOException {
        String trace = validate(request,false);
        String key = Problems.header(request,"Idempotency-Key");
        if (key == null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        String op = id == null ? "consent" : "withdraw";
        var cmd = new Command(op,id == null ? null : target(id),inputs.body(request,op),key,
                precondition(Problems.header(request,"If-Match"),id != null),trace);
        Claims.Result result = WalletTx.retry(() -> tx.transact(a,status -> {
            var claim = claims.begin(a,cmd);
            var replay = claim.replay();
            if (replay != null) {
                if (replay.body() != null) {
                    var current = execute(target(replay.body().path("id").asText()),null);
                    if (current.version()!=replay.version()) throw new Fault("RESOURCE_EXPIRED");
                }
                tx.checkTime();
                return replay;
            }
            return claims.complete(a,claim.key(),execute(claim.key().target(),cmd));
        }));
        return response(request,claims.reply(result));
    }

    @PostMapping("/internal/protect/cancel-evidence-grant")
    ResponseEntity<ObjectNode> cancelGrant(@AuthenticationPrincipal Actor a, HttpServletRequest request)
            throws IOException {
        return cancelGrant(a,request,"EVIDENCE_CHECK");
    }

    @PostMapping("/internal/protect/cancel-payee-grant")
    ResponseEntity<ObjectNode> cancelPayeeGrant(@AuthenticationPrincipal Actor a, HttpServletRequest request)
            throws IOException {
        return cancelGrant(a,request,"PAYEE_CHECK");
    }

    private ResponseEntity<ObjectNode> cancelGrant(Actor a, HttpServletRequest request, String purpose) throws IOException {
        String trace = validate(request,false);
        String key = Problems.header(request,"Idempotency-Key");
        if (key == null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        inputs.body(request,"withdraw");
        var body = json.createObjectNode().put("purpose",purpose).put("policy_version","1");
        var grant = new Command("consent",null,body,key,null,trace);
        return response(request, WalletTx.retry(() -> tx.transact(a,status -> {
            // Serialize with the original grant, including a delayed POST that has not arrived yet.
            var claim = claims.begin(a,grant);
            var prior = claim.replay();
            if (prior == null) {
                claims.complete(a,claim.key(),Claims.Result.error(null,"STATE_CONFLICT"));
            } else if (prior.body()!=null) {
                UUID id = target(prior.body().required("id").asText());
                var revoked = execute(id,new Command("withdraw",id,json.createObjectNode(),key,1L,trace));
                if (revoked.error()!=null && !"WITHDRAWN".equals(execute(id,null).body().required("status").asText()))
                    throw new Fault(revoked.error());
            } else if (!"STATE_CONFLICT".equals(prior.error())) {
                throw new Fault(prior.error());
            }
            tx.checkTime();
            return new Reply(200,json.createObjectNode().put("status","CANCELLED"),1,null,false);
        })));
    }

    private Claims.Result execute(UUID cid, Command cmd) {
        String op = cmd == null ? "read" : cmd.operation();
        return db.queryForObject("select * from wallet_consent(?,?,?,?,?,?)",(row,n) -> {
            String code = row.getString("result");
            if ("VERSION_CONFLICT".equals(code) || "STATE_CONFLICT".equals(code))
                return Claims.Result.error(null,code);
            if (!"OK".equals(code)) throw new Fault(code);
            try {
                var body = (ObjectNode)json.readTree(row.getString("representation"));
                return new Claims.Result(null,"consent".equals(op) ? 201 : 200,
                        body.path("version").asLong(),body,null,null,false);
            } catch (IOException invalid) {
                throw new IllegalStateException(invalid);
            }
        },cid,op,cmd == null ? null : cmd.body().path("purpose").textValue(),
                cmd == null ? null : cmd.body().path("policy_version").textValue(),
                cmd == null ? null : cmd.version(),cmd == null ? null : cmd.trace());
    }
}
