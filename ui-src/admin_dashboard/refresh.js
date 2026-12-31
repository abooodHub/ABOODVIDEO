async function load() {
    if (document.hidden || refresh.disabled) return;
    refresh.disabled = true;
    refresh.setAttribute('aria-busy', 'true');
    loadSystemMetrics();
    try {
      const response = await fetch(API_URL,{credentials:'include',cache:'no-store'});
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      renderSummary(data); renderServices(data); renderAttention(data); renderVideos(data); renderQueue(data); renderActivity(data); renderNotifications(data);
      const stamp = new Date(data.generated_at || Date.now());
      setText('overviewStamp', window.AVi18n.t('آخر تحديث') + ' · ' + stamp.toLocaleTimeString('ar-SA', {hour:'2-digit',minute:'2-digit',second:'2-digit'}));
    } catch (error) {
      setText('overviewStamp', window.AVi18n.t('تعذر التحديث، حاول مرة أخرى'));
      renderError(); console.warn('[Dashboard] refresh failed:', error);
    } finally {
      refresh.disabled = false;
      refresh.removeAttribute('aria-busy');
    }
  }
  load(); window.setInterval(load, REFRESH_MS);
  loadLiveNetwork(); window.setInterval(loadLiveNetwork, LIVE_REFRESH_MS);
