# biseccion.py — Método de bisección (Unidad 2 del material, ecuaciones no
# lineales): el módulo modelo de los motores del sitio.
#
# Qué hace: resuelve f(x) = 0 en [a, b] con la bisección. Es un generador:
# cada yield es un paso (hechos, total) para que el despachador ceda el
# control (ui/despachador.py) y el return es el Resultado (motor/resultado.py)
# con la tabla de iteraciones y las columnas de la planilla. Es el ejemplo de
# cómo se escribe el motor de cada unidad; la de ecuaciones no lineales
# (motor/enl.py) hace regula falsi, punto fijo, Newton-Raphson
# y secante, y no repite la bisección.
#
# Cómo calcula (diapositivas de ENL, p. 14; la planilla de bisección del
# usuario, que la prueba reproduce bit a bit, tests/test_biseccion.py). El
# punto medio se llama x, como en la diapositiva y en las planillas (a, x,
# b, f(a), f(x), f(b), f(a)·f(x)); en el material, c es la raíz que asegura
# el teorema de Bolzano (ENL, p. 8):
#   - antes de iterar se evalúan f(a) y f(b). Si f no está definida en un
#     extremo, o desborda, termina ahí; si f(a) = 0 o f(b) = 0, termina con
#     "raíz exacta" en ese extremo (si valen 0 los dos, se informa a y se
#     avisa por b); si tienen el mismo signo, es "sin cambio de signo"
#     (los extremos se revisan antes de validar el cambio de signo);
#   - en cada iteración n: x = (a + b)/2 (como en la diapositiva y la
#     planilla), f(x), y en este orden: f(x) = 0 → "raíz exacta"; desde
#     n = 2, |xₙ − xₙ₋₁| cumple el criterio → "convergió"; n = máximo →
#     "máximo de iteraciones alcanzado sin converger". Si no terminó: si
#     signo(f(a)) ≠ signo(f(x)), b = x; si no, a = x. Es la regla de la
#     diapositiva y la planilla (f(a)·f(x) < 0 → b = x) sin el producto, que
#     puede dar 0 por subdesbordamiento con valores chicos o infinito con
#     valores grandes;
#   - la tabla tiene una fila por iteración con las columnas de la planilla:
#     Iteración, a, x, b, f(a), f(x), f(b), f(a)·f(x), Error y Observación
#     (el producto se muestra como en la planilla, aunque no decide nada).
#     La Observación es SIGO, y FIN solo en la fila donde f(x) = 0 o se
#     cumple el criterio, como en las planillas: si se llega al máximo sin
#     converger, la última fila queda SIGO;
#   - verificaciones: f en el resultado y las iteraciones que harían falta
#     en aritmética exacta, el menor n con (b − a)/2ⁿ < EMA (o ≤), con
#     fracciones ("el n exacto"). Si pasa del máximo, se avisa.

from . import expresiones, racionales
from . import iterativo as it
from . import resultado as r
from .ieee754 import es_finito
from .problemas import Problema

# Variante del registro de motor/resultado.py para esta unidad.
VARIANTE = 'ENL'

# Columnas de la tabla de la bisección (las filas de la planilla, en orden;
# x es el punto medio).
COLUMNAS_BISECCION = ['Iteración', 'a', 'x', 'b', 'f(a)', 'f(x)', 'f(b)', 'f(a)·f(x)', 'Error', 'Observación']

# Tope de la búsqueda del n exacto: de un ancho de 2¹⁰²⁴ a un EMA de
# 2⁻¹⁰⁷⁴ hacen falta menos de 2100 mitades.
_MAX_MITADES = 2200


class Punto:
    """f evaluada en un punto: el valor (float o None) y el Problema del
    intérprete si no se pudo (None si se pudo)."""

    def __init__(self, valor, problema):
        self.valor = valor
        self.problema = problema


def evaluar(f, x, resultado):
    """Evalúa la expresión f (motor/expresiones.py, con una sola variable) en
    x (float finito). Las advertencias del intérprete (por ejemplo, 0^0) se
    suman una sola vez a las del resultado."""
    evaluacion = expresiones.evaluar(f, {f.variables[0]: x})
    for aviso in evaluacion.advertencias:
        agregar_aviso(resultado, aviso)
    return Punto(evaluacion.valor, evaluacion.problema)


def agregar_aviso(resultado, aviso):
    """Suma el aviso a las advertencias del resultado si todavía no hay uno
    con el mismo código (any no está en la lista permitida)."""
    for otro in resultado.advertencias:
        if otro.codigo == aviso.codigo:
            return
    resultado.advertencias.append(aviso)


def _signo(v):
    """−1, 0 o 1 según el signo de v (float finito)."""
    if v > 0.0:
        return 1
    if v < 0.0:
        return -1
    return 0


def _corte_en_punto(resultado, problema, punto, x, iteracion):
    """Corta porque f no se pudo evaluar en x: el motivo es el Problema del
    intérprete y las verificaciones dicen dónde fue (punto_del_corte: 'a',
    'b' o 'x', el punto medio; x_del_corte; iteracion_del_corte, 0 antes de
    iterar)."""
    resultado.motivo_corte = problema
    resultado.verificaciones['punto_del_corte'] = punto
    resultado.verificaciones['x_del_corte'] = x
    resultado.verificaciones['iteracion_del_corte'] = iteracion
    return resultado


def iteraciones_necesarias(a, b, ema, comparacion):
    """El menor n ≥ 1 con (b − a)/2ⁿ < EMA (o ≤, según la comparación),
    calculado con fracciones desde los doubles ("el n exacto", sin
    logaritmos). a < b y EMA > 0, finitos."""
    ancho = racionales.resta(racionales.de_double(b), racionales.de_double(a))
    tope = racionales.de_double(ema)
    potencia = 1
    for n in range(1, _MAX_MITADES + 1):
        # potencia = 2ⁿ, duplicando (sin **, que el motor no usa entre enteros acá).
        potencia = potencia + potencia
        diferencia = racionales.comparar(racionales.cociente(ancho, racionales.de_entero(potencia)), tope)
        if diferencia < 0 or (diferencia == 0 and comparacion == it.MENOR_O_IGUAL):
            return n
    raise ValueError('el n exacto pasó del tope de mitades')


def biseccion(f, a, b, ema, maximo, comparacion):
    """Bisección de f en [a, b] (generador; el return es el Resultado).

    f: expresión analizada (una variable); a, b, ema: floats finitos;
    maximo: int; comparacion: '<' o '≤'. La validación de los números (que
    sean números) la hace la interfaz al leerlos; acá se validan los rangos.
    """
    resultado = r.Resultado('bisección', 'Diapositivas de ENL: método de bisección', '')
    resultado.parametros = {'ema': ema, 'maximo': maximo, 'comparacion': comparacion}
    resultado.columnas = list(COLUMNAS_BISECCION)
    problema = it.validar_intervalo(VARIANTE, a, b, 'a', 'b') or it.validar_corte(VARIANTE, ema, maximo, comparacion)
    if problema is not None:
        resultado.error_validacion = problema
        return resultado
    # Los extremos, antes del cambio de signo.
    # Si f no se puede evaluar en un punto, las verificaciones dicen dónde
    # (el punto, su x y la iteración, 0 antes de iterar), como en los otros
    # métodos de ENL (motor/enl.py, _corte_en_punto).
    fa = evaluar(f, a, resultado)
    if fa.problema is not None:
        return _corte_en_punto(resultado, fa.problema, 'a', a, 0)
    fb = evaluar(f, b, resultado)
    if fb.problema is not None:
        return _corte_en_punto(resultado, fb.problema, 'b', b, 0)
    if fa.valor == 0.0 or fb.valor == 0.0:
        en = 'a' if fa.valor == 0.0 else 'b'
        if fa.valor == 0.0 and fb.valor == 0.0:
            resultado.advertencias.append(Problema(r.ADVERTENCIA, r.DOS_EXTREMOS_RAIZ, '', {'a': a, 'b': b}))
        resultado.motivo_corte = it.motivo(r.RAIZ_EXACTA, '', {'en': en})
        resultado.verificaciones['raiz'] = a if en == 'a' else b
        resultado.verificaciones['f_raiz'] = 0.0
        return resultado
    if _signo(fa.valor) == _signo(fb.valor):
        resultado.error_validacion = Problema(r.ERROR_VALIDACION, r.SIN_CAMBIO_DE_SIGNO, '',
                                              {'campo': 'b', 'a': a, 'b': b, 'fa': fa.valor, 'fb': fb.valor})
        return resultado
    # Las iteraciones que harían falta en aritmética exacta (se avisa si
    # pasan del máximo: "cota de bisección").
    necesarias = iteraciones_necesarias(a, b, ema, comparacion)
    resultado.verificaciones['iteraciones_necesarias'] = necesarias
    if necesarias > maximo:
        resultado.advertencias.append(Problema(r.ADVERTENCIA, r.COTA_BISECCION, '',
                                               {'necesarias': necesarias, 'maximo': maximo}))
    anterior = None   # x de la iteración anterior
    for k in range(1, maximo + 1):
        yield k, maximo
        # El punto medio (ENL, p. 14).
        x = (a + b) / 2.0
        # a + b puede desbordar con extremos grandes del mismo signo.
        if not es_finito(x):
            resultado.motivo_corte = it.motivo(r.DESBORDAMIENTO, 'intermedios de ENL',
                                               {'iteracion': k, 'a': a, 'b': b})
            return resultado
        fx = evaluar(f, x, resultado)
        if fx.problema is not None:
            return _corte_en_punto(resultado, fx.problema, 'x', x, k)
        error = None if anterior is None else abs(x - anterior)
        fila = [k, a, x, b, fa.valor, fx.valor, fb.valor, fa.valor * fx.valor, error, it.SIGO]
        resultado.filas.append(fila)
        # Orden fijo de los controles: raíz exacta, criterio, máximo.
        # FIN solo cuando el método llegó a su respuesta (f(x) = 0 o el
        # criterio cumplido); en el máximo, la fila queda SIGO.
        if fx.valor == 0.0:
            fila[9] = it.FIN
            resultado.motivo_corte = it.motivo(r.RAIZ_EXACTA, '', {'en': 'x', 'iteracion': k})
        elif error is not None and it.cumple(error, ema, comparacion):
            fila[9] = it.FIN
            resultado.motivo_corte = it.motivo(r.CONVERGIO, VARIANTE, {'iteracion': k})
        elif k == maximo:
            resultado.motivo_corte = it.motivo(r.MAXIMO_ITERACIONES, VARIANTE, {'iteracion': k})
        if resultado.motivo_corte is not None:
            resultado.verificaciones['raiz'] = x
            resultado.verificaciones['f_raiz'] = fx.valor
            return resultado
        # El intervalo siguiente: la mitad donde f cambia de signo (si
        # f(a)·f(x) < 0, b = x; si no, a = x).
        if _signo(fa.valor) != _signo(fx.valor):
            b = x
            fb = fx
        else:
            a = x
            fa = fx
        anterior = x
    # No se llega: la última iteración (k = máximo) siempre termina.
    raise ValueError('la bisección terminó sin motivo')
