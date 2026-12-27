package sentinel;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.fasterxml.jackson.dataformat.yaml.YAMLFactory;
import com.networknt.schema.JsonSchema;
import com.networknt.schema.JsonSchemaFactory;
import com.networknt.schema.SpecVersion;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.io.IOException;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import static sentinel.Problems.header;

@RestController
@RequestMapping("/api/v1")
class WalletController {
    private static final int MAX_BODY_BYTES = 128 * 1024;
    private static final long MAX_INTEGER = 9_007_199_254_740_991L;
    private final WalletReads reads;
    private final Transfers transfers;
    private final ObjectMapper json;
    private final Map<String, JsonSchema> schemas;

    WalletController(WalletReads reads, Transfers transfers, ObjectMapper json) throws IOException {
        this.reads = reads;
        this.transfers = transfers;
        this.json = json;
        var factory = JsonSchemaFactory.getInstance(SpecVersion.VersionFlag.V202012);
        try (var contract = new ClassPathResource("contracts/openapi/openapi.yaml").getInputStream()) {
            var types = new ObjectMapper(new YAMLFactory()).readTree(contract).at("/components/schemas");
            schemas = Map.ofEntries(
                    Map.entry("exception-proposals", factory.getSchema(types.required("Resolution"))),
                    Map.entry("exception-approvals", factory.getSchema(types.required("ApprovalRecord"))),
                    Map.entry("reconcile", factory.getSchema(types.required("Cutoff"))),
                    Map.entry("bind", factory.getSchema(types.required("Bind"))),
                    Map.entry("upload", factory.getSchema(types.required("Upload"))),
                    Map.entry("complete", factory.getSchema(types.required("Digest"))),
                    Map.entry("consent", factory.getSchema(types.required("ConsentGrant"))),
                    Map.entry("evidence-request-create", factory.getSchema(types.required("RequestEvidence"))),
                    Map.entry("evidence-request-fulfill", factory.getSchema(types.required("SupplyEvidence"))),
                    Map.entry("check-submit", factory.getSchema(types.required("Check"))),
                    Map.entry("report-submit", factory.getSchema(types.required("SubmitReport"))),
                    Map.entry("appeal-submit", factory.getSchema(types.required("AppealRequest"))),
                    Map.entry("appeal-review", factory.getSchema(types.required("Reason"))),
                    Map.entry("incident-submit", factory.getSchema(types.required("IncidentRequest"))),
                    Map.entry("create", factory.getSchema(types.required("Transfer"))),
                    Map.entry("proposals", factory.getSchema(types.required("Proposal"))),
                    Map.entry("approvals", factory.getSchema(types.required("Approval"))),
                    Map.entry("assign", factory.getSchema(types.required("Assign"))),
                    Map.entry("verify-recipient", factory.getSchema(types.required("VerifyRecipient"))),
                    Map.entry("confirm", factory.getSchema(types.required("Confirm"))),
                    Map.entry("step-up", factory.getSchema(types.required("StepUp"))),
                    Map.entry("warning-acknowledgements", factory.getSchema(types.required("WarningAck"))));
        }
    }

    @GetMapping("/me")
    ResponseEntity<ObjectNode> profile(@AuthenticationPrincipal Actor actor, HttpServletRequest request)
            throws IOException {
        validate(request, false);
        return response(request, reads.profile(actor));
    }

    @GetMapping("/me/notifications")
    ResponseEntity<ObjectNode> notifications(@AuthenticationPrincipal Actor actor, HttpServletRequest request)
            throws IOException {
        return wallet(actor, "notifications", request);
    }

    @GetMapping("/wallet/{collection:accounts|transactions}")
    ResponseEntity<ObjectNode> wallet(@AuthenticationPrincipal Actor actor, @PathVariable String collection,
                                      HttpServletRequest request) throws IOException {
        validate(request, true);
        String cursor = request.getParameter("cursor");
        String limit = request.getParameter("limit");
        if (cursor != null && !cursor.matches(Problems.ID) ||
                limit != null && !limit.matches("[1-9][0-9]?|100")) {
            throw new Fault("MALFORMED_REQUEST");
        }
        return response(request, reads.list(actor, collection, cursor, limit == null ? 25 : Integer.parseInt(limit)));
    }

    @GetMapping("/transfers/{id}")
    ResponseEntity<ObjectNode> status(@AuthenticationPrincipal Actor actor, @PathVariable String id,
                                      HttpServletRequest request) throws IOException {
        validate(request, false);
        return response(request, transfers.status(actor, target(id)));
    }

    @PostMapping({"/transfers", "/transfers/{id}/{operation:confirm|cancel|reevaluate|step-up|warning-acknowledgements}"})
    ResponseEntity<ObjectNode> command(@AuthenticationPrincipal Actor actor, HttpServletRequest request,
                                        @PathVariable(required = false) String id,
                                        @PathVariable(required = false) String operation) throws IOException {
        String trace = validate(request, false);
        String key = header(request, "Idempotency-Key");
        if (key == null || !key.matches("[!-~]{16,128}")) throw new Fault("IDEMPOTENCY_KEY_REQUIRED");
        String op = operation == null ? "create" : operation;
        Long version = precondition(header(request, "If-Match"), id != null);
        UUID target = id == null ? null : target(id);
        var cmd = new Command(op, target, body(request, op), key, version, trace);
        return response(request, transfers.run(actor, cmd));
    }

    static String validate(HttpServletRequest request, boolean paginated) throws IOException {
        return validate(request,paginated ? Set.of("cursor","limit") : Set.of());
    }

    static String validate(HttpServletRequest request, Set<String> allowed) throws IOException {
        String requestId = header(request, Problems.REQUEST);
        if (requestId == null || !requestId.matches(Problems.ID)) throw new Fault("MALFORMED_REQUEST");
        if (!Set.of("POST","PUT").contains(request.getMethod()) && request.getInputStream().read() != -1) {
            throw new Fault("MALFORMED_REQUEST");
        }
        request.getParameterMap().forEach((name, values) -> {
            if (!allowed.contains(name) || values.length != 1) {
                throw new Fault("MALFORMED_REQUEST");
            }
        });
        return Problems.trace(request);
    }

    static UUID target(String id) {
        if (!id.matches(Problems.ID)) throw new Fault("MALFORMED_REQUEST");
        try {
            var uuid = UUID.fromString(id);
            if (uuid.toString().equalsIgnoreCase(id)) return uuid;
        } catch (IllegalArgumentException invalid) {
            throw new Fault("RESOURCE_NOT_FOUND");
        }
        throw new Fault("RESOURCE_NOT_FOUND");
    }

    static Long precondition(String value, boolean required) {
        if (value == null && required) throw new Fault("PRECONDITION_REQUIRED");
        if (value == null) return null;
        if (!required || !value.matches("\"[1-9][0-9]{0,15}\"")) throw new Fault("MALFORMED_REQUEST");
        long version = Long.parseLong(value, 1, value.length() - 1, 10);
        if (version > MAX_INTEGER) throw new Fault("MALFORMED_REQUEST");
        return version;
    }

    JsonNode body(HttpServletRequest request, String op) throws IOException {
        var schema = schemas.get(op);
        if (schema == null) {
            if (request.getInputStream().read() != -1) throw new Fault("MALFORMED_REQUEST");
            return json.createObjectNode();
        }
        String type = header(request, "Content-Type");
        if (type == null || !type.split(";", 2)[0].trim().equalsIgnoreCase(MediaType.APPLICATION_JSON_VALUE)) {
            throw new Fault("MALFORMED_REQUEST");
        }
        byte[] bytes = request.getInputStream().readNBytes(MAX_BODY_BYTES + 1);
        if (bytes.length > MAX_BODY_BYTES) throw new Fault("MALFORMED_REQUEST");
        try {
            JsonNode body = json.readTree(bytes);
            if (body == null || !body.isObject()) throw new Fault("MALFORMED_REQUEST");
            if (op.equals("create")) {
                var amount = body.path("amount_minor");
                if (!amount.isIntegralNumber()) throw new Fault("MALFORMED_REQUEST");
                if (!amount.canConvertToLong() || amount.longValue() < 1 || amount.longValue() > MAX_INTEGER) {
                    throw new Fault("INVALID_AMOUNT");
                }
            } else if (Set.of("confirm","step-up","warning-acknowledgements").contains(op) && !body.path("intent_version").isIntegralNumber()) {
                throw new Fault("MALFORMED_REQUEST");
            }
            if (op.equals("bind") && (!body.path("intent_version").isIntegralNumber()
                    || !body.path("evidence_revision").isIntegralNumber())) throw new Fault("MALFORMED_REQUEST");
            if (op.equals("upload") && (!body.path("size_bytes").isIntegralNumber()
                    || !body.path("size_bytes").canConvertToInt() || body.path("size_bytes").asInt() > 10_000_000))
                throw new Fault("MALFORMED_REQUEST");
            if (!schema.validate(body).isEmpty()) throw new Fault("MALFORMED_REQUEST");
            return body;
        } catch (JsonProcessingException malformed) {
            throw new Fault("MALFORMED_REQUEST");
        }
    }

    static ResponseEntity<ObjectNode> response(HttpServletRequest request, Reply reply) {
        var builder = ResponseEntity.status(reply.status()).contentType(MediaType.APPLICATION_JSON)
                .eTag("\"" + reply.version() + "\"")
                .header("Cache-Control", "no-store")
                .header(Problems.REQUEST, request.getHeader(Problems.REQUEST));
        if (Set.of("POST","DELETE").contains(request.getMethod())) {
            builder.header("Idempotency-Replayed", Boolean.toString(reply.replayed()));
        }
        if (reply.nonce() != null) builder.header("X-Control-Nonce", reply.nonce());
        return builder.body(reply.body());
    }
}
