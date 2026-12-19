package sentinel;

import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.*;
import java.net.URI;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Component
final class Quarantine {
    private final Path root;
    private final String origin;
    private final WalletHash hash;

    Quarantine(@Value("${WALLET_OBJECT_ROOT:}") String directory,
               @Value("${WALLET_UPLOAD_ORIGIN:}") String origin, WalletHash hash) {
        this.root = directory.isBlank() ? null : Path.of(directory);
        this.origin = origin;
        this.hash = hash;
        if (!origin.isEmpty()) {
            URI uri = URI.create(origin);
            if (!"https".equals(uri.getScheme()) || uri.getHost()==null || uri.getUserInfo()!=null
                    || !uri.getPath().isEmpty() || uri.getQuery()!=null || uri.getFragment()!=null)
                throw new IllegalArgumentException("Expected HTTPS upload origin");
        }
    }

    void requireStorage(HttpServletRequest request) {
        if (!request.isSecure() || root==null || !root.isAbsolute() || origin.isEmpty()
                || !Files.isDirectory(root,LinkOption.NOFOLLOW_LINKS)) throw unavailable();
    }

    String url(Actor actor, ObjectNode metadata) {
        return origin + "/object-upload/" + metadata.path("id").asText() + "/" + signature(actor,metadata);
    }

    private String signature(Actor actor, ObjectNode metadata) {
        var scope = new StringJoiner("/").add("upload-v1").add(actor.tenant().toString()).add(actor.user().toString());
        for (String name : List.of("id","version","consent_id","media_type","size_bytes","sha256","expires_at"))
            scope.add(metadata.required(name).asText());
        return hash.sign(scope.toString());
    }

    private Path revision(Actor actor, ObjectNode metadata) {
        return root.resolve(actor.tenant().toString()).resolve("EVIDENCE_CHECK")
                .resolve(UUID.fromString(metadata.required("id").asText()).toString()).resolve("1");
    }

    private Path path(Actor actor, ObjectNode metadata) {
        String key = metadata.required("object_key").asText();
        UUID generation = UUID.fromString(key.substring(key.lastIndexOf('/')+1));
        return revision(actor,metadata).resolve(generation.toString());
    }

    Path reserve(HttpServletRequest request, Actor actor, ObjectNode metadata, String supplied) {
        if (!supplied.matches("[0-9a-f]{64}") || !MessageDigest.isEqual(HexFormat.of().parseHex(supplied),
                HexFormat.of().parseHex(signature(actor,metadata)))) throw new Fault("RESOURCE_NOT_FOUND");
        if (!metadata.required("media_type").asText().equals(Problems.header(request,"Content-Type"))
                || request.getContentLengthLong()!=metadata.required("size_bytes").asLong()
                || request.getHeader("Content-Encoding")!=null) throw new Fault("MALFORMED_REQUEST");
        try {
            Path directory = Files.createDirectories(revision(actor,metadata));
            return Files.createTempFile(directory,"incoming-", ".part");
        } catch (IOException failure) {
            throw unavailable();
        }
    }

    void stage(HttpServletRequest request, ObjectNode metadata, Path file) throws IOException {
        try (var out = Files.newOutputStream(file,StandardOpenOption.WRITE,LinkOption.NOFOLLOW_LINKS)) {
            validate(request.getInputStream(),out,metadata);
        }
    }
    private void validate(InputStream input, OutputStream out, ObjectNode metadata) throws IOException {
        MessageDigest sha;
        try {
            sha = MessageDigest.getInstance("SHA-256");
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
        var in = new DigestInputStream(input,sha);
        byte[] magic = HexFormat.of().parseHex(metadata.path("media_type").asText().equals("image/png")
                ? "89504e470d0a1a0a" : "ffd8ff");
        if (!Arrays.equals(magic,in.readNBytes(magic.length))) throw new Fault("MALFORMED_REQUEST");
        out.write(magic);
        int remaining = metadata.required("size_bytes").asInt()-magic.length;
        byte[] chunk = new byte[32768];
        while (remaining>0) {
            int count = in.read(chunk,0,Math.min(remaining,chunk.length));
            if (count<0) throw new Fault("MALFORMED_REQUEST");
            out.write(chunk,0,count);
            remaining-=count;
        }
        if (remaining!=0 || in.read()!=-1 || !HexFormat.of().formatHex(sha.digest()).equals(metadata.path("sha256").asText()))
            throw new Fault("MALFORMED_REQUEST");
    }

    void verify(Actor actor, ObjectNode metadata) {
        try (var input = Files.newInputStream(path(actor,metadata),LinkOption.NOFOLLOW_LINKS)) {
            validate(input,OutputStream.nullOutputStream(),metadata);
        } catch (IOException | Fault invalid) {
            throw unavailable();
        }
    }

    void publish(Actor actor, ObjectNode metadata, Path staged) {
        Path file = path(actor,metadata);
        try {
            Files.createDirectories(file.getParent());
            Files.move(staged,file,StandardCopyOption.ATOMIC_MOVE);

        } catch (IOException e) {
            throw unavailable();
        }
    }

    void discard(Actor actor, ObjectNode metadata) throws IOException {
        Files.deleteIfExists(path(actor,metadata));
    }

    private static Fault unavailable() {
        return new Fault("DEPENDENCY_UNAVAILABLE");
    }
}
