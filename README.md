# NQ Replay

A local practice app for the first two hours of the New York market open. Built with React, Lightweight Charts, a Python server and SQLite. It uses Databento data you have already downloaded; the app does not need an API key or make paid API requests.

## Getting started on your Mac

Double-click `start.command`, or run:

```sh
cd /Users/bertvanderlingen/nq-replay
npm ci
npm run build
python3 backend/server.py
```

Open **http://localhost:8765**. To stop the app, press Ctrl+C in the terminal. Node.js 22+ and Python 3.11+ are required. After the initial installation, the app works offline.

The default data directory is `~/Downloads/databento/nq-2026`. To use another location:

```sh
NQ_DATA_DIR=/path/to/nq-2026 python3 backend/server.py
```

## Practising

1. Select **New blind session**. The app loads a random day, favouring days you have not practised yet. Pre-market data is visible from 08:30, with the replay paused at 09:30.
2. Set your stop and target distances in points, choose Long or Short, then press Play. Orders fill on the next trade. You always trade one NQ contract.
3. Choose a replay speed from 1× to 120×. Replay pauses when the browser tab is hidden. Reloading restores the same session in a paused state.
4. Drag the SL and TP lines; replay pauses while you drag. You can also enter exact prices in the position panel. The entry price stays fixed.
5. At 11:30, any remaining position closes and the date is revealed. **Finish session** processes the remaining trades with your existing stop and target, then shows the result.
6. Open **Performance** to see your overall result, win rate, session history and average net P&L by weekday and 15-minute entry window. Break-even trades count as non-winning trades. Only completed sessions are included. Trade counts appear alongside the averages.

The chart displays 1- and 5-minute candles with volume. A forming candle contains only trades that have already occurred. During an active session, the frontend receives no real date, future ticks or future candles; the horizontal axis uses a fictional date with New York times. The full chart remains available after the session ends.

## Data and simulation

- The current download contains 239 eligible trading days, from 2 January to 14 December 2026. US cash-market holidays are excluded using the [NYSE calendar](https://www.nyse.com/trade/hours-calendars). Half-days remain eligible when the morning session is open.
- Source: `GLBX.MDP3`, `trades`, `NQ.v.0`. Raw CSV files are read only. Prices are scaled by 1e9 and volume comes from `size`; candles are built using `ts_event`. Records with identical timestamps retain their source order.
- NQ: $20 per point and a tick size of 0.25 points ($5), as specified in the [CME contract specification](https://www.cmegroup.com/markets/equities/nasdaq/e-mini-nasdaq-100.contractSpecs.html).
- Market entries and manual exits fill on the next trade, plus adverse slippage. Stops fill at the price of the trade that touches or crosses the stop, plus slippage. Take-profit orders fill at the target price when touched or crossed, without favourable slippage.
- The default commission of $2.50 per side and slippage of 1 tick are practice assumptions, not a broker quote. You can adjust them for the next session. They remain fixed throughout each session.
- At 11:30, the app uses the last available trade before 11:30, plus adverse exit slippage. The selected source data contains no trades at or after 11:30.
- This trade-based simulation does not model the bid/ask spread, queue position or available liquidity. A touched target may therefore fill more optimistically than it would in the real market.
- When reviewing a session in TradingView, a continuous contract may use a different rollover method or price adjustment. Use the revealed date and check the contract period.

## Storage and Docker

Results and active sessions are stored in `storage/replay.sqlite3`. Back up this directory to preserve your progress. Source data is stored outside the project. The older `nq-open-trainer` and `nq-open-trainer-review` projects are left unchanged.

With Docker Desktop running:

```sh
docker compose up --build -d
```

Open the same URL, http://localhost:8765. Stop the local Python server first if that port is already in use. Compose mounts the data as read-only and uses the same local `storage` directory. To stop the container, run `docker compose down`. The database is preserved.

The Compose configuration has been checked. The container build has not yet been run on this Mac because the Docker daemon was not running.

## Verification

```sh
npm test
npm run build
npx playwright test
```

The browser tests use a separate temporary SQLite database and real local market data, so they do not affect your results. If necessary, run `npx playwright install chromium` first. The tests cover date concealment, volume accumulation, market orders, draggable levels, session restoration, automatic closing, analytics, mobile layout and server validation. Browser-test screenshots are saved in `test-results/`.

The local server listens on 127.0.0.1 only by default. This prototype is intended for a single local user, with no login. Stopping the process pauses the session; restarting and reloading restores the saved time and position.

Charts: [TradingView Lightweight Charts](https://www.tradingview.com/lightweight-charts/), Apache-2.0. The required attribution appears in the interface, and licence comments are preserved in the build.
