package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.Base64;
import java.util.UUID;

@Service
final class WalletReads {
    private static final String ACCOUNTS = """
            select a.id, a.created_at, a.currency, a.version, s.materialized_balance_minor,
                   s.reconciliation_status = 'HEALTHY' and s.as_of_posting_seq = a.ledger_seq
                   and s.materialized_balance_minor >= 0 and s.materialized_balance_minor = (
                       select coalesce(sum(case when e.direction=a.normal_side then e.amount_minor
                                                else -e.amount_minor end),0)
                       from ledger_entries e where e.tenant_id=a.tenant_id and e.account_id=a.id
                         and e.currency=a.currency
                   ) as healthy
            from accounts a left join account_balance_snapshots s on
              (s.tenant_id,s.account_id,s.currency)=(a.tenant_id,a.id,a.currency)
            where a.tenant_id=? and a.owner_id=? and a.account_type='WALLET'
              and (a.created_at,a.id) < (?,?)
            order by a.created_at desc,a.id desc limit ?
            """;
    private static final String TRANSACTIONS = """
            select e.id, e.created_at, e.direction, e.amount_minor, e.currency, e.posting_id, p.posted_at
            from accounts a
            join ledger_entries e on (e.tenant_id,e.account_id)=(a.tenant_id,a.id)
            join ledger_postings p on (p.tenant_id,p.id)=(e.tenant_id,e.posting_id)
            where a.tenant_id=? and a.owner_id=? and a.account_type='WALLET'
              and (e.created_at,e.id) < (?,?)
            order by e.created_at desc,e.id desc limit ?
            """;

    private static final String NOTIFICATIONS = """
            select * from wallet_notifications
            where tenant_id=? and owner=? and (created_at,id) < (?,?)
            order by created_at desc,id desc limit ?
            """;

    private final WalletTx tx;
    private final JdbcTemplate db;
    private final ObjectMapper json;
    private final WalletHash hash;

    WalletReads(WalletTx tx, JdbcTemplate db, ObjectMapper json, WalletHash hash) {
        this.tx = tx;
        this.db = db;
        this.json = json;
        this.hash = hash;
    }

    Reply profile(Actor actor) {
        return tx.read(actor, () -> {
            var profile = json.createObjectNode().put("subject_ref", actor.user().toString());
            profile.putArray("scopes").add("WALLET");
            return representation(profile);
        });
    }

    Reply list(Actor actor, String collection, String cursor, int limit) {
        return tx.read(actor, () -> {
            String query = switch (collection) {
                case "accounts" -> ACCOUNTS;
                case "transactions" -> TRANSACTIONS;
                case "notifications" -> NOTIFICATIONS;
                default -> throw new IllegalArgumentException();
            };
            String scope = "cursor/" + actor.tenant() + "/" + actor.user() + "/" + collection + "/";
            var asOf = db.queryForObject("select clock_timestamp()", Timestamp.class);
            var before = cursor == null ? new Position(asOf, new UUID(-1, -1)) : decode(scope, cursor);
            var rows = db.query(query, (row, index) ->
                            new Item(new Position(row.getTimestamp("created_at"), row.getObject("id", UUID.class)),
                                    switch (collection) {
                                        case "accounts" -> account(row);
                                        case "notifications" -> notification(row);
                                        default -> transaction(row);
                                    }),
                    actor.tenant(), actor.user(), before.created(), before.id(), limit + 1);
            var page = json.createObjectNode().put("as_of", asOf.toInstant().toString());
            var items = page.putArray("items");
            rows.stream().limit(limit).forEach(item -> items.add(item.body()));
            boolean more = rows.size() > limit;
            page.put("has_more", more);
            page.put("next_cursor", more ? encode(scope, rows.get(limit - 1).position()) : null);
            tx.checkTime();
            return representation(page);
        });
    }

    ObjectNode notification(ResultSet row) throws SQLException {
        var item = json.createObjectNode().put("id", row.getString("id"))
                .put("version", row.getLong("version")).put("status", row.getString("status"))
                .put("template_key", row.getString("template_key"));
        var ack = row.getTimestamp("acknowledged_at");
        if (ack != null) item.put("acknowledged_at", ack.toInstant().toString());
        return item;
    }

    private ObjectNode account(ResultSet row) throws SQLException {
        if (!row.getBoolean("healthy")) throw new Fault("LEDGER_RECONCILIATION_REQUIRED");
        return json.createObjectNode()
                .put("account_id", row.getString("id"))
                .put("currency", row.getString("currency"))
                .put("balance_minor", row.getLong("materialized_balance_minor"))
                .put("version", row.getLong("version"));
    }

    private ObjectNode transaction(ResultSet row) throws SQLException {
        return json.createObjectNode()
                .put("receipt_id", row.getString("posting_id"))
                .put("direction", row.getString("direction"))
                .put("amount_minor", row.getLong("amount_minor"))
                .put("currency", row.getString("currency"))
                .put("posted_at", row.getTimestamp("posted_at").toInstant().toString());
    }

    private static Reply representation(ObjectNode body) {
        long tag = 1 + Long.parseLong(WalletHash.digest(body.toString()), 0, 13, 16);
        return new Reply(200, body, tag, null, false);
    }

    record Position(Timestamp created, UUID id) {}
    private record Item(Position position, ObjectNode body) {}

    String encode(String scope, Position position) {
        Instant time = position.created().toInstant();
        byte[] payload = ByteBuffer.allocate(28).putLong(time.getEpochSecond()).putInt(time.getNano())
                .putLong(position.id().getMostSignificantBits()).putLong(position.id().getLeastSignificantBits())
                .array();
        String data = Base64.getUrlEncoder().withoutPadding().encodeToString(payload);
        return data + hash.sign(scope + data);
    }

    Position decode(String scope, String cursor) {
        if (cursor.length() != 102) throw new Fault("MALFORMED_REQUEST");
        String data = cursor.substring(0, 38);
        if (!MessageDigest.isEqual(hash.sign(scope + data).getBytes(StandardCharsets.US_ASCII),
                cursor.substring(38).getBytes(StandardCharsets.US_ASCII))) {
            throw new Fault("MALFORMED_REQUEST");
        }
        var payload = ByteBuffer.wrap(Base64.getUrlDecoder().decode(data));
        return new Position(Timestamp.from(Instant.ofEpochSecond(payload.getLong(), payload.getInt())),
                new UUID(payload.getLong(), payload.getLong()));
    }
}
