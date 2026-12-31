async function fetchShares() {
    try {
      const params = new URLSearchParams({ page: String(currentPage), limit: String(pageSize), sort: sortBy, direction: sortDirection });
      if (activeTab !== 'all') params.set('status', activeTab);
      if (searchTerm) params.set('q', searchTerm);
      const res = await fetch(`/api/v1/drive/shares?${params}`, { credentials: 'same-origin' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      allShares = Array.isArray(json.shares) ? json.shares : [];
      shareTotal = Number(json.total) || 0;
      pageCount = Number(json.pages) || 0;
      if (currentPage > Math.max(pageCount, 1)) {
        currentPage = Math.max(pageCount, 1);
        return fetchShares();
      }
      updateStats(json.status_counts);
      renderTable(allShares);
      pageStatus.textContent = `${currentPage} / ${pageCount} · ${shareTotal}`;
      prevButton.disabled = currentPage <= 1;
      nextButton.disabled = currentPage >= pageCount;
    } catch (err) {
      console.error('[admin_shares] list request failed:', err);
      allShares = [];
      shareTotal = 0;
      pageCount = 0;
      renderTable([]);
      pageStatus.textContent = '—';
      prevButton.disabled = true;
      nextButton.disabled = true;
      showToast(window.AVi18n.t('تعذّر تحميل المشاركات'), 'error');
    }
  }

  /* ── Init ────────────────────────────────────────────────────── */
  fetchShares();
