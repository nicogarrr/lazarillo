// Inspeccion de cabecera PLY antes del parseo completo. La cabecera PLY es
// ASCII por especificacion y termina en end_header. Rechazamos con motivo
// explicito lo que el PLYLoader vendored de three.js no sabe leer.
// No infiere geometria, unidades ni contenido: solo formato declarado.
const SPLAT_PROPS = ['f_dc_0', 'f_rest_0', 'opacity', 'scale_0', 'rot_0'];
export function parsePlyHeader(text) {
  if (typeof text !== 'string' || !text.startsWith('ply'))
    throw Error('No parece un PLY: falta la cabecera "ply" inicial');
  const end = text.indexOf('end_header');
  if (end < 0) throw Error('Cabecera PLY incompleta en los primeros 64 KB leidos');
  const lines = text.slice(0, end).split(/\r?\n/).map(l => l.trim()).filter(Boolean);
  const fmt = lines.find(l => l.startsWith('format'));
  if (!fmt) throw Error('Cabecera PLY sin linea format');
  if (/binary_big_endian/.test(fmt))
    throw Error('PLY binario big-endian no soportado por este visor; exporta ASCII o little-endian');
  if (!/format (ascii|binary_little_endian) 1\.0/.test(fmt))
    throw Error('Formato PLY no reconocido: "' + fmt + '"');
  let vertices = null, inVertex = false;
  const props = [];
  for (const l of lines) {
    const m = l.match(/^element (\S+) (\d+)$/);
    if (m) { inVertex = m[1] === 'vertex'; if (inVertex) vertices = Number(m[2]); continue; }
    if (inVertex && l.startsWith('property')) props.push(l.split(/\s+/).pop());
  }
  if (vertices === null) throw Error('PLY sin elemento vertex: no hay nube de puntos que mostrar');
  if (!Number.isFinite(vertices) || vertices < 1) throw Error('PLY con 0 vertices');
  const splat = SPLAT_PROPS.find(p => props.includes(p));
  if (splat)
    throw Error('Parece un Gaussian splat (propiedad "' + splat + '"). Exporta malla o nube convencional');
  return { format: /ascii/.test(fmt) ? 'ascii' : 'binary_little_endian', vertices, properties: props };
}
