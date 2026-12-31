(() => {
  const status=document.getElementById('local-backup-status'), button=document.getElementById('local-backup-start');
  if(!status || !button) return;
  const files=document.getElementById('local-backup-files'), url='/api/v1/admin/storage/local-backups';
  function csrf() {
    const name=document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const item=document.cookie.split('; ').find(c=>c.startsWith(name+'='));
    return item ? decodeURIComponent(item.slice(name.length+1)) : '';
  }
  async function refresh() {
    const r=await fetch(url,{cache:'no-store'}); if(!r.ok) throw new Error();
    const data=await r.json(), state=data.status?.state;
    status.textContent=(data.enabled?'نسخ يومي مفعّل':'النسخ المجدول متوقف')+' · الاحتفاظ '+data.keep_days+' أيام'+
      (state==='running'?' · جارٍ النسخ':state==='failed'?' · فشل آخر نسخ':state==='complete'?' · آخر نسخة مكتملة':' · بانتظار أول نسخة');
    if(data.verification) status.textContent+=' · '+(data.verification.state==='passed'?'نجح اختبار الاستعادة':'فشل اختبار الاستعادة')+
      ' · '+new Date(data.verification.checked_at).toLocaleString();
    button.disabled=state==='running';
    files.replaceChildren();
    for(const f of data.files) {
      const li=document.createElement('li'), link=document.createElement('a');
      link.href=url+'/'+encodeURIComponent(f.name)+'/download'; link.textContent='تنزيل النسخة المشفرة';
      li.append(document.createTextNode(f.name+' · '+(f.bytes/1024**2).toFixed(1)+' MiB · '),link); files.append(li);
    }
    if(state==='running') setTimeout(()=>refresh().catch(()=>{}),10000);
  }
  button.addEventListener('click',async()=>{
    button.disabled=true;
    try {
      const r=await fetch(url,{method:'POST',headers:{'X-CSRF-Token':csrf()}});
      if(!r.ok) throw new Error();
      status.textContent='تم طلب النسخ'; setTimeout(()=>refresh().catch(()=>{}),1500);
    } catch(_) { status.textContent='تعذر طلب النسخ'; button.disabled=false; }
  });
  refresh().catch(()=>{status.textContent='تعذر قراءة حالة النسخ';});
})();
