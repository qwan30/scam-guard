package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.sql.ResultSet;
import java.sql.SQLException;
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
@RequestMapping("/api/v1")
class ReportController {
    private final WalletController inputs;
    private final WalletTx tx;
    private final Claims claims;
    private final WalletReads cursors;
    private final JdbcTemplate db;
    private final ObjectMapper json;

    ReportController(WalletController inputs, WalletTx tx, Claims claims, WalletReads cursors,
                     JdbcTemplate db, ObjectMapper json) {
        this.inputs = inputs;
        this.tx = tx;
        this.claims = claims;
        this.cursors = cursors;
        this.db = db;
        this.json = json;
    }

    private static void require(String code) {
        if (!"OK".equals(code)) throw new Fault(code);
    }

    private ObjectNode representation(ResultSet row, int index) throws SQLException {
        require(row.getString("result"));
        try {
            return (ObjectNode)json.readTree(row.getString("representation"));
        } catch (IOException invalid) {
            throw new IllegalStateException(invalid);
        }
    }

    @PostMapping("/reports")
    ResponseEntity<ObjectNode> submit(@AuthenticationPrincipal Actor a, HttpServletRequest request)
            throws IOException {
        String trace = validate(request,false);
        String key = Problems.header(request,"Idempotency-Key");
        if (key == null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        precondition(Problems.header(request,"If-Match"),false);
        var body = inputs.body(request,"report-submit");
        var cmd = new Command("report-submit",null,body,key,null,trace);
        var result = WalletTx.retry(() -> tx.transact(a,status -> {
            Runnable authorize = () -> {
                tx.authorize(a);
                require(db.queryForObject("select wallet_report_access(?::jsonb)",String.class,body.toString()));
            };
            var claim = claims.begin(a,cmd,authorize);
            if (claim.replay() != null) return claim.replay();
            var outcome = db.queryForObject("select * from wallet_report_submit(?,?::jsonb,?)",(row,n) -> {
                var code = row.getString("result");
                if ("STATE_CONFLICT".equals(code)) return Claims.Result.error(null,code);
                var item = representation(row,n);
                return new Claims.Result(null,201,item.required("version").asLong(),item,null,null,false);
            },claim.key().target(),body.toString(),trace);
            return claims.complete(a,claim.key(),outcome);
        }));
        return response(request,claims.reply(result));
    }

    @GetMapping("/reports/{id}")
    ResponseEntity<ObjectNode> get(@AuthenticationPrincipal Actor a, @PathVariable String id,
                                   HttpServletRequest request) throws IOException {
        validate(request,false);
        return response(request,tx.read(a,() -> {
            var rows = db.query("select status,version from wallet_reports where tenant_id=? and reporter_id=? and id=?",
                    (row,n) -> json.createObjectNode().put("id",target(id).toString())
                            .put("status",row.getString("status")).put("version",row.getLong("version")),
                    a.tenant(),a.user(),target(id));
            tx.checkTime();
            if (rows.isEmpty()) throw new Fault("RESOURCE_NOT_FOUND");
            var item = rows.getFirst();
            return new Reply(200,item,item.required("version").asLong(),null,false);
        }));
    }

    @GetMapping("/cases/{id}/reports")
    ResponseEntity<ObjectNode> list(@AuthenticationPrincipal Actor a, HttpServletRequest request,
                                   @PathVariable String id) throws IOException {
        validate(request,true);
        String count = request.getParameter("limit");
        if (count != null && !count.matches("[1-9][0-9]?|100")) throw new Fault("MALFORMED_REQUEST");
        int limit = count == null ? 25 : Integer.parseInt(count);
        UUID cid = target(id);
        String scope = "reports/" + a.tenant() + "/" + a.user() + "/" + cid + "/";
        String cursor = request.getParameter("cursor");
        UUID after = cursor == null ? new UUID(0,0) : cursors.decode(scope,cursor).id();
        return response(request,tx.transact(a,status -> {
            var now = db.queryForObject("select clock_timestamp()",Timestamp.class);
            var rows = db.query("select * from report_case_page(?,?,?,?,?)",this::representation,
                    a.session(),Timestamp.from(a.validUntil()),cid,after,limit+1);
            var page = json.createObjectNode().put("as_of",now.toInstant().toString());
            var items = page.putArray("items");
            rows.stream().limit(limit).forEach(items::add);
            page.put("has_more",rows.size()>limit);
            page.put("next_cursor",rows.size()>limit ? cursors.encode(scope,new WalletReads.Position(now,
                    UUID.fromString(rows.get(limit-1).path("id").asText()))) : null);
            tx.checkTime();
            return new Reply(200,page,1,null,false);
        }));
    }
}
