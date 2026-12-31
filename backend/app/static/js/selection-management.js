document.addEventListener('DOMContentLoaded', () => {
 const root = document.getElementById('selection-management'); if (!root) return;
 const list = document.getElementById('selection-records'), status = document.getElementById('selection-management-status');
 const key = (document.body.dataset.csrfCookieName || 'aboodvideo_csrf') + '=';
 async function request(path, body) {
   const cookie = document.cookie.split('; ').find(c => c.startsWith(key));
   const res = await fetch('/api/v1/admin/series-folders/' + path, {method:body === undefined ? 'GET' : 'POST',
     credentials:'include', cache:'no-store', headers:body === undefined ? {} : {'Content-Type':'application/json','X-CSRF-Token':cookie ? decodeURIComponent(cookie.slice(key.length)) : ''},
     body:body === undefined ? undefined : JSON.stringify(body)});
   const data = await res.json(); if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'تعذر تنفيذ الطلب'); return data;
 }
 async function refresh() {
   const rows = await request('selection-shares'); list.replaceChildren();
   for (const row of rows) {
     const line = document.createElement('p'); line.append(document.createTextNode(new Date(row.created_at).toLocaleString('ar') + ' · ' + (row.revoked ? 'ملغى' : 'رابط محدد') + ' '));
     if (!row.revoked) {
       const button = document.createElement('button'); button.className = 'btn btn-secondary'; button.textContent = 'إلغاء';
       button.onclick = async () => { if (!confirm('إلغاء هذا الرابط؟')) return;
         try { await request('selection-shares/' + row.id + '/revoke', {}); await refresh(); status.textContent = 'تم الإلغاء'; } catch(e) { status.textContent = e.message; } };
       line.append(button);
     }
     list.append(line);
   }
 }
 document.getElementById('selection-revoke-form').onsubmit = async e => {
   e.preventDefault(); if (!confirm('إلغاء الرابط؟')) return;
   try { await request('selection-revoke', {url:document.getElementById('selection-revoke-url').value}); await refresh(); status.textContent = 'تم الإلغاء'; }
   catch(e) { status.textContent = e.message; }
 };
 refresh().catch(e => { status.textContent = e.message; });
});
