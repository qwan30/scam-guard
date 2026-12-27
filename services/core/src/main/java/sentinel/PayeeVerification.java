package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.sql.Timestamp;
import java.text.Normalizer;
import java.time.Instant;
import java.util.Locale;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

@Service
final class PayeeVerification {
    private static final String METHOD = "MOCK_DIRECTORY";

    private record Directory(UUID canonical, long epoch, String entered, String registered,
                             boolean available, Instant deadline, UUID generation) {}

    private final WalletTx tx;
    private final Claims claims;
    private final IntentStore intents;
    private final JdbcTemplate db;
    private final ObjectMapper json;

    PayeeVerification(WalletTx tx, Claims claims, IntentStore intents, JdbcTemplate db, ObjectMapper json) {
        this.tx = tx;
        this.claims = claims;
        this.intents = intents;
        this.db = db;
        this.json = json;
    }

    Reply create(Actor actor, Command command) {
        if (!METHOD.equals(command.body().path("method").asText())) throw new Fault("MALFORMED_REQUEST");
        UUID consent = WalletController.target(command.body().path("consent_id").asText());
        return claims.reply(WalletTx.retry(() -> tx.transact(actor, ignored -> {
            var claim = claims.begin(actor, command);
            UUID id = command.target();
            if (!intents.owns(actor, id)) throw new Fault("RESOURCE_NOT_FOUND");
            lock(id,consent,"RESOURCE_NOT_FOUND");
            var intent = intents.current(actor, id);
            var replay = claim.replay();
            if (replay != null) {
                if (replay.error() == null)
                    read(actor, intent, UUID.fromString(replay.body().path("id").asText()),consent);
                else directory(id,consent,"RESOURCE_EXPIRED");
                tx.checkTime();
                return replay;
            }
            Directory d = directory(id,consent,"RESOURCE_NOT_FOUND");
            if (intent.revision() != command.version())
                return claims.complete(actor,claim.key(),Claims.Result.error(id,"VERSION_CONFLICT"));
            if (intent.expired())
                return claims.complete(actor,claim.key(),Claims.Result.error(id,"RESOURCE_EXPIRED"));
            if (intent.terminal())
                return claims.complete(actor,claim.key(),Claims.Result.error(id,"STATE_CONFLICT"));
            String status = compare(d);
            UUID verification = UUID.randomUUID();
            int count = db.update("""
                insert into recipient_verifications(tenant_id,id,intent_id,canonical_key,owner_epoch,
                  method,provider_result,provenance,verified_at,expires_at,consent_id,scope,intent_version)
                select ?,?,?,?,?,? ,?,'MOCK_DIRECTORY',clock_timestamp(),?,?,'PAYEE_CHECK',?
                where clock_timestamp()<?
                """, actor.tenant(),verification,id,d.canonical(),d.epoch(),METHOD,status,
                Timestamp.from(d.deadline()),consent,intent.version(),Timestamp.from(d.deadline()));
            if (count != 1) throw new Fault("RESOURCE_EXPIRED");
            db.update("""
                insert into outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,
                    event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at)
                values (?,'/sentinel/core','recipient_verification',?,1,'recipient_verification.status.v1',1,
                    ?,?,?,?,?::jsonb,clock_timestamp(),clock_timestamp())
                """, actor.tenant(),verification,json.createArrayNode().add(actor.tenant().toString())
                    .add(verification.toString()).toString(),verification,id,command.trace(),
                json.createObjectNode().put("resource_ref",verification.toString()).put("status","RECORDED").toString());
            intents.audit(actor,id,"recipient_verification.created",command.trace());
            return claims.complete(actor, claim.key(), result(intent, verification, status, d.deadline(), 201));
        })));
    }

    Reply get(Actor actor, UUID id, UUID verification) {
        return WalletTx.retry(() -> tx.read(actor, () -> {
            if (!intents.owns(actor, id)) throw new Fault("RESOURCE_NOT_FOUND");
            var grants = db.queryForList("""
                select consent_id from recipient_verifications where tenant_id=? and intent_id=? and id=?
                """,UUID.class,actor.tenant(),id,verification);
            if (grants.isEmpty()) throw new Fault("RESOURCE_NOT_FOUND");
            lock(id,grants.getFirst(),"RESOURCE_EXPIRED");
            Claims.Result found = read(actor, intents.current(actor, id), verification,grants.getFirst());
            tx.checkTime();
            return claims.reply(found);
        }));
    }

    private void lock(UUID id, UUID consent, String missing) {
        if (!db.queryForObject("select wallet_lock_payee(?)",Boolean.class,consent)) throw new Fault(missing);
        tx.lock(id,null);
    }

    private Claims.Result read(Actor actor, IntentStore.Intent intent, UUID id, UUID consent) {
        var rows = db.queryForList("""
            select canonical_key,owner_epoch,provider_result,consent_id,intent_version,expires_at,directory_generation
            from recipient_verifications where tenant_id=? and intent_id=? and id=?
            """, actor.tenant(),intent.id(),id);
        if (rows.isEmpty()) throw new Fault("RESOURCE_NOT_FOUND");
        var row = rows.getFirst();
        var deadline = ((Timestamp)row.get("expires_at")).toInstant();
        if (!consent.equals(row.get("consent_id"))) throw new Fault("RESOURCE_EXPIRED");
        var source = directory(intent.id(), consent, "RESOURCE_EXPIRED");
        if (!source.generation().equals(row.get("directory_generation")) ||
                !row.get("canonical_key").equals(source.canonical()) ||
                (long)row.get("owner_epoch") != source.epoch() ||
                !Long.valueOf(intent.version()).equals(row.get("intent_version")) ||
                !deadline.isAfter(Instant.now()) || !compare(source).equals(row.get("provider_result"))) {
            throw new Fault("RESOURCE_EXPIRED");
        }
        return result(intent, id, (String)row.get("provider_result"), deadline, 200);
    }

    private Directory directory(UUID intent, UUID consent, String missing) {
        var rows = db.query("select * from wallet_payee_current(?,?)", (rs,n) ->
            new Directory(rs.getObject("canonical_id",UUID.class), rs.getLong("owner_epoch"),
                rs.getString("expected_name"), rs.getString("registered_name"), rs.getBoolean("available"),
                rs.getTimestamp("deadline").toInstant(), rs.getObject("generation",UUID.class)), intent, consent);
        if (rows.isEmpty()) throw new Fault(missing);
        return rows.getFirst();
    }

    private Claims.Result result(IntentStore.Intent intent, UUID id, String status, Instant deadline, int code) {
        var body = json.createObjectNode().put("id", id.toString()).put("version", 1)
                .put("status",status).put("method",METHOD).put("expires_at",deadline.toString());
        return new Claims.Result(intent.id(),code,1,body,null,null,false);
    }

    private static String compare(Directory source) {
        if (!source.available()) return "UNAVAILABLE";
        String entered = normalized(source.entered());
        String registered = normalized(source.registered());
        if (entered.equals(registered)) return "MATCH";
        if (fold(entered).equals(fold(registered))) return "CLOSE_MATCH";
        return "NO_MATCH";
    }

    private static String normalized(String value) {
        return Normalizer.normalize(value, Normalizer.Form.NFC).strip()
                .replaceAll("(?U)\\s+", " ").toLowerCase(Locale.ROOT);
    }

    private static String fold(String value) {
        return Normalizer.normalize(value, Normalizer.Form.NFD).replaceAll("\\p{M}+", "").replace('đ','d');
    }
}
