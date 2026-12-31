function animateMetric(id, value, formatter) {
    const el = $(id); if (!el) return;
    if (value == null || value === '') { el.textContent = '—'; return; }
    const target = Number(value);
    if (!Number.isFinite(target)) { el.textContent = '—'; return; }
    const previous = Number(el.dataset.metricValue || 0);
    el.dataset.metricValue = String(target);
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reducedMotion || previous === target) { el.textContent = formatter(target); return; }
    const start = performance.now(), duration = 620;
    const tick = (now) => {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      el.textContent = formatter(previous + (target - previous) * eased);
      if (progress < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
    el.classList.remove('metric-updated');
    requestAnimationFrame(() => el.classList.add('metric-updated'));
  }

  function renderViews(rows) {
    const select = $('viewPeriod');
    if (!select) return;
    function draw() {
      const days = (rows || []).slice(-Number(select.value));
      const max = Math.max(1, ...days.map(day => day.plays));
      $('periodTotal').textContent = days.length ? fmtNum(days.reduce((sum,d) => sum + d.plays, 0)) : '—';
      $('periodStart').textContent = days[0]?.date || '';
      $('periodEnd').textContent = days.at(-1)?.date || '';
      const peak = days.find(day => day.plays === max);
      const peakLabel = peak ? window.AVi18n.t('أعلى يوم') + ' · ' + shortDate(peak.date) + ' · ' + fmtNum(max) : '';
      setText('viewDay', peakLabel);
      const chart = $('audienceChart');
      chart.replaceChildren();
      chart.classList.toggle('chart-empty', !days.some(day => day.plays > 0));
      if (!days.some(day => day.plays > 0)) {
        chart.textContent = window.AVi18n.t('لا توجد بيانات للفترة المحددة');
        return;
      }
      const ns = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(ns, 'svg');
      svg.setAttribute('viewBox', '0 0 800 160');
      svg.setAttribute('preserveAspectRatio', 'none');
      svg.setAttribute('aria-hidden', 'true');
      const points = days.map((day, index) => [
        days.length === 1 ? 400 : 8 + 784 * index / (days.length - 1),
        150 - 138 * Math.max(0, day.plays) / max
      ]);
      const line = points.map(([x,y], index) => (index ? 'L' : 'M') + x + ' ' + y).join(' ');
      const defs = document.createElementNS(ns, 'defs');
      const gradient = document.createElementNS(ns, 'linearGradient');
      gradient.id = 'audienceFill'; gradient.setAttribute('x1','0'); gradient.setAttribute('x2','0');
      gradient.setAttribute('y1','0'); gradient.setAttribute('y2','1');
      for (const [offset, opacity] of [['0%','.32'],['100%','.015']]) {
        const stop = document.createElementNS(ns, 'stop');
        stop.setAttribute('offset',offset); stop.setAttribute('stop-color','#4cddc9'); stop.setAttribute('stop-opacity',opacity);
        gradient.append(stop);
      }
      defs.append(gradient); svg.append(defs);
      const area = document.createElementNS(ns, 'path');
      area.setAttribute('d', line + ' L' + points.at(-1)[0] + ' 160 L' + points[0][0] + ' 160 Z');
      area.setAttribute('fill', 'url(#audienceFill)'); svg.append(area);
      const stroke = document.createElementNS(ns, 'path');
      stroke.setAttribute('d', line); stroke.setAttribute('fill','none');
      stroke.setAttribute('stroke','#4cddc9'); stroke.setAttribute('stroke-width','2.5');
      stroke.setAttribute('vector-effect','non-scaling-stroke'); stroke.setAttribute('pathLength','1');
      stroke.setAttribute('class','audience-line'); svg.append(stroke); chart.append(svg);
      days.forEach((day, index) => {
        const [x,y] = points[index];
        const dot = document.createElement('button');
        const label = shortDate(day.date) + ' · ' + fmtNum(day.plays);
        dot.type = 'button'; dot.className = 'audience-point';
        dot.style.left = x / 8 + '%'; dot.style.top = y / 1.6 + '%';
        dot.setAttribute('aria-label',label); dot.title = label;
        dot.onpointerenter = dot.onfocus = () => setText('viewDay',label);
        dot.onpointerleave = dot.onblur = () => setText('viewDay',peakLabel);
        chart.append(dot);
      });
    }
    select.onchange = draw;
    draw();
  }
