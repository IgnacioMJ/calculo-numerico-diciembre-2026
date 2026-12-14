// mathjax-config.js — Configuración de MathJax.
//
// Qué hace: define window.MathJax antes de que se cargue MathJax, con la
// accesibilidad configurada en forma explícita:
//   - la lectura de fórmulas en español (options.sre.locale = 'es'; en la
//     versión 4 la voz viene activa pero en inglés por defecto);
//   - la voz, el Braille y el explorador quedan como vienen en la versión 4
//     (activos), y el MathML asistivo desactivado, porque es una alternativa
//     a la voz y no se usa junto con ella;
//   - la palabra que MathJax agrega al final de lo que lee ("math" por
//     defecto, en inglés) pasa a ser "fórmula";
//   - las fórmulas en línea entre \( y \), y en bloque entre \[ y \] (no con
//     $, que aparece en textos de dinero y en las fórmulas de Excel).
// MathJax 4.1.3 se sirve desde el propio sitio (js/vendor/, lo copia
// herramientas/armar_sitio.py desde node_modules/), con la versión fijada en
// package-lock.json. En el navegador, MathJax 4 baja por defecto las fuentes
// de un CDN (cdn.jsdelivr.net): por eso loader.paths.fonts apunta a la copia
// local, al lado de la carpeta de MathJax. La voz usa el worker y los
// archivos de idioma de js/vendor/mathjax/sre/ (los de MathJax por defecto).
// La lectura en español se verificó con el Narrador en Edge.

window.MathJax = {
  loader: {
    paths: {
      // Fuentes locales: [mathjax] es la carpeta de tex-chtml.js
      // (js/vendor/mathjax), así que esto es js/vendor/@mathjax.
      fonts: '[mathjax]/../@mathjax',
    },
  },
  tex: {
    // Delimitadores de las fórmulas (sin $).
    inlineMath: [['\\(', '\\)']],
    displayMath: [['\\[', '\\]']],
  },
  options: {
    // Lectura en español de las fórmulas (Speech Rule Engine).
    sre: {
      locale: 'es',
    },
    menuOptions: {
      settings: {
        // MathML asistivo desactivado: se usa la voz de MathJax.
        assistiveMml: false,
        // MathJax agrega esta palabra al final de lo que lee de cada
        // fórmula (por defecto, "math", en inglés). Va en los ajustes del
        // menú porque desde ahí la aplica a cada fórmula.
        roleDescription: 'fórmula',
      },
    },
  },
};
