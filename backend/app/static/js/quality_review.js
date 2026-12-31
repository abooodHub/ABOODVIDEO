(() => {
  'use strict';
  const el=id=>document.getElementById(id);
  const base='/api/v1/admin/quality-review';
  function csrf() {
    const name=document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const item=document.cookie.split('; ').find(c=>c.startsWith(name+'='));
    return item ? decodeURIComponent(item.slice(name.length+1)) : '';
  }
  async function request(path, body) {
    const response=await fetch(base+path,{credentials:'same-origin',cache:'no-store',
      method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf()},
      ...(body?{body:JSON.stringify(body)}:{})});
    const data=await response.json().catch(()=>({}));
    if(!response.ok) throw new Error(typeof data.detail==='string'?data.detail:'تعذر تنفيذ الطلب');
    return data;
  }
  const bytes=n=> n>=1024**3 ? (n/1024**3).toFixed(2)+' GiB' : (n/1024**2).toFixed(2)+' MiB';
  const start=el('integrity-start'), stop=el('integrity-stop');
  let scanning=false;
  if(start && stop) {
    request('/monitor').then(data=>{
      const last=data.last_page;
      const sweep=data.sweep||data.last_complete;
      const detail=sweep ? ' · '+(sweep.complete?'اكتمل الفحص':'الفحص جارٍ')+' · '+sweep.videos+
        ' حلقة · مفقود '+sweep.counts.missing+' · غير صالح '+sweep.counts.invalid+' · تعذر فحصه '+sweep.counts.unknown : '';
      el('integrity-monitor-status').textContent='الفحص الدوري · '+(last?new Date(last.checked_at).toLocaleString():'بانتظار أول فحص')+
        detail+' · '+(data.notifications_enabled?'التنبيهات الخارجية مفعلة':'التنبيهات الخارجية غير مفعلة');
    }).catch(()=>{});
    stop.addEventListener('click',()=>{scanning=false; stop.disabled=true;});
    start.addEventListener('click',async()=>{
      scanning=true; start.disabled=true; stop.disabled=false;
      const list=el('integrity-issues'), status=el('integrity-status'); list.replaceChildren();
      const deep=!!el('integrity-deep')?.checked;
      let cursor=null, videos=0, total={ok:0,missing:0,invalid:0,unknown:0};
      const reasons={playlist_missing:'قائمة التشغيل مفقودة',segment_missing:'مقطع مفقود',
        incomplete_playlist:'قائمة غير مكتملة',segment_count:'عدد مقاطع غير صالح',external_storage:'تخزين خارجي',
        unmanaged_path:'مسار غير مدعوم',unsupported_generation:'جيل غير مدعوم',playlist_too_large:'قائمة كبيرة',
        unsupported_segment:'صيغة مقطع غير مدعومة',read_error:'تعذر القراءة',
        subtitle_missing:'ملف ترجمة مفقود',subtitle_invalid:'ترجمة WebVTT غير صالحة',
        no_ready_quality:'لا توجد جودة جاهزة',encrypted_segments:'مقاطع مشفرة يتعذر فحص رؤوسها',
        encrypted_key_unavailable:'مفتاح فحص الجيل غير متاح',segment_invalid:'رأس مقطع غير صالح'};
      try {
        do {
          const data=await request('/integrity?limit='+(deep?1:10)+(deep?'&deep=true':'')+(cursor?'&after='+cursor:''));
          videos+=data.videos; for(const k of Object.keys(total)) total[k]+=data.counts[k]||0;
          for(const issue of data.issues) {
            const li=document.createElement('li'), link=document.createElement('a');
            link.href='/admin/videos/detail?v='+encodeURIComponent(issue.video_id); link.textContent=issue.title;
            li.append(link,document.createTextNode(' · '+(issue.kind==='subtitle'?'ترجمة ':'جودة ')+ (issue.quality || 'غير متاحة')+' · '+(reasons[issue.reason]||issue.status)));
            if(issue.recommendation) { const hint=document.createElement('small'); hint.textContent=' · '+issue.recommendation; li.append(hint); }
            list.append(li);
          }
          status.textContent=`فُحصت ${videos} حلقة · سليمة ${total.ok} · مفقودة ${total.missing} · غير صالحة ${total.invalid} · غير مفحوصة ${total.unknown}`;
          cursor=data.next;
        } while(cursor && scanning);
        status.textContent+=(cursor?' · توقف الفحص':' · اكتمل الفحص');
      } catch(e) { status.textContent='توقف الفحص: '+e.message; }
      scanning=false; start.disabled=false; stop.disabled=true;
    });
  }
  const panel=el('quality-history-panel');
  if(panel) {
    const id=new URLSearchParams(location.search).get('v'), list=el('quality-history-items');
    const path='/video/'+encodeURIComponent(id||'')+'/history';
    async function load() {
      try {
        const data=await request(path); list.replaceChildren();
        if(!data.items.length) list.textContent='لا توجد عمليات استعادة مسجلة.';
        for(const item of data.items) {
          const row=document.createElement('p'); row.append(document.createTextNode(
            item.quality+' · '+bytes(item.size_bytes||0)+' · '+new Date(item.created_at).toLocaleString()+' '));
          if(item.can_preview_undo) {
            const button=document.createElement('button'); button.type='button'; button.className='btn btn-secondary';
            button.textContent='معاينة التراجع';
            button.addEventListener('click',async()=>{
              const undoPath=path+'/'+item.id+'/undo';
              try {
                const preview=await request(undoPath,{});
                if(!window.confirm('سيُحذف ملف الجودة '+preview.quality+' بحجم '+bytes(preview.size_bytes)+'. هل تؤكد؟')) return;
                button.disabled=true;
                await request(undoPath,{confirm:'DELETE',preview_digest:preview.preview_digest}); await load();
              } catch(e) { button.disabled=false; window.alert(e.message); }
            }); row.append(button);
          }
          list.append(row);
        }
      } catch(e) { list.textContent=e.message; }
    }
    panel.addEventListener('toggle',()=>{if(panel.open) load();});
  }
})();
