# NQ Replay: functional and technical blueprint

**Purpose:** explain the current project well enough to rebuild it, extend it, or use its design lessons in a later project. This document describes the local application as it exists in the source tree and then lists the additional decisions required for a public web service.

**Project snapshot:** 17 December 2026. The source code is authoritative if it differs from this document. Read this with the current README and inspect the named files before rebuilding with a future toolchain or model.

## 1. Product summary

NQ Replay is a single-user practice simulator for the first two hours of the US cash-market open in E-mini Nasdaq-100 (NQ) futures. It replays historical Databento trade prints in chronological order. The user sees the market unfold without the session date or future trades, practises entries and exits with one simulated contract, then sees the date and performance results after the session ends.

It is a local learning tool. It is not a broker, a live market-data feed, a signal service, or an automated-strategy backtester. The user makes each decision. The chart timeframe changes the view; simulated orders are evaluated against the underlying historical trade stream.

### Learning goals

- Practise a repeatable routine around the 09:30–11:30 New York session.
- Build familiarity with NQ's larger point and tick value through simulation.
- Make decisions from price and volume available at that point in the replay, without seeing the date or future bars.
- Study the opening range / initial balance (IB) high and low at configurable cutoffs.
- Accumulate enough completed practice sessions to examine personal results by weekday, time of entry, chart timeframe, and IB cutoff.

These are practice goals, not claims that replay predicts live results. The simulator omits spread, queue position, liquidity constraints, and the emotional and financial risks of live trading.

## 2. Functional specification

### Session lifecycle

1. The user prepares a local data library containing `manifest.json` and one compressed CSV per usable date.
2. Before starting a session, the user selects a 1-minute or 5-minute chart, chooses an IB cutoff from 09:45 through 10:30 in 5-minute steps, and chooses whether to show IB levels. These settings are recorded when the session starts and remain locked until that session ends.
3. The server chooses a random eligible date that has not already been used, if any unseen dates remain. It reuses dates after the unseen pool is exhausted. An unfinished session also counts as used.
4. The replay starts paused at 09:30 New York time, with pre-market data from 08:30 visible. The real date and weekday are withheld until completion.
5. The user can play/pause, choose a speed from 1× to 120×, and view 1-minute candles or aggregated 5-minute candles with per-candle volume.
6. The user can place one long or short market order. The entry fills on the next trade. Stop-loss and take-profit levels can be set before entry, then moved by dragging chart lines or editing the position panel. A position can be flattened manually.
7. Replay ends automatically at 11:30. The remaining position is closed using the last trade before 11:30, then the session date and weekday are revealed.
8. Completed trades and sessions are stored locally. The Performance page reports total net result, trade win rate, completed sessions, trade count, average trade result by weekday and by 15-minute entry-time window, session history, and comparisons grouped by replay settings.

### Chart and IB rules

- The pre-market chart begins at 08:30 New York time. Trading and the replay clock begin at 09:30. The replay ends at 11:30, exclusive of trades timestamped 11:30 or later.
- The chart axis uses a synthetic date and New York clock labels. The actual session date is not in an unfinished replay snapshot.
- Candles are formed from trade events, not vendor-provided minute bars. Volume is the sum of trade sizes in the candle.
- Five-minute candles are grouped from the visible one-minute bars in the browser. The server does not change order processing when the user changes candle timeframe.
- The IB high and low use trades from 09:30 up to, but not including, the selected cutoff. They appear only after replay reaches that cutoff. Available cutoffs are 09:45, 09:50, and every five minutes through 10:30.
- IB visibility is recorded with the session. Cutoff comparisons include sessions where the IB levels were enabled.
- Changing the timeframe, cutoff, or IB visibility after a session starts would make its settings label unreliable, so those controls are disabled until completion.

### Trade simulation rules

- One NQ contract; one point is $20 and one tick (0.25 points) is $5.
- Default assumptions: $2.50 commission per side and one tick of adverse slippage. Commission and slippage are adjustable for a new session and fixed during it.
- Entry and manual-exit orders fill at the next trade, adjusted by adverse slippage.
- Stop exits trigger when a trade touches or crosses the stop and fill at that trade price with adverse slippage.
- Take-profit exits trigger when a trade touches or crosses the target and fill at the target price, without favourable slippage. If one trade would trigger both sides, the engine checks the stop first.
- Stop/target price movement is restricted to valid tick increments. Stops can be trailed but cannot be placed through the current price; targets must remain at least one tick beyond it.
- A position still open at 11:30 is closed at the last available trade before the end, with adverse exit slippage. Pending entries are cancelled at the session end.
- Trade net P&L subtracts two commissions. Session net P&L is the sum of its closed trades. A breakeven trade is not counted as a winning trade.

### Performance comparison interpretation

The settings comparison shows average net P&L per completed session and the proportion of profitable sessions. It also shows session and trade sample counts. The timeframe comparison groups sessions by 1-minute versus 5-minute view. The IB comparison groups by cutoff and includes only sessions where IB lines were shown.

Older sessions created before setting metadata existed are not assigned guessed settings; they are excluded from these comparisons. Sessions with IB lines hidden are excluded from the cutoff comparison. These are observational results from different random days, and another setting may differ at the same time. They are useful for reviewing personal practice, but they do not establish that one setting caused a better result.

## 3. Architecture

```mermaid
flowchart LR
  subgraph LocalApp[Local Mac or desktop]
    UI[React single-page interface\nLightweight Charts]
    API[Python stdlib HTTP server]
    Engine[Replay engine\nchronological trade processing]
    DB[(SQLite\nsessions and settings)]
    Files[(Local Databento library\nmanifest + gzip CSV)]
    UI -->|HTTP JSON API| API
    API --> Engine
    API <--> DB
    Engine --> Files
  end
  Builder[Optional Databento downloader] -->|estimates first; explicit opt-in download| Files
  Shell[Tauri macOS wrapper] --> UI
  Shell --> API
```

### Runtime modes

**Browser / Python mode:** the Python server serves the built `dist/` interface and JSON API, by default at `http://localhost:8765`. It binds to `127.0.0.1` by default. `NQ_DATA_DIR`, `NQ_STORAGE_DIR`, `NQ_WEB_DIR`, `NQ_HOST`, and `PORT` override the corresponding local paths or host/port.

**Tauri macOS mode:** the Tauri webview loads the bundled frontend. Tauri starts a PyInstaller-built Python server on a free loopback port and exposes that URL to the frontend through the `api_base` command. The user selects a local data folder through the native directory picker; the path is saved in app-local settings. The app bundle contains the frontend and server executable, not the Databento dataset. Results are saved in Tauri's app-data directory. The current build is ad-hoc signed and not notarised for general distribution.

**Docker mode:** the container serves the browser frontend and binds its host port to loopback in Compose. The market-data folder is mounted read-only and `storage/` is mounted for persistent SQLite results. The sample Compose fallback path is specific to the original developer's Mac; other users should set `NQ_DATA_DIR` explicitly.

### Replay data flow and look-ahead boundary

The backend loads the selected session's trade tuples into memory, ordered by event timestamp. Replay starts with the index of the first trade at or after 09:30. Each advance processes only trades before the new replay time, updates the current one-minute candle, evaluates any pending order or position levels, and returns a snapshot. Only completed and already-forming candles up to that point are included. Before completion, the snapshot omits the real date and weekday. The finished snapshot includes them.

This boundary is the core anti-look-ahead rule. A rebuild should preserve it at the server/API layer; hiding future rows with CSS or only in the chart is insufficient. Do not send future ticks, the real day, a source timestamp, or an unfiltered full-session file to the browser during practice.

The UI advances the server at 250 ms intervals by `speed × 0.25` replay seconds. It pauses if the document becomes hidden. A client-side in-flight guard avoids overlapping advances and waits for an advance before applying an order change.

## 4. Data specification and downloader

### Required on-disk library

```text
nq-2026/
├── manifest.json
└── trades/
    ├── nq-2026-01-02.trades.csv.gz
    └── ...
```

Each CSV has the columns `ts_event`, `price`, and `size`:

- `ts_event`: Unix event timestamp in nanoseconds.
- `price`: integer price at Databento's 1e-9 scale; the engine divides by 1e9.
- `size`: number of contracts in the trade.

The manifest has a `days` map keyed by ISO date. A usable entry is marked `complete` and contains a relative `file` path. The downloader also records request parameters, estimate, record count, first and last event, minute coverage, total volume, compressed byte count, and SHA-256. The application reads only complete weekday entries that are not in its hard-coded 2026 US cash-market holiday set and whose referenced file exists.

The current downloader request is `GLBX.MDP3`, schema `trades`, symbol `NQ.v.0`, input symbology `continuous`. Its window is 08:30 inclusive to 11:30 exclusive in `America/New_York`; conversion to UTC accounts for daylight saving time. It does not retrieve order-book depth. The downloader requires at least one valid trade in each of the 180 minutes and validates the resulting file through the app loader before publishing a manifest entry.

The optional downloader defaults to estimate-only. It estimates every missing selected session before requesting trade data. A paid data request requires `--download` and a user-selected `--max-cost`; the limit checks the returned estimate, not the eventual bill. Existing validated days are skipped. A lock prevents concurrent download runs; data files and manifest writes use temporary files and atomic replacement where applicable. No API key is needed to run the replay app; the key is only for the optional downloader and must remain local.

### Data rights and redistribution

The repository does not include raw market data. The local user is responsible for Databento access and for following the terms of their specific account and dataset licence. Keep API keys, raw files, derived files, and manifests containing private operational details out of GitHub. Do not bundle the local library in a public release or offer it to other users unless the applicable data agreement explicitly permits that use. Obtain written/licence clarity for a public, multi-user display product before designing its data delivery model.

## 5. Persistence and API

### Local SQLite model

The `sessions` table stores a random session ID, selected date, JSON-encoded replay state, completion flag, creation time, chart timeframe, IB cutoff, and whether IB lines were shown. Startup uses additive SQLite migrations for the three settings columns. Existing rows receive `NULL` for settings that cannot be recovered; they remain usable for review and general statistics.

The JSON replay state contains commission, slippage, elapsed time, open position, pending order, closed trades, and completion state. Bars and loaded ticks are reconstructed from the source file when a session is reopened. An in-memory cache keeps at most four reconstructed replay objects. Browser local storage remembers the active session ID and current chart preferences; SQLite remains the durable history.

In browser mode, SQLite defaults to the project `storage/` folder. In Tauri mode, `NQ_STORAGE_DIR` points into the platform's app-data directory. Keep this database when updating the app if you want to preserve results.

### Current HTTP interface

All API payloads are JSON. This API is designed for the local app, not as a public Internet API.

| Method and path | Purpose |
| --- | --- |
| `GET /api/config` | Report available data-day count, source/year and whether a manifest is present. |
| `GET /api/stats` | Return aggregate, weekday, entry-time, history, and settings-group statistics for completed sessions. |
| `GET /api/session/{id}` | Restore a session snapshot. The real date appears only if it is complete. |
| `POST /api/session` | Start a random session. Body includes commission, slippage, timeframe, IB cutoff and IB visibility. |
| `POST /api/session/{id}/advance` | Advance replay by a bounded number of seconds. |
| `POST /api/session/{id}/order` | Place a long or short entry with stop/target distances. |
| `POST /api/session/{id}/bracket` | Move a stop or target to an absolute price. |
| `POST /api/session/{id}/flatten` | Close an open position at the next trade or cancel a pending entry. |
| `POST /api/session/{id}/finish` | Process the remaining session through 11:30. |
| `POST /api/data-folder` | Tauri-only workflow: validate a selected local library and save its path. |

The server checks request origin for POST and only permits its special Tauri origins for CORS preflight. It has no user accounts or authentication because it is intended to run locally. Do not expose this service to the public Internet as-is.

## 6. Repository map and rebuild notes

| Path | Responsibility |
| --- | --- |
| `frontend/main.jsx` | React UI, chart, replay controls, order panel, stats and settings comparisons. |
| `frontend/style.css` | Dark responsive interface styling. |
| `frontend/index.html`, `build.mjs` | SPA entry and esbuild bundling into ignored `dist/`. |
| `backend/engine.py` | Databento CSV loader, candles, simulated order lifecycle, replay snapshots. |
| `backend/server.py` | Local HTTP API, SQLite persistence, session sampling, data-folder validation. |
| `scripts/download_data.py` | Optional estimate-first Databento downloader and library validator. |
| `scripts/requirements.txt` | Optional downloader dependencies; replay server uses Python standard library. |
| `src-tauri/` | Tauri v2 macOS shell, local sidecar launch, picker permissions and bundle configuration. |
| `scripts/build-mac-app.sh`, `scripts/desktop_server.py` | PyInstaller sidecar and local Mac app build steps. |
| `Dockerfile`, `compose.yaml` | Container build and local Compose launch. |
| `tests/test_engine.py`, `tests/test_download.py` | Offline unit coverage for replay and downloader rules. |
| `tests/browser/replay.spec.js` | Browser-level replay flow. |

For the browser app, follow the current README. For the Mac desktop app, build on macOS with Node.js, Python 3, Rust/Cargo and Xcode Command Line Tools using `npm run build:mac`. The build downloads tool dependencies but not Databento market data. Build artifacts, sidecar executable, generated Tauri schemas, local storage, and downloaded data are ignored by Git.

The repository includes offline unit tests and Playwright browser tests. Consult `playwright.config.js` for its server and data-folder assumptions before running browser tests on another machine. At minimum, a rebuild should compile the frontend, compile the Python modules, build the platform target, and then exercise a replay using a legally usable local fixture/library. Do not use a paid download just to validate the application.

## 7. Known limitations of the current application

- The calendar, holiday list and data-year metadata are specific to 2026. A later-year project needs a maintained exchange calendar and explicit handling for early closes, DST, contract rollover and missing data.
- The local server is a single-user process with no login, tenant model, public API contract, account recovery, or hosted operations.
- Session selection is random over unseen dates, not stratified by weekday, volatility, event, or market regime. The UI does not currently explain why a date was selected.
- The 5-minute chart is a presentation aggregation; replay and fills remain trade-event driven.
- Fill assumptions are simplified and do not simulate order-book liquidity, bid/ask spread, latency, market impact, or exchange queue priority.
- One contract size is modelled. There is no scaling in/out, partial fills, multiple positions, broker connection, real-time feed, alerts, strategy automation, or tax/accounting export.
- The chart uses TradingView Lightweight Charts. Its licence and notices must be retained as required when changing or redistributing the interface. Check every dependency's licence for a new distribution model.
- The desktop build is currently a personal Mac build, not a signed/notarised installer for broad distribution.

## 8. Lessons and design requirements for a public web version

A public version is a separate product and trust boundary. Keep the current local simulator as a reference implementation, but make explicit product, legal, security and operations decisions before deploying a hosted service.

### Data licensing is the first gate

Do not upload or serve the developer's Databento files to the public site. Confirm with Databento the exact permitted use for public display, derived data, non-display use, user count, caching, retention, redistribution, and any per-user reporting or exchange fees under the intended plan. If those rights are unavailable or too costly, design an alternative such as a user-supplied licensed data source or a local-only edition. Make this a release blocker, not a post-launch clean-up item.

### Hosted architecture to design

- Replace local folder selection with a server-side data-library abstraction. Keep licensed raw data in access-controlled storage; restrict each route to data the current user/session is entitled to view.
- Add identity and tenant isolation. Authorise every session and trade mutation against the signed-in user; use opaque IDs as identifiers, never as the only access control.
- Use a transactional persistent database such as PostgreSQL for users, settings, sessions, trades and audit events. Define backup, restore, retention and deletion policies. Add a cache/queue only when measured concurrency requires it.
- Make the server authoritative for session clock, sequence position, orders, fills, P&L and completion. Validate and rate-limit advances and order changes; protect against replay, duplicated requests, guessed IDs and clock-skipping. Consider versioned/idempotent mutations so retries cannot apply an order twice.
- Preserve the anti-look-ahead invariant. The browser should receive only the current prefix of the replay and its synthetic time labels. Test the API itself for hidden date, source timestamps, future bars, future volume and metadata leakage—not just the rendered page.
- Decide replay fairness: whether users on a cohort share a session day, whether a user may replay a day, how hidden dates are sampled, and how you prevent public users from sharing revealed answers with users who have not finished.
- Use HTTPS, secure session cookies or a vetted token flow, CSRF/origin protections, input validation, strict CORS, security headers, dependency updates, secret management and per-user/request limits. Never expose a Databento key or administrative credential to the browser.
- Add operational requirements: health checks, structured privacy-conscious logs, error reporting, migrations, backup tests, usage/cost monitoring, abuse response, incident process, support workflow, and a way to export or erase a user's practice history.
- Publish clear terms, privacy information, simulator limitations, data provenance and licence notices. Avoid implying that historical practice results guarantee live performance.
- Test multiple users concurrently, reconnects, app restarts, duplicated requests, clock boundary cases, data gaps, time zones/DST, day rollover, database migration, entitlement enforcement, and deliberate attempts to inspect future data.

### Public-web migration sequence

1. Confirm data rights and choose an access model before writing a hosted data endpoint.
2. Write public-user stories, privacy/retention policy, abuse model, and a budget for market data and hosting.
3. Extract the replay engine behind a typed service boundary and add deterministic replay fixtures so the same input produces the same candles, fills and score.
4. Introduce authentication and tenant-scoped persistence; migrate local session JSON into explicit session/trade records with a documented schema.
5. Implement server-authoritative replay sequencing and prove no-look-ahead at the API boundary.
6. Add billing/entitlements only after costs and licence rights are known; instrument per-user data consumption and concurrency.
7. Run a small private beta with synthetic or properly licensed data, then assess operational and legal readiness before public launch.

## 9. Glossary

- **NQ:** CME E-mini Nasdaq-100 futures contract.
- **MNQ:** Micro E-mini Nasdaq-100 futures contract; smaller contract value than NQ.
- **IB / initial balance:** in this app, the high and low between 09:30 and a user-selected cutoff.
- **Blind session:** a replay where date and weekday are withheld until completion.
- **Look-ahead bias:** making a decision with information that would not yet have been available at that point in time.
- **Continuous symbol (`NQ.v.0`):** a vendor-defined stitched futures reference; its contract-roll and adjustment behaviour may differ from a charting platform's continuous contract.
- **Databento event timestamp:** `ts_event`, the source timestamp used to order trades and align them to the New York session window.
