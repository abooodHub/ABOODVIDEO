async function fetchLocalStudioProcessing() {
        if (localStudioRequestInFlight) return;
        localStudioRequestInFlight = true;
        const body = document.getElementById('local-studio-tbody');
        const statusEl = document.getElementById('local-studio-status');
        try {
            const res = await fetch('/api/v1/admin/transcodes/local-studio', {
                signal: AbortSignal.timeout(6500),
                credentials: 'include', cache: 'no-store',
                headers: { 'X-CSRF-Token': csrfToken }
            });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            const items = Array.isArray(data.items) ? data.items : [];
            showDevices('studio', data.devices || []);
            cachedStudioItems = items;
            updateTabBadge('ready', items.filter(x => String(x.status || '').toUpperCase() === 'READY_TO_UPLOAD').length);
            const active = items.filter(x => ['connected', 'stale'].includes(x.connection_state));
            const connectedCount = active.filter(x => x.connection_state === 'connected').length;
            const staleCount = active.length - connectedCount;
            if (statusEl) {
                if (connectedCount) statusEl.textContent = window.AVi18n.tpl`Studio متصل — ${connectedCount} مهمة نشطة${staleCount ? window.AVi18n.tpl`، و${staleCount} حالة قديمة بانتظار استئناف الإرسال` : ''}.`;
                else if (staleCount) statusEl.textContent = window.AVi18n.tpl`لا يوجد اتصال حديث من Studio — ${staleCount} مهمة توقفت تقاريرها؛ آخر حالة محفوظة أدناه.`;
                else if (data.devices?.length) statusEl.textContent = window.AVi18n.t('Studio متصل وجاهز لاستقبال تحديثات المهام');
                else statusEl.textContent = window.AVi18n.t('لا يوجد تقرير حديث من Studio. تظهر الحالات هنا عند التحويل أو الرفع.');
            }
            if (!body) return;
            renderStudioForTab();
        } catch (_) {
            showDevices('studio', []);
            if (statusEl) statusEl.textContent = window.AVi18n.t('تعذر جلب حالة Studio المحلي.');
            if (body) body.innerHTML = window.AVi18n.t('<tr><td colspan="7" class="table-empty-cell text-danger">تعذر الاتصال بتقارير Studio المحلية.</td></tr>');
        } finally {
            localStudioRequestInFlight = false;
        }
    }

    function renderStudioForTab() {
            const body = document.getElementById('local-studio-tbody');
            if (!body) return;
            const allowed = {
                active: ['ENCODING', 'PACKAGING', 'VERIFYING_LOCAL', 'UPLOADING', 'SERVER_VERIFYING', 'READY_TO_ENCODE', 'PROBING'],
                waiting: ['PROBING', 'READY_TO_ENCODE'],
                ready: ['READY_TO_UPLOAD'],
                completed: ['READY'],
                failed: ['FAILED', 'CANCELLED', 'NEEDS_REVIEW'],
            }[currentTab] || [];
            const items = cachedStudioItems.filter(item => allowed.includes(String(item.status || '').toUpperCase()) || (currentTab === 'failed' && item.connection_state === 'stale'));
            if (!items.length) {
                const msg = currentTab === 'ready' ? window.AVi18n.t('لا توجد ملفات جاهزة للرفع من Studio.') : window.AVi18n.t('لا توجد مهام Studio في هذا القسم.');
                body.innerHTML = `<tr><td colspan="7" class="table-empty-cell">${msg}</td></tr>`;
                return;
            }
            const labels = {
                PROBING: window.AVi18n.t('فحص المصدر'), READY_TO_ENCODE: window.AVi18n.t('جاهز للتحويل'), ENCODING: window.AVi18n.t('قيد التحويل'),
                PACKAGING: window.AVi18n.t('تجهيز الحزمة'), VERIFYING_LOCAL: window.AVi18n.t('التحقق المحلي'), UPLOADING: window.AVi18n.t('جارٍ الرفع'),
                SERVER_VERIFYING: window.AVi18n.t('تحقق الخادم'), READY_TO_UPLOAD: window.AVi18n.t('جاهز للرفع'), READY: window.AVi18n.t('اكتمل'),
                FAILED: window.AVi18n.t('فشل'), CANCELLED: window.AVi18n.t('أُلغي'), NEEDS_REVIEW: window.AVi18n.t('يتطلب مراجعة')
            };
            body.innerHTML = items.slice(0, 50).map(item => {
                const pct = Math.max(0, Math.min(100, Number(item.progress) || 0));
                const when = item.updated_at ? new Date(Number(item.updated_at) * 1000).toLocaleTimeString((document.documentElement.lang === 'en' ? 'en-US' : 'ar')) : '—';
                const location = [item.batch_name, item.season_number ? window.AVi18n.tpl`موسم ${item.season_number}` : '', item.episode_number ? window.AVi18n.tpl`حلقة ${item.episode_number}` : ''].filter(Boolean).join(' · ');
                const connectionLabel = item.connection_state === 'stale' ? window.AVi18n.t(' · انقطع التحديث') : '';
                return `<tr><td><strong>${esc(item.title || '—')}</strong><div class="text-muted">${esc(location || window.AVi18n.t('Studio المحلي'))}</div></td>
                    <td>${esc(labels[String(item.status || '').toUpperCase()] || item.status || '—')}${esc(connectionLabel)}<div class="text-muted">${esc(item.stage || '')}</div></td>
                    <td><div class="job-progress-row" aria-label="${pct}%"><div class="progress-bar"><div class="progress-bar__fill" style="width:${pct}%"></div></div><span class="progress-pct">${pct.toFixed(1)}%</span></div></td>
                    <td>${esc(item.quality || '—')}<div dir="ltr">${esc(item.encoder || '')}</div></td><td>${esc(item.speed || '—')} ${item.fps ? `· ${esc(item.fps)} FPS` : ''}</td>
                    <td>${esc(item.eta || '—')}</td><td>${esc(when)}</td></tr>`;
            }).join('');
    }
