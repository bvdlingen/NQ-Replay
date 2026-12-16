import { test, expect } from '@playwright/test';

test('real-data blind replay, orders, draggable bracket, persistence and analytics',async({page,request})=>{
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('/');
  await expect(page.getByText('239 handelsdagen')).toBeVisible();
  await page.getByRole('button',{name:'Nieuwe blinde sessie'}).click();
  await expect(page.getByRole('button',{name:'Afspelen',exact:true})).toBeEnabled();
  const sid=await page.evaluate(()=>localStorage.getItem('nq-replay-session'));
  let state=await (await request.get('/api/session/'+sid)).json();
  expect(state.date).toBeUndefined();expect(state.weekday).toBeUndefined();
  expect(state.clock).toBe('09:30:00');expect(state.bars.length).toBe(60);
  expect(JSON.stringify(state)).not.toMatch(/2026-\d\d-\d\d/);
  const before=state.bars.reduce((sum,b)=>sum+b.volume,0);
  await page.getByLabel('Snelheid').selectOption('120');
  await page.getByRole('button',{name:'Afspelen',exact:true}).click();
  await expect.poll(async()=> (await (await request.get('/api/session/'+sid)).json()).elapsed).toBeGreaterThan(3600);
  await page.getByRole('button',{name:'Pauzeren',exact:true}).click();
  await page.waitForTimeout(350);
  state=await (await request.get('/api/session/'+sid)).json();
  expect(state.bars.reduce((sum,b)=>sum+b.volume,0)).toBeGreaterThan(before);
  await page.getByLabel('Stopafstand').fill('40');await page.getByLabel('Doelafstand').fill('80');
  await page.getByRole('button',{name:'Long',exact:false}).click();
  await expect(page.getByText('ORDER WACHT',{exact:true})).toBeVisible();
  await page.getByLabel('Snelheid').selectOption('1');
  await page.getByRole('button',{name:'Afspelen',exact:true}).click();
  await expect(page.getByLabel('Stopprijs')).toBeVisible();
  await page.getByRole('button',{name:'Pauzeren',exact:true}).click();
  await page.waitForTimeout(350);
  state=await (await request.get('/api/session/'+sid)).json();
  expect(state.position.side).toBe('long');
  const oldStop=state.position.stop;
  // Edit via accessible price input and verify the authoritative backend accepted it.
  await page.getByLabel('Stopprijs').fill(String(oldStop-5));
  await page.getByLabel('Stopprijs').press('Enter');
  await expect.poll(async()=> (await (await request.get('/api/session/'+sid)).json()).position.stop).toBe(oldStop-5);
  // Locate the chart's actual drag hit area by its cursor, then drag the SL line.
  const box=await page.getByTestId('chart').boundingBox();
  const x=box.x+box.width*.65;
  let handleY=null;
  for(let y=box.y+55;y<box.y+box.height-45;y+=7){
    await page.mouse.move(x,y);
    if(await page.getByTestId('chart').evaluate(el=>el.style.cursor==='ns-resize')){handleY=y;break;}
  }
  expect(handleY).not.toBeNull();
  const levels=state.position;
  const beforeDrag=await (await request.get('/api/session/'+sid)).json();
  await page.mouse.move(x,handleY);await page.mouse.down();await page.mouse.move(x,handleY+12,{steps:8});await page.mouse.up();
  await expect.poll(async()=>{const s=await (await request.get('/api/session/'+sid)).json();return s.position.stop!==beforeDrag.position.stop||s.position.target!==beforeDrag.position.target}).toBe(true);
  await page.screenshot({path:'test-results/replay-desktop.png',fullPage:true});
  const saved=await (await request.get('/api/session/'+sid)).json();
  await page.reload();await expect(page.getByLabel('Stopprijs')).toBeVisible();
  expect(await page.getByLabel('Stopprijs').inputValue()).toBe(String(saved.position.stop));
  await expect(page.getByRole('button',{name:'Afspelen',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'5m',exact:true}).click();
  await page.getByRole('button',{name:'1m',exact:true}).click();
  await page.getByRole('button',{name:'Sessie afronden'}).click();
  await page.getByRole('button',{name:'Afronden en onthullen'}).click();
  await expect(page.getByRole('heading',{name:'Sessie afgerond.'})).toBeVisible();
  const done=await (await request.get('/api/session/'+sid)).json();
  expect(done.done).toBe(true);expect(done.clock).toBe('11:30:00');expect(done.position).toBeNull();expect(done.date).toMatch(/^2026-/);
  await page.getByRole('button',{name:'Bekijk je prestaties'}).click();
  await expect(page.getByRole('heading',{name:'Ontdek wanneer je goed handelt.'})).toBeVisible();
  await expect(page.getByText(done.date,{exact:true})).toBeVisible();
  const stats=await (await request.get('/api/stats')).json();
  expect(stats.total.sessions).toBe(1);expect(stats.total.trades).toBe(1);
  expect(stats.total.pnl).toBe(done.pnl);
  expect(stats.weekdays.reduce((a,b)=>a+b.trades,0)).toBe(1);
  expect(stats.times.reduce((a,b)=>a+b.trades,0)).toBe(1);
  await page.screenshot({path:'test-results/analytics-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:'test-results/analytics-mobile.png',fullPage:true});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.getByRole('button',{name:'Oefenen',exact:false}).click();
  await page.screenshot({path:'test-results/replay-mobile.png',fullPage:true});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  expect(errors).toEqual([]);
});

test('HTTP validation and data isolation',async({request})=>{
  const bad=await request.post('/api/session',{data:{fee:-1}});expect(bad.status()).toBe(400);
  const secret=await request.get('/storage/replay.sqlite3');expect(secret.status()).toBe(404);
  const data=await request.get('/data/manifest.json');expect(data.status()).toBe(404);
  const foreign=await request.post('/api/session',{headers:{Origin:'https://example.com'},data:{}});expect(foreign.status()).toBe(403);
});
