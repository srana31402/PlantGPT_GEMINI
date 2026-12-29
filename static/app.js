"use strict";
const $=id=>document.getElementById(id);
let data=[],last=null,questions=[],turn=0;
const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
async function api(path,options={}){const r=await fetch("/api/"+path,options);let value;try{value=await r.json()}catch{throw Error("Unexpected server response.")}if(!r.ok){throw Error(typeof value.detail==="string"?value.detail:JSON.stringify(value.detail))}return value}
const post=(path,body)=>api(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
function notice(text="",error=false){$("notice").textContent=text;$("notice").className=error?"error":""}
function table(target,cols,rows){const el=$(target);el.replaceChildren();if(!rows.length){el.append(node("p","No records yet.","muted"));return}const wrap=node("div",undefined,"scroll"),t=node("table"),head=node("thead"),tr=node("tr");cols.forEach(c=>tr.append(node("th",c[1])));head.append(tr);t.append(head);const tb=node("tbody");rows.forEach(row=>{const r=node("tr");cols.forEach(c=>r.append(node("td",String(typeof c[0]==="function"?c[0](row):row[c[0]]??""))));tb.append(r)});t.append(tb);wrap.append(t);el.append(wrap)}
function selectors(){for(const [role,id] of [["train","trainSelect"],["test","testSelect"]]){const el=$(id),prev=el.value;el.replaceChildren(new Option("Choose dataset",""));data.filter(d=>d.role===role).forEach(d=>el.append(new Option(d.name+" · "+d.rows+" rows",d.id)));if([...el.options].some(o=>o.value===prev))el.value=prev;}common()}
function common(){const a=data.find(d=>String(d.id)===$("trainSelect").value),b=data.find(d=>String(d.id)===$("testSelect").value);const shared=a&&b?a.columns.filter(c=>b.columns.includes(c)):[];$("commonColumns").textContent=shared.length?"Shared columns: "+shared.join(", "):"Select both datasets to see shared columns."}
async function refresh(){const [health,docs,ds,logs,reviews]=await Promise.all(["health","documents","datasets","logs","feedback"].map(p=>api(p)));$("health").textContent=health.gemini_enabled?"Gemini configured · "+health.model:"Local retrieval mode";$("docCount").textContent=docs.length;$("dataCount").textContent=ds.length;$("logCount").textContent=logs.length;data=ds;table("docs",[["name","File"],["chunks","Pages / passages"],[d=>d.index_version===1?"Re-upload to preserve pages":"Indexed","Index"],["created","Indexed date"]],docs);const dsSelect=$("docSelect"),oldSel=dsSelect.value;dsSelect.replaceChildren(new Option("All indexed documents",""));docs.forEach(d=>dsSelect.append(new Option(d.name,d.id)));if([...dsSelect.options].some(o=>o.value===oldSel))dsSelect.value=oldSel;table("datasets",[["name","File"],["role","Purpose"],["rows","Rows"]],ds);selectors();table("logRows",[["created","UTC time"],["operator","Operator"],["shift","Shift"],["equipment","Equipment"],["observation","Observation"],["status","Status"]],logs);table("reviews",[["created","UTC time"],["question","Question"],["verdict","Review"],["note","Notes"],["answer","Answer"]],reviews)}
function task(form,fn){form.addEventListener("submit",async e=>{e.preventDefault();const btn=form.querySelector("button");btn.disabled=true;notice();try{await fn(new FormData(form))}catch(err){notice(err.message,true)}finally{btn.disabled=false}})}
document.querySelectorAll("nav button").forEach(b=>b.addEventListener("click",()=>{document.querySelectorAll("nav button").forEach(x=>x.classList.toggle("active",x===b));document.querySelectorAll(".page").forEach(s=>s.hidden=s.id!==b.dataset.tab);$("title").textContent=b.textContent;notice()}));
$("demo").addEventListener("click",async()=>{try{await post("demo",{});await refresh();notice("Synthetic demo loaded. Try the knowledge and analysis tabs.")}catch(e){notice(e.message,true)}});
task($("upload"),async f=>{let result=await api("upload",{method:"POST",body:f});notice(result.reindexed?"Document re-indexed with complete pages.":result.duplicate?"File already exists.":"Upload complete.");await refresh();$("upload").reset()});
function renderAnswer(text,container,id){
  const bits=text.split(/(\[S\d+\])/g);
  bits.forEach(bit=>{if(/^\[S\d+\]$/.test(bit)){const link=node("a",bit,"citation");link.href="#turn"+id+"-"+bit.slice(1,-1);container.append(link)}else container.append(document.createTextNode(bit))});
}
$("newChat").addEventListener("click",()=>{questions=[];last=null;$("chatHistory").replaceChildren();$("answerPanel").hidden=true;notice("New conversation started.")});
task($("ask"),async f=>{
  const q=String(f.get("question")).trim();if(q.length<3)throw Error("Enter a question.");
  $("newChat").disabled=true;$("asking").textContent="Retrieving documents and preparing your answer…";
  const id=++turn,history=$("chatHistory"),user=node("div",undefined,"chat-user");
  user.append(node("div","You","chat-label"),node("p",q));history.append(user);
  try{
    const scope=f.get("document_id");
    const v=await post("ask",{question:q,use_gemini:f.has("use_gemini"),approved_data:f.has("approved_data"),history:questions.slice(-4),document_id:scope?Number(scope):null});
    questions.push(q);last={question:q,answer:v.answer};
    const reply=node("article",undefined,"chat-reply");
    reply.append(node("div","PlantLog-GPT · "+v.mode,"chat-label"));
    if(v.warning)reply.append(node("p",v.warning,"warn"));
    const text=node("div",undefined,"answer");renderAnswer(v.answer,text,id);reply.append(text);
    if(v.sources.length){
      reply.append(node("h3","Source references"));
      v.sources.forEach(src=>{
        const box=node("details",undefined,"source");box.id="turn"+id+"-"+src.ref;
        box.append(node("summary","["+src.ref+"] "+src.name+" · "+src.location+" · "+src.kind));
        if(src.pdf_url){const link=node("a","Open original PDF at this page","pdf-link");link.href=src.pdf_url;link.target="_blank";link.rel="noopener noreferrer";box.append(link)}
        box.append(node("div",src.text,"page-extract"));reply.append(box)
      })
    }
    const copy=node("button","Copy full answer");copy.type="button";copy.addEventListener("click",async()=>{try{await navigator.clipboard.writeText(v.answer);copy.textContent="Copied"}catch{notice("Clipboard unavailable; select and copy the answer manually.",true)}});reply.append(copy);history.append(reply);
    $("answerPanel").hidden=false;$("mode").textContent=v.mode;$("feedback").reset();$("ask").elements.question.value="";
  }catch(err){history.append(node("p",err.message,"warn"));throw err}finally{$("asking").textContent="";$("newChat").disabled=false}
});
document.addEventListener("click",e=>{const link=e.target.closest("a.citation");if(link){const target=document.getElementById(link.hash.slice(1));if(target){e.preventDefault();target.open=true;target.scrollIntoView({behavior:"smooth",block:"start"});}}});
task($("feedback"),async f=>{if(!last)throw Error("Ask a question first.");await post("feedback",{...last,verdict:f.get("verdict"),note:f.get("note")});notice("Review saved.");await refresh()});
task($("logForm"),async f=>{await post("logs",Object.fromEntries(f));notice("Log entry saved.");$("logForm").reset();await refresh()});
["trainSelect","testSelect"].forEach(id=>$(id).addEventListener("change",common));
task($("analyze"),async f=>{$("results").hidden=true;const r=await post("analyze",{train_id:Number(f.get("train_id")),test_id:Number(f.get("test_id")),features:f.get("features").split(",").map(x=>x.trim()).filter(Boolean),label:f.get("label").trim()||null,contamination:Number(f.get("contamination"))});$("results").hidden=false;$("resultSummary").textContent=r.review_count+" / "+r.test_rows+" test rows flagged for review. "+r.note;const bar=node("div",undefined,"bar"),fill=node("span");fill.style.width=(100*r.review_count/r.test_rows)+"%";bar.append(fill);$("chart").replaceChildren(bar);$("metrics").replaceChildren();if(r.metrics){const m=r.metrics.report;$("metrics").append(node("p","Evaluated: "+r.metrics.evaluated_rows+" · excluded labels: "+r.metrics.excluded_rows+" · accuracy: "+m.accuracy.toFixed(3)+" · macro F1: "+m["macro avg"]["f1-score"].toFixed(3)+" · confusion matrix [normal,fault]: "+JSON.stringify(r.metrics.confusion_matrix)))}table("rows",[["row","CSV row"],["flag","Flag"],["score","Score"],["missing","Missing values"],[x=>x.deviations.map(d=>d.sensor+": "+d.deviation+" SD").join("; "),"Largest deviations"]],r.rows.slice(0,500));if(r.rows.length>500)$("rows").prepend(node("p","Showing first 500 rows.","muted"))});
refresh().catch(e=>notice(e.message,true));
