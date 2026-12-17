// Detection benchmark on synthetic frames of the marker sheet at shallow to steep camera angles.
// LAYOUT=path/to/layout.json node tests/detect_bench.js  benchmarks another marker sheet layout.
// Run: node tests/detect_bench.js [path/to/index.html]   (needs playwright + chromium)
// Prints, per elevation, how many of the 6 tags the live path and the full-size still path find, and ms per frame;
// then a "walk" of consecutive frames (what the phone does) through the worker tracker.
const {chromium}=require('playwright');const path=require('path');
const file=process.argv[2]||path.resolve(__dirname,'../scan3d/index.html');
(async()=>{
 const b=await chromium.launch();const pg=await b.newPage();pg.on('pageerror',e=>console.log('PAGEERR',e.message));
 await pg.goto('file://'+path.resolve(file));
 const layout=process.env.LAYOUT?JSON.parse(require('fs').readFileSync(process.env.LAYOUT,'utf8')):null;
 const res=await pg.evaluate(async(layout)=>{
  if(layout&&!window.__t.applyLayout(layout))throw new Error('layout rejected');
  const T=window.__t,k=5,src=T.sheetCanvas(k),sd=src.getContext('2d').getImageData(0,0,src.width,src.height).data,SW=src.width,SH=src.height;
  const O=window.__t.O,W=1920,Hh=1080,F=1700;let seed=7;const rnd=()=>(seed=(seed*16807)%2147483647)/2147483647;
  const nrm=v=>{const l=Math.hypot(...v);return v.map(x=>x/l)},cr=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  function render(az,el,dist,roll){
   const d=[Math.cos(el*Math.PI/180)*Math.cos(az*Math.PI/180),Math.cos(el*Math.PI/180)*Math.sin(az*Math.PI/180),-Math.sin(el*Math.PI/180)];
   const C=O.map((o,i)=>o+dist*d[i]),fw=nrm(O.map((o,i)=>o-C[i]));let h=[Math.sin(roll),-Math.cos(roll),0];
   if(Math.abs(h[0]*fw[0]+h[1]*fw[1]+h[2]*fw[2])>.95)h=[1,0,0];const dp=h[0]*fw[0]+h[1]*fw[1]+h[2]*fw[2],up=nrm(h.map((x,i)=>x-dp*fw[i])),down=up.map(x=>-x),right=cr(down,fw);
   const R=[right,down,fw],t=R.map(r=>-(r[0]*C[0]+r[1]*C[1]+r[2]*C[2]));
   const col=i=>[R[0][i],R[1][i],R[2][i]],c1=col(0),c2=col(1),M=[[c1[0],c2[0],t[0]],[c1[1],c2[1],t[1]],[c1[2],c2[2],t[2]]];
   const Hs=[F*M[0][0]+W/2*M[2][0],F*M[0][1]+W/2*M[2][1],F*M[0][2]+W/2*M[2][2],F*M[1][0]+Hh/2*M[2][0],F*M[1][1]+Hh/2*M[2][1],F*M[1][2]+Hh/2*M[2][2],M[2][0],M[2][1],M[2][2]],Hb=T.inv(Hs);
   const c=document.createElement('canvas');c.width=W;c.height=Hh;const g=c.getContext('2d'),o=g.createImageData(W,Hh),od=o.data;
   for(let y=0;y<Hh;y++)for(let x=0;x<W;x++){const j=(y*W+x)*4,m=T.ap(Hb,[x+.5,y+.5]),sx=m[0]*k-.5,sy=m[1]*k-.5;let v;
    if(sx>=0&&sy>=0&&sx<SW-1&&sy<SH-1){const x0=sx|0,y0=sy|0,fx=sx-x0,fy=sy-y0,i=(y0*SW+x0)*4,S=SW*4;v=(sd[i]*(1-fx)+sd[i+4]*fx)*(1-fy)+(sd[i+S]*(1-fx)+sd[i+S+4]*fx)*fy}else v=120+Math.sin(x*.03)*10+Math.cos(y*.05)*8;
    od[j]=od[j+1]=od[j+2]=v+(rnd()-.5)*8;od[j+3]=255}
   g.putImageData(o,0,0);return{c,C}}
  const out={rows:[],walk:[]};
  for(const el of[8,10,12,15,18,22,30,45,70]){let tl=0,ts=0,ml=0,ms=0,N=0,err=0,ne=0;
   for(const[az,roll]of[[20,0],[110,.5],[200,-.6],[290,1.4]]){const{c,C}=render(az,el,360,roll);N++;
    let t0=performance.now();const a=await T.liveOnce(c);ml+=performance.now()-t0;tl+=a.n;
    t0=performance.now();const s=T.analyse(c,true);ms+=performance.now()-t0;ts+=s.n;
    if(s.ok){err+=Math.hypot(s.p.C[0]-C[0],s.p.C[1]-C[1],s.p.C[2]-C[2]);ne++}}
   out.rows.push({el,liveTags:+(tl/N).toFixed(2),liveMs:Math.round(ml/N),stillTags:+(ts/N).toFixed(2),stillMs:Math.round(ms/N),stillPosErrMm:ne?+(err/ne).toFixed(2):null})}
  // walk: orbit at shallow angle, consecutive frames, like the phone
  let tot=0,t00=performance.now(),hit=0,hit4=0;const nf=16;
  for(let i=0;i<nf;i++){const{c}=render(30+i*6,14+Math.sin(i/3)*3,360,.2*i/5);const a=await T.liveOnce(c);tot++;if(a.n>=3)hit++;if(a.n>=4)hit4++}
  out.walk={frames:nf,ge3:hit,ge4:hit4,perFrameMsWall:Math.round((performance.now()-t00)/nf)};
  return out},layout);
 console.log(path.basename(path.dirname(path.resolve(file))));res.rows.forEach(r=>console.log(JSON.stringify(r)));console.log('walk',JSON.stringify(res.walk));await b.close()})();
