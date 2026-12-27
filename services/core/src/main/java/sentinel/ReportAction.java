package sentinel;

import java.nio.charset.StandardCharsets;
import java.sql.Timestamp;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.transaction.support.TransactionTemplate;

final class ReportAction {
    static int run(String[] args) {
        String outcome;
        try {
            if (args.length < 5 || args.length > 6) throw new IllegalArgumentException();
            var verb = args[1];
            var resource = uuid(args[2]);
            var version = Long.parseLong(args[3]);
            var reason = args[4];
            var source = args.length == 6 ? uuid(args[5]) : null;
            if (version < 1 || version > 9007199254740990L || !reason.matches("[A-Z_]{1,40}"))
                throw new IllegalArgumentException();
            boolean tag = verb.equals("verify-tag");
            if (tag && (source != null || !reason.equals("CORROBORATED"))) throw new IllegalArgumentException();
            if (!tag && !verb.matches("triage|verify|reject|inconclusive|revoke")) throw new IllegalArgumentException();
            var bytes = System.in.readNBytes(8193);
            if (bytes.length > 8192) throw new IllegalArgumentException();
            var jwt = new SecurityConfig().walletDecoder(System.getenv("WALLET_JWT_KEY"))
                .decode(new String(bytes, StandardCharsets.US_ASCII).strip());
            var actor = SecurityConfig.actor(jwt);
            var ds = new DriverManagerDataSource(System.getenv("WALLET_DATABASE_URL"),
                System.getenv("WALLET_DATABASE_USER"), System.getenv("WALLET_DATABASE_PASSWORD"));
            var db = new JdbcTemplate(ds);
            var tx = new WalletTx(new TransactionTemplate(new DataSourceTransactionManager(ds)), db);
            var trace = UUID.randomUUID().toString().replace("-", "");
            var expiry = Timestamp.from(actor.validUntil());
            outcome = WalletTx.retry(() -> tx.transact(actor, status -> {
                var result = tag
                    ? db.queryForObject("select tag_verify(?,?,?,?,?)", String.class,
                        actor.session(), expiry, resource, version, trace)
                    : db.queryForObject("select report_act(?,?,?,?,?,?,?,?)", String.class,
                        actor.session(), expiry, resource, verb, version, source, reason, trace);
                if ("OK".equals(result)) tx.checkTime();
                else status.setRollbackOnly();
                return result;
            }));
        } catch (org.springframework.security.oauth2.jwt.JwtException |
                 org.springframework.security.oauth2.server.resource.InvalidBearerTokenException denied) {
            outcome = "AUTHENTICATION_REQUIRED";
        } catch (Fault fault) {
            outcome = "AUTHENTICATION_REQUIRED".equals(fault.code()) ? fault.code() : "OPERATIONAL_FAILURE";
        } catch (IllegalArgumentException invalid) {
            outcome = "MALFORMED_REQUEST";
        } catch (Exception failure) {
            outcome = "OPERATIONAL_FAILURE";
        }
        System.out.println(outcome);
        return "OK".equals(outcome) ? 0 : 1;
    }

    private static UUID uuid(String value) {
        var parsed = UUID.fromString(value);
        if (!parsed.toString().equalsIgnoreCase(value)) throw new IllegalArgumentException();
        return parsed;
    }
}
