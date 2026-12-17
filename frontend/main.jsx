import React, { useEffect, useRef, useState, useCallback } from 'react';
import { createRoot } from 'react-dom/client';
import { createChart, CandlestickSeries, HistogramSeries, ColorType, LineStyle } from 'lightweight-charts';
import { invoke } from '@tauri-apps/api/core';
import { open } from '@tauri-apps/plugin-dialog';
import './style.css';

const money = n => new Intl.NumberFormat('en-GB',{style:'currency',currency:'USD',maximumFractionDigits:2}).format(n || 0);
const price = n => n == null ? '—' : n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
const tone = n => n > 0 ? 'positive' : n < 0 ? 'negative' : '';
const weekdays = ['Monday','Tuesday','Wednesday','Thursday','Friday'];
const axisClock = t => {const d=new Date(Number(t)*1000);return `${String(d.getUTCHours()).padStart(2,'0')}:${String(d.getUTCMinutes()).padStart(2,'0')}`};
async function api(path, body) {
  const base=window.__TAURI_INTERNALS__ ? await invoke('api_base') : '';
  const res=await fetch(base+'/api'+path,body===undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await res.json(); if(!res.ok) throw new Error(data.error || 'Request failed'); return data;
}

function Chart({session, timeframe, ibMinutes, showIB, onBracket, onDrag}) {
  const container=useRef(null), apiRef=useRef(null), latest=useRef({session,onBracket,onDrag});
  latest.current={session,onBracket,onDrag};
  const [hover,setHover]=useState(null);
  useEffect(()=>{
    const node=container.current;
    const chart=createChart(node,{
      autoSize:true,layout:{background:{type:ColorType.Solid,color:'#11171c'},textColor:'#7f909c',fontFamily:'Inter, system-ui, sans-serif',fontSize:11,attributionLogo:true},
      grid:{vertLines:{color:'#1b242c'},horzLines:{color:'#1b242c'}},
      crosshair:{mode:0,vertLine:{color:'#6c8190',labelBackgroundColor:'#263541'},horzLine:{color:'#6c8190',labelBackgroundColor:'#263541'}},
      rightPriceScale:{borderColor:'#29333c',minimumWidth:92,scaleMargins:{top:.10,bottom:.29}},
      timeScale:{borderColor:'#29333c',timeVisible:true,secondsVisible:false,rightOffset:7,barSpacing:9,tickMarkFormatter:axisClock},
      localization:{timeFormatter:axisClock,priceFormatter:price},
    });
    const candles=chart.addSeries(CandlestickSeries,{upColor:'#57c9a7',downColor:'#eb7b83',wickUpColor:'#57c9a7',wickDownColor:'#eb7b83',borderVisible:false,priceLineColor:'#a5b7c5',priceFormat:{type:'price',precision:2,minMove:.25},autoscaleInfoProvider:original=>{const info=original();const p=latest.current.session?.position;if(info&&p){info.priceRange.minValue=Math.min(info.priceRange.minValue,p.stop,p.target);info.priceRange.maxValue=Math.max(info.priceRange.maxValue,p.stop,p.target)}return info}});
    const volume=chart.addSeries(HistogramSeries,{priceFormat:{type:'volume'},priceScaleId:'volume',lastValueVisible:false,priceLineVisible:false});
    volume.priceScale().applyOptions({scaleMargins:{top:.82,bottom:0}});
    const state={chart,candles,volume,lines:{},sid:null,tf:null,drag:null,bars:[]}; apiRef.current=state;
    chart.subscribeCrosshairMove(param=>{const b=param.seriesData.get(candles); const v=param.seriesData.get(volume);setHover(b?.open!=null ? {...b,volume:v?.value}:null)});
    const localY=e=>e.clientY-node.getBoundingClientRect().top;
    const nearest=e=>{
      if(!latest.current.session?.position || latest.current.session.done)return null;
      const y=localY(e);
      return ['stop','target'].find(k=>Math.abs((candles.priceToCoordinate(state.lines[k]?.options().price)??-999)-y)<10);
    };
    const down=e=>{
      const kind=nearest(e); if(!kind)return;
      e.preventDefault();e.stopPropagation();
      state.drag={kind,price:state.lines[kind].options().price};
      chart.applyOptions({handleScroll:false,handleScale:false});
      latest.current.onDrag(true);
      node.style.cursor='ns-resize';
    };
    const move=e=>{
      if(!state.drag){node.style.cursor=nearest(e)?'ns-resize':'';return;}
      e.preventDefault();
      const p=candles.coordinateToPrice(localY(e));
      if(p!=null){state.drag.price=Math.round(p*4)/4;state.lines[state.drag.kind]?.applyOptions({price:state.drag.price})}
    };
    const up=()=>{
      if(!state.drag)return;
      const d=state.drag;state.drag=null;chart.applyOptions({handleScroll:true,handleScale:true});node.style.cursor='';
      latest.current.onBracket(d.kind,d.price); latest.current.onDrag(false);
    };
    node.addEventListener('pointerdown',down,true);window.addEventListener('pointermove',move);window.addEventListener('pointerup',up);
    return ()=>{node.removeEventListener('pointerdown',down,true);window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',up);chart.remove();apiRef.current=null};
  },[]);
  useEffect(()=>{
    const a=apiRef.current;if(!a||!session)return;
    let bars=session.bars;
    if(timeframe===5){const grouped=new Map();for(const b of bars){const key=Math.floor(b.time/300)*300;const old=grouped.get(key);grouped.set(key,old?{...old,high:Math.max(old.high,b.high),low:Math.min(old.low,b.low),close:b.close,volume:old.volume+b.volume}:{...b,time:key})}bars=[...grouped.values()]}
    const reset=a.sid!==session.id || a.tf!==timeframe;
    if(reset || bars.length<a.bars.length){a.candles.setData(bars);a.volume.setData(bars.map(b=>({time:b.time,value:b.volume,color:b.close>=b.open?'#265c51':'#613a43'})))}
    else {
      const from=Math.max(0,a.bars.length-1);
      for(const b of bars.slice(from)){a.candles.update(b);a.volume.update({time:b.time,value:b.volume,color:b.close>=b.open?'#265c51':'#613a43'})}
    }
    a.bars=bars;a.sid=session.id;a.tf=timeframe;
    if(reset){a.chart.timeScale().fitContent();setHover(null)}
    for(const kind of ['entry','stop','target']){
      const p=session.position;
      if(!p){if(a.lines[kind]){a.candles.removePriceLine(a.lines[kind]);delete a.lines[kind]}continue}
      const options={price:p[kind],color:kind==='stop'?'#eb7b83':kind==='target'?'#57c9a7':'#9eacff',lineWidth:1,lineStyle:kind==='entry'?LineStyle.Dotted:LineStyle.Dashed,axisLabelVisible:true,title:kind==='entry'?'ENTRY':kind==='stop'?'SL ↕':'TP ↕'};
      if(a.lines[kind]){if(a.drag?.kind!==kind)a.lines[kind].applyOptions(options)} else a.lines[kind]=a.candles.createPriceLine(options);
    }
    const ibStart=946715400+3600, ibEnd=ibStart+ibMinutes*60;
    const ibBars=showIB&&session.elapsed>=3600+ibMinutes*60?bars.filter(b=>b.time>=ibStart&&b.time<ibEnd):[];
    const ibLevels=ibBars.length?{IBH:Math.max(...ibBars.map(b=>b.high)),IBL:Math.min(...ibBars.map(b=>b.low))}:{};
    for(const kind of ['IBH','IBL']){
      const value=ibLevels[kind];
      if(value==null){if(a.lines[kind]){a.candles.removePriceLine(a.lines[kind]);delete a.lines[kind]}continue}
      const options={price:value,color:kind==='IBH'?'#d9b66f':'#8cbdb0',lineWidth:1,lineStyle:LineStyle.Dashed,axisLabelVisible:true,title:kind};
      if(a.lines[kind])a.lines[kind].applyOptions(options);else a.lines[kind]=a.candles.createPriceLine(options);
    }
  },[session,timeframe,ibMinutes,showIB]);
  const last=hover || session?.bars?.at(-1);
  return <div className="chart-shell">
    <div className="ohlc"><strong>NQ</strong><span>E-mini Nasdaq-100</span>{last&&<><span>O <b>{price(last.open)}</b></span><span>H <b>{price(last.high)}</b></span><span>L <b>{price(last.low)}</b></span><span>C <b className={tone(last.close-last.open)}>{price(last.close)}</b></span></>}</div>
    <div ref={container} className="chart" data-testid="chart"/>
    <div className="volume-label">VOLUME <b>{last?.volume?.toLocaleString('en-US')||'—'}</b></div>
    {!session&&<div className="chart-empty"><span className="empty-glyph">⌁</span><h2>Just you and the price.</h2><p>An unknown trading day. Two hours to practise.</p><span>Start a blind session to view the pre-market.</span></div>}
    <button className="fit-button" onClick={()=>apiRef.current?.chart.timeScale().fitContent()} title="Fit entire chart">↔ Fit chart</button>
  </div>;
}

function TradeTable({trades=[]}){
  return <div className="table-scroll"><table><thead><tr><th>Side</th><th>Entry (NY)</th><th>Entry / exit</th><th>Reason</th><th className="right">Net P&L</th></tr></thead><tbody>{trades.map((t,i)=><tr key={i}><td><span className={`tag ${t.side}`}>{t.side.toUpperCase()}</span></td><td>{t.entry_time}</td><td>{price(t.entry)} <span className="muted">→</span> {price(t.exit)}</td><td>{t.reason}</td><td className={'right '+tone(t.pnl)}>{money(t.pnl)}</td></tr>)}</tbody></table>{!trades.length&&<p className="table-empty">Your closed trades will appear here.</p>}</div>
}

function Breakdown({rows,title,subtitle}){
  const max=Math.max(1,...rows.map(r=>Math.abs(r.average||0)));
  return <section className="panel breakdown"><h3>{title}</h3><p className="muted">{subtitle}</p><div className="break-head"><span>Time</span><span>Avg. per trade</span><span>Win rate · trades</span></div>{rows.map(r=><div className="break-row" key={r.label}><span>{r.label}</span><div className="bar-cell"><i className={tone(r.average)} style={{width:`${Math.abs(r.average||0)/max*100}%`}}/><b className={tone(r.average)}>{r.trades?money(r.average):'—'}</b></div><span className="right">{r.winrate==null?'—':r.winrate+'%'} <small>· {r.trades}</small></span></div>)}</section>
}

function Stats({stats,onReview}){
  if(!stats)return <div className="loading">Loading results…</div>;
  const t=stats.total;
  const ranked=stats.times.filter(r=>r.trades).sort((a,b)=>b.average-a.average);
  return <div className="stats-page"><div className="page-heading"><div><div className="eyebrow">YOUR TRADING PERFORMANCE</div><h1>Find out when you trade best.</h1><p>Completed sessions · net of commission · times in New York</p></div><span className="pill">Saved locally</span></div>
    <div className="stats-metrics"><Metric label="Net result" value={money(t.pnl)} color={tone(t.pnl)}/><Metric label="Win rate" value={t.winrate==null?'—':t.winrate+'%'}/><Metric label="Completed sessions" value={t.sessions}/><Metric label="Closed trades" value={t.trades}/></div>
    <div className="insight"><span>◷</span><p>{ranked.length>1?<>Best entry window: <strong>{ranked[0].label} NY</strong> ({money(ranked[0].average)}/trade). Weakest: <strong>{ranked.at(-1).label} NY</strong> ({money(ranked.at(-1).average)}/trade).</>:ranked.length?'Your first entry window is filled. Trade at more times to compare results.':'Complete a session to see your results by weekday and entry time.'}<small>Compare averages alongside the number of trades. Small samples can vary widely.</small></p></div>
    <SettingsComparison settings={stats.settings}/>
    <div className="break-grid"><Breakdown rows={stats.weekdays} title="Which weekday suits you?" subtitle="Average net profit or loss per trade"/><Breakdown rows={stats.times} title="Find your best time of day" subtitle="15-minute windows, based on entry time"/></div>
    <section className="panel history"><h3>Session history</h3><div className="table-scroll"><table><thead><tr><th>Date</th><th>Weekday</th><th>Trades</th><th>Win %</th><th className="right">Net P&L</th><th/></tr></thead><tbody>{stats.history.map(r=><tr key={r.id}><td>{r.date}</td><td>{weekdays[r.weekday]}</td><td>{r.trades}</td><td>{r.trades?Math.round(r.wins/r.trades*100)+'%':'—'}</td><td className={'right '+tone(r.pnl)}>{money(r.pnl)}</td><td><button className="text-button" onClick={()=>onReview(r.id)}>Review ↗</button></td></tr>)}</tbody></table>{!stats.history.length&&<p className="table-empty">No completed sessions yet. Your first session is your starting point.</p>}</div></section>
  </div>
}
function Metric({label,value,color=''}){return <div className="metric"><span>{label}</span><strong className={color}>{value}</strong></div>}

function SettingsComparison({settings}){
  if(!settings)return null;
  const rows=items=>items.map(row=><div className="setting-row" key={row.value}>
    <div><strong>{row.label}</strong><small>{row.sessions} sessions · {row.trades} trades</small></div>
    <div><b className={tone(row.average_session)}>{row.average_session==null?'—':money(row.average_session)}</b><small>Avg net / session</small></div>
    <div><b>{row.positive_rate==null?'—':`${row.positive_rate}%`}</b><small>Profitable sessions</small></div>
  </div>);
  return <section className="panel settings-comparison"><div className="panel-title"><div><h2>Performance by replay settings</h2><small>Recorded when each session started · results reflect your decisions</small></div></div>
    <div className="settings-comparison-grid">
      <div className="setting-group"><h3>Chart timeframe</h3><p>Compare results viewing 1-minute and 5-minute candles.</p>{rows(settings.timeframes)}</div>
      <div className="setting-group"><h3>IB range end <span>(IB lines on)</span></h3><p>Compare the opening-range cutoff in New York time.</p>{rows(settings.ib_cutoffs)}</div>
    </div>
    <p className="settings-note">These are observational comparisons: the other setting and the randomly selected day can differ, so treat results as a clue rather than proof. Compare sample sizes too. Candle timeframe changes the chart view; simulated fills still use the underlying trade data. {settings.untracked_sessions>0&&`${settings.untracked_sessions} older session${settings.untracked_sessions===1?'':'s'} without recorded settings are excluded.`} {settings.ib_hidden_sessions>0&&`${settings.ib_hidden_sessions} session${settings.ib_hidden_sessions===1?'':'s'} with IB lines hidden are excluded from the cutoff comparison.`}</p>
  </section>;
}

function App(){
  const [session,setSession]=useState(null), [config,setConfig]=useState(null),[stats,setStats]=useState(null);
  const [tab,setTab]=useState('replay'),[running,setRunning]=useState(false),[speed,setSpeed]=useState(10),[tf,setTf]=useState(()=>Number(localStorage.getItem('nq-replay-timeframe'))||1);
  const [ibMinutes,setIbMinutes]=useState(()=>Number(localStorage.getItem('nq-replay-ib-minutes'))||15),[showIB,setShowIB]=useState(()=>localStorage.getItem('nq-replay-show-ib')!=='false');
  const [stop,setStop]=useState(20),[target,setTarget]=useState(40),[fee,setFee]=useState(2.5),[slip,setSlip]=useState(1);
  const [reviewId,setReviewId]=useState(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[confirm,setConfirm]=useState(null),[dragging,setDragging]=useState(false);
  const stateRef=useRef({session,running,speed}), inFlight=useRef(false),dragRef=useRef(false),mounted=useRef(true);
  const desktop=!!window.__TAURI_INTERNALS__;
  stateRef.current={session,running,speed};
  const accept=useCallback(s=>{setSession(s);localStorage.setItem('nq-replay-session',s.id);if(s.timeframe){setTf(s.timeframe);localStorage.setItem('nq-replay-timeframe',String(s.timeframe))}if(s.ib_minutes){setIbMinutes(s.ib_minutes);localStorage.setItem('nq-replay-ib-minutes',String(s.ib_minutes))}if(typeof s.show_ib==='boolean'){setShowIB(s.show_ib);localStorage.setItem('nq-replay-show-ib',String(s.show_ib))}if(s.done)setRunning(false)},[]);
  const refreshStats=useCallback(()=>api('/stats').then(setStats).catch(e=>setError(e.message)),[]);
  useEffect(()=>{
    mounted.current=true;
    api('/config').then(setConfig).catch(e=>setError(e.message));refreshStats();
    const sid=localStorage.getItem('nq-replay-session');if(sid)api('/session/'+sid).then(accept).catch(()=>localStorage.removeItem('nq-replay-session'));
    const hide=()=>{if(document.hidden)setRunning(false)};document.addEventListener('visibilitychange',hide);
    return ()=>{mounted.current=false;document.removeEventListener('visibilitychange',hide)};
  },[]);
  useEffect(()=>{if(session?.done)refreshStats()},[session?.done,session?.id]);
  useEffect(()=>{
    const timer=setInterval(async()=>{
      const {session:s,running:r,speed:v}=stateRef.current;
      if(!r||!s||s.done||inFlight.current||dragRef.current)return;
      inFlight.current=true;
      try{const data=await api('/session/'+s.id+'/advance',{seconds:v*.25});if(mounted.current)accept(data)}catch(e){setError(e.message);setRunning(false)}finally{inFlight.current=false}
    },250);
    return()=>clearInterval(timer);
  },[accept]);
  async function mutate(action,body={}){
    setError('');setBusy(true);
    try{
      // Wait for a current replay step so order changes cannot race its snapshot.
      while(inFlight.current)await new Promise(r=>setTimeout(r,20));
      inFlight.current=true;
      const s=stateRef.current.session;
      const result=await api(action==='new'?'/session':'/session/'+s.id+'/'+action,body);accept(result);return result;
    }catch(e){setError(e.message)}finally{inFlight.current=false;setBusy(false)}
  }
  async function start(){setRunning(false);setConfirm(null);const s=await mutate('new',{fee:Number(fee),slippage:Number(slip),timeframe:tf,ib_minutes:ibMinutes,show_ib:showIB});if(s)setTab('replay')}
  async function chooseDataFolder(){
    try { const folder=await open({directory:true,multiple:false,title:'Choose your Databento NQ data folder'}); if(!folder)return; setBusy(true);setError('');const result=await api('/data-folder',{path:folder});setConfig(result); }
    catch(e){setError(e.message)}finally{setBusy(false)}
  }
  async function finish(){setRunning(false);setConfirm(null);return await mutate('finish')}
  async function review(sid,force=false){setRunning(false);if(!force&&stateRef.current.session&&!stateRef.current.session.done){setReviewId(sid);setConfirm('review');return;}try{const s=await api('/session/'+sid);accept(s);setTab('replay')}catch(e){setError(e.message)}}
  const pnl=(session?.pnl||0)+(session?.unrealized||0),position=session?.position,locked=!session||session.done||busy;
  const sessionSettingsLocked=!!session&&!session.done;
  return <><header className="topbar"><a className="brand" href="/" aria-label="NQ Replay home"><span className="brand-mark">N<span>Q</span></span><span>REPLAY<small>TRADE WHAT YOU SEE</small></span></a><nav><button className={tab==='replay'?'active':''} onClick={()=>setTab('replay')}>◫ &nbsp; Practise</button><button className={tab==='stats'?'active':''} onClick={()=>{setRunning(false);setTab('stats');refreshStats()}}>▥ &nbsp; Performance</button></nav><div className="local-status"><i/> Local <span>·</span> {config?`${config.days} trading days`:'Loading data'}</div></header>
  {error&&<div role="alert" className="error-banner">{error}<button onClick={()=>setError('')} aria-label="Dismiss message">×</button></div>}
  {tab==='stats'?<Stats stats={stats} onReview={review}/>:<main>
    <div className="session-heading"><div><div className="eyebrow">NEW YORK OPEN / NQ FUTURES</div><h1>{session?.done?'Session complete.': 'Trade the price, not your expectations.'}</h1></div><div className="session-actions">{desktop&&<button className="quiet" disabled={busy} onClick={chooseDataFolder}>{config?.data_folder_set?'Change data folder':'Choose data folder'}</button>}<button className="primary new-session" disabled={busy||!config?.days} onClick={()=>session&&!session.done?setConfirm('new'):start()}>{busy?'Please wait…':'↗ New blind session'}</button></div></div>
    <div className="session-strip"><div className="blind-label"><span>{session?.done?'◉':'◈'}</span><div><strong>{session?.done?`${weekdays[session.weekday]} · ${session.date}`:'Blind session'}</strong><small>{session?.done?'Date revealed · compare this day in TradingView':'Date and weekday remain hidden'}</small></div></div><Metric label="New York time" value={session?.clock||'09:30:00'}/><Metric label="Session net P&L" value={money(pnl)} color={tone(pnl)}/><Metric label="Closed trades" value={session?.trades.length||0}/><div className="session-contract"><span className="pill">1 NQ</span><small>$20 / point · $5 / tick</small></div></div>
    <div className="workspace"><section className="chart-panel panel"><div className="chart-toolbar"><div className="symbol-title"><span className="symbol-icon">N</span><strong>NQ</strong><span className="muted">/ CME</span><span className="vertical-divider"/><div className="segmented"><button className={tf===1?'selected':''} disabled={sessionSettingsLocked} onClick={()=>{setTf(1);localStorage.setItem('nq-replay-timeframe','1')}}>1m</button><button className={tf===5?'selected':''} disabled={sessionSettingsLocked} onClick={()=>{setTf(5);localStorage.setItem('nq-replay-timeframe','5')}}>5m</button></div><span className="volume-chip">▥ Volume</span></div><span className="market-label"><i className={running?'pulse':''}/>{session?.done?'COMPLETE':running?'REPLAYING':'PAUSED'}</span></div>
    <div className="ib-toolbar"><label className="ib-toggle"><input aria-label="Show IB levels" type="checkbox" disabled={sessionSettingsLocked} checked={showIB} onChange={e=>{setShowIB(e.target.checked);localStorage.setItem('nq-replay-show-ib',String(e.target.checked))}}/><span>Show IB high / low</span></label><div className="ib-slider"><label htmlFor="ib-time">Opening range ends</label><input id="ib-time" aria-label="Opening range end time" type="range" min="15" max="60" step="5" disabled={sessionSettingsLocked} value={ibMinutes} onChange={e=>{const value=Number(e.target.value);setIbMinutes(value);localStorage.setItem('nq-replay-ib-minutes',String(value))}}/><output htmlFor="ib-time">{String(Math.floor((570+ibMinutes)/60)).padStart(2,'0')}:{String((570+ibMinutes)%60).padStart(2,'0')}</output></div><small>{showIB?session&&session.elapsed>=3600+ibMinutes*60?'IB levels visible':'Lines appear when replay reaches the selected time':'IB levels hidden'}{session&&!session.done?' · locked for this session':''}</small></div>
    <Chart session={session} timeframe={tf} ibMinutes={ibMinutes} showIB={showIB} onBracket={(kind,p)=>mutate('bracket',{kind,price:p})} onDrag={v=>{dragRef.current=v;setDragging(v);if(v)setRunning(false)}}/>
    <div className="replay-controls"><button className={'play-button '+(running?'playing':'')} disabled={locked||dragging} onClick={()=>setRunning(v=>!v)} aria-label={running?'Pause':'Play'}>{running?'Ⅱ':'▶'}</button><div className="speed-control"><label htmlFor="speed">Speed</label><select id="speed" value={speed} onChange={e=>setSpeed(Number(e.target.value))}>{[1,2,5,10,30,60,120].map(n=><option key={n} value={n}>{n}×</option>)}</select></div><div className="timeline"><div className="timeline-labels"><span>09:30 <small>OPEN</small></span><span>11:30 <small>CLOSE</small></span></div><div className="timeline-track"><div style={{width:`${session?Math.max(0,(session.elapsed-3600)/7200*100):0}%`}}/></div></div><button className="quiet" disabled={locked} onClick={()=>{setRunning(false);setConfirm('finish')}}>Finish session ↗</button></div>
    <div className="chart-footnote"><span>Pre-market from 08:30 NY · candles build as trades unfold</span><a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">Charts by TradingView ↗</a></div></section>
    <aside className="order-panel panel"><div className="panel-title"><h2>Place order</h2><span className="pill">1 contract</span></div><div className="current-price"><small>LAST PRICE</small><strong>{price(session?.price)}</strong></div>
    <div className="order-buttons"><button className="long-button" disabled={locked||!!position||!!session?.pending} onClick={()=>mutate('order',{side:'long',stop:Number(stop),target:Number(target)})}>↗ Long</button><button className="short-button" disabled={locked||!!position||!!session?.pending} onClick={()=>mutate('order',{side:'short',stop:Number(stop),target:Number(target)})}>↘ Short</button></div><p className="order-hint">Market order · fills on the next trade</p>
    <div className="bracket-inputs"><label>Stop-loss <span>points</span><input aria-label="Stop distance" type="number" min="0.25" max="1000" step="0.25" value={stop} onChange={e=>setStop(e.target.value)}/></label><label>Take-profit <span>points</span><input aria-label="Target distance" type="number" min="0.25" max="2000" step="0.25" value={target} onChange={e=>setTarget(e.target.value)}/></label></div><div className="risk-line"><span>Price risk <b>{money(Number(stop)*20)}</b></span><span>R:R <b>1 : {Number(stop)>0?(Number(target)/Number(stop)).toFixed(1):'—'}</b></span></div>
    <div className="position-card"><div className="position-title"><span>CURRENT POSITION</span><span className={'tag '+(position?.side||'')}>{position?position.side.toUpperCase():session?.pending?'ORDER PENDING':'FLAT'}</span></div>{position?<><div className="position-pnl"><span>Open P&L*</span><strong className={tone(session.unrealized)}>{money(session.unrealized)}</strong></div><div className="position-level"><span>Entry</span><b>{price(position.entry)}</b></div>{['stop','target'].map(k=><label className="position-level" key={`${session.id}-${position.entry_time}-${k}`}><span>{k==='stop'?'Stop-loss':'Take-profit'}</span><input aria-label={k==='stop'?'Stop price':'Target price'} key={position[k]} type="number" step="0.25" defaultValue={position[k]} onBlur={e=>{if(Number(e.target.value)!==position[k])mutate('bracket',{kind:k,price:Number(e.target.value)})}} onKeyDown={e=>{if(e.key==='Enter')e.target.blur()}}/></label>)}<p className="drag-tip">↕ Drag the SL and TP on the chart.<br/>The replay pauses while you drag.</p></>:<p>{session?.pending?'Your order is waiting for the next trade. Press play.':'No open position. Choose a side when you see a setup.'}</p>}<button className="flatten-button" disabled={locked||(!position&&!session?.pending)} onClick={()=>mutate('flatten')}>{position?'Close position': 'Cancel order'}</button></div>
    <details className="settings"><summary>Simulation settings</summary><label>Commission per side ($)<input type="number" min="0" max="100" step="0.25" value={fee} onChange={e=>setFee(e.target.value)}/></label><label>Slippage (ticks)<input type="number" min="0" max="20" step="1" value={slip} onChange={e=>setSlip(e.target.value)}/></label><small>These apply to your next session.</small></details><div className="model-note">{session?`This session: $${session.fee} per side · ${session.slippage} tick(s) of slippage.`:'Default: $2.50 per side · 1 tick slippage.'}<br/>* Open P&L after both commissions, before any exit slippage. Simplified fills based on trade data.</div>
    </aside></div>
    {session?.done&&<section className="reveal panel"><div><div className="eyebrow">THE DAY BEHIND THE CHART</div><h2>{weekdays[session.weekday]} {session.date}</h2><p>Your result has been saved. Compare the same date and contract period in TradingView; continuous contracts may roll differently.</p></div><div><strong className={tone(session.pnl)}>{money(session.pnl)}</strong><button className="quiet" onClick={()=>setTab('stats')}>View your performance →</button></div></section>}
    <section className="panel trades-panel"><div className="panel-title"><h2>Trade log <span>{session?.trades.length||0}</span></h2><small>Net P&L · all times New York</small></div><TradeTable trades={session?.trades}/></section>
    <footer><span>NQ REPLAY <b> / </b> Built for practice.</span><span>Historical data from Databento · local simulation only</span></footer>
  </main>}
  {confirm&&<div className="modal-backdrop"><div className="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title"><div className="eyebrow">SESSION CONTROL</div><h2 id="modal-title">{confirm==='finish'?'Continue to 11:30?':confirm==='review'?'Finish the current session?':'Start a new day?'}</h2><p>{confirm==='finish'?'The remaining trades will be processed. Your stop and target stay active; any open position closes at 11:30. The date is then revealed.':confirm==='review'?'Your current session will be completed up to 11:30 and saved. The earlier result will then open.':'Your current session will be completed up to 11:30 and saved before the next blind day begins.'}</p><div><button className="quiet" onClick={()=>setConfirm(null)}>Back</button><button className="primary" disabled={busy} onClick={async()=>{if(confirm==='finish')await finish();else {const next=confirm;const completed=await finish();if(completed?.done){if(next==='review')await review(reviewId,true);else await start()}}}}>{confirm==='finish'?'Finish and reveal':confirm==='review'?'Finish and review':'Finish and start a new day'}</button></div></div></div>}
  </>;
}
createRoot(document.getElementById('root')).render(<App/>);
