import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from engine import Replay, END, AXIS_BASE, load_ticks, HOLIDAYS

class EngineTests(unittest.TestCase):
    def replay(self, events, **kwargs):
        return Replay([(0,100,2),(3599,100,3)]+events,'2026-03-10','opaque',**kwargs)

    def test_blind_snapshot_never_contains_future_or_real_date(self):
        r=self.replay([(3600,110,7),(3660,120,1)])
        s=r.snapshot()
        self.assertNotIn('date',s);self.assertNotIn('weekday',s)
        self.assertEqual(s['price'],100)
        self.assertEqual(sum(b['volume'] for b in s['bars']),5)
        self.assertTrue(all(b['time']<AXIS_BASE+3600 for b in s['bars']))
        r.advance(.5)
        self.assertEqual(r.snapshot()['bars'][-1]['close'],110)
        self.assertEqual(r.snapshot()['bars'][-1]['volume'],7)

    def test_market_order_fills_next_tick_with_adverse_slippage(self):
        r=self.replay([(3601,101,1),(3602,102,1)])
        r.enter('long',5,10)
        self.assertIsNone(r.position)
        r.advance(1.5)
        self.assertEqual(r.position['entry'],101.25)
        self.assertEqual(r.position['stop'],96.25)
        self.assertEqual(r.position['target'],111.25)

    def test_stop_gap_fills_at_trade_price_not_stop(self):
        r=self.replay([(3601,100,1),(3602,90,1)])
        r.enter('long',2,5);r.advance(3)
        self.assertEqual(r.trades[0]['exit'],89.75)
        self.assertEqual(r.trades[0]['pnl'],-215)

    def test_short_target_and_commissions(self):
        r=self.replay([(3601,100,1),(3602,90,1)])
        r.enter('short',2,5);r.advance(3)
        self.assertEqual(r.trades[0]['exit'],94.75)
        self.assertEqual(r.trades[0]['pnl'],95)

    def test_tick_sequence_resolves_stop_before_later_target(self):
        r=self.replay([(3601,100,1),(3602,97,1),(3603,110,1)])
        r.enter('long',2,5);r.advance(60)
        self.assertEqual(len(r.trades),1)
        self.assertEqual(r.trades[0]['reason'],'Stop-loss')

    def test_drag_stop_into_profit_validates_against_current_price(self):
        r=self.replay([(3601,100,1),(3602,104,1),(3603,102,1)])
        r.enter('long',10,20);r.advance(2.5)
        r.bracket('stop',103)
        with self.assertRaises(ValueError):r.bracket('stop',105)
        with self.assertRaises(ValueError):r.bracket('target',103)
        r.advance(1)
        self.assertEqual(r.trades[0]['reason'],'Stop-loss')

    def test_finish_closes_and_reveals_once(self):
        r=self.replay([(3601,100,1),(10799,101,1)])
        r.enter('long',10,20);r.advance(END)
        self.assertTrue(r.done);self.assertIsNone(r.position)
        self.assertEqual(r.trades[0]['exit_time'],'11:30:00')
        self.assertEqual(r.snapshot()['date'],'2026-03-10')
        self.assertEqual(r.trades[0]['pnl'],5)
        r.advance(END);self.assertEqual(len(r.trades),1)

    def test_pending_close_and_cancel(self):
        r=self.replay([(3601,100,1),(3602,101,1)])
        r.enter('long',10,20);r.flatten();r.advance(1.5)
        self.assertIsNone(r.position)
        r.enter('long',10,20);r.advance(1)
        r.flatten();self.assertIsNotNone(r.position)
        r.advance(END);self.assertIsNone(r.position)

    def test_restored_state_is_identical(self):
        ticks=[(0,100,2),(3599,100,3),(3601,100,1),(3602,101,1),(3603,98,1)]
        r=Replay(ticks,'2026-03-10','opaque');r.enter('long',2,10);r.advance(2.5)
        restored=Replay(ticks,'2026-03-10','opaque',saved=r.save())
        self.assertEqual(r.snapshot(),restored.snapshot())
        r.advance(10);restored.advance(10)
        self.assertEqual(r.snapshot(),restored.snapshot())

    def test_invalid_inputs(self):
        r=self.replay([])
        for value in (float('nan'),float('inf'),0,-5):
            with self.assertRaises(ValueError):r.enter('long',value,10)
        with self.assertRaises(ValueError):r.enter('bad',2,10)

if __name__=='__main__':unittest.main()
