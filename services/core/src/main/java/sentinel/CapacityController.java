package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.sql.Timestamp;
import java.time.DateTimeException;
import java.time.OffsetDateTime;
import java.time.temporal.ChronoUnit;
import java.util.Set;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
class CapacityController {
    private final WalletTx tx;
    private final JdbcTemplate db;
    private final ObjectMapper json;

    CapacityController(WalletTx tx, JdbcTemplate db, ObjectMapper json) {
        this.tx = tx;
        this.db = db;
        this.json = json;
    }

    @GetMapping("/api/v1/investigate/capacity")
    ResponseEntity<ObjectNode> capacity(@AuthenticationPrincipal Actor actor, HttpServletRequest request)
            throws IOException {
        WalletController.validate(request,Set.of("as_of","status"));
        String filter = request.getParameter("status");
        if (filter != null && !Set.of("OPEN","PROPOSED").contains(filter)) throw new Fault("MALFORMED_REQUEST");
        Timestamp cutoff = parse(request.getParameter("as_of"));
        return WalletController.response(request,tx.transact(actor,status -> {
            String code = db.queryForObject("select case_authorize(?,?)",String.class,
                    actor.session(),Timestamp.from(actor.validUntil()));
            if (!"OK".equals(code)) throw new Fault(code);
            var now = db.queryForObject("select clock_timestamp()",Timestamp.class);
            if (cutoff != null && cutoff.after(now)) throw new Fault("MALFORMED_REQUEST");
            var result = db.queryForObject("select * from review_capacity(?,?)",(row,n) ->
                    json.createObjectNode().put("as_of",row.getTimestamp("observed").toInstant().toString())
                        .put("available_slots",row.getLong("slots")).put("pending",row.getLong("waiting")),
                    cutoff == null ? now : cutoff,filter);
            tx.checkTime();
            return new Reply(200,result,1,null,false);
        }));
    }

    private static Timestamp parse(String value) {
        if (value == null) return null;
        try {
            if (!value.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]{1,9})?Z"))
                throw new Fault("MALFORMED_REQUEST");
            return Timestamp.from(OffsetDateTime.parse(value).toInstant().truncatedTo(ChronoUnit.MICROS));
        } catch (DateTimeException malformed) {
            throw new Fault("MALFORMED_REQUEST");
        }
    }
}
