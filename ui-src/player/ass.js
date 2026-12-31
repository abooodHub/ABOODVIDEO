function initAssViewport(video) {
        const viewport = document.getElementById('ass-viewport');
        if (!viewport) return;
        const sync = () => {
            const boxWidth = video.offsetWidth;
            const boxHeight = video.offsetHeight;
            if (!video.videoWidth || !video.videoHeight || !boxWidth || !boxHeight) {
                viewport.style.display = 'none';
                return;
            }
            // Match JASSUB's contain sizing. Its supplied-canvas mode anchors
            // the canvas at (0, 0), so its parent must own the picture offset.
            const aspect = video.videoWidth / video.videoHeight;
            let width = boxWidth, height = boxHeight;
            if (boxWidth / boxHeight > aspect) width = Math.floor(boxHeight * aspect);
            else height = Math.floor(boxWidth / aspect);
            viewport.style.left = `${video.offsetLeft + (boxWidth - width) / 2}px`;
            viewport.style.top = `${video.offsetTop + (boxHeight - height) / 2}px`;
            viewport.style.width = `${width}px`;
            viewport.style.height = `${height}px`;
            viewport.style.display = 'block';
        };
        video.addEventListener('loadedmetadata', sync);
        video.addEventListener('resize', sync);
        window.addEventListener('resize', sync);
        document.addEventListener('fullscreenchange', sync);
        if (typeof ResizeObserver !== 'undefined') {
            const observer = new ResizeObserver(sync);
            observer.observe(video);
        }
        sync();
    }


    function scaleAssDialogue(content, percent, allowed) {
        if (percent === 100) return content;
        const lines = content.split(/\r?\n/);
        let section = '', styleFormat = [], eventFormat = [];
        const sizes = new Map();
        return lines.map(line => {
            if (/^\s*\[/.test(line)) section = line.trim().toLowerCase();
            if (section.includes('styles]') && /^Format:/i.test(line))
                styleFormat = line.slice(line.indexOf(':')+1).split(',').map(x=>x.trim().toLowerCase());
            if (section.includes('styles]') && /^Style:/i.test(line)) {
                const fields = line.slice(line.indexOf(':')+1).split(',');
                const name = fields[styleFormat.indexOf('name')]?.trim();
                const size = Number(fields[styleFormat.indexOf('fontsize')]);
                if (name && size > 0) sizes.set(name, size);
            }
            if (section === '[events]' && /^Format:/i.test(line))
                eventFormat = line.slice(line.indexOf(':')+1).split(',').map(x=>x.trim().toLowerCase());
            if (section !== '[events]' || !/^Dialogue:/i.test(line) || eventFormat.at(-1) !== 'text') return line;
            const fields = line.slice(line.indexOf(':')+1).split(',');
            const name = fields[eventFormat.indexOf('style')]?.trim();
            const textIndex = eventFormat.length-1;
            let body = fields.slice(textIndex).join(',');
            // Scale ordinary dialogue, including common outline and blur tags.
            // Leave signs and vector drawings in their original coordinates.
            const special = /sign|logo|typeset|لافت/i;
            const tags = (body.match(/\{[^{}]*\}/g) || []).join('');
            const positioned = /\\p[1-9]\d*/i.test(tags);
            if (!sizes.has(name) || special.test(name) || positioned) return line;
            body = body.replace(/\{[^{}]*\}/g, block => block.replace(/\\fs(\d+(?:\.\d+)?)/gi,
                (_, size) => '\\fs' + (Number(size)*percent/100).toFixed(2)));
            body = '{\\fs' + (sizes.get(name)*percent/100).toFixed(2) + '}' + body;
            return line.slice(0,line.indexOf(':')+1) + fields.slice(0,textIndex).join(',') + ',' + body;
        }).join('\n');
    }

    function initSubtitleSize(container) {
        const minus = document.getElementById('subtitle-size-minus');
        const plus = document.getElementById('subtitle-size-plus');
        const value = document.getElementById('subtitle-size-value');
        if (!minus || !plus || !value) return;
        try {
            const saved = Number(localStorage.getItem('abv-subtitle-size'));
            if ([100,110,120,130,140,150].includes(saved)) subtitleSize = saved;
        } catch (_) {}
        const apply = () => {
            container.dataset.subSize = String(subtitleSize);
            value.textContent = subtitleSize + '%';
            minus.disabled = subtitleSize <= 100;
            plus.disabled = subtitleSize >= 150;
            try { localStorage.setItem('abv-subtitle-size', String(subtitleSize)); } catch (_) {}
            if (refreshAssSize) refreshAssSize();
        };
        minus.addEventListener('click', () => { subtitleSize = Math.max(100, subtitleSize-10); apply(); });
        plus.addEventListener('click', () => { subtitleSize = Math.min(150, subtitleSize+10); apply(); });
        apply();
    }

    async function activateAssSubtitle(video, sub) {
        destroyAssSubtitle();
        const generation = assActivationGeneration;
        for (const track of video.textTracks) track.mode = 'disabled';
        const { fontBuffers, familyAliases } = await loadFontsForTrack(sub);
        if (generation !== assActivationGeneration) return;
        const base = `subtitles/${encodeURIComponent(sub.id)}`;
        const libraryLoaded = new Set(), libraryChecked = new Set();
        let policy = null, lastIndex = -1, requestId = 0, pendingIndex = -1, raw = '', retryAfter = 0;
        const updateContent = () => {
            if (!jassubInstance || !raw) return;
            jassubInstance.setTrack(scaleAssDialogue(raw, subtitleSize, policy?.dialogue_styles || ['Default']));
        };
        refreshAssSize = updateContent;
        const loadWindow = async () => {
            const index = Math.max(0, Math.floor(video.currentTime / (policy?.seconds || 15)));
            if (index === lastIndex || index === pendingIndex || Date.now() < retryAfter) return;
            pendingIndex = index;
            const id = ++requestId;
            try {
                const res = await fetch(getPlaybackEndpoint(base + '/window?index=' + index), {cache:'no-store'});
                if (!res.ok) throw new Error('Subtitle window HTTP ' + res.status);
                let data = await res.json();
                if (data.mode === 'original') {
                    const original = await fetch(getPlaybackEndpoint(base + '/file'));
                    if (!original.ok) throw new Error('Subtitle unavailable');
                    data = { ...data, content: await original.text(), allow_font_choice:false };
                }
                if (generation !== assActivationGeneration || id !== requestId) return;
                const library = await loadLibraryFonts(data.content, base, familyAliases, libraryLoaded, libraryChecked);
                if (generation !== assActivationGeneration || id !== requestId) return;
                if (library) {
                    const key = name => name.trim().replace(/^@/, '').replace(/\s+/g, ' ').toLowerCase();
                    for (const font of library.fonts) {
                        if (libraryLoaded.has(font.id)) continue;
                        const family = readEmbeddedFontFamily(font.bytes) || font.family;
                        for (const alias of font.aliases || [])
                            if (!familyAliases.has(key(alias))) familyAliases.set(key(alias), family);
                        libraryLoaded.add(font.id);
                        if (jassubInstance) jassubInstance.addFont(font.bytes);
                        else fontBuffers.push(font.bytes);
                    }
                    for (const name of library.checked) libraryChecked.add(name);
                }
                policy = data;
                raw = resolveAssFontAliases(data.content, familyAliases);
                lastIndex = index;
                if (!jassubInstance && window.JASSUB) {
                    jassubInstance = new JASSUB({video, canvas:document.getElementById('ass-canvas'),
                        subContent:scaleAssDialogue(raw, subtitleSize, data.dialogue_styles || ['Default']),
                        fonts:fontBuffers, workerUrl:'/static/vendor/jassub/jassub-worker.js',
                        wasmUrl:'/static/vendor/jassub/jassub-worker.wasm', onDemandRender:false});
                    window.jassubInstance = jassubInstance;
                } else updateContent();
            } catch (err) {
                retryAfter = Date.now() + 5000;
                console.warn('Protected subtitle unavailable', err);
                if (jassubInstance) jassubInstance.setTrack('[Script Info]\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n');
                lastIndex = -1;
            } finally { if (id === requestId) pendingIndex = -1; }
        };
        await loadWindow();
        if (generation !== assActivationGeneration) return;
        if (policy?.mode !== 'original') {
            video.addEventListener('timeupdate', loadWindow);
            video.addEventListener('seeking', loadWindow);
            const timer = setInterval(loadWindow, 1000);
            assWindowCleanup = () => {
                clearInterval(timer);
                video.removeEventListener('timeupdate', loadWindow);
                video.removeEventListener('seeking', loadWindow);
                requestId++;
            };
        }
        toggleCaptionSettingsForAss(true);
    }

    function destroyAssSubtitle() {
        // Invalidate pending font/subtitle fetches as well as an existing worker.
        // A late completion must not override a more recent subtitle selection.
        assActivationGeneration++;
        refreshAssSize = null;
        if (assWindowCleanup) { assWindowCleanup(); assWindowCleanup = null; }
        const fontControl = document.getElementById("ass-font-choice");
        if (fontControl?.parentElement) fontControl.parentElement.hidden = true;
        if (jassubInstance) {
            try {
                jassubInstance.destroy();
            } catch (e) {
                console.warn('Error destroying JASSUB:', e);
            }
            jassubInstance = null;
            window.jassubInstance = null;
        }
        const canvas = document.getElementById('ass-canvas');
        if (canvas) {
            try {
                const ctx = canvas.getContext('2d');
                if (ctx) {
                    ctx.clearRect(0, 0, canvas.width, canvas.height);
                }
            } catch (e) {
                // OffscreenCanvas control transferred to worker
            }
        }
        toggleCaptionSettingsForAss(false);
    }
