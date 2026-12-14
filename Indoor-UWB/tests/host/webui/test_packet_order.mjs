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
