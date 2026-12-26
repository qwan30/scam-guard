package sentinel;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.core.io.ClassPathResource;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.dao.TransientDataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.transaction.CannotCreateTransactionException;
import org.springframework.transaction.TransactionSystemException;
import org.springframework.web.ErrorResponse;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

import java.io.IOException;
import java.util.Collections;
import java.util.Locale;
import java.util.UUID;

@RestControllerAdvice
class Problems {
    static final String ID = "[a-zA-Z0-9_-]{1,128}";
    static final String REQUEST = "X-Request-ID";
    private static final String TRACE = "00-(?!0{32})[0-9a-f]{32}-(?!0{16})[0-9a-f]{16}-[0-9a-f]{2}";
    private final ObjectMapper json;
    private final JsonNode catalog;

    Problems(ObjectMapper json) throws IOException {
        this.json = json;
        try (var file = new ClassPathResource("contracts/openapi/error-codes.json").getInputStream()) {
            catalog = json.readTree(file);
        }
    }

    static String header(HttpServletRequest request, String name) {
        var values = Collections.list(request.getHeaders(name));
        if (values.size() > 1) throw new Fault("MALFORMED_REQUEST");
        return values.isEmpty() ? null : values.getFirst();
    }

    static String trace(HttpServletRequest request) {
        var parent = header(request, "traceparent");
        if (parent != null && !parent.matches(TRACE)) throw new Fault("MALFORMED_REQUEST");
        return traceId(request);
    }

    private static String traceId(HttpServletRequest request) {
        var parent = request.getHeader("traceparent");
        if (parent != null && parent.matches(TRACE)) return parent.substring(3, 35);
        if (request.getAttribute("trace_id") == null) {
            request.setAttribute("trace_id", UUID.randomUUID().toString().replace("-", ""));
        }
        return (String) request.getAttribute("trace_id");
    }

    @ExceptionHandler(Exception.class)
    void handle(Exception failure, HttpServletRequest request, HttpServletResponse response) throws IOException {
        var fault = switch (failure) {
            case Fault f -> f;
            case ErrorResponse e -> new Fault(e.getStatusCode().value() == 404
                    ? "RESOURCE_NOT_FOUND" : "MALFORMED_REQUEST");
            case TransactionSystemException tx when tx.getApplicationException() instanceof DataAccessResourceFailureException ->
                    new Fault("DEPENDENCY_UNAVAILABLE");
            case TransactionSystemException tx when tx.contains(java.sql.SQLException.class) ->
                    new Fault("OUTCOME_UNKNOWN");
            case CannotCreateTransactionException ignored -> new Fault("DEPENDENCY_UNAVAILABLE");
            case DataAccessResourceFailureException ignored -> new Fault("DEPENDENCY_UNAVAILABLE");
            case TransientDataAccessException ignored -> new Fault("DEPENDENCY_UNAVAILABLE");
            default -> new Fault("INTERNAL_ERROR");
        };
        write(request, response, fault);
    }

    void write(HttpServletRequest request, HttpServletResponse response, Fault fault) throws IOException {
        String code = catalog.has(fault.code()) ? fault.code() : "INTERNAL_ERROR";
        JsonNode entry = catalog.get(code);
        int status = entry.get("status").intValue();
        String id = request.getHeader(REQUEST);
        if (id == null || !id.matches(ID)) id = UUID.randomUUID().toString();
        var body = json.createObjectNode()
                .put("type", "urn:sentinel:problem:" + code.toLowerCase(Locale.ROOT).replace('_', '-'))
                .put("title", HttpStatus.valueOf(status).getReasonPhrase())
                .put("detail", detail(entry.get("recovery").textValue()))
                .put("instance", "urn:sentinel:request:" + id)
                .put("status", status)
                .put("category", entry.get("category").textValue())
                .put("error_code", code)
                .put("retryable", entry.get("retryable").booleanValue())
                .put("request_id", id)
                .put("trace_id", traceId(request));
        if (fault.resource() != null && !entry.get("category").asText().equals("AUTHORIZATION_FAILURE")) {
            body.put("operation_ref", fault.resource().toString());
        }
        if (code.equals("OPERATION_IN_PROGRESS")) {
            response.setHeader("Retry-After", "1");
            body.put("retry_after_seconds", 1);
        }
        if (code.equals("QUOTA_EXCEEDED")) {
            response.setHeader("Retry-After", "3600");
            body.put("retry_after_seconds", 3600);
        }
        if (status == 401) response.setHeader("WWW-Authenticate", "Bearer");
        if (fault.replayed()) response.setHeader("Idempotency-Replayed", "true");
        response.setStatus(status);
        response.setContentType(MediaType.APPLICATION_PROBLEM_JSON_VALUE);
        response.setHeader(REQUEST, id);
        response.setHeader("Cache-Control", "no-store");
        json.writeValue(response.getOutputStream(), body);
    }

    private static String detail(String recovery) {
        return switch (recovery) {
            case "CORRECT_REQUEST" -> "Check the request and correct it before trying again.";
            case "AUTHENTICATE" -> "Sign in again to continue.";
            case "STOP" -> "This resource is unavailable.";
            case "REFRESH" -> "Refresh the current state before taking further action.";
            case "POLL_SAME_OPERATION" -> "The operation is in progress. Check the same operation again.";
            case "LOOK_UP_ORIGINAL" -> "Look up the original operation before taking further action.";
            case "BACKOFF_SAME_KEY" -> "Wait before retrying with the same key.";
            case "RECONCILE" -> "This operation is paused until balances have been checked.";
            default -> "Check the current status before trying again.";
        };
    }
}
