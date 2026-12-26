package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.sql.Timestamp;
import java.util.HashSet;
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
@RequestMapping("/api/v1/incidents")
class IncidentController {
    private final WalletController inputs;
    private final WalletReads cursors;
    private final WalletTx tx;
    private final Claims claims;
    private final JdbcTemplate db;
    private final ObjectMapper json;

    IncidentController(WalletController inputs, WalletReads cursors, WalletTx tx, Claims claims,
                       JdbcTemplate db, ObjectMapper json) {
        this.inputs = inputs;
        this.cursors = cursors;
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
        var body = inputs.body(request,"incident-submit");
        var seen = new HashSet<UUID>();
        for (var transfer : body.required("transfer_ids")) {
            if (!seen.add(target(transfer.asText()))) throw new Fault("MALFORMED_REQUEST");
        }
        var cmd = new Command("incident-submit",null,body,key,null,trace);
        var result = WalletTx.retry(() -> tx.read(a,() -> {
            var claim = claims.begin(a,cmd);
            if (claim.replay() != null) return claim.replay();
            UUID id = claim.key().target();
            var code = db.queryForObject("select wallet_incident_submit(?,?::jsonb,?)",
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
        var rows = db.query("select status,version from wallet_incidents where tenant_id=? and owner=? and id=?",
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

    @GetMapping("/{id}/timeline")
    ResponseEntity<ObjectNode> timeline(@AuthenticationPrincipal Actor a, @PathVariable String id,
                                        HttpServletRequest request) throws IOException {
        validate(request,true);
        UUID incident = target(id);
        var count = request.getParameter("limit");
        if (count != null && !count.matches("[1-9][0-9]?|100")) throw new Fault("MALFORMED_REQUEST");
        int limit = count == null ? 25 : Integer.parseInt(count);
        var cursor = request.getParameter("cursor");
        String scope = "incident/" + a.tenant() + "/" + a.user() + "/" + incident + "/";
        return response(request,tx.read(a,() -> {
            long current = detail(a,incident).path("version").asLong();
            var position = cursor == null ? new WalletReads.Position(
                    db.queryForObject("select clock_timestamp()",Timestamp.class),new UUID(current,current+1))
                    : cursors.decode(scope,cursor);
            long snapshot = position.id().getMostSignificantBits();
            long before = position.id().getLeastSignificantBits();
            record Event(long version, ObjectNode value) {}
            var rows = db.query("""
                    select version,status,at from wallet_incident_timeline
                    where tenant_id=? and owner=? and incident_id=? and version<?
                    order by version desc limit ?
                    """, (r,n) -> new Event(r.getLong("version"),json.createObjectNode()
                            .put("status",r.getString("status")).put("at",r.getTimestamp("at").toInstant().toString())),
                    a.tenant(),a.user(),incident,before,limit+1);
            var page = json.createObjectNode().put("as_of",position.created().toInstant().toString());
            var events = page.putArray("items");
            rows.stream().limit(limit).forEach(event -> events.add(event.value()));
            boolean more = rows.size()>limit;
            page.put("has_more",more).put("next_cursor",more ? cursors.encode(scope,
                    new WalletReads.Position(position.created(),new UUID(snapshot,rows.get(limit-1).version()))) : null);
            tx.checkTime();
            return new Reply(200,page,snapshot,null,false);
        }));
    }
}
