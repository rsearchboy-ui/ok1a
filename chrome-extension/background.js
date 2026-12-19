const KEY='visibleTikTokVideos';
chrome.runtime.onMessage.addListener((msg,sender,sendResponse)=>{
  if(msg?.type==='TT_COLLECT' && Array.isArray(msg.items)){
    chrome.storage.local.get({[KEY]:[]},data=>{
      const map=new Map((data[KEY]||[]).map(x=>[x.url,x]));
      for(const item of msg.items){if(item.url) map.set(item.url,{...map.get(item.url),...item,sourcePage:sender.tab?.url||item.sourcePage,seenAt:Date.now()});}
      const items=[...map.values()];
      chrome.storage.local.set({[KEY]:items},()=>sendResponse({count:items.length}));
    });
    return true;
  }
  if(msg?.type==='TT_GET'){chrome.storage.local.get({[KEY]:[]},d=>sendResponse(d[KEY]||[]));return true;}
  if(msg?.type==='TT_CLEAR'){chrome.storage.local.set({[KEY]:[]},()=>sendResponse({ok:true}));return true;}
});
