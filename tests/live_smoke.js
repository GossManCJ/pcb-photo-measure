// Drives the live camera screen with a canvas standing in for the camera: checks worker detection, overlay, hold-still and auto-capture run without errors.
const {chromium}=require('playwright');const path=require('path');
(async()=>{
 const b=await chromium.launch();const pg=await b.newPage({viewport:{width:420,height:800}});const errs=[];pg.on('pageerror',e=>errs.push(e.message));pg.on('console',m=>{if(m.type()==='error')errs.push(m.text())});
 await pg.addInitScript(()=>{window.__fakeCam=()=>new Promise(res=>{const wait=()=>window.__t?res():setTimeout(wait,50);wait()});
  navigator.mediaDevices.getUserMedia=async()=>{await window.__fakeCam();const T=window.__t,sh=T.sheetCanvas(4),c=document.createElement('canvas');c.width=1280;c.height=720;const g=c.getContext('2d');
   // mild perspective via the page's own pose helper is overkill; just show the flat sheet scaled to fit (valid fronto-parallel view)
   const s=Math.min(1280/sh.width,720/sh.height)*.95;
   const draw=()=>{g.fillStyle='#777';g.fillRect(0,0,1280,720);g.drawImage(sh,(1280-sh.width*s)/2,(720-sh.height*s)/2,sh.width*s,sh.height*s)};draw();setInterval(draw,33);
   return c.captureStream(30)}});
 await pg.goto('file://'+path.resolve(__dirname,'../scan3d/index.html'));
 await pg.click('#go');await pg.waitForTimeout(6000);
 const r=await pg.evaluate(()=>({photos:window.__t.ph.length,msg:document.getElementById('msg').textContent,worker:!!window.__t.getWorker()}));
 await pg.screenshot({path:'/tmp/live.png'});console.log(JSON.stringify(r),'errors:',errs);await b.close()})();
