import subprocess as sp
import json

CMD = "docker run --rm -i --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m --cap-drop ALL --security-opt no-new-privileges --memory 512m --cpus 1 --pids-limit 32 --log-driver none scamguard-decoder:v1".split()


def check(data, kind):
    return json.loads(sp.check_output([*CMD, kind], input=data, timeout=35))


for kind in ("PNG", "JPEG"):
    data = sp.check_output(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "scamguard-decoder:fixtures",
            kind,
        ],
        timeout=20,
    )
    result = check(data, "image/" + kind.lower())
    assert result["status"] == "CLEAN", result["status"]
    assert result["qr"] == ["https://synthetic.invalid/test"]
    text = " ".join(w["text"] for w in result["words"])
    assert "Chuyển khoản" in text and "TEST" in text and "PRIVATE_CANARY" not in text
    print("PASS", kind, "Vietnamese OCR, QR, metadata canary")
assert check(data, "image/png")["status"] == "REJECTED"
assert check(data[:100], "image/jpeg")["status"] == "REJECTED"
assert check(bytes(10000001), "image/png")["status"] == "REJECTED"
print("PASS MIME mismatch, truncated JPEG, oversized input")
