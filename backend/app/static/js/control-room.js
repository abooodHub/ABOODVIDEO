(() => {
 const nav=document.querySelector('#adminSidebar');
 const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 if(nav){
  const current=new URL(location.href);
  if(current.pathname==='/admin/videos' && current.searchParams.get('filter')==='trash'){
   nav.querySelectorAll('.is-active').forEach(a=>{a.classList.remove('is-active');a.removeAttribute('aria-current')});
   const trash=nav.querySelector('[href$="filter=trash"]');
   trash?.classList.add('is-active');trash?.setAttribute('aria-current','page');
  }
  for(const group of nav.querySelectorAll('details')){
   group.addEventListener('toggle',()=>{
    if(group.open&&!reduced.matches)group.querySelector('.console-nav-links')?.animate([{opacity:0,transform:'translateY(-6px)'},{opacity:1,transform:'none'}],{duration:180});
   });
  }
 }
 for(const el of document.querySelectorAll('.brief-value,#periodTotal,#kpiLiveViewers')){
  new MutationObserver(()=>{
   if(!reduced.matches)el.animate([{opacity:.45,transform:'translateY(3px)'},{opacity:1,transform:'none'}],{duration:230});
  }).observe(el,{childList:true,characterData:true,subtree:true});
 }
})();