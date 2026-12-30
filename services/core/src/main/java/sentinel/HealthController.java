package sentinel;

import java.util.Map;
import org.springframework.dao.DataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
class HealthController {
    private final JdbcTemplate db;

    HealthController(JdbcTemplate db) {
        this.db = db;
    }

    @GetMapping("/actuator/health")
    ResponseEntity<Map<String, Object>> health() {
        try {
            db.queryForObject("select 1", Integer.class);
            return ResponseEntity.ok(Map.of("status", "UP", "checks", Map.of("database", "UP")));
        } catch (DataAccessException failure) {
            return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                    .body(Map.of("status", "DOWN", "checks", Map.of("database", "DOWN")));
        }
    }
}
