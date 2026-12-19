package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import static sentinel.WalletController.*;

@RestController
@RequestMapping("/api/v1/transfers/{id}/evidence-bindings")
class BindingController {
    private final WalletController inputs;
    private final WalletTx tx;
    private final Claims claims;
    private final JdbcTemplate db;
    private final ObjectMapper json;
    private final IntentStore store;

    BindingController(WalletController inputs, WalletTx tx, Claims claims,
                      JdbcTemplate db, ObjectMapper json, IntentStore store) {
        this.inputs = inputs;
        this.tx = tx;
        this.claims = claims;
        this.db = db;
        this.json = json;
        this.store = store;
    }

    @PostMapping({"","/{bindingId}/revoke"})
    ResponseEntity<ObjectNode> change(@AuthenticationPrincipal Actor actor, HttpServletRequest request,
            @PathVariable String id, @PathVariable(required=false) String bindingId) throws IOException {
        String trace = validate(request,false);
        String key = Problems.header(request,"Idempotency-Key");
        if (key==null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        String op = bindingId==null ? "bind" : "revoke-binding";
        var body = (ObjectNode)inputs.body(request,op);
        UUID bid = bindingId==null ? null : target(bindingId);
        if (bid!=null) body.put("binding_id",bid.toString());
        else {
            target(body.required("consent_id").asText());
            target(body.required("evidence_id").asText());
        }
        var command = new Command(op,target(id),body,key,
                precondition(Problems.header(request,"If-Match"),true),trace);
        var result = WalletTx.retry(() -> tx.transact(actor,status -> {
            var claim = claims.begin(actor,command);
            if (!store.owns(actor,command.target())) throw new Fault("RESOURCE_NOT_FOUND");
            if (claim.replay()!=null) {
                tx.checkTime();
                return claim.replay();
            }
            return claims.complete(actor,claim.key(),execute(command,bid));
        }));
        return response(request,claims.reply(result));
    }

    private Claims.Result execute(Command command, UUID bid) {
        return db.queryForObject("select * from wallet_bind(?,?,?::jsonb,?,?)",(row,n) -> {
            String code = row.getString("result");
            if ("VERSION_CONFLICT".equals(code) || "STATE_CONFLICT".equals(code)
                    || "RESOURCE_EXPIRED".equals(code) || "REEVALUATION_REQUIRED".equals(code))
                return Claims.Result.error(command.target(),code);
            if (!"OK".equals(code)) throw new Fault(code);
            try {
                var body = (ObjectNode)json.readTree(row.getString("representation"));
                return new Claims.Result(command.target(),200,body.required("state_version").asLong(),
                        body,null,null,false);
            } catch (IOException invalid) {
                throw new IllegalStateException(invalid);
            }
        },command.target(),bid,bid==null ? command.body().toString() : "{}",command.version(),command.trace());
    }
}
