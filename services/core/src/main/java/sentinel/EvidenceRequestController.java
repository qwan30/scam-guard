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
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import static sentinel.WalletController.*;

@RestController
class EvidenceRequestController {
    private final WalletController inputs;
    private final WalletTx tx;
    private final Claims claims;
    private final JdbcTemplate db;
    private final ObjectMapper json;

    EvidenceRequestController(WalletController inputs, WalletTx tx, Claims claims,
                       JdbcTemplate db, ObjectMapper json) {
        this.inputs = inputs;
        this.tx = tx;
        this.claims = claims;
        this.db = db;
        this.json = json;
    }

    @GetMapping("/internal/protect/evidence-requests/{id}")
    ResponseEntity<ObjectNode> detail(@AuthenticationPrincipal Actor a, @PathVariable String id,
                                      HttpServletRequest request) throws IOException {
        validate(request,false);
        return response(request,tx.read(a,() -> {
            var rows = db.query("""
                    select id,version,purpose,deadline,state,deadline<=clock_timestamp() as overdue
                    from wallet_evidence_requests where tenant_id=? and owner=? and id=?
                    """,(row,n) -> {
                var state = row.getString("state");
                var item = json.createObjectNode().put("id",row.getString("id"))
                        .put("purpose",row.getString("purpose"))
                        .put("deadline",row.getTimestamp("deadline").toInstant().toString())
                        .put("overdue",row.getBoolean("overdue"))
                        .put("status",state).put("version",row.getLong("version"));
                return new Reply(200,item,row.getLong("version"),null,false);
            },a.tenant(),a.user(),target(id));
            tx.checkTime();
            if (rows.isEmpty()) throw new Fault("RESOURCE_NOT_FOUND");
            return rows.getFirst();
        }));
    }

    @PostMapping("/api/v1/cases/{id}/evidence-requests")
    ResponseEntity<ObjectNode> create(@AuthenticationPrincipal Actor a, @PathVariable String id,
                                      HttpServletRequest request) throws IOException {
        return act(a,id,request,"request");
    }

    @PostMapping("/api/v1/evidence-requests/{id}/responses")
    ResponseEntity<ObjectNode> fulfill(@AuthenticationPrincipal Actor a, @PathVariable String id,
                                       HttpServletRequest request) throws IOException {
        return act(a,id,request,"fulfill");
    }

    @PostMapping("/api/v1/evidence-requests/{id}/decline")
    ResponseEntity<ObjectNode> decline(@AuthenticationPrincipal Actor a, @PathVariable String id,
                                       HttpServletRequest request) throws IOException {
        return act(a,id,request,"decline");
    }

    private ResponseEntity<ObjectNode> act(Actor a, String id, HttpServletRequest request,
                                           String verb) throws IOException {
        String trace = validate(request,false);
        String key = Problems.header(request,"Idempotency-Key");
        if (key == null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        UUID resource = target(id);
        var expected = precondition(Problems.header(request,"If-Match"),true);
        boolean create = verb.equals("request");
        String op = "evidence-request-" + (create ? "create" : verb);
        var body = inputs.body(request,op);
        if (create) {
            try {
                java.time.OffsetDateTime.parse(body.required("deadline").textValue());
            } catch (java.time.format.DateTimeParseException invalid) {
                throw new Fault("MALFORMED_REQUEST");
            }
        }
        var cmd = new Command(op,resource,body,key,expected,trace);
        var expiry = Timestamp.from(a.validUntil());
        var result = WalletTx.retry(() -> tx.transact(a,status -> {
            Runnable authorize = () -> {
                var code = db.queryForObject("select evidence_request_access(?,?,?,?,?::jsonb)",
                        String.class,a.session(),expiry,resource,verb,body.toString());
                if (!"OK".equals(code)) throw new Fault(code);
            };
            authorize.run();
            var claim = claims.begin(a,cmd,authorize);
            if (claim.replay() != null) return claim.replay();
            var outcome = db.queryForObject("select * from evidence_request_act(?,?,?,?,?,?::jsonb,?)",(row,n) -> {
                String code = row.getString("result");
                if (java.util.Set.of("VERSION_CONFLICT","STATE_CONFLICT","RESOURCE_EXPIRED").contains(code))
                    return Claims.Result.error(null,code);
                if (!"OK".equals(code)) throw new Fault(code);
                try {
                    var item = (ObjectNode)json.readTree(row.getString("representation"));
                    return new Claims.Result(null,create ? 201 : 200,item.required("version").asLong(),item,null,null,false);
                } catch (IOException invalid) {
                    throw new IllegalStateException(invalid);
                }
            },a.session(),expiry,resource,verb,expected,body.toString(),trace);
            tx.checkTime();
            return claims.complete(a,claim.key(),outcome);
        }));
        return response(request,claims.reply(result));
    }
}
