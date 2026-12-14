// archivos.js — Lee el archivo que elige el usuario y baja los que arma
// Python.
//
// Qué hace:
//   - leerArchivo: controla el tope (13.000.000 bytes) antes de leer
//     el archivo y, si pasa, devuelve { grande: true } sin leerlo: la página
//     no manda el tamaño, porque JavaScript no pasa números a texto, y
//     el motor arma el mensaje. Si entra, lo decodifica como UTF-8 con
//     fatal: true (por defecto TextDecoder cambia los bytes inválidos por
//     "�" sin avisar) y, si falla, como Windows-1252, la codificación de
//     "CSV (delimitado por comas)" en Windows en español;
//   - descargar: baja un texto ya armado por Python (CSV o proyecto .json)
//     como archivo, sin tocarlo: el BOM de "exportar para Excel" ya viene
//     en el texto.
// No convierte números a texto: solo compara el tamaño con el tope.

import { agregar, crear, escribirAtributo } from './escribir.js';

// Tope del archivo en bytes (el motor controla los caracteres).
export const TOPE_BYTES = 13000000;

// Codificaciones con las que se pudo decodificar (las mismas que acepta el
// motor, motor/archivo_csv.py).
export const UTF8 = 'UTF-8';
export const WINDOWS_1252 = 'Windows-1252';

// Lee el archivo elegido. Devuelve { grande: true } si pasa del tope, o
// { grande: false, texto, codificacion }. Un error de lectura del navegador
// (el archivo se borró, no hay permiso) sube como excepción.
export async function leerArchivo(archivo) {
  if (archivo.size > TOPE_BYTES) {
    return { grande: true };
  }
  const bytes = await archivo.arrayBuffer();
  try {
    const texto = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
    return { grande: false, texto, codificacion: UTF8 };
  } catch (error) {
    // Con fatal: true, un byte que no es UTF-8 da TypeError.
    if (!(error instanceof TypeError)) {
      throw error;
    }
    return { grande: false, texto: new TextDecoder('windows-1252').decode(bytes), codificacion: WINDOWS_1252 };
  }
}

// Baja 'texto' como un archivo llamado 'nombre', con el tipo MIME 'tipo'.
export function descargar(texto, nombre, tipo) {
  const url = URL.createObjectURL(new Blob([texto], { type: tipo }));
  const enlace = crear('a');
  escribirAtributo(enlace, 'href', url);
  escribirAtributo(enlace, 'download', nombre);
  // Firefox baja el archivo solo si el enlace está en el documento.
  agregar(document.body, enlace);
  enlace.click();
  enlace.remove();
  // La dirección se libera después de que el navegador empezó a bajarlo.
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}
