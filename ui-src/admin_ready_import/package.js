async function makeFolderPackage(files,folderName){
    if(!files.length||files.length>MAX_FILES)throw new Error(window.AVi18n.tpl`عدد الملفات يجب أن يكون بين 1 و${MAX_FILES}.`);
    const prefix=files[0].webkitRelativePath.split('/')[0];
    const entries=[];const seen=new Set();let total=0;
    for(const file of files){const full=file.webkitRelativePath||file.name;const parts=full.split('/');if(parts[0]!==prefix||parts.length<2)throw new Error(window.AVi18n.t('اختر مجلد HLS واحدًا فقط.'));const name=parts.slice(1).join('/');if(!/^[A-Za-z0-9][A-Za-z0-9._/-]{0,254}$/.test(name)||name.split('/').some(part=>!part||part==='.'||part==='..'))throw new Error(window.AVi18n.tpl`مسار غير مدعوم داخل الحزمة: ${name}`);if(seen.has(name.toLowerCase()))throw new Error(window.AVi18n.tpl`اسم مكرر داخل مجلد HLS: ${name}`);seen.add(name.toLowerCase());if(!['.m3u8','.ts','.m4s','.mp4','.m4a','.aac','.key','.vtt'].includes(name.slice(name.lastIndexOf('.')).toLowerCase()))throw new Error(window.AVi18n.tpl`امتداد HLS غير مدعوم: ${name}`);total+=file.size;if(total>MAX_BYTES||file.size>0xffffffff)throw new Error(window.AVi18n.t('تجاوز مجلد HLS حد الحجم الآمن 2 GiB.'));entries.push({name,file});}
    if(!seen.has('master.m3u8'))throw new Error(window.AVi18n.t('يجب أن يحتوي جذر المجلد المحدد على master.m3u8.'));
    folderStatus.textContent=window.AVi18n.tpl`فحص ${entries.length} ملفًا · ${formatBytes(total)} · حساب سلامة ZIP…`;
    const parts=[],central=[];let offset=0;
    for(let i=0;i<entries.length;i++){
      const entry=entries[i];const crc=await fileCrc(entry.file,read=>{folderStatus.textContent=window.AVi18n.tpl`فحص الملف ${i+1}/${entries.length} · ${entry.name} · ${formatBytes(read)} / ${formatBytes(entry.file.size)} · الإجمالي ${formatBytes(total)}`;});
      const local=zipLocalHeader(entry.name,crc,entry.file.size);parts.push(local,entry.file);central.push(zipCentralHeader(entry.name,crc,entry.file.size,offset));offset+=local.length+entry.file.size;
      if(offset>0xffffffff)throw new Error(window.AVi18n.t('حزمة HLS أكبر من حد ZIP الآمن.'));
    }
    const centralOffset=offset;let centralSize=0;for(const record of central){parts.push(record);centralSize+=record.length;}
    parts.push(zipEnd(entries.length,centralSize,centralOffset));
    folderStatus.textContent=window.AVi18n.tpl`تم تجهيز ${entries.length} ملفًا (${formatBytes(total)}) مع الحفاظ على المسارات؛ سيجري التحقق النهائي على الخادم.`;
    return new File(parts,`${folderName.replace(/[^A-Za-z0-9._-]/g,'_')||'hls'}.hlsfolder.zip`,{type:'application/zip',lastModified:Date.now()});
  }
  byId('ready-folder-picker').addEventListener('click',()=>folderInput.click());
  folderInput.addEventListener('change',async()=>{
    try{
      const files=Array.from(folderInput.files||[]);if(!files.length)return;
      const first=files[0].webkitRelativePath||'';const folderName=first.split('/')[0]||'hls';
      setStatus(window.AVi18n.t('التحقق من مجلد HLS وإنشاء حزمة نقل بدون تعديل ملفات الوسائط…'));
      const file=await makeFolderPackage(files,folderName);
      queue=[{file,originalName:window.AVi18n.tpl`مجلد HLS: ${folderName}`,fileCount:files.length,isFolder:true,status:window.AVi18n.t('انتظار')}];queueCursor=0;progressNode.value=0;resultNode.replaceChildren();drawQueue();setStatus(window.AVi18n.tpl`تم تجهيز مجلد HLS (${files.length} ملفًا، ${formatBytes(files.reduce((s,f)=>s+f.size,0))}). اضغط بدء الرفع.`);
    }catch(error){folderStatus.textContent=window.AVi18n.tpl`تعذر تجهيز المجلد: ${window.AVi18n.t(error.message)}`;setStatus(window.AVi18n.t('لم يبدأ الرفع بسبب خطأ في مجلد HLS.'));}
  });

  startButton.addEventListener('click',()=>runQueue());
  pauseButton.addEventListener('click',()=>{paused=true;request?.abort();setStatus(window.AVi18n.t('جارٍ الإيقاف عند حدود الجزء الحالي؛ الجلسة قابلة للاستئناف.'));});
  cancelButton.addEventListener('click',async()=>{
    if(active){stopRequested=true;request?.abort();return;}
    const pending=queue.find(item=>item.uploadId);
    if(pending){try{await api(`/api/v1/admin/videos/direct-import/resumable/${pending.uploadId}`,{method:'DELETE'});localStorage.removeItem(safeKey(pending.file));pending.uploadId=null;pending.status=window.AVi18n.t('ملغى');pending.stateNode.textContent=pending.status;}catch(error){setStatus(window.AVi18n.tpl`تعذر إلغاء الجلسة: ${window.AVi18n.t(error.message)}`);return;}}
    setStatus(window.AVi18n.t('أُلغيت جلسة الرفع غير المكتملة؛ الفيديوهات المسجلة لا تتأثر.'));
  });

  const serverSelect=byId('server-import-select'),serverStatus=byId('server-import-status'),serverResult=byId('server-import-result'),serverStart=byId('server-import-start');
  byId('server-import-refresh').addEventListener('click',async()=>{
    serverStatus.textContent=window.AVi18n.t('جارٍ فحص مجلد ABOODVIDEO المسموح فقط…');serverStart.disabled=true;serverSelect.replaceChildren();
    try{const {items}=await api('/api/v1/admin/videos/direct-import/server-items');serverSelect.add(new Option(items.length?window.AVi18n.tpl`اختر ملفًا (${items.length})`:window.AVi18n.t('لا توجد ملفات جاهزة'),''));for(const item of items){const option=new Option(`${item.name} · ${item.media_type.toUpperCase()} · ${formatBytes(item.size_bytes)}${item.file_count?window.AVi18n.tpl` · ${item.file_count} ملف`:''}`,item.name);serverSelect.add(option);}serverStart.disabled=!items.length;serverStatus.textContent=items.length?window.AVi18n.tpl`عُثر على ${items.length} عنصر داخل مجلد الاستيراد المخصص.`:window.AVi18n.t('مجلد الاستيراد المخصص فارغ أو لا يحتوي ملفات صالحة.');}catch(error){serverSelect.add(new Option(window.AVi18n.t('تعذر عرض الملفات'),''));serverStatus.textContent=window.AVi18n.tpl`تعذر فحص مجلد الاستيراد: ${window.AVi18n.t(error.message)}`;}
  });
  serverSelect.addEventListener('change',()=>{serverStart.disabled=!serverSelect.value;});
  serverStart.addEventListener('click',async()=>{
    if(!serverSelect.value)return;serverStart.disabled=true;serverStatus.textContent=window.AVi18n.t('جارٍ التحقق من المسارات والبصمات والتسجيل…');serverResult.replaceChildren();
    try{const imported=await api('/api/v1/admin/videos/direct-import/server',{method:'POST',body:JSON.stringify({name:serverSelect.value}),headers:{'Content-Type':'application/json'}});serverStatus.textContent=window.AVi18n.tpl`تم الاستيراد والتحقق · READY · ${imported.media_type.toUpperCase()} · بدون تحويل`;const link=document.createElement('a');link.className='btn btn-primary';link.href=imported.playback_path;link.textContent=window.AVi18n.t('فتح الفيديو في ABOODVIDEO');serverResult.append(link);}catch(error){serverStatus.textContent=window.AVi18n.tpl`تعذر الاستيراد: ${window.AVi18n.t(error.message)}`;}finally{serverStart.disabled=!serverSelect.value;}
  });
