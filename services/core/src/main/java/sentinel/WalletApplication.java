package sentinel;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class WalletApplication {
    public static void main(String[] args) throws Exception {
        if (args.length == 1 && args[0].equals("shadow-once")) {
            ShadowScoring.run(System.getenv());
            return;
        }
        if (args.length > 0 && args[0].equals("report-action")) {
            System.exit(ReportAction.run(args));
            return;
        }
        SpringApplication.run(WalletApplication.class, args);
    }
}
