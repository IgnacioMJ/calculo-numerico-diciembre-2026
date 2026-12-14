# iterativo.py — Piezas comunes de los métodos de las cinco unidades.
#
# Qué hace:
#   - fija el criterio de corte de las planillas: |xₙ − xₙ₋₁| comparado con
#     el EMA con "<" o con "≤" (las planillas usan las dos), desde la
#     iteración 2 en ENL (en la 1 no hay x anterior);
#   - valida los parámetros comunes antes de calcular: el EMA (mayor que 0),
#     el máximo de iteraciones (de 1 a MAX_ITERACIONES) y la comparación;
#   - define los rótulos de la columna "Observación" de las tablas: SIGO
#     mientras el método sigue y FIN en la fila donde termina, como en las
#     planillas;
#   - arma los Problemas de "parámetro fuera de rango" con el nombre del
#     campo del formulario ('campo'), para que la página marque el campo.
# Cada unidad usa esto desde su módulo (motor/enl.py, motor/sel.py, …) con
# su variante del registro de motor/resultado.py ('ENL', 'SEL', …).

from . import resultado as r
from .problemas import Problema

# Comparaciones del criterio de corte, con el texto que se ve en pantalla.
MENOR = '<'
MENOR_O_IGUAL = '≤'
COMPARACIONES = (MENOR, MENOR_O_IGUAL)

# Máximo de iteraciones por defecto (la condición "it ≥ 40" de la
# diapositiva de programación de ENL) y tope superior (para que ningún
# cálculo cuelgue la página).
MAXIMO_POR_DEFECTO = 40
MAX_ITERACIONES = 100000

# Rótulos de la columna "Observación" (en las planillas, SIGO y FIN).
SIGO = 'SIGO'
FIN = 'FIN'

# Causas de "parámetro fuera de rango" comunes a todas las unidades. El
# catálogo las explica (ui/vista.py, mensaje_fuera_de_rango); cada unidad
# puede sumar las suyas.
CAUSA_EMA = 'EMA no positivo'                  # datos: campo
CAUSA_MAXIMO = 'máximo de iteraciones'          # datos: campo, tope
CAUSA_INTERVALO = 'intervalo vacío'             # datos: campo, campo_otro (a ≥ b)


def cumple(diferencia, ema, comparacion):
    """True si la diferencia cumple el criterio de corte frente al EMA con
    la comparación elegida ('<' o '≤'). Las dos son exactas entre doubles."""
    if comparacion == MENOR:
        return diferencia < ema
    if comparacion == MENOR_O_IGUAL:
        return diferencia <= ema
    raise ValueError('comparación no válida')


def fuera_de_rango(variante, causa, datos):
    """Problema de "parámetro fuera de rango" de la unidad (variante: la del
    registro, por ejemplo 'ENL') con su causa y sus datos; datos['campo'] es
    el nombre del campo del formulario."""
    completos = dict(datos)
    completos['causa'] = causa
    return Problema(r.ERROR_VALIDACION, r.FUERA_DE_RANGO, variante, completos)


def validar_corte(variante, ema, maximo, comparacion):
    """Valida el EMA (float), el máximo de iteraciones (int) y la
    comparación. Devuelve None si están bien o el primer Problema. Los
    campos del formulario se llaman 'ema' y 'maximo' en todas las unidades.
    Una comparación que no es '<' ni '≤' es un error de la página
    (ValueError, que sube como "error interno")."""
    if comparacion not in COMPARACIONES:
        raise ValueError('comparación no válida')
    # EMA ≤ 0: el criterio no se cumpliría nunca.
    if not ema > 0.0:
        return fuera_de_rango(variante, CAUSA_EMA, {'campo': 'ema'})
    if maximo < 1 or maximo > MAX_ITERACIONES:
        return fuera_de_rango(variante, CAUSA_MAXIMO, {'campo': 'maximo', 'tope': MAX_ITERACIONES})
    return None


def validar_intervalo(variante, a, b, campo_a, campo_b):
    """Valida a < b (los dos floats finitos). Devuelve None o el Problema,
    marcado en el campo de b."""
    if not a < b:
        return fuera_de_rango(variante, CAUSA_INTERVALO, {'campo': campo_b, 'campo_otro': campo_a})
    return None


def motivo(codigo, variante, datos):
    """Problema de motivo de corte (convergió, raíz exacta, máximo…) con sus
    datos, para guardarlo en Resultado.motivo_corte."""
    return Problema(r.MOTIVO_CORTE, codigo, variante, datos)
