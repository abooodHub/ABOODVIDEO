function updateStats(counts) {
    if (counts) {
      statActive.textContent = counts.active ?? 0;
      statExpired.textContent = counts.expired ?? 0;
      statRevoked.textContent = counts.revoked ?? 0;
      updateTabCounts(counts);
      return;
    }
    const fallbackCounts = { active: 0, expired: 0, revoked: 0 };
    (allShares || []).forEach(s => {
      const st = resolveStatus(s);
      if (fallbackCounts[st] !== undefined) fallbackCounts[st]++;
    });
    statActive.textContent = fallbackCounts.active;
    statExpired.textContent = fallbackCounts.expired;
    statRevoked.textContent = fallbackCounts.revoked;
    updateTabCounts(fallbackCounts);
  }

  function updateTabCounts(counts) {
    const values = {
      all: Number(counts.active || 0) + Number(counts.expired || 0) + Number(counts.revoked || 0),
      active: Number(counts.active || 0),
      expired: Number(counts.expired || 0),
      revoked: Number(counts.revoked || 0),
    };
    tabsBar.querySelectorAll('[data-share-count]').forEach(badge => {
      const count = values[badge.dataset.shareCount];
      if (count !== undefined) badge.textContent = count.toLocaleString((document.documentElement.lang === 'en' ? 'en-US' : 'ar-SA'));
    });
  }

  /* ── Tab Filtering ───────────────────────────────────────────── */

  function applyFilter(tab) {
    activeTab = tab;
    currentPage = 1;
    fetchShares();
  }

  tabsBar.addEventListener('click', e => {
    const btn = e.target.closest('.tab-btn');
    if (!btn) return;

    tabsBar.querySelectorAll('.tab-btn').forEach(b => {
      b.classList.remove('is-active');
      b.setAttribute('aria-selected', 'false');
    });
    btn.classList.add('is-active');
    btn.setAttribute('aria-selected', 'true');
    applyFilter(btn.dataset.tab);
  });

  searchInput.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      searchTerm = searchInput.value.trim();
      currentPage = 1;
      fetchShares();
    }, 250);
  });
  sortSelect.addEventListener('change', () => {
    [sortBy, sortDirection] = sortSelect.value.split(':');
    currentPage = 1;
    fetchShares();
  });
  pageSizeSelect.addEventListener('change', () => {
    pageSize = Number(pageSizeSelect.value) || 20;
    currentPage = 1;
    fetchShares();
  });
  prevButton.addEventListener('click', () => {
    if (currentPage > 1) { currentPage--; fetchShares(); }
  });
  nextButton.addEventListener('click', () => {
    if (currentPage < pageCount) { currentPage++; fetchShares(); }
  });

  /* ── Row Events (copy + revoke) ──────────────────────────────── */
