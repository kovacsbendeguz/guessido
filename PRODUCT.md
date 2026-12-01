# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Couples (buyers):** Hungarian couples planning their wedding, typically browsing vendors on a phone or laptop in the evening. They set up the game themselves in a few minutes and pay a one-off fee per wedding.
- **Guests (players):** wedding guests of all ages who scan a table QR code on their phone during the reception, often in low light and with weak mobile signal, and play without installing anything or registering.
- **Partners:** vőfélyek (wedding hosts), DJs and wedding planners who recommend the product with a coupon code and earn commission.

## Product Purpose

A self-service wedding prediction game. Guests predict real moments of the day ("Will the groom cry?", "When does the bride's dance start?") with free play tokens; a judge resolves the predictions live from a phone; a projector screen shows the live leaderboard in the room. Success for the couple: the whole room plays and talks about it, with zero setup stress.

## Positioning

The game is built around the wedding's own schedule and people: questions close on the day's timeline, the judge resolves them as they happen, and the room watches the leaderboard move live on the projector. It is a shared live moment in the room, not an app guests play alone.

## Operating Context

- Couple: register → 4-step wizard (details + schedule, questions from a 90-item HU/EN bank, theme + cover photo, test mode + printable A6 table cards / A4 poster PDF, judge and projector links).
- Guest: QR → name → predictions, my picks, leaderboard, summary with shareable 9:16 story card.
- Judge mode on a phone; 16:9 projector view with live SSE updates.
- Live demo wedding at `/demo` without registration.

## Capabilities and Constraints

- Stack: Flask + Jinja templates, vanilla CSS/JS, no build step.
- Bilingual: every user-facing string in Hungarian and English (`t(...)` keys). Primary market is Hungary.
- Couples choose a colour theme for their event (currently 4); the choice must remain and apply on the guest view and the projector.
- Legal wording (binding): the product is a game / prediction / quiz, never gambling. Avoid „fogadás”, „Tippmix”, „szorzó” in marketing copy, and anything implying real money. Tokens are free play tokens.

## Brand Commitments

- Name: **Guess I Do** (guessido.com), used for the Hungarian market too.
- Tone: credible and sellable to couples — modern and confident, not folksy "lagzi" kitsch.

## Evidence on Hand

- 90-question bilingual question bank (`data/question_bank.json`), real demo wedding data (`/demo`).
- No testimonials, customer counts, press, or real wedding photos yet: do not fabricate them.

## Product Principles

1. The room is the product: everything serves the shared live moment.
2. Zero friction for guests: no download, no registration, works on a weak signal.
3. The couple stays the host: their names, their schedule, their theme.
4. Play, never gambling: free tokens, honest language.
