// tabla-editable.js — La tabla de datos editable de la página de carga.
//
// Qué hace:
//   - guarda las columnas de la página (nombre, unidad, si es un contador,
//     el texto de cada celda, el origen de cada valor y la procedencia de
//     cada origen). La página es la fuente de verdad: el motor recibe estos
//     textos en cada pedido y los vuelve a leer con sus controles;
//   - dibuja la tabla real (<table>, <caption>, <th scope>) con un campo
//     por celda, de a páginas de FILAS_POR_PAGINA filas. Una página
//     con más de CELDAS_POR_TANDA celdas se dibuja en tandas, cediendo
//     entre una y otra, para que la página no se congele;
//     una celda que hace falta antes (para enfocarla) se dibuja enseguida,
//     con las filas anteriores;
//   - teclado: las flechas mueven entre celdas (izquierda y derecha
//     solo con el cursor en el borde del texto, para poder editarlo), Enter
//     baja y Mayús+Enter sube, Tab va a la celda de la derecha (y al final
//     de la fila, a la primera de la siguiente), Ctrl+Inicio y Ctrl+Fin van
//     a la primera y a la última celda, y Escape sale de la tabla. La tabla
//     es una sola parada de Tab: solo la celda activa es enfocable desde
//     afuera (tabindex móvil);
//   - agregar, borrar y reordenar filas, y agregar, borrar y nombrar
//     columnas;
//   - lo pegado con más de una celda (con tabuladores o saltos de línea)
//     no entra en la celda: va a alPegar, que lo confirma con el usuario y
//     lo lee en el motor; después escribirBloque lo pone en la tabla;
//   - marca las celdas con problemas (aria-invalid y la descripción del
//     problema) sin volver a dibujar la tabla, para no sacarle el foco a
//     quien está escribiendo.
// Lo que se escribe a mano o se pega queda con origen "medido".
//
// No convierte números a texto: los números de fila los arma el motor
// (la operación rotulos_de_filas, que la página pide al arrancar y pasa con
// ponerRotulos), y los rótulos de página y de columna son textos fijos. Un
// contador de CSS no sirve: medido, su número no llega al
// árbol de accesibilidad, y las celdas se anunciaban sin su fila. Las filas
// y columnas que llegan del motor como texto ('3') se pasan a número solo
// para ubicar la celda.

import { agregar, crear, escribirAtributo, escribirTexto, escribirValor, reemplazar, vaciar } from './escribir.js';

// Filas por página (hasta 1000, una sola tabla).
export const FILAS_POR_PAGINA = 1000;
// Celdas que se dibujan de una vez. Una página de 1000
// filas × 50 columnas tiene 50.000 campos, y dibujarlos juntos congelaba la
// página de 1,3 a 1,7 s (medido). Una página con más celdas
// que esto se dibuja en tandas de este tamaño; las chicas, de una vez.
export const CELDAS_POR_TANDA = 5000;
// Topes: la tabla no deja pasarlos al agregar o pegar.
export const MAX_FILAS = 10000;
export const MAX_COLUMNAS = 50;
// Columnas mínimas de una tabla (las pide el motor).
export const MIN_COLUMNAS = 2;
// Origen de lo escrito a mano o pegado.
export const ORIGEN_MEDIDO = 'medido';

// Rótulos fijos de la paginación (a lo sumo 10 páginas de 1000 filas).
const PAGINAS = ['Página 1', 'Página 2', 'Página 3', 'Página 4', 'Página 5', 'Página 6', 'Página 7',
  'Página 8', 'Página 9', 'Página 10'];
const DE_PAGINAS = ['de 1', 'de 2', 'de 3', 'de 4', 'de 5', 'de 6', 'de 7', 'de 8', 'de 9', 'de 10'];
// Rótulos fijos de los editores de columna (a lo sumo 50 columnas).
const COLUMNAS = ['Columna 1', 'Columna 2', 'Columna 3', 'Columna 4', 'Columna 5', 'Columna 6',
  'Columna 7', 'Columna 8', 'Columna 9', 'Columna 10', 'Columna 11', 'Columna 12', 'Columna 13',
  'Columna 14', 'Columna 15', 'Columna 16', 'Columna 17', 'Columna 18', 'Columna 19', 'Columna 20',
  'Columna 21', 'Columna 22', 'Columna 23', 'Columna 24', 'Columna 25', 'Columna 26', 'Columna 27',
  'Columna 28', 'Columna 29', 'Columna 30', 'Columna 31', 'Columna 32', 'Columna 33', 'Columna 34',
  'Columna 35', 'Columna 36', 'Columna 37', 'Columna 38', 'Columna 39', 'Columna 40', 'Columna 41',
  'Columna 42', 'Columna 43', 'Columna 44', 'Columna 45', 'Columna 46', 'Columna 47', 'Columna 48',
  'Columna 49', 'Columna 50'];

// Avisos fijos de la tabla.
export const AVISOS = {
  maxFilas: 'La tabla ya tiene el máximo de 10.000 filas (2.4).',
  maxColumnas: 'La tabla ya tiene el máximo de 50 columnas (2.4).',
  minColumnas: 'Una tabla necesita al menos dos columnas.',
  noEntra: 'Lo pegado no entra: la tabla pasaría de 10.000 filas o de 50 columnas (2.4).',
};

// Lugar de una celda en la tabla de marcas: un número, no un texto (las
// columnas son a lo sumo 50).
function claveDeCelda(fila, columna) {
  return fila * 64 + columna;
}

// Título de una columna para el encabezado y los mensajes: el nombre y la
// unidad entre paréntesis.
export function tituloDeColumna(columna) {
  const nombre = columna.nombre === '' ? 'Sin nombre' : columna.nombre;
  return columna.unidad === '' ? nombre : nombre + ' (' + columna.unidad + ')';
}

export class TablaEditable {
  // opciones:
  //   tabla: el <table> (con su <caption>);
  //   panelColumnas: donde van los editores de nombre, unidad y contador;
  //   paginacion: donde van los botones de página (oculto con hasta 1000
  //     filas);
  //   salida: el elemento que recibe el foco con Escape;
  //   alCambiar(): cada vez que cambia un dato;
  //   alPegar(texto, fila, columna): lo pegado con más de una celda;
  //   alAviso(texto): un aviso fijo de la tabla (AVISOS);
  //   alDibujar(dibujando): cuando empieza (true) o termina (false) de
  //     dibujar una página en tandas.
  constructor({ tabla, panelColumnas, paginacion, salida, alCambiar, alPegar, alAviso, alDibujar = () => {} }) {
    this.tabla = tabla;
    this.panelColumnas = panelColumnas;
    this.paginacion = paginacion;
    this.salida = salida;
    this.alCambiar = alCambiar;
    this.alPegar = alPegar;
    this.alAviso = alAviso;
    this.alDibujar = alDibujar;
    this.columnas = [];
    this.pagina = 0;
    this.activa = { fila: 0, columna: 0 };
    this.marcas = new Map();
    // Los números de fila como texto ('1', '2'…), del motor; vacía hasta
    // que llegan (las filas se dibujan sin número mientras tanto).
    this.rotulos = [];
    // Posición (fila y columna globales) de cada campo dibujado.
    this.posiciones = new WeakMap();
    // La primera fila (global) de la página actual que falta dibujar, y el
    // temporizador de la tanda siguiente (null si no falta ninguna).
    this.dibujadas = 0;
    this.temporizadorDibujo = null;
    this.cabeza = crear('thead');
    this.cuerpo = crear('tbody');
    agregar(this.tabla, this.cabeza, this.cuerpo);
    // Un solo manejador de cada evento, en la tabla: el cuerpo se vuelve a
    // dibujar en cada página, y los campos se reconocen por this.posiciones.
    this.tabla.addEventListener('input', (evento) => this.alEscribir(evento));
    this.tabla.addEventListener('keydown', (evento) => this.alTeclear(evento));
    this.tabla.addEventListener('paste', (evento) => this.alPegarEnCelda(evento));
    this.tabla.addEventListener('focusin', (evento) => this.alEnfocar(evento));
  }

  // Cantidad de filas (todas las columnas tienen las mismas).
  cantidadFilas() {
    return this.columnas.length === 0 ? 0 : this.columnas[0].celdas.length;
  }

  // Si alguna celda tiene texto.
  tieneDatos() {
    for (const columna of this.columnas) {
      for (const celda of columna.celdas) {
        if (celda !== '') {
          return true;
        }
      }
    }
    return false;
  }

  // Reemplaza la tabla por 'columnas' (las de una respuesta del motor:
  // nombre, unidad, contador, valores u celdas, origenes y procedencias).
  cargar(columnas) {
    this.columnas = columnas.map((c) => ({
      nombre: c.nombre,
      unidad: c.unidad,
      contador: c.contador === true,
      celdas: (c.valores !== undefined ? c.valores : c.celdas).slice(),
      origenes: c.origenes.slice(),
      procedencias: c.procedencias !== undefined ? c.procedencias : {},
      id: crypto.randomUUID(),
    }));
    this.pagina = 0;
    this.activa = { fila: 0, columna: 0 };
    this.marcas.clear();
    this.dibujar();
  }

  // Pone los números de fila (textos del motor, de '1' al tope de filas) y
  // vuelve a dibujar la página actual con ellos.
  ponerRotulos(rotulos) {
    this.rotulos = rotulos;
    this.dibujarPagina(this.focoAdentro());
  }

  // Una tabla nueva, con las columnas 'nombres' y 'filas' filas vacías.
  nueva(nombres, filas) {
    this.cargar(nombres.map((nombre) => ({
      nombre, unidad: '', contador: false,
      celdas: new Array(filas).fill(''), origenes: new Array(filas).fill(ORIGEN_MEDIDO), procedencias: {},
    })));
  }

  // Las columnas como las recibe el motor (leer_tabla, exportar_csv y
  // exportar_proyecto). La procedencia de un origen que ya no tiene ninguna
  // celda no se manda (no describe ningún valor de la tabla).
  datos() {
    return this.columnas.map((c) => {
      const procedencias = {};
      for (const origen of Object.keys(c.procedencias)) {
        if (c.origenes.includes(origen)) {
          procedencias[origen] = c.procedencias[origen];
        }
      }
      return {
        nombre: c.nombre, unidad: c.unidad, contador: c.contador,
        celdas: c.celdas.slice(), origenes: c.origenes.slice(), procedencias,
      };
    });
  }

  // Los textos de las celdas, columna por columna (para cambiar_separador).
  textos() {
    return this.columnas.map((c) => c.celdas.slice());
  }

  // Pone 'listas' (una por columna, del mismo largo) como textos de las
  // celdas, sin cambiar los orígenes (cambiar el separador no cambia ningún
  // valor).
  reemplazarTextos(listas) {
    for (let j = 0; j < this.columnas.length; j += 1) {
      this.columnas[j].celdas = listas[j].slice();
    }
    this.dibujarPagina(this.focoAdentro());
  }

  // --- Dibujo -------------------------------------------------------------

  // Dibuja todo: encabezado, la página actual, los editores de columna y la
  // paginación.
  dibujar() {
    const conFoco = this.focoAdentro();
    this.dibujarEncabezado();
    this.dibujarPagina(conFoco);
    this.dibujarColumnas();
  }

  // Si el foco está en una celda de la tabla.
  focoAdentro() {
    return this.cuerpo.contains(document.activeElement);
  }

  dibujarEncabezado() {
    vaciar(this.cabeza);
    const fila = crear('tr');
    const esquina = crear('th', 'num', 'Fila');
    escribirAtributo(esquina, 'scope', 'col');
    agregar(fila, esquina);
    for (const columna of this.columnas) {
      const celda = crear('th', '', tituloDeColumna(columna));
      escribirAtributo(celda, 'scope', 'col');
      escribirAtributo(celda, 'id', columna.id);
      agregar(fila, celda);
    }
    agregar(this.cabeza, fila);
  }

  // Primera fila (global) de la página actual y la siguiente a la última.
  limites() {
    const desde = this.pagina * FILAS_POR_PAGINA;
    return [desde, Math.min(desde + FILAS_POR_PAGINA, this.cantidadFilas())];
  }

  // Dibuja las filas de la página actual. conFoco: devolver el foco a la
  // celda activa (si estaba en la tabla). La primera tanda, y hasta la
  // celda activa (la única enfocable con Tab desde afuera), se dibuja ya;
  // el resto, de a una tanda por vez (dibujarTanda).
  dibujarPagina(conFoco) {
    this.cortarDibujo();
    const [desde, hasta] = this.limites();
    const cuerpo = crear('tbody');
    reemplazar(this.cuerpo, cuerpo);
    this.cuerpo = cuerpo;
    this.dibujadas = desde;
    // Si la celda activa quedó fuera de la página, la activa es la primera.
    if (this.activa.fila < desde || this.activa.fila >= hasta) {
      this.activa = { fila: desde, columna: Math.min(this.activa.columna, this.columnas.length - 1) };
    }
    this.dibujarFilas(Math.max(desde + this.filasPorTanda(), this.activa.fila + 1));
    if (this.dibujadas < hasta) {
      this.temporizadorDibujo = setTimeout(() => this.dibujarTanda(), 0);
      this.alDibujar(true);
    }
    this.dibujarPaginacion();
    if (conFoco) {
      this.enfocar(this.activa.fila, this.activa.columna);
    }
  }

  // Filas de una tanda: las que suman CELDAS_POR_TANDA celdas (al menos una).
  filasPorTanda() {
    return Math.max(1, Math.floor(CELDAS_POR_TANDA / Math.max(1, this.columnas.length)));
  }

  // Dibuja la tanda siguiente de la página y, si falta más, programa otra;
  // si no, avisa que terminó.
  dibujarTanda() {
    this.temporizadorDibujo = null;
    const [, hasta] = this.limites();
    this.dibujarFilas(this.dibujadas + this.filasPorTanda());
    if (this.dibujadas < hasta) {
      this.temporizadorDibujo = setTimeout(() => this.dibujarTanda(), 0);
    } else {
      this.alDibujar(false);
    }
  }

  // Deja de dibujar en tandas (otra página, o ya no falta nada).
  cortarDibujo() {
    if (this.temporizadorDibujo !== null) {
      clearTimeout(this.temporizadorDibujo);
      this.temporizadorDibujo = null;
      this.alDibujar(false);
    }
  }

  // Si la página se está dibujando en tandas.
  dibujando() {
    return this.temporizadorDibujo !== null;
  }

  // Dibuja las filas de la página que faltan, hasta la fila global
  // 'hastaFila' sin incluirla (y sin pasar del final de la página).
  dibujarFilas(hastaFila) {
    const [, hasta] = this.limites();
    const fin = Math.min(hastaFila, hasta);
    for (let i = this.dibujadas; i < fin; i += 1) {
      const fila = crear('tr');
      const numero = crear('th', 'num', i < this.rotulos.length ? this.rotulos[i] : '');
      const idFila = crypto.randomUUID();
      escribirAtributo(numero, 'scope', 'row');
      escribirAtributo(numero, 'id', idFila);
      agregar(fila, numero);
      for (let j = 0; j < this.columnas.length; j += 1) {
        const celda = crear('td');
        const campo = crear('input', 'celda');
        escribirAtributo(campo, 'type', 'text');
        escribirAtributo(campo, 'autocomplete', 'off');
        escribirAtributo(campo, 'spellcheck', 'false');
        escribirAtributo(campo, 'aria-labelledby', this.columnas[j].id + ' ' + idFila);
        escribirValor(campo, this.columnas[j].celdas[i]);
        campo.tabIndex = i === this.activa.fila && j === this.activa.columna ? 0 : -1;
        this.posiciones.set(campo, { fila: i, columna: j });
        agregar(celda, campo);
        agregar(fila, celda);
        this.marcarCelda(campo, i, j);
      }
      agregar(this.cuerpo, fila);
    }
    this.dibujadas = Math.max(this.dibujadas, fin);
  }

  // El origen y las marcas de un campo: clase de la celda, aria-invalid y
  // la descripción (el origen si no es medido, y el problema).
  marcarCelda(campo, fila, columna) {
    const celda = campo.parentElement;
    const origen = this.columnas[columna].origenes[fila];
    const descripciones = [];
    celda.className = '';
    if (origen !== ORIGEN_MEDIDO) {
      celda.classList.add('origen-' + origen);
      descripciones.push('origen-' + origen);
    }
    const marca = this.marcas.get(claveDeCelda(fila, columna));
    if (marca !== undefined) {
      celda.classList.add(marca.error ? 'con-error' : 'con-aviso');
      descripciones.push(marca.id);
      if (marca.error) {
        escribirAtributo(campo, 'aria-invalid', 'true');
      } else {
        campo.removeAttribute('aria-invalid');
      }
    } else {
      campo.removeAttribute('aria-invalid');
    }
    if (descripciones.length > 0) {
      escribirAtributo(campo, 'aria-describedby', descripciones.join(' '));
    } else {
      campo.removeAttribute('aria-describedby');
    }
  }

  // Los editores de nombre, unidad y contador de cada columna.
  dibujarColumnas() {
    vaciar(this.panelColumnas);
    for (let j = 0; j < this.columnas.length; j += 1) {
      const columna = this.columnas[j];
      const grupo = crear('fieldset', 'columna-editor');
      agregar(grupo, crear('legend', '', COLUMNAS[j]));
      const nombre = this.campoDeColumna(grupo, 'Nombre', columna.nombre);
      nombre.addEventListener('input', () => {
        columna.nombre = nombre.value;
        this.dibujarEncabezado();
        this.alCambiar();
      });
      const unidad = this.campoDeColumna(grupo, 'Unidad', columna.unidad);
      unidad.addEventListener('input', () => {
        columna.unidad = unidad.value;
        this.dibujarEncabezado();
        this.alCambiar();
      });
      const rotulo = crear('label', 'casilla');
      const casilla = crear('input');
      escribirAtributo(casilla, 'type', 'checkbox');
      casilla.checked = columna.contador;
      casilla.addEventListener('change', () => {
        columna.contador = casilla.checked;
        this.alCambiar();
      });
      agregar(rotulo, casilla, crear('span', '', 'Contador acumulado (se avisa si baja)'));
      const borrar = crear('button', '', 'Borrar la columna');
      escribirAtributo(borrar, 'type', 'button');
      borrar.addEventListener('click', () => this.borrarColumna(j));
      agregar(grupo, rotulo, borrar);
      agregar(this.panelColumnas, grupo);
    }
  }

  // Un campo de texto con su rótulo dentro de 'grupo'.
  campoDeColumna(grupo, rotulo, valor) {
    const etiqueta = crear('label', 'campo');
    const campo = crear('input');
    escribirAtributo(campo, 'type', 'text');
    escribirAtributo(campo, 'maxlength', '1000');
    escribirValor(campo, valor);
    agregar(etiqueta, crear('span', '', rotulo), campo);
    agregar(grupo, etiqueta);
    return campo;
  }

  // Botones de página, si hay más de FILAS_POR_PAGINA filas.
  dibujarPaginacion() {
    vaciar(this.paginacion);
    const paginas = Math.ceil(this.cantidadFilas() / FILAS_POR_PAGINA);
    this.paginacion.hidden = paginas <= 1;
    if (paginas <= 1) {
      return;
    }
    const anterior = crear('button', '', 'Página anterior');
    escribirAtributo(anterior, 'type', 'button');
    anterior.disabled = this.pagina === 0;
    anterior.addEventListener('click', () => this.irAPagina(this.pagina - 1));
    const actual = crear('span', 'pagina-actual', PAGINAS[this.pagina] + ' ' + DE_PAGINAS[paginas - 1]);
    const siguiente = crear('button', '', 'Página siguiente');
    escribirAtributo(siguiente, 'type', 'button');
    siguiente.disabled = this.pagina === paginas - 1;
    siguiente.addEventListener('click', () => this.irAPagina(this.pagina + 1));
    agregar(this.paginacion, anterior, actual, siguiente);
  }

  irAPagina(pagina) {
    this.pagina = pagina;
    this.activa = { fila: pagina * FILAS_POR_PAGINA, columna: this.activa.columna };
    this.dibujarPagina(false);
  }

  // --- Celdas y teclado ----------------------------------------------------

  // El campo de la celda (fila, columna) si está en la página actual, o
  // null. Si la página se está dibujando en tandas y esa fila todavía no
  // se dibujó, la dibuja ya, con las anteriores (para enfocarla o moverse
  // con el teclado sin esperar).
  campo(fila, columna) {
    const [desde, hasta] = this.limites();
    if (fila < desde || fila >= hasta || columna < 0 || columna >= this.columnas.length) {
      return null;
    }
    if (fila >= this.dibujadas) {
      this.dibujarFilas(fila + 1);
      if (this.dibujadas >= hasta) {
        this.cortarDibujo();
      }
    }
    return this.cuerpo.rows[fila - desde].cells[columna + 1].firstElementChild;
  }

  // El campo de la celda si ya está dibujado, o null (sin dibujar nada).
  campoDibujado(fila, columna) {
    return fila < this.dibujadas ? this.campo(fila, columna) : null;
  }

  // Lleva el foco a la celda (fila, columna), cambiando de página si hace
  // falta, y la deja como la celda activa (la única con tabindex 0).
  enfocar(fila, columna) {
    if (fila < 0 || fila >= this.cantidadFilas() || columna < 0 || columna >= this.columnas.length) {
      return;
    }
    const pagina = Math.floor(fila / FILAS_POR_PAGINA);
    const anterior = this.campo(this.activa.fila, this.activa.columna);
    if (anterior !== null) {
      anterior.tabIndex = -1;
    }
    this.activa = { fila, columna };
    if (pagina !== this.pagina) {
      this.pagina = pagina;
      this.dibujarPagina(false);
    }
    const campo = this.campo(fila, columna);
    campo.tabIndex = 0;
    campo.focus();
  }

  // Para "ir a la celda" desde la lista de problemas: fila y columna como
  // las da el motor (textos que empiezan en '1').
  irA(filaTexto, columnaTexto) {
    this.enfocar(Number.parseInt(filaTexto, 10) - 1, Number.parseInt(columnaTexto, 10) - 1);
  }

  alEnfocar(evento) {
    const posicion = this.posiciones.get(evento.target);
    if (posicion === undefined) {
      return;
    }
    const anterior = this.campo(this.activa.fila, this.activa.columna);
    if (anterior !== null && anterior !== evento.target) {
      anterior.tabIndex = -1;
    }
    this.activa = { fila: posicion.fila, columna: posicion.columna };
    evento.target.tabIndex = 0;
  }

  alEscribir(evento) {
    const posicion = this.posiciones.get(evento.target);
    if (posicion === undefined) {
      return;
    }
    const columna = this.columnas[posicion.columna];
    columna.celdas[posicion.fila] = evento.target.value;
    if (columna.origenes[posicion.fila] !== ORIGEN_MEDIDO) {
      // Lo escrito a mano es medido: deja de ser simulado o importado.
      columna.origenes[posicion.fila] = ORIGEN_MEDIDO;
      this.marcarCelda(evento.target, posicion.fila, posicion.columna);
    }
    this.alCambiar();
  }

  alTeclear(evento) {
    const posicion = this.posiciones.get(evento.target);
    if (posicion === undefined) {
      return;
    }
    const { fila, columna } = posicion;
    const campo = evento.target;
    const ultimaFila = this.cantidadFilas() - 1;
    const ultimaColumna = this.columnas.length - 1;
    let destino = null;
    if (evento.key === 'ArrowUp') {
      destino = [fila - 1, columna];
    } else if (evento.key === 'ArrowDown') {
      destino = [fila + 1, columna];
    } else if (evento.key === 'ArrowLeft' && campo.selectionStart === 0 && campo.selectionEnd === 0) {
      destino = [fila, columna - 1];
    } else if (evento.key === 'ArrowRight' && campo.selectionStart === campo.value.length
      && campo.selectionEnd === campo.value.length) {
      destino = [fila, columna + 1];
    } else if (evento.key === 'Enter') {
      destino = evento.shiftKey ? [fila - 1, columna] : [fila + 1, columna];
    } else if (evento.key === 'Tab' && !evento.shiftKey) {
      // Al final de la tabla, Tab sale (el comportamiento normal).
      if (columna < ultimaColumna) {
        destino = [fila, columna + 1];
      } else if (fila < ultimaFila) {
        destino = [fila + 1, 0];
      }
    } else if (evento.key === 'Tab' && evento.shiftKey) {
      if (columna > 0) {
        destino = [fila, columna - 1];
      } else if (fila > 0) {
        destino = [fila - 1, ultimaColumna];
      }
    } else if (evento.key === 'Home' && evento.ctrlKey) {
      destino = [0, 0];
    } else if (evento.key === 'End' && evento.ctrlKey) {
      destino = [ultimaFila, ultimaColumna];
    } else if (evento.key === 'Escape') {
      evento.preventDefault();
      this.salida.focus();
      return;
    }
    if (destino === null) {
      return;
    }
    evento.preventDefault();
    const [f, c] = destino;
    if (f >= 0 && f <= ultimaFila && c >= 0 && c <= ultimaColumna) {
      this.enfocar(f, c);
    }
  }

  alPegarEnCelda(evento) {
    const posicion = this.posiciones.get(evento.target);
    if (posicion === undefined || evento.clipboardData === null) {
      return;
    }
    const texto = evento.clipboardData.getData('text/plain');
    // Una sola celda (sin tabuladores ni saltos de línea) entra como un
    // texto escrito; más de una se confirma y se lee en el motor.
    if (/[\t\r\n]/.test(texto)) {
      evento.preventDefault();
      this.alPegar(texto, posicion.fila, posicion.columna);
    }
  }

  // --- Filas y columnas ----------------------------------------------------

  // Agrega una fila vacía después de la celda activa (o la primera, si la
  // tabla no tiene filas).
  agregarFila() {
    const n = this.cantidadFilas();
    if (this.columnas.length === 0) {
      return;
    }
    if (n >= MAX_FILAS) {
      this.alAviso(AVISOS.maxFilas);
      return;
    }
    const fila = n === 0 ? 0 : this.activa.fila + 1;
    for (const columna of this.columnas) {
      columna.celdas.splice(fila, 0, '');
      columna.origenes.splice(fila, 0, ORIGEN_MEDIDO);
    }
    this.marcas.clear();
    this.activa = { fila, columna: this.activa.columna };
    this.pagina = Math.floor(fila / FILAS_POR_PAGINA);
    this.dibujarPagina(false);
    this.enfocar(fila, this.activa.columna);
    this.alCambiar();
  }

  // Borra la fila de la celda activa.
  borrarFila() {
    const n = this.cantidadFilas();
    if (n === 0) {
      return;
    }
    const fila = this.activa.fila;
    for (const columna of this.columnas) {
      columna.celdas.splice(fila, 1);
      columna.origenes.splice(fila, 1);
    }
    this.marcas.clear();
    const nueva = Math.min(fila, n - 2);
    this.activa = { fila: Math.max(nueva, 0), columna: this.activa.columna };
    this.pagina = Math.floor(this.activa.fila / FILAS_POR_PAGINA);
    this.dibujarPagina(false);
    if (n > 1) {
      this.enfocar(this.activa.fila, this.activa.columna);
    }
    this.alCambiar();
  }

  // Mueve la fila activa una posición arriba (delta = -1) o abajo (+1).
  moverFila(delta) {
    const fila = this.activa.fila;
    const otra = fila + delta;
    if (otra < 0 || otra >= this.cantidadFilas()) {
      return;
    }
    for (const columna of this.columnas) {
      [columna.celdas[fila], columna.celdas[otra]] = [columna.celdas[otra], columna.celdas[fila]];
      [columna.origenes[fila], columna.origenes[otra]] = [columna.origenes[otra], columna.origenes[fila]];
    }
    this.marcas.clear();
    this.activa = { fila: otra, columna: this.activa.columna };
    this.pagina = Math.floor(otra / FILAS_POR_PAGINA);
    this.dibujarPagina(false);
    this.enfocar(otra, this.activa.columna);
    this.alCambiar();
  }

  // Agrega una columna vacía al final.
  agregarColumna() {
    if (this.columnas.length >= MAX_COLUMNAS) {
      this.alAviso(AVISOS.maxColumnas);
      return;
    }
    const n = this.cantidadFilas();
    this.columnas.push({
      nombre: '', unidad: '', contador: false, celdas: new Array(n).fill(''),
      origenes: new Array(n).fill(ORIGEN_MEDIDO), procedencias: {}, id: crypto.randomUUID(),
    });
    this.marcas.clear();
    this.dibujar();
    this.alCambiar();
  }

  // Borra la columna j (quedan al menos MIN_COLUMNAS).
  borrarColumna(j) {
    if (this.columnas.length <= MIN_COLUMNAS) {
      this.alAviso(AVISOS.minColumnas);
      return;
    }
    this.columnas.splice(j, 1);
    this.marcas.clear();
    this.activa = { fila: this.activa.fila, columna: Math.min(this.activa.columna, this.columnas.length - 1) };
    this.dibujar();
    this.alCambiar();
  }

  // Escribe lo pegado (filas de textos del mismo largo, ya en el separador
  // de la página) desde la celda (fila, columna), agregando las filas y
  // columnas que hagan falta. nombres: los del encabezado pegado, o [].
  // Devuelve false si no entra en los topes (y no cambia nada).
  escribirBloque(fila, columna, filas, nombres) {
    const ancho = filas.length > 0 ? filas[0].length : nombres.length;
    if (fila + filas.length > MAX_FILAS || columna + ancho > MAX_COLUMNAS) {
      this.alAviso(AVISOS.noEntra);
      return false;
    }
    while (this.columnas.length < columna + ancho) {
      const n = this.cantidadFilas();
      this.columnas.push({
        nombre: '', unidad: '', contador: false, celdas: new Array(n).fill(''),
        origenes: new Array(n).fill(ORIGEN_MEDIDO), procedencias: {}, id: crypto.randomUUID(),
      });
    }
    while (this.cantidadFilas() < fila + filas.length) {
      for (const c of this.columnas) {
        c.celdas.push('');
        c.origenes.push(ORIGEN_MEDIDO);
      }
    }
    for (let k = 0; k < nombres.length; k += 1) {
      if (nombres[k] !== '') {
        this.columnas[columna + k].nombre = nombres[k];
      }
    }
    for (let i = 0; i < filas.length; i += 1) {
      for (let k = 0; k < filas[i].length; k += 1) {
        this.columnas[columna + k].celdas[fila + i] = filas[i][k];
        this.columnas[columna + k].origenes[fila + i] = ORIGEN_MEDIDO;
      }
    }
    this.marcas.clear();
    this.activa = { fila, columna };
    this.pagina = Math.floor(fila / FILAS_POR_PAGINA);
    this.dibujar();
    if (this.cantidadFilas() > 0) {
      this.enfocar(fila, columna);
    }
    this.alCambiar();
    return true;
  }

  // --- Problemas -----------------------------------------------------------

  // Marca las celdas de 'problemas' (los de leer_tabla, cada uno con 'id':
  // el del elemento de la lista que lo describe). Los de toda la tabla
  // (fila '0') no marcan ninguna celda.
  marcar(problemas) {
    const anteriores = this.marcas;
    this.marcas = new Map();
    for (const problema of problemas) {
      if (problema.fila === undefined || problema.fila === '0') {
        continue;
      }
      const fila = Number.parseInt(problema.fila, 10) - 1;
      const columna = Number.parseInt(problema.columna, 10) - 1;
      const clave = claveDeCelda(fila, columna);
      // Si una celda tiene un error y un aviso, se marca el error.
      if (!this.marcas.has(clave) || problema.lista === 'error_validacion') {
        this.marcas.set(clave, { id: problema.id, error: problema.lista === 'error_validacion' });
      }
    }
    // Solo se vuelven a marcar las celdas cuya marca cambió. Las celdas
    // dibujadas siempre muestran las marcas de this.marcas (cada vez que se
    // borran las marcas se vuelve a dibujar), así que las demás ya están
    // bien. Tocar las 50.000 celdas de una página de 1000 × 50 obligaba al
    // navegador a recalcular el estilo y a pintar de nuevo toda la tabla en
    // cada revisión.
    const cambiadas = [];
    for (const [clave, marca] of anteriores) {
      const nueva = this.marcas.get(clave);
      if (nueva === undefined || nueva.id !== marca.id || nueva.error !== marca.error) {
        cambiadas.push(clave);
      }
    }
    for (const clave of this.marcas.keys()) {
      if (!anteriores.has(clave)) {
        cambiadas.push(clave);
      }
    }
    for (const clave of cambiadas) {
      // La clave es fila × 64 + columna (claveDeCelda).
      const fila = Math.floor(clave / 64);
      const columna = clave - fila * 64;
      // Las filas que faltan dibujar toman su marca al dibujarse.
      const campo = this.campoDibujado(fila, columna);
      if (campo !== null) {
        this.marcarCelda(campo, fila, columna);
      }
    }
  }
}
