# Design system

The web app uses a sea-blue accent, quiet hairline rules, a centered column,
mono numbered section tags and small, quick motion. Light and dark follow the
system setting.

Values live in the files below. This document names the token or class, says
what it is for and points at the file for the number.

| File                                     | Holds                                                     |
| ---------------------------------------- | --------------------------------------------------------- |
| `apps/web/src/lib/styles/fonts.css`      | Font imports and the fallback face                        |
| `apps/web/src/lib/styles/tokens.css`     | Colour, shadow, easing and layout variables               |
| `apps/web/src/lib/styles/typography.css` | The `t-*` type classes                                    |
| `apps/web/src/lib/styles/base.css`       | Body defaults, selection, focus, reduced motion           |
| `apps/web/src/routes/layout.css`         | Tailwind theme, `.control`, `.column`, `.gutter`, `.band` |
| `apps/web/src/lib/components/`           | Shell, page and section components                        |
| `apps/web/src/lib/components/ui/`        | Controls and status marks                                 |

Component styles live in each component's own `<style>` block. Pages pass
Tailwind utilities only for heights and widths.

## Fonts

The sans face is Inter (`--font-sans`). The mono face is Geist Mono
(`--font-mono`). Both are bundled variable fonts with `font-display: swap`.

`Inter Fallback` is a local Arial-metric face scaled to Inter's width and
vertical metrics. It sits after Inter in `--font-sans`, so text laid out before
Inter loads has Inter's line breaks and the swap moves no line. It lists
Liberation Sans and Arimo as well, for hosts without Arial.

Weights are 400 for body, 450 for labels and 500 for titles and mono emphasis.

## Colour

All UI colour is a CSS variable on `:root` in `tokens.css`. The dark values sit
under `@media (prefers-color-scheme: dark)`. There is no manual switch.

| Token                                      | Role                                                                      |
| ------------------------------------------ | ------------------------------------------------------------------------- |
| `--background-base`                        | Page canvas                                                               |
| `--surface`                                | Cards, inputs, menus                                                      |
| `--ink`                                    | Text                                                                      |
| `--ink-alpha-N`                            | Ink at N percent: secondary text, fills, hover and press states           |
| `--border-faint`                           | Rails, rules, row separators                                              |
| `--border-muted`                           | Avatar and key cap borders                                                |
| `--control-border`, `-hover`               | Input borders, strong enough to be a 3:1 edge                             |
| `--tide-100`                               | Accent fills and marks. Never text: it does not reach 4.5:1 on the canvas |
| `--tide-6`                                 | Selected tab and hovered live strip item                                  |
| `--tide-12`, `-20`, `-24`                  | Focus halo, selection, progress track, pressed chip                       |
| `--tide-ink`                               | Accent text, links, focus ring                                            |
| `--button-primary-fill`, `-ink`, `-shadow` | Primary button                                                            |
| `--ok`                                     | Success mark                                                              |
| `--danger`, `--danger-soft`                | Error mark, text and tint                                                 |
| `--warn`, `--warn-soft`, `--warn-line`     | Warning text, tint and edge                                               |
| `--surface-shadow`                         | The sign-in card                                                          |
| `--card-shadow`, `--float-shadow`          | The estimate tool; its parameters card and the hero badge                 |
| `--menu-shadow`                            | The account menu                                                          |

Secondary text is `--ink-alpha-64`. Selection is `--tide-20` with `--tide-ink`
text. The map keeps its light tile style in dark mode.

Text pairs reach 4.5:1 and marks and control edges reach 3:1, in both themes.
Ratios computed from `tokens.css`, with alpha colours composited on their
background:

| Pair                          | Light | Dark  | Needs |
| ----------------------------- | ----- | ----- | ----- |
| ink on canvas                 | 14.37 | 16.87 | 4.5   |
| ink on surface                | 15.13 | 15.55 | 4.5   |
| ink 64% on canvas             | 4.56  | 7.29  | 4.5   |
| ink 64% on surface            | 4.65  | 6.99  | 4.5   |
| `--tide-ink` on canvas        | 6.06  | 8.09  | 4.5   |
| `--tide-ink` on surface       | 6.38  | 7.45  | 4.5   |
| white on primary fill         | 5.50  | 5.50  | 4.5   |
| `--ok` on canvas              | 4.81  | 10.58 | 3     |
| `--danger` on canvas          | 5.44  | 7.44  | 3     |
| `--danger` on `--danger-soft` | 4.83  | 5.98  | 4.5   |
| `--warn` on `--warn-soft`     | 5.88  | 9.48  | 4.5   |
| control border on surface     | 3.67  | 4.49  | 3     |

## Type

The `t-*` classes in `typography.css` are the whole scale. Each sets size, line
height, tracking and weight, and the larger ones step down below 996px.

| Class                      | Size, weight and use                                |
| -------------------------- | --------------------------------------------------- |
| `t-h1`                     | 60/64, 500; 44/48 below 996px: home and form titles |
| `t-h2`                     | 52/56, 500; 36/40 below 996px: result title         |
| `t-h3`                     | 40/44, 500; 32/36 below 996px: first-arrival result |
| `t-h4`                     | 32/36, 500; 22/26 below 996px: page titles          |
| `t-h5`                     | 24/32, 500: section and card titles                 |
| `t-body-xl`                | 20/28, 400; 22/30 below 996px: page descriptions    |
| `t-body-lg`                | 16/24, 400; 18/26 below 996px: descriptions         |
| `t-body-md`, `t-body-sm`   | Body copy, hints and table text                     |
| `t-label-lg`, `-md`, `-xs` | Buttons, links, field labels and brand              |
| `t-mono-sm`, `t-mono-xs`   | Section tags, codes and figures (Geist Mono)        |

`body` sets the default size and line height, antialiased smoothing and
`optimizeLegibility`. Numbers use `.num` (tabular figures) so columns and
changing values do not jitter. Header links and buttons keep the 14px label size
below 996px so the row fits a 390px screen.

## Layout

- **Column.** `.column` is `min(100% - 32px, var(--container-width))`, centred.
  It stays fluid below 996px and is capped at 1112px on desktop.
- **Gutters.** `.gutter` pads content; the amount grows at 640px and 996px
  (`layout.css`).
- **Rails.** `PageRails` draws two fixed, viewport-tall `--border-faint` lines
  at the column's edges, under the header and above the page, with
  `pointer-events: none`.
- **Bands.** A `.band` is a strip with top and bottom hairlines and a -1px top
  margin, so neighbouring hairlines draw one line.
- **Connectors.** Where a full-width rule meets a rail, a plus-shaped
  `CornerConnector` marks the joint. `CornerArcs` rounds the four inner corners
  of a section tag.
- **Header.** `Header` is fixed and a spacer of height `--header-height` holds
  its place. From 996px the bar is `--header-height` tall at the top and 72px
  once the page is scrolled 8px; below 996px it is 72px. Items are centred in a
  fixed height, so the bar is the same height with or without the "Nueva
  simulación" button. The bottom rule spans the viewport. The spacer is
  constant, so compacting moves nothing below it.
- **Page header.** `PageHeader` holds an optional back link, a display title
  (`t-h1` on the home and new-simulation pages, `t-h2` on a result), an optional
  `t-body-xl` description and optional actions. Its inner rhythm is 48px on
  mobile and 72px on desktop. It ends in a full-width rule with two connectors.
- **Section tag.** `SectionLabel` is an `h2` band in mono: a `--tide-100`
  marker, `[ 01 / 02 ] ·` with the index in `--tide-ink`, then the title in
  uppercase. It uses 24px vertical padding on mobile and 44px on desktop. With
  `spaced`, an empty band (`SectionSpacer`) between two full-width rules comes
  first. The landing passes it so each section starts after a clear gap; the app
  pages do not.
- **Scroll.** `html` has `scroll-padding-top: var(--header-offset)` and smooth
  scrolling, so anchors land below the header.

## Shape

| Element                         | Radius |
| ------------------------------- | ------ |
| Buttons, inputs (`.control`)    | 10px   |
| Header items, menu rows, avatar | 8px    |
| Menu, alerts, map frame         | 12px   |
| Sign-in card                    | 20px   |

Interactive targets are 44px high below 768px and 32 to 36px from 768px:
buttons, inputs, disclosure triggers and menu rows are 36px; header links, the
brand and the avatar are 32px. A control whose look is smaller than its target
pads the hit area and keeps its look.

## Motion

Triggers fire on input (hover, press, open, navigation) or on a state change.
The three app pages enter with a single 420ms opacity, blur and 10px lift; the
content follows the page header by 70ms. Scroll drives only the header's height
and, once each on the landing, the run replay and the buoy bars. Animations use
`opacity`, `transform` and `filter`, with three exceptions: the progress fill's
`width` (inside a fixed-size track), the disclosure's `grid-template-rows` (it
opens on a click, which the user caused) and the fixed header's `height` (out of
flow).

Hover and press feedback is quick (a fraction of a second); opening a panel is
slower. The owning component sets each duration. Easing curves are the
`--ease-*` tokens.

| Name               | Trigger                                          | What moves                                       | Owner                |
| ------------------ | ------------------------------------------------ | ------------------------------------------------ | -------------------- |
| Button press       | Pointer down                                     | The button scales down slightly                  | `ui/Button`          |
| Button hover       | Hover                                            | Fill, shadow, sheen opacity                      | `ui/Button`          |
| Link and row hover | Hover                                            | Colour and background                            | pages, `Header`      |
| Row arrow          | Row hover                                        | Arrow shifts 2px                                 | `ui/ArrowIcon`, list |
| Header compact     | Scroll past 8px (996px and up)                   | Header height                                    | `Header`             |
| Page entrance      | Navigation to home, new or result                | Opacity, blur and a 10px lift                    | app page shell       |
| Header item        | Hover, press                                     | Background, colour, slight scale on press        | `Header`             |
| Menu               | Open                                             | Opacity and a short slide down                   | `AppHeader`          |
| Phone menu         | Open, close                                      | Opacity in and out, a short slide down in        | `PhoneMenu`          |
| Disclosure         | Click                                            | Panel height (`--ease-disclosure`), chevron turn | `ui/Disclosure`      |
| Progress fill      | Progress update                                  | Fill width (`--ease-spring-snap`)                | simulation page      |
| Content swap       | The first-arrival line changes                   | Opacity, blur and a short slide in               | new-simulation page  |
| Dot spinner        | A job is queued or running, or data is loading   | 12 dots flash in turn                            | `ui/DotSpinner`      |
| Shimmer            | The estimate is loading, or progress has no step | Gradient position                                | pages                |
| Navigation sweep   | A route change is pending                        | A bar crosses a thin track (`--ease-panel`)      | `+layout.svelte`     |
| Estimate stale     | Inputs change while the old estimate shows       | Estimate fades                                   | new-simulation page  |
| Sea map            | The map is on screen in a shown tab              | The wave spreads; ports light as it arrives      | `SeaMap`             |
| Swell              | The field is on screen in a shown tab            | ASCII water, 10 frames a second                  | `AsciiSwell`         |
| Arrival bars       | A new estimate or a first render                 | Bars scale from the left (`--ease-spring-pop`)   | `ArrivalTable`       |
| Buoy bars          | The table first reaches 30% in view, once        | Bars scale from the left (`--ease-spring-pop`)   | `BuoyBars`           |
| Run replay         | First on screen, once; the play button           | The run's snapshots, 6 a second, to the last one | `RunReplay`          |

### Reduced motion

`base.css` has one `prefers-reduced-motion: reduce` block. It cuts every
animation and transition to one instant frame and turns off smooth scroll. These
components show a still frame instead:

- `DotSpinner` holds all dots at a visible opacity.
- The navigation bar is a full-width static bar.
- The shimmer bars and the indeterminate progress fill stop on a plain fill.
- `AsciiSwell` holds the frame the server rendered.
- `SeaMap` draws the wave at one hour, with every port lit, and runs no loop.
- `RunReplay` opens on the snapshot one hour after the earthquake and waits for
  the play button.
- The buoy bars show at full length.

### No layout shift

- The header is fixed and its spacer is constant (see Layout).
- The "Calculando…" note on the new-simulation page is absolutely positioned and
  the estimate section has a minimum height, so the result does not move when it
  arrives.
- A status mark and the spinner have the same footprint, so a list row does not
  move when a job starts.
- The map frame has a fixed height, and its loading overlay is inside it.
- The ASCII field is deterministic, so the server and the browser print the same
  text.
- Fonts swap through `Inter Fallback`, which has Inter's width.

## Components

`apps/web/src/lib/components/`:

| Component                       | Purpose                                                                                                                                                                                                                                              |
| ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Header`                        | Public site bar: brand, Sismos, Pronósticos, Documentación, and "Crear cuenta" or "Abrir la app" by sign-in state                                                                                                                                    |
| `AppHeader`                     | App bar: brand back to the site, Nueva simulación, Simulaciones, Administración for admins, Documentación and the account menu. Menus open with `preventScroll={false}`, so the page keeps its scrollbar                                             |
| `PhoneMenu`                     | Below 768px, the one menu of the public, app and guide bars: a full-screen sheet with each place and what it holds, then the account                                                                                                                 |
| `Footer`                        | Public site only: brand, links to the public pages, the project and the data sources, and the rising.sh credit                                                                                                                                       |
| `AuthForm`                      | Sign-in, sign-up and recovery forms: `novalidate`, server validation, an `ErrorSummary` that takes focus, a submit button that is never disabled                                                                                                     |
| `PageRails`                     | Fixed rails at the column edges                                                                                                                                                                                                                      |
| `PageHeader`                    | Page title, description, back link, actions, rule and connectors                                                                                                                                                                                     |
| `SectionLabel`                  | Numbered mono tag for a section                                                                                                                                                                                                                      |
| `CornerArcs`, `CornerConnector` | Rail and rule joints                                                                                                                                                                                                                                 |
| `AuthShell`                     | Centred card for sign-in and sign-up, with the footer link outside it                                                                                                                                                                                |
| `AsciiField`                    | Decorative `<pre aria-hidden>` in `--tide-100`, drawn from a shape function. A cell shows a glyph with probability equal to its density, from a ramp of increasingly dense glyphs, using an integer hash so it is deterministic. Used on error pages |
| `AsciiSwell`                    | An `AsciiField` of open water that moves at 10 frames a second while on screen, looping every `SWELL_PERIOD`. Behind the landing's closing band                                                                                                      |
| `Hero`                          | Landing hero. Holds the quake: title and lead over the sea map, then the card, the quake tabs, the ports and the method                                                                                                                              |
| `SeaMap`                        | The Pacific as a canvas of small squares. A click on the sea or a drag moves the epicentre; the wave spreads at the estimate's own speed. `pacific.ts` holds the land and the projection, `sea-grid.ts` the drawing. Hidden from screen readers      |
| `QuakeCard`                     | The quake's magnitude, depth and position as inputs, with the first wave and the warning. Depth and position open on request; they move the epicentre without a pointer                                                                              |
| `QuakeTabs`                     | Strip of worked quakes to pick                                                                                                                                                                                                                       |
| `LiveStrip`                     | The newest IGP reports and automatic forecast in one row of links, a list on a phone                                                                                                                                                                 |
| `RunReplay`                     | A finished run with a play button and a time slider. `ReplaySea` draws the sea as squares and picks the nearest port on a click; `ReplayRecord` shows that port's sea level at the same moment. `scripts/replay.ts` writes its data                  |
| `BuoyBars`                      | Measured and simulated wave height per DART buoy as paired bars, with the correlation                                                                                                                                                                |
| `ErrorState`                    | Error code in mono, `t-h4` title, message, actions, with an `AsciiField` wave                                                                                                                                                                        |
| `Map`                           | MapLibre map in a framed box; loading overlay with a spinner; failure message                                                                                                                                                                        |
| `ArrivalTable`                  | Port, a bar for the arrival on one scale for all ports, arrival, UTC time and distance; mono tabular figures, hairline rows                                                                                                                          |
| `SourceDetails`                 | Source parameters in a `Disclosure`                                                                                                                                                                                                                  |

`apps/web/src/lib/components/ui/`:

| Component       | Purpose                                                                                                                                                             |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Button`        | `primary`, `secondary`, `tertiary`; link or button; primary has the sheen layer                                                                                     |
| `Field`         | Label, then hint, then error above the control, with `aria-describedby` and `aria-invalid`                                                                          |
| `ErrorSummary`  | "Hay un problema" box above a form: one link per problem, in field order, to its field. Takes focus after a failed submit                                           |
| `PasswordInput` | Password control with a "Mostrar"/"Ocultar" button (`aria-pressed`) instead of a confirm field                                                                      |
| `Alert`         | `info`, `warning`, `error`: hairline box, a marker on the left edge in the tone's colour. Error uses `role="alert"`, the others `role="status"`                     |
| `Status`        | Job state: `DotSpinner` while active, otherwise a square in the tone's colour, then the label                                                                       |
| `Disclosure`    | Button with `aria-expanded` and a panel that is `inert` while closed. `variant` is `row` (top rule, for lists) or `inset` (no rule, for use inside another surface) |
| `DotSpinner`    | The 12-dot flash loader                                                                                                                                             |
| `ArrowIcon`     | Arrow glyph used by rows and downloads                                                                                                                              |

The alert, status and field patterns follow the same hairline, radius and marker
language as the rest of the system.

## Story

The product answers one question: when does the wave reach each port. Every
public page either answers it, shows that it was answered for a real quake, or
shows how far the answer can be trusted. Structure follows that order, and copy
is settled here before any screen is built.

The name is "Tsunami". "TSDHN" stays the name of the Python package and the CLI;
the web app does not borrow the acronym of the navy service whose alerts it is
not.

Messages, in the order the landing page makes them:

| #   | Claim                                                                  | Proof on the page                                                        |
| --- | ---------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| 1   | Any Pacific quake gives its arrival times in seconds, with no account. | The hero map: pick a quake or move the epicentre, read the ports.        |
| 2   | It runs on its own for every real quake.                               | The newest IGP reports and the newest automatic forecast, live.          |
| 3   | A simulation shows the whole tsunami, port by port.                    | One real run of Pisco 2007 the reader can move through.                  |
| 4   | The simulation is checked against the sea, misses included.            | The DART comparison of `docs/events.md`, with the source and grid named. |
| 5   | It is open.                                                            | The licence, the repository and one CLI command to copy.                 |
| 6   | It has limits, and says them.                                          | The range and "no es una alerta oficial" under the hero's ports.         |

Rules for the copy:

- A number carries its method. The DART table names the source (the single fault
  the app runs), the grid (ETOPO 2022 at 1′) and the command that reproduced it.
  Never quote the USGS-source column here, which the app does not run, and never
  claim a timing the table does not hold: it records no lag for that source. The
  guide's validation page shows both sources side by side and names them.
- Headlines are one claim in 3 to 8 words; the description under them is one or
  two sentences. The accent marks the last words of a headline and nothing else.
- The free estimate is the first action. Sign-up is offered where it adds
  something: the full simulation with maps and records.

## Users

Each screen serves one of three readers. Copy speaks to them as "usted", in
plain Spanish, with the number before the adjective. A visitor without an
account reads the same technical pages as the others; there is no simplified
public version.

| Reader        | Account | Comes to                                      | Path                                                                           |
| ------------- | ------- | --------------------------------------------- | ------------------------------------------------------------------------------ |
| Duty operator | Yes     | Learn which ports a quake reaches, and when   | IGP quake → "Simular tsunami" → result, or `/new` for a quake not yet reported |
| Researcher    | Yes     | Run scenarios, compare models, take the files | `/new` → result → repeat with changed values                                   |
| Visitor       | No      | Learn when a wave would reach a port          | Landing → estimate, or `/events` → one event                                   |

The stories the screens must keep working:

- An operator reads an IGP report and starts a simulation from it with the
  source values filled in. A quake outside the model's range shows no simulate
  action.
- A visitor signs up or signs in with Google, GitHub or a password, and lands on
  their simulations. A Google or GitHub sign-in joins the account that already
  has its verified email.
- A user who forgot the password asks for a link by email and sets a new one.
  The answer is the same whether or not the email has an account.
- A signed-in user who opens `/` goes straight to their simulations.
- A reader without an account sees every quake page and never hits a sign-in
  wall there.

## Screens

- **Landing.** One section per message of the Story, numbered. Headings say what
  the section holds, not a slogan. Each section opens with a spaced
  `SectionLabel`, then a centred `t-h2` and at most one line under it, with wide
  padding around both. The hero is the tool: the Pacific fills its width, the
  title sits over the open sea on the left and the quake's card over the
  continent on the right. The visitor moves the epicentre on the map or types it
  in the card, and the ports on the map and in the list under it follow. One
  answer leads: at rest the map names the first port and, more quietly, the two
  ends of the coast; pointing at another port or tapping it names that one, and
  the list gives them all. The card shows the magnitude, the first wave and the
  button, and keeps depth and position behind a disclosure. A strip of one-line
  tabs holds the quakes to pick (the worked events and the newest in-range IGP
  report). On a phone the title, the map, the card and the ports stack in that
  order. The estimate is open to visitors and limited per address. "Simular este
  sismo" leads to `/new` with the same values, after the account step for a
  visitor. The model's range and "no es una alerta oficial" stand under the
  hero's ports, beside the input they limit. `LiveStrip` follows without a
  number: the three newest IGP reports and the newest forecast. Then 01
  "Simulación" (`RunReplay`, then what every run delivers), 02 "Validación"
  (`BuoyBars`) and 03 "Código abierto" (licence, repository, a replayed CLI
  run). A closing band with the swell repeats the sign-up. Two animations start
  on scroll, once each: the replay plays through and the buoy bars grow, because
  the wave and the comparison are the content. A failed quake or forecast feed
  hides its rows, never the page.
- **Quakes.** The reports grouped by day, newest first, 50 per page, with the
  magnitude, the place and a mark for a quake in the model's range.
- **Forecasts.** With none running, the page says what starts one (USGS or IGP
  magnitude 6.5 or more, offshore, the last three days) and links the worked
  events and the estimate.
- **Docs.** `/docs`, public, for people who use the site. The guide has its own
  layout (`routes/docs`), without the landing's column, rails or footer: a 56px
  bar with the search, the contents against the window's left edge, the text in
  the middle and the page's headings on the right. `lib/docs.ts` lists the pages
  and their groups. Below 1200px the headings go; below 900px the contents fold
  into a menu above the page. The search (`Ctrl K`) looks through the text of
  every page and links to the heading that holds the match. A figure a reader
  can change sits beside the text it explains: `PiscoEstimate` opens the first
  guide and leads into the form, and `FaultFigure` draws the sea floor a fault
  lifts with the forecast model's own formula (`lib/fault.ts`). What a reader
  needs to trust or repeat a result is in the guide, in Spanish: the methods,
  the validation, the flood tests and the hazard study. The site links to the
  repository only for the code, the licence and the contributors' documents. A
  change to a result in `events.md`, `flood.md`, `chorrillos.md` or `hazard.md`
  updates the guide page that quotes it.
- **Sign-in and sign-up.** `AuthShell` card on the rails. Google and GitHub
  buttons show above the form when their credentials are set. The server checks
  every field and answers with an `ErrorSummary` that takes focus and links to
  each field; fields keep their values and the submit button is never disabled.
  The password has a show toggle instead of a confirm field.
- **Password recovery.** "¿Olvidó su contraseña?" under the sign-in password
  leads to `/forgot-password`, which always answers "Revise su correo". The link
  in the mail opens `/reset-password`; an expired or used link says so and
  offers a new one. A new password ends every session and returns to sign-in.
- **Quake.** The IGP report and shaking map, open to everyone. "Simular tsunami"
  opens `/new` with the report's values when the quake is in range.
- **Simulations.** `PageHeader`, then one row per simulation: magnitude and
  coordinates, the warning or progress line, the age, and an arrow. `Status`
  shows only while a simulation has no result. Rows are links with a hover fill.
  A shortcut hint for the `N` key shows from 768px. An empty list redirects to
  `/new`, so the page has no empty state.
- **New simulation.** From 996px the map fills the screen under the app bar. The
  form is a card floating on the left, scrolling inside itself with the submit
  button at its foot, and the estimate is a card on the bottom right. Below
  996px the map takes the top of the screen and the two cards stack under it.
  The estimate shows a skeleton while loading, a fading stale state while
  recalculating, and an `Alert` with a retry on failure. The form starts from
  `?quake=` (an IGP report), then from `?mw&depth&lat&lon&origin` (the landing
  estimate), then from the default quake.
- **Simulation.** `PageHeader` with a back link, the magnitude and muted
  coordinates, the event description, and `Status` plus the repeat action.
  Alerts for failure carry a "Detalle técnico" `Disclosure`. Running jobs show
  "Avance": the milestones, and the percent of a flood under way. Completed jobs
  show "Resultados" (files as rows, others in a `Disclosure`), the arrivals
  table, the source parameters and the map. A quake and a simulation share one
  order on a phone: the title and its answer, the map, the map's key, then the
  rest.
- **Errors.** `ErrorState` for 404 and other failures, inside and outside the
  signed-in shell.

## Accessibility

- Text meets 4.5:1 and marks and control edges 3:1 in both themes (see Colour).
- `:focus-visible` is a 2px `--tide-ink` outline with a 2px offset on every
  element. Inputs add a `--tide-12` halo.
- Focus order follows the DOM. In the signed-in shell the skip link is the first
  focusable element and leads to `#contenido`.
- The navigation bar is a `role="progressbar"` labelled "Cargando". The run's
  milestones are a polite live region, and the percent beside one is left out of
  it.
- Decorative layers (`PageRails`, connectors, arcs, the ASCII field, sheen,
  markers) are `aria-hidden`.
- State is never colour alone: `Status` always prints the label.
- Interactive targets are 44px high below 768px (see Shape).
