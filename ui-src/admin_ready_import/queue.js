function drawQueue() {
    queueNode.replaceChildren();
    for (const [index, item] of queue.entries()) {
      const row = document.createElement('div');
      row.className = 'ready-upload-row';
      row.dataset.index = String(index);
      const label = document.createElement('span');
      label.className = 'ready-upload-row-label';
      label.textContent = `${item.originalName} · ${formatBytes(item.file.size)}${item.fileCount ? window.AVi18n.tpl` · ${item.fileCount} ملف` : ''}`;
      const state = document.createElement('span');
      state.className = 'ready-upload-row-state';
      state.textContent = item.status || window.AVi18n.t('انتظار');
      const retry = document.createElement('button');
      retry.type = 'button'; retry.className = 'btn btn-secondary ready-upload-retry';
      retry.textContent = window.AVi18n.t('إعادة المحاولة'); retry.hidden = true;
      retry.addEventListener('click', () => retryItem(item));
      row.append(label, state, retry);
      queueNode.append(row);
      item.row = row; item.stateNode = state; item.retryButton = retry;
    }
    startButton.disabled = active || queue.length === 0;
    startButton.textContent = queue.length > 1 ? window.AVi18n.tpl`بدء رفع ${queue.length} فيديوهات` : window.AVi18n.t('بدء / استئناف الرفع');
    nameNode.textContent = queue.length ? window.AVi18n.tpl`عدد العناصر: ${queue.length} · الحجم الإجمالي: ${formatBytes(queue.reduce((sum, item) => sum + item.file.size, 0))}` : '';
  }

  function updateProgress(item, sent, total) {
    const done = queue.reduce((sum, candidate) => sum + (candidate.status === 'READY' ? candidate.file.size : 0), 0);
    const bytes = Math.min(total, sent);
    const overall = Math.min(99, (done + bytes) / Math.max(1, queue.reduce((sum, candidate) => sum + candidate.file.size, 0)) * 100);
    progressNode.value = overall;
    const rowState = item.stateNode;
    if (rowState) rowState.textContent = window.AVi18n.tpl`${Math.round(bytes / Math.max(1,total) * 100)}% · ${bytes.toLocaleString()} / ${total.toLocaleString()} بايت`;
    const speed = Math.max(0, (sent - item.lastSent) / Math.max(0.1, (Date.now() - item.lastTick) / 1000));
    item.lastSent = sent; item.lastTick = Date.now();
    const remaining = speed > 0 ? Math.ceil((total - sent) / speed) : null;
    setStatus(window.AVi18n.tpl`${Math.round(overall)}% إجمالي · ${formatBytes(done + bytes)} من ${formatBytes(queue.reduce((sum, candidate) => sum + candidate.file.size, 0))} · ${speed ? `${(speed / 1024 / 1024).toFixed(2)} MB/s` : window.AVi18n.t('جارٍ حساب السرعة')} · ${remaining === null ? window.AVi18n.t('جارٍ حساب الوقت المتبقي') : window.AVi18n.tpl`متبقي ${Math.floor(remaining / 60)}د ${remaining % 60}ث`}`);
  }
