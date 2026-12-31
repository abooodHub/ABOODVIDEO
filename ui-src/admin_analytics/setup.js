function escapeHTML(value) {
        return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }
    const periodSelect = document.getElementById('analytics-period-select');
    const refreshBtn = document.getElementById('btn-refresh-analytics');
    let geoMap = null;

    function formatNumber(num) {
        return new Intl.NumberFormat(document.documentElement.lang === 'en' ? 'en-US' : 'ar-EG').format(num || 0);
    }

    function showToast(msg) {
        const toast = document.getElementById('analytics-toast');
        if (!toast) return;
        toast.textContent = msg;
        toast.classList.remove('hidden');
        setTimeout(() => {
            toast.classList.add('hidden');
        }, 3000);
    }

    const byId = id => document.getElementById(id);
    const text = (id, value) => { if (byId(id)) byId(id).textContent = value; };
    const ranking = byId('video-ranking');
    const metric = byId('trend-key');
    const locale = document.documentElement.lang === 'en' ? 'en' : 'ar';
    let history = [];
    let requestId = 0;
    let liveBusy = false;
