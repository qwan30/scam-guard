# ScamGuard Protect UI

world: calm mobile wallet safety

## Direction

The interface follows the supplied MoMo wallet reference screens. It uses a light mobile-first shell, pastel pink and blue gradients, magenta action color, compact rounded controls, white cards and a persistent mobile navigation bar. Safety language remains calm and explicit.

## Signature move

Each important state keeps a compact status treatment with a plain-language explanation and the next safe action. The same pattern appears across transfer status, scam checks, URL checks and support requests.

## Tokens

- Background `#f7f7fb`, surface `#ffffff`, soft pink `#fde4f1`, soft blue `#e8f4ff`.
- Text `#26242a`, muted `#77747c`, accent `#d41478`, success `#168b67`, warning `#b36b00`, danger `#c83a54`.
- Rounded surfaces use 14px to 24px radii. Controls keep a minimum 48px height.
- Sans-serif UI type uses tabular numerals for money and identifiers.

## Composition

- Pastel gradient app header with brand and environment status.
- Horizontal pill navigation mirrors wallet quick actions.
- Transfer card leads the page with a colored accent strip and a three-step progress indicator.
- Desktop uses a primary work column and a safety rail.
- Mobile collapses to one column and adds a fixed four-item bottom navigation.
- Existing functional IDs and request contracts remain unchanged.

## States

Loading, empty, error, retry, queued, processing, ready, blocked, withdrawn and completed states each have text and a status treatment. A color change never carries meaning alone.

## Motion

Use short opacity and transform transitions for section reveal and status changes. Respect `prefers-reduced-motion` and avoid animation that delays a decision.
