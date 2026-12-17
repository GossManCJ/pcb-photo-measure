// Renders the marker sheet from known camera poses and checks the app recovers them.
// Run: node tests/scan3d_test.js   (needs playwright + chromium)
const {chromium}=require('playwright');const path=require('path');
(async()=>{
 const b=await chromium.launch();const pg=await b.newPage();pg.on('pageerror',e=>console.log('PAGEERR',e.message));
 await pg.goto('file://'+path.resolve(__dirname,'../scan3d/index.html'));
 const res=await pg.evaluate(async()=>{
  const T=window.__t,k=6,src=T.sheetCanvas(k),sd=src.getContext('2d').getImageData(0,0,src.width,src.height).data,SW=src.width,SH=src.height;
  const O=[105,137.5,0],W=1600,Hh=1200,F=1500,out=[];
  const nrm=v=>{const l=Math.hypot(...v);return v.map(x=>x/l)},cr=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  function render(az,el,dist,roll){
   const d=[Math.cos(el*Math.PI/180)*Math.cos(az*Math.PI/180),Math.cos(el*Math.PI/180)*Math.sin(az*Math.PI/180),-Math.sin(el*Math.PI/180)];
   const C=O.map((o,i)=>o+dist*d[i]),fw=nrm(O.map((o,i)=>o-C[i]));let h=[Math.sin(roll),-Math.cos(roll),0];
   if(Math.abs(h[0]*fw[0]+h[1]*fw[1]+h[2]*fw[2])>.95)h=[1,0,0];const dp=h[0]*fw[0]+h[1]*fw[1]+h[2]*fw[2],up=nrm(h.map((x,i)=>x-dp*fw[i])),down=up.map(x=>-x),right=cr(down,fw);
   const R=[right,down,fw],t=R.map(r=>-(r[0]*C[0]+r[1]*C[1]+r[2]*C[2]));
   // sheet(x,y,0)->image = K[r1 r2 t]
   const col=(i)=>[R[0][i],R[1][i],R[2][i]],c1=col(0),c2=col(1),M=[[c1[0],c2[0],t[0]],[c1[1],c2[1],t[1]],[c1[2],c2[2],t[2]]];
   const Hs=[F*M[0][0]+W/2*M[2][0],F*M[0][1]+W/2*M[2][1],F*M[0][2]+W/2*M[2][2],F*M[1][0]+Hh/2*M[2][0],F*M[1][1]+Hh/2*M[2][1],F*M[1][2]+Hh/2*M[2][2],M[2][0],M[2][1],M[2][2]],Hb=T.inv(Hs);
   const c=document.createElement('canvas');c.width=W;c.height=Hh;const g=c.getContext('2d'),o=g.createImageData(W,Hh),od=o.data;
   for(let y=0;y<Hh;y++)for(let x=0;x<W;x++){const j=(y*W+x)*4,m=T.ap(Hb,[x+.5,y+.5]),sx=m[0]*k-.5,sy=m[1]*k-.5;let v;
    if(sx>=0&&sy>=0&&sx<SW-1&&sy<SH-1){const x0=sx|0,y0=sy|0,fx=sx-x0,fy=sy-y0,i=(y0*SW+x0)*4,S=SW*4;v=(sd[i]*(1-fx)+sd[i+4]*fx)*(1-fy)+(sd[i+S]*(1-fx)+sd[i+S+4]*fx)*fy}else v=110+Math.sin(x*.03)*8;
    od[j]=od[j+1]=od[j+2]=v+(Math.random()-.5)*4;od[j+3]=255}
   g.putImageData(o,0,0);return{c,C}}
  for(const[az,el,dist,roll]of[[90,60,380,0],[30,45,380,.4],[200,30,330,1.2],[300,70,400,-.5],[150,22,330,0],[90,88,420,.3],[60,50,330,2.5]]){
   const{c,C}=render(az,el,dist,roll),a=T.analyse(c,true);
   if(!a.ok){out.push({az,el,fail:true,n:a.n});continue}
   out.push({az,el,n:a.n,rms:+a.rms.toFixed(3),posErrMm:+Math.hypot(a.p.C[0]-C[0],a.p.C[1]-C[1],a.p.C[2]-C[2]).toFixed(2),relErr:+(Math.hypot(a.p.C[0]-C[0],a.p.C[1]-C[1],a.p.C[2]-C[2])/dist*100).toFixed(2),azGot:+a.p.az.toFixed(1),elGot:+a.p.el.toFixed(1),f:Math.round(a.p.f),fEst:a.p.fEst})}
  // end-to-end: feed photos through addBlob
  for(const[az,el]of[[90,60],[120,60],[150,60]]){const{c}=render(az,el,380,0);const bl=await new Promise(r=>c.toBlob(r,'image/jpeg',.92));out.push({addBlob:await T.addBlob(bl),az})}
  out.push({firstAfterRefit:(await(async()=>{await T.exportZip();return T.ph[0].dist})())});out.push({kept:T.ph.length,covered:T.covered.size});
  const z=await T.exportZip();out.push({zipBytes:z.size});
  return out});
 res.forEach(r=>console.log(JSON.stringify(r)));await b.close()})();
