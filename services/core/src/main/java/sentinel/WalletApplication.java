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
        SpringApplication.run(WalletApplication.class, args);
    }
}
