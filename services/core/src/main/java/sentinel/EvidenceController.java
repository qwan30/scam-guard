package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.nio.file.Files;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;
import static sentinel.WalletController.*;

@RestController
class EvidenceController {
    private final WalletController inputs;
    private final WalletTx tx;
    private final Claims claims;
    private final JdbcTemplate db;
    private final ObjectMapper json;
    private final Quarantine storage;

    EvidenceController(WalletController inputs, WalletTx tx, Claims claims, JdbcTemplate db,
                       ObjectMapper json, Quarantine storage) {
        this.inputs = inputs;
        this.tx = tx;
        this.claims = claims;
        this.db = db;
        this.json = json;
        this.storage = storage;
    }

    @GetMapping("/api/v1/evidence/{id}")
    ResponseEntity<ObjectNode> get(@AuthenticationPrincipal Actor actor, HttpServletRequest request,
                                   @PathVariable String id) throws IOException {
        validate(request,false);
        var body = lookup(actor,target(id),"read");
        return response(request,new Reply(200,body,body.required("version").asLong(),null,false));
    }

    private ObjectNode lookup(Actor actor, UUID id, String op) {
        return tx.read(actor,() -> {
            var data = execute(id,op,null);
            tx.checkTime();
            return data;
        });
    }

    @PutMapping("/object-upload/{id}/{signature}")
    ResponseEntity<Void> put(@AuthenticationPrincipal Actor actor, HttpServletRequest request,
                             @PathVariable String id, @PathVariable String signature) throws IOException {
        storage.requireStorage(request);
        validate(request,false);
        var eid = target(id);
        record Reservation(ObjectNode metadata, java.nio.file.Path file) {}
        var reservation = tx.read(actor,() -> {
            var current = execute(eid,"inspect",null);
            tx.checkTime();
            return new Reservation(current,storage.reserve(request,actor,current,signature));
        });
        var metadata = reservation.metadata();
        var attempt = json.createObjectNode();
        var staged = reservation.file();
        try {
            storage.stage(request,metadata,staged);
            tx.read(actor,() -> {
                var stored = execute(eid,"store",new Command("store",eid,json.createObjectNode(),null,null,Problems.trace(request)));
                tx.checkTime();
                attempt.set("object_key",stored.required("object_key"));
                storage.publish(actor,stored,staged);
                return null;
            });
        } catch (RuntimeException failure) {
            if (attempt.has("object_key")) {
                var probe = new Command("reconcile",eid,attempt,null,null,Problems.trace(request));
                boolean published = tx.read(actor,() -> execute(eid,"reconcile",probe).required("published").asBoolean(true));
                if (!published) storage.discard(actor,metadata.set("object_key",attempt.required("object_key")));
            }
            throw failure;
        } finally {
            Files.deleteIfExists(staged);
        }
        return ResponseEntity.noContent().header("Cache-Control","no-store").build();
    }

    @PostMapping({"/api/v1/evidence/uploads","/api/v1/evidence/{id}/complete"})
    ResponseEntity<ObjectNode> change(@AuthenticationPrincipal Actor actor, HttpServletRequest request,
                                      @PathVariable(required=false) String id) throws IOException {
        storage.requireStorage(request);
        String trace = validate(request,false);
        String key = Problems.header(request,"Idempotency-Key");
        if (key == null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        String op = id == null ? "upload" : "complete";
        var cmd = new Command(op,id == null ? null : target(id),inputs.body(request,op),key,
                precondition(Problems.header(request,"If-Match"),id != null),trace);
        var result = WalletTx.retry(() -> tx.transact(actor,status -> {
            var claim = claims.begin(actor,cmd);
            if (claim.replay()!=null) {
                var replay = claim.replay();
                if (replay.body()==null) {
                    if (cmd.target()!=null) execute(cmd.target(),"read",null);
                    tx.checkTime();
                    return replay;
                }
                var current = execute(target(replay.body().required("id").asText()),id==null ? "replay" : "read",null);
                tx.checkTime();
                return id==null ? capability(actor,current,true) : replay;
            }
            UUID eid = claim.key().target();
            ObjectNode data;
            try {
                if (id!=null) storage.verify(actor,execute(eid,"verify",null));
                data = execute(eid,op,cmd);
            } catch (Fault fault) {
                if (id==null || !java.util.Set.of("VERSION_CONFLICT","STATE_CONFLICT","RESOURCE_EXPIRED").contains(fault.code()))
                    throw fault;
                return claims.complete(actor,claim.key(),Claims.Result.error(null,fault.code()));
            }
            var safe = data.deepCopy();
            safe.remove(java.util.List.of("consent_id","media_type","size_bytes","sha256"));
            var recorded = claims.complete(actor,claim.key(),new Claims.Result(null,id==null ? 201 : 202,
                    safe.required("version").asLong(),safe,null,null,false));
            return id==null ? capability(actor,data,false) : recorded;
        }));
        return response(request,claims.reply(result));
    }

    private Claims.Result capability(Actor actor, ObjectNode metadata, boolean replay) {
        var body = metadata.deepCopy().retain("id","version","status","expires_at");
        body.put("upload_url",storage.url(actor,metadata));
        return new Claims.Result(null,201,body.required("version").asLong(),body,null,null,replay);
    }

    private ObjectNode execute(UUID id, String op, Command cmd) {
        return db.queryForObject("select * from wallet_evidence(?,?,?::jsonb,?,?)",(rs,n) -> {
            String code = rs.getString("result");
            if (!"OK".equals(code)) throw new Fault(code);
            try {
                return (ObjectNode)json.readTree(rs.getString("representation"));
            } catch (IOException invalid) {
                throw new IllegalStateException(invalid);
            }
        },id,op,cmd==null ? null : cmd.body().toString(),cmd==null ? null : cmd.version(),
                cmd==null ? null : cmd.trace());
    }
}
