(() => {
  'use strict';
  const panel = document.getElementById('bulk-restore');
  if (!panel) return;
  const get = name => document.getElementById('bulk-restore-' + name);
  const series = get('series'), folder = get('folder'), rows = get('rows');
  const confirm = get('confirm'), start = get('start'), stop = get('stop');
  const status = get('status'), progress = get('progress'), suggestions = get('episodes');
  const qualities = new Set(['360p','480p','720p','1080p','1440p','2160p']);
  const root = '/api/v1/admin/quality-settings';
  let episodes = [], groups = [], labels = new Map(), initialized = false;
  let running = false, stopping = false, loading = false, sequence = 0;
  const make = (tag, text) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    return node;
  };
  const say = text => { status.textContent = text; };
  async function json(path) {
    const response = await fetch(root + path, {credentials:'same-origin', cache:'no-store'});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'تعذر تحميل البيانات');
    return data;
  }
  const label = ep => (ep.season == null ? '' : 'S' + String(ep.season).padStart(2,'0') + ' ')
    + (ep.episode == null ? '' : 'E' + String(ep.episode).padStart(3,'0') + ' ')
    + ep.title + ' · ' + ep.id;
  function update() {
    start.disabled = running || loading || !confirm.checked ||
      !groups.some(g => g.video && g.parts.some(p => p.checked && !p.done && g.video.missing.includes(p.quality)));
    stop.disabled = !running || stopping;
    series.disabled = running || loading;
    folder.disabled = running || loading || !series.value || !episodes.length;
    confirm.disabled = running;
    for (const g of groups) {
      if (g.input) g.input.disabled = running;
      for (const p of g.parts) if (p.check) {
        p.check.disabled = running || p.done || !p.valid || !g.video || !g.video.missing.includes(p.quality);
      }
    }
  }
  function reset() {
    groups = []; rows.replaceChildren(); folder.value = ''; confirm.checked = false;
    progress.hidden = true; update();
  }
  panel.addEventListener('toggle', async () => {
    if (!panel.open || initialized) return;
    initialized = true; say('جارٍ تحميل الأعمال…');
    try {
      const data = await json('/restore-catalog');
      for (const name of data.series) series.add(new Option(name, name));
      say('اختر العمل الذي تنتمي إليه الملفات.');
    } catch (error) { initialized = false; say(error.message); }
  });
  series.addEventListener('change', async () => {
    const token = ++sequence;
    episodes = []; labels.clear(); suggestions.replaceChildren(); reset();
    if (!series.value) return;
    loading = true; update(); say('جارٍ تحميل الحلقات…');
    try {
      const data = await json('/restore-catalog/episodes?name=' + encodeURIComponent(series.value));
      if (token !== sequence) return;
      episodes = data.episodes;
      const fragment = document.createDocumentFragment();
      for (const ep of episodes) {
        const key = label(ep);
        labels.set(key, ep);
        fragment.append(new Option(key, key));
      }
      suggestions.append(fragment);
      say('اختر مجلد الإخراج الذي يحتوي على مجلدات الحلقات والجودات.');
    } catch (error) { say(error.message); }
    finally { if (token === sequence) { loading = false; update(); } }
  });
  function matchEpisode(path) {
    const parts = path.split('/');
    let episode = null, season = null;
    for (const part of parts) {
      const pair = part.match(/(?:^|[^a-z0-9])s(\d{1,3})[ ._-]*e(\d{1,4})(?:$|[^0-9])/i);
      if (pair) { season = Number(pair[1]); episode = Number(pair[2]); continue; }
      const ep = part.match(/^(?:episode|ep|e|الحلقة|حلقة)[ ._-]*(\d{1,4})(?:$|[ ._(-])/i);
      const sn = part.match(/^(?:season|s|الموسم|موسم)[ ._-]*(\d{1,3})(?:$|[ ._(-])/i);
      if (ep) episode = Number(ep[1]);
      if (sn) season = Number(sn[1]);
    }
    if (episode == null) return null;
    const found = episodes.filter(e => e.episode === episode && (season == null || e.season === season));
    return found.length === 1 ? found[0] : null;
  }
  folder.addEventListener('change', async () => {
    groups = []; rows.replaceChildren(); confirm.checked = false; progress.hidden = true;
    const files = new Map();
    for (const file of folder.files) {
      const path = file.webkitRelativePath || file.name;
      files.set(path, file);
    }
    const grouped = new Map();
    for (const [path, file] of files) {
      const parts = path.split('/');
      if (parts.pop() !== 'index.m3u8' || parts.length < 1) continue;
      const quality = parts.pop();
      if (!qualities.has(quality)) continue;
      const epPath = parts.join('/');
      if (!grouped.has(epPath)) grouped.set(epPath, {path:epPath, video:matchEpisode(epPath), parts:[]});
      const part = {quality, files:[], valid:false, checked:true, done:false};
      grouped.get(epPath).parts.push(part);
      try {
        if (file.size > 1024 * 1024) throw new Error();
        const lines = (await file.text()).split(/\r?\n/).map(s => s.trim()).filter(Boolean);
        const names = lines.filter(s => !s.startsWith('#'));
        if (!names.length || new Set(names).size !== names.length ||
            names.some(n => !/^[A-Za-z0-9_-][A-Za-z0-9_.-]*\.ts$/.test(n))) throw new Error();
        part.files = [file, ...names.map(n => files.get(parts.concat(quality, n).join('/')))];
        part.valid = part.files.every(Boolean);
      } catch (_) {}
    }
    groups = [...grouped.values()];
    render();
    say(groups.length ? 'راجع الحلقات والجودات المحددة قبل البدء.' : 'لم يُعثر على مجلدات جودة تحتوي على index.m3u8.');
  });
  function render() {
    rows.replaceChildren();
    for (const g of groups) {
      const row = make('div'); row.className = 'bulk-restore-row';
      row.append(make('span', g.path));
      const input = make('input');
      input.setAttribute('list', 'bulk-restore-episodes');
      input.setAttribute('aria-label', 'الحلقة المطابقة');
      input.placeholder = 'اختر الحلقة المطابقة';
      if (g.video) input.value = label(g.video);
      g.input = input;
      input.addEventListener('change', () => {
        g.video = labels.get(input.value) || null;
        for (const p of g.parts) if (!p.done) p.checked = true;
        confirm.checked = false; refreshGroup(g); update();
      });
      row.append(input);
      const options = make('div'); options.className = 'bulk-restore-controls';
      for (const p of g.parts) {
        const wrap = make('label'), check = make('input'), text = make('small');
        check.type = 'checkbox'; check.checked = p.checked; p.check = check; p.note = text;
        check.addEventListener('change', () => { p.checked = check.checked; confirm.checked = false; update(); });
        wrap.append(check, make('span', p.quality), text); options.append(wrap);
      }
      row.append(options); rows.append(row); refreshGroup(g);
    }
    update();
  }
  function refreshGroup(g) {
    for (const p of g.parts) {
      const missing = !!g.video && g.video.missing.includes(p.quality);
      p.check.checked = p.checked && missing && p.valid;
      p.checked = p.check.checked;
      p.note.textContent = p.done ? 'تمت' : !p.valid ? 'ملفات ناقصة' : !g.video ? 'تحتاج مطابقة'
        : missing ? 'محذوفة' : 'غير محذوفة';
    }
  }
  // ZIP stored entries. Read CRC in chunks and keep media as Blob parts.
  const crcTable = new Uint32Array(256);
  for (let i=0; i<256; i++) {
    let c=i;
    for (let k=0;k<8;k++) c=(c&1) ? 0xedb88320^(c>>>1) : c>>>1;
    crcTable[i]=c>>>0;
  }
  async function crc(file) {
    let c=0xffffffff;
    for (let pos=0; pos<file.size; pos+=1024*1024) {
      const data=new Uint8Array(await file.slice(pos,pos+1024*1024).arrayBuffer());
      for (const b of data) c=crcTable[(c^b)&255]^(c>>>8);
    }
    return (c^0xffffffff)>>>0;
  }
  function header(size) {
    const bytes=new Uint8Array(size), view=new DataView(bytes.buffer);
    return {bytes, u16:(at,n)=>view.setUint16(at,n,true), u32:(at,n)=>view.setUint32(at,n,true)};
  }
  async function zip(files, forceZip64 = false) {
    const local=[], central=[];
    let offset=0, centralSize=0;
    const total=files.reduce((n,f)=>n+f.size,0);
    if(files.length>5001 || total>8*1024**3) throw new Error('الجودة تتجاوز حد 8 GiB.');
    const zip64=forceZip64 || total+files.length*600+1024>=0xffffffff;
    function extra(values) {
      const bytes=new Uint8Array(4+values.length*8), view=new DataView(bytes.buffer);
      view.setUint16(0,1,true); view.setUint16(2,values.length*8,true);
      values.forEach((v,i)=>view.setBigUint64(4+i*8,BigInt(v),true));
      return bytes;
    }
    for(const file of files) {
      const name=new TextEncoder().encode(file.name), checksum=await crc(file);
      const le=zip64?extra([file.size,file.size]):new Uint8Array();
      const ce=zip64?extra([file.size,file.size,offset]):new Uint8Array();
      const h=header(30);
      h.u32(0,0x04034b50); h.u16(4,zip64?45:20); h.u16(6,0x800); h.u16(12,33);
      h.u32(14,checksum); h.u32(18,zip64?0xffffffff:file.size); h.u32(22,zip64?0xffffffff:file.size);
      h.u16(26,name.length); h.u16(28,le.length);
      const c=header(46);
      c.u32(0,0x02014b50); c.u16(4,zip64?45:20); c.u16(6,zip64?45:20); c.u16(8,0x800); c.u16(14,33);
      c.u32(16,checksum); c.u32(20,zip64?0xffffffff:file.size); c.u32(24,zip64?0xffffffff:file.size);
      c.u16(28,name.length); c.u16(30,ce.length); c.u32(42,zip64?0xffffffff:offset);
      local.push(h.bytes,name,le,file); central.push(c.bytes,name,ce);
      offset+=30+name.length+le.length+file.size; centralSize+=46+name.length+ce.length;
    }
    const end=header(22), tail=[];
    if(zip64) {
      const record=new Uint8Array(56), r=new DataView(record.buffer);
      r.setUint32(0,0x06064b50,true); r.setBigUint64(4,44n,true);
      r.setUint16(12,45,true); r.setUint16(14,45,true);
      r.setBigUint64(24,BigInt(files.length),true); r.setBigUint64(32,BigInt(files.length),true);
      r.setBigUint64(40,BigInt(centralSize),true); r.setBigUint64(48,BigInt(offset),true);
      const locator=new Uint8Array(20), l=new DataView(locator.buffer);
      l.setUint32(0,0x07064b50,true); l.setBigUint64(8,BigInt(offset+centralSize),true); l.setUint32(16,1,true);
      tail.push(record,locator);
    }
    end.u32(0,0x06054b50); end.u16(8,zip64?0xffff:files.length); end.u16(10,zip64?0xffff:files.length);
    end.u32(12,zip64?0xffffffff:centralSize); end.u32(16,zip64?0xffffffff:offset);
    return new Blob([...local,...central,...tail,end.bytes], {type:'application/zip'});
  }
  const chunkSize=16*1024*1024;
  const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  function csrf() {
    const name=document.body.dataset.csrfCookieName || 'aboodvideo_csrf';
    const cookie=document.cookie.split('; ').find(x=>x.startsWith(name+'='));
    return cookie ? decodeURIComponent(cookie.slice(name.length+1)) : '';
  }
  async function sessionRequest(path, method='GET', body) {
    const headers={'X-CSRF-Token':csrf()};
    if(body instanceof Blob) headers['Content-Type']='application/octet-stream';
    else if(body !== undefined) headers['Content-Type']='application/json';
    const response=await fetch('/api/v1/admin/quality-review/restore-sessions'+path,{
      method, credentials:'same-origin', cache:'no-store', headers,
      ...(body===undefined?{}:{body:body instanceof Blob?body:JSON.stringify(body)})
    });
    const data=await response.json().catch(()=>({}));
    if(!response.ok) {
      const error=new Error(typeof data.detail==='string'?data.detail:'فشل الطلب ('+response.status+')');
      error.status=response.status; throw error;
    }
    return data;
  }
  async function archiveDigest(blob) {
    if(!crypto?.subtle) throw new Error('الاستعادة المجزأة تتطلب اتصال HTTPS.');
    const hashes=new Uint8Array(Math.ceil(blob.size/chunkSize)*32);
    for(let pos=0,i=0;pos<blob.size;pos+=chunkSize,i++) {
      const bytes=await blob.slice(pos,pos+chunkSize).arrayBuffer();
      hashes.set(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),i*32);
    }
    return [...new Uint8Array(await crypto.subtle.digest('SHA-256',hashes))]
      .map(n=>n.toString(16).padStart(2,'0')).join('');
  }
  async function upload(video, part, blob) {
    const sha256=await archiveDigest(blob);
    const session=await sessionRequest('', 'POST', {video_id:video.id,quality:part.quality,
      size:blob.size,sha256,digest_mode:'chunk16-v1'});
    if(session.state==='complete') return;
    const path='/'+session.session_id;
    let offset=session.offset, retries=0;
    while(offset<blob.size) {
      if(!Number.isSafeInteger(offset) || offset<0) throw new Error('موضع رفع غير صالح.');
      progress.value=completed+offset/blob.size;
      say('جارٍ رفع '+video.title+' · '+part.quality+' · '+Math.round(100*offset/blob.size)+'%');
      try {
        const result=await sessionRequest(path+'/chunk?offset_bytes='+offset,'PUT',blob.slice(offset,offset+chunkSize));
        if(result.offset!==Math.min(offset+chunkSize,blob.size)) throw new Error('موضع رفع غير مطابق.');
        offset=result.offset; retries=0;
      } catch(error) {
        if((error.status && ![408,409,429,500,502,503,504,520,522,524].includes(error.status)) || ++retries>5) throw error;
        await delay(Math.min(15000,1000*2**retries));
        try { const state=await sessionRequest(path); offset=state.offset; } catch(_) {}
      }
    }
    say('اكتمل الرفع، جارٍ التحقق من '+video.title+' · '+part.quality);
    for(let attempt=0;attempt<6;attempt++) {
      try {
        const result=await sessionRequest(path+'/finalize','POST');
        if(result.restored) return;
      } catch(error) {
        if(error.status && ![408,409,429,500,502,503,504,520,522,524].includes(error.status)) throw error;
      }
      await delay(Math.min(15000,1000*2**attempt));
      try { if((await sessionRequest(path)).state==='complete') return; } catch(_) {}
    }
    throw new Error('تعذر تأكيد الاستعادة. أعد اختيار المجلد للمتابعة.');
  }
  let completed=0;
  confirm.addEventListener('change', update);
  stop.addEventListener('click',()=>{ stopping=true; say('سيتوقف الرفع بعد الجودة الحالية.'); update(); });
  start.addEventListener('click',async()=>{
    const tasks=[], seen=new Set();
    for (const g of groups) for (const p of g.parts) {
      if (!g.video || !p.checked || p.done || !p.valid || !g.video.missing.includes(p.quality)) continue;
      const key=g.video.id+'/'+p.quality;
      if (seen.has(key)) { say('توجد ملفات مكررة لنفس الحلقة والجودة. صحح المطابقة أولًا.'); return; }
      seen.add(key); tasks.push({video:g.video,part:p});
    }
    if (!tasks.length || !confirm.checked) return;
    running=true; stopping=false; completed=0; progress.hidden=false; progress.max=tasks.length; progress.value=0; update();
    let failure=null;
    for (const {video,part} of tasks) {
      if (stopping) break;
      try {
        say('جارٍ تجهيز ' + video.title + ' · ' + part.quality);
        const blob=await zip(part.files);
        say('جارٍ رفع ' + video.title + ' · ' + part.quality);
        await upload(video,part,blob);
        part.done=true; part.note.textContent='تمت'; completed++; progress.value=completed;
      } catch (error) { failure=error.message; part.note.textContent='تعذر'; break; }
    }
    running=false; confirm.checked=false; update();
    say(failure ? 'اكتملت ' + completed + ' جودة. ' + failure
      : stopping ? 'توقفت العملية بعد ' + completed + ' جودة.'
      : 'تمت استعادة ' + completed + ' جودة بنجاح.');
  });
})();
