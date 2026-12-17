"""The page the phone opens (served by the PC over https). It only runs the camera: every frame goes to the PC, the PC's answer is drawn."""
LIVE_PAGE = r"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Live 3D scan (PC)</title><style>
:root{color-scheme:dark;--bg:#06261a;--ln:#1f5c43;--ink:#eef6f0;--mut:#a7c6b4;--gold:#e8b44a;--cyan:#59d4ff;--ok:#3ddc84;--warn:#ffc53d;--bad:#ff5a5f}
*{box-sizing:border-box;margin:0}html,body{height:100%}body{background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif;overflow:hidden}
button,.btn{min-height:48px;padding:0 16px;border-radius:12px;border:1px solid var(--ln);background:#0e3f2d;color:var(--ink);font:600 16px system-ui;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;text-decoration:none}
button:disabled{opacity:.4}.pri{background:var(--gold);color:#1b1305;border-color:var(--gold)}[hidden]{display:none!important}.screen{position:fixed;inset:0}
#start,#done_s{padding:max(20px,env(safe-area-inset-top)) 20px 24px;overflow:auto;display:grid;gap:14px;align-content:start;max-width:560px;margin:auto}
h1{font-size:24px}p.m{color:var(--mut)}a{color:var(--cyan)}
#live{background:#000}#vid,#ov{position:absolute;inset:0;width:100%;height:100%}#vid{object-fit:cover}
#top{position:absolute;top:0;left:0;right:0;padding:max(10px,env(safe-area-inset-top)) 12px 10px;background:linear-gradient(#000c,#0000)}
#msg{font-weight:700;font-size:18px;text-shadow:0 1px 3px #000;max-width:calc(100% - 150px)}#msg[data-l=ok]{color:var(--ok)}#msg[data-l=warn]{color:var(--warn)}#msg[data-l=bad]{color:var(--bad)}
#prog,#pcm{font-size:14px;color:#fff;margin-top:2px;text-shadow:0 1px 3px #000;max-width:calc(100% - 150px)}#pcm{color:var(--cyan)}
#barw{height:6px;background:#fff3;border-radius:3px;margin-top:6px;max-width:calc(100% - 150px)}#bar{height:100%;width:0;background:var(--ok);border-radius:3px;transition:width .3s}
#dome{position:absolute;top:max(8px,env(safe-area-inset-top));right:8px;width:140px;height:140px}
#ctl{position:absolute;left:0;right:0;bottom:0;padding:12px 12px calc(14px + env(safe-area-inset-bottom));display:flex;gap:10px;align-items:center;justify-content:space-between;background:linear-gradient(#0000,#000d)}
#shut{width:72px;height:72px;border-radius:50%;background:#fff;border:6px solid #fff8;padding:0}#flash{position:absolute;inset:0;background:#fff;opacity:0;pointer-events:none;transition:opacity .15s}
</style></head><body>
<div id=start class=screen><h1>Live 3D scan, PC does the work</h1>
<p class=m>Your PC finds the marker sheet, checks every angle and builds the model while you walk round. This phone is just the camera.</p>
<p id=link class=m>Connecting to the PC...</p>
<button id=go class=pri disabled>Start camera</button>
<a class=btn id=fb href="https://gossmancj.github.io/pcb-photo-measure/scan3d/">Use on-phone mode instead</a><p id=startmsg class=m></p>
<div id=fbk hidden style="display:grid;gap:10px"><p class=m><b>Live camera is blocked here.</b> You can still take photos with the phone's camera app: tap below, shoot, and each photo goes straight to the PC (it checks it and builds the model). Walk round the object and take one every 20 to 30 degrees, low and high.</p>
<label class="btn pri">Take or choose photos<input id=pf type=file accept="image/*" capture=environment multiple hidden></label>
<button id=pfin hidden>Finish and build detailed model</button><p id=pfm class=m></p></div></div>
<div id=live class=screen hidden><video id=vid playsinline muted></video><canvas id=ov></canvas><div id=flash></div>
<div id=top><div id=msg>Point at the marker sheet</div><div id=prog></div><div id=pcm></div><div id=barw><div id=bar></div></div></div><canvas id=dome></canvas>
<div id=ctl><button id=auto aria-pressed=true>Auto on</button><button id=shut aria-label="Take photo"></button><button id=done disabled>Finish</button></div></div>
<div id=done_s class=screen hidden><h1>Sent to the PC</h1><p id=sum></p><p class=m>The PC is now building the detailed model. Watch it on the PC page; the size and 3D files show up there.</p>
<button id=back>Back to camera</button></div>
<script>{
const $=i=>document.getElementById(i),rad=d=>d*Math.PI/180;let SID=null,CFG=null,st={covered:[],photos:0},cur=null,stream=null,busy=false,auto=true,fails=0,rtt=0,running=false,shooting=false;
const vid=$('vid'),ov=$('ov'),ox=ov.getContext('2d'),dm=$('dome'),dx=dm.getContext('2d');dm.width=dm.height=260;
const say=(t,l)=>{$('msg').textContent=t;$('msg').dataset.l=l||''};
async function api(path,body,ms){const c=new AbortController(),t=setTimeout(()=>c.abort(),ms||8000);try{const r=await fetch(path,{method:body?'POST':'GET',body,signal:c.signal});return await r.json()}finally{clearTimeout(t)}}
async function connect(){try{const j=await api('/live/new');SID=j.id;CFG=j;$('link').textContent='Connected to the PC.';$('go').disabled=false}catch(e){$('link').textContent='Cannot reach the PC. Is Scan3D running and the phone on the same Wi-Fi?'}}
function drawDome(tg,covered){const S=dm.width,c=S/2,R=S/2-8,rr=el=>(90-el)/75*R;dx.clearRect(0,0,S,S);dx.fillStyle='#000a';dx.beginPath();dx.arc(c,c,R+6,0,7);dx.fill();
 CFG.cells.forEach((cl,i)=>{const r=CFG.rings[cl.ri],a0=r.n===1?0:cl.k*360/r.n,a1=r.n===1?360:(cl.k+1)*360/r.n,rIn=r.n===1?0:rr(r.hi),rOut=rr(r.lo);
  const cell=(ra,rb)=>{dx.beginPath();dx.arc(c,c,rb,rad(a0),rad(a1));if(r.n===1)dx.lineTo(c,c);else dx.arc(c,c,ra,rad(a1),rad(a0),true);dx.closePath()};
  cell(rIn,rOut);dx.fillStyle=covered.includes(i)?'#3ddc84':'#ffffff22';dx.fill();if(i===tg){dx.fillStyle='#59d4ff66';dx.fill();dx.strokeStyle='#59d4ff';dx.lineWidth=3;dx.stroke()}
  dx.strokeStyle='#0008';dx.lineWidth=1.5;cell(rIn,rOut);dx.stroke()});
 if(cur){const e=Math.max(15,cur.el),x=c+rr(e)*Math.cos(rad(cur.az)),y=c+rr(e)*Math.sin(rad(cur.az));dx.fillStyle='#ffc53d';dx.strokeStyle='#000';dx.lineWidth=2;dx.beginPath();dx.arc(x,y,8,0,7);dx.fill();dx.stroke()}
 dx.fillStyle='#fff';dx.font='600 11px system-ui';dx.textAlign='center';dx.fillText('sheet top',c,12);dx.fillText('sheet bottom',c,S-4)}
function beep(){if(navigator.vibrate)navigator.vibrate(40)}
function flash(){const f=$('flash');f.style.opacity=.8;setTimeout(()=>f.style.opacity=0,120)}
const cv=document.createElement('canvas');
function grab(maxw,q){const w=vid.videoWidth,h=vid.videoHeight,k=Math.min(1,maxw/w);cv.width=Math.round(w*k);cv.height=Math.round(h*k);cv.getContext('2d').drawImage(vid,0,0,cv.width,cv.height);return new Promise(r=>cv.toBlob(r,'image/jpeg',q))}
async function still(){const tr=stream.getVideoTracks()[0];try{if(window.ImageCapture){return await new ImageCapture(tr).takePhoto()}}catch(e){}return grab(4000,.93)}
function ui(res){if(res.photos!=null){st=res;const n=res.covered.length;$('prog').textContent=res.photos+' photos · '+n+'/'+res.total+' angles';$('bar').style.width=(100*n/res.total)+'%';
 $('done').disabled=res.photos<5;$('done').classList.toggle('pri',n>=Math.ceil(res.total*.8));const m=res.model;
 $('pcm').textContent=m.size&&m.size[0]?'PC model so far: '+m.size.join(' x ')+' mm':(m.state==='building'?'PC is building the model...':(res.photos>=8?'':'PC builds a model after 8 photos'))}}
function draw(res){const cw=ov.clientWidth,ch=ov.clientHeight,d=devicePixelRatio||1;ov.width=cw*d;ov.height=ch*d;ox.setTransform(d,0,0,d,0,0);
 const W=vid.videoWidth,H=vid.videoHeight,s=Math.max(cw/W,ch/H),ofx=(cw-W*s)/2,ofy=(ch-H*s)/2,M=p=>[ofx+p[0]*W*s,ofy+p[1]*H*s];
 ox.lineWidth=3;ox.strokeStyle='#3ddc84';for(const q of res.tags||[]){ox.beginPath();q.forEach((p,i)=>{const a=M(p);i?ox.lineTo(...a):ox.moveTo(...a)});ox.closePath();ox.stroke()}}
async function loop(){if(running)return;running=true;
 while(stream){try{if(!vid.videoWidth||shooting){await new Promise(r=>setTimeout(r,60));continue}
  const t0=performance.now(),b=await grab(1280,.72),res=await api('/live/frame?s='+SID,b);rtt=performance.now()-t0;fails=0;if(res.error){say('PC: '+res.error,'bad');continue}
  cur=res.cur||null;draw(res);ui(res);drawDome(res.target,res.covered);say(res.msg,res.level);
  if(auto&&res.capture)await shoot()}
 catch(e){if(++fails>=3){say('Lost the PC. Check Wi-Fi, or use on-phone mode (your photos so far are safe on the PC).','bad');await new Promise(r=>setTimeout(r,1500))}}}
 running=false}
async function shoot(){if(shooting||!stream)return;shooting=true;try{flash();beep();const b=await still(),r=await api('/live/photo?s='+SID,b,60000);
 if(r.ok)say(r.near&&r.near>30?'Saved, but the gap to your nearest photo is '+Math.round(r.near)+'°. Take one in between.':'Saved '+r.photos+'.',r.near&&r.near>30?'warn':'ok');else say(r.why||r.error||'Not kept','bad');ui(r)}catch(e){say('Upload failed, try again.','bad')}finally{shooting=false}}
async function camOpen(){try{stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment',width:{ideal:3840},height:{ideal:2160}},audio:false})}
 catch(e){$('startmsg').textContent='Camera not available ('+(e.name||'blocked')+'). Allow the camera for this page in the browser settings, or use the photo option below.';fallback();return}
 vid.srcObject=stream;await vid.play();try{navigator.wakeLock.request('screen')}catch(e){}$('start').hidden=$('done_s').hidden=true;$('live').hidden=false;drawDome(-1,st.covered);loop()}
function camClose(){if(stream)stream.getTracks().forEach(t=>t.stop());stream=null}
$('go').onclick=camOpen;$('shut').onclick=shoot;$('auto').onclick=()=>{auto=!auto;$('auto').setAttribute('aria-pressed',auto);$('auto').textContent='Auto '+(auto?'on':'off')};
$('done').onclick=async()=>{camClose();$('live').hidden=true;$('done_s').hidden=false;const r=await api('/live/finish?s='+SID+'&mode=fast',null,20000);$('sum').textContent=r.error||st.photos+' photos are on the PC.'};
$('back').onclick=camOpen;
function fallback(){$('fbk').hidden=false}
let pn=0;$('pf').onchange=async e=>{const o=$('pfm');for(const f of e.target.files){o.textContent='Sending photo '+(++pn)+'...';try{const r=await api('/live/photo?s='+SID,f,90000);o.textContent=(r.ok?'Kept. ':'Not kept: '+(r.why||r.error)+' ')+(r.photos!=null?r.photos+' photos, '+r.covered.length+'/'+r.total+' angles.':'');if(r.photos>=5)$('pfin').hidden=false}catch(x){o.textContent='Could not reach the PC.'}}e.target.value=''};
$('pfin').onclick=async()=>{const r=await api('/live/finish?s='+SID+'&mode=fast',null,20000);$('pfm').textContent=r.error||'Sent. Watch the PC page for the model.'};
if(!window.isSecureContext||!navigator.mediaDevices){$('startmsg').textContent='The live camera needs the secure address (scan the QR code on the PC page and accept the certificate once). Photos still work below.';fallback()}
connect()}</script></body></html>"""
