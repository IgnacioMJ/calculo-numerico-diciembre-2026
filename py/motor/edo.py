# edo.py — Ecuaciones diferenciales ordinarias, problema de valor inicial
# (Unidad 6 del material).
#
# Qué hace:
#   - resuelve y' = f(t, y), y(t₀) = y₀ en [t₀, tf] con paso h, con tres
#     métodos: Euler, Euler mejorado (el predictor-corrector con promedio de
#     pendientes que EDO 2026, el TP7 y las planillas llaman "Heun") y
#     Runge-Kutta de cuarto orden. Recibe los valores ya leídos:
#     floats y expresiones analizadas con expresiones.py (f con las
#     variables t e y; la solución exacta, si se conoce, con t). Las lee
#     py/ui/unidad_edo.py con vista.Formulario;
#   - arma la tabla con las columnas de las planillas del usuario (TP7 y
#     "EDO PVI 1 orden.xlsx"): iteración, t, y, las pendientes de
#     cada método, y siguiente y, con la solución exacta, el error real y el
#     error relativo (como fracción, sin multiplicar por 100);
#   - valida los valores antes de calcular (h ≤ 0, intervalo vacío,
#     (tf − t₀)/h no entero comparado en forma exacta, más de 100.000 pasos)
#     y dice por qué no calcula, con el campo del formulario;
#   - arma los dos problemas de Sistemas de la unidad:
#     la temperatura de un servidor cuando falla su propia refrigeración
#     (enfriamiento y calentamiento de Newton) y la propagación de un gusano
#     entre equipos (modelo logístico), con sus valores para decidir. Sus f
#     y soluciones exactas se escriben con los nombres de los parámetros
#     (−k·(y − Tamb) + c·P), que el método evalúa con sus valores
#     (constantes): así ningún número pasa a texto;
#   - busca el primer nodo en que la solución llega a un umbral (la
#     temperatura peligrosa o la cantidad de equipos infectados).
#
# Fórmulas (fuente: diapositivas EDO 2026, pp. 11, 16, 19 y 22; las mismas de
# la UNIDAD 7 con kᵢ = f(…)):
#   Euler:          yᵢ₊₁ = yᵢ + f(tᵢ, yᵢ)·h
#   Euler mejorado: predictor  y⁰ᵢ₊₁ = yᵢ + f(tᵢ, yᵢ)·h
#                   corrector  yᵢ₊₁ = yᵢ + [f(tᵢ, yᵢ) + f(tᵢ + h, y⁰ᵢ₊₁)]/2·h
#   RK4:            yᵢ₊₁ = yᵢ + h/6·(k₁ + 2k₂ + 2k₃ + k₄), con
#                   k₁ = f(tᵢ, yᵢ), k₂ = f(tᵢ + h/2, yᵢ + h/2·k₁),
#                   k₃ = f(tᵢ + h/2, yᵢ + h/2·k₂), k₄ = f(tᵢ + h, yᵢ + h·k₃).
#
# "Heun" tiene dos significados en el material: acá es el
# Euler mejorado de EDO 2026 y del TP7. El "Runge-Kutta – Heun" del apunte
# edo.pdf es otro método (RK2 con w₂ = ¾, el de Ralston) y no está en el
# sitio, como tampoco ABM, los sistemas, el orden superior y los problemas
# de valor de frontera.
#
# Convenciones:
#   - las k son kᵢ = f(…), como EDO 2026 y las planillas (la UNIDAD 7 usa
#     kᵢ = h·f(…); son equivalentes salvo redondeo);
#   - t avanza por defecto como en la diapositiva, tᵢ = t₀ + i·h, con el
#     último nodo igual al tf leído (t₀ + N·h puede no dar el double de tf:
#     0 + 3·0,1 da 0,30000000000000004). El "modo planilla" acumula
#     tᵢ₊₁ = tᵢ + h, como el apunte y las planillas, para compararlas bit a
#     bit. Las etapas se evalúan en tᵢ + c·h (c = ½ o 1) desde el nodo tᵢ;
#   - el orden de las operaciones es el de la diapositiva, que es también el
#     del TP7: h/6·(…) en RK4, (h/2)·k en las etapas.
#     Las sumas van de izquierda a derecha: ((k₁ + 2k₂) + 2k₃) + k₄.
# Nada se redondea durante el cálculo: se redondea solo al mostrar
# (numeros.py). Las funciones inexactas de math pasan por inexactas.py.

from . import expresiones
from . import inexactas
from . import numeros
from . import racionales
from . import resultado as r
from .ieee754 import ErrorDeUso, es_finito
from .problemas import Problema

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# Tope: cantidad de pasos de EDO ≤ 100.000. Con RK4 y la solución
# exacta son 11 columnas: 100.001 filas dan 1.100.011 celdas, debajo del
# tope de 2.000.000 celdas de una tabla de iteraciones.
MAX_PASOS = 100000

# Métodos (el nombre que se muestra deja claro cuál "Heun" es).
EULER = 'Euler'
EULER_MEJORADO = 'Euler mejorado (así en la UNIDAD 7; "Heun" en EDO 2026 y en el TP7)'
RK4 = 'Runge-Kutta de cuarto orden (RK4)'

# De qué parte del material sale cada fórmula.
FUENTE = {
    EULER: ('EDO 2026, pp. 11 y 22; UNIDAD 7, p. 8 y ss.: yᵢ₊₁ = yᵢ + f(xᵢ, yᵢ)·h. '
            'Error de truncamiento local y\'\'(c)·h²/2 (UNIDAD 7, pp. 15 y 16)'),
    EULER_MEJORADO: ('EDO 2026, pp. 16 y 22 (allí "Heun: predictor-corrector"); UNIDAD 7, p. 20 (Euler mejorado; '
                     'RK2 con w₂ = ½, p. 29; error local O(h³), p. 25): '
                     'y⁰ᵢ₊₁ = yᵢ + f(xᵢ, yᵢ)·h; yᵢ₊₁ = yᵢ + [f(xᵢ, yᵢ) + f(xᵢ₊₁, y⁰ᵢ₊₁)]/2·h. '
                     'No es el "Runge-Kutta – Heun" del apunte edo.pdf (RK2 con w₂ = ¾).'),
    RK4: ('EDO 2026, pp. 18 y 19 (error local O(h⁵) y global O(h⁴): UNIDAD 7, p. 36): '
          'yᵢ₊₁ = yᵢ + h/6·(k₁ + 2k₂ + 2k₃ + k₄), '
          'k₁ = f(xᵢ, yᵢ), k₂ = f(xᵢ + h/2, yᵢ + h/2·k₁), '
          'k₃ = f(xᵢ + h/2, yᵢ + h/2·k₂), k₄ = f(xᵢ + h, yᵢ + h·k₃)'),
}

# Cómo avanza t.
MODO_DIAPOSITIVA = 'tᵢ = t₀ + i·h'     # por defecto; el último nodo es el tf leído
MODO_PLANILLA = 'tᵢ₊₁ = tᵢ + h'        # t acumulado, como el apunte y las planillas
MODOS = (MODO_DIAPOSITIVA, MODO_PLANILLA)

# Convención de las k (se muestra en los parámetros).
CONVENCION_K = 'kᵢ = f(…), como EDO 2026 y las planillas (la UNIDAD 7 usa kᵢ = h·f(…))'

# Nombres de las columnas, como en las planillas del usuario.
COL_ITERACION = 'iteración'
COL_T = 't'
COL_Y = 'y'
COL_F = 'f(t,y)'                                   # Euler (TP7, Ej 1)
COL_PREDICTOR = 'y predictor (Euler)'              # Euler mejorado (TP7, Ej 2)
COL_F_PREDICTOR = 'f(t+h, y predictor)'            # Euler mejorado (TP7, Ej 2)
COL_K1 = 'k1'
COL_K2 = 'k2'
COL_K3 = 'k3'
COL_K4 = 'k4'
COL_SIGUIENTE = 'y siguiente'
COL_EXACTA = 'y exacto'
COL_ERROR = 'error real'                           # |y exacto − y|
COL_ERROR_RELATIVO = 'error relativo'              # error real / |y exacto|, como fracción

# Columnas propias de cada método (entre y e y siguiente).
COLUMNAS_METODO = {
    EULER: [COL_F],
    EULER_MEJORADO: [COL_F, COL_PREDICTOR, COL_F_PREDICTOR],
    RK4: [COL_K1, COL_K2, COL_K3, COL_K4],
}

# Variables de las expresiones: f(t, y) y la solución exacta y(t).
VARIABLES_F = ('t', 'y')
VARIABLES_EXACTA = ('t',)

# Causas de "parámetro fuera de rango" (variante EDO). Van en los datos del
# Problema, con el campo del formulario. El catálogo de la base las muestra
# tal cual ("Parámetro fuera de rango: <causa> (<campo>)."), por eso son
# frases.
CAUSA_H_NO_POSITIVO = 'el paso h tiene que ser mayor que 0'                    # datos: h
CAUSA_INTERVALO_VACIO = 'el t final tiene que ser mayor que el t inicial'      # datos: t0, tf
CAUSA_PASO_NO_DIVIDE = ('el paso h tiene que dividir al intervalo: (t final − t inicial)/h '
                        'no da un número entero de pasos')                     # datos: t0, tf, h
CAUSA_DEMASIADOS_PASOS = 'con ese paso son más de 100.000 pasos'               # datos: tope, pasos (piso)
# Las de los modelos (datos: campo, valor y, si hace falta, minimo, maximo o umbral).
CAUSA_NO_POSITIVO = 'tiene que ser mayor que 0'                                # k, N, beta
CAUSA_NEGATIVO = 'no puede ser negativo'                                       # c
CAUSA_CARGA = 'la carga va de 0 a 100 %'                                       # P
CAUSA_INFECTADOS = 'los infectados al empezar tienen que ser más de 0 y menos que M'   # I0
CAUSA_UMBRAL = 'el umbral tiene que estar entre los infectados al empezar y M'        # umbral
CAUSA_YA_EN_EL_UMBRAL = 'el servidor ya está en la temperatura peligrosa o más arriba'  # T0

# Variante de "parámetro fuera de rango" para EDO (registrada en resultado.py).
VARIANTE_EDO = 'EDO'
# Variante de "cálculo completo" (registrada en resultado.py).
VARIANTE_COMPLETO = 'EDO hasta el final del intervalo'
# Variante de "desbordamiento o resultado no numérico" en las cuentas del
# paso (fuera del intérprete). Registrada en resultado.py, con su
# texto en py/ui/catalogo.py (datos: paso y cuenta).
VARIANTE_INTERMEDIOS = 'intermedios de EDO'

# Nombres de las etapas, para decir en cuál falló f (dato 'etapa').
ETAPA_F = 'f(t,y)'
ETAPA_F_PREDICTOR = 'f(t+h, y predictor)'


# ---------------------------------------------------------------------------
# Comparación exacta del paso
# ---------------------------------------------------------------------------

def _fraccion_decimal(x):
    """Fracción exacta del decimal más corto que se lee como el double x
    (numeros.texto_mas_corto), para comparar (tf − t₀)/h en forma
    exacta: así t₀ = 0, tf = 0,3 y h = 0,1 dan 3 pasos,
    aunque en doble 0,3/0,1 dé 2,9999999999999996.

    Es la fracción del número que escribió el usuario: un decimal de hasta
    15 cifras significativas vuelve del double como el mismo decimal (15 es
    la cantidad de cifras que el double siempre conserva). Con más cifras,
    es la del decimal más corto que da el mismo double, que es el que se
    muestra en la tabla. El texto no se muestra: solo se lee acá.
    Si el double es 0 devuelve 0 (también para −0,0)."""
    if x == 0.0:
        return racionales.CERO
    texto = numeros.texto_mas_corto(x)
    largo = len(texto)
    i = 0
    negativo = False
    # Signo (texto_mas_corto solo pone el menos).
    if texto[i] == '-':
        negativo = True
        i += 1
    # Mantisa: cifras con a lo sumo un punto; las cifras después del punto
    # se cuentan como decimales.
    mantisa = 0
    decimales = 0
    vio_punto = False
    while i < largo and texto[i] != 'e':
        c = texto[i]
        if c == '.':
            vio_punto = True
        else:
            mantisa = mantisa * 10 + (ord(c) - 48)
            if vio_punto:
                decimales += 1
        i += 1
    # Exponente opcional: e, signo y cifras (a lo sumo 3, porque x es finito).
    exponente = 0
    if i < largo:
        i += 1
        exponente_negativo = texto[i] == '-'
        if texto[i] == '-' or texto[i] == '+':
            i += 1
        while i < largo:
            exponente = exponente * 10 + (ord(texto[i]) - 48)
            i += 1
        if exponente_negativo:
            exponente = -exponente
    if negativo:
        mantisa = -mantisa
    # mantisa·10^(exponente − decimales), como fracción reducida.
    return racionales.de_decimal(mantisa, exponente - decimales)


def _fuera_de_rango(resultado, causa, datos):
    """Deja en el resultado el error "parámetro fuera de rango" de EDO."""
    datos['causa'] = causa
    resultado.error_validacion = Problema(r.ERROR_VALIDACION, r.FUERA_DE_RANGO, VARIANTE_EDO, datos)


# ---------------------------------------------------------------------------
# Evaluaciones con sus controles
# ---------------------------------------------------------------------------

class _Funcion:
    """Una expresión con los valores con que se evalúa: las constantes
    (los parámetros de un modelo, por ejemplo k y Tamb) y las variables t e
    y, que cambian en cada evaluación (se escriben en el mismo dict, así no
    se arma uno nuevo por etapa)."""

    def __init__(self, expresion, constantes):
        self.expresion = expresion
        self.entorno = {}
        for nombre, valor in constantes.items():
            self.entorno[nombre] = valor


def _agregar_avisos(resultado, evaluacion):
    """Pasa los avisos de una evaluación (por ejemplo, 0^0 tomado como 1) a
    las advertencias del resultado, uno por código."""
    for aviso in evaluacion.advertencias:
        repetido = False
        for ya in resultado.advertencias:
            if ya.codigo == aviso.codigo:
                repetido = True
        if not repetido:
            resultado.advertencias.append(aviso)


def _evaluar_f(resultado, f, t, y, paso, etapa):
    """f(t, y) con los controles del intérprete. Devuelve el valor, o None
    si f no está definida o no da un número finito: entonces deja el motivo
    de corte en el resultado (el Problema del intérprete, con el paso, la
    etapa y el punto agregados a sus datos)."""
    f.entorno['t'] = t
    f.entorno['y'] = y
    evaluacion = expresiones.evaluar(f.expresion, f.entorno)
    _agregar_avisos(resultado, evaluacion)
    if evaluacion.problema is None:
        return evaluacion.valor
    # Se copia el Problema del intérprete con el lugar donde pasó.
    datos = dict(evaluacion.problema.datos)
    datos['paso'] = paso
    datos['etapa'] = etapa
    datos['t'] = t
    datos['y'] = y
    resultado.motivo_corte = Problema(r.MOTIVO_CORTE, evaluacion.problema.codigo,
                                      evaluacion.problema.variante, datos)
    return None


def _control(resultado, valor, paso, cuenta):
    """True si el intermedio del paso es finito. Si no, deja el motivo
    "desbordamiento o resultado no numérico" (intermedios de EDO) con el
    paso y qué cuenta lo dio (por ejemplo, 'y + h/2·k1')."""
    if es_finito(valor):
        return True
    resultado.motivo_corte = Problema(r.MOTIVO_CORTE, r.DESBORDAMIENTO, VARIANTE_INTERMEDIOS,
                                      {'paso': paso, 'cuenta': cuenta})
    return False


def _exacta_en(resultado, exacta, t, nodo):
    """Solución exacta en t, o None si no está definida o no es finita ahí.
    No corta el método (la solución exacta solo sirve para comparar): el
    primer nodo sin valor queda en resultado.verificaciones['exacta_sin_valor']
    con su Problema, y la fila muestra la celda vacía."""
    exacta.entorno['t'] = t
    evaluacion = expresiones.evaluar(exacta.expresion, exacta.entorno)
    if evaluacion.problema is None:
        return evaluacion.valor
    if resultado.verificaciones.get('exacta_sin_valor') is None:
        datos = dict(evaluacion.problema.datos)
        datos['nodo'] = nodo
        datos['t'] = t
        resultado.verificaciones['exacta_sin_valor'] = Problema(
            evaluacion.problema.lista, evaluacion.problema.codigo, evaluacion.problema.variante, datos)
    return None


# ---------------------------------------------------------------------------
# Un paso de cada método
# ---------------------------------------------------------------------------
# Cada función recibe el nodo (t, y) y devuelve (columnas, y siguiente):
# columnas es la lista de los valores propios del método para la tabla (con
# None en lo que no se llegó a calcular) e y siguiente es None si el paso
# cortó (el motivo queda en el resultado).

def _paso_euler(resultado, f, t, y, h, paso):
    """Euler (EDO 2026, p. 11): yᵢ₊₁ = yᵢ + f(tᵢ, yᵢ)·h."""
    columnas = [None]
    k1 = _evaluar_f(resultado, f, t, y, paso, ETAPA_F)
    if k1 is None:
        return columnas, None
    columnas[0] = k1
    # f·h y la suma (el producto es conmutativo en IEEE 754: f·h = h·f).
    siguiente = y + k1 * h
    if not _control(resultado, siguiente, paso, 'y + f(t,y)·h'):
        return columnas, None
    return columnas, siguiente


def _paso_euler_mejorado(resultado, f, t, y, h, paso):
    """Euler mejorado, el "Heun" de EDO 2026 (pp. 16 y 22) y del TP7:
    predictor y⁰ = yᵢ + f(tᵢ, yᵢ)·h; corrector yᵢ₊₁ = yᵢ + h·(k₁ + k₂)/2,
    con k₂ = f(tᵢ + h, y⁰)."""
    columnas = [None, None, None]
    k1 = _evaluar_f(resultado, f, t, y, paso, ETAPA_F)
    if k1 is None:
        return columnas, None
    columnas[0] = k1
    # Predictor: un paso de Euler.
    predictor = y + k1 * h
    if not _control(resultado, predictor, paso, 'y predictor = y + f(t,y)·h'):
        return columnas, None
    columnas[1] = predictor
    # La pendiente al final del intervalo, en tᵢ + h y el predictor.
    t_final = t + h
    if not _control(resultado, t_final, paso, 't + h'):
        return columnas, None
    k2 = _evaluar_f(resultado, f, t_final, predictor, paso, ETAPA_F_PREDICTOR)
    if k2 is None:
        return columnas, None
    columnas[2] = k2
    # Corrector: y + h·(k₁ + k₂)/2, como el Scilab de la diapositiva (p. 22).
    # Da los mismos bits que y + ((k₁ + k₂)/2)·h (la fórmula de la p. 16 y
    # del TP7): dividir por 2 es exacto y el redondeo no cambia al escalar
    # por una potencia de 2 (salvo en la zona subnormal).
    siguiente = y + h * (k1 + k2) / 2.0
    if not _control(resultado, siguiente, paso, 'y + h·(k1 + k2)/2'):
        return columnas, None
    return columnas, siguiente


def _paso_rk4(resultado, f, t, y, h, paso):
    """Runge-Kutta de cuarto orden (EDO 2026, p. 19), con kᵢ = f(…)."""
    columnas = [None, None, None, None]
    # h/2 es exacto (dividir por 2 solo baja el exponente); h/6 no lo es y
    # se calcula una vez, como ($C$1/6) en el TP7.
    mitad = h / 2.0
    sexto = h / 6.0
    # Instantes de las etapas, desde el nodo tᵢ: tᵢ + h/2 y tᵢ + h.
    t_medio = t + mitad
    t_final = t + h
    if not _control(resultado, t_medio, paso, 't + h/2'):
        return columnas, None
    if not _control(resultado, t_final, paso, 't + h'):
        return columnas, None
    # k₁ = f(tᵢ, yᵢ): la pendiente al principio.
    k1 = _evaluar_f(resultado, f, t, y, paso, COL_K1)
    if k1 is None:
        return columnas, None
    columnas[0] = k1
    # k₂ = f(tᵢ + h/2, yᵢ + (h/2)·k₁): la pendiente en el medio, con k₁.
    y2 = y + mitad * k1
    if not _control(resultado, y2, paso, 'y + h/2·k1'):
        return columnas, None
    k2 = _evaluar_f(resultado, f, t_medio, y2, paso, COL_K2)
    if k2 is None:
        return columnas, None
    columnas[1] = k2
    # k₃ = f(tᵢ + h/2, yᵢ + (h/2)·k₂): otra vez en el medio, con k₂.
    y3 = y + mitad * k2
    if not _control(resultado, y3, paso, 'y + h/2·k2'):
        return columnas, None
    k3 = _evaluar_f(resultado, f, t_medio, y3, paso, COL_K3)
    if k3 is None:
        return columnas, None
    columnas[2] = k3
    # k₄ = f(tᵢ + h, yᵢ + h·k₃): la pendiente al final, con k₃.
    y4 = y + h * k3
    if not _control(resultado, y4, paso, 'y + h·k3'):
        return columnas, None
    k4 = _evaluar_f(resultado, f, t_final, y4, paso, COL_K4)
    if k4 is None:
        return columnas, None
    columnas[3] = k4
    # Promedio ponderado de izquierda a derecha: ((k₁ + 2k₂) + 2k₃) + k₄
    # (los productos por 2 son exactos), y después yᵢ + (h/6)·(…).
    ponderado = ((k1 + 2.0 * k2) + 2.0 * k3) + k4
    siguiente = y + sexto * ponderado
    if not _control(resultado, siguiente, paso, 'y + h/6·(k1 + 2k2 + 2k3 + k4)'):
        return columnas, None
    return columnas, siguiente


PASOS = {
    EULER: _paso_euler,
    EULER_MEJORADO: _paso_euler_mejorado,
    RK4: _paso_rk4,
}


# ---------------------------------------------------------------------------
# Métodos (generadores: un (hechos, total) por fila y el resultado con return)
# ---------------------------------------------------------------------------

def euler(f, t0, tf, h, y0, exacta=None, modo=MODO_DIAPOSITIVA, constantes=None, version_motor='desarrollo'):
    """Método de Euler. Parámetros y resultado: los de resolver()."""
    return (yield from resolver(EULER, f, t0, tf, h, y0, exacta, modo, constantes, version_motor))


def euler_mejorado(f, t0, tf, h, y0, exacta=None, modo=MODO_DIAPOSITIVA, constantes=None,
                   version_motor='desarrollo'):
    """Euler mejorado (el "Heun" de EDO 2026 y del TP7). Parámetros y
    resultado: los de resolver()."""
    return (yield from resolver(EULER_MEJORADO, f, t0, tf, h, y0, exacta, modo, constantes, version_motor))


def rk4(f, t0, tf, h, y0, exacta=None, modo=MODO_DIAPOSITIVA, constantes=None, version_motor='desarrollo'):
    """Runge-Kutta de cuarto orden. Parámetros y resultado: los de resolver()."""
    return (yield from resolver(RK4, f, t0, tf, h, y0, exacta, modo, constantes, version_motor))


# Los tres métodos, en el orden en que se muestran.
METODOS = (EULER, EULER_MEJORADO, RK4)


def resolver(metodo, f, t0, tf, h, y0, exacta=None, modo=MODO_DIAPOSITIVA, constantes=None,
             version_motor='desarrollo'):
    """Resuelve y' = f(t, y), y(t₀) = y₀ en [t₀, tf] con paso h.

    Parámetros (valores ya leídos):
      metodo: EULER, EULER_MEJORADO o RK4;
      f: la Expresion de f(t, y) (expresiones.analizar, con t, y y los
         nombres de las constantes);
      t0, tf: el intervalo (t₀ < tf), floats finitos, en las unidades de t;
      h: el paso (> 0, con (tf − t₀)/h entero), en las unidades de t;
      y0: la condición inicial y(t₀), en las unidades de y;
      exacta: la Expresion de la solución exacta y(t) (con t y las
              constantes), o None si no se conoce;
      modo: MODO_DIAPOSITIVA (tᵢ = t₀ + i·h, el último nodo es tf) o
            MODO_PLANILLA (tᵢ₊₁ = tᵢ + h, como las planillas);
      constantes: nombre → float, los parámetros con que se evalúan f y la
                  exacta (los de un modelo), o None;
      version_motor: el sello del motor.

    Es un generador: entrega (filas hechas, filas totales) por cada fila de
    la tabla y devuelve el Resultado con return.

    Errores de validación (no calcula): "parámetro fuera de rango" (EDO)
    con h ≤ 0, t₀ ≥ tf, (tf − t₀)/h no entero o más de MAX_PASOS pasos. El
    campo del formulario ('h' o 'tf') va en los datos del Problema.
    Motivos de corte: "cálculo completo" (EDO hasta el final del intervalo);
    "fuera del dominio" o "desbordamiento o resultado no numérico" en f
    (variante intérprete, con el paso y la etapa) o en las cuentas del paso
    (variante intermedios de EDO). La tabla conserva las filas calculadas.
    Un valor no finito o un método o modo que no existen son errores de
    programación (ErrorDeUso): el formulario no los deja pasar."""
    if metodo not in PASOS:
        raise ErrorDeUso('método de EDO desconocido')
    if modo not in MODOS:
        raise ErrorDeUso('modo de avance de t desconocido')
    for valor in (t0, tf, h, y0):
        if not isinstance(valor, float) or not es_finito(valor):
            raise ErrorDeUso('valor de EDO no finito')
    if constantes is None:
        constantes = {}
    resultado = r.Resultado(metodo, FUENTE[metodo], version_motor)
    funcion_f = _Funcion(f, constantes)
    con_exacta = exacta is not None
    funcion_exacta = _Funcion(exacta, constantes) if con_exacta else None
    valor_a = t0
    valor_b = tf
    valor_h = h
    valor_y0 = y0

    # 1. Rangos: h > 0, t₀ < tf, (tf − t₀)/h entero y a lo sumo MAX_PASOS.
    if valor_h <= 0.0:
        _fuera_de_rango(resultado, CAUSA_H_NO_POSITIVO, {'campo': 'h', 'h': valor_h})
        return resultado
    if valor_a >= valor_b:
        _fuera_de_rango(resultado, CAUSA_INTERVALO_VACIO, {'campo': 'tf', 't0': valor_a, 'tf': valor_b})
        return resultado
    # (tf − t₀)/h con fracciones exactas de los decimales escritos (ver
    # _fraccion_decimal). Como en doble t₀ < tf y h > 0, y el redondeo es
    # monótono, los decimales cumplen lo mismo: el cociente es > 0.
    exacto_a = _fraccion_decimal(valor_a)
    exacto_b = _fraccion_decimal(valor_b)
    exacto_h = _fraccion_decimal(valor_h)
    pasos_exactos = racionales.cociente(racionales.resta(exacto_b, exacto_a), exacto_h)
    # Primero el tope: con un h diminuto, "demasiados pasos" explica más.
    if racionales.comparar(pasos_exactos, racionales.de_entero(MAX_PASOS)) > 0:
        _fuera_de_rango(resultado, CAUSA_DEMASIADOS_PASOS,
                        {'campo': 'h', 'tope': MAX_PASOS, 'pasos': pasos_exactos[0] // pasos_exactos[1]})
        return resultado
    # La fracción está reducida: es entera si su denominador es 1.
    if pasos_exactos[1] != 1:
        _fuera_de_rango(resultado, CAUSA_PASO_NO_DIVIDE,
                        {'campo': 'h', 't0': valor_a, 'tf': valor_b, 'h': valor_h})
        return resultado
    pasos = pasos_exactos[0]

    # 2. Parámetros y columnas de la tabla.
    resultado.parametros = {
        't0': valor_a, 'tf': valor_b, 'h': valor_h, 'y0': valor_y0, 'pasos': pasos, 'modo': modo,
        'convencion_k': CONVENCION_K, 'constantes': dict(constantes),
    }
    propias = COLUMNAS_METODO[metodo]
    resultado.columnas = [COL_ITERACION, COL_T, COL_Y] + propias + [COL_SIGUIENTE]
    if con_exacta:
        resultado.columnas = resultado.columnas + [COL_EXACTA, COL_ERROR, COL_ERROR_RELATIVO]
    resultado.verificaciones['exacta_sin_valor'] = None

    # 3. Los pasos. Cada fila tiene el nodo (tᵢ, yᵢ), las pendientes con que
    # se sale de él y el y siguiente; la última fila (t = tf) tiene solo el
    # nodo: no se calcula nada fuera de [t₀, tf] (las planillas sí lo hacen).
    paso = PASOS[metodo]
    total = pasos + 1
    t = valor_a
    y = valor_y0
    for i in range(total):
        if i < pasos:
            columnas, siguiente = paso(resultado, funcion_f, t, y, valor_h, i)
        else:
            columnas, siguiente = [None] * len(propias), None
        fila = [i, t, y] + columnas + [siguiente]
        if con_exacta:
            fila = fila + _columnas_exacta(resultado, funcion_exacta, t, y, i)
        resultado.filas.append(fila)
        yield len(resultado.filas), total
        # El paso cortó: la tabla queda con las filas calculadas.
        if i < pasos and siguiente is None:
            break
        if i < pasos:
            # El nodo siguiente, según el modo.
            if modo == MODO_PLANILLA:
                t = t + valor_h
            elif i + 1 == pasos:
                # El último nodo es el tf leído (t₀ + N·h puede no dar su double).
                t = valor_b
            else:
                # t₀ + (i + 1)·h: el entero (a lo sumo MAX_PASOS) pasa a double sin redondeo.
                t = valor_a + (i + 1) * valor_h
            if not _control(resultado, t, i, 't siguiente'):
                break
            y = siguiente

    # 4. Motivo y verificaciones.
    if resultado.motivo_corte is None:
        resultado.motivo_corte = Problema(r.MOTIVO_CORTE, r.CALCULO_COMPLETO, VARIANTE_COMPLETO, {})
    _verificaciones(resultado, con_exacta)
    return resultado


def _columnas_exacta(resultado, funcion_exacta, t, y, nodo):
    """[y exacto, error real, error relativo] del nodo (t, y). El error real
    es |y exacto − y|; el relativo, error real/|y exacto| (como fracción,
    sin multiplicar por 100). Sin solución exacta en t,
    las tres celdas quedan vacías; con y exacto = 0, el relativo queda vacío."""
    valor = _exacta_en(resultado, funcion_exacta, t, nodo)
    if valor is None:
        return [None, None, None]
    # La resta y su valor absoluto (exacto).
    error = valor - y
    if not es_finito(error):
        return [valor, None, None]
    if error < 0.0:
        error = -error
    if valor == 0.0:
        return [valor, error, None]
    magnitud = valor if valor > 0.0 else -valor
    return [valor, error, error / magnitud]


def _verificaciones(resultado, con_exacta):
    """Lo que se destaca del resultado: el último nodo y, con solución
    exacta, el error real en el último nodo y el mayor error real."""
    ultima = resultado.filas[-1]
    resultado.verificaciones['t_final'] = ultima[1]
    resultado.verificaciones['y_final'] = ultima[2]
    if not con_exacta:
        return
    columna_error = resultado.columnas.index(COL_ERROR)
    resultado.verificaciones['exacta_final'] = ultima[columna_error - 1]
    resultado.verificaciones['error_final'] = ultima[columna_error]
    maximo = None
    nodo = None
    # Mayor error real entre los nodos que lo tienen (el primero, si empatan).
    for fila in resultado.filas:
        error = fila[columna_error]
        if error is not None and (maximo is None or error > maximo):
            maximo = error
            nodo = fila[0]
    resultado.verificaciones['error_maximo'] = maximo
    resultado.verificaciones['nodo_error_maximo'] = nodo


# ---------------------------------------------------------------------------
# Umbral: ¿cuándo llega la solución a la temperatura peligrosa o a la
# cantidad de equipos infectados?
# ---------------------------------------------------------------------------

class Cruce:
    """Primer nodo en que la solución llega al umbral.

    nodo: el índice i del primer nodo que llega; t_nodo: su t;
    t_interpolado: estimación por interpolación lineal entre ese nodo y el
    anterior (se muestra como estimación; con nodo 0 es t₀)."""

    def __init__(self, nodo, t_nodo, t_interpolado):
        self.nodo = nodo
        self.t_nodo = t_nodo
        self.t_interpolado = t_interpolado


def primer_cruce(resultado, umbral):
    """Primer nodo de la tabla en que y llega al umbral (float): si y₀ está
    debajo, el primero con y ≥ umbral; si está arriba, el primero con
    y ≤ umbral; si y₀ es el umbral, el nodo 0. Devuelve un Cruce, o None si
    no llega dentro de la tabla (o si la tabla está vacía).

    La interpolación lineal entre los nodos i − 1 e i es
    t ≈ tᵢ₋₁ + (umbral − yᵢ₋₁)·(tᵢ − tᵢ₋₁)/(yᵢ − yᵢ₋₁); el divisor no es 0
    porque yᵢ₋₁ no llegaba y yᵢ sí."""
    if len(resultado.filas) == 0:
        return None
    t0 = resultado.filas[0][1]
    y0 = resultado.filas[0][2]
    if y0 == umbral:
        return Cruce(0, t0, t0)
    sube = y0 < umbral
    for i in range(1, len(resultado.filas)):
        t = resultado.filas[i][1]
        y = resultado.filas[i][2]
        llega = y >= umbral if sube else y <= umbral
        if llega:
            t_antes = resultado.filas[i - 1][1]
            y_antes = resultado.filas[i - 1][2]
            # Interpolación lineal: la fracción del tramo y el t estimado.
            fraccion = (umbral - y_antes) / (y - y_antes)
            return Cruce(i, t, t_antes + fraccion * (t - t_antes))
    return None


# ---------------------------------------------------------------------------
# Problemas de Sistemas
# ---------------------------------------------------------------------------

class Modelo:
    """Un problema de Sistemas armado con los valores del formulario.

    f, exacta: las Expresion de f(t, y) y de la solución exacta y(t), con
      los nombres de los parámetros (FORMULA_*), listas para resolver();
    constantes: nombre → float, los valores de esos parámetros;
    y0: la condición inicial (float);
    umbral: el valor de y que dispara la decisión (float);
    valores: los valores para decidir (floats o None), según el problema;
    problema: None, o el error de validación (Problema, con el campo) si
      algún valor está fuera del rango del modelo."""

    def __init__(self):
        self.f = None
        self.exacta = None
        self.constantes = {}
        self.y0 = None
        self.umbral = None
        self.valores = {}
        self.problema = None


def _parametro_fuera(modelo, causa, datos):
    """Deja en el modelo el error "parámetro fuera de rango" de EDO."""
    datos['causa'] = causa
    modelo.problema = Problema(r.ERROR_VALIDACION, r.FUERA_DE_RANGO, VARIANTE_EDO, datos)


def _formula(texto, variables):
    """Una fórmula fija de un modelo, analizada con el intérprete (con punto
    decimal). Si no se puede analizar es un error de programación."""
    expresion, problema = expresiones.analizar(texto, '.', variables)
    if problema is not None:
        raise ErrorDeUso('fórmula de modelo no válida')
    return expresion


def _valores_del_modelo(campos, valores):
    """Los valores del modelo (campo → float) en el orden de los campos. Un
    campo que falta o un valor no finito es un error de programación (el
    formulario ya los leyó)."""
    salida = {}
    for campo in campos:
        valor = valores.get(campo)
        if not isinstance(valor, float) or not es_finito(valor):
            raise ErrorDeUso('falta un valor del modelo')
        salida[campo] = valor
    return salida


# Problema A: campos del formulario, en orden, y las fórmulas con sus nombres.
CAMPOS_SERVIDOR = ('T0', 'Tamb', 'k', 'c', 'P', 'Tpeligro')
FORMULA_SERVIDOR = '-k*(y - Tamb) + c*P'
FORMULA_EXACTA_SERVIDOR = 'Tamb + c*P/k + (T0 - (Tamb + c*P/k))*exp(-k*t)'


# Qué carga deja al servidor sin llegar al apagado térmico (valores['carga_segura']).
CARGA_NINGUNA = 'ninguna'
CARGA_PARCIAL = 'parcial'
CARGA_TODA = 'toda'


def modelo_servidor(valores):
    """Problema A: temperatura de un servidor cuando falla su refrigeración.

    Modelo (enfriamiento y calentamiento de Newton con carga):
        dT/dt = −k·(T − Tamb) + c·P,   T(0) = T0,
    con solución exacta T(t) = Teq + (T0 − Teq)·e^(−k·t), Teq = Tamb + c·P/k.

    valores: campo → float, con los campos de CAMPOS_SERVIDOR:
      T0: temperatura del servidor al fallar su refrigeración (°C);
      Tamb: temperatura del aire de la sala (°C), que queda fija: la sala
        sigue refrigerada, lo que falla son los ventiladores o el circuito
        de líquido del servidor;
      k: coeficiente de enfriamiento sin esa refrigeración (1/min, > 0);
      c: calentamiento por punto de carga (°C/min por %, ≥ 0);
      P: carga de CPU (%, de 0 a 100);
      Tpeligro: temperatura peligrosa (°C, mayor que T0).

    Devuelve un Modelo con t en minutos y y = T. Sus valores:
      'equilibrio': Teq, la temperatura a la que tiende (°C);
      'cruce_exacto': el minuto en que la solución exacta llega a
        Tpeligro, ln((Teq − T0)/(Teq − Tpeligro))/k, o None si Teq ≤ Tpeligro
        (con esa carga no llega nunca);
      'carga_limite': la carga con la que Teq = Tpeligro,
        k·(Tpeligro − Tamb)/c (%), o None si c = 0. Puede quedar fuera de
        [0, 100] %: es la cuenta, no una carga posible, y no se muestra;
      'carga_segura': qué carga deja el equilibrio en Tpeligro o menos:
        CARGA_NINGUNA si ni con 0 % queda por debajo (Tamb ≥ Tpeligro),
        CARGA_PARCIAL si hasta 'carga_maxima' (entre 0 y 100 %, sin
        incluirlos), CARGA_TODA si aun con 100 % (o si c = 0 y Tamb <
        Tpeligro);
      'carga_maxima': la carga límite cuando 'carga_segura' es
        CARGA_PARCIAL; None en los otros casos.
    Los logaritmos son solo para mostrar (contador aparte de inexactas.py)."""
    modelo = Modelo()
    v = _valores_del_modelo(CAMPOS_SERVIDOR, valores)
    # Rangos del modelo: k > 0, c ≥ 0, P en [0, 100] y T0 < Tpeligro.
    if v['k'] <= 0.0:
        _parametro_fuera(modelo, CAUSA_NO_POSITIVO, {'campo': 'k', 'valor': v['k']})
        return modelo
    if v['c'] < 0.0:
        _parametro_fuera(modelo, CAUSA_NEGATIVO, {'campo': 'c', 'valor': v['c'], 'minimo': 0.0})
        return modelo
    if v['P'] < 0.0 or v['P'] > 100.0:
        _parametro_fuera(modelo, CAUSA_CARGA, {'campo': 'P', 'valor': v['P'], 'minimo': 0.0, 'maximo': 100.0})
        return modelo
    if v['T0'] >= v['Tpeligro']:
        _parametro_fuera(modelo, CAUSA_YA_EN_EL_UMBRAL,
                         {'campo': 'T0', 'valor': v['T0'], 'umbral': v['Tpeligro']})
        return modelo
    # f y la solución exacta con los nombres de los parámetros; sus valores
    # van en las constantes. Teq se escribe en la exacta como Tamb + c*P/k.
    modelo.f = _formula(FORMULA_SERVIDOR, ('t', 'y', 'k', 'Tamb', 'c', 'P'))
    modelo.exacta = _formula(FORMULA_EXACTA_SERVIDOR, ('t', 'k', 'Tamb', 'c', 'P', 'T0'))
    modelo.constantes = {'T0': v['T0'], 'Tamb': v['Tamb'], 'k': v['k'], 'c': v['c'], 'P': v['P']}
    modelo.y0 = v['T0']
    modelo.umbral = v['Tpeligro']
    # Valores para decidir. Teq = Tamb + (c·P)/k, en el mismo orden que la exacta.
    teq = v['Tamb'] + v['c'] * v['P'] / v['k']
    modelo.valores['equilibrio'] = teq
    modelo.valores['cruce_exacto'] = None
    if teq > v['Tpeligro']:
        # T(t*) = Tpeligro ⇔ e^(−k·t*) = (Tpeligro − Teq)/(T0 − Teq) ⇔
        # t* = ln((Teq − T0)/(Teq − Tpeligro))/k; los dos factores son
        # positivos porque Teq > Tpeligro > T0.
        cociente = (teq - v['T0']) / (teq - v['Tpeligro'])
        modelo.valores['cruce_exacto'] = inexactas.logaritmo(cociente, True) / v['k']
    # Teq(P) = Tamb + c·P/k crece con P (c ≥ 0) y vale Tamb con P = 0.
    limite = None
    if v['c'] > 0.0:
        # Teq = Tpeligro ⇔ P = k·(Tpeligro − Tamb)/c.
        limite = v['k'] * (v['Tpeligro'] - v['Tamb']) / v['c']
    modelo.valores['carga_limite'] = limite
    modelo.valores['carga_maxima'] = None
    if v['Tamb'] >= v['Tpeligro']:
        # Ni sin carga el equilibrio (Tamb) queda por debajo de Tpeligro.
        modelo.valores['carga_segura'] = CARGA_NINGUNA
    elif limite is None or limite >= 100.0:
        # Con c = 0 la carga no calienta; con límite ≥ 100 %, aguanta a plena carga.
        modelo.valores['carga_segura'] = CARGA_TODA
    else:
        # Tamb < Tpeligro y c > 0: el límite es positivo y menor que 100 %.
        modelo.valores['carga_segura'] = CARGA_PARCIAL
        modelo.valores['carga_maxima'] = limite
    return modelo


# Problema B: campos del formulario, en orden, y las fórmulas con sus nombres.
CAMPOS_GUSANO = ('N', 'I0', 'beta', 'umbral')
FORMULA_GUSANO = 'beta*y*(1 - y/N)'
FORMULA_EXACTA_GUSANO = 'N/(1 + (N/I0 - 1)*exp(-beta*t))'


def modelo_gusano(valores):
    """Problema B: propagación de un gusano entre los equipos de una red.

    Modelo logístico (extensión: no está en el material):
        dI/dt = β·I·(1 − I/N),   I(0) = I0,
    con solución exacta I(t) = N/(1 + (N/I0 − 1)·e^(−β·t)).

    valores: campo → float, con los campos de CAMPOS_GUSANO:
      N: equipos vulnerables de la red (> 0);
      I0: equipos infectados al detectarlo (0 < I0 < N);
      beta: tasa de contagio (1/h, > 0);
      umbral: equipos infectados que disparan la decisión (I0 < umbral < N).

    Devuelve un Modelo con t en horas y y = I. Sus valores:
      'cruce_exacto': la hora en que la solución exacta llega al umbral,
        ln((N/I0 − 1)·umbral/(N − umbral))/β;
      'hora_inflexion': la hora en que I = N/2, ln(N/I0 − 1)/β (ahí el
        contagio es el más rápido); con I0 ≥ N/2 da ≤ 0: el pico ya pasó
        al detectarlo (o es justo entonces);
      'tasa_maxima': β·N/4, los equipos por hora en esa hora.
    Los logaritmos son solo para mostrar (contador aparte de inexactas.py)."""
    modelo = Modelo()
    v = _valores_del_modelo(CAMPOS_GUSANO, valores)
    # Rangos del modelo: N > 0, 0 < I0 < N, β > 0 e I0 < umbral < N.
    if v['N'] <= 0.0:
        _parametro_fuera(modelo, CAUSA_NO_POSITIVO, {'campo': 'N', 'valor': v['N']})
        return modelo
    if v['I0'] <= 0.0 or v['I0'] >= v['N']:
        _parametro_fuera(modelo, CAUSA_INFECTADOS,
                         {'campo': 'I0', 'valor': v['I0'], 'minimo': 0.0, 'maximo': v['N']})
        return modelo
    if v['beta'] <= 0.0:
        _parametro_fuera(modelo, CAUSA_NO_POSITIVO, {'campo': 'beta', 'valor': v['beta']})
        return modelo
    if v['umbral'] <= v['I0'] or v['umbral'] >= v['N']:
        _parametro_fuera(modelo, CAUSA_UMBRAL,
                         {'campo': 'umbral', 'valor': v['umbral'], 'minimo': v['I0'], 'maximo': v['N']})
        return modelo
    # f y la solución exacta con los nombres de los parámetros.
    modelo.f = _formula(FORMULA_GUSANO, ('t', 'y', 'beta', 'N'))
    modelo.exacta = _formula(FORMULA_EXACTA_GUSANO, ('t', 'N', 'I0', 'beta'))
    modelo.constantes = {'N': v['N'], 'I0': v['I0'], 'beta': v['beta']}
    modelo.y0 = v['I0']
    modelo.umbral = v['umbral']
    # Valores para decidir. A = N/I0 − 1 > 0 porque I0 < N.
    a = v['N'] / v['I0'] - 1.0
    # I(t) = u ⇔ e^(−β·t) = (N − u)/(u·A) ⇔ t = ln(A·u/(N − u))/β.
    modelo.valores['cruce_exacto'] = inexactas.logaritmo(a * v['umbral'] / (v['N'] - v['umbral']), True) / v['beta']
    # I(t) = N/2 ⇔ e^(−β·t) = 1/A ⇔ t = ln(A)/β.
    modelo.valores['hora_inflexion'] = inexactas.logaritmo(a, True) / v['beta']
    # dI/dt es máxima en I = N/2: β·(N/2)·(1/2) = β·N/4.
    modelo.valores['tasa_maxima'] = v['beta'] * v['N'] / 4.0
    return modelo


def evaluar_exacta(exacta, constantes, t):
    """La solución exacta (Expresion) en t con las constantes del modelo,
    para dibujarla: el valor, o None si no está definida o no es finita ahí."""
    entorno = {'t': t}
    for nombre, valor in constantes.items():
        entorno[nombre] = valor
    evaluacion = expresiones.evaluar(exacta, entorno)
    return evaluacion.valor if evaluacion.problema is None else None
