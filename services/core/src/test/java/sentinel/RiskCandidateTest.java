package sentinel;

import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class RiskCandidateTest {
    private static final String BASE = """
        {"schema":1,"name":"B0","seed":42,"selection_ap":0.5,"validation_ap":0.5,
        "features":["amount_vnd","sender_count_24h","sender_vnd_24h","recipient_count_24h",
        "pair_count_30d","device_seen_30d","payee_match","payee_close","payee_no_match",
        "payee_unavailable","history_missing"],"calibration":"platt","slope":1,"offset":0,
        "thresholds":{"0.001":0.9,"0.01":0.6},"rules":"sandbox-points-v1"}
        """;
    private static final String RULES = "\"rules\":\"sandbox-points-v1\"";
    private static final String TREE = BASE.replace("B0","B2").replace(RULES, """
        "params":{"deterministic":true,"force_col_wise":true,"lambda_l2":2,"learning_rate":0.05,
        "num_leaves":15,"num_threads":1,"objective":"binary","seed":42,"verbosity":-1},
        "trees":[{"split_index":0,"split_feature":0,"threshold":5000,"split_gain":1,
        "internal_count":100,"internal_value":0,"internal_weight":25,"default_left":true,
        "missing_type":"None","decision_type":"<=",
        "left_child":{"leaf_index":0,"leaf_count":50,"leaf_weight":1,"leaf_value":0},
        "right_child":{"leaf_index":1,"leaf_count":50,"leaf_weight":1,"leaf_value":2}}]
        """);
    private static final String LOGISTIC = BASE.replace("B0","B1").replace(RULES, """
        "C":1,"bias":0,"mean":[0,0,0,0,0,0,0,0,0,0,0],"scale":[1,1,1,1,1,1,1,1,1,1,1],
        "weights":[1,0,0,0,0,0,0,0,0,0,0]
        """);

    private RiskCandidate load(String text) {
        return RiskCandidate.load(text.getBytes(StandardCharsets.UTF_8), WalletHash.digest(text));
    }

    @Test
    void scoresAndOperatingPoints() {
        var model = load(BASE);
        assertEquals("B0", model.name());
        assertEquals(WalletHash.digest(BASE), model.digest());
        assertEquals(0.9, model.threshold("0.001"));
        assertEquals(0.6, model.threshold("0.01"));
        assertThrows(IllegalArgumentException.class, () -> model.threshold("0.1"));
        long[] x = {5000,0,0,0,0,0,1,0,0,0,0};
        assertEquals(1/(1+Math.exp(-2)), model.predict(x), 1e-14);
        assertEquals(5001.0/5002, load(LOGISTIC).predict(x), 1e-14);
        assertEquals(0.5, load(TREE).predict(x));
        x[0]++;
        assertEquals(1/(1+Math.exp(-2)), load(TREE).predict(x), 1e-14);
        x[9] = 1;
        assertThrows(IllegalArgumentException.class, () -> model.predict(x));
    }

    @Test
    void excludesValidationTiesAtBothInclusiveThresholds() {
        var model = load(BASE.replace("\"slope\":1,\"offset\":0",
            "\"slope\":0.2887705056072821,\"offset\":-4.5486748218971895")
            .replace("0.9", "0.032496306697319816").replace("0.6", "0.032496306697319816"));
        long[] x = {5000000,0,0,0,0,0,0,0,0,1,0};
        assertEquals(Math.nextDown(model.threshold("0.001")), model.predict(x));
        assertTrue(model.predict(x) < model.threshold("0.01"));
        x[0] = 20000000;
        assertTrue(model.predict(x) >= model.threshold("0.001"));
    }

    @Test
    void rejectsMalformedArtifacts() {
        assertThrows(IllegalArgumentException.class, () ->
            RiskCandidate.load(BASE.getBytes(StandardCharsets.UTF_8), "0".repeat(64)));
        for (String invalid : new String[] {
                BASE + "{}", BASE.replace("amount_vnd","recipient_id"),
                BASE.replace("\"schema\":1", "\"schema\":1,\"schema\":1"),
                LOGISTIC.replace("\"scale\":[1", "\"scale\":[0"),
                LOGISTIC.replace("\"weights\":[1", "\"weights\":[1e999"),
                TREE.replace("\"split_feature\":0", "\"split_feature\":11"),
                TREE.replace("\"leaf_index\":1", "\"leaf_index\":0"),
                TREE.replace("right_child","unknown"), TREE.replace("<=",">")}) {
            assertThrows(IllegalArgumentException.class, () -> load(invalid));
        }
    }
}
