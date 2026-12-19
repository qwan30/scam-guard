package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.util.List;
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
class ReviewController {
    private final WalletController inputs;
    private final WalletTx tx;
    private final Claims claims;
    private final WalletReads cursors;
    private final JdbcTemplate db;
    private final ObjectMapper json;

    ReviewController(WalletController inputs, WalletTx tx, Claims claims, WalletReads cursors,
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

    @GetMapping("/review-requests/{id}")
    ResponseEntity<ObjectNode> pending(@AuthenticationPrincipal Actor a, HttpServletRequest request,
                                       @PathVariable String id) throws IOException {
        validate(request,false);
        return response(request,tx.transact(a,status -> {
            var item = db.queryForObject("select * from review_pending(?,?,?)",this::representation,
                    a.session(),Timestamp.from(a.validUntil()),target(id));
            tx.checkTime();
            return new Reply(200,item,item.path("version").asLong(),null,false);
        }));
    }

    @GetMapping({"/review-requests","/cases/{id}/review-requests"})
    ResponseEntity<ObjectNode> list(@AuthenticationPrincipal Actor a, HttpServletRequest request,
                                   @PathVariable(required=false) String id) throws IOException {
        validate(request,true);
        String count = request.getParameter("limit");
        if (count != null && !count.matches("[1-9][0-9]?|100")) throw new Fault("MALFORMED_REQUEST");
        int limit = count == null ? 25 : Integer.parseInt(count);
        UUID cid = id == null ? null : target(id);
        String scope = "reviews/" + a.tenant() + "/" + a.user() + "/" + cid + "/";
        String cursor = request.getParameter("cursor");
        UUID after = cursor == null ? new UUID(0,0) : cursors.decode(scope,cursor).id();
        return response(request,tx.transact(a,status -> {
            var now = db.queryForObject("select clock_timestamp()",Timestamp.class);
            var rows = cid == null ? db.query("select * from review_inbox(?,?,?,?)",this::representation,
                    a.session(),Timestamp.from(a.validUntil()),after,limit+1) : assigned(a,cid,after,limit+1);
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

    private List<ObjectNode> assigned(Actor a, UUID cid, UUID after, int limit) {
        require(db.queryForObject("select case_authorize(?,?)",String.class,
                a.session(),Timestamp.from(a.validUntil())));
        if (db.queryForList("select id from cases where tenant_id=? and id=? and assignee=? for share",
                UUID.class,a.tenant(),cid,a.user()).isEmpty()) throw new Fault("RESOURCE_NOT_FOUND");
        return db.query("""
                select r.*,i.intent_hash from review_requests r
                join transfer_intents i on (i.tenant_id,i.id,i.intent_version)=(r.tenant_id,r.intent_id,r.intent_version)
                join case_intents l on (l.tenant_id,l.case_id,l.intent_id)=(r.tenant_id,r.case_id,r.intent_id)
                where r.tenant_id=? and r.case_id=? and l.active and l.role='HOLD_REVIEW' and r.id>?
                order by r.id limit ?
                """, (r,n) -> json.createObjectNode().put("id",r.getString("id"))
                .put("status",r.getString("status")).put("version",r.getLong("version"))
                .put("intent_id",r.getString("intent_id")).put("intent_hash",r.getString("intent_hash"))
                .put("intent_version",r.getLong("intent_version"))
                .put("expires_at",r.getTimestamp("expires_at").toInstant().toString()),
                a.tenant(),cid,after,limit);
    }

    @PostMapping({"/review-requests/{id}/{action:proposals|approvals}",
                  "/cases/{caseId}/{action:dispositions|approvals}"})
    ResponseEntity<ObjectNode> command(@AuthenticationPrincipal Actor a, HttpServletRequest request,
            @PathVariable(required=false) String id, @PathVariable(required=false) String caseId,
            @PathVariable String action) throws IOException {
        String trace = validate(request,false);
        String key = Problems.header(request,"Idempotency-Key");
        if (key == null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        boolean approval = action.equals("approvals");
        String op = approval ? "approvals" : "proposals";
        var body = inputs.body(request,op);
        UUID rid = target(body.path("review_request_id").asText());
        if (id != null && !target(id).equals(rid)) throw new Fault("RESOURCE_NOT_FOUND");
        UUID cid = caseId == null ? null : target(caseId);
        var cmd = new Command(op,rid,body,key,precondition(Problems.header(request,"If-Match"),true),trace);
        Claims.Result result = WalletTx.retry(() -> tx.transact(a,status -> {
            Runnable authorize = () -> require(db.queryForObject("select review_access(?,?,?,?,?)",
                    String.class,a.session(),Timestamp.from(a.validUntil()),rid,cid,approval));
            authorize.run();
            var claim = claims.begin(a,cmd,authorize);
            if (claim.replay() != null) return claim.replay();
            var outcome = db.queryForObject("select * from review_act(?,?,?,?::jsonb,?)", (row,n) -> {
                String code = row.getString("result");
                if (java.util.Set.of("STATE_CONFLICT","REEVALUATION_REQUIRED","VERSION_CONFLICT",
                        "RESOURCE_EXPIRED").contains(code)) return Claims.Result.error(null,code);
                var item = representation(row,n);
                return new Claims.Result(null,200,item.path("version").asLong(),item,null,null,false);
            },rid,approval,cmd.version(),body.toString(),trace);
            return claims.complete(a,claim.key(),outcome);
        }));
        return response(request,claims.reply(result));
    }
}
