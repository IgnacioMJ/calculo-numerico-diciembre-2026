// graficos-svg.js — Gráficos de línea en SVG (la vista previa del
// simulador de carga).
//
// Qué hace: dibuja los gráficos que arma py/ui/grafico.py, sin hacer
// ninguna cuenta. Python manda los textos (título, títulos y rótulos
// de los ejes, la posición de cada rótulo como texto de CSS y el resumen) y
// la geometría, con cada coordenada ya en [0, 1].
//
// Cómo se dibuja:
//   - el área del gráfico es un <svg> con viewBox "0 0 1 1" que se estira
//     (preserveAspectRatio="none"): las coordenadas de Python van tal cual,
//     y los trazos no se deforman porque no escalan (vector-effect, en
//     css/componentes.css);
//   - la serie es una polilínea por tramo sin celdas vacías, y la rejilla,
//     una polilínea por marca;
//   - los rótulos son HTML, ubicados con su posición en porcentaje: así el
//     texto conserva su tamaño a cualquier ancho y con zoom (1.4.4 y 1.4.10).
//
// Accesibilidad: cada gráfico es una figura con su título; el dibujo
// es role="img", nombrado por el título y descripto por el resumen en
// texto, que se ve debajo. La tabla de datos es la de la página.
//
// La única conversión de número a texto de js/ es coordenadaSvg, entre sus
// dos comentarios marcadores (tests/test_sitio.py la busca y controla
// que no aparezca en otro archivo).

import { agregar, crear, crearSvg, escribirAtributo, escribirEstilo, vaciar } from './escribir.js';

// INICIO coordenadaSvg
// Atributos de coordenadas que escribe (los demás no pasan por acá).
const ATRIBUTOS_DE_COORDENADAS = new Set(['points']);

// Escribe el atributo 'atributo' de un elemento SVG con las coordenadas
// 'valores': números de 0 a 1 (los de la geometría del contrato, o los
// bordes 0 y 1 del área), separados por espacios. Es la única conversión
// de número a texto de js/: la hace JavaScript al unirlos, y solo
// cambia el dibujo; de ahí no se lee ningún número.
export function coordenadaSvg(elemento, atributo, valores) {
  if (!(elemento instanceof SVGElement) || !ATRIBUTOS_DE_COORDENADAS.has(atributo)) {
    throw new TypeError('coordenadaSvg: solo coordenadas de un elemento SVG');
  }
  for (const valor of valores) {
    if (typeof valor !== 'number' || !(valor >= 0 && valor <= 1)) {
      throw new TypeError('coordenadaSvg: cada coordenada es un número de 0 a 1');
    }
  }
  elemento.setAttribute(atributo, valores.join(' '));
}
// FIN coordenadaSvg

// Una polilínea con la clase 'clase' y los puntos 'puntos' ([x₀, y₀, …]).
function polilinea(clase, puntos) {
  const linea = crearSvg('polyline', clase);
  coordenadaSvg(linea, 'points', puntos);
  return linea;
}

// Los rótulos de un eje, cada uno con su posición (texto de CSS de Python).
function rotulos(clase, eje) {
  const contenedor = crear('div', clase);
  for (let i = 0; i < eje.rotulos.length; i += 1) {
    const rotulo = crear('span', 'grafico-rotulo', eje.rotulos[i]);
    escribirEstilo(rotulo, '--posicion', eje.posiciones[i]);
    agregar(contenedor, rotulo);
  }
  return contenedor;
}

// Un gráfico: 'textos' y 'geometria' son los de un gráfico de
// py/ui/grafico.py (grafico_de_serie).
function figura(textos, geometria) {
  const elemento = crear('figure', 'grafico');
  const idTitulo = crypto.randomUUID();
  const idResumen = crypto.randomUUID();
  const titulo = crear('figcaption', '', textos.titulo);
  escribirAtributo(titulo, 'id', idTitulo);
  // El dibujo: una imagen con nombre (el título) y descripción (el resumen).
  const lienzo = crear('div', 'grafico-lienzo');
  escribirAtributo(lienzo, 'role', 'img');
  escribirAtributo(lienzo, 'aria-labelledby', idTitulo);
  escribirAtributo(lienzo, 'aria-describedby', idResumen);
  const area = crearSvg('svg', 'grafico-area');
  escribirAtributo(area, 'viewBox', '0 0 1 1');
  escribirAtributo(area, 'preserveAspectRatio', 'none');
  escribirAtributo(area, 'aria-hidden', 'true');
  escribirAtributo(area, 'focusable', 'false');
  // La rejilla: una línea vertical por marca de x y una horizontal por
  // marca de y, de borde a borde del área.
  for (const x of geometria.marcas_x) {
    agregar(area, polilinea('grafico-rejilla', [x, 0, x, 1]));
  }
  for (const y of geometria.marcas_y) {
    agregar(area, polilinea('grafico-rejilla', [0, y, 1, y]));
  }
  // La serie, por tramos.
  for (const tramo of geometria.segmentos) {
    agregar(area, polilinea('grafico-serie', tramo));
  }
  agregar(lienzo,
    crear('span', 'grafico-titulo-y', textos.eje_y.titulo),
    rotulos('grafico-eje-y', textos.eje_y),
    area,
    rotulos('grafico-eje-x', textos.eje_x),
    crear('span', 'grafico-titulo-x', textos.eje_x.titulo));
  const resumen = crear('p', 'grafico-resumen', textos.resumen);
  escribirAtributo(resumen, 'id', idResumen);
  agregar(elemento, titulo, lienzo, resumen);
  return elemento;
}

// Dibuja en 'contenedor' (vaciándolo antes) los gráficos de una respuesta:
// 'graficos' (los textos) y 'geometrias' (datos.geometria.graficos), en el
// mismo orden.
export function dibujarGraficos(contenedor, graficos, geometrias) {
  vaciar(contenedor);
  for (let i = 0; i < graficos.length; i += 1) {
    agregar(contenedor, figura(graficos[i], geometrias[i]));
  }
}

// --- Gráficos con pasos (las unidades) -----------------------------------

// Una forma de la geometría de ui/vista.py: 'linea' y 'punto' son
// polilíneas (un punto es una línea de largo 0 con las puntas redondeadas,
// que se ve como un círculo); 'area' es un polígono relleno. La clase de
// color (serie-1, guia, intervalo, actual, previo…) la pinta
// css/unidades.css.
function dibujarForma(forma) {
  const etiqueta = forma.forma === 'area' ? 'polygon' : 'polyline';
  const elemento = crearSvg(etiqueta, 'forma-' + forma.forma + ' ' + forma.clase);
  coordenadaSvg(elemento, 'points', forma.puntos);
  return elemento;
}

// Un gráfico de una unidad: 'textos' (título, ejes, leyenda y resumen) y
// 'geometria' (marcas, formas del fondo y una lista de formas por paso de
// la animación), los dos de ui/vista.py. Devuelve el elemento y
// mostrarPaso(k), que deja dibujadas las formas del paso k (con k fuera de
// rango, ninguna). JavaScript no hace ninguna cuenta: solo elige qué lista
// de formas se ve.
export function figuraConPasos(textos, geometria) {
  const elemento = crear('figure', 'grafico grafico-pasos');
  const titulo = crear('figcaption', '', textos.titulo);
  // La leyenda: una muestra del color de cada clase y su nombre.
  const leyenda = crear('ul', 'grafico-leyenda');
  for (const entrada of textos.leyenda) {
    const item = crear('li', '');
    agregar(item, crear('span', 'muestra ' + entrada.clase), crear('span', '', entrada.texto));
    agregar(leyenda, item);
  }
  const lienzo = crear('div', 'grafico-lienzo');
  const area = crearSvg('svg', 'grafico-area');
  escribirAtributo(area, 'viewBox', '0 0 1 1');
  escribirAtributo(area, 'preserveAspectRatio', 'none');
  escribirAtributo(area, 'aria-hidden', 'true');
  for (const x of geometria.marcas_x) {
    agregar(area, polilinea('grafico-rejilla', [x, 0, x, 1]));
  }
  for (const y of geometria.marcas_y) {
    agregar(area, polilinea('grafico-rejilla', [0, y, 1, y]));
  }
  for (const forma of geometria.fondo) {
    agregar(area, dibujarForma(forma));
  }
  // Las formas del paso van en su propio grupo, encima del fondo.
  const capa = crearSvg('g', 'grafico-capa-pasos');
  agregar(area, capa);
  agregar(lienzo,
    crear('span', 'grafico-titulo-y', textos.eje_y.titulo),
    rotulos('grafico-eje-y', textos.eje_y),
    area,
    rotulos('grafico-eje-x', textos.eje_x),
    crear('span', 'grafico-titulo-x', textos.eje_x.titulo));
  agregar(elemento, titulo, leyenda, lienzo, crear('p', 'grafico-resumen', textos.resumen));
  // Deja dibujadas solo las formas del paso k: vacía la capa de los pasos y
  // dibuja las de ese paso (con k fuera de rango, la capa queda vacía).
  function mostrarPaso(k) {
    vaciar(capa);
    if (k >= 0 && k < geometria.pasos.length) {
      for (const forma of geometria.pasos[k]) {
        agregar(capa, dibujarForma(forma));
      }
    }
  }
  return { elemento, mostrarPaso };
}
