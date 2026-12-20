package sentinel;

import com.fasterxml.jackson.core.JsonParser;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.function.ToDoubleFunction;

final class RiskCandidate {
    private static final ObjectMapper JSON = new ObjectMapper()
        .enable(JsonParser.Feature.STRICT_DUPLICATE_DETECTION)
        .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS);
    private static final List<String> FEATURES = List.of("amount_vnd", "sender_count_24h",
        "sender_vnd_24h", "recipient_count_24h", "pair_count_30d", "device_seen_30d",
        "payee_match", "payee_close", "payee_no_match", "payee_unavailable", "history_missing");
    private final String name, digest;
    private final double slope, offset, strict, standard;
    private final ToDoubleFunction<long[]> raw;

    static RiskCandidate load(byte[] bytes, String expectedSha256) {
        require(bytes != null && bytes.length > 0 && bytes.length <= 4_194_304);
        var copy = bytes.clone();
        try {
            var hash = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(copy));
            require(hash.equals(expectedSha256));
            return new RiskCandidate(JSON.readTree(copy), hash);
        } catch (IOException e) {
            throw new IllegalArgumentException("Invalid risk candidate JSON");
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private RiskCandidate(JsonNode model, String hash) {
        digest = hash;
        name = model.path("name").asText("");
        String common = "name schema features seed selection_ap validation_ap calibration slope offset thresholds ";
        fields(model, common + switch (name) {
            case "B0" -> "rules";
            case "B1" -> "C mean scale weights bias";
            case "B2" -> "params trees";
            default -> throw new IllegalArgumentException("Unsupported risk candidate");
        });
        require(integer(model.get("schema")) == 1 && integer(model.get("seed")) >= 0);
        require(model.get("features").equals(JSON.valueToTree(FEATURES)));
        for (String key : List.of("selection_ap", "validation_ap")) {
            double ap = number(model.get(key));
            require(ap >= 0 && ap <= 1);
        }
        slope = number(model.get("slope"));
        offset = number(model.get("offset"));
        require(slope >= 0 && (slope == 0 ? "constant_prevalence" : "platt").equals(model.get("calibration").textValue()));
        var thresholds = model.get("thresholds");
        fields(thresholds, "0.001 0.01");
        strict = number(thresholds.get("0.001"));
        standard = number(thresholds.get("0.01"));
        require(standard >= 0 && strict >= standard && strict <= Math.nextUp(1.0));
        raw = switch (name) {
            case "B0" -> {
                require("sandbox-points-v1".equals(model.get("rules").textValue()));
                yield RiskCandidate::rules;
            }
            case "B1" -> logistic(model);
            default -> ensemble(model);
        };
    }

    String name() { return name; }
    String digest() { return digest; }
    double threshold(String rate) {
        return switch (rate) {
            case "0.001" -> strict;
            case "0.01" -> standard;
            default -> throw new IllegalArgumentException("Unsupported operating point");
        };
    }

    double predict(long[] values) {
        require(values != null && values.length == FEATURES.size());
        long[] x = values.clone();
        for (int i = 0; i < x.length; i++) require(x[i] >= 0 && x[i] <= (i < 5 ? 9007199254740991L : 1));
        require(x[0] > 0 && x[6] + x[7] + x[8] + x[9] == 1);
        double z = slope * raw.applyAsDouble(x) + offset;
        require(Double.isFinite(z));
        return z >= 0 ? 1 / (1 + Math.exp(-z)) : Math.exp(z) / (1 + Math.exp(z));
    }

    private static double rules(long[] x) {
        double score = 3 * x[8] + x[7] + 0.5 * (x[9] - x[6])
            + (x[0] >= 5_000_000 ? 1 : 0) + (x[0] >= 20_000_000 ? 1 : 0);
        if (x[10] == 1) return score;
        return score + (x[4] == 0 ? 1.5 : 0) + (1 - x[5]) + (x[1] >= 5 ? 1 : 0)
            + (x[2] >= 20_000_000 ? 1 : 0) + (x[3] >= 20 && x[4] == 0 ? 1 : 0);
    }

    private static ToDoubleFunction<long[]> logistic(JsonNode model) {
        require(number(model.get("C")) > 0);
        double bias = number(model.get("bias"));
        double[] mean = vector(model.get("mean")), scale = vector(model.get("scale")), weights = vector(model.get("weights"));
        for (double s : scale) require(s > 0);
        return x -> {
            double total = 0;
            for (int i = 0; i < x.length; i++) total += (Math.log1p(x[i]) - mean[i]) / scale[i] * weights[i];
            return total + bias;
        };
    }

    private static ToDoubleFunction<long[]> ensemble(JsonNode model) {
        var params = model.get("params");
        fields(params, "deterministic force_col_wise lambda_l2 learning_rate num_leaves num_threads objective seed verbosity");
        int leaves = integer(params.get("num_leaves"));
        require(leaves >= 2 && leaves <= 31 && "binary".equals(params.get("objective").textValue())
            && integer(params.get("seed")) == integer(model.get("seed"))
            && integer(params.get("num_threads")) == 1 && integer(params.get("verbosity")) == -1
            && params.get("deterministic").booleanValue() && params.get("force_col_wise").booleanValue()
            && number(params.get("lambda_l2")) >= 0 && number(params.get("learning_rate")) > 0);
        var trees = model.get("trees");
        require(trees.isArray() && !trees.isEmpty() && trees.size() <= 80);
        var compiled = new ArrayList<ToDoubleFunction<long[]>>();
        for (var t : trees) {
            if (t.has("leaf_value")) {
                fields(t, "leaf_value leaf_count");
                require(integer(t.get("leaf_count")) > 0);
                double value = number(t.get("leaf_value"));
                compiled.add(x -> value);
            } else {
                require(integer(t.path("split_index")) == 0);
                compiled.add(tree(t, new boolean[leaves], new boolean[leaves - 1]));
            }
        }
        return x -> {
            double total = 0;
            for (var scorer : compiled) total += scorer.applyAsDouble(x);
            return total;
        };
    }

    private static ToDoubleFunction<long[]> tree(JsonNode t, boolean[] leaves, boolean[] splits) {
        if (t.has("leaf_value")) {
            fields(t, "leaf_index leaf_value leaf_weight leaf_count");
            mark(leaves, integer(t.get("leaf_index")));
            require(number(t.get("leaf_weight")) >= 0);
            require(integer(t.get("leaf_count")) > 0);
            double value = number(t.get("leaf_value"));
            return x -> value;
        }
        fields(t, "decision_type default_left internal_count internal_value internal_weight left_child missing_type right_child split_feature split_gain split_index threshold");
        mark(splits, integer(t.get("split_index")));
        int i = integer(t.get("split_feature"));
        require(i >= 0 && i < FEATURES.size() && "<=".equals(t.get("decision_type").textValue())
            && t.get("default_left").isBoolean() && "None".equals(t.get("missing_type").textValue())
            && integer(t.get("internal_count")) > 0 && number(t.get("internal_weight")) >= 0
            && number(t.get("split_gain")) >= 0);
        number(t.get("internal_value"));
        double threshold = number(t.get("threshold"));
        var left = tree(t.get("left_child"), leaves, splits);
        var right = tree(t.get("right_child"), leaves, splits);
        return x -> (x[i] <= threshold ? left : right).applyAsDouble(x);
    }

    private static void mark(boolean[] used, int index) {
        require(index >= 0 && index < used.length && !used[index]);
        used[index] = true;
    }

    private static double[] vector(JsonNode a) {
        require(a.isArray() && a.size() == FEATURES.size());
        double[] result = new double[a.size()];
        for (int i = 0; i < result.length; i++) result[i] = number(a.get(i));
        return result;
    }

    private static void fields(JsonNode node, String names) {
        String[] keys = names.split(" ");
        require(node.isObject() && node.size() == keys.length);
        for (String key : keys) require(node.hasNonNull(key));
    }

    private static int integer(JsonNode n) {
        require(n.isIntegralNumber() && n.canConvertToInt());
        return n.intValue();
    }

    private static double number(JsonNode n) {
        require(n.isNumber() && Double.isFinite(n.doubleValue()));
        return n.doubleValue();
    }

    private static void require(boolean valid) {
        if (!valid) throw new IllegalArgumentException("Invalid risk candidate or input");
    }
}
