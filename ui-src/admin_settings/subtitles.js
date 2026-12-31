async function loadSubPolicy() {
        if (!subStatus) return;
        try {
            const r = await fetch(subPolicyUrl, {cache:'no-store'});
            if (!r.ok) throw new Error();
            const p = await r.json();
            document.getElementById('sub-protect').checked = p.enabled;
            document.getElementById('sub-dialogue-styles').value = p.dialogue_styles.join(', ');
        } catch (_) { subStatus.textContent = 'تعذر تحميل سياسة الترجمة'; }
    }
    document.getElementById('sub-policy-save')?.addEventListener('click', async () => {
        try {
            const body = {enabled:document.getElementById('sub-protect').checked,
                allow_font_choice:false,
                dialogue_styles:document.getElementById('sub-dialogue-styles').value.split(',').map(x=>x.trim()).filter(Boolean)};
            const r = await fetch(subPolicyUrl, {method:'PUT', headers:{'Content-Type':'application/json','X-CSRF-Token':csrf()}, body:JSON.stringify(body)});
            if (!r.ok) throw new Error();
            subStatus.textContent = 'تم حفظ السياسة';
        } catch (_) { subStatus.textContent = 'تعذر حفظ السياسة'; }
    });
    loadSubPolicy();
