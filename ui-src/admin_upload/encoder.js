function currentProcessingChoice() {
        if (!uploadEncoderDefaults) return null;
        const policy = encoderProfile.value === 'saved' ? uploadEncoderDefaults : uploadProfiles[encoderProfile.value];
        const enabled = Array.from(outputOptions.querySelectorAll('input')).filter(input => input.checked && !input.disabled).map(input => input.value);
        if (!policy || !enabled.length) return null;
        return { options: { video_codec: policy.video_codec || uploadEncoderDefaults.video_codec, acceleration: policy.acceleration || uploadEncoderDefaults.acceleration, preset: policy.preset, video_bitrate_percent: policy.video_bitrate_percent, enabled_qualities: enabled } };
    }

    function updateProcessingChoice() {
        const choice = currentProcessingChoice();
        if (choice) processingFeedback.textContent = window.AVi18n.tpl`${choice.options.preset} · ${choice.options.video_bitrate_percent}% · ${choice.options.enabled_qualities.join(' / ')} — الرفع ثم التحويل تلقائيًا بهذا الإعداد`;
        else if (uploadEncoderDefaults) processingFeedback.textContent = window.AVi18n.t('اختر دقة إخراج واحدة على الأقل.');
        updateQueueHeaderStats();
    }

    async function loadUploadEncoder() {
        if (uploadEncoderDefaults) return;
        if (uploadEncoderLoad) return uploadEncoderLoad;
        encoderRetry.classList.add('hidden');
        processingFeedback.textContent = window.AVi18n.t('جارٍ تحميل إعداد الإنكودر…');
        uploadEncoderLoad = (async () => {
            try {
                const response = await fetch('/api/v1/admin/quality-settings/encoder', { credentials: 'include', cache: 'no-store' });
                if (!response.ok) throw new Error();
                const data = await response.json();
                outputOptions.replaceChildren();
                for (const quality of data.available_qualities) {
                    const label = document.createElement('label');
                    const input = document.createElement('input'); input.type = 'checkbox'; input.value = quality;
                    input.disabled = quality === '2160p' && !data.four_k_allowed;
                    input.checked = !input.disabled && data.enabled_qualities.includes(quality);
                    const text = document.createElement('span'); text.textContent = quality;
                    label.append(input, text); outputOptions.appendChild(label);
                }
                uploadEncoderDefaults = data; encoderProfile.disabled = false;
                encoderProfile.querySelector('[value="saved"]').textContent = window.AVi18n.tpl`المحفوظ — ${data.preset} · ${data.video_bitrate_percent}%`;
                updateProcessingChoice();
            } catch (_) {
                processingFeedback.textContent = window.AVi18n.t('تعذر تحميل إعداد الإنكودر. أعد المحاولة قبل بدء الرفع.');
                encoderRetry.classList.remove('hidden');
                updateQueueHeaderStats();
            } finally { uploadEncoderLoad = null; }
        })();
        return uploadEncoderLoad;
    }
    encoderRetry.addEventListener('click', loadUploadEncoder);
    encoderProfile.addEventListener('change', updateProcessingChoice);
    outputOptions.addEventListener('change', updateProcessingChoice);
