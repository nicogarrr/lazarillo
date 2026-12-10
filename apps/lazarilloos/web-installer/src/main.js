import { MIN_SDK, supportProblem } from './device-info.js';
import { connectUsb } from './usb.js';

const element = (id) => document.getElementById(id);
const consent = element('consent');
const connect = element('connect');
const disconnect = element('disconnect');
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
consent.checked = false;

if (mode) {
  element('mode').textContent = 'Simulación · Sin móvil real';
  element('intro').textContent = 'Vista de desarrollo con un Android ficticio. No conecta ni modifica ningún móvil.';
  element('usb-safety').hidden = true;
  support.textContent = 'Conexión simulada. No abre el selector USB.';
} else if (problem) support.textContent = copy[problem];

function paint() {
  connect.disabled = Boolean(problem || !consent.checked || pending || session);
  consent.disabled = pending || Boolean(session);
  disconnect.hidden = !session;
  disconnect.disabled = pending;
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
    const { model, version, sdk } = current.info;
    const label = mode ? 'Simulado' : 'Conectado';
    status.textContent = sdk >= MIN_SDK
      ? `${label}: ${model} · Android ${version}. No se ha instalado nada; aún no sabemos si permite el modo dedicado.`
      : `${label}: ${model} · Android ${version}. No se puede continuar: hace falta Android 9 o posterior.`;
    const lost = () => {
      if (session !== current) return;
      session = null;
      status.textContent = 'Se perdió la conexión USB. No se ha instalado nada.';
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
  pending = true;
  paint();
  try { await current.close(); }
  finally {
    pending = false;
    status.textContent = mode ? 'Simulación terminada.' : 'Conexión USB cerrada. Recuerda desactivar la depuración USB en el móvil.';
    paint();
  }
});
window.addEventListener('pagehide', () => { void session?.close(); });
paint();
