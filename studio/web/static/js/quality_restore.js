(() => {
  'use strict';
  const el = id => document.getElementById('restore-' + id);
  const series=el('series'), groups=el('groups'), confirm=el('confirm'), start=el('start'), stop=el('stop'), resume=el('resume');
  const status=el('status'), progress=el('progress');
  let episodes=[], preview=null, mappings=[], running=false, timer=null;
  const say = text => { status.textContent=text; };
  async function request(path, body) {
    const res=await fetch('/api/quality-restore/' + path, body === undefined ? {} : {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
    });
    const data=await res.json().catch(()=>({}));
    if(!res.ok) throw new Error(typeof data.detail==='string' ? data.detail : 'تعذر تنفيذ الطلب');
    return data;
  }
  function update() {
    start.disabled=running || !preview || !series.value || !confirm.checked || !mappings.some(m=>m.video.value && m.checks.some(c=>c.checked));
    stop.disabled=!running; series.disabled=running;
    el('folder').disabled=running; el('load').disabled=running;
    for(const m of mappings) { m.video.disabled=running; for(const c of m.checks) c.disabled=running; }
  }
  function label(ep) { return (ep.season==null?'':`S${String(ep.season).padStart(2,'0')} `) +
    (ep.episode==null?'':`E${String(ep.episode).padStart(3,'0')} `) + ep.title; }
  function match(path) {
    let season=null, episode=null;
    for(const part of path.split(/[\\/]/)) {
      const pair=part.match(/s(\d{1,3})[ ._-]*e(\d{1,4})/i);
      const ep=part.match(/^(?:episode|ep|e|الحلقة|حلقة)[ ._-]*(\d{1,4})(?:$|[ ._(-])/i);
      const sn=part.match(/^(?:season|s|الموسم|موسم)[ ._-]*(\d{1,3})(?:$|[ ._(-])/i);
      if(pair) { season=+pair[1]; episode=+pair[2]; }
      else { if(ep) episode=+ep[1]; if(sn) season=+sn[1]; }
    }
    const found=episodes.filter(e=>e.episode===episode && (season===null || e.season===season));
    return episode!==null && found.length===1 ? found[0].id : '';
  }
  function render() {
    groups.replaceChildren(); mappings=[]; confirm.checked=false;
    for(const group of preview?.groups || []) {
      const row=document.createElement('fieldset'), title=document.createElement('legend');
      title.textContent=group.group; row.append(title);
      const video=document.createElement('select'); video.setAttribute('aria-label','الحلقة المطابقة');
      video.add(new Option('اختر الحلقة المطابقة',''));
      for(const ep of episodes) video.add(new Option(label(ep),ep.id));
      video.value=match(group.group); row.append(video);
      const checks=[];
      for(const q of group.qualities) {
        const wrap=document.createElement('label'), check=document.createElement('input'); check.type='checkbox';
        checks.push(check); wrap.append(check,document.createTextNode(' '+q+' ')); row.append(wrap);
      }
      function sync() {
        const ep=episodes.find(e=>e.id===video.value);
        checks.forEach((c,i)=>{ const missing=!!ep && ep.missing.includes(group.qualities[i]);
          c.checked=missing; c.disabled=!missing; });
        confirm.checked=false; update();
      }
      video.addEventListener('change',sync);
      for(const c of checks) c.addEventListener('change',()=>{confirm.checked=false; update();});
      mappings.push({group:group.group,video,checks,qualities:group.qualities});
      groups.append(row); sync();
    }
    update();
  }
  el('load').addEventListener('click',async()=>{
    try { say('جارٍ تحميل الأعمال…'); const data=await request('catalog');
      series.replaceChildren(new Option('اختر العمل','')); for(const name of data.series) series.add(new Option(name,name));
      preview=null; render(); say('اختر العمل أولًا.');
    } catch(e) { say(e.message); }
  });
  series.addEventListener('change',async()=>{
    episodes=[]; preview=null; render();
    if(!series.value) return;
    try { const name=series.value; say('جارٍ تحميل الحلقات…');
      const data=await request('catalog?name='+encodeURIComponent(name));
      if(series.value!==name) return;
      episodes=data.episodes; say('اختر مجلد إخراج Studio.');
    } catch(e) { say(e.message); }
  });
  el('folder').addEventListener('click',async()=>{
    if(!episodes.length) { say('اختر العمل وحمّل حلقاته أولًا.'); return; }
    try { const data=await request('scan',{}); if(data.cancelled) return;
      preview=data; render(); say(data.groups.length ? 'راجع المطابقة والجودات المحددة.' : 'لم توجد قوائم HLS محلية صالحة.');
    } catch(e) { say(e.message); }
  });
  async function poll() {
    try { const s=await request('status'); running=s.status==='running';
      resume.hidden=running || !s.can_resume;
      progress.max=Math.max(1,s.total||1); progress.value=(s.completed||0)+(running && s.stage==='upload' ? (s.fraction||0) : 0);
      const stages={prepare:'تجهيز الملفات',upload:'رفع',verify:'تحقق واعتماد',done:'انتهت العملية'};
      const eta=running && s.stage==='upload' && Number.isFinite(s.remaining_seconds)
        ? ` · متبقٍ تقريبًا ${Math.ceil(s.remaining_seconds/60)} دقيقة` : '';
      say(s.error || `${stages[s.stage]||s.status} · ${s.completed||0} / ${s.total||0} · ${s.quality||''}${eta}`);
      update(); if(!running && timer) { clearInterval(timer); timer=null; }
    } catch(e) { say(e.message); }
  }
  start.addEventListener('click',async()=>{
    if (!resume.hidden && !window.confirm('توجد دفعة استعادة غير مكتملة. هل تريد استبدالها بالدفعة الجديدة؟')) return;
    const items=mappings.filter(m=>m.video.value).map(m=>({group:m.group,video_id:m.video.value,
      qualities:m.qualities.filter((q,i)=>m.checks[i].checked)})).filter(m=>m.qualities.length);
    try { await request('start',{preview:preview.preview,series:series.value,mappings:items,confirmed:confirm.checked});
      running=true; update(); if(!timer) timer=setInterval(poll,1500); await poll();
    } catch(e) { say(e.message); }
  });
  stop.addEventListener('click',async()=>{try { await request('stop',{}); say('جارٍ الإيقاف بعد الجزء الحالي…'); } catch(e) { say(e.message); }});
  resume.addEventListener('click',async()=>{
    resume.disabled=true;
    try { await request('resume',{}); running=true; update(); if(!timer) timer=setInterval(poll,1500); await poll(); }
    catch(e) { say(e.message); }
    finally { resume.disabled=false; }
  });
  confirm.addEventListener('change',update);
  update(); poll();
})();
