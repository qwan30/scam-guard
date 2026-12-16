# WP06 evidence pipeline progress

The sandbox evidence package is in `pipeline/evidence`. It validates tenant and consent scope, allows only PNG, JPEG and text fixtures, writes quarantine content by digest, strips image metadata, extracts local text spans and inert URLs, reports uncertainty for empty or tiny images, supports cancellation and consent revocation, and prevents a revoked job from publishing READY output. `submit()` runs processing on a bounded local executor. No URL is fetched and no QR value changes a wallet destination.

The initial local suite passed two tests with Pillow 13.0.0. Independent review, event publication, service integration, deletion worker and a larger evidence fixture remain open.
