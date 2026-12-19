import subprocess
import sys
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

qr = subprocess.check_output(
    ["qrencode", "-s", "8", "-o", "-", "https://synthetic.invalid/test"]
)
im = Image.new("RGB", (1250, 420), "white")
im.paste(Image.open(BytesIO(qr)), (950, 100))
ImageDraw.Draw(im).text(
    (40, 120),
    "Chuyển khoản TEST 2026",
    fill="black",
    font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 60),
)
meta = PngImagePlugin.PngInfo()
meta.add_text("Comment", "PRIVATE_CANARY")
im.save(sys.stdout.buffer, sys.argv[1], pnginfo=meta)
