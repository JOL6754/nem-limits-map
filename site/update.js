  // Update now: starts the GitHub workflow that rebuilds the data. With a token saved on this
  // device it's one tap (and, if chosen, automatic while the page is open); without one it opens
  // the workflow's page on GitHub.
  (function () {
    const KEY_TOKEN = 'nemlm.token', KEY_AUTO = 'nemlm.auto', KEY_LAST = 'nemlm.lastUpdate';
    const store = {
      get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
      set(k, v) { try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); return true; } catch (e) { return false; } },
    };
    function repoInfo() {
      const m = window.lnMeta() || {};
      if (m.repo) return { repo: m.repo, workflow: m.workflow || 'update.yml', ref: m.ref || 'main' };
      // on GitHub Pages the address is owner.github.io/repository/
      const host = location.hostname.match(/^([^.]+)\.github\.io$/i);
      const seg = location.pathname.split('/').filter(Boolean)[0];
      return host && seg ? { repo: host[1] + '/' + seg, workflow: 'update.yml', ref: 'main' } : null;
    }
    const api = (info, tail) => 'https://api.github.com/repos/' + info.repo + '/actions/workflows/' + encodeURIComponent(info.workflow) + tail;
    const headers = (token) => ({ Accept: 'application/vnd.github+json', Authorization: 'Bearer ' + token, 'X-GitHub-Api-Version': '2022-11-28' });
    function say(text) { document.querySelectorAll('[data-update-msg]').forEach((el) => { el.textContent = text; }); }
    function sayStatus(text) { document.querySelectorAll('[data-token-status]').forEach((el) => { el.textContent = text; }); }

    // after starting an update, look for the new data more often than once a minute
    let watching = null;
    function watchForNewData(before) {
      clearInterval(watching);
      const started = Date.now();
      watching = setInterval(() => {
        const m = window.lnMeta();
        if (m && m.updated !== before) {
          clearInterval(watching);
          say('Updated.');
          setTimeout(() => say(''), 10000);
        } else if (Date.now() - started > 6 * 60000) {
          clearInterval(watching);
          say('No new data yet. GitHub may be busy; it should arrive in a few minutes.');
        } else {
          dash.checkNow();
        }
      }, 20000);
    }

    let busy = false;
    async function update(auto) {
      const info = repoInfo();
      if (!info || busy) return;
      const token = store.get(KEY_TOKEN);
      if (!token) {
        if (auto) return;
        window.open('https://github.com/' + info.repo + '/actions/workflows/' + info.workflow, '_blank', 'noopener');
        say('On GitHub, tap Run workflow, then the green Run workflow button. New data shows here about 2 minutes later. For one tap, see One-tap updates below.');
        return;
      }
      busy = true;
      store.set(KEY_LAST, String(Date.now()));
      const before = (window.lnMeta() || {}).updated;
      if (!auto) say('Starting an update…');
      try {
        const res = await fetch(api(info, '/dispatches'), {
          method: 'POST',
          headers: Object.assign({ 'Content-Type': 'application/json' }, headers(token)),
          body: JSON.stringify({ ref: info.ref }),
        });
        if (res.status === 204) {
          say((auto ? 'Updating automatically' : 'Update started') + ': new data in about 2 minutes.');
          watchForNewData(before);
        } else if (res.status === 401) {
          say('GitHub didn’t accept the saved token; it may have expired. Save a new one under One-tap updates.');
        } else if (res.status === 403 || res.status === 404) {
          say('The saved token can’t start updates. It needs this repository, with Actions set to Read and write.');
        } else {
          say('GitHub couldn’t start the update (error ' + res.status + '). Try again in a minute.');
        }
      } catch (e) {
        say('Couldn’t reach GitHub. Check your connection and try again.');
      } finally {
        busy = false;
      }
    }

    // automatic updates while the page is open: only once AEMO should have a newer file
    // (the newest interval is stamped with its end time) and at most every 4 minutes per device
    function autoTick() {
      if (document.hidden || !store.get(KEY_TOKEN) || store.get(KEY_AUTO) === 'off') return;
      const m = window.lnMeta();
      const ago = m ? window.lnMinutesAgo(m.latest) : null;
      const last = Number(store.get(KEY_LAST) || 0);
      if (ago !== null && ago >= 1.5 && Date.now() - last > 4 * 60000) update(true);
    }
    setInterval(autoTick, 30000);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) setTimeout(autoTick, 3000); });

    function showSettings() {
      const has = !!store.get(KEY_TOKEN);
      sayStatus(has ? 'A token is saved on this device. Update now works with one tap.' : 'No token saved on this device.');
      document.querySelectorAll('#auto-update').forEach((c) => { c.checked = store.get(KEY_AUTO) !== 'off'; });
    }
    document.querySelectorAll('[data-update]').forEach((b) => b.addEventListener('click', () => update(false)));
    document.querySelectorAll('#auto-update').forEach((c) => c.addEventListener('change', () => {
      store.set(KEY_AUTO, c.checked ? null : 'off');
      if (c.checked) setTimeout(autoTick, 500);
    }));
    document.querySelectorAll('[data-token-remove]').forEach((b) => b.addEventListener('click', () => {
      store.set(KEY_TOKEN, null);
      showSettings();
    }));
    document.querySelectorAll('[data-token-save]').forEach((b) => b.addEventListener('click', async () => {
      const input = document.getElementById('token-input');
      const token = (input.value || '').trim();
      const info = repoInfo();
      if (!token) { sayStatus('Paste a token first.'); return; }
      if (!info) { sayStatus('This copy of the page doesn’t know its GitHub repository.'); return; }
      b.disabled = true;
      sayStatus('Checking the token with GitHub…');
      try {
        const res = await fetch(api(info, ''), { headers: headers(token) });
        if (res.ok) {
          if (!store.set(KEY_TOKEN, token)) { sayStatus('This browser wouldn’t store the token (private browsing?).'); return; }
          input.value = '';
          showSettings();
          sayStatus('Saved. The Update now button will start updates with one tap.');
          setTimeout(autoTick, 500);
        } else if (res.status === 401) {
          sayStatus('GitHub didn’t accept that token. Check it was copied in full.');
        } else {
          sayStatus('That token can’t see this repository’s workflows (error ' + res.status + '). Check it covers the repository, with Actions set to Read and write.');
        }
      } catch (e) {
        sayStatus('Couldn’t reach GitHub to check the token. Try again.');
      } finally {
        b.disabled = false;
      }
    }));
    let first = true;
    dash.onData(() => {
      const info = repoInfo();
      document.querySelectorAll('#update').forEach((el) => { el.hidden = !info; });
      document.querySelectorAll('#one-tap').forEach((el) => { el.hidden = !info; });
      if (info) document.querySelectorAll('[data-repo-name]').forEach((el) => { el.textContent = info.repo.split('/')[1]; });
      if (first && window.lnMeta()) { first = false; showSettings(); setTimeout(autoTick, 2000); }
    });
  })();
