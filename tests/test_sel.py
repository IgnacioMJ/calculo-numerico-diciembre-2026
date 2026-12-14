# test_sel.py — Pruebas de motor/sel.py: eliminación gaussiana con pivoteo
# parcial, Jacobi, Gauss-Seidel, SOR y la red de servidores.
#
# Qué verifica:
#   - Jacobi, Gauss-Seidel y SOR contra la planilla privada A, hoja 5, celda
#     por celda y bit a bit (valores, error, SIGO/FIN y cantidad de barridos).
#     La referencia está en privado/referencias/privada_a.json, que git ignora:
#     se busca en la raíz del repositorio y en sus carpetas padre (un worktree
#     vive dentro del repositorio principal). Si no está (la CI), esas
#     pruebas figuran como omitidas, con el motivo;
#   - los cuatro métodos contra implementaciones independientes: NumPy
#     (numpy.linalg.solve y la forma matricial x = Tx + c de las diapositivas,
#     p. 27 y 28) y la solución exacta con fracciones (fractions.Fraction);
#   - el TP4 (Ej. 1, 3, 7 y 8), contra las soluciones de sus enunciados o la
#     exacta con fracciones;
#   - la red de servidores: la solución exacta, la
#     validación previa (sumas exactas desde el texto, salida chica, chequeo
#     estructural) y la utilización de cada nodo;
#   - los casos que tienen que fallar, cada uno con el motivo correcto.
# NumPy se usa solo acá, nunca en el motor.

import math
import os
import struct
from fractions import Fraction

import pytest

from motor import iterativo
from motor import resultado as r
from motor import sel

# NumPy es opcional en la PC (requirements-pc.txt no lo trae): sin él, solo
# se omiten las pruebas que lo usan, con el motivo, nunca se aprueban.
try:
    import numpy as np
except ImportError:
    np = None
requiere_numpy = pytest.mark.skipif(np is None, reason='sin NumPy: comparación independiente no disponible')

# Raíz del repositorio (la carpeta padre de tests/).
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------------------
# Ayudantes
# ---------------------------------------------------------------------------

def correr(generador):
    """Recorre un método del motor (un generador) y devuelve su Resultado.
    Controla de paso que cada avance sea un par (hechos, total) de enteros
    con 0 < hechos ≤ total."""
    while True:
        try:
            hechos, total = next(generador)
        except StopIteration as fin:
            return fin.value
        assert isinstance(hechos, int) and isinstance(total, int)
        assert 0 < hechos <= total


def bits(x):
    """Patrón de 64 bits de un double (para comparar bit a bit)."""
    return struct.pack('>d', x)


def double_de_hex(texto):
    """Double desde el patrón hexadecimal de las referencias (big endian)."""
    return struct.unpack('>d', bytes.fromhex(texto))[0]


def exacta(a, b):
    """Solución exacta de Ax = b con fracciones (eliminación de Gauss-Jordan
    sobre los valores exactos de los doubles), como referencia independiente.
    Los datos se toman como el sistema guardado: Fraction(x) es el valor
    exacto de cada double."""
    n = len(a)
    m = [[Fraction(a[i][j]) for j in range(n)] + [Fraction(b[i])] for i in range(n)]
    for k in range(n):
        p = next(i for i in range(k, n) if m[i][k] != 0)
        m[k], m[p] = m[p], m[k]
        for i in range(n):
            if i != k and m[i][k] != 0:
                factor = m[i][k] / m[k][k]
                m[i] = [m[i][j] - factor * m[k][j] for j in range(n + 1)]
    return [m[i][n] / m[i][i] for i in range(n)]


def error_contra_exacta(x, solucion):
    """‖x − solución‖∞ calculada con fracciones (sin redondeo)."""
    return float(max(abs(Fraction(x[i]) - solucion[i]) for i in range(len(x))))


def iterar_con_numpy(a, b, omega, ema, comparacion, maximo, jacobi):
    """Implementación independiente de los iterativos con la forma matricial
    de las diapositivas (Métodos Iterativos, p. 10 y 27-28), con A = D − L − U:
      - Jacobi: x⁽ᵏ⁾ = D⁻¹(L + U)x⁽ᵏ⁻¹⁾ + D⁻¹b;
      - SOR (y Gauss-Seidel con ω = 1): (D − ωL)x⁽ᵏ⁾ = [(1 − ω)D + ωU]x⁽ᵏ⁻¹⁾ + ωb.
    Devuelve la lista de (x⁽ᵏ⁾, error) desde k = 1 hasta el corte. Los
    productos y las sumas los hace NumPy en otro orden, así que se compara
    con tolerancia, no bit a bit."""
    A = np.array(a, dtype=float)
    B = np.array(b, dtype=float)
    D = np.diag(np.diag(A))
    L = -np.tril(A, -1)
    U = -np.triu(A, 1)
    x = np.zeros(len(b))
    filas = []
    for _ in range(maximo):
        if jacobi:
            nuevo = np.linalg.solve(D, (L + U) @ x + B)
        else:
            nuevo = np.linalg.solve(D - omega * L, ((1 - omega) * D + omega * U) @ x + omega * B)
        error = float(np.max(np.abs(nuevo - x)))
        filas.append((nuevo, error))
        x = nuevo
        if (error < ema) if comparacion == sel.MENOR else (error <= ema):
            break
    return filas


def columna_x(resultado):
    """La última fila de una tabla de iterativos: (x, error, observación)."""
    fila = resultado.filas[-1]
    n = len(resultado.columnas) - 3
    return fila[1:1 + n], fila[1 + n], fila[2 + n]


# ---------------------------------------------------------------------------
# Planilla privada A, hoja 5 (referencia privada)
# ---------------------------------------------------------------------------

def _buscar_referencia_privada(nombre):
    """Ruta de privado/referencias/<nombre> en la raíz del repositorio o en
    una carpeta padre (hasta 4 niveles: un worktree de git puede estar
    dentro del repositorio principal). None si no está."""
    carpeta = RAIZ
    for _ in range(5):
        ruta = os.path.join(carpeta, 'privado', 'referencias', nombre)
        if os.path.isfile(ruta):
            return ruta
        carpeta = os.path.dirname(carpeta)
    return None


RUTA_PRIVADA_A = _buscar_referencia_privada('privada_a.json')
sin_privado = pytest.mark.skipif(RUTA_PRIVADA_A is None,
                                 reason='sin privado/referencias/privada_a.json (CI): referencia privada')


def _hoja_5():
    """Celdas de la hoja 5 de la planilla privada A: diccionario ref → celda del JSON."""
    import json
    with open(RUTA_PRIVADA_A, encoding='utf-8') as archivo:
        datos = json.load(archivo)
    hoja = next(h for h in datos['hojas'] if h['nombre'] == 'hoja 5')
    celdas = {}
    for fila in hoja['filas']:
        for celda in fila['celdas'].values():
            celdas[celda['ref']] = celda
    return hoja, celdas


def _valor(celdas, ref):
    """Double de una celda numérica de la referencia."""
    return double_de_hex(celdas[ref]['bits'])


def _sistema_de_la_hoja_5(celdas):
    """A, b, el EMA y ω de la hoja, leídos de la referencia (no se escriben
    acá)."""
    a = [[_valor(celdas, c + str(f)) for c in 'ABCD'] for f in range(2, 6)]
    b = [_valor(celdas, 'E' + str(f)) for f in range(2, 6)]
    return a, b, _valor(celdas, 'I8'), _valor(celdas, 'S17')


# Bloques de la hoja 5: la fila de x⁽⁰⁾, la columna de la
# iteración, las columnas X1…X4, la del error y la de la observación. Cada
# bloque rotula x⁽⁰⁾ como "Iteración 1", así que la fila de la hoja de x⁽ᵏ⁾
# es la de x⁽⁰⁾ más k (el barrido k del sitio). La cantidad de barridos no
# se escribe acá: se lee de la hoja (_barridos_de_la_hoja).
BLOQUES_HOJA_5 = {
    'jacobi': {'fila0': 9, 'iteracion': 'A', 'x': 'BCDE', 'error': 'F', 'obs': 'G'},
    'gauss_seidel': {'fila0': 3, 'iteracion': 'K', 'x': 'LMNO', 'error': 'P', 'obs': 'Q'},
    'sor': {'fila0': 18, 'iteracion': 'I', 'x': 'JKLM', 'error': 'N', 'obs': 'O'},
}


def _barridos_de_la_hoja(celdas, bloque):
    """Barridos de un bloque según la hoja: el k de la primera fila (desde
    la de x⁽⁰⁾ más 1) cuya observación dice FIN."""
    k = 1
    while celdas[bloque['obs'] + str(bloque['fila0'] + k)]['rotulo'] != sel.FIN:
        k += 1
    return k


@sin_privado
@pytest.mark.parametrize('metodo', ['jacobi', 'gauss_seidel', 'sor'])
def test_privada_a_hoja_5_bit_a_bit(metodo):
    """Los tres bloques de la planilla privada A, hoja 5: Jacobi,
    Gauss-Seidel y SOR (el bloque de SOR está rotulado "Gauss Seidel" en la
    hoja), con el EMA y ω de la hoja y "<" (la comparación de
    sus fórmulas IF): la misma cantidad de barridos que la hoja, y cada X,
    cada error y cada SIGO/FIN iguales a la planilla, bit a bit (las sumas
    en bucle reproducen la hoja exactamente)."""
    hoja, celdas = _hoja_5()
    a, b, ema, omega = _sistema_de_la_hoja_5(celdas)
    assert hoja['corte']['relacion'] == '<'
    if metodo == 'jacobi':
        resultado = correr(sel.jacobi(a, b, ema, sel.MENOR))
    elif metodo == 'gauss_seidel':
        resultado = correr(sel.gauss_seidel(a, b, ema, sel.MENOR))
    else:
        resultado = correr(sel.sor(a, b, omega, ema, sel.MENOR))
    bloque = BLOQUES_HOJA_5[metodo]
    barridos = _barridos_de_la_hoja(celdas, bloque)
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.motivo_corte.datos['iteracion'] == barridos
    assert len(resultado.filas) == barridos + 1
    # La fila de x⁽⁰⁾: los ceros de la hoja, sin error ni observación.
    fila0 = bloque['fila0']
    assert resultado.filas[0][1:5] == [_valor(celdas, c + str(fila0)) for c in bloque['x']]
    for k in range(1, barridos + 1):
        fila_hoja = str(fila0 + k)
        fila = resultado.filas[k]
        # La hoja numera x⁽⁰⁾ como 1: su iteración es k + 1.
        assert _valor(celdas, bloque['iteracion'] + fila_hoja) == k + 1
        assert fila[0] == k
        for j, columna in enumerate(bloque['x']):
            assert bits(fila[1 + j]) == bits(_valor(celdas, columna + fila_hoja)), (k, columna)
        assert bits(fila[5]) == bits(_valor(celdas, bloque['error'] + fila_hoja)), k
        assert fila[6] == celdas[bloque['obs'] + fila_hoja]['rotulo'], k


@sin_privado
def test_privada_a_hoja_5_diferencias_finales():
    """La diferencia del barrido del corte de cada método es la de la fila
    FIN de la hoja, bit a bit."""
    _, celdas = _hoja_5()
    a, b, ema, omega = _sistema_de_la_hoja_5(celdas)
    corridas = {'jacobi': sel.jacobi(a, b, ema), 'gauss_seidel': sel.gauss_seidel(a, b, ema),
                'sor': sel.sor(a, b, omega, ema)}
    for metodo, generador in corridas.items():
        bloque = BLOQUES_HOJA_5[metodo]
        fila_fin = str(bloque['fila0'] + _barridos_de_la_hoja(celdas, bloque))
        assert correr(generador).motivo_corte.datos['error'] == _valor(celdas, bloque['error'] + fila_fin), metodo


# ---------------------------------------------------------------------------
# Un sistema inventado de 4 × 4 (pruebas públicas)
# ---------------------------------------------------------------------------

# Matriz inventada para estas pruebas: simétrica y estrictamente diagonal
# dominante (7 > 2 + 1 + 1, 8 > 2 + 1 + 2, 5 > 1 + 1 + 2 y 6 > 1 + 2 + 2),
# así que también es definida positiva y Jacobi, Gauss-Seidel y SOR con
# 0 < ω < 2 convergen. b = A·(1, 1, 1, 1), sumando cada fila: la solución
# es (1, 1, 1, 1).
A4 = [[7.0, 2.0, -1.0, 1.0], [2.0, 8.0, 1.0, -2.0], [-1.0, 1.0, 5.0, 2.0], [1.0, -2.0, 2.0, 6.0]]
B4 = [9.0, 9.0, 7.0, 7.0]


def _jacobi_exacto(a, b, ema, maximo):
    """Barrido en el que Jacobi corta (error < ema) desde x⁽⁰⁾ = 0, con
    fracciones exactas (sin redondeo) y el error ‖x⁽ᵏ⁾ − x⁽ᵏ⁻¹⁾‖∞ de la
    diapositiva: una cuenta independiente del motor. Devuelve también el
    menor |error − ema|/ema de los barridos (si es grande, el redondeo del
    double no puede cambiar el corte). None si no corta en maximo."""
    n = len(a)
    a = [[Fraction(v) for v in fila] for fila in a]
    b = [Fraction(v) for v in b]
    ema = Fraction(ema)
    x = [Fraction(0)] * n
    margen = None
    for k in range(1, maximo + 1):
        # xᵢ⁽ᵏ⁾ = (bᵢ − Σⱼ≠ᵢ aᵢⱼ·xⱼ⁽ᵏ⁻¹⁾)/aᵢᵢ, todas con el x del barrido anterior.
        nuevo = [(b[i] - sum(a[i][j] * x[j] for j in range(n) if j != i)) / a[i][i] for i in range(n)]
        error = max(abs(nuevo[i] - x[i]) for i in range(n))
        x = nuevo
        relativo = abs(error - ema) / ema
        margen = relativo if margen is None else min(margen, relativo)
        if error < ema:
            return k, margen
    return None, margen


def test_columnas_como_las_planillas():
    """Iteración, X1…Xn, Error y Observación (las de la planilla privada A;
    la planilla escribe "error" y el sitio "Error", como las otras
    unidades), y la fila de x⁽⁰⁾ = 0 sin error ni observación."""
    resultado = correr(sel.jacobi(A4, B4, 1e-6))
    assert resultado.columnas == ['Iteración', 'X1', 'X2', 'X3', 'X4', 'Error', 'Observación']
    assert resultado.filas[0] == [0, 0.0, 0.0, 0.0, 0.0, None, None]
    # Todas las filas intermedias dicen SIGO y la última FIN.
    assert [f[6] for f in resultado.filas[1:-1]] == [sel.SIGO] * (len(resultado.filas) - 2)
    assert resultado.filas[-1][6] == sel.FIN
    assert resultado.parametros['ema'] == 1e-6 and resultado.parametros['comparacion'] == sel.MENOR
    assert resultado.advertencias == []


@requiere_numpy
@pytest.mark.parametrize('metodo,omega', [('jacobi', None), ('gs', None), ('sor', 1.1), ('sor', 0.7), ('sor', 1.6)])
def test_iterativos_contra_numpy_fila_por_fila(metodo, omega):
    """Cada fila de la tabla contra la implementación independiente con la
    forma matricial (NumPy): mismos barridos y valores dentro de 10⁻¹²
    relativo (NumPy suma en otro orden). EMA = 10⁻⁹, lejos de cualquier
    error de la tabla (no hay caso límite)."""
    ema = 1e-9
    if metodo == 'jacobi':
        resultado = correr(sel.jacobi(A4, B4, ema, maximo=5000))
        filas = iterar_con_numpy(A4, B4, 1.0, ema, sel.MENOR, 5000, True)
    elif metodo == 'gs':
        resultado = correr(sel.gauss_seidel(A4, B4, ema, maximo=5000))
        filas = iterar_con_numpy(A4, B4, 1.0, ema, sel.MENOR, 5000, False)
    else:
        resultado = correr(sel.sor(A4, B4, omega, ema, maximo=5000))
        filas = iterar_con_numpy(A4, B4, omega, ema, sel.MENOR, 5000, False)
    assert len(resultado.filas) - 1 == len(filas)
    for k, (x, error) in enumerate(filas, start=1):
        fila = resultado.filas[k]
        for j in range(4):
            assert abs(fila[1 + j] - x[j]) <= 1e-12 * max(1.0, abs(x[j]))
        assert abs(fila[5] - error) <= 1e-12 * max(1.0, error) + 1e-15
        # Ninguna fila queda cerca del EMA (si no, el conteo podría depender del redondeo).
        assert abs(error - ema) > 1e-3 * ema


def test_sor_con_omega_1_es_gauss_seidel():
    """Con ω = 1, SOR es Gauss-Seidel en matemática: (1 − 1)·xᵢ + (1/aᵢᵢ)·(bᵢ − s).
    En doble, (1/aᵢᵢ)·(bᵢ − s) y (bᵢ − s)/aᵢᵢ pueden diferir en el último
    bit cuando 1/aᵢᵢ no es exacto (1/7, 1/5 y 1/6 en esta matriz), así que se
    pide la misma cantidad de barridos y valores dentro de 4 ulp."""
    gs = correr(sel.gauss_seidel(A4, B4, 1e-10))
    s1 = correr(sel.sor(A4, B4, 1.0, 1e-10))
    assert len(gs.filas) == len(s1.filas)
    for fila_gs, fila_s in zip(gs.filas[1:], s1.filas[1:]):
        for j in range(1, 5):
            assert abs(fila_gs[j] - fila_s[j]) <= 4 * math.ulp(fila_gs[j])


def test_comparacion_menor_y_menor_o_igual():
    """La diferencia entre "<" y "≤" cuando el error cae exactamente en el
    EMA: 2x = 1 desde x⁽⁰⁾ = 0 da x⁽¹⁾ = 0,5 con error 0,5. Con
    EMA = 0,5, "≤" corta en el barrido 1 y "<" sigue al 2 (error 0)."""
    con_menor = correr(sel.jacobi([[2.0]], [1.0], 0.5, sel.MENOR))
    con_igual = correr(sel.jacobi([[2.0]], [1.0], 0.5, sel.MENOR_O_IGUAL))
    assert con_igual.motivo_corte.datos == {'iteracion': 1, 'error': 0.5}
    assert con_menor.motivo_corte.datos == {'iteracion': 2, 'error': 0.0}
    assert con_menor.filas[1][-1] == sel.SIGO and con_menor.filas[2][-1] == sel.FIN


def test_x0_elegido():
    """Con x⁽⁰⁾ = solución exacta, el primer barrido no se mueve: error 0 y
    convergió en el barrido 1."""
    resultado = correr(sel.gauss_seidel(A4, B4, 1e-6, x0=[1.0, 1.0, 1.0, 1.0]))
    assert resultado.filas[0] == [0, 1.0, 1.0, 1.0, 1.0, None, None]
    assert resultado.motivo_corte.datos == {'iteracion': 1, 'error': 0.0}


def test_avance_de_los_iterativos():
    """El generador entrega (barrido, máximo) por cada barrido que no corta.
    Jacobi con EMA = 10⁻⁶ corta en el barrido 32: lo da _jacobi_exacto, en
    fracciones exactas, con todos los errores a más del 4 % del EMA (el
    redondeo no cambia el corte)."""
    corte, margen = _jacobi_exacto(A4, B4, 1e-6, 40)
    assert corte == 32 and margen > 0.04
    generador = sel.jacobi(A4, B4, 1e-6, maximo=40)
    avances = []
    while True:
        try:
            avances.append(next(generador))
        except StopIteration:
            break
    assert avances == [(k, 40) for k in range(1, corte)]


# ---------------------------------------------------------------------------
# Eliminación gaussiana con pivoteo parcial
# ---------------------------------------------------------------------------

def test_gauss_tabla_de_operaciones():
    """Tabla de un 3 × 3 que necesita intercambios (TP4, Ej. 3 a):
    la matriz inicial, Eₖ ↔ Eₚ con las dos filas movidas, Eᵢ − mᵢₖ·Eₖ → Eᵢ con
    la fila que queda (y el 0 debajo del pivote), y la sustitución de x₃ a x₁."""
    a = [[2.0, -1.0, 1.0], [3.0, 3.0, 9.0], [3.0, 3.0, 5.0]]
    b = [-1.0, 0.0, 4.0]
    resultado = correr(sel.eliminacion_gaussiana(a, b))
    assert resultado.columnas == ['Etapa', 'Operación', 'Fila', 'Fila pivote', 'Multiplicador',
                                  'X1', 'X2', 'X3', 'b', 'Valor']
    operaciones = [(f[0], f[1], f[2], f[3]) for f in resultado.filas]
    assert operaciones == [
        (0, sel.OP_INICIAL, 1, None), (0, sel.OP_INICIAL, 2, None), (0, sel.OP_INICIAL, 3, None),
        # Columna 1: |3| es el mayor (filas 2 y 3 empatan: se queda la primera, la 2).
        (1, sel.OP_INTERCAMBIO, 1, 2), (1, sel.OP_INTERCAMBIO, 2, 1),
        (1, sel.OP_ELIMINACION, 2, 1), (1, sel.OP_ELIMINACION, 3, 1),
        # Columna 2: a₂₂ = −3 (de la ecuación original 1) y a₃₂ = 0: no hay intercambio.
        (2, sel.OP_ELIMINACION, 3, 2),
        (3, sel.OP_SUSTITUCION, 3, None), (3, sel.OP_SUSTITUCION, 2, None), (3, sel.OP_SUSTITUCION, 1, None),
    ]
    # Las filas iniciales son [A|b] tal como se escribió.
    for i in range(3):
        assert resultado.filas[i][5:9] == a[i] + [b[i]]
    # Después del intercambio, la fila 1 es la ecuación 2 original.
    assert resultado.filas[3][5:9] == [3.0, 3.0, 9.0, 0.0]
    # En la eliminación, el multiplicador es aᵢₖ/aₖₖ y debajo del pivote queda 0.
    assert resultado.filas[5][4] == 2.0 / 3.0 and resultado.filas[5][5] == 0.0
    assert resultado.motivo_corte.codigo == r.CALCULO_COMPLETO
    solucion = exacta(a, b)
    assert error_contra_exacta(resultado.verificaciones['solucion'], solucion) <= 1e-14
    # Los valores de la sustitución son los de la solución, en orden x₃, x₂, x₁.
    assert [f[9] for f in resultado.filas[-3:]] == list(reversed(resultado.verificaciones['solucion']))


@requiere_numpy
def test_gauss_contra_numpy_en_sistemas_al_azar():
    """200 sistemas al azar (numpy.random.default_rng(31), n de 1 a 8,
    A = N(0, 1) + n·I bien condicionada) contra numpy.linalg.solve y contra
    la solución exacta con fracciones: ‖x − exacta‖∞ ≤ 10⁻¹²·‖exacta‖∞."""
    generador = np.random.default_rng(31)
    for _ in range(200):
        n = int(generador.integers(1, 9))
        a = (generador.standard_normal((n, n)) + n * np.eye(n)).tolist()
        b = generador.standard_normal(n).tolist()
        resultado = correr(sel.eliminacion_gaussiana(a, b))
        assert resultado.motivo_corte.codigo == r.CALCULO_COMPLETO
        x = resultado.verificaciones['solucion']
        solucion = exacta(a, b)
        escala = float(max(abs(v) for v in solucion))
        assert error_contra_exacta(x, solucion) <= 1e-12 * max(1.0, escala)
        assert np.max(np.abs(np.array(x) - np.linalg.solve(np.array(a), np.array(b)))) <= 1e-11 * max(1.0, escala)


def test_gauss_pivoteo_de_la_diapositiva():
    """Ejemplo de pivoteo de la diapositiva (Métodos Directos, p. 7 a 13):
    0,003x₁ + 59,14x₂ = 59,17; 5,291x₁ − 6,13x₂ = 46,78. Con pivoteo parcial
    se intercambia E₁ ↔ E₂ (|5,291| > |0,003|) y en doble da (10, 1) hasta el
    redondeo."""
    a = [[0.003, 59.14], [5.291, -6.13]]
    b = [59.17, 46.78]
    resultado = correr(sel.eliminacion_gaussiana(a, b))
    assert resultado.filas[2][1] == sel.OP_INTERCAMBIO
    x = resultado.verificaciones['solucion']
    assert abs(x[0] - 10.0) <= 1e-12 and abs(x[1] - 1.0) <= 1e-12


@pytest.mark.parametrize('a,b,esperada', [
    # TP4, Ej. 1 a): solución real (1, 10).
    ([[58.9, 0.03], [-6.10, 5.31]], [59.2, 47.0], [1.0, 10.0]),
    # TP4, Ej. 1 b), cargado como 0,03x₁ + 58,9x₂ = 59,2: (10, 1).
    ([[0.03, 58.9], [5.31, -6.10]], [59.2, 47.0], [10.0, 1.0]),
    # TP4, Ej. 1 c): (0, 10, 1/7). Sin pivoteo el segundo pivote da 0; con pivoteo se resuelve.
    ([[3.03, -12.1, 14.0], [-3.03, 12.1, -7.0], [6.11, -14.2, 21.0]], [-119.0, 120.0, -139.0], [0.0, 10.0, 1.0 / 7.0]),
    # TP4, Ej. 8 a): (1/6, 1/7).
    ([[1.0, 0.5], [0.5, 1.0 / 3.0]], [5.0 / 21.0, 11.0 / 84.0], [1.0 / 6.0, 1.0 / 7.0]),
    # TP4, Ej. 8 b): (1, 1).
    ([[0.1, 0.2], [0.2, 113.0]], [0.3, 113.2], [1.0, 1.0]),
])
def test_gauss_tp4(a, b, esperada):
    """Soluciones de los enunciados del TP4. Los datos en doble no son los
    decimales exactos del enunciado, así que se pide 10⁻¹² absoluto (los
    sistemas están bien condicionados, salvo el 8 a, Hilbert de 2 × 2, con
    condición ≈ 19, que sigue dentro)."""
    resultado = correr(sel.eliminacion_gaussiana(a, b))
    assert resultado.motivo_corte.codigo == r.CALCULO_COMPLETO
    x = resultado.verificaciones['solucion']
    for i in range(len(esperada)):
        assert abs(x[i] - esperada[i]) <= 1e-12 * max(1.0, abs(esperada[i]))
    # El residuo r = b − A·x̂ queda en el orden del redondeo.
    assert resultado.verificaciones['norma_residuo'] <= 1e-12 * max(abs(v) for v in b)


def test_gauss_tp4_ej3_b_contra_fracciones():
    """TP4, Ej. 3 b) (no da la solución): contra la exacta con fracciones."""
    a = [[1.0, 1.0, 6.0], [-1.0, 2.0, 9.0], [1.0, -2.0, 3.0]]
    b = [7.0, 2.0, 10.0]
    resultado = correr(sel.eliminacion_gaussiana(a, b))
    assert error_contra_exacta(resultado.verificaciones['solucion'], exacta(a, b)) <= 1e-14


# ---------------------------------------------------------------------------
# TP4: Jacobi, Gauss-Seidel y SOR
# ---------------------------------------------------------------------------

TP4_EJ7 = [
    # a) 3x₁ − x₂ + x₃ = 1; 3x₁ + 6x₂ + 2x₃ = 0; 3x₁ + 3x₂ + 7x₃ = 4.
    ([[3.0, -1.0, 1.0], [3.0, 6.0, 2.0], [3.0, 3.0, 7.0]], [1.0, 0.0, 4.0]),
    # b) 10x₁ − x₂ = 9; −x₁ + 10x₂ − 2x₃ = 7; −2x₂ + 10x₃ = 6.
    ([[10.0, -1.0, 0.0], [-1.0, 10.0, -2.0], [0.0, -2.0, 10.0]], [9.0, 7.0, 6.0]),
]


@requiere_numpy
@pytest.mark.parametrize('a,b', TP4_EJ7)
@pytest.mark.parametrize('metodo', ['jacobi', 'gauss_seidel'])
def test_tp4_ej7_exactitud_1e8(a, b, metodo):
    """TP4, Ej. 7: Jacobi y Gauss-Seidel con exactitud 10⁻⁸ desde x⁽⁰⁾ = 0.
    Las dos matrices son estrictamente diagonal dominantes (sin aviso), y la
    solución queda a menos de 10⁻⁷ de la exacta (con fracciones). Las tres
    primeras iteraciones, que el ejercicio pide a mano, coinciden con la
    forma matricial de NumPy."""
    funcion = sel.jacobi if metodo == 'jacobi' else sel.gauss_seidel
    resultado = correr(funcion(a, b, 1e-8))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.advertencias == []
    assert error_contra_exacta(resultado.verificaciones['solucion'], exacta(a, b)) < 1e-7
    filas = iterar_con_numpy(a, b, 1.0, 1e-8, sel.MENOR, 3, metodo == 'jacobi')
    for k in range(3):
        for j in range(3):
            assert abs(resultado.filas[k + 1][1 + j] - filas[k][0][j]) <= 1e-14


@pytest.mark.parametrize('a,b,esperada', [
    ([[1.0, 0.5], [0.5, 1.0 / 3.0]], [5.0 / 21.0, 11.0 / 84.0], [Fraction(1, 6), Fraction(1, 7)]),
    ([[0.1, 0.2], [0.2, 113.0]], [0.3, 113.2], [Fraction(1), Fraction(1)]),
])
@pytest.mark.parametrize('omega', [0.8, 1.0, 1.25, 1.5])
def test_tp4_ej8_sor(a, b, esperada, omega):
    """TP4, Ej. 8 (ii) con SOR. Ninguna de las dos matrices es estrictamente
    diagonal dominante (fila 2 de a: 1/3 < 1/2; fila 1 de b: 0,1 < 0,2), pero
    con SOR no se avisa: el teorema de la p. 19 es solo de Jacobi y
    Gauss-Seidel. Convergen porque son simétricas definidas positivas y
    0 < ω < 2 (Ostrowski-Reich, diapositiva p. 30). Con EMA = 10⁻¹⁰ la
    solución queda a menos de 10⁻⁷ de la del enunciado."""
    assert sel.filas_no_dominantes(a) != []
    resultado = correr(sel.sor(a, b, omega, 1e-10, maximo=5000))
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    assert resultado.advertencias == []
    x = resultado.verificaciones['solucion']
    assert max(abs(Fraction(x[i]) - esperada[i]) for i in range(2)) < Fraction(1, 10 ** 7)


# ---------------------------------------------------------------------------
# Casos que tienen que fallar o advertir
# ---------------------------------------------------------------------------

@requiere_numpy
def test_jacobi_con_rho_mayor_que_1_corta_por_maximo():
    """Jacobi con ρ(T) = √6 > 1 (A = [[1, 2], [3, 1]], no dominante): con
    máximo 50 corta por "máximo de iteraciones alcanzado sin converger", con
    el aviso de la diagonal (filas 1 y 2) y la última fila en SIGO."""
    a = [[1.0, 2.0], [3.0, 1.0]]
    rho = max(abs(np.linalg.eigvals(np.array([[0.0, -2.0], [-3.0, 0.0]]))))
    assert rho > 1
    resultado = correr(sel.jacobi(a, [3.0, 4.0], 1e-6, maximo=50))
    assert resultado.motivo_corte.codigo == r.MAXIMO_ITERACIONES
    assert resultado.motivo_corte.variante == 'SEL'
    assert resultado.motivo_corte.datos['maximo'] == 50
    assert resultado.advertencias[0].codigo == r.NO_DIAGONAL_DOMINANTE
    assert resultado.advertencias[0].datos == {'filas': [1, 2]}
    assert len(resultado.filas) == 51 and resultado.filas[-1][-1] == sel.SIGO


def test_jacobi_divergente_corta_por_desbordamiento():
    """El mismo sistema con máximo 5000: |x| crece como √6ᵏ y desborda
    antes (hacia el barrido 790); corta con "desbordamiento o resultado no
    numérico" y nunca muestra inf en la tabla."""
    resultado = correr(sel.jacobi([[1.0, 2.0], [3.0, 1.0]], [3.0, 4.0], 1e-6, maximo=5000))
    assert resultado.motivo_corte.codigo == r.DESBORDAMIENTO
    assert resultado.motivo_corte.variante == 'intermedios de SEL'
    assert 700 < resultado.motivo_corte.datos['iteracion'] < 900
    for fila in resultado.filas:
        for valor in fila[1:-1]:
            assert valor is None or math.isfinite(valor)


def test_diagonal_nula_corta_antes_de_iterar():
    """aᵢᵢ = 0: "divisor cero: aᵢᵢ = 0" antes del primer barrido, con
    las filas que fallan; la tabla queda con la fila de x⁽⁰⁾ sola."""
    for funcion in (sel.jacobi, sel.gauss_seidel):
        resultado = correr(funcion([[0.0, 1.0], [1.0, 1.0]], [1.0, 2.0], 1e-6))
        assert resultado.motivo_corte.codigo == r.DIVISOR_CERO
        assert resultado.motivo_corte.variante == 'aᵢᵢ = 0'
        assert resultado.motivo_corte.datos == {'filas': [1]}
        assert len(resultado.filas) == 1
    resultado = correr(sel.sor([[1.0, 1.0], [1.0, 0.0]], [1.0, 2.0], 1.2, 1e-6))
    assert resultado.motivo_corte.datos == {'filas': [2]}


@pytest.mark.parametrize('omega', [0.0, 2.0, -0.5, 2.5, float('nan'), float('inf')])
def test_omega_fuera_de_0_2(omega):
    """ω fuera de (0, 2): "parámetro fuera de rango" y no calcula."""
    resultado = correr(sel.sor(A4, B4, omega, 1e-6))
    assert resultado.error_validacion.codigo == r.FUERA_DE_RANGO
    assert resultado.error_validacion.variante == 'SEL'
    assert resultado.error_validacion.datos['parametro'] == sel.PARAM_OMEGA
    assert resultado.error_validacion.datos['campo'] == 'omega'
    assert resultado.filas == [] and resultado.motivo_corte is None


@pytest.mark.parametrize('ema', [0.0, -1e-6, float('nan')])
def test_ema_no_positivo(ema):
    """EMA ≤ 0 (o NaN): "parámetro fuera de rango" con la causa común de
    motor/iterativo.py, marcado en el campo 'ema'."""
    resultado = correr(sel.jacobi(A4, B4, ema))
    assert resultado.error_validacion.variante == 'SEL'
    assert resultado.error_validacion.datos == {'campo': 'ema', 'causa': iterativo.CAUSA_EMA}
    assert resultado.filas == []


@pytest.mark.parametrize('maximo', [0, -3, sel.MAX_ITERACIONES + 1])
def test_maximo_fuera_de_rango(maximo):
    """Máximo de iteraciones fuera de 1 a 100.000: la causa común, en el
    campo 'maximo'."""
    resultado = correr(sel.gauss_seidel(A4, B4, 1e-6, maximo=maximo))
    assert resultado.error_validacion.datos['causa'] == iterativo.CAUSA_MAXIMO
    assert resultado.error_validacion.datos['campo'] == 'maximo'


@pytest.mark.parametrize('ema,maximo,comparacion', [
    (float('inf'), 40, '<'),     # el lector de números nunca da inf
    (1e-6, 10.0, '<'),           # Formulario.entero da un int
    (1e-6, True, '<'),
    (1e-6, 40, '>'),             # el <select> solo tiene "<" y "≤"
])
def test_lo_que_la_pagina_no_manda_es_error_de_programacion(ema, maximo, comparacion):
    """Un EMA infinito, un máximo que no es int o una comparación que no es
    "<" ni "≤" no los puede mandar la página: son ValueError (el despachador
    los informa como "error interno"), como en motor/iterativo.py."""
    with pytest.raises(ValueError):
        correr(sel.jacobi(A4, B4, ema, comparacion, maximo))


def test_tope_de_celdas():
    """(máximo + 1)·(n + 3) > 2.000.000 se rechaza antes de calcular:
    n = 50 y máximo 100.000 darían 5.300.053 celdas."""
    a = [[1.0 if i == j else 0.0 for j in range(50)] for i in range(50)]
    resultado = correr(sel.jacobi(a, [1.0] * 50, 1e-6, maximo=100000))
    assert resultado.error_validacion.datos['causa'] == sel.CAUSA_CELDAS
    assert resultado.error_validacion.datos['celdas'] == 100001 * 53


@pytest.mark.parametrize('a,b,causa', [
    ([], [], sel.CAUSA_TAMANO),
    ([[1.0] * 51 for _ in range(51)], [1.0] * 51, sel.CAUSA_TAMANO),
    ([[1.0, 2.0], [3.0]], [1.0, 2.0], sel.CAUSA_NO_CUADRADA),
    ([[1.0, 2.0], [3.0, 4.0]], [1.0], sel.CAUSA_LARGO),
    ([[1.0, float('inf')], [3.0, 4.0]], [1.0, 2.0], sel.CAUSA_NO_FINITO),
    ([[1.0, 2.0], [3.0, 4.0]], [1.0, float('nan')], sel.CAUSA_NO_FINITO),
])
def test_sistema_mal_formado(a, b, causa):
    """Sistemas que no se pueden usar: ningún método calcula y todos dicen
    por qué (la misma causa)."""
    for resultado in (correr(sel.eliminacion_gaussiana(a, b)), correr(sel.jacobi(a, b, 1e-6)),
                      correr(sel.sor(a, b, 1.2, 1e-6))):
        assert resultado.error_validacion.codigo == r.FUERA_DE_RANGO
        assert resultado.error_validacion.datos['causa'] == causa
        assert resultado.filas == []


def test_x0_de_otro_largo():
    """x⁽⁰⁾ con otra cantidad de valores que n."""
    resultado = correr(sel.jacobi(A4, B4, 1e-6, x0=[0.0, 0.0]))
    assert resultado.error_validacion.datos['parametro'] == sel.PARAM_X0
    assert resultado.error_validacion.datos['campo'] == 'x0'


@pytest.mark.parametrize('a,causa,columna', [
    # Toda la columna 2 se anula al operar: singular a la precisión de trabajo.
    ([[1.0, 2.0], [2.0, 4.0]], sel.CAUSA_SINGULAR_PRECISION, 2),
    # La primera columna es nula en los datos: singular.
    ([[0.0, 1.0], [0.0, 2.0]], sel.CAUSA_SINGULAR, 1),
    # [[3, 1], [1, fl(1/3)]] no es singular (determinante −2⁻⁵⁴), pero el
    # segundo pivote da 0 exacto.
    ([[3.0, 1.0], [1.0, 1.0 / 3.0]], sel.CAUSA_SINGULAR_PRECISION, 2),
    # n = 1 con a₁₁ = 0: dato sin operar.
    ([[0.0]], sel.CAUSA_SINGULAR, 1),
])
def test_gauss_pivote_nulo(a, causa, columna):
    """"Pivote nulo" con la causa de 2.4 y la columna donde todos los
    candidatos valen 0."""
    resultado = correr(sel.eliminacion_gaussiana(a, [1.0] * len(a)))
    assert resultado.motivo_corte.codigo == r.PIVOTE_NULO
    assert resultado.motivo_corte.datos == {'causa': causa, 'columna': columna}
    assert resultado.verificaciones == {}


def test_gauss_desbordamiento():
    """Una fila que desborda al eliminar (−10³⁰⁸ − 10³⁰⁸ = −inf) corta con
    "desbordamiento o resultado no numérico" en la etapa 1, fila 2."""
    resultado = correr(sel.eliminacion_gaussiana([[1e308, 1e308], [1e308, -1e308]], [1.0, 1.0]))
    assert resultado.motivo_corte.codigo == r.DESBORDAMIENTO
    assert resultado.motivo_corte.datos == {'etapa': 1, 'fila': 2}


# ---------------------------------------------------------------------------
# Lectura de textos
# ---------------------------------------------------------------------------

def test_leer_sistema_con_coma():
    """Los textos se leen con el separador elegido y quedan como entradas
    (texto, separador y valor)."""
    lectura = sel.leer_matriz([['5', '1,5'], ['-0,25', '4']], ',')
    assert lectura.problema is None
    assert lectura.valores == [[5.0, 1.5], [-0.25, 4.0]]
    assert lectura.entradas[1] == {'campo': 'A', 'fila': 1, 'columna': 2, 'texto': '1,5', 'separador': ',',
                                   'valor': 1.5}
    vector = sel.leer_vector(['6', ' 3 '], ',')
    assert vector.valores == [6.0, 3.0]
    assert vector.avisos[0].codigo == r.BORDES_QUITADOS and vector.avisos[0].datos['fila'] == 2


def test_leer_celda_no_valida_dice_donde():
    """Un texto que no es un número: "número no válido" con la fila y la
    columna de la celda; no se lee nada más."""
    lectura = sel.leer_matriz([['5', '1'], ['abc', '4']], ',')
    assert lectura.valores is None
    assert lectura.problema.codigo == r.NUMERO_NO_VALIDO
    assert (lectura.problema.datos['campo'], lectura.problema.datos['fila'],
            lectura.problema.datos['columna']) == ('A', 2, 1)
    # Con punto como separador, "1,5" no es válido.
    assert sel.leer_vector(['1,5'], '.').problema.codigo == r.NUMERO_NO_VALIDO


# ---------------------------------------------------------------------------
# Red de servidores
# ---------------------------------------------------------------------------

# Nodos: 1 balanceador, 2 servidor A, 3 servidor B, 4 caché, 5 base de datos.
# pᵢⱼ: fracción de lo que procesa el nodo i que va al nodo j (valores
# ilustrativos). La caché acierta el 60 %: el 40 % va a la base.
P_BASE = [['0', '0,6', '0,4', '0', '0'],
          ['0,05', '0', '0', '0,45', '0'],
          ['0,05', '0', '0', '0,45', '0'],
          ['0', '0', '0', '0', '0,4'],
          ['0', '0,2', '0,2', '0', '0']]
E_BASE = ['1000', '0', '0', '0', '0']
CAPACIDADES = [3000.0, 900.0, 700.0, 1500.0, 180.0]


def red_con_aciertos(fallos):
    """La red base con otra tasa de fallos de la caché (p₄₅, como texto)."""
    p = [list(fila) for fila in P_BASE]
    p[3][4] = fallos
    return p


def test_red_base_matriz_y_salidas():
    """A = I − Pᵀ (aᵢⱼ = −pⱼᵢ), e como b, y las salidas exactas 1 − Σⱼ pᵢⱼ:
    el balanceador deriva todo (salida 0, válida), los servidores responden
    el 50 %, la caché el 60 % y la base el 60 %."""
    red = sel.armar_red(P_BASE, E_BASE, ',')
    assert red.problema is None
    assert red.a[0] == [1.0, -0.05, -0.05, 0.0, 0.0]
    assert red.a[3] == [0.0, -0.45, -0.45, 1.0, 0.0]
    assert red.b == [1000.0, 0.0, 0.0, 0.0, 0.0]
    assert red.salidas_exactas == [(0, 1), (1, 2), (1, 2), (3, 5), (3, 5)]
    assert red.salidas == [0.0, 0.5, 0.5, 0.6, 0.6]
    # La red base es estrictamente diagonal dominante por filas (la caché
    # recibe 0,45 + 0,45 = 0,9 < 1).
    assert sel.filas_no_dominantes(red.a) == []


# Soluciones exactas de la red (calculadas con fracciones
# desde los decimales del texto), por tasa de fallos de la caché.
SOLUCIONES_RED = {
    '0,4': [Fraction(464000, 439), Fraction(296400, 439), Fraction(203600, 439), Fraction(225000, 439),
            Fraction(90000, 439)],
    '0,3': [Fraction(59125, 56), Fraction(74325, 112), Fraction(50675, 112), Fraction(28125, 56),
            Fraction(16875, 112)],
    '0,2': [Fraction(482000, 457), Fraction(298200, 457), Fraction(201800, 457), Fraction(225000, 457),
            Fraction(45000, 457)],
}


def solucion_exacta_de_la_red(p_textos, e_textos):
    """(I − Pᵀ)x = e resuelto con fracciones desde los decimales del texto
    (Fraction('0.45') es exactamente 45/100), independiente del motor."""
    n = len(e_textos)
    p = [[Fraction(t.replace(',', '.')) for t in fila] for fila in p_textos]
    a = [[(1 if i == j else 0) - p[j][i] for j in range(n)] for i in range(n)]
    e = [Fraction(t) for t in e_textos]
    m = [a[i] + [e[i]] for i in range(n)]
    for k in range(n):
        piv = next(i for i in range(k, n) if m[i][k] != 0)
        m[k], m[piv] = m[piv], m[k]
        for i in range(n):
            if i != k:
                factor = m[i][k] / m[k][k]
                m[i] = [m[i][j] - factor * m[k][j] for j in range(n + 1)]
    return [m[i][n] / m[i][i] for i in range(n)]


@pytest.mark.parametrize('fallos', ['0,4', '0,3', '0,2'])
def test_red_soluciones_documentadas(fallos):
    """Las soluciones exactas de la red coinciden con un cálculo
    independiente con fracciones desde el texto; Gauss con pivoteo queda a
    menos de 10⁻¹² relativo, y Jacobi, Gauss-Seidel y SOR (EMA = 10⁻⁶) a
    menos de 10⁻⁵ peticiones/s."""
    p = red_con_aciertos(fallos)
    assert solucion_exacta_de_la_red(p, E_BASE) == SOLUCIONES_RED[fallos]
    red = sel.armar_red(p, E_BASE, ',')
    solucion = SOLUCIONES_RED[fallos]
    gauss = correr(sel.eliminacion_gaussiana(red.a, red.b))
    assert error_contra_exacta(gauss.verificaciones['solucion'], solucion) <= 1e-12 * 1057
    for resultado in (correr(sel.jacobi(red.a, red.b, 1e-6)), correr(sel.gauss_seidel(red.a, red.b, 1e-6)),
                      correr(sel.sor(red.a, red.b, 1.1, 1e-6))):
        assert resultado.motivo_corte.codigo == r.CONVERGIO
        assert error_contra_exacta(resultado.verificaciones['solucion'], solucion) < 1e-5


@requiere_numpy
def test_red_base_barridos_documentados():
    """Barridos de la red base con EMA = 10⁻⁶ y "<":
    Jacobi 28, Gauss-Seidel 11 y SOR con ω = 1,1, 12. Coinciden con la forma
    matricial de NumPy (implementación independiente)."""
    red = sel.armar_red(P_BASE, E_BASE, ',')
    esperados = [(sel.jacobi(red.a, red.b, 1e-6), True, 1.0, 28),
                 (sel.gauss_seidel(red.a, red.b, 1e-6), False, 1.0, 11),
                 (sel.sor(red.a, red.b, 1.1, 1e-6), False, 1.1, 12)]
    for generador, es_jacobi, omega, barridos in esperados:
        resultado = correr(generador)
        assert resultado.motivo_corte.datos['iteracion'] == barridos
        assert len(iterar_con_numpy(red.a, red.b, omega, 1e-6, sel.MENOR, 5000, es_jacobi)) == barridos


@requiere_numpy
def test_red_base_radios_espectrales_documentados():
    """ρ(T_J) ≈ 0,4560 y ρ(T_GS) = 0,122 de la red base, con
    numpy.linalg.eigvals sobre T_J = D⁻¹(L + U) y
    T_GS = (D − L)⁻¹U (A = D − L − U, diapositivas p. 10 y 13): explican por
    qué Gauss-Seidel necesita menos de la mitad de barridos que Jacobi."""
    red = sel.armar_red(P_BASE, E_BASE, ',')
    A = np.array(red.a)
    D = np.diag(np.diag(A))
    L = -np.tril(A, -1)
    U = -np.triu(A, 1)
    rho_j = max(abs(np.linalg.eigvals(np.linalg.solve(D, L + U))))
    rho_gs = max(abs(np.linalg.eigvals(np.linalg.solve(D - L, U))))
    assert abs(rho_j - 0.4560) < 5e-5
    assert abs(rho_gs - 0.122) < 1e-9


def test_red_utilizacion_y_decision():
    """La decisión del problema: con la caché al 60 % la base de datos
    recibe 90000/439 ≈ 205,0 peticiones/s y está saturada (114 % de 180);
    al 70 %, 150,7 (84 %, cerca del límite); al 80 %, 98,5 (55 %, holgada)."""
    estados_base = []
    for fallos, estado in (('0,4', sel.ESTADO_SATURADO), ('0,3', sel.ESTADO_AL_LIMITE),
                           ('0,2', sel.ESTADO_HOLGADO)):
        red = sel.armar_red(red_con_aciertos(fallos), E_BASE, ',')
        x = correr(sel.eliminacion_gaussiana(red.a, red.b)).verificaciones['solucion']
        uso = sel.utilizacion(x, CAPACIDADES)
        assert uso.problema is None
        assert uso.estados[4] == estado
        # Los demás nodos quedan holgados en los tres escenarios.
        assert uso.estados[:4] == [sel.ESTADO_HOLGADO] * 4
        estados_base.append(uso.valores[4])
    assert abs(estados_base[0] - float(Fraction(90000, 439) / 180)) < 1e-12
    assert 1.13 < estados_base[0] < 1.14 and 0.83 < estados_base[1] < 0.84 and 0.54 < estados_base[2] < 0.55


def test_red_tres_servidores_no_dominante_converge():
    """Con un tercer servidor, la caché recibe 3·0,45 = 1,35 > 1: la fila 5
    no es dominante y se avisa (la conservación del flujo no garantiza la
    dominancia por filas). Igual converge (I − Pᵀ es una M-matriz), y
    la base sigue saturada (90000/421 ≈ 213,8 peticiones/s): agregar
    servidores de aplicación no alivia el cuello de botella."""
    p = [['0', '0,4', '0,3', '0,3', '0', '0'],
         ['0,05', '0', '0', '0', '0,45', '0'],
         ['0,05', '0', '0', '0', '0,45', '0'],
         ['0,05', '0', '0', '0', '0,45', '0'],
         ['0', '0', '0', '0', '0', '0,4'],
         ['0', '0,2', '0,2', '0,2', '0', '0']]
    e = ['1000', '0', '0', '0', '0', '0']
    red = sel.armar_red(p, e, ',')
    assert red.problema is None
    solucion = solucion_exacta_de_la_red(p, e)
    assert solucion[5] == Fraction(90000, 421)
    for resultado in (correr(sel.jacobi(red.a, red.b, 1e-6)), correr(sel.gauss_seidel(red.a, red.b, 1e-6))):
        assert resultado.advertencias[0].codigo == r.NO_DIAGONAL_DOMINANTE
        assert resultado.advertencias[0].datos == {'filas': [5]}
        assert resultado.motivo_corte.codigo == r.CONVERGIO
        assert error_contra_exacta(resultado.verificaciones['solucion'], solucion) < 1e-5
    x = correr(sel.eliminacion_gaussiana(red.a, red.b)).verificaciones['solucion']
    uso = sel.utilizacion(x, [3000.0, 900.0, 700.0, 700.0, 1500.0, 180.0])
    assert uso.estados[5] == sel.ESTADO_SATURADO


def test_red_suma_exacta_desde_el_texto():
    """0,6 + 0,3 + 0,1 en doble da 0,9999999999999999, que parecería una
    salida de 1,1·10⁻¹⁶ (menor que 10⁻¹²: se rechazaría). Sumada en forma
    exacta desde el texto da 1: salida 0, válida."""
    assert 0.6 + 0.3 + 0.1 != 1.0
    p = [['0', '0,6', '0,3', '0,1'],
         ['0', '0', '0', '0'],
         ['0', '0', '0', '0'],
         ['0', '0', '0', '0']]
    red = sel.armar_red(p, ['10', '0', '0', '0'], ',')
    assert red.problema is None
    assert red.salidas_exactas[0] == racional_cero()


def racional_cero():
    """El cero de motor/racionales.py."""
    return (0, 1)


@pytest.mark.parametrize('p,causa,datos', [
    # Probabilidad negativa.
    ([['0', '-0,1'], ['0', '0']], sel.CAUSA_PROBABILIDAD_NEGATIVA, {'fila': 1, 'columna': 2}),
    # La fila 1 suma 1,1.
    ([['0,6', '0,5'], ['0', '0']], sel.CAUSA_SUMA_MAYOR_QUE_1, {'fila': 1}),
    # Salida de 10⁻¹³: positiva pero menor que 10⁻¹².
    ([['0', '0,9999999999999'], ['0', '0']], sel.CAUSA_SALIDA_CHICA, {'fila': 1}),
    # Los nodos 1 y 2 se derivan todo entre sí: no llegan a ninguna salida.
    ([['0', '1', '0'], ['1', '0', '0'], ['0', '0', '0']], sel.CAUSA_SIN_SALIDA, {'nodos': [1, 2]}),
    # El nodo 1 deriva todo al 2, que se lo devuelve, y el 3 sale: 1 y 2 sin salida.
    ([['0', '1', '0'], ['0,5', '0,5', '0'], ['0', '0', '0,5']], sel.CAUSA_SIN_SALIDA, {'nodos': [1, 2]}),
    # Una probabilidad no nula que en doble se lee como 0.
    ([['0', '1e-400'], ['0', '0']], sel.CAUSA_PROBABILIDAD_CHICA, {'fila': 1, 'columna': 2}),
])
def test_red_invalida(p, causa, datos):
    """"Red con probabilidades inválidas, con una salida positiva demasiado
    chica o con nodos sin salida", con la causa y la ubicación; no se
    arma el sistema."""
    red = sel.armar_red(p, ['1'] * len(p), ',')
    assert red.a is None and red.b is None
    assert red.problema.codigo == r.RED_INVALIDA
    assert red.problema.datos['causa'] == causa
    for clave, valor in datos.items():
        assert red.problema.datos[clave] == valor


def test_red_con_salida_minima_valida():
    """Una salida de exactamente 10⁻¹² se acepta (el límite es "menor que")."""
    red = sel.armar_red([['0', '0,999999999999'], ['0', '0']], ['1', '0'], ',')
    assert red.problema is None


def test_red_llegadas_negativas_y_textos():
    """Llegadas negativas: "parámetro fuera de rango"; un texto no válido en
    P: "número no válido" con su celda; P no cuadrada: la causa con el campo P."""
    red = sel.armar_red([['0', '0'], ['0', '0']], ['5', '-1'], ',')
    assert red.problema.codigo == r.FUERA_DE_RANGO
    assert red.problema.datos['parametro'] == sel.PARAM_LLEGADAS and red.problema.datos['nodo'] == 2
    red = sel.armar_red([['0', 'x'], ['0', '0']], ['5', '1'], ',')
    assert red.problema.codigo == r.NUMERO_NO_VALIDO
    assert (red.problema.datos['campo'], red.problema.datos['fila'], red.problema.datos['columna']) == ('P', 1, 2)
    red = sel.armar_red([['0', '0'], ['0']], ['5', '1'], ',')
    assert red.problema.datos['causa'] == sel.CAUSA_NO_CUADRADA and red.problema.datos['campo'] == 'P'


def test_decimal_exacto():
    """El valor exacto de un texto decimal, con fracciones: "0,45" es 9/20,
    "-1,5e-3" es −3/2000 y "2E2" es 200."""
    assert sel.decimal_exacto('0,45', ',') == (9, 20)
    assert sel.decimal_exacto('-1,5e-3', ',') == (-3, 2000)
    assert sel.decimal_exacto(' 2E2', ',') == (200, 1)
    assert sel.decimal_exacto('.5', '.') == (1, 2)


def test_utilizacion_valida_las_capacidades():
    """Capacidades no positivas o de otro largo: "parámetro fuera de rango"."""
    assert sel.utilizacion([1.0, 2.0], [1.0]).problema.datos['causa'] == sel.CAUSA_LARGO
    uso = sel.utilizacion([1.0, 2.0], [1.0, 0.0])
    assert uso.problema.datos['causa'] == sel.CAUSA_NO_POSITIVO and uso.problema.datos['nodo'] == 2
    # Umbral: 0,8 es holgado, apenas más es cerca del límite, 1 es saturado.
    uso = sel.utilizacion([80.0, 81.0, 100.0], [100.0, 100.0, 100.0])
    assert uso.estados == [sel.ESTADO_HOLGADO, sel.ESTADO_AL_LIMITE, sel.ESTADO_SATURADO]


# ---------------------------------------------------------------------------
# La operación 'sel' por el despachador: el pedido con
# los textos de sel.html, la respuesta con el contrato y cada problema en su
# campo.
# ---------------------------------------------------------------------------

import asyncio  # noqa: E402
from html.parser import HTMLParser  # noqa: E402

from ui import catalogo, contrato, despachador, operaciones, vista  # noqa: E402,F401 (registra las operaciones)


class _ValoresDeLaPagina(HTMLParser):
    """Los valores iniciales del formulario de una página: el value de cada
    <input>, el texto de cada <textarea> y la opción elegida de cada <select>
    (la que tiene selected o, si ninguna, la primera). Son los textos que
    manda la página al abrirse, y los que vuelve a poner "Volver al ejemplo"."""

    def __init__(self):
        super().__init__()
        self.valores = {}
        self._textarea = None
        self._select = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'input' and 'name' in a:
            self.valores[a['name']] = a.get('value', '')
        elif tag == 'textarea':
            self._textarea = a['name']
            self.valores[self._textarea] = ''
        elif tag == 'select':
            self._select = a['name']
        elif tag == 'option' and self._select is not None:
            if self._select not in self.valores or 'selected' in a:
                self.valores[self._select] = a['value']

    def handle_data(self, data):
        if self._textarea is not None:
            self.valores[self._textarea] += data

    def handle_endtag(self, tag):
        if tag == 'textarea':
            self._textarea = None
        elif tag == 'select':
            self._select = None


def _ejemplo_de_la_pagina():
    """El pedido que manda sel.html al abrirse."""
    lector = _ValoresDeLaPagina()
    with open(os.path.join(RAIZ, 'sel.html'), encoding='utf-8') as archivo:
        lector.feed(archivo.read())
    return lector.valores


EJEMPLO = _ejemplo_de_la_pagina()

# La solución exacta de la red base, con fracciones.
SOLUCION_RED_BASE = [Fraction(464000, 439), Fraction(296400, 439), Fraction(203600, 439),
                     Fraction(225000, 439), Fraction(90000, 439)]


def _respuesta(datos):
    """La respuesta de la operación 'sel' a un pedido, como la arma el worker."""
    operacion = despachador.OPERACIONES['sel']
    objeto = asyncio.run(operacion.calcular(datos, despachador.cesion_sin_ceder('prueba')))
    return operacion.presentar(objeto, datos)


def _campos_y_codigos(respuesta):
    """(campo, código) de cada problema de la respuesta."""
    return [(p['campo'], p['codigo']) for p in respuesta['problemas']]


def test_el_ejemplo_de_la_pagina_es_la_red_base():
    """sel.html se abre con la red de servidores base: Jacobi, A = I − Pᵀ,
    b = e, EMA 10⁻⁶ con "<", máximo 40 y las capacidades del problema."""
    assert EJEMPLO['metodo'] == 'jacobi' and EJEMPLO['separador'] == ','
    assert EJEMPLO['A'].split('\n') == ['1 -0,05 -0,05 0 0', '-0,6 1 0 0 -0,2', '-0,4 0 1 0 -0,2',
                                        '0 -0,45 -0,45 1 0', '0 0 0 -0,4 1']
    assert EJEMPLO['b'] == '1000 0 0 0 0' and EJEMPLO['x0'] == ''
    assert (EJEMPLO['ema'], EJEMPLO['maximo'], EJEMPLO['comparacion'], EJEMPLO['omega']) == ('0,000001', '40', '<',
                                                                                          '1,1')
    assert EJEMPLO['capacidades'] == '3000 900 700 1500 180'


def test_la_respuesta_del_ejemplo_cumple_el_contrato():
    """El ejemplo de la página por el despachador: la respuesta cumple el
    contrato, sin problemas; el destacado es x⁽²⁸⁾ del motor con todas sus
    cifras, la tabla tiene sus 29 filas y hay un paso por fila."""
    respuesta = _respuesta(EJEMPLO)
    assert contrato.revisar_valores(respuesta, True) is None
    assert respuesta['problemas'] == []
    a = [[1.0, -0.05, -0.05, 0.0, 0.0], [-0.6, 1.0, 0.0, 0.0, -0.2], [-0.4, 0.0, 1.0, 0.0, -0.2],
         [0.0, -0.45, -0.45, 1.0, 0.0], [0.0, 0.0, 0.0, -0.4, 1.0]]
    motor = correr(sel.jacobi(a, [1000.0, 0.0, 0.0, 0.0, 0.0], 1e-6, sel.MENOR, 40))
    x = motor.verificaciones['solucion']
    destacado = respuesta['destacado']
    assert destacado['estado'] == vista.OK and destacado['titulo'] == 'Solución aproximada x⁽²⁸⁾'
    assert destacado['valor'] == '(' + '; '.join([vista.texto_de_numero(v, ',') for v in x]) + ')'
    assert destacado['detalle'].startswith('Convergió en la iteración 28')
    tabla = respuesta['tabla']
    assert tabla['columnas'] == ['Iteración', 'X1', 'X2', 'X3', 'X4', 'X5', 'Error', 'Observación']
    assert len(tabla['filas']) == 29
    assert tabla['filas'][0] == ['0', '0,0', '0,0', '0,0', '0,0', '0,0', '', '']
    assert tabla['filas'][1][1] == '1000,0' and tabla['filas'][-1][7] == 'FIN'
    assert [p['fila'] for p in respuesta['pasos']] == [str(i) for i in range(29)]
    assert len(respuesta['geometria']['grafico']['pasos']) == 29
    # La decisión: la base de datos (nodo 5) se satura primero.
    assert respuesta['decision'].startswith('Se satura primero el nodo 5 (base de datos): procesa 205 peticiones/s')
    assert 'u₅ ≈ 113,9 %' in respuesta['decision']


@pytest.mark.parametrize('metodo,pasos', [('gauss', 20), ('jacobi', 29), ('gauss_seidel', 12), ('sor', 13)])
def test_cada_metodo_por_el_despachador(metodo, pasos):
    """Los cuatro métodos con el ejemplo: contrato, sin problemas, la carga
    de cada nodo a menos de 10⁻⁶ relativo de la exacta y la misma decisión.
    En Gauss, un paso por operación de fila y el eje de las filas sin signo
    (la fila 1 arriba)."""
    respuesta = _respuesta(dict(EJEMPLO, metodo=metodo))
    assert contrato.revisar_valores(respuesta, True) is None
    assert respuesta['problemas'] == [] and respuesta['destacado']['estado'] == vista.OK
    valores = respuesta['destacado']['valor'][1:-1].split('; ')
    for texto, exacta in zip(valores, SOLUCION_RED_BASE):
        assert abs(Fraction(texto.replace(',', '.')) - exacta) < exacta * Fraction(1, 10 ** 6)
    assert len(respuesta['pasos']) == pasos and len(respuesta['tabla']['filas']) == pasos
    assert respuesta['decision'].startswith('Se satura primero el nodo 5')
    if metodo == 'gauss':
        assert respuesta['grafico']['eje_x']['rotulos'] == ['x₁', 'x₂', 'x₃', 'x₄', 'x₅', 'b']
        assert respuesta['grafico']['eje_y']['rotulos'] == ['E₁', 'E₂', 'E₃', 'E₄', 'E₅']
        assert respuesta['pasos'][5]['texto'].startswith('Etapa 1: E₂ − m₂₁·E₁ → E₂, con m₂₁ = a₂₁/a₁₁ = -0,6.')
        assert respuesta['pasos'][-1]['texto'].startswith(
            'Sustitución hacia atrás: x₁ = (b₁ − a₁₂·x₂ − … − a₁₅·x₅)/a₁₁')
    else:
        assert respuesta['grafico']['eje_x']['rotulos'] == ['1', '2', '3', '4', '5']
        assert respuesta['grafico']['eje_x']['titulo'] == ('nodo i: 1 balanceador · 2 servidor A · 3 servidor B · '
                                                           '4 caché · 5 base de datos')


def test_gauss_con_intercambio_dibuja_la_matriz_ya_intercambiada():
    """TP4, Ej. 3 a (pide intercambio en la etapa 1): las dos filas del
    intercambio muestran la matriz ya intercambiada, con las dos filas
    resaltadas, y nunca una ecuación repetida."""
    datos = dict(EJEMPLO, metodo='gauss', A='2 -1 1\n3 3 9\n3 3 5', b='-1 0 4', capacidades='')
    respuesta = _respuesta(datos)
    assert contrato.revisar_valores(respuesta, True) is None and respuesta['problemas'] == []
    textos = [p['texto'] for p in respuesta['pasos']]
    assert textos[3].startswith('Etapa 1, pivoteo parcial: E₁ ↔ E₂.')
    assert textos[4].startswith('Etapa 1, pivoteo parcial: E₂ ↔ E₁.')
    # En los dos pasos del intercambio, [A | b] ya intercambiada tiene 11
    # coeficientes distintos de 0: la fila 1 (3 3 9 | 0) tiene 3, y las filas
    # 2 (2 −1 1 | −1) y 3 (3 3 5 | 4), 4 cada una. Las dos filas resaltadas
    # (serie-2) son las intercambiadas: 3 + 4 cuadros.
    pasos = respuesta['geometria']['grafico']['pasos']
    for k in (3, 4):
        assert len(pasos[k]) == 11
        assert len([f for f in pasos[k] if f['clase'] == 'serie-2']) == 7
    assert pasos[3] == pasos[4]


@pytest.mark.parametrize('cambio,esperados', [
    ({'A': '1 x\n3 4'}, [('A', r.NUMERO_NO_VALIDO)]),
    ({'A': '1 2\n3'}, [('A', r.FUERA_DE_RANGO)]),
    ({'A': ''}, [('A', r.FUERA_DE_RANGO)]),
    ({'b': '1000 0'}, [('b', r.FUERA_DE_RANGO)]),
    ({'b': '1000 0 0 0 cero'}, [('b', r.NUMERO_NO_VALIDO)]),
    ({'x0': '1 2'}, [('x0', r.FUERA_DE_RANGO)]),
    ({'metodo': 'sor', 'omega': '2'}, [('omega', r.FUERA_DE_RANGO)]),
    ({'metodo': 'sor', 'omega': 'uno'}, [('omega', r.NUMERO_NO_VALIDO)]),
    ({'ema': '0'}, [('ema', r.FUERA_DE_RANGO)]),
    ({'ema': 'xyz'}, [('ema', r.NUMERO_NO_VALIDO)]),
    ({'maximo': '0'}, [('maximo', r.FUERA_DE_RANGO)]),
    ({'maximo': '4e1'}, [('maximo', r.NUMERO_NO_VALIDO)]),
    ({'capacidades': '3000 x'}, [('capacidades', r.NUMERO_NO_VALIDO)]),
])
def test_los_problemas_traen_su_campo(cambio, esperados):
    """Un dato no válido da su problema en su campo (la página lo marca), y
    no se calcula: sin destacado ni tabla."""
    respuesta = _respuesta(dict(EJEMPLO, **cambio))
    assert contrato.revisar_valores(respuesta, True) is None
    assert _campos_y_codigos(respuesta) == esperados
    assert respuesta['destacado'] is None and respuesta['tabla']['filas'] == []


def test_capacidades_de_otro_largo_no_impiden_el_calculo():
    """Las capacidades solo son para la decisión: si no tienen un valor por
    nodo o alguna no es positiva, se calcula igual y el problema queda en su
    campo, sin decisión."""
    for capacidades in ('3000 900', '3000 0 700 1500 180'):
        respuesta = _respuesta(dict(EJEMPLO, capacidades=capacidades))
        assert _campos_y_codigos(respuesta) == [('capacidades', r.FUERA_DE_RANGO)]
        assert respuesta['destacado']['estado'] == vista.OK and respuesta['decision'] == ''


@pytest.mark.parametrize('capacidades,comienzo', [
    ('', 'Escribí la capacidad de cada nodo'),
    ('3000 900 700 1500 230', 'Ningún nodo pasa su capacidad, pero el nodo 5 (base de datos) está cerca del '
                              'límite'),
    ('3000 900 700 1500 300', 'Todos los nodos quedan por debajo del 80 % de su capacidad'),
])
def test_la_decision_segun_las_capacidades(capacidades, comienzo):
    """Sin capacidades, la decisión pide escribirlas; con la base a 230 está
    cerca del límite (u ≈ 89 %); a 300, todo holgado y el más exigido es el
    servidor A (nodo 2, u ≈ 75 %)."""
    respuesta = _respuesta(dict(EJEMPLO, capacidades=capacidades))
    assert respuesta['problemas'] == []
    assert respuesta['decision'].startswith(comienzo)


def test_cache_al_80_por_ciento_baja_la_base_de_datos():
    """La prueba que propone la página: con −0,2 en lugar de −0,4 en la última
    fila de A (la caché acierta el 80 %), la base queda en 45000/457 ≈ 98,47
    peticiones/s, el 54,7 % de su capacidad, y la red aguanta."""
    datos = dict(EJEMPLO, A=EJEMPLO['A'].replace('0 0 0 -0,4 1', '0 0 0 -0,2 1'))
    respuesta = _respuesta(datos)
    assert respuesta['problemas'] == []
    x5 = Fraction(respuesta['destacado']['valor'][1:-1].split('; ')[4].replace(',', '.'))
    assert abs(x5 - Fraction(45000, 457)) < Fraction(1, 10 ** 4)
    assert respuesta['decision'].startswith('Todos los nodos quedan por debajo del 80 %')
    # El 54,7 % de la base se lee en la decisión, sin hacer la cuenta.
    assert respuesta['decision'].endswith('u₅ ≈ 54,7 % (base de datos).')


def test_la_decision_muestra_el_uso_de_cada_nodo():
    """Con el ejemplo, la decisión lista uᵢ = xᵢ/Cᵢ de los cinco nodos, con
    sus nombres; sin nombres, solo los uᵢ."""
    respuesta = _respuesta(EJEMPLO)
    assert respuesta['decision'].endswith(' Uso de cada nodo: u₁ ≈ 35,23 % (balanceador); u₂ ≈ 75,02 % '
                                          '(servidor A); u₃ ≈ 66,25 % (servidor B); u₄ ≈ 34,17 % (caché); '
                                          'u₅ ≈ 113,9 % (base de datos).')
    respuesta = _respuesta(dict(EJEMPLO, nombres=''))
    assert respuesta['decision'].endswith(' Uso de cada nodo: u₁ ≈ 35,23 %; u₂ ≈ 75,02 %; u₃ ≈ 66,25 %; '
                                          'u₄ ≈ 34,17 %; u₅ ≈ 113,9 %.')


def test_los_finales_del_motor_tienen_su_texto():
    """Cada final y aviso del motor que llega a la página tiene su texto
    propio (registrado en ui/unidad_sel.py), no el genérico."""
    for clave in [(r.MOTIVO_CORTE, r.DIVISOR_CERO, 'aᵢᵢ = 0'), (r.MOTIVO_CORTE, r.PIVOTE_NULO, ''),
                  (r.MOTIVO_CORTE, r.DESBORDAMIENTO, 'intermedios de SEL'),
                  (r.ADVERTENCIA, r.NO_DIAGONAL_DOMINANTE, '')]:
        assert catalogo.tiene_mensaje(clave)
    sin_capacidades = dict(EJEMPLO, capacidades='')
    # aᵢᵢ = 0: no itera; el aviso de la diagonal va después del motivo.
    respuesta = _respuesta(dict(sin_capacidades, A='0 1\n1 1', b='1 2'))
    assert respuesta['problemas'][0]['mensaje'] == ('Divisor cero: a₁₁ = 0, y Jacobi, Gauss-Seidel y SOR dividen '
                                                    'por aᵢᵢ.')
    assert respuesta['destacado'] is None
    # Pivote nulo en la segunda columna (filas proporcionales).
    respuesta = _respuesta(dict(sin_capacidades, metodo='gauss', A='1 2\n2 4', b='1 2'))
    assert respuesta['problemas'][0]['mensaje'].startswith('Pivote nulo: en la columna 2 todos los candidatos')
    # ρ(T) > 1: máximo de iteraciones con aviso en el destacado, y el aviso de la diagonal.
    respuesta = _respuesta(dict(sin_capacidades, A='1 2\n3 1', b='3 4', maximo='50'))
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert respuesta['problemas'][0]['mensaje'].startswith('La matriz no es estrictamente diagonal dominante por '
                                                           'filas: en las filas 1 y 2')
    # Con máximo 5000 desborda antes (hacia el barrido 790).
    respuesta = _respuesta(dict(sin_capacidades, A='1 2\n3 1', b='3 4', maximo='5000'))
    assert respuesta['problemas'][0]['mensaje'].startswith('Desbordamiento o resultado no numérico: en la '
                                                           'iteración ')
    assert contrato.revisar_valores(respuesta, True) is None


def test_sistemas_grandes():
    """Con 12 ecuaciones, Gauss no dibuja la grilla (sería demasiado grande)
    y el destacado remite a la tabla; Jacobi con 50 dibuja una barra por
    incógnita en cada paso."""
    def sistema(n):
        filas = []
        for i in range(n):
            filas.append(' '.join(['4' if i == j else ('1' if abs(i - j) == 1 else '0') for j in range(n)]))
        return '\n'.join(filas), ' '.join(['1'] * n)
    a, b = sistema(12)
    respuesta = _respuesta(dict(EJEMPLO, metodo='gauss', A=a, b=b, capacidades=''))
    assert contrato.revisar_valores(respuesta, True) is None
    assert respuesta['grafico'] is None and respuesta['pasos'] == []
    assert respuesta['destacado']['valor'] == 'x₁ … x₁₂: en la tabla'
    a, b = sistema(50)
    respuesta = _respuesta(dict(EJEMPLO, metodo='jacobi', A=a, b=b, capacidades=''))
    assert contrato.revisar_valores(respuesta, True) is None and respuesta['problemas'] == []
    assert len(respuesta['geometria']['grafico']['pasos'][1]) == 100      # 50 barras y 50 puntos anteriores


# ---------------------------------------------------------------------------
# Cuándo x no es la solución: pivote chico, residuo, máximo de iteraciones
# ---------------------------------------------------------------------------

# Una matriz singular (la fila 3 es 2·fila 2 − fila 1) que con pivoteo
# parcial no da un pivote 0 exacto, por el redondeo.
A_SINGULAR = [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6], [0.7, 0.8, 0.9]]

# La red base en doble, con e = 1000 en el balanceador.
A_RED = [[1.0, -0.05, -0.05, 0.0, 0.0], [-0.6, 1.0, 0.0, 0.0, -0.2], [-0.4, 0.0, 1.0, 0.0, -0.2],
         [0.0, -0.45, -0.45, 1.0, 0.0], [0.0, 0.0, 0.0, -0.4, 1.0]]
B_RED = [1000.0, 0.0, 0.0, 0.0, 0.0]


def test_gauss_avisa_el_pivote_chico():
    """El tercer pivote vale 2⁻⁵³ ≈ 1,1·10⁻¹⁶ y su fila original (la 2) tiene
    máximo 0,6: |pivote| ≤ 3·u·0,6. El cálculo termina (x ≈ 10¹⁵, ‖r‖∞ =
    0,25) y avisa."""
    res = correr(sel.eliminacion_gaussiana(A_SINGULAR, [1.0, 2.0, 4.0]))
    assert res.motivo_corte.codigo == r.CALCULO_COMPLETO
    assert [(a.codigo, a.datos) for a in res.advertencias] == [
        (r.PIVOTE_CHICO, {'columnas': [3], 'pivote': math.ldexp(1.0, -53), 'escala': 0.6})]
    assert res.verificaciones['norma_residuo'] == 0.25
    assert math.fabs(res.verificaciones['solucion'][1]) > 1e15


@pytest.mark.parametrize('a,b', [([[1e-17, 1.0], [1.0, 1.0]], [1.0, 2.0]), (A_RED, B_RED)])
def test_gauss_sin_pivote_chico(a, b):
    """Con pivoteo, [[10⁻¹⁷, 1], [1, 1]] sube el 1 y no avisa; la red tampoco."""
    res = correr(sel.eliminacion_gaussiana(a, b))
    assert res.motivo_corte.codigo == r.CALCULO_COMPLETO and res.advertencias == []


def test_el_residuo_desmiente_un_corte_sin_avance():
    """SOR con ω = 10⁻⁹ casi no se mueve de x⁽⁰⁾ = 0: la diferencia entre
    iteraciones cumple el EMA en la iteración 2, con ‖r‖∞ ≈ 1000. Como
    ‖x − x*‖∞ ≥ ‖r‖∞/‖A‖∞ (‖A‖∞ = 1,9), el error es de por lo menos 526."""
    res = correr(sel.sor(A_RED, B_RED, 1e-9, 1e-6))
    assert res.motivo_corte.codigo == r.CONVERGIO and res.motivo_corte.datos['iteracion'] == 2
    [aviso] = res.advertencias
    assert aviso.codigo == r.ERROR_MAYOR_QUE_EMA
    assert aviso.datos['iteracion'] == 2 and aviso.datos['ema'] == 1e-6
    assert aviso.datos['cota'] == aviso.datos['norma_residuo'] / 1.9
    assert 526 < aviso.datos['cota'] < 527


@pytest.mark.parametrize('ema', [1e-6, 1e-10, 1e-12, 1e-13, 1e-14])
def test_el_residuo_no_avisa_por_redondeo(ema):
    """Jacobi en la red con EMA cada vez más chico: el residuo nunca prueba
    que el error pase el EMA (al residuo se le descuenta el redondeo)."""
    res = correr(sel.jacobi(A_RED, B_RED, ema, maximo=1000))
    assert res.motivo_corte.codigo == r.CONVERGIO and res.advertencias == []


def test_un_sistema_singular_puede_converger():
    """Limitación conocida: Gauss-Seidel con
    [[1, 1], [1, 1]] y b = (2, 2) llega a (2, 0), una de las infinitas
    soluciones, con residuo 0. Solo queda el aviso de la diagonal."""
    res = correr(sel.gauss_seidel([[1.0, 1.0], [1.0, 1.0]], [2.0, 2.0], 1e-6))
    assert res.motivo_corte.codigo == r.CONVERGIO and res.verificaciones['solucion'] == [2.0, 0.0]
    assert [a.codigo for a in res.advertencias] == [r.NO_DIAGONAL_DOMINANTE]


@requiere_numpy
def test_sor_diverge_con_diagonal_dominante():
    """[[1; 0,5]; [−0,5; 1]] es estrictamente diagonal dominante, pero SOR
    con ω = 1,5 tiene ρ(T_ω) ≈ 1,38: el error crece de 2,625 a más de 10⁵ en
    40 iteraciones (la aclaración de sel.html para SOR)."""
    a = [[1.0, 0.5], [-0.5, 1.0]]
    assert sel.filas_no_dominantes(a) == []
    matriz = np.array(a)
    d, l, u = np.diag(np.diag(matriz)), -np.tril(matriz, -1), -np.triu(matriz, 1)
    t = np.linalg.solve(d - 1.5 * l, (1 - 1.5) * d + 1.5 * u)
    assert 1.38 < max(abs(np.linalg.eigvals(t))) < 1.39
    res = correr(sel.sor(a, [1.0, 1.0], 1.5, 1e-6))
    assert res.motivo_corte.codigo == r.MAXIMO_ITERACIONES
    assert res.filas[1][3] == 2.625 and res.filas[-1][3] > 1e5


def test_omega_que_sugiere_la_pagina():
    """En la red, SOR con ω = 1,1 tarda 12 iteraciones, una más que
    Gauss-Seidel (11), y con ω = 1,03, 8 (lo que dice sel.html)."""
    def iteraciones(res):
        return res.verificaciones['iteraciones']
    assert iteraciones(correr(sel.gauss_seidel(A_RED, B_RED, 1e-6))) == 11
    assert iteraciones(correr(sel.sor(A_RED, B_RED, 1.1, 1e-6))) == 12
    assert iteraciones(correr(sel.sor(A_RED, B_RED, 1.03, 1e-6))) == 8


def test_los_avisos_nuevos_tienen_su_texto():
    assert catalogo.tiene_mensaje((r.ADVERTENCIA, r.PIVOTE_CHICO, ''))
    assert catalogo.tiene_mensaje((r.ADVERTENCIA, r.ERROR_MAYOR_QUE_EMA, ''))


def test_sin_convergencia_no_se_decide():
    """Jacobi con máximo 3: x⁽³⁾ deja la base en 0, pero la decisión no dice
    que la red aguanta: dice que no se puede decidir. El destacado cuenta que
    el error bajó sin llegar al EMA."""
    respuesta = _respuesta(dict(EJEMPLO, maximo='3'))
    assert respuesta['problemas'] == [] and respuesta['destacado']['estado'] == vista.AVISO
    assert 'El error bajó de 1000,0 (iteración 1) a 450,0 (iteración 3)' in respuesta['destacado']['detalle']
    # El título no dice "solución" si no convergió.
    assert respuesta['destacado']['titulo'] == 'Última iteración x⁽³⁾ (no convergió)'
    assert respuesta['decision'].startswith('No convergió: con este x no se puede decidir')
    assert contrato.revisar_valores(respuesta, True) is None


def test_si_el_error_crece_lo_dice():
    """SOR con ω = 1,5 en una matriz diagonal dominante: el destacado dice
    que el error creció y no se decide."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='sor', omega='1,5', A='1 0,5\n-0,5 1', b='1 1', capacidades=''))
    assert respuesta['problemas'] == [] and respuesta['destacado']['estado'] == vista.AVISO
    detalle = respuesta['destacado']['detalle']
    assert 'El error (la diferencia entre dos iteraciones) creció de 2,625 (iteración 1) a ' in detalle
    assert 'las iteraciones se separan cada vez más. Probá otro ω.' in detalle
    assert respuesta['destacado']['titulo'] == 'Última iteración x⁽⁴⁰⁾ (no convergió)'
    assert respuesta['decision'].startswith('No convergió')


@pytest.mark.parametrize('metodo, a, maximo, medio, ultimo', [
    # T_J es una rotación (ρ = 1): el error vale 1 en todas las iteraciones.
    ('jacobi', '1 1\n-1 1', '40', '1,0 (iteración 20)', '1,0 (iteración 40)'),
    # Σⱼ≠ᵢ |aᵢⱼ| = 1 = |aᵢᵢ| (ρ(T_J) = 1): en doble baja unos ulp y se queda.
    ('jacobi', '1 0,7 0,2 0,1\n0,7 1 0,2 0,1\n0,7 0,2 1 0,1\n0,7 0,2 0,1 1', '2000',
     '0,9999999999999996 (iteración 1000)', '0,9999999999999996 (iteración 2000)'),
])
def test_si_el_error_no_baja_no_sugiere_mas_iteraciones(metodo, a, maximo, medio, ultimo):
    """Con ρ(T) = 1 el error no baja: no tiene que decir "El error bajó de
    1,0 a 1,0… probá con más iteraciones"."""
    n = len(a.split('\n'))
    respuesta = _respuesta(dict(EJEMPLO, metodo=metodo, A=a, b=' '.join(['1'] * n), capacidades='', nombres='',
                                maximo=maximo))
    destacado = respuesta['destacado']
    assert destacado['estado'] == vista.AVISO and destacado['titulo'].endswith('(no convergió)')
    assert ('El error (la diferencia entre dos iteraciones) no baja: pasó de ' + medio + ' a ' + ultimo + '. Las '
            'iteraciones no se acercan, así que con más iteraciones tampoco llega al EMA. Reordená las '
            'ecuaciones') in destacado['detalle']
    assert 'probá con más iteraciones' not in destacado['detalle'] and 'bajó' not in destacado['detalle']
    assert respuesta['decision'].startswith('No convergió')


def test_con_una_sola_iteracion():
    respuesta = _respuesta(dict(EJEMPLO, maximo='1'))
    assert 'Con una sola iteración, el error es 1000,0:' in respuesta['destacado']['detalle']


def test_el_residuo_que_desmiente_el_corte_se_ve_en_la_pagina():
    """SOR con ω = 10⁻⁹: "convergió", pero el destacado sale con aviso, el
    problema explica el residuo y no se decide."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='sor', omega='0,000000001'))
    assert _campos_y_codigos(respuesta) == [('', r.ERROR_MAYOR_QUE_EMA)]
    assert respuesta['problemas'][0]['mensaje'].startswith(
        'Error estimado mayor que el EMA: el residuo ‖b − A·x‖∞ = 1000 muestra que x⁽²⁾ está a por lo menos '
        '526,3 de la solución')
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert respuesta['destacado']['detalle'].startswith('Convergió en la iteración 2')
    assert respuesta['destacado']['titulo'] == 'Última iteración x⁽²⁾ (no es la solución)'
    assert respuesta['decision'].startswith('El residuo muestra que x⁽²⁾ no es la solución')
    assert contrato.revisar_valores(respuesta, True) is None


def test_el_pivote_chico_se_ve_en_la_pagina():
    """Gauss con la matriz singular: aviso del pivote chico, destacado con
    aviso y sin decisión."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='gauss', A='0,1 0,2 0,3\n0,4 0,5 0,6\n0,7 0,8 0,9', b='1 2 4'))
    assert _campos_y_codigos(respuesta) == [('', r.PIVOTE_CHICO)]
    assert respuesta['problemas'][0]['mensaje'].startswith(
        'Pivote chico respecto de su fila: en la columna 3, el pivote es del orden del redondeo frente a los '
        'coeficientes de su fila (vale 1,11e-16 y el mayor de su fila, 0,6)')
    assert respuesta['destacado']['titulo'] == 'x calculado' and respuesta['destacado']['estado'] == vista.AVISO
    assert respuesta['decision'].startswith('Hubo un pivote del orden del redondeo')
    assert contrato.revisar_valores(respuesta, True) is None


def test_la_garantia_de_la_diagonal_no_se_muestra_para_sor():
    """El teorema de la p. 19 es de Jacobi y Gauss-Seidel: en sel.html, el
    párrafo de la garantía no se muestra con SOR, y SOR tiene su aclaración."""
    with open(os.path.join(RAIZ, 'sel.html'), encoding='utf-8') as archivo:
        pagina = archivo.read()
    def bloque_de(texto):
        inicio = pagina.rindex('data-metodos=', 0, pagina.index(texto))
        return pagina[inicio:pagina.index('>', inicio)]
    assert bloque_de('Jacobi y Gauss-Seidel convergen') == 'data-metodos="jacobi gauss_seidel"'
    assert bloque_de('Teorema de Ostrowski-Reich') == 'data-metodos="sor"'
    assert bloque_de('Que una matriz sea estrictamente diagonal dominante no alcanza') == 'data-metodos="sor"'
    assert 'converge seguro' not in pagina


def test_las_formulas_no_tienen_un_menor_que_parezca_etiqueta():
    """Dentro de \\( … \\), un '<' pegado a una letra (\\sum_{j<i}) el
    navegador lo lee como el comienzo de una etiqueta y se come la fórmula
    hasta el próximo '>': se escribe &lt; (y &gt;, por simetría)."""
    with open(os.path.join(RAIZ, 'sel.html'), encoding='utf-8') as archivo:
        pagina = archivo.read()
    partes = pagina.split('\\(')[1:]
    assert len(partes) > 0
    for parte in partes:
        formula = parte.split('\\)')[0]
        for i in range(len(formula) - 1):
            assert not (formula[i] == '<' and formula[i + 1].isalpha()), formula


# ---------------------------------------------------------------------------
# Teoría como en las diapositivas y marcas de los ejes
# ---------------------------------------------------------------------------

def _centros(formas, clases, eje):
    """El centro en x (eje 0) o en y (eje 1) de cada área de esas clases, en
    las coordenadas de dibujo [0, 1], ordenados y sin repetir."""
    centros = set()
    for forma in formas:
        if forma['forma'] == 'area' and forma['clase'] in clases:
            valores = forma['puntos'][eje::2]
            centros.add(round((min(valores) + max(valores)) / 2, 12))
    return sorted(centros)


def _posiciones(textos_del_eje):
    return [round(float(p[:-1]) / 100, 12) for p in textos_del_eje['posiciones']]


@pytest.mark.parametrize('capacidades', ['3000 900 700 1500 180', ''])
def test_el_eje_de_las_barras_marca_cada_nodo(capacidades):
    """Una marca por nodo, justo en el centro de su barra (los nombres van
    en el título del eje: en una marca no entran); las líneas de guía van
    en las mismas marcas."""
    respuesta = _respuesta(dict(EJEMPLO, capacidades=capacidades))
    eje = respuesta['grafico']['eje_x']
    assert eje['rotulos'] == ['1', '2', '3', '4', '5'] and eje['titulo'].startswith('nodo i: 1 balanceador · ')
    barras = _centros(respuesta['geometria']['grafico']['pasos'][3], ('serie-2', 'intervalo'), 0)
    assert _posiciones(eje) == barras
    assert [round(f, 12) for f in respuesta['geometria']['grafico']['marcas_x']] == barras
    assert contrato.revisar_valores(respuesta, True) is None


def test_la_grilla_marca_cada_columna_y_cada_ecuacion():
    """x₁ … x₅ y b en el centro de cada columna, E₁ … E₅ en el de cada fila
    (la matriz inicial tiene todas las columnas con algún coeficiente)."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='gauss'))
    formas = [f for paso in respuesta['geometria']['grafico']['pasos'][:5] for f in paso]
    clases = ('serie-1', 'serie-2', 'serie-3', 'intervalo')
    assert _posiciones(respuesta['grafico']['eje_x']) == _centros(formas, clases, 0)
    assert _posiciones(respuesta['grafico']['eje_y']) == _centros(formas, clases, 1)


def test_nombres_que_no_son_uno_por_nodo_no_se_usan():
    """Con otro sistema, los nombres del ejemplo no corresponden: se ignoran
    sin marcar un problema, y el eje marca 1 … n."""
    respuesta = _respuesta(dict(EJEMPLO, A='4 1\n1 3', b='1 2', capacidades=''))
    assert respuesta['problemas'] == []
    assert respuesta['grafico']['eje_x']['rotulos'] == ['1', '2'] and respuesta['grafico']['eje_x']['titulo'] == 'nodo i'
    respuesta = _respuesta(dict(EJEMPLO, nombres='', capacidades='3000 900 700 1500 230'))
    assert respuesta['decision'].startswith('Ningún nodo pasa su capacidad, pero el nodo 5 está cerca')
    respuesta = _respuesta(dict(EJEMPLO, nombres='a; ; c; d; e'))
    assert respuesta['grafico']['eje_x']['titulo'] == 'nodo i'


def test_con_mas_de_diez_nodos_quedan_las_marcas_automaticas():
    n = 12
    filas = [' '.join(['4' if i == j else ('1' if abs(i - j) == 1 else '0') for j in range(n)]) for i in range(n)]
    respuesta = _respuesta(dict(EJEMPLO, A='\n'.join(filas), b=' '.join(['1'] * n), capacidades='', nombres=''))
    assert len(respuesta['grafico']['eje_x']['rotulos']) < n


def test_el_aviso_de_la_diagonal_dice_la_condicion_de_la_diapositiva():
    """Iterativos p. 18 y 19: el texto nombra la condición y a quién
    garantiza; la sugerencia usa la definición, no "el mayor de su fila".
    Con SOR no se avisa (ver test_tp4_ej8_sor)."""
    respuesta = _respuesta(dict(EJEMPLO, A='1 2\n3 1', b='3 4', capacidades='', maximo='50'))
    [aviso] = respuesta['problemas']
    assert aviso['mensaje'].endswith('|aᵢᵢ| no es mayor que la suma de los otros |aᵢⱼ|: no se cumple la condición '
                                     'de la diapositiva que garantiza que Jacobi y Gauss-Seidel converjan (pueden '
                                     'converger igual).')
    assert aviso['sugerencia'] == ('Si no converge, reordená las ecuaciones para que en cada fila |aᵢᵢ| sea mayor '
                                   'que la suma de los otros |aᵢⱼ|.')
    # Jacobi diverge: la columna Error crece y la sugerencia no es "otro ω".
    detalle = respuesta['destacado']['detalle']
    assert 'las iteraciones se separan cada vez más. Reordená las ecuaciones' in detalle
    respuesta = _respuesta(dict(EJEMPLO, metodo='sor', A='1 2\n3 1', b='3 4', capacidades='', maximo='50'))
    assert [p['codigo'] for p in respuesta['problemas']] == []


def test_los_nombres_y_la_notacion_del_material():
    """Directos p. 4, 9, 13 y 23; Iterativos p. 20 y 29: "eliminación
    gaussiana con pivoteo parcial", "sustitución hacia atrás", "vector
    residual r = b − Ax" y la solución sin asterisco."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='gauss'))
    assert respuesta['destacado']['titulo'] == 'Solución x'
    assert respuesta['destacado']['detalle'].startswith('Cálculo completo: eliminación gaussiana con pivoteo '
                                                        'parcial y sustitución hacia atrás. Vector residual '
                                                        'r = b − Ax: ‖r‖∞ = ')
    intercambio = _respuesta(dict(EJEMPLO, metodo='gauss', A='2 -1 1\n3 3 9\n3 3 5', b='-1 0 4', capacidades=''))
    assert ('El pivote es el de mayor magnitud de la columna 1 desde la diagonal hacia abajo, máx |aᵢₖ| con '
            'k ≤ i ≤ n') in intercambio['pasos'][3]['texto']
    with open(os.path.join(RAIZ, 'sel.html'), encoding='utf-8') as archivo:
        pagina = archivo.read()
    for texto in ['<option value="gauss">Eliminación gaussiana con pivoteo parcial</option>',
                  '<option value="sor">SOR (sobrerrelajación)</option>',
                  'si y solo si \\(\\rho(T) < 1\\)', 'las condiciones de abajo son suficientes, no necesarias',
                  '\\(\\lVert v \\rVert_\\infty = \\max_i |v_i|\\)', '(si dejás el campo vacío, \\(x^{(0)} = 0\\))',
                  '\\(|a_{ii}| > \\sum_{j \\ne i} |a_{ij}|\\)', 'Necesita \\(a_{ii} \\ne 0\\)',
                  '(subrelajación)', '(sobrerrelajación, SOR)', 'probablemente sean mejores aproximaciones',
                  '\\(59{,}14/0{,}003000 \\approx 20000\\)', '\\(\\max_{k \\le i \\le n} |a_{ik}^{(k)}|\\)',
                  'está asegurado cuando \\(A\\) es definida positiva y tridiagonal',
                  'la fórmula da \\(\\omega \\approx 1{,}058\\), que tarda 10 iteraciones',
                  'Definida positiva quiere decir simétrica', 'Diapositivas de métodos iterativos, p. 30.',
                  'la distancia de \\(x^{(k)}\\) a \\(x\\) es por lo menos', 'Un residuo chico no asegura lo contrario',
                  'Hecho con Pyodide. Todo se calcula en tu navegador, en doble precisión, sin redondear los '
                  'valores intermedios: el redondeo es solo para mostrar.']:
        assert texto in pagina, texto
    for texto in ['regresiva', 'x^*', 'x*', 'Gauss con pivoteo parcial']:
        assert texto not in pagina, texto


# ---------------------------------------------------------------------------
# La decisión solo con datos del escenario: A = I − Pᵀ de una red válida,
# b ≥ 0 y cargas posibles
# ---------------------------------------------------------------------------

FINAL_NEUTRO = ('. La decisión es para una red de servidores: A = I − Pᵀ, con cada fracción pᵢⱼ ≥ 0 y ningún nodo '
                'que derive más del 100 % de lo que procesa, y llegadas b ≥ 0.')


def _cambiar_fila(fila, nueva):
    """El ejemplo con la fila (desde 1) de A cambiada."""
    filas = EJEMPLO['A'].split('\n')
    filas[fila - 1] = nueva
    return '\n'.join(filas)


@pytest.mark.parametrize('cambios, motivo', [
    # +0,4 en lugar de −0,4: la base queda en −176 y no puede decir "la red aguanta el pico".
    (dict(A=_cambiar_fila(5, '0 0 0 0,4 1')),
     'el coeficiente de la fila 5, columna 4 de A es positivo: el nodo 4 (caché) le mandaría al nodo 5 (base de '
     'datos) una fracción negativa de lo que procesa'),
    # La caché manda a la base el 250 %: no puede decir "Saturados: 2, 3 y 5".
    (dict(metodo='gauss', A=_cambiar_fila(5, '0 0 0 -2,5 1')),
     'la columna 4 de A suma menos que 0: el nodo 4 (caché) derivaría más del 100 % de lo que procesa, y la red '
     'crearía peticiones'),
    # El balanceador reparte 0,6 + 0,6.
    (dict(A=_cambiar_fila(3, '-0,6 0 1 0 -0,2')),
     'la columna 1 de A suma menos que 0: el nodo 1 (balanceador) derivaría más del 100 % de lo que procesa, y la '
     'red crearía peticiones'),
    (dict(A=_cambiar_fila(1, '1,5 -0,05 -0,05 0 0')),
     'el coeficiente de la diagonal de la fila 1 de A es mayor que 1: el nodo 1 (balanceador) se mandaría a sí '
     'mismo una fracción negativa'),
    (dict(b='1000 0 0 0 -1'), 'la llegada de afuera del nodo 5 (base de datos) (en b) es negativa'),
    # Una red válida, pero x⁽⁰⁾ lejos y un EMA grande: corta con una carga negativa.
    (dict(x0='0 0 0 0 -3000', ema='2000'),
     'la carga del nodo 4 (caché) da negativa (-540 peticiones/s), y eso no es posible'),
    # Un sistema cualquiera (no es I − Pᵀ): sin decisión y sin marcar las capacidades.
    (dict(A='4 1\n1 3', b='1 2', nombres=''),
     'el coeficiente de la diagonal de la fila 1 de A es mayor que 1: el nodo 1 se mandaría a sí mismo una '
     'fracción negativa'),
])
def test_sin_una_red_valida_no_se_decide(cambios, motivo):
    respuesta = _respuesta(dict(EJEMPLO, **cambios))
    assert respuesta['problemas'] == []
    assert respuesta['destacado']['estado'] == vista.OK
    assert respuesta['decision'] == 'Con estos datos no se decide qué nodo se satura, porque ' + motivo + FINAL_NEUTRO
    assert contrato.revisar_valores(respuesta, True) is None


@pytest.mark.parametrize('cambios, comienzo', [
    # El experimento que propone la página: la caché acierta el 80 %.
    (dict(A=_cambiar_fila(5, '0 0 0 -0,2 1')), 'Todos los nodos quedan por debajo del 80 %'),
    # 0,7 + 0,2 + 0,1 = 1 exacto, aunque en doble no dé 1: en los dos órdenes es una red.
    (dict(A='1 0 0 0\n-0,7 1 0 0\n-0,2 0 1 0\n-0,1 0 0 1', b='100 0 0 0', capacidades='200 80 30 20', nombres=''),
     'Ningún nodo pasa su capacidad, pero el nodo 2 está cerca del límite'),
    (dict(A='1 0 0 0\n-0,1 1 0 0\n-0,2 0 1 0\n-0,7 0 0 1', b='100 0 0 0', capacidades='200 80 30 20', nombres=''),
     'Se satura primero el nodo 4'),
])
def test_con_una_red_valida_se_decide(cambios, comienzo):
    respuesta = _respuesta(dict(EJEMPLO, **cambios))
    assert respuesta['decision'].startswith(comienzo)


def test_red_del_sistema_coincide_con_armar_red():
    """La red leída de A = I − Pᵀ es válida si y solo si armar_red acepta P
    (mil redes al azar de hasta 4 nodos, con décimos, que suman en decimal
    exacto). Con P no válida, A se arma igual, como si se escribiera a mano."""
    import random
    azar = random.Random(20261211)
    validas = 0
    for _ in range(1000):
        n = azar.randint(1, 4)
        # Décimos (0 a 9) y a veces una fila que pasa de 1 o un negativo.
        decimos = [[azar.choice([0, 0, 0, 1, 2, 3, 5, 7, 9]) for _ in range(n)] for _ in range(n)]
        if azar.random() < 0.1:
            decimos[azar.randrange(n)][azar.randrange(n)] = -1
        textos_p = [['0,' + _entero_texto(d) if d >= 0 else '-0,1' for d in fila] for fila in decimos]
        textos_e = [azar.choice(['0', '10', '100']) for _ in range(n)]
        if azar.random() < 0.05:
            textos_e[0] = '-1'
        # A = I − Pᵀ en texto: aᵢᵢ = 1 − pᵢᵢ y aᵢⱼ = −pⱼᵢ, con décimos exactos.
        textos_a = [[_decimos_a_texto(10 - decimos[i][i]) if i == j else _decimos_a_texto(-decimos[j][i])
                     for j in range(n)] for i in range(n)]
        red = sel.armar_red(textos_p, textos_e, ',')
        problema = sel.red_del_sistema(textos_a, textos_e, ',')
        assert (red.problema is None) == (problema is None), (textos_p, textos_e)
        if problema is not None:
            assert problema.datos['causa'] == red.problema.datos['causa']
        validas += red.problema is None
    # Hay de las dos.
    assert 100 < validas < 900


def _entero_texto(d):
    return '0123456789'[d]


def _decimos_a_texto(d):
    """d décimos como texto con coma: 10 → '1,0', −3 → '-0,3', 11 → '1,1'."""
    signo = '-' if d < 0 else ''
    d = abs(d)
    return signo + _entero_texto(d // 10) + ',' + _entero_texto(d % 10)


def test_la_pagina_dice_que_la_decision_es_para_una_red():
    with open(os.path.join(RAIZ, 'sel.html'), encoding='utf-8') as archivo:
        pagina = archivo.read()
    assert ('Solo se decide si el sistema es el de una red: si \\(A\\) no lo es (una \\(p_{ij}\\) negativa, o un nodo '
            'que deriva más del 100 % de lo que procesa) o alguna llegada es negativa, la página lo dice y no '
            'decide.') in pagina
