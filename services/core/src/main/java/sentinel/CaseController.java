package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.stream.Collectors;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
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
@RequestMapping("/api/v1/cases")
class CaseController {
    private final WalletController inputs;
    private final WalletTx tx;
    private final Claims claims;
    private final WalletReads cursors;
    private final JdbcTemplate db;
    private final ObjectMapper json;

    CaseController(WalletController inputs, WalletTx tx, Claims claims, WalletReads cursors,
                   JdbcTemplate db, ObjectMapper json) {
        this.inputs = inputs;
        this.tx = tx;
        this.claims = claims;
        this.cursors = cursors;
        this.db = db;
        this.json = json;
    }

    private void authorize(Actor actor) {
        String result = db.queryForObject("select case_authorize(?,?)", String.class,
                actor.session(), Timestamp.from(actor.validUntil()));
        if (!"OK".equals(result)) throw new Fault(result);
    }

    @GetMapping({"", "/{id}/intents"})
    ResponseEntity<ObjectNode> list(@AuthenticationPrincipal Actor actor, HttpServletRequest request,
                                    @PathVariable(required=false) String id) throws IOException {
        validate(request, true);
        String count = request.getParameter("limit");
        if (count != null && !count.matches("[1-9][0-9]?|100")) throw new Fault("MALFORMED_REQUEST");
        int limit = count == null ? 25 : Integer.parseInt(count);
        UUID cid = id == null ? null : target(id);
        String cursor = request.getParameter("cursor");
        return response(request, tx.transact(actor, status -> {
            authorize(actor);
            if (cid != null) visible(actor, cid, true, false);
            String scope = "cases/" + actor.tenant() + "/" + actor.user() + "/" + cid + "/";
            var start = cursor == null ? new WalletReads.Position(Timestamp.from(java.time.Instant.EPOCH),
                    new UUID(0,0)) : cursors.decode(scope, cursor);
            var page = json.createObjectNode().put("as_of",
                    db.queryForObject("select clock_timestamp()", Timestamp.class).toInstant().toString());
            var rows = db.query(cid == null ? """
                    select *,sla_due_at as position from cases where tenant_id=?
                    and (assignee=? or (assignee is null and status in ('OPEN','REOPENED')))
                    and (sla_due_at,id)>(?,?) order by sla_due_at,id limit ? for share
                    """ : """
                    select *,linked_at as position from case_intents where tenant_id=? and case_id=?
                    and (linked_at,id)>(?,?) order by linked_at,id limit ?
                    """, (r,n) -> new Item(new WalletReads.Position(r.getTimestamp("position"),
                            r.getObject("id",UUID.class)), cid == null ? resource(r) : link(r)),
                    actor.tenant(), cid == null ? actor.user() : cid, start.created(), start.id(), limit+1);
            var items = page.putArray("items");
            var returned = rows.stream().limit(limit).map(Item::body).toList();
            if (cid == null) histories(actor, returned);
            returned.forEach(items::add);
            page.put("has_more", rows.size()>limit);
            page.put("next_cursor", rows.size()>limit ? cursors.encode(scope,rows.get(limit-1).position()) : null);
            tx.checkTime();
            return new Reply(200,page,1,null,false);
        }));
    }

    private record Item(WalletReads.Position position, ObjectNode body) {}

    private ObjectNode link(ResultSet r) throws SQLException {
        return json.createObjectNode().put("intent_id",r.getString("intent_id")).put("role",r.getString("role"))
                .put("linked_at",r.getTimestamp("linked_at").toInstant().toString()).put("active",r.getBoolean("active"))
                .put("resolution",java.util.Objects.requireNonNullElse(r.getString("intent_resolution"),"PENDING"));
    }

    private ObjectNode resource(ResultSet r) throws SQLException {
        var body = json.createObjectNode().put("id",r.getString("id")).put("version",r.getLong("version"))
                .put("status",r.getString("status"));
        if (r.getString("assignee") != null) body.put("assignee_id",r.getString("assignee"));
        var timeline = body.putArray("timeline");
        timeline.addObject().put("status","OPEN").put("at",r.getTimestamp("created_at").toInstant().toString());
        return body;
    }

    private void histories(Actor actor, List<ObjectNode> cases) {
        var updated = cases.stream().filter(body -> body.path("version").asLong() > 1)
                .collect(Collectors.toMap(body -> UUID.fromString(body.path("id").asText()),
                        body -> body.withArray("timeline")));
        if (updated.isEmpty()) return;
        new NamedParameterJdbcTemplate(db).query("""
                select case_id,action,coalesce(approved_at,requested_at) as occurred_at from case_actions
                where tenant_id=:tenant and case_id in (:ids)
                order by case_id,revision,id
                """, Map.of("tenant",actor.tenant(),"ids",updated.keySet()), row -> {
            updated.get(row.getObject("case_id",UUID.class)).addObject().put("status",row.getString("action"))
                    .put("at",row.getTimestamp("occurred_at").toInstant().toString());
        });
    }

    private ObjectNode visible(Actor a, UUID id, boolean assigned, boolean write) {
        var rows = db.query("""
                select * from cases where tenant_id=? and id=? and
                (assignee=? or (? and assignee is null and status in ('OPEN','REOPENED')))
                """ + (write ? " for update" : " for share"), (r,n) -> resource(r),
                a.tenant(),id,a.user(),!assigned);
        if (rows.isEmpty()) throw new Fault("RESOURCE_NOT_FOUND");
        return rows.get(0);
    }

    @GetMapping("/{id}")
    ResponseEntity<ObjectNode> detail(@AuthenticationPrincipal Actor actor, HttpServletRequest request,
                                      @PathVariable String id) throws IOException {
        validate(request,false);
        return response(request,tx.transact(actor,status -> {
            authorize(actor);
            var body = visible(actor,target(id),false,false);
            histories(actor,List.of(body));
            tx.checkTime();
            return new Reply(200,body,body.path("version").asLong(),null,false);
        }));
    }

    @PostMapping("/{id}/assign")
    ResponseEntity<ObjectNode> assign(@AuthenticationPrincipal Actor actor, HttpServletRequest request,
                                      @PathVariable String id) throws IOException {
        String trace = validate(request,false);
        String key = Problems.header(request,"Idempotency-Key");
        if (key == null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        var cmd = new Command("assign",target(id),inputs.body(request,"assign"),key,
                precondition(Problems.header(request,"If-Match"),true),trace);
        UUID recipient = target(cmd.body().path("assignee_id").asText());
        Claims.Result result = tx.transact(actor,status -> {
            authorize(actor);
            var current = visible(actor,cmd.target(),false,true);
            var claim = claims.begin(actor,cmd,tx::checkTime);
            if (claim.replay() != null) return claim.replay();
            if (current.path("version").asLong()==cmd.version() && db.queryForObject("""
                    select exists(select from review_requests where tenant_id=? and case_id=?
                        and status='PROPOSED' and expires_at>clock_timestamp())
                    or exists(select from review_grants where tenant_id=? and case_id=?
                        and status='ISSUED' and expires_at>clock_timestamp())
                    """,Boolean.class,actor.tenant(),cmd.target(),actor.tenant(),cmd.target()))
                return claims.complete(actor,claim.key(),Claims.Result.error(null,"STATE_CONFLICT"));
            String code = db.queryForObject("select case_assign(?,?,?,?)",String.class,
                    cmd.target(),recipient,cmd.version(),trace);
            if ("VERSION_CONFLICT".equals(code) || "STATE_CONFLICT".equals(code))
                return claims.complete(actor,claim.key(),Claims.Result.error(null,code));
            if (!"OK".equals(code)) throw new Fault(code);
            var body = db.queryForObject("select * from cases where tenant_id=? and id=?",
                    (r,n) -> resource(r),actor.tenant(),cmd.target());
            histories(actor,List.of(body));
            return claims.complete(actor,claim.key(),new Claims.Result(null,200,body.path("version").asLong(),
                    body,null,null,false));
        });
        return response(request,claims.reply(result));
    }
}
