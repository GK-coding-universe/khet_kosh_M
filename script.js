const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const D=[
{n:"Paddy Straw",e:"🌾",c:"#d9b25f",t:"Straw",q:240,l:"Karnal, Haryana",m:"14% moisture",p:1800,s:"Available"},
{n:"Wheat Straw",e:"🌿",c:"#e0c382",t:"Straw",q:180,l:"Ludhiana, Punjab",m:"10% moisture",p:2600,s:"Available"},
{n:"Cotton Stalks",e:"☁️",c:"#bfae8a",t:"Stalk",q:90,l:"Jalgaon, Maharashtra",m:"18% moisture",p:2200,s:"Limited"},
{n:"Sugarcane Bagasse",e:"🎋",c:"#a9c08a",t:"Bagasse",q:320,l:"Kolhapur, Maharashtra",m:"45% moisture",p:1400,s:"Available"},
{n:"Maize Stalks",e:"🌽",c:"#e6cf7a",t:"Stalk",q:60,l:"Nashik, Maharashtra",m:"16% moisture",p:2000,s:"Limited"},
{n:"Groundnut Shells",e:"🥜",c:"#c9a27a",t:"Shell",q:40,l:"Junagadh, Gujarat",m:"8% moisture",p:3800,s:"Reserved"}];
const km={"Karnal, Haryana":900,"Ludhiana, Punjab":1100,"Jalgaon, Maharashtra":350,"Kolhapur, Maharashtra":420,"Nashik, Maharashtra":200,"Junagadh, Gujarat":600};
const rate={"Paddy Straw":1800,"Wheat Straw":2600,"Cotton Stalks":2200,"Sugarcane Bagasse":1400,"Maize Stalks":2000,"Groundnut Shells":3800};
let mode="sell",cmp=new Set(),tt;
function toast(m){const t=$("#toast");t.textContent=m;t.classList.add("show");clearTimeout(tt);tt=setTimeout(()=>t.classList.remove("show"),3200)}
const inr=n=>"₹ "+Math.round(n).toLocaleString("en-IN");
function modal(h){$("#mb").innerHTML=h;$("#mo").classList.add("open")}
function close(){$("#mo").classList.remove("open")}
$("#mx").onclick=close;$("#mo").onclick=e=>{if(e.target.id=="mo")close()};
document.onkeydown=e=>{if(e.key=="Escape")close()};
/* nav */
$("#hb").onclick=()=>{const o=$("#menu").classList.toggle("open");$("#hb").setAttribute("aria-expanded",o)};
$$("#menu a").forEach(a=>a.onclick=()=>$("#menu").classList.remove("open"));
document.addEventListener("click",e=>{const a=e.target.closest("[data-auth]");if(a){e.preventDefault();auth(a.dataset.auth=="login"?"Farmer":a.dataset.auth);return}const t=e.target.closest("[data-toast]");if(t){e.preventDefault();toast(t.dataset.toast)}});
/* marketplace */
[...new Set(D.map(d=>d.l))].forEach(l=>$("#fl").add(new Option(l,l)));
D.forEach(d=>{$("#er").add(new Option(d.n,d.n))});Object.keys(km).forEach(l=>$("#el").add(new Option(l,l)));
function render(){
const q=$("#q").value.trim().toLowerCase(),l=$("#fl").value,t=$("#ft").value,p=+$("#fp").value,mq=+$("#fq").value;
const r=D.filter(d=>d.n.toLowerCase().includes(q)&&(!l||d.l==l)&&(!t||d.t==t)&&(!p||d.p<=p)&&d.q>=mq);
$("#list").innerHTML=r.length?r.map(d=>{const i=D.indexOf(d);return`<article class="card"><div class="ph" style="background:${d.c}">${d.e}</div><div class="cb"><h3>${d.n}</h3><div class="meta"><span>📦 ${d.q} tonnes</span><span>📍 ${d.l}</span><span>💧 ${d.m}</span></div><div class="price">≈ ${inr(d.p)}/tonne <small style="font-weight:400;color:var(--muted)">indicative</small></div><p><span class="st ${d.s=="Limited"?"low":d.s=="Reserved"?"res":""}">${d.s}</span></p><button class="btn dark" onclick="detail(${i})">View details</button> ${mode=="buy"?`<button class="btn out" onclick="compare(${i})">${cmp.has(i)?"Remove":"Compare"}</button>`:""}</div></article>`}).join(""):`<div class="empty" style="grid-column:1/-1">No listings match. Try clearing a filter.<br><br><button class="btn dark" onclick="reset()">Clear filters</button></div>`}
function reset(){["#q","#fl","#ft"].forEach(s=>$(s).value="");["#fp","#fq"].forEach(s=>$(s).value="0");render()}
["#q","#fl","#ft","#fp","#fq"].forEach(s=>$(s).oninput=render);
function compare(i){cmp.has(i)?cmp.delete(i):cmp.add(i);$("#cmpN").textContent=cmp.size;render();toast(cmp.size>1?"Comparing: "+[...cmp].map(k=>D[k].n).join(" vs "):"Added to comparison")}
function detail(i){const d=D[i];modal(`<h3>${d.e} ${d.n}</h3><div class="meta"><span>📦 ${d.q} tonnes · ${d.s}</span><span>📍 ${d.l}</span><span>💧 ${d.m}</span><span>Indicative ≈ ${inr(d.p)}/tonne. Not a guaranteed price.</span></div><button class="btn dark" id="go">${mode=="buy"?"Place purchase request":"List similar residue"}</button>`);$("#go").onclick=()=>{close();toast(mode=="buy"?"Purchase request saved (demo).":"Opening registration…");if(mode!="buy")auth("Farmer")}}
function tab(m){mode=m;$("#tSell").classList.toggle("on",m=="sell");$("#tBuy").classList.toggle("on",m=="buy");render()}
$("#tSell").onclick=()=>tab("sell");$("#tBuy").onclick=()=>tab("buy");
/* ai demo */
$("#file").onchange=e=>{const f=e.target.files[0];if(!f)return;if(!f.type.startsWith("image/")){$("#aiOut").innerHTML='<p class="err">Please choose an image file (JPG or PNG).</p>';return}
const r=new FileReader();r.onload=()=>{$("#dt").innerHTML=`<img src="${r.result}" alt="Your upload">`;const d=D[(f.size%D.length)];
$("#aiOut").innerHTML=`<div class="res"><span class="demo">SAMPLE RESULT, NOT A REAL ANALYSIS</span><b>Identified: ${d.n}</b><span>Estimated quality: Standard (${d.m})</span><span>Uses: biofuel pellets, packaging, animal feed, mushroom substrate</span><span>Next step: use the estimator, then list it.</span></div>`;toast("Demo result shown")};r.onerror=()=>{$("#aiOut").innerHTML='<p class="err">Could not read this file. Try another photo.</p>'};r.readAsDataURL(f)};
/* estimator */
function est(){const n=+$("#eq").value;if(!(n>0)){$("#eo").innerHTML='<p class="err">Enter a quantity above zero.</p>';return}
const t=n*$("#eu").value,g=t*rate[$("#er").value]*$("#ek").value,tr=t*km[$("#el").value]*0.6*0.1+t*150,oc=g*0.03,sc=g*0.04;
$("#eo").innerHTML=`<div class="row"><span>Gross value</span><b>${inr(g)}</b></div><div class="row"><span>Transport (indicative)</span><span>− ${inr(tr)}</span></div><div class="row"><span>Service commission 4%</span><span>− ${inr(sc)}</span></div><div class="row"><span>Other charges 3%</span><span>− ${inr(oc)}</span></div><div class="row t"><span>Estimated farmer earnings</span><span>${inr(Math.max(0,g-tr-sc-oc))}</span></div>`}
["#er","#eq","#eu","#el","#ek"].forEach(s=>$(s).oninput=est);
/* tracker */
const S=["Listed","Aggregated","Pickup","Delivery","Paid"];let cs=1;
function trk(){$("#trk").innerHTML=S.map((s,i)=>`<div class="${i<cs?"done":i==cs?"cur":""}">${i<cs?"✓ ":""}${s}</div>`).join("");$("#trkMsg").textContent="Status: "+S[Math.min(cs,4)]+" (illustrative)"}
$("#adv").onclick=()=>{cs=cs>=4?0:cs+1;trk();toast("Status updated (demo)")};
$("#sched").onclick=()=>modal(`<h3>Schedule pickup</h3><div class="f"><label for="pd">Date</label><input type="date" id="pd"></div><div class="f"><label for="ps">Slot</label><select id="ps"><option>Morning</option><option>Afternoon</option></select></div><p class="err" id="pe"></p><button class="btn dark" id="pc">Confirm pickup</button>`)||($("#pc").onclick=()=>{if(!$("#pd").value){$("#pe").textContent="Choose a pickup date.";return}close();toast("Pickup requested for "+$("#pd").value+" (demo)")});
/* pass */
$("#viewPass").onclick=()=>modal(`<div class="pass" style="margin:auto"><h3>KhetKosh Farmer Pass</h3><dl><dt>Name</dt><dd>Demo Farmer</dd><dt>Reg. No.</dt><dd>KK-DEMO-0001</dd><dt>Village</dt><dd>Sample Village, MH</dd><dt>Status</dt><dd>Registered (demo)</dd></dl><div class="qr"></div></div><p style="font:.9rem system-ui;color:var(--muted)">Visual sample. Village agents can use the same pass in card form. No real data shown.</p>`);
$$(".qr").forEach(q=>q.innerHTML="<i></i>".repeat(36));
/* ivr */
const T={en:["Welcome to KhetKosh. Press 1 to register, 2 to list residue, 3 for prices, 4 for a village agent.","Registration: an agent will call you back (demo).","Send your residue details by keypad (demo).","Today’s indicative price: paddy straw ₹1,800 per tonne.","A human village agent will contact you (demo)."],hi:["खेतकोष में स्वागत है। पंजीकरण के लिए 1, अवशेष सूचीबद्ध करने के लिए 2, भाव के लिए 3, ग्राम एजेंट के लिए 4 दबाएँ।","पंजीकरण: एजेंट आपको कॉल करेगा (डेमो)।","कीपैड से अवशेष का विवरण भेजें (डेमो)।","आज का अनुमानित भाव: धान की पराली ₹1,800 प्रति टन।","ग्राम एजेंट आपसे संपर्क करेगा (डेमो)।"],mr:["खेतकोषमध्ये स्वागत. नोंदणीसाठी 1, अवशेष नोंदवण्यासाठी 2, भावासाठी 3, गाव एजंटसाठी 4 दाबा.","नोंदणी: एजंट तुम्हाला कॉल करेल (डेमो).","कीपॅडने अवशेषाचा तपशील पाठवा (डेमो).","आजचा अंदाजे भाव: भात पेंढा ₹1,800 प्रति टन.","गाव एजंट तुमच्याशी संपर्क करेल (डेमो)."]};
let L="en";const say=i=>{$("#scr").textContent="🤖 "+T[L][i]};
$("#lang").onclick=e=>{const b=e.target.closest("button");if(!b)return;L=b.dataset.l;$$("#lang button").forEach(x=>x.classList.toggle("on",x==b));say(0)};
$("#keys").innerHTML=[1,2,3,4,5,6,7,8,9,"*",0,"#"].map(k=>`<button>${k}</button>`).join("");
$("#keys").onclick=e=>{const b=e.target.closest("button");if(!b)return;const k=+b.textContent;say(k>=1&&k<=4?k:0)};say(0);
/* auth */
function auth(role){role=role||"Farmer";const f={Farmer:["Name","Mobile number","Village","District","State","Preferred language"],"Industry / Buyer":["Company name","Contact person","Mobile or email","Industry type","Location"],Agent:["Name","Mobile number","Village / area"]};
modal(`<h3>Login or register <span class="demo">DEMO – NO REAL ACCOUNT</span></h3><div class="f"><label for="ro">I am a</label><select id="ro">${["Farmer","Industry / Buyer","Agent"].map(r=>`<option ${r==role||(role=="Agent"&&r=="Agent")?"selected":""}>${r}</option>`).join("")}</select></div><div id="ff"></div><p class="err" id="ae"></p><button class="btn dark" id="sb">Register</button>`);
const draw=()=>{$("#ff").innerHTML=f[$("#ro").value].map((x,i)=>`<div class="f"><label for="f${i}">${x}</label>${x=="Preferred language"?`<select id="f${i}"><option>English</option><option>हिन्दी</option><option>मराठी</option></select>`:`<input id="f${i}" ${/Mobile/.test(x)?'inputmode="tel"':""}>`}</div>`).join("")};draw();$("#ro").onchange=draw;
$("#sb").onclick=()=>{const fs=f[$("#ro").value];for(let i=0;i<fs.length;i++){const v=$("#f"+i).value.trim();if(!v){$("#ae").textContent="Please fill in: "+fs[i];return}if(/Mobile number/.test(fs[i])&&!/^[6-9]\d{9}$/.test(v)){$("#ae").textContent="Enter a valid 10-digit Indian mobile number.";return}if(fs[i]=="Mobile or email"&&!/^([6-9]\d{9}|[^@\s]+@[^@\s]+\.[^@\s]+)$/.test(v)){$("#ae").textContent="Enter a valid mobile number or email.";return}}close();toast("Registered as "+$("#ro").value+" (demo, nothing saved)")}}
$("#req").onclick=()=>modal(`<h3>Post a requirement</h3><div class="f"><label for="rr">Residue</label><select id="rr">${D.map(d=>`<option>${d.n}</option>`).join("")}</select></div><div class="f"><label for="rq">Tonnes needed</label><input id="rq" type="number" min="1"></div><p class="err" id="re"></p><button class="btn dark" id="rs">Post requirement</button>`)||($("#rs").onclick=()=>{if(!($("#rq").value>0)){$("#re").textContent="Enter tonnes needed.";return}close();toast("Requirement posted (demo)")});
/* counters */
const io=new IntersectionObserver(es=>es.forEach(e=>{if(!e.isIntersecting)return;io.unobserve(e.target);const n=+e.target.dataset.n;let s=null;const f=t=>{s=s||t;const p=Math.min(1,(t-s)/1400);e.target.textContent=Math.round(n*p).toLocaleString("en-IN");if(p<1)requestAnimationFrame(f)};requestAnimationFrame(f)}));
$$("[data-n]").forEach(e=>io.observe(e));
render();est();trk();

/* scroll reveal */
/* KhetKosh – scroll reveal. Independent of script.js. */
(function(){
  var els=[].slice.call(document.querySelectorAll(
    "section h2,section .sub,.tabs,.filters,.step,.panel,.pass,.phone,.stats>div,details,.trk,.row,footer .fg>div"
  ));
  if(!("IntersectionObserver" in window)){return}
  var io=new IntersectionObserver(function(es){
    es.forEach(function(e){
      if(e.isIntersecting){e.target.classList.add("in");io.unobserve(e.target)}
    });
  },{threshold:.12,rootMargin:"0px 0px -40px 0px"});
  els.forEach(function(el,i){
    el.classList.add("reveal");
    el.style.setProperty("--d",((i%4)*0.08)+"s");
    io.observe(el);
  });
})();