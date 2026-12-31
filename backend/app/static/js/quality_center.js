(() => {
  const tr = value => window.AVi18n?.t(value) || value;
  const select=document.getElementById('quality-center-series'), status=document.getElementById('quality-center-status');
  if(select && status) {
    fetch('/api/v1/admin/quality-settings/restore-catalog',{cache:'no-store'}).then(r=>{
      if(!r.ok) throw new Error(); return r.json();
    }).then(data=>{
      for(const name of data.series) select.add(new Option(name,name));
      status.textContent=data.series.length ? '' : tr('لا توجد أعمال جاهزة.');
      const name=new URLSearchParams(location.search).get('s');
      if(name && [...select.options].some(o=>o.value===name)) { select.value=name; select.dispatchEvent(new Event('change')); }
    }).catch(()=>{status.textContent=tr('تعذر تحميل الأعمال. أعد تحميل الصفحة للمحاولة.');});
    select.addEventListener('change',()=>{
      const wrapper=document.getElementById('quality-series-tools');
      if(!select.value) { wrapper.hidden=true; document.dispatchEvent(new Event('abv-series-quality-reset')); return; }
      document.dispatchEvent(new CustomEvent('abv-series-quality',{detail:{name:select.value}}));
    });
  }
})();
