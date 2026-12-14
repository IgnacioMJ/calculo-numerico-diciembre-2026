# test_grafico.py — Los gráficos de línea: ui/grafico.py,
# numeros.texto_decimal y numeros.exponente_decimal, y los gráficos que
# devuelve la operación simular_carga.
#
# Qué verifica:
#   - texto_decimal da el valor exacto (lo lee Decimal), sin ".0" en los
#     enteros y, en los demás, el mismo texto que repr de CPython;
#   - exponente_decimal da el q exacto con 10**q <= v < 10**(q+1);
#   - las marcas de un eje: valores k·m·10^e con m de 1, 2 o 5, a lo sumo el
#     máximo, encierran los datos, el paso es el más chico que cumple y los
#     rótulos son los valores exactos; también con datos iguales, con
#     extremos cerca del mayor double y con subnormales;
#   - las coordenadas están en [0, 1] (también en los extremos) y coinciden
#     con la cuenta exacta, hecha acá con Fraction;
#   - los tramos se cortan en las celdas vacías y un punto suelto se repite;
#   - el resumen de una serie chica, palabra por palabra;
#   - simular_carga devuelve un gráfico por columna, que cumple el contrato.
# Lo esperado sale de Fraction y Decimal de CPython, no del módulo probado.

import asyncio
import random
from decimal import Decimal
from fractions import Fraction

import pytest

from motor import numeros
from ui import contrato, despachador, grafico, operaciones  # noqa: F401 (operaciones registra las operaciones)

MAYOR = 1.7976931348623157e308


# --- numeros.texto_decimal ---------------------------------------------------

@pytest.mark.parametrize('mantisa, exponente, esperado', [
    (0, 0, '0'), (0, -5, '0'), (500, 0, '500'), (5, 2, '500'), (5000, -1, '500'), (25, -2, '0.25'),
    (-15, -1, '-1.5'), (1, 20, '1e+20'), (15, -6, '1.5e-05'), (1, -4, '0.0001'), (123, -5, '0.00123'),
    (1, 15, '1000000000000000'), (1, 16, '1e+16'), (-2, -400, '-2e-400'), (10001, -1, '1000.1'),
])
def test_texto_decimal_casos(mantisa, exponente, esperado):
    assert numeros.texto_decimal(mantisa, exponente) == esperado


def test_texto_decimal_al_azar():
    """Exacto siempre; sin ".0" en los enteros; repr en los demás (con
    hasta 15 cifras, repr del double más cercano da el mismo decimal)."""
    azar = random.Random(20261209)
    for _ in range(20000):
        mantisa = azar.randrange(-10 ** 15 + 1, 10 ** 15)
        exponente = azar.randrange(-30, 31)
        texto = numeros.texto_decimal(mantisa, exponente)
        assert Decimal(texto) == Decimal(mantisa).scaleb(exponente)
        doble = float(Fraction(mantisa) * Fraction(10) ** exponente)
        esperado = repr(doble)
        if esperado.endswith('.0'):
            esperado = esperado[:-2]
        assert texto == esperado, (mantisa, exponente)


# --- numeros.exponente_decimal -------------------------------------------------

def test_exponente_decimal():
    azar = random.Random(7)
    casos = [(1, 1), (10, 1), (99, 10), (1, 10), (1, 1000), (10 ** 300, 1), (10 ** 300 - 1, 1)]
    for _ in range(5000):
        casos.append((azar.randrange(1, 10 ** azar.randrange(1, 40)), azar.randrange(1, 10 ** azar.randrange(1, 40))))
    for numerador, denominador in casos:
        q = numeros.exponente_decimal((numerador, denominador))
        valor = Fraction(numerador, denominador)
        assert Fraction(10) ** q <= valor < Fraction(10) ** (q + 1)
    with pytest.raises(numeros.ErrorDeUso):
        numeros.exponente_decimal((0, 1))


# --- Marcas de un eje -----------------------------------------------------------

def controlar_eje(minimo, maximo, maximo_marcas):
    """Controla las propiedades del eje de [minimo, maximo] y lo devuelve."""
    eje = grafico.eje(minimo, maximo, maximo_marcas)
    assert 2 <= len(eje.marcas) <= maximo_marcas
    assert eje.desde <= minimo and maximo <= eje.hasta
    exactos = [Decimal(r) for r in eje.rotulos]
    # Cada rótulo es el valor exacto de su marca, y su double es la marca.
    for exacto, marca in zip(exactos, eje.marcas):
        assert float(exacto) == marca
    # Igual de espaciadas, con un paso m·10^e (m de 1, 2 o 5).
    pasos = {exactos[i + 1] - exactos[i] for i in range(len(exactos) - 1)}
    assert len(pasos) == 1
    paso = pasos.pop()
    assert paso.normalize().as_tuple().digits in ((1,), (2,), (5,))
    # Los extremos son la primera y la última marca (si son finitas).
    assert eje.desde == eje.marcas[0] and eje.hasta == eje.marcas[-1]
    # El paso es el más chico que cumple: con el candidato anterior caben
    # más marcas (o no alcanza el ancho).
    signo, cifras, exponente = paso.normalize().as_tuple()
    anterior = {1: Decimal(5).scaleb(exponente - 1), 2: Decimal(1).scaleb(exponente),
                5: Decimal(2).scaleb(exponente)}[cifras[0]]
    lo, hi = Fraction(minimo), Fraction(maximo)
    if lo == hi:
        return eje
    f_anterior = Fraction(anterior)
    cantidad = -((-hi) // f_anterior) - (lo // f_anterior) + 1
    assert cantidad > maximo_marcas or (hi - lo) / f_anterior > maximo_marcas - 1
    return eje


@pytest.mark.parametrize('minimo, maximo', [
    (0.0, 1435.0), (51.777, 147.334), (0.1, 0.3), (-3.5, 2.25), (1e-300, 3e-300), (-1e20, 5e19),
    (1000.1, 1000.5), (0.0, 74824.3), (-0.0, 0.0), (2.0 ** 52, 2.0 ** 52 + 6),
])
def test_eje_casos(minimo, maximo):
    for maximo_marcas in (4, 5, 6, 7):
        controlar_eje(minimo, maximo, maximo_marcas)


def test_eje_al_azar():
    azar = random.Random(42)
    for _ in range(3000):
        escala = 10.0 ** azar.randrange(-20, 21)
        a = azar.uniform(-1000, 1000) * escala
        b = a + azar.uniform(0, 1000) * escala * azar.choice([1e-6, 1e-3, 1, 1])
        controlar_eje(a, b, azar.choice([5, 7]))


def test_eje_con_datos_iguales():
    # De −1 a 1: el paso más chico con a lo sumo 7 marcas es 0,5 (2/6 ≈ 0,33).
    assert grafico.eje(0.0, 0.0, 7).rotulos == ['-1', '-0.5', '0', '0.5', '1']
    assert grafico.eje(100.0, 100.0, 7).rotulos == ['0', '50', '100', '150', '200']
    eje = grafico.eje(-0.25, -0.25, 7)
    assert eje.desde < -0.25 < eje.hasta


def test_eje_en_los_extremos_de_los_doubles():
    """Las marcas que no son doubles finitos no se dibujan y el eje termina
    en el dato; las coordenadas siguen en [0, 1]."""
    for minimo, maximo in [(-MAYOR, MAYOR), (0.0, MAYOR), (-MAYOR, -MAYOR), (MAYOR, MAYOR), (5e-324, 5e-324),
                           (0.0, 5e-324)]:
        eje = grafico.eje(minimo, maximo, 7)
        assert eje.desde <= minimo and maximo <= eje.hasta
        for valor in (minimo, maximo, *eje.marcas):
            for f in (grafico.fraccion(valor, eje), grafico.fraccion_invertida(valor, eje)):
                assert 0.0 <= f <= 1.0


# --- Coordenadas y tramos --------------------------------------------------------

def test_coordenadas_exactas_y_en_rango():
    azar = random.Random(3)
    xs = [i * 5.0 for i in range(500)]
    ys = [azar.gauss(100, 30) if azar.random() > 0.05 else None for _ in xs]
    geometria, _ = grafico.grafico_de_serie(xs, ('t', 'min'), ys, ('valor', ''), ',')
    eje_x = grafico.eje(min(xs), max(xs), grafico.MAXIMO_MARCAS_X)
    con_valor = [y for y in ys if y is not None]
    eje_y = grafico.eje(min(con_valor), max(con_valor), grafico.MAXIMO_MARCAS_Y)
    puntos = [(xs[i], ys[i]) for i in range(len(xs)) if ys[i] is not None]
    planos = [v for tramo in geometria['segmentos'] for v in tramo]
    # Sin puntos sueltos (repetidos), cada par es un punto, en orden.
    pares = [(planos[i], planos[i + 1]) for i in range(0, len(planos), 2)]
    sin_repetidos = []
    for tramo in geometria['segmentos']:
        pares_tramo = [(tramo[i], tramo[i + 1]) for i in range(0, len(tramo), 2)]
        sin_repetidos.extend(pares_tramo[:1] if len(tramo) == 4 and pares_tramo[0] == pares_tramo[1] else pares_tramo)
    assert len(sin_repetidos) == len(puntos)
    for (fx, fy), (x, y) in zip(sin_repetidos, puntos):
        assert 0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0
        exacto_x = (Fraction(x) - Fraction(eje_x.desde)) / (Fraction(eje_x.hasta) - Fraction(eje_x.desde))
        exacto_y = (Fraction(eje_y.hasta) - Fraction(y)) / (Fraction(eje_y.hasta) - Fraction(eje_y.desde))
        assert abs(Fraction(fx) - exacto_x) < Fraction(1, 10 ** 14)
        assert abs(Fraction(fy) - exacto_y) < Fraction(1, 10 ** 14)
    assert all(0.0 <= v <= 1.0 for v in planos + geometria['marcas_x'] + geometria['marcas_y'])
    assert len(pares) >= len(puntos)


def test_tramos_y_punto_suelto():
    xs = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    ys = [1.0, 2.0, None, 3.0, None, None]
    geometria, textos = grafico.grafico_de_serie(xs, ('t', 's'), ys, ('v', ''), '.')
    assert len(geometria['segmentos']) == 2
    assert len(geometria['segmentos'][0]) == 4
    # El punto suelto (t = 3) va repetido: un tramo de largo 0.
    suelto = geometria['segmentos'][1]
    assert len(suelto) == 4 and suelto[:2] == suelto[2:]


def test_resumen_y_rotulos_de_una_serie_chica():
    geometria, textos = grafico.grafico_de_serie([0.0, 5.0, 10.0], ('t', 'min'), [1.0, None, 3.5],
                                                 ('valor', 'req/s'), ',')
    assert textos['titulo'] == 'valor (req/s) según t (min)'
    assert textos['resumen'] == ('3 puntos, con «t» de 0 a 10 min. «valor» va de 1 a 3,5 req/s. '
                                 '1 celda vacía (la línea se corta).')
    assert textos['eje_x']['rotulos'] == ['0', '5', '10']
    assert textos['eje_x']['posiciones'] == ['0.0%', '50.0%', '100.0%']
    assert textos['eje_y']['rotulos'] == ['1', '1,5', '2', '2,5', '3', '3,5']
    # El eje vertical crece hacia abajo en SVG: la marca más alta, arriba.
    assert textos['eje_y']['posiciones'][0] == '100.0%' and textos['eje_y']['posiciones'][-1] == '0.0%'
    assert geometria['marcas_y'][0] == 1.0 and geometria['marcas_y'][-1] == 0.0


def test_resumen_redondeado_y_todo_vacio():
    _, textos = grafico.grafico_de_serie([0.0, 1.0], ('t', ''), [0.1 + 0.2, 1.0 / 3.0], ('y', ''), '.')
    assert textos['resumen'] == ('2 puntos, con «t» de 0 a 1. «y» va de 0.3 a 0.333333. Ninguna celda vacía. '
                                 'Números redondeados a 6 cifras; la tabla tiene todas.')
    geometria, textos = grafico.grafico_de_serie([0.0, 1.0], ('t', ''), [None, None], ('y', ''), '.')
    assert geometria['segmentos'] == [] and geometria['marcas_y'] == []
    assert textos['eje_y']['rotulos'] == []
    assert textos['resumen'] == '2 puntos, con «t» de 0 a 1. Todas las celdas de «y» están vacías.'


# --- simular_carga ---------------------------------------------------------------

def test_simular_carga_devuelve_los_graficos():
    operacion = despachador.OPERACIONES['simular_carga']
    pedido = {'separador': ',', 'parametros': {
        'puntos': '288', 't0': '0', 'paso': '5', 'unidad_t': 'min', 'unidad': 'req/s', 'base': '100',
        'tendencia': 'ninguna', 'pendiente': '0', 'tasa': '0', 'amplitud': '40', 'fase': '360', 'desvio': '5',
        'semilla': '42', 'estacionalidad': True, 'ruido': True, 'contador': True, 'picos': [],
        'huecos': [{'desde': '100', 'hasta': '120'}], 'reinicios': ['700']}}
    objeto = asyncio.run(operacion.calcular(pedido, despachador.cesion_sin_ceder('prueba')))
    salida = operacion.presentar(objeto, pedido)
    assert contrato.revisar_valores(salida, True) is None
    # Un gráfico por columna (valor y contador), en el mismo orden.
    assert [g['titulo'] for g in salida['graficos']] == ['valor (req/s) según t (min)', 'contador según t (min)']
    assert len(salida['geometria']['graficos']) == 2
    for geometria in salida['geometria']['graficos']:
        # El hueco de t = 100 a 120 corta la línea en dos tramos.
        assert len(geometria['segmentos']) == 2
        assert sum(len(t) for t in geometria['segmentos']) == 2 * (288 - 5)
    # La vista previa: los mismos gráficos, sin las columnas.
    vista = operacion.presentar(objeto, dict(pedido, vista_previa=True))
    assert vista['columnas'] == [] and vista['graficos'] == salida['graficos']
    assert vista['geometria'] == salida['geometria']
    # Con un parámetro mal escrito no hay serie ni gráficos.
    pedido['parametros']['paso'] = '0'
    objeto = asyncio.run(operacion.calcular(pedido, despachador.cesion_sin_ceder('prueba')))
    salida = operacion.presentar(objeto, pedido)
    assert salida['graficos'] == [] and salida['geometria'] == {'graficos': []}
