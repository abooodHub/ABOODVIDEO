const apiBaseInput = document.getElementById('api-base-url');
    const copyApiBase = document.getElementById('copy-api-base-url');
    if (apiBaseInput) apiBaseInput.value = window.location.origin + '/api/v1';
    copyApiBase?.addEventListener('click', async () => {
        if (!apiBaseInput) return;
        try {
            if (navigator.clipboard?.writeText) {
                await navigator.clipboard.writeText(apiBaseInput.value);
            } else {
                apiBaseInput.select();
                if (!document.execCommand('copy')) throw new Error('copy');
            }
            message('تم نسخ رابط الربط.');
        } catch (_) {
            apiBaseInput.focus();
            apiBaseInput.select();
            message('تعذر النسخ التلقائي. انسخ الرابط المحدد يدويًا.', true);
        }
    });


    const tbody = document.getElementById('keys-tbody') || document.getElementById('apiKeysTableBody');
    const feedback = document.getElementById('keys-feedback');
    const totalCountEl = document.getElementById('keys-total-count') || document.getElementById('apiKeyCount');
    const pageInfoEl = document.getElementById('key-page-info');
    const btnPrev = document.getElementById('btn-key-prev');
    const btnNext = document.getElementById('btn-key-next');
    const searchInput = document.getElementById('filter-key-search');
    const statusSelect = document.getElementById('filter-key-status');
    const toggleTestKeys = document.getElementById('toggle-test-keys');

    let pendingRevoke = null;
    let pendingDelete = null;
    const selectedKeys = new Map();
    let currentPage = 1;
    const pageSize = 20;
    let totalPages = 1;
    let showTestKeys = false;
    let searchTerm = '';
    let statusFilter = '';
    let searchDebounceTimer = null;
