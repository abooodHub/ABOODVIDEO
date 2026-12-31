window.abvUploadChunk = function(url, form, csrf, filename) {
 return new Promise((resolve, reject) => {
   const xhr = new XMLHttpRequest(), start = performance.now();
   const label = document.getElementById('upload-diagnostics-live');
   let sentAt = null, last = start;
   xhr.open('POST', url); xhr.withCredentials = true; xhr.setRequestHeader('X-CSRF-Token', csrf);
   xhr.upload.onprogress = e => {
     const now = performance.now(); if (now - last < 250 && !e.lengthComputable) return;
     last = now;
     const speed = e.loaded / Math.max(.001, (now-start)/1000);
     const eta = e.lengthComputable && speed ? Math.ceil((e.total-e.loaded)/speed) : null;
     if (label) label.textContent = filename + ' · نقل ' + (speed/1048576).toFixed(2) + ' MiB/s' +
       (eta === null ? '' : ' · متبقي للجزء ' + eta + ' ث');
   };
   xhr.upload.onload = () => { sentAt = performance.now(); if (label) label.textContent = filename + ' · انتظار استجابة الخادم'; };
   xhr.onload = () => {
     if (label) label.textContent = filename + ' · نقل ' + ((sentAt ?? performance.now()) - start).toFixed(0) +
       ' ms · انتظار الاستجابة ' + (sentAt === null ? 'غير متاح' : (performance.now()-sentAt).toFixed(0) + ' ms');
     if (!xhr.status) { reject(new Error('انقطع الاتصال')); return; }
     resolve(new Response(xhr.responseText, {status:xhr.status}));
   };
   xhr.onerror = xhr.onabort = () => reject(new Error('انقطع الاتصال أثناء الرفع'));
   xhr.send(form);
 });
};
