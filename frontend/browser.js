// Standalone demo. Keep session state in this tab and reuse the Streamlit views.
const sessions = new Map();
const history = [];
const allowed = [5, 10, 15, 30];
let minutes = 15;
const iso = ms => new Date(ms).toISOString();
const root = document.querySelector('#console');
// Streamlit supplies its own main landmark when embedding this workspace.
root.querySelector('.content').setAttribute('role', 'main');
const dashboard = setupConsole(root, sample);

function end(id, reason, at) {
  const row = sessions.get(id);
  Object.assign(row, {status: 'ended', end_reason: reason, ended_at: iso(at)});
  sessions.delete(id);
}

function refresh() {
  const now = Date.now();
  for (const [id, row] of sessions) {
    const expiry = Date.parse(row.last_activity_at) + minutes * 60000;
    if (now >= expiry) end(id, 'idle_timeout', expiry);
    else {
      row.expires_at = iso(expiry);
      row.seconds_until_expiry = Math.ceil((expiry - now) / 1000);
    }
  }
  dashboard.update({snapshot: {
    providers: Object.keys(names).map(provider => ({provider, session: sessions.get(provider)})),
    allowed_timeouts: allowed, idle_timeout_minutes: minutes, warning_minutes: 2,
    active_sessions: sessions.size, history: history.slice(0, 25),
  }}, handle);
  root.querySelector('#status').textContent = 'Browser demo';
}

function handle(event, action) {
  if (event === 'action') {
    refresh();
    const {verb, provider} = action;
    const now = Date.now();
    if (verb === 'settings' && allowed.includes(action.minutes)) minutes = action.minutes;
    if (verb === 'end-all') for (const id of sessions.keys()) end(id, 'end_all', now);
    if (verb === 'start' && !sessions.has(provider)) {
      const row = {provider, id: crypto.randomUUID(), status: 'active',
        started_at: iso(now), last_activity_at: iso(now)};
      sessions.set(provider, row);
      history.unshift(row);
      history.length = Math.min(25, history.length);
    }
    if (sessions.has(provider)) {
      if (verb === 'end') end(provider, 'manual', now);
      if (verb === 'activity') sessions.get(provider).last_activity_at = iso(now);
    }
  }
  refresh();
}

refresh();
setInterval(dashboard.tick, 1000);
document.addEventListener('visibilitychange', refresh);
