"""Offline downloader checks: no credentials or Databento requests."""
import contextlib
import csv
import gzip
import io
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import download_data as dl

DAY = date(2026, 12, 11)


def records(day=DAY):
    start, _ = dl.window(day)
    t = int(start.timestamp()) * 1_000_000_000
    return [SimpleNamespace(ts_event=t+i*60_000_000_000, price=100_000_000_000, size=1)
            for i in range(180)]


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.client = SimpleNamespace(metadata=SimpleNamespace(get_cost=Mock(return_value=.2)),
                                      timeseries=SimpleNamespace(get_range=Mock(side_effect=lambda **kw: records(kw['start'].date()))))
        self.quiet = contextlib.redirect_stdout(io.StringIO())
        self.quiet.__enter__()
        self.addCleanup(self.quiet.__exit__, None, None, None)

    def test_cli_budget_required_before_credentials_or_requests(self):
        fake_sdk = SimpleNamespace(Historical=Mock())
        with patch.dict(sys.modules, {'databento': fake_sdk}), patch.object(sys, 'argv',
                ['download_data.py', '--dates', str(DAY), '--output', str(self.folder), '--download']), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(dl.main(), 1)
        fake_sdk.Historical.assert_not_called()

    def test_cli_provider_error_redacts_key(self):
        key = 'test-credential-for-redaction-only'
        fake_sdk = SimpleNamespace(Historical=Mock(side_effect=ValueError('Rejected ' + key)))
        stderr = io.StringIO()
        with patch.dict(sys.modules, {'databento': fake_sdk}), \
                patch.dict(dl.os.environ, {'DATABENTO_API_KEY': key}), \
                patch.object(sys, 'argv', ['download_data.py', '--dates', str(DAY), '--output', str(self.folder)]), \
                contextlib.redirect_stderr(stderr):
            self.assertEqual(dl.main(), 1)
        self.assertNotIn(key, stderr.getvalue())
        self.assertIn('[redacted]', stderr.getvalue())
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_corrupt_manifest_is_preserved(self):
        path = self.folder/'manifest.json'
        path.write_text('{broken')
        with self.assertRaises(ValueError): dl.run(self.client, self.folder, [DAY], True, 1)
        self.assertEqual(path.read_text(), '{broken')
        self.client.timeseries.get_range.assert_not_called()

    def test_dst_window(self):
        self.assertEqual(dl.window(date(2026, 3, 6))[0].hour, 13)
        self.assertEqual(dl.window(date(2026, 3, 9))[0].hour, 12)
        self.assertEqual(dl.window(date(2026, 11, 2))[0].hour, 13)
        self.assertEqual((dl.window(DAY)[1]-dl.window(DAY)[0]).total_seconds(), 10800)

    def test_date_selection(self):
        self.assertEqual(dl.select_days('2026-12-11,2026-12-12,2026-12-11'), [DAY])
        self.assertEqual(dl.select_days(start='2026-11-26', end='2026-11-29'), [date(2026,11,27)])
        with self.assertRaises(ValueError): dl.select_days('2026-12-11', today=DAY)
        with self.assertRaises(ValueError): dl.select_days(start='2026-12-12', end='2026-12-11')

    def test_estimate_never_downloads_or_writes(self):
        dl.run(self.client, self.folder, [DAY])
        self.client.timeseries.get_range.assert_not_called()
        self.assertEqual(list(self.folder.iterdir()), [])
        kw = self.client.metadata.get_cost.call_args.kwargs
        self.assertEqual(kw['symbols'], 'NQ.v.0')
        self.assertEqual(kw['start'].hour, 13)

    def test_total_budget_checked_before_any_download(self):
        with self.assertRaisesRegex(ValueError, 'exceeds'):
            dl.run(self.client, self.folder, [date(2026,12,10), DAY], True, .3)
        self.client.timeseries.get_range.assert_not_called()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_invalid_budget_and_estimates_fail_closed(self):
        for budget in [None, -1, float('nan'), float('inf')]:
            with self.assertRaises(ValueError): dl.run(self.client, self.folder, [DAY], True, budget)
        for estimate in [-1, float('nan'), float('inf')]:
            self.client.metadata.get_cost.return_value = estimate
            with self.assertRaises(ValueError): dl.run(self.client, self.folder, [DAY], True, 1)
        self.client.timeseries.get_range.assert_not_called()

    def test_output_loads_in_replay_and_rerun_is_free(self):
        dl.run(self.client, self.folder, [DAY], True, .2)
        manifest = dl.read_manifest(self.folder)
        path = self.folder / manifest['days'][str(DAY)]['file']
        ticks = dl.load_ticks(path, str(DAY))
        self.assertEqual(len(ticks), 180)
        self.assertEqual(ticks[0], (0,100,1))
        self.client.metadata.get_cost.reset_mock()
        self.client.timeseries.get_range.reset_mock()
        dl.run(self.client, self.folder, [DAY], True, 0)
        self.client.metadata.get_cost.assert_not_called()
        self.client.timeseries.get_range.assert_not_called()

    def test_precise_sorting_filters_and_exclusive_close(self):
        rows = records()
        first = rows[0].ts_event
        rows += [SimpleNamespace(ts_event=first, stype_in_symbol='NQ.v.0'),
                 SimpleNamespace(ts_event=first+900, price=102_000_000_000, size=1),
                 SimpleNamespace(ts_event=first+100, price=101_000_000_000, size=1),
                 SimpleNamespace(ts_event=first+100, price=103_000_000_000, size=1),
                 SimpleNamespace(ts_event=first, price=2**63-1, size=1),
                 SimpleNamespace(ts_event=first, price=100, size=0),
                 SimpleNamespace(ts_event=first+10800*1_000_000_000, price=100, size=1)]
        result = dl.normalise(rows, DAY)
        self.assertEqual([r[1] for r in result[:4]], [100_000_000_000,101_000_000_000,103_000_000_000,102_000_000_000])
        self.assertEqual(len(result), 183)

    def test_missing_minute_never_publishes(self):
        self.client.timeseries.get_range.return_value = records()[:-1]
        self.client.timeseries.get_range.side_effect = None
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            dl.run(self.client, self.folder, [DAY], True, 1)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_existing_manifest_metadata_preserved(self):
        manifest = {'days': {}, 'custom': 'keep me'}
        dl.atomic_json(self.folder/'manifest.json', manifest)
        dl.run(self.client, self.folder, [DAY], True, 1)
        self.assertEqual(dl.read_manifest(self.folder)['custom'], 'keep me')

    def test_failed_request_keeps_previous_success_for_resume(self):
        self.client.timeseries.get_range.side_effect = [records(date(2026,12,10)), RuntimeError('network')]
        with self.assertRaises(RuntimeError):
            dl.run(self.client, self.folder, [date(2026,12,10), DAY], True, 1)
        self.assertEqual(list(dl.read_manifest(self.folder)['days']), ['2026-12-10'])

    def test_conflicting_manifest_or_orphan_is_not_overwritten(self):
        dl.atomic_json(self.folder/'manifest.json', {'symbol':'NQ.c.0','days':{}})
        with self.assertRaises(ValueError): dl.run(self.client, self.folder, [DAY], True, 1)
        (self.folder/'manifest.json').unlink()
        target=self.folder/'trades'/f'nq-{DAY}.trades.csv.gz'
        target.parent.mkdir(); target.write_bytes(b'preserve')
        with self.assertRaises(ValueError): dl.run(self.client, self.folder, [DAY], True, 1)
        self.assertEqual(target.read_bytes(),b'preserve')
        self.client.timeseries.get_range.assert_not_called()

    def test_manifest_write_failure_leaves_old_manifest(self):
        path=self.folder/'manifest.json'
        dl.atomic_json(path, {'days':{}})
        with patch.object(dl.os, 'replace', side_effect=OSError('disk error')):
            with self.assertRaises(OSError): dl.atomic_json(path, {'days':{'new':{}}})
        self.assertEqual(json.loads(path.read_text()),{'days':{}})
        self.assertEqual(list(self.folder.glob('*.tmp')),[])

    def test_concurrent_download_refused_and_lock_cleaned(self):
        with dl.download_lock(self.folder):
            with self.assertRaises(ValueError):
                with dl.download_lock(self.folder): pass
        self.assertFalse((self.folder/'.download.lock').exists())


if __name__ == '__main__':
    unittest.main()
