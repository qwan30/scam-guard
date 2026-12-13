# DESIGN.md — Sentinel AI

> **Version:** 2.0 — Reference A-first revision; supersedes the previous blended visual direction.
> **Design direction:** Dark Financial Intelligence Workstation / Warm Orange / Transaction-first Exploration
> **Status:** User-selected primary visual reference; proposed implementation tokens and layouts still require validation.
> **Reference A (PRIMARY — visual authority):** `download.webp` — the user-selected transaction timeline and transaction history interface.
> **Reference B (SECONDARY — workflow inspiration only):** `295e50cf6f63aa3ddc0c370fc2d2fb9a.webp` — investigation concepts and decision readiness. Its visual language is not the design baseline.
> **Scope:** Visual system, reusable UI components, interaction patterns, and data visualization rules. Functional requirements, permissions, risk thresholds and model behavior remain governed by the product specification.

## Overview

### Design Philosophy & Brand Identity

Sentinel AI should feel like a professional financial investigation workstation: dark, precise, calm, and information-dense. Its primary purpose is not to display as many metrics as possible, but to help an analyst identify suspicious behavior, reconstruct the sequence of events, inspect supporting evidence, and make a defensible decision.

Reference A is the authoritative visual and layout reference for ALL major screens: separated floating icon rail, bordered rounded application frame, warm orange primary controls, compact two-tier toolbar, charcoal work panels, a large central visualization and a searchable right-side record panel. Reproduce this visual hierarchy consistently across investigation, transactions, and entity exploration. Do not replace it with the red-led card composition of Reference B.

Reference B supplies only optional business interaction patterns: event annotations, supporting evidence, risk score, linked accounts and controlled decision review. Re-skin every such component using Reference A's neutral charcoal, outlined controls, typography and spacing. The case narrative may change the content in the left visualization, but not the shared shell or the primary split-workspace pattern.

The resulting experience combines **financial data density** with **evidence-first decision support**. The default is a focused financial investigation workstation rather than a KPI card dashboard, trading terminal, or cinematic 3D demo.

### Reference Priority (Mandatory)

1. Use Reference A for the application shell, surface palette, panel geometry, borders, buttons, icon treatment, toolbar, data table and chart aesthetic.
2. Use Reference A's dominant visualization + right-side record panel as the default workspace anatomy.
3. Borrow Reference B's functional concepts only where supported by the product specification; adapt them to Reference A's styling and place them in contextual drawers, detail panels or explicit review views.
4. If a visual choice conflicts between references, Reference A wins. Accessibility, truthful data representation, permissions and the product specification override visual imitation.
5. Do not copy the reference's branding, personal data, file names, sample values or unrelated invoice features.

### Reference Analysis

| Design dimension | Reference A (primary) | Reference B (secondary) | Mandatory implementation direction |
|---|---|---|---|
| Canvas | Black canvas, floating charcoal shell | Black canvas with integrated console | A: separated rail and framed shell on black |
| Brand accent | Warm orange controls and active icon outline | Crimson-led case controls | A: orange primary; crimson only for semantic danger |
| Layout | Large left chart and right transaction history | Risk score card grid and decision panel | A: persistent split workspace; B concepts as contextual detail |
| Data visualization | Luminous segmented green/red bars, dotted grid | Annotated risk line and threshold | A chart styling; adapt risk lines and thresholds to charcoal |
| Information hierarchy | Toolbar, record identity, chart, searchable records | Case title, dominant risk value | A: evidence workspace first; risk score as compact context or selected visualization |
| Elevation | Thin visible borders, rounded frames, warm ambient lighting | Tonal risk-tinted cards | A: framed charcoal panels and restrained glow; no dominant red surface |
| Typography | Compact modern sans-serif, understated headings | Larger numerical score | A: compact labels and legible aligned numbers |
| Interaction | Quick action, workspace selector, search, dates, pagination | Escalation, restriction, clearing | A control primitives; B decision actions only where authorized |

**Source fidelity:** The screenshots show only static desktop states. The dominant image colors below are sampled from the uploaded raster images; font family, exact original design tokens, responsive behavior, and hidden states cannot be verified. The normalized tokens, component dimensions, mobile behavior, and workflow rules in this document are proposed implementation choices, not claims about the originals.

### Key Characteristics

- Desktop-first, dark-only baseline; neutral chrome, warm orange interaction accent.
- One main investigative objective per screen; avoid generic KPI card walls.
- Detached rounded icon rail, separately bordered application frame, two-tier header, and a dominant chart + right-side record panel. Decision controls remain contextual.
- A shared timeline links risk events, transactions, entities, and evidence.
- Risk, confidence, data freshness, case status, and financial direction are distinct concepts; never collapse them into one score or color.
- Dense but legible tables, tabular numbers, contextual filtering, and progressive disclosure instead of visualizing every transaction at once.
- Reference A signature: warm ambient shell highlight, orange outlined active icon, dotted chart grid, and luminous rounded data bars. Keep glow restrained and confined to chart marks or active controls; no neon text, glass panels or decorative 3D.
- Evidence and provenance remain accessible from every AI-generated finding. Recommendations do not imply that a decision has already been applied.

### Product Experience

The UI should support the investigative path:

`Identify → Prioritize → Reconstruct → Verify → Decide → Review audit trail`

| Workspace | User question | Primary visual pattern |
|---|---|---|
| Alert / case queue | What needs attention now? | Prioritized, filterable list with severity and assignment |
| Investigation console | What happened, when, and why does it matter? | Left time-based visualization; right transaction/event/evidence list; decision review on demand |
| Transaction explorer | Which movements of money explain the alert? | Aggregated diverging timeline synchronized with a transaction table |
| Entity exploration | Which accounts or entities are related to this case? | Bounded, focused relationship graph and entity inspector |
| Decision review | Is there enough verified evidence to act? | Findings, contradictory or missing evidence, rationale, controlled actions |
| Case history | Who did what, and when? | Append-only chronological activity presentation |

These are proposed UI patterns, not a declaration that every workflow is currently implemented. Only expose routes and controls backed by actual capabilities.

## Colors

### Brand & Accent

Reference A is the color authority. Frequent raster colors sampled from the uploaded image include `#000000` (outer canvas), `#131313` (shell), `#222222` (panels), `#E97407` (orange controls), `#46FF88` (inflow), and `#DF384E` (outflow). Raster compression and glow introduce neighboring colors; these samples are not original Figma tokens.

Preserve the reference's warm-neutral monochrome palette and high-energy data marks. Orange is the ordinary interaction accent. Reference B's crimson-led palette and large red card background must not be imported. Use danger red only as a semantic state. Filled orange buttons use dark labels for contrast; this is a deliberate accessibility adjustment to the screenshot's white labels.

| Token | Value | Use |
|---|---|---|
| `colors.primary` | `#E97407` | Primary ordinary action, active navigation, selected filters |
| `colors.primary-hover` | `#FB8C24` | Hovered primary action |
| `colors.primary-pressed` | `#D96B06` | Pressed primary action |
| `colors.primary-soft` | `#332316` | Selected background, low-emphasis orange tint |
| `colors.on-primary` | `#14100C` | Dark label on filled orange controls |
| `colors.link` | `#FFAC5F` | Inline links and text actions |
| `colors.focus` | `#FFAA55` | Keyboard focus ring |

### Surface

| Token | Value | Use |
|---|---|---|
| `colors.canvas` | `#000000` | Application background |
| `colors.shell` | `#131313` | Sidebar and main application frame |
| `colors.surface` | `#222222` | Main cards, evidence panels, table container |
| `colors.surface-raised` | `#272727` | Toolbar, inputs, selected panel, secondary controls |
| `colors.surface-hover` | `#2D2D2D` | Hovered rows and controls |
| `colors.surface-selected` | `#30251B` | Selected row or entity; pair with accent marker |
| `colors.hairline` | `#3D3D3D` | Decorative separators and panel boundaries |
| `colors.border-strong` | `#505050` | More visible structural boundaries |
| `colors.control-border` | `#737373` | Input or control boundary where needed for visibility |
| `colors.overlay` | `#000000B3` | Modal backdrop |

### Text

| Token | Value | Use |
|---|---|---|
| `colors.ink` | `#F4F4F4` | Headings, primary values, critical text |
| `colors.text` | `#D4D4D4` | Body text, transaction details |
| `colors.muted` | `#A6A6A6` | Metadata, captions, axes, secondary labels |
| `colors.faint` | `#929292` | Low-emphasis but readable placeholder and tertiary text |
| `colors.disabled` | `#64646D` | Disabled controls only; never essential data |
| `colors.inverse` | `#FFFFFF` | Text on dark, strongly colored action fills when contrast permits |

### Semantic Colors

| Token family | Foreground | Soft background | Meaning |
|---|---|---|---|
| `colors.danger` | `#FF6879` | `#2A1518` | High/critical risk, destructive or restrictive action |
| `colors.warning` | `#F3B740` | `#302617` | Review needed, caution, pending verification |
| `colors.success` | `#4FD19A` | `#142B23` | Verified, successful, confirmed safe outcome where supported |
| `colors.info` | `#8AB4F8` | `#172438` | Informational, model-generated, or unverified context |
| `colors.neutral` | `#A6A6A6` | `#242428` | Unknown, unassigned, inactive, or neutral status |
| `colors.danger-action` | `#B91F34` | — | Filled high-impact action, with white text |
| `colors.danger-action-hover` | `#C42239` | — | Hovered high-impact action, with white text |

A case's lifecycle status is independent of its risk severity. For example, `In review` does not automatically mean `High risk`; `Closed` does not automatically mean `Safe`.

Severity mapping is a presentation mapping for values returned by the system, not an algorithm or new business threshold. Unknown or missing severity uses the neutral state, not green.

### Data Visualization Palette

| Token | Value | Use |
|---|---|---|
| `chart.inflow` | `#46FF88` | Incoming amount above zero |
| `chart.outflow` | `#DF384E` | Outgoing amount below zero |
| `chart.risk` | `#FF6879` | Risk score series and confirmed risk-event markers |
| `chart.threshold` | `#F3B740` | Configured review threshold, dashed |
| `chart.baseline` | `#D4D4D4` | Baseline or historical comparison |
| `chart.selected` | `#FFAC5F` | Selected event or entity |
| `chart.grid` | `#484848` | Low-contrast grid lines |
| `chart.axis` | `#A6A6A6` | Axis labels and ticks |
| `chart.edge` | `#62626D` | Neutral graph edges |
| `chart.unknown` | `#929292` | Unknown, incomplete, or unclassified series |

Green/red in a transaction chart encode direction only, not whether a transaction is legitimate or fraudulent. Use a local legend, explicit signs, and independent risk badges. Evidence confidence is neutral or informational unless a separate verification status justifies success green. Never label confidence as safety.

### Color Principles

- Orange identifies the interaction layer; red communicates danger or high-impact operations. Amber communicates caution, not selection.
- Use explicit text and/or icons in addition to color for every meaningful status.
- Reserve colored backgrounds for active selection and compact risk badges/callouts. Keep full-size panels charcoal, including risk timeline panels.
- Target WCAG AA contrast (4.5:1 for normal text, 3:1 for large text and relevant non-text controls). Validate final composited states, charts, and focus indicators in the implemented UI.
- Preserve Reference A's luminous chart character using a restrained static halo on data bars: 0 0 6px at up to 20% opacity, increased to 30% only on the selected mark. Render crisp opaque cores and labels; allow glow to be disabled for dense or reduced-effects views. The data geometry must remain unchanged.
- Use the exact orange fill for primary controls; a subtle dark-orange outer keyline may reinforce its visual identity. Never rely on glow alone for focus or selection.

## Typography

### Font Family

Use **Inter** as the proposed default UI typeface, approximating Reference A's compact modern sans-serif. The exact original font cannot be established from the raster image. Use Inter for all core controls and panels; avoid oversized headline treatments from Reference B.

```css
--font-sans: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
--font-mono: "IBM Plex Mono", ui-monospace, SFMono-Regular, Consolas, monospace;
font-variant-numeric: tabular-nums lining-nums;
```

Use mono for identifiers, technical hashes, and selected machine-readable evidence, not all table text. Inter tabular numerals are sufficient for most financial values. Verify Vietnamese diacritics and locale-specific formatting if Vietnamese UI is supported.

### Hierarchy

| Token | Size | Weight | Line height | Letter spacing | Use |
|---|---:|---:|---:|---:|---|
| `typography.metric-display` | 36px | 650 | 1.1 | -0.025em | Principal value only in a dedicated review or detail view |
| `typography.metric` | 32px | 650 | 1.15 | -0.025em | Important amounts, evidence totals |
| `typography.page-title` | 20px | 600 | 1.3 | -0.01em | Workspace or case title in the second toolbar |
| `typography.heading` | 15px | 500 | 1.4 | 0 | Major panel title; match Reference A's understated labels |
| `typography.title` | 15px | 600 | 1.4 | 0 | Component heading, emphasized row label |
| `typography.body` | 14px | 400 | 1.5 | 0 | Standard text |
| `typography.body-medium` | 14px | 500 | 1.5 | 0 | Table cells, controls, selected labels |
| `typography.ui` | 13px | 500 | 1.4 | 0 | Filters, labels, secondary controls |
| `typography.caption` | 12px | 400 | 1.45 | 0 | Metadata, axis labels, provenance |
| `typography.badge` | 12px | 600 | 1.3 | 0 | Severity/status badges |
| `typography.mono` | 12px | 400 | 1.5 | 0 | IDs and technical evidence |

### Principles

- Use at most one metric-display value per primary investigation view; make its unit, scale, timestamp, and meaning visible.
- Avoid making every value bold; contrast in hierarchy communicates priority better than uniform weight.
- Right-align amounts and comparable numeric values. Preserve decimal precision where it is relevant; display full values on inspection rather than silently rounding evidence.
- Truncate long identifiers in tables only with a reliable full-value reveal and accessible copy action.
- Use explicit local or UTC time labels. Do not mix timezones silently. Display currency codes when multiple currencies appear.
- Avoid uppercase paragraphs and labels smaller than 12px in primary workflows.

### Note on Font Substitutes

Use the system sans-serif stack as the fallback. If a variable font is unavailable, map 650 to 600 or 700 consistently; do not simulate hierarchy with dozens of near-identical styles.

## Layout

### Spacing System

Use a 4px base grid with 8px as the normal structural increment. Tight 4px and 6px spacing are for icon/label grouping; larger spacing separates evidence modules.

| Token | Value | Use |
|---|---:|---|
| `spacing.xxs` | 2px | Fine alignment |
| `spacing.xs` | 4px | Icon-to-label, compact chip gaps |
| `spacing.sm` | 8px | Toolbar gaps, inline controls |
| `spacing.md` | 12px | Compact control padding, card interior gaps |
| `spacing.lg` | 16px | Panel padding and standard grid gap |
| `spacing.xl` | 20px | Comfortable panel padding |
| `spacing.xxl` | 24px | Page padding and section separation |
| `spacing.xxxl` | 32px | Major section separation |
| `spacing.4xl` | 40px | Rare large separation |

### Grid & Container

- Outer application canvas: black, with 16–24px desktop inset around the floating rail and main shell (32–44px optional on very wide screens). Do not use an edge-to-edge generic dashboard shell at desktop sizes.
- Navigation rail: 72–80px collapsed, 20–24px radius, 1px visible neutral border, 12px gap from the main shell. Keep icons centered vertically in 44px hit areas; active icon has an orange double-keyline treatment. Optional expanded navigation may be 224px when useful.
- Main application frame: 20–24px radius, `colors.shell`, 1px border, clipping internal surfaces without clipping focus indicators. Fill remaining viewport width; avoid unnecessary dead space.
- Global header: 64–72px; left Quick action and workspace selector, right profile and supported utilities. Add a separate 56–64px page-context toolbar below it: back, case/file/entity title, contextual actions. Both rows are separated by a subtle hairline where needed.
- Main content padding: 16–20px desktop; 12–16px smaller screens. Grid gap: 12–16px. All grid children use `min-width: 0`.
- Default investigation and transaction explorer: two aligned, full-height work panels at approximately 62:38 (or 60:40). Left panel holds the selected timeline/graph; right panel holds searchable transaction history, event history or supporting evidence list. Target a right panel minimum of 340px when space permits. Use an expanded table mode for deep review.
- Risk and decision detail are contextual. A decision inspector opens as a drawer, replaces the right panel after explicit user action, or occupies a dedicated review view; do not add a permanent third column or substitute a risk KPI grid for the default workspace.
- Queues and administrative pages may use a full-width table within the same framed application shell. Do not force a chart when it has no investigative purpose.

#### Primary Workspace — Desktop Anatomy

```text
  +--------+  +------------------------------------------------------------+
  |  Logo  |  | [Quick action v] [Workspace v]                   [Profile] |
  |  ----  |  +------------------------------------------------------------+
  |  Home  |  | [Back] Case / entity / record          [Canvas] [Actions] |
  |  Cases |  | +-----------------------------------+ +------------------+ |
  |  [Tx]  |  | | Timeline / graph  [Date range]    | | Record history   | |
  |  Graph |  | |                                   | | [Search] [Filter]| |
  |  Audit |  | |   Primary visualization           | | Sortable table   | |
  |        |  | |   (approx. 62% of workspace)      | | Relevant records | |
  |        |  | |                                   | | (approx. 38%)    | |
  |  Help  |  | | Scope / legend / resolution       | | Selected detail  | |
  |  Gear  |  | +-----------------------------------+ +------------------+ |
  +--------+  +------------------------------------------------------------+
```

The actual navigation items, toolbar actions and record columns depend on the product specification. The outline is the visual contract, not a new feature list.

#### Investigation Mode — Same Shell, Different Content

| Region | Transaction exploration | Case investigation | Entity exploration |
|---|---|---|---|
| Context toolbar | Selected account / time range | Case identity and compact severity badge | Selected entity / relationship scope |
| Main visualization | Diverging inflow/outflow timeline | Risk event timeline or transaction timeline, switchable where supported | Focused relationship graph or event timeline |
| Right panel | Searchable transaction history | Relevant transactions, event history or evidence list | Related entities / exact relationship records |
| Contextual detail | Transaction/source inspector | Evidence and decision review | Entity/source inspector |

A risk line, evidence card or decision action borrowed from Reference B must fit this same shell, neutral panel treatment and orange interaction system. Keep the user's current time scope and selected record when switching modes. A separate decision review view is allowed when the task requires more space.

#### CSS Layout Baseline (Illustrative)

```css
.app-viewport {
  display: grid;
  grid-template-columns: 76px minmax(0, 1fr);
  gap: 12px;
  padding: 20px;
  min-height: 100dvh;
  background: var(--color-canvas);
}
.app-rail, .app-frame {
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-shell);
  background: var(--color-shell);
  min-width: 0;
}
.workbench {
  display: grid;
  grid-template-columns: minmax(0, 62fr) minmax(340px, 38fr);
  gap: 12px;
  padding: 16px;
}
@media (max-width: 1100px) {
  .workbench { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 767px) {
  .app-viewport { grid-template-columns: minmax(0, 1fr); padding: 0; }
  .app-frame { border-radius: 0; }
  .app-rail { display: none; } /* Render equivalent accessible mobile navigation separately. */
}
```


### Whitespace Philosophy

Reference A uses a small number of large work surfaces rather than many small cards. Preserve its compact 12–16px panel gutters, 12–20px interiors, and visible borders. Give charts and tables more vertical space than toolbar chrome. Avoid nested cards unless they form a real interaction boundary.

### Responsive Strategy

#### Breakpoints

| Name | Width | Key changes |
|---|---|---|
| Mobile | <768px | Single-column reading/review mode, navigation drawer, collapsible evidence, full-screen inspector |
| Tablet | 768–1023px | Compact rail; one primary workspace; inspector opens as a drawer |
| Laptop | 1024–1279px | Compact rail; split workbench above 1100px when minimum widths allow, otherwise stack visualization and history |
| Desktop | 1280–1599px | Detached rail, framed application shell, 62:38 visualization/history split |
| Wide | >=1600px | Larger chart/history panels; optional expanded navigation or wider outer margin; keep reading widths comfortable |

Desktop is the full investigation baseline. Mobile is not assumed to support every dense workflow; do not silently hide evidence or enable high-impact operations in an unsupported mode.

#### Touch Targets

- Standard desktop controls: 36–40px high; compact table action icons can use smaller visual glyphs with sufficiently large hit areas and spacing.
- Touch controls: aim for at least 44x44px hit areas.
- Keyboard navigation must reach every interactive table, timeline, graph, and inspector action. Visible focus must not be clipped.

#### Collapsing Strategy

Collapse labels before removing navigation. Open decision review in a contextual drawer or full-screen sheet, with the record history preserved in view state. Stack cards before shrinking charts into unreadable areas. Preserve the selected case, time range, filters, scroll position where practical, and focus when layout changes. Make pinned filters discoverable on narrow screens.

#### Image Behavior

Images are supporting evidence, not decoration. Use small circular avatars only when identity data is available and authorized; otherwise use neutral initials or an entity icon. Preserve aspect ratio of documents and attachments, support contained previews, and never crop evidence without a clear full-view option. Maps should show only relevant verified locations and allow a text equivalent; do not use a map as proof of fraud by itself.

### Dense Data & Progressive Disclosure

The transaction volume can be much larger than any single screen or graph can represent. The UI must not render a global transaction network as the default investigation view.

| Level | What the user sees | Interaction |
|---|---|---|
| Overview | Time-bucketed amounts, counts, and event summaries | Choose a range or suspicious interval |
| Investigation scope | Relevant account/entity group and ranked or filtered events | Select a case, pattern, or entity |
| Focused graph | A bounded relationship subgraph around the selected entity | Expand neighbors, filter types, inspect edge |
| Evidence | Exact transactions and source records | Inspect, copy, compare, open source |

- Aggregate server-side by the selected time window and resolution where the API supports it; label aggregation and units explicitly.
- Use paginated or virtualized tables, stable sorting, and server-side filters for large result sets.
- Suggested initial graph budget: 30–50 visible nodes and roughly 100 visible edges; tune with real data and performance measurements. These are UI defaults, not backend limits.
- Show hidden/aggregated relationship counts and support controlled expansion. Do not present a truncated subgraph as the complete network.
- Maintain a single shared selection across timeline, table, graph, and inspector. Selection should not silently modify the global filter; make filter changes explicit.

## Elevation & Depth

### Elevation Levels

Depth follows Reference A: true-black outer canvas, separate framed charcoal shell and rail, visibly bordered work panels, and minimal static accent highlights. Keep shadows limited to floating controls.

| Level | Treatment | Use |
|---|---|---|
| 0 | `colors.canvas`, no shadow | Viewport background |
| 1 | `colors.shell`, optional 1px hairline | Application shell, navigation, global header |
| 2 | `colors.surface`, 1px `colors.hairline` | Evidence panels, table containers, timeline cards |
| 3 | `colors.surface-raised`, 1px border | Inputs, toolbar, selected detail blocks |
| 4 | Raised surface + `shadow.popover` | Menus, dropdowns, tooltips |
| 5 | Surface + `shadow.modal` + overlay | Modal, contextual drawer |

| Token | Value |
|---|---|
| `shadow.none` | `none` |
| `shadow.popover` | `0 8px 24px rgba(0,0,0,0.32)` |
| `shadow.modal` | `0 20px 60px rgba(0,0,0,0.48)` |
| `shadow.focus` | `0 0 0 2px #FFAA55` |

### Decorative Depth

Reference A's ambient warmth is part of the visual identity. Permit one subtle, static radial orange highlight near the upper shell: `radial-gradient(ellipse at 72% 0%, rgba(233,116,7,0.08), transparent 55%)`. Keep the panels opaque charcoal, and never allow the highlight to reduce text contrast.

A faint background grid can appear only in the outer desktop margin (1px lines at <= 5% white opacity, approximately 80px spacing); it is optional and must disappear in narrow layouts. Inside charts, use low-contrast dotted data grid lines, not ornamental grids. Retain subtle keylines on active orange controls and the chart glow defined in Colors. Do not use a red-tinted full-size risk panel; danger tint belongs to small badges or evidence callouts. No decorative particles, glassmorphism, continuous glow animation or strong gradients.

## Shapes

### Border Radius Scale

| Token | Value | Use |
|---|---:|---|
| `rounded.xs` | 4px | Event markers, compact labels, inner chart bars |
| `rounded.sm` | 6px | Table selection, compact controls |
| `rounded.md` | 8px | Inputs, standard buttons, icon buttons |
| `rounded.lg` | 10px | Toolbar groups, small evidence blocks |
| `rounded.xl` | 12px | Small panels, table internals and toolbar groups |
| `rounded.card` | 16px | Main chart/history panels, decision inspector, modal |
| `rounded.shell` | 24px | Detached desktop rail and main application frame |
| `rounded.full` | 999px | Status pills, avatars, node markers |

Use modest radius and a consistent 1px border. Avoid excessive pill-shaped controls for ordinary actions; reserve pills for short status labels, filters, and compact badges.

### Photography Geometry

- Person avatar: circle, 32–40px in case header; 24px for compact list.
- Entity type: 32px rounded square or distinct graph shape, not a fabricated human image.
- Evidence preview: 8–12px radius, contained image, visible attachment metadata.
- Graph nodes: circle for person/account by default; use a documented distinct icon or shape for device, merchant, and other supported types. Do not infer entity type from color alone.

## Components

### Component Specification Contract

Every reusable component should have a stable name, purpose, token references, size, state behavior, accessibility requirements, and any meaningful data or interaction contract. Component variants share primitives instead of creating one-off copies.

| Shared property | Definition |
|---|---|
| `backgroundColor`, `textColor`, `borderColor` | Semantic color token references |
| `typography`, `rounded`, `padding`, `gap` | Foundation token references |
| `minHeight`, `width`, `overflow` | Layout and density constraints |
| `states` | Default, hover, active/pressed, focus-visible, disabled; loading/error where applicable |
| `variants` | Meaningful semantic or size differences |
| `accessibility` | Accessible name, keyboard behavior, focus, status announcements |
| `dataContract` | Required fields, missing data, units, timestamps, provenance |
| `interaction` | Selection, navigation, mutation, confirmation, success/failure behavior |

### Buttons

| Component | Visual specification | Use |
|---|---|---|
| `button-primary` | `colors.primary`, `colors.on-primary`, `rounded.md`, 36–40px height, 12–16px horizontal padding; optional subtle orange outer keyline | Ordinary primary action: Quick action, export where primary, apply filters, open review |
| `button-secondary` | Raised surface, primary text, control border, same sizing | Download, edit, alternative actions |
| `button-ghost` | Transparent, muted text, hover surface | Low-emphasis toolbar action |
| `button-icon` | 36–40px hit area, 16–18px outline icon, tooltip and accessible label | Search, expand, copy, more actions |
| `button-danger` | `colors.danger-action`, white text, standard radius | Escalation when used as a high-impact operation, restriction or other authorized high-impact action |
| `button-danger-outline` | Transparent, danger text and border | Secondary high-impact action |

Use a spinner and stable button width during submission; prevent duplicate mutations while pending. Do not automatically style a destructive action as ordinary orange. Button text must describe the actual action, not an ambiguous `Confirm` alone.

### Navigation

**`sidebar-rail`** — detached 72–80px rounded rail with 1px border and 44px icon targets. Place the brand mark at the top, a separator below it, centered thin outline icons, and secondary help/settings near the bottom. Active item uses a dark fill, 1px orange outline and a subtle outer orange keyline (not a large filled orange rectangle). Labels are visible when expanded; collapsed items retain tooltips and accessible names.

**`top-nav`** — 64–72px application header, orange Quick action button and outlined workspace selector on the left, profile/utility cluster on the right. Use the second context toolbar for back navigation, title and contextual utilities. Only show implemented actions; do not add fake global search or copy invoice-specific actions.

**`case-header`** — case identifier, entity or account title, risk severity, lifecycle status, owner, and last-updated time. Chips summarize actual signals but do not imply that allegations are confirmed. Preserve visible case identity when switching detail tabs.

**`tabs`** — text labels, subtle bottom border or orange selected indicator, keyboard navigation, no ornamental pill backgrounds on every tab. Use only when views are parallel, not for sequential mandatory steps.

**`breadcrumb`** — compact path from queue to case and selected entity. Preserve list filter state on return.

### Inputs & Forms

| Component | Visual specification | Interaction |
|---|---|---|
| `text-input` | 36–40px, `surface-raised`, `control-border`, `rounded.md`, body text | Visible label, placeholder optional, focus ring |
| `search-input` | Same as input, search icon, clear action | Debounced server search where appropriate, announce result count |
| `select` / `combobox` | Standard input surface and chevron | Keyboard options, explicit selected value, empty state |
| `date-range-picker` | Two visible dates or one compact range; explicit timezone | Apply/cancel, clear/reset, validate chronological order |
| `filter-chip` | 28–32px, neutral outline, orange tint when selected | Label plus selected state; remove action if removable |
| `textarea` | Raised surface, clear label and optional character count | Case notes, decision rationale; accessible error message |
| `switch` / `checkbox` | Clear track/indicator with text label | Only binary settings or row selection; never use green to imply an unrelated verified state |

`filter-bar` groups time range, entity, transaction direction, case status, risk level, and other supported filters. Show active-filter count and an explicit reset. Avoid sending a request for every keystroke or intermediate date-picker change. Preserve filter state in the URL or view state when appropriate.

### Pills & Badges

**`severity-badge`** — semantic text, soft background, short label (`Critical`, `High`, `Medium`, `Low`, `Unknown`) only when supplied or mapped by approved rules. Use warning for medium, danger for high/critical, and neutral for unknown; low severity must not be confused with a verified safe outcome. Add label/icon instead of relying on hue alone.

**`case-status-badge`** — lifecycle state, e.g. `In review`, `Assigned`, `Closed`, when supported by the case model. A state label is not a severity label.

**`direction-badge`** — `Inflow` / `Outflow`, signed or directional icon, local legend. Direction color never constitutes a fraud label.

**`evidence-status-badge`** — `Verified`, `Unverified`, `Missing`, `Conflicting`, or other backend-supported status. Unknown evidence must not appear as verified.

**`freshness-badge`** — `Live`, `Delayed`, `Stale`, or timestamped snapshot only when warranted by actual data. Never fabricate live status.

**`pill-outline`** — neutral 1px border, 12px labels, 24–28px height. Useful for filters and short metadata.

### Cards & Containers

| Component | Purpose and visual treatment |
|---|---|
| `panel` | `#222222` standard surface, 1px visible hairline, `rounded.card`, 12–16px padding; one heading and a clear body |
| `metric-card` | Neutral panel; metric 24–32px, label, unit, time context; avoid displaying disconnected KPIs |
| `risk-score-card` | Compact score with scale, severity, trend, source/time, neutral charcoal; danger tint limited to badge/callout. Dedicated review may enlarge the score. |
| `event-card` | Event icon, timestamp, concise observed event, entity, source link, evidence status |
| `evidence-card` | Finding, supporting source records, status, reason, contradictions or limitations, inspect action |
| `linked-accounts-card` | Compact list of authorized related accounts, relation type, relevant balance/exposure if available |
| `location-evidence-card` | Optional location/time comparison with distance and source; text alternative to map; mark uncertainty |
| `decision-panel` | Contextual drawer, explicitly selected right-panel mode or dedicated review view; evidence completeness, recommendation, rationale, status and permitted actions |
| `entity-inspector` | Selected entity metadata, related cases/transactions, links to sources; clear navigation back |
| `modal-card` | Raised surface, clear heading, explanatory copy, actions, focus containment and return |
| `drawer` | Contextual detail without losing workspace state; standard desktop width 360–440px |
| `toast` | Compact low-disruption feedback; use explicit success/error text; no essential evidence solely in toast |

The impossible-travel, risk score, and account panels are inspired by Reference B, not proof that Sentinel implements those detectors. Render them only when the data and feature exist. Do not copy reference users, transactions, amounts, or example scores as real case data.

### Data Tables & Lists

**`data-table`** — transaction history, case queue, entity list, and source records.

- Container uses `colors.surface`, 1px visible hairline, `rounded.card`; header toolbar has title, search and supported actions as in Reference A; sticky table headings where useful.
- Header: 36–40px, 12–13px medium text, clear sortable controls and sort direction. Rows: 44px default; 36px compact mode optional for desktop.
- Use a strong divider below the header, subtle row separators or spacing, and a neutral hover (`#2D2D2D`). Optional alternating row surfaces must remain subtle. Selected row uses `surface-selected` plus an orange marker. Compact outline badges use a tiny semantic dot and text, as in Reference A. Do not fill a whole row red merely for a risk flag.
- Suggested transaction columns: timestamp, transaction ID, direction, counterparty, amount/currency, status, risk/evidence indicator, and inspect action. Show only supported fields; allow column visibility control for secondary metadata.
- Right-align numeric columns and use tabular numerals. Keep unit and precision; display `Unknown` or an em dash for missing values, never a fabricated zero.
- Pagination or virtualization must preserve focus, sorting, selected entity, and filter state. Display total count only when actually available; otherwise show the loaded range or next page availability.
- Support a full-width table view for deep review; the narrow side table is a preview, not the only way to inspect evidence.

### Data Visualization & Investigation Components

#### `transaction-timeline`

Based on Reference A's diverging chart. Render time-bucketed incoming amounts above zero and outgoing amounts below zero, with a visible zero line and labeled local legend. If a bucket is segmented, segments must represent an explicitly labeled category or aggregation, not arbitrary decoration.

- The chart is the main left-side work surface, with a compact title/date-range toolbar, dotted horizontal grid, visible central zero baseline, date labels at bottom, and scope/resolution controls in the footer. Target 420–640px chart height on desktop where available; use dynamic bins for the selected date range.
- Bars use bright `chart.inflow` / `chart.outflow` colors, 4–6px rounded outer ends, and 3–4px gaps between genuinely distinct stacked categories. Apply the restrained static chart halo from Colors. Keep positive and negative magnitude scales consistent and label exact amounts on demand. Avoid rounded gaps or glow that visually alter the measured magnitude.
- Display units, date/timezone, bin size, and active scope. Use no more ticks or labels than the screen can accommodate.
- Hover/focus tooltip: bucket timestamp/range, total inflow, total outflow, counts, and any actual relevant risk-event count.
- Click or keyboard select a bucket to highlight matching table records and expose an explicit filter/drill-down action.
- Keep the axis scale truthful; do not show equal-height decorative blocks that distort magnitudes. Use a table fallback for exact values.

#### `risk-timeline`

Reference B supplies the risk-event annotation concept only. Render this as an alternate visualization inside the same charcoal main chart panel from Reference A, with dotted grid, compact toolbar, neutral baseline, restrained red risk line and orange selected marker. Do not import the large red card background or a dominant oversized score. Use a time axis, score scale, configured review threshold and annotated events. Explain what was observed and when, without claiming causation unless supported.

- Show current score and denominator only if a valid scale exists. Show source, timestamp and threshold definition; mark a threshold as unavailable when absent.
- Render score gaps as gaps. No smoothing or extrapolation that implies unobserved data. Use a step line only if the score is piecewise constant between observations by definition.
- Label important events directly when space permits; aggregate crowded markers and expand on inspection.
- Selecting an event updates the shared inspector and relevant evidence; it does not execute a case decision.

#### `relationship-graph`

A proposed extension of Reference B's linked-entity concept for investigation, not a graph visible in either source image. A two-dimensional, on-demand subgraph is the baseline; a global or 3D graph is not required.

- Start with the selected account or entity and its most relevant bounded neighbors. Label aggregation and display counts of hidden relationships.
- Node: icon/shape by entity type, readable label on selection, optional verified severity ring. Edge: neutral line, direction arrow where meaningful, selected edge orange, typed label on demand.
- Cluster repetitive neighbors by type or meaningful relationship. Expand one cluster or neighborhood at a time; allow time range, relationship type, and direction filters.
- Provide zoom, pan, fit, reset, selection, and keyboard-accessible alternative entity/edge list. Do not rely solely on canvas hover.
- Edge inspection reveals exact underlying transaction records or relationship evidence. Correlation or a shared device is not automatically proof of fraud.
- Use stable layout where feasible to maintain the analyst's spatial context. Avoid continuously moving nodes or unnecessary physics animation.

#### `decision-readiness`

Based on Reference B's review concepts, but styled entirely as Reference A: neutral charcoal, orange ordinary controls, compact outlined status badges and thin borders. Open only when the analyst explicitly enters decision review; keep transaction/event history as the default right-side panel. Organize in this order: case priority/owner/update time; evidence coverage and contradictions; recommendation with reason and source links; explicit pending actions.

- Display risk score separately from AI confidence and evidence completeness. Define each metric and its source. A percentage is shown only if a meaningful, available measurement exists.
- Confidence must not be presented as certainty or probability of fraud unless the model explicitly defines and validates that quantity.
- If material evidence is missing, show the gap and available review paths rather than a fabricated readiness percentage.
- Suggested actions such as `Request review`, `Escalate case`, `Restrict account`, or `Clear alert` appear only when supported and permitted. Distinguish recommendation from execution.
- High-impact actions require an explicit review/confirmation step, clear target and consequences, a reason where required, permission checks, and an auditable outcome. Design must not bypass server-side rules or introduce unsupported automatic blocking.

#### `activity-timeline`

Chronological case history including supported actions, actor, timestamp/timezone, outcome and reason. Distinguish AI suggestions from human and system actions. No editable presentation of an immutable record; corrections should be represented by authorized subsequent events.

### Interaction States

| State | Required treatment |
|---|---|
| Default | Token-based neutral surface and readable text |
| Hover | Subtle surface change; no layout shift |
| Active / pressed | Darker fill or accent indicator |
| Selected | Persistent accent marker, state label where useful; independent of hover |
| Focus-visible | 2px visible ring with sufficient contrast and offset where needed |
| Disabled | Clearly unavailable, with reason when useful; no action |
| Loading | Stable dimensions, skeleton or spinner, accessible busy state |
| Empty | Distinguish no records, no filter match, no selection, and insufficient evidence |
| Error | Clear failure context, retry when safe, preserve entered data and scope |
| Partial / stale | Label last successful update and unavailable section; do not substitute fabricated values |

### Iconography

Use one consistent outline icon library (proposed: Lucide). Sizes: 16px inline, 18–20px standard controls, 22–24px rail or major context. Use consistent 1.5–2px strokes, rounded joins where available, and meaningful labels for icon-only controls. Do not mix emoji, outline, filled, and 3D icon sets arbitrarily. Status icons must reinforce text, not replace it.

### Motion & Animation

- `motion.fast`: 120ms; hover and button states.
- `motion.normal`: 180ms; small drawers, selection, menus.
- `motion.slow`: 240ms; larger contextual transitions.
- Use ease-out for entry and avoid overshoot. Respect `prefers-reduced-motion` and provide a non-animated state for graphs and chart updates.
- Preserve position and selection during refresh. No pulsing risk score, infinite glowing borders, count-up metrics, or motion that delays a review action.

### Examples (Illustrative)

These examples describe reusable assembly patterns, not additional features or required screens. They should compose the tokens and primitives above rather than invent new styling.

| Example component | Composition |
|---|---|
| `ex-app-shell` | Detached rounded sidebar rail + framed app + global header + context toolbar |
| `ex-case-queue` | Filter bar + data table + optional case preview |
| `ex-investigation-console` | Case context + large timeline/graph + right event/transaction/evidence history; contextual review on demand |
| `ex-transaction-explorer` | Filter bar + transaction timeline + transaction history + selected record |
| `ex-entity-explorer` | Scoped graph + entity list + inspector |
| `ex-evidence-review` | Evidence card + source preview + status + related records |
| `ex-auth-form-card` | Panel + inputs + primary action + accessible validation |
| `ex-confirm-action` | Modal + target summary + rationale + explicit action/cancel |
| `ex-empty-state-card` | Panel + contextual message + appropriate next step |
| `ex-toast` | Toast + icon + concise status text; action only when useful |

### Implementation & Token Integration

Keep the semantic token names consistent across CSS variables, theme configuration, and component styles. Do not scatter raw hex values through feature components. Example baseline:

```css
:root {
  color-scheme: dark;
  --color-canvas: #000000;
  --color-shell: #131313;
  --color-surface: #222222;
  --color-surface-raised: #272727;
  --color-hairline: #3D3D3D;
  --color-control-border: #737373;
  --color-ink: #f4f4f4;
  --color-text: #d4d4d4;
  --color-muted: #a6a6a6;
  --color-primary: #e97407;
  --color-on-primary: #14100c;
  --color-danger: #ff6879;
  --color-danger-action: #b91f34;
  --color-warning: #f3b740;
  --color-success: #4fd19a;
  --color-info: #8ab4f8;
  --radius-control: 8px;
  --radius-panel: 16px;
  --radius-shell: 24px;
  --chart-inflow: #46ff88;
  --chart-outflow: #df384e;
  --chart-grid: #484848;
  --radius-card: 16px;
  --space-unit: 4px;
  --focus-ring: #ffaa55;
}
```

This is an illustrative subset; the tables in this document define the full proposed baseline. Extend the existing frontend's theme mechanism rather than adding a parallel styling framework. Chart libraries and graph renderers are implementation choices; use shared tokens and accessible alternatives irrespective of library.

## Do's and Don'ts

### Do

- Put the analyst's investigative question before decorative visual elements. Each screen must make the next useful action clear.
- Treat Reference A as the primary visual and layout authority across every module. Borrow Reference B's evidence/decision concepts only when supported, and re-skin them within Reference A's workbench.
- Use orange for normal interaction, crimson for actual danger, amber for review, and green for explicitly defined positive states or inflow within its own chart legend.
- Keep the main timeline, transaction table, graph and inspector synchronized through clear selection and explicit scope changes.
- Show bounded, relevant graph neighborhoods, aggregated time buckets, and exact drill-down records. Communicate what is filtered, hidden, or incomplete.
- Give every displayed score a definition, scale, source and timestamp when available. Separate observed facts from inferred conclusions and AI recommendations.
- Prioritize legible tables, aligned amounts, keyboard support, focus states, and stable loading layouts.
- Surface missing and contradictory evidence, data freshness, and permission constraints rather than hiding them.
- Preserve context when navigating between cases, entities, transactions and evidence.
- Treat consequential decisions as deliberate, permission-checked and auditable operations, governed by the product specification.

### Don't

- Do not turn the product into a generic KPI dashboard or visualize the entire transaction network by default.
- Do not copy reference-specific names, dates, numbers, logos, or unverified visual claims into production.
- Do not equate an outgoing transaction with fraud, an incoming transaction with safety, high confidence with correctness, or a closed case with innocence.
- Do not invent risk thresholds, percentages, explanations, account balances, timestamps, or data completeness to fill an empty card.
- Do not use orange and red interchangeably for every CTA or use color as the only severity indicator.
- Do not import Reference B's red-tinted risk card composition, oversized risk score, or default decision-first layout.
- Do not add heavy glow, decorative 3D, animated particles, strong gradients or shadow to compensate for unclear data hierarchy. Reference A's faint ambient shell warmth and restrained static chart glow are permitted.
- Do not shrink labels to fit more panels or hide essential transaction fields behind inaccessible hover states.
- Do not silently truncate graph neighborhoods, paginate without scope context, or reset filters when inspecting evidence.
- Do not automatically execute a recommendation or claim an operation succeeded before the actual system confirms it.
- Do not duplicate foundations or create one-off card variations for every feature.

### Design Acceptance Checklist

- [ ] Screens use the shared palette, typography, spacing and shape tokens.
- [ ] Desktop shows a detached bordered icon rail, separate rounded application frame, two-tier toolbar and dominant chart/record split wherever investigative work requires it.
- [ ] Transaction history is the default secondary panel; decision review is contextual. Risk modules use charcoal surfaces, not Reference B's crimson visual language.
- [ ] Orange keylines, panel borders, dotted chart grid and restrained luminous data bars visibly match Reference A while preserving readability.
- [ ] A reviewer can distinguish ordinary selection, warning, risk severity, and transaction direction without relying on color alone.
- [ ] The investigation console answers what happened, when, which evidence supports it, what is uncertain, and what action is available.
- [ ] Timeline, table, and graph use the same scope and expose their selection, aggregation, and data limits.
- [ ] Large datasets can be explored without rendering the full network or all rows; performance is verified with representative data.
- [ ] Every score and financial value has meaningful units, provenance and freshness where supported.
- [ ] Loading, empty, missing, partial, stale, error, disabled and permission-denied states are designed, not left blank.
- [ ] Keyboard operation, focus return, text contrast, chart alternatives, and reduced motion are verified in the implemented UI.
- [ ] Responsive layouts retain evidence and context; unsupported actions are explicitly unavailable.
- [ ] Case actions follow product permissions, confirmations, and audit requirements; AI output is not silently applied.

---

**Design decision summary:** Reference A is now the primary visual and layout authority, not one half of an equal blend. Preserve its detached rail, framed black/charcoal shell, two-tier toolbar, orange controls, large visualization, searchable right-side record history and restrained luminous bars. Reference B contributes only functional investigation ideas, never a competing theme or default layout. All sizes, responsive rules and unobserved interactions are proposed; validate against the current Sentinel AI specification and representative analyst workflows. Exact original design files and interactive reference states were not provided.
