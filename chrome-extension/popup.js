const $=id=>document.getElementById(id);let sortMode='views',nextIndex=0;
const clean=s=>[...new Set(s.split(/\r?\n/).map(x=>x.trim()).filter(x=>/^https?:\/\/(www\.)?tiktok\.com\/@[\w.]+\/?$/i.test(x)))];
async function get(){return await chrome.runtime.sendMessage({type:'TT_GET'})||[];}
async function render(){let a=await get();a.sort((x,y)=>sortMode==='views'?(y.views??-1)-(x.views??-1):(y.seenAt||0)-(x.seenAt||0));$('count').textContent=`${a.length} links`;const list=$('items');list.replaceChildren();for(const x of a){const li=document.createElement('li'),link=document.createElement('a'),meta=document.createElement('small');link.href=x.url;link.textContent=x.url;link.target='_blank';meta.textContent=`Views: ${x.views==null?'not visible':x.views.toLocaleString()} · collected from loaded page`;li.append(link,meta);list.append(li);}}
$('openNext').onclick=()=>{const a=clean($('channels').value);if(!a.length)return $('state').textContent='Paste valid TikTok profile URLs';if(nextIndex>=a.length)nextIndex=0;chrome.tabs.create({url:a[nextIndex++]});$('state').textContent=`Opened ${nextIndex} of ${a.length}`;};
$('openFirst').onclick=()=>{const a=clean($('channels').value);if(a[0]){nextIndex=1;chrome.tabs.create({url:a[0]});$('state').textContent='Opened first channel';}};
$('popular').onclick=()=>{sortMode='views';render();};$('newest').onclick=()=>{sortMode='seen';render();};
$('copy').onclick=async()=>{const a=await get();await navigator.clipboard.writeText(a.map(x=>x.url).join('\n'));$('state').textContent=`Copied ${a.length} URLs`;};
$('export').onclick=async()=>{const a=await get(),blob=new Blob([JSON.stringify(a,null,2)],{type:'application/json'}),u=URL.createObjectURL(blob),el=document.createElement('a');el.href=u;el.download='tiktok-visible-video-links.json';el.click();URL.revokeObjectURL(u);};
$('clear').onclick=async()=>{await chrome.runtime.sendMessage({type:'TT_CLEAR'});render();$('state').textContent='Cleared';};
chrome.storage.onChanged.addListener(render);render();
