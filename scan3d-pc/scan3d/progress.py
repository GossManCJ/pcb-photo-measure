"""Stage tracking for a scan job (so the pages can show a bar, an ETA and the current step), a compact mesh packer for the
3D preview, and the small WebGL viewer both pages share (no downloads, works offline)."""
import os, re, struct, time
import numpy as np

STAGES = [("read", "Reading photos", r"^Reading photos"), ("sheet", "Finding the marker sheet", r"^Finding the marker sheet|^Separating|^Checking that"),
          ("quick", "Quick model", r"^Coarse carve|^Fine carve|^Building mesh|^Colouring"),
          ("setup", "Preparing the detailed model", r"^Building the detailed model|^Downloading COLMAP|^Using COLMAP"),
          ("match", "Matching photos", r"^Matching photos"),
          ("dense", "Depth maps on the GPU (slow step)", r"^Dense stereo"),
          ("fuse", "Fusing depth maps", r"^Fusing depth"),
          ("mesh", "Building the final mesh", r"^Meshing")]
PCT = [re.compile(r"Processing view (\d+) / (\d+)"), re.compile(r"Fusing image \[(\d+)/(\d+)\]"), re.compile(r"Processed file \[(\d+)/(\d+)\]"),
       re.compile(r"downloaded (\d+) of (\d+) MB")]


def init(j, detail=True):
    j.update(stage=-1, stage_t0=time.time(), pct=None, t_start=time.time(), detail=detail, stages=[dict(key=k, label=l) for k, l, _ in STAGES])


def on_log(j, msg):
    """Call with every log line (without the time prefix) or a raw progress line from COLMAP."""
    for rx in PCT:
        m = rx.search(msg)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if b: j["pct"] = round(min(1.0, a / b), 3)
            return True
    for i, (k, l, pat) in enumerate(STAGES):
        if re.search(pat, msg) and i > j.get("stage", -1):
            j["stage"] = i; j["stage_t0"] = time.time(); j["pct"] = None; return False
    return False


def view(j):
    """What the page needs: list of steps with state, overall fraction, eta of the running step."""
    n = len(STAGES) if j.get("detail", True) else 3
    cur = j.get("stage", -1); done = j.get("done")
    steps = []
    for i in range(n):
        k, l, _ = STAGES[i]
        st = "skip" if done and j.get("detailed_error") and i >= 3 else "done" if (done and not j.get("error")) or i < cur else "running" if i == cur and not done else "error" if i == cur and j.get("error") else "wait"
        steps.append(dict(key=k, label=l, state=st))
    if j.get("detailed_error"): steps.append(dict(key="x", label="Detailed model failed, quick model kept", state="error"))
    pct = j.get("pct"); eta = None
    if cur >= 0 and pct and pct > 0.03 and not done:
        eta = max(0, int((time.time() - j["stage_t0"]) / pct * (1 - pct)))
    frac = 1.0 if done else (max(0, cur) + (pct or 0)) / n
    return dict(steps=steps, frac=round(frac, 3), eta=eta, elapsed=int(time.time() - j.get("t_start", time.time())), stage_label=STAGES[cur][1] if 0 <= cur < n else "Starting")


def pack_mesh(path, max_faces=120000):
    """Binary mesh for the viewer: u32 nv, u32 nf, f32 xyz*nv, u8 rgb*nv (padded to 4), u32 idx*3nf."""
    from .dense import read_ply
    V, F = read_ply(path)
    pos = np.stack([V["x"], V["y"], V["z"]], 1).astype("<f4")
    names = V.dtype.names
    col = np.stack([V["red"], V["green"], V["blue"]], 1).astype(np.uint8) if "red" in names else np.full((len(pos), 3), 190, np.uint8)
    F = np.asarray(F, dtype="<u4")
    if len(F) > max_faces: F = F[np.linspace(0, len(F) - 1, max_faces).astype(int)]
    c = col.tobytes(); c += b"\0" * (-len(c) % 4)
    return struct.pack("<II", len(pos), len(F)) + pos.tobytes() + c + F.tobytes()


VIEWER_JS = r"""
function Viewer(cv){const gl=cv.getContext('webgl',{antialias:true});if(!gl)return{load(){},ok:false};
 const sh=(t,s)=>{const o=gl.createShader(t);gl.shaderSource(o,s);gl.compileShader(o);return o},p=gl.createProgram();
 gl.attachShader(p,sh(gl.VERTEX_SHADER,'attribute vec3 a;attribute vec3 n;attribute vec3 c;uniform mat4 m;varying vec3 vn,vc;void main(){vn=n;vc=c;gl_Position=m*vec4(a,1.);}'));
 gl.attachShader(p,sh(gl.FRAGMENT_SHADER,'precision mediump float;varying vec3 vn,vc;uniform vec3 l;void main(){float d=abs(dot(normalize(vn),l));gl_FragColor=vec4(vc*(.35+.65*d),1.);}'));
 gl.linkProgram(p);gl.useProgram(p);gl.enable(gl.DEPTH_TEST);gl.getExtension('OES_element_index_uint');
 const B=()=>gl.createBuffer(),bp=B(),bn=B(),bc=B(),bi=B();let nf=0,ctr=[0,0,0],rad=50,yaw=.8,pit=.9,dist=2.4,auto=true,drag=null;
 function attr(name,buf,sz,type,norm){const l=gl.getAttribLocation(p,name);gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,sz,type,norm,0,0)}
 function load(ab){const dv=new DataView(ab),nv=dv.getUint32(0,true),f=dv.getUint32(4,true);let o=8;const pos=new Float32Array(ab.slice(o,o+nv*12));o+=nv*12;
  const col=new Uint8Array(ab.slice(o,o+nv*3));o+=nv*3+((4-(nv*3)%4)%4);const idx=new Uint32Array(ab.slice(o,o+f*12));
  const nrm=new Float32Array(nv*3);for(let i=0;i<f;i++){const a=idx[i*3],b=idx[i*3+1],c=idx[i*3+2];
   const ux=pos[b*3]-pos[a*3],uy=pos[b*3+1]-pos[a*3+1],uz=pos[b*3+2]-pos[a*3+2],vx=pos[c*3]-pos[a*3],vy=pos[c*3+1]-pos[a*3+1],vz=pos[c*3+2]-pos[a*3+2];
   const x=uy*vz-uz*vy,y=uz*vx-ux*vz,z=ux*vy-uy*vx;for(const k of[a,b,c]){nrm[k*3]+=x;nrm[k*3+1]+=y;nrm[k*3+2]+=z}}
  let mn=[1e9,1e9,1e9],mx=[-1e9,-1e9,-1e9];for(let i=0;i<nv;i++)for(let k=0;k<3;k++){const v=pos[i*3+k];if(v<mn[k])mn[k]=v;if(v>mx[k])mx[k]=v}
  ctr=[0,1,2].map(k=>(mn[k]+mx[k])/2);rad=Math.hypot(mx[0]-mn[0],mx[1]-mn[1],mx[2]-mn[2])/2||50;
  gl.bindBuffer(gl.ARRAY_BUFFER,bp);gl.bufferData(gl.ARRAY_BUFFER,pos,gl.STATIC_DRAW);gl.bindBuffer(gl.ARRAY_BUFFER,bn);gl.bufferData(gl.ARRAY_BUFFER,nrm,gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER,bc);gl.bufferData(gl.ARRAY_BUFFER,col,gl.STATIC_DRAW);gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,bi);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,idx,gl.STATIC_DRAW);nf=f}
 function mat(asp){const cy=Math.cos(yaw),sy=Math.sin(yaw),cp=Math.cos(pit),sp=Math.sin(pit),d=rad*dist,e=[ctr[0]+d*cp*cy,ctr[1]+d*cp*sy,ctr[2]+d*sp];
  let f=[ctr[0]-e[0],ctr[1]-e[1],ctr[2]-e[2]];const fl=Math.hypot(...f);f=f.map(v=>v/fl);let s=[f[1]*1-f[2]*0,f[2]*0-f[0]*1,0];const sl=Math.hypot(...s)||1;s=s.map(v=>v/sl);
  const u=[s[1]*f[2]-s[2]*f[1],s[2]*f[0]-s[0]*f[2],s[0]*f[1]-s[1]*f[0]],n=rad*.05,fa=rad*20,t=1/Math.tan(.4);
  const V=[s[0],u[0],-f[0],0,s[1],u[1],-f[1],0,s[2],u[2],-f[2],0,-(s[0]*e[0]+s[1]*e[1]+s[2]*e[2]),-(u[0]*e[0]+u[1]*e[1]+u[2]*e[2]),(f[0]*e[0]+f[1]*e[1]+f[2]*e[2]),1];
  const P=[t/asp,0,0,0,0,t,0,0,0,0,-(fa+n)/(fa-n),-1,0,0,-2*fa*n/(fa-n),0],M=new Float32Array(16);
  for(let c=0;c<4;c++)for(let r=0;r<4;r++){let a=0;for(let k=0;k<4;k++)a+=P[k*4+r]*V[c*4+k];M[c*4+r]=a}return M}
 function draw(){requestAnimationFrame(draw);const w=cv.clientWidth,h=cv.clientHeight,d=devicePixelRatio||1;if(cv.width!==Math.round(w*d)){cv.width=Math.round(w*d);cv.height=Math.round(h*d)}
  gl.viewport(0,0,cv.width,cv.height);gl.clearColor(.93,.96,.97,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);if(!nf)return;if(auto&&!drag)yaw+=.006;
  gl.uniformMatrix4fv(gl.getUniformLocation(p,'m'),false,mat(w/h));gl.uniform3f(gl.getUniformLocation(p,'l'),.3,.4,.86);
  attr('a',bp,3,gl.FLOAT,false);attr('n',bn,3,gl.FLOAT,false);attr('c',bc,3,gl.UNSIGNED_BYTE,true);gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,bi);gl.drawElements(gl.TRIANGLES,nf*3,gl.UNSIGNED_INT,0)}
 cv.style.touchAction='none';cv.onpointerdown=e=>{drag=[e.clientX,e.clientY];auto=false;cv.setPointerCapture(e.pointerId)};cv.onpointerup=()=>drag=null;
 cv.onpointermove=e=>{if(!drag)return;yaw-=(e.clientX-drag[0])*.01;pit=Math.max(-1.4,Math.min(1.5,pit+(e.clientY-drag[1])*.01));drag=[e.clientX,e.clientY]};
 cv.onwheel=e=>{e.preventDefault();dist=Math.max(.8,Math.min(6,dist*(e.deltaY>0?1.1:.9)))};draw();return{load,ok:true}}
async function loadMesh(v,url){try{const r=await fetch(url);if(r.ok)v.load(await r.arrayBuffer())}catch(e){}}
const fmtT=s=>s>=60?Math.floor(s/60)+' min '+String(s%60).padStart(2,'0')+' s':s+' s';
function progressHTML(pv,done,err){if(!pv)return'';let h='<div class=pbar><i style="width:'+Math.round(100*pv.frac)+'%"></i></div><div class=plabel>'+(done?(err?'Stopped':(pv.steps.some(s=>s.state==='skip')?'Quick model only':'Done')):pv.stage_label+(pv.eta!=null?' · about '+fmtT(pv.eta)+' left':'')+' · '+fmtT(pv.elapsed)+' elapsed')+'</div><ol class=steps>';
 for(const s of pv.steps)h+='<li class="'+s.state+'">'+s.label+'</li>';return h+'</ol>'}
"""
