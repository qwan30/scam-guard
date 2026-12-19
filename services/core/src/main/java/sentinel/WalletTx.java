package sentinel;

import java.sql.Timestamp;
import java.util.UUID;
import java.util.function.Supplier;
import org.postgresql.util.PSQLException;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.TransactionStatus;
import org.springframework.transaction.support.TransactionTemplate;

@Component
final class WalletTx {
    private final TransactionTemplate template;
    private final JdbcTemplate db;

    WalletTx(TransactionTemplate template, JdbcTemplate db) {
        this.template = template;
        this.db = db;
    }

    <T> T transact(Actor a, java.util.function.Function<TransactionStatus,T> work) {
        return template.execute(status -> {
            db.queryForMap("""
                select set_config('app.tenant_id',?,true),set_config('app.user_id',?,true),
                       set_config('lock_timeout','5s',true),set_config('statement_timeout','10s',true)
                """, a.tenant().toString(), a.user().toString());
            return work.apply(status);
        });
    }

    static Fault sqlError(DataAccessException e) {
        if (e.getMostSpecificCause() instanceof PSQLException pg && pg.getServerErrorMessage()!=null) {
            String code = pg.getServerErrorMessage().getMessage();
            if (code.matches("[A-Z_]+")) return new Fault(code);
        }
        throw e;
    }

    static <T> T retry(Supplier<T> work) {
        for (int i=0;;i++) {
            try {
                return work.get();
            } catch (DataAccessException e) {
                if (e.getMostSpecificCause() instanceof PSQLException pg) {
                    if (i<3 && ("40001".equals(pg.getSQLState()) || "40P01".equals(pg.getSQLState()))) continue;
                    throw sqlError(e);
                }
                throw e;
            }
        }
    }

    void authorize(Actor a) {
        String result = db.queryForObject("select wallet_authorize(?,?)", String.class,
                a.session(), Timestamp.from(a.validUntil()));
        if (!"OK".equals(result)) throw new Fault(result);
    }

    void lock(UUID id, UUID recipient) {
        db.queryForMap("select wallet_lock_plan(?,?)", id, recipient);
        checkTime();
    }

    void checkTime() {
        if (!db.queryForObject("select clock_timestamp()<current_setting('app.valid_until')::timestamptz", Boolean.class))
            throw new Fault("AUTHENTICATION_REQUIRED");
    }

    <T> T read(Actor actor, Supplier<T> work) {
        return transact(actor, status -> {
            authorize(actor);
            return work.get();
        });
    }
}
