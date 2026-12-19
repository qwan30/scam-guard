# Isolated image reader

Build from this directory and run the synthetic checks.

    docker build --target fixtures -t scamguard-decoder:fixtures .
    docker build -t scamguard-decoder:v1 .
    python verify.py

Use the command in verify.py with an explicit MIME argument and pipe bytes directly. Never log stdout or forward OCR or QR content to a URL. Treat this output as untrusted private data. Use a fresh container per call and enforce the caller timeout and cleanup. A read-only run initially failed because ZBar needs temporary storage. The command provides a 64 MiB tmpfs for that purpose.

CLEAN means a structurally accepted image was converted to fresh pixels and the extractors ran. No antivirus verdict, QR authenticity or safety inference is provided. Empty words or codes give no positive evidence. Coordinates refer to the oriented image before resizing. ZBar raw output is line-separated and cannot distinguish embedded line breaks from multiple codes. Truncated, undecodable or ambiguous QR content must never verify a binding.

## Local build evidence

inventory.txt records the runtime image ID, Debian package versions, trained-data hashes and hashes of the installed notices in /usr/share/doc. The base digest is fixed. Apt repositories can change, so recheck the inventory before accepting another build. The fixture-only stage uses qrencode and DejaVu Sans.

The installed tesseract-ocr-eng and tesseract-ocr-vie notices identify tessdata_fast from https://github.com/tesseract-ocr/tessdata_fast/ and list Apache-2.0 for upstream files. The Tesseract engine notice lists Apache-2.0. The ZBar notice includes LGPL-2.1-or-later terms for the library. See the complete package notices including python3-pil in the image for component-specific terms. These observations identify sources and declarations. They do not establish underlying training data rights, permission to redistribute a combined image or approval to process real customer data.

Local synthetic run with networking disabled

    PASS PNG Vietnamese OCR, QR, metadata canary
    PASS JPEG Vietnamese OCR, QR, metadata canary
    PASS MIME mismatch, truncated JPEG, oversized input

Only the PNG fixture actually carries the comment canary. The tests do not measure OCR accuracy on a held-out dataset.
