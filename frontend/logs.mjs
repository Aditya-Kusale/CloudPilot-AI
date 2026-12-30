// Local only. Neither filenames nor event text cross the Streamlit bridge.
function csvRows(text) {
  const rows = [];
  let row = [], field = '', quoted = false, closed = false;
  for (let i = 0; i < text.length; i++) {
    const char = text[i];
    if (char === '"') {
      if (quoted && text[i + 1] === '"') {
        field += '"';
        i++;
      } else {
        if (closed || (!quoted && field)) throw Error('Unexpected quote in an unquoted CSV field.');
        closed = quoted;
        quoted = !quoted;
      }
    } else if (!quoted && char === ',') {
      row.push(field);
      field = '';
      closed = false;
      if (row.length >= 100) throw Error('CSV files can have at most 100 columns.');
    } else if (!quoted && (char === '\n' || char === '\r')) {
      if (row.length || field.trim() || closed) rows.push([...row, field]);
      if (rows.length > 10001) throw Error('Choose a file with up to 10,000 events.');
      row = [];
      field = '';
      closed = false;
    } else {
      if (closed) throw Error('Unexpected text after a quoted CSV field.');
      field += char;
    }
  }
  if (quoted) throw Error('Incomplete quoted field in CSV.');
  if (row.length || field.trim() || closed) rows.push([...row, field]);
  return rows;
}

export function parseEvents(text, csv = false) {
  if (text.includes('\0')) throw Error('Choose a UTF-8 text file.');
  const events = [];
  function add(time, level, source, message) {
    if (events.length >= 10000) throw Error('Choose a file with up to 10,000 events.');
    const normal = level.toUpperCase().trim();
    const severity = ({
      INFO: 'Info', WARN: 'Warning', WARNING: 'Warning', ERROR: 'Error', ERR: 'Error',
      CRITICAL: 'Error', FATAL: 'Error', DEBUG: 'Debug', TRACE: 'Trace',
    })[normal] || 'Other';
    events.push({time, severity, source: source.trim(), message});
  }

  if (csv) {
    const [header = [], ...rows] = csvRows(text);
    const names = header.map(s => s.trim().toLowerCase());
    // Prefer the documented field even if an alias appears earlier in the file.
    function index(...keys) {
      for (const key of keys) {
        const column = names.indexOf(key);
        if (column < 0) continue;
        if (names.lastIndexOf(key) !== column) throw Error('Duplicate CSV column: ' + key + '. Rename one column.');
        return column;
      }
      return -1;
    }
    const time = index('timestamp', 'time', 'date');
    const level = index('level', 'severity');
    const source = index('source', 'service', 'logger');
    const message = index('message', 'msg', 'event');
    if (message < 0) throw Error('CSV needs a header row with a message column.');
    for (const row of rows) {
      if (row.length !== header.length) throw Error('Check the number of columns in each CSV row.');
      add(row[time] || '', row[level] || '', row[source] || '', row[message]);
    }
  } else {
    for (const raw of text.matchAll(/[^\r\n]+/g)) {
      let line = raw[0].trim();
      if (!line) continue;
      const time = line.match(/^\[?(\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?)\]?\s*/);
      if (time) line = line.slice(time[0].length);
      const level = line.match(/^\[?(INFO|WARN(?:ING)?|ERR(?:OR)?|CRITICAL|DEBUG|TRACE|FATAL)\b\]?[\s:-]*/i);
      if (level) line = line.slice(level[0].length);
      // Keep the original message intact while decoding quoted source labels.
      const field = line.match(/\b(?:service|source)=(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)'|([^\s"'][^\s]*))/);
      const source = field?.[3] ?? (field?.[1] ?? field?.[2] ?? '').replace(/\\(["'\\])/g, '$1');
      add(time?.[1] || '', level?.[1] || '', source, line || raw[0]);
    }
  }
  if (!events.length) throw Error('This file has no events.');
  return events;
}

// Group only matching messages from the same source and severity. Ignore
// request identifiers, which are usually unique even for a repeating issue.
export function recurringIssues(events) {
  const groups = new Map();
  for (const {source, severity, message} of events) {
    if (severity !== 'Error' && severity !== 'Warning') continue;
    const normalized = message.replace(/\b(request_id|trace_id)=\S+/gi, '$1=…');
    const key = JSON.stringify([severity, source, normalized]);
    const group = groups.get(key) || {label: [severity, source, normalized].filter(Boolean).join(' · '), count: 0};
    group.count++;
    groups.set(key, group);
  }
  return Array.from(groups.values()).filter(group => group.count > 1)
    .sort((a, b) => b.count - a.count).slice(0, 5);
}

function setupLogs(root, sample) {
  const $ = selector => root.querySelector(selector);
  const size = 50;
  let events = [], page = 0, selection = 0;

  function render() {
    const filter = $('#severity').value;
    const sourceFilter = $('#source-filter');
    const source = sourceFilter.selectedIndex === 0 ? null : sourceFilter.value.trim();
    for (const button of $('#levels').children) {
      button.setAttribute('aria-pressed', button.value === filter);
    }
    const term = $('#search').value.toLowerCase().trim();
    $('#clear-logs').disabled = !(filter || source !== null || term);
    const matches = events.filter(event =>
      (source === null || event.source === source) &&
      (!filter || event.severity === filter) &&
      (!term || Object.values(event).some(s => s.toLowerCase().includes(term))));
    const pages = Math.max(1, Math.ceil(matches.length / size));
    $('#matches').textContent = matches.length;
    $('#events').replaceChildren();
    if (!matches.length) {
      $('#events').innerHTML = '<div class="empty">No matching events. Try a different search or clear filters.</div>';
    }
    for (const event of matches.slice(page * size, page * size + size)) {
      const row = document.createElement('div');
      row.className = 'event';
      for (const [name, value] of Object.entries(event)) {
        const cell = document.createElement('span');
        cell.className = name === 'severity' ? 'badge ' + value.toLowerCase() : name;
        cell.textContent = value || '—';
        row.append(cell);
      }
      $('#events').append(row);
    }
    $('#previous').disabled = page === 0;
    $('#next').disabled = page + 1 >= pages;
    $('#page').textContent = 'Page ' + (page + 1) + ' of ' + pages;
    $('.pager').hidden = pages === 1;
  }

  function load(text, name, isSample = false) {
    events = parseEvents(text, /\.csv$/i.test(name));
    page = 0;
    $('#filename').textContent = (isSample ? 'Sample · ' : '') + name;
    $('#file-error').hidden = true;
    $('#sample').disabled = isSample;
    $('#search').value = '';
    $('#severity').replaceChildren(new Option('All levels', ''));
    const sources = new Set(events.map(e => e.source).filter(Boolean));
    const sourceFilter = $('#source-filter');
    sourceFilter.replaceChildren(new Option('All sources', ''));
    for (const source of [...sources].sort()) {
      const label = ['Missing source', 'All sources'].includes(source) ? 'Source: ' + source : source;
      sourceFilter.add(new Option(label, source));
    }
    // A single space cannot collide with a trimmed source or the empty reset value.
    if (sources.size && events.some(e => !e.source)) sourceFilter.add(new Option('Missing source', ' '));
    sourceFilter.hidden = sourceFilter.options.length < 3;
    $('#source-total').textContent = sources.size + (sources.size === 1 ? ' source' : ' sources');
    $('#event-total').textContent = events.length.toLocaleString();
    $('#levels').replaceChildren();
    $('#segments').replaceChildren();
    for (const level of ['Error', 'Warning', 'Info', 'Debug', 'Trace', 'Other']) {
      const count = events.filter(event => event.severity === level).length;
      if (!count) continue;
      $('#severity').add(new Option(level));
      const segment = document.createElement('span');
      segment.dataset.level = level;
      segment.style.flex = String(count);
      $('#segments').append(segment);
      const button = document.createElement('button');
      button.value = level;
      button.dataset.level = level;
      button.textContent = level;
      const number = document.createElement('b');
      number.textContent = count.toLocaleString();
      button.append(number);
      button.title = (count * 100 / events.length).toFixed(1) + '% of all events';
      button.onclick = () => {
        $('#severity').value = $('#severity').value === level ? '' : level;
        page = 0;
        render();
      };
      $('#levels').append(button);
    }
    const issues = recurringIssues(events);
    $('#repeats').hidden = !issues.length;
    $('#repeats ol').replaceChildren();
    for (const issue of issues) {
      const row = document.createElement('li');
      const count = document.createElement('b');
      const detail = document.createElement('span');
      count.textContent = issue.count + '×';
      detail.textContent = issue.label;
      row.append(count, detail);
      $('#repeats ol').append(row);
    }
    render();
  }

  $('#clear-logs').onclick = () => {
    $('#severity').value = $('#source-filter').value = $('#search').value = '';
    page = 0;
    render();
    $('#search').focus();
  };
  $('#source-filter').onchange = $('#search').oninput = $('#severity').onchange = () => { page = 0; render(); };
  function changePage(step) {
    page += step;
    render();
    // The pager can disable its active button or leave new events above the viewport.
    const results = $('#events');
    results.focus({preventScroll: true});
    results.scrollIntoView({block: 'start'});
  }
  $('#previous').onclick = () => changePage(-1);
  $('#next').onclick = () => changePage(1);
  $('#sample').onclick = () => {
    selection++;
    load(sample, 'application_sample.log', true);
    $('#search').focus();
  };
  $('#choose').onclick = () => $('#file').click();
  $('#file').onchange = async event => {
    const file = event.target.files[0];
    if (!file) return;
    // A slower read must not replace a newer selection or its error message.
    const request = ++selection;
    event.target.value = '';
    try {
      if (file.size > 2_000_000) throw Error('Choose a file of 2 MB or less.');
      if (!/\.(txt|log|csv)$/i.test(file.name)) throw Error('Choose a LOG, TXT or CSV file.');
      const contents = new TextDecoder('utf-8', {fatal: true}).decode(await file.arrayBuffer());
      if (selection === request) load(contents, file.name);
    } catch (error) {
      if (selection !== request) return;
      $('#file-error').hidden = false;
      $('#file-error').textContent = error instanceof TypeError ? 'Choose a UTF-8 text file.' : error.message;
    }
  };
  load(sample, 'application_sample.log', true);
}
