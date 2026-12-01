---
name: Guess I Do
description: Esküvői tippjáték élő ranglistával – „Élő adás” vizuális világ
colors:
  broadcast-cobalt: "#1C33E6"
  broadcast-cobalt-deep: "#1528C2"
  studio-navy: "#0B1240"
  studio-navy-raised: "#141C55"
  on-air-coral: "#FF6A4D"
  on-air-coral-hover: "#FF836A"
  rundown-paper: "#F5F6FB"
  white: "#FFFFFF"
  body-ink: "#2A3160"
  muted-ink: "#4E5683"
  text-on-cobalt: "#E4E8FF"
  text-on-navy: "#B9C0EA"
  hairline: "#DADDF0"
  hairline-navy: "#262F72"
  projector-ground: "#06080F"
typography:
  display:
    fontFamily: "Anybody, Arial Narrow, sans-serif"
    fontSize: "clamp(2.6rem, 5.4vw, 5rem)"
    fontWeight: 900
    lineHeight: 0.92
    letterSpacing: "-0.01em"
    fontVariation: "'wdth' 122"
  headline:
    fontFamily: "Anybody, Arial Narrow, sans-serif"
    fontSize: "clamp(1.8rem, 3.4vw, 2.8rem)"
    fontWeight: 900
    lineHeight: 1
    letterSpacing: "-0.005em"
    fontVariation: "'wdth' 125"
  title:
    fontFamily: "Hanken Grotesk, system-ui, sans-serif"
    fontSize: "1.15rem"
    fontWeight: 800
    lineHeight: 1.3
  body:
    fontFamily: "Hanken Grotesk, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Anybody, Arial Narrow, sans-serif"
    fontSize: "0.74rem"
    fontWeight: 900
    lineHeight: 1.15
    letterSpacing: "0.04em"
    fontVariation: "'wdth' 120"
rounded:
  tag: "4px"
  control: "6px"
  button: "8px"
  card: "10px"
  screen: "12px"
spacing:
  xs: "8px"
  sm: "12px"
  md: "16px"
  lg: "24px"
  xl: "56px"
components:
  button-live:
    backgroundColor: "{colors.on-air-coral}"
    textColor: "{colors.studio-navy}"
    rounded: "{rounded.button}"
    padding: "0 26px"
    height: "52px"
  button-live-hover:
    backgroundColor: "{colors.on-air-coral-hover}"
  button-ghost:
    textColor: "{colors.white}"
    rounded: "{rounded.button}"
    padding: "0 26px"
    height: "52px"
  button-outline:
    textColor: "{colors.studio-navy}"
    rounded: "{rounded.button}"
    padding: "0 26px"
    height: "52px"
  live-tag:
    backgroundColor: "{colors.on-air-coral}"
    textColor: "{colors.studio-navy}"
    typography: "{typography.label}"
    rounded: "{rounded.tag}"
    padding: "4px 8px"
  nav-bar:
    backgroundColor: "{colors.broadcast-cobalt}"
    textColor: "{colors.white}"
---

# Design System: Guess I Do

## Overview

**Creative North Star: "Élő adás" (The Live Broadcast)**

The wedding is staged as a live TV show: the couple's day is the programme, the guests are the studio audience, the projector is the main screen. Every surface borrows broadcast graphics grammar: a channel bar, the "Élő" on-air key, lower-thirds that wipe in, a scrolling ticker, a scoreboard. It is sellable rather than folksy: confident, saturated and typographic, never "lagzi" kitsch, no florals, no script fonts, no gold foil.

There are two layers. The **marketing world** (landing) owns its own fixed palette: broadcast cobalt, studio navy, on-air coral. The **event surfaces** (guest view, projector) keep the couple's chosen theme (terracotta, botanical, classic, midnight from `themes.css`) and apply the broadcast *form* in those colours. The form is the brand; the palette on event surfaces belongs to the couple.

**Key Characteristics:**
- Wide, heavy, uppercase display type (Anybody, 120–130% width) against a calm grotesk body (Hanken Grotesk).
- Broadcast devices as structure: channel bar, on-air key, lower-third, ticker, scoreboard rows.
- Flat colour fields instead of decorative gradients; depth only on the "screen" objects.
- The projector is always dark and lit by the couple's accent colour.
- Numbers in tabular figures; scores and ranks are read at a glance.

## Colors

A saturated broadcast palette: one cobalt field, one navy studio, one coral "on air" signal.

### Primary
- **Broadcast Cobalt**: the hero and nav field on the landing. It is the "channel" colour, used as a full-bleed ground, never as small accent text.
- **Broadcast Cobalt Deep**: pressed/hover state of cobalt surfaces.

### Secondary
- **Studio Navy**: dark sections (question bank), the projector-frame mock, ink colour for headings on light paper and text on coral.
- **Studio Navy Raised**: panels inside navy sections.

### Tertiary
- **On-Air Coral**: the live signal. The primary CTA, the "Élő" key, lower-third tags, the live dot pulse, focus rings, selection. Text on coral is always navy, never white.

### Neutral
- **Rundown Paper**: the light page ground of the landing.
- **Body Ink** / **Muted Ink**: body copy and secondary text on paper.
- **Text on Cobalt** / **Text on Navy**: softened body text on the dark fields.
- **Hairline** / **Hairline Navy**: dividers on paper and on navy.
- **Projector Ground**: the near-black the projector mixes with the theme's `--ink-strong` (22%) for its dark ground.

### Event themes
Guest and projector surfaces use the theme tokens (`--paper`, `--surface`, `--surface-alt`, `--ink`, `--ink-strong`, `--muted`, `--line`, `--action`, `--action-ink`) from `app/static/css/themes.css`. The projector's accent is `color-mix(in srgb, var(--action) 78%, #FFFFFF)` so it stays legible on the dark ground.

### Studio theme
Organizer screens (dashboard, wizard, event control panel, login, legal, partner page) use the fixed `studio` theme in `themes.css`: the cobalt / navy / coral palette expressed as theme tokens (`--action` = cobalt, `--live` = coral). Judge mode uses the shared organizer frame (`studio.css`) but keeps the couple's theme, because it is part of the event.

### Named Rules
**The On-Air Rule.** Coral means "live / act now". It marks the one primary action per view and the live key. It is never a decorative fill.

**The Couple's Colours Rule.** On event surfaces the theme supplies every colour; the broadcast world supplies only form and type. Never hard-code cobalt or coral into guest or projector CSS.

## Typography

**Display Font:** Anybody (fallback Arial Narrow, sans-serif), a variable width axis used wide (110–130%)
**Body Font:** Hanken Grotesk (fallback system-ui)

**Character:** A broadcast-graphics headline face, wide, black and uppercase, paired with a neutral, readable grotesk that carries every sentence.

### Hierarchy
- **Display** (900, clamp 2.6–5rem, 0.92, width 122%, uppercase): the hero headline and closing band. On mobile the width drops to 112%.
- **Headline** (900, clamp 1.8–2.8rem, 1.0, width 125%, uppercase): section titles.
- **Title** (800, ~1.15rem, 1.3, sentence case, Hanken): question text, card titles. Questions are never uppercase.
- **Body** (400, 17px, 1.55): copy, max ~46–65ch.
- **Label** (900, ~0.7–0.75rem, Anybody width 110–120%, uppercase): on-air keys, lower-third tags, schedule slots, scoreboard ranks.

### Named Rules
**The Wide-Is-Loud Rule.** Anybody is for short, loud strings: headlines, keys, ranks, scores. Anything longer than a line of reading (questions, answers, explanations) is set in Hanken Grotesk.

## Layout

The landing is a single column of full-bleed bands (cobalt hero → ticker → paper rundown → navy questions → paper themes/pricing/FAQ → closing band) inside a `min(1200px, 100% − 48px)` wrap. The hero is a two-column grid (`minmax(0,1.05fr) minmax(0,0.95fr)`, 56px gap) that stacks under 960px. The "screen" mock is locked to 16:9.

The guest view is mobile-first: a sticky channel bar at the top, and under 720px the tabs become a fixed bottom bar (64px) with safe-area padding. On desktop the predictions sit beside a sticky leaderboard aside.

The projector is a fixed 100vh grid (header / content / ticker footer) sized in vw/vh so it scales to any projector. It never scrolls.

Breakpoints in use: 960px (hero stacks) and 720px (mobile type, bottom tab bar, schedule side column).

## Elevation & Depth

Flat by default: sections are separated by colour fields and hairlines, not shadows. Depth is reserved for objects that are "screens" (the hero projector mock, the result lower-third on the projector) and the primary coral button, which sits slightly raised. Buttons use inset rings, not drop shadows, for ghost and outline variants.

### Named Rules
**The Only-Screens-Float Rule.** A shadow means "this is a screen or the main action". Content cards stay flat.

## Shapes

Small, firm radii: 4px for tags and keys, 6px for controls and outcome options, 8px for buttons, 10px for cards, 12px for screens and panels. The signature silhouette is the **lower-third**: a solid colour key block butted against a white or surface bar, with no gap and a shared radius on the outer corners only. Lower-thirds enter with a left-to-right `clip-path` wipe (700ms, `cubic-bezier(0.16, 1, 0.3, 1)`).

## Components

### Buttons
- **Shape:** firm corners (8px), 52px tall (44px small).
- **Live (primary):** coral ground, navy text, slight raised shadow. Hover lightens the coral. Active scales to 0.97.
- **Ghost:** on cobalt/navy fields, a 2px white inset ring; hover adds a 12% white wash.
- **Outline:** on paper, a 2px navy inset ring; hover fills navy with white text.
- **Focus:** a 3px coral outline, offset 3px.

### On-Air Key
A small uppercase Anybody label with a blinking or pulsing dot ("Élő"). On the landing it is coral on cobalt; in the guest channel bar it inverts the theme (`--action-ink` ground, `--action` text); on the projector it uses the accent.

### Lower-Third (signature)
A key block (label in Anybody, uppercase) plus a body bar (Hanken). It is used for the landing hero result, the guest prediction card head (key = Kiemelt / Nyitott / Lezárva, 88px wide, 72px on mobile) and the projector result banner ("Eredmény").

### Scoreboard
Rows of rank / name / score in tabular figures. The leader row is filled with the accent and ranks 2–3 take the strong ink or accent colour. Used on the landing mock, the theme previews, the guest leaderboard and the projector.

### Ticker
A full-width band with a coral key on the left and an endlessly scrolling list of real questions from the bank. The list is duplicated `aria-hidden` for the loop, and it stops under reduced motion.

### Navigation
- **Landing:** part of the cobalt field, white links with a 10% white hover wash and a small coral CTA.
- **Organizer / judge:** a sticky channel bar in `--action` with the brand in Anybody, quiet text links and one coral CTA; judge mode shows a "Bíró" key and the event title instead. The wizard steps read as a numbered rundown; counters are scoreboard tiles.
- **Guest:** a sticky channel bar in `--action` (on-air key + event title + balance + HU/EN), with tabs below it. On mobile the tabs become a bottom bar, and the active tab is marked by a top rule and weight.

## Do's and Don'ts

### Do:
- **Do** use coral (or the event accent) for exactly one primary action per view.
- **Do** set every score, balance and rank in tabular figures.
- **Do** keep questions and answers in sentence-case Hanken Grotesk, even inside lower-thirds.
- **Do** keep the projector dark and derive its accent from the couple's `--action`.
- **Do** honour `prefers-reduced-motion`: no ticker scroll, no wipe, no live-dot blink.
- **Do** call it a game, tip or prediction with free play tokens (see AGENTS.md wording rules).

### Don't:
- **Don't** show odds or "×" multipliers on marketing or projector surfaces.
- **Don't** use white text on coral; coral always carries navy.
- **Don't** set long text in Anybody or stretch it past 130% width.
- **Don't** hard-code the marketing palette into guest or projector CSS.
- **Don't** add wedding kitsch: script fonts, florals, gold gradients, hearts.
- **Don't** invent social proof (customer counts, testimonials, "most popular" claims).
