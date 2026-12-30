# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

delegated: existing vanilla HTML, CSS and JavaScript Protect gateway. Preserve the current backend contracts and DOM IDs while improving the interface.

## Users

The primary user is a person using a disposable payment-wallet simulation to decide whether to proceed with a transfer, inspect a recipient, check a suspicious message or link, report a scam, and follow support or appeal requests.

## Product Purpose

ScamGuard helps a person pause before sending money, understand risk signals and choose a safer next action. Success means the user can tell what is happening, why a warning exists, and what to do next without accidentally confirming a transfer or exposing sensitive content.

## Positioning

The product combines a wallet flow with consent-based scam checks, recipient verification, evidence handling, support incidents and appeals in one sandbox that makes the safety boundaries visible.

## Operating Context

The app runs as a local Protect gateway in front of the existing Spring Boot wallet service. It uses synthetic data and Vietnamese copy. The page must work on desktop and mobile widths, with keyboard and screen-reader support.

## Capabilities and Constraints

- Existing wallet, payee, scam-check, URL-scan, evidence, report, incident, notification and appeal actions must keep their current request shapes and DOM IDs.
- The UI must never imply that no detected signal means a URL, message, recipient or transfer is safe.
- Consent and privacy copy must remain explicit before processing user-selected content.
- Risk states must use more than color, and async states must expose loading, error, retry and empty feedback.
- No external UI dependency or live network fetch is required for the redesign.

## Brand Commitments

Keep the ScamGuard name and calm Vietnamese safety voice. Use direct, respectful language and avoid fear-driven claims.

## Evidence on Hand

- `services/protect/index.html`, `style.css`, `app.js` and `checks.js` are the current runnable UI.
- `services/protect/server.py` is the local gateway contract.
- `docs/threat-intel.md` documents the offline URL check and external research references.
- No production customer data, testimonials, conversion claims or real fraud-rate claims are available and must not be invented.

## Product Principles

1. Make the next safe action obvious.
2. Show why a state exists before asking the user to act.
3. Keep consent, privacy and reversibility visible.
4. Calm defaults should carry ordinary states. Warm colors should carry risk or attention.
5. Preserve user control when a response is delayed, stale or uncertain.

## Accessibility & Inclusion

Target WCAG 2.2 AA practices for contrast, keyboard operation, visible focus, 44px touch targets, live status announcements, reduced motion and responsive layouts. Vietnamese text should remain concise and readable at increased text size.
