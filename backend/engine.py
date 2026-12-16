"""Server-side trade replay. No source dates/timestamps in unfinished snapshots."""
import bisect
import csv
import gzip
import math
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo('America/New_York')
OPEN, END = 3600.0, 10800.0  # seconds since 08:30
AXIS_BASE = 946715400  # synthetic 2000-01-01 08:30 UTC, never source date
HOLIDAYS = set('2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-11-26 2026-12-25'.split())

def number(value, low, high, name):
    if isinstance(value, bool):
        raise ValueError(f'{name}: invalid number')
    value = float(value)
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'{name}: choose a value between {low} en {high}')
    return value

def tick(value):
    return round(value * 4) / 4

def clock(seconds):
    n = int(seconds) + 8 * 3600 + 30 * 60
    return f'{n//3600:02}:{n//60%60:02}:{n%60:02}'

def load_ticks(path, day):
    start = int(datetime.fromisoformat(day+'T08:30:00').replace(tzinfo=NY).timestamp()) * 1_000_000_000
    ticks = []
    with gzip.open(path, 'rt', newline='') as f:
        for r in csv.DictReader(f):
            elapsed = (int(r['ts_event']) - start) / 1e9
            if 0 <= elapsed < END:
                ticks.append((elapsed, int(r['price']) / 1e9, int(r['size'])))
    # Stable ordering preserves exchange order for simultaneous events.
    ticks.sort(key=lambda t: t[0])
    if not ticks or ticks[0][0] >= OPEN or ticks[-1][0] < END - 60:
        raise ValueError('This dataset does not contain a complete practice session')
    return ticks

class Replay:
    def __init__(self, ticks, day, sid, fee=2.5, slippage=1, saved=None):
        self.ticks, self.day, self.id = ticks, day, sid
        self.times = [t[0] for t in ticks]
        self.fee = fee
        self.slippage = slippage
        self.elapsed = OPEN
        self.position = None
        self.pending = None
        self.trades = []
        self.done = False
        if saved:
            for name in ('fee','slippage','elapsed','position','pending','trades','done'):
                setattr(self, name, saved[name])
        self.bars = {}
        self.index = bisect.bisect_left(self.times, self.elapsed)
        self.last = None
        for t in ticks[:self.index]:
            self.add_bar(t)

    def save(self):
        return {k:getattr(self,k) for k in ('fee','slippage','elapsed','position','pending','trades','done')}

    def add_bar(self, event):
        t,p,v = event
        key = int(t // 60)
        if key not in self.bars:
            self.bars[key] = dict(time=AXIS_BASE+key*60, open=p, high=p, low=p, close=p, volume=v)
        else:
            b=self.bars[key]
            b.update(high=max(b['high'],p),low=min(b['low'],p),close=p,volume=b['volume']+v)
        self.last=p

    def enter(self, side, stop, target):
        if self.done or self.position or self.pending:
            raise ValueError('A position or order is already open, or the session has ended')
        if side not in ('long','short'):
            raise ValueError('Invalid side')
        stop=tick(number(stop,.25,1000,'Stop distance'))
        target=tick(number(target,.25,2000,'Target distance'))
        self.pending={'kind':'entry','side':side,'stop_distance':stop,'target_distance':target}

    def flatten(self):
        if self.done:
            raise ValueError('The session has ended')
        if self.position:
            self.pending={'kind':'close'}
        else:
            self.pending=None  # cancel an unfilled entry

    def bracket(self, kind, value):
        if not self.position or self.done:
            raise ValueError('No open position')
        if kind not in ('stop','target'):
            raise ValueError('Ongeldig orderniveau')
        value=tick(number(value,.25,1e6,'Price'))
        sign=1 if self.position['side']=='long' else -1
        # A stop may trail into profit, but cannot be placed beyond current price.
        if kind=='stop' and sign*(self.last-value) < .25:
            raise ValueError('Place the stop at least one tick on the loss side of the current price')
        if kind=='target' and sign*(value-self.last) < .25:
            raise ValueError('Place the target at least one tick on the profit side of the current price')
        self.position[kind]=value

    def close(self, price, when, reason, market=True):
        p=self.position
        sign=1 if p['side']=='long' else -1
        fill=tick(price-sign*self.slippage*.25) if market else price
        gross=(fill-p['entry'])*sign*20
        self.trades.append(dict(side=p['side'],entry=p['entry'],exit=fill,entry_time=p['entry_time'],exit_time=clock(when),entry_elapsed=p['entry_elapsed'],pnl=round(gross-2*self.fee,2),gross=round(gross,2),reason=reason))
        self.position=self.pending=None

    def advance(self, seconds):
        if self.done:
            return
        until=min(END,self.elapsed+seconds)
        while self.index < len(self.ticks) and self.ticks[self.index][0] < until:
            t,price,v=self.ticks[self.index]
            self.index+=1
            self.add_bar((t,price,v))
            if self.pending and self.pending['kind']=='close' and self.position:
                self.close(price,t,'Manual')
                continue
            if self.pending and self.pending['kind']=='entry':
                order=self.pending
                sign=1 if order['side']=='long' else -1
                fill=tick(price+sign*self.slippage*.25)
                self.position=dict(side=order['side'],entry=fill,entry_time=clock(t),entry_elapsed=t,stop=tick(fill-sign*order['stop_distance']),target=tick(fill+sign*order['target_distance']))
                self.pending=None
                continue
            if self.position:
                p=self.position
                sign=1 if p['side']=='long' else -1
                if sign*(price-p['stop']) <= 0:
                    self.close(price,t,'Stop-loss')
                elif sign*(price-p['target']) >= 0:
                    self.close(p['target'],t,'Take-profit',market=False)
        self.elapsed=until
        if until==END:
            if self.position:
                self.close(self.last,END,'Session end')
            self.pending=None
            self.done=True

    def snapshot(self):
        pnl=sum(t['pnl'] for t in self.trades)
        unrealized=0
        if self.position:
            sign=1 if self.position['side']=='long' else -1
            unrealized=(self.last-self.position['entry'])*sign*20-2*self.fee
        data=dict(id=self.id,elapsed=self.elapsed,clock=clock(self.elapsed),done=self.done,price=self.last,bars=list(self.bars.values()),position=self.position,pending=self.pending,trades=self.trades,pnl=round(pnl,2),unrealized=round(unrealized,2),fee=self.fee,slippage=self.slippage)
        if self.done:
            data.update(date=self.day,weekday=datetime.fromisoformat(self.day).weekday())
        return data
