package sentinel;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.MACSigner;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.SignedJWT;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.boot.autoconfigure.ImportAutoConfiguration;
import org.springframework.boot.jackson2.autoconfigure.Jackson2AutoConfiguration;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;

import java.security.SecureRandom;
import java.time.Instant;
import java.util.Base64;
import java.util.Date;
import java.util.UUID;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@WebMvcTest(WalletController.class)
@ImportAutoConfiguration(Jackson2AutoConfiguration.class)
@Import(SecurityConfig.class)
class WalletHttpTest {
    private static final byte[] KEY = new SecureRandom().generateSeed(32);
    private static final Actor ACTOR = new Actor(UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), Instant.ofEpochSecond(Instant.now().getEpochSecond() + 600));
    private static final UUID ID = UUID.randomUUID();
    private static final String TRACE = "0123456789abcdef0123456789abcdef";
    private static final String CONFIRM = """
            {"decision_id":"d","nonce":"n","intent_version":1}
            """;

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper json;
    @MockitoBean Transfers transfers;
    @MockitoBean WalletReads reads;

    @DynamicPropertySource
    static void jwtKey(DynamicPropertyRegistry properties) {
        properties.add("WALLET_JWT_KEY", () -> Base64.getEncoder().encodeToString(KEY));
    }

    private JWTClaimsSet.Builder claims() {
        return new JWTClaimsSet.Builder().issuer("https://sandbox.sentinel.invalid")
                .audience("sentinel-wallet").expirationTime(Date.from(ACTOR.validUntil()))
                .subject(ACTOR.user().toString()).claim("tenant_id", ACTOR.tenant().toString())
                .claim("sid", ACTOR.session().toString());
    }

    private String bearer(JWTClaimsSet.Builder claims) throws Exception {
        var jwt = new SignedJWT(new JWSHeader(JWSAlgorithm.HS256), claims.build());
        jwt.sign(new MACSigner(KEY));
        return "Bearer " + jwt.serialize();
    }

    private MockHttpServletRequestBuilder postTransfer(String suffix) throws Exception {
        return post("/api/v1/transfers" + suffix)
                .header("Authorization", bearer(claims()))
                .header("X-Request-ID", "req_1")
                .header("traceparent", "00-" + TRACE + "-0123456789abcdef-01")
                .contentType(MediaType.APPLICATION_JSON);
    }

    @Test
    void rejectsMissingOrUntrustedIdentityBeforeServiceCalls() throws Exception {
        mvc.perform(get("/api/v1/me")).andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.error_code").value("AUTHENTICATION_REQUIRED"));
        for (var invalid : new JWTClaimsSet.Builder[]{
                claims().audience("other"), claims().issuer("https://elsewhere.invalid"),
                claims().claim("sid", "1-2-3-4-5"), claims().claim("tenant_id", null),
                claims().expirationTime(null), claims().expirationTime(Date.from(Instant.now().minusSeconds(2)))}) {
            mvc.perform(get("/api/v1/me").header("X-Request-ID", "req_1").header("Authorization", bearer(invalid)))
                    .andExpect(status().isUnauthorized())
                    .andExpect(content().contentType(MediaType.APPLICATION_PROBLEM_JSON))
                    .andExpect(header().string("Cache-Control", "no-store"))
                    .andExpect(jsonPath("$.request_id").value("req_1"))
                    .andExpect(jsonPath("$.operation_ref").doesNotExist());
        }
        verifyNoInteractions(reads, transfers);
    }

    @Test
    void requiresSingleStrongPreconditionAndIdempotencyKey() throws Exception {
        String path = "/" + ID + "/cancel";
        mvc.perform(postTransfer(path)).andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error_code").value("IDEMPOTENCY_KEY_REQUIRED"));
        mvc.perform(postTransfer(path).header("Idempotency-Key", TRACE)).andExpect(status().is(428))
                .andExpect(jsonPath("$.error_code").value("PRECONDITION_REQUIRED"));
        for (String invalid : new String[]{"1", "W/\"3\"", "*", "\"01\"", "\"9223372036854775808\""}) {
            mvc.perform(postTransfer(path).header("Idempotency-Key", TRACE).header("If-Match", invalid))
                    .andExpect(status().isBadRequest());
        }
        mvc.perform(postTransfer(path).header("Idempotency-Key", TRACE).header("If-Match", "\"2\"", "\"3\""))
                .andExpect(status().isBadRequest());
        mvc.perform(postTransfer(path).header("Idempotency-Key", TRACE).header("If-Match", "\"2\"").content("{}"))
                .andExpect(status().isBadRequest());
        verifyNoInteractions(transfers);
    }

    @ParameterizedTest
    @ValueSource(strings = {",\"tenant_id\":\"a\"", ",\"amount_minor\":2", ",\"evidence_ids\":[\"a\",\"a\"]",
            ",\"evidence_ids\":null", "} {", ",\"payer_account_id\":1"})
    void rejectsAmbiguousOrUnknownFields(String extra) throws Exception {
        String body = """
                {"payer_account_id":"p","recipient_id":"r","currency":"VND","amount_minor":1,"client_reference":"ref"
                """ + extra + "}";
        mvc.perform(postTransfer("").header("Idempotency-Key", TRACE).content(body))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.error_code").value("MALFORMED_REQUEST"));
        verifyNoInteractions(transfers);
    }

    @Test
    void lostCommitResponseRequiresStatusLookupEvenWithNestedIoCause() throws Exception {
        var sql = new java.sql.SQLException("connection lost", "08006", new java.io.IOException("socket"));
        when(transfers.run(eq(ACTOR), any())).thenThrow(
                new org.springframework.transaction.TransactionSystemException("commit failed", sql));
        mvc.perform(postTransfer("/" + ID + "/confirm").header("Idempotency-Key", TRACE)
                        .header("If-Match", "\"6\"").content(CONFIRM))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.error_code").value("OUTCOME_UNKNOWN"))
                .andExpect(jsonPath("$.retryable").value(true))
                .andExpect(jsonPath("$.action").doesNotExist())
                .andExpect(header().doesNotExist("X-Control-Nonce"));
    }

    @Test
    void confirmPreservesAuthenticatedIdentityTraceAndOriginalRevision() throws Exception {
        var reply = new Reply(200, json.createObjectNode().put("receipt_id", ID.toString()), 7, null, true);
        when(transfers.run(eq(ACTOR), any())).thenReturn(reply);
        mvc.perform(postTransfer("/" + ID + "/confirm").header("Idempotency-Key", TRACE)
                        .header("If-Match", "\"6\"").content(CONFIRM))
                .andExpect(status().isOk()).andExpect(header().string("ETag", "\"7\""))
                .andExpect(header().string("Idempotency-Replayed", "true"))
                .andExpect(header().string("X-Request-ID", "req_1"))
                .andExpect(header().string("Cache-Control", "no-store"))
                .andExpect(jsonPath("$.receipt_id").value(ID.toString()));
        verify(transfers).run(ACTOR, new Command("confirm", ID, json.readTree(CONFIRM), TRACE, 6L, TRACE));
    }

    @Test
    void inFlightProblemHasMatchingRetryAndRecoveryReference() throws Exception {
        when(transfers.run(eq(ACTOR), any())).thenThrow(new Fault("OPERATION_IN_PROGRESS", ID));
        mvc.perform(postTransfer("/" + ID + "/cancel").header("Idempotency-Key", TRACE).header("If-Match", "\"1\""))
                .andExpect(status().isConflict()).andExpect(header().string("Retry-After", "1"))
                .andExpect(jsonPath("$.retry_after_seconds").value(1))
                .andExpect(jsonPath("$.operation_ref").value(ID.toString()))
                .andExpect(jsonPath("$.trace_id").value(TRACE))
                .andExpect(jsonPath("$.retryable").value(true));
    }
}
