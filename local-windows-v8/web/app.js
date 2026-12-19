const $=id=>document.getElementById(id);
let latestJobs=[], previewRows=[], previewRules=[], previewRuleEdit=-1;
const selectedPreviewIndices=new Set();
let sortState={key:"id",dir:"desc"};
let liveTimer=null;
const selectedJobIds=new Set();
async function api(path,data){
  const r=await fetch(path,data?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)}:{});
  const j=await r.json(); if(!r.ok) throw Error(j.error||"Request failed"); return j;
}
function msg(s,bad=false){$("message").textContent=s;$("message").style.color=bad?"#ff8888":"#42d6a4";}
function esc(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function duration(v){if(v==null)return "—";let n=Math.max(0,Math.floor(v));return [Math.floor(n/3600),Math.floor(n%3600/60),n%60].map(x=>String(x).padStart(2,"0")).join(":");}
function filteredJobs(){
  const q=$("search").value.trim().toLowerCase(), status=$("status-filter").value;
  const projectId=Number($("project")?.value||1);
  const rows=latestJobs.filter(j=>(Number(j.project_id||1)===projectId)&&(!status||j.status===status)&&(!q||[j.title,j.url,j.error,j.status].join(" ").toLowerCase().includes(q)));
  const key=sortState.key, dir=sortState.dir==="asc"?1:-1;
  return rows.sort((a,b)=>{
    let av=a[key]??"", bv=b[key]??"";
    if(["id","progress","retry_count","created","updated"].includes(key)){av=Number(av)||0;bv=Number(bv)||0;}
    else {av=String(av).toLocaleLowerCase();bv=String(bv).toLocaleLowerCase();}
    return av<bv?-dir:av>bv?dir:0;
  });
}
function renderJobs(){
  const rows=filteredJobs();
  $("jobs").innerHTML=rows.length?rows.map(j=>`<tr>
    <td><input class="job-select" type="checkbox" data-id="${j.id}" ${selectedJobIds.has(Number(j.id))?"checked":""}></td><td>${j.id}</td><td title="${esc(j.url)}"><b>${esc(j.title||"Untitled / resolving…")}</b><div class="url">${esc(j.url)}</div></td>
    <td><span class="status ${esc(j.status)}">${esc(j.status)}</span></td>
    <td><div class="bar"><span style="width:${Math.max(0,Math.min(100,j.progress))}%"></span></div><small>${Number(j.progress).toFixed(1)}%</small></td>
    <td>${esc(j.speed||"—")}<div class="url">${esc(j.eta||"")}</div></td><td>${esc(j.error)}</td>
    <td><div class="row-actions">${j.status==="browser_required"?`<button onclick="act('open_browser',${j.id})">Open in Chrome</button><button class="primary" onclick="act('retry_browser',${j.id})">Retry with Chrome session</button>`:""}${j.status==="failed"?`<button onclick="act('retry',${j.id})">Retry</button>`:""}${["queued","downloading"].includes(j.status)?`<button onclick="act('pause',${j.id})">Pause</button>`:""}${j.status==="paused"?`<button onclick="act('resume',${j.id})">Resume</button>`:""}<button onclick="act('cancel',${j.id})">Stop</button><button onclick="act('delete',${j.id})">Delete</button></div></td>
  </tr>`).join(""):'<tr><td colspan="8" class="empty">No matching downloads.</td></tr>';
}
async function refresh(){
  try{
    const d=await api("/api/status"); latestJobs=d.jobs;
    for(const k of ["queued","retrying","downloading","completed","failed"])$(k).textContent=d.counts[k]||0;
    $("output").value=d.settings.output; $("workers").value=d.settings.workers; if($("proxy")&&!$("proxy").dataset.loaded){$("proxy").value=d.settings.proxy||"";$("proxy").dataset.loaded="1";}
    const projectEl=$("project"), currentProject=projectEl.value;
    projectEl.innerHTML=(d.projects||[]).map(p=>`<option value="${p.id}">${esc(p.name)}</option>`).join("");
    if([...projectEl.options].some(o=>o.value===currentProject))projectEl.value=currentProject;
    $("schedule-list").innerHTML=(d.schedules||[]).length?(d.schedules||[]).map(x=>`<div class="schedule-item"><b>Batch #${x.id}</b><span>${new Date(x.run_at*1000).toLocaleString()}</span><span class="status ${esc(x.status)}">${esc(x.status)}</span></div>`).join(""):"No scheduled batches.";
    renderJobs();
    document.querySelectorAll(".job-select").forEach(el=>el.onchange=()=>{const id=Number(el.dataset.id);el.checked?selectedJobIds.add(id):selectedJobIds.delete(id);});
    const master=$("select-visible"); if(master){const checks=[...document.querySelectorAll(".job-select")];master.checked=checks.length>0&&checks.every(x=>x.checked);master.onchange=()=>checks.forEach(x=>{x.checked=master.checked;const id=Number(x.dataset.id);master.checked?selectedJobIds.add(id):selectedJobIds.delete(id);});}
  }catch(e){msg(e.message,true);}
}
async function act(action,id){try{await api("/api/action",{action,id});await refresh();}catch(e){msg(e.message,true);}}
function bytesLabel(v){const n=Number(v);if(!Number.isFinite(n)||n<=0)return "—";const u=["B","KB","MB","GB"];let x=n,i=0;while(x>=1024&&i<u.length-1){x/=1024;i++;}return `${x.toFixed(i?2:0)} ${u[i]} (${n.toLocaleString()} bytes)`;}
function dateLabel(v){const s=String(v||"");if(/^\d{8}$/.test(s))return `${s.slice(0,4)}-${s.slice(4,6)}-${s.slice(6,8)}`;return s;}
function numericValue(r,k){const aliases={duration_seconds:"duration",views:"view_count",likes:"like_count",comments:"comment_count"};const v=r[k]??r[aliases[k]||""];return v==null||v===""?null:Number(v);}
function filteredPreviewRows(){
  const q=($("preview-search")?.value||"").trim().toLowerCase();
  const avail=$("preview-availability")?.value||"",platform=$("preview-platform")?.value||"",ext=$("preview-extension")?.value||"",res=$("preview-resolution")?.value||"";
  const from=$("preview-from")?.value||"",to=$("preview-to")?.value||"",selection=$("preview-selection")?.value||"";
  const urlNeedle=( $("preview-url-filter")?.value||"" ).trim().toLowerCase(), urlMode=$("preview-url-mode")?.value||"contains";
  const filtered=previewRows.map((r,i)=>({...r,__index:i})).filter(r=>{
    const hay=[r.title,r.url,r.uploader,r.platform,r.description,r.post_text,r.ocr_text,r.cta_text,(r.tags||[]).join(" "),(r.categories||[]).join(" ")].join(" ").toLowerCase();
    if(q&&!hay.includes(q))return false;
    const urlText=String(r.url||"").toLowerCase();
    if(urlNeedle&&(urlMode==="contains"?!urlText.includes(urlNeedle):urlText.includes(urlNeedle)))return false;
    if(avail==="available"&&!r.available||avail==="unavailable"&&r.available)return false;
    const isSelected=selectedPreviewIndices.has(r.__index);
    if(selection==="selected"&&!isSelected||selection==="unselected"&&isSelected)return false;
    if(platform&&r.platform!==platform)return false;
    if(ext&&!((r.available_extensions||[r.ext||r.file_extension]).includes(ext)))return false;
    if(res&&(r.resolution||"")!==res)return false;
    const date=dateLabel(r.upload_date||"");
    if((from||to)&&!date)return false;
    if(from&&date<from.replaceAll("-",""))return false;
    if(to&&date>to.replaceAll("-",""))return false;
    if(previewRules.length){
      const results=previewRules.map(rule=>{const actual=numericValue(r,rule.field);if(actual===null||!Number.isFinite(actual))return false;
        return rule.op===">"?actual>rule.value:rule.op===">="?actual>=rule.value:rule.op==="="?actual===rule.value:rule.op==="<"?actual<rule.value:actual<=rule.value;});
      if($("preview-logic").value==="OR"?!results.some(Boolean):!results.every(Boolean))return false;
    }
    return true;
  });
  const sort=$("preview-sort")?.value||"default";
  if(sort==="selected_first"||sort==="unselected_first"){filtered.sort((a,b)=>{const sa=selectedPreviewIndices.has(a.__index),sb=selectedPreviewIndices.has(b.__index);return sort==="selected_first"?(Number(sb)-Number(sa)):(Number(sa)-Number(sb));});}
  const numericSort={duration_desc:["duration_seconds",-1],duration_asc:["duration_seconds",1],views_desc:["views",-1],likes_desc:["likes",-1],filesize_desc:["filesize",-1],resolution_desc:["height",-1]};
  if(numericSort[sort]){const [field,dir]=numericSort[sort];filtered.sort((a,b)=>((numericValue(a,field)??-1)-(numericValue(b,field)??-1))*dir);}
  else if(sort==="title_asc")filtered.sort((a,b)=>String(a.title||"").localeCompare(String(b.title||"")));
  return filtered;
}
function populatePreviewFilters(){
  const fill=(id,values,label)=>{const el=$(id),old=el.value;el.innerHTML=`<option value="">${label}</option>`+[...new Set(values.filter(Boolean))].sort().map(v=>`<option value="${esc(v)}">${esc(v)}</option>`).join("");if([...el.options].some(o=>o.value===old))el.value=old;};
  fill("preview-platform",previewRows.map(r=>r.platform),"All platforms");
  fill("preview-extension",previewRows.flatMap(r=>r.available_extensions||[r.ext||r.file_extension]),"All extensions");
  fill("preview-resolution",previewRows.map(r=>r.resolution),"All resolutions");
}
function drawPreviews(){
  $("preview-area").classList.remove("hidden");
  const view=$("preview-view")?.value||"detail";const size=Number($("thumb-size")?.value||132);
  $("preview-list").className=`preview-list view-${view}`;$("preview-list").style.setProperty("--thumb-size",`${size}px`);$("thumb-size-label").textContent=`${size} px`;
  populatePreviewFilters();
  const rows=filteredPreviewRows();
  $("preview-count").textContent=`Showing ${rows.length} of ${previewRows.length} inspected · ${previewRows.filter(r=>r.available).length} available`;
  $("preview-rule-list").innerHTML=previewRules.map((r,i)=>`<span class="rule-chip">${esc(r.field.replaceAll("_"," "))} ${esc(r.op)} ${Number(r.value).toLocaleString()} <button type="button" data-preview-edit="${i}">Edit</button><button type="button" data-preview-remove="${i}">×</button></span>`).join("");
  $("preview-list").innerHTML=rows.map(r=>{const i=r.__index;const formats=(r.formats||[]).slice(0,8);
    const detailRows=[["Content type",r.inspect_type||"video"],["Image URL",r.image_url],["OCR text",r.ocr_text],["OCR status",r.ocr_status],["Post text",r.post_text],["Ad / CTA text",r.cta_text],["Site name",r.site_name],["OpenGraph type",r.og_type],["Canonical URL",r.canonical_url],["Platform / extractor",`${r.platform||"—"} / ${r.extractor||"—"}`],["Video ID",r.id],["Creator",r.uploader],["Creator ID",r.uploader_id],["Creator URL",r.uploader_url],["Published",dateLabel(r.upload_date)],["Views / likes / comments",`${r.views??"—"} / ${r.likes??"—"} / ${r.comments??"—"}`],["Duration",`${duration(r.duration)} (${r.duration??"—"} sec)`],["Resolution",r.resolution],["Dimensions",`${r.width||"—"} × ${r.height||"—"}`],["Aspect ratio",r.aspect_ratio],["Frame rate",r.fps?`${r.fps} FPS`:"—"],["File extension",r.file_extension||r.ext],["Format ID / note",`${r.format_id||"—"} / ${r.format_note||"—"}`],["Video / audio codec",`${r.vcodec||"—"} / ${r.acodec||"—"}`],["Protocol",r.protocol],["Dynamic range",r.dynamic_range],["File size",bytesLabel(r.filesize||r.filesize_approx)],["Audio channels",r.audio_channels],["Available extensions",(r.available_extensions||[]).join(", ")],["Format count",r.format_count],["Availability / live",`${r.availability||"—"} / ${r.live_status||"—"}`],["Language",r.language],["Age limit",r.age_limit],["Tags",(r.tags||[]).join(", ")],["Categories",(r.categories||[]).join(", ")],["Webpage URL",r.webpage_url]];
    return `<article class="preview-card">
      <input class="preview-check" type="checkbox" data-index="${i}" ${selectedPreviewIndices.has(i)?"checked":""} ${r.available?"":"disabled"}>
      ${r.thumbnail?`<img src="${esc(r.thumbnail)}" alt="">`:`<div class="thumb-placeholder">?</div>`}
      <div class="preview-info"><b>${esc(r.title||"Untitled")}</b><div class="muted">${esc(r.inspect_type||"video")} · ${esc(r.platform||"")} · ${esc(r.uploader||"")} · ${duration(r.duration)} · ${esc(r.file_extension||r.ext||"")}</div><div class="inspection-metrics"><span>👁 Views: <b>${r.views==null?"—":Number(r.views).toLocaleString()}</b></span><span>♥ Likes: <b>${r.likes==null?"—":Number(r.likes).toLocaleString()}</b></span><span>💬 Comments: <b>${r.comments==null?"—":Number(r.comments).toLocaleString()}</b></span></div>
        <div class="url">${esc(r.url)}</div>${r.available?"":`<div class="error-text">${esc(r.error||"Unavailable")}</div>`}
        <details class="inspection-details"><summary>Full metadata (${detailRows.filter(x=>x[1]!==undefined&&x[1]!==null&&x[1]!=="").length} fields) · ${formats.length} format rows</summary>
          <div class="metadata-grid">${detailRows.filter(x=>x[1]!==undefined&&x[1]!==null&&x[1]!=="").map(x=>`<div><b>${esc(x[0])}</b><span>${esc(x[1])}</span></div>`).join("")}</div>
          ${r.description?`<p class="description">${esc(r.description)}</p>`:""}${r.post_text?`<p class="description"><b>Extracted page text:</b> ${esc(r.post_text)}</p>`:""}${r.ocr_text?`<p class="description"><b>OCR:</b> ${esc(r.ocr_text)}</p>`:""}${r.ocr_status?`<p class="muted">${esc(r.ocr_status)}</p>`:""}
          ${formats.length?`<div class="format-table-wrap"><table class="format-table"><thead><tr><th>Format ID</th><th>Type</th><th>Ext</th><th>Resolution</th><th>FPS</th><th>Size</th><th>V codec</th><th>A codec</th><th>Protocol</th></tr></thead><tbody>${formats.map(f=>`<tr><td>${esc(f.format_id)}</td><td>${esc(f.format_type)}</td><td>${esc(f.ext)}</td><td>${esc(f.resolution)}</td><td>${esc(f.fps||"")}</td><td>${esc(bytesLabel(f.filesize))}</td><td>${esc(f.vcodec)}</td><td>${esc(f.acodec)}</td><td>${esc(f.protocol)}</td></tr>`).join("")}</tbody></table></div>`:""}
        </details>
      </div><span class="status ${r.available?"completed":"failed"}">${r.available?"Available":"Unavailable"}</span>
      <div class="preview-actions">
        <button type="button" data-action="preview" data-index="${i}">▣ Quick preview</button>
        ${r.preview_media_url?`<button type="button" class="quick-play" data-action="play" data-index="${i}">▶ Play video</button>`:`<button type="button" data-action="play" data-index="${i}">▶ Play / open source</button>`}
        <button type="button" data-action="open" data-index="${i}">↗ Open URL</button>
        <button type="button" data-action="copy" data-index="${i}">Copy URL</button>
        <button type="button" data-action="copy-details" data-index="${i}">Copy details</button>
        ${r.available?`<button class="quick-download" data-quick-index="${i}">⬇ Quick download</button>`:`<button type="button" data-action="retry-inspect" data-index="${i}">↻ Re-inspect</button>`}
      </div>
    </article>`;
  }).join("")||'<div class="empty">No inspection results match these filters.</div>';
}
$("preview").onclick=async()=>{
  const urls=[...new Set($("urls").value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean))];
  if(!urls.length){msg("Paste URLs first.",true);return;}
  const chunkSize=Number($("inspection-chunk-size")?.value||20);
  previewRows=[];selectedPreviewIndices.clear();drawPreviews();
  $("preview").disabled=true;
  const progress=$("inspection-progress");
  try{
    for(let start=0;start<urls.length;start+=chunkSize){
      const chunk=urls.slice(start,start+chunkSize), batchNo=Math.floor(start/chunkSize)+1,totalBatches=Math.ceil(urls.length/chunkSize);
      progress.textContent=`Inspecting batch ${batchNo}/${totalBatches} · ${Math.min(start+chunk.length,urls.length)}/${urls.length} submitted`;
      msg(`Inspecting batch ${batchNo}/${totalBatches} (${chunk.length} URLs). Results appear as each batch finishes.`);
      try{const d=await api("/api/preview",{urls:chunk,enable_ocr:$("enable-ocr").checked});previewRows.push(...(d.results||[]));}
      catch(err){previewRows.push(...chunk.map(url=>({url,available:false,inspect_type:"unknown",title:"Inspection failed",error:err.message})));}
      drawPreviews();
      progress.textContent=`${previewRows.length}/${urls.length} inspected · ${previewRows.filter(x=>x.available).length} available · ${previewRows.filter(x=>!x.available).length} unavailable`;
    }
    const ok=previewRows.filter(x=>x.available).length;msg(`Inspection complete: ${ok} available, ${previewRows.length-ok} unavailable.`);
  }catch(e){msg(e.message,true);}finally{$("preview").disabled=false;}
};
$("select-all").onclick=()=>{filteredPreviewRows().forEach(r=>{if(r.available)selectedPreviewIndices.add(r.__index);});drawPreviews();};
$("unselect-all").onclick=()=>{filteredPreviewRows().forEach(r=>selectedPreviewIndices.delete(r.__index));drawPreviews();};
$("preview-list").addEventListener("change",e=>{if(e.target.matches(".preview-check")){const i=Number(e.target.dataset.index);if(e.target.checked)selectedPreviewIndices.add(i);else selectedPreviewIndices.delete(i);drawPreviews();}});
$("copy-selected").onclick=()=>{const urls=filteredPreviewRows().filter(r=>selectedPreviewIndices.has(r.__index)).map(r=>r.url);if(!urls.length){msg("No selected URLs in the current filtered results.",true);return;}navigator.clipboard.writeText(urls.join("\n")).then(()=>msg(`Copied ${urls.length} selected URL(s).`)).catch(()=>msg("Clipboard permission denied. Select and copy manually.",true));};
$("copy-unselected").onclick=()=>{const urls=filteredPreviewRows().filter(r=>!selectedPreviewIndices.has(r.__index)).map(r=>r.url);if(!urls.length){msg("No unselected URLs in the current filtered results.",true);return;}navigator.clipboard.writeText(urls.join("\n")).then(()=>msg(`Copied ${urls.length} unselected URL(s).`)).catch(()=>msg("Clipboard permission denied. Select and copy manually.",true));};
$("preview-view").addEventListener("change",drawPreviews);$("thumb-size").addEventListener("input",drawPreviews);$("preview-url-mode").addEventListener("change",drawPreviews);
$("preview-list").addEventListener("click",async e=>{
  const action=e.target.closest("[data-action]");
  if(action){const r=previewRows[Number(action.dataset.index)];if(!r)return;
    if(action.dataset.action==="open"){window.open(r.url,"_blank","noopener");return;}
    if(action.dataset.action==="copy"){copyInspectionText(r.url,"URL copied.");return;}
    if(action.dataset.action==="copy-details"){copyInspectionText([r.title||"Untitled",r.url,r.post_text||r.description||"",r.ocr_text||"",r.cta_text||""].filter(Boolean).join("\n\n"),"Inspection details copied.");return;}
    if(action.dataset.action==="preview"){showInspectionPreview(r,false);return;}
    if(action.dataset.action==="play"){showInspectionPreview(r,true);return;}
    if(action.dataset.action==="retry-inspect"){action.disabled=true;try{const d=await api("/api/preview",{urls:[r.url],enable_ocr:$("enable-ocr").checked});if(d.results?.[0])previewRows[Number(action.dataset.index)]=d.results[0];drawPreviews();msg("Inspection refreshed.");}catch(err){msg(err.message,true);}return;}
  }
  const b=e.target.closest("[data-quick-index]");if(!b)return;const r=previewRows[Number(b.dataset.quickIndex)];if(!r)return;b.disabled=true;b.textContent="Queueing…";try{const d=await api("/api/add",{urls:[r.url],mode:$("mode").value,quality:$("quality").value,project_id:Number($("project").value),subfolder:$("subfolder").value});msg(d.added?"URL added to download queue.":"URL already exists in this project.");await refresh();}catch(err){msg(err.message,true);}finally{b.disabled=false;b.textContent="⬇ Quick download";}
});
function copyInspectionText(value,success){if(!value){msg("Nothing to copy.",true);return;}navigator.clipboard.writeText(value).then(()=>msg(success)).catch(()=>msg("Clipboard permission denied. Use HTTPS/localhost or copy manually.",true));}
function showInspectionPreview(r,autoplay=false){
  const modal=$("inspection-modal"),body=$("inspection-modal-body");
  const media=r.image_url||r.thumbnail;
  const direct=r.preview_media_url||"";
  const video=direct?`<video id="inspection-video" class="inspection-preview-video" controls playsinline preload="metadata" ${autoplay?"autoplay":""} poster="${esc(media||"")}"><source src="${esc(direct)}" type="${r.preview_media_ext==="webm"?"video/webm":r.preview_media_ext==="ogg"?"video/ogg":"video/mp4"}">Your browser cannot play this stream.</video>`:"";
  body.innerHTML=`<h3>${esc(r.title||"Preview")}</h3>${video|| (media?`<img class="inspection-preview-image" src="${esc(media)}" alt="Preview">`:`<div class="preview-fallback">No direct playable media or preview image was supplied. Open the original page to play or view this content.</div>`)}${direct&&!r.preview_media_has_audio?`<p class="muted">This source supplied a video-only stream; audio may be unavailable in this in-app preview.</p>`:""}<p class="url">${esc(r.url)}</p><div class="preview-actions"><button id="modal-play-toggle" ${direct?"":"disabled"}>▶ Play</button><button id="modal-open-source">↗ Open original page</button><button id="modal-copy-source">Copy URL</button></div>`;
  modal.classList.remove("hidden");
  const player=$("inspection-video");
  if(player){$("modal-play-toggle").onclick=()=>{if(player.paused){player.play().catch(()=>msg("Playback was blocked or the stream is unsupported by this browser. Try Open original page.",true));}else player.pause();};player.addEventListener("play",()=>$("modal-play-toggle").textContent="❚❚ Pause");player.addEventListener("pause",()=>$("modal-play-toggle").textContent="▶ Play");player.addEventListener("error",()=>msg("This direct stream cannot be played in the browser. Try Open original page.",true));if(autoplay)player.play().catch(()=>msg("Autoplay was blocked. Press Play to start the video.",true));}
  $("modal-open-source").onclick=()=>window.open(r.url,"_blank","noopener");$("modal-copy-source").onclick=()=>copyInspectionText(r.url,"URL copied.");
}
$("inspection-modal-close").onclick=()=>$("inspection-modal").classList.add("hidden");$("inspection-modal").addEventListener("click",e=>{if(e.target.id==="inspection-modal")$("inspection-modal").classList.add("hidden");});
$("add-selected").onclick=async()=>{
  const selected=filteredPreviewRows().filter(r=>r.available&&selectedPreviewIndices.has(r.__index));
  if(!selected.length){msg("No available preview rows selected.",true);return;}
  try{const d=await api("/api/add",{urls:selected.map(x=>x.url),mode:$("mode").value,quality:$("quality").value,project_id:Number($("project").value),subfolder:$("subfolder").value});
    msg(`Queued ${d.added}; skipped ${d.duplicates||0} duplicates.`);if($("auto-clear").checked)$("urls").value="";await refresh();}
  catch(e){msg(e.message,true);}
};
$("add").onclick=async()=>{
  const urls=$("urls").value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
  try{const d=await api("/api/add",{urls,mode:$("mode").value,quality:$("quality").value,project_id:Number($("project").value),subfolder:$("subfolder").value});
    if($("auto-clear").checked)$("urls").value="";msg(`Added ${d.added} URL(s). Skipped ${d.duplicates||0} duplicates.`);await refresh();}
  catch(e){msg(e.message,true);}
};
$("file").onchange=async e=>{
  const f=e.target.files[0];if(!f)return;const text=await f.text();let lines=text.split(/\r?\n/);
  if(f.name.toLowerCase().endsWith(".csv"))lines=lines.flatMap(x=>x.split(",")).map(x=>x.trim().replace(/^"|"$/g,""));
  $("urls").value=[$("urls").value,...lines.filter(x=>/^https?:\/\//i.test(x))].filter(Boolean).join("\n");e.target.value="";
};
$("refresh").onclick=refresh;
$("clear").onclick=async()=>{try{await api("/api/action",{action:"clear_completed",id:0});await refresh();}catch(e){msg(e.message,true);}};
$("save").onclick=async()=>{try{await api("/api/settings",{output:$("output").value,workers:Number($("workers").value)});msg("Settings saved.");}catch(e){msg(e.message,true);}};
$("search").oninput=renderJobs; $("status-filter").onchange=renderJobs; $("project").onchange=renderJobs;
$("export").onclick=()=>{
  const cols=["id","title","url","status","progress","speed","eta","filename","error","retry_count","browser_retry","created","updated"];
  const csv=[cols.join(","),...latestJobs.map(j=>cols.map(k=>`"${String(j[k]??"").replace(/"/g,'""')}"`).join(","))].join("\r\n");
  const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));a.download="video-download-report.csv";a.click();URL.revokeObjectURL(a.href);
};

async function bulkRetry(action){try{const d=await api("/api/action",{action,id:0});msg(`Queued ${d.retried} job(s) for retry.`);await refresh();}catch(e){msg(e.message,true);}}
$("retry-selected").onclick=async()=>{try{if(!selectedJobIds.size){msg("Select one or more rows first.",true);return;}const d=await api("/api/action",{action:"retry_selected",ids:[...selectedJobIds]});msg(`Queued ${d.retried} selected job(s) for retry.`);selectedJobIds.clear();await refresh();}catch(e){msg(e.message,true);}};
$("retry-failed").onclick=()=>bulkRetry("retry_failed");
$("retry-incomplete").onclick=()=>bulkRetry("retry_incomplete");
function downloadText(name,content){const a=document.createElement("a");const u=URL.createObjectURL(new Blob([content],{type:"text/plain;charset=utf-8"}));a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
function exportJobsTxt(rows,name){
  const sections=[`UNIVERSAL BULK VIDEO DOWNLOADER REPORT`,`Generated: ${new Date().toLocaleString()}`,`Jobs exported: ${rows.length}`,"=".repeat(72)];
  for(const j of rows){sections.push(`ID: ${j.id}`,`Status: ${j.status}`,`Title: ${j.title||""}`,`URL: ${j.url||""}`,`Progress: ${Number(j.progress||0).toFixed(1)}%`,`Filename: ${j.filename||""}`,`File path: ${j.filename||""}`,`Retries: ${j.retry_count||0}`,`Browser session used: ${j.browser_retry?"Yes":"No"}`,`Created: ${j.created||""}`,`Updated: ${j.updated||""}`,`Error: ${j.error||"None"}`,"-".repeat(72));}
  downloadText(name,sections.join("\r\n"));
}
$("export-txt").onclick=()=>exportJobsTxt(filteredJobs(),"video-download-report.txt");
$("export-failed-txt").onclick=()=>exportJobsTxt(latestJobs.filter(j=>j.status==="failed"),"failed-downloads.txt");
$("export-completed-txt").onclick=()=>exportJobsTxt(latestJobs.filter(j=>j.status==="completed"),"completed-downloads.txt");

["preview-search","preview-url-filter","preview-url-mode","preview-availability","preview-platform","preview-extension","preview-resolution","preview-sort","preview-selection","preview-from","preview-to","preview-logic"].forEach(id=>$(id).addEventListener("input",drawPreviews));
$("add-preview-rule").onclick=()=>{const field=$("preview-metric").value,op=$("preview-op").value,value=Number($("preview-value").value);if(!Number.isFinite(value)||value<0){msg("Enter a valid non-negative numeric filter.",true);return;}const rule={field,op,value};if(previewRuleEdit>=0){previewRules[previewRuleEdit]=rule;previewRuleEdit=-1;$("add-preview-rule").textContent="Add numeric filter";}else previewRules.push(rule);$("preview-value").value="";drawPreviews();};
$("preview-value").addEventListener("keydown",e=>{if(e.key==="Enter")$("add-preview-rule").click();});
$("clear-preview-rules").onclick=()=>{previewRules=[];previewRuleEdit=-1;$("add-preview-rule").textContent="Add numeric filter";drawPreviews();};
$("preview-rule-list").addEventListener("click",e=>{const ei=e.target.dataset.previewEdit,ri=e.target.dataset.previewRemove;if(ei!==undefined){previewRuleEdit=Number(ei);const r=previewRules[previewRuleEdit];$("preview-metric").value=r.field;$("preview-op").value=r.op;$("preview-value").value=r.value;$("add-preview-rule").textContent="Update filter";}else if(ri!==undefined){previewRules.splice(Number(ri),1);drawPreviews();}});
function exportInspection(rows,format){const cols=["title","url","webpage_url","inspect_type","post_text","ocr_text","ocr_status","image_url","cta_text","site_name","og_type","canonical_url","available","availability","platform","extractor","id","uploader","uploader_id","uploader_url","upload_date","duration","views","likes","comments","width","height","resolution","aspect_ratio","fps","file_extension","format_id","format_note","protocol","vcodec","acodec","dynamic_range","filesize","filesize_approx","audio_channels","format_count","available_extensions","language","live_status","age_limit","tags","categories","description","error"];
if(format==="json"){downloadText("url-inspection-results.json",JSON.stringify(rows,null,2));return;}
const q=v=>'"'+String(Array.isArray(v)?v.join(";"):v??"").replace(/"/g,'""')+'"';
const csv=[cols.join(","),...rows.map(r=>cols.map(k=>q(r[k])).join(","))].join("\r\n");
const a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["\ufeff",csv],{type:"text/csv;charset=utf-8"}));a.download="url-inspection-results.csv";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);}
$("export-inspection-csv").onclick=()=>exportInspection(filteredPreviewRows(),"csv");
$("export-inspection-json").onclick=()=>exportInspection(filteredPreviewRows(),"json");

$("create-project").onclick=async()=>{
  const name=prompt("New project name:");
  if(!name||!name.trim())return;
  try{const d=await api("/api/projects",{name:name.trim()});await refresh();$("project").value=String(d.id);msg(`Project created: ${d.name}`);}
  catch(e){msg(e.message,true);}
};
$("schedule").onclick=async()=>{
  const urls=$("urls").value.split(/\\r?\\n/).map(x=>x.trim()).filter(Boolean);
  if(!urls.length){msg("Paste URLs before scheduling.",true);return;}
  const raw=prompt("Run at (local date/time), e.g. 2026-11-18T09:30");
  if(!raw)return;
  const runAt=new Date(raw).getTime()/1000;
  if(!Number.isFinite(runAt)){msg("Invalid date/time.",true);return;}
  try{const d=await api("/api/schedule",{urls,run_at:runAt,project_id:Number($("project").value),subfolder:$("subfolder").value,mode:$("mode").value,quality:$("quality").value});
    if($("auto-clear").checked)$("urls").value="";
    msg(`Scheduled ${d.scheduled} URL(s).`);await refresh();
  }catch(e){msg(e.message,true);}
};
$("stop-all").onclick=async()=>{try{const d=await api("/api/action",{action:"stop_all",id:0});msg(`Paused ${d.paused} job(s).`);await refresh();}catch(e){msg(e.message,true);}};
$("resume-all").onclick=async()=>{try{const d=await api("/api/action",{action:"resume_all",id:0});msg(`Resumed ${d.resumed} job(s).`);await refresh();}catch(e){msg(e.message,true);}};
$("incomplete").onclick=()=>{window.location.href="/api/incomplete.txt";};
function showTikTokResult(d){const el=$("tiktok-check-result");if(d.checks){el.innerHTML=`<b>${esc(d.network_summary)}</b><br>yt-dlp: ${esc(d.yt_dlp)}<br>`+d.checks.map(x=>`<b>${esc(x.profile||"Direct")}</b> · ${esc(x.host)} — DNS: ${x.dns?"OK":"FAILED"}; HTTPS: ${x.https?"OK":"FAILED"}${x.detail?` (${esc(x.detail)})`:""}`).join("<br>");}else{el.textContent=d.ok?`${d.message} Title: ${d.title||"(not provided)"} · Formats: ${d.formats}.`:`${d.message} ${d.error||""}`;}}
$("save-proxy").onclick=async()=>{const el=$("tiktok-check-result");el.textContent="Saving connection settings…";try{const s=await api("/api/settings",{proxy:$("proxy").value.trim()});el.textContent=s.settings.proxy?"Proxy setting saved locally. Run Check TikTok connectivity to compare direct and proxy routes.":"Proxy cleared. Direct connection will be used.";}catch(e){el.textContent=e.message;}};
$("tiktok-network-check").onclick=async()=>{const el=$("tiktok-check-result");el.textContent="Testing DNS and HTTPS access to TikTok hosts…";try{showTikTokResult(await api("/api/tiktok-check"));}catch(e){el.textContent=e.message;}};
$("tiktok-url-check").onclick=async()=>{const url=$("tiktok-test-url").value.trim();const el=$("tiktok-check-result");if(!url){el.textContent="Paste a public TikTok video URL first.";return;}el.textContent="Testing URL metadata with yt-dlp (no download)…";try{showTikTokResult(await api("/api/tiktok-inspect",{url}));}catch(e){el.textContent=e.message;}};
async function refreshCacheInfo(){try{const c=await api("/api/cache/status");$("cache-message").textContent=`yt-dlp cache: ${bytesLabel(c.bytes)} · ${c.locations.length} cache location(s)`;}catch(e){$("cache-message").textContent=e.message;}}
$("cache-info").onclick=refreshCacheInfo;
$("clear-cache").onclick=async()=>{if(!confirm("Clear yt-dlp application cache? Downloads, partial files, projects and history will be preserved."))return;try{const d=await api("/api/cache/clear",{});$("cache-message").textContent=d.message;await refreshCacheInfo();}catch(e){$("cache-message").textContent=e.message;}};
$("create-project").onclick=async()=>{
  const name=prompt("New project name:");
  if(!name||!name.trim())return;
  try{const d=await api("/api/projects",{name:name.trim()});await refresh();$("project").value=String(d.id);msg(`Project created: ${d.name}`);}
  catch(e){msg(e.message,true);}
};
$("schedule").onclick=async()=>{
  const urls=$("urls").value.split(/\\r?\\n/).map(x=>x.trim()).filter(Boolean);
  if(!urls.length){msg("Paste URLs before scheduling.",true);return;}
  const raw=prompt("Run at (local date/time), e.g. 2026-11-18T09:30");
  if(!raw)return;
  const runAt=new Date(raw).getTime()/1000;
  if(!Number.isFinite(runAt)){msg("Invalid date/time.",true);return;}
  try{const d=await api("/api/schedule",{urls,run_at:runAt,project_id:Number($("project").value),subfolder:$("subfolder").value,mode:$("mode").value,quality:$("quality").value});
    if($("auto-clear").checked)$("urls").value="";
    msg(`Scheduled ${d.scheduled} URL(s).`);await refresh();
  }catch(e){msg(e.message,true);}
};
$("stop-all").onclick=async()=>{try{const d=await api("/api/action",{action:"stop_all",id:0});msg(`Paused ${d.paused} job(s).`);await refresh();}catch(e){msg(e.message,true);}};
$("resume-all").onclick=async()=>{try{const d=await api("/api/action",{action:"resume_all",id:0});msg(`Resumed ${d.resumed} job(s).`);await refresh();}catch(e){msg(e.message,true);}};
$("incomplete").onclick=()=>{window.location.href="/api/incomplete.txt";};
async function refreshCacheInfo(){try{const c=await api("/api/cache/status");$("cache-message").textContent=`yt-dlp cache: ${bytesLabel(c.bytes)} · ${c.locations.length} cache location(s)`;}catch(e){$("cache-message").textContent=e.message;}}
$("cache-info").onclick=refreshCacheInfo;
$("clear-cache").onclick=async()=>{if(!confirm("Clear yt-dlp application cache? Downloads, partial files, projects and history will be preserved."))return;try{const d=await api("/api/cache/clear",{});$("cache-message").textContent=d.message;await refreshCacheInfo();}catch(e){$("cache-message").textContent=e.message;}};
async function refreshLive(){try{const d=await api("/api/status");const c=d.counts||{};const active=d.jobs.filter(j=>["downloading","processing"].includes(j.status));const queued=(c.queued||0)+(c.retrying||0);const remaining=queued+active.length;const done=c.completed||0;const failed=c.failed||0;const total=done+failed+remaining;const pct=total?Math.round(done/total*100):0;$("live-summary").textContent=`${active.length} downloading · ${queued} queued/retrying · ${remaining} remaining · ${done} completed · ${failed} failed`;$("live-progress-bar").style.width=`${pct}%`;$("live-active").innerHTML=active.length?active.map(j=>`<div class="live-item"><b>#${j.id} ${esc(j.title||"Resolving title…")}</b><span>${Number(j.progress||0).toFixed(1)}% · ${esc(j.speed||"Starting…")} · ETA ${esc(j.eta||"—")}</span><div class="bar"><span style="width:${Math.max(0,Math.min(100,j.progress||0))}%"></span></div></div>`).join(""):"No active downloads.";}catch(e){$("live-summary").textContent="Live status temporarily unavailable.";}}
function setLivePolling(){if(liveTimer)clearInterval(liveTimer);if($("live-updates").checked){refreshLive();liveTimer=setInterval(()=>{refresh();refreshLive();},1500);}}
$("live-updates").addEventListener("change",setLivePolling);refresh();setLivePolling();

// Column sorting: click a header again to reverse direction.
document.querySelectorAll("th.sortable").forEach(th=>{
  const sort=()=>{const key=th.dataset.sort;sortState={key,dir:sortState.key===key&&sortState.dir==="asc"?"desc":"asc"};renderJobs();document.querySelectorAll("th.sortable").forEach(h=>h.textContent=h.textContent.replace(/[↑↓↕]/g,"").trim()+" "+(h.dataset.sort===key?(sortState.dir==="asc"?"↑":"↓"):"↕"));};
  th.addEventListener("click",sort);th.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();sort();}});
});
$("remove-duplicates").onclick=async()=>{
  if(!confirm("Remove duplicate URL rows from the saved queue? The earliest row is kept. Active downloads are protected."))return;
  try{const d=await api("/api/action",{action:"remove_duplicates",id:0});selectedJobIds.clear();msg(`Removed ${d.removed} duplicate row(s).`);await refresh();}catch(e){msg(e.message,true);}
};
$("clear-previous").onclick=async()=>{
  if(!confirm("Clear previous history? This removes completed, failed, cancelled, paused and browser-required rows. Queued and active downloads are kept."))return;
  try{const d=await api("/api/action",{action:"clear_previous",id:0});selectedJobIds.clear();msg(`Cleared ${d.removed} previous row(s).`);await refresh();}catch(e){msg(e.message,true);}
};

// Sticky inspection navigation: jump within the page without losing the current filter/scroll position.
$("inspection-jump-top")?.addEventListener("click",()=>window.scrollTo({top:0,behavior:"smooth"}));
$("inspection-jump-bottom")?.addEventListener("click",()=>window.scrollTo({top:document.documentElement.scrollHeight,behavior:"smooth"}));
