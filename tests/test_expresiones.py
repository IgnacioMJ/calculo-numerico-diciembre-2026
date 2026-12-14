# test_expresiones.py — Pruebas del intérprete seguro (motor/expresiones.py).
#
# Qué verifica:
#   - la precedencia de los libros y Python (−2^2 = −4, ^ a la derecha) y la
#     expresión interpretada con paréntesis explícitos;
#   - el anidamiento máximo de 50 contado como la altura de la pila
#     (50 paréntesis, 50 "sin(" y 25 niveles de −(…) valen; uno más no);
#   - los errores de validación con su posición y sugerencia;
#   - el control de dominio y de desborde de cada operación, con los
#     ejemplos (−8)^(1/3), exp(710), 0^0, 9^9^9…;
#   - que el resultado sea el mismo que el de Python con floats (eval solo en
#     la prueba, sobre una expresión equivalente con **), en expresiones al azar.
# Valores esperados: escritos a mano y los de CPython.

import math
import random

import pytest

from motor import expresiones, inexactas
from motor import resultado as r
from motor.ieee754 import bits_de


def analizar(texto, separador=',', variables=('x',)):
    """Analiza y exige que no haya error."""
    expresion, error = expresiones.analizar(texto, separador, variables)
    assert error is None, (texto, error and (error.codigo, error.datos))
    return expresion


def valor(texto, x=0.0, separador=','):
    """Evalúa la expresión en x y exige que no haya motivo."""
    evaluacion = expresiones.evaluar(analizar(texto, separador), {'x': x})
    assert evaluacion.motivo is None, (texto, evaluacion.motivo, evaluacion.problema.datos)
    return evaluacion.valor


def error_de(texto, separador=','):
    """Analiza y exige que haya error; lo devuelve."""
    expresion, error = expresiones.analizar(texto, separador, ('x',))
    assert expresion is None and error is not None, texto
    return error


def motivo_de(texto, x=0.0):
    """Evalúa y devuelve la evaluación (con su motivo)."""
    return expresiones.evaluar(analizar(texto), {'x': x})


# ---------------------------------------------------------------------------
# Precedencia y expresión interpretada
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('texto, esperado', [
    ('-2^2', -4.0),            # −(2²), no (−2)² como en Excel
    ('2^3^2', 512.0),          # 2^(3^2): asocia a la derecha
    ('2**3**2', 512.0),        # ** es lo mismo que ^
    ('-2*3', -6.0),
    ('2^-1', 0.5),
    ('2^-2*3', 0.75),          # (2^(−2))·3, como 2**-2*3 en Python
    ('10-2-3', 5.0),           # la resta asocia a la izquierda
    ('8/4/2', 1.0),
    ('2e3', 2000.0),           # notación científica
    ('2,5e-3*1000', 2.5),      # con coma decimal
    ('e', math.e),             # la constante e suelta
    ('pi', math.pi),
    ('sen(0)+sin(0)', 0.0),    # sen y sin son la misma
    ('raiz(9)+sqrt(16)', 7.0),
    ('abs(-3)', 3.0),
    ('signo(-3)+signo(0)+signo(5)', 0.0),
    ('--3', 3.0),
    ('+3', 3.0),
])
def test_precedencia_y_valores(texto, esperado):
    """Valores con la precedencia de los libros y Python."""
    assert bits_de(valor(texto)) == bits_de(esperado)


@pytest.mark.parametrize('texto, interpretada', [
    ('-2^2', '-(2^2)'),
    ('2+3*x', '2 + (3*x)'),
    ('2^3^2', '2^(3^2)'),
    ('sin(x)^2', 'sin(x)^2'),
    ('(x-1)*(x+1)', '(x - 1)*(x + 1)'),
    ('raiz3(x-0,3)', 'raiz3(x - 0,3)'),
    ('signo(x)*abs(x)^(1/9)', 'signo(x)*(abs(x)^(1/9))'),
])
def test_expresion_interpretada(texto, interpretada):
    """El sitio muestra la expresión con paréntesis explícitos."""
    assert analizar(texto).interpretada == interpretada


def test_raiz3_y_signo():
    """raiz3 es la raíz cúbica real (definida para negativos) y no está
    correctamente redondeada: raiz3(64) da 3,9999999999999996."""
    assert valor('raiz3(64)') == 3.9999999999999996
    assert valor('raiz3(-8)') == -2.0
    assert valor('raiz3(0)') == 0.0
    assert valor('signo(0)') == 0.0 and valor('signo(-0,0)') == 0.0


# ---------------------------------------------------------------------------
# Anidamiento máximo
# ---------------------------------------------------------------------------

def test_anidamiento_parentesis():
    """50 paréntesis anidados valen y 51 no."""
    assert valor('(' * 50 + 'x' + ')' * 50, 2.0) == 2.0
    error = error_de('(' * 51 + 'x' + ')' * 51)
    assert error.codigo == r.EXPRESION_NO_VALIDA
    assert error.datos['causa'] == expresiones.CAUSA_ANIDAMIENTO and error.datos['tope'] == 50


def test_anidamiento_funciones():
    """50 "sin(" anidados valen (cada uno cuenta 1) y 51 no."""
    analizar('sin(' * 50 + 'x' + ')' * 50)
    assert error_de('sin(' * 51 + 'x' + ')' * 51).codigo == r.EXPRESION_NO_VALIDA


def test_anidamiento_signos():
    """−(−(…)) llega a 50 con 25 niveles (signo y paréntesis suman 1 cada uno)."""
    assert valor('-(' * 25 + 'x' + ')' * 25, 3.0) == -3.0     # 25 signos: impar, da −x
    assert error_de('-(' * 26 + 'x' + ')' * 26).codigo == r.EXPRESION_NO_VALIDA


def test_anidamiento_potencias_encadenadas():
    """Cada ^ pendiente suma 1: 50 potencias encadenadas valen y 51 no."""
    analizar('x' + '^x' * 50)
    assert error_de('x' + '^x' * 51).codigo == r.EXPRESION_NO_VALIDA


# ---------------------------------------------------------------------------
# Errores de validación
# ---------------------------------------------------------------------------

def test_multiplicacion_implicita_con_sugerencia():
    """"2x" da "expresión no válida" en la posición 2, con lo escrito antes
    y después para sugerir 2*x (el texto lo arma el catálogo)."""
    error = error_de('2x')
    assert error.codigo == r.EXPRESION_NO_VALIDA and error.datos['posicion'] == 2
    assert error.datos['causa'] == expresiones.CAUSA_FALTA_OPERADOR
    assert (error.datos['antes'], error.datos['despues']) == ('2', 'x')
    error = error_de('2e')                               # 2e sin exponente: es 2 por e
    assert (error.datos['antes'], error.datos['despues']) == ('2', 'e')
    assert error_de('2(x+1)').codigo == r.EXPRESION_NO_VALIDA
    assert error_de('(x)(x)').codigo == r.EXPRESION_NO_VALIDA
    assert error_de('xy').datos['producto'] == ['x', 'y']


@pytest.mark.parametrize('texto, separador', [
    ('max(1;2)', ','), ('1;2', '.'),            # ";" separa argumentos en Excel
    ('1,5*x', '.'),                              # coma con separador punto
    ('1.5*x', ','),                              # punto con separador coma
    ('x+', ','), ('', ','), ('*x', ','), ('(x', ','), ('x)', ','), ('()', ','),
    ('sin x', ','), ('sin', ','), ('Sin(x)', ','), ('y', ','), ('1,2,3', ','),
    ('x +1', ','), ('１', ','),         # espacio duro y dígito de ancho completo
])
def test_expresion_no_valida(texto, separador):
    """Expresiones mal escritas: "expresión no válida"."""
    assert error_de(texto, separador).codigo == r.EXPRESION_NO_VALIDA


def test_sugerencia_de_mayusculas():
    """Un nombre en mayúsculas sugiere el correcto."""
    assert error_de('Sin(x)').datos['sugerido'] == 'sin'
    assert error_de('X+1').datos['sugerido'] == 'x'


def test_literal_no_finito_y_largo():
    """Un literal no finito es "número no válido"; una expresión de más
    de 1000 caracteres es "parámetro fuera de rango"."""
    assert error_de('1e400*x').codigo == r.NUMERO_NO_VALIDO
    assert error_de('x+' * 500 + 'x').codigo == r.FUERA_DE_RANGO
    analizar('x+' * 499 + 'x')                      # 999 caracteres: vale


def test_literal_leido_como_cero_avisa():
    """Un literal distinto de 0 que se lee como 0 deja la advertencia."""
    expresion = analizar('x+1e-400')
    assert [aviso.codigo for aviso in expresion.advertencias] == [r.LEIDO_COMO_CERO]


# ---------------------------------------------------------------------------
# Dominio y desborde
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('texto, x, motivo', [
    ('(-8)^(1/3)', 0.0, r.FUERA_DEL_DOMINIO),     # en CPython sería un complejo
    ('x^0,5', -8.0, r.FUERA_DEL_DOMINIO),
    ('0^(-1)', 0.0, r.FUERA_DEL_DOMINIO),
    ('1/x', 0.0, r.FUERA_DEL_DOMINIO),
    ('1/(x-1)', 1.0, r.FUERA_DEL_DOMINIO),
    ('ln(x)', 0.0, r.FUERA_DEL_DOMINIO),
    ('ln(x)', -1.0, r.FUERA_DEL_DOMINIO),
    ('log10(x)', 0.0, r.FUERA_DEL_DOMINIO),
    ('sqrt(x)', -1.0, r.FUERA_DEL_DOMINIO),
    ('exp(710)', 0.0, r.DESBORDAMIENTO),          # OverflowError en CPython, ValueError en MicroPython
    ('exp(709,8)', 0.0, r.DESBORDAMIENTO),
    ('9^9^9', 0.0, r.DESBORDAMIENTO),             # en float desborda al instante
    ('(1+5,6e33)^18', 0.0, r.DESBORDAMIENTO),
    ('0,5^(-2000)', 0.0, r.DESBORDAMIENTO),
    ('(-2)^1e20', 0.0, r.DESBORDAMIENTO),         # exponente entero: no es dominio, desborda
    ('1e308*10', 0.0, r.DESBORDAMIENTO),
    ('1e308+1e308', 0.0, r.DESBORDAMIENTO),
])
def test_dominio_y_desborde(texto, x, motivo):
    """Cada caso da su motivo; el control previo decide "fuera del dominio"
    y el posterior "desbordamiento", sin depender del tipo de excepción."""
    evaluacion = motivo_de(texto, x)
    assert evaluacion.motivo == motivo and evaluacion.valor is None
    assert evaluacion.problema.codigo == motivo
    assert evaluacion.problema.variante == r.VARIANTE_INTERPRETE
    assert evaluacion.problema.datos['operacion'] != ''


def test_cero_a_la_cero():
    """0^0 = 1 por convención, con la advertencia."""
    evaluacion = motivo_de('x^0', 0.0)
    assert evaluacion.valor == 1.0
    assert [aviso.codigo for aviso in evaluacion.advertencias] == [r.CERO_A_LA_CERO]


def test_base_negativa_con_exponente_entero():
    """(−2)^3 = −8: la base negativa vale con exponente entero."""
    assert valor('(-2)^3') == -8.0
    assert valor('x^2', -3.0) == 9.0


def test_maximo_de_intermedios():
    """M es el mayor |intermedio|: en x·10¹⁰ − 10¹⁰ con
    x = 1, el producto 10¹⁰."""
    evaluacion = motivo_de('x*1e10-1e10', 1.0)
    assert evaluacion.valor == 0.0 and evaluacion.maximo_intermedios == 1e10


def test_contador_de_inexactas():
    """Las operaciones exactas no cuentan; ** y las funciones de math sí."""
    antes = inexactas.contador()
    valor('x+1-2*3/4+sqrt(abs(x))+signo(x)', 2.0)
    assert inexactas.contador() == antes
    valor('x^2', 2.0)
    assert inexactas.contador() == antes + 1
    valor('sin(x)+cos(x)+tan(x)+exp(x)+ln(x)+log10(x)+raiz3(x)', 2.0)
    assert inexactas.contador() == antes + 8


# ---------------------------------------------------------------------------
# Paridad con Python (eval solo en la prueba)
# ---------------------------------------------------------------------------

def expresion_al_azar(g, profundidad):
    """Arma una expresión al azar y su equivalente en Python con floats.
    Devuelve (texto del sitio con coma decimal, texto de Python)."""
    if profundidad == 0 or g.random() < 0.3:
        if g.random() < 0.5:
            return 'x', 'x'
        entero = str(g.randint(1, 9))
        return entero + ',5', entero + '.5'
    eleccion = g.random()
    a, pa = expresion_al_azar(g, profundidad - 1)
    if eleccion < 0.15:
        return '-(' + a + ')', '-(' + pa + ')'
    if eleccion < 0.3:
        nombre = g.choice(['sin', 'cos', 'exp', 'abs'])
        python = {'sin': 'math.sin', 'cos': 'math.cos', 'exp': 'math.exp', 'abs': 'abs'}[nombre]
        return nombre + '(' + a + ')', python + '(' + pa + ')'
    b, pb = expresion_al_azar(g, profundidad - 1)
    operador = g.choice(['+', '-', '*', '/', '^'])
    if operador == '^':
        # La potencia de Python pasa por pot(), que rechaza los complejos.
        return '(' + a + ')^(' + b + ')', 'pot((' + pa + '), (' + pb + '))'
    return '(' + a + ')' + operador + '(' + b + ')', '(' + pa + ')' + operador + '(' + pb + ')'


def pot(a, b):
    """a ** b de Python, pero con ValueError si da un complejo (base negativa
    con exponente no entero): así un abs() posterior no lo vuelve real."""
    resultado = a ** b
    if isinstance(resultado, complex):
        raise ValueError('complejo')
    return resultado


def test_igual_a_python_con_floats():
    """En 3000 expresiones al azar, cuando Python da un float finito sin
    excepción, el intérprete da los mismos bits."""
    g = random.Random(13)
    comparadas = 0
    for _ in range(3000):
        texto, python = expresion_al_azar(g, 4)
        x = g.uniform(-3, 3)
        try:
            esperado = eval(python, {'math': math, 'x': x, 'pot': pot})
        except (ArithmeticError, ValueError, TypeError):
            # TypeError: Python armó un complejo (base negativa con exponente
            # no entero) y después math no lo acepta; esos casos no se comparan.
            continue
        if not isinstance(esperado, float) or not math.isfinite(esperado):
            continue
        evaluacion = expresiones.evaluar(analizar(texto), {'x': x})
        assert evaluacion.motivo is None, (texto, x)
        assert bits_de(evaluacion.valor) == bits_de(esperado), (texto, x)
        comparadas += 1
    assert comparadas > 1500
