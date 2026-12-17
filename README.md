# NQ Replay

A local practice app for the first two hours of the New York market open. Built with React, Lightweight Charts, a Python server and SQLite. It replays locally stored Databento data; the replay app does not need an API key or make paid API requests. An optional [download script](#downloading-data-from-databento) prepares new sessions using your own Databento account.

For a rebuild-oriented explanation of the product behaviour, replay rules, data format, API, architecture and public-web considerations, see the [functional and technical project blueprint](docs/PROJECT_BLUEPRINT.md).

![NQ Replay showing a candlestick chart, volume, replay controls and an open short position with entry, stop-loss and take-profit levels](docs/images/nq-replay.png)

## Why NQ Replay exists

NQ Replay is designed to help traders practise with intention before trading the E-mini Nasdaq-100. Its aim is to build confidence, a consistent routine and pattern recognition through repeated, blind replay of real market sessions.

The central practice rule is simple: **trade what is in front of you**. The session date stays hidden while you trade, helping reduce hindsight bias and encourage decisions based on the price and volume available at that moment.

The replay focuses on the first two hours of the New York cash-market open, when participation and trading activity are often elevated and the market is actively discovering prices. This is a useful period to study through a market-auction lens: observe how price moves, where volume develops and whether buyers or sellers gain acceptance. Market conditions vary, and no time window guarantees better outcomes.

The opening range, or **initial balance (IB)**, gives traders a shared reference. In this project, IB means the high and low of the first hour after the cash-market open, 09:30–10:30 New York time. Traders can use those levels to study possible breakout, rejection or retest setups, then define an invalidation point and a stop before entry. The goal is to practise setups with a clear risk and potentially favourable reward relative to that risk; an attractive risk-to-reward ratio does not make a trade safe or profitable.

NQ is a large contract. Practising with one simulated NQ contract is intended to help users prepare for its price movement and contract value, compared with the smaller MNQ contract. Simulation cannot reproduce the emotional or financial consequences of live trading, and confidence from replay does not guarantee success in a funded account. Use the simulator to practise process, risk limits and consistency rather than to predict profits.

## Desktop setup: macOS, Windows and Linux

NQ Replay runs locally in your web browser. You start a small server on your computer, then open **http://localhost:8765**. Keep the terminal open while practising; press **Ctrl+C** there to stop the server. No separate database installation is needed: Python includes SQLite support.

### Prefer a guided setup?

If you are new to Terminal or PowerShell, you can ask an AI assistant to guide you through the steps below one at a time. Open the [NQ Replay README](https://github.com/bvdlingen/NQ-Replay#desktop-setup-macos-windows-and-linux) and paste the prompt for your computer into ChatGPT or another assistant. Tell it what you see after each step; you do not need to understand or run every command at once.

**Never paste your Databento API key into a chat.** Keep your key and downloaded market data on your computer. The repository does not include market data. The download script estimates costs first; do not approve a paid download until you have reviewed the estimate and chosen a maximum budget.

**Mac prompt**

```text
Help me install and start NQ Replay on my Mac using the setup guide at https://github.com/bvdlingen/NQ-Replay#desktop-setup-macos-windows-and-linux. Guide me one step at a time, explain what each step does, and wait for me to share the result before continuing. I am new to Terminal. Use the macOS instructions and the default local data folder unless I tell you otherwise. If market data is missing, help me check that first. Never ask me to paste an API key, password, or market-data files into chat. Do not start a paid Databento download; first show me how to get a cost estimate and let me decide my own budget.
```

**Windows prompt**

```text
Help me install and start NQ Replay on my Windows PC using the setup guide at https://github.com/bvdlingen/NQ-Replay#desktop-setup-macos-windows-and-linux. Guide me one step at a time, explain what each step does, and wait for me to share the result before continuing. I am new to PowerShell. Use the Windows instructions and the default local data folder unless I tell you otherwise. If market data is missing, help me check that first. Never ask me to paste an API key, password, or market-data files into chat. Do not start a paid Databento download; first show me how to get a cost estimate and let me decide my own budget.
```

### 1. Install the prerequisites

- **Node.js 22 or later**, including npm. Choose a supported LTS release from the [official Node.js download page](https://nodejs.org/en/download).
- **Python 3.11 or later**. macOS and Windows installers are available from [Python.org](https://www.python.org/downloads/). On Linux, use your distribution's package manager or an appropriate Python installation.
- A web browser and your prepared local market-data folder (see below).

On Windows, install Python with the `py` command available. Reopen your terminal after installing Node.js or Python so it can find the new commands. On Linux, ensure Python's `venv` support is installed; on Debian/Ubuntu this is normally the `python3-venv` package.

The setup commands create an isolated Python environment and install `tzdata`. This supplies the New York time-zone definitions required by the replay, particularly on Windows, where an IANA time-zone database is often unavailable. See the [Python time-zone documentation](https://docs.python.org/3/library/zoneinfo.html#data-sources).

### 2. Download the app and prepare your data

On the [GitHub repository page](https://github.com/bvdlingen/NQ-Replay), choose **Code → Download ZIP**. Extract it, then rename the extracted folder to `NQ-Replay` and place it in your home folder. The commands below assume this location. You can use another folder by adjusting the `cd` command.

**Market data is not included in the repository.** Downloading the app alone is not enough to start a replay. Use an existing prepared dataset, or follow [Downloading data from Databento](#downloading-data-from-databento) after creating the Python environment below. The download script creates both the data files and the manifest; the replay app itself does not download data.

By default, it looks in:

| Operating system | Default market-data folder |
| --- | --- |
| macOS / Linux | `~/Downloads/databento/nq-2026` |
| Windows | `%USERPROFILE%\Downloads\databento\nq-2026` |

This folder must contain `manifest.json` and the gzip-compressed CSV files referenced by it. Keep the relative file paths intact. The expected layout is, for example:

```text
nq-2026/
├── manifest.json
└── session-2026-12-11.csv.gz
```

The manifest must have a `days` object, with each usable date marked `complete` and linked to its data file:

```json
{
  "days": {
    "2026-12-11": {
      "status": "complete",
      "file": "session-2026-12-11.csv.gz"
    }
  }
}
```

This is a format example, not a supplied session. CSV files must contain `ts_event` (Unix nanoseconds), `price` (integer price scaled by 1e9) and `size` (contracts), with sufficient coverage from 08:30 to just before 11:30 New York time. Arbitrary Databento exports may need conversion to this format.

### 3. Install and start on macOS

Open **Terminal** and run:

```sh
cd "$HOME/NQ-Replay"
node --version
npm --version
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install tzdata
npm ci
npm run build
.venv/bin/python backend/server.py
```

Open **http://localhost:8765** in your browser. The server stays running in Terminal.

For subsequent launches, you only need:

```sh
cd "$HOME/NQ-Replay"
.venv/bin/python backend/server.py
```

The included `start.command` is a macOS shortcut that installs missing Node dependencies, rebuilds the frontend and starts the server using `python3` from your environment. The commands above explicitly use the isolated Python environment and also work if Finder cannot launch the shortcut.

### 4. Install and start on Windows

Open **PowerShell** and run:

```powershell
cd "$HOME\NQ-Replay"
node --version
npm.cmd --version
py --version
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install tzdata
npm.cmd ci
npm.cmd run build
.\.venv\Scripts\python.exe backend/server.py
```

Open **http://localhost:8765** in your browser. Keep PowerShell open while practising.

For subsequent launches:

```powershell
cd "$HOME\NQ-Replay"
.\.venv\Scripts\python.exe backend/server.py
```

Using `npm.cmd` avoids PowerShell's script-execution restrictions on `npm.ps1`. These commands call the virtual environment directly, so you do not need to activate it or change PowerShell's execution policy. If your Python installation provides `python` rather than `py`, use `python` for the version check and environment creation, after checking that it is version 3.11 or later.

### 5. Install and start on Linux

Open a terminal and run:

```sh
cd "$HOME/NQ-Replay"
node --version
npm --version
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install tzdata
npm ci
npm run build
.venv/bin/python backend/server.py
```

Open **http://localhost:8765** in your browser. For subsequent launches:

```sh
cd "$HOME/NQ-Replay"
.venv/bin/python backend/server.py
```

If creating the environment fails because `venv` or `ensurepip` is missing, install your distribution's Python virtual-environment package and retry. Check the version of any distribution-provided Node.js package: the app requires version 22 or later.

### Using a different market-data folder

Set `NQ_DATA_DIR` to the folder containing `manifest.json`, not to an individual CSV file. For macOS/Linux:

```sh
export NQ_DATA_DIR="/path/to/nq-2026"
.venv/bin/python backend/server.py
```

For Windows PowerShell:

```powershell
$env:NQ_DATA_DIR = "D:\Market Data\nq-2026"
.\.venv\Scripts\python.exe backend/server.py
```

Run these from the app folder. The setting lasts for the current terminal session; set it again when opening a new terminal. After installing dependencies and preparing the data, the app works offline.

### Updating and troubleshooting

After replacing the source with a newer version, preserve your `storage` folder, run `npm ci` and `npm run build` again (`npm.cmd` in PowerShell), then restart the Python server and refresh the browser. Do not copy `node_modules` or `.venv` between operating systems; recreate them on each computer.

| Problem | What to try |
| --- | --- |
| `node`, `npm`, `python3` or `py` is not recognised; PowerShell blocks `npm.ps1` | Install Node.js 22+ and Python 3.11+, reopen the terminal, then check `node --version` and your Python version. In PowerShell, use `npm.cmd` instead of `npm` for setup commands. |
| The browser cannot connect, or port 8765 is already in use | Keep the server terminal open and check it for an error. Open `http://localhost:8765`, not the HTML file. If another app uses port 8765, stop that app or start NQ Replay on another port with `PORT=8766` (macOS/Linux) or `$env:PORT = "8766"` (PowerShell); then open `http://localhost:8766`. |
| No sessions appear; `manifest.json` or a complete-session error is reported | Check that `NQ_DATA_DIR` points to the `nq-2026` folder containing `manifest.json` and the referenced files. The repository does not include market data. If you have not downloaded data, follow the Databento guide below; review its estimate before any paid download. |
| `ZoneInfoNotFoundError: America/New_York` | Install time-zone data with the same Python environment used to start the server: `.venv/bin/python -m pip install tzdata` on macOS/Linux, or `\.venv\Scripts\python.exe -m pip install tzdata` in PowerShell. |
| Changes do not show up, or the page shows an older interface | Stop the server with Ctrl+C, rebuild using `npm run build` (`npm.cmd run build` in PowerShell), start the server again and refresh the browser. |

These instructions have been checked against the code. The app has been run on macOS; Windows and Linux desktop installations have not yet been tested here.

## FAQ

**Does the download include market data?** No. The app source is public, but historical market data is not included. You need your own prepared Databento files or must download data using your own Databento account. Keep the files local and follow the data provider's licence; do not upload them to GitHub or include them in an app release.

**Do I need a Databento API key just to use the app?** No. The replay app reads an existing local dataset and does not contact Databento. A key is only needed if you choose to use the optional downloader. Never share the key in chat or commit it to Git.

**Why are the session date and weekday hidden?** They are revealed after the replay so you can practise making decisions from the price action in front of you, with less hindsight bias.

**How realistic are the simulated fills?** They use historical trades with simplified assumptions for slippage and commission. They do not model the bid/ask spread, queue position or available liquidity, so results can differ from live trading.

**Where are my results saved?** Locally in `storage/replay.sqlite3` inside the app folder. Back up the `storage` folder before moving or replacing the app if you want to keep your session history.

## Downloading data from Databento

The optional [`scripts/download_data.py`](scripts/download_data.py) uses the [official Databento Python SDK](https://pypi.org/project/databento/) to prepare files for this app. You need a Databento account, an API key and access to `GLBX.MDP3`. Downloading historical data may incur charges on your account.

It requests `trades` for the continuous symbol `NQ.v.0`, from **08:30 inclusive to 11:30 exclusive, America/New_York**, with daylight-saving adjustments. It writes gzip-compressed CSV files with integer nanosecond timestamps and unscaled integer prices, plus the `manifest.json` used by the app. No separate conversion is required.

### Install the optional downloader

From the app folder, after creating `.venv` in the desktop setup instructions:

macOS/Linux:

```sh
.venv/bin/python -m pip install -r scripts/requirements.txt
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r scripts/requirements.txt
```

### Estimate first, then download

For macOS/Linux, estimate one past session:

```sh
.venv/bin/python scripts/download_data.py --dates 2026-12-11
```

For Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts/download_data.py --dates 2026-12-11
```

The script prompts for your API key without displaying or saving it. Alternatively, it reads `DATABENTO_API_KEY` from the process environment. There is deliberately no command-line key argument, and `.env` files are not loaded automatically. Never paste your actual key into source files, README examples or Git commits.

By default, the script only requests [cost estimates](https://databento.com/docs/api-historical/metadata/metadata-get-cost?lang=python). It does not request trade data or write data files. When you are happy with the estimate, opt in to downloading and set a limit in US dollars:

```sh
.venv/bin/python scripts/download_data.py --dates 2026-12-11 --download --max-cost 1.00
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts/download_data.py --dates 2026-12-11 --download --max-cost 1.00
```

`1.00` is an example of a limit you choose, not a quoted price. The script estimates **all missing sessions before requesting any trade data** and stops if their combined estimate exceeds `--max-cost`. This is a limit on the provider's cost estimates for one invocation, not a guaranteed billing cap. Check your Databento account for actual charges. Failed or incomplete data requests may still incur charges; the script does not retry them automatically.

### Choose dates and the output folder

You can request several dates or an inclusive date range:

```sh
.venv/bin/python scripts/download_data.py --dates 2026-12-10,2026-12-11
.venv/bin/python scripts/download_data.py --start 2026-12-01 --end 2026-12-11
```

These examples only estimate costs. Add `--download --max-cost YOUR_LIMIT` to download. On Windows, replace `.venv/bin/python` with `.\.venv\Scripts\python.exe`.

The output defaults to `~/Downloads/databento/nq-2026`, or `NQ_DATA_DIR` if it is set. To choose another location:

```sh
.venv/bin/python scripts/download_data.py --dates 2026-12-11 --output "/path/to/nq-data"
```

Point the replay app's `NQ_DATA_DIR` at the same folder afterwards. Restart the app and refresh the browser to see newly available sessions.

### Resuming and data checks

- Existing complete sessions are checked with the app's loader and skipped, without another cost estimate or download for those dates. Existing manifest metadata and other days are preserved.
- Weekends and the app's listed 2026 US cash-market holidays are skipped. The holiday list is currently specific to 2026; this is not a general exchange-calendar service. Today and future dates are rejected, and recently completed dates may not yet be available from Databento.
- New sessions must contain valid trades in all 180 minutes of the practice window. Invalid prices, invalid sizes and out-of-window records are discarded; event order is preserved at nanosecond precision. A missing minute rejects the session, even if it reflects a genuine trading halt. Minute coverage cannot prove that every source trade is present.
- Only validated files are published to the manifest. Each completed day is saved before starting the next, so rerunning after a failure skips earlier successful days. If a crash leaves a data file without its manifest entry, the script refuses to overwrite it; inspect and recover that file before retrying.
- A `.download.lock` prevents concurrent download runs in the same folder. After a crash, remove it only once you have checked that no downloader is still active.
- Downloaded CSV/DBN files, local `data/` directories and `.env` files are excluded from Git. Keep your market data and credentials local; they are not needed in a source-code commit.

The downloader is covered by offline tests with simulated API responses, including budget rejection, daylight-saving changes, interrupted runs and compatibility with the replay loader. No paid download was performed as part of these tests.

## Practising

1. Select **New blind session**. The app loads a random day, favouring days you have not practised yet. Pre-market data is visible from 08:30, with the replay paused at 09:30.
2. Set your stop and target distances in points, choose Long or Short, then press Play. Orders fill on the next trade. You always trade one NQ contract.
3. Choose a replay speed from 1× to 120×. Replay pauses when the browser tab is hidden. Reloading restores the same session in a paused state.
4. Drag the SL and TP lines; replay pauses while you drag. You can also enter exact prices in the position panel. The entry price stays fixed.
5. Use the **Opening range ends** slider to choose an initial-balance window from 09:45 to 10:30 in five-minute increments. Once replay reaches the selected time, the chart draws the IB high and low from 09:30 to that cutoff. This lets you compare opening-range definitions without showing levels before their data is available. The visibility toggle and selected cutoff are saved in this browser.
6. At 11:30, any remaining position closes and the date is revealed. **Finish session** processes the remaining trades with your existing stop and target, then shows the result.
7. Open **Performance** to see your overall result, win rate, session history and average net P&L by weekday and 15-minute entry window. Break-even trades count as non-winning trades. Only completed sessions are included. Trade counts appear alongside the averages.

Performance also compares average net P&L per completed session and the percentage of profitable sessions by chart timeframe and IB cutoff. The timeframe, selected cutoff and IB visibility are recorded when a session starts; these controls are locked until that session ends. Cutoff comparisons include sessions where IB lines were shown. Older sessions without recorded settings and sessions with IB lines hidden are left out of the relevant comparison. These comparisons reflect your decisions on different randomly selected days, not a mechanical strategy backtest; compare the sample counts before drawing conclusions. The candle timeframe changes only the chart view; fills still use the underlying trades.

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

Docker is an alternative to installing Node.js and Python on the host. With Docker and Compose available and the Docker engine running, open a terminal in the app folder and set your data path explicitly. The current Compose fallback path is specific to the original developer's Mac.

macOS/Linux:

```sh
export NQ_DATA_DIR="/absolute/path/to/nq-2026"
docker compose up --build -d
```

Windows PowerShell (with Docker Desktop using Linux containers):

```powershell
$env:NQ_DATA_DIR = "C:/Users/YourName/Downloads/databento/nq-2026"
docker compose up --build -d
```

Open the same URL, http://localhost:8765. Stop the local Python server first if that port is already in use. Compose mounts the data as read-only and uses the same local `storage` directory. To stop the container, run `docker compose down`. The database is preserved.

The Compose configuration has been checked. The container build has not yet been run on this Mac because the Docker daemon was not running.

## macOS desktop app (personal use)

On a Mac with Node.js, Python 3, Rust/Cargo and Xcode Command Line Tools installed, run `npm run build:mac` from the project folder. This creates a locally ad-hoc-signed `NQ Replay.app` under `src-tauri/target/release/bundle/macos/`. The first build downloads the Tauri and PyInstaller build dependencies. macOS may show a security prompt for this locally built app; it is intended for use on the Mac that built it and is not notarised for distribution.

On first launch, choose the folder containing `manifest.json` and the downloaded session files (for example `~/Documents/databento/nq-2026`). The desktop app remembers that location in its local application settings. Session results are saved in the app's local data directory. The downloaded Databento files stay outside the app and are never copied into the app bundle by this build script. Keep the data private and check your Databento plan and licence before sharing data or a packaged app with anyone.

The desktop wrapper bundles the web interface and a standalone local Python server. The server listens only on this Mac's loopback interface; it does not expose a network service to other devices.

## Verification

macOS/Linux, from the app folder:

```sh
.venv/bin/python -m unittest discover -s tests -v
npm run build
PATH="$PWD/.venv/bin:$PATH" npx playwright test
```

Windows backend checks and frontend build:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm.cmd run build
```

The current Playwright server command and `npm start`/`npm test` scripts call `python3`. They are not yet adapted to Windows installations that only expose `py` or `python`; use the direct Python commands above for normal startup and backend checks.

The browser tests use a separate temporary SQLite database and real local market data, so they do not affect your results. If necessary, run `npx playwright install chromium` first. The tests cover date concealment, volume accumulation, market orders, draggable levels, session restoration, automatic closing, analytics, mobile layout and server validation. Browser-test screenshots are saved in `test-results/`.

The local server listens on 127.0.0.1 only by default. This prototype is intended for a single local user, with no login. Stopping the process pauses the session; restarting and reloading restores the saved time and position.

Charts: [TradingView Lightweight Charts](https://www.tradingview.com/lightweight-charts/), Apache-2.0. The required attribution appears in the interface, and licence comments are preserved in the build.
