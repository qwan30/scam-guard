package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.erdtman.jcs.JsonCanonicalizer;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.Base64;
import java.util.HexFormat;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

@Component
final class WalletHash {
    private final SecretKeySpec secret;
    private final ObjectMapper json;

    WalletHash(@Value("${WALLET_HMAC_KEY}") String key, @Value("${WALLET_JWT_KEY}") String signing, ObjectMapper json) {
        byte[] bytes = Base64.getDecoder().decode(key);
        if (bytes.length < 32 || MessageDigest.isEqual(bytes, Base64.getDecoder().decode(signing)))
            throw new IllegalArgumentException("Use separate wallet keys of at least 32 bytes");
        this.secret = new SecretKeySpec(bytes, "HmacSHA256");
        this.json = json;
    }

    String sign(String text) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(secret);
            return HexFormat.of().formatHex(mac.doFinal(text.getBytes(StandardCharsets.UTF_8)));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    static String digest(String text) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    static String method(Command c) {
        return c.operation().equals("delete-evidence") ? "DELETE" : "POST";
    }

    static String route(Command c) {
        if (c.operation().equals("delete-evidence")) return "/evidence/{id}";
        if (c.operation().startsWith("exception-"))
            return "/admin/reconciliation/exceptions/{id}/" + c.operation().substring("exception-".length());
        if (c.operation().equals("reconcile")) return "/admin/reconciliation/runs";
        if (c.operation().equals("bind")) return "/transfers/{id}/evidence-bindings";
        if (c.operation().equals("revoke-binding")) return "/transfers/{id}/evidence-bindings/{bindingId}/revoke";
        if (c.operation().equals("upload")) return "/evidence/uploads";
        if (c.operation().equals("complete")) return "/evidence/{id}/complete";
        if (c.operation().equals("consent")) return "/consents";
        if (c.operation().equals("withdraw")) return "/consents/{id}/withdraw";
        if (c.operation().equals("proposals") || c.operation().equals("approvals"))
            return "/review-requests/{id}/" + c.operation();
        if (c.operation().equals("evidence-request-create")) return "/cases/{id}/evidence-requests";
        if (c.operation().equals("evidence-request-fulfill")) return "/evidence-requests/{id}/responses";
        if (c.operation().equals("evidence-request-decline")) return "/evidence-requests/{id}/decline";
        if (c.operation().equals("check-submit")) return "/scam-checks";
        if (c.operation().equals("check-link")) return "/internal/protect/transfers/{id}/checks/{check}";
        if (c.operation().equals("check-cancel")) return "/internal/protect/scam-checks/{id}/cancel";
        if (c.operation().equals("report-submit")) return "/reports";
        if (c.operation().equals("appeal-submit")) return "/appeals";
        if (c.operation().equals("appeal-review")) return "/appeals/{id}/reviews";
        if (c.operation().equals("incident-submit")) return "/incidents";
        if (c.operation().equals("notification-ack")) return "/me/notifications/{id}/ack";
        if (c.operation().equals("assign")) return "/cases/{id}/assign";
        return c.target() == null ? "/transfers" : "/transfers/{id}/" + c.operation();
    }

    String fingerprint(Command c) {
        var fields = json.createObjectNode().put("schema_version",1).put("method",method(c)).put("route",route(c))
                .put("target", c.target() == null ? null : c.target().toString())
                .put("if_match", c.version() == null ? null : "\"" + c.version() + "\"");
        fields.putObject("semantic_query");
        fields.set("body_rfc8785",c.body());
        try {
            return digest(new JsonCanonicalizer(fields.toString()).getEncodedString());
        } catch (java.io.IOException e) {
            throw new Fault("MALFORMED_REQUEST");
        }
    }
}
