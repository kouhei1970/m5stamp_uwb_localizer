// リポジトリ本物の測位画面（components/uwb_net/web/index.html）に、計算したデータを流して1コマずつ撮る。
// 画面側の時計だけを仮想の時計に差し替える。見た目のコードには触らない。デモモードの表示のまま。
// 使い方: node render_ui.mjs <repo> <stream.jsonl> <出力フォルダ> <fps> <秒> [コマ番号,コマ番号,...]
import fs from 'fs'; import path from 'path'; import {createRequire} from 'module';
const req=createRequire(process.env.NODE_DEPS||import.meta.url); const chromium=(await import(req.resolve('@sparticuz/chromium'))).default; const {chromium:pw}=req('playwright-core');
const [repo,stream,out,fps,secs,only]=process.argv.slice(2); fs.mkdirSync(out,{recursive:true});
const lines=fs.readFileSync(stream,'utf8').trim().split('\n').map(l=>[+/"t":(-?[\d.]+)/.exec(l)[1],l]);
const b=await pw.launch({executablePath:await chromium.executablePath(),args:['--no-sandbox','--disable-gpu','--allow-file-access-from-files'],headless:true});
const p=await b.newPage({viewport:{width:430,height:888},deviceScaleFactor:2,colorScheme:'light'});
await p.addInitScript(()=>{ window.__now=1e5; performance.now=()=>window.__now; window.__raf=[]; window.requestAnimationFrame=f=>{window.__raf.push(f);return 1;}; window.setInterval=()=>0; });
await p.goto('file://'+path.resolve(repo,'components/uwb_net/web/index.html'));
await p.evaluate(()=>{ window.__step=(ms,ls)=>{ window.__now=ms; for(const l of ls){ curLines++; handleLine(l);} const q=window.__raf; window.__raf=[]; for(const f of q) f(ms); }; });
await p.click('[data-view="3d"]');
const BASE=2e5; let li=0; const upTo=t=>{ const r=[]; while(li<lines.length&&lines[li][0]<=t) r.push(lines[li++][1]); return r; };
const DT=1/60; let t=-8, k60=0, cleared=false; const N=Math.round(fps*secs); const want=only?new Set(only.split(',').map(Number)):null;
async function adv(to){ const batch=[]; while(t<to-1e-9){ t=Math.min(to,t+DT); k60++; batch.push([BASE+t*1000,upTo(t),k60%60===0,k60%30===0]); }
  await p.evaluate(B=>{ for(const [ms,ls,r,u] of B){ window.__step(ms,ls); if(u) uiTick(); if(r) rateTick(); } },batch); }
await adv(-0.02); await p.click('#btnClearCloud'); await p.click('#btnClearTrail'); await p.mouse.move(5,5); await p.evaluate(()=>document.activeElement.blur());
await p.evaluate(()=>{ cam3D.dist=7.0; cam3D.pitch=30*Math.PI/180; cam3D.yaw=-2.25; });  // 指で広げて回した状態（画面の機能）
await p.evaluate(()=>{ lastDraw=-1e9; window.__step(window.__now,[]); });
for(let f=0;f<N;f++){ await adv(f/fps); if(!want||want.has(f)) await p.screenshot({path:`${out}/ui_${String(f).padStart(4,'0')}.png`}); }
await b.close();
