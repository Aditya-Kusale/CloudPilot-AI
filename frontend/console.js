const paths = {
  grid: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  terminal: 'M3 4H21V20H3ZM7 9l3 3-3 3m6 0h4',
  clock: 'M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20Zm0 4v6l4 2',
  pulse: 'M2 12h5l3-9 4 18 3-9h5',
  bell: 'M5 10a7 7 0 1 1 14 0v4l2 3H3l2-3Zm5 10q2 3 4 0',
  flask: 'M8 3h8m-6 0v6L4 19q-1 2 1 2h14q2 0 1-2L14 9V3m-7 12h10',
  settings: 'M10 2h4l.7 2.8 2.3 1.3 2.7-.8 2 3.4-2.1 2v2.6l2.1 2-2 3.4-2.7-.8-2.3 1.3L14 22h-4l-.7-2.8L7 17.9l-2.7.8-2-3.4 2.1-2v-2.6l-2.1-2 2-3.4 2.7.8 2.3-1.3Zm2 6a4 4 0 1 0 0 8 4 4 0 1 0 0-8Z',
  stop: 'M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20ZM9 9h6v6H9z',
  play: 'M6 3.5 20 12 6 20.5Z',
  refresh: 'M20 11a8.5 8.5 0 1 0-2 7m2-14v7h-7',
  download: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  upload: 'M12 15V3m-5 5 5-5 5 5M4 15v5h16v-5',
  history: 'M3 11a9 9 0 1 1 2 7m-2-7h5m-5 0V6m9 1v5l4 2',
};
const icon = key => `<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24"
  fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"
  stroke-width="1.8"><path d="${paths[key]}"/></svg>`;

const names = {aws: 'Amazon Web Services', azure: 'Microsoft Azure', gcp: 'Google Cloud'};
const brands = {
  aws: '<text x="1" y="29" font-family="Arial,sans-serif" font-size="29" letter-spacing="-1.5" fill="#172233">aws</text><path d="M3 33Q22 47 43 32Q23 40 3 33ZM36 31Q43 28 46 30Q46 35 42 38L43 32Z" fill="#f90"/>',
  azure: '<path fill="#0088d5" d="M17 5h15L18 44H3z"/><path fill="#0566af" d="m13 27 20 17h13l-6-17Z"/><path fill="#39b5ef" d="M17 5h15l14 39H31Z"/>',
  gcp: '<path fill="#ea4335" d="M9 23a16 16 0 0 1 28-10l-6 6a8 8 0 0 0-14 4Z"/><path fill="#4285f4" d="M37 13q2 3 3 7a12 12 0 0 1-5 23H24v-8h11a4.5 4.5 0 0 0 0-9h-3v-2q0-3-2-6Z"/><path d="M6 39a12 12 0 0 0 8 4h10v-8H14q-2 0-3-1Z" fill="#34a853"/><path d="M6 40a12.5 12.5 0 1 1 17-18l-5 6a5 5 0 0 0-7 7Z" fill="#fbbc04"/>',
};
const logo = id => `<svg class="logo" aria-hidden="true" width="46" height="46" viewBox="0 0 48 48">${brands[id]}</svg>`;
const utc = iso => new Date(iso).toISOString().slice(0, 19).replace('T', ' ');
const reason = {manual: 'Manual', idle_timeout: 'Idle timeout', end_all: 'End all'};
const historyFields = ['Provider', 'Status', 'Started (UTC)', 'Last activity (UTC)', 'Ended (UTC)', 'Reason'];
function historyValues(row) {
  return [names[row.provider], row.status === 'active' ? 'Active' : 'Ended',
    utc(row.started_at), utc(row.last_activity_at), row.ended_at ? utc(row.ended_at) : '—',
    reason[row.end_reason] || '—'];
}

function setupConsole(root, sample) {
  const $ = selector => root.querySelector(selector);
  const $$ = selector => root.querySelectorAll(selector);
  for (const node of $$('[data-icon]')) node.innerHTML = icon(node.dataset.icon);
  // Streamlit owns the URL of the embedded console.
  const standalone = typeof localKey !== 'undefined';
  const tabs = [...$$('[data-tab]')];
  function selectTab(tab) {
    for (const button of tabs) {
      const current = button === tab;
      $('#' + button.dataset.tab).hidden = !current;
      if (current) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    }
    if (standalone) document.title = 'CloudPilot AI · ' + $('#' + tab.dataset.tab + ' h1').textContent;
  }
  for (const tab of tabs) {
    tab.onclick = () => {
      if (tab.hasAttribute('aria-current')) return;
      if (standalone) window.history.pushState(null, '', '#' + tab.dataset.tab);
      selectTab(tab);
    };
  }

  const accountTab = $('[data-tab="accounts"]');
  $('#show-accounts').onclick = () => {
    accountTab.click();
    accountTab.focus();
  };
  setupAccounts(root);
  if (standalone) {
    const followHash = event => {
      const tab = tabs.find(button => '#' + button.dataset.tab === location.hash) || $('[data-tab="sessions"]');
      const leavingPanel = $('[data-tab][aria-current]');
      if (event && tab !== leavingPanel) $('dialog[open]')?.close('cancel');
      selectTab(tab);
      if (event && tab !== leavingPanel) tab.focus();
    };
    followHash();
    window.addEventListener('hashchange', followHash);
  }
  setupLogs(root, sample);
  let snapshot, trigger, receivedAt, toastTimer, historyKey;
  function notice({message, error}) {
    const box = $('#notice');
    box.classList.toggle('error', !!error);
    box.textContent = message;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { box.textContent = ''; }, 4200);
  }

  function act(verb, args = {}) {
    // Keep session controls focusable while the local API responds.
    for (const btn of $$('#providers button, #end-all, #settings')) btn.setAttribute('aria-disabled', 'true');
    trigger('action', {verb, ...args});
  }

  function openDialog(settings) {
    if ($(settings ? '#settings' : '#end-all').hasAttribute('aria-disabled')) return;
    const dialog = $('dialog');
    $('#dialog-title').textContent = settings ? 'Session settings' : 'End all sessions?';
    $('#timeout-settings').hidden = !settings;
    $('#dialog-text').textContent = settings
      ? 'Timeout starts at each session’s last activity. Shortening it can end active sessions immediately.'
      : 'All active local sessions will end. Their history will be kept.';
    if (settings) {
      $('#minutes').replaceChildren(...snapshot.allowed_timeouts.map(n => new Option(n + ' minutes', n)));
      $('#minutes').value = snapshot.idle_timeout_minutes;
    }
    $('#confirm').className = settings ? 'primary' : 'danger';
    $('#confirm').textContent = settings ? 'Save timeout' : 'End all';
    dialog.returnValue = '';
    dialog.onclose = () => {
      if (dialog.returnValue !== 'confirm') return;
      if (settings) act('settings', {minutes: Number($('#minutes').value)});
      else act('end-all');
    };
    dialog.showModal();
  }
  $('#settings').onclick = () => openDialog(true);
  $('#end-all').onclick = () => openDialog(false);
  $('#retry').onclick = () => {
    if ($('#retry').hasAttribute('aria-disabled')) return;
    $('#retry').setAttribute('aria-disabled', 'true');
    trigger('refresh', true);
  };

  function filteredHistory() {
    return snapshot.history.filter(row => !$('#filter').value || row.provider === $('#filter').value);
  }

  function renderHistory() {
    const rows = filteredHistory();
    const filter = $('#filter');
    const provider = snapshot.history.length ? filter.value : '';
    const key = JSON.stringify([provider, rows.map(historyValues)]);
    if (historyKey === key) return;
    historyKey = key;
    $('#export').disabled = !rows.length;
    const history = $('#history');
    if (!rows.length) {
      history.innerHTML = `<div class="empty"><span>${icon('history')}</span>
        <strong role="status">No sessions yet</strong></div>`;
      const empty = history.firstElementChild;
      if (!provider) {
        empty.append('Start a session to see activity here.');
      } else {
        const message = empty.querySelector('strong');
        message.textContent = 'No recent ' + filter.selectedOptions[0].text + ' sessions';
        const clear = document.createElement('button');
        clear.className = 'outline';
        clear.textContent = 'Show all providers';
        clear.onclick = () => {
          filter.value = '';
          renderHistory();
          filter.focus();
        };
        empty.append(clear);
      }
      return;
    }
    const table = document.createElement('table');
    table.setAttribute('aria-label', 'Session history');
    const head = table.createTHead().insertRow();
    for (const label of historyFields) {
      const cell = document.createElement('th');
      cell.textContent = label;
      head.append(cell);
    }
    const body = table.createTBody();
    for (const entry of rows) {
      const row = body.insertRow();
      historyValues(entry).forEach((value, i) => {
        const cell = row.insertCell();
        cell.dataset.label = historyFields[i];
        if (i === 0) cell.innerHTML = logo(entry.provider);
        const text = document.createElement('span');
        if (i === 1) text.className = 'badge ' + value.toLowerCase();
        text.textContent = value;
        cell.append(text);
      });
    }
    history.replaceChildren(table);
  }
  $('#filter').onchange = renderHistory;
  $('#export').onclick = () => {
    const csv = [historyFields, ...filteredHistory().map(historyValues)]
      .map(row => row.join(',')).join('\r\n');
    const link = document.createElement('a');
    link.download = 'cloudpilot-sessions.csv';
    link.href = URL.createObjectURL(new Blob([csv], {type: 'text/csv;charset=utf-8'}));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 2000);
  };

  for (const id of Object.keys(names)) {
    const panel = document.createElement('article');
    panel.className = 'surface provider';
    panel.id = id;
    panel.innerHTML = `<div class="row">${logo(id)}<span class="badge state"></span></div>
      <h3>${names[id]}</h3><div class="timer"></div><div class="actions"></div>`;
    $('#providers').append(panel);
  }
  function renderProvider({provider: id, session}) {
    const actions = $('#' + id + ' .actions');
    const mode = session ? 'active' : 'inactive';
    if (actions.dataset.mode !== mode) {
      actions.dataset.mode = mode;
      const hadFocus = actions.contains(root.getRootNode().activeElement);
      actions.replaceChildren();
      const buttons = session
        ? [['activity', 'refresh', 'Extend'], ['end', 'stop', 'End']]
        : [['start', 'play', 'Start session']];
      for (const [verb, glyph, label] of buttons) {
        const btn = document.createElement('button');
        btn.className = verb === 'start' ? 'primary' : verb === 'activity' ? 'tint' : 'outline end';
        btn.innerHTML = icon(glyph) + label;
        btn.setAttribute('aria-label', label + ' · ' + names[id]);
        btn.onclick = () => {
          if (!btn.hasAttribute('aria-disabled')) act(verb, {provider: id});
        };
        actions.append(btn);
      }
      if (hadFocus) actions.firstElementChild.focus();
    }
    for (const button of actions.children) button.removeAttribute('aria-disabled');
    const badge = $('#' + id + ' .state');
    badge.className = 'badge state ' + mode;
    badge.textContent = session ? 'Active' : 'Inactive';
    const timer = $('#' + id + ' .timer');
    timer.hidden = !session;
    if (session) {
      timer.title = 'Expires ' + utc(session.expires_at) + ' UTC';
      timer.replaceChildren(document.createTextNode(''), document.createElement('span'));
      timer.lastChild.textContent = 'Expires ' + utc(session.expires_at).slice(11, 16) + ' UTC';
    }
  }

  let checking = false;
  function tick() {
    if (!snapshot) return;
    for (const {provider, session} of snapshot.providers) {
      if (!session) continue;
      const elapsed = Math.floor((Date.now() - receivedAt) / 1000);
      const left = Math.max(0, session.seconds_until_expiry - elapsed);
      const warning = left <= snapshot.warning_minutes * 60;
      const timer = $('#' + provider + ' .timer');
      timer.classList.toggle('warn', warning);
      const digits = n => String(n).padStart(2, '0');
      timer.firstChild.textContent = digits(Math.floor(left / 60)) + ':' + digits(left % 60) + (warning ? ' · Expiring soon' : ' left');
      if (left === 0 && !checking) {
        checking = true;
        trigger('refresh', true);
      }
    }
  }

  return {
    tick,
    update(data, setTriggerValue) {
      trigger = setTriggerValue;
      receivedAt = Date.now();
      const previous = snapshot;
      snapshot = data.snapshot;
      checking = false;
      if (data.notice) notice(data.notice);
      $('#settings').removeAttribute('aria-disabled');
      $('#end-all').removeAttribute('aria-disabled');
      const focused = root.getRootNode().activeElement;
      const dialog = $('dialog[open]');
      if (!snapshot) dialog?.close('cancel');
      $('#settings').disabled = !snapshot;
      $('#retry').removeAttribute('aria-disabled');
      $('#online').hidden = !snapshot;
      $('#offline').hidden = !!snapshot;
      if (previous === undefined || !!previous !== !!snapshot) {
        $('#status').className = snapshot ? 'up' : 'down';
        $('#status').textContent = snapshot ? 'API online' : 'API offline';
      }
      $('#count').textContent = snapshot ? snapshot.active_sessions + ' / 3' : '—';
      $('#timeout').textContent = snapshot ? snapshot.idle_timeout_minutes + ' min' : '—';
      $('#warning').textContent = snapshot ? snapshot.warning_minutes + ' min' : '—';
      if (!snapshot) {
        if (dialog || focused === $('#settings') || $('#online').contains(focused)) {
          $('#retry').focus();
        }
        return;
      }
      for (const item of snapshot.providers) renderProvider(item);
      const endAll = $('#end-all');
      if (focused === $('#retry') || (!snapshot.active_sessions && focused === endAll)) {
        $('#providers button')?.focus();
      }
      endAll.disabled = !snapshot.active_sessions;
      const expired = snapshot.history.filter(row => row.end_reason === 'idle_timeout' &&
        previous?.providers.some(entry => entry.session?.id === row.id));
      if (expired.length) {
        notice({message: 'Idle timeout · ' + expired.map(row => names[row.provider]).join(', ')});
      }
      renderHistory();
      tick();
    },
  };
}

export default function({parentElement, data, setTriggerValue}) {
  const root = parentElement.querySelector('#console');
  root.dashboard ??= setupConsole(root, data.sample);
  root.dashboard.update(data, setTriggerValue);
  const timer = setInterval(root.dashboard.tick, 1000);
  return () => clearInterval(timer);
}


function setupAccounts(root) {
  const local = typeof localKey !== 'undefined' && !!localKey;
  const providers = {
    aws: ['AWS', 'https://console.aws.amazon.com/', 'AWS CLI v2'],
    azure: ['Azure', 'https://portal.azure.com/', 'Azure CLI'],
    gcp: ['Google Cloud', 'https://console.cloud.google.com/', 'Google Cloud CLI'],
  };
  root.querySelector('#account-help').textContent = local
    ? 'Sign in with your provider. Identity checks are snapshots. Reading resource status is optional and may incur provider charges.'
    : 'Sign in directly at the official cloud console. This page cannot see your login. Use local verification below to check your identity in CloudPilot.';
  for (const [id, [label, url, cli]] of Object.entries(providers)) {
    const panel = document.createElement('article');
    panel.className = 'surface account';
    panel.innerHTML = `<div class="row">${logo(id)}<span class="badge">${local ? 'Local CLI' : 'External console'}</span></div>
      <h2>${names[id]}</h2>
      <p role="status">${local ? 'No identity checked' : 'Opens ' + new URL(url).hostname}</p>
      <a class="portal primary" href="${url}" target="_blank" rel="noopener noreferrer">Sign in to ${label}</a>
      <small>Local verification via ${cli}</small>`;
    if (local) {
      const link = panel.querySelector('a');
      link.className = 'console-link';
      link.textContent = 'Open console';
      const actions = document.createElement('div');
      actions.className = 'actions';
      const state = panel.querySelector('p');
      const installed = localSetup[id];
      const needsProject = id === 'gcp' && !localSetup.projectConfigured;
      panel.querySelector('.badge').textContent = installed ? 'CLI found' : 'CLI missing';
      const guide = panel.querySelector('small');
      if (!installed) {
        const docs = {
          aws: 'https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html',
          azure: 'https://learn.microsoft.com/cli/azure/install-azure-cli',
          gcp: 'https://cloud.google.com/sdk/docs/install',
        };
        const install = link.cloneNode(false);
        install.href = docs[id];
        install.textContent = 'Install ' + cli;
        guide.replaceChildren(install, ', then restart CloudPilot.');
      } else {
        guide.textContent = 'Local verification via ' + cli;
      }
      if (needsProject) {
        guide.append(' For resource status, set CLOUDPILOT_GCP_PROJECT to your project ID before starting CloudPilot.');
      }
      const report = document.createElement('div');
      report.className = 'resource-report';
      report.setAttribute('aria-live', 'polite');
      for (const action of ['login', 'check', 'health']) {
        const button = document.createElement('button');
        button.disabled = !installed || (action === 'health' && needsProject);
        button.className = action === 'login' ? 'primary' : 'outline';
        button.textContent = {login: 'Sign in', check: 'Check identity', health: 'Read resource status'}[action];
        button.setAttribute('aria-label', button.textContent + ' · ' + label);
        button.onclick = async () => {
          // Keep the initiating button focusable through provider redirects.
          if (button.getAttribute('aria-disabled') === 'true') return;
          const buttons = root.querySelectorAll('.account button');
          buttons.forEach(item => item.setAttribute('aria-disabled', 'true'));
          report.replaceChildren();
          state.classList.remove('verified');
          state.textContent = action === 'login' ? 'Complete sign-in in your browser…' : action === 'health' ? 'Checking resources…' : 'Checking identity…';
          try {
            const response = await fetch('/' + action + '/' + id, {
              method: 'POST', headers: {'X-CloudPilot': localKey}, redirect: 'error',
            });
            const result = await response.json();
            if (!response.ok) {
              state.textContent = result.error || 'Restart the local dashboard.';
              return;
            }
            state.textContent = result.identity + ' · Verified ' + new Date(result.checked).toLocaleString();
            state.classList.add('verified');
            for (const [title, counts] of Object.entries(result.health || {})) {
              const heading = document.createElement('strong');
              heading.textContent = title;
              const summary = document.createElement('p');
              summary.textContent = counts === null ? 'Unavailable. Check permissions and configured region or project.'
                : Object.entries(counts).map(([name, count]) => name + ' · ' + count).join(' / ') || 'No resources found';
              report.append(heading, summary);
            }
          } catch {
            state.textContent = 'Local server unavailable. Restart python connect.py.';
          } finally {
            buttons.forEach(item => item.removeAttribute('aria-disabled'));
          }
        };
        actions.append(button);
      }
      link.before(actions, report);
    }
    root.querySelector('#connections').append(panel);
  }
}
