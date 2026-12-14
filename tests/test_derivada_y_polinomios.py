# test_derivada_y_polinomios.py — Pruebas de motor/derivada_num.py y
# motor/polinomios.py.
#
# Qué verifica:
#   - la derivada centrada con h = ∛(3u)·máx(1, |x|) contra derivadas
#     analíticas, los puntos donde f no está definida (se omiten con su
#     motivo) y la regla del chequeo 10⁻⁴·máx(1, |valor|);
#   - que la constante ∛(3u) escrita como texto sea la que da CPython;
#   - la forma anidada (valor y derivada) contra Fraction, y la forma fijada
#     del problema B en r = 0, donde el resultado es exacto.
# Valores esperados: derivadas analíticas, CPython y Fraction.

import decimal
import math
from fractions import Fraction

from motor import derivada_num, expresiones, polinomios
from motor import resultado as r


def analizar(texto):
    """Analiza con coma decimal y la variable x."""
    expresion, error = expresiones.analizar(texto, ',', ('x',))
    assert error is None
    return expresion


def test_constante_raiz_cubica_3u():
    """∛(3u) leída del texto tiene el patrón fijo 0x1.d12ed0af1a284p-18, y
    ese es el double más cercano al valor exacto de (3·2⁻⁵³)^(1.0/3.0), con
    el exponente double, calculado con decimal a 80 cifras (no con el ** de
    la plataforma, que podría diferir en otro entorno). El double más cercano
    a la raíz cúbica exacta está 5 ulp más abajo, como dice el comentario de
    derivada_num.py."""
    constante = derivada_num.RAIZ_CUBICA_3U
    assert constante == float.fromhex('0x1.d12ed0af1a284p-18')
    contexto = decimal.Context(prec=80)
    base = contexto.multiply(decimal.Decimal(3), contexto.power(decimal.Decimal(2), -53))
    # Valor exacto del exponente double 1.0/3.0 (un poco menos que 1/3).
    tercio = Fraction(1.0 / 3.0)
    exponente = contexto.divide(decimal.Decimal(tercio.numerator), decimal.Decimal(tercio.denominator))
    potencia = contexto.power(base, exponente)
    raiz = contexto.power(base, contexto.divide(decimal.Decimal(1), decimal.Decimal(3)))
    ulp = decimal.Decimal(math.ulp(constante))
    # La constante está a menos de media ulp de la potencia: es la más cercana.
    assert abs(potencia - decimal.Decimal(constante)) < ulp / 2
    # El double más cercano a la raíz cúbica exacta está 5 ulp más abajo.
    cercano_a_la_raiz = float(raiz)
    assert (decimal.Decimal(constante) - decimal.Decimal(cercano_a_la_raiz)) / ulp == 5
    assert abs(raiz - decimal.Decimal(cercano_a_la_raiz)) < ulp / 2


def test_paso():
    """h = ∛(3u)·máx(1, |x|)."""
    assert derivada_num.paso(0.5) == derivada_num.RAIZ_CUBICA_3U
    assert derivada_num.paso(-100.0) == derivada_num.RAIZ_CUBICA_3U * 100.0


def test_derivada_contra_analitica():
    """x³ en 2 da 12; sin en 1 da cos(1); exp en 0 da 1 (con error de la
    centrada, del orden de h² y del redondeo: se pide 10⁻⁸ relativo)."""
    casos = [('x^3', 2.0, 12.0), ('sin(x)', 1.0, math.cos(1.0)), ('exp(x)', 0.0, 1.0),
             ('ln(x)', 3.0, 1.0 / 3.0)]
    for texto, x, esperado in casos:
        d = derivada_num.derivada_centrada(analizar(texto), x)
        assert d.motivo is None
        assert abs(d.valor - esperado) <= 1e-8 * max(1.0, abs(esperado)), texto


def test_punto_no_definido_se_omite():
    """√x en 0: x − h < 0 cae fuera del dominio; se informa el motivo."""
    d = derivada_num.derivada_centrada(analizar('sqrt(x)'), 0.0)
    assert d.valor is None and d.motivo == r.FUERA_DEL_DOMINIO


def test_chequeo_de_la_derivada_escrita():
    """Difiere si |escrita − numérica| > 10⁻⁴·máx(1, |escrita|)."""
    assert not derivada_num.derivada_no_coincide(12.0, 12.0005)     # 5·10⁻⁴ ≤ 1,2·10⁻³
    assert derivada_num.derivada_no_coincide(12.0, 12.002)          # 2·10⁻³ > 1,2·10⁻³
    assert derivada_num.derivada_no_coincide(0.5, 0.50011)          # 1,1·10⁻⁴ > 10⁻⁴
    assert not derivada_num.derivada_no_coincide(0.5, 0.50009)


def test_horner_contra_fraction():
    """Valor y derivada de x³ − 2x − 5 en 2 (−1 y 10) y, en general, el
    valor de la forma anidada contra el valor exacto redondeado paso a paso
    (Fraction, haciendo las mismas operaciones en el mismo orden)."""
    assert polinomios.horner([1.0, 0.0, -2.0, -5.0], 2.0) == -1.0
    assert polinomios.horner_con_derivada([1.0, 0.0, -2.0, -5.0], 2.0) == (-1.0, 10.0)
    coeficientes = [0.3, -1.7, 2.2, 0.1, -4.5]
    t = 1.37
    p = Fraction(coeficientes[0])
    for c in coeficientes[1:]:
        # Cada paso redondea al double (float de Fraction redondea correctamente).
        p = Fraction(float(Fraction(float(p * Fraction(t))) + Fraction(c)))
    assert polinomios.horner(coeficientes, t) == float(p)


def test_disco_forma_fijada_en_cero():
    """Problema B con D₀ = 100, a = 5, C = 1000 en r = 0: f = D₀ + 18a − C
    = −810 y f' = 18·D₀ + a·(17·18/2) = 2565, exactos."""
    f, df = polinomios.disco(0.0, 100.0, 5.0, 1000.0)
    assert f == -810.0 and df == 2565.0


def test_disco_igual_a_la_recurrencia():
    """f(r) con la forma fijada se acerca al valor exacto de la suma
    D₀·q¹⁸ + a·Σ q^k − C (Fraction) dentro de 10⁻¹² relativo."""
    for tasa in [0.01, 0.05, -0.3, 0.2]:
        q = Fraction(1.0 + tasa)
        exacto = 100 * q ** 18 + 5 * sum(q ** k for k in range(18)) - 1000
        f, _ = polinomios.disco(tasa, 100.0, 5.0, 1000.0)
        assert abs(Fraction(f) - exacto) <= Fraction(1, 10 ** 12) * max(1, abs(exacto))
