# derivada_num.py — Derivada numérica de control.
#
# Qué hace: calcula la derivada centrada de una expresión del intérprete,
# (f(x + h) − f(x − h)) / (2h), con h = ∛(3u)·máx(1, |x|) y u = 2⁻⁵³, y
# decide si una derivada escrita por el usuario difiere de ella en más de
# 10⁻⁴·máx(1, |valor|). Se usa para chequear las derivadas que escribe el
# usuario (f' en Newton, f' y f'' en Newton modificado, g' en punto fijo) y como
# alternativa rotulada "aproximación" (como numderivative de Scilab).
# Qué puntos se chequean (5 por método) lo decide cada método.

from . import expresiones
from . import numeros
from . import racionales
from . import resultado as r
from .ieee754 import es_finito

# ∛(3u) con u = 2⁻⁵³: es el resultado de una función inexacta, así que no se
# calcula al importar (el contador de inexactas.py no lo vería).
# Se escribe el texto de 17 cifras que da CPython 3.14 para
# '%.17g' % ((3 * 2.0**-53) ** (1.0 / 3.0)) y se lee con el lector propio.
# Es el double más cercano al valor exacto de esa potencia, con el exponente
# double 1.0/3.0: queda a 0,35 ulp de él (verificado con decimal a 80 cifras,
# tests/test_derivada_y_polinomios.py).
# El double más cercano a la raíz cúbica exacta es otro, 6,9317649567876422e-06,
# que está 5 ulp más abajo: 1.0/3.0 es un poco menos que 1/3 y, como
# ln(3u) ≈ −35,6, eso sube el resultado unos 6,6·10⁻¹⁶ relativos (3 épsilon
# de máquina). Para el paso h eso no importa (∛(3u) es solo la escala del
# paso), y la constante queda fija igual en todo entorno.
TEXTO_RAIZ_CUBICA_3U = '6.9317649567876464e-06'
RAIZ_CUBICA_3U = numeros.leer_numero(TEXTO_RAIZ_CUBICA_3U, '.').valor

# Tolerancia relativa del chequeo de una derivada escrita: 10⁻⁴,
# leída desde texto como toda constante del motor.
TOLERANCIA_CHEQUEO = numeros.leer_numero('1e-4', '.').valor


class Derivada:
    """Resultado de la derivada numérica en un punto: valor (float o None),
    motivo (None, r.FUERA_DEL_DOMINIO o r.DESBORDAMIENTO), el h usado y,
    si hubo motivo, la evaluación que lo causó (para informar el punto
    omitido)."""

    def __init__(self, valor, motivo, h, evaluacion):
        self.valor = valor
        self.motivo = motivo
        self.h = h
        self.evaluacion = evaluacion


def paso(x):
    """h = ∛(3u)·máx(1, |x|)."""
    magnitud = x if x >= 0.0 else -x
    return RAIZ_CUBICA_3U * (magnitud if magnitud > 1.0 else 1.0)


def derivada_centrada(expresion, x, variable='x'):
    """Diferencia centrada de la expresión en x (finito), respecto de la
    variable dada. Devuelve una Derivada; si f no está definida o no es
    finita en x ± h, el valor es None con su motivo (el punto se omite y se
    informa, sin cortar el método)."""
    h = paso(x)
    adelante = x + h
    atras = x - h
    # x ± h tiene que ser finito antes de evaluar.
    if not es_finito(adelante) or not es_finito(atras):
        return Derivada(None, r.DESBORDAMIENTO, h, None)
    f_adelante = expresiones.evaluar(expresion, {variable: adelante})
    if f_adelante.motivo is not None:
        return Derivada(None, f_adelante.motivo, h, f_adelante)
    f_atras = expresiones.evaluar(expresion, {variable: atras})
    if f_atras.motivo is not None:
        return Derivada(None, f_atras.motivo, h, f_atras)
    # (f(x + h) − f(x − h)) / (2h): la resta, el producto por 2 y el cociente.
    valor = (f_adelante.valor - f_atras.valor) / (2.0 * h)
    if not es_finito(valor):
        return Derivada(None, r.DESBORDAMIENTO, h, None)
    return Derivada(valor, None, h, None)


def derivada_no_coincide(escrita, numerica):
    """True si |escrita − numérica| > 10⁻⁴·máx(1, |escrita|), con la
    comparación exacta en fracciones (el umbral decide una advertencia y no
    agrega su propio redondeo)."""
    diferencia = racionales.absoluto(racionales.resta(racionales.de_double(escrita),
                                                      racionales.de_double(numerica)))
    escala = racionales.maximo(racionales.UNO, racionales.absoluto(racionales.de_double(escrita)))
    umbral = racionales.producto(racionales.de_double(TOLERANCIA_CHEQUEO), escala)
    return racionales.comparar(diferencia, umbral) > 0
