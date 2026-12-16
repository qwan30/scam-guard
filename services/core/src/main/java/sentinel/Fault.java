package sentinel;

import java.util.UUID;

final class Fault extends RuntimeException {
    private final UUID resource;
    private final boolean replayed;

    Fault(String code) {
        this(code, null);
    }

    Fault(String code, UUID resource) {
        this(code, resource, false);
    }

    Fault(String code, UUID resource, boolean replayed) {
        super(code);
        this.resource = resource;
        this.replayed = replayed;
    }

    String code() {
        return getMessage();
    }

    UUID resource() {
        return resource;
    }

    boolean replayed() {
        return replayed;
    }
}
