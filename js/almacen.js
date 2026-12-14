// almacen.js — Guarda el proyecto de la página en localStorage.
//
// Qué hace:
//   - guarda, lee y borra textos en localStorage, con claves que empiezan
//     con un prefijo propio ('simulador-mn:'): el almacenamiento es de todo
//     el origen (usuario.github.io), compartido con los demás sitios del
//     mismo usuario, así que las claves no pueden chocar con las de otro;
//   - no arma ni lee el proyecto: el texto lo arma Python (exportar_proyecto,
//     el mismo .json que se descarga) y se abre con abrir_proyecto. Acá solo
//     se guarda tal cual;
//   - no lanza por el almacenamiento: devuelve { ok: true, … } o
//     { ok: false, motivo }, con
//     motivo 'cuota' (no entra: la cuota de unos 5 MB por origen, que
//     la interfaz tiene que avisar con claridad) o 'no disponible' (el
//     navegador no deja usar localStorage: navegación privada de algunos
//     navegadores, almacenamiento bloqueado por el usuario, etc.).
// Lanza solo TypeError si no le llega un texto (un error de programación de
// la página, como en escribir.js).
// Si guardar no entra, lo que había guardado antes con la misma clave queda
// como estaba (así lo dice la especificación de Web Storage: setItem lanza
// QuotaExceededError sin cambiar nada); la prueba del navegador lo controla.
// No convierte números a texto: los textos llegan armados y los
// motivos son fijos.

// Prefijo de todas las claves del sitio.
export const PREFIJO = 'simulador-mn:';

// Clave del proyecto de la página (el último guardado).
export const CLAVE_PROYECTO = 'proyecto';

// Motivos de una falla.
export const MOTIVO_CUOTA = 'cuota';
export const MOTIVO_NO_DISPONIBLE = 'no disponible';

// Rechaza lo que no es una cadena (como escribir.js): un número nunca se
// guarda convertido por JavaScript.
function exigirTexto(valor, que) {
  if (typeof valor !== 'string') {
    throw new TypeError('almacen.js: ' + que + ' tiene que ser texto');
  }
}

// El almacenamiento, o null si el navegador no lo deja usar. Leer
// window.localStorage puede lanzar (SecurityError) cuando el usuario
// bloqueó el almacenamiento del sitio.
function almacenamiento() {
  try {
    return window.localStorage ?? null;
  } catch {
    return null;
  }
}

// ¿Es el error de cuota llena? El nombre estándar es QuotaExceededError;
// versiones viejas de Firefox usaban NS_ERROR_DOM_QUOTA_REACHED. Los
// códigos 22 y 1014 son los de esos mismos errores en navegadores que no
// ponen el nombre.
function esCuotaLlena(error) {
  if (!(error instanceof DOMException)) {
    return false;
  }
  return error.name === 'QuotaExceededError' || error.name === 'NS_ERROR_DOM_QUOTA_REACHED'
    || error.code === 22 || error.code === 1014;
}

// Guarda 'texto' con la clave PREFIJO + nombre. Devuelve { ok: true } o
// { ok: false, motivo }.
export function guardar(nombre, texto) {
  exigirTexto(nombre, 'el nombre');
  exigirTexto(texto, 'el texto');
  const almacen = almacenamiento();
  if (almacen === null) {
    return { ok: false, motivo: MOTIVO_NO_DISPONIBLE };
  }
  try {
    almacen.setItem(PREFIJO + nombre, texto);
    return { ok: true };
  } catch (error) {
    return { ok: false, motivo: esCuotaLlena(error) ? MOTIVO_CUOTA : MOTIVO_NO_DISPONIBLE };
  }
}

// Lee el texto guardado con la clave PREFIJO + nombre. Devuelve
// { ok: true, texto } (texto null si no hay nada guardado) o
// { ok: false, motivo }.
export function leer(nombre) {
  exigirTexto(nombre, 'el nombre');
  const almacen = almacenamiento();
  if (almacen === null) {
    return { ok: false, motivo: MOTIVO_NO_DISPONIBLE };
  }
  try {
    return { ok: true, texto: almacen.getItem(PREFIJO + nombre) };
  } catch {
    return { ok: false, motivo: MOTIVO_NO_DISPONIBLE };
  }
}

// Borra el texto guardado con la clave PREFIJO + nombre (si no había nada,
// no hace nada). Devuelve { ok: true } o { ok: false, motivo }.
export function borrar(nombre) {
  exigirTexto(nombre, 'el nombre');
  const almacen = almacenamiento();
  if (almacen === null) {
    return { ok: false, motivo: MOTIVO_NO_DISPONIBLE };
  }
  try {
    almacen.removeItem(PREFIJO + nombre);
    return { ok: true };
  } catch {
    return { ok: false, motivo: MOTIVO_NO_DISPONIBLE };
  }
}
