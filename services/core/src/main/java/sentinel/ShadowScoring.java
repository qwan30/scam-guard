package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Types;
import java.util.Map;
import java.util.UUID;

final class ShadowScoring {
    private static final ObjectMapper JSON = new ObjectMapper();

    static void run(Map<String,String> env) throws IOException, SQLException {
        var tenant = UUID.fromString(env.get("SHADOW_TENANT"));
        var file = Path.of(env.get("SHADOW_MODEL"));
        byte[] bytes;
        try (var stream = Files.newInputStream(file)) {
            bytes = stream.readNBytes(4_194_305);
        }
        var model = RiskCandidate.load(bytes,env.get("SHADOW_DIGEST"));
        try (var conn = DriverManager.getConnection(env.get("SHADOW_DATABASE_URL"),
                "sg_shadow_" + tenant,env.get("SHADOW_PASSWORD"))) {
            conn.setAutoCommit(false);
            int count = batch(conn,tenant,model);
            conn.commit();
            System.out.println("Shadow " + model.name() + " stored " + count);
        }
    }

    static int batch(Connection conn, UUID tenant, RiskCandidate model) throws SQLException, IOException {
        try (var fetch = conn.prepareStatement("select * from pending_shadow(?,?::sha256_hex)");
             var save = conn.prepareStatement("select save_shadow(?,?,?::sha256_hex,?,?,?)")) {
            fetch.setQueryTimeout(5);
            save.setQueryTimeout(2);
            fetch.setObject(1,tenant);
            fetch.setString(2,model.digest());
            int count = 0;
            try (var result = fetch.executeQuery()) {
                while (result.next()) {
                    save.setObject(1,tenant);
                    save.setObject(2,result.getObject("snapshot_id",UUID.class));
                    save.setString(3,model.digest());
                    save.setString(4,model.name());
                    save.setNull(5,Types.DOUBLE);
                    String status = "MISSING_DEVICE";
                    if (!result.getBoolean("device_missing")) {
                        try {
                            var vector = JSON.readValue(result.getString("features"),long[].class);
                            save.setDouble(5,model.predict(vector));
                            status = "SCORED";
                        } catch (IllegalArgumentException | com.fasterxml.jackson.core.JsonProcessingException invalid) {
                            status = "INVALID_FEATURES";
                        }
                    }
                    save.setString(6,status);
                    try (var stored = save.executeQuery()) {
                        if (stored.next() && stored.getBoolean(1)) count++;
                    }
                }
            }
            return count;
        }
    }
}
