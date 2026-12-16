import json
import os
import secrets
import sqlite3
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from engine import Replay, load_ticks, HOLIDAYS, number, END

ROOT=Path(__file__).resolve().parents[1]
DATA=Path(os.environ.get('NQ_DATA_DIR',str(Path.home()/'Downloads/databento/nq-2026')))
STORAGE=Path(os.environ.get('NQ_STORAGE_DIR',str(ROOT/'storage')))
STORAGE.mkdir(parents=True,exist_ok=True)
DB=STORAGE/'replay.sqlite3'
LOCK=threading.RLock()
CACHE={}

def connect():
    con=sqlite3.connect(DB)
    con.row_factory=sqlite3.Row
    return con

with connect() as db:
    db.execute('CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, day TEXT NOT NULL, state TEXT NOT NULL, done INTEGER NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP)')

def catalog():
    manifest=json.loads((DATA/'manifest.json').read_text())
    return {d:r for d,r in manifest['days'].items() if r['status']=='complete' and d not in HOLIDAYS and datetime.fromisoformat(d).weekday()<5 and (DATA/r['file']).is_file()}

def persist(r):
    with connect() as db:
        db.execute('INSERT INTO sessions(id,day,state,done) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state,done=excluded.done',(r.id,r.day,json.dumps(r.save()),int(r.done)))

def session(sid):
    if sid in CACHE:
        return CACHE[sid]
    with connect() as db:
        row=db.execute('SELECT * FROM sessions WHERE id=?',(sid,)).fetchone()
    if not row:
        raise ValueError('Sessie niet gevonden')
    entry=catalog().get(row['day'])
    if not entry:
        raise ValueError('Brondata voor deze sessie ontbreekt')
    r=Replay(load_ticks(DATA/entry['file'],row['day']),row['day'],sid,saved=json.loads(row['state']))
    if len(CACHE)>=4:
        CACHE.pop(next(iter(CACHE)))
    CACHE[sid]=r
    return r

def stats():
    with connect() as db:
        rows=db.execute('SELECT * FROM sessions WHERE done=1 ORDER BY created DESC, rowid DESC').fetchall()
    history=[]; weekdays=[[] for _ in range(5)]; buckets=[[] for _ in range(8)]
    weekday_sessions=[0]*5
    for row in rows:
        s=json.loads(row['state']); trades=s['trades']; wd=datetime.fromisoformat(row['day']).weekday()
        weekday_sessions[wd]+=1
        weekdays[wd].extend(trades)
        for t in trades:
            bucket=min(7,max(0,int((t['entry_elapsed']-3600)//900)))
            buckets[bucket].append(t)
        history.append(dict(id=row['id'],date=row['day'],weekday=wd,pnl=round(sum(t['pnl'] for t in trades),2),trades=len(trades),wins=sum(t['pnl']>0 for t in trades)))
    def summary(trades):
        n=len(trades)
        total=round(sum(t['pnl'] for t in trades),2)
        return dict(trades=n,pnl=total,average=round(total/n,2) if n else None,winrate=round(sum(t['pnl']>0 for t in trades)/n*100,1) if n else None)
    all_trades=[t for group in weekdays for t in group]
    return dict(total={**summary(all_trades),'sessions':len(history)},weekdays=[dict(label=label,sessions=weekday_sessions[i],**summary(weekdays[i])) for i,label in enumerate(['Monday','Tuesday','Wednesday','Thursday','Friday'])],times=[dict(label=f'{(570+15*i)//60:02}:{(570+15*i)%60:02}',**summary(buckets[i])) for i in range(8)],history=history)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_json(self, data, status=200):
        body=json.dumps(data,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        path=urlparse(self.path).path
        try:
            with LOCK:
                if path=='/api/config':
                    return self.send_json(dict(days=len(catalog()),source='Databento · NQ',year=2026))
                if path=='/api/stats':
                    return self.send_json(stats())
                if path.startswith('/api/session/'):
                    return self.send_json(session(path.split('/')[-1]).snapshot())
            if path.startswith('/api/'):
                return self.send_json({'error':'Niet gevonden'},404)
            target=(ROOT/'dist'/path.lstrip('/')).resolve()
            if path=='/': target=ROOT/'dist/index.html'
            if not target.is_relative_to(ROOT/'dist') or not target.is_file():
                self.send_error(404); return
            body=target.read_bytes()
            mime={'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.txt':'text/plain'}.get(target.suffix,'application/octet-stream')
            self.send_response(200); self.send_header('Content-Type',mime); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-cache'); self.end_headers(); self.wfile.write(body)
        except (ValueError,FileNotFoundError,KeyError) as e:
            self.send_json({'error':'Data of sessie niet beschikbaar. Controleer de lokale databron.'},400)

    def do_POST(self):
        origin=self.headers.get('Origin')
        if origin and urlparse(origin).netloc!=self.headers.get('Host'):
            return self.send_json({'error':'Ongeldige herkomst'},403)
        try:
            length=int(self.headers.get('Content-Length',0))
            if length>8192: raise ValueError('Aanvraag te groot')
            body=json.loads(self.rfile.read(length) or b'{}')
            path=urlparse(self.path).path
            with LOCK:
                if path=='/api/session':
                    fee=number(body.get('fee',2.5),0,100,'Commissie')
                    slip=number(body.get('slippage',1),0,20,'Slippage')
                    if int(slip)!=slip: raise ValueError('Slippage moet een heel aantal ticks zijn')
                    available=catalog()
                    with connect() as db:
                        seen={r[0] for r in db.execute('SELECT day FROM sessions')}
                    choices=list(set(available)-seen) or list(available)
                    if not choices: raise ValueError('Geen geschikte sessiedata beschikbaar')
                    day=secrets.choice(choices); sid=secrets.token_urlsafe(24)
                    r=Replay(load_ticks(DATA/available[day]['file'],day),day,sid,fee,int(slip))
                    if len(CACHE)>=4: CACHE.pop(next(iter(CACHE)))
                    CACHE[sid]=r
                else:
                    parts=path.strip('/').split('/')
                    if len(parts)!=4 or parts[:2]!=['api','session']: raise ValueError('Onbekende actie')
                    r=session(parts[2]); action=parts[3]
                    if action=='advance': r.advance(number(body.get('seconds'),0,120,'Tijdstap'))
                    elif action=='order': r.enter(body.get('side'),body.get('stop'),body.get('target'))
                    elif action=='bracket': r.bracket(body.get('kind'),body.get('price'))
                    elif action=='flatten': r.flatten()
                    elif action=='finish': r.advance(END)
                    else: raise ValueError('Onbekende actie')
                persist(r)
                self.send_json(r.snapshot())
        except (ValueError,TypeError,KeyError) as e:
            self.send_json({'error':str(e)},400)
        except Exception:
            self.send_json({'error':'Lokale serverfout. Controleer databron en opslagruimte.'},500)

if __name__=='__main__':
    host=os.environ.get('NQ_HOST','127.0.0.1'); port=int(os.environ.get('PORT','8765'))
    print(f'NQ Replay beschikbaar op http://{host}:{port} — {len(catalog())} handelsdagen',flush=True)
    ThreadingHTTPServer((host,port),Handler).serve_forever()
