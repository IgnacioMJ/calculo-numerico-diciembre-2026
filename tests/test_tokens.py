# test_tokens.py — Contraste de los tokens de diseño (css/tokens.css).
#
# Qué verifica, en el papel (la página) y en las pantallas (los paneles
# oscuros de los gráficos y de la tabla):
#   - texto, texto suave, enlaces, error y éxito: al menos 4,5:1 contra el
#     fondo y contra la superficie (WCAG 1.4.3), y en el papel también contra
#     el fondo de los campos;
#   - foco y bordes: al menos 3:1 contra los mismos fondos (1.4.11);
#   - en las pantallas, donde se dibujan los gráficos: ejes y series de uso
#     "linea" a 3:1 o más contra --color-fondo, y las series de uso "relleno"
#     con su borde (--grafico-borde-relleno) a 3:1;
#   - la pantalla vuelve a definir cada color del papel (salvo los que son
#     solo del papel), y los colores forzados alcanzan a las pantallas;
#   - el sitio no cambia con la preferencia de tema del sistema;
#   - cada clase de color de los gráficos (CLASES de py/ui/vista.py) tiene
#     su regla en css/unidades.css y, si es una serie, sirve de línea en la
#     pantalla;
#   - una tabla de contraste sobre blanco (1,32 … 5,19), como control de
#     la fórmula.
# La fórmula es la de WCAG 2.2 (luminancia relativa con el umbral 0,04045 del
# estándar sRGB). El ** de esta prueba es de CPython: la prueba no es del motor.

import os
import re

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUTA = os.path.join(RAIZ, 'css', 'tokens.css')


def leer_css():
    """Texto de tokens.css sin comentarios."""
    with open(RUTA, encoding='utf-8') as archivo:
        return re.sub(r'/\*.*?\*/', '', archivo.read(), flags=re.S)


def bloque(texto, selector):
    """Propiedades personalizadas del primer bloque con ese selector exacto."""
    inicio = texto.index(selector + ' {')
    fin = texto.index('}', inicio)
    cuerpo = texto[inicio + len(selector) + 2:fin]
    return dict(re.findall(r'(--[a-z0-9-]+)\s*:\s*([^;]+);', cuerpo))


# Selectores de las pantallas, en el orden en que los lista tokens.css.
PANTALLAS = ['.pantalla', '.grafico', '.tabla-iteraciones']

# Colores que son solo del papel: la pantalla no tiene campos ni filetes.
SOLO_DEL_PAPEL = {'--color-campo', '--color-filete'}


def bloque_de_pantallas(texto):
    """Propiedades personalizadas del bloque de las pantallas."""
    selector = ',\n'.join(PANTALLAS)
    return bloque(texto, selector)


def temas():
    """Diccionarios del papel y de la pantalla (el papel con lo que la
    pantalla vuelve a definir, como lo ve un elemento de adentro)."""
    texto = leer_css()
    papel = bloque(texto, ':root')
    pantalla = dict(papel)
    pantalla.update(bloque_de_pantallas(texto))
    return papel, pantalla


def luminancia(color):
    """Luminancia relativa de WCAG 2.2 de un color #rrggbb."""
    canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lineales = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * lineales[0] + 0.7152 * lineales[1] + 0.0722 * lineales[2]


def contraste(a, b):
    """Relación de contraste (L1 + 0,05)/(L2 + 0,05), con L1 la mayor."""
    la, lb = sorted([luminancia(a), luminancia(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_tabla_de_contrastes_sobre_blanco():
    """La fórmula reproduce una tabla de contraste de referencia."""
    tabla = {'#f0e442': 1.32, '#e69f00': 2.25, '#56b4e9': 2.31, '#cc79a7': 3.06,
             '#009e73': 3.42, '#d55e00': 3.87, '#0072b2': 5.19}
    for color, esperado in tabla.items():
        assert abs(contraste(color, '#ffffff') - esperado) < 0.005, color
    assert abs(contraste('#0072b2', '#121212') - 3.61) < 0.005


@pytest.mark.parametrize('indice', [0, 1])
def test_contrastes_del_tema(indice):
    """Texto a 4,5:1; foco y bordes a 3:1; en la pantalla, ejes y líneas a
    3:1 y rellenos con borde."""
    tema = temas()[indice]
    fondos = [tema['--color-fondo'], tema['--color-superficie']]
    if indice == 0:
        # En el papel, el texto de los campos va sobre su propio fondo.
        fondos.append(tema['--color-campo'])
    for fondo in fondos:
        for nombre in ['--color-texto', '--color-texto-suave', '--color-enlace',
                       '--color-error', '--color-exito']:
            assert contraste(tema[nombre], fondo) >= 4.5, (indice, nombre, fondo)
        for nombre in ['--color-foco', '--color-borde']:
            assert contraste(tema[nombre], fondo) >= 3.0, (indice, nombre, fondo)
    if indice == 0:
        return
    # Los gráficos se dibujan en la pantalla, sobre su --color-fondo.
    fondo = tema['--color-fondo']
    for nombre in ['--grafico-eje', '--grafico-borde-relleno']:
        assert contraste(tema[nombre], fondo) >= 3.0, (indice, nombre)
    for n in range(1, 9):
        uso = tema['--serie-%d-uso' % n].strip()
        assert uso in ('linea', 'relleno')
        if uso == 'linea':
            assert contraste(tema['--serie-%d' % n], fondo) >= 3.0, (indice, n)


def test_la_pantalla_redefine_los_colores():
    """Todo color del papel (salvo los que son solo del papel) vuelve a
    definirse en la pantalla: así nada de adentro queda con un valor
    pensado para el papel."""
    texto = leer_css()
    papel = bloque(texto, ':root')
    pantalla = bloque_de_pantallas(texto)
    colores = {nombre for nombre in papel
               if nombre.startswith(('--color-', '--serie-', '--grafico-'))}
    assert colores - SOLO_DEL_PAPEL <= set(pantalla), colores - SOLO_DEL_PAPEL - set(pantalla)
    assert not SOLO_DEL_PAPEL & set(pantalla)


def test_sin_tema_del_sistema_y_colores_forzados_en_las_pantallas():
    """La página es siempre papel (ni prefers-color-scheme ni data-tema), y
    el bloque de colores forzados alcanza también a las pantallas."""
    texto = leer_css()
    assert 'prefers-color-scheme' not in texto
    assert 'data-tema' not in texto
    forzados = texto[texto.index('@media (forced-colors: active)'):]
    selector = ',\n  '.join([':root'] + PANTALLAS)
    assert forzados.index(selector + ' {') < forzados.index('}')


def test_cada_clase_de_color_tiene_su_regla():
    """Cada clase de color de los gráficos (CLASES de py/ui/vista.py) tiene
    su regla con trazo en css/unidades.css, y cada serie que se usa como
    clase sirve de línea en la pantalla, donde se dibujan los gráficos (por
    ejemplo, serie-8: en el papel es solo relleno)."""
    from ui import vista
    with open(os.path.join(RAIZ, 'css', 'unidades.css'), encoding='utf-8') as archivo:
        unidades = re.sub(r'/\*.*?\*/', '', archivo.read(), flags=re.S)
    pantalla = temas()[1]
    for clase in vista.CLASES:
        assert re.search(r'(?m)^\.' + re.escape(clase) + r'\s*\{[^}]*\bstroke\s*:', unidades), clase
        serie = re.fullmatch(r'serie-(\d+)', clase)
        if serie is not None:
            assert pantalla['--serie-' + serie.group(1) + '-uso'].strip() == 'linea', clase
