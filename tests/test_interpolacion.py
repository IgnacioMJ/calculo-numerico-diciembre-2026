# test_interpolacion.py — Pruebas de motor/interpolacion.py (Unidad 4:
# Lagrange, Newton con diferencias divididas y mínimos cuadrados).
#
# Qué verifica:
#   - contra las planillas (tests/referencias/): la hoja Lagrange y las
#     hojas Ejemplo 1 y Ejemplo 2 de "excel diferencias divididas", y las
#     hojas Lagrange y diferencias divididas del TP5, bit a bit donde las
#     operaciones son las mismas;
#   - contra referencias privadas (privado/referencias/, que git ignora; se
#     omiten si no están): la planilla privada A, hojas 6 y 7 (grado 4 como
#     interpolación y grados 1 a 3 con numpy.polyfit), y la
#     planilla privada C, hoja 5 (interpolación). Sus datos se leen del JSON
#     en cada corrida y no se copian acá;
#   - contra implementaciones independientes: la misma fórmula con
#     fracciones exactas (Fraction) y numpy.polyfit (si NumPy está
#     instalado; si no, esas pruebas se omiten);
#   - los resultados del problema de la unidad;
#   - los casos que tienen que fallar, con el motivo correcto.
# Valores esperados: las celdas citadas, Fraction y NumPy.

import json
import math
import os
import re
import struct
from fractions import Fraction

import pytest

from motor import datos
from motor import interpolacion as ip
from motor import resultado as r
from motor.ieee754 import ErrorDeUso

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCIAS = os.path.join(RAIZ, 'tests', 'referencias')

# Unidad de redondeo de doble precisión, u = 2⁻⁵³.
U = 2.0 ** -53


# ---------------------------------------------------------------------------
# Ayudas
# ---------------------------------------------------------------------------

def correr(generador):
    """Recorre un método del motor (un generador) y devuelve su resultado,
    controlando que cada paso sea un par de enteros (hechos, total) con
    hechos creciente y a lo sumo total."""
    anterior = 0
    while True:
        try:
            hechos, total = next(generador)
        except StopIteration as fin:
            return fin.value
        assert isinstance(hechos, int) and isinstance(total, int)
        assert anterior <= hechos <= total
        anterior = hechos


def celdas(ruta, hoja):
    """Celdas numéricas de una hoja de un JSON de referencias: ref → float
    (los bits se guardan en hexadecimal)."""
    with open(ruta, encoding='utf-8') as archivo:
        contenido = json.load(archivo)
    for h in contenido['hojas']:
        if h['nombre'] == hoja:
            valores = {}
            for fila in h['filas']:
                for celda in fila['celdas'].values():
                    if celda['tipo'] == 'numero':
                        valores[celda['ref']] = struct.unpack('>d', bytes.fromhex(celda['bits']))[0]
            return valores
    raise KeyError(hoja)


def carpeta_privada():
    """privado/referencias/ del repositorio o, en una copia de trabajo de
    git (worktree), la del repositorio principal, al que apunta el archivo
    .git. None si no está (en la CI no existe)."""
    candidatas = [os.path.join(RAIZ, 'privado', 'referencias')]
    archivo_git = os.path.join(RAIZ, '.git')
    if os.path.isfile(archivo_git):
        with open(archivo_git, encoding='utf-8') as archivo:
            linea = archivo.read().strip()
        if linea.startswith('gitdir:'):
            # gitdir: <principal>/.git/worktrees/<nombre>
            gitdir = linea[len('gitdir:'):].strip()
            principal = os.path.dirname(os.path.dirname(os.path.dirname(gitdir)))
            candidatas.append(os.path.join(principal, 'privado', 'referencias'))
    for carpeta in candidatas:
        if os.path.isdir(carpeta):
            return carpeta
    return None


def privada(nombre):
    """Ruta de una referencia privada, o pytest.skip si no está."""
    carpeta = carpeta_privada()
    if carpeta is None or not os.path.isfile(os.path.join(carpeta, nombre)):
        pytest.skip('sin privado/referencias/' + nombre + ' (CI)')
    return os.path.join(carpeta, nombre)


def lagrange_exacto(xs, ys, x):
    """P(x) de Lagrange con fracciones exactas, a partir de los doubles."""
    total = Fraction(0)
    for i in range(len(xs)):
        termino = Fraction(ys[i])
        for j in range(len(xs)):
            if j != i:
                termino *= (Fraction(x) - Fraction(xs[j])) / (Fraction(xs[i]) - Fraction(xs[j]))
        total += termino
    return total


def diferencias_exactas(xs, ys):
    """Tabla de diferencias divididas con fracciones: d[i][k] = f[xᵢ…xᵢ₊ₖ]."""
    n = len(xs)
    d = [[Fraction(y)] for y in ys]
    for k in range(1, n):
        for i in range(n - k):
            d[i].append((d[i + 1][k - 1] - d[i][k - 1]) / (Fraction(xs[i + k]) - Fraction(xs[i])))
    return d


def desarrollo_exacto(xs, ys):
    """Coeficientes exactos (de menor a mayor grado) del polinomio
    interpolante, desarrollando la forma de Newton con fracciones."""
    a = diferencias_exactas(xs, ys)[0]
    q = [a[-1]]
    for k in range(len(a) - 2, -1, -1):
        c = Fraction(xs[k])
        nuevo = [Fraction(0)] * (len(q) + 1)
        for j in range(len(q)):
            nuevo[j + 1] += q[j]
            nuevo[j] -= c * q[j]
        nuevo[0] += a[k]
        q = nuevo
    return q


def normales_exactas(xs, ys, n):
    """Solución exacta de las ecuaciones normales de grado n con los
    doubles dados (Fraction y eliminación de Gauss)."""
    fx = [Fraction(x) for x in xs]
    fy = [Fraction(y) for y in ys]
    a = [[sum(x ** (j + k) for x in fx) for k in range(n + 1)] for j in range(n + 1)]
    b = [sum(y * x ** j for x, y in zip(fx, fy)) for j in range(n + 1)]
    m = [a[i] + [b[i]] for i in range(n + 1)]
    for k in range(n + 1):
        p = next(i for i in range(k, n + 1) if m[i][k] != 0)
        m[k], m[p] = m[p], m[k]
        for i in range(k + 1, n + 1):
            f = m[i][k] / m[k][k]
            for j in range(k, n + 2):
                m[i][j] -= f * m[k][j]
    c = [Fraction(0)] * (n + 1)
    for i in range(n, -1, -1):
        c[i] = (m[i][n + 1] - sum(m[i][j] * c[j] for j in range(i + 1, n + 1))) / m[i][i]
    return c


def cerca(valor, exacto, rtol, escala=None):
    """|valor − exacto| ≤ rtol·escala (por defecto, escala = |exacto|), en
    forma exacta con Fraction."""
    escala = abs(Fraction(exacto)) if escala is None else abs(Fraction(escala))
    return abs(Fraction(valor) - Fraction(exacto)) <= Fraction(rtol) * escala


def codigos(problemas):
    """Códigos de una lista de Problemas."""
    return [p.codigo for p in problemas]


# Datos de la diapositiva y de la hoja "Minimos Cuadrados" de "excel
# diferencias divididas" (B3:C12), que son los mismos.
X_DIAPOSITIVA = [float(k) for k in range(1, 11)]
Y_DIAPOSITIVA = [1.3, 3.5, 4.2, 5.0, 7.0, 8.8, 10.1, 12.5, 13.0, 15.6]


# ---------------------------------------------------------------------------
# Lagrange contra las planillas
# ---------------------------------------------------------------------------

def test_lagrange_ejemplo_de_la_diapositiva_bit_a_bit():
    """"excel diferencias divididas", hoja Lagrange, primer bloque: f = 1/x
    con x₀ = 2, x₁ = 2,5, x₂ = 4 y x = 3 (celda H1, no el rótulo).
    Lᵢ (D2:D4), f(xᵢ)·Lᵢ (E2:E4) y P(3) = 0,325 (H3) coinciden bit a bit:
    las operaciones son las mismas que las de las celdas."""
    c = celdas(os.path.join(REFERENCIAS, 'diferencias_divididas.json'), 'Lagrange')
    xs = [c['B2'], c['B3'], c['B4']]
    ys = [c['C2'], c['C3'], c['C4']]
    res = correr(ip.lagrange(xs, ys, c['H1']))
    assert res.motivo_corte.codigo == r.CALCULO_COMPLETO
    for i, fila in enumerate([2, 3, 4]):
        assert res.filas[i][6] == c['D' + str(fila)]
        assert res.filas[i][7] == c['E' + str(fila)]
    assert res.valor == c['H3'] == 0.325


def test_lagrange_tp5_ejercicio_1_bit_a_bit():
    """Misma hoja, segundo bloque (TP5, Ej. 1): f(x) = 3x·eˣ − 2eˣ con
    x₀ = 1, x₁ = 1,05, x₂ = 1,07 y x = 1,03 (H7). Los f(xᵢ) se toman de la
    planilla (C8:C10); Lᵢ (D8:D10), términos (E8:E10) y P (H9) bit a bit.
    D9 multiplica (x − x₂)·(x − x₀): con dos factores el orden no cambia
    nada."""
    c = celdas(os.path.join(REFERENCIAS, 'diferencias_divididas.json'), 'Lagrange')
    xs = [c['B8'], c['B9'], c['B10']]
    ys = [c['C8'], c['C9'], c['C10']]
    res = correr(ip.lagrange(xs, ys, c['H7']))
    for i, fila in enumerate([8, 9, 10]):
        assert res.filas[i][6] == c['D' + str(fila)]
        assert res.filas[i][7] == c['E' + str(fila)]
    assert res.valor == c['H9']


def test_lagrange_hoja_del_tp5_denominadores_y_coeficientes():
    """"tp n° 5", hoja Lagrange: nodos B5:E5 y valores B6:E6. Los
    denominadores Π(xᵢ − xⱼ) (A12, E12, H12, L12) y los cocientes
    f(xᵢ)/Π(xᵢ − xⱼ) (B15:B18, "a_0 … a_3") coinciden bit a bit. La hoja no
    evalúa en ningún x: se usa x = 4."""
    c = celdas(os.path.join(REFERENCIAS, 'tp5.json'), 'Lagrange')
    xs = [c['B5'], c['C5'], c['D5'], c['E5']]
    ys = [c['B6'], c['C6'], c['D6'], c['E6']]
    res = correr(ip.lagrange(xs, ys, 4.0))
    assert [fila[4] for fila in res.filas] == [c['A12'], c['E12'], c['H12'], c['L12']]
    assert [fila[5] for fila in res.filas] == [c['B15'], c['B16'], c['B17'], c['B18']]


# ---------------------------------------------------------------------------
# Lagrange contra fracciones y sus propiedades
# ---------------------------------------------------------------------------

# Conjuntos de nodos para las pruebas con fracciones: los de la diapositiva,
# los del TP5 (Ej. 2 a y b) y nodos desordenados y negativos.
CONJUNTOS = [
    ([2.0, 2.5, 4.0], [0.5, 0.4, 0.25], 3.0),
    ([2.0, 2.5, 4.0, 5.0], [0.5, 0.4, 0.25, 0.2], 3.0),
    ([8.1, 8.3, 8.6, 8.7], [16.9441, 17.56492, 18.50515, 18.82091], 8.4),
    ([-0.75, -0.5, -0.25, 0.0], [-0.0718125, -0.02475, 0.33499375, 1.101], -1.0 / 3.0),
    ([3.0, -1.0, 7.5, 0.25, 2.0], [1.5, -2.0, 4.25, 0.0, 3.0], 1.1),
]


@pytest.mark.parametrize('xs, ys, x', CONJUNTOS)
def test_lagrange_y_newton_contra_fracciones(xs, ys, x):
    """P(x) de Lagrange y de Newton contra Lagrange con fracciones. Cota:
    4·(2n + 2)·u·Σ|f(xᵢ)·Lᵢ(x)| (cada término lleva unos 2n redondeos y la
    suma n más; el factor 4 deja margen)."""
    exacto = lagrange_exacto(xs, ys, x)
    n = len(xs)
    escala = sum(abs(Fraction(ys[i]) * _l_exacto(xs, i, x)) for i in range(n))
    rtol = 4 * (2 * n + 2) * U
    for metodo in (ip.lagrange, ip.newton):
        res = correr(metodo(xs, ys, x))
        assert res.motivo_corte.codigo == r.CALCULO_COMPLETO
        assert cerca(res.valor, exacto, rtol, escala)


def _l_exacto(xs, i, x):
    """Lᵢ(x) exacto (para la escala de la cota)."""
    valor = Fraction(1)
    for j in range(len(xs)):
        if j != i:
            valor *= (Fraction(x) - Fraction(xs[j])) / (Fraction(xs[i]) - Fraction(xs[j]))
    return valor


@pytest.mark.parametrize('xs, ys, x', CONJUNTOS)
def test_polinomio_desarrollado_contra_fracciones(xs, ys, x):
    """El polinomio desarrollado es el mismo (bit a bit) en Lagrange y en
    Newton, y su error contra el desarrollo exacto no pasa la cota que
    informa el motor: Σₖ|ĉₖ − cₖ|·Rᵏ ≤ cota·máx|yᵢ|, con R = máx|xᵢ|. Así
    se prueba la cota misma (con los nodos 8,1 a 8,7 la cancelación se come
    unas 5 cifras, y la cota lo ve)."""
    exactos = desarrollo_exacto(xs, ys)
    lagrange = correr(ip.lagrange(xs, ys, x))
    newton = correr(ip.newton(xs, ys, x))
    assert newton.coeficientes == lagrange.coeficientes
    assert len(lagrange.coeficientes) == len(xs)
    cota = lagrange.verificaciones['cota_desarrollo']
    assert cota <= ip.UMBRAL_POCAS_CIFRAS
    radio = max(abs(Fraction(v)) for v in xs)
    error = sum(abs(Fraction(v) - e) * radio ** k for k, (v, e) in enumerate(zip(lagrange.coeficientes, exactos)))
    assert error <= Fraction(cota) * max(abs(Fraction(y)) for y in ys)


def test_desarrollo_con_nodos_lejos_del_origen():
    """Con nodos en segundos Unix (1,7·10⁹ + 900k), el desarrollo en
    potencias de t no tiene ninguna cifra confiable: no se muestra
    ("coeficientes en las unidades originales no representables", con la
    cota), pero P(x) sí se calcula, con la tabla de cada método."""
    xs = [1.7e9 + 900.0 * k for k in range(4)]
    ys = [38.0, 46.0, 71.0, 74.0]
    for metodo in (ip.lagrange, ip.newton):
        res = correr(metodo(xs, ys, 1.7e9 + 1350.0))
        assert res.motivo_corte.codigo == r.CALCULO_COMPLETO
        assert res.coeficientes is None
        assert codigos(res.no_calculable) == [r.SIN_COEFICIENTES_ORIGINALES]
        assert res.no_calculable[0].datos['cota'] > ip.UMBRAL_POCAS_CIFRAS
        assert cerca(res.valor, lagrange_exacto(xs, ys, 1.7e9 + 1350.0), 1e-12)


def test_polinomio_de_la_diapositiva():
    """Con f = 1/x en 2; 2,5 y 4, P(x) = 0,05x² − 0,425x + 1,15 (es el
    resultado exacto: la tabla de diferencias divididas da a₀ = 0,5,
    a₁ = −0,2 y a₂ = 0,05)."""
    res = correr(ip.lagrange([2.0, 2.5, 4.0], [0.5, 0.4, 0.25], 3.0))
    for valor, esperado in zip(res.coeficientes, ['1.15', '-0.425', '0.05']):
        assert cerca(valor, Fraction(esperado), 1e-14)


def test_lagrange_pasa_por_los_nodos_exactamente():
    """En x = xᵢ, el numerador y el denominador de Lᵢ son el mismo producto
    (Lᵢ = 1) y los demás numeradores tienen un factor 0: P(xᵢ) = f(xᵢ) bit
    a bit. La suma de los Lᵢ da 1."""
    xs, ys, _ = CONJUNTOS[4]
    for i in range(len(xs)):
        res = correr(ip.lagrange(xs, ys, xs[i]))
        assert res.valor == ys[i]
        assert res.verificaciones['suma_L'] == 1.0


def test_suma_de_los_L_cerca_de_1():
    """Σ Lᵢ(x) = 1 en forma exacta; en doble, a pocas ulp (la verificación
    de la planilla privada C)."""
    for xs, ys, x in CONJUNTOS:
        res = correr(ip.lagrange(xs, ys, x))
        assert abs(res.verificaciones['suma_L'] - 1.0) <= 64 * U


def test_evaluar_lagrange_igual_a_la_tabla():
    """evaluar_lagrange hace las mismas operaciones que la tabla: el mismo
    valor bit a bit (la curva del gráfico pasa por el resultado)."""
    for xs, ys, x in CONJUNTOS:
        res = correr(ip.lagrange(xs, ys, x))
        assert ip.evaluar_lagrange(xs, ys, x) == res.valor


# ---------------------------------------------------------------------------
# Newton contra las planillas
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('hoja, filas, columnas', [
    ('Ejemplo 1', [3, 4, 5], ['J', 'K', 'L']),
    ('Ejemplo 2', [3, 4, 5, 6], ['J', 'K', 'L', 'M']),
])
def test_newton_ejemplos_bit_a_bit(hoja, filas, columnas):
    """"excel diferencias divididas", hojas Ejemplo 1 y 2 (las tablas de la
    diapositiva, f = 1/x): toda la tabla de diferencias divididas coincide
    bit a bit (K3 = (J4 − J3)/(I4 − I3), la misma cuenta). La primera fila
    son los coeficientes."""
    c = celdas(os.path.join(REFERENCIAS, 'diferencias_divididas.json'), hoja)
    xs = [c['I' + str(f)] for f in filas]
    ys = [c['J' + str(f)] for f in filas]
    res = correr(ip.newton(xs, ys, 3.0))
    n = len(xs)
    for i in range(n):
        for k in range(n - i):
            assert res.filas[i][2 + k] == c[columnas[k] + str(filas[i])]
        # El triángulo de abajo queda vacío.
        for k in range(n - i, n):
            assert res.filas[i][2 + k] is None
    assert res.coeficientes_newton == [c[columnas[k] + str(filas[0])] for k in range(n)]


def test_newton_tp5_tabla_bit_a_bit_y_valor_correcto():
    """"tp n° 5", hoja diferencias divididas: x = 0 … 3 (F2:F5) y
    f = 1; 2,71828; 7,38906; 20,08554 (B9:B12). La tabla (C9:E9, C10:D10,
    C11) coincide bit a bit. P(1,5) con la primera fila es 4,3675325: se
    compara con el valor exacto desde los datos decimales.
    C15 no se compara: evalúa mal el polinomio (está excluida en el JSON)."""
    c = celdas(os.path.join(REFERENCIAS, 'tp5.json'), 'diferencias divididas')
    xs = [c['F2'], c['F3'], c['F4'], c['F5']]
    ys = [c['B9'], c['B10'], c['B11'], c['B12']]
    res = correr(ip.newton(xs, ys, c['B16']))
    assert res.coeficientes_newton == [c['B9'], c['C9'], c['D9'], c['E9']]
    assert res.filas[1][3:5] == [c['C10'], c['D10']]
    assert res.filas[2][3] == c['C11']
    # El polinomio con los datos decimales, en forma exacta, da 4,3675325.
    decimales = [Fraction(1), Fraction('2.71828'), Fraction('7.38906'), Fraction('20.08554')]
    assert lagrange_exacto([0, 1, 2, 3], decimales, Fraction(3, 2)) == Fraction('4.3675325')
    assert cerca(res.valor, Fraction('4.3675325'), 1e-15)
    # C15 está marcada como excluida en el JSON, y su 10,81… no es P(1,5).
    with open(os.path.join(REFERENCIAS, 'tp5.json'), encoding='utf-8') as archivo:
        hojas = json.load(archivo)['hojas']
    excluidas = [e['rango'] for h in hojas if h['nombre'] == 'diferencias divididas' for e in h['excluidas']]
    assert excluidas == ['C15']
    assert abs(res.valor - c['C15']) > 6.0


def test_newton_agregar_un_nodo_reusa_la_tabla():
    """Diapositiva: con x₃ = 5 la tabla suma una diagonal y P₃(3) = P₂(3) +
    a₃·(3 − 2)(3 − 2,5)(3 − 4). La suma parcial P₂ de la corrida con 4
    nodos es bit a bit el resultado con 3 nodos (los primeros coeficientes
    no cambian), y P₃(3) = 0,33 (exacto: 0,325 + 0,005)."""
    con_tres = correr(ip.newton([2.0, 2.5, 4.0], [0.5, 0.4, 0.25], 3.0))
    con_cuatro = correr(ip.newton([2.0, 2.5, 4.0, 5.0], [0.5, 0.4, 0.25, 0.2], 3.0))
    terminos = con_cuatro.tablas[0]
    assert terminos.columnas == ip.COLUMNAS_TERMINOS
    assert terminos.filas[2][4] == con_tres.valor
    assert con_cuatro.coeficientes_newton[:3] == con_tres.coeficientes_newton
    assert cerca(con_cuatro.valor, Fraction('0.33'), 1e-15)


def test_newton_pasa_por_los_nodos_y_forma_anidada():
    """El polinomio de Newton pasa por los nodos (a pocas ulp), y
    evaluar_newton (forma anidada) da lo mismo que la tabla de términos."""
    for xs, ys, x in CONJUNTOS:
        res = correr(ip.newton(xs, ys, x))
        anidada = ip.evaluar_newton(xs, res.coeficientes_newton, x)
        assert abs(anidada - res.valor) <= 64 * U * max(1.0, abs(res.valor)) * len(xs)
        for i in range(len(xs)):
            en_nodo = correr(ip.newton(xs, ys, xs[i])).valor
            assert abs(en_nodo - ys[i]) <= 256 * U * max(abs(y) for y in ys)


def test_rotulos_de_la_tabla_de_newton():
    """Las columnas son i, xᵢ y f[xᵢ, …, xᵢ₊ₖ] por orden, como en la tabla
    de la diapositiva (la fila i lleva las diferencias que empiezan en xᵢ)."""
    xs, ys, x = CONJUNTOS[4]
    res = correr(ip.newton(xs, ys, x))
    assert res.columnas == ['i', 'xᵢ', 'f[xᵢ]', 'f[xᵢ, xᵢ₊₁]', 'f[xᵢ, xᵢ₊₁, xᵢ₊₂]', 'f[xᵢ, …, xᵢ₊₃]',
                            'f[xᵢ, …, xᵢ₊₄]']
    assert correr(ip.lagrange(xs, ys, x)).columnas == ip.COLUMNAS_LAGRANGE


# ---------------------------------------------------------------------------
# Referencias privadas (se omiten si no están)
# ---------------------------------------------------------------------------

def test_privada_c_hoja_5_newton_y_lagrange():
    """Planilla privada C, hoja 5 (interpolación): Newton con 3
    nodos (A16:A18, B16:B18) en x = K14: tabla C16, C17 y D16 bit a bit, y
    P(x) (B20) a pocas ulp (la planilla agrupa a₂·(x − x₀)·(x − x₁) de otra
    forma). Lagrange (G16:H18): L₀, L₁, L₂ (G20:G22) bit a bit, P (G24) y
    la verificación Σ Lᵢ = 1 (G23)."""
    c = celdas(privada('privada_c.json'), 'hoja 5')
    xs = [c['A16'], c['A17'], c['A18']]
    ys = [c['B16'], c['B17'], c['B18']]
    x = c['K14']
    newton = correr(ip.newton(xs, ys, x))
    assert newton.filas[0][3] == c['C16']
    assert newton.filas[1][3] == c['C17']
    assert newton.filas[0][4] == c['D16']
    assert abs(newton.valor - c['B20']) <= 4 * U * abs(c['B20'])
    lagrange = correr(ip.lagrange([c['G16'], c['G17'], c['G18']], [c['H16'], c['H17'], c['H18']], x))
    assert [fila[6] for fila in lagrange.filas] == [c['G20'], c['G21'], c['G22']]
    assert lagrange.valor == c['G24']
    assert lagrange.verificaciones['suma_L'] == c['G23']


def _privada_a_ajuste(problema):
    """Datos de la planilla privada A, problema 1 (hoja 6) o 2 (hoja 7):
    x en B2:F2 e y en B3:F3."""
    c = celdas(privada('privada_a.json'), 'hoja ' + str(5 + problema))
    return [c[col + '2'] for col in 'BCDEF'], [c[col + '3'] for col in 'BCDEF']


@pytest.mark.parametrize('problema, x', [(1, 1.1), (2, 0.22)])
def test_privada_a_ajuste_grado_4_es_la_interpolacion(problema, x):
    """Planilla privada A, hojas 6 y 7: con 5 datos, el ajuste de grado 4 de la planilla
    pasa por todos los puntos, así que se valida como interpolación.
    Lagrange y Newton contra Lagrange con fracciones en
    los puntos que pide el TP5, Ej. 5 (i = 1,1 y t = 0,22)."""
    xs, ys = _privada_a_ajuste(problema)
    exacto = lagrange_exacto(xs, ys, x)
    escala = max(abs(y) for y in ys)
    for metodo in (ip.lagrange, ip.newton):
        res = correr(metodo(xs, ys, x))
        assert cerca(res.valor, exacto, 1e-13, escala)


@pytest.mark.parametrize('problema', [1, 2])
@pytest.mark.parametrize('grado', [1, 2, 3])
def test_privada_a_ajuste_grados_1_a_3_contra_fracciones(problema, grado):
    """Planilla privada A, hojas 6 y 7: los ajustes de grado 1 a 3 contra la solución
    exacta de las ecuaciones normales (Fraction) y el error real informado
    igual al calculado acá."""
    xs, ys = _privada_a_ajuste(problema)
    res = correr(ip.minimos_cuadrados(xs, ys, ip.AJUSTE_POLINOMIAL, grado))
    exactos = normales_exactas(xs, ys, grado)
    escala = max(abs(c) for c in exactos)
    error = max(abs(Fraction(v) - e) for v, e in zip(res.coeficientes, exactos)) / escala
    assert res.verificaciones['error_coeficientes'] == float(error)
    assert error < Fraction(1, 10 ** 12)


@pytest.mark.parametrize('problema', [1, 2])
@pytest.mark.parametrize('grado', [1, 2, 3, 4])
def test_privada_a_ajuste_contra_numpy(problema, grado):
    """Planilla privada A, hojas 6 y 7, contra numpy.polyfit (la referencia para
    las líneas de tendencia, que la planilla no guarda): grados 1 a 3 con
    el ajuste y grado 4 con la interpolación (Newton, desarrollado)."""
    np = pytest.importorskip('numpy')
    xs, ys = _privada_a_ajuste(problema)
    referencia = list(reversed(np.polyfit(xs, ys, grado).tolist()))
    if grado < 4:
        coeficientes = correr(ip.minimos_cuadrados(xs, ys, ip.AJUSTE_POLINOMIAL, grado)).coeficientes
    else:
        coeficientes = correr(ip.newton(xs, ys, xs[0])).coeficientes
    escala = max(abs(c) for c in referencia)
    for valor, esperado in zip(coeficientes, referencia):
        assert abs(valor - esperado) <= 1e-9 * escala


# ---------------------------------------------------------------------------
# Mínimos cuadrados contra fracciones y la diapositiva
# ---------------------------------------------------------------------------

def test_recta_de_la_diapositiva():
    """Datos de la diapositiva (y de la hoja "Minimos Cuadrados", B3:C12):
    la recta exacta es y = 1,5381…·x − 0,36 (a₁ = 1269/825, a₀ = −0,36) con
    E = 2,3447…; la fórmula del caso lineal da los coeficientes a pocas ulp
    y el mismo E. D = m·Σx² − (Σx)² = 10·385 − 55² = 825."""
    res = correr(ip.minimos_cuadrados(X_DIAPOSITIVA, Y_DIAPOSITIVA, ip.AJUSTE_LINEAL))
    exactos = normales_exactas(X_DIAPOSITIVA, Y_DIAPOSITIVA, 1)
    assert res.verificaciones['determinante'] == 825.0
    for valor, exacto in zip(res.coeficientes, exactos):
        assert cerca(valor, exacto, 1e-13, max(abs(c) for c in exactos))
    assert cerca(exactos[0], Fraction('-0.36'), 1e-3)
    assert cerca(exactos[1], Fraction('1.538'), 1e-3)
    e_exacto = sum((Fraction(y) - exactos[0] - exactos[1] * Fraction(x)) ** 2
                   for x, y in zip(X_DIAPOSITIVA, Y_DIAPOSITIVA))
    assert cerca(res.error_cuadratico, e_exacto, 1e-12)
    assert res.motivo_corte.codigo == r.CALCULO_COMPLETO


def test_tabla_de_sumas_y_sistema_normal():
    """La tabla de sumas (la que se arma a mano) termina con la fila Σ:
    Σx = 55, Σy = 81, Σx² = 385, Σx³ = 3025, Σx⁴ = 25333 (exactas: enteros),
    y Σxy, Σx²y a pocas ulp de las exactas. El sistema normal de grado 2
    es [[10, 55, 385 | Σy], [55, 385, 3025 | Σxy], [385, 3025, 25333 | Σx²y]]."""
    res = correr(ip.minimos_cuadrados(X_DIAPOSITIVA, Y_DIAPOSITIVA, ip.AJUSTE_POLINOMIAL, 2))
    assert res.columnas == ['i', 'xᵢ', 'yᵢ', 'xᵢ²', 'xᵢ³', 'xᵢ⁴', 'xᵢ·yᵢ', 'xᵢ²·yᵢ']
    assert len(res.filas) == 11
    sumas = res.filas[-1]
    assert sumas[:6] == ['Σ', 55.0, 81.0, 385.0, 3025.0, 25333.0]
    fx = [Fraction(x) for x in X_DIAPOSITIVA]
    fy = [Fraction(y) for y in Y_DIAPOSITIVA]
    assert cerca(sumas[6], sum(x * y for x, y in zip(fx, fy)), 16 * U)
    assert cerca(sumas[7], sum(x * x * y for x, y in zip(fx, fy)), 16 * U)
    sistema = res.tablas[0]
    assert sistema.nombre == 'Ecuaciones normales'
    assert [fila[1:4] for fila in sistema.filas] == [[10.0, 55.0, 385.0], [55.0, 385.0, 3025.0],
                                                     [385.0, 3025.0, 25333.0]]
    assert [fila[4] for fila in sistema.filas] == [81.0, sumas[6], sumas[7]]


# Datos del TP5, Ej. 4 (enunciado público): la tabla para grados 1 a 3 y la
# de la aproximación b·e^(ax) y b·x^a.
TP5_X = [1.0, 1.1, 1.3, 1.5, 1.9, 2.1]
TP5_Y = [1.84, 1.96, 2.21, 2.45, 2.94, 3.18]
TP5_X_EXP = [4.0, 4.2, 4.5, 4.7, 5.1, 5.5, 5.9, 6.3, 6.8, 7.1]
TP5_Y_EXP = [102.56, 113.18, 130.11, 142.05, 167.53, 195.14, 224.87, 256.73, 299.50, 326.72]


@pytest.mark.parametrize('grado', [1, 2, 3])
def test_tp5_ejercicio_4_grados_1_a_3(grado):
    """TP5, Ej. 4: polinomios de mínimos cuadrados de grado 1, 2 y 3 contra
    la solución exacta, el error real informado igual al calculado acá y E
    contra el exacto (con los coeficientes exactos E es mínimo, así que la
    diferencia es de segundo orden)."""
    res = correr(ip.minimos_cuadrados(TP5_X, TP5_Y, ip.AJUSTE_POLINOMIAL, grado))
    exactos = normales_exactas(TP5_X, TP5_Y, grado)
    escala = max(abs(c) for c in exactos)
    error = max(abs(Fraction(v) - e) for v, e in zip(res.coeficientes, exactos)) / escala
    assert res.verificaciones['error_coeficientes'] == float(error)
    assert error < Fraction(1, 10 ** 10)
    e_exacto = sum((Fraction(y) - sum(c * Fraction(x) ** k for k, c in enumerate(exactos))) ** 2
                   for x, y in zip(TP5_X, TP5_Y))
    assert cerca(res.error_cuadratico, e_exacto, 1e-8)


def test_exponencial_y_potencial_contra_fracciones():
    """TP5, Ej. 4 (segunda tabla): b·e^(ax) y b·x^a linealizados. Los ln se
    calculan con math.log, la misma función que usa el motor
    (inexactas.logaritmo), así que la recta exacta sobre esos doubles es la
    referencia; b = e^(b') y E en la escala original."""
    lny = [math.log(y) for y in TP5_Y_EXP]
    lnx = [math.log(x) for x in TP5_X_EXP]
    for tipo, equis in [(ip.AJUSTE_EXPONENCIAL, TP5_X_EXP), (ip.AJUSTE_POTENCIAL, lnx)]:
        res = correr(ip.minimos_cuadrados(TP5_X_EXP, TP5_Y_EXP, tipo))
        exactos = normales_exactas(equis, lny, 1)
        for valor, exacto in zip(res.coeficientes, exactos):
            assert cerca(valor, exacto, 1e-12, max(abs(c) for c in exactos))
        assert res.b == math.exp(res.coeficientes[0])
        assert res.transformaciones[-1] == ip.TRANSFORMACION_LN_Y
        e = 0.0
        for x, y in zip(TP5_X_EXP, TP5_Y_EXP):
            t = x if tipo == ip.AJUSTE_EXPONENCIAL else math.log(x)
            e += (y - math.exp(res.coeficientes[0] + res.coeficientes[1] * t)) ** 2
        assert abs(res.error_cuadratico - e) <= 1e-12 * e


def test_hojas_de_minimos_cuadrados_contra_numpy():
    """Hojas "Minimos Cuadrados" (B3:C12) y "Hoja1" (A2:B11) de "excel
    diferencias divididas": solo tienen los datos (los ajustes son líneas
    de tendencia). Referencia: numpy.polyfit sobre (x, y) para la
    recta y el grado 2, sobre (x, ln y) para la exponencial y sobre
    (ln x, ln y) para la potencial."""
    np = pytest.importorskip('numpy')
    c = celdas(os.path.join(REFERENCIAS, 'diferencias_divididas.json'), 'Minimos Cuadrados')
    xs = [c['B' + str(f)] for f in range(3, 13)]
    ys = [c['C' + str(f)] for f in range(3, 13)]
    h = celdas(os.path.join(REFERENCIAS, 'diferencias_divididas.json'), 'Hoja1')
    assert [h['A' + str(f)] for f in range(2, 12)] == xs and [h['B' + str(f)] for f in range(2, 12)] == ys
    casos = [(ip.AJUSTE_LINEAL, 1, xs, ys), (ip.AJUSTE_POLINOMIAL, 2, xs, ys),
             (ip.AJUSTE_EXPONENCIAL, 1, xs, np.log(ys)), (ip.AJUSTE_POTENCIAL, 1, np.log(xs), np.log(ys))]
    for tipo, grado, equis, yes in casos:
        referencia = list(reversed(np.polyfit(equis, yes, grado).tolist()))
        res = correr(ip.minimos_cuadrados(xs, ys, tipo, grado))
        escala = max(abs(v) for v in referencia)
        for valor, esperado in zip(res.coeficientes, referencia):
            assert abs(valor - esperado) <= 1e-10 * escala


@pytest.mark.parametrize('grado', [1, 2, 3])
def test_tp5_contra_numpy(grado):
    """TP5, Ej. 4, contra numpy.polyfit (otro algoritmo: mínimos cuadrados
    por descomposición, sin ecuaciones normales)."""
    np = pytest.importorskip('numpy')
    referencia = list(reversed(np.polyfit(TP5_X, TP5_Y, grado).tolist()))
    res = correr(ip.minimos_cuadrados(TP5_X, TP5_Y, ip.AJUSTE_POLINOMIAL, grado))
    escala = max(abs(v) for v in referencia)
    for valor, esperado in zip(res.coeficientes, referencia):
        assert abs(valor - esperado) <= 1e-8 * escala


def test_residuos_y_error_cuadratico():
    """La tabla de residuos tiene ŷᵢ, eᵢ = yᵢ − ŷᵢ y eᵢ², y su última fila
    es E = Σ eᵢ² (sumado en orden), el mismo E del resultado."""
    res = correr(ip.minimos_cuadrados(X_DIAPOSITIVA, Y_DIAPOSITIVA, ip.AJUSTE_POLINOMIAL, 2))
    residuos = res.tablas[1]
    assert residuos.columnas == ['i', 'xᵢ', 'yᵢ', 'ŷᵢ', 'eᵢ = yᵢ − ŷᵢ', 'eᵢ²']
    total = 0.0
    for fila in residuos.filas[:-1]:
        assert fila[3] == ip.evaluar_ajuste(ip.AJUSTE_POLINOMIAL, res.coeficientes, fila[1])
        assert fila[4] == fila[2] - fila[3]
        assert fila[5] == fila[4] * fila[4]
        total = total + fila[5]
    assert residuos.filas[-1][0] == 'Σ' and residuos.filas[-1][5] == total == res.error_cuadratico


def test_pronosticos_y_extrapolacion():
    """Los pronósticos se evalúan con la forma resuelta; un punto fuera de
    [mín x, máx x] da el aviso "extrapolación" con los puntos que caen
    fuera; uno adentro no."""
    res = correr(ip.minimos_cuadrados(X_DIAPOSITIVA, Y_DIAPOSITIVA, ip.AJUSTE_EXPONENCIAL, 1, [5.5, 12.0]))
    assert [p[0] for p in res.pronosticos] == [5.5, 12.0]
    assert res.pronosticos[1][1] == math.exp(res.coeficientes[0] + res.coeficientes[1] * 12.0)
    avisos = [a for a in res.advertencias if a.codigo == r.EXTRAPOLACION]
    assert len(avisos) == 1
    assert avisos[0].datos == {'puntos': [12.0], 'cantidad': 1, 'minimo': 1.0, 'maximo': 10.0,
                               'campo': ip.CAMPO_XE}
    adentro = correr(ip.minimos_cuadrados(X_DIAPOSITIVA, Y_DIAPOSITIVA, ip.AJUSTE_LINEAL, 1, [1.0, 10.0]))
    assert r.EXTRAPOLACION not in codigos(adentro.advertencias)
    interpolado = correr(ip.lagrange([2.0, 2.5, 4.0], [0.5, 0.4, 0.25], 5.0))
    assert codigos(interpolado.advertencias) == [r.EXTRAPOLACION]


# ---------------------------------------------------------------------------
# Serie fija de 4.4 y control de cifras
# ---------------------------------------------------------------------------

def serie_fija():
    """yₖ = 100 + 20·sen(2πk/96) + 0,3k redondeado a 6 decimales, k = 0 … 96
    (una muestra cada 15 minutos durante un día)."""
    return [round(100 + 20 * math.sin(2 * math.pi * k / 96) + 0.3 * k, 6) for k in range(97)]


@pytest.mark.parametrize('grado', [1, 2, 3])
def test_serie_fija_en_minutos(grado):
    """t en minutos (0 a 1440): las ecuaciones normales sin cambio de escala
    funcionan bien (errores de 1,4·10⁻¹⁵ a 1,8·10⁻¹⁴, y 2,35·10⁻¹⁴
    en los coeficientes con grado 3). Se pide < 10⁻¹³ y sin avisos."""
    ts = [15.0 * k for k in range(97)]
    res = correr(ip.minimos_cuadrados(ts, serie_fija(), ip.AJUSTE_POLINOMIAL, grado))
    assert res.motivo_corte.codigo == r.CALCULO_COMPLETO
    assert res.verificaciones['error_coeficientes'] < 1e-13
    assert res.advertencias == []


def test_serie_fija_en_segundos_unix():
    """t en segundos Unix (1,7·10⁹ + 900k), sin cambio de escala: con grado
    1 quedan unas 6 cifras (error de 3·10⁻⁷) y con grados 2 y 3 se pierden
    todas (errores de 0,41 y 1,0). El sitio corta con "no se puede garantizar
    ninguna cifra" y no da coeficientes. El error informado es el real:
    coincide con el calculado acá con fracciones."""
    ts = [1.7e9 + 900.0 * k for k in range(97)]
    ys = serie_fija()
    uno = correr(ip.minimos_cuadrados(ts, ys, ip.AJUSTE_POLINOMIAL, 1))
    assert uno.motivo_corte.codigo == r.CALCULO_COMPLETO
    assert 1e-8 < uno.verificaciones['error_coeficientes'] < 1e-6
    for grado in (2, 3):
        res = correr(ip.minimos_cuadrados(ts, ys, ip.AJUSTE_POLINOMIAL, grado))
        assert res.motivo_corte.codigo == r.NINGUNA_CIFRA
        assert res.motivo_corte.variante == 'ecuaciones normales'
        assert res.coeficientes is None and res.error_cuadratico is None
        assert res.verificaciones['error_coeficientes'] > 0.1
    # El error del grado 2 es el real (Fraction), no una estimación.
    dos = correr(ip.minimos_cuadrados(ts, ys, ip.AJUSTE_POLINOMIAL, 2))
    assert dos.motivo_corte.datos['error'] == dos.verificaciones['error_coeficientes']


def test_anios_como_abscisa_pierden_cifras():
    """Abscisas lejos del origen comparadas con su rango (años 2015 a 2026):
    con grado 2 quedan menos de 6 cifras ("pocas cifras confiables") y
    con grado 3 ninguna. Restando el primer año, las mismas cuentas dan
    todas las cifras: es lo que conviene hacer."""
    anios = [float(a) for a in range(2015, 2027)]
    valores = [100.0 + 7.5 * k + 0.4 * k * k for k in range(12)]
    dos = correr(ip.minimos_cuadrados(anios, valores, ip.AJUSTE_POLINOMIAL, 2))
    assert dos.motivo_corte.codigo == r.CALCULO_COMPLETO
    assert codigos(dos.advertencias) == [r.POCAS_CIFRAS]
    assert 1e-6 < dos.advertencias[0].datos['error'] < 0.1
    tres = correr(ip.minimos_cuadrados(anios, valores, ip.AJUSTE_POLINOMIAL, 3))
    assert tres.motivo_corte.codigo == r.NINGUNA_CIFRA
    desde_cero = [a - 2015.0 for a in anios]
    for grado in (2, 3):
        res = correr(ip.minimos_cuadrados(desde_cero, valores, ip.AJUSTE_POLINOMIAL, grado))
        assert res.advertencias == [] and res.verificaciones['error_coeficientes'] < 1e-12


# ---------------------------------------------------------------------------
# El problema de la unidad (valores ilustrativos)
# ---------------------------------------------------------------------------

# Parte 1: CPU (%) de un servidor de base de datos, una muestra cada 5 min
# desde las 14:00 (t en minutos); se perdieron las de las 14:10 y 14:15.
T_CPU = [0.0, 5.0, 20.0, 25.0]
CPU = [38.0, 46.0, 71.0, 74.0]

# Parte 2: tráfico de subida (Mbps, percentil 95 del mes), meses 1 a 10.
MESES = [float(k) for k in range(1, 11)]
TRAFICO = [412.0, 431.0, 455.0, 470.0, 502.0, 521.0, 548.0, 579.0, 601.0, 633.0]


def test_problema_hueco_de_cpu():
    """Con los 4 nodos (cúbica), P(10) = 55,3 y P(15) = 64,2 en forma exacta;
    Lagrange y Newton dan esos valores a pocas ulp. Con solo los vecinos
    (recta entre 14:05 y 14:20) da 54,33… y 62,66…: ninguna estimación
    llega al umbral de alerta del 80 %."""
    for x, esperado in [(10.0, Fraction('55.3')), (15.0, Fraction('64.2'))]:
        assert lagrange_exacto(T_CPU, CPU, x) == esperado
        for metodo in (ip.lagrange, ip.newton):
            res = correr(metodo(T_CPU, CPU, x))
            assert cerca(res.valor, esperado, 8 * U)
            assert res.advertencias == []
            assert res.valor < 80.0
    recta = correr(ip.lagrange(T_CPU[1:3], CPU[1:3], 10.0))
    assert cerca(recta.valor, Fraction(163, 3), 8 * U)
    recta = correr(ip.lagrange(T_CPU[1:3], CPU[1:3], 15.0))
    assert cerca(recta.valor, Fraction(188, 3), 8 * U)


def _primer_mes_sobre(res, umbral):
    """El primer mes pronosticado con ŷ ≥ umbral (o None)."""
    for mes, valor in res.pronosticos:
        if valor >= umbral:
            return mes
    return None


def test_problema_tendencia_del_trafico():
    """Ajustes sobre los 10 meses y pronóstico de los meses 11 a 24:
      - recta: E = 245,95…, pasa los 800 Mbps en el mes 18;
      - grado 2: E = 66,28…, mes 16; grado 3: E = 65,46…, mes 16;
      - exponencial: E = 67,50…, crecimiento de 4,9 % por mes, mes 15.
    Los E de la recta y los polinomios, contra los exactos (Fraction). Los
    pronósticos son extrapolaciones: el aviso tiene que estar."""
    pronostico = [float(k) for k in range(11, 25)]
    esperados = [(ip.AJUSTE_LINEAL, 1, 18), (ip.AJUSTE_POLINOMIAL, 2, 16), (ip.AJUSTE_POLINOMIAL, 3, 16),
                 (ip.AJUSTE_EXPONENCIAL, 1, 15)]
    errores = {}
    for tipo, grado, mes in esperados:
        res = correr(ip.minimos_cuadrados(MESES, TRAFICO, tipo, grado, pronostico))
        assert res.motivo_corte.codigo == r.CALCULO_COMPLETO
        assert codigos(res.advertencias) == [r.EXTRAPOLACION]
        assert _primer_mes_sobre(res, 800.0) == mes
        errores[(tipo, grado)] = res.error_cuadratico
        if tipo != ip.AJUSTE_EXPONENCIAL:
            exactos = normales_exactas(MESES, TRAFICO, grado)
            e_exacto = sum((Fraction(y) - sum(c * Fraction(x) ** k for k, c in enumerate(exactos))) ** 2
                           for x, y in zip(MESES, TRAFICO))
            assert cerca(res.error_cuadratico, e_exacto, 1e-10)
    assert abs(errores[(ip.AJUSTE_LINEAL, 1)] - 245.9515151515) < 1e-8
    assert abs(errores[(ip.AJUSTE_POLINOMIAL, 2)] - 66.2848484848) < 1e-8
    assert abs(errores[(ip.AJUSTE_POLINOMIAL, 3)] - 65.4624708625) < 1e-8
    assert abs(errores[(ip.AJUSTE_EXPONENCIAL, 1)] - 67.504) < 1e-3
    exponencial = correr(ip.minimos_cuadrados(MESES, TRAFICO, ip.AJUSTE_EXPONENCIAL))
    assert abs(math.exp(exponencial.coeficientes[1]) - 1.049) < 1e-3


# ---------------------------------------------------------------------------
# Casos que tienen que fallar, con el motivo correcto
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('metodo', [ip.lagrange, ip.newton])
def test_x_repetidas(metodo):
    """Dos nodos con la misma x (comparadas en forma exacta, también 0,0 y
    −0,0): "x repetidas" con las filas, sin tabla ni valor."""
    res = correr(metodo([1.0, 2.0, 1.0, 3.0], [1.0, 2.0, 5.0, 3.0], 1.5, ('t', 'cpu')))
    assert res.error_validacion.codigo == r.X_REPETIDAS
    assert res.error_validacion.datos == {'columna': 't', 'cantidad': 1, 'pares': [[1, 3]], 'campo': 'x'}
    assert res.filas == [] and res.valor is None and res.motivo_corte is None
    ceros = correr(metodo([0.0, -0.0], [1.0, 2.0], 0.5))
    assert ceros.error_validacion.codigo == r.X_REPETIDAS


@pytest.mark.parametrize('metodo', [ip.lagrange, ip.newton])
@pytest.mark.parametrize('cantidad', [0, 1, 51])
def test_cantidad_de_nodos_fuera_de_rango(metodo, cantidad):
    """Menos de 2 nodos o más de 50: "parámetro fuera de rango" con
    el rango válido y la cantidad."""
    xs = [float(k) for k in range(cantidad)]
    res = correr(metodo(xs, list(xs), 0.5))
    assert res.error_validacion.codigo == r.FUERA_DE_RANGO
    assert res.error_validacion.variante == ip.VARIANTE
    assert res.error_validacion.datos == {'parametro': ip.PARAM_NODOS, 'campo': 'x', 'causa': datos.CAUSA_ENTERO_ENTRE,
                                          'minimo': 2, 'maximo': 50, 'cantidad': cantidad}


def test_cincuenta_nodos_se_aceptan():
    """El tope es inclusivo: con 50 nodos se calcula."""
    xs = [float(k) for k in range(50)]
    res = correr(ip.newton(xs, [x * 0.5 for x in xs], 10.5))
    assert res.motivo_corte.codigo == r.CALCULO_COMPLETO


@pytest.mark.parametrize('metodo', [ip.lagrange, ip.newton])
def test_celdas_vacias(metodo):
    """Una celda vacía (None) no se rellena: "celdas vacías o no numéricas"
    con la fila y la columna."""
    res = correr(metodo([1.0, 2.0, 3.0], [1.0, None, 3.0], 1.5, ('t', 'cpu')))
    assert res.error_validacion.codigo == r.CELDAS_VACIAS
    assert res.error_validacion.datos['celdas'] == [[2, 2]]
    assert res.error_validacion.datos['nombres'] == ['t', 'cpu']
    assert res.error_validacion.datos['campo'] == 'y'
    en_x = correr(metodo([1.0, None, 3.0], [1.0, 2.0, None], 1.5))
    assert en_x.error_validacion.datos['campo'] == 'x'


def test_x_muy_cercanas_es_un_aviso():
    """Dos x distintas a menos de 10⁻⁹ del rango: se calcula, con el aviso
    "x muy cercanas"."""
    res = correr(ip.lagrange([0.0, 1.0, 1.0 + 1e-12], [0.0, 1.0, 1.0], 0.5))
    assert res.motivo_corte.codigo == r.CALCULO_COMPLETO
    assert codigos(res.advertencias) == [r.X_MUY_CERCANAS]
    assert res.advertencias[0].datos['campo'] == 'x'


def test_entradas_mal_formadas_son_errores_de_programacion():
    """Listas de distinto largo, enteros en vez de floats, NaN, un punto
    infinito, un tipo de ajuste desconocido o un grado que no es int: son
    errores de quien llama (ErrorDeUso), no del usuario."""
    with pytest.raises(ErrorDeUso):
        correr(ip.lagrange([1.0, 2.0], [1.0], 1.5))
    with pytest.raises(ErrorDeUso):
        correr(ip.newton([1, 2], [1.0, 2.0], 1.5))
    with pytest.raises(ErrorDeUso):
        correr(ip.lagrange([1.0, math.nan], [1.0, 2.0], 1.5))
    with pytest.raises(ErrorDeUso):
        correr(ip.lagrange([1.0, 2.0], [1.0, 2.0], math.inf))
    with pytest.raises(ErrorDeUso):
        correr(ip.minimos_cuadrados(TP5_X, TP5_Y, 'logarítmico'))
    with pytest.raises(ErrorDeUso):
        correr(ip.minimos_cuadrados(TP5_X, TP5_Y, ip.AJUSTE_POLINOMIAL, True))
    with pytest.raises(ErrorDeUso):
        correr(ip.minimos_cuadrados(TP5_X, TP5_Y, ip.AJUSTE_POLINOMIAL, 2.0))


@pytest.mark.parametrize('grado', [0, 4, -1])
def test_grado_fuera_de_rango(grado):
    """El grado va de 1 a 3: "parámetro fuera de rango"."""
    res = correr(ip.minimos_cuadrados(TP5_X, TP5_Y, ip.AJUSTE_POLINOMIAL, grado))
    assert res.error_validacion.codigo == r.FUERA_DE_RANGO
    assert res.error_validacion.datos == {'parametro': ip.PARAM_GRADO, 'campo': 'grado', 'causa': datos.CAUSA_ENTERO_ENTRE,
                                          'minimo': 1, 'maximo': 3, 'cantidad': grado}
    assert res.filas == [] and res.coeficientes is None


def test_pocos_datos():
    """La diapositiva pide n < m − 1: con m = n + 1 datos sería
    interpolación, y con menos no hay ajuste ("datos insuficientes")."""
    res = correr(ip.minimos_cuadrados([1.0, 2.0, 3.0], [1.0, 4.0, 9.0], ip.AJUSTE_POLINOMIAL, 2))
    assert res.error_validacion.codigo == r.DATOS_INSUFICIENTES
    assert res.error_validacion.variante == 'mínimos cuadrados'
    assert res.error_validacion.datos == {'causa': ip.CAUSA_POCOS_DATOS, 'cantidad': 3, 'grado': 2, 'minimo': 4,
                                          'campo': 'x'}
    recta = correr(ip.minimos_cuadrados([1.0, 2.0], [1.0, 4.0], ip.AJUSTE_LINEAL))
    assert recta.error_validacion.datos['minimo'] == 3
    con_tres = correr(ip.minimos_cuadrados([1.0, 2.0, 3.0], [1.0, 4.0, 8.0], ip.AJUSTE_LINEAL))
    assert con_tres.motivo_corte.codigo == r.CALCULO_COMPLETO


def test_pocas_abscisas_distintas():
    """x repetidas valen en un ajuste (varias mediciones en el mismo punto),
    pero hacen falta n + 1 distintas: con x = 1, 1, 1, 2, 2 y grado 2 el
    sistema normal sería singular. Con grado 1 se calcula."""
    xs = [1.0, 1.0, 1.0, 2.0, 2.0]
    ys = [1.0, 1.2, 0.8, 2.0, 2.1]
    res = correr(ip.minimos_cuadrados(xs, ys, ip.AJUSTE_POLINOMIAL, 2))
    assert res.error_validacion.codigo == r.DATOS_INSUFICIENTES
    assert res.error_validacion.datos == {'causa': ip.CAUSA_POCAS_ABSCISAS, 'distintas': 2, 'grado': 2,
                                          'minimo': 3, 'campo': 'x'}
    assert correr(ip.minimos_cuadrados(xs, ys, ip.AJUSTE_LINEAL)).motivo_corte.codigo == r.CALCULO_COMPLETO


def test_logaritmo_de_un_valor_no_positivo():
    """Exponencial con y ≤ 0, potencial con x ≤ 0 y potencial pronosticado
    en x ≤ 0: "logaritmo de un valor no positivo" con las celdas o los
    puntos."""
    exponencial = correr(ip.minimos_cuadrados([1.0, 2.0, 3.0, 4.0], [1.0, 0.0, 3.0, -2.0],
                                              ip.AJUSTE_EXPONENCIAL, 1, (), ('mes', 'mbps')))
    assert exponencial.error_validacion.codigo == r.LOGARITMO_NO_POSITIVO
    assert exponencial.error_validacion.datos == {'cantidad': 2, 'celdas': [[2, 2], [4, 2]],
                                                  'nombres': ['mes', 'mbps'], 'campo': 'y'}
    potencial = correr(ip.minimos_cuadrados([-1.0, 2.0, 3.0], [1.0, 2.0, 3.0], ip.AJUSTE_POTENCIAL))
    assert potencial.error_validacion.datos['celdas'] == [[1, 1]]
    assert potencial.error_validacion.datos['campo'] == 'x'
    # La exponencial acepta x ≤ 0: solo toma ln de y.
    assert correr(ip.minimos_cuadrados([-1.0, 0.0, 3.0], [1.0, 2.0, 3.0],
                                       ip.AJUSTE_EXPONENCIAL)).motivo_corte.codigo == r.CALCULO_COMPLETO
    punto = correr(ip.minimos_cuadrados([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], ip.AJUSTE_POTENCIAL, 1, [0.0]))
    assert punto.error_validacion.codigo == r.LOGARITMO_NO_POSITIVO
    assert punto.error_validacion.datos == {'cantidad': 1, 'puntos': [0.0], 'campo': 'xe'}


def test_tope_de_datos_del_ajuste():
    """Más de 10.000 datos: "parámetro fuera de rango" con el tope."""
    xs = [float(k) for k in range(datos.MAX_FILAS + 1)]
    res = correr(ip.minimos_cuadrados(xs, list(xs), ip.AJUSTE_LINEAL))
    assert res.error_validacion.codigo == r.FUERA_DE_RANGO
    assert res.error_validacion.datos == {'parametro': ip.PARAM_DATOS, 'campo': 'x', 'causa': datos.CAUSA_TOPE,
                                          'cantidad': datos.MAX_FILAS + 1, 'tope': datos.MAX_FILAS}


def test_desbordamientos_cortan_con_su_etapa():
    """Desbordamiento, infinito o NaN cortan con motivo explícito:
      - Lagrange con nodos de 10²⁰⁰: (x − xⱼ)² desborda en el primer Lᵢ;
      - Newton con f de ±1,7·10³⁰⁸: la primera diferencia desborda;
      - grado 3 con x de 10⁶⁰: x⁶ desborda en la primera fila de sumas;
      - exponencial pronosticada en x = 10⁶: e^(b' + a·x) desborda."""
    lagrange = correr(ip.lagrange([1e200, 2e200, 3e200], [1.0, 2.0, 3.0], 0.0))
    assert lagrange.motivo_corte.codigo == r.DESBORDAMIENTO
    assert lagrange.motivo_corte.variante == ip.VARIANTE
    assert lagrange.motivo_corte.datos == {'etapa': ip.ETAPA_LAGRANGE, 'fila': 1}
    assert lagrange.valor is None
    newton = correr(ip.newton([0.0, 1.0], [-1.7e308, 1.7e308], 0.5))
    assert newton.motivo_corte.datos == {'etapa': ip.ETAPA_DIFERENCIAS, 'fila': 0}
    sumas = correr(ip.minimos_cuadrados([1e60, 2e60, 3e60, 4e60, 5e60], [1.0, 2.0, 3.0, 4.0, 5.0],
                                        ip.AJUSTE_POLINOMIAL, 3))
    assert sumas.motivo_corte.datos == {'etapa': ip.ETAPA_SUMAS, 'fila': 1}
    pronostico = correr(ip.minimos_cuadrados(MESES, TRAFICO, ip.AJUSTE_EXPONENCIAL, 1, [11.0, 1e6]))
    assert pronostico.motivo_corte.datos == {'etapa': ip.ETAPA_PRONOSTICO, 'fila': 2}


def test_b_no_representable():
    """Si b = e^(b') no es representable (b' > 709,8), se informa "coeficientes
    en las unidades originales no representables" y el ajuste sigue con la
    forma transformada e^(b' + a·x)."""
    # y = e^(800 + x) con x de −100 a −97: y va de e⁷⁰⁰ a e⁷⁰³ (finitos),
    # pero b = e⁸⁰⁰ pasa del mayor double (≈ e^709,78).
    xs = [-100.0, -99.0, -98.0, -97.0]
    ys = [math.exp(800.0 + x) for x in xs]
    assert all(math.isfinite(y) for y in ys)
    res = correr(ip.minimos_cuadrados(xs, ys, ip.AJUSTE_EXPONENCIAL))
    assert res.motivo_corte.codigo == r.CALCULO_COMPLETO
    assert res.b is None
    assert codigos(res.no_calculable) == [r.SIN_COEFICIENTES_ORIGINALES]
    assert abs(res.coeficientes[0] - 800.0) < 1e-9 and abs(res.coeficientes[1] - 1.0) < 1e-9


# ---------------------------------------------------------------------------
# Las curvas de la animación (parciales_lagrange y parciales_newton)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('xs, ys', [(T_CPU, CPU), ([1.0, 3.0, 5.0, 7.0], [-2.0, 1.0, 2.0, -3.0])])
def test_parciales_dan_los_valores_de_la_tabla(xs, ys):
    """En el x pedido, los sumandos y las sumas parciales de Lagrange son
    los de la tabla (la última suma es P(x) bit a bit), y los Pₖ de Newton,
    la columna Pₖ(x) de los términos. En los nodos, Pₙ(xᵢ) = yᵢ."""
    x = 10.0 if xs is T_CPU else 1.5
    lagrange = correr(ip.lagrange(xs, ys, x))
    sumandos, parciales = ip.parciales_lagrange(xs, ys, x)
    assert sumandos == [fila[7] for fila in lagrange.filas]
    assert parciales[-1] == lagrange.valor == ip.evaluar_lagrange(xs, ys, x)
    newton = correr(ip.newton(xs, ys, x))
    assert ip.parciales_newton(xs, newton.coeficientes_newton, x) == [fila[4] for fila in newton.tablas[0].filas]
    for i in range(len(xs)):
        assert ip.parciales_lagrange(xs, ys, xs[i])[1][-1] == ys[i]
        assert ip.parciales_newton(xs, newton.coeficientes_newton, xs[i])[-1] == pytest.approx(ys[i], abs=1e-12)


def test_parciales_no_finitos_quedan_en_none():
    """Un término que desborda deja None desde ahí (la línea se corta)."""
    assert ip.parciales_newton([0.0, 1.0], [1.0, 1e308], 1e10) == [1.0, None]
    sumandos, parciales = ip.parciales_lagrange([0.0, 1e-300], [1.0, 1e300], 1e10)
    assert parciales[-1] is None


# ---------------------------------------------------------------------------
# La operación 'interpolacion' por el despachador
# ---------------------------------------------------------------------------

import asyncio  # noqa: E402
from html.parser import HTMLParser  # noqa: E402

from motor.problemas import Problema  # noqa: E402
from ui import contrato, despachador, operaciones, unidad_interpolacion, vista  # noqa: E402,F401


class _CamposDeLaPagina(HTMLParser):
    """Los valores por defecto de los campos del formulario #datos de
    interpolacion.html (input, textarea y select): nombre → texto."""

    def __init__(self):
        HTMLParser.__init__(self)
        self.valores = {}
        self._area = None
        self._select = None

    def handle_starttag(self, etiqueta, atributos):
        a = dict(atributos)
        if etiqueta == 'input' and 'name' in a:
            self.valores[a['name']] = a.get('value', '')
        elif etiqueta == 'textarea':
            self._area = a['name']
            self.valores[self._area] = ''
        elif etiqueta == 'select':
            self._select = a['name']
        elif etiqueta == 'option' and self._select is not None:
            # La primera opción, o la marcada con selected.
            if self._select not in self.valores or 'selected' in a:
                self.valores[self._select] = a['value']

    def handle_endtag(self, etiqueta):
        if etiqueta == 'textarea':
            self._area = None
        elif etiqueta == 'select':
            self._select = None

    def handle_data(self, texto):
        if self._area is not None:
            self.valores[self._area] += texto


def ejemplo_de_la_pagina():
    """El pedido que manda la página al abrirse (los valores del HTML)."""
    lector = _CamposDeLaPagina()
    with open(os.path.join(RAIZ, 'interpolacion.html'), encoding='utf-8') as archivo:
        lector.feed(archivo.read())
    return lector.valores


EJEMPLO = ejemplo_de_la_pagina()


def respuesta(cambios):
    """calcular + presentar de la operación con el ejemplo de la página y
    los cambios pedidos."""
    pedido = dict(EJEMPLO, **cambios)
    operacion = despachador.OPERACIONES['interpolacion']
    objeto = asyncio.run(operacion.calcular(pedido, despachador.cesion_sin_ceder('prueba')))
    return operacion.presentar(objeto, pedido)


def test_cada_paso_de_newton_nombra_el_nodo_de_su_fila():
    """Prueba funcional: el texto de cada
    paso de Newton nombra el nodo xₖ que agrega, que es el de la fila
    resaltada, y dice que aₖ sale de la primera fila de la tabla (allí están
    los coeficientes). Los puntos por los que ya pasa Pₖ van en verde
    (serie-3), no en el púrpura de Pₖ₋₁ ('previo')."""
    res = respuesta({'metodo': 'newton'})
    filas = res['tabla']['filas']
    subindices = '₀₁₂₃'
    for k, paso in enumerate(res['pasos']):
        assert paso['fila'] == str(k)
        # El nodo xₖ está en la fila resaltada (columna xᵢ) y aₖ, en la
        # primera fila (columna k de las diferencias divididas).
        assert 'el nodo x' + subindices[k] + ' = ' + filas[k][1] + '. ' in paso['texto'], paso['texto']
        assert filas[0][2 + k] in paso['texto']
        assert ('de la primera fila de la tabla' in paso['texto']) == (k > 0)
    assert res['pasos'][0]['texto'] == ('k = 0: se empieza por el nodo x₀ = 0,0. a₀ = f[x₀] = 38,0; '
                                        'P₀(10,0) = 38,0 (pasa por el primer punto).')
    assert res['pasos'][2]['texto'] == (
        'k = 2: se agrega el nodo x₂ = 20,0. a₂ = f[x₀, x₁, x₂] = 0,0033333333333333327, de la primera fila '
        'de la tabla; a₂·(x − x₀)(x − x₁) = 0,0033333333333333327 · 50,0 = 0,16666666666666663; '
        'P₂(10,0) = 54,166666666666664 (pasa por los 3 primeros puntos).')
    leyenda = {entrada['texto']: entrada['clase'] for entrada in res['grafico']['leyenda']}
    colores = colores_de_las_clases()
    assert leyenda['puntos por los que ya pasa'] == 'serie-3'
    assert colores['serie-3'] != colores[leyenda['Pₖ₋₁(x), el del paso anterior']]
    for formas in res['geometria']['grafico']['pasos']:
        assert 'serie-4' not in {forma['clase'] for forma in formas}


def campos_y_codigos(res):
    return [(p['campo'], p['codigo']) for p in res['problemas']]


def test_el_ejemplo_de_la_pagina_es_el_del_problema():
    """Los valores del HTML son los datos del problema de la unidad;
    el método que se calcula al abrir es Lagrange."""
    assert EJEMPLO['metodo'] == 'lagrange' and EJEMPLO['separador'] == ','
    leer = lambda campo: [float(v) for v in EJEMPLO[campo].split()]  # noqa: E731
    assert leer('x') == T_CPU and leer('y') == CPU and EJEMPLO['xe'] == '10' and EJEMPLO['umbral'] == '80'
    assert leer('x_ajuste') == MESES and leer('y_ajuste') == TRAFICO
    assert leer('pronostico') == [float(k) for k in range(11, 25)]
    assert (EJEMPLO['umbral_ajuste'], EJEMPLO['plazo'], EJEMPLO['grado']) == ('800', '3', '2')
    assert set(unidad_interpolacion.METODOS) == {'lagrange', 'newton', 'recta', 'polinomio', 'exponencial',
                                                 'potencial'}


@pytest.mark.parametrize('metodo', ['lagrange', 'newton'])
def test_la_respuesta_del_ejemplo_cumple_el_contrato(metodo):
    """El hueco de CPU: P(10) = 55,3, sin problemas, con la tabla del método,
    un paso por nodo (cada uno con su fila) y la decisión sobre el punto
    evaluado: en x = 10 no hay alerta, y los otros x del hueco van aparte."""
    res = respuesta({'metodo': metodo})
    assert contrato.revisar_valores(res, True) is None
    assert res['problemas'] == []
    assert res['destacado']['valor'] == '55,3' and res['destacado']['estado'] == vista.OK
    assert res['destacado']['titulo'] == 'P(10,0)'
    assert 'en x = 10,0 no hay alerta' in res['decision']
    assert 'Esto vale solo para x = 10,0' in res['decision']
    if metodo == 'lagrange':
        assert res['tabla']['columnas'] == ip.COLUMNAS_LAGRANGE
        assert [f[6] for f in res['tabla']['filas']] == ['-0,3', '1,0', '0,5', '-0,2']
        assert 'Σ Lᵢ(10,0) = 1,0' in res['destacado']['detalle']
    else:
        assert res['tabla']['columnas'][2:] == ['f[xᵢ]', 'f[xᵢ, xᵢ₊₁]', 'f[xᵢ, xᵢ₊₁, xᵢ₊₂]', 'f[xᵢ, …, xᵢ₊₃]']
        assert res['tabla']['filas'][0][:4] == ['0', '0,0', '38,0', '1,6']
    assert [p['fila'] for p in res['pasos']] == ['0', '1', '2', '3']
    assert res['pasos'][-1]['texto'].endswith('P(10,0) = 55,3.') or 'P₃(10,0) = 55,3' in res['pasos'][-1]['texto']
    assert len(res['geometria']['grafico']['pasos']) == 4
    # Llega al umbral: con un umbral de 50, la decisión es abrir un incidente.
    assert 'se abre un incidente' in respuesta({'metodo': metodo, 'umbral': '50'})['decision']


def _numero(texto):
    """Un número de la respuesta (con coma decimal) como double."""
    return float(texto.replace(',', '.'))


def ajuste_del_pedido(cambios):
    """(tipo, coeficientes) del ajuste que corre la página con el ejemplo y
    los cambios pedidos, calculado con el motor."""
    pedido = dict(EJEMPLO, **cambios)
    leer = lambda campo: [float(v) for v in pedido[campo].replace(',', '.').split()]  # noqa: E731
    tipo = unidad_interpolacion.TIPOS_DE_AJUSTE[pedido['metodo']]
    grado = int(pedido['grado']) if pedido['metodo'] == 'polinomio' else 1
    return tipo, correr(ip.minimos_cuadrados(leer('x_ajuste'), leer('y_ajuste'), tipo, grado)).coeficientes


def es_el_menor_double_que_llega(cambios, x, umbral):
    """x es el menor double con ŷ ≥ umbral (la bisección termina a 1 ulp):
    ŷ(x) ≥ umbral y, en el double anterior, ŷ < umbral."""
    tipo, coeficientes = ajuste_del_pedido(cambios)
    return (ip.evaluar_ajuste(tipo, coeficientes, x) >= umbral
            and ip.evaluar_ajuste(tipo, coeficientes, math.nextafter(x, -math.inf)) < umbral)


@pytest.mark.parametrize('metodo, cruce, pedido, exacto', [
    ('recta', '17,097', '14,097', lambda c: (800.0 - c[0]) / c[1]),
    ('polinomio', '15,103', '12,103', lambda c: (-c[1] + math.sqrt(c[1] * c[1] - 4.0 * c[2] * (c[0] - 800.0)))
     / (2.0 * c[2])),
    ('exponencial', '14,894', '11,894', lambda c: (math.log(800.0) - c[0]) / c[1])])
def test_la_tendencia_dice_cuando_pedir_la_ampliacion(metodo, cruce, pedido, exacto):
    """La tendencia del tráfico: dónde llega el ajuste a 800, sobre la
    curva y no en la lista de pronósticos, y el pedido,
    3 meses antes. El cruce es la raíz de ŷ(x) = 800 (la fórmula de cada
    modelo) y el menor double con ŷ ≥ 800. La tabla es la de sumas con los
    residuos al costado y E en la fila Σ; el único problema es el aviso de
    extrapolación, que no marca ningún campo (todo pronóstico extrapola)."""
    res = respuesta({'metodo': metodo})
    assert contrato.revisar_valores(res, True) is None
    assert campos_y_codigos(res) == [('', r.EXTRAPOLACION)]
    assert res['destacado']['titulo'] == 'x donde el ajuste llega a 800 Mbps'
    x = _numero(res['destacado']['valor'])
    assert es_el_menor_double_que_llega({'metodo': metodo}, x, 800.0)
    _, coeficientes = ajuste_del_pedido({'metodo': metodo})
    assert cerca(x, exacto(coeficientes), 1e-12)
    assert ('el ajuste llega a 800 Mbps en x ≈ ' + cruce + ': con un plazo de entrega de 3,0 meses, la ampliación se '
            'pide a '
            'más tardar en x ≈ ' + pedido + ' (' + cruce + ' − 3,0).') in res['decision']
    assert 'Es una extrapolación (los datos van de x = 1,0 a 10,0)' in res['decision']
    # La recta sigue mal a los datos: su decisión lleva la reserva.
    assert ('Ojo: su E es unas 3,6 veces el de la exponencial' in res['decision']) == (metodo == 'recta')
    assert res['destacado']['estado'] == (vista.AVISO if metodo == 'recta' else vista.OK)
    tabla = res['tabla']
    assert tabla['columnas'][-3:] == ['ŷᵢ', 'eᵢ = yᵢ − ŷᵢ', 'eᵢ²']
    assert len(tabla['filas']) == 11 and tabla['filas'][-1][0] == 'Σ'
    # Un paso por dato y uno para la fila Σ, con el sistema normal y el cruce.
    assert [p['fila'] for p in res['pasos']] == [str(i) for i in range(11)]
    assert res['pasos'][-1]['texto'].startswith('Ecuaciones normales: 10,0·a₀ + 55,0·a₁')
    assert 'El ajuste llega a 800 Mbps en x = ' + res['destacado']['valor'] in res['pasos'][-1]['texto']


def test_potencial_y_sin_pronosticos():
    """La potencial no llega al umbral (destacado: E), pero no puede decir
    "no hace falta" sin reservas: su E es unas 71 veces el de la
    exponencial. Sin puntos a pronosticar igual se decide: el cruce se busca
    sobre la curva, hasta donde llegaría una ampliación pedida hoy."""
    res = respuesta({'metodo': 'potencial'})
    assert res['destacado']['titulo'] == 'Error cuadrático E'
    assert res['destacado']['estado'] == vista.AVISO
    assert res['decision'] == ('Con ŷ = 384,23·x^(0,18794), el ajuste queda por debajo de 800 Mbps desde el último '
                               'dato hasta x = 24,0 (el mayor x pronosticado): con este ajuste no haría falta pedir la ampliación. Ojo: su E es '
                               'unas 71 veces el de la exponencial (4774,9 contra 67,504). Este ajuste sigue mal a '
                               'los datos: conviene decidir con la exponencial.')
    assert 'no hace falta' not in res['decision']
    sin = respuesta({'metodo': 'exponencial', 'pronostico': ''})
    assert sin['problemas'] == [] and sin['destacado']['titulo'] == 'Error cuadrático E'
    assert sin['decision'].startswith('Con ŷ = 392,27·e^(0,04785·x), el ajuste queda por debajo de 800 Mbps desde el '
                                      'último dato hasta x = 13,0 (el '
                                      'último dato más el plazo de entrega: cuando llegaría una ampliación pedida '
                                      'hoy): por ahora no hace falta pedir la ampliación.')


def test_los_problemas_traen_su_campo():
    """Cada problema marca el campo de la página que lo causó, también en
    los ajustes, que tienen sus propios campos."""
    assert campos_y_codigos(respuesta({'xe': 'xyz'})) == [('xe', r.NUMERO_NO_VALIDO)]
    assert campos_y_codigos(respuesta({'x': '0 5 5 25'})) == [('x', r.X_REPETIDAS)]
    assert campos_y_codigos(respuesta({'y': '38 46 71'})) == [('y', r.DATOS_INSUFICIENTES)]
    assert campos_y_codigos(respuesta({'x': '0', 'y': '38'})) == [('x', r.FUERA_DE_RANGO)]
    assert campos_y_codigos(respuesta({'xe': '30'})) == [('xe', r.EXTRAPOLACION)]
    assert respuesta({'xe': '30'})['destacado']['estado'] == vista.AVISO
    ajuste = {'metodo': 'exponencial', 'pronostico': ''}
    con_cero = dict(ajuste, x_ajuste='1 2 3', y_ajuste='412 0 455')
    assert campos_y_codigos(respuesta(con_cero)) == [('y_ajuste', r.LOGARITMO_NO_POSITIVO)]
    assert campos_y_codigos(respuesta(dict(ajuste, x_ajuste='1 2 3'))) == [('x_ajuste', r.DATOS_INSUFICIENTES)]
    assert campos_y_codigos(respuesta(dict(ajuste, plazo='-1'))) == [('plazo', r.FUERA_DE_RANGO)]
    polinomio = {'metodo': 'polinomio', 'grado': '3', 'x_ajuste': '1 2 3 4', 'y_ajuste': '1 4 9 16'}
    assert campos_y_codigos(respuesta(polinomio)) == [('x_ajuste', r.DATOS_INSUFICIENTES)]
    potencial = {'metodo': 'potencial', 'pronostico': '0 11'}
    assert campos_y_codigos(respuesta(potencial)) == [('pronostico', r.LOGARITMO_NO_POSITIVO)]


def _mensaje(problema):
    return vista.problema_a_datos(problema, ',')['mensaje']


def test_textos_de_los_problemas_de_la_unidad():
    """Los problemas de la unidad tienen su texto propio (no el genérico)."""
    repetidas = correr(ip.lagrange([0.0, 5.0, 0.0], [1.0, 2.0, 3.0], 1.0)).error_validacion
    assert _mensaje(repetidas) == 'X repetidas: en la columna x, las filas 1 y 3 tienen la misma x.'
    pocos = correr(ip.minimos_cuadrados([1.0, 2.0], [1.0, 2.0], ip.AJUSTE_LINEAL)).error_validacion
    assert _mensaje(pocos) == ('Datos insuficientes: para ajustar una recta hacen falta al menos 3 datos y '
                               'hay 2.')
    abscisas = correr(ip.minimos_cuadrados([1.0, 1.0, 1.0, 2.0], [1.0, 2.0, 3.0, 4.0], ip.AJUSTE_POLINOMIAL,
                                           2)).error_validacion
    assert _mensaje(abscisas) == ('Datos insuficientes: para ajustar un polinomio de grado 2 hacen falta al '
                                  'menos 3 x distintas y hay 2.')
    logaritmo = correr(ip.minimos_cuadrados([1.0, 2.0, 3.0], [1.0, 0.0, 3.0], ip.AJUSTE_EXPONENCIAL)).error_validacion
    assert _mensaje(logaritmo) == 'Logaritmo de un valor no positivo: 1 valor ≤ 0, en fila 2 (y).'
    afuera = correr(ip.minimos_cuadrados(MESES, TRAFICO, ip.AJUSTE_LINEAL, 1, [11.0, 12.5])).advertencias[0]
    assert _mensaje(afuera) == 'Extrapolación: x = 11,0 y 12,5 caen fuera de los datos, que van de 1,0 a 10,0.'
    sin_b = Problema(r.NO_CALCULABLE, r.SIN_COEFICIENTES_ORIGINALES, '', {})
    assert _mensaje(sin_b) == ("Coeficientes en las unidades originales no representables: b = e^(b') no se "
                               'puede representar en doble precisión.')
    desarrollo = correr(ip.lagrange([1.7e9, 1.7e9 + 300.0, 1.7e9 + 600.0, 1.7e9 + 900.0], [1.0, 3.0, 2.0, 5.0],
                                    1.7e9 + 100.0)).no_calculable[0]
    assert _mensaje(desarrollo).startswith('Coeficientes en las unidades originales no representables: el '
                                           'polinomio desarrollado')
    for codigo, lista, datos_problema in [(r.NINGUNA_CIFRA, r.MOTIVO_CORTE, {'error': 0.44}),
                                          (r.POCAS_CIFRAS, r.ADVERTENCIA, {'error': 3e-7})]:
        texto = _mensaje(Problema(lista, codigo, 'ecuaciones normales', datos_problema))
        assert 'error relativo de los coeficientes ≈ ' in texto and not texto.startswith(codigo + ',')


def test_texto_del_desbordamiento():
    """El ítem "desbordamiento" de esta unidad está en resultado.REGISTRO,
    así que el conector registra su texto propio."""
    problema = correr(ip.lagrange([0.0, 1e200, 2e200], [1.0, 2.0, 3.0], 1e200)).motivo_corte
    assert problema.clave() == (r.MOTIVO_CORTE, r.DESBORDAMIENTO, ip.VARIANTE)
    assert unidad_interpolacion.catalogo.tiene_mensaje(problema.clave())
    assert _mensaje(problema) == ('Desbordamiento o resultado no numérico: un cálculo intermedio dio un valor no '
                                  'finito (Lᵢ(x), fila 1).')


def test_la_decision_de_interpolacion_habla_del_punto_evaluado():
    """Con un x* fuera de los datos, la decisión avisa la
    extrapolación y no decide; con un umbral alcanzado, alcanza un punto."""
    fuera = respuesta({'xe': '30'})['decision']
    assert fuera.startswith('P(30,0) ≈ 71,5 queda por debajo del umbral de 80 %, pero x = 30,0 está fuera de los '
                            'datos (van de 0,0 a 25,0): es una extrapolación')
    assert 'No sirve para completar el hueco ni para decidir si se abre un incidente' in fuera
    assert 'se abre un incidente para revisar' in respuesta({'xe': '15', 'umbral': '60'})['decision']
    # P(10) < 62 ≤ P(15): con x* = 10 la decisión no puede hablar del hueco entero.
    diez = respuesta({'umbral': '62'})['decision']
    assert 'Esto vale solo para x = 10,0' in diez and 'si alguno llega a 62 %, se abre un incidente' in diez


def test_la_decision_de_los_ajustes_mira_el_ultimo_dato():
    """Si el tráfico ya pasa el
    umbral en el último dato, la ampliación ya hace falta; aviso cuando la
    fecha de pedido ya pasó, y "pedirla ya" si cae en el último dato."""
    # El dato medido en x = 10 (633) ya pasa 550: la recta llegó en x ≈ 6,9.
    dentro = respuesta({'metodo': 'recta', 'pronostico': '5 8 9', 'umbral_ajuste': '550'})
    assert dentro['problemas'] == []
    assert dentro['decision'].startswith('Con ŷ = 380,13 + 24,558·x, el tráfico ya pasa 550 Mbps (en el último dato, '
                                         'x = 10,0, el medido es 633,0 y el ajuste da ŷ ≈ 625,71), y el ajuste '
                                         'llega a 550 Mbps en x ≈ 6,9171 (el pedido vencía en x ≈ 3,9171): la '
                                         'ampliación ya hace falta. Pedida ahora, con un plazo de entrega de 3,0 meses, '
                                         'llega en x = 13,0.')
    assert 'extrapolación' not in dentro['decision'] and dentro['destacado']['estado'] == vista.AVISO
    # La exponencial llega a 650 en x ≈ 10,554: el pedido (x ≈ 7,55) ya pasó.
    tarde = respuesta({'metodo': 'exponencial', 'umbral_ajuste': '650'})
    assert tarde['destacado']['valor'].startswith('10,554') and tarde['destacado']['estado'] == vista.AVISO
    assert ('la ampliación se tendría que haber pedido en x ≈ 7,5545 (10,554 − 3,0), antes del último dato (x = '
            '10,0). Ya es tarde: pedida ahora, llega en x = 13,0, y el ajuste pasa 650 Mbps desde x ≈ 10,554.'
            in tarde['decision'])
    # Datos exactamente lineales (ŷ = 10·x): llega a 130 en x = 13, y el
    # pedido cae justo en el último dato: hay que pedirla ya.
    justo = respuesta({'metodo': 'recta', 'x_ajuste': '1 2 3 4 5 6 7 8 9 10',
                       'y_ajuste': '10 20 30 40 50 60 70 80 90 100', 'umbral_ajuste': '130', 'pronostico': ''})
    assert justo['destacado']['valor'] == '13,0'
    assert ('la ampliación se pide en x = 10,0 (13 − 3,0), que es el último dato: hay que pedirla ya.'
            in justo['decision'])
    # Con tiempo, el ejemplo: sin reserva ni aviso.
    a_tiempo = respuesta({'metodo': 'exponencial'})
    assert a_tiempo['destacado']['estado'] == vista.OK and 'Ojo' not in a_tiempo['decision']


def test_la_referencia_es_el_ajuste_mas_simple_cerca_del_mejor():
    """La reserva compara con el ajuste más simple cuyo E queda a menos de un
    10 % del menor: con el tráfico, la exponencial (67,50) y no el grado 3
    (65,46), que baja E apenas un 1,2 %."""
    otros = [['la recta', 245.95], ['la exponencial', 67.50], ['la potencial', 4774.9],
             ['el polinomio de grado 2', 66.28], ['el polinomio de grado 3', 65.46]]
    assert unidad_interpolacion._referencia(otros) == ['la exponencial', 67.50]
    assert unidad_interpolacion._referencia([]) is None
    assert unidad_interpolacion._veces(3.64, ',') == '3,6'
    assert unidad_interpolacion._veces(70.74, ',') == '71'
    assert unidad_interpolacion._veces(1234.5, ',') == '1234'
    # Con datos exactamente lineales, la recta pasa por los datos (E = 0).
    exacta = respuesta({'metodo': 'exponencial', 'x_ajuste': '1 2 3 4 5', 'y_ajuste': '10 20 30 40 50',
                        'pronostico': '6'})['decision']
    assert 'Ojo: la recta pasa exactamente por los datos (E = 0)' in exacta


def test_la_teoria_de_los_textos_es_la_de_las_diapositivas():
    """Teoría de los textos, como en las diapositivas:
    - la exponencial y la potencial no minimizan E (U5, p. 27);
    - se obtienen a y b' = ln b, y luego b = e^(b') (pp. 28 y 30);
    - "error de cada dato" (p. 18);
    - con dos x iguales falla el denominador;
    - los nombres de los métodos (p. 17)."""
    exponencial = respuesta({'metodo': 'exponencial'})
    resumen = exponencial['grafico']['resumen']
    assert 'recta de mínimos cuadrados de ln y contra x, que minimiza Σ (ln yᵢ − ln ŷᵢ)², no E' in resumen
    assert "(b' = ln b = a₀, a = a₁); b = e^(b') = 392,26632056487045." in exponencial['pasos'][-1]['texto']
    assert 'contra ln x' in respuesta({'metodo': 'potencial'})['grafico']['resumen']
    recta = respuesta({'metodo': 'recta'})
    assert recta['grafico']['resumen'].startswith('Los datos, la curva que minimiza E = Σ (yᵢ − ŷᵢ)²')
    assert "b'" not in recta['pasos'][-1]['texto']
    assert 'error del dato e = y − ŷ = 7,309090909090912 (residuo)' in recta['pasos'][0]['texto']
    repetidas = respuesta({'x': '0 5 5 25'})['problemas'][0]
    assert repetidas['sugerencia'].startswith('Con dos x iguales, el denominador de Lᵢ (xᵢ − xⱼ) y el de la '
                                              'diferencia dividida (xᵢ₊ₖ − xᵢ) valen 0.')
    assert ip.COLUMNAS_LAGRANGE[3:6] == ['Πⱼ≠ᵢ(x − xⱼ)', 'Πⱼ≠ᵢ(xᵢ − xⱼ)', 'f(xᵢ)/Πⱼ≠ᵢ(xᵢ − xⱼ)']
    assert correr(ip.lagrange(T_CPU, CPU, 10.0)).metodo == 'Polinomio de Lagrange'
    assert correr(ip.newton(T_CPU, CPU, 10.0)).metodo == 'Polinomio de Newton (diferencias divididas)'
    assert correr(ip.minimos_cuadrados([1.0, 2.0, 3.0], [1.0, 2.0, 4.0], ip.AJUSTE_LINEAL, 1)).metodo == \
        'Mínimos cuadrados: lineal'


def colores_de_las_clases():
    """Clase de color → token que pinta su trazo, leído de css/unidades.css
    (por ejemplo, 'actual' → '--serie-2')."""
    with open(os.path.join(RAIZ, 'css', 'unidades.css'), encoding='utf-8') as archivo:
        css = archivo.read()
    return dict(re.findall(r'^\.([\w-]+) \{ stroke: var\((--[\w-]+)\)', css, re.MULTILINE))


@pytest.mark.parametrize('cambios', [{'metodo': 'recta'}, {'metodo': 'polinomio', 'grado': '1'},
                                     {'metodo': 'polinomio', 'grado': '2'}, {'metodo': 'polinomio', 'grado': '3'},
                                     {'metodo': 'exponencial'}, {'metodo': 'potencial'}])
def test_cada_entrada_de_la_leyenda_de_los_ajustes_tiene_su_color(cambios):
    """Prueba funcional: «ajuste» y «error del dato del paso» salían los dos
    en bermellón ('actual' se pinta con --serie-2, como la curva). El
    residuo y el cruce del último paso van en amarillo (serie-8), y ninguna
    entrada de la leyenda comparte color con otra."""
    res = respuesta(cambios)
    leyenda = {entrada['texto']: entrada['clase'] for entrada in res['grafico']['leyenda']}
    assert leyenda['ajuste'] == 'serie-2'
    assert leyenda['error del dato del paso (residuo)'] == unidad_interpolacion.CLASE_DEL_RESIDUO == 'serie-8'
    colores = colores_de_las_clases()
    tokens = [colores[clase] for clase in leyenda.values()]
    assert len(set(tokens)) == len(tokens), leyenda
    # En cada paso, el residuo (y en el último, el cruce) va en serie-8;
    # ninguna forma usa 'actual'.
    pasos = res['geometria']['grafico']['pasos']
    for formas in pasos:
        clases = {forma['clase'] for forma in formas}
        assert 'actual' not in clases and clases <= {'serie-8', 'previo', 'intervalo'}
    assert all('serie-8' in {forma['clase'] for forma in formas} for formas in pasos[:-1])
    if 'el ajuste llega al umbral' in leyenda:
        assert {forma['clase'] for forma in pasos[-1]} >= {'serie-8', 'intervalo'}


# ---------------------------------------------------------------------------
# Casos de decisión. Regla común: antes de decidir, que el resultado sea posible y
# que no dependa de detalles arbitrarios de la entrada; si no, la decisión
# dice por qué no decide, y nunca en verde.
# ---------------------------------------------------------------------------

def _decision_y_destacado(res):
    return res['decision'], res['destacado']['titulo'], res['destacado']['valor'], res['destacado']['estado']


def test_el_pedido_no_depende_de_la_lista_de_pronosticos():
    """Con la exponencial y un umbral de 700, "11 12" no puede decir "no hace
    falta ampliar" y "11 12 13", "hay que pedirla ya". Con la recta y
    "12 24", no puede pedir en x = 21, 6 meses tarde. El cruce sale de la
    curva: la decisión es la misma con cualquier lista."""
    exponencial = {'metodo': 'exponencial', 'umbral_ajuste': '700'}
    listas = ['11 12', '11 12 13', '', '11 13 15 17 19 21 23 25', '30']
    decisiones = [_decision_y_destacado(respuesta(dict(exponencial, pronostico=lista))) for lista in listas]
    assert all(d == decisiones[0] for d in decisiones)
    decision, titulo, valor, estado = decisiones[0]
    assert titulo == 'x donde el ajuste llega a 700 Mbps' and valor.startswith('12,103') and estado == vista.AVISO
    assert 'se tendría que haber pedido en x ≈ 9,1032 (12,103 − 3,0)' in decision and 'Ya es tarde' in decision
    assert es_el_menor_double_que_llega(exponencial, _numero(valor), 700.0)
    # La recta llega a 800 en x ≈ 17,097, con "12 24" o con la lista del ejemplo.
    espaciados = respuesta({'metodo': 'recta', 'pronostico': '12 24'})
    assert _decision_y_destacado(espaciados) == _decision_y_destacado(respuesta({'metodo': 'recta'}))
    assert 'se pide a más tardar en x ≈ 14,097 (17,097 − 3,0)' in espaciados['decision']


def test_datos_que_ya_pasaron_el_umbral_y_tendencia_que_baja():
    """Con datos que ya pasaron 800, la ampliación ya
    hace falta (no "se tendría que haber pedido en x = 8"); con datos que
    bajan, no se pide ampliación; con un umbral negativo, no se decide."""
    sube = {'metodo': 'recta', 'y_ajuste': '700 720 745 760 790 805 830 850 870 885'}
    ya = respuesta(sube)
    assert ya['decision'].startswith('Con ŷ = 680 + 21·x, el tráfico ya pasa 800 Mbps (en el último dato, x = 10,0, el '
                                     'medido es 885,0 y el ajuste da ŷ ≈ 890), y el ajuste llega a 800 Mbps en x ≈ '
                                     '5,7143 (el pedido vencía en x ≈ 2,7143): la ampliación ya hace falta.')
    assert ya['destacado']['estado'] == vista.AVISO
    assert es_el_menor_double_que_llega(sube, _numero(ya['destacado']['valor']), 800.0)
    # ŷ = 1000 − 10·x: hoy pasa 800, pero baja. No se pide ampliación ni se decide.
    baja = respuesta({'metodo': 'recta', 'y_ajuste': '990 980 970 960 950 940 930 920 910 900'})
    assert baja['decision'] == ('Con ŷ = 1000 − 10·x, el tráfico ya pasa 800 Mbps (en el último dato, x = 10,0, el '
                                'medido es 900,0 y el ajuste da ŷ ≈ 900), pero el ajuste baja: un pronóstico que '
                                'baja no pide una ampliación. Se decide con los próximos datos.')
    assert baja['destacado']['estado'] == vista.AVISO
    # Datos que bajan y ya están debajo de 800: no llega, con cualquier lista.
    debajo = {'metodo': 'recta', 'y_ajuste': '950 930 905 890 860 845 820 800 785 760'}
    for lista in ['2 5 11 12', '11 12 13 14 15 16 17 18 19 20 21 22 23 24']:
        texto = respuesta(dict(debajo, pronostico=lista))['decision']
        assert texto.startswith('Con ŷ = 970,33 − 21,061·x, el ajuste baja y queda por debajo de 800 Mbps '
                                'desde el último dato hasta x = ')
        assert 'no hace falta pedir la ampliación' in texto and 'ya hace falta' not in texto
    negativo = respuesta(dict(sube, umbral_ajuste='-5'))
    assert negativo['decision'].startswith('No se decide: el umbral tiene que ser un tráfico positivo, y es -5 Mbps.')
    assert negativo['destacado']['estado'] == vista.AVISO


@pytest.mark.parametrize('lista, x', [('11 1e6', '1000000,0'), ('1e6 11 20', '1000000,0')])
def test_con_un_pronostico_que_desborda_no_se_decide(lista, x):
    """Con la exponencial y "11 1e6", ŷ(10⁶) desborda: el destacado no puede
    quedar en verde ni decir "no hace falta ampliar"; con "1e6 11 20", no
    puede decir "sin puntos a pronosticar". No se decide, y lo dice."""
    res = respuesta({'metodo': 'exponencial', 'pronostico': lista})
    assert (r.DESBORDAMIENTO in [p['codigo'] for p in res['problemas']])
    assert res['decision'].startswith('No se puede decidir: con ŷ = 392,27·e^(0,04785·x), el pronóstico en x = '
                                      + x + ' no se puede representar en doble precisión (desborda)')
    assert res['destacado']['estado'] == vista.AVISO and 'hace falta' not in res['decision']
    assert ('los que siguen en la lista no se calcularon' in res['decision']) == lista.startswith('1e6')


def test_la_interpolacion_no_decide_en_un_nodo_ni_fuera_de_0_a_100():
    """Con x* = 5, una muestra medida, no puede decir que "completa el hueco,
    marcado como estimado"; con P(15) = −0,95 % de CPU, no queda en verde."""
    nodo = respuesta({'xe': '5'})
    assert nodo['destacado']['valor'] == '46,0' and nodo['destacado']['estado'] == vista.AVISO
    assert nodo['decision'].startswith('x = 5,0 es un dato medido (y = 46,0): P(5,0) reproduce la medición, no la '
                                       'estima, así que no completa ningún hueco.')
    assert 'marcado como estimado' not in nodo['decision'] and 'incidente' not in nodo['decision']
    negativa = respuesta({'x': '0 5 10 20 25 30', 'y': '5 2 0 0 3 6', 'xe': '15'})
    assert negativa['destacado']['valor'] == '-0,95' and negativa['destacado']['estado'] == vista.AVISO
    assert negativa['decision'].startswith('P(15,0) ≈ -0,95 está fuera de lo posible para el uso de CPU (de 0 a '
                                           '100 %)')
    assert 'no se decide nada' in negativa['decision'] and 'completa el hueco' not in negativa['decision']
    # Por arriba de 100 %, lo mismo; dentro de 0 a 100, como siempre.
    arriba = respuesta({'x': '0 5 10 20 25 30', 'y': '95 98 100 100 97 94', 'xe': '15'})
    assert 'fuera de lo posible' in arriba['decision'] and arriba['destacado']['estado'] == vista.AVISO
    assert respuesta({})['destacado']['estado'] == vista.OK


@pytest.mark.parametrize('cambios, campo', [({'x': '0 5 15 20 25', 'y': '38 46 60 66'}, 'y'),
                                            ({'x': '0 5 15', 'y': '38 46 60 66'}, 'x'),
                                            ({'metodo': 'recta', 'x_ajuste': '1 2 3'}, 'x_ajuste'),
                                            ({'metodo': 'exponencial', 'y_ajuste': '412 430'}, 'y_ajuste')])
def test_x_e_y_de_distinta_cantidad_es_un_error(cambios, campo):
    """Si x e y no tienen la misma cantidad de valores, la lista más corta
    no se completa (el aviso señalaría filas que no son las que faltan): es
    un error en la lista más corta, y no se calcula nada."""
    res = respuesta(cambios)
    assert campos_y_codigos(res) == [(campo, r.DATOS_INSUFICIENTES)]
    assert res['destacado'] is None and res['decision'] == ''
    pedido = dict(EJEMPLO, **cambios)
    nombre_x = 'x_ajuste' if 'x_ajuste' in cambios or 'y_ajuste' in cambios else 'x'
    nombre_y = 'y_ajuste' if nombre_x == 'x_ajuste' else 'y'
    cantidad_x = len(pedido[nombre_x].split())
    cantidad_y = len(pedido[nombre_y].split())
    valores = lambda n: str(n) + (' valor' if n == 1 else ' valores')  # noqa: E731
    assert res['problemas'][0]['mensaje'] == ('Datos insuficientes: x tiene ' + valores(cantidad_x) + ' e y tiene '
                                              + valores(cantidad_y) + '.')


# ---------------------------------------------------------------------------
# La decisión queda neutra si los datos no son
# posibles en el escenario. El cálculo, la tabla y el gráfico se muestran
# igual; solo cambia la decisión, y el destacado pasa a aviso.
# ---------------------------------------------------------------------------

def _se_muestra_el_calculo(res, filas):
    """La tabla (con sus filas), los pasos y el gráfico están, sin problemas
    de validación: el control del escenario no corta el cálculo."""
    assert res['tabla'] is not None and len(res['tabla']['filas']) == filas
    assert len(res['pasos']) == filas and res['grafico'] is not None
    assert [p['codigo'] for p in res['problemas'] if p['codigo'] != r.EXTRAPOLACION] == []
    assert contrato.revisar_valores(res, True) is None


@pytest.mark.parametrize('metodo', ['lagrange', 'newton'])
def test_la_cpu_fuera_de_0_a_100_no_decide(metodo):
    """Hueco de CPU. Con y = -50 46 71 74 no puede quedar en verde con
    P(10) ≈ 81,7 y «se abre un incidente»; con un umbral de -5 o de 150,
    tampoco puede decidir. Cada y medida y el umbral tienen que ser usos de
    CPU posibles (0 a 100 %); si no, la decisión dice cuál está fuera y no se toma."""
    negativa = respuesta({'metodo': metodo, 'y': '-50 46 71 74'})
    _se_muestra_el_calculo(negativa, 4)
    assert negativa['destacado']['valor'] == '81,7' and negativa['destacado']['estado'] == vista.AVISO
    assert negativa['destacado']['detalle'].endswith('Hay datos fuera de 0 a 100 %: no son usos de CPU posibles.')
    assert negativa['decision'] == ('No se decide: en la columna y, la fila 1 (y = -50,0) está fuera de 0 a 100 %: '
                                    'no es un uso de CPU posible. Con esos datos, P(10,0) ≈ 81,7 no dice nada '
                                    'sobre la CPU del hueco: revisalos.')
    # Dos datos fuera (uno por debajo y otro por arriba): se nombra el primero.
    dos = respuesta({'metodo': metodo, 'y': '-50 46 71 140'})
    assert dos['decision'].startswith('No se decide: en la columna y, la fila 1 (y = -50,0) y 1 valor más están '
                                      'fuera de 0 a 100 %: no son usos de CPU posibles.')
    for umbral in ['-5', '150']:
        res = respuesta({'metodo': metodo, 'umbral': umbral})
        _se_muestra_el_calculo(res, 4)
        assert res['destacado']['valor'] == '55,3' and res['destacado']['estado'] == vista.AVISO
        assert res['decision'] == ('No se decide: un umbral de alerta de ' + umbral + ' % está fuera de 0 a 100 %: '
                                   'no es un uso de CPU posible. Escribí un umbral entre 0 y 100.')
        assert 'incidente' not in res['decision'] and 'no hay alerta' not in res['decision']


@pytest.mark.parametrize('metodo', ['lagrange', 'newton'])
def test_con_datos_del_escenario_la_interpolacion_sigue_decidiendo(metodo):
    """Los bordes 0 y 100 % son usos de CPU posibles: con ellos se decide como
    siempre. Con el ejemplo, en verde; con un umbral de 50, el incidente."""
    ejemplo = respuesta({'metodo': metodo})
    assert ejemplo['destacado']['estado'] == vista.OK and 'no hay alerta' in ejemplo['decision']
    assert 'se abre un incidente' in respuesta({'metodo': metodo, 'umbral': '50'})['decision']
    bordes = respuesta({'metodo': metodo, 'y': '0 46 71 100', 'umbral': '100'})
    assert not bordes['decision'].startswith('No se decide')
    assert respuesta({'metodo': metodo, 'umbral': '0'})['decision'].startswith('P(10,0) ≈ 55,3 llega al umbral de 0')


@pytest.mark.parametrize('metodo, grado', [('recta', '1'), ('polinomio', '2'), ('polinomio', '3')])
def test_el_trafico_que_no_es_positivo_no_decide(metodo, grado):
    """Tendencia del tráfico. Con y = -412 431 … 633, la recta no puede decir
    «Ya es tarde: pedida ahora…». El tráfico medido y el umbral tienen que ser
    positivos; si no, la decisión dice cuál no lo es y no se toma. (La
    exponencial y la potencial ya rechazan y ≤ 0 al validar, porque toman
    ln y; el plazo negativo es un error del formulario.)"""
    trafico = '-412 431 455 470 502 521 548 579 601 633'
    res = respuesta({'metodo': metodo, 'grado': grado, 'y_ajuste': trafico})
    _se_muestra_el_calculo(res, 11)
    assert res['destacado']['titulo'] == 'Error cuadrático E' and res['destacado']['estado'] == vista.AVISO
    assert res['decision'] == ('No se decide: el tráfico medido tiene que ser positivo, pero en la columna y, la '
                               'fila 1 (y = -412,0) no lo es. Con esos datos, el ajuste no describe el tráfico del '
                               'enlace: revisalos.')
    assert 'pedida ahora' not in res['decision'] and 'hace falta' not in res['decision']
    # Un tráfico de 0 tampoco es positivo; con dos, se nombra el primero.
    dos = respuesta({'metodo': metodo, 'grado': grado, 'y_ajuste': '0 431 455 470 502 521 548 579 601 -633'})
    assert 'la fila 1 (y = 0,0) y 1 valor más no lo son.' in dos['decision']
    for umbral in ['0', '-5']:
        sin_umbral = respuesta({'metodo': metodo, 'grado': grado, 'umbral_ajuste': umbral})
        _se_muestra_el_calculo(sin_umbral, 11)
        assert sin_umbral['decision'] == ('No se decide: el umbral tiene que ser un tráfico positivo, y es ' + umbral
                                          + ' Mbps. Escribí un umbral mayor que 0.')
        assert sin_umbral['destacado']['estado'] == vista.AVISO
    # Con datos del escenario, decide como siempre.
    assert 'la ampliación se pide a más tardar en x ≈ ' in respuesta({'metodo': metodo, 'grado': grado})['decision']
    assert campos_y_codigos(respuesta({'metodo': metodo, 'grado': grado, 'plazo': '-1'})) == \
        [('plazo', r.FUERA_DE_RANGO)]


def test_la_teoria_de_la_pagina_cita_las_diapositivas_y_dice_cifras_exactas():
    """La página cita las diapositivas de la Unidad 5,
    da el caso base de las diferencias divididas y las hipótesis del error,
    no dice que el producto sea chico entre los nodos (con un hueco ancho no
    lo es: |∏| en x = 12,5 es 8789, más que en x = 27) y compara los E con
    las cifras que da la página (la recta, 3,6 a 3,8 veces; la potencial,
    unas 71 veces la exponencial)."""
    with open(os.path.join(RAIZ, 'interpolacion.html'), encoding='utf-8') as archivo:
        pagina = archivo.read()
    for texto in ['Diapositivas de la Unidad 5, p. 7.', 'Diapositivas de la Unidad 5, p. 9,',
                  'el fenómeno de Runge, pp. 11 a 15', 'Diapositivas de la Unidad 5, pp. 18 a 30',
                  '\\(f[x_i] = f(x_i)\\)', 'vale 0 en cada nodo', 'las diapositivas no lo enuncian',
                  'el polinomio puede oscilar fuerte', 'entre 3,6 y 3,8 veces',
                  'unas 71 veces el de la exponencial', '\\(P(x^*)\\) queda fuera de 0 a 100 %',
                  'Para leer el resultado (esto ya no está en las diapositivas)']:
        assert texto in pagina, texto
    for texto in ['casi 4 veces', 'unas 19 veces', 'aplicación, no teoría', 'es chico entre los nodos',
                  'sale de 0 a 100', 'El sitio busca']:
        assert texto not in pagina, texto
    # El producto del término de error, con los nodos del ejemplo.
    nodos = [0.0, 5.0, 20.0, 25.0]
    def producto(x):
        valor = 1.0
        for nodo in nodos:
            valor *= x - nodo
        return abs(valor)
    assert producto(12.5) > producto(27.0)


def test_la_potencial_dice_que_queda_por_debajo_sin_leerse_al_reves():
    """'No llega a 800 hasta x = 24,0' se lee como 'llega recién en 24'
    (ŷ(24) ≈ 698): dice que queda por debajo hasta ese x, con la unidad
    del campo."""
    res = respuesta({'metodo': 'potencial'})
    assert res['destacado']['detalle'] == ('ŷ = 384,23·x^(0,18794). Queda por debajo de 800 Mbps desde el último '
                                           'dato hasta x = 24,0.')
    assert 'no llega a' not in res['decision'].lower()
