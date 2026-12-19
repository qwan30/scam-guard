import json
import math
import subprocess
import sys
from io import BytesIO

from PIL import Image, ImageOps

LIMIT = 10_000_000
Image.MAX_IMAGE_PIXELS = 16_000_000


def clean(raw, media):
    if len(raw) > LIMIT:
        raise ValueError
    with Image.open(BytesIO(raw), formats=["PNG", "JPEG"]) as src:
        if media and Image.MIME[src.format] != media:
            raise ValueError
        if (
            src.width * src.height > Image.MAX_IMAGE_PIXELS
            or max(src.size) > 8192
            or getattr(src, "is_animated", False)
        ):
            raise ValueError
        if src.format == "JPEG" and not raw.endswith(b"\xff\xd9"):
            raise ValueError
        if src.format == "PNG" and not raw.endswith(
            bytes.fromhex("0000000049454e44ae426082")
        ):
            raise ValueError
        src.verify()
    with Image.open(BytesIO(raw), formats=["PNG", "JPEG"]) as src:
        rgba = ImageOps.exif_transpose(src).convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
        image.thumbnail((3200, 3200))
        output = BytesIO()
        image.save(output, "PNG", compress_level=1)
        return output.getvalue(), rgba.size, image.size


def extract(data, original, scaled):
    qr = subprocess.run(
        ["zbarimg", "-q", "--nodbus", "-Sdisable", "-Sqrcode.enable", "--raw", "-"],
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=5,
    )
    if qr.returncode not in (0, 4):
        raise RuntimeError
    codes = qr.stdout.decode("utf8", "replace").splitlines()
    if len(codes) > 16 or any(len(x) > 2048 for x in codes):
        raise ValueError
    table = subprocess.check_output(
        ["tesseract", "stdin", "stdout", "-l", "vie+eng", "--psm", "11", "tsv"],
        input=data,
        stderr=subprocess.DEVNULL,
        timeout=18,
    )
    words = []
    for line in table.decode("utf8", "replace").splitlines():
        fields = line.split("\t", 11)
        if len(fields) != 12 or fields[0] != "5":
            continue
        text = fields[11].strip()
        if not text:
            continue
        if len(words) >= 1024 or len(text) > 256:
            raise ValueError
        conf = float(fields[10]) / 100
        if not math.isfinite(conf) or not 0 <= conf <= 1:
            raise ValueError
        box = [
            round(int(v) * original[i % 2] / scaled[i % 2])
            for i, v in enumerate(fields[6:10])
        ]
        words.append(dict(text=text, confidence=conf, box=box))
    return words, codes


def main():
    try:
        pixels = clean(
            sys.stdin.buffer.read(LIMIT + 1), sys.argv[1] if len(sys.argv) > 1 else None
        )
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return {"status": "REJECTED", "words": [], "qr": []}
    words, codes = extract(*pixels)
    result = dict(status="CLEAN", words=words, qr=codes)
    if len(json.dumps(result)) > 262144:
        raise ValueError
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(main()))
    except Exception:
        print(json.dumps(dict(status="FAILED", words=[], qr=[])))
