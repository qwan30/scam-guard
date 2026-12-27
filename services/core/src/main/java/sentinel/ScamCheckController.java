package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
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
final class ScamCheckController {
    private final WalletController inputs;
    private final WalletTx tx;
    private final Claims claims;
    private final JdbcTemplate db;
    private final ObjectMapper json;
    private final WalletHash hash;

    ScamCheckController(WalletController inputs, WalletTx tx, Claims claims, JdbcTemplate db,
                        ObjectMapper json, WalletHash hash) {
        this.inputs = inputs;
        this.tx = tx;
        this.claims = claims;
        this.db = db;
        this.json = json;
        this.hash = hash;
    }

    private static void require(String code) {
        if (!"OK".equals(code)) throw new Fault(code);
    }

    private ObjectNode item(ResultSet row, int index) throws SQLException {
        require(row.getString("result"));
        try {
            return (ObjectNode)json.readTree(row.getString("representation"));
        } catch (IOException invalid) {
            throw new IllegalStateException(invalid);
        }
    }

    private static String key(HttpServletRequest request) {
        String value = Problems.header(request,"Idempotency-Key");
        if (value == null || !value.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        return value;
    }

    private Claims.Result save(Actor a, Claims.Key key, int status, ObjectNode body) {
        tx.checkTime();
        return claims.complete(a,key,new Claims.Result(null,status,body.required("version").asLong(),
                body,null,null,false));
    }

    @PostMapping("/api/v1/scam-checks")
    ResponseEntity<ObjectNode> submit(@AuthenticationPrincipal Actor a, HttpServletRequest request) throws IOException {
        String trace = validate(request,false);
        String idempotency = key(request);
        precondition(Problems.header(request,"If-Match"),false);
        var body = (ObjectNode) inputs.body(request,"check-submit");
        UUID consent = target(body.required("consent_id").asText());
        var ids = new ArrayList<UUID>();
        body.path("evidence_ids").forEach(node -> ids.add(target(node.asText())));
        if (ids.stream().distinct().count() != ids.size()) throw new Fault("MALFORMED_REQUEST");
        String text = body.path("text").textValue();
        if (text != null) body.put("text",hash.sign("check/" + a.tenant() + "/" + a.user() + "/" + text));
        var cmd = new Command("check-submit",null,body,idempotency,null,trace);
        var result = WalletTx.retry(() -> tx.transact(a,status -> {
            var claim = claims.begin(a,cmd,() -> {
                tx.authorize(a);
                require(db.queryForObject("select wallet_check_access(?,?::uuid[])",String.class,
                    consent,ids.toArray(UUID[]::new)));
            });
            if (claim.replay() != null) return claim.replay();
            var signals = CheckSignals.extract(text);
            var codes = new ArrayList<String>();
            signals.required("codes").forEach(node -> codes.add(node.asText()));
            if (signals.required("uncertain").asBoolean()) codes.add("UNCERTAIN");
            var value = db.queryForObject("select * from wallet_check_submit(?,?,?::uuid[],?::text[],?)",
                this::item,claim.key().target(),consent,ids.toArray(UUID[]::new),
                text == null ? null : codes.toArray(String[]::new),trace);
            return save(a,claim.key(),202,value);
        }));
        return response(request,claims.reply(result));
    }

    private ObjectNode read(UUID id) {
        return db.queryForObject("select * from wallet_check_read(?)",this::item,id);
    }

    @GetMapping("/api/v1/scam-checks/{id}")
    ResponseEntity<ObjectNode> get(@AuthenticationPrincipal Actor a, @PathVariable String id,
                                   HttpServletRequest request) throws IOException {
        validate(request,false);
        return response(request,WalletTx.retry(() -> tx.read(a,() -> {
            var value = read(target(id));
            tx.checkTime();
            return new Reply(200,value,value.required("version").asLong(),null,false);
        })));
    }

    private ObjectNode link(UUID transfer, UUID job, Long version, String trace) {
        return db.queryForObject("select * from wallet_check_link(?,?,?,?)",this::item,transfer,job,version,trace);
    }

    @GetMapping("/internal/protect/transfers/{id}/checks/{check}")
    ResponseEntity<ObjectNode> linkStatus(@AuthenticationPrincipal Actor a, @PathVariable String id,
            @PathVariable String check, HttpServletRequest request) throws IOException {
        String trace = validate(request,false);
        return response(request,WalletTx.retry(() -> tx.read(a,() -> {
            var value = link(target(id),target(check),null,trace);
            tx.checkTime();
            return new Reply(200,value,value.required("state_version").asLong(),null,false);
        })));
    }

    @PostMapping("/internal/protect/transfers/{id}/checks/{check}")
    ResponseEntity<ObjectNode> bindCheck(@AuthenticationPrincipal Actor a, @PathVariable String id,
            @PathVariable String check, HttpServletRequest request) throws IOException {
        String trace = validate(request,false);
        UUID transfer = target(id);
        UUID job = target(check);
        long version = precondition(Problems.header(request,"If-Match"),true);
        var body = (ObjectNode)inputs.body(request,"check-link");
        body.put("check_id",job.toString());
        var cmd = new Command("check-link",transfer,body,key(request),version,trace);
        var result = WalletTx.retry(() -> tx.transact(a,status -> {
            var claim = claims.begin(a,cmd);
            if (claim.replay() != null) {
                if ("EXPIRED".equals(read(job).required("status").asText()))
                    throw new Fault("RESOURCE_NOT_FOUND");
                tx.checkTime();
                return claim.replay();
            }
            Claims.Result outcome;
            try {
                var value = link(transfer,job,version,trace);
                outcome = new Claims.Result(transfer,200,value.required("state_version").asLong(),value,null,null,false);
            } catch (Fault fault) {
                outcome = switch (fault.code()) {
                    case "VERSION_CONFLICT", "STATE_CONFLICT", "RESOURCE_EXPIRED", "REEVALUATION_REQUIRED" ->
                        Claims.Result.error(transfer,fault.code());
                    default -> throw fault;
                };
            }
            return claims.complete(a,claim.key(),outcome);
        }));
        return response(request,claims.reply(result));
    }

    @PostMapping("/internal/protect/scam-checks/{id}/cancel")
    ResponseEntity<ObjectNode> cancel(@AuthenticationPrincipal Actor a, @PathVariable String id,
                                     HttpServletRequest request) throws IOException {
        String trace = validate(request,false);
        UUID job = target(id);
        long version = precondition(Problems.header(request,"If-Match"),true);
        var cmd = new Command("check-cancel",job,inputs.body(request,"check-cancel"),key(request),version,trace);
        var result = WalletTx.retry(() -> tx.transact(a,status -> {
            var claim = claims.begin(a,cmd,() -> {
                tx.authorize(a);
                read(job);
            });
            if (claim.replay() != null) return claim.replay();
            var value = db.queryForObject("select * from wallet_check_cancel(?,?,?)",this::item,job,version,trace);
            return save(a,claim.key(),200,value);
        }));
        return response(request,claims.reply(result));
    }
}
