package sentinel;

import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
class MetricsController {
    private final CoreMetrics metrics;

    MetricsController(CoreMetrics metrics) {
        this.metrics = metrics;
    }

    @GetMapping(value = "/actuator/metrics", produces = "text/plain; version=0.0.4")
    ResponseEntity<String> metrics() {
        return ResponseEntity.ok().contentType(MediaType.parseMediaType("text/plain; version=0.0.4"))
                .body(metrics.prometheus());
    }
}
