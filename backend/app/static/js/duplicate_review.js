document.addEventListener('DOMContentLoaded', () => {
    const dialog = document.getElementById('duplicateReview');
    if (!dialog) return;
    const results = document.getElementById('duplicateReviewResults');
    const prev = document.getElementById('duplicatePrev');
    const next = document.getElementById('duplicateNext');
    const pageLabel = document.getElementById('duplicatePage');
    const t = message => window.AVi18n.t(message);
    const tabs = [document.getElementById('duplicateDigitalTab'), document.getElementById('duplicateVisualTab')];
    const panes = [document.getElementById('duplicateDigitalPane'), document.getElementById('duplicateVisualPane')];
    const footer = dialog.querySelector('.duplicate-review-footer');
    function selectTab(index, focus = false) {
        tabs.forEach((tab, i) => {
            tab.setAttribute('aria-selected', String(i === index));
            tab.tabIndex = i === index ? 0 : -1;
            panes[i].hidden = i !== index;
        });
        footer.hidden = index !== 0 || pageCount <= 1;
        if (index === 1 && dialog.open) loadVisual();
        if (focus) tabs[index].focus();
    }
    tabs.forEach((tab, index) => {
        tab.addEventListener('click', () => selectTab(index));
        tab.addEventListener('keydown', event => {
            if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
            event.preventDefault();
            const rtl = document.documentElement.dir === 'rtl';
            const next = event.key === 'Home' ? 0 : event.key === 'End' ? 1 :
                (index + (event.key === (rtl ? 'ArrowLeft' : 'ArrowRight') ? 1 : -1) + 2) % 2;
            selectTab(next, true);
        });
    });

    let page = 1, pageCount = 1;
    const limit = 10;
    let request;
    const visualButton = document.getElementById('startVisualReview');
    const visualResults = document.getElementById('visualReviewResults');
    let visualTimer;
    let visualPage = 1;
    let visualRequest;

    function csrfHeaders() {
        const name = (document.body.dataset.csrfCookieName || 'aboodvideo_csrf') + '=';
        const cookie = document.cookie.split('; ').find(part => part.startsWith(name));
        return cookie ? {'X-CSRF-Token': decodeURIComponent(cookie.slice(name.length))} : {};
    }

    function renderVisual(data) {
        visualResults.replaceChildren();
        const busy = ['queued', 'started', 'deferred', 'scheduled'].includes(data.status);
        visualButton.disabled = busy;
        if (busy) {
            const label = document.createElement('p');
            label.textContent = t('الفحص البصري جارٍ') + ' · ' + (data.progress || 0) + ' / ' + (data.total || '—');
            visualResults.append(label);
            const progress = document.createElement('progress');
            progress.max = Math.max(1, Number(data.total) || 1);
            progress.value = Math.min(progress.max, Math.max(0, Number(data.progress) || 0));
            progress.setAttribute('aria-label', t('الفحص البصري جارٍ'));
            visualResults.append(progress);
            visualTimer = setTimeout(loadVisual, 3000);
        } else if (data.status === 'finished') {
            const result = data.result || {};
            const summary = document.createElement('p');
            summary.textContent = window.AVi18n.tpl`تم فحص ${result.indexed || 0} فيديو · تعذر فحص ${result.skipped || 0}`;
            visualResults.append(summary);
            if (!result.candidates?.length) {
                const empty = document.createElement('p');
                empty.textContent = t('لا توجد مطابقات بصرية مرشحة.');
                visualResults.append(empty);
            }
            const scope = document.createElement('p');
            scope.textContent = t('الفيديوهات المفحوصة') +
                ' ' + (result.indexed || 0) + ' / ' + (result.total || 0);
            visualResults.append(scope);
            if (result.skipped) {
                const skipped = document.createElement('p');
                skipped.textContent = t('تعذر فحص بعض الفيديوهات') + ' · ' + result.skipped;
                visualResults.append(skipped);
            }
            for (const pair of result.candidates || []) {
                const card = document.createElement('section');
                card.className = 'duplicate-review-group visual-pair';
                const score = document.createElement('p');
                score.textContent = t('تشابه العينات') + ' · ' + Math.round(pair.similarity * 100) + '% · ' +
                    pair.matched + ' / ' + pair.compared;
                card.append(score);
                const videos = document.createElement('div');
                videos.className = 'visual-pair-videos';
                for (const video of [pair.left, pair.right]) {
                    const link = document.createElement('a');
                    link.href = '/admin/videos/detail?v=' + encodeURIComponent(video.id);
                    const image = document.createElement('img');
                    image.src = '/api/v1/admin/videos/' + encodeURIComponent(video.id) + '/poster?thumbnail=true';
                    image.alt = ''; image.loading = 'lazy'; image.width = 160; image.height = 90;
                    const title = document.createElement('span');
                    title.textContent = video.title;
                    link.append(image, title); videos.append(link);
                }
                card.append(videos); visualResults.append(card);
            }
            if (result.page_size && result.candidate_count > result.page_size) {
                const pages = Math.ceil(result.candidate_count / result.page_size);
                const nav = document.createElement('div');
                nav.className = 'visual-review-pages';
                for (const [label, target] of [[t('السابق'), result.page - 1], [t('التالي'), result.page + 1]]) {
                    const button = document.createElement('button');
                    button.type = 'button'; button.className = 'btn btn-secondary'; button.textContent = label;
                    button.disabled = target < 1 || target > pages;
                    button.addEventListener('click', () => { visualPage = target; loadVisual(); });
                    nav.append(button);
                }
                const label = document.createElement('span');
                label.textContent = result.page + ' / ' + pages; nav.append(label); visualResults.append(nav);
            }
        } else if (data.status !== 'idle') {
            visualResults.textContent = t('تعذر إكمال الفحص البصري. يمكنك إعادة المحاولة.');
        }
    }

    async function loadVisual(start = false) {
        clearTimeout(visualTimer);
        visualRequest?.abort();
        visualRequest = new AbortController();
        try {
            const response = await fetch('/api/v1/drive/visual-review' + (start ? '' : '?page=' + visualPage), {
                method: start ? 'POST' : 'GET', credentials: 'same-origin',
                headers: start ? csrfHeaders() : {}, signal: visualRequest.signal
            });
            if (!response.ok) throw new Error('Visual review unavailable');
            renderVisual(await response.json());
        } catch (error) {
            if (error.name !== 'AbortError') {
                visualButton.disabled = false;
                visualResults.textContent = t('تعذر إكمال الفحص البصري. يمكنك إعادة المحاولة.');
            }
        }
    }
    visualButton?.addEventListener('click', () => {
        visualPage = 1;
        visualButton.disabled = true;
        loadVisual(true);
    });

    async function load() {
        request?.abort();
        request = new AbortController();
        const signal = request.signal;
        results.textContent = t('جارٍ فحص البصمات…');
        footer.hidden = true;
        prev.disabled = next.disabled = true;
        try {
            const response = await fetch(`/api/v1/drive/duplicates?page=${page}&limit=${limit}`,
                {credentials: 'same-origin', signal});
            if (!response.ok) throw new Error('Duplicate review unavailable');
            const data = await response.json();
            if (signal.aborted) return;
            results.replaceChildren();
            if (!data.items.length) {
                const empty = document.createElement('div');
                empty.className = 'duplicate-empty';
                const icon = document.createElement('span');
                icon.setAttribute('aria-hidden', 'true');
                icon.textContent = '✓';
                const label = document.createElement('p');
                label.textContent = t('لا توجد مطابقات للبصمات المسجلة.');
                empty.append(icon, label); results.append(empty);
            }
            for (const group of data.items) {
                const section = document.createElement('section');
                section.className = 'duplicate-review-group';
                const title = document.createElement('h3');
                title.textContent = window.AVi18n.tpl`مجموعة متطابقة · ${group.count} فيديو`;
                section.append(title);
                const list = document.createElement('ul');
                for (const video of group.videos) {
                    const item = document.createElement('li');
                    const link = document.createElement('a');
                    link.href = '/admin/videos/detail?v=' + encodeURIComponent(video.id);
                    link.textContent = video.title;
                    item.append(link);
                    list.append(item);
                }
                section.append(list);
                if (group.count > group.videos.length) {
                    const hint = document.createElement('p');
                    hint.textContent = t('تُعرض أول 100 نتيجة من المجموعة.');
                    section.append(hint);
                }
                results.append(section);
            }
            if (data.unindexed) {
                const note = document.createElement('p');
                note.textContent = window.AVi18n.tpl`فيديوهات دون بصمة مسجلة: ${data.unindexed}`;
                results.append(note);
            }
            const pages = Math.max(1, Math.ceil(data.total / limit));
            pageCount = pages;
            footer.hidden = pages <= 1 || tabs[1].getAttribute('aria-selected') === 'true';
            pageLabel.textContent = `${page} / ${pages}`;
            prev.disabled = page <= 1;
            next.disabled = page >= pages;
        } catch (error) {
            if (error.name !== 'AbortError') results.textContent = t('تعذر تحميل نتائج كشف التكرار. أعد فتح النافذة للمحاولة مجددًا.');
        }
    }
    document.getElementById('openDuplicateReview').addEventListener('click', () => {
        page = 1;
        dialog.showModal();
        selectTab(0);
        load();
    });
    document.getElementById('closeDuplicateReview').addEventListener('click', () => dialog.close());
    dialog.addEventListener('close', () => {
        request?.abort();
        visualRequest?.abort();
        clearTimeout(visualTimer);
    });
    prev.addEventListener('click', () => { if (page > 1) { page--; load(); } });
    next.addEventListener('click', () => { page++; load(); });
});
