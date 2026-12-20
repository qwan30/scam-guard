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
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import static sentinel.WalletController.*;

@RestController
@RequestMapping("/api/v1/admin/reconciliation")
class ReconciliationController {
    private final WalletTx tx;
    private final WalletReads cursors;
    private final JdbcTemplate db;
    private final ObjectMapper json;

    ReconciliationController(WalletTx tx, WalletReads cursors,
                     JdbcTemplate db, ObjectMapper json) {
        this.tx = tx;
        this.cursors = cursors;
        this.db = db;
        this.json = json;
    }

    private static void require(String code) {
        if (!"OK".equals(code)) throw new Fault(code);
    }

    private void authorize(Actor a) {
        require(db.queryForObject("select reconciliation_authorize(?,?)",String.class,
                a.session(),Timestamp.from(a.validUntil())));
    }

    @GetMapping("/runs/{id}")
    ResponseEntity<ObjectNode> run(@AuthenticationPrincipal Actor a, HttpServletRequest request,
                                   @PathVariable String id) throws IOException {
        validate(request,false);
        return response(request,tx.transact(a,status -> {
            authorize(a);
            var rows = db.query("""
                    select r.id,r.version,r.state,r.cutoff,
                        (select count(e.id) from reconciliation_exceptions e
                         where e.tenant_id=r.tenant_id and e.run_id=r.id) as exceptions
                    from reconciliation_runs r where r.tenant_id=? and r.id=?
                    """,(r,n) -> json.createObjectNode().put("id",r.getString("id"))
                        .put("status",r.getString("state")).put("version",r.getLong("version"))
                        .put("cutoff",r.getTimestamp("cutoff").toInstant().toString())
                        .put("exception_count",r.getLong("exceptions")),a.tenant(),target(id));
            if (rows.isEmpty()) throw new Fault("RESOURCE_NOT_FOUND");
            tx.checkTime();
            return new Reply(200,rows.get(0),rows.get(0).path("version").asLong(),null,false);
        }));
    }

    @GetMapping("/exceptions")
    ResponseEntity<ObjectNode> exceptions(@AuthenticationPrincipal Actor a, HttpServletRequest request)
            throws IOException {
        validate(request,true);
        String count = request.getParameter("limit");
        if (count != null && !count.matches("[1-9][0-9]?|100")) throw new Fault("MALFORMED_REQUEST");
        int limit = count == null ? 25 : Integer.parseInt(count);
        String scope = "exceptions/" + a.tenant() + "/" + a.user() + "/";
        String cursor = request.getParameter("cursor");
        return response(request,tx.transact(a,status -> {
            authorize(a);
            UUID after = cursor == null ? null : cursors.decode(scope,cursor).id();
            var now = db.queryForObject("select clock_timestamp()",Timestamp.class);
            var rows = db.query("""
                    select id,state,version,difference_type from reconciliation_exceptions
                    where tenant_id=? and (?::uuid is null or id>?) order by id limit ?
                    """,(r,n) -> json.createObjectNode().put("id",r.getString("id"))
                        .put("status",r.getString("state")).put("version",r.getLong("version"))
                        .put("difference_type",r.getString("difference_type")),a.tenant(),after,after,limit+1);
            var page = json.createObjectNode().put("as_of",now.toInstant().toString());
            var items = page.putArray("items");
            rows.stream().limit(limit).forEach(items::add);
            page.put("has_more",rows.size()>limit);
            page.put("next_cursor", rows.size()>limit ? cursors.encode(scope,new WalletReads.Position(now,
                    UUID.fromString(rows.get(limit-1).path("id").asText()))) : null);
            tx.checkTime();
            return new Reply(200,page,1,null,false);
        }));
    }
}
