// Run the actual packet handling code embedded in the tag UI, with synthetic packets only.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const sketch = readFileSync(process.argv[2] ?? new URL('../../../firmware/tag/uwb_tag/uwb_tag.ino', import.meta.url), 'utf8');
const start = sketch.indexOf('// ---- estado de la persona ----');
const end = sketch.indexOf('function raiseFall()', start);
assert.ok(start >= 0 && end > start, 'packet handler not found');
const handler = sketch.slice(start, end);
const ts = sketch.indexOf('// ---- transporte: WebSocket');
const te = sketch.indexOf('// ---- navegacion y ajustes ----', ts);
assert.ok(ts > end && te > ts, 'transport handler not found');
const transport = sketch.slice(ts, te);

function fakeTransport() {
  const requests = [], sockets = [];
  let now = 1000;
  class WebSocket {
    static OPEN = 1;
    readyState = 0;
    handlers = {};
    constructor() { sockets.push(this); }
    addEventListener(type, cb) { this.handlers[type] = cb; }
    close() { this.readyState = 3; }
    message(data) { this.handlers.message({data: JSON.stringify(data)}); }
  }
  const ctx = vm.createContext({ WebSocket, console,
    Date: class extends Date { static now() { return now; } },
    fetch() { return new Promise(resolve => requests.push(data => resolve({json: async () => data}))); },
    setInterval() {}, setTimeout() {},
  });
  vm.runInContext(`
    const window = {location: {host: 'example.invalid'}}, plan = {}, cfg = {fallOn: false};
    const tagTarget = {x: 0, y: 0}, tagPosition = {x: 0, y: 0};
    let havePoint = false;
    const $ = () => ({textContent: ''});
    const renderAnchors = () => {}, roomAt = () => undefined, render = () => {};
    ${handler}
    ${transport}
    function snapshot() { return {boot: lastPacketBoot, seq: lastPacketSeq, seen: S.lastMsg}; }
  `, ctx);
  return {request: ctx.fetchData, snapshot: ctx.snapshot, resolve: requests, sockets,
    advance(delta) { now += delta; }};
}
const packet = (boot_id, seq) => ({boot_id, seq, fix_valid: true, fix_age_ms: 10, position: {x: 1, y: 1, z: 1}});
const drain = () => new Promise(resolve => setImmediate(resolve));


function setup() {
  const ctx = vm.createContext({});
  vm.runInContext(`
    const window = {}, plan = {}, cfg = { fallOn: true, fallZ: 0.4, fallSecs: 1 };
    const tagTarget = {x: 0, y: 0}, tagPosition = {x: 0, y: 0};
    let havePoint = false, raised = 0;
    const node = () => ({ textContent: '', appendChild() {} });
    const document = { createElement: node, createTextNode: node };
    const tech = node(), $ = () => tech;
    const renderAnchors = () => {}, roomAt = () => 'Room', highlight = () => {};
    ${handler}
    function raiseFall() { raised++; S.fall = true; }
    function receive(boot_id, seq, now, z = 1.5) {
      onData({boot_id, seq, fix_valid: true, fix_age_ms: 10, position: {x: 1, y: 1, z}}, now);
      return {now: S.lastMsg, z: S.z, seq: lastPacketSeq, boot: lastPacketBoot, raised, freshSince: S.freshSince};
    }
  `, ctx);
  return (boot, seq, now, z) => ctx.receive(boot, seq, now, z);
}

test('an older or duplicate frame cannot refresh timestamps or replace height', () => {
  const receive = setup();
  receive(3, 10, 1000);
  receive(3, 12, 1200);
  const late = receive(3, 11, 1400, 0.2);
  assert.equal(late.seq, 12);
  assert.equal(late.now, 1200);
  assert.equal(late.z, 1.5);
  assert.equal(receive(3, 12, 1500).now, 1200);
});

test('late low frames cannot sustain an alert after newer standing measurements', () => {
  const receive = setup();
  receive(3, 100, 1000);
  for (let k = 0; k < 5; k++) {
    const frame = receive(3, 90 + k, 1200 + 300 * k, 0.2);
    assert.equal(frame.raised, 0);
  }
  assert.equal(receive(3, 101, 2600).z, 1.5);
});

test('uint32 wrap accepts the next frame and rejects older or ambiguous half-range', () => {
  const receive = setup();
  assert.equal(receive(3, 0xFFFFFFFE, 1000).seq, 0xFFFFFFFE);
  assert.equal(receive(3, 0xFFFFFFFF, 1010).seq, 0xFFFFFFFF);
  assert.equal(receive(3, 0, 1020).seq, 0);
  assert.equal(receive(3, 1, 1030).seq, 1);
  assert.equal(receive(3, 0xFFFFFFFF, 1040).seq, 1);
  assert.equal(receive(3, 0x80000001, 1050).seq, 1);
});

test('a reboot restarts freshness but late packets from the previous boot do not', () => {
  const receive = setup();
  receive(7, 91, 1000);
  assert.equal(receive(4, 1, 1100).freshSince, 1100);
  const old = receive(7, 92, 1300, 0.1);
  assert.equal(old.boot, 4);
  assert.equal(old.now, 1100);
  assert.equal(receive(4, 2, 1400).seq, 2);
});

test('regular ordered fresh low frames still sustain the existing alert', () => {
  const receive = setup();
  for (let k = 0; k < 4; k++) assert.equal(receive(3, k, 1000 + k * 300, 0.2).raised, 0);
  assert.equal(receive(3, 4, 2200, 0.2).raised, 1);
});


test('an HTTP result in flight cannot replace a WebSocket fix after reconnect', async () => {
  const t = fakeTransport();
  t.request();
  t.advance(100);
  t.sockets[0].readyState = 1;
  t.sockets[0].message(packet(22, 1));
  t.advance(100);
  t.resolve[0](packet(11, 2500));
  await drain();
  assert.equal(t.snapshot().boot, 22);
  assert.equal(t.snapshot().seen, 1100);
  t.sockets[0].message(packet(22, 2));
  assert.equal(t.snapshot().seq, 2);
});

test('the earlier HTTP result is ignored only after a newer result was accepted', async () => {
  const t = fakeTransport();
  t.request(); t.request(); t.request();
  t.resolve[1](packet(22, 1)); // latest accepted result; third request still pending.
  await drain();
  assert.equal(t.snapshot().boot, 22);
  t.resolve[0](packet(11, 2500)); // older request now arrives late.
  await drain();
  assert.equal(t.snapshot().boot, 22);
  t.resolve[2](packet(22, 2));
  await drain();
  assert.equal(t.snapshot().seq, 2);
});
