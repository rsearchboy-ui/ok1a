(() => {
  if (window.__ttVisibleCollectorInstalled) return;
  window.__ttVisibleCollectorInstalled = true;
  const seen = new Set();
  const parseCount = text => {
    const s=(text||'').replace(/,/g,'').trim().toLowerCase();
    const m=s.match(/(\d+(?:\.\d+)?)\s*([kmb])?/);
    if(!m) return null;
    const n=Number(m[1]); return Math.round(n*({k:1e3,m:1e6,b:1e9}[m[2]]||1));
  };
  function visible(el){const r=el.getBoundingClientRect(),s=getComputedStyle(el);return r.width>0&&r.height>0&&s.visibility!=='hidden'&&s.display!=='none'&&r.bottom>0&&r.top<innerHeight;}
  function scan(){
    const found=[];
    for(const a of document.querySelectorAll('a[href*="/video/"]')){
      if(!visible(a)) continue;
      let u;try{u=new URL(a.href,location.href);u.search='';u.hash='';}catch{continue;}
      if(!/tiktok\.com$/.test(u.hostname)||!/^\/@[^/]+\/video\/\d+/.test(u.pathname)) continue;
      const url=u.origin+u.pathname;
      if(seen.has(url)) continue; seen.add(url);
      let card=a;
      for(let i=0;i<5&&card.parentElement;i++,card=card.parentElement){
        const t=(card.innerText||'').trim(); if(t.length>10&&t.length<1200&&/(views?|likes?)/i.test(t)) break;
      }
      const text=card.innerText||a.innerText||a.getAttribute('aria-label')||'';
      const vm=text.match(/([\d,.]+\s*[KMB]?)\s*(?:views?|plays?)/i);
      found.push({url,views:vm?parseCount(vm[1]):null,visibleText:text.slice(0,220),sourcePage:location.href});
    }
    if(found.length) chrome.runtime.sendMessage({type:'TT_COLLECT',items:found});
  }
  let timer;const schedule=()=>{clearTimeout(timer);timer=setTimeout(scan,500);};
  new MutationObserver(schedule).observe(document.documentElement,{childList:true,subtree:true});
  addEventListener('scroll',schedule,{passive:true});addEventListener('resize',schedule);scan();
})();
