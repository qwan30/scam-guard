package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.sql.Timestamp;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

@RestController
class DecisionController {
    private final WalletTx tx;
    private final JdbcTemplate db;
    private final ObjectMapper json;

    DecisionController(WalletTx tx, JdbcTemplate db, ObjectMapper json) {
        this.tx = tx;
        this.db = db;
        this.json = json;
    }

    @GetMapping("/api/v1/risk/decisions/{id}")
    ResponseEntity<ObjectNode> decision(@AuthenticationPrincipal Actor actor, HttpServletRequest request,
                                        @PathVariable String id) throws IOException {
        String trace = WalletController.validate(request,false);
        var decision = WalletController.target(id);
        return WalletController.response(request, tx.transact(actor, status -> {
            var row = db.queryForMap("select result,body::text as envelope from assigned_decision(?,?,?,?)",
                    actor.session(), Timestamp.from(actor.validUntil()), decision, trace);
            String result = (String)row.get("result");
            if (!"OK".equals(result)) throw new Fault(result);
            tx.checkTime();
            try {
                return new Reply(200,(ObjectNode)json.readTree((String)row.get("envelope")),1,null,false);
            } catch (IOException invalid) {
                throw new IllegalStateException(invalid);
            }
        }));
    }
}
