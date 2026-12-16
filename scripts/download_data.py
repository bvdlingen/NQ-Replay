#!/usr/bin/env python3
"""Prepare NQ Replay data. Default: estimate only; downloading is opt-in."""
import argparse
import csv
import getpass
import gzip
import hashlib
import json
import math
import os
import sys
import tempfile
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from engine import HOLIDAYS, load_ticks

NY = ZoneInfo('America/New_York')
SPEC = dict(dataset='GLBX.MDP3', symbols='NQ.v.0', stype_in='continuous', schema='trades')


def window(day):
    start = datetime.combine(day, time(8, 30), NY)
    end = datetime.combine(day, time(11, 30), NY)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def select_days(dates=None, start=None, end=None, today=None):
    if dates:
        days = {date.fromisoformat(d.strip()) for d in dates.split(',')}
    elif start and end:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if last < first:
            raise ValueError('--end must be on or after --start.')
        days = {first + timedelta(days=n) for n in range((last-first).days + 1)}
    else:
        raise ValueError('Use --dates YYYY-MM-DD,... or both --start and --end.')
    today = today or datetime.now(NY).date()
    if any(day >= today for day in days):
        raise ValueError('Only past dates are supported; exclude today and future dates.')
    return sorted(d for d in days if d.weekday() < 5 and d.isoformat() not in HOLIDAYS)


def read_manifest(folder):
    path = folder / 'manifest.json'
    manifest = json.loads(path.read_text()) if path.exists() else {'days': {}}
    if not isinstance(manifest, dict) or not isinstance(manifest.get('days'), dict):
        raise ValueError('Invalid manifest; expected a days object.')
    for key, value in dict(dataset=SPEC['dataset'], symbol=SPEC['symbols'],
                           stype_in=SPEC['stype_in'], schema=SPEC['schema']).items():
        if key in manifest and manifest[key] != value:
            raise ValueError(f'Existing manifest has a different {key}; use another output folder.')
        manifest[key] = value
    return manifest


def pending_days(folder, manifest, days):
    pending = []
    for day in days:
        entry = manifest['days'].get(day.isoformat(), {})
        if not isinstance(entry, dict):
            raise ValueError(f'Invalid manifest entry for {day}.')
        filename = entry.get('file')
        if entry.get('status') == 'complete' and filename:
            path = (folder / filename).resolve()
            if not path.is_relative_to(folder.resolve()):
                raise ValueError('Manifest file paths must stay inside the data folder.')
            if path.is_file():
                load_ticks(path, day.isoformat())
                print(f'{day}: already downloaded and readable; skipping.')
                continue
        target = folder / 'trades' / f'nq-{day}.trades.csv.gz'
        if target.exists():
            raise ValueError(f'{target.name} exists without a usable complete entry. Check it before retrying; it will not be overwritten.')
        pending.append(day)
    return pending


def normalise(records, day):
    start, end = window(day)
    lo, hi = int(start.timestamp()) * 1_000_000_000, int(end.timestamp()) * 1_000_000_000
    rows = []
    for record in records:
        # DBN streams can also contain symbol mappings and control messages.
        if not all(hasattr(record, field) for field in ('ts_event', 'price', 'size')):
            continue
        ts, price, size = int(record.ts_event), int(record.price), int(record.size)
        if lo <= ts < hi and 0 < price < 2**63 - 1 and size > 0:
            rows.append((ts, price, size))
    rows.sort(key=lambda row: row[0])  # retain nanoseconds and stable exact ties
    minutes = {(row[0] - lo) // 60_000_000_000 for row in rows}
    if len(minutes) != 180:
        raise ValueError(f'{day}: incomplete coverage ({len(minutes)}/180 minutes); not added to the library.')
    return rows


def atomic_json(path, value):
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                     prefix='.manifest-', suffix='.tmp', delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump(value, f, indent=2, allow_nan=False)
            f.write('\n')
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def download_lock(folder):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / '.download.lock'
    try:
        lock = path.open('x')
    except FileExistsError:
        raise ValueError('Another download may be running. If it crashed, remove .download.lock only after checking no downloader is active.') from None
    try:
        with lock:
            lock.write(str(os.getpid()))
        yield
    finally:
        path.unlink(missing_ok=True)


def save_day(folder, manifest, day, records, estimate):
    rows = normalise(records, day)
    relative = f'trades/nq-{day}.trades.csv.gz'
    target = folder / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise ValueError(f'Refusing to overwrite {target.name}.')
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix='.partial', delete=False) as f:
        temp = Path(f.name)
    try:
        with gzip.open(temp, 'wt', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['ts_event', 'price', 'size'])
            writer.writerows(rows)
        load_ticks(temp, day.isoformat())  # verify using the app's own loader
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    manifest['days'][day.isoformat()] = dict(
        status='complete', file=relative, estimated_usd=estimate, records=len(rows),
        first_event_ns=rows[0][0], last_event_ns=rows[-1][0], minutes_with_trades=180,
        total_volume=sum(row[2] for row in rows), bytes=target.stat().st_size,
        sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    atomic_json(folder / 'manifest.json', manifest)
    print(f'{day}: saved {len(rows):,} trades.')


def run(client, folder, days, download=False, max_cost=None):
    if download and (max_cost is None or not math.isfinite(max_cost) or max_cost < 0):
        raise ValueError('--download requires a finite, non-negative --max-cost in USD.')
    manifest = read_manifest(folder)
    pending = pending_days(folder, manifest, days)
    plan = []
    # Estimate the entire plan before making any data requests.
    for day in pending:
        start, end = window(day)
        cost = float(client.metadata.get_cost(**SPEC, start=start, end=end))
        if not math.isfinite(cost) or cost < 0:
            raise ValueError('Databento returned an invalid cost estimate; stopping.')
        plan.append((day, cost))
        print(f'{day}: estimated ${cost:.6f}')
    total = math.fsum(cost for _, cost in plan)
    print(f'{len(plan)} new session(s); estimated total ${total:.6f}.')
    if not download:
        print('Estimate only. To download, add --download --max-cost USD_AMOUNT.')
        return
    if total > max_cost:
        raise ValueError(f'Estimated total ${total:.6f} exceeds --max-cost ${max_cost:.6f}; no data requested.')
    for day, cost in plan:
        start, end = window(day)
        records = client.timeseries.get_range(**SPEC, start=start, end=end)
        save_day(folder, manifest, day, records, cost)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dates', help='Comma-separated dates: YYYY-MM-DD,...')
    parser.add_argument('--start', help='First date, inclusive')
    parser.add_argument('--end', help='Last date, inclusive')
    parser.add_argument('--output', type=Path, default=Path(os.environ.get(
        'NQ_DATA_DIR', str(Path.home() / 'Downloads/databento/nq-2026'))))
    parser.add_argument('--download', action='store_true', help='Opt in to potentially billable data requests')
    parser.add_argument('--max-cost', type=float, help='Maximum total estimated cost for this invocation, in USD')
    args = parser.parse_args()
    try:
        if args.dates and (args.start or args.end):
            raise ValueError('Use either --dates or --start/--end, not both.')
        days = select_days(args.dates, args.start, args.end)
        if args.download and (args.max_cost is None or not math.isfinite(args.max_cost) or args.max_cost < 0):
            raise ValueError('--download requires a finite, non-negative --max-cost in USD.')
        if not days:
            print('No eligible weekdays selected.'); return 0
        folder = args.output.expanduser().resolve()
        # A completed library needs neither credentials nor SDK/API access.
        if not pending_days(folder, read_manifest(folder), days):
            print('All selected sessions already exist.'); return 0
        import databento as db
        key = os.environ.get('DATABENTO_API_KEY', '').strip()
        if not key:
            if not sys.stdin.isatty():
                raise ValueError('Set DATABENTO_API_KEY for non-interactive use.')
            key = getpass.getpass('Databento API key (hidden; not saved): ').strip()
        if not key:
            raise ValueError('An API key is required.')
        client = db.Historical(key)
        if args.download:
            with download_lock(folder):
                run(client, folder, days, True, args.max_cost)
        else:
            run(client, folder, days)
        return 0
    except (ValueError, OSError, ImportError) as error:
        # Avoid echoing provider messages or a key included in an SDK exception.
        message = str(error)
        key = os.environ.get('DATABENTO_API_KEY', '').strip() or locals().get('key', '')
        if key:
            message = message.replace(key, '[redacted]')
        print(f'Error: {message}', file=sys.stderr)
        return 1
    except Exception:
        print('Databento request failed. Check your key, dataset access, dates and connection. No automatic retry was made.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
