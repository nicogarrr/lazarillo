// Feed simulated delivery times to the actual inline onData, with a constant
// synthetic low z. Tests only timer continuity; not a fall detector evaluation.
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

const sketch = readFileSync(new URL('../../../firmware/tag/uwb_tag/uwb_tag.ino', import.meta.url), 'utf8');
const block = (start, end) => {
  const a = sketch.indexOf(start), b = sketch.indexOf(end, a);
  if (a < 0 || b < a) throw new Error('Review inline web UI extraction');
  return sketch.slice(a, b);
};
const code = block('const STALE_FIX_MS =', 'const logs =') +
  block('function isStaleFix(', 'function raiseFall()') +
  '\nfunction raiseFall() { S.fall = true; }\n({ onData, S, STALE_FIX_MS })';
const [header, ...lines] = readFileSync(0, 'utf8').trim().split(/\r?\n/);
const cols = header.split(',');
const wanted = ['t_us', 'tag_id', 'seq', 'fix_valid', 'fix_age_ms', 'z_clamped', 'x', 'y'];
if (wanted.some(k => !cols.includes(k))) throw new Error('Expected raw --trace CSV on stdin');
const tags = new Map();
for (const line of lines) {
  const cells = line.split(',');
  const row = Object.fromEntries(wanted.map(k => [k, Number(cells[cols.indexOf(k)])]));
  if (!Object.values(row).every(Number.isFinite) || cells.length !== cols.length) {
    throw new Error('Malformed trace row');
  }
  if (row.t_us < 6600000) continue;
  if (!tags.has(row.tag_id)) {
    const ui = runInNewContext(code, {
      cfg: { fallOn: true, fallZ: 0.5, fallSecs: 2 },
      $: () => ({}), roomAt: () => undefined, renderAnchors() {}, plan: {},
      window: {}, tagPosition: {}, tagTarget: {}, havePoint: false,
    });
    tags.set(row.tag_id, { ui, n: 0, last: 0, maxGap: 0, first: null });
  }
  const state = tags.get(row.tag_id);
  const now = row.t_us / 1000;
  if (now <= state.last) throw new Error('Non-monotonic packet time');
  if (state.last) state.maxGap = Math.max(state.maxGap, now - state.last);
  state.last = now;
  state.n++;
  state.ui.onData({
    boot_id: 1, seq: row.seq, fix_age_ms: row.fix_age_ms,
    fix_valid: Boolean(row.fix_valid), z_clamped: Boolean(row.z_clamped),
    position: { x: row.x, y: row.y, z: 0.25 },
  }, now);
  if (state.ui.S.fall && state.first === null) state.first = row.t_us;
}
if (!tags.size) throw new Error('No packets after warm-up');
console.log('tag_id,observed_packets,max_gap_ms,threshold_ms,first_synthetic_alert_us');
for (const [id, state] of tags) {
  console.log([id, state.n, state.maxGap.toFixed(3), state.ui.STALE_FIX_MS, state.first ?? 'none'].join(','));
}
