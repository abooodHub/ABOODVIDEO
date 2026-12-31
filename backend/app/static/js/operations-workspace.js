(() => {
  'use strict';
  const root = document.querySelector('.page-content');
  if (!root) return;
  const base = '/api/v1/admin/operations';
  const messages = {
    'توقع امتلاء القرص':'Disk capacity forecast', 'تقدير مبني على قراءات يومية فعلية للقرص.':'Estimate based on actual daily disk readings.',
    'حالة الموارد والتنبيهات':'Resources and alerts', 'قراءات بيئة التشغيل وآخر فحص دوري.':'Runtime readings and latest periodic check.',
    'التقرير اليومي وجودة المشاهدة':'Daily report and playback quality', 'ملخص آخر 24 ساعة من بيانات المشغّل والمعالجة.':'Playback and processing summary for the last 24 hours.',
    'المتاح':'Free space', 'النمو اليومي':'Daily growth', 'بانتظار البيانات':'Waiting for data', 'المدة المتوقعة':'Estimated time remaining',
    'غير محددة':'Unknown', 'التاريخ المتوقع':'Estimated date', 'غير محدد':'Unknown', 'يوم':'days',
    'يبدأ التقدير بعد ثلاث قراءات يومية. تُحفظ القراءات في ذاكرة التخزين المؤقت وقد تُفقد عند مسحها.':'Forecasts require three daily readings. Cached readings may be lost when the cache is cleared.',
    'المعالج':'CPU', 'الذاكرة':'Memory', 'غير متاح':'Unavailable', 'القرص المتاح':'Free disk', 'فشل التحويل خلال يوم':'Failed conversions in 24h',
    'لا تنبيهات في آخر فحص':'No alerts in the last check', 'لم يصل فحص حديث':'No recent check', 'فتح التقرير اليومي':'Open daily report',
    'بدء التشغيل':'Startups', 'التقطيع':'Buffering', 'أخطاء التشغيل':'Playback errors', 'فشل التحويل':'Failed conversions',
    'لا أخطاء تشغيل مسجلة في الفترة.':'No playback errors recorded in this period.', 'مراجعة التخزين وسلامة الملفات':'Review storage and file integrity',
    'تحديث':'Refresh', 'مركز الاستعادة':'Recovery center', 'راجع المهام المتوقفة وجلسات الرفع قبل إعادة المحاولة. لا تتغير المهام الجارية.':'Review stopped jobs and upload sessions before retrying. Running jobs remain untouched.',
    'التحويلات المتوقفة':'Stopped conversions', 'إعادة المحاولة':'Retry', 'إعادة تشغيل مهمة التحويل؟':'Retry this conversion?',
    'لا توجد تحويلات متوقفة في النتائج.':'No stopped conversions found.', 'جلسات الرفع':'Upload sessions', 'حزم Studio':'Studio packages',
    'لا توجد جلسات في النتائج.':'No sessions found.', 'استكمل الرفع من العميل الذي بدأه إذا كانت الجلسة صالحة. الجلسات المنتهية تحتاج رفعًا جديدًا.':'Resume valid sessions from the original client. Expired sessions require a new upload.',
    'فتح صفحة الرفع':'Open upload page', 'التغييرات القابلة للتراجع':'Reversible changes', 'يتوفر التراجع عن ترقيم الحلقات إذا لم تتغير بياناتها بعد العملية.':'Episode numbering can be undone if the data has not changed.',
    'تم التراجع':'Undone', 'تراجع':'Undo', 'استعادة الترقيم السابق لهذه الحلقات؟':'Restore the previous numbering?',
    'لا توجد عمليات ترقيم مسجلة.':'No numbering changes recorded.', 'لم تُحدد حلقات':'No episodes selected',
    'ترقيم الحلقات':'Number episodes', 'تحديد نتائج البحث':'Select search results', 'إدارة ترقيم الحلقات':'Episode numbering',
    'حدد الحلقات بالترتيب المطلوب، بحد أقصى 500 حلقة.':'Select episodes in the desired order, up to 500.',
    'مسح التحديد':'Clear selection', 'ترقيم الحلقات جماعيًا':'Number episodes in bulk', 'رقم الموسم':'Season number',
    'رقم أول حلقة':'First episode number', 'تطبيق الترقيم':'Apply numbering', 'معاينة':'Preview', 'إغلاق':'Close',
    'رتب الحلقات قبل المعاينة. يمكن التراجع من سجل التدقيق.':'Arrange episodes before previewing. Undo is available in the audit log.',
    'جارٍ تحميل البيانات…':'Loading data…', 'جارٍ التحميل…':'Loading…', 'المشاهدات':'Views',
    'بيانات البث':'Stream data', 'التخزين المستخدم':'Disk used', 'الجودات المستخدمة':'Playback qualities',
    'تقرير اليوم السابق بتوقيت UTC':'Previous UTC day report', 'بانتظار التقرير اليومي':'Waiting for the daily report',
    'تشخيص تشغيل الحلقة':'Episode playback diagnostics', 'قياسات المتصفح لآخر 7 أيام.':'Browser measurements for the last 7 days.',
    'فشل تبديل الجودة':'Failed quality switches', 'أخطاء HLS':'HLS errors', 'متوسط التبديل':'Average switch time',
    'أسباب أخطاء التشغيل':'Playback error categories', 'manifest':'Manifest', 'fragment':'Fragment',
    'network':'Network', 'media':'Media', 'timeout':'Timeout', 'other':'Other',
    'توفير مساحة التخزين':'Storage savings', 'تقديرات من أحجام الجودات المسجلة. راجع المعاينة قبل الحذف.':'Estimates from recorded rendition sizes. Preview before deleting.',
    'مراجعة الجودات':'Review qualities', 'لا توجد اقتراحات مؤهلة.':'No eligible suggestions.',
    'عمال التحويل':'Conversion workers', 'حالة العمال المسجلين وطابور التحويل.':'Registered workers and conversion queue.',
    'متصل':'Online', 'غير متصل':'Offline', 'في الانتظار':'Queued'
  };
  const tr = text => document.documentElement.lang === 'en' ? (messages[text] || text) : text;
  const node = (tag, text, cls, raw = false) => {
    const e = document.createElement(tag);
    if (text != null) e.textContent = raw ? text : tr(text);
    if (cls) e.className = cls;
    return e;
  };
  const button = (text, fn) => {
    const e = node('button', text, 'btn btn-secondary');
    e.type = 'button'; e.addEventListener('click', fn); return e;
  };
  const link = (text, href, raw = false) => { const e = node('a', text, null, raw); e.href = href; return e; };
  const bytes = n => n == null ? '—' : (n / 1024**3).toFixed(2) + ' GiB';
  const date = d => d ? new Date(d).toLocaleString() : '—';
  function csrf() {
    const name = document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const item = document.cookie.split('; ').find(c => c.startsWith(name + '='));
    return item ? decodeURIComponent(item.slice(name.length + 1)) : '';
  }
  async function request(path, body, absolute = false) {
    const r = await fetch((absolute ? '' : base) + path, {
      credentials: 'same-origin', cache: 'no-store', method: body ? 'POST' : 'GET',
      headers: body ? {'Content-Type':'application/json', 'X-CSRF-Token':csrf()} : {},
      ...(body ? {body:JSON.stringify(body)} : {})
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'تعذر تنفيذ الطلب');
    return data;
  }
  function panel(title, description, parent = root) {
    const p = node('section', null, 'ops-panel');
    p.append(node('h2', title), node('p', description, 'ops-muted')); parent.append(p); return p;
  }
  function stats(parent, entries) {
    const grid = node('div', null, 'ops-grid');
    for (const [label, value] of entries) {
      const s = node('div', label, 'ops-stat'); s.append(node('strong', value)); grid.append(s);
    }
    parent.append(grid);
  }
  function list(parent, items, render, empty) {
    const ul = node('ul', null, 'ops-list');
    if (!items.length) ul.append(node('li', empty));
    for (const item of items) { const li = node('li'); render(li, item); ul.append(li); }
    parent.append(ul); return ul;
  }
  function reportPanel(mode) {
    const p = panel(mode === 'storage' ? 'توقع امتلاء القرص' :
      mode === 'dashboard' ? 'حالة الموارد والتنبيهات' : 'التقرير اليومي وجودة المشاهدة',
      mode === 'storage' ? 'تقدير مبني على قراءات يومية فعلية للقرص.' :
      mode === 'dashboard' ? 'قراءات بيئة التشغيل وآخر فحص دوري.' : 'ملخص آخر 24 ساعة من بيانات المشغّل والمعالجة.');
    const content = node('div'); content.setAttribute('aria-live','polite'); p.append(content);
    const refresh = async () => {
      content.textContent = 'جارٍ تحميل البيانات…';
      try {
        const d = await request('/report'); content.replaceChildren();
        if (mode === 'storage') {
          const f = d.forecast;
          stats(content, [['المتاح',bytes(d.disk.free)], ['النمو اليومي',f.growth_bytes_per_day == null ? 'بانتظار البيانات' : bytes(f.growth_bytes_per_day)],
            ['المدة المتوقعة',f.days_remaining == null ? 'غير محددة' : f.days_remaining + ' يوم'], ['التاريخ المتوقع',f.estimated_date || 'غير محدد']]);
          if (f.samples.length >= 2) {
            const vals = f.samples.map(x => x.used), min = Math.min(...vals), max = Math.max(...vals);
            const points = vals.map((v,i) => (i * 100 / (vals.length-1)) + ',' + (95 - 90 * (v-min)/(max-min || 1))).join(' ');
            const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
            svg.setAttribute('viewBox','0 0 100 100'); svg.setAttribute('preserveAspectRatio','none');
            svg.setAttribute('class','ops-spark'); svg.setAttribute('role','img'); svg.setAttribute('aria-label','تغير مساحة القرص المستخدمة');
            const line = document.createElementNS(svg.namespaceURI,'polyline');
            line.setAttribute('points',points); line.setAttribute('fill','none'); line.setAttribute('stroke','currentColor');
            line.setAttribute('stroke-width','1.2'); line.setAttribute('vector-effect','non-scaling-stroke'); svg.append(line); content.append(svg);
          }
          content.append(node('p','يبدأ التقدير بعد ثلاث قراءات يومية. تُحفظ القراءات في ذاكرة التخزين المؤقت وقد تُفقد عند مسحها.', 'ops-muted'));
        } else if (mode === 'dashboard') {
          stats(content, [['المعالج',d.resources.cpu_percent == null ? 'غير متاح' : d.resources.cpu_percent+'%'],
            ['الذاكرة',d.resources.memory_percent == null ? 'غير متاح' : d.resources.memory_percent+'%'],
            ['القرص المتاح',bytes(d.disk.free)], ['فشل التحويل خلال يوم',d.failed_transcodes ?? 0]]);
          const issues = [...(d.health?.issues || []), ...(d.operations?.issues || [])];
          content.append(node('p', issues.length ? issues.join(' · ') : (d.operations ? 'لا تنبيهات في آخر فحص' : 'لم يصل فحص حديث'), 'ops-muted'));
          content.append(link('فتح التقرير اليومي','/admin/analytics'));
        } else {
          const q = d.playback;
          stats(content, [['المشاهدات',d.recent.views], ['بيانات البث',bytes(d.recent.traffic_bytes)],
            ['التخزين المستخدم',bytes(d.disk.used)], ['التقطيع',q.stall_percent+'%'],
            ['أخطاء التشغيل',q.error_count || 0], ['فشل التحويل',d.failed_transcodes || 0]]);
          content.append(node('p','متوسط بدء التشغيل '+(q.startup_ms || 0)+' ms · آخر فحص '+date(d.health?.checked_at), 'ops-muted'));
          content.append(node('h3','الجودات المستخدمة'));
          list(content,d.recent.qualities,(li,x)=>li.append(node('span',x.quality,null,true),
            node('span',x.sessions+' · '+bytes(x.traffic_bytes))),'—');
          content.append(node('h3','تقرير اليوم السابق بتوقيت UTC'));
          if(d.daily) {
            content.append(node('p',d.daily.start.slice(0,10), 'ops-muted'));
            stats(content,[['المشاهدات',d.daily.views],['بيانات البث',bytes(d.daily.traffic_bytes)],
              ['فشل التحويل',d.daily.failed_transcodes],['التخزين المستخدم',bytes(d.daily.disk_at_generation?.used)]]);
          } else content.append(node('p','بانتظار التقرير اليومي', 'ops-muted'));
          const insights = await request('/api/v1/admin/analytics/playback-insights?days=1', null, true);
          diagnosticStats(content, insights);
          list(content,d.video_errors,(li,x)=>{
            li.append(link(x.title || x.id,'/admin/videos/detail?v='+encodeURIComponent(x.id),true),node('span',x.count+' خطأ'));
          },'لا أخطاء تشغيل مسجلة في الفترة.');
          content.append(link('مراجعة التخزين وسلامة الملفات','/admin/storage'));
        }
      } catch (e) { content.textContent = e.message; }
    };
    p.append(button('تحديث',refresh)); refresh();
  }
  function diagnosticStats(content, d) {
    stats(content, [['متوسط التبديل',d.switch_ms == null ? '—' : d.switch_ms+' ms'],
      ['فشل تبديل الجودة',d.switch_failures || 0], ['أخطاء HLS',d.hls_errors || 0]]);
    const reasons=Object.entries(d.reasons || {}).filter(([,n])=>n>0);
    if(reasons.length) {
      content.append(node('h3','أسباب أخطاء التشغيل'));
      list(content,reasons,(li,[reason,n])=>li.append(node('span',reason),node('strong',n)),'—');
    }
  }
  function videoDiagnostics() {
    const id=new URLSearchParams(location.search).get('v');
    if(!id || !/^[0-9a-f-]{36}$/i.test(id)) return;
    const p=panel('تشخيص تشغيل الحلقة','قياسات المتصفح لآخر 7 أيام.');
    const body=node('div'); p.append(body); body.textContent='جارٍ التحميل…';
    request('/api/v1/admin/analytics/videos/'+encodeURIComponent(id)+'/playback-insights?days=7',null,true)
      .then(d=>{body.replaceChildren(); diagnosticStats(body,d);
        const rows=Object.entries(d.quality_events || {}).filter(([,v])=>Object.values(v).some(Boolean));
        list(body,rows,(li,[q,v])=>li.append(node('span',q),
          node('span',v.switch+' ✓ · '+v.switch_failed+' × · '+v.hls_error+' HLS')),'—');
      }).catch(e=>{body.textContent=e.message;});
  }
  function recoveryPanel() {
    const p = panel('مركز الاستعادة', 'راجع المهام المتوقفة وجلسات الرفع قبل إعادة المحاولة. لا تتغير المهام الجارية.');
    const body = node('div'); body.setAttribute('aria-live','polite'); p.append(body);
    async function refresh() {
      body.textContent = 'جارٍ التحميل…';
      try {
        const d = await request('/recovery'); body.replaceChildren();
        body.append(node('h3','التحويلات المتوقفة'));
        list(body,d.transcodes,(li,x)=>{
          li.append(link(x.title,'/admin/videos/detail?v='+encodeURIComponent(x.video_id),true),node('span',x.status+' · '+x.attempt));
          if (x.can_retry) {
            const b = button('إعادة المحاولة',async()=>{
              if (!confirm('إعادة تشغيل مهمة التحويل؟')) return;
              b.disabled = true;
              try { await request('/api/v1/admin/transcodes/'+x.id+'/retry',{},true); await refresh(); }
              catch(e) { b.disabled=false; alert(e.message); }
            }); li.append(b);
          }
        },'لا توجد تحويلات متوقفة في النتائج.');
        for (const [title,items] of [['جلسات الرفع',d.uploads],['حزم Studio',d.packages]]) {
          body.append(node('h3',title));
          list(body,items,(li,x)=>{
            li.append(link(x.title,'/admin/videos/detail?v='+encodeURIComponent(x.video_id),true),
              node('span',x.status+' · '+bytes(x.bytes_received)+' / '+bytes(x.total_bytes)));
          },'لا توجد جلسات في النتائج.');
        }
        body.append(node('p','استكمل الرفع من العميل الذي بدأه إذا كانت الجلسة صالحة. الجلسات المنتهية تحتاج رفعًا جديدًا.', 'ops-muted'),
          link('فتح صفحة الرفع','/admin/upload'));
      } catch(e) { body.textContent=e.message; }
    }
    p.append(button('تحديث',refresh)); refresh();
    const workers=panel('عمال التحويل','حالة العمال المسجلين وطابور التحويل.');
    const workerBody=node('div'); workers.append(workerBody);
    async function refreshWorkers() {
      try {
        const data=await request('/workers'); workerBody.replaceChildren();
        stats(workerBody,[['في الانتظار',data.queued]]);
        list(workerBody,data.workers,(li,w)=>li.append(node('span',w.id,null,true),
          node('span',w.online?'متصل':'غير متصل')),'—');
      } catch(e) {workerBody.textContent=e.message;}
    }
    workers.append(button('تحديث',refreshWorkers)); refreshWorkers();
  }
  function storageSuggestions() {
    const p=panel('توفير مساحة التخزين','تقديرات من أحجام الجودات المسجلة. راجع المعاينة قبل الحذف.');
    const body=node('div'); p.append(body);
    async function refresh() {
      body.textContent='جارٍ التحميل…';
      try {
        const data=await request('/storage-suggestions'); body.replaceChildren();
        list(body,data.items,(li,x)=>li.append(node('span',x.quality),
          node('strong',bytes(x.estimated_bytes)),node('span',x.videos+'')),'لا توجد اقتراحات مؤهلة.');
        body.append(link('مراجعة الجودات','/admin/quality'));
      } catch(e) {body.textContent=e.message;}
    }
    p.append(button('تحديث',refresh)); refresh();
  }
  function historyPanel() {
    const p = panel('التغييرات القابلة للتراجع','يتوفر التراجع عن ترقيم الحلقات إذا لم تتغير بياناتها بعد العملية.');
    const body = node('div'); body.setAttribute('aria-live','polite'); p.append(body);
    async function refresh() {
      try {
        const d=await request('/changes'); body.replaceChildren();
        list(body,d.items,(li,x)=>{
          li.append(node('span',date(x.created_at)+' · '+x.count+' حلقة'));
          if (x.undone) li.append(node('span','تم التراجع'));
          else {
            const b=button('تراجع',async()=>{
              if (!confirm('استعادة الترقيم السابق لهذه الحلقات؟')) return;
              b.disabled=true;
              try { await request('/changes/'+x.id+'/undo',{confirm:true}); await refresh(); }
              catch(e) { b.disabled=false; alert(e.message); }
            }); li.append(b);
          }
        },'لا توجد عمليات ترقيم مسجلة.');
      } catch(e) { body.textContent=e.message; }
    }
    refresh();
  }
  function numbering() {
    const container = document.getElementById('sd-seasons');
    if (document.getElementById('work-select-all')) return;
    if (!container) return;
    const selected = new Map(), bar=node('div',null,'ops-panel');
    const count=node('span','لم تُحدد حلقات');
    const update=()=>{ count.textContent=selected.size+' حلقة محددة'; open.disabled=!selected.size; };
    const rows=()=>[...container.querySelectorAll('tr')].filter(r=>r.querySelector('a[href*="/admin/videos/detail?v="]'));
    const getItem=r=>{
      const a=r.querySelector('a[href*="/admin/videos/detail?v="]'), id=new URL(a.href).searchParams.get('v');
      return {id,title:r.cells[1]?.textContent || id,episode:r.cells[0]?.textContent || ''};
    };
    const clear=()=>{selected.clear(); container.querySelectorAll('.ops-select').forEach(c=>c.checked=false); update();};
    const open=button('ترقيم الحلقات',()=>dialog()); open.disabled=true;
    const all=button('تحديد نتائج البحث',()=>{
      for(const r of rows()) { const x=getItem(r); if(selected.size>=500) break; selected.set(x.id,x); }
      container.querySelectorAll('.ops-select').forEach(c=>{c.checked=selected.has(c.value);}); update();
    });
    bar.append(node('h3','إدارة ترقيم الحلقات'),count,node('p','حدد الحلقات بالترتيب المطلوب، بحد أقصى 500 حلقة.', 'ops-muted'));
    const actions=node('div',null,'ops-actions'); actions.append(all,open,button('مسح التحديد',clear)); bar.append(actions);
    container.before(bar);
    function attach() {
      for(const r of rows()) {
        if(r.querySelector('.ops-select')) continue;
        const x=getItem(r), c=node('input',null,'ops-select'); c.type='checkbox'; c.value=x.id;
        c.checked=selected.has(x.id); c.setAttribute('aria-label','تحديد '+x.title);
        c.addEventListener('change',()=>{
          if(c.checked && selected.size<500) selected.set(x.id,x);
          else {selected.delete(x.id); c.checked=false;}
          update();
        }); r.cells[0].prepend(c);
      }
    }
    new MutationObserver(attach).observe(container,{childList:true,subtree:true}); attach();
    function dialog() {
      const d=node('dialog',null,'ops-dialog'), title=node('h2','ترقيم الحلقات جماعيًا');
      d.append(title);
      const season=node('input'), start=node('input');
      for(const [input,value,max,label] of [[season,1,9999,'رقم الموسم'],[start,1,99999,'رقم أول حلقة']]) {
        input.type='number'; input.min='1'; input.max=String(max); input.value=String(value);
        const l=node('label',label); l.append(input); d.append(l);
      }
      const ordered=[...selected.values()], ol=node('ol',null,'ops-list'), status=node('p','', 'ops-muted');
      let preview=null;
      function draw() {
        ol.replaceChildren();
        ordered.forEach((x,i)=>{
          const li=node('li',x.title,null,true);
          for(const [label,delta] of [['↑',-1],['↓',1]]) {
            const b=button(label,()=>{const j=i+delta; if(j<0||j>=ordered.length)return;
              [ordered[i],ordered[j]]=[ordered[j],ordered[i]]; invalidate(); draw();});
            b.disabled=i+delta<0||i+delta>=ordered.length; li.append(b);
          }
          ol.append(li);
        });
      }
      const payload=()=>({ids:ordered.map(x=>x.id),season:Number(season.value),start:Number(start.value)});
      const apply=button('تطبيق الترقيم',async()=>{
        if(!preview) return; apply.disabled=true;
        try { await request('/episode-numbering',{...payload(),digest:preview.digest});
          d.close(); location.reload();
        } catch(e) { status.textContent=e.message; invalidate(); }
      });
      function invalidate(){preview=null; apply.disabled=true;}
      invalidate(); season.addEventListener('input',invalidate); start.addEventListener('input',invalidate);
      const check=button('معاينة',async()=>{
        if(!season.reportValidity() || !start.reportValidity()) return;
        check.disabled=true; invalidate();
        try { preview=await request('/episode-numbering',payload());
          status.textContent=preview.changes.map(c=>c.title+': '+(c.before.episode_number ?? '—')+' ← '+c.after.episode_number).join(' · ');
          apply.disabled=false;
        } catch(e) { status.textContent=e.message; } finally {check.disabled=false;}
      });
      const actions=node('div',null,'ops-actions'); actions.append(check,apply,button('إغلاق',()=>d.close()));
      d.append(node('p','رتب الحلقات قبل المعاينة. يمكن التراجع من سجل التدقيق.', 'ops-muted'),ol,status,actions);
      document.body.append(d); d.addEventListener('close',()=>d.remove(),{once:true}); draw(); d.showModal();
    }
  }
  const path=location.pathname.replace(/\/$/,'');
  if(path==='/admin/storage') { reportPanel('storage'); storageSuggestions(); }
  if(path==='/admin/analytics') reportPanel('analytics');
  if(path==='/admin' || path==='/admin/dashboard') reportPanel('dashboard');
  if(path==='/admin/processing') recoveryPanel();
  if(path==='/admin/audit') historyPanel();
  if(path==='/admin/series/detail') numbering();
  if(path==='/admin/videos/detail') videoDiagnostics();
})();
