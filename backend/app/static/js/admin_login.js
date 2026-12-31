window.AVi18n ||= {t: value => value, tpl: (parts, ...values) => parts.reduce((out, part, i) => out + part + (i < values.length ? values[i] : ''), '')};
/**
 * admin_login.js — ABOODVIDEO Admin V2
 * Handles login form submission, API call, redirect and inline error display.
 * RTL-first. ES6+. No external dependencies.
 */

(() => {
  'use strict';

  /* ─────────────────────────────────────────────
   * HELPERS
   * ───────────────────────────────────────────── */
  const escapeHtml = (str) =>
    String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');

  /**
   * Show or clear an inline error message below the form.
   * @param {string|null} msg - Pass null/empty to clear the error.
   */
  const setError = (msg) => {
    let errorEl = document.getElementById('login-error');

    if (!msg) {
      if (errorEl) {
        errorEl.textContent = '';
        errorEl.hidden = true;
      }
      return;
    }

    if (!errorEl) {
      // Create the element if the template didn't include it
      errorEl = document.createElement('p');
      errorEl.id = 'login-error';
      errorEl.className = 'login-error-msg';
      errorEl.setAttribute('role', 'alert');
      const form = document.getElementById('login-form');
      if (form) form.appendChild(errorEl);
    }

    errorEl.textContent = msg;
    errorEl.hidden = false;
  };

  /**
   * Toggle the submit button loading state.
   * @param {HTMLButtonElement} btn
   * @param {boolean} loading
   */
  const setLoading = (btn, loading) => {
    btn.disabled = loading;
    btn.dataset.originalText = btn.dataset.originalText ?? btn.textContent;
    btn.textContent = loading ? window.AVi18n.t('جارٍ تسجيل الدخول…') : btn.dataset.originalText;
    btn.classList.toggle('btn--loading', loading);
  };

  /* ─────────────────────────────────────────────
   * FORM HANDLER
   * ───────────────────────────────────────────── */
  const initLoginForm = () => {
    const form = document.getElementById('login-form');
    if (!form) return;

    const toggle = form.querySelector('#togglePassword');
    const password = form.querySelector('#password');
    toggle?.addEventListener('click', () => {
      const show = password.type === 'password';
      password.type = show ? 'text' : 'password';
      toggle.setAttribute('aria-label', show ? 'إخفاء كلمة المرور' : 'إظهار كلمة المرور');
      document.getElementById('icon-eye').toggleAttribute('hidden', show);
      document.getElementById('icon-eye-off').toggleAttribute('hidden', !show);
    });
    let challenge = null;
    let turnstileToken = '';
    let turnstileEnabled = false;
    let turnstileWidget = null;
    const submitBtn = form.querySelector('[type="submit"]') ?? form.querySelector('button');
    submitBtn.disabled = true;
    fetch('/api/v1/auth/turnstile-config', {cache:'no-store'}).then(r => {
      if (!r.ok) throw new Error();
      return r.json();
    }).then(config => {
      turnstileEnabled = config.enabled;
      if (!config.enabled) { submitBtn.disabled = false; return; }
      if (!config.sitekey) throw new Error();
      const box = document.getElementById('turnstile-login');
      box.hidden = false;
      const script = document.createElement('script');
      window.abvTurnstileReady = () => {
        turnstileWidget = window.turnstile.render(box, {
          sitekey:config.sitekey, action:'admin_login', language:'ar',
          callback: token => { turnstileToken = token; submitBtn.disabled = false; },
          'expired-callback': () => { turnstileToken = ''; submitBtn.disabled = true; },
          'error-callback': () => { turnstileToken = ''; submitBtn.disabled = true; setError('تعذر تحميل التحقق البشري. أعد تحميل الصفحة.'); }
        });
      };
      script.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=abvTurnstileReady';
      script.async = true;
      script.onerror = () => setError('تعذر تحميل التحقق البشري. أعد تحميل الصفحة.');
      document.head.appendChild(script);
    }).catch(() => setError('تعذر تحميل إعداد التحقق البشري. أعد تحميل الصفحة.'));

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      setError(null);
      if (!challenge && turnstileEnabled && !turnstileToken) {
        setError('أكمل التحقق البشري أولًا.');
        return;
      }

      const usernameInput = form.querySelector('#username') ?? form.querySelector('[name="username"]');
      const passwordInput = form.querySelector('#password') ?? form.querySelector('[name="password"]');

      const username = usernameInput?.value.trim() ?? '';
      const password = passwordInput?.value ?? '';

      // Basic client-side validation
      if (!challenge && !username) {
        setError(window.AVi18n.t('الرجاء إدخال اسم المستخدم.'));
        usernameInput?.focus();
        return;
      }
      if (!challenge && !password) {
        setError(window.AVi18n.t('الرجاء إدخال كلمة المرور.'));
        passwordInput?.focus();
        return;
      }

      if (submitBtn) setLoading(submitBtn, true);

      try {
        const res = await fetch(challenge ? '/api/v1/auth/security/challenge' : '/api/v1/auth/login', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify(challenge ? { challenge, code: document.getElementById('factor-code').value.trim() } : { username_or_email: username, password, turnstile_token:turnstileToken }),
        });

        // Attempt to parse JSON body for error details regardless of status
        let data = null;
        try {
          data = await res.json();
        } catch (_) {
          // Non-JSON response — handled below
        }

        if (res.ok && data?.challenge) {
          challenge = data.challenge;
          document.getElementById('factor-group').hidden = false;
          document.getElementById('factor-code').focus();
          passwordInput.value = '';
          passwordInput.required = false;
          return;
        }
        if (res.ok && data?.success) {
          // Redirect to the admin dashboard (or a "next" param if present)
          const params = new URLSearchParams(window.location.search);
          const next = params.get('next');
          // Validate "next" to prevent open-redirect
          const defaultPath = window.location.pathname === '/' ? '/' : '/admin';
          let safePath = defaultPath;
          if (next && next.startsWith('/') && !next.startsWith('//')) {
            const target = new URL(next, window.location.origin);
            if (target.origin === window.location.origin) {
              safePath = target.pathname + target.search + target.hash;
            }
          }
          window.location.href = safePath;
          return;
        }

        if (challenge) {
          challenge = null;
          passwordInput.required = true;
          document.getElementById('factor-group').hidden = true;
          document.getElementById('factor-code').value = '';
          setError(window.AVi18n.t('رمز المصادقة غير صالح أو انتهت المهلة. سجل الدخول مجدداً.'));
          return;
        }
        // Failure — surface a helpful Arabic error
        const errorDetail = data?.error && typeof data.error === 'object' ? data.error : null;
        const serverMsg =
          data?.message ??
          data?.detail ??
          (typeof data?.error === 'string' ? data.error : errorDetail?.message) ??
          null;

        if (res.status === 401 || res.status === 403) {
          setError(window.AVi18n.t('اسم المستخدم أو كلمة المرور غير صحيحة.'));
        } else if (res.status === 429) {
          setError(window.AVi18n.t('تم تجاوز عدد المحاولات المسموح بها. يرجى المحاولة لاحقاً.'));
        } else if (errorDetail?.code === 'SYSTEM_UNAVAILABLE') {
          setError(window.AVi18n.t('خدمة تسجيل الدخول غير متاحة مؤقتاً.'));
        } else {
          setError(serverMsg ?? window.AVi18n.tpl`حدث خطأ غير متوقع (${res.status}). حاول مجدداً.`);
        }

        // Clear password field on failure for security
        if (passwordInput) {
          passwordInput.value = '';
          passwordInput.focus();
        }
      } catch (err) {
        // Network / server unreachable
        console.error('[admin_login] Fetch error:', err);
        setError(window.AVi18n.t('تعذّر الاتصال بالخادم. يرجى التحقق من الاتصال بالإنترنت والمحاولة مجدداً.'));
      } finally {
        if (submitBtn) setLoading(submitBtn, false);
        if (!challenge && turnstileWidget !== null) {
          turnstileToken = '';
          window.turnstile.reset(turnstileWidget);
          submitBtn.disabled = true;
        }
      }
    });

    // Clear error when user starts typing again
    form.addEventListener('input', () => setError(null));
  };

  /* ─────────────────────────────────────────────
   * BOOT
   * ───────────────────────────────────────────── */
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initLoginForm);
  } else {
    initLoginForm();
  }
})();
