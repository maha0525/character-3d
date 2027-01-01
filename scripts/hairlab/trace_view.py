"""A read-only comparison of the unmodified drawing and measured contours."""
import html
import json
import os
from urllib.parse import quote


def render(source,page,data):
    try:
        href=quote(os.path.relpath(source,page.parent).replace(os.sep,"/"))
    except ValueError:
        href=source.as_uri()
    body=json.dumps(data,ensure_ascii=False,allow_nan=False).replace("<",r"\u003c")
    return TEMPLATE.replace("@IMAGE",html.escape(href,quote=True)).replace("@DATA",body)


TEMPLATE="""<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HairLab · 髪の流れと遮蔽</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#292438;background:#f4f3f8;font:15px/1.6 'Yu Gothic UI','Meiryo',sans-serif}
main{display:grid;grid-template-columns:minmax(0,1fr) 340px;max-width:1500px;margin:auto;gap:16px;padding:16px}
section,aside{background:white;border-radius:18px}section{position:sticky;top:16px;align-self:start;overflow:hidden}
aside{padding:20px;max-height:calc(100vh - 32px);overflow:auto}svg{display:block;width:100%;height:calc(100vh - 32px)}
h1{font-size:23px;margin:0 0 12px}h2{font-size:16px;margin:20px 0 7px}p{color:#655d72;font-size:14px}
button{cursor:pointer;color:inherit;font:inherit;border:1px solid #e3deec;background:white;border-radius:8px;padding:5px 9px;margin:2px}
button.on,button:hover{background:#392e53;color:white}button.pair{display:block;text-align:left;width:100%;margin:6px 0}
label{display:inline-block;margin-right:6px;cursor:pointer}input{accent-color:#6a4e91}
#detail{padding:10px 12px;background:#f4f3f8;border-radius:9px;line-height:1.65;font-size:14px}
#bands button{font:14px/1.4 Consolas,monospace}
#rows{font-variant-numeric:tabular-nums}small{display:block;opacity:.73}a{color:#624c82}
@media(max-width:800px){main{display:block;padding:6px}svg{height:53vh}section{top:0}aside{max-height:none;margin-top:6px}}
</style>
<main><section><svg id="scene" xmlns="http://www.w3.org/2000/svg">
<image id="ref" href="@IMAGE"/><path id="ink" stroke="#322e40" fill="none" stroke-width="1.4" stroke-linecap="round"/><g id="lines"></g><g id="cross"></g></svg></section>
<aside><h1>髪の流れと遮蔽</h1>
<div id="tabs"></div>
<p>矢印は髪束に沿って毛先を指す。破線は根拠が弱い区間。番号クリックで単独表示。</p>
<div id="extras">
<label id="switch"><input id="outline" type="checkbox">線画ベース</label>
<label><input id="before" type="checkbox">旧パス</label>
<label><input id="hints" type="checkbox">ガイド点</label>
</div>
<label><input id="marks" type="checkbox" checked>流れを表示</label>
<label><input id="zoom" type="checkbox" checked>交点を拡大</label>
<h2 id="title"></h2><div id="bands"></div>
<p id="detail"></p>
<h2>局所遮蔽</h2><div id="rows"></div>
<p>交点選択時は緑が外側、オレンジが内側。灰色交点は未判定。数値は交点付近の線応答と両側の比率。対境界は各交点比率の中央値を採用。</p>
<a href="@IMAGE" target="_blank">原画を開く ↗</a></aside></main>
<script>
const data=@DATA, $=id=>document.getElementById(id);
const [w,h]=data.size, svg=$("scene");
$("ref").setAttribute("width",w);$("ref").setAttribute("height",h);
const palette=["#9dfdf2","#ffe9a0","#bde3ff","#ffb386","#ffafc8"];
const groups=Object.keys(data.bundles);
const corrected=Object.keys(data.tracks).filter(k=>data.tracks[k].ribbon);
$("ink").setAttribute("d",data._outline||"");
$("switch").hidden=!data._outline;
$("extras").hidden=!corrected.length&&!data._outline;
if(!corrected.length)for(const k of ["before","hints"])$(k).parentElement.style.display="none";
let mode=corrected.length?"修正箇所":groups.length?"メイン束群":"全体",active=-1,focusKey="";
const buttons=["メイン束群","全体","原画"];
if(!groups.length)buttons.shift();
if(corrected.length)buttons.unshift("修正箇所");
buttons.forEach(label=>{let b=document.createElement("button");b.textContent=label;
 b.onclick=()=>{mode=label;active=-1;focusKey="";$("marks").checked=mode!=="原画";if(mode==="原画")$("outline").checked=false;draw()};$("tabs").append(b)});
$("title").textContent="束ごとの流れ";
function select(key){
 focusKey=key===focusKey?"":key;active=-1;$("marks").checked=true;
 if(mode==="原画")mode=groups.length?"メイン束群":"全体";draw()
}
const labels={sweep:"メインカーブ",crossing:"交点裏付けのある局所輪郭",detail:"短い分岐",short:"範囲不足",weak:"可視区間不足",duplicate:"重複輪郭"};
function report(key,hit){
 if(hit?.contacts)return (hit.over?hit.over+" が外側を通過。":"遮蔽未確認。")+"境界交点は計 "+hit.contacts.length+" 箇所、うち "+hit.contacts.filter(c=>c.vote).length+" 箇所に方向根拠あり。";
 if(hit)return (hit.over?"両側の可視度と局所方向がいずれもこの順序を支持。":"局所手がかり不足のため遮蔽制約に未使用。")+" 交点 ("+hit.xy.join(", ")+")";
 if(!key&&mode==="修正箇所")return "アノテーションで髪束の流れを決め、原画沿いに両側境界を探索。淡色帯は推定幅。旧パスにチェックすると補正前の接続と比較できる。";
 if(!key)return "候補輪郭 "+Object.keys(data.tracks).length+" 本、造形採用 "+groups.length+" グループ。"+
  (data.selection?"毛先高さから内外層を推定。交点の遮蔽は個別に判定。":"");
 const l=data.tracks[key],p=l.sweep_px;
 const desc=p.slice(1).map(([x,y],i)=>{
   let diff=x-p[i][0],down=y>=p[i][1]?"下":"上";
   return Math.abs(diff)<.028*(data.hem_y-data.crown_y)?down+"方向":(diff>0?"右":"左")+down
 });
 const state=data.bundles[key],role=state?(state.kind==="under"?"内層":"外層"):"未採用";
 if(l.ribbon){
  const travel=[],pts=l.points,step=Math.max(2,Math.floor(pts.length/6));
  for(let i=0;i<pts.length-1;i+=step){
   const [u,v]=pts[Math.min(i+step,pts.length-1)],dx=u-pts[i][0],dy=v-pts[i][1];
   const name=["右","右下","下","左下","左","左上","上","右上"][(Math.round(Math.atan2(dy,dx)*4/Math.PI)+8)%8];
   if(travel[travel.length-1]!==name&&Math.hypot(dx,dy)>7)travel.push(name);
  }
  return key+" · "+role+" · "+travel.join(" → ")+"。両側に線根拠があるサンプル点比率 "+Math.round(l.ribbon.paired_fraction*100)+"%。"+(l.ribbon.parent?l.ribbon.parent+" から分岐。":"");
 }
 return key+" · "+role+" · "+desc.join(" → ")+"。"+(labels[l.selection]||"指定輪郭")+"、可視区間比率 "+Math.round(l.coverage*100)+"%。"+
   (p.length>2?"屈曲位置 "+p.slice(1,-1).map(q=>"("+q.join(", ")+")").join("、"):"")
}
const rows=data.crossings.slice().sort((a,b)=>Number(!!b.over)-Number(!!a.over));
for(const [i,r] of rows.entries()){
 let b=document.createElement("button");b.className="pair";
 b.textContent=(i+1)+"  "+(r.over?r.over+" が "+r.under+" の上":r.pair.join(" × ")+"  未判定");
 let m=document.createElement("small");m.textContent=r.pair.map((k,j)=>k+" "+r.continuity[j].toFixed(2)).join("  /  ");
 b.append(m);b.onclick=()=>{active=active===i?-1:i;focusKey="";$("marks").checked=true;draw()};$("rows").append(b)
}
function node(parent,tag,attrs,txt=""){
 let o=document.createElementNS(svg.namespaceURI,tag);for(let k in attrs)o.setAttribute(k,attrs[k]);o.textContent=txt;$(parent).append(o);return o
}
function draw(){
 $("lines").replaceChildren();$("cross").replaceChildren();
 const ink=$("outline").checked&&data._outline;
 $("ref").style.display=ink?"none":"block";$("ink").style.display=ink?"block":"none";
 const hit=rows[active],zoom=!!hit&&$("zoom").checked;
 const R=.145*h;
 let box=zoom?[hit.xy[0]-R,hit.xy[1]-R,2*R,2*R]:[0,0,w,h];
 if(!hit&&(mode==="修正箇所"||focusKey)&&$("zoom").checked){
  const pts=(focusKey?[focusKey]:corrected).flatMap(k=>data.tracks[k].points);
  const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]),pad=h*.085;
  box=[Math.min(...xs)-pad,Math.min(...ys)-pad,Math.max(...xs)-Math.min(...xs)+2*pad,Math.max(...ys)-Math.min(...ys)+2*pad]
 }
 const scale=Math.max(.39,Math.max(box[2],box[3])/1254);
 svg.setAttribute("viewBox",box.join(" "));
 Array.from($("tabs").children).forEach(b=>b.classList.toggle("on",!hit&&!focusKey&&b.textContent===mode));
 Array.from($("rows").children).forEach((b,i)=>b.classList.toggle("on",i===active));
 const shown=mode==="修正箇所"?corrected:mode==="全体"||!groups.length?Object.keys(data.tracks):groups;
 $("bands").replaceChildren();
 for(const k of shown){
  let b=document.createElement("button");b.textContent=k;b.onclick=()=>select(k);
  b.classList.toggle("on",k===focusKey||!!hit&&hit.pair.includes(k));$("bands").append(b)
 }
 $("detail").textContent=report(focusKey,hit);
 if(!$("marks").checked)return;
 const ids=hit?hit.pair:focusKey?[focusKey]:shown;
 ids.forEach((key,i)=>{
  const l=data.tracks[key],p=l.points;
  const colors=ink?["#057968","#a34608","#1561b2","#98358c","#943438"]:palette;
  const c=hit?.over?(key===hit.over?(ink?"#007861":"#58fac0"):(ink?"#bd4808":"#ff9954")):colors[(l.ribbon?corrected.indexOf(key):i)%colors.length];
  if(l.ribbon){
   const r=l.ribbon,pts=points=>points.map(x=>x.join(",")).join(" ");
   node("lines","polygon",{points:pts([...r.sides.map(q=>q[0]),...r.sides.map(q=>q[1]).reverse()]),fill:c,opacity:.16});
   for(const side of [0,1])for(let j=1;j<p.length;j++){
     const [x1,y1]=r.sides[j-1][side],[x2,y2]=r.sides[j][side];
     if(r.edge_visible[j][side])node("lines","line",{x1,y1,x2,y2,stroke:c,"stroke-width":scale*1.3,opacity:.85});
   }
   if($("before").checked)node("lines","polyline",{points:pts(r.previous),stroke:"#ef4c63",fill:"none","stroke-width":3.3*scale,"stroke-dasharray":7*scale+" "+3*scale});
   if($("hints").checked)r.via_px.forEach(([x,y])=>node("lines","circle",{cx:x,cy:y,r:4.8*scale,fill:"#fa4952",stroke:"white","stroke-width":scale}));
  }
  for(let j=1;j<p.length;j++){
   node("lines","line",{x1:p[j-1][0],y1:p[j-1][1],x2:p[j][0],y2:p[j][1],stroke:c,"stroke-width":scale*3,
    "stroke-dasharray":l.visible[j]?"none":(scale*4)+" "+(scale*4),opacity:l.visible[j] ? .92 : .62});
   if(j%10===5){const [x,y]=p[j],t=Math.atan2(y-p[j-1][1],x-p[j-1][0])*180/Math.PI;
    node("lines","path",{d:"M-9 -6 L5 0 L-9 6Z",transform:"translate("+x+" "+y+") rotate("+t+") scale("+scale+")",fill:c})}
  }
  const [x,y]=p[Math.floor(p.length*.28)];
  if(!zoom){const label=node("lines","text",{x,y,fill:c,stroke:ink?"white":"#221b32","paint-order":"stroke","stroke-width":4*scale,"font-size":17*scale,"text-anchor":"middle"},key);
   label.style.cursor="pointer";label.onclick=()=>select(key)}
  if(focusKey)l.sweep_px.slice(1,-1).forEach(([x,y])=>node("cross","circle",{cx:x,cy:y,r:8*scale,fill:c,stroke:"white","stroke-width":2*scale}));
 });
 rows.forEach((r,i)=>{
  if(hit&&i!==active||!r.pair.every(k=>ids.includes(k)))return;
  const [x,y]=r.xy;
  if(!zoom){let m=node("cross","circle",{cx:x,cy:y,r:13*scale,fill:r.over?"#057661":"#686079",stroke:"white","stroke-width":1.4*scale});
   m.style.cursor="pointer";m.onclick=()=>$("rows").children[i].click();
   node("cross","text",{x,y:y+5*scale,fill:"white","text-anchor":"middle","font-size":15*scale,"pointer-events":"none"},i+1)}
  else if(r.contacts?.length)r.contacts.forEach(o=>node("cross","circle",{cx:o.xy[0],cy:o.xy[1],r:6*scale,fill:o.vote?"#078167":"#787586",stroke:"white","stroke-width":scale*1.4}))
  else node("cross","circle",{cx:x,cy:y,r:16*scale*3,fill:"none",stroke:ink?"#5d406c":"white","stroke-width":2*scale})
 })
}
for(const k of ["zoom","marks","before","hints","outline"])$(k).onchange=draw;draw()
</script></html>"""
