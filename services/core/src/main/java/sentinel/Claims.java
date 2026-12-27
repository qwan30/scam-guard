package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

@Component
final class Claims {
    record Key(String scope, String digest, String request, UUID target, long fence) {}
    record Result(UUID transfer, int status, long version, ObjectNode body, String error, String context, boolean replayed) {
        static Result error(UUID transfer, String code) {
            return error(transfer,code,0);
        }
        static Result error(UUID transfer, String code, long version) {
            int status = switch (code) {
                case "RESOURCE_EXPIRED", "IDEMPOTENCY_REPLAY_EXPIRED" -> 410;
                case "VERSION_CONFLICT" -> 412;
                case "INVALID_AMOUNT","INVALID_RECIPIENT","INSUFFICIENT_FUNDS",
                     "INSUFFICIENT_FUNDS_AFTER_REVIEW","CONTROL_INCOMPLETE" -> 422;
                default -> 409;
            };
            return new Result(transfer, status, version, null, code, null, false);
        }
    }

    private final JdbcTemplate db;
    private final WalletHash hash;
    private final WalletTx tx;
    private final ObjectMapper json;

    Claims(JdbcTemplate db, WalletHash hash, WalletTx tx, ObjectMapper json) {
        this.db = db;
        this.hash = hash;
        this.tx = tx;
        this.json = json;
    }

    Reply reply(Result result) {
        if (result.error != null) throw new Fault(result.error, result.transfer, result.replayed);
        String nonce = result.context == null ? null : hash.sign(result.context);
        return new Reply(result.status, result.body, result.version, nonce, result.replayed);
    }

    record Claim(Key key, Result replay) {}

    Claim begin(Actor a, Command c) {
        return begin(a, c, () -> tx.authorize(a));
    }

    Claim begin(Actor a, Command c, Runnable authorize) {
        String scope = WalletHash.method(c) + " " + WalletHash.route(c) + " " + (c.target() == null ? "-" : c.target());
        String prefix = a.tenant() + "/" + a.user() + "/" + scope + "/";
        String digest = hash.sign("key/" + prefix + c.key());
        String request = hash.fingerprint(c);
        String ref = c.operation().equals("create") ? c.body().get("client_reference").textValue() : null;
        String canonical = ref == null ? digest : hash.sign("reference/" + prefix + ref);
        db.update("""
            insert into wallet_keys(tenant_id,principal_id,operation_scope,key_digest,request_hash,claim_digest)
            values (?,?,?,?,?,?) on conflict do nothing
            """, a.tenant(), a.user(), scope, digest, request, canonical);
        if (!db.queryForObject("""
            select request_hash=? and claim_digest=? from wallet_keys
            where tenant_id=? and principal_id=? and operation_scope=? and key_digest=?
            """, Boolean.class, request, canonical, a.tenant(), a.user(), scope, digest)) {
            authorize.run();
            throw new Fault("IDEMPOTENCY_CONFLICT");
        }
        UUID target = c.target() == null ? UUID.randomUUID() : c.target();
        int fresh = db.update("""
            insert into idempotency_keys(tenant_id,principal_id,operation_scope,key_digest,
               request_hash,state,client_reference,replay_until,lease_until,fence_token,wallet_target)
            values (?,?,?,?,?,'IN_PROGRESS',?,clock_timestamp()+interval '168 hours',
                    clock_timestamp()+interval '30 seconds',1,?) on conflict do nothing
            """, a.tenant(), a.user(), scope, canonical, request, ref, target);
        var row = lock(a, scope, canonical);
        authorize.run();
        UUID id = (UUID)row.get("wallet_target");
        if (!request.equals(row.get("request_hash")))
            return new Claim(null, Result.error(null, "CLIENT_REFERENCE_CONFLICT"));
        if ("DONE".equals(row.get("state"))) {
            if (Boolean.TRUE.equals(row.get("expired"))) {
                UUID original = db.queryForObject("""
                    select transfer_id from wallet_results where tenant_id=? and id=? and principal_id=?
                    """, UUID.class, a.tenant(), row.get("response_ref"), a.user());
                throw new Fault("IDEMPOTENCY_REPLAY_EXPIRED", original);
            }
            return new Claim(null, replay(a, (UUID)row.get("response_ref"), (int)row.get("status")));
        }
        long fence = (long)row.get("fence_token");
        if (fresh == 0) {
            if (Boolean.TRUE.equals(row.get("live"))) {
                return new Claim(null, new Result(id,409,0,null,"OPERATION_IN_PROGRESS",null,false));
            }
            db.update("""
                update idempotency_keys set lease_until=clock_timestamp()+interval '30 seconds',
                    updated_at=clock_timestamp(),fence_token=fence_token+1
                where tenant_id=? and principal_id=? and operation_scope=? and key_digest=?
                """, a.tenant(), a.user(), scope, canonical);
            ++fence;
        }
        return new Claim(new Key(scope,canonical,request,id,fence),null);
    }

    private java.util.Map<String,Object> lock(Actor a, String scope, String digest) {
        return db.queryForMap("""
            select *, response_status::int as status, replay_until<=clock_timestamp() expired,
                lease_until>clock_timestamp() live from idempotency_keys
            where tenant_id=? and principal_id=? and operation_scope=? and key_digest=? for update
            """, a.tenant(), a.user(), scope, digest);
    }

    void resume(Actor a, Key key) {
        var row = lock(a, key.scope, key.digest);
        tx.authorize(a);
        if (!"IN_PROGRESS".equals(row.get("state")) || !Boolean.TRUE.equals(row.get("live"))
                || key.fence != (long)row.get("fence_token"))
            throw new Fault("OPERATION_IN_PROGRESS", key.target);
    }

    private Result replay(Actor a, UUID ref, int status) {
        return db.queryForObject("""
            select * from wallet_results where tenant_id=? and id=? and principal_id=?
            """, (rs,n) -> {
                String data = rs.getString("response");
                try {
                    return new Result(rs.getObject("transfer_id",UUID.class),status,rs.getLong("version"),
                        data == null ? null : (ObjectNode)json.readTree(data),rs.getString("error_code"),
                        rs.getString("nonce_context"),true);
                } catch (java.io.IOException e) {
                    throw new IllegalStateException(e);
                }
            }, a.tenant(), ref, a.user());
    }

    Result complete(Actor a, Key key, Result result) {
        tx.checkTime();
        UUID ref = UUID.randomUUID();
        db.update("""
            insert into wallet_results(tenant_id,id,principal_id,transfer_id,response,error_code,nonce_context,version)
            values (?,?,?,?,?::jsonb,?,?,?)
            """, a.tenant(), ref, a.user(), result.transfer, result.body == null ? null : result.body.toString(),
                result.error, result.context, result.version);
        int done = db.update("""
            update idempotency_keys set state='DONE',response_ref=?,response_status=?,lease_until=null,
                completed_at=clock_timestamp(),updated_at=clock_timestamp()
            where tenant_id=? and principal_id=? and operation_scope=? and key_digest=?
                and fence_token=? and state='IN_PROGRESS' and lease_until>clock_timestamp()
            """, ref, result.status, a.tenant(), a.user(), key.scope, key.digest, key.fence);
        if (done!=1) throw new Fault("OPERATION_IN_PROGRESS",key.target);
        return result;
    }
}
