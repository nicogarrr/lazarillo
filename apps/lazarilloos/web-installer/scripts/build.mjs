import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { apkName, PACKAGE, validRelease } from '../src/release.js';

const root = fileURLToPath(new URL('../', import.meta.url));
const dist = resolve(root, 'dist');
// A failed build must not leave the previous release ready to deploy.
rmSync(dist, { recursive: true, force: true });
const release = JSON.parse(readFileSync(resolve(root, 'official-release.json'), 'utf8'));
let bytes;
if (release !== null) {
  if (!validRelease(release)) throw new Error('Metadatos de APK oficial no válidos.');
  const input = process.env.LAZARILLO_RELEASE_APK;
  const apksigner = process.env.APKSIGNER;
  const aapt2 = process.env.AAPT2;
  if (!input || !apksigner || !aapt2) throw new Error('Se necesitan LAZARILLO_RELEASE_APK, APKSIGNER y AAPT2.');
  const stat = statSync(input);
  if (!stat.isFile() || stat.size !== release.apkBytes) throw new Error('Tamaño de APK inesperado.');
  bytes = readFileSync(input);
  if (bytes.length !== release.apkBytes || createHash('sha256').update(bytes).digest('hex') !== release.apkSha256) {
    throw new Error('El APK no coincide con la huella fijada en el repositorio.');
  }
  const directory = mkdtempSync(resolve(tmpdir(), 'lazarillo-release-'));
  try {
    // Verify the exact bytes retained in memory, not a path that can change between checks.
    const candidate = resolve(directory, 'artifact.apk');
    writeFileSync(candidate, bytes, { flag: 'wx', mode: 0o600 });
    const verification = execFileSync(apksigner, ['verify', '--min-sdk-version', '28', '--print-certs', candidate], { encoding: 'utf8' });
    const signers = [...verification.matchAll(/^Signer #\d+ certificate SHA-256 digest: ([a-f0-9]{64})[\t ]*$/gmi)];
    if (signers.length !== 1 || signers[0][1].toLowerCase() !== release.signerSha256) {
      throw new Error('El APK no tiene exactamente la firma oficial esperada.');
    }
    const metadata = execFileSync(aapt2, ['dump', 'badging', candidate], { encoding: 'utf8' });
    if (/^package: name='([^']+)'/m.exec(metadata)?.[1] !== PACKAGE) throw new Error('El paquete no es LazarilloOS.');
  } finally { rmSync(directory, { recursive: true, force: true }); }
}
execFileSync(process.execPath, [resolve(root, 'node_modules/vite/bin/vite.js'), 'build', '--base=./'], { cwd: root, stdio: 'inherit' });
if (bytes) writeFileSync(resolve(dist, apkName(release)), bytes, { flag: 'wx' });
