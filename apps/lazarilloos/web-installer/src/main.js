import release from '../official-release.json';
import { MIN_SDK, supportProblem } from './device-info.js';
import { ADMIN, validRelease } from './release.js';
import { provision } from './provision.js';
import { finishSetup, HOME, validPin } from './kiosk.js';
import { connectUsb } from './usb.js';

const element = id => document.getElementById(id);
const checklist = [...document.querySelectorAll('.prep')];
const progress = [...element('progress').children];
const installProgress = [...element('install-progress').children];
const consent = element('consent');
const connect = element('connect');
const disconnect = element('disconnect');
const status = element('status');
const install = element('install');
const installConsent = element('install-consent');
const installStatus = element('install-status');
const pin = element('pin');
const reveal = element('show-pin');
const simulated = import.meta.env.DEV && new URLSearchParams(location.search).get('modo') === 'simulado';
const problem = simulated ? null : supportProblem({
  isSecureContext, topLevel: window.top === window, userAgent: navigator.userAgent, usb: navigator.usb,
});
const official = validRelease(release);
if (simulated) element('next-steps').remove();
const copy = {
  https: 'Abre esta página por HTTPS en Chrome o Edge de escritorio.',
  desktop: 'Abre la página directamente en Chrome o Edge en un ordenador, no dentro de otra aplicación.',
  webusb: 'Este navegador no permite acceso USB. Usa Chrome o Edge de escritorio con WebUSB habilitado.',
  selection: 'No se seleccionó ningún móvil. Si no aparece, comprueba el cable de datos y la depuración por USB.',
  busy: 'No se pudo acceder al USB. Cierra Android Studio u otras herramientas ADB. En Windows puede faltar el controlador del fabricante.',
  'usb-timeout': 'El móvil no respondió a tiempo. Desbloquéalo y acepta el aviso de depuración antes de volver a intentar.',
  metadata: 'No se pudo comprobar el modelo y la versión. Reconecta el cable y vuelve a intentarlo.',
  shell: 'El móvil no permitió comprobar su versión de Android. No lo damos por compatible.',
  'unsupported-users': 'No podemos confirmar que el móvil tenga un único usuario. Usa un Android dedicado y sin otros perfiles.',
  'other-owner': 'Este móvil ya tiene otro administrador o un perfil de trabajo. No lo modificaremos.',
  'owners-unknown': 'Android no confirmó quién administra el móvil. Para un alta nueva en Android 9, 10 u 11, usa el procedimiento con ordenador de la guía de soporte.',
  'apk-download': 'No se pudo descargar la versión oficial. No se ha enviado ningún archivo al móvil.',
  'apk-verify': 'El archivo no coincide con la versión oficial. No se ha enviado al móvil.',
  'apk-install': 'Android no confirmó la instalación. Si ya hay una versión con otra firma, no la borres sin hacer una copia y consultar con soporte.',
  'owner-rejected': 'LazarilloOS puede haber quedado instalado, pero Android no permitió el modo dedicado. Comprueba si hay cuentas añadidas o restricciones del fabricante. No restablezcas el móvil sin una copia.',
  'owner-unverified': 'LazarilloOS puede haber quedado instalado, pero no se pudo confirmar el modo dedicado.',
  'pin-save': 'El móvil no confirmó que guardó el PIN del panel familiar. No lo des por listo.',
  'kiosk-launch': 'El móvil no confirmó que abrió la pantalla de inicio de LazarilloOS. No lo des por listo.',
  'kiosk-unverified': 'El móvil no confirmó que LazarilloOS sea la pantalla de inicio y esté bloqueado en modo quiosco. No lo des por listo.',
  pin: 'El PIN debe tener de 6 a 8 cifras.',
};
const rail = [
  ['Un móvil dedicado', 'LazarilloOS pasa a ser la pantalla de inicio del Android del mayor. No sigas en un móvil de uso diario.'],
  ['El permiso lo das tú', 'El selector de USB se abre solo si pulsas el botón y eliges el móvil. Android puede pedirte permiso en su propia pantalla.'],
  ['Un solo botón', 'Después de la conexión y tu consentimiento, la página comprueba el archivo, instala, configura y verifica el móvil sin interrumpirte.'],
  ['Instalado no significa listo', 'Comprobamos que LazarilloOS administra el móvil y que Android lo tiene en modo quiosco. Sin evidencia, te lo diremos.'],
];
const stages = ['preflight', 'download', 'install', 'owner', 'configure', 'verify', 'usb-off'];
const stageText = [
  'Comprobando si Android permite continuar…', 'Verificando el archivo de instalación…',
  'Instalando LazarilloOS. No desconectes el cable ni cierres la página.', 'Activando y verificando el modo dedicado…',
  'Guardando el PIN del panel familiar y abriendo LazarilloOS…', 'Comprobando el modo quiosco…', 'Cerrando la depuración USB…',
];
let session = null;
let pending = false;
let operation = null;
let stage = -1;
let step = 1;
for (const field of [...checklist, consent, installConsent]) field.checked = false;
resetPin();

if (simulated) {
  element('mode').textContent = 'Simulación · Sin móvil real';
  element('usb-safety').textContent = 'Prueba de desarrollo con un Android ficticio. No se abre USB, no se baja un APK y no se modifica ningún móvil. Usa un PIN de prueba.';
  element('support').hidden = true;
} else if (problem) element('support').textContent = copy[problem];
else element('support').hidden = true;
if (official && !problem) element('mode').textContent = `Versión ${release.version}`;

function resetPin() {
  pin.value = '';
  pin.type = 'password';
  reveal.setAttribute('aria-pressed', 'false');
  reveal.textContent = 'Mostrar PIN';
}
function showStep(value) {
  step = value;
  progress.forEach((item, index) => {
    const current = index + 1 === value;
    if (current) item.setAttribute('aria-current', 'step');
    else item.removeAttribute('aria-current');
    item.classList.toggle('complete', index + 1 < value);
    item.firstElementChild.textContent = index + 1 < value ? '✓' : String(index + 1);
    const panel = element(`step-${index + 1}`);
    panel.hidden = !current;
    if (current) panel.querySelector('h1,h2').focus();
  });
  [element('rail-title').textContent, element('rail-copy').textContent] = rail[value - 1];
  paint();
}
const ready = () => Boolean(session?.info.sdk >= MIN_SDK && (simulated || official));
function paint() {
  element('to-connect').disabled = checklist.some(input => !input.checked);
  connect.disabled = Boolean(problem || !consent.checked || pending || session || operation);
  consent.disabled = pending || Boolean(session);
  element('back').disabled = pending;
  disconnect.disabled = pending || Boolean(operation);
  element('restart').disabled = Boolean(operation || pending);
  element('install-controls').hidden = !ready();
  install.disabled = !ready() || pending || Boolean(operation) || !installConsent.checked || !validPin(pin.value);
}
function paintTasks(index, complete = false, uncertain = false) {
  installProgress.forEach((item, pos) => {
    if (!complete && pos === index) item.setAttribute('aria-current', 'step');
    else item.removeAttribute('aria-current');
    item.classList.toggle('done', pos < index || (complete && pos === index && !uncertain));
    item.classList.toggle('uncertain', uncertain && pos === index);
  });
}
function failedSetup(error) {
  element('result-title').textContent = 'No hemos podido terminar';
  const known = Object.hasOwn(copy, error?.code) ? copy[error.code] : null;
  installStatus.textContent = known || 'El proceso se interrumpió. Puede haber cambios parciales. Reconecta el móvil para comprobarlo. No lo des por listo.';
  paintTasks(stage, false, true);
  element('restart').hidden = false;
}

for (const input of [...checklist, consent, installConsent, pin]) input.addEventListener('input', paint);
reveal.addEventListener('click', () => {
  const show = pin.type === 'password';
  pin.type = show ? 'text' : 'password';
  reveal.setAttribute('aria-pressed', String(show));
  reveal.textContent = show ? 'Ocultar PIN' : 'Mostrar PIN';
});
element('to-connect').addEventListener('click', () => showStep(2));
element('back').addEventListener('click', () => showStep(1));
element('restart').addEventListener('click', () => {
  consent.checked = false;
  status.textContent = 'Si vas a volver a intentarlo, comprueba que la depuración USB siga activada.';
  showStep(2);
});

connect.addEventListener('click', async () => {
  if (step !== 2 || connect.disabled || !consent.checked || pending || session) return;
  pending = true;
  paint();
  status.textContent = simulated ? 'Simulando la conexión…' : 'Selecciona el móvil en la ventana de USB.';
  try {
    const current = simulated ? await mockSession() : await connectUsb(() => {
      status.textContent = 'Desbloquea el móvil y acepta el aviso de depuración por USB si aparece.';
    });
    session = current;
    installConsent.checked = false;
    resetPin();
    const { model, version, sdk } = current.info;
    element('connected-device').textContent = `${simulated ? 'Móvil simulado' : 'Conectado'}: ${model} · Android ${version}`;
    element('release-state').textContent = sdk < MIN_SDK ? 'Este móvil no es compatible: LazarilloOS necesita Android 9 o posterior.' : simulated
      ? 'Modo de prueba: todos los pasos son simulados. No uses un PIN real.'
      : official ? `Versión oficial ${release.version}. Android todavía debe confirmar que permite el modo dedicado.`
        : 'Aún no se puede instalar: falta una versión oficial firmada y verificada. Sí puedes comprobar la conexión.';
    current.disconnected?.then(onLost, onLost);
    function onLost() {
      if (session !== current) return;
      session = null;
      // Disconnection is expected once we request that Android turn ADB off.
      if (operation && stage === stages.length - 1) return;
      operation?.abort();
      resetPin();
      installConsent.checked = false;
      status.textContent = 'Se perdió la conexión USB.';
      if (!operation) showStep(2);
      void current.close().catch(() => {});
    }
    showStep(3);
  } catch (error) {
    status.textContent = Object.hasOwn(copy, error?.code) ? copy[error.code]
      : 'No hemos podido conectar. Comprueba el cable, el permiso USB y que otra aplicación no esté usando el móvil.';
  } finally { pending = false; paint(); }
});

disconnect.addEventListener('click', async () => {
  const current = session;
  if (!current || pending || operation) return;
  session = null;
  resetPin();
  consent.checked = false;
  installConsent.checked = false;
  pending = true;
  paint();
  try { await current.close(); }
  finally {
    pending = false;
    status.textContent = simulated ? 'Simulación terminada.' : 'Conexión cerrada. Si ya has terminado, desactiva la depuración USB en el móvil.';
    showStep(2);
  }
});

install.addEventListener('click', async () => {
  if (step !== 3 || install.disabled || !ready() || !installConsent.checked || operation || !validPin(pin.value)) return;
  const current = session;
  const chosenPin = pin.value;
  resetPin();
  const controller = new AbortController();
  const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(205_000)]);
  operation = controller;
  stage = -1;
  paintTasks(-1);
  element('result-title').textContent = 'Estamos comprobando el móvil';
  if (!simulated) element('next-steps').hidden = true;
  element('restart').hidden = true;
  installStatus.textContent = '';
  showStep(4);
  const report = name => {
    stage = stages.indexOf(name);
    if (stage < 0) return;
    paintTasks(stage);
    installStatus.textContent = `${simulated ? 'Simulación: ' : ''}${stageText[stage]}`;
  };
  try {
    await provision(current, release, report, signal, simulated ? async () => Uint8Array.of(1) : undefined);
    const result = await finishSetup(current, chosenPin, report, signal);
    paintTasks(stages.length - 1, true, !result.adbOff);
    element('result-title').textContent = simulated ? 'Simulación completada' : 'Modo quiosco verificado';
    installStatus.textContent = simulated ? 'Se completó el recorrido de prueba. No se ha conectado ni modificado ningún móvil.' : result.adbOff
      ? 'LazarilloOS es la pantalla de inicio, está en modo quiosco y Android confirmó que la depuración USB está desactivada.'
      : 'LazarilloOS es la pantalla de inicio y está en modo quiosco. No se pudo confirmar que la depuración USB quedara desactivada. Compruébalo en el móvil antes de entregarlo.';
    if (!simulated) element('next-steps').hidden = false;
    element('restart').hidden = !simulated;
  } catch (error) { failedSetup(error); }
  finally {
    if (session === current) session = null;
    await current.close().catch(() => {});
    operation = null;
    consent.checked = false;
    installConsent.checked = false;
    paint();
  }
});
window.addEventListener('beforeunload', event => {
  if (operation) { event.preventDefault(); event.returnValue = ''; }
});
window.addEventListener('pagehide', () => { operation?.abort(); void session?.close(); });
paint();

async function mockSession() {
  const pause = () => new Promise(resolve => setTimeout(resolve, 270));
  let owner = false;
  return {
    info: { model: 'Android de prueba', version: '14', sdk: 34 }, close: async () => {},
    listUsers: async () => 'Users:\n\tUserInfo{0:Owner:c13} running\n',
    readOwners: async () => ({ format: 'list', stdout: owner ? `1 owner:\nUser  0: admin=${ADMIN},DeviceOwner\n` : 'no owners' }),
    installOfficialApk: pause, setOwner: async () => { await pause(); owner = true; },
    saveFamilyPin: pause, launchHome: pause, readKiosk: async () => ({ home: HOME, activities:
      `ACTIVITY MANAGER ACTIVITIES (dumpsys activity activities)\n  ResumedActivity: ActivityRecord{abc u0 ${HOME} t32}\n  LockTaskController:\n    mLockTaskModeState=LOCKED\n    mLockTaskModeTasks=\n      #0 Task{f23 #32 type=home A=org.lazarillo.os}\n    mLockTaskPackages (userId:packages)=\n` }),
    disableAdb: async () => { await pause(); return true; },
  };
}
