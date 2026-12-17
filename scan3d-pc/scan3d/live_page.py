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
.bn{font:700 20px system-ui;padding:14px;border-radius:12px;border:1px solid var(--ln)}.bn.ok{background:#12482f;border-color:var(--ok);color:var(--ok)}.bn.bad{background:#4a1c1e;border-color:var(--bad);color:#ffb3b5}.bn.run{background:#0e3f2d;color:var(--cyan)}
.pbar{height:14px;background:#fff2;border-radius:7px;overflow:hidden}.pbar i{display:block;height:100%;background:linear-gradient(90deg,var(--ok),var(--cyan));transition:width .6s}.plabel{font:600 14px system-ui;color:var(--cyan);margin:6px 0}
.steps{padding-left:22px;color:var(--mut);font-size:15px}.steps li.done{color:var(--ok)}.steps li.done::marker{content:"\2713  "}.steps li.running{color:var(--cyan);font-weight:700}.steps li.running::marker{content:"\25B6  "}.steps li.error{color:var(--bad)}.steps li.error::marker{content:"\\2717  "}.steps li.skip{color:#6f8f7e;text-decoration:line-through}.bn.warn{background:#4a3a12;border-color:var(--warn);color:var(--warn)}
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
<div id=done_s class=screen hidden><div style="padding:max(16px,env(safe-area-inset-top)) 16px 24px;overflow:auto;height:100%;max-width:640px;margin:auto;display:grid;gap:12px;align-content:start"><div id=bn class="bn run">Sent to the PC</div><p id=sum class=m></p>
<div id=prg></div><canvas id=v3 style="width:100%;height:280px;border-radius:12px;background:#eef4f7" hidden></canvas><a id=dlz class="btn pri" hidden>Download the model (zip)</a>
<p class=m>The PC builds the detailed model. This page updates by itself.</p><button id=back>Back to camera</button></div></div>
<script>
//VIEWER//
{
const $=i=>document.getElementById(i),rad=d=>d*Math.PI/180;let SID=null,CFG=null,st={covered:[],photos:0},cur=null,stream=null,busy=false,auto=true,fails=0,rtt=0,running=false,shooting=false;
const vid=$('vid'),ov=$('ov'),ox=ov.getContext('2d'),dm=$('dome'),dx=dm.getContext('2d');dm.width=dm.height=260;
const say=(t,l)=>{$('msg').textContent=t;$('msg').dataset.l=l||''};
async function api(path,body,ms){const c=new AbortController(),t=setTimeout(()=>c.abort(),ms||8000);try{const r=await fetch(path,{method:body?'POST':'GET',body,signal:c.signal});return await r.json()}finally{clearTimeout(t)}}
async function renew(){const j=await api('/live/new');SID=j.id;CFG=j;st={covered:[],photos:0,total:CFG.cells.length};ui(Object.assign({model:{}},st));say('The PC was restarted, so this started a fresh scan. Photos from before are gone.','warn')}
const stale=r=>r&&r.error&&/unknown session/.test(r.error);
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
  const t0=performance.now(),b=await grab(1280,.72),res=await api('/live/frame?s='+SID,b);rtt=performance.now()-t0;fails=0;if(stale(res)){await renew();continue}if(res.error){say('PC: '+res.error,'bad');continue}
  cur=res.cur||null;draw(res);ui(res);drawDome(res.target,res.covered);say(res.msg,res.level);
  if(auto&&res.capture)await shoot()}
 catch(e){if(++fails>=3){say('Lost the PC. Check Wi-Fi, or use on-phone mode (your photos so far are safe on the PC).','bad');await new Promise(r=>setTimeout(r,1500))}}}
 running=false}
async function shoot(){if(shooting||!stream)return;shooting=true;try{flash();beep();const b=await still(),r=await api('/live/photo?s='+SID,b,60000);
 if(stale(r)){await renew();return}if(r.ok)say(r.near&&r.near>30?'Saved, but the gap to your nearest photo is '+Math.round(r.near)+'°. Take one in between.':'Saved '+r.photos+'.',r.near&&r.near>30?'warn':'ok');else say(r.why||r.error||'Not kept','bad');ui(r)}catch(e){say('Upload failed, try again.','bad')}finally{shooting=false}}
async function camOpen(){try{stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment',width:{ideal:3840},height:{ideal:2160}},audio:false})}
 catch(e){$('startmsg').textContent='Camera not available ('+(e.name||'blocked')+'). Allow the camera for this page in the browser settings, or use the photo option below.';fallback();return}
 vid.srcObject=stream;await vid.play();try{navigator.wakeLock.request('screen')}catch(e){}$('start').hidden=$('done_s').hidden=true;$('live').hidden=false;drawDome(-1,st.covered);loop()}
function camClose(){if(stream)stream.getTracks().forEach(t=>t.stop());stream=null}
$('go').onclick=camOpen;$('shut').onclick=shoot;$('auto').onclick=()=>{auto=!auto;$('auto').setAttribute('aria-pressed',auto);$('auto').textContent='Auto '+(auto?'on':'off')};
let V3=null,v3ver='',poll=0;
async function follow(job){clearInterval(poll);const tick=async()=>{try{const j=await api('/s/'+job);$('prg').innerHTML=progressHTML(j.view,j.done,j.error);
  if(j.mesh_ver&&j.mesh_ver!==v3ver){v3ver=j.mesh_ver;$('v3').hidden=false;V3=V3||Viewer($('v3'));loadMesh(V3,'/mesh/'+job+'?v='+j.mesh_ver)}
  const b=$('bn');if(j.error){b.className='bn bad';b.textContent='Something went wrong: '+j.error}else if(j.done){b.className=j.detailed_error?'bn warn':'bn ok';b.textContent=j.detailed_error?'Quick model ready. The detailed model could not be built.':'Done! Your 3D model is ready';$('dlz').hidden=false;$('dlz').href='/f/'+job+'/result.zip';
   if(j.detailed_error){$('sum').textContent='The detailed model could not be built: '+j.detailed_error;}if(j.rep)$('sum').textContent=($('sum').textContent+' Size '+[j.rep.bbox_x_mm,j.rep.bbox_y_mm,j.rep.height_mm].join(' x ')+' mm').trim();clearInterval(poll)}else{b.className='bn run';b.textContent='PC is building your model...'}}catch(e){$('bn').textContent='Lost the PC. Check Wi-Fi.';$('bn').className='bn bad'}};
 tick();poll=setInterval(tick,1500)}
$('done').onclick=async()=>{camClose();$('live').hidden=true;$('done_s').hidden=false;$('bn').className='bn run';$('bn').textContent='Sending to the PC...';
 const r=await api('/live/finish?s='+SID+'&mode=fast',null,20000);if(stale(r)){$('bn').className='bn bad';$('bn').textContent='The PC was restarted and lost this scan. Start a new one.';return}if(r.error){$('bn').className='bn bad';$('bn').textContent=r.error;return}$('sum').textContent=st.photos+' photos are on the PC.';follow(r.job)};
$('back').onclick=camOpen;
function fallback(){$('fbk').hidden=false}
let pn=0;$('pf').onchange=async e=>{const o=$('pfm');for(const f of e.target.files){o.textContent='Sending photo '+(++pn)+'...';try{const r=await api('/live/photo?s='+SID,f,90000);o.textContent=(r.ok?'Kept. ':'Not kept: '+(r.why||r.error)+' ')+(r.photos!=null?r.photos+' photos, '+r.covered.length+'/'+r.total+' angles.':'');if(r.photos>=5)$('pfin').hidden=false}catch(x){o.textContent='Could not reach the PC.'}}e.target.value=''};
$('pfin').onclick=async()=>{const r=await api('/live/finish?s='+SID+'&mode=fast',null,20000);$('pfm').textContent=r.error||'Sent. Watch the PC page for the model.'};
if(!window.isSecureContext||!navigator.mediaDevices){$('startmsg').textContent='The live camera needs the secure address (scan the QR code on the PC page and accept the certificate once). Photos still work below.';fallback()}
let ver0=null,hbBad=0;document.body.insertAdjacentHTML('beforeend','<div id=hb style="position:fixed;left:10px;bottom:96px;font:600 12px system-ui;color:#a7c6b4;background:#000a;padding:3px 8px;border-radius:10px;z-index:9">&#9679; connecting...</div>');
const hbs=(t,c)=>{const e=$('hb');e.innerHTML='&#9679; '+t;e.style.color=c};
setInterval(async()=>{try{const v=await api('/live/ping?s='+(SID||''),null,4000);hbBad=0;const k=v.version+v.boot;if(ver0===null){ver0=k;$('startmsg').textContent='Scan3D version '+v.version}
 if(k!==ver0||v.known===false){if(!stream&&!st.photos){hbs('PC was restarted, reloading...','#ffc53d');setTimeout(()=>location.reload(),600)}else{ver0=k;await renew();hbs('PC restarted, new scan started','#ffc53d')}}
 else hbs('PC live · v'+v.version,'#3ddc84')}catch(e){if(++hbBad>=2)hbs('PC not responding'+(hbBad>4?' - is Scan3D still running?':'...'),'#ff5a5f')}},3000);
connect()}</script></body></html>"""
