import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { parseEvents, recurringIssues } from '../frontend/logs.mjs';

test('sample retains source, timestamp, severity and evidence', () => {
  const sample = readFileSync(new URL('../sample_logs/application_sample.log', import.meta.url), 'utf8');
  const events = parseEvents(sample);
  assert.equal(events.length, 6);
  assert.equal(events.filter(e => e.severity === 'Error').length, 2);
  assert.deepEqual(events[2], {
    time: '2026-11-08T10:01:12Z',
    severity: 'Warning',
    source: 'orders',
    message: 'database connection pool at 80 percent service=orders',
  });
});

test('text preserves unknown lines and groups repeated errors by source and severity', () => {
  const rows = parseEvents([
    '2026-01-02 13:42:00 [ERROR] busy service=mail request_id=one',
    '[ERROR] busy service=mail request_id=two',
    'WARN busy service=mail request_id=three',
    'ERROR busy service=api request_id=four',
    'not a timestamp',
  ].join('\r\n'));
  assert.equal(rows[4].severity, 'Other');
  assert.deepEqual(recurringIssues(rows), [
    {label: 'Error · mail · busy service=mail request_id=…', count: 2},
  ]);
});

test('CSV handles CRLF records, quoted commas, newlines and escaped quotes', () => {
  const csv = 'service,severity,message\r\nworker,WARN,"check ""port"",\nretry"\r\n';
  assert.deepEqual(parseEvents(csv, true), [
    {time: '', source: 'worker', severity: 'Warning', message: 'check "port",\nretry'},
  ]);
});

test('invalid files fail clearly', () => {
  assert.throws(() => parseEvents(''), /no events/);
  assert.throws(() => parseEvents('x\0'), /UTF-8/);
  assert.throws(() => parseEvents('event\n'.repeat(10001)), /10,000/);
  assert.throws(() => parseEvents('x,'.repeat(100) + 'message', true), /100 columns/);
  assert.throws(() => parseEvents('time,date\none,two', true), /header/);
  assert.throws(() => parseEvents('message\n"unfinished', true), /quoted/);
  assert.throws(() => parseEvents('message\na,b', true), /columns/);
});

test('CSV rejects misplaced quotes instead of merging log messages', () => {
  for (const text of ['message\n"failure"tail', 'message\nfirst "part\nsecond"']) {
    assert.throws(() => parseEvents(text, true), /quoted/);
  }
});

test('CSV preserves explicitly empty messages and ignores blank lines', () => {
  const rows = parseEvents('message\r\n""\r\n\r\n"ok"\r\n""', true);
  assert.deepEqual(rows.map(row => row.message), ['', 'ok', '']);
});

test('documented CSV fields take precedence over aliases in any order', () => {
  const columns = ['event', 'service', 'severity', 'date', 'message', 'source', 'level', 'timestamp'];
  const values = ['101', 'api', 'DEBUG', 'yesterday', 'Payment failed', 'worker', 'ERROR', '12:00'];
  for (const reverse of [false, true]) {
    const order = row => (reverse ? [...row].reverse() : row).join(',');
    assert.deepEqual(parseEvents(order(columns) + '\n' + order(values), true), [
      {message: 'Payment failed', source: 'worker', severity: 'Error', time: '12:00'},
    ]);
  }
});

test('ambiguous log columns fail before any messages can be discarded', () => {
  assert.throws(() => parseEvents(' Message ,MESSAGE\nfirst,second', true), /duplicate.*message/i);
  assert.throws(() => parseEvents('msg,service,Service\ntest,one,two', true), /duplicate.*service/i);
});

test('CSV source padding does not split recurring issues or alter messages', () => {
  const events = parseEvents('source,level,message\n api ,ERROR, busy \napi,ERROR, busy \n   ,INFO,ok', true);
  assert.deepEqual(events.map(event => event.source), ['api', 'api', '']);
  assert.equal(events[0].message, ' busy ');
  assert.equal(recurringIssues(events)[0].count, 2);
});

test('text filters distinguish quoted sources without rewriting the evidence', () => {
  const rows = parseEvents([
    'ERROR service="orders east" retry',
    "WARN source='orders west' slow",
    'INFO source="" online',
    String.raw`INFO source="team \"A\"" ready`,
    'WARN source="unfinished',
    'INFO service=api ready',
  ].join('\n'));
  assert.deepEqual(rows.map(row => row.source), ['orders east', 'orders west', '', 'team "A"', '', 'api']);
  assert.equal(rows[0].message, 'service="orders east" retry');
});
