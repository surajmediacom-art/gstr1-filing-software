let INVS=[], STATES={"01":"Jammu & Kashmir","02":"Himachal Pradesh","03":"Punjab","04":"Chandigarh","05":"Uttarakhand","06":"Haryana","07":"Delhi","08":"Rajasthan","09":"Uttar Pradesh","10":"Bihar","11":"Sikkim","12":"Arunachal Pradesh","13":"Nagaland","14":"Manipur","15":"Mizoram","16":"Tripura","17":"Meghalaya","18":"Assam","19":"West Bengal","20":"Jharkhand","21":"Odisha","22":"Chhattisgarh","23":"Madhya Pradesh","24":"Gujarat","25":"Daman & Diu","26":"Dadra & Nagar Haveli","27":"Maharashtra","28":"Andhra Pradesh","29":"Karnataka","30":"Goa","33":"Tamil Nadu","34":"Puducherry","36":"Telangana","37":"Andhra Pradesh","38":"Ladakh"}, PROFILE={};
const $=id=>document.getElementById(id);
const inr=n=>"₹"+Number(n||0).toLocaleString("en-IN",{minimumFractionDigits:2,maximumFractionDigits:2});
async function jget(u){return (await fetch(u)).json()}
async function jpost(u,d){const r=await fetch(u,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(d)});return r.json()}
function sellerState(){return PROFILE.state_code||$("p_state").value||"27"}
function calcTaxData(){
  const tx=parseFloat($("f_txval").value||0), rate=parseFloat($("f_rate").value||0), cess=parseFloat($("f_csamt").value||0);
  const inter=($("f_pos").value||"27")!==sellerState();
  const tax=Math.round(tx*rate)/100; let iamt=0,camt=0,samt=0;
  if(inter) iamt=Math.round(tax*100)/100; else {camt=Math.round(tax/2*100)/100; samt=Math.round((tax-camt)*100)/100;}
  return {tx,rate,cess,iamt,camt,samt,total:tx+iamt+camt+samt+cess};
}
function calcTax(){const t=calcTaxData();$("tax_preview").textContent=`IGST: ${inr(t.iamt)}  •  CGST: ${inr(t.camt)}  •  SGST: ${inr(t.samt)}  •  Cess: ${inr(t.cess)}  •  Invoice Total: ${inr(t.total)}`;}
let curForce="", ADV=[];
const TILES=[
 ["B2B","4A, 4B, 4C","B2B Invoices","Buyer GSTIN wale invoice"],
 ["B2CL","5A","B2CL Invoices","Bina GSTIN, dusra rajya, 1 lakh se zyada"],
 ["B2CS","5B","B2CS Invoices","Bina GSTIN (chhooti / local bikri)"],
 ["EXP","6A, 6B, 6C","Export / SEZ","WPAY / SEZWP / SEZWOP"],
 ["CDNR","7","CDN-R Notes","GSTIN wale Credit/Debit Note"],
 ["CDNUR","8","CDN-UR Notes","Bina GSTIN Credit/Debit Note"],
 ["AT","11A, 11B","Advances (AT/TXPD)","Advance received / adjusted"],
 ["HSN","12","HSN Summary","Auto — invoices se banta hai"],
 ["NIL","13","Nil / Exempt / Non-GST","Bina tax wali supply"]];
function tableOf(v,seller){
  if(v.exp_typ==="EXP") return "EXP";
  if(["B2B","B2CL","B2CS","CDNR","CDNUR","NIL"].includes(v.exp_typ)) return v.exp_typ;
  const inter=v.pos!==seller, val=(+v.txval||0)+(+v.iamt||0)+(+v.camt||0)+(+v.samt||0)+(+v.csamt||0);
  if(v.kind==="CN"||v.kind==="DN") return v.buyer_gstin?"CDNR":"CDNUR";
  if(["EXP","SEZWP","SEZWOP"].includes(v.inv_typ)) return "EXP";
  if(v.buyer_gstin) return "B2B"; if(inter&&val>100000) return "B2CL"; return "B2CS";
}
async function load(){
  fillStates("p_state","27");
  try{ const st=await jget("/api/state"); if(st.states) STATES=st.states; PROFILE=st.profile||{}; }catch(e){ PROFILE={}; }
  fillStates("p_state", PROFILE.state_code||"27");
  $("p_gstin").value=PROFILE.gstin||"";$("p_name").value=PROFILE.name||"";$("p_state").value=PROFILE.state_code||"27";$("p_fy").value=PROFILE.fy||"2025-26";$("p_period").value=PROFILE.period||"122025";
  $("profile_hint").textContent=PROFILE.gstin?`GSTIN: ${PROFILE.gstin}`:"Pehle apna GSTIN aur state daal kar Save karein.";
  await refresh();
}
function fillStates(sel,def){$(sel).innerHTML=Object.entries(STATES).map(([c,n])=>`<option value="${c}" ${c===def?"selected":""}>${c} - ${n}</option>`).join("");}
async function refresh(){
  INVS=await jget("/api/invoices");
  fillStates("f_pos",sellerState()); fillStates("a_pos",sellerState());
  if(!$("p_state").options.length) fillStates("p_state",sellerState()); else $("p_state").value=PROFILE.state_code||$("p_state").value||"27";
  renderInvoices(); renderSummary(); calcTax();
  const adv=await jget("/api/advances"); ADV=adv.advances||[];
  $("adv_list").innerHTML=adv.length?adv.map(a=>`<div class="row"><span class="badge">${a.typ}</span> POS ${a.pos} • ${a.rate}% • ${inr(a.amount)} <button class="del" onclick="del(${a.id},'advances')">Delete</button></div>`).join(""):'<p class="hint">Koi advance entry nahi hai.</p>';
}
async function renderSummary(){
  const s=await jget("/api/summary");
  renderTiles();
  $("summary_cards").innerHTML=[
    ["Total Invoices/Notes",s.count],["Taxable Value",inr(s.txval)],["IGST",inr(s.iamt)],["CGST",inr(s.camt)],["SGST",inr(s.samt)],["Cess",inr(s.csamt)],["Total Tax Payable",inr(s.tax_total)],["Invoice Total (net)",inr(s.total)],
    ...Object.entries(s.by_table).map(([t,b])=>[`${t} (${b.count})`,`${inr(b.txval)} • Tax ${inr(b.tax)}`])
  ].map(([l,v])=>`<div class="kpi"><span>${l}</span><b>${v}</b></div>`).join("");
}
function renderTiles(){
  const seller=(PROFILE.state_code||$("p_state").value||"27").toString().padStart(2,"0");
  const g={}; INVS.forEach(v=>{const t=tableOf(v,seller);g[t]=g[t]||{n:0,tx:0,tax:0};g[t].n++;g[t].tx+=+v.txval||0;g[t].tax+=(+v.iamt||0)+(+v.camt||0)+(+v.samt||0);});
  $("tiles").innerHTML=TILES.map(([k,num,name,desc])=>{
    let n=0,tx=0,tax=0,extra="";
    if(k==="AT"){n=ADV.length;tx=ADV.reduce((a,x)=>a+(+x.txval||0),0);tax=ADV.reduce((a,x)=>a+(+x.iamt||0)+(+x.camt||0)+(+x.samt||0),0);}
    else if(k==="HSN"){n=Object.keys(hsnMap()).length;extra="Taxable Value: ₹"+fmt(INVS.reduce((a,v)=>a+(+v.txval||0),0));}
    else{const x=g[k]||{n:0,tx:0,tax:0};n=x.n;tx=x.tx;tax=x.tax;}
    return `<div class="tile ${curForce===k?"active":""}" onclick="openTable('${k}')">
      <span class="num">Table ${num}</span><h3>${name}</h3><p>${desc}</p>
      <p>Entries: <b>${n}</b></p><div class="amt">${extra||("₹"+fmt(tx)+" &nbsp;|&nbsp; Tax ₹"+fmt(tax))}</div>
      <p style="color:#0f4c81;font-weight:700;margin-top:6px">+ Is table me entry karein →</p></div>`;}).join("");
}
function hsnMap(){const m={};INVS.forEach(v=>{const k=(v.hsn||"")+"|"+v.rate;m[k]=m[k]||{hsn:v.hsn||"",desc:v.desc||"",rate:v.rate,qty:0,tx:0,i:0,c:0,s:0,cs:0};const x=m[k];x.qty+=+v.qty||0;x.tx+=+v.txval||0;x.i+=+v.iamt||0;x.c+=+v.camt||0;x.s+=+v.samt||0;x.cs+=+v.csamt||0;});return m;}
function openTable(k){
  curForce=k; renderTiles();
  const F=(id,val)=>{if($(id))$(id).value=val;};
  if(k==="AT"){$("adv_section").scrollIntoView({behavior:"smooth"});return;}
  if(k==="HSN"){$("hsn_section").scrollIntoView({behavior:"smooth"});return;}
  const preset={B2B:["INV",""],
    B2CL:["INV","Buyer GSTIN khaali rakhein, POS dusra rajya select karein. Value 1 lakh se zyada ho to portal isko B2CL maanta hai."],
    B2CS:["INV","Buyer GSTIN khaali rakhein. POS + Rate + Taxable Value bharein (consolidated entry)."],
    EXP:["EXP","Export type INV TYPE me select karein: EXP (bina payment) / SEZWP / SEZWOP. Port code JSON me manually add karein."],
    CDNR:["INV","Kind = CR (Credit) ya DR (Debit) select karein, buyer GSTIN bharein."],
    CDNUR:["INV","Kind = CR ya DR select karein, buyer GSTIN khaali rakhein."],
    NIL:["INV","Table 13: Nil-rated / Exempt / Non-GST amount bharein (neeche fields). Tax rate 0 rakhein."]}[k]||["INV",""];
  F("f_kind", preset[0]==="EXP"?"INV":preset[0]); F("f_invtyp", preset[0]==="EXP"?"EXP":"INV");
  if(k==="CDNR"||k==="CDNUR") F("f_kind","CR");
  const names={B2B:"Table 4A/4B/4C — B2B Invoices",B2CL:"Table 5A — B2CL Invoices",B2CS:"Table 5B — B2CS Invoices",EXP:"Table 6 — Export / SEZ",CDNR:"Table 7 — CDN-R Notes",CDNUR:"Table 8 — CDN-UR Notes",NIL:"Table 13 — Nil / Exempt / Non-GST"};
  $("form_title").textContent="2. Entry — "+(names[k]||k);
  $("form_hint").innerHTML="Is table me entry hogi: <b>"+k+"</b>. "+preset[1]+" &nbsp; <a href='#' onclick="curForce='';document.getElementById('form_title').textContent='2. Naya Invoice / Credit-Debit Note jodein';document.getElementById('form_hint').innerHTML='';renderTiles();return false;">Auto mode par wapas</a>";
  $("entry_section").scrollIntoView({behavior:"smooth"}); calcTax();
}
function renderInvoices(){
  const q=($("search").value||"").toLowerCase();
  const list=INVS.filter(v=>!q||JSON.stringify(v).toLowerCase().includes(q));
  const hm=hsnMap();
  $("hsn_body").innerHTML=Object.values(hm).map(x=>`<tr><td>${x.hsn}</td><td>${x.desc}</td><td>${x.rate}%</td><td>${x.qty}</td><td>${fmt(x.tx)}</td><td>${fmt(x.i)}</td><td>${fmt(x.c)}</td><td>${fmt(x.s)}</td><td>${fmt(x.cs)}</td></tr>`).join("")||'<tr><td colspan="9" style="text-align:center;color:#94a3b8">Koi invoice nahi hai</td></tr>';
  $("inv_body").innerHTML=list.map((v,i)=>{
    const val=(+v.txval||0)+(+v.iamt||0)+(+v.camt||0)+(+v.samt||0)+(+v.csamt||0);
    return `<tr><td>${i+1}</td><td><span class="badge">${tableOf(v,sellerState())}</span></td><td>${v.kind}</td><td>${v.inum||""}</td><td>${v.idate||""}</td><td>${v.buyer_name||"-"}</td><td>${v.buyer_gstin||"-"}</td><td>${v.pos||""}</td><td>${v.hsn||""}</td><td>${inr(v.txval)}</td><td>${inr(v.iamt)}</td><td>${inr(v.camt)}</td><td>${inr(v.samt)}</td><td>${inr(v.csamt)}</td><td><b>${inr(val)}</b></td><td><button onclick="editInv(${v.id})">✏️</button> <button class="del" onclick="del(${v.id},'invoices')">🗑</button></td></tr>`;
  }).join("")||'<tr><td colspan="16" style="text-align:center;padding:20px">Koi invoice nahi mila — upar se pehla invoice jodein ya Sample CSV import karein.</td></tr>';
}
async function saveProfile(){
  PROFILE={gstin:$("p_gstin").value.trim().toUpperCase(),name:$("p_name").value,state_code:$("p_state").value,fy:$("p_fy").value,period:$("p_period").value};
  await jpost("/api/profile",PROFILE); alert("Profile save ho gaya ✓"); refresh();
}
async function saveInvoice(){
  const t=calcTaxData();
  if(!$("f_inum").value.trim()||!$("f_idate").value){alert("Invoice No aur Date zaroor daalein");return;}
  const d={id:$("f_id").value||null,kind:$("f_kind").value,inum:$("f_inum").value.trim(),idate:$("f_idate").value,
    buyer_gstin:$("f_gstin").value.trim().toUpperCase(),buyer_name:$("f_buyer").value,pos:$("f_pos").value,
    inv_typ:$("f_invtyp").value,rchrg:$("f_rchrg").value,hsn:$("f_hsn").value,qty:parseFloat($("f_qty").value||1),
    uqc:"NOS",txval:t.tx,rate:t.rate,iamt:t.iamt,camt:t.camt,samt:t.samt,csamt:t.cess,
    nilamt:parseFloat($("f_nilamt").value||0),exptamt:parseFloat($("f_exptamt").value||0),ngsamt:0,other:$("f_other").value,exp_typ:(curForce||($("f_invtyp").value==="EXP"?"EXP":""))};
  const r=await jpost("/api/invoices",d); if(r.error){alert(r.error);return;}
  resetForm(); refresh();
}
function editInv(id){
  const v=INVS.find(x=>x.id===id); if(!v)return;
  $("f_id").value=v.id;$("f_kind").value=v.kind;$("f_inum").value=v.inum||"";$("f_idate").value=v.idate||"";
  $("f_gstin").value=v.buyer_gstin||"";$("f_buyer").value=v.buyer_name||"";$("f_pos").value=v.pos||sellerState();
  $("f_invtyp").value=v.inv_typ||"R";$("f_rchrg").value=v.rchrg||"N";$("f_hsn").value=v.hsn||"";$("f_qty").value=v.qty||1;
  $("f_other").value=v.other||"";$("f_txval").value=v.txval;$("f_rate").value=String(v.rate??18);$("f_csamt").value=v.csamt||0;
  $("f_nilamt").value=v.nilamt||0;$("f_exptamt").value=v.exptamt||0; calcTax(); window.scrollTo({top:600,behavior:"smooth"});
}
function resetForm(){curForce="";const ft=$("form_title");if(ft)ft.textContent="2. Naya Invoice / Credit-Debit Note jodein";const fh=$("form_hint");if(fh)fh.innerHTML="";["f_id","f_inum","f_gstin","f_buyer","f_hsn","f_other","f_txval"].forEach(i=>$(i).value="");$("f_qty").value=1;$("f_csamt").value=0;$("f_nilamt").value=0;$("f_exptamt").value=0;calcTax();}
async function del(id,table){if(confirm("Pakka delete karein?")){await jpost("/api/delete",{id,table});refresh();}}
async function saveAdvance(){
  const amt=parseFloat($("a_amount").value||0),rate=parseFloat($("a_rate").value||0),pos=$("a_pos").value;
  const tax=Math.round(amt*rate)/100; const inter=pos!==sellerState();
  const d={typ:$("a_typ").value,pos,rate,amount:amt,iamt:inter?tax:0,camt:inter?0:Math.round(tax/2*100)/100,samt:inter?0:Math.round((tax-Math.round(tax/2*100)/100)*100)/100,csamt:0};
  await jpost("/api/advances",d); refresh();
}
async function importCSV(inp){
  const f=inp.files[0]; if(!f)return;
  const r=await jpost("/api/import",{csv:await f.text()});
  alert(r.imported!==undefined?`${r.imported} rows import ho gayi ✓`:(r.error||"Error")); inp.value=""; refresh();
}
function downloadSample(){
  const csv="kind,inum,idate,buyer_gstin,buyer_name,pos,inv_typ,hsn,qty,txval,rate,cess,other\nINV,INV-001,2025-12-05,29ABCDE1234F1Z5,baid Party,29,R,9983,1,10000,18,0,Consulting services\nINV,INV-002,2025-12-06,,Walk-in Customer,27,R,9983,1,5000,18,0,Services\nCN,CN-001,2025-12-07,29ABCDE1234F1Z5,baid Party,29,R,9983,1,1000,18,0,Return";
  const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));a.download="sample_invoices.csv";a.click();
}
async function validateNow(){
  const r=await jget("/api/validate"); const e=$("errors");
  if(r.errors.length){e.className="errors";e.textContent="❌ Yeh galtiyan theek karein:\n• "+r.errors.join("\n• ");}
  else{e.className="errors ok";e.textContent="✅ Validation passed — koi galti nahi mili. JSON download karke portal par upload karein.";}
}
async function previewJSON(){const d=await jget("/api/gstr1");$("json_preview").style.display="block";$("json_preview").textContent=JSON.stringify(d,null,2);}
async function genJSON(){
  await saveProfileQuiet();
  const v=await jget("/api/validate");
  if(v.errors.length && !confirm("Validation mein "+v.errors.length+" galtiyan hain:\n"+v.errors.join("\n")+"\n\nPhir bhi JSON download karein?")) return;
  const d=await jget("/api/gstr1");
  const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(d,null,2)],{type:"application/json"}));
  a.download=`GSTR1_${d.fp||"period"}.json`;a.click();
}
async function saveProfileQuiet(){PROFILE={gstin:$("p_gstin").value.trim().toUpperCase(),name:$("p_name").value,state_code:$("p_state").value,fy:$("p_fy").value,period:$("p_period").value};await jpost("/api/profile",PROFILE);}
load();

async function checkUpdate(){
  const m=$("upd_msg"); m.textContent="Check ho raha hai...";
  try{
    const info=await jget("/api/update-check");
    if(!info.configured){m.textContent="Update server abhi set nahi hua.";return;}
    if(info.error){m.textContent="Update server se connect nahi hua: "+info.error;return;}
    const need=UPDATE_LIST.filter(f=>info.files && info.files[f] && info.local && info.local[f]!==info.files[f]);
    if(!need.length){m.textContent="✅ Aap latest version par hain (v"+(info.version||"?")+")";return;}
    m.textContent="Naya update mil gaya (v"+info.version+") — install ho raha hai...";
    const r=await jpost("/api/update",{});
    m.textContent=r.ok?("✅ "+r.msg):("❌ "+(r.error||"update fail"));
    alert(m.textContent);
  }catch(e){m.textContent="Error: "+e.message;}
}
const UPDATE_LIST=["server.py","static/index.html","static/app.js","static/style.css"];
