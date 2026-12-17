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
SETTINGS=STORAGE/'settings.json'
if not os.environ.get('NQ_DATA_DIR') and SETTINGS.exists():
    try:
        DATA=Path(json.loads(SETTINGS.read_text()).get('data_dir',DATA))
    except (OSError,ValueError,TypeError):
        pass
WEB_ROOT=Path(os.environ.get('NQ_WEB_DIR',str(ROOT/'dist')))
DB=STORAGE/'replay.sqlite3'
LOCK=threading.RLock()
CACHE={}

def connect():
    con=sqlite3.connect(DB)
    con.row_factory=sqlite3.Row
    return con

with connect() as db:
    db.execute('CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, day TEXT NOT NULL, state TEXT NOT NULL, done INTEGER NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP, timeframe INTEGER, ib_minutes INTEGER, show_ib INTEGER)')
    columns={row['name'] for row in db.execute('PRAGMA table_info(sessions)')}
    for column,kind in (('timeframe','INTEGER'),('ib_minutes','INTEGER'),('show_ib','INTEGER')):
        if column not in columns:
            db.execute(f'ALTER TABLE sessions ADD COLUMN {column} {kind}')

def catalog():
    try:
        manifest=json.loads((DATA/'manifest.json').read_text())
    except (FileNotFoundError,json.JSONDecodeError):
        return {}
    return {d:r for d,r in manifest['days'].items() if r['status']=='complete' and d not in HOLIDAYS and datetime.fromisoformat(d).weekday()<5 and (DATA/r['file']).is_file()}

def persist(r):
    with connect() as db:
        db.execute('INSERT INTO sessions(id,day,state,done,timeframe,ib_minutes,show_ib) VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state,done=excluded.done,timeframe=COALESCE(excluded.timeframe,sessions.timeframe),ib_minutes=COALESCE(excluded.ib_minutes,sessions.ib_minutes),show_ib=COALESCE(excluded.show_ib,sessions.show_ib)',(r.id,r.day,json.dumps(r.save()),int(r.done),getattr(r,'timeframe',None),getattr(r,'ib_minutes',None),getattr(r,'show_ib',None)))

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
    r.timeframe=row['timeframe']; r.ib_minutes=row['ib_minutes']; r.show_ib=None if row['show_ib'] is None else bool(row['show_ib'])
    if len(CACHE)>=4:
        CACHE.pop(next(iter(CACHE)))
    CACHE[sid]=r
    return r

def stats():
    with connect() as db:
        rows=db.execute('SELECT * FROM sessions WHERE done=1 ORDER BY created DESC, rowid DESC').fetchall()
    history=[]; weekdays=[[] for _ in range(5)]; buckets=[[] for _ in range(8)]
    weekday_sessions=[0]*5
    setting_rows=[]
    for row in rows:
        s=json.loads(row['state']); trades=s['trades']; wd=datetime.fromisoformat(row['day']).weekday()
        weekday_sessions[wd]+=1
        weekdays[wd].extend(trades)
        for t in trades:
            bucket=min(7,max(0,int((t['entry_elapsed']-3600)//900)))
            buckets[bucket].append(t)
        history.append(dict(id=row['id'],date=row['day'],weekday=wd,pnl=round(sum(t['pnl'] for t in trades),2),trades=len(trades),wins=sum(t['pnl']>0 for t in trades)))
        setting_rows.append(dict(timeframe=row['timeframe'],ib_minutes=row['ib_minutes'],show_ib=None if row['show_ib'] is None else bool(row['show_ib']),pnl=sum(t['pnl'] for t in trades),trades=trades))
    def summary(trades):
        n=len(trades)
        total=round(sum(t['pnl'] for t in trades),2)
        return dict(trades=n,pnl=total,average=round(total/n,2) if n else None,winrate=round(sum(t['pnl']>0 for t in trades)/n*100,1) if n else None)
    all_trades=[t for group in weekdays for t in group]
    def setting_summary(rows):
        n=len(rows); trades=[t for row in rows for t in row['trades']]; pnl=sum(row['pnl'] for row in rows)
        return dict(sessions=n,trades=len(trades),pnl=round(pnl,2),average_session=round(pnl/n,2) if n else None,positive_rate=round(sum(row['pnl']>0 for row in rows)/n*100,1) if n else None,trade_winrate=round(sum(t['pnl']>0 for t in trades)/len(trades)*100,1) if trades else None)
    timeframe_rows=[dict(value=n,label=f'{n}-minute',**setting_summary([r for r in setting_rows if r['timeframe']==n])) for n in (1,5)]
    ib_rows=[dict(value=n,label=f'{(570+n)//60:02}:{(570+n)%60:02}',**setting_summary([r for r in setting_rows if r['ib_minutes']==n and r['show_ib'] is True])) for n in range(15,61,5)]
    untracked=sum(r['timeframe'] is None or r['ib_minutes'] is None or r['show_ib'] is None for r in setting_rows)
    ib_hidden=sum(r['show_ib'] is False for r in setting_rows)
    return dict(total={**summary(all_trades),'sessions':len(history)},weekdays=[dict(label=label,sessions=weekday_sessions[i],**summary(weekdays[i])) for i,label in enumerate(['Monday','Tuesday','Wednesday','Thursday','Friday'])],times=[dict(label=f'{(570+15*i)//60:02}:{(570+15*i)%60:02}',**summary(buckets[i])) for i in range(8)],history=history,settings=dict(timeframes=timeframe_rows,ib_cutoffs=ib_rows,untracked_sessions=untracked,ib_hidden_sessions=ib_hidden))

def snapshot(r):
    result=r.snapshot()
    result.update(timeframe=getattr(r,'timeframe',None),ib_minutes=getattr(r,'ib_minutes',None),show_ib=getattr(r,'show_ib',None))
    return result

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_json(self, data, status=200):
        body=json.dumps(data,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        if self.headers.get('Origin') in ('tauri://localhost','https://tauri.localhost'):
            self.send_header('Access-Control-Allow-Origin',self.headers['Origin'])
        self.send_header('Content-Length',str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        path=urlparse(self.path).path
        try:
            with LOCK:
                if path=='/api/config':
                    return self.send_json(dict(days=len(catalog()),source='Databento · NQ',year=2026,data_folder_set=(DATA/'manifest.json').is_file()))
                if path=='/api/stats':
                    return self.send_json(stats())
                if path.startswith('/api/session/'):
                    return self.send_json(snapshot(session(path.split('/')[-1])))
            if path.startswith('/api/'):
                return self.send_json({'error':'Niet gevonden'},404)
            target=(WEB_ROOT/path.lstrip('/')).resolve()
            if path=='/': target=WEB_ROOT/'index.html'
            if not target.is_relative_to(WEB_ROOT.resolve()) or not target.is_file():
                self.send_error(404); return
            body=target.read_bytes()
            mime={'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.txt':'text/plain'}.get(target.suffix,'application/octet-stream')
            self.send_response(200); self.send_header('Content-Type',mime); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-cache'); self.end_headers(); self.wfile.write(body)
        except (ValueError,FileNotFoundError,KeyError) as e:
            self.send_json({'error':'Data of sessie niet beschikbaar. Controleer de lokale databron.'},400)

    def do_POST(self):
        origin=self.headers.get('Origin')
        if origin and urlparse(origin).netloc!=self.headers.get('Host') and origin not in ('tauri://localhost','https://tauri.localhost'):
            return self.send_json({'error':'Ongeldige herkomst'},403)
        try:
            length=int(self.headers.get('Content-Length',0))
            if length>8192: raise ValueError('Aanvraag te groot')
            body=json.loads(self.rfile.read(length) or b'{}')
            path=urlparse(self.path).path
            with LOCK:
                if path=='/api/data-folder':
                    global DATA
                    folder=Path(body.get('path','')).expanduser().resolve()
                    manifest=json.loads((folder/'manifest.json').read_text())
                    if not isinstance(manifest.get('days'),dict):
                        raise ValueError('This folder does not contain a valid NQ Replay manifest.')
                    eligible=[(d,e) for d,e in manifest['days'].items() if isinstance(e,dict) and e.get('status')=='complete' and d not in HOLIDAYS and datetime.fromisoformat(d).weekday()<5 and (folder/e.get('file','')).is_file()]
                    if not eligible:
                        raise ValueError('No complete NQ Replay sessions were found in this folder.')
                    temp=SETTINGS.with_suffix('.tmp')
                    temp.write_text(json.dumps({'data_dir':str(folder)}))
                    os.replace(temp,SETTINGS)
                    DATA=folder
                    return self.send_json(dict(days=len(catalog()),source='Databento · NQ',year=2026,data_folder_set=True))
                if path=='/api/session':
                    fee=number(body.get('fee',2.5),0,100,'Commissie')
                    slip=number(body.get('slippage',1),0,20,'Slippage')
                    if int(slip)!=slip: raise ValueError('Slippage moet een heel aantal ticks zijn')
                    timeframe=int(number(body.get('timeframe',1),1,5,'Timeframe'))
                    if timeframe not in (1,5): raise ValueError('Timeframe must be 1 or 5 minutes')
                    ib_minutes=int(number(body.get('ib_minutes',15),15,60,'IB cutoff'))
                    if (ib_minutes-15)%5: raise ValueError('IB cutoff must use five-minute increments')
                    show_ib=body.get('show_ib',True)
                    if not isinstance(show_ib,bool): raise ValueError('IB visibility must be true or false')
                    available=catalog()
                    with connect() as db:
                        seen={r[0] for r in db.execute('SELECT day FROM sessions')}
                    choices=list(set(available)-seen) or list(available)
                    if not choices: raise ValueError('Geen geschikte sessiedata beschikbaar')
                    day=secrets.choice(choices); sid=secrets.token_urlsafe(24)
                    r=Replay(load_ticks(DATA/available[day]['file'],day),day,sid,fee,int(slip))
                    r.timeframe=timeframe; r.ib_minutes=ib_minutes; r.show_ib=show_ib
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
                self.send_json(snapshot(r))
        except (ValueError,TypeError,KeyError) as e:
            self.send_json({'error':str(e)},400)
        except Exception:
            self.send_json({'error':'Lokale serverfout. Controleer databron en opslagruimte.'},500)

    def do_OPTIONS(self):
        origin=self.headers.get('Origin')
        if origin not in ('tauri://localhost','https://tauri.localhost'):
            return self.send_error(403)
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin',origin)
        self.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers','Content-Type')
        self.send_header('Access-Control-Max-Age','600')
        self.end_headers()

if __name__=='__main__':
    host=os.environ.get('NQ_HOST','127.0.0.1'); port=int(os.environ.get('PORT','8765'))
    print(f'NQ Replay beschikbaar op http://{host}:{port} — {len(catalog())} handelsdagen',flush=True)
    ThreadingHTTPServer((host,port),Handler).serve_forever()
