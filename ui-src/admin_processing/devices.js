function showDevices(kind, devices) {
        const status = document.getElementById(kind + '-live');
        const root = document.getElementById(kind + '-metrics');
        const online = devices.length > 0;
        status.classList.toggle('online', online);
        status.textContent = online
            ? window.AVi18n.t('متصل') + ' · ' + new Date().toLocaleTimeString()
            : window.AVi18n.t('غير متصل');
        root.replaceChildren();
        if (!online) {
            root.textContent = kind === 'studio'
                ? window.AVi18n.t('افتح Studio على جهاز التحويل لعرض الاستهلاك المباشر.')
                : window.AVi18n.t('غير متاح');
        }
        for (const device of devices) {
            const box = document.createElement('div');
            box.className = 'live-device';
            const name = document.createElement('p');
            name.dir = 'auto';
            name.textContent = (device.gpu_name || 'GPU · ' + window.AVi18n.t('غير متاح'))
                + (device.temperature != null ? ' · ' + device.temperature + ' °C' : '');
            box.append(name);
            for (const [key, label] of [['cpu','CPU'],['memory','RAM'],['gpu','GPU'],['nvenc','NVENC'],['vram','VRAM']]) {
                const value = device[key];
                if (!Number.isFinite(value)) continue;
                const row = document.createElement('div');
                row.className = 'live-meter' + (['gpu','nvenc','vram'].includes(key) ? ' hardware' : '');
                const title = document.createElement('strong');
                title.textContent = label;
                const meter = document.createElement('progress');
                meter.setAttribute('aria-label', label);
                meter.max = 100;
                meter.value = value;
                const output = document.createElement('b');
                output.textContent = value + '%';
                row.append(title, meter, output);
                box.append(row);
            }
            root.append(box);
        }
    }

    async function fetchSystem() {
        try {
            const response = await fetch('/api/v1/admin/dashboard/system', {
                credentials:'include', cache:'no-store', signal:AbortSignal.timeout(6500)
            });
            if (!response.ok) throw new Error();
            const data = await response.json();
            showDevices('server', [{cpu:data.cpu_percent, memory:data.memory_percent,
                gpu_name:data.gpus?.[0]?.name, gpu:data.gpus?.[0]?.utilization_percent}]);
        } catch (_) {
            showDevices('server', []);
        } finally {
            window.setTimeout(fetchSystem, 5000);
        }
    }
