"""Offline inspection of the true design samples. No external JS or data files."""
from html import escape
import json
import numpy as np
from .geometry import arc, length


def write(path,model,key):
    if path.suffix.lower()!=".html":
        raise ValueError("sheet --out には .html ファイルを指定すること")
    o=model.locks[key]
    data=model.unpack(key)
    data["samples"]=o.samples().round(5).tolist()
    data["fiber"]=o.fibers is not None
    data["len"]=round(float(length(np.diff(o.points,axis=0)).sum()),2)
    data["solves"]=[s for s in model.solves if s["lock"]==key]
    template=PathTemplate.replace("@@NAME@@",escape(key)).replace("@@DATA@@",
             json.dumps(data,ensure_ascii=False,allow_nan=False).replace("<",r"\u003c"))
    with path.open("x",encoding="utf-8") as f:
        f.write(template)
    return dict(file=str(path),id=key,stations=len(o.points),length_mm=data["len"])


PathTemplate="""<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>@@NAME@@ · 髪束展開図</title>
<style>
*{box-sizing:border-box}body{background:#f6f5f1;color:#2e3041;font:15px/1.65 system-ui,"Yu Gothic UI","Meiryo",sans-serif;margin:0}
main{max-width:1200px;padding:4vw;margin:auto}
header,section,.rule{display:flex;justify-content:space-between;align-items:baseline;gap:20px;flex-wrap:wrap}
header{border-bottom:1px solid #c9c8d3;padding-bottom:16px}
h1{font-size:31px;letter-spacing:-1px;margin:0}b{color:#665298}
small,.muted{color:#686978}strong,output{font-variant-numeric:tabular-nums}
article{flex:1;min-width:220px;background:white;border:1px solid #dedde3;border-radius:14px;padding:16px}
section{margin-block:22px}h2{font-size:16px;margin:0;font-weight:600}
.slider{display:flex;align-items:center;gap:16px;padding:14px 0;flex-wrap:wrap}
input[type=range]{min-width:150px;flex:1;accent-color:#6d5b9b}
output{font-size:22px;font-weight:600;color:#68519d}
svg{width:100%;display:block;margin-top:12px;overflow:visible}
footer{padding:16px 0;border-top:1px solid #c9c8d3;color:#626274}
label{cursor:pointer}
table{width:100%;text-align:center;font-size:14px;border-collapse:collapse}
td,th{padding:7px;border-bottom:1px solid #e2e2e5}th{font-weight:400;color:#686978}
#read{background:#ede9fb}#table{overflow-x:auto}
</style>
<main><header><h1><b>@@NAME@@</b>　髪束展開図</h1><span id="meta"></span></header>
<div class="slider"><span>根元</span><input id="slider" aria-label="髪束サンプル点" type="range" min="0" step="1">
<span>毛先</span><output id="value"></output></div>
<div class="rule"><div id="station"></div><label><input id="fill" type="checkbox" checked> 断面サンプルを表示</label></div>
<section><article><h2>正面 · X / Z</h2><svg id="front" viewBox="0 0 300 380"></svg></article>
<article><h2>側面 · Y / Z</h2><svg id="side" viewBox="0 0 300 380"></svg></article>
<article><h2 id="title">左右幅 · 弧長沿い展開</h2><svg id="width" viewBox="0 0 300 380"></svg></article></section>
<div id="table"><table><thead><tr id="thead"></tr></thead><tbody id="read"></tbody></table></div>
<section id="summary"></section><footer>単位は mm、正面方向は −Y。紫はガイドライン、オレンジは現在の断面。ガイドラインの弧長沿いにサンプリングしており、投影にパース歪みはない。</footer></main>
<script>
const d=@@DATA@@, by=id=>document.getElementById(id), rows=d.rows, n=rows.length,
s=by('slider'), f=by('fill'), samples=d.samples;
s.max=n-1;s.value=Math.round(.63*(n-1));
by('meta').textContent=d.group+' · '+n+' 断面 · 中心線長 '+d.len.toFixed(2)+' mm';
let limits=rows.map((r,i)=>[-r[4],r[5]]);
if(d.fiber){
 by('title').textContent='横幅範囲 · 弧長沿い展開';
 limits=samples.map((xs,i)=>[Math.min(...xs.map(a=>a[0]))-rows[i][1],Math.max(...xs.map(a=>a[0]))-rows[i][1]]);
}
const path=(p,c,w=1,other='')=>'<polyline points="'+p.map(q=>q.join(',')).join(' ')+'" fill="none" stroke="'+c+'" stroke-width="'+w+'" stroke-linejoin="round" '+other+'/>';
const dot=([x,y],r,c)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+c+'"/>';
let grid='';
for(let j=0;j<=12;j++) grid+=path([[0,j*30+10],[300,j*30+10]],'#ecebf1');
for(let j=0;j<=9;j++) grid+=path([[15+j*30,0],[15+j*30,380]],'#ecebf1');
const w=Math.max(...limits.flat().map(Math.abs),.01),wr=x=>150+124*x/w;
const line=m=>limits.map((a,i)=>[wr(a[m]),15+350*rows[i][0]]);
const outline=line(0).concat(line(1).reverse());
const points=samples.flat();
function bounds(k){
 let lo=Infinity,hi=-Infinity;
 for (const p of points){lo=Math.min(lo,p[k]);hi=Math.max(hi,p[k])}
 return [(lo+hi)*.5,hi-lo];
}
const ext=[0,1,2].map(bounds),zoom=Math.min(335/Math.max(.01,ext[2][1]),258/Math.max(.01,ext[0][1],ext[1][1]));
let planes=[];
for(const k of [0,1]){
 const map=([x,y,z])=>[150+([x,y][k]-ext[k][0])*zoom,190-(z-ext[2][0])*zoom];
 const mid=rows.map(r=>map([r[1],r[3],r[2]]));
 let lines='';
 for(let j=0;j<samples[0].length;j+=Math.max(1,Math.ceil(samples[0].length/45)))
    lines+=path(samples.map(group=>map(group[j])),'#b0a2dc',.76,'opacity=".48"');
 planes.push({mid,lines,map});
}
let head=['X','Y','Z',...(d.fiber?['左側スパン','右側スパン']:['左半幅','右半幅','厚み','ねじれ角 °'])];
by('thead').innerHTML=head.map(t=>'<th>'+t+'</th>').join('');
function show(){
 const i=+s.value,r=rows[i];
 by('value').textContent=(100*r[0]).toFixed(1)+'%';
 by('station').textContent='サンプル点 '+i+' / '+(n-1)+'　·　根元から '+(d.len*r[0]).toFixed(2)+' mm';
 by('read').innerHTML=[r[1],r[3],r[2],...(d.fiber?[-limits[i][0],limits[i][1]]:r.slice(4))].map(z=>'<td>'+z.toFixed(2)+'</td>').join('');
 for(const k of [0,1]){
   const {mid,lines,map}=planes[k];
   const dots=samples[i].map(q=>dot(map(q),1.65,'#ed7a45')).join('');
   by(k?'side':'front').innerHTML=grid+(f.checked?lines:'')+path(mid,'#624999',2.3)+dots+dot(mid[i],4,'#ca5431');
 }
 by('width').innerHTML=grid+path(outline,'#7863aa',1.3,'style="fill:#e7e2f5"')+path([[150,15],[150,365]],'#7754a4',1.3,'stroke-dasharray="4 3"')+path([line(0)[i],line(1)[i]],'#ed7a45',3)+dot([150,15+350*r[0]],4,'#ca5431');
}
s.oninput=f.onchange=show;show();
by('summary').innerHTML=d.solves.map(x=>'<article><h2>区間 '+x.knots.join(' – ')+'</h2><p>側面折れ角の中央値　<b>'+x.before.side.median.toFixed(2)+'° → '+x.after.side.median.toFixed(2)+'°</b></p>最大移動量 '+x.max_move_mm.toFixed(3)+' mm　·　固定ビューずれ '+x.projected_drift_mm.toFixed(3)+' mm</article>').join('');
</script></html>"""
