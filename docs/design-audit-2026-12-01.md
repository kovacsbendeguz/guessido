# Design audit — 2026-12-01 (Impeccable `audit` playbook)

Módszer: az Impeccable audit-playbook kézzel követve (a skill letöltött bináris motorját nem futtattuk).
Renderelt ellenőrzés a helyi példányon (375×812 mobil, 1024 és 1600 széles desktop): landing, `/demo` belépés,
vendég tippoldal, Kivetítő. Kontraszt / érintési cél / címke ellenőrzés böngészőben futó scripttel.

## Health score

| # | Dimenzió | Pont | Fő megállapítás |
|---|---|---|---|
| 1 | Accessibility | 2 | `.pill-accent` kontraszt 3.83:1 mindenhol; a mezők `<label>`-jei nincsenek a mezőhöz kötve |
| 2 | Performance | 3 | Könnyű vanilla stack; 2 Google Font család 8 súllyal, render-blokkoló |
| 3 | Theming | 2 | Jó token-rendszer, de 251 inline `style=""`, a Kivetítő a témát figyelmen kívül hagyja |
| 4 | Responsive | 2 | Mobilon a vendég fejléc 138px magas sticky, a pár neve 3 sorba törik |
| 5 | Implementation integrity | 2 | Sablonos „AI” vizuális világ + tiltott „szorzó” szó a marketing szövegben |
| **Össz.** | | **11/20** | **Acceptable — jelentős munka kell** |

## Implementation integrity verdict: FAIL

A token-rendszer (`themes.css`, 4 téma) rendben van, de a kinézet felcserélhető bármely más
AI-generált SaaS-sel: krém háttér + terrakotta + Playfair serif címek, minden szekció fölött pill
„eyebrow”, számozott „1./2./3. lépés” kártyák, egyforma kártyarács mindenhol. A landing 36, az
eseménykezelő 35 inline stílust tartalmaz — a rendszer szélén szétfolyik.

## Megállapítások

### P1 — Major

**[P1] Vendég fejléc mobilon felfalja a képernyőt**
- Hely: `app/templates/guest/base_guest.html` topbar, `.nav-links` (`platform.css`)
- 375px-en a fejléc 138px magas és sticky (a képernyő ~17%-a mindig foglalt); az „Anna & Bence” 3 sorba törik, a 4 menüpont + egyenleg + nyelvváltó 3 sorban.
- Ez a legfontosabb felület (QR-ről telefonon jön minden vendég).
- Javaslat: mobilon kompakt fejléc (név + egyenleg), a navigáció alsó tab-sávba. → `$impeccable adapt`

**[P1] Kontraszt: `.pill-accent` 3.83:1 (min. 4.5:1)**
- Hely: `platform.css` `.pill-accent` (`--action` a `--accent-soft`-on). Érinti: hero eyebrow, „1. lépés”, „Legnépszerűbb”, „Featured”, „Your rank”, recovery kód.
- WCAG 1.4.3. Javaslat: pill szövegszín `--ink-strong`, vagy sötétebb accent token. → `$impeccable colorize`

**[P1] Űrlapmezők címkéi nincsenek összekötve**
- Hely: `guest/predictions.html:117`, `:201` (`stake`), a vendég-tipp drawer mezői (`question`, `resolution_rule`, `closes_at`, `outcome_id`).
- `<label>` van, de `for`/`id` nélkül → képernyőolvasó nem olvassa fel, címkére kattintás nem fókuszál. WCAG 1.3.1 / 4.1.2. → `$impeccable harden`

**[P1] Tiltott szóhasználat: „szorzó” marketing szövegben**
- Hely: `marketing/landing.html:28`, `:51` („Fix szorzó”), `couple/wizard_step2.html:45`, `couple/event_manage.html:105,178-179`, `i18n` `pricing_fixed` („Fixed multiplier”), és a `2.50×` odds-badge megjelenés.
- Az AGENTS.md jogi okból tiltja. Javaslat: pl. „Fix pontérték” / „Közösségi pontalap”. → `$impeccable clarify`

### P2 — Minor

**[P2] Landing fejléc mobilon 4 sorba törik** — `base.html` `.nav-links` ~260px magas, a hero a hajtás alá csúszik. → `$impeccable adapt`

**[P2] Vegyes nyelv a vendégfelületen** — EN módban magyar marad: „Másolás” gomb (`predictions.html:10` és 3 szervezői sablon), a demó banner (`base_guest.html:46`). Nem `t(...)` kulcsok. → `$impeccable clarify`

**[P2] 251 inline `style=""`** — főleg `landing.html` (36), `event_manage.html` (35), `predictions.html` (22). Kikerüli a tokeneket, nehezíti a redesignt. → `$impeccable extract`

**[P2] Kivetítő nem követi az esemény témáját** — `projector.css` beégetett `#0D1321` / `#F6C343`; a pár által választott téma itt nem jelenik meg. → `$impeccable colorize`

**[P2] Nincs `prefers-reduced-motion`** — `scroll-behavior: smooth`, drawer csúszás, gomb scale: nincs alternatíva. → `$impeccable animate`

### P3 — Polish

**[P3] Határeset link-kontraszt** — „Nézd meg a partnerprogramot →” 4.49:1, `<summary>` „Resume with code” 4.49:1, footer domain 4.38:1.

## Patterns & systemic issues
- A `--action` szín a `--accent-soft` és a `--paper` háttéren is a határ körül van → token-szinten kell javítani, nem elemenként.
- A szöveg egy része sablonba égetve, nem `t(...)`-ben → a kétnyelvűség rendszeresen szivárog.
- A layout-döntések inline stílusokban élnek → bármilyen redesign előtt ki kell őket vonni osztályokba.

## Positive findings
- Tiszta token-architektúra (`themes.css`), 4 téma azonos változókkal.
- `tabular-nums` a számoknál, `text-wrap: balance/pretty`, koncentrikus lekerekítések.
- Gombok és opciók 44–48px érintési célok; a rádiók teljes kártyán kattinthatók (`label.outcome-option`).
- Nincs vízszintes túlcsordulás egyik vizsgált oldalon sem; `aria-live` a flash üzeneteken.
- A Kivetítő távolról jól olvasható, erős kontrasztú.

## Recommended actions
1. **[P1] `$impeccable adapt`** — vendég fejléc mobilon (alsó tab-sáv), landing nav mobilon
2. **[P1] `$impeccable harden`** — label/for kötések a tipp- és drawer-űrlapokon
3. **[P1] `$impeccable clarify`** — „szorzó” kiváltása, hiányzó `t(...)` kulcsok (Másolás, demó banner)
4. **[P1] `$impeccable colorize`** — pill/accent kontraszt token-szinten; Kivetítő témakövetés
5. **[P2] `$impeccable extract`** — inline stílusok osztályokba
6. **[P2] `$impeccable animate`** — reduced-motion alternatívák
7. **`$impeccable polish`** — végső kör

Megjegyzés: a P1 javítások után érdemes a vizuális irányt is újragondolni (`$impeccable critique`, majd redesign),
mert a jelenlegi világ az a minta, amit az Impeccable és az Anthropic frontend-design is „AI slop”-ként jelöl.
