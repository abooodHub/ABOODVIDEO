document.addEventListener('DOMContentLoaded', () => {
    const button = document.getElementById('sd-open-quality');
    const section = document.getElementById('sd-quality-section');
    button?.addEventListener('click', () => {
        if (!section) return;
        section.open = true;
        section.querySelector('summary')?.focus({preventScroll:true});
        section.scrollIntoView({block:'start', behavior:matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
    });
});
