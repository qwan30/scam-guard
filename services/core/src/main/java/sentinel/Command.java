package sentinel;

import com.fasterxml.jackson.databind.JsonNode;

import java.util.UUID;

record Command(String operation, UUID target, JsonNode body, String key, Long version, String trace) {}
