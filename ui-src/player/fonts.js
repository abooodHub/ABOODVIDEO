function readEmbeddedFontFamily(bytes) {
        // SFNT name ID 1 is what libass's embedded font provider matches.
        // Attached ASS aliases can differ from this name (e.g. Adobe Arabic).
        try {
            const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
            if (bytes.length < 12 || ![0x00010000, 0x4f54544f].includes(view.getUint32(0))) return '';
            const tables = view.getUint16(4);
            if (tables > 512 || 12 + tables * 16 > bytes.length) return '';
            for (let i = 0; i < tables; i++) {
                const entry = 12 + i * 16;
                if (view.getUint32(entry) !== 0x6e616d65) continue;
                const start = view.getUint32(entry + 8), length = view.getUint32(entry + 12);
                if (length < 6 || start + length > bytes.length) return '';
                const count = view.getUint16(start + 2), strings = view.getUint16(start + 4);
                if (count > 4096 || 6 + count * 12 > length) return '';
                const candidates = [];
                for (let j = 0; j < count; j++) {
                    const record = start + 6 + j * 12;
                    const platform = view.getUint16(record), language = view.getUint16(record + 4);
                    if (![0, 3].includes(platform) || view.getUint16(record + 6) !== 1) continue;
                    const size = view.getUint16(record + 8), offset = strings + view.getUint16(record + 10);
                    if (!size || size % 2 || offset + size > length) continue;
                    const family = new TextDecoder('utf-16be', { fatal: true }).decode(bytes.subarray(start + offset, start + offset + size)).replace(/\0/g, '').trim();
                    if (family && family.length <= 255 && !/[,\\\r\n]/.test(family)) candidates.push({ family, priority: platform === 3 && language === 1033 ? 0 : platform === 0 ? 1 : 2 });
                }
                candidates.sort((a, b) => a.priority - b.priority);
                return candidates[0]?.family || '';
            }
        } catch (_) { /* An unsupported font retains its declared family. */ }
        return '';
    }

    function assFontNames(content) {
        const names = new Set();
        const add = value => {
            const name = (value || '').trim().replace(/^@/, '');
            if (name && name.length <= 255 && names.size < 64) names.add(name);
        };
        let styles = false, fontIndex = -1;
        for (const line of content.split(/\r?\n/)) {
            if (/^\s*\[/.test(line)) {
                styles = /^\s*\[V4\+? Styles\]\s*$/i.test(line);
                fontIndex = -1;
            }
            if (styles && /^Format:/i.test(line))
                fontIndex = line.slice(line.indexOf(':') + 1).split(',').findIndex(x => x.trim().toLowerCase() === 'fontname');
            if (styles && fontIndex >= 0 && /^Style:/i.test(line))
                add(line.slice(line.indexOf(':') + 1).split(',')[fontIndex]);
            for (const block of line.match(/\{[^{}]*\}/g) || [])
                for (const match of block.matchAll(/\\fn([^\\}\r\n]+)/gi)) add(match[1]);
        }
        return [...names];
    }

    async function loadLibraryFonts(content, base, aliases, loaded, checked) {
        const key = name => name.trim().replace(/^@/, '').replace(/\s+/g, ' ').toLowerCase();
        const names = assFontNames(content).filter(name => !aliases.has(key(name)) && !checked.has(key(name)));
        if (!names.length) return null;
        try {
            const response = await fetch(getPlaybackEndpoint(base + '/library-fonts'), {
                method: 'POST', headers: {'Content-Type':'application/json'},
                body: JSON.stringify({names}), cache: 'no-store'
            });
            if (!response.ok) return null;
            const {fonts} = await response.json();
            const result = [];
            let complete = true;
            for (let i = 0; i < fonts.length; i += 8) {
                const batch = await Promise.all(fonts.slice(i, i + 8).map(async font => {
                    if (loaded.has(font.id)) return null;
                    try {
                        const res = await fetch(getPlaybackEndpoint(base + '/library-fonts/' + font.id), {cache:'no-store'});
                        if (!res.ok) { complete = false; return null; }
                        return {...font, bytes: new Uint8Array(await res.arrayBuffer())};
                    } catch (_) { complete = false; return null; }
                }));
                result.push(...batch.filter(Boolean));
            }
            return {fonts: result, checked: complete ? names.map(key) : []};
        } catch (_) { return null; }
    }

    function resolveAssFontAliases(content, aliases) {
        const resolve = name => {
            const value = name.trim(), vertical = value.startsWith('@');
            return (vertical ? '@' : '') + (aliases.get((vertical ? value.slice(1) : value).toLowerCase()) || (vertical ? value.slice(1) : value));
        };
        let styles = false, fontIndex = -1;
        return content.split(/\r?\n/).map(line => {
            if (/^\s*\[/.test(line)) { styles = /^\s*\[V4\+? Styles\]\s*$/i.test(line); fontIndex = -1; }
            if (styles && /^Format:/i.test(line)) fontIndex = line.slice(line.indexOf(':') + 1).split(',').findIndex(field => field.trim().toLowerCase() === 'fontname');
            if (styles && fontIndex >= 0 && /^Style:/i.test(line)) {
                const prefix = line.slice(0, line.indexOf(':') + 1), fields = line.slice(line.indexOf(':') + 1).split(',');
                if (fontIndex < fields.length) fields[fontIndex] = resolve(fields[fontIndex]);
                line = prefix + fields.join(',');
            }
            return line.replace(/\{([^{}]*)\}/g, (_, tags) => '{' + tags.replace(/\\fn([^\\}\r\n]+)/g, (_, family) => '\\fn' + resolve(family)) + '}');
        }).join('\n');
    }

    async function loadFontsForTrack(sub) {
        const fontsToLoad = sub.fonts || [];
        const requiredCount = fontsToLoad.length;
        let loadedCount = 0;
        let missingCount = 0;
        const fontBuffers = [];
        const familyAliases = new Map();

        for (const f of fontsToLoad) {
            try {
                if (sessionFontCache.has(f.id)) {
                    fontBuffers.push(sessionFontCache.get(f.id));
                    loadedCount++;
                } else {
                    const fontUrl = getPlaybackEndpoint(`fonts/${encodeURIComponent(f.id)}`);
                    const res = await fetch(fontUrl);
                    if (!res.ok) {
                        throw new Error(`HTTP ${res.status}`);
                    }
                    const buf = await res.arrayBuffer();
                    const uint8 = new Uint8Array(buf);
                    sessionFontCache.set(f.id, uint8);
                    fontBuffers.push(uint8);
                    loadedCount++;
                }
                const family = readEmbeddedFontFamily(sessionFontCache.get(f.id));
                if (family && f.family) familyAliases.set(f.family.toLowerCase(), family);
            } catch (err) {
                console.warn(`Could not load font "${f.family}" (${f.filename}):`, err);
                missingCount++;
            }
        }

        console.log(`Required fonts: ${requiredCount} | Loaded: ${loadedCount} | Missing: ${missingCount}`);

        const warningBanner = document.getElementById('sub-warning-banner');
        if (warningBanner) {
            if (missingCount > 0) {
                warningBanner.classList.remove('hidden');
                setTimeout(() => warningBanner.classList.add('hidden'), 5000);
            } else {
                warningBanner.classList.add('hidden');
            }
        }

        return { fontBuffers, familyAliases, requiredCount, loadedCount, missingCount };
    }
