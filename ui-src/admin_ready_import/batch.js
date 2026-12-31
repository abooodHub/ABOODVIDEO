async function runQueue(items = queue) {
    if (active || !items.length) return;
    if (items !== queue) { queue = items; queueCursor = 0; }
    active = true; paused = false; stopRequested = false;
    startButton.disabled = true; pauseButton.disabled = false; cancelButton.disabled = false;
    resultNode.replaceChildren();
    while (queueCursor < queue.length) {
      const item = queue[queueCursor];
      if (item.status === 'READY') { queueCursor += 1; continue; }
      item.status = window.AVi18n.t('جارٍ الرفع'); if (item.stateNode) item.stateNode.textContent = item.status;
      try {
        const result = await uploadOne(item);
        if (result.paused) {
          item.status = stopRequested ? window.AVi18n.t('ملغى') : window.AVi18n.t('متوقف مؤقتًا');
          if (stopRequested && result.uploadId) {
            try { await api(`/api/v1/admin/videos/direct-import/resumable/${result.uploadId}`, {method:'DELETE'}); } catch (_) {}
            localStorage.removeItem(safeKey(item.file)); item.uploadId = null;
          }
          if (item.stateNode) item.stateNode.textContent = item.status;
          if (stopRequested) { for (let i=queueCursor+1;i<queue.length;i++) { if (queue[i].status === 'انتظار') { queue[i].status=window.AVi18n.t('لم يبدأ'); queue[i].stateNode.textContent=queue[i].status; } } }
          break;
        }
        item.status = 'READY'; item.result = result;
        if (item.stateNode) item.stateNode.textContent = window.AVi18n.t('READY · بدون تحويل');
        setStatus(result.media_type === 'mkv' ? window.AVi18n.t('تم التخزين الخاص · READY · MKV للتنزيل؛ التشغيل داخل المتصفح يعتمد على دعمه للصيغة.') : window.AVi18n.t('تم التحقق والتسجيل · READY · بدون تحويل'));
        const link = document.createElement('a'); link.className='btn btn-primary ready-upload-result-link';
        link.href = result.media_type === 'mkv' ? result.download_path : result.playback_path;
        link.textContent = `${item.originalName}: ${result.media_type === 'mkv' ? window.AVi18n.t('تنزيل خاص') : window.AVi18n.t('فتح الفيديو')}`;
        resultNode.append(link);
        queueCursor += 1;
        progressNode.value = Math.min(99, queue.reduce((sum, candidate) => sum + (candidate.status === 'READY' ? candidate.file.size : 0),0) / Math.max(1,queue.reduce((sum,candidate)=>sum+candidate.file.size,0))*100);
      } catch (error) {
        item.status = window.AVi18n.tpl`فشل: ${window.AVi18n.t(error.message)}`;
        if (error.status >= 400 && error.status < 500 && item.uploadId) {
          try { await api(`/api/v1/admin/videos/direct-import/resumable/${item.uploadId}`, {method:'DELETE'}); } catch (_) {}
          localStorage.removeItem(safeKey(item.file)); item.uploadId=null;
        }
        if (item.stateNode) item.stateNode.textContent = item.status;
        if (item.retryButton) item.retryButton.hidden = false;
        queueCursor += 1; // isolate this failure; other queued files continue
      }
    }
    active = false; currentItem = null;
    startButton.disabled = queue.length === 0;
    pauseButton.disabled = true; cancelButton.disabled = false;
    if (!paused && !stopRequested && queue.every(item => item.status === 'READY')) {
      progressNode.value = 100;
      if (queue.length === 1 && queue[0].result?.media_type === 'mkv') setStatus(window.AVi18n.t('تم التخزين الخاص · READY · MKV للتنزيل؛ التشغيل داخل المتصفح يعتمد على دعمه للصيغة.'));
      else setStatus(window.AVi18n.tpl`تم التحقق والتسجيل · اكتمل ${queue.length} فيديو · READY · بدون تحويل`);
    } else if (paused) setStatus(window.AVi18n.t('توقف مؤقتًا؛ أعد الضغط على الاستئناف لمتابعة الجزء الحالي.'));
    else if (stopRequested) setStatus(window.AVi18n.t('أوقف الطابور؛ الملفات المكتملة بقيت مسجلة والملفات غير المكتملة لم تُنشر.'));
  }

  async function retryItem(item) {
    if (active) return;
    item.status = window.AVi18n.t('انتظار'); item.retryButton.hidden = true; item.stateNode.textContent = item.status;
    await runQueue([item]);
  }

  const readyCard = byId('ready-import-card');
  ['dragenter','dragover'].forEach(type => readyCard.addEventListener(type,event=>{event.preventDefault();readyCard.classList.add('is-drag-over');}));
  ['dragleave','drop'].forEach(type => readyCard.addEventListener(type,event=>{event.preventDefault();readyCard.classList.remove('is-drag-over');}));
  readyCard.addEventListener('drop',event=>{
    const files=Array.from(event.dataTransfer?.files||[]);
    if(!files.length)return;
    if(files.some(file=>!['zip','mp4','mkv'].includes(file.name.split('.').pop().toLowerCase()))){setStatus(window.AVi18n.t('صيغة غير مدعومة. استخدم HLS ZIP أو MP4 أو MKV للتنزيل.'));return;}
    queue=files.map(file=>({file,originalName:file.name,isFolder:false,status:window.AVi18n.t('انتظار')}));queueCursor=0;progressNode.value=0;resultNode.replaceChildren();drawQueue();setStatus(window.AVi18n.tpl`تمت إضافة ${queue.length} ملف إلى طابور الرفع.`);
  });

  byId('ready-single-picker').addEventListener('click',()=>{fileInput.multiple=false;fileInput.click();});
  byId('ready-batch-picker').addEventListener('click',()=>{fileInput.multiple=true;fileInput.click();});
  fileInput.addEventListener('change',()=>{
    const files=Array.from(fileInput.files||[]);
    queue=files.map(file=>({file,originalName:file.name,isFolder:false,status:window.AVi18n.t('انتظار')}));
    queueCursor=0;progressNode.value=0;resultNode.replaceChildren();drawQueue();
    setStatus(queue.length>1?window.AVi18n.tpl`طابور جاهز: ${queue.length} فيديوهات. كل ملف يُسجل مستقلًا.`:queue.length?window.AVi18n.t('الملف جاهز للرفع.'):window.AVi18n.t('لم يتم اختيار ملف.'));
  });
