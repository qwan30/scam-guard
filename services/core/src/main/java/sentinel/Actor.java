package sentinel;

import java.time.Instant;
import java.util.UUID;

record Actor(UUID tenant, UUID user, UUID session, Instant validUntil) {}
