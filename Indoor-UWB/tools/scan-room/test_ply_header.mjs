// Pure header-sniff tests, synthetic strings only. No real scans.
import assert from 'node:assert/strict';
import { parsePlyHeader } from './ply_header.mjs';
const H = (fmt, extra = '', n = 3) =>
  `ply\nformat ${fmt} 1.0\nelement vertex ${n}\nproperty float x\nproperty float y\nproperty float z\n${extra}end_header\n`;
assert.deepEqual(parsePlyHeader(H('ascii')).format, 'ascii');
assert.equal(parsePlyHeader(H('binary_little_endian')).vertices, 3);
assert.equal(parsePlyHeader(H('ascii', 'property uchar red\n')).properties.length, 4);
assert.throws(() => parsePlyHeader(H('binary_big_endian')), /big-endian/);
assert.throws(() => parsePlyHeader(H('ascii', 'property float f_dc_0\n')), /splat/);
assert.throws(() => parsePlyHeader(H('ascii', 'property float opacity\n')), /splat/);
assert.throws(() => parsePlyHeader('not a ply at all'), /No parece un PLY/);
assert.throws(() => parsePlyHeader('ply\nformat ascii 1.0\nelement vertex 5\n'), /incompleta/);
assert.throws(() => parsePlyHeader('ply\nformat ascii 1.0\nelement face 2\nend_header\n'), /sin elemento vertex/);
assert.throws(() => parsePlyHeader(H('ascii', '', 0)), /0 vertices/);
assert.throws(() => parsePlyHeader('ply\nformat binary_little_endian 2.0\nelement vertex 1\nend_header\n'), /no reconocido/);
assert.equal(parsePlyHeader(H('ascii', '', 499999)).vertices, 499999);
console.log('12 ply-header assertions PASS (synthetic headers only)');
