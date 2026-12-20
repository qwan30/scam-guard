package sentinel;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;

public class ScoreParity {
    public static void main(String[] args) throws Exception {
        var model = RiskCandidate.load(Files.readAllBytes(Path.of(args[0])), args[1]);
        try (var input = new BufferedReader(new InputStreamReader(System.in))) {
            for (String row; (row = input.readLine()) != null;) {
                var x = Arrays.stream(row.split(",")).mapToLong(Long::parseLong).toArray();
                double score = model.predict(x);
                System.out.println(score + "," + (score >= model.threshold("0.001") ? 1 : 0)
                    + "," + (score >= model.threshold("0.01") ? 1 : 0));
            }
        }
    }
}
