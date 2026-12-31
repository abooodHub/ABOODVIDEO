function selectTab(index, focus = false) {
    tabs.forEach((item, i) => {
      const active = i === index;
      item.button.classList.toggle('is-active', active);
      item.button.setAttribute('aria-selected', String(active));
      item.button.tabIndex = active ? 0 : -1;
      item.panel.hidden = !active;
    });
    if (focus) tabs[index]?.button.focus();
  }
  tabs.forEach((item, index) => {
    item.button.addEventListener('click', () => selectTab(index));
    item.button.addEventListener('keydown', event => {
      if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
      event.preventDefault();
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : event.key === 'ArrowRight' ? (index + 1) % tabs.length : (index - 1 + tabs.length) % tabs.length;
      selectTab(next, true);
    });
  });

  // Keep real samples for one minute. Scale the time axis to the observed interval.
  const traffic = [];
