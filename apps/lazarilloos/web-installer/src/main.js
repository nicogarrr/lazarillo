import release from '../official-release.json';
import { validRelease } from './release.js';
import { provision } from './provision.js';
import { MIN_SDK, supportProblem } from './device-info.js';
import { connectUsb } from './usb.js';

const element = (id) => document.getElementById(id);
const consent = element('consent');
const connect = element('connect');
const disconnect = element('disconnect');
const install = element('install');
const installConsent = element('install-consent');
const installStatus = element('install-status');
const status = element('status');
const support = element('support');
const mode = import.meta.env.DEV && new URLSearchParams(location.search).get('modo') === 'simulado';
const problem = mode ? null : supportProblem({
  isSecureContext, topLevel: window.top === window, userAgent: navigator.userAgent,
  usb: navigator.usb,
});
const copy = {
  https: 'Abre esta página por HTTPS en Chrome o Edge de escritorio.',
  desktop: 'Abre la página directamente en Chrome o Edge en un ordenador, no dentro de otra aplicación.',
  webusb: 'Este navegador no permite acceso USB. Usa Chrome o Edge de escritorio con WebUSB habilitado.',
  selection: 'No se seleccionó ningún móvil. Si no aparece, comprueba el cable de datos y la depuración por USB.',
  busy: 'No se pudo acceder al USB. Cierra Android Studio u otras herramientas ADB; en Windows también puede faltar el controlador ADB del fabricante.',
  'usb-timeout': 'No se pudo confirmar la conexión a tiempo. Desbloquea el móvil y acepta el aviso de depuración USB antes de volver a intentar.',
  metadata: 'No se pudo comprobar el modelo y la versión. Reconecta el cable y vuelve a intentarlo.',
  shell: 'El móvil no permitió comprobar su versión de Android. No lo damos por compatible.',
};
let session = null;
let pending = false;
let operation = null;
let ownerReady = false;
const official = validRelease(release);
const canInstall = () => !mode && official && session?.info.sdk >= MIN_SDK && !ownerReady;
const installCopy = {
  preflight: 'Comprobando si Android permite continuar…',
  download: 'Descargando y verificando el APK oficial de LazarilloOS…',
  install: 'Instalando LazarilloOS. No desconectes el cable ni cierres esta página.',
  owner: 'Activando y comprobando el modo dedicado…',
  'unsupported-users': 'No podemos confirmar que el móvil tenga un único usuario. Usa un Android dedicado y sin otros perfiles.',
  'other-owner': 'Este móvil ya tiene otro administrador o un perfil de trabajo. No lo modificaremos.',
  'owners-unknown': 'Android no confirmó quién administra el móvil. En Android 9, 10 y 11, la web no da de alta un móvil nuevo: usa el procedimiento con ordenador de la guía de soporte.',
  'apk-download': 'No se pudo descargar el APK oficial. No se ha enviado ningún APK al móvil.',
  'apk-verify': 'El archivo no coincide con la versión oficial. No se ha enviado al móvil.',
  'apk-install': 'Android no confirmó la instalación. Si hay una versión instalada con otra firma, no la borres sin hacer una copia y consultar con soporte.',
  'owner-rejected': 'LazarilloOS puede haber quedado instalado, pero Android no permitió el modo dedicado. Comprueba si hay cuentas añadidas o restricciones del fabricante. No restablezcas el móvil sin una copia.',
  'owner-unverified': 'LazarilloOS puede haber quedado instalado, pero no se pudo confirmar el modo dedicado.',
};
installConsent.checked = false;
element('release-state').textContent = mode ? 'Simulación de conexión. No se instala ningún APK.' : official
  ? `Versión oficial ${release.version}. Conecta un móvil compatible para comenzar.`
  : 'La instalación aún no está disponible: falta una versión oficial firmada y verificada. Puedes comprobar la conexión, pero no se instalará nada.';
consent.checked = false;

if (mode) {
  element('mode').textContent = 'Simulación · Sin móvil real';
  element('intro').textContent = 'Vista de desarrollo con un Android ficticio. No conecta ni modifica ningún móvil.';
  element('usb-safety').hidden = true;
  support.textContent = 'Conexión simulada. No abre el selector USB.';
} else if (problem) support.textContent = copy[problem];

function paint() {
  connect.disabled = Boolean(problem || !consent.checked || pending || session || operation);
  consent.disabled = pending || Boolean(session);
  disconnect.hidden = !session;
  disconnect.disabled = pending || Boolean(operation);
  element('install-controls').hidden = !canInstall();
  installConsent.disabled = Boolean(operation);
  install.disabled = !canInstall() || pending || Boolean(operation) || !installConsent.checked;
}

consent.addEventListener('change', paint);
connect.addEventListener('click', async () => {
  if (connect.disabled || !consent.checked || pending || session) return;
  pending = true;
  paint();
  status.textContent = mode ? 'Simulando la conexión…' : 'Selecciona el móvil en la ventana de USB.';
  try {
    const current = mode ? {
      info: { model: 'Android de prueba', version: '14', sdk: 34 }, close: async () => {},
    } : await connectUsb(() => {
      status.textContent = 'Desbloquea el móvil y acepta el aviso de depuración por USB si aparece.';
    });
    session = current;
    ownerReady = false;
    installConsent.checked = false;
    installStatus.textContent = '';
    const { model, version, sdk } = current.info;
    const label = mode ? 'Simulado' : 'Conectado';
    status.textContent = sdk >= MIN_SDK
      ? `${label}: ${model} · Android ${version}. No se ha instalado nada; aún no sabemos si permite el modo dedicado.`
      : `${label}: ${model} · Android ${version}. No se puede continuar: hace falta Android 9 o posterior.`;
    const lost = () => {
      if (session !== current) return;
      session = null;
      operation?.abort();
      installConsent.checked = false;
      status.textContent = 'Se perdió la conexión USB.';
      paint();
      void current.close().catch(() => {});
    };
    current.disconnected?.then(lost, lost);
  } catch (error) {
    const known = Object.hasOwn(copy, error?.code) ? copy[error.code] : null;
    status.textContent = known || 'No hemos podido conectar. Comprueba el cable, el permiso USB y que otra aplicación no esté usando el móvil.';
  } finally {
    pending = false;
    paint();
  }
});
disconnect.addEventListener('click', async () => {
  const current = session;
  if (!current || pending) return;
  session = null;
  installConsent.checked = false;
  pending = true;
  paint();
  try { await current.close(); }
  finally {
    pending = false;
    status.textContent = mode ? 'Simulación terminada.' : 'Conexión USB cerrada. Recuerda desactivar la depuración USB en el móvil.';
    paint();
  }
});
installConsent.addEventListener('change', paint);
install.addEventListener('click', async () => {
  if (install.disabled || !canInstall() || !installConsent.checked || operation) return;
  const current = session;
  const controller = new AbortController();
  const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(180_000)]);
  operation = controller;
  paint();
  try {
    await provision(current, release, step => { installStatus.textContent = installCopy[step]; }, signal);
    ownerReady = true;
    installStatus.textContent = 'LazarilloOS instalado y registrado como administrador. El quiosco todavía no se ha comprobado.';
  } catch (error) {
    installStatus.textContent = Object.hasOwn(installCopy, error?.code) ? installCopy[error.code]
      : 'Se interrumpió la preparación. Puede haber cambios parciales. Reconecta el móvil para volver a comprobarlo; no lo des por listo.';
    if (session === current) session = null;
    status.textContent = 'Conexión cerrada. Si quieres volver a intentarlo en este ordenador, mantén la depuración USB solo mientras dure la comprobación.';
    await current.close();
  } finally {
    operation = null;
    installConsent.checked = false;
    paint();
  }
});
window.addEventListener('beforeunload', event => {
  if (operation) { event.preventDefault(); event.returnValue = ''; }
});
window.addEventListener('pagehide', () => { operation?.abort(); void session?.close(); });
paint();
