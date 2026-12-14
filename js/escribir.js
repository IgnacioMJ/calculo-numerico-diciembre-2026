// escribir.js — Único punto donde la página escribe texto en el documento.
//
// Qué hace: escribe el texto de un elemento o el valor de un atributo, y
// rechaza (TypeError) todo lo que no sea una cadena. Así un número nunca
// llega a la página convertido por JavaScript: los números se pasan a texto
// solo en Python, con numeros.py, y viajan como texto en el
// contrato con el worker. tests/test_sitio.py controla que el resto de
// js/ no escriba en el documento por otro camino (textContent, innerHTML,
// setAttribute, append…) ni arme textos con plantillas (${…}).
// Desde la tabla editable también arma la estructura: crea,
// agrega, reemplaza y quita elementos y escribe el valor de los campos, con
// las mismas reglas (solo textos y elementos, nunca un número). La única
// excepción es la barra de avance (escribirAvance, abajo). Desde el gráfico
// del simulador crea elementos SVG y escribe la posición de
// los rótulos, que llega como texto de CSS armado por Python. Las
// coordenadas de los trazos las escribe coordenadaSvg (js/graficos-svg.js),
// la única conversión de número a texto de js/.

// Rechaza lo que no es una cadena.
function exigirTexto(valor, que) {
  if (typeof valor !== 'string') {
    throw new TypeError('escribir.js: ' + que + ' tiene que ser texto (los números los pasa a texto Python)');
  }
}

// Escribe 'texto' como contenido de 'elemento' (reemplaza lo que tenía).
export function escribirTexto(elemento, texto) {
  exigirTexto(texto, 'el contenido');
  elemento.textContent = texto;
}

// Escribe el atributo 'nombre' de 'elemento' con el valor 'texto'.
export function escribirAtributo(elemento, nombre, texto) {
  exigirTexto(nombre, 'el nombre del atributo');
  exigirTexto(texto, 'el valor del atributo');
  elemento.setAttribute(nombre, texto);
}

// Escribe el valor de un campo (input, textarea o select): como el texto,
// solo una cadena.
export function escribirValor(campo, texto) {
  exigirTexto(texto, 'el valor del campo');
  campo.value = texto;
}

// Agrega los elementos 'hijos' al final de 'padre'. Solo elementos: un
// texto se escribe con escribirTexto en su propio elemento.
export function agregar(padre, ...hijos) {
  for (const hijo of hijos) {
    if (!(hijo instanceof Node)) {
      throw new TypeError('escribir.js: solo se agregan elementos');
    }
  }
  padre.append(...hijos);
}

// Quita todo el contenido de 'elemento'.
export function vaciar(elemento) {
  elemento.replaceChildren();
}

// Pone el elemento 'nuevo' en el lugar de 'viejo'.
export function reemplazar(viejo, nuevo) {
  if (!(nuevo instanceof Node)) {
    throw new TypeError('escribir.js: solo se reemplaza por un elemento');
  }
  viejo.replaceWith(nuevo);
}

// La única excepción a "solo textos": la fracción hecha de una barra de
// avance (<progress>), que llega en la geometría del contrato (un
// número de 0 a 1, como las coordenadas de los gráficos). progress.value es
// un atributo numérico del DOM: el número no pasa a texto en JavaScript, y
// el navegador lo comunica a los lectores de pantalla como porcentaje. Se
// rechaza lo que no sea un número finito de 0 a 1.
export function escribirAvance(barra, fraccion) {
  if (typeof fraccion !== 'number' || !(fraccion >= 0 && fraccion <= 1)) {
    throw new TypeError('escribir.js: el avance tiene que ser un número de 0 a 1');
  }
  if (!(barra instanceof HTMLProgressElement)) {
    throw new TypeError('escribir.js: el avance va solo en una barra <progress>');
  }
  barra.max = 1;
  barra.value = fraccion;
}

// Escribe la propiedad personalizada de CSS 'propiedad' (que empieza con
// '--') de 'elemento' con 'texto': la posición de un rótulo de un gráfico,
// como "37.5%", que arma Python (py/ui/grafico.py).
export function escribirEstilo(elemento, propiedad, texto) {
  exigirTexto(propiedad, 'la propiedad');
  exigirTexto(texto, 'el valor de la propiedad');
  if (!propiedad.startsWith('--')) {
    throw new TypeError('escribir.js: solo se escriben propiedades personalizadas de CSS (--algo)');
  }
  elemento.style.setProperty(propiedad, texto);
}

// Crea un elemento SVG con la etiqueta 'etiqueta' y, si se da, su clase.
export function crearSvg(etiqueta, clase = '') {
  exigirTexto(etiqueta, 'la etiqueta');
  exigirTexto(clase, 'la clase');
  const elemento = document.createElementNS('http://www.w3.org/2000/svg', etiqueta);
  if (clase !== '') {
    elemento.setAttribute('class', clase);
  }
  return elemento;
}

// Crea un elemento con la etiqueta 'etiqueta' y, si se dan, su clase y su
// texto (cadenas).
export function crear(etiqueta, clase = '', texto = null) {
  exigirTexto(etiqueta, 'la etiqueta');
  exigirTexto(clase, 'la clase');
  const elemento = document.createElement(etiqueta);
  if (clase !== '') {
    elemento.className = clase;
  }
  if (texto !== null) {
    escribirTexto(elemento, texto);
  }
  return elemento;
}
