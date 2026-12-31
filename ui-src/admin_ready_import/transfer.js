function sendChunk(id, offset, blob, item, startedAt) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest(); request = xhr;
      xhr.open('PUT', `/api/v1/admin/videos/direct-import/resumable/${id}?offset=${offset}`);
      xhr.withCredentials = true;
      xhr.setRequestHeader('X-CSRF-Token', csrf());
      xhr.setRequestHeader('Content-Type', 'application/octet-stream');
      xhr.upload.onprogress = event => {
        if (event.lengthComputable) updateProgress(item, offset + event.loaded, item.file.size);
      };
      xhr.onload = () => { request = null; if (xhr.status >= 200 && xhr.status < 300) resolve(JSON.parse(xhr.responseText)); else { let message=`HTTP ${xhr.status}`;try{message=window.AVi18n.t(JSON.parse(xhr.responseText).detail)||message;}catch(_){} const error=new Error(message);error.status=xhr.status;reject(error); } };
      xhr.onerror = () => { request = null; reject(new Error(window.AVi18n.t('انقطع الاتصال؛ ستتم متابعة الأجزاء التي أكدها الخادم.'))); };
      xhr.onabort = () => { request = null; reject(new Error(paused ? window.AVi18n.t('تم الإيقاف المؤقت.') : window.AVi18n.t('تم إيقاف الجزء الحالي.'))); };
      item.lastTick = startedAt; item.lastSent = offset;
      xhr.send(blob);
    });
  }

  async function uploadOne(item) {
    currentItem = item;
    const key = safeKey(item.file);
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(key) || 'null'); } catch (_) { localStorage.removeItem(key); }
    let uploadId = saved?.uploadId || null;
    item.uploadId = uploadId;
    if (uploadId) {
      const state = await api(`/api/v1/admin/videos/direct-import/resumable/${uploadId}`);
      if (state.size !== item.file.size) throw new Error(window.AVi18n.t('ملف الرفع المحفوظ لا يطابق الملف المحدد.'));
    } else {
      const suffix = item.isFolder ? '.hlsfolder.zip' : item.file.name;
      const session = await api('/api/v1/admin/videos/direct-import/resumable', {method:'POST', body:JSON.stringify({filename:suffix, size:item.file.size, folder_hls:item.isFolder}), headers:{'Content-Type':'application/json'}});
      uploadId = session.upload_id; item.uploadId = uploadId;
      localStorage.setItem(key, JSON.stringify({uploadId}));
    }
    let retries = 0;
    while (!paused && !stopRequested) {
      const state = await api(`/api/v1/admin/videos/direct-import/resumable/${uploadId}`);
      const offset = state.offset;
      if (offset >= item.file.size) break;
      const end = Math.min(offset + CHUNK, item.file.size);
      try {
        await sendChunk(uploadId, offset, item.file.slice(offset, end), item, Date.now());
        retries = 0;
      } catch (error) {
        if (paused || stopRequested) break;
        retries += 1;
        if (retries > 3) throw error;
        setStatus(window.AVi18n.tpl`تعذر تأكيد جزء ${retries}/3؛ استرجاع الإزاحة ثم إعادة المحاولة…`);
      }
    }
    if (paused || stopRequested) return {paused:true, uploadId};
    setStatus(window.AVi18n.t('اكتمل نقل البيانات؛ يجري فحص الملفات والتسجيل…'));
    const imported = await api(`/api/v1/admin/videos/direct-import/resumable/${uploadId}/finalize`, {method:'POST'});
    localStorage.removeItem(key); item.uploadId = null;
    return imported;
  }
