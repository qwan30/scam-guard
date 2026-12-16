package sentinel;

import com.fasterxml.jackson.databind.node.ObjectNode;

record Reply(int status, ObjectNode body, long version, String nonce, boolean replayed) {}
