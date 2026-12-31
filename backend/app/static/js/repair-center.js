(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const base = '/api/v1/admin/quality-review', schedule = '/api/v1/admin/quality-schedules';
  const el = (tag, text, cls) => { const n=document.createElement(tag); if(text != null)n.textContent=text; if(cls)n.className=cls; return n; };
  const button = (text, fn) => { const b=el('button',text,'btn btn-secondary'); b.type='button'; b.onclick=fn; return b; };
  function csrf() {
    const name=document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const c=document.cookie.split('; ').find(x=>x.startsWith(name+'=')); return c?decodeURIComponent(c.slice(name.length+1)):'';
  }
  async function api(url, body) {
    const form=body instanceof FormData;
    const r=await fetch(url,{method:body?'POST':'GET',credentials:'same-origin',cache:'no-store',
      headers:body?{'X-CSRF-Token':csrf(),...(form?{}:{'Content-Type':'application/json'})}:{},
      ...(body?{body:form?body:JSON.stringify(body)}:{})});
    const d=await r.json().catch(()=>({})); if(!r.ok)throw new Error(typeof d.detail==='string'?d.detail:'تعذر تنفيذ الطلب'); return d;
  }
  let issues=[], scanning=false, matches=[], preview=null;
  async function restore(id,file) { const form=new FormData(); form.append('file',file); return api(base+'/subtitles/'+id+'/restore',form); }
  function renderIssue(x) {
    const row=el('div',null,'repair-row'), title=el('a',x.title+' · '+x.quality);
    title.href='/admin/videos/detail?v='+encodeURIComponent(x.video_id);
    row.append(title,el('span',x.kind==='subtitle'?'ترجمة '+x.status:'جودة '+x.status));
    if(x.subtitle_id && x.reason==='subtitle_missing' && ['ass','ssa'].includes(x.format.toLowerCase())) {
      const file=el('input'); file.type='file'; file.accept='.ass,.ssa'; file.setAttribute('aria-label','ملف الترجمة الأصلية');
      const go=button('استعادة الترجمة',async()=>{
        if(!file.files[0] || !confirm('استعادة الترجمة المحددة لهذه الحلقة؟')) return;
        go.disabled=true; try {await restore(x.subtitle_id,file.files[0]); row.replaceChildren(el('span','تمت الاستعادة'));}
        catch(e){go.disabled=false; row.append(el('span',e.message));}
      }); row.append(file,go);
    } else { const a=el('a','مراجعة الجودة'); a.href='/admin/videos#bulk-restore'; row.append(a); }
    $('repair-issues').append(row);
  }
  $('repair-scan').onclick=async()=>{
    scanning=true; issues=[]; $('repair-issues').replaceChildren(); $('repair-scan').disabled=true; $('repair-stop').disabled=false;
    let cursor=null, count=0;
    try { do {
      const d=await api(base+'/integrity?limit=10'+(cursor?'&after='+cursor:'')); count+=d.videos; issues.push(...d.issues);
      d.issues.forEach(renderIssue); cursor=d.next; $('repair-status').textContent='فُحصت '+count+' حلقة · '+issues.length+' ملاحظة';
    } while(cursor && scanning); }
    catch(e){$('repair-status').textContent=e.message;}
    finally{scanning=false;$('repair-scan').disabled=false;$('repair-stop').disabled=true;}
  };
  $('repair-stop').onclick=()=>{scanning=false;};
  const normalize=s=>s.toLowerCase().replace(/\.(ass|ssa)$/i,'').replace(/[\s_-]+/g,' ').trim();
  $('repair-sub-files').onchange=()=>{
    matches=[]; const box=$('repair-matches'); box.replaceChildren();
    const used=new Set();
    for(const file of $('repair-sub-files').files) {
      const key=normalize(file.name);
      const found=issues.filter(x=>x.subtitle_id && [x.subtitle_id,x.video_id,x.title].some(v=>normalize(v)===key));
      if(found.length===1 && !used.has(found[0].subtitle_id)) {
        used.add(found[0].subtitle_id); matches.push({file,id:found[0].subtitle_id});
        box.append(el('div',file.name+' ← '+found[0].title+' · '+found[0].quality,'repair-row'));
      } else box.append(el('div',file.name+' · لا توجد مطابقة فريدة','repair-row'));
    }
    $('repair-sub-apply').disabled=!matches.length;
  };
  $('repair-sub-apply').onclick=async()=>{
    if(!confirm('رفع '+matches.length+' ترجمة مطابقة؟')) return;
    $('repair-sub-apply').disabled=true; let ok=0, failed=0;
    for(const m of matches){try{await restore(m.id,m.file);ok++;}catch(e){failed++;}}
    $('repair-sub-status').textContent='تمت '+ok+' · فشل '+failed+'، أعد الفحص للمراجعة.'; matches=[];
  };
  const qualities=['360p','480p','720p','1080p','1440p','2160p'];
  for(const id of ['repair-left','repair-right']) for(const q of qualities) $(id).append(new Option(q,q));
  $('repair-left').value='1080p'; $('repair-right').value='720p';
  const video=()=>{const id=$('repair-video').value.trim();if(!/^[a-f\d]{8}-(?:[a-f\d]{4}-){3}[a-f\d]{12}$/i.test(id))throw new Error('أدخل معرّف فيديو صالحًا');return id;};
  $('repair-compare').onclick=async()=>{
    const box=$('repair-compare-result');box.textContent='جارٍ استخراج العينات…';
    try {const d=await api(base+'/video/'+video()+'/compare',{left:$('repair-left').value,right:$('repair-right').value});box.replaceChildren();
      for(const s of d.samples){box.append(el('p',s.seconds+' ث · SSIM '+s.ssim));const frames=el('div',null,'repair-frames');
        s.images.forEach((img,i)=>{const f=el('figure'),p=el('img');p.src='data:image/png;base64,'+img;p.alt=d.qualities[i];f.append(p,el('figcaption',d.qualities[i]));frames.append(f);});box.append(frames);}
    }catch(e){box.textContent=e.message;}
  };
  $('repair-history').onclick=async()=>{
    const box=$('repair-history-result');box.textContent='جارٍ التحميل…';
    try {const id=video(), d=await api(base+'/video/'+id+'/changes');box.replaceChildren();
      for(const x of d.items){const row=el('div',null,'repair-row');row.append(el('span',new Date(x.at).toLocaleString()+' · '+x.action+' · '+(x.quality||'')));
        if(x.action==='VIDEO_QUALITY_RESTORED')row.append(button('معاينة التراجع',async()=>{
          try{const url=base+'/video/'+id+'/history/'+x.id+'/undo';const p=await api(url,{});
            if(confirm('حذف الجودة المستعادة '+p.quality+'؟')){await api(url,{confirm:'DELETE',preview_digest:p.preview_digest});$('repair-history').click();}}
          catch(e){row.append(el('span',e.message));}
        }));box.append(row);}
      if(!d.items.length)box.textContent='لا توجد تغييرات مسجلة.';
    }catch(e){box.textContent=e.message;}
  };
  for(const q of qualities){const label=el('label',null,'repair-check'),input=el('input');input.type='checkbox';input.value=q;label.append(input,el('span',q));$('schedule-qualities').append(label);}
  const selection=()=>({video_ids:$('schedule-videos').value.trim().split(/[\s,]+/).filter(Boolean),qualities:[...$('schedule-qualities').querySelectorAll('input:checked')].map(x=>x.value)});
  const invalidate=()=>{preview=null;$('schedule-save').disabled=true;};
  for(const id of ['schedule-videos','schedule-qualities','schedule-due'])$(id).addEventListener('input',invalidate);
  async function schedules(){const box=$('schedule-list');try{const d=await api(schedule);box.replaceChildren();
    for(const x of d.items){const row=el('div',null,'repair-row');row.append(el('span',new Date(x.due).toLocaleString()+' · '+x.status+' · '+x.count));
      if(x.status==='pending')row.append(button('إلغاء الجدولة',async()=>{try{await api(schedule+'/'+x.id+'/cancel',{});await schedules();}catch(e){row.append(el('span',e.message));}}));box.append(row);}}
    catch(e){box.textContent=e.message;}}
  $('schedule-preview').onclick=async()=>{invalidate();try{preview=await api(schedule+'/preview',selection());
    $('schedule-status').textContent=preview.count+' جودة · '+(preview.bytes/1024**3).toFixed(2)+' GiB · غير مؤهل '+preview.skipped;
    $('schedule-save').disabled=!preview.count || !!preview.skipped;
  }catch(e){$('schedule-status').textContent=e.message;}};
  $('schedule-save').onclick=async()=>{if(!preview || !$('schedule-due').value || !confirm('تأكيد حذف الجودات في الموعد المحدد؟'))return;
    try{await api(schedule,{...selection(),due:new Date($('schedule-due').value).toISOString(),digest:preview.digest,confirm:'DELETE'});
      invalidate();$('schedule-status').textContent='تمت الجدولة';await schedules();}catch(e){invalidate();$('schedule-status').textContent=e.message;}};
  schedules();
})();
