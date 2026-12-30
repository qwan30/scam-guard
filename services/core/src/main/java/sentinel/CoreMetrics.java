package sentinel;

import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.LongAdder;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

@Component
final class CoreMetrics implements HandlerInterceptor, WebMvcConfigurer {
    private static final Set<String> METHODS = Set.of("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD");
    private static final double[] BUCKETS = {0.05, 0.1, 0.25, 0.4, 0.75, 1.0, 2.5, 5.0, 10.0};
    private record Key(String method, String route, String status) {}
    private record Value(LongAdder count, LongAdder nanos, LongAdder[] buckets) {
        Value() {
            this(new LongAdder(), new LongAdder(), new LongAdder[BUCKETS.length]);
            for (int i = 0; i < buckets.length; i++) buckets[i] = new LongAdder();
        }

        void record(long duration) {
            count.increment();
            nanos.add(duration);
            double seconds = duration / 1_000_000_000.0;
            for (int i = 0; i < BUCKETS.length; i++) {
                if (seconds <= BUCKETS[i]) buckets[i].increment();
            }
        }
    }

    private final Map<Key, Value> values = new ConcurrentHashMap<>();

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(this);
    }

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        request.setAttribute(CoreMetrics.class.getName(), System.nanoTime());
        return true;
    }

    @Override
    public void afterCompletion(HttpServletRequest request, HttpServletResponse response, Object handler, Exception failure) {
        Object started = request.getAttribute(CoreMetrics.class.getName());
        if (!(started instanceof Long nanos)) return;
        String path = request.getRequestURI();
        String route = path.equals("/actuator/health") ? "health" : path.equals("/actuator/metrics") ? "metrics"
                : path.startsWith("/api/v1/") ? "api" : "other";
        String status = (response.getStatus() / 100) + "xx";
        String method = METHODS.contains(request.getMethod()) ? request.getMethod() : "OTHER";
        Key key = new Key(method, route, status);
        Value value = values.computeIfAbsent(key, ignored -> new Value());
        value.record(System.nanoTime() - nanos);
    }

    String prometheus() {
        StringBuilder text = new StringBuilder()
                .append("# HELP core_requests_total HTTP requests handled by Core\n")
                .append("# TYPE core_requests_total counter\n")
                .append("# HELP core_request_duration_seconds Request duration in seconds\n")
                .append("# TYPE core_request_duration_seconds histogram\n");
        values.entrySet().stream().sorted(Map.Entry.comparingByKey((a, b) ->
                (a.method() + a.route() + a.status()).compareTo(b.method() + b.route() + b.status())))
                .forEach(entry -> {
                    Key key = entry.getKey();
                    Value value = entry.getValue();
                    String labels = "method=\"" + key.method() + "\",route=\"" + key.route()
                            + "\",status_class=\"" + key.status() + "\"";
                    text.append("core_requests_total{").append(labels).append("} ")
                            .append(value.count().sum()).append('\n');
                    text.append("core_request_duration_seconds_sum{").append(labels).append("} ")
                            .append(value.nanos().sum() / 1_000_000_000.0).append('\n');
                    text.append("core_request_duration_seconds_count{").append(labels).append("} ")
                            .append(value.count().sum()).append('\n');
                    for (int i = 0; i < BUCKETS.length; i++) {
                        text.append("core_request_duration_seconds_bucket{").append(labels)
                                .append(",le=\"").append(BUCKETS[i]).append("\"} ")
                                .append(value.buckets()[i].sum()).append('\n');
                    }
                    text.append("core_request_duration_seconds_bucket{").append(labels)
                            .append(",le=\"+Inf\"} ").append(value.count().sum()).append('\n');
                });
        return text.toString();
    }
}
