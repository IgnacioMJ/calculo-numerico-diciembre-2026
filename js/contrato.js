// contrato.js — Mitad de la página del contrato con el worker.
//
// Qué hace: arma los pedidos que la página manda al worker y valida cada
// respuesta que llega, las dos como texto JSON. La otra mitad está en
// py/ui/contrato.py, y
// tests/test_contrato.py controla que las dos mitades digan lo mismo
// (versión, tipos de respuesta y causas).
//
// Reglas:
//   - cada mensaje lleva la versión del contrato y el sello del motor; si no
//     coinciden con los de la página, la respuesta se rechaza y la página
//     avisa que hay que recargar (nunca interpreta datos de otra versión);
//   - los pedidos no llevan números de JSON: solo textos (lo que escribió el
//     usuario), booleanos, null, listas y objetos. Python lee los números
//     con su propia gramática;
//   - en las respuestas, los números solo pueden estar dentro de
//     datos.geometria (floats finitos en [0, 1], para dibujar); todo lo
//     demás es texto armado por numeros.py.
// JavaScript no convierte ningún número a texto acá: los ids salen de
// crypto.randomUUID(), que ya es texto.
// El recorrido es iterativo, con una pila (sin recursión, igual que Python).

// Versión del contrato (texto). Igual a CONTRATO de py/ui/contrato.py.
export const CONTRATO = '1';

// Tipo de pedido que pide cancelar el pedido en curso.
export const CANCELAR = 'cancelar';

// Tipos de respuesta, en el orden de py/ui/contrato.py (TIPOS_RESPUESTA).
export const TIPOS_RESPUESTA = ['listo', 'latido', 'avance', 'resultado', 'error', 'cancelado'];
// Los que cierran un pedido (FINALES).
export const FINALES = ['resultado', 'error', 'cancelado'];

// Claves de todo mensaje (CLAVES) y largo máximo de los textos de control.
const CLAVES = ['contrato', 'sello', 'id', 'tipo', 'datos'];
const MAX_ID = 64;

// Única sección de una respuesta donde puede haber números.
export const GEOMETRIA = 'geometria';

// Causas de un mensaje fuera del contrato (las mismas de py/ui/contrato.py).
export const CAUSA_JSON = 'no es JSON';
export const CAUSA_FORMA = 'no tiene la forma del contrato';
export const CAUSA_VERSION = 'versión del contrato distinta';
export const CAUSA_NUMERO = 'número fuera de la geometría';
export const CAUSA_GEOMETRIA = 'valor de geometría fuera de [0, 1]';
// Solo de este lado: el sello del motor no es el que espera la página.
export const CAUSA_SELLO = 'sello del motor distinto';

// True si el valor es un objeto común de JSON (no una lista ni null).
function esObjeto(valor) {
  return typeof valor === 'object' && valor !== null && !Array.isArray(valor);
}

// Recorre un valor de JSON ya leído y devuelve null si cumple el contrato o
// la causa del problema. conGeometria: false en los pedidos (ningún número);
// true en las respuestas, donde se admiten números solo bajo la clave
// 'geometria' del primer nivel de datos, finitos y en [0, 1].
export function revisarValores(raiz, conGeometria) {
  const pila = [];
  if (conGeometria && esObjeto(raiz)) {
    // Primer nivel de datos: lo que cuelga de 'geometria' admite números.
    for (const clave of Object.keys(raiz)) {
      pila.push([raiz[clave], clave === GEOMETRIA]);
    }
  } else {
    pila.push([raiz, false]);
  }
  while (pila.length > 0) {
    const [valor, enGeometria] = pila.pop();
    if (valor === null || typeof valor === 'boolean' || typeof valor === 'string') {
      continue;
    }
    if (typeof valor === 'number') {
      if (!(conGeometria && enGeometria)) {
        return CAUSA_NUMERO;
      }
      // Number.isFinite descarta NaN e infinito (JSON.parse no los da, pero
      // se controla igual); después, el rango [0, 1].
      if (!Number.isFinite(valor) || valor < 0 || valor > 1) {
        return CAUSA_GEOMETRIA;
      }
      continue;
    }
    if (Array.isArray(valor)) {
      for (const elemento of valor) {
        pila.push([elemento, enGeometria]);
      }
      continue;
    }
    if (esObjeto(valor)) {
      for (const clave of Object.keys(valor)) {
        pila.push([valor[clave], enGeometria]);
      }
      continue;
    }
    // undefined, funciones u otros tipos no son JSON.
    return CAUSA_FORMA;
  }
  return null;
}

// True si el mensaje tiene exactamente las claves del contrato, con
// contrato, sello, id y tipo como texto corto y datos como objeto.
function formaValida(mensaje) {
  if (!esObjeto(mensaje)) {
    return false;
  }
  const claves = Object.keys(mensaje);
  if (claves.length !== CLAVES.length || !CLAVES.every((clave) => claves.includes(clave))) {
    return false;
  }
  for (const clave of ['contrato', 'sello', 'id', 'tipo']) {
    if (typeof mensaje[clave] !== 'string' || mensaje[clave].length > MAX_ID) {
      return false;
    }
  }
  return esObjeto(mensaje.datos);
}

// Lee y valida el texto de una respuesta del worker. selloEsperado: el de
// la página (js/sello.js). Devuelve { respuesta } si cumple el contrato, o
// { causa } (una de las CAUSA_*) si no: en ese caso la página descarta el
// worker y no usa nada de lo que trajo.
export function leerRespuesta(texto, selloEsperado) {
  if (typeof texto !== 'string') {
    return { causa: CAUSA_FORMA };
  }
  let mensaje;
  try {
    mensaje = JSON.parse(texto);
  } catch {
    return { causa: CAUSA_JSON };
  }
  if (!formaValida(mensaje) || !TIPOS_RESPUESTA.includes(mensaje.tipo)) {
    return { causa: CAUSA_FORMA };
  }
  if (mensaje.contrato !== CONTRATO) {
    return { causa: CAUSA_VERSION };
  }
  if (mensaje.sello !== selloEsperado) {
    return { causa: CAUSA_SELLO };
  }
  const causa = revisarValores(mensaje.datos, true);
  if (causa !== null) {
    return { causa };
  }
  return { respuesta: mensaje };
}

// Arma el texto JSON de un pedido. Falla (Error) si los datos traen un
// número u otra cosa que no es del contrato: es un error de programación de
// la página, que nunca manda números (los lee Python).
export function armarPedido(sello, id, tipo, datos) {
  if (!esObjeto(datos) || revisarValores(datos, false) !== null) {
    throw new Error('pedido fuera del contrato: los datos solo llevan textos');
  }
  if (typeof tipo !== 'string' || typeof id !== 'string' || tipo.length > MAX_ID || id.length > MAX_ID) {
    throw new Error('pedido fuera del contrato: id y tipo son textos cortos');
  }
  return JSON.stringify({ contrato: CONTRATO, sello, id, tipo, datos });
}

// Mensaje que manda el worker si no pudo arrancar Python (antes de "listo")
// o si dejó de funcionar después. No es una respuesta del contrato: lleva
// solo { falla, causa }, y la página lo distingue con
// causaDeFallaDeArranque. causa: 'pyodide' (no cargó el intérprete),
// 'motor' (no está el paquete del motor de este sello: la página es de otra
// versión), 'recibir' (falló pasarle un mensaje a Python) o 'caida'
// (Pyodide se cayó durante un pedido). Con 'recibir' y 'caida', la
// página responde "error interno" y crea un worker nuevo.
export function fallaDeArranque(causa) {
  return JSON.stringify({ falla: 'arranque', causa });
}

// Comienzo de todo aviso de falla de arranque (el texto de fallaDeArranque).
// Una respuesta del contrato empieza con '{"contrato":' (ui/contrato.py),
// así que no hace falta leerla entera para saber que no es un aviso: con
// una tabla grande, la respuesta tiene millones de caracteres y leerla dos
// veces costaba de 73 a 124 ms más en Chromium.
const COMIENZO_DE_FALLA = '{"falla":';

// Si el texto es un aviso de falla de arranque, devuelve su causa; si no, null.
export function causaDeFallaDeArranque(texto) {
  if (typeof texto !== 'string' || !texto.startsWith(COMIENZO_DE_FALLA)) {
    return null;
  }
  try {
    const mensaje = JSON.parse(texto);
    if (esObjeto(mensaje) && mensaje.falla === 'arranque' && typeof mensaje.causa === 'string') {
      return mensaje.causa;
    }
  } catch {
    return null;
  }
  return null;
}
