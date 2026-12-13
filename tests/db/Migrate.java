import org.flywaydb.core.Flyway;
import org.flywaydb.core.api.MigrationVersion;

class Migrate {
    public static void main(String[] args) {
        var flyway = Flyway.configure()
            .dataSource("jdbc:postgresql://127.0.0.1:" + args[0] + "/" + args[1],
                        "postgres", System.getenv("SANDBOX_PG"))
            .locations("filesystem:" + args[2])
            .target(MigrationVersion.fromVersion(args[3]))
            .validateMigrationNaming(true)
            .cleanDisabled(true)
            .load();
        flyway.migrate();
        flyway.validate();
        String version = flyway.info().current().getVersion().getVersion();
        if (!args[3].equals(version)) throw new AssertionError("Unexpected revision " + version);
        System.out.println("Flyway validated " + args[1] + " V" + version);
    }
}
