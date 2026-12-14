# test_edo.py — Pruebas de motor/edo.py (Unidad 6, EDO: Euler, Euler
# mejorado y RK4).
#
# Qué verifica:
#   - la forma del resultado: columnas como las planillas, un (hechos, total)
#     por fila, entradas, parámetros, motivo "cálculo completo" y el nombre
#     del Euler mejorado (el "Heun" de EDO 2026, no el del apunte);
#   - cada método contra implementaciones independientes: la misma fórmula
#     escrita con floats de Python (mismos bits), la misma fórmula con
#     decimal a 40 cifras (sin el redondeo del double), la solución analítica
#     y, si está instalado, scipy.integrate.solve_ivp (solo en las pruebas);
#   - el orden observado con la solución analítica: 1, 2 y 4;
#   - las planillas de referencia: "EDO PVI 1 orden.xlsx" (y' = 2xy), el TP7
#     (Ej 1, 2 y 5) y, si está la carpeta privado/, las planillas privadas
#     B (hoja 1) y C (hoja 7),
#     celda por celda: bit a bit donde solo hay operaciones exactas, y con
#     tolerancia donde entran exp, ln o ^ (funciones que no redondean
#     correctamente y difieren entre Excel y CPython en el último bit);
#   - cómo avanza t (a + i·h con el último nodo igual a b, o acumulado como
#     las planillas) y la comparación exacta de (b − a)/h;
#   - los casos que tienen que fallar, con el motivo y la causa correctos;
#   - los dos problemas de Sistemas: las fórmulas con los nombres de los
#     parámetros, los valores para decidir y los resultados esperados;
#   - la operación 'edo' por el despachador: el
#     contrato, el ejemplo de edo.html, cada problema con cada método y cada
#     dato no válido en su campo.
# Valores esperados: las celdas de tests/referencias/*.json (extraídas de las
# planillas), la solución analítica de cada problema, decimal y SciPy.

import asyncio
import json
import math
import os
import re
import struct
from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from motor import edo, expresiones, numeros
from motor import resultado as r
from motor.ieee754 import ErrorDeUso
from ui import contrato, despachador, operaciones, unidad_edo, vista  # noqa: F401 (registra las operaciones)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCIAS = os.path.join(RAIZ, 'tests', 'referencias')


def _carpeta_privada():
    """privado/referencias/ del repositorio (git la ignora). En un worktree
    de git, privado/ está en el checkout principal: se lo encuentra por el
    archivo .git del worktree ("gitdir: <principal>/.git/worktrees/<nombre>").
    Devuelve la ruta, o None si no existe (como en la CI)."""
    candidata = os.path.join(RAIZ, 'privado', 'referencias')
    if os.path.isdir(candidata):
        return candidata
    archivo_git = os.path.join(RAIZ, '.git')
    if os.path.isfile(archivo_git):
        with open(archivo_git, encoding='utf-8') as archivo:
            linea = archivo.read().strip()
        if linea.startswith('gitdir:'):
            gitdir = linea[len('gitdir:'):].strip()
            principal = os.path.dirname(os.path.dirname(os.path.dirname(gitdir)))
            candidata = os.path.join(principal, 'privado', 'referencias')
            if os.path.isdir(candidata):
                return candidata
    return None


PRIVADA = _carpeta_privada()

# Problemas de prueba (f, solución exacta, a, b, y0), con coma decimal:
#   servidor: el problema A de la unidad (lineal);
#   gusano: el problema B (logístico, no lineal);
#   pvi: y' = 2ty, y(1) = 1, de "EDO PVI 1 orden.xlsx" (solución e^(t²−1)).
SERVIDOR = ('-0,05*(y - 25) + 0,04*100', '25 + 0,04*100/0,05 + (45 - (25 + 0,04*100/0,05))*exp(-0,05*t)',
            '0', '60', '45')
GUSANO = ('0,8*y*(1 - y/1000)', '1000/(1 + (1000/2 - 1)*exp(-0,8*t))', '0', '16', '2')
PVI = ('2*t*y', 'exp(t^2 - 1)', '1', '2', '1')

METODOS = [edo.euler, edo.euler_mejorado, edo.rk4]


def correr(generador):
    """Recorre un método (generador) y devuelve (resultado, pasos), con los
    pares (hechos, total) que entregó."""
    pasos = []
    try:
        while True:
            pasos.append(next(generador))
    except StopIteration as fin:
        return fin.value, pasos


def leer(texto, separador=','):
    """Un número escrito, leído como lo lee el formulario."""
    lectura = numeros.leer_numero(texto, separador)
    assert lectura.problema is None, texto
    return lectura.valor


def analizar(texto, variables, separador=','):
    """Una expresión escrita, analizada como la analiza el formulario."""
    expresion, problema = expresiones.analizar(texto, separador, variables)
    assert problema is None, texto
    return expresion


def desde_textos(metodo, f, a, b, h, y0, separador=',', exacta='', modo=edo.MODO_DIAPOSITIVA,
                 version_motor='desarrollo'):
    """El generador del método con los datos escritos como en la página: los
    lee como vista.Formulario (números y expresiones) y llama al motor con
    los valores."""
    expresion_exacta = analizar(exacta, edo.VARIABLES_EXACTA, separador) if exacta != '' else None
    return metodo(analizar(f, edo.VARIABLES_F, separador), leer(a, separador), leer(b, separador),
                  leer(h, separador), leer(y0, separador), expresion_exacta, modo, None, version_motor)


def resolver(metodo, problema, h, modo=edo.MODO_DIAPOSITIVA, con_exacta=True):
    """Corre un método sobre un problema de prueba con paso h (texto)."""
    f, exacta, a, b, y0 = problema
    resultado, _ = correr(desde_textos(metodo, f, a, b, h, y0, ',', exacta if con_exacta else '', modo))
    return resultado


def columna(resultado, nombre):
    """Los valores de una columna de la tabla."""
    j = resultado.columnas.index(nombre)
    return [fila[j] for fila in resultado.filas]


def bits(x):
    """Patrón de 64 bits de un double (para comparar bit a bit, -0,0 incluido)."""
    return struct.pack('>d', x)


# ---------------------------------------------------------------------------
# 1. Forma del resultado
# ---------------------------------------------------------------------------

def test_columnas_como_las_planillas():
    """Las columnas son las de las planillas de referencia: TP7 Ej 1 (Euler:
    iteración, t, y, f(t,y), y siguiente), TP7 Ej 2 (Heun: y predictor y
    f(t+h, y predictor)), TP7 y la planilla privada B (RK4: k1 a k4) y "EDO PVI 1
    orden.xlsx" (y exacto y los errores), estas solo con solución exacta."""
    base = ['iteración', 't', 'y']
    exactas = ['y exacto', 'error real', 'error relativo']
    esperadas = {
        edo.euler: base + ['f(t,y)', 'y siguiente'],
        edo.euler_mejorado: base + ['f(t,y)', 'y predictor (Euler)', 'f(t+h, y predictor)', 'y siguiente'],
        edo.rk4: base + ['k1', 'k2', 'k3', 'k4', 'y siguiente'],
    }
    for metodo in METODOS:
        assert resolver(metodo, PVI, '0,5', con_exacta=False).columnas == esperadas[metodo]
        assert resolver(metodo, PVI, '0,5').columnas == esperadas[metodo] + exactas


def test_un_paso_por_fila_y_resultado_completo():
    """Un (hechos, total) por fila, con total = pasos + 1; la tabla tiene una
    fila por nodo (la última sin pendientes: nada se calcula fuera de
    [a, b]); el motivo es "cálculo completo" (EDO hasta el final del
    intervalo); los parámetros guardan los valores con que se calculó."""
    f, exacta, a, b, y0 = PVI
    resultado, pasos = correr(desde_textos(edo.rk4, f, a, b, '0,25', y0, ',', exacta, edo.MODO_DIAPOSITIVA, 'abc123'))
    assert pasos == [(i, 5) for i in range(1, 6)]
    assert len(resultado.filas) == 5
    assert columna(resultado, 'iteración') == [0, 1, 2, 3, 4]
    assert resultado.filas[-1][3:8] == [None] * 5
    assert resultado.motivo_corte.clave() == (r.MOTIVO_CORTE, r.CALCULO_COMPLETO, 'EDO hasta el final del intervalo')
    assert resultado.error_validacion is None
    assert resultado.version_motor == 'abc123'
    p = resultado.parametros
    assert (p['t0'], p['tf'], p['h'], p['y0'], p['pasos'], p['constantes']) == (1.0, 2.0, 0.25, 1.0, 4, {})
    assert resultado.parametros['modo'] == edo.MODO_DIAPOSITIVA
    assert 'kᵢ = f(…)' in resultado.parametros['convencion_k']
    # "y siguiente" de una fila es el y de la fila siguiente (el mismo double).
    assert columna(resultado, 'y siguiente')[:-1] == columna(resultado, 'y')[1:]


def test_nombre_del_euler_mejorado_y_sus_fuentes():
    """El nombre es el de la UNIDAD 7 y aclara que es el "Heun" de EDO 2026
    y del TP7; la fuente dice que es el predictor-corrector y que no es el
    "Runge-Kutta – Heun" del apunte."""
    resultado = resolver(edo.euler_mejorado, PVI, '0,5')
    assert resultado.metodo == 'Euler mejorado (así en la UNIDAD 7; "Heun" en EDO 2026 y en el TP7)'
    assert 'predictor-corrector' in resultado.fuente_formula and 'UNIDAD 7, p. 20' in resultado.fuente_formula
    assert 'No es el "Runge-Kutta – Heun" del apunte' in resultado.fuente_formula
    assert resolver(edo.euler, PVI, '0,5').fuente_formula.startswith('EDO 2026, pp. 11')
    assert 'UNIDAD 7, pp. 15 y 16' in resolver(edo.euler, PVI, '0,5').fuente_formula
    rk4 = resolver(edo.rk4, PVI, '0,5')
    assert rk4.metodo == 'Runge-Kutta de cuarto orden (RK4)'
    assert rk4.fuente_formula.startswith('EDO 2026, pp. 18 y 19') and 'UNIDAD 7, p. 36' in rk4.fuente_formula


def test_verificaciones():
    """Lo destacado: el último nodo, el error real ahí y el mayor error real,
    con su nodo (en el servidor con h = 5, Euler se aleja más a los 20 min)."""
    resultado = resolver(edo.euler, SERVIDOR, '5')
    v = resultado.verificaciones
    assert v['t_final'] == 60.0
    assert v['y_final'] == resultado.filas[-1][2]
    assert v['exacta_final'] == resultado.filas[-1][5]
    assert v['error_final'] == resultado.filas[-1][6]
    assert v['error_maximo'] == max(columna(resultado, 'error real'))
    assert v['nodo_error_maximo'] == 4
    assert v['exacta_sin_valor'] is None


# ---------------------------------------------------------------------------
# 2. Contra implementaciones independientes
# ---------------------------------------------------------------------------

def _independiente(metodo, f, a, b, h, y0, pasos):
    """La fórmula de la diapositiva escrita con floats de Python, en el mismo
    orden de operaciones que el motor (Euler: y + f·h; Heun: y + h·(k1+k2)/2;
    RK4: y + (h/6)·(((k1 + 2k2) + 2k3) + k4)), con tᵢ = a + i·h y el último
    nodo igual a b. Devuelve la lista de los y en los nodos."""
    t, y = a, y0
    ys = [y]
    for i in range(pasos):
        if metodo is edo.euler:
            y = y + f(t, y) * h
        elif metodo is edo.euler_mejorado:
            k1 = f(t, y)
            k2 = f(t + h, y + k1 * h)
            y = y + h * (k1 + k2) / 2.0
        else:
            k1 = f(t, y)
            k2 = f(t + h / 2.0, y + h / 2.0 * k1)
            k3 = f(t + h / 2.0, y + h / 2.0 * k2)
            k4 = f(t + h, y + h * k3)
            y = y + h / 6.0 * (((k1 + 2.0 * k2) + 2.0 * k3) + k4)
        t = b if i + 1 == pasos else a + (i + 1) * h
        ys.append(y)
    return ys


@pytest.mark.parametrize('metodo', METODOS)
def test_mismos_bits_que_la_formula_escrita_en_python(metodo):
    """El motor (con f escrita en el intérprete) da los mismos bits que la
    fórmula escrita directamente en Python, en el gusano (h = 1 y 0,25) y en
    y' = 2ty (h = 0,1): solo hay operaciones exactas de IEEE 754, así que la
    igualdad vale en cualquier entorno."""
    casos = [
        (GUSANO, lambda t, y: 0.8 * y * (1.0 - y / 1000.0), 0.0, 16.0, 2.0, '1', 1.0, 16),
        (GUSANO, lambda t, y: 0.8 * y * (1.0 - y / 1000.0), 0.0, 16.0, 2.0, '0,25', 0.25, 64),
        (PVI, lambda t, y: 2.0 * t * y, 1.0, 2.0, 1.0, '0,1', 0.1, 10),
    ]
    for problema, f, a, b, y0, h_texto, h, pasos in casos:
        resultado = resolver(metodo, problema, h_texto, con_exacta=False)
        esperado = _independiente(metodo, f, a, b, h, y0, pasos)
        assert [bits(y) for y in columna(resultado, 'y')] == [bits(y) for y in esperado]


def _decimal(metodo, f, t0, y0, h, pasos):
    """La fórmula del método con decimal a 40 cifras, desde los valores
    exactos de los doubles de los datos: sin el redondeo del double, para
    medir solo el redondeo acumulado del motor."""
    with localcontext() as contexto:
        contexto.prec = 40
        t0, y, h = Decimal(t0), Decimal(y0), Decimal(h)
        t = t0
        ys = [y]
        for i in range(pasos):
            if metodo is edo.euler:
                y = y + f(t, y) * h
            elif metodo is edo.euler_mejorado:
                k1 = f(t, y)
                k2 = f(t + h, y + k1 * h)
                y = y + h * (k1 + k2) / 2
            else:
                k1 = f(t, y)
                k2 = f(t + h / 2, y + h / 2 * k1)
                k3 = f(t + h / 2, y + h / 2 * k2)
                k4 = f(t + h, y + h * k3)
                y = y + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
            t = t0 + (i + 1) * h
            ys.append(y)
        return ys


@pytest.mark.parametrize('metodo', METODOS)
def test_contra_decimal_a_40_cifras(metodo):
    """El motor difiere de la misma fórmula calculada con 40 cifras en menos
    de 10⁻¹³ relativo (el redondeo acumulado en 16 pasos del gusano y 12 del
    servidor; un paso agrega unos pocos 10⁻¹⁶). Los coeficientes son los
    doubles exactos de 0,8 y de 0,05 (Decimal(0.8)), así se compara el mismo
    problema."""
    beta, k = Decimal(0.8), Decimal(0.05)
    casos = [
        (GUSANO, lambda t, y: beta * y * (1 - y / 1000), 0.0, 2.0, '1', 1.0, 16),
        (SERVIDOR, lambda t, y: -k * (y - 25) + Decimal(0.04) * 100, 0.0, 45.0, '5', 5.0, 12),
    ]
    for problema, f, t0, y0, h_texto, h, pasos in casos:
        resultado = resolver(metodo, problema, h_texto, con_exacta=False)
        esperado = _decimal(metodo, f, t0, y0, h, pasos)
        for y, referencia in zip(columna(resultado, 'y'), esperado):
            assert abs(Decimal(y) - referencia) <= Decimal('1e-13') * abs(referencia)


def test_rk4_contra_la_solucion_analitica():
    """Con h chico, RK4 queda pegado a la solución analítica (calculada acá
    con math, no con el intérprete): servidor con h = 0,5 min, error < 10⁻⁷ °C;
    gusano con h = 0,0625 h, error < 10⁻⁴ equipos."""
    resultado = resolver(edo.rk4, SERVIDOR, '0,5', con_exacta=False)
    for t, y in zip(columna(resultado, 't'), columna(resultado, 'y')):
        assert abs(y - (105.0 - 60.0 * math.exp(-0.05 * t))) < 1e-7
    resultado = resolver(edo.rk4, GUSANO, '0,0625', con_exacta=False)
    for t, y in zip(columna(resultado, 't'), columna(resultado, 'y')):
        assert abs(y - 1000.0 / (1.0 + 499.0 * math.exp(-0.8 * t))) < 1e-4


def test_columna_exacta_contra_math():
    """La columna "y exacto" (la solución exacta escrita en el intérprete)
    coincide con la fórmula cerrada calculada con math en 10⁻¹⁴ relativo, y
    los errores son |y exacto − y| y |y exacto − y|/|y exacto|."""
    resultado = resolver(edo.euler_mejorado, GUSANO, '1')
    for fila in resultado.filas:
        t, y, exacta, error, relativo = fila[1], fila[2], fila[-3], fila[-2], fila[-1]
        assert abs(exacta - 1000.0 / (1.0 + 499.0 * math.exp(-0.8 * t))) <= 1e-14 * exacta
        assert error == abs(exacta - y)
        assert relativo == error / exacta


def test_rk4_contra_scipy():
    """RK4 con h = 0,01 h en el gusano contra solve_ivp (DOP853, rtol 10⁻¹³)
    en cada hora entera: diferencia < 10⁻⁶ equipos. SciPy se usa solo en las
    pruebas; si no está instalado, la prueba se omite."""
    integrar = pytest.importorskip('scipy.integrate')
    solucion = integrar.solve_ivp(lambda t, y: 0.8 * y * (1.0 - y / 1000.0), (0.0, 16.0), [2.0],
                                  method='DOP853', rtol=1e-13, atol=1e-12,
                                  t_eval=[float(k) for k in range(17)])
    resultado = resolver(edo.rk4, GUSANO, '0,01', con_exacta=False)
    ys = columna(resultado, 'y')
    for k in range(17):
        assert abs(ys[100 * k] - solucion.y[0][k]) < 1e-6


# ---------------------------------------------------------------------------
# 3. Orden observado
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('metodo, orden', [(edo.euler, 1), (edo.euler_mejorado, 2), (edo.rk4, 4)])
@pytest.mark.parametrize('problema, pasos_h', [
    (SERVIDOR, ['6', '3', '1,5', '0,75', '0,375']),
    (GUSANO, ['0,25', '0,125', '0,0625', '0,03125', '0,015625']),
    (PVI, ['0,1', '0,05', '0,025', '0,0125', '0,00625']),
])
def test_orden_observado(metodo, orden, problema, pasos_h):
    """Orden observado p = log₂(E(h)/E(h/2)), con E el mayor error real en
    los nodos (contra la solución exacta): se acerca al orden del método (1,
    2 y 4) a medida que h baja, y con el h más chico queda a menos de 0,05.
    Valores medidos: servidor 1,011, 2,020 y 4,022; gusano 0,998, 1,988 y
    3,987; y' = 2ty 0,956, 1,978 y 3,975 (en todos, el error de RK4 queda
    muy por encima del redondeo)."""
    errores = [resolver(metodo, problema, h).verificaciones['error_maximo'] for h in pasos_h]
    observados = [math.log2(errores[i] / errores[i + 1]) for i in range(len(errores) - 1)]
    distancias = [abs(p - orden) for p in observados]
    assert distancias == sorted(distancias, reverse=True)
    assert distancias[-1] < 0.05


# ---------------------------------------------------------------------------
# 4. Planillas de referencia
# ---------------------------------------------------------------------------
# Las celdas se comparan bit a bit donde la cuenta tiene solo +, −, · y /
# en el mismo orden que la planilla (IEEE 754 las redondea igual en Excel y
# en cualquier CPython). Donde entran exp, ln o ^, Excel y CPython pueden
# diferir en el último bit, y se comparan con una tolerancia relativa de
# 10⁻¹⁵ por paso (unos 4,5 u; numeros.rtol_acumulada propone que crezca
# linealmente con los pasos). Medido en Windows: de las 795 celdas de las
# planillas públicas comparadas con kᵢ = f, todas dan los mismos bits menos
# 2, que difieren en 1 ulp (ver las pruebas de "EDO PVI 1 orden" y del TP7
# Ej 5); las de la planilla privada B dan todas los mismos bits. La
# planilla privada C usa kᵢ = h·f en su RK4 (ver test_privada_c_hoja_7).

RTOL_PASO = Fraction(1, 10 ** 15)


def leer_hoja(ruta, nombre):
    """Celdas numéricas de una hoja de un JSON de referencias: ref → double,
    las fórmulas (ref → texto) y las celdas excluidas."""
    with open(ruta, encoding='utf-8') as archivo:
        datos = json.load(archivo)
    for hoja in datos['hojas']:
        if hoja['nombre'] == nombre:
            valores = {}
            formulas = {}
            for fila in hoja['filas']:
                for celda in fila['celdas'].values():
                    if celda['tipo'] == 'numero':
                        valores[celda['ref']] = struct.unpack('>d', bytes.fromhex(celda['bits']))[0]
                        if 'formula' in celda:
                            formulas[celda['ref']] = celda['formula']
            excluidas = set()
            for rango in hoja['excluidas']:
                # Rangos de una fila, como "H4:I4".
                desde, hasta = rango['rango'].split(':')
                fila_rango = desde.lstrip('ABCDEFGHIJKLMNOPQRSTUVWXYZ')
                for letra in range(ord(desde[0]), ord(hasta[0]) + 1):
                    excluidas.add(chr(letra) + fila_rango)
            return valores, formulas, excluidas
    raise AssertionError('no está la hoja ' + nombre)


def comparar_bloque(resultado, celdas, excluidas, fila0, mapa, bit_a_bit, corridas=None, absolutas=()):
    """Compara la tabla del motor con un bloque de la planilla.

    mapa: columna del motor → letra de la planilla; la fila i del motor es la
    fila fila0 + i de la planilla (más corridas[columna], si la planilla la
    guarda en otra fila). bit_a_bit: columnas que tienen que dar los mismos
    bits. absolutas: columnas que la planilla guarda con signo (se compara
    el valor absoluto). Se saltean las celdas que la planilla
    no tiene, las excluidas y las que el motor deja vacías (las pendientes
    de la última fila, fuera de [a, b]). Devuelve cuántas celdas comparó."""
    corridas = corridas or {}
    comparadas = 0
    for i, fila in enumerate(resultado.filas):
        for nombre, letra in mapa.items():
            ref = letra + str(fila0 + i + corridas.get(nombre, 0))
            sitio = fila[resultado.columnas.index(nombre)]
            if ref not in celdas or ref in excluidas or sitio is None:
                continue
            planilla = celdas[ref]
            if nombre in absolutas:
                planilla = abs(planilla)
            comparadas += 1
            if nombre in bit_a_bit:
                assert bits(sitio) == bits(planilla), (ref, sitio, planilla)
                continue
            pasos = max(1, i)
            if nombre == edo.COL_ERROR or nombre == edo.COL_ERROR_RELATIVO:
                # Una resta de dos valores cercanos: la tolerancia va con los operandos.
                y_ref = celdas[mapa[edo.COL_Y] + str(fila0 + i)]
                exacta_ref = celdas[mapa[edo.COL_EXACTA] + str(fila0 + i)]
                escala = max(abs(Fraction(y_ref)), abs(Fraction(exacta_ref)))
                tolerancia = RTOL_PASO * pasos * escala
                if nombre == edo.COL_ERROR_RELATIVO:
                    tolerancia = tolerancia / abs(Fraction(exacta_ref)) + RTOL_PASO * abs(Fraction(planilla))
            else:
                tolerancia = RTOL_PASO * pasos * abs(Fraction(planilla))
            assert abs(Fraction(sitio) - Fraction(planilla)) <= tolerancia, (ref, sitio, planilla)
    return comparadas


def test_edo_pvi_euler():
    """"EDO PVI 1 orden.xlsx", hoja Euler: y' = 2xy, y(1) = 1, h = 0,1, con
    x acumulado (A5 = A4 + $C$2). x e y (B5 = B4 + $C$2*2*A4*B4) dan los
    mismos bits; la planilla multiplica en otro orden (h·2·x·y en vez de
    (2·x·y)·h), y con estos valores el redondeo coincide en los 10 pasos. Los
    valores exactos (EXP(A4^2-1)) y los errores, con tolerancia."""
    celdas, _, excluidas = leer_hoja(os.path.join(REFERENCIAS, 'edo_pvi_1_orden.json'), 'Euler')
    resultado = resolver(edo.euler, PVI, '0,1', edo.MODO_PLANILLA)
    mapa = {'t': 'A', 'y': 'B', 'y exacto': 'C', 'error real': 'D', 'error relativo': 'E'}
    assert comparar_bloque(resultado, celdas, excluidas, 4, mapa, {'t', 'y'}) == 55


def test_edo_pvi_euler_mejorado():
    """Hoja "Euler modif (Heun)": la columna C (y* (Euler), el predictor) la
    planilla la guarda en la fila del nodo siguiente. x e y dan los mismos
    bits. El predictor se compara con tolerancia: la planilla lo calcula
    como B4 + $D$2*2*A4*B4 (((h·2)·x)·y) y el motor como y + (2·x·y)·h, y en
    C10 el redondeo difiere en 1 ulp (los dos son la misma fórmula)."""
    celdas, _, excluidas = leer_hoja(os.path.join(REFERENCIAS, 'edo_pvi_1_orden.json'), 'Euler modif (Heun)')
    resultado = resolver(edo.euler_mejorado, PVI, '0,1', edo.MODO_PLANILLA)
    mapa = {'t': 'A', 'y': 'B', 'y predictor (Euler)': 'C', 'y exacto': 'E', 'error real': 'F',
            'error relativo': 'G'}
    assert comparar_bloque(resultado, celdas, excluidas, 4, mapa, {'t', 'y'},
                           corridas={'y predictor (Euler)': 1}) == 65
    # El predictor de la fila 6 del motor (C10 de la planilla) difiere en 1 ulp.
    predictor = columna(resultado, 'y predictor (Euler)')[5]
    assert abs(struct.unpack('>q', bits(predictor))[0] - struct.unpack('>q', bits(celdas['C10']))[0]) == 1


def test_edo_pvi_rk4():
    """Hoja RK4: x, y y k1 a k4 dan los mismos bits (solo operaciones
    exactas; la planilla calcula y + h·(…)/6 y el motor, como la diapositiva
    y el TP7, y + h/6·(…): con estos valores coinciden en los 10 pasos). La
    primera fila del error (H4:I4) se excluye: la planilla la calcula contra
    k1."""
    celdas, _, excluidas = leer_hoja(os.path.join(REFERENCIAS, 'edo_pvi_1_orden.json'), 'RK4')
    assert excluidas == {'H4', 'I4'}
    resultado = resolver(edo.rk4, PVI, '0,1', edo.MODO_PLANILLA)
    mapa = {'t': 'A', 'y': 'B', 'k1': 'C', 'k2': 'D', 'k3': 'E', 'k4': 'F', 'y exacto': 'G',
            'error real': 'H', 'error relativo': 'I'}
    exactas = {'t', 'y', 'k1', 'k2', 'k3', 'k4'}
    assert comparar_bloque(resultado, celdas, excluidas, 4, mapa, exactas) == 93


@pytest.mark.parametrize('inciso, f, a, b, h, y0, fila0, exactas', [
    # a) y' = t·e^(3t) − 2y: exp, con tolerancia (t da los mismos bits).
    ('a', 't*exp(3*t) - 2*y', '0', '1', '0,5', '0', 5, {'t'}),
    # b) y' = 1 + (t − y)²: ^ (potencia), con tolerancia.
    ('b', '1 + (t - y)^2', '2', '3', '0,5', '1', 13, {'t'}),
    # c) y' = 1 + y/t: solo operaciones exactas, todo bit a bit.
    ('c', '1 + y/t', '1', '2', '0,25', '2', 21, None),
])
def test_tp7_ej1(inciso, f, a, b, h, y0, fila0, exactas):
    """TP7, hoja "Ej 1": Euler (columnas A a E) y RK4 (G a N) de cada inciso,
    con t acumulado (B6 = B5 + $C$1). La planilla calcula también la fila de
    t = b (fuera del intervalo); el motor no, y esas celdas no se comparan."""
    celdas, _, excluidas = leer_hoja(os.path.join(REFERENCIAS, 'tp7.json'), 'Ej 1')
    resultado, _ = correr(desde_textos(edo.euler, f, a, b, h, y0, ',', '', edo.MODO_PLANILLA))
    mapa = {'t': 'B', 'y': 'C', 'f(t,y)': 'D', 'y siguiente': 'E'}
    pasos = resultado.parametros['pasos']
    assert comparar_bloque(resultado, celdas, excluidas, fila0, mapa,
                           set(mapa) if exactas is None else exactas) == 4 * pasos + 2
    resultado, _ = correr(desde_textos(edo.rk4, f, a, b, h, y0, ',', '', edo.MODO_PLANILLA))
    mapa = {'t': 'H', 'y': 'I', 'k1': 'J', 'k2': 'K', 'k3': 'L', 'k4': 'M', 'y siguiente': 'N'}
    assert comparar_bloque(resultado, celdas, excluidas, fila0, mapa,
                           set(mapa) if exactas is None else exactas) == 7 * pasos + 2


@pytest.mark.parametrize('h, fila0, celdas_esperadas', [('1', 4, 8), ('0,5', 10, 14), ('0,1', 17, 62)])
def test_tp7_ej2_heun(h, fila0, celdas_esperadas):
    """TP7, hoja "Ej 2": Heun (el Euler mejorado) para y' = −y/(t + y²),
    y(0) = 1, con h = 1, 0,5 y 0,1: f(t,y), predictor, f(t+h, predictor) e
    y siguiente (G = C + ((D+F)/2)*h, que da los mismos bits que el
    h·(k1+k2)/2 del motor). Con y² (una potencia), con tolerancia; t bit a
    bit (con h = 0,1 el acumulado llega a 0,9999999999999999)."""
    celdas, _, excluidas = leer_hoja(os.path.join(REFERENCIAS, 'tp7.json'), 'Ej 2')
    resultado, _ = correr(desde_textos(edo.euler_mejorado, '-(y/(t + y^2))', '0', '1', h, '1', ',', '', edo.MODO_PLANILLA))
    mapa = {'t': 'B', 'y': 'C', 'f(t,y)': 'D', 'y predictor (Euler)': 'E', 'f(t+h, y predictor)': 'F',
            'y siguiente': 'G'}
    assert comparar_bloque(resultado, celdas, excluidas, fila0, mapa, {'t'}) == celdas_esperadas


def test_tp7_ej2_rk4():
    """TP7, hoja "Ej 2", bloque RK4 (columnas J a P) con h = 0,1."""
    celdas, _, excluidas = leer_hoja(os.path.join(REFERENCIAS, 'tp7.json'), 'Ej 2')
    resultado, _ = correr(desde_textos(edo.rk4, '-(y/(t + y^2))', '0', '1', '0,1', '1', ',', '', edo.MODO_PLANILLA))
    mapa = {'t': 'J', 'y': 'K', 'k1': 'L', 'k2': 'M', 'k3': 'N', 'k4': 'O', 'y siguiente': 'P'}
    assert comparar_bloque(resultado, celdas, excluidas, 13, mapa, {'t'}) == 72


def test_tp7_ej5_problema_1():
    """TP7, hoja "Ej 5 - Prob 1": circuito RL, i' = −2i, i(0) = 0,6, RK4 con
    h = 0,1 hasta t = 2 y la solución analítica 0,6·e^(−2t) (columna I). t,
    i y las k dan los mismos bits; la analítica, con tolerancia (exp)."""
    celdas, _, excluidas = leer_hoja(os.path.join(REFERENCIAS, 'tp7.json'), 'Ej 5 - Prob 1')
    resultado, _ = correr(desde_textos(edo.rk4, '-2*y', '0', '2', '0,1', '0,6', ',', '0,6*exp(-2*t)', edo.MODO_PLANILLA))
    mapa = {'t': 'B', 'y': 'C', 'k1': 'D', 'k2': 'E', 'k3': 'F', 'k4': 'G', 'y siguiente': 'H', 'y exacto': 'I'}
    exactas = {'t', 'y', 'k1', 'k2', 'k3', 'k4', 'y siguiente'}
    assert comparar_bloque(resultado, celdas, excluidas, 7, mapa, exactas) == 163


def test_tp7_ej5_problema_2():
    """TP7, hoja "Ej 5 - Prob 2": i' = −2(i − i³), i(0) = 0,6, RK4 con
    h = 0,1 y la analítica √(9e^(−4t)/(16 + 9e^(−4t))). Con i³ (una
    potencia), con tolerancia: en D8 (k1 de t = 0,1), el ^3 de Excel y el
    pow de CPython difieren en 1 ulp, y el resto coincide bit a bit en
    Windows."""
    celdas, _, excluidas = leer_hoja(os.path.join(REFERENCIAS, 'tp7.json'), 'Ej 5 - Prob 2')
    resultado, _ = correr(desde_textos(edo.rk4, '-2*(y - y^3)', '0', '2', '0,1', '0,6', ',',
                                  'sqrt((exp(-4*t)*9)/(16 + exp(-4*t)*9))', edo.MODO_PLANILLA))
    mapa = {'t': 'B', 'y': 'C', 'k1': 'D', 'k2': 'E', 'k3': 'F', 'k4': 'G', 'y siguiente': 'H', 'y exacto': 'I'}
    assert comparar_bloque(resultado, celdas, excluidas, 7, mapa, {'t'}) == 163


def _de_excel(formula, ref_t, ref_y):
    """Traduce una fórmula de una fila de la planilla al intérprete: la
    celda de t pasa a t, la de y a y, y las funciones de Excel a las del
    sitio. Así la prueba de la planilla privada no escribe en el
    repositorio nada del enunciado: lo lee de la referencia privada."""
    texto = formula.replace(ref_y, 'y').replace(ref_t, 't')
    for excel, sitio in (('LN(', 'ln('), ('EXP(', 'exp('), ('SQRT(', 'sqrt(')):
        texto = texto.replace(excel, sitio)
    return texto


@pytest.mark.skipif(PRIVADA is None, reason='sin privado/referencias (CI): las referencias privadas no están en el repositorio')
def test_privada_b_hoja_1():
    """Planilla privada B, hoja 1 (RK4 con solución real), desde privado/:
    f y la solución real salen de las fórmulas de la primera fila (D4 y M4),
    y t₀, y₀ y h de B4, C4 y K3; t acumulado. Columnas D a H (k1 a k4 e y
    siguiente), M (solución real), O (error real) y Q (error relativo, que
    la planilla guarda con signo y se compara en valor absoluto). Medido
    en Windows: todas las celdas dan los mismos bits."""
    celdas, formulas, excluidas = leer_hoja(os.path.join(PRIVADA, 'privada_b.json'), 'hoja 1')
    f = _de_excel(formulas['D4'], 'B4', 'C4')
    exacta = _de_excel(formulas['M4'], 'B4', 'C4')
    pasos = len([ref for ref in celdas if ref.startswith('C') and ref[1:].isdigit()]) - 1
    t0, h = Decimal(repr(celdas['B4'])), Decimal(repr(celdas['K3']))
    resultado, _ = correr(desde_textos(edo.rk4, f, str(t0), str(t0 + pasos * h), str(h), repr(celdas['C4']), '.', exacta,
                                  edo.MODO_PLANILLA))
    mapa = {'t': 'B', 'y': 'C', 'k1': 'D', 'k2': 'E', 'k3': 'F', 'k4': 'G', 'y siguiente': 'H',
            'y exacto': 'M', 'error real': 'O', 'error relativo': 'Q'}
    # Todas las columnas en las pasos + 1 filas, menos k1 a k4 e y siguiente
    # de la última: la planilla las calcula también ahí y el motor no (5).
    comparadas = comparar_bloque(resultado, celdas, excluidas, 4, mapa, {'t'}, absolutas={'error relativo'})
    assert comparadas == len(mapa) * (pasos + 1) - 5


def _de_la_fila(formula, nombres):
    """Traduce una fórmula de la primera fila de una planilla al intérprete:
    cada celda (ref → nombre de variable). Como _de_excel, así la prueba de
    la planilla privada C no escribe en el repositorio nada del enunciado."""
    for ref, nombre in nombres.items():
        formula = formula.replace(ref, nombre)
    return formula


def _metodo_de_la_planilla(metodo, formula, nombres, constante, celdas, t0, y0, h, pasos):
    """Corre un método del motor con la f de la planilla privada C (una
    constante de la planilla con nombre 'c'), en modo planilla (t
    acumulado, como A16 = A15 + $B$13)."""
    f = analizar(_de_la_fila(formula, nombres), ('t', 'y', 'c'), '.')
    tf = float(Decimal(repr(celdas[t0])) + pasos * Decimal(repr(celdas[h])))
    resultado, _ = correr(metodo(f, celdas[t0], tf, celdas[h], celdas[y0], None, edo.MODO_PLANILLA,
                                 {'c': celdas[constante]}))
    assert resultado.parametros['pasos'] == pasos
    return resultado


@pytest.mark.skipif(PRIVADA is None, reason='sin privado/referencias (CI): las referencias privadas no están en el repositorio')
def test_privada_c_hoja_7():
    """Planilla privada C, hoja 7, desde privado/: dos bloques con la misma
    f (con una constante de la planilla), los pasos de la hoja y t
    acumulado.
      - Euler (columnas I, J y L, h en J13): la hoja hace y + h·f y el
        motor y + f·h (el producto conmuta): t, y y f dan los mismos bits.
      - RK4 (columnas A, B y D a G, h en B13) con la convención de la
        UNIDAD 7, kᵢ = h·f(…), y y siguiente = y + 1/6·(k₁ + 2k₂ + 2k₃ + k₄).
        Es el mismo método con otro orden de las cuentas: t da los mismos
        bits; y y las k (comparadas con h·kᵢ del motor) se comparan con la
        tolerancia por paso. La planilla calcula también las k de la fila
        de t = tf; el motor no."""
    celdas, formulas, _ = leer_hoja(os.path.join(PRIVADA, 'privada_c.json'), 'hoja 7')
    pasos = len([ref for ref in celdas if ref.startswith('J') and int(ref[1:]) >= 15]) - 1
    assert pasos > 1
    # Euler: f sale de L15 (con K15 como constante).
    resultado = _metodo_de_la_planilla(edo.euler, formulas['L15'], {'K15': 'c', 'J15': 'y', 'I15': 't'}, 'K15', celdas,
                                  'I15', 'J15', 'J13', pasos)
    mapa = {'t': 'I', 'y': 'J', 'f(t,y)': 'L'}
    assert comparar_bloque(resultado, celdas, set(), 15, mapa, set(mapa)) == 3 * pasos + 2
    # RK4: f sale de D15 sin el factor h ($B$13*), con C15 como constante.
    assert formulas['D15'].startswith('$B$13*')
    resultado = _metodo_de_la_planilla(edo.rk4, formulas['D15'][len('$B$13*'):], {'C15': 'c', 'B15': 'y', 'A15': 't'},
                                  'C15', celdas, 'A15', 'B15', 'B13', pasos)
    assert comparar_bloque(resultado, celdas, set(), 15, {'t': 'A', 'y': 'B'}, {'t'}) == 2 * pasos + 2
    h = celdas['B13']
    comparadas = 0
    for i, fila in enumerate(resultado.filas[:-1]):
        for nombre, letra in (('k1', 'D'), ('k2', 'E'), ('k3', 'F'), ('k4', 'G')):
            planilla = Fraction(celdas[letra + str(15 + i)])
            sitio = Fraction(h * fila[resultado.columnas.index(nombre)])
            assert abs(sitio - planilla) <= RTOL_PASO * max(1, i) * abs(planilla), (letra, i)
            comparadas += 1
    assert comparadas == 4 * pasos


# ---------------------------------------------------------------------------
# 5. Cómo avanza t y la comparación exacta de (b − a)/h
# ---------------------------------------------------------------------------

def test_t_como_la_diapositiva_y_como_la_planilla():
    """Con a = 0, b = 0,3 y h = 0,1: (b − a)/h es 3 en forma exacta (en doble,
    0,3/0,1 da 2,9999999999999996). Por defecto tᵢ = a + i·h y el último nodo
    es el b leído (0 + 3·0,1 daría 0,30000000000000004); en modo planilla, t
    se acumula y el último nodo es 0,30000000000000004."""
    assert 0.3 / 0.1 != 3.0 and 0.0 + 3 * 0.1 != 0.3
    resultado, _ = correr(desde_textos(edo.euler, 't', '0', '0,3', '0,1', '0', ','))
    assert columna(resultado, 't') == [0.0, 0.1, 0.2, 0.3]
    resultado, _ = correr(desde_textos(edo.euler, 't', '0', '0,3', '0,1', '0', ',', '', edo.MODO_PLANILLA))
    assert columna(resultado, 't') == [0.0, 0.1, 0.2, 0.30000000000000004]
    # Desde t = 1 con h = 0,1, el acumulado da 2,000000000000001 en 10 pasos.
    resultado, _ = correr(desde_textos(edo.euler, 't', '1', '2', '0,1', '0', ',', '', edo.MODO_PLANILLA))
    assert resultado.filas[-1][1] == 2.000000000000001
    resultado, _ = correr(desde_textos(edo.euler, 't', '1', '2', '0,1', '0', ','))
    assert resultado.filas[-1][1] == 2.0 and resultado.filas[3][1] == 1.0 + 3 * 0.1


def test_etapas_desde_el_nodo():
    """Las etapas se evalúan en tᵢ + h/2 y tᵢ + h desde el nodo: con
    f = t (y' = t), RK4 integra exacto un polinomio de grado 1 y el Euler
    mejorado también (trapecio): y(1) = 1/2 con h = 0,25."""
    for metodo in (edo.euler_mejorado, edo.rk4):
        resultado, _ = correr(desde_textos(metodo, 't', '0', '1', '0,25', '0', ','))
        assert resultado.filas[-1][2] == 0.5


def test_paso_exacto_con_los_decimales_escritos():
    """(tf − t₀)/h se compara con las fracciones de los decimales escritos
    (el decimal más corto de cada double): t₀ = 0,1, tf = 0,7 y h = 0,2 dan
    3 pasos (en doble, (0,7 − 0,1)/0,2 da 2,9999999999999996), igual que
    escritos con exponente, con punto o con signo."""
    assert (0.7 - 0.1) / 0.2 != 3.0
    for a, b, h, sep in [('0,1', '0,7', '0,2', ','), ('0.1', '0.7', '0.2', '.'),
                         ('1e-1', '7E-1', '2e-1', '.'), ('-0,3', '0,3', '0,2', ',')]:
        resultado, _ = correr(desde_textos(edo.euler, 'y', a, b, h, '1', sep))
        assert resultado.error_validacion is None
        assert resultado.parametros['pasos'] == 3
    # 100 000 pasos de 1e-05 en [0, 1]: el tope justo (se acepta).
    assert edo._fraccion_decimal(1e-05) == (1, 100000)
    assert edo._fraccion_decimal(-0.0) == (0, 1) and edo._fraccion_decimal(2.5) == (5, 2)


def test_mas_de_15_cifras_se_toman_como_el_double():
    """Un número con más de 15 cifras significativas se compara como el
    decimal más corto de su double (el que muestra la tabla): h =
    0,1000000000000000001 es el double de 0,1 y divide a [0; 0,3] en 3 pasos."""
    resultado, _ = correr(desde_textos(edo.euler, 'y', '0', '0,3', '0,1000000000000000001', '1'))
    assert resultado.error_validacion is None and resultado.parametros['pasos'] == 3


# ---------------------------------------------------------------------------
# 6. Casos que tienen que fallar
# ---------------------------------------------------------------------------

def error_de(f, a, b, h, y0, exacta=''):
    """El error de validación de Euler con esos datos (escritos con coma
    decimal): sin filas, sin motivo de corte y sin pasos entregados."""
    resultado, pasos = correr(desde_textos(edo.euler, f, a, b, h, y0, ',', exacta))
    assert resultado.filas == [] and resultado.motivo_corte is None and pasos == []
    return resultado.error_validacion


@pytest.mark.parametrize('h', ['0', '-0,1', '-0'])
def test_h_no_positivo(h):
    """h ≤ 0: "parámetro fuera de rango" (EDO), causa h no positivo."""
    problema = error_de('y', '0', '1', h, '1')
    assert problema.clave() == (r.ERROR_VALIDACION, r.FUERA_DE_RANGO, 'EDO')
    assert problema.datos['causa'] == edo.CAUSA_H_NO_POSITIVO and problema.datos['campo'] == 'h'


@pytest.mark.parametrize('a, b', [('1', '0'), ('1', '1'), ('0,5', '0,5000000000000000001')])
def test_intervalo_vacio(a, b):
    """a ≥ b (también dos textos que dan el mismo double): intervalo vacío."""
    problema = error_de('y', a, b, '0,1', '1')
    assert problema.clave() == (r.ERROR_VALIDACION, r.FUERA_DE_RANGO, 'EDO')
    assert problema.datos['causa'] == edo.CAUSA_INTERVALO_VACIO and problema.datos['campo'] == 'tf'


@pytest.mark.parametrize('a, b, h', [('0', '1', '0,3'), ('0', '1', '0,15'), ('0', '0,3', '0,09999999999999999')])
def test_paso_que_no_divide(a, b, h):
    """(tf − t₀)/h no entero, comparado en forma exacta (el último h es otro
    double que 0,1, y su decimal no divide a 0,3)."""
    problema = error_de('y', a, b, h, '1')
    assert problema.datos['causa'] == edo.CAUSA_PASO_NO_DIVIDE and problema.datos['campo'] == 'h'
    assert problema.clave() == (r.ERROR_VALIDACION, r.FUERA_DE_RANGO, 'EDO')


def test_demasiados_pasos():
    """Más de 100.000 pasos: demasiados pasos, con el tope y
    el piso de (b − a)/h. Justo 100.000 pasos se acepta (se arranca y se
    corta el generador: el primer paso ya avisa el total)."""
    problema = error_de('y', '0', '1', '0,000001', '1')
    assert problema.datos['causa'] == edo.CAUSA_DEMASIADOS_PASOS
    assert problema.datos['tope'] == 100000 and problema.datos['pasos'] == 1000000
    problema = error_de('y', '0', '100001', '1', '1')
    assert problema.datos['causa'] == edo.CAUSA_DEMASIADOS_PASOS and problema.datos['pasos'] == 100001
    # Un h diminuto que además no divide: también "demasiados pasos" (explica más).
    problema = error_de('y', '0', '1', '3e-9', '1')
    assert problema.datos['causa'] == edo.CAUSA_DEMASIADOS_PASOS and problema.datos['pasos'] == 333333333
    generador = desde_textos(edo.rk4, 'y', '0', '1', '0,00001', '1', ',')
    assert next(generador) == (1, 100001)
    generador.close()


def test_errores_de_uso():
    """Un método o un modo que no existen, o un valor no finito o que no es
    float, son errores de programación (ErrorDeUso): el formulario no los
    deja pasar."""
    f = analizar('y', edo.VARIABLES_F)
    with pytest.raises(ErrorDeUso):
        correr(edo.resolver('Heun del apunte', f, 0.0, 1.0, 0.5, 1.0))
    with pytest.raises(ErrorDeUso):
        correr(edo.euler(f, 0.0, 1.0, 0.5, 1.0, None, 'otro modo'))
    with pytest.raises(ErrorDeUso):
        correr(edo.euler(f, 0.0, float('inf'), 0.5, 1.0))
    with pytest.raises(ErrorDeUso):
        correr(edo.euler(f, 0, 1.0, 0.5, 1.0))


def test_f_fuera_del_dominio_durante_el_calculo():
    """f = 1/(t − 0,5) en [0, 1] con h = 0,25: Euler corta en el paso 2
    (t = 0,5) y RK4 en el paso 1, al evaluar k4 en t + h = 0,5 (k1 a k3 ya
    se calcularon y quedan en la fila). El motivo es el del intérprete
    (fuera del dominio, división por 0) con el paso, la etapa y el punto; la
    tabla conserva las filas calculadas."""
    resultado, _ = correr(desde_textos(edo.euler, '1/(t - 0,5)', '0', '1', '0,25', '0', ','))
    motivo = resultado.motivo_corte
    assert motivo.clave() == (r.MOTIVO_CORTE, r.FUERA_DEL_DOMINIO, r.VARIANTE_INTERPRETE)
    assert motivo.datos['paso'] == 2 and motivo.datos['etapa'] == 'f(t,y)' and motivo.datos['t'] == 0.5
    assert len(resultado.filas) == 3 and resultado.filas[-1][3:] == [None, None]
    resultado, _ = correr(desde_textos(edo.rk4, '1/(t - 0,5)', '0', '1', '0,25', '0', ','))
    motivo = resultado.motivo_corte
    assert motivo.codigo == r.FUERA_DEL_DOMINIO and motivo.datos['paso'] == 1 and motivo.datos['etapa'] == 'k4'
    # El punto de los datos es donde se evaluó f (la etapa), no el nodo.
    assert motivo.datos['t'] == 0.5 and len(resultado.filas) == 2
    assert None not in resultado.filas[-1][3:6] and resultado.filas[-1][6:] == [None, None]


def test_desbordamiento_en_f_y_en_el_paso():
    """exp(y) con y₀ = 1000 desborda dentro del intérprete (variante
    intérprete); f = 1e308 con h = 10 da un f finito, pero y + f·h desborda
    en la cuenta del paso (variante intermedios de EDO)."""
    resultado, _ = correr(desde_textos(edo.rk4, 'exp(y)', '0', '1', '0,5', '1000', ','))
    assert resultado.motivo_corte.clave() == (r.MOTIVO_CORTE, r.DESBORDAMIENTO, r.VARIANTE_INTERPRETE)
    assert resultado.motivo_corte.datos['paso'] == 0 and resultado.motivo_corte.datos['etapa'] == 'k1'
    for metodo in METODOS:
        resultado, _ = correr(desde_textos(metodo, '1e308', '0', '20', '10', '0', ','))
        motivo = resultado.motivo_corte
        assert motivo.clave() == (r.MOTIVO_CORTE, r.DESBORDAMIENTO, edo.VARIANTE_INTERMEDIOS)
        assert motivo.datos['paso'] == 0 and len(resultado.filas) == 1


def test_solucion_exacta_no_definida_en_un_nodo():
    """La solución exacta ln(t) no está definida en t = 0: esa fila queda
    con las tres celdas vacías, el método sigue y el primer nodo sin valor
    queda en las verificaciones con su Problema."""
    resultado, _ = correr(desde_textos(edo.euler, '1/t', '0', '1', '0,5', '0', ',', 'ln(t)'))
    # f = 1/t tampoco está definida en t = 0: corta en el paso 0.
    assert resultado.motivo_corte.codigo == r.FUERA_DEL_DOMINIO
    resultado, _ = correr(desde_textos(edo.euler, '1', '0', '1', '0,5', '0', ',', 'ln(t)'))
    assert resultado.motivo_corte.codigo == r.CALCULO_COMPLETO
    assert resultado.filas[0][-3:] == [None, None, None]
    assert resultado.filas[1][-3] is not None
    sin_valor = resultado.verificaciones['exacta_sin_valor']
    assert sin_valor.codigo == r.FUERA_DEL_DOMINIO and sin_valor.datos['nodo'] == 0


def test_error_relativo_con_exacta_cero():
    """Con y exacto = 0 el error relativo no está definido: la celda queda
    vacía (el error real sí se muestra)."""
    resultado, _ = correr(desde_textos(edo.euler, '0', '0', '1', '0,5', '0', ',', '0'))
    assert [fila[-3:] for fila in resultado.filas] == [[0.0, 0.0, None]] * 3


# ---------------------------------------------------------------------------
# 7. Umbral y problemas de Sistemas
# ---------------------------------------------------------------------------

DATOS_SERVIDOR = {'T0': 45.0, 'Tamb': 25.0, 'k': 0.05, 'c': 0.04, 'P': 100.0, 'Tpeligro': 85.0}
DATOS_GUSANO = {'N': 1000.0, 'I0': 2.0, 'beta': 0.8, 'umbral': 500.0}


def modelo_y_resultado(modelo, metodo, b, h):
    """Corre un método sobre el modelo armado, de 0 a b con paso h (floats)."""
    resultado, _ = correr(metodo(modelo.f, 0.0, b, h, modelo.y0, modelo.exacta, constantes=modelo.constantes))
    assert resultado.error_validacion is None
    return resultado


def test_modelo_servidor_formulas_y_valores():
    """Problema A: f y la solución exacta se escriben con los nombres de los
    parámetros, que el método evalúa con sus valores; Teq = 25 + 0,04·100/0,05
    = 105 °C; la carga máxima con la que Teq no pasa de 85 °C es 75 %; y la
    solución exacta llega a 85 °C en t* = 20·ln 3 min (decimal a 50 cifras:
    21,97224577336219…)."""
    modelo = edo.modelo_servidor(DATOS_SERVIDOR)
    assert modelo.problema is None
    assert modelo.f.texto == edo.FORMULA_SERVIDOR == '-k*(y - Tamb) + c*P'
    assert modelo.exacta.texto == 'Tamb + c*P/k + (T0 - (Tamb + c*P/k))*exp(-k*t)'
    assert modelo.constantes == {'T0': 45.0, 'Tamb': 25.0, 'k': 0.05, 'c': 0.04, 'P': 100.0}
    assert modelo.y0 == 45.0 and modelo.umbral == 85.0
    assert modelo.valores['equilibrio'] == 105.0 and modelo.valores['carga_maxima'] == 75.0
    with localcontext() as contexto:
        contexto.prec = 50
        exacto = Decimal(1) / Decimal(0.05) * Decimal(3).ln()
        assert abs(Decimal(modelo.valores['cruce_exacto']) - exacto) <= Decimal('1e-15') * exacto


def test_modelo_con_nombres_da_los_mismos_bits_que_con_numeros():
    """El modelo con los nombres de los parámetros da los mismos bits que f
    y la exacta escritas con los números (las mismas operaciones en el mismo
    orden), en los tres métodos."""
    modelo = edo.modelo_servidor(DATOS_SERVIDOR)
    for metodo in METODOS:
        con_nombres = modelo_y_resultado(modelo, metodo, 60.0, 5.0)
        con_numeros = resolver(metodo, SERVIDOR, '5')
        assert [[bits(v) for v in fila[1:3] + fila[-3:]] for fila in con_nombres.filas] == \
            [[bits(v) for v in fila[1:3] + fila[-3:]] for fila in con_numeros.filas]
        assert con_nombres.parametros['constantes'] == modelo.constantes


def test_modelo_servidor_carga_que_no_llega():
    """Con P = 50 %, Teq = 65 °C: no llega nunca a 85 °C. Con P = 75 %, Teq
    es justo 85 °C: tiende a la temperatura peligrosa sin llegar. Con
    P = 90 %, Teq = 97 °C y llega en 20·ln(52/12) ≈ 29,33 min."""
    for carga, equilibrio in [(50.0, 65.0), (75.0, 85.0)]:
        modelo = edo.modelo_servidor(dict(DATOS_SERVIDOR, P=carga))
        assert modelo.valores['equilibrio'] == equilibrio and modelo.valores['cruce_exacto'] is None
        resultado = modelo_y_resultado(modelo, edo.rk4, 60.0, 5.0)
        assert edo.primer_cruce(resultado, modelo.umbral) is None
    modelo = edo.modelo_servidor(dict(DATOS_SERVIDOR, P=90.0))
    assert abs(modelo.valores['cruce_exacto'] - 20.0 * math.log(52.0 / 12.0)) < 1e-12


@pytest.mark.parametrize('cambios, segura, maxima', [
    ({}, edo.CARGA_PARCIAL, 75.0),                    # el ejemplo: hasta 75 %
    ({'Tamb': 90.0}, edo.CARGA_NINGUNA, None),        # la cuenta da −6,25 %
    ({'Tamb': 85.0}, edo.CARGA_NINGUNA, None),        # da 0 %: ni sin carga queda por debajo
    ({'k': 0.1}, edo.CARGA_TODA, None),               # la cuenta da 150 %
    ({'c': 0.0, 'Tamb': 30.0}, edo.CARGA_TODA, None),  # la carga no calienta
    ({'c': 0.0, 'Tamb': 90.0}, edo.CARGA_NINGUNA, None),
])
def test_modelo_servidor_carga_entre_0_y_100(cambios, segura, maxima):
    """La carga límite k·(Tpeligro − Tamb)/c puede quedar fuera de
    [0, 100] %: el modelo la clasifica y solo da 'carga_maxima' cuando es
    una carga posible."""
    modelo = edo.modelo_servidor(dict(DATOS_SERVIDOR, **cambios))
    assert modelo.valores['carga_segura'] == segura and modelo.valores['carga_maxima'] == maxima
    if 'c' not in cambios:
        assert modelo.valores['carga_limite'] == modelo.constantes['k'] * (85.0 - modelo.constantes['Tamb']) / 0.04


def test_modelo_servidor_con_temperaturas_negativas():
    """Una sala a −5 °C (un valor con signo) entra como constante, sin
    paréntesis ni textos: Teq = −5 + 0,04·100/0,05."""
    modelo = edo.modelo_servidor(dict(DATOS_SERVIDOR, Tamb=-5.0))
    assert modelo.constantes['Tamb'] == -5.0
    assert modelo.valores['equilibrio'] == -5.0 + 0.04 * 100.0 / 0.05
    assert edo.evaluar_exacta(modelo.exacta, modelo.constantes, 0.0) == 45.0


@pytest.mark.parametrize('campo, valor, causa', [
    ('k', 0.0, edo.CAUSA_NO_POSITIVO),
    ('c', -0.01, edo.CAUSA_NEGATIVO),
    ('P', 120.0, edo.CAUSA_CARGA),
    ('P', -1.0, edo.CAUSA_CARGA),
    ('T0', 85.0, edo.CAUSA_YA_EN_EL_UMBRAL),
])
def test_modelo_servidor_no_valido(campo, valor, causa):
    """Datos fuera de rango del problema A: no se arma el modelo, y el error
    dice qué campo y por qué."""
    modelo = edo.modelo_servidor(dict(DATOS_SERVIDOR, **{campo: valor}))
    assert modelo.f is None and modelo.problema.datos['campo'] == campo
    assert modelo.problema.clave() == (r.ERROR_VALIDACION, r.FUERA_DE_RANGO, 'EDO')
    assert modelo.problema.datos['causa'] == causa


def test_modelo_gusano_formulas_y_valores():
    """Problema B: f = β·y·(1 − y/N) y la logística exacta; la mitad de la
    red (500 equipos) se infecta en ln(499)/0,8 h (decimal:
    7,76575761968939833…), que es también la hora de inflexión, con
    β·N/4 = 200 equipos por hora."""
    modelo = edo.modelo_gusano(DATOS_GUSANO)
    assert modelo.problema is None
    assert modelo.f.texto == 'beta*y*(1 - y/N)'
    assert modelo.exacta.texto == 'N/(1 + (N/I0 - 1)*exp(-beta*t))'
    assert modelo.y0 == 2.0 and modelo.umbral == 500.0
    with localcontext() as contexto:
        contexto.prec = 50
        exacto = Decimal(499).ln() / Decimal(0.8)
        for nombre in ('cruce_exacto', 'hora_inflexion'):
            assert abs(Decimal(modelo.valores[nombre]) - exacto) <= Decimal('1e-15') * exacto
    assert modelo.valores['tasa_maxima'] == 200.0
    # Con umbral 100 (el 10 % de la red): ln(499·100/900)/0,8 ≈ 5,02 h.
    modelo = edo.modelo_gusano(dict(DATOS_GUSANO, umbral=100.0))
    assert abs(modelo.valores['cruce_exacto'] - math.log(499.0 * 100.0 / 900.0) / 0.8) < 1e-12
    # Los mismos bits que escrito con los números.
    for metodo in METODOS:
        con_nombres = modelo_y_resultado(edo.modelo_gusano(DATOS_GUSANO), metodo, 16.0, 1.0)
        con_numeros = resolver(metodo, GUSANO, '1')
        assert [bits(fila[2]) for fila in con_nombres.filas] == [bits(fila[2]) for fila in con_numeros.filas]


@pytest.mark.parametrize('campo, valor, causa', [
    ('N', 0.0, edo.CAUSA_NO_POSITIVO),
    ('I0', 0.0, edo.CAUSA_INFECTADOS),
    ('I0', 1000.0, edo.CAUSA_INFECTADOS),
    ('beta', -0.8, edo.CAUSA_NO_POSITIVO),
    ('umbral', 2.0, edo.CAUSA_UMBRAL),
    ('umbral', 1000.0, edo.CAUSA_UMBRAL),
])
def test_modelo_gusano_no_valido(campo, valor, causa):
    """Datos fuera de rango del problema B."""
    modelo = edo.modelo_gusano(dict(DATOS_GUSANO, **{campo: valor}))
    assert modelo.f is None and modelo.problema.datos['campo'] == campo
    assert modelo.problema.datos['causa'] == causa


def test_modelo_sin_un_valor_es_error_de_uso():
    """Un valor que falta o que no es un float finito es un error de
    programación: el formulario los lee antes."""
    with pytest.raises(ErrorDeUso):
        edo.modelo_servidor({'T0': 45.0})
    with pytest.raises(ErrorDeUso):
        edo.modelo_gusano(dict(DATOS_GUSANO, N=float('nan')))


def test_primer_cruce():
    """El primer nodo que llega al umbral, subiendo o bajando, con la
    interpolación lineal entre ese nodo y el anterior; None si no llega; el
    nodo 0 si y₀ es el umbral."""
    resultado = modelo_y_resultado(edo.modelo_servidor(DATOS_SERVIDOR), edo.euler, 60.0, 5.0)
    cruce = edo.primer_cruce(resultado, 85.0)
    ys = columna(resultado, 'y')
    assert cruce.nodo == 4 and cruce.t_nodo == 20.0
    assert ys[3] < 85.0 <= ys[4]
    assert cruce.t_interpolado == 15.0 + (85.0 - ys[3]) / (ys[4] - ys[3]) * 5.0
    assert edo.primer_cruce(resultado, 200.0) is None
    assert edo.primer_cruce(resultado, 45.0).nodo == 0
    # Bajando: el enfriamiento de 0,6 A del TP7 Ej 5 cruza 0,3 entre t = 0,3 y 0,4.
    resultado, _ = correr(desde_textos(edo.rk4, '-2*y', '0', '2', '0,1', '0,6', ','))
    cruce = edo.primer_cruce(resultado, 0.3)
    assert cruce.nodo == 4 and 0.3 < cruce.t_interpolado < 0.4


def test_resultados_documentados():
    """Los resultados esperados de los problemas (redondeados con
    numeros.py, como se muestran). Problema A, h = 5 min en [0, 60]: T en
    algunos nodos, el primer nodo con T ≥ 85 °C y su interpolación. Problema
    B, h = 1 h en [0, 16]: I en algunos nodos y la hora en que llega a 500."""
    redondear = numeros.redondear_decimales
    modelo = edo.modelo_servidor(DATOS_SERVIDOR)
    tablas = [modelo_y_resultado(modelo, metodo, 60.0, 5.0) for metodo in METODOS]
    esperado = {1: ('58,2720', '60,0000', '58,1250', '58,2715'),
                4: ('82,9272', '86,0156', '82,6483', '82,9263'),
                5: ('87,8097', '90,7617', '87,5377', '87,8089'),
                12: ('102,0128', '103,0994', '101,8981', '102,0124')}
    for nodo, valores in esperado.items():
        assert redondear(tablas[0].filas[nodo][-3], 4, ',') == valores[0]
        assert tuple(redondear(t.filas[nodo][2], 4, ',') for t in tablas[:3]) == valores[1:]
    cruces = [edo.primer_cruce(t, modelo.umbral) for t in tablas]
    assert [(c.nodo, redondear(c.t_interpolado, 2, ',')) for c in cruces] == [(4, '19,20'), (5, '22,40'), (5, '22,12')]
    assert redondear(modelo.valores['cruce_exacto'], 2, ',') == '21,97'
    assert [numeros.redondear_significativas(t.verificaciones['error_maximo'], 3, ',') for t in tablas] == \
        ['3,09', '0,279', '0,000885']
    modelo = edo.modelo_gusano(DATOS_GUSANO)
    tablas = [modelo_y_resultado(modelo, metodo, 16.0, 1.0) for metodo in METODOS]
    esperado = {5: ('98,6', '37,1', '79,9', '98,1'),
                8: ('546,7', '195,8', '468,7', '544,7'),
                16: ('998,6', '999,6', '995,7', '998,6')}
    for nodo, valores in esperado.items():
        assert redondear(tablas[0].filas[nodo][-3], 1, ',') == valores[0]
        assert tuple(redondear(t.filas[nodo][2], 1, ',') for t in tablas[:3]) == valores[1:]
    cruces = [edo.primer_cruce(t, modelo.umbral) for t in tablas]
    assert [(c.nodo, redondear(c.t_interpolado, 2, ',')) for c in cruces] == [(11, '10,02'), (9, '8,17'), (8, '7,77')]
    assert redondear(modelo.valores['cruce_exacto'], 2, ',') == '7,77'


# ---------------------------------------------------------------------------
# 8. La operación 'edo' por el despachador
# ---------------------------------------------------------------------------

def _ejemplo_de_la_pagina():
    """Los valores de ejemplo de edo.html: el value de cada <input> y la
    primera opción de cada <select> (lo que manda la página al abrirse y lo
    que restituye "Volver al ejemplo")."""
    with open(os.path.join(RAIZ, 'edo.html'), encoding='utf-8') as archivo:
        html = archivo.read()
    datos = {}
    for nombre, valor in re.findall(r'<input [^>]*name="([^"]+)"[^>]*value="([^"]*)"', html):
        datos[nombre] = valor
    for nombre, opciones in re.findall(r'<select [^>]*name="([^"]+)"[^>]*>(.*?)</select>', html, flags=re.S):
        datos[nombre] = re.search(r'<option value="([^"]*)"', opciones).group(1).replace('&lt;', '<')
    return datos


EJEMPLO = _ejemplo_de_la_pagina()


def _respuesta(datos):
    operacion = despachador.OPERACIONES['edo']
    objeto = asyncio.run(operacion.calcular(datos, despachador.cesion_sin_ceder('prueba')))
    return operacion.presentar(objeto, datos)


def test_el_ejemplo_de_la_pagina_es_el_problema_a():
    """La página arranca con el servidor del problema A, los tres métodos
    juntos y coma decimal."""
    assert EJEMPLO['metodo'] == 'servidor' and EJEMPLO['esquema'] == 'comparar' and EJEMPLO['separador'] == ','
    assert {campo: EJEMPLO[campo] for campo in edo.CAMPOS_SERVIDOR} == \
        {'T0': '45', 'Tamb': '25', 'k': '0,05', 'c': '0,04', 'P': '100', 'Tpeligro': '85'}
    assert (EJEMPLO['tf_servidor'], EJEMPLO['h_servidor']) == ('60', '5')
    assert {campo: EJEMPLO[campo] for campo in edo.CAMPOS_GUSANO} == \
        {'N': '1000', 'I0': '2', 'beta': '0,8', 'umbral': '500'}


def test_la_respuesta_del_ejemplo_cumple_el_contrato():
    """El ejemplo: llega a 85 °C a los 22,12 min con RK4 (exacta 21,97),
    la tabla compara los tres métodos nodo por nodo, un paso por nodo con
    su fila, y la leyenda tiene la exacta, el apagado y los tres métodos."""
    respuesta = _respuesta(EJEMPLO)
    assert contrato.revisar_valores(respuesta, True) is None
    assert respuesta['problemas'] == []
    destacado = respuesta['destacado']
    assert (destacado['valor'], destacado['unidad'], destacado['estado']) == ('22,12', 'min', vista.OK)
    assert 'Solución exacta: 21,97 min' in destacado['detalle']
    assert 'Euler: 19,2 min; Euler mejorado: 22,4 min' in destacado['detalle']
    assert 'La guardia tiene 21 minutos' in respuesta['decision'] and '75 %' in respuesta['decision']
    assert 'que llega a los 21,97 min' in respuesta['decision']
    tabla = respuesta['tabla']
    assert tabla['columnas'] == ['iteración', 't', 'y exacto', 'Euler', 'error real Euler', 'Euler mejorado',
                                 'error real Euler mejorado', 'RK4', 'error real RK4']
    assert len(tabla['filas']) == 13 and tabla['filas'][4][:2] == ['4', '20,0']
    assert tabla['filas'][4][3] == '86,015625'
    assert [p['fila'] for p in respuesta['pasos']] == [str(i) for i in range(13)]
    assert len(respuesta['geometria']['grafico']['pasos']) == 13
    assert 'Euler pasa 85 °C en este nodo' in respuesta['pasos'][4]['texto']
    assert [e['texto'] for e in respuesta['grafico']['leyenda']] == [
        'solución exacta', 'apagado térmico (85 °C)', 'Euler', 'Euler mejorado', 'RK4']


@pytest.mark.parametrize('problema', ['servidor', 'gusano', 'propia'])
@pytest.mark.parametrize('esquema', ['comparar', 'euler', 'euler_mejorado', 'rk4'])
def test_cada_problema_con_cada_metodo(problema, esquema):
    """Cada problema con cada método da una respuesta del contrato, sin
    problemas, con destacado, decisión, tabla y pasos. Con un método solo,
    la tabla tiene las columnas de su planilla. Con los datos del ejemplo,
    el cruce de Euler (servidor: 19,2 contra 21,97 min; gusano: 10,02
    contra 7,766 h) y el de Euler mejorado en el gusano (8,166 h) se alejan
    más de 5 % de la exacta: quedan en AVISO."""
    respuesta = _respuesta(dict(EJEMPLO, metodo=problema, esquema=esquema))
    assert contrato.revisar_valores(respuesta, True) is None
    lejos = {('servidor', 'euler'), ('gusano', 'euler'), ('gusano', 'euler_mejorado')}
    estado = vista.AVISO if (problema, esquema) in lejos else vista.OK
    assert respuesta['problemas'] == [] and respuesta['destacado']['estado'] == estado
    assert respuesta['decision'] != '' and len(respuesta['pasos']) == len(respuesta['tabla']['filas'])
    if esquema != 'comparar':
        metodo = {'euler': edo.EULER, 'euler_mejorado': edo.EULER_MEJORADO, 'rk4': edo.RK4}[esquema]
        assert respuesta['tabla']['columnas'][3:-4] == edo.COLUMNAS_METODO[metodo]


def test_textos_de_la_propia():
    """EDO propia (TP7 Ej 1 c): el que pasa el límite es la aproximación; el
    orden es el del error global, aproximado con h chico (cociente cerca de
    2, 4 y 16 al dividir h a la mitad); sin la exacta no hay error real."""
    propia = dict(EJEMPLO, metodo='propia')
    respuesta = _respuesta(dict(propia, limite='4'))
    assert respuesta['destacado']['titulo'].startswith('La aproximación llega a 4')
    assert 'la aproximación pasa el límite entre los nodos' in respuesta['decision']
    assert 'si llega en t₀' not in respuesta['decision'] and 'la solución llega' not in respuesta['decision']
    decision = _respuesta(propia)['decision']
    assert 'error global' in decision and 'con h chico' in decision and 'cerca de 2, 4 y 16' in decision
    decision = _respuesta(dict(propia, esquema='rk4'))['decision']
    assert 'orden h⁴' in decision and 'cerca de 16' in decision
    assert 'no hay error real' in _respuesta(dict(propia, exacta=''))['decision']


# Antes de decidir, el resultado tiene que ser posible y coherente con la exacta.

@pytest.mark.parametrize('cambios, metodo, valor', [
    ({'h_servidor': '20', 'esquema': 'euler_mejorado'}, 'Euler mejorado', '33,33'),
    ({'h_servidor': '15', 'esquema': 'rk4'}, 'RK4', '23,47'),
    ({'h_servidor': '15'}, 'RK4', '23,47'),
])
def test_servidor_cruce_tardio_no_se_adopta(cambios, metodo, valor):
    """Un cruce del método más de 5 % más tarde que el exacto (21,97
    min) no se adopta, también con un método solo: AVISO y la guardia se
    cuenta con la exacta, redondeada hacia abajo ("21 minutos", no 33)."""
    respuesta = _respuesta(dict(EJEMPLO, **cambios))
    destacado = respuesta['destacado']
    assert (destacado['valor'], destacado['estado']) == (valor, vista.AVISO)
    decision = respuesta['decision']
    assert decision.startswith('Con este paso, ' + metodo + ' da ' + valor + ' min, ')
    assert 'más tarde que la solución exacta (21,97 min): se aleja más de 5 %, así que no se adopta.' in decision
    assert 'Según la solución exacta, la guardia tiene 21 minutos' in decision
    assert 'que llega a los 21,97 min' in decision
    assert 'unos 33' not in decision and 'unos 23' not in decision


def test_servidor_cruce_coherente_usa_el_menor():
    """El ejemplo (RK4, h = 5: 22,12 contra 21,97 min, 0,7 %) y RK4 con h = 10
    (22,41, 2 %) se adoptan, en OK, con el menor de los dos cruces,
    redondeado hacia abajo: 21 minutos (no "unos 22", que es más tarde que
    el apagado)."""
    for h in ('5', '10'):
        respuesta = _respuesta(dict(EJEMPLO, h_servidor=h, esquema='rk4'))
        assert respuesta['destacado']['estado'] == vista.OK
        assert respuesta['decision'].startswith('La guardia tiene 21 minutos')


def test_gusano_solo_euler_no_se_contradice():
    """El gusano con solo Euler (h = 1) no puede dar "antes de las 10 h" con
    el pico a las 7,766 h, con 500 infectados: decide con la exacta, en
    AVISO."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='gusano', esquema='euler'))
    assert respuesta['destacado']['estado'] == vista.AVISO
    decision = respuesta['decision']
    assert decision.startswith('Con este paso, Euler da 10,02 h, 2,3 h más tarde que la solución exacta (7,766 h)')
    assert ('hay que aislar los segmentos y bloquear el puerto del gusano antes de que pasen 7 h 45 min desde que '
            'se lo detecta (el umbral se cruza en t = 7,766 h)') in decision
    assert 'antes de las 10 h' not in decision


@pytest.mark.parametrize('cambios, salidos', [
    ({'h_servidor': '60', 'tf_servidor': '240', 'esquema': 'rk4'}, 'RK4 llega a -109,5 °C'),
    ({'h_servidor': '60', 'tf_servidor': '180', 'esquema': 'euler'}, 'Euler llega a -135 °C y a 585 °C'),
    ({'h_servidor': '30', 'esquema': 'euler'}, 'Euler llega a 135 °C'),
    ({'P': '50', 'h_servidor': '60', 'tf_servidor': '240', 'esquema': 'rk4'}, 'RK4 llega a -6,489 °C'),
    ({'metodo': 'gusano', 'beta': '3,5', 'esquema': 'euler'}, 'y a 1441 equipos'),
    ({'metodo': 'gusano', 'h_gusano': '2', 'esquema': 'euler'}, 'Euler llega a 1047 equipos'),
])
def test_valores_imposibles_no_deciden(cambios, salidos):
    """Si el método de la decisión da valores fuera del rango de la
    solución (T de T₀ a Teq, I de 0 a N), AVISO con el motivo y una decisión
    neutra, con lo que da la exacta."""
    respuesta = _respuesta(dict(EJEMPLO, **cambios))
    destacado = respuesta['destacado']
    assert destacado['estado'] == vista.AVISO
    assert salidos in destacado['detalle'] and ': no es posible, porque ' in destacado['detalle']
    assert 'el método no sigue a la solución: achicá h.' in destacado['detalle']
    decision = respuesta['decision']
    assert decision.startswith('Con este paso no se decide nada: ') and 'La solución exacta ' in decision
    assert 'guardia tiene' not in decision and 'Hay que aislar' not in decision


def test_otro_metodo_fuera_de_rango_avisa():
    """Al comparar, si solo otro método sale del rango (Euler con h = 2 en el
    gusano: 1047 de 1000), la decisión sigue con RK4 (coherente), pero en
    AVISO y con el motivo en el detalle."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='gusano', h_gusano='2'))
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert 'Euler llega a 1047 equipos: no es posible' in respuesta['destacado']['detalle']
    assert respuesta['decision'].startswith('Hay que aislar los segmentos y bloquear el puerto del gusano antes '
                                            'de que pasen 7 h 45 min desde que se lo detecta')


def test_dentro_del_rango_no_avisa():
    """Euler con k·h = 1 (h = 20) salta a Teq = 105 °C en un paso: queda en
    el rango (salvo el redondeo), así que no hay aviso de valores imposibles
    (sí el del cruce tardío, porque su cruce, 13,33 min, se aleja de la
    exacta)."""
    respuesta = _respuesta(dict(EJEMPLO, h_servidor='20', esquema='euler'))
    assert 'no es posible' not in respuesta['destacado']['detalle']
    assert respuesta['decision'].startswith('Con este paso, Euler da 13,33 min, 8,6 min más temprano')


def test_propia_que_no_sigue_a_la_exacta():
    """La EDO propia: y' = −50·y con Euler y h = 0,1 da y(1) =
    1.048.576 (la exacta, e^(−50)). No se afirma el orden: AVISO y decisión
    neutra. Con RK4 y h = 0,01 la sigue y no avisa."""
    rigida = dict(EJEMPLO, metodo='propia', f='-50*y', exacta='exp(-50*t)', t0='0', y0='1', tf='1')
    respuesta = _respuesta(dict(rigida, h='0,1', esquema='euler'))
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert ('Euler tiene un error real de 1,049e+06, más de la mitad del tamaño de la solución exacta'
            in respuesta['destacado']['detalle'])
    assert respuesta['decision'] == ('Con este paso no se decide nada: Euler no sigue a la solución. Achicá h y '
                                     'volvé a calcular.')
    respuesta = _respuesta(dict(rigida, h='0,01', esquema='rk4'))
    assert respuesta['destacado']['estado'] == vista.OK and 'cerca de 16' in respuesta['decision']


@pytest.mark.parametrize('i0, umbral, texto', [
    ('600', '900', 'El pico del contagio, de 200 equipos por hora con la mitad de la red infectada, ya pasó al '
                   'detectarlo: desde ahí el contagio se desacelera.'),
    ('500', '900', 'El pico del contagio, de 200 equipos por hora con la mitad de la red infectada, es justo al '
                   'detectarlo'),
    ('400', '500', 'En el pico, en t = 0,5068 h, se infectan 200 equipos por hora.'),
])
def test_gusano_pico_ya_pasado(i0, umbral, texto):
    """Con I₀ ≥ N/2 la hora de la inflexión da ≤ 0 (−0,5068 h con
    I₀ = 600): el pico ya pasó (o es justo al detectarlo), sin horas
    negativas."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='gusano', I0=i0, umbral=umbral))
    assert texto in respuesta['decision']
    assert '−' not in respuesta['decision'] and '-0' not in respuesta['decision']


def test_el_ejemplo_de_la_propia_es_el_del_conector():
    """La EDO propia de edo.html abre con el ejemplo que el conector
    reconoce (TP7, Ej 1 c): y' = 1 + y/t, y(1) = 2, y = t·(2 + ln t)."""
    assert (EJEMPLO['f'], EJEMPLO['exacta']) == (unidad_edo.EJEMPLO_F, unidad_edo.EJEMPLO_EXACTA)
    assert (EJEMPLO['t0'], EJEMPLO['y0']) == ('1', '2')


def _sin_comparar(respuesta):
    """True si la respuesta no compara contra la exacta: ni columnas de la
    exacta o del error real, ni curva exacta en el gráfico."""
    columnas = respuesta['tabla']['columnas']
    leyenda = [e['texto'] for e in respuesta['grafico']['leyenda']]
    return (edo.COL_EXACTA not in columnas and not any(c.startswith('error') for c in columnas)
            and 'solución exacta' not in leyenda)


@pytest.mark.parametrize('cambios', [
    {'f': 'y - t'},
    {'f': '1 - y/t', 'esquema': 'rk4'},
    {'y0': '3'},
    {'t0': '1,5'},
    {'f': 'y - t', 'limite': '2,5'},
])
def test_la_exacta_del_ejemplo_con_otra_edo_no_se_compara(cambios):
    """Si se cambia f o la condición inicial y queda la exacta del ejemplo,
    no se compara (sería el error contra otra función): sin sus columnas,
    sin la curva exacta, con estado AVISO y el aviso en el destacado."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='propia', **cambios))
    assert contrato.revisar_valores(respuesta, True) is None
    assert respuesta['problemas'] == [] and _sin_comparar(respuesta)
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert ("La solución exacta es la del ejemplo (y' = 1 + y/t con y(1) = 2) y no corresponde a esta EDO: "
            'escribí la tuya o borrala.') in respuesta['destacado']['detalle']
    assert 'Error real' not in respuesta['destacado']['detalle']
    if 'limite' not in cambios:
        assert respuesta['decision'].startswith('Sin error real: escribí la solución exacta de tu EDO')


@pytest.mark.parametrize('cambios', [
    {},
    {'f': '1+y/t', 'exacta': 't * (2+ln(t))'},
    {'f': '(1 + y/t)', 'exacta': '(t*(2 + ln(t)))', 'separador': '.', 'h': '0.25'},
    {'tf': '3', 'h': '0,1'},
    {'t0': '2', 'tf': '3', 'y0': repr(2.0 * (2.0 + math.log(2.0))).replace('.', ',')},
])
def test_la_exacta_del_ejemplo_con_su_edo_se_compara(cambios):
    """La exacta del ejemplo con su EDO se compara: escrita con otros
    espacios o paréntesis, con otro intervalo o paso, o con otra condición
    inicial que la cumple (y(2) = 2·(2 + ln 2), el mismo PVI)."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='propia', **cambios))
    assert respuesta['problemas'] == [] and respuesta['destacado']['estado'] == vista.OK
    assert edo.COL_EXACTA in respuesta['tabla']['columnas'] and 'error real RK4' in respuesta['tabla']['columnas']
    assert 'Error real en el último nodo' in respuesta['destacado']['detalle']
    assert 'es la del ejemplo' not in respuesta['destacado']['detalle']


def test_la_exacta_propia_se_compara_y_se_revisa_la_condicion_inicial():
    """Una exacta escrita por el usuario se compara siempre. Si cumple
    y(t₀) = y₀, sin aviso; si no la cumple, se compara igual y se avisa con
    los valores (15 cifras: la diferencia se ve)."""
    propia = dict(EJEMPLO, metodo='propia', f='y', exacta='exp(t)', t0='0', y0='1', tf='1')
    respuesta = _respuesta(propia)
    assert respuesta['destacado']['estado'] == vista.OK and not _sin_comparar(respuesta)
    assert 'no cumple' not in respuesta['destacado']['detalle']
    respuesta = _respuesta(dict(propia, exacta='2*exp(t)'))
    assert respuesta['destacado']['estado'] == vista.AVISO and not _sin_comparar(respuesta)
    assert ('La solución exacta escrita no cumple y(t₀) = y₀: en t = 0 da 2, y y₀ = 1. El error real se mide '
            'contra ella: revisala.') in respuesta['destacado']['detalle']
    detalle = _respuesta(dict(propia, y0='1,00001'))['destacado']['detalle']
    assert 'en t = 0 da 1, y y₀ = 1,00001.' in detalle
    # Sin valor en t₀ (ln(0)): no hay con qué comparar en t₀; no se avisa acá.
    respuesta = _respuesta(dict(propia, f='1', exacta='t + ln(t)', t0='0', y0='0'))
    assert 'no cumple' not in respuesta['destacado']['detalle']


def test_la_teoria_de_la_pagina_sigue_al_material():
    """La explicación de edo.html cita las diapositivas (EDO 2026 y UNIDAD 7)
    con el PVI, los puntos de red, la idea y el error de cada método."""
    with open(os.path.join(RAIZ, 'edo.html'), encoding='utf-8') as archivo:
        pagina = archivo.read()
    for frase in ('Problema de valor inicial</strong> (EDO 2026, pp. 4, 8 y 10; UNIDAD 7, pp. 6 y 8)',
                  'h = (t_f - t_0)/N', 'toma la pendiente del principio del intervalo para todo el intervalo',
                  '(UNIDAD 7, pp. 15 y 16)', 'Es el Runge-Kutta de orden 1',
                  'Euler mejorado</strong> (así lo llama la UNIDAD 7, p. 20; EDO 2026, p. 16, y el TP7 lo llaman «Heun»)',
                  '\\(O(h^3)\\) (UNIDAD 7, p. 25)', 'con \\(w_1 = w_2 = \\frac{1}{2}\\) (UNIDAD 7, pp. 28 y 29)',
                  'No es el «Runge-Kutta – Heun» del apunte', 'promedio ponderado de 4 pendientes',
                  'global \\(O(h^4)\\) (UNIDAD 7, p. 36)', 'El modelo logístico no está en las diapositivas',
                  'ley de enfriamiento no está en las diapositivas', 'circuito RL de EDO 2026, p. 27',
                  'Los equipos son \\(M\\) y no \\(N\\) porque \\(N\\) ya es la cantidad de pasos',
                  'el plazo se redondea hacia abajo', 'la exacta interpolada entre los mismos nodos también daría 22,12',
                  '<label for="campo-h_gusano">Paso h (horas)</label>',
                  'cerca de 2, 4 y 16', 'Sin la solución exacta no hay error real',
                  'hasta que está infectada la mitad de la red',
                  'Runge-Kutta de cuarto orden (RK4)</option>',
                  'Si ya está infectada la mitad o más, el pico ya pasó y Euler se adelanta.',
                  'Si su cruce se aleja más de 5 % del de la solución exacta, decide con la exacta.',
                  'sin redondear los valores intermedios: el redondeo es solo para mostrar.'):
        assert frase in pagina, frase
    assert 'subestima el contagio mientras crece' not in pagina
    for texto in ('[extensión', 'Valores ilustrativos', 'queda en aviso', 'Equipos de la red N', '(1/h)'):
        assert texto not in pagina, texto


def test_gusano_euler_llega_tarde():
    """El gusano con h = 1 h: RK4 da 7,771 h (exacta 7,766) y la decisión
    avisa que con Euler la alarma llegaría unas 2,3 h tarde: se queda corto
    mientras el contagio se acelera (la logística es convexa hasta N/2)."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='gusano'))
    assert respuesta['destacado']['valor'] == '7,771' and respuesta['destacado']['unidad'] == 'h'
    assert '2,3 h tarde' in respuesta['decision'] and '200 equipos por hora' in respuesta['decision']
    assert 'mientras el contagio se acelera, hasta que está infectada la mitad de la red' in respuesta['decision']
    assert 'subestima el contagio mientras crece' not in respuesta['decision']


def test_servidor_que_no_llega_y_tiempo_final_corto():
    """Con P = 50 % el servidor se estabiliza en 65 °C; con tf = 15 min no
    llega todavía, y el destacado avisa a qué minuto llegaría la exacta."""
    respuesta = _respuesta(dict(EJEMPLO, P='50'))
    assert respuesta['destacado']['titulo'].startswith('No llega') and respuesta['destacado']['valor'] == '65'
    respuesta = _respuesta(dict(EJEMPLO, tf_servidor='15'))
    assert respuesta['destacado']['estado'] == vista.AVISO and '21,97 min' in respuesta['destacado']['detalle']


@pytest.mark.parametrize('cambios, unidad, exacta', [
    ({'metodo': 'gusano', 'esquema': 'euler', 'tf_gusano': '10'}, 'h', '7,766 h'),       # Euler: 496,38 < 500
    ({'esquema': 'euler_mejorado', 'tf_servidor': '22', 'h_servidor': '11'}, 'min', '21,97 min'),
])
def test_la_exacta_cruza_dentro_y_el_metodo_no(cambios, unidad, exacta):
    """Si la exacta llega dentro de [t₀, tf] y el método no, es el error del
    método con ese paso: no se pide ampliar el tiempo final."""
    respuesta = _respuesta(dict(EJEMPLO, **cambios))
    destacado = respuesta['destacado']
    assert destacado['estado'] == vista.AVISO and destacado['unidad'] == unidad
    assert destacado['titulo'].startswith('Con este paso no llega')
    assert exacta in destacado['detalle'] and 'h más chico' in destacado['detalle']
    assert 'ampliá' not in destacado['detalle']


def test_la_exacta_cruza_despues_de_tf():
    """Si la exacta llega después de tf, sí falta intervalo."""
    respuesta = _respuesta(dict(EJEMPLO, esquema='rk4', tf_servidor='20'))
    assert 'ampliá el tiempo final' in respuesta['destacado']['detalle']
    respuesta = _respuesta(dict(EJEMPLO, metodo='gusano', tf_gusano='6'))
    assert 'ampliá el tiempo final' in respuesta['destacado']['detalle']


def test_cruce_que_es_error_del_metodo():
    """Con P = 75 % la exacta no llega (tiende a Teq = 85 °C), pero Euler con
    h = 20 (k·h = 1) llega a 85 °C en el primer paso: se avisa que es el
    error del método. Con h = 30 (k·h = 1,5) se pasa a 105 °C, fuera del
    rango posible: la decisión queda neutra."""
    respuesta = _respuesta(dict(EJEMPLO, P='75', esquema='euler', h_servidor='20'))
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert 'error del método' in respuesta['destacado']['detalle'] and 'error del método' in respuesta['decision']
    assert 'guardia' not in respuesta['decision']
    respuesta = _respuesta(dict(EJEMPLO, P='75', esquema='euler', h_servidor='30'))
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert 'Euler llega a 105 °C: no es posible' in respuesta['destacado']['detalle']
    assert respuesta['decision'].startswith('Con este paso no se decide nada: Euler no sigue a la solución.')


@pytest.mark.parametrize('cambios, frase, prohibidas', [
    ({'Tamb': '90'}, 'ni en 0 %', ('-6,25', '−6,25', 'por debajo de -')),
    ({'k': '0,1'}, 'aun a plena carga', ('150',)),
    ({'c': '0', 'Tamb': '30'}, 'aun a plena carga', ('None',)),
    ({'c': '0', 'Tamb': '90'}, 'ni en 0 %', ('None',)),
    ({}, 'por debajo de 75 %', ()),
])
def test_la_carga_se_muestra_entre_0_y_100(cambios, frase, prohibidas):
    """No se muestran cargas imposibles: con la sala a 90 °C ni apagado se
    evita; con k = 0,1 aguanta a plena carga."""
    decision = _respuesta(dict(EJEMPLO, **cambios))['decision']
    assert frase in decision
    for texto_prohibido in prohibidas:
        assert texto_prohibido not in decision


def test_carga_en_el_limite_queda_sin_margen():
    """Con P = 75 % (la que sugiere la página) Teq = 85 °C justo: no se apaga,
    pero sin margen (T(120) = 84,9 °C)."""
    respuesta = _respuesta(dict(EJEMPLO, P='75', tf_servidor='120'))
    destacado = respuesta['destacado']
    assert destacado['estado'] == vista.AVISO and destacado['titulo'].startswith('En el límite')
    assert 'sin margen' in destacado['detalle'] and '84,9 °C' in destacado['detalle']
    assert 'sin ningún margen' in respuesta['decision'] and 'no hace falta apagarlo' not in respuesta['decision']


@pytest.mark.parametrize('cambios, campo, codigo', [
    ({'T0': 'cuarenta'}, 'T0', r.NUMERO_NO_VALIDO),
    ({'P': '200'}, 'P', r.FUERA_DE_RANGO),
    ({'T0': '90'}, 'T0', r.FUERA_DE_RANGO),
    ({'h_servidor': '7'}, 'h_servidor', r.FUERA_DE_RANGO),
    ({'h_servidor': '0'}, 'h_servidor', r.FUERA_DE_RANGO),
    ({'metodo': 'gusano', 'tf_gusano': '0'}, 'tf_gusano', r.FUERA_DE_RANGO),
    ({'metodo': 'gusano', 'umbral': '1000'}, 'umbral', r.FUERA_DE_RANGO),
    ({'metodo': 'propia', 'f': '2x'}, 'f', r.EXPRESION_NO_VALIDA),
    ({'metodo': 'propia', 'exacta': 'exp(y)'}, 'exacta', r.EXPRESION_NO_VALIDA),
    ({'metodo': 'propia', 'h': '0,3'}, 'h', r.FUERA_DE_RANGO),
    ({'metodo': 'propia', 'limite': 'tres'}, 'limite', r.NUMERO_NO_VALIDO),
])
def test_los_problemas_traen_su_campo(cambios, campo, codigo):
    """Un dato no válido no se calcula: un solo problema, en su campo del
    formulario (también los de h y tf, que el motor llama 'h' y 'tf')."""
    respuesta = _respuesta(dict(EJEMPLO, **cambios))
    assert contrato.revisar_valores(respuesta, True) is None
    assert [(p['campo'], p['codigo']) for p in respuesta['problemas']] == [(campo, codigo)]
    assert respuesta['destacado'] is None and respuesta['tabla']['filas'] == []


def test_corte_durante_el_calculo_se_muestra_una_vez():
    """f = 1/(t − 1,5) no está definida en t = 1,5: los tres métodos cortan
    con el mismo motivo, que se muestra una vez en el campo f; el destacado
    avisa y la tabla conserva los nodos calculados. Un desbordamiento en las
    cuentas del paso (variante intermedios de EDO, sin texto propio en el
    catálogo todavía) se ve con el mensaje genérico."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='propia', f='1/(t - 1,5)', exacta=''))
    assert contrato.revisar_valores(respuesta, True) is None
    assert [(p['campo'], p['codigo']) for p in respuesta['problemas']] == [('f', r.FUERA_DEL_DOMINIO)]
    assert respuesta['destacado']['estado'] == vista.AVISO and len(respuesta['tabla']['filas']) == 3
    respuesta = _respuesta(dict(EJEMPLO, metodo='propia', f='1e308', exacta='', t0='0', tf='20', h='10'))
    assert contrato.revisar_valores(respuesta, True) is None
    assert [p['codigo'] for p in respuesta['problemas']] == [r.DESBORDAMIENTO]


def test_muchos_nodos_animan_a_lo_sumo_120():
    """Con 1600 pasos la tabla tiene todas las filas y la animación 120
    nodos repartidos, con el primero y el último."""
    respuesta = _respuesta(dict(EJEMPLO, metodo='gusano', esquema='rk4', h_gusano='0,01'))
    assert len(respuesta['tabla']['filas']) == 1601
    filas = [p['fila'] for p in respuesta['pasos']]
    assert len(filas) == unidad_edo.MAX_PASOS_ANIMADOS and filas[0] == '0' and filas[-1] == '1600'


@pytest.mark.parametrize('valor, minutos, horas', [
    (21.97, '21 minutos', '21 h 58 min'),
    (7.766, '7 minutos', '7 h 45 min'),
    (1.0, '1 minuto', '1 h'),
    (2.0, '2 minutos', '2 h'),
    (0.5068, '30 segundos', '30 min'),
    (0.001, '0 segundos', '3 s'),
])
def test_los_plazos_se_redondean_hacia_abajo(valor, minutos, horas):
    """El plazo de la decisión se redondea hacia abajo: al más cercano
    (21,97 min daría "unos 22 minutos" y 7,766 h, "antes de las 7,8 h")
    quedaría más tarde que el cruce."""
    assert unidad_edo._plazo_en_minutos(valor) == minutos
    assert unidad_edo._plazo_en_horas(valor) == horas
