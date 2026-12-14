# dif_int.py — Diferenciación e integración numéricas.
#
# Qué hace:
#   - derivación con las fórmulas de 2, 3 y 5 puntos y la de la derivada
#     segunda (diapositiva UNIDAD 6, Diferenciación, pp. 7, 18, 19, 20 y 24),
#     de dos maneras:
#       · por posición: en cada fila de una tabla de paso constante, la
#         fórmula que corresponde a su lugar (inicio, medio o final), como en
#         el TP6 Ej. 2;
#       · en un punto, con h elegido (h puede ser negativo): la fórmula toma
#         los valores en x + j·h, de una expresión o buscándolos en una tabla
#         con la tolerancia del paso, como en el TP6 Ej. 3;
#   - integración con las reglas simples del trapecio, Simpson 1/3 y
#     Simpson 3/8 (diapositiva UNIDAD 6, Integración, pp. 22 y 23) y con el
#     trapecio y Simpson compuestos (p. 29), a partir de una expresión en
#     [a, b] o de una tabla de paso constante; para una tabla de paso
#     desigual, el trapecio por tramos (la regla simple en cada
#     tramo);
#   - el error contra el valor exacto, cuando se da (la derivada exacta como
#     expresión, o la integral exacta como expresión sin variables), y la
#     cota del error de truncamiento cuando se da M;
#   - la validación de las entradas: nada se calcula con datos
#     inválidos, y cada error dice por qué (un Problema con sus datos; el
#     texto lo arma el catálogo de py/ui). Cada Problema lleva en
#     datos['campo'] el parámetro del método que lo causó ('x', 'y', 'h',
#     'n', 'a', 'b', 'x0', 'cota_m', 'expresion', 'exacta' o 'exacto'), para
#     que la página marque su campo; el conector
#     py/ui/unidad_dif_int.py traduce los que en la página se llaman de otra
#     manera.
#
# Decisiones que fijan los bits (verificadas contra las planillas del TP6 en
# tests/test_dif_int.py):
#   - cada fórmula suma sus términos en orden creciente de x, como la
#     diapositiva con h > 0 y como las planillas. Con h < 0 los nodos
#     x + j·h quedan al revés, así que se recorren al revés: el numerador es
#     exactamente el opuesto del de la fórmula regresiva de la planilla y el
#     divisor también, así que el cociente da los mismos bits (TP6 Ej. 2);
#   - las derivadas dividen por d·h (o por h·h en la segunda), como el TP6;
#     multiplicar por el factor que escribe la diapositiva, 1/(12h) o 1/h²
#     (pp. 19, 20 y 24), cambia el último bit;
#   - las reglas simples son factor·[f₀ + c₁f₁ + …], sumado de izquierda a
#     derecha, como la diapositiva y el TP6 Ej. 4; las compuestas siguen la
#     agrupación de la p. 29: f(a) + 2·Σ + 4·Σ + f(b);
#   - nodos de las integrales con una expresión: x₀ = a, xₙ = b (la fórmula
#     compuesta escribe f(a) y f(b)) y los interiores a + i·h; o, en el modo
#     planilla, acumulados (xᵢ₊₁ = xᵢ + h), como el TP6 Ej. 4.
#
# Todo en doble precisión y sin redondear: el redondeo es solo para mostrar
# (numeros.py). Las sumas son bucles de izquierda a derecha
# (numeros.sumar_productos), y las funciones inexactas pasan por el
# intérprete (expresiones.py → inexactas.py).
#
# Los métodos son generadores: entregan (filas hechas, total) por cada fila
# de la tabla y devuelven el Resultado con return.
#
# Material: diapositivas de la UNIDAD 6 (Diferenciación e Integración
# Numérica, 2025) y TP6. Lo que no está en el material (trapecio por tramos
# como regla propia) va rotulado como [aplicación].

from . import datos
from . import expresiones
from . import iterativo
from . import numeros
from . import racionales
from . import resultado as r
from .biseccion import agregar_aviso
from .ieee754 import ErrorDeUso, es_finito
from .problemas import Problema

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# Sello del motor por omisión (py/ui/sello.py vale lo mismo en el
# repositorio; el motor no importa py/ui, así que quien llama pasa el suyo).
SELLO_DESARROLLO = 'desarrollo'

# Fuentes de las fórmulas (la que muestra el sitio).
FUENTE_DERIVACION = 'diapositiva UNIDAD 6, Diferenciación, pp. 7, 18, 19, 20 y 24'
FUENTE_INTEGRACION_SIMPLE = 'diapositiva UNIDAD 6, Integración, pp. 22 y 23'
FUENTE_INTEGRACION_COMPUESTA = 'diapositiva UNIDAD 6, Integración, p. 29'
FUENTE_TRAMOS = '[aplicación] regla del trapecio (p. 22) en cada tramo'

# Nombres de los métodos (campo metodo del Resultado).
METODO_POSICION = 'derivación por posición'
METODO_PUNTO = 'derivación en un punto'
METODO_INTEGRAL = 'integración'

# Variantes de las listas cerradas que usa este módulo (registradas en
# resultado.py).
VARIANTE_COMPLETO = 'derivación e integración'               # cálculo completo
VARIANTE_FUERA_DE_RANGO = 'derivación, integración y cotas'  # parámetro fuera de rango
VARIANTE_DATOS = 'derivación'                                # datos insuficientes
VARIANTE_ORDEN = 'reglas compuestas y derivación'            # abscisas desordenadas
# Desborde de un intermedio de una fórmula (un divisor d·h que desborda o
# da 0, una suma que pasa del mayor double).
VARIANTE_DESBORDAMIENTO = 'intermedios de derivación e integración'

# Resolución de las x: si 8·u·máx|xᵢ| > c·|h|, con u = 2⁻⁵³ y
# c = 10⁻³, las x no distinguen un paso de ese tamaño. Es la misma c de la
# carga de datos (datos.C_RESOLUCION).
C_RESOLUCION = datos.C_RESOLUCION
OCHO_U = racionales.a_double((1, 1 << 50))   # 8·u = 2⁻⁵⁰, exacto
# Parte relativa de la tolerancia del paso y de la búsqueda: 10⁻⁹·|h|.
TOLERANCIA_RELATIVA_PASO = 1e-9

# Tope de n: la tabla de una integral tiene n + 1 filas, y las tablas del
# sitio tienen a lo sumo datos.MAX_FILAS.
MAX_N = datos.MAX_FILAS - 1

# Causas de "parámetro fuera de rango" (dato 'causa' del Problema). El
# catálogo de las unidades (py/ui/catalogo.py, _fuera_de_rango_unidad)
# muestra una causa que no conoce como "Parámetro fuera de rango: <causa>.",
# así que cada causa es una frase que se entiende sola. El campo (dato
# 'campo') es el parámetro del método que hay que corregir: la página pone
# su etiqueta delante del mensaje y lo marca. La página usa el mismo nombre
# o el conector lo traduce.
CAUSA_H_CERO = 'h tiene que ser distinto de 0'                          # datos: campo, h
CAUSA_H_NO_POSITIVO = 'h tiene que ser mayor que 0'                     # datos: campo, h
CAUSA_H_SIN_RESOLUCION = ('el paso es demasiado chico para la magnitud de las x: '
                          'no se distinguen x + h y x')                 # datos: campo, h, maximo, minimo
CAUSA_N_REGLA = ('n no sirve para la regla: el trapecio compuesto pide n ≥ 1; Simpson, n ≥ 2; '
                 'cada regla simple, el n de su fórmula')               # datos: campo, n, regla, minimo o exacto
CAUSA_N_TOPE = 'n pasa del tope de 9999 subintervalos (10.000 filas)'   # datos: campo, n, tope
CAUSA_FILAS_TOPE = 'la tabla pasa del tope de 10.000 filas'             # datos: campo, filas, tope
# a ≥ b: la causa común de las unidades (motor/iterativo.py), que el
# catálogo ya explica ("a tiene que ser menor que b").
CAUSA_A_NO_MENOR_QUE_B = iterativo.CAUSA_INTERVALO                      # datos: campo, campo_otro, a, b
CAUSA_M_NEGATIVA = 'M tiene que ser mayor o igual que 0'                # datos: campo, m
# h, x0, a, b o M infinitos o NaN. La página ya los rechaza al leerlos, pero
# el motor se puede llamar directo: sin este control darían "desbordamiento"
# (o, con h = inf en la derivación por posición, una excepción).
CAUSA_NO_FINITO = 'el valor tiene que ser un número finito'              # datos: campo

# Causas de "paso no constante" (dato 'causa').
CAUSA_PASO_DISTINTO = 'paso distinto de h'              # datos: fila, paso, h, tolerancia
CAUSA_PASO_SIN_RESOLUCION = 'x sin resolución para el paso'   # datos: h, maximo, minimo

# Qué sale de cada fila en la derivación por posición (dato de la tabla).
SENTIDO_PROGRESIVA = 'progresiva'   # h > 0 (diapositiva, p. 7)
SENTIDO_REGRESIVA = 'regresiva'     # h < 0
SENTIDO_CENTRADA = 'centrada'

# Reglas de integración.
REGLA_TRAPECIO = 'trapecio'
REGLA_SIMPSON = 'Simpson 1/3'
REGLA_SIMPSON_38 = 'Simpson 3/8'
REGLA_TRAPECIO_COMPUESTO = 'trapecio compuesto'
REGLA_SIMPSON_COMPUESTO = 'Simpson 1/3 compuesto'
REGLA_TRAPECIO_TRAMOS = 'trapecio por tramos'
REGLAS_SIMPLES = (REGLA_TRAPECIO, REGLA_SIMPSON, REGLA_SIMPSON_38)
REGLAS_COMPUESTAS = (REGLA_TRAPECIO_COMPUESTO, REGLA_SIMPSON_COMPUESTO)

# Cómo se ubican los nodos de una integral con una expresión.
NODOS_DIAPOSITIVA = 'diapositiva'   # x₀ = a, xₙ = b y xᵢ = a + i·h
NODOS_PLANILLA = 'planilla'         # x₀ = a y xᵢ₊₁ = xᵢ + h (acumulados)
MODOS_NODOS = (NODOS_DIAPOSITIVA, NODOS_PLANILLA)

# Columnas de las tablas (como en las planillas; la página puede
# reemplazar x y f por los nombres de las columnas de los datos).
COL_FILA = 'fila'
COL_I = 'i'
# j: cuántos pasos de h hay desde x₀ hasta cada punto de la fórmula (j = −2
# es x₀ − 2h); el encabezado lo dice, para quien lee la tabla.
COL_J = 'j (pasos de h)'
COL_X = 'x'
COL_FX = 'f(x)'
# El punto x₀ + j·h ya calculado, escrito como en los textos de la página.
COL_OBJETIVO = 'x₀ + j·h'
COL_XI = 'xᵢ'
COL_FXI = 'f(xᵢ)'
COL_FORMULA = 'fórmula'
COL_SENTIDO = 'sentido'
COL_APROXIMADA = 'derivada aproximada'
COL_EXACTA = 'derivada exacta'
COL_ERROR_ABSOLUTO = 'error absoluto'
COL_ERROR_RELATIVO = 'error relativo'
COL_COTA = 'cota del error'
COL_COEFICIENTE = 'coeficiente'
COL_TERMINO = 'coeficiente·f(xᵢ)'
COL_ANCHO = 'ancho del tramo'
COL_AREA = 'área del tramo'
COL_ACUMULADA = 'área acumulada'


# ---------------------------------------------------------------------------
# Fórmulas de derivación (diapositiva UNIDAD 6, Diferenciación)
# ---------------------------------------------------------------------------

class Formula:
    """Una fórmula de derivación por diferencias.

    codigo: el nombre de la diapositiva;
    desplazamientos: los j de los nodos x₀ + j·h, en orden creciente;
    coeficientes: el coeficiente de f(x₀ + j·h), alineado con los j (floats
                  enteros, exactos);
    divisor: d de la primera derivada, que se calcula como Σ/(d·h);
    segunda: True en la derivada segunda, que se calcula como Σ/(h·h);
    cota_denominador y cota_potencia: la cota del error de truncamiento es
                  (|h|^potencia / denominador)·M;
    orden_m: qué derivada acota M (|f''|, |f'''|, |f⁽⁴⁾| o |f⁽⁵⁾|);
    centrada: True si los nodos son simétricos (con h y −h da lo mismo);
    pagina: la página de la diapositiva."""

    def __init__(self, codigo, desplazamientos, coeficientes, divisor, segunda,
                 cota_denominador, cota_potencia, orden_m, centrada, pagina):
        self.codigo = codigo
        self.desplazamientos = desplazamientos
        self.coeficientes = coeficientes
        self.divisor = divisor
        self.segunda = segunda
        self.cota_denominador = cota_denominador
        self.cota_potencia = cota_potencia
        self.orden_m = orden_m
        self.centrada = centrada
        self.pagina = pagina


# Códigos de las fórmulas (el nombre de la diapositiva).
FORMULA_2 = 'fórmula de 2 puntos'
FORMULA_3_NO_CENTRADA = 'fórmula no centrada de 3 puntos'
FORMULA_3_CENTRADA = 'fórmula centrada de 3 puntos'
FORMULA_5_NO_CENTRADA = 'fórmula no centrada de 5 puntos'
FORMULA_5_CENTRADA = 'fórmula centrada de 5 puntos'
FORMULA_SEGUNDA = 'fórmula para la derivada segunda'

# Las seis fórmulas, con su error de truncamiento de la diapositiva:
#   2 puntos (p. 7):        [f(x₀+h) − f(x₀)]/h,                     error −h/2·f''(ξ)
#   3 no centrada (p. 18):  [−3f(x₀) + 4f(x₀+h) − f(x₀+2h)]/(2h),    error h²/3·f'''(ξ₀)
#   3 centrada (p. 18):     [f(x₀+h) − f(x₀−h)]/(2h),                error −h²/6·f'''(ξ₁)
#   5 centrada (p. 19):     [f(x₀−2h) − 8f(x₀−h) + 8f(x₀+h) − f(x₀+2h)]/(12h),
#                                                                    error h⁴/30·f⁽⁵⁾(ξ)
#   5 no centrada (p. 20):  [−25f(x₀) + 48f(x₀+h) − 36f(x₀+2h) + 16f(x₀+3h)
#                            − 3f(x₀+4h)]/(12h),                     error h⁴/5·f⁽⁵⁾(ξ)
#   derivada segunda (p. 24): [f(x₀−h) − 2f(x₀) + f(x₀+h)]/h²,       error −h²/12·f⁽⁴⁾(ξ)
# Las no centradas sirven en el extremo derecho con h < 0 (pp. 7, 17 y 20).
FORMULAS = [
    Formula(FORMULA_2, [0, 1], [-1.0, 1.0], 1.0, False, 2.0, 1, 2, False, 7),
    Formula(FORMULA_3_NO_CENTRADA, [0, 1, 2], [-3.0, 4.0, -1.0], 2.0, False, 3.0, 2, 3, False, 18),
    Formula(FORMULA_3_CENTRADA, [-1, 1], [-1.0, 1.0], 2.0, False, 6.0, 2, 3, True, 18),
    Formula(FORMULA_5_NO_CENTRADA, [0, 1, 2, 3, 4], [-25.0, 48.0, -36.0, 16.0, -3.0], 12.0, False,
            5.0, 4, 5, False, 20),
    Formula(FORMULA_5_CENTRADA, [-2, -1, 1, 2], [1.0, -8.0, 8.0, -1.0], 12.0, False, 30.0, 4, 5, True, 19),
    Formula(FORMULA_SEGUNDA, [-1, 0, 1], [1.0, -2.0, 1.0], 1.0, True, 12.0, 2, 4, True, 24),
]

# Cantidades de puntos de la derivación por posición y cuántas filas
# necesita cada una: con 5 puntos, la fila 2 y la anteúltima usan la no
# centrada, que llega 4 filas más allá (TP6 Ej. 2), así que hacen falta 6.
PUNTOS_POSICION = (2, 3, 5)
FILAS_MINIMAS = {2: 2, 3: 3, 5: 6}


def formula(codigo):
    """La Formula con ese código (ErrorDeUso si no existe: la página elige
    de una lista fija)."""
    for f in FORMULAS:
        if f.codigo == codigo:
            return f
    raise ErrorDeUso('fórmula de derivación desconocida')


# ---------------------------------------------------------------------------
# Ayudantes comunes
# ---------------------------------------------------------------------------

def _nuevo(metodo, fuente, version_motor):
    """Resultado vacío del método."""
    return r.Resultado(metodo, fuente, version_motor)


def _fuera_de_rango(causa, extra):
    """Problema "parámetro fuera de rango" (variante de este módulo) con
    la causa y sus datos."""
    datos_problema = {'causa': causa}
    for clave, valor in extra.items():
        datos_problema[clave] = valor
    return Problema(r.ERROR_VALIDACION, r.FUERA_DE_RANGO, VARIANTE_FUERA_DE_RANGO, datos_problema)


def _desborde(extra):
    """Problema "desbordamiento o resultado no numérico" de un intermedio de
    una fórmula (variante pedida para el registro, ver arriba)."""
    return Problema(r.MOTIVO_CORTE, r.DESBORDAMIENTO, VARIANTE_DESBORDAMIENTO, extra)


def _completo():
    """Motivo "cálculo completo" de la derivación y la integración."""
    return Problema(r.MOTIVO_CORTE, r.CALCULO_COMPLETO, VARIANTE_COMPLETO, {})


def _con_error(resultado, problema):
    """Marca el Resultado con un error de validación y lo devuelve."""
    resultado.error_validacion = problema
    return resultado


def _con_corte(resultado, problema):
    """Marca el Resultado con un motivo de corte y lo devuelve."""
    resultado.motivo_corte = problema
    return resultado


def _maximo_absoluto(valores):
    """El mayor |v| de una lista de floats (0,0 si está vacía)."""
    maximo = 0.0
    for v in valores:
        a = abs(v)
        if a > maximo:
            maximo = a
    return maximo


def _sin_resolucion(h, maximo):
    """True si 8·u·máximo > c·|h|, comparado en fracciones:
    las x de magnitud máximo no distinguen un paso de tamaño |h|."""
    izquierda = racionales.producto(racionales.de_double(OCHO_U), racionales.de_double(maximo))
    derecha = racionales.producto(racionales.de_double(C_RESOLUCION),
                                  racionales.absoluto(racionales.de_double(h)))
    return racionales.comparar(izquierda, derecha) > 0


def _minimo_con_resolucion(maximo):
    """El menor |h| que tiene resolución con x de magnitud máximo:
    8·u·máximo/c (para el mensaje; solo se muestra)."""
    return OCHO_U * maximo / C_RESOLUCION


def _tolerancia(h, maximo):
    """Tolerancia del paso como fracción exacta: máx(10⁻⁹·|h|, 8·u·máximo)."""
    relativa = racionales.producto(racionales.de_double(TOLERANCIA_RELATIVA_PASO),
                                   racionales.absoluto(racionales.de_double(h)))
    absoluta = racionales.producto(racionales.de_double(OCHO_U), racionales.de_double(maximo))
    return racionales.maximo(relativa, absoluta)


def _distancia(a, b):
    """|a − b| como fracción exacta (la comparación no agrega redondeo)."""
    return racionales.absoluto(racionales.resta(racionales.de_double(a), racionales.de_double(b)))


def _celdas_vacias(columnas, nombres, campos):
    """"Celdas vacías o no numéricas" si alguna celda es None; si no,
    None. Mismos datos que datos.celdas_vacias: 'cantidad', 'celdas' (las
    primeras datos.MAX_LISTADAS, [fila, columna] desde 1, por filas) y
    'nombres', más 'campo': el de la columna de la primera celda vacía
    (campos va alineado con columnas). No se rellena nada."""
    cantidad = 0
    listadas = []
    for i in range(len(columnas[0])):
        for k in range(len(columnas)):
            if columnas[k][i] is None:
                cantidad += 1
                if len(listadas) < datos.MAX_LISTADAS:
                    listadas.append([i + 1, k + 1])
    if cantidad == 0:
        return None
    return Problema(r.ERROR_VALIDACION, r.CELDAS_VACIAS, '',
                    {'cantidad': cantidad, 'celdas': listadas, 'nombres': nombres,
                     'campo': campos[listadas[0][1] - 1]})


def _revisar_filas(x):
    """Las tablas del sitio tienen a lo sumo datos.MAX_FILAS filas:
    con más, "parámetro fuera de rango" en el campo x; si no, None."""
    if len(x) > datos.MAX_FILAS:
        return _fuera_de_rango(CAUSA_FILAS_TOPE, {'campo': 'x', 'filas': len(x), 'tope': datos.MAX_FILAS})
    return None


def _revisar_forma(x, y):
    """Controla que x e y sean listas del mismo largo (si no, es un error de
    programación de quien llama)."""
    if not isinstance(x, list) or not isinstance(y, list) or len(x) != len(y):
        raise ErrorDeUso('x e y tienen que ser listas del mismo largo')


def _desordenadas(x):
    """"Abscisas que no están en orden estrictamente creciente" con
    las dos filas del primer par que no cumple xᵢ < xᵢ₊₁ (comparación
    exacta); si están en orden, None. No se ordena nada solo."""
    for i in range(len(x) - 1):
        if not x[i] < x[i + 1]:
            return Problema(r.ERROR_VALIDACION, r.ABSCISAS_DESORDENADAS, VARIANTE_ORDEN,
                            {'campo': 'x', 'filas': [i + 1, i + 2]})
    return None


def _paso_no_constante(x, h, metodo):
    """"Paso no constante" si las x de la tabla no avanzan de a h:
      - si 8·u·máx|xᵢ| > c·h, las x no tienen resolución para ese paso
        (causa CAUSA_PASO_SIN_RESOLUCION);
      - si no, el primer i con |xᵢ₊₁ − xᵢ − h| > máx(10⁻⁹·h, 8·u·máx|xᵢ|),
        comparado en fracciones (causa CAUSA_PASO_DISTINTO, con la fila
        de xᵢ₊₁ contada desde 1, el paso xᵢ₊₁ − xᵢ y la tolerancia, que
        solo se muestran).
    metodo (METODO_POSICION o METODO_INTEGRAL) va en los datos: con pasos
    distintos, el sitio ofrece otro método según cuál sea (la derivada en
    un punto desde la tabla, o el trapecio por tramos).
    Devuelve el Problema, o None si el paso es constante. h > 0."""
    maximo = _maximo_absoluto(x)
    if _sin_resolucion(h, maximo):
        return Problema(r.ERROR_VALIDACION, r.PASO_NO_CONSTANTE, '',
                        {'causa': CAUSA_PASO_SIN_RESOLUCION, 'campo': 'x', 'metodo': metodo, 'h': h,
                         'maximo': maximo, 'minimo': _minimo_con_resolucion(maximo)})
    tolerancia = _tolerancia(h, maximo)
    fraccion_h = racionales.de_double(h)
    for i in range(len(x) - 1):
        # xᵢ₊₁ − xᵢ − h en forma exacta: la tolerancia decide sin redondeo propio.
        avance = racionales.resta(racionales.de_double(x[i + 1]), racionales.de_double(x[i]))
        desvio = racionales.absoluto(racionales.resta(avance, fraccion_h))
        if racionales.comparar(desvio, tolerancia) > 0:
            return Problema(r.ERROR_VALIDACION, r.PASO_NO_CONSTANTE, '',
                            {'causa': CAUSA_PASO_DISTINTO, 'campo': 'x', 'metodo': metodo, 'fila': i + 2,
                             'paso': x[i + 1] - x[i], 'h': h,
                             'tolerancia': racionales.a_double(tolerancia)})
    return None


def _con_campo(problema, campo):
    """Copia del Problema con datos['campo'] = campo (el del parámetro que
    lo causó), sin tocar el original."""
    completos = dict(problema.datos)
    completos['campo'] = campo
    return Problema(problema.lista, problema.codigo, problema.variante, completos)


def _evaluar_en(expresion, valor, resultado, campo):
    """Evalúa una expresión de una variable en valor (la primera de las que
    admite: x, o t en una serie). Las advertencias del intérprete (por
    ejemplo, 0^0) se suman una sola vez a las del Resultado. Devuelve
    (valor, None) o (None, Problema del intérprete con el campo de la
    expresión), para cortar con ese motivo."""
    if len(expresion.variables) == 0:
        raise ErrorDeUso('la expresión de f no admite ninguna variable')
    evaluacion = expresiones.evaluar(expresion, {expresion.variables[0]: valor})
    for aviso in evaluacion.advertencias:
        agregar_aviso(resultado, aviso)
    if evaluacion.problema is not None:
        return None, _con_campo(evaluacion.problema, campo)
    return evaluacion.valor, None


def _usa_variables(expresion):
    """True si la notación polaca de la expresión tiene alguna variable."""
    for elemento in expresion.polaca:
        if elemento[0] == 'var':
            return True
    return False


def _potencia_entera(base, exponente):
    """base^exponente con productos (exponente 1, 2 o 4): cada producto
    redondea correctamente, así que da los mismos bits en todo entorno, a
    diferencia de **."""
    if exponente == 1:
        return base
    cuadrado = base * base
    if exponente == 2:
        return cuadrado
    if exponente == 4:
        return cuadrado * cuadrado
    raise ErrorDeUso('exponente de la cota no previsto')


def _cota(formula_usada, h, m):
    """Cota del error de truncamiento (|h|^p / denominador)·M, como las
    planillas ((ABS(h)/2)·M en el TP6 Ej1, ((h^4)/5)·M en el Ej 2)."""
    return (_potencia_entera(abs(h), formula_usada.cota_potencia) / formula_usada.cota_denominador) * m


def _aviso_de_reinicio(y, nombre):
    """El aviso "posible reinicio de un contador" si y, un contador
    acumulado, baja en alguna fila; si no, None. No se corrige nada."""
    columna = datos.Columna(nombre, '')
    for valor in y:
        columna.agregar(valor, None, datos.ORIGEN_MEDIDO)
    return datos.reinicios_de_contador(columna)


def _revisar_m(cota_m):
    """M de la cota: None (sin cota) o un float ≥ 0. Devuelve el Problema
    de "parámetro fuera de rango" si es negativo; si no, None."""
    if cota_m is not None and cota_m < 0.0:
        return _fuera_de_rango(CAUSA_M_NEGATIVA, {'campo': 'cota_m', 'm': cota_m})
    return None


def _revisar_finitos(parametros):
    """Los parámetros escalares (h, x0, a, b, M) tienen que ser finitos.
    parametros es una lista de (campo, valor), con None para el que no se
    usa. Devuelve "parámetro fuera de rango" con el campo del primero que
    es infinito o NaN, o None. El valor no va en los datos: un NaN no es
    igual a sí mismo y no sirve para comparar."""
    for campo, valor in parametros:
        if valor is not None and not es_finito(valor):
            return _fuera_de_rango(CAUSA_NO_FINITO, {'campo': campo})
    return None


def _combinar(formula_usada, h, valores):
    """Aplica la fórmula con paso h (≠ 0) a los valores de f en los nodos
    x₀ + j·h (alineados con formula_usada.desplazamientos).

    Devuelve (coeficientes, valores, suma, divisor, aproximación) con los
    coeficientes y los valores en el orden en que se sumaron (creciente en
    x). Si el divisor da 0 o no es finito, o la aproximación no es finita,
    la aproximación es None (quien llama corta con "desbordamiento")."""
    coeficientes = formula_usada.coeficientes
    if h < 0.0:
        # Con h < 0 los nodos x₀ + j·h van de mayor a menor x: se recorren
        # al revés para sumar en orden creciente de x, como las planillas.
        coeficientes = list(reversed(coeficientes))
        valores = list(reversed(valores))
    # Σ cⱼ·f(x₀ + j·h), de izquierda a derecha (cada producto redondea y
    # después se acumula; los cⱼ son enteros chicos, exactos).
    suma = numeros.sumar_productos(coeficientes, valores)
    if formula_usada.segunda:
        # Derivada segunda: Σ / h² (h·h, un producto).
        divisor = h * h
    else:
        # Primera derivada: Σ / (d·h), con d = 1, 2 o 12 (12·h como "12*$B$3").
        divisor = formula_usada.divisor * h
    if divisor == 0.0 or not es_finito(divisor) or not es_finito(suma):
        return coeficientes, valores, suma, divisor, None
    aproximacion = suma / divisor
    if not es_finito(aproximacion):
        return coeficientes, valores, suma, divisor, None
    return coeficientes, valores, suma, divisor, aproximacion


def _errores(exacta, aproximacion):
    """Error absoluto |exacta − aproximada| y relativo |exacta − aproximada|/|exacta|
    (None si la exacta es 0). Las planillas rotulan "error %" un relativo
    con signo; el valor absoluto da los mismos bits que |(e − a)/e|."""
    absoluto = abs(exacta - aproximacion)
    relativo = None if exacta == 0.0 else absoluto / abs(exacta)
    return absoluto, relativo


# ---------------------------------------------------------------------------
# Derivación por posición (TP6 Ej. 2)
# ---------------------------------------------------------------------------

def _formula_por_posicion(puntos, i, filas):
    """Fórmula y sentido de la fila i (desde 0) de una tabla con 'filas'
    filas: al inicio la progresiva (h > 0), al final la regresiva (la misma
    fórmula con −h) y en el medio la centrada. Devuelve (Formula, signo de
    h, sentido)."""
    if puntos == 2:
        # 2 puntos: progresiva en todas las filas menos la última (TP6 Ej1,
        # C4 y C5), que usa la regresiva (C6).
        if i < filas - 1:
            return formula(FORMULA_2), 1, SENTIDO_PROGRESIVA
        return formula(FORMULA_2), -1, SENTIDO_REGRESIVA
    if puntos == 3:
        if i == 0:
            return formula(FORMULA_3_NO_CENTRADA), 1, SENTIDO_PROGRESIVA
        if i == filas - 1:
            return formula(FORMULA_3_NO_CENTRADA), -1, SENTIDO_REGRESIVA
        return formula(FORMULA_3_CENTRADA), 1, SENTIDO_CENTRADA
    # 5 puntos: las dos primeras filas con la no centrada progresiva, las
    # dos últimas con la regresiva y el resto con la centrada (TP6 Ej. 2).
    if i <= 1:
        return formula(FORMULA_5_NO_CENTRADA), 1, SENTIDO_PROGRESIVA
    if i >= filas - 2:
        return formula(FORMULA_5_NO_CENTRADA), -1, SENTIDO_REGRESIVA
    return formula(FORMULA_5_CENTRADA), 1, SENTIDO_CENTRADA


def derivar_por_posicion(x, y, puntos, h=None, exacta=None, cota_m=None, contador=False,
                         nombre='', version_motor=SELLO_DESARROLLO):
    """Derivada primera en cada fila de una tabla de paso constante, con la
    fórmula de 2, 3 o 5 puntos que corresponde a su posición (como el TP6
    Ej. 2).

    Parámetros:
      x, y: listas de floats del mismo largo (None en una celda vacía), con
            las x en orden estrictamente creciente y paso constante;
      puntos: 2, 3 o 5;
      h: el paso escrito por el usuario (como las planillas, TP6 Ej1 B1 y
         Ej 2 B3), o None para usar (xₙ − x₀)/n. Las fórmulas usan esa h,
         no las diferencias xᵢ₊₁ − xᵢ;
      exacta: Expresion de f'(x) para el error contra el valor exacto, o
              None;
      cota_m: M ≥ 0, cota de la derivada que pide la cota del error
              (|f''|, |f'''| o |f⁽⁵⁾| según la fórmula), o None;
      contador: True si y es un contador acumulado: si baja, se avisa un
                posible reinicio, sin corregir nada;
      nombre: nombre de la columna y (para el aviso del contador);
      version_motor: el sello del motor.

    Errores de validación: celdas vacías o no numéricas, datos
    insuficientes (menos filas que las que pide la fórmula), abscisas
    desordenadas, parámetro fuera de rango (h o M no finitos, h ≤ 0,
    M < 0) y paso no constante. Motivos de corte: cálculo completo, el del intérprete al
    evaluar la derivada exacta, o desbordamiento de un intermedio.

    Es un generador: entrega (filas hechas, total) y devuelve el Resultado.
    Tabla: fila, x, f(x), fórmula, sentido, derivada aproximada y, si se
    pidieron, derivada exacta, error absoluto, error relativo y cota."""
    _revisar_forma(x, y)
    if puntos not in PUNTOS_POSICION:
        raise ErrorDeUso('cantidad de puntos no prevista')
    resultado = _nuevo(METODO_POSICION, FUENTE_DERIVACION, version_motor)
    resultado.parametros = {'puntos': puntos, 'h': h, 'h_escrita': h is not None,
                            'con_exacta': exacta is not None, 'cota_m': cota_m}
    filas = len(x)
    problema = _revisar_filas(x)
    if problema is not None:
        return _con_error(resultado, problema)
    # Celdas vacías: se decide antes de mirar nada más.
    problema = _celdas_vacias([x, y], [COL_X, COL_FX], ['x', 'y'])
    if problema is not None:
        return _con_error(resultado, problema)
    # Cada fórmula necesita su cantidad de filas (2, 3 o 6).
    if filas < FILAS_MINIMAS[puntos]:
        return _con_error(resultado, Problema(r.ERROR_VALIDACION, r.DATOS_INSUFICIENTES, VARIANTE_DATOS,
                                              {'campo': 'x', 'necesarias': FILAS_MINIMAS[puntos],
                                               'cantidad': filas, 'puntos': puntos}))
    problema = _desordenadas(x)
    if problema is not None:
        return _con_error(resultado, problema)
    # h y M, si se dieron, finitos (antes de comparar h con 0).
    problema = _revisar_finitos([('h', h), ('cota_m', cota_m)])
    if problema is not None:
        return _con_error(resultado, problema)
    # El paso: el escrito (> 0) o (xₙ − x₀)/n.
    if h is None:
        h = (x[filas - 1] - x[0]) / (filas - 1)
        resultado.parametros['h'] = h
        # xₙ − x₀ puede desbordar con x enormes de signos opuestos.
        if not es_finito(h):
            return _con_corte(resultado, _desborde({'primero': x[0], 'ultimo': x[filas - 1]}))
    elif not h > 0.0:
        return _con_error(resultado, _fuera_de_rango(CAUSA_H_NO_POSITIVO, {'campo': 'h', 'h': h}))
    problema = _revisar_m(cota_m)
    if problema is not None:
        return _con_error(resultado, problema)
    problema = _paso_no_constante(x, h, METODO_POSICION)
    if problema is not None:
        return _con_error(resultado, problema)
    # Aviso de un contador que baja (posible reinicio): no se corrige.
    if contador:
        aviso = _aviso_de_reinicio(y, nombre)
        if aviso is not None:
            resultado.advertencias.append(aviso)
    # Columnas de la tabla.
    resultado.columnas = [COL_FILA, COL_X, COL_FX, COL_FORMULA, COL_SENTIDO, COL_APROXIMADA]
    if exacta is not None:
        resultado.columnas.extend([COL_EXACTA, COL_ERROR_ABSOLUTO, COL_ERROR_RELATIVO])
    if cota_m is not None:
        resultado.columnas.append(COL_COTA)
    # Qué filas de la tabla usó cada fila (para el gráfico: la pendiente
    # y los puntos que la definen).
    nodos_por_fila = []
    for i in range(filas):
        formula_usada, signo, sentido = _formula_por_posicion(puntos, i, filas)
        h_usada = h if signo > 0 else -h
        # Con h > 0 el nodo x₀ + j·h es la fila i + j; con −h, la fila i − j.
        indices = [i + j * signo for j in formula_usada.desplazamientos]
        valores = [y[k] for k in indices]
        coeficientes, ordenados, suma, divisor, aproximacion = _combinar(formula_usada, h_usada, valores)
        if aproximacion is None:
            return _con_corte(resultado, _desborde({'fila': i + 1, 'suma': suma, 'divisor': divisor}))
        fila = [i + 1, x[i], y[i], formula_usada.codigo, sentido, aproximacion]
        if exacta is not None:
            valor_exacto, problema = _evaluar_en(exacta, x[i], resultado, 'exacta')
            if problema is not None:
                return _con_corte(resultado, problema)
            error_absoluto, error_relativo = _errores(valor_exacto, aproximacion)
            fila.extend([valor_exacto, error_absoluto, error_relativo])
        if cota_m is not None:
            cota = _cota(formula_usada, h_usada, cota_m)
            if not es_finito(cota):
                return _con_corte(resultado, _desborde({'fila': i + 1, 'cota': cota}))
            fila.append(cota)
        resultado.filas.append(fila)
        # Filas usadas, en orden creciente de x (desde 1).
        usados = sorted(indices)
        nodos_por_fila.append([k + 1 for k in usados])
        yield i + 1, filas
    resultado.verificaciones['nodos_por_fila'] = nodos_por_fila
    return _con_corte(resultado, _completo())


# ---------------------------------------------------------------------------
# Derivación en un punto, con h elegido (TP6 Ej. 3)
# ---------------------------------------------------------------------------

def derivar_en_un_punto(codigo_formula, x0, h, x=None, y=None, expresion=None, exacta=None,
                        cota_m=None, contador=False, nombre='', version_motor=SELLO_DESARROLLO):
    """Derivada en x0 con la fórmula elegida y el paso h (≠ 0, puede ser
    negativo: con la de 2 puntos y las no centradas da la regresiva, y en
    las centradas y la segunda h y −h dan lo mismo).

    Los valores de f en x0 + j·h salen de la expresión o de la tabla (x, y),
    exactamente una de las dos:
      - con la expresión, se evalúa en x0 + j·h;
      - con la tabla, cada x0 + j·h se busca con la tolerancia del paso,
        |xᵢ − (x0 + j·h)| ≤ máx(10⁻⁹·|h|, 8·u·máx|xᵢ|), porque 1,3 + 0,1 da
        1,4000000000000001 y no el 1,4 tipeado. La tabla no necesita paso
        constante. Si a algún j no le corresponde ninguna fila, es "datos
        insuficientes" (con los que faltan); si le corresponde más de una,
        "punto ambiguo" (con las filas): el sitio nunca elige por su cuenta.

    x0, h y M tienen que ser finitos ("parámetro fuera de rango").
    Antes de buscar se controla h: es "parámetro fuera de rango" con h = 0 y
    con todo |h| tal que 8·u·máx|xᵢ| > c·|h| (c = 10⁻³; con una expresión,
    máx sobre x0 y los x0 + j·h). Así cada punto encontrado queda a lo sumo
    a c·|h| de x0 + j·h, y nunca se dan a la vez ese error y "datos
    insuficientes".

    exacta: Expresion del valor exacto de la derivada que da la fórmula (f'
    o f''), o None; cota_m: M ≥ 0 o None; contador y nombre, con la tabla:
    si y es un contador acumulado y baja, el aviso de posible reinicio
    (como en derivar_por_posicion).

    Es un generador: entrega (nodos hechos, total) y devuelve el Resultado.
    Tabla, en orden creciente de x: j, x0 + j·h, (fila y xᵢ con tabla),
    f(xᵢ), coeficiente y coeficiente·f(xᵢ). En verificaciones: suma,
    divisor, aproximacion y, si se pidieron, exacta, errores y cota."""
    formula_usada = formula(codigo_formula)
    con_tabla = x is not None or y is not None
    if con_tabla == (expresion is not None):
        raise ErrorDeUso('hace falta la tabla o la expresión, y solo una')
    if con_tabla:
        _revisar_forma(x, y)
    resultado = _nuevo(METODO_PUNTO, FUENTE_DERIVACION, version_motor)
    resultado.parametros = {'formula': formula_usada.codigo, 'x0': x0, 'h': h, 'con_tabla': con_tabla,
                            'con_exacta': exacta is not None, 'cota_m': cota_m}
    if con_tabla:
        problema = _revisar_filas(x)
        if problema is None:
            problema = _celdas_vacias([x, y], [COL_X, COL_FX], ['x', 'y'])
        if problema is not None:
            return _con_error(resultado, problema)
    # x0, h y M finitos: si no, los nodos x0 + j·h no son números.
    problema = _revisar_finitos([('x0', x0), ('h', h), ('cota_m', cota_m)])
    if problema is not None:
        return _con_error(resultado, problema)
    # h = 0 no define ninguna fórmula.
    if h == 0.0:
        return _con_error(resultado, _fuera_de_rango(CAUSA_H_CERO, {'campo': 'h', 'h': h}))
    problema = _revisar_m(cota_m)
    if problema is not None:
        return _con_error(resultado, problema)
    # Los nodos x0 + j·h (primero j·h y después la suma, como dice la columna
    # "x₀ + j·h").
    objetivos = []
    for j in formula_usada.desplazamientos:
        objetivo = x0 + j * h
        if not es_finito(objetivo):
            return _con_corte(resultado, _desborde({'j': j, 'x0': x0, 'h': h}))
        objetivos.append(objetivo)
    # Resolución de h, antes de buscar.
    if con_tabla:
        maximo = _maximo_absoluto(x)
    else:
        maximo = _maximo_absoluto([x0] + objetivos)
    if _sin_resolucion(h, maximo):
        return _con_error(resultado, _fuera_de_rango(CAUSA_H_SIN_RESOLUCION,
                                                     {'campo': 'h', 'h': h, 'maximo': maximo,
                                                      'minimo': _minimo_con_resolucion(maximo)}))
    total = len(objetivos)
    # Valores de f en cada nodo (y la fila de la tabla de cada uno).
    valores = []
    filas_usadas = []
    abscisas = []
    if con_tabla:
        tolerancia = _tolerancia(h, maximo)
        faltan = []
        ambiguos = []
        for k in range(total):
            # Todas las filas dentro de la tolerancia (comparación exacta).
            encontradas = []
            for i in range(len(x)):
                if racionales.comparar(_distancia(x[i], objetivos[k]), tolerancia) <= 0:
                    encontradas.append(i)
            if len(encontradas) == 0:
                faltan.append(objetivos[k])
            elif len(encontradas) > 1:
                ambiguos.append([objetivos[k], [i + 1 for i in encontradas]])
            else:
                filas_usadas.append(encontradas[0])
                abscisas.append(x[encontradas[0]])
                valores.append(y[encontradas[0]])
        # Primero lo ambiguo (hay que corregir los datos) y después lo que falta.
        if len(ambiguos) > 0:
            return _con_error(resultado, Problema(r.ERROR_VALIDACION, r.PUNTO_AMBIGUO, '',
                                                  {'campo': 'x', 'x': ambiguos[0][0], 'filas': ambiguos[0][1],
                                                   'cantidad': len(ambiguos)}))
        if len(faltan) > 0:
            # Los nodos x0 + j·h que la tabla no tiene: se corrige x0 (o h, o la fórmula).
            return _con_error(resultado, Problema(r.ERROR_VALIDACION, r.DATOS_INSUFICIENTES, VARIANTE_DATOS,
                                                  {'campo': 'x0', 'faltan': faltan, 'cantidad': len(faltan)}))
        # Aviso de un contador que baja (posible reinicio): no se corrige.
        if contador:
            aviso = _aviso_de_reinicio(y, nombre)
            if aviso is not None:
                resultado.advertencias.append(aviso)
    else:
        for k in range(total):
            valor, problema = _evaluar_en(expresion, objetivos[k], resultado, 'expresion')
            if problema is not None:
                return _con_corte(resultado, problema)
            abscisas.append(objetivos[k])
            valores.append(valor)
            yield k + 1, total
    coeficientes, ordenados, suma, divisor, aproximacion = _combinar(formula_usada, h, valores)
    if aproximacion is None:
        return _con_corte(resultado, _desborde({'suma': suma, 'divisor': divisor}))
    # Tabla en el orden de la suma (creciente en x).
    orden = list(range(total))
    if h < 0.0:
        orden.reverse()
    if con_tabla:
        resultado.columnas = [COL_J, COL_OBJETIVO, COL_FILA, COL_XI, COL_FXI, COL_COEFICIENTE, COL_TERMINO]
    else:
        resultado.columnas = [COL_J, COL_XI, COL_FXI, COL_COEFICIENTE, COL_TERMINO]
    for posicion in range(total):
        k = orden[posicion]
        coeficiente = coeficientes[posicion]
        termino = coeficiente * ordenados[posicion]
        if con_tabla:
            resultado.filas.append([formula_usada.desplazamientos[k], objetivos[k], filas_usadas[k] + 1,
                                    abscisas[k], ordenados[posicion], coeficiente, termino])
        else:
            resultado.filas.append([formula_usada.desplazamientos[k], abscisas[k], ordenados[posicion],
                                    coeficiente, termino])
        if con_tabla:
            yield posicion + 1, total
    resultado.verificaciones['suma'] = suma
    resultado.verificaciones['divisor'] = divisor
    resultado.verificaciones['aproximacion'] = aproximacion
    if exacta is not None:
        valor_exacto, problema = _evaluar_en(exacta, x0, resultado, 'exacta')
        if problema is not None:
            return _con_corte(resultado, problema)
        error_absoluto, error_relativo = _errores(valor_exacto, aproximacion)
        resultado.verificaciones['exacta'] = valor_exacto
        resultado.verificaciones['error_absoluto'] = error_absoluto
        resultado.verificaciones['error_relativo'] = error_relativo
    if cota_m is not None:
        cota = _cota(formula_usada, h, cota_m)
        if not es_finito(cota):
            return _con_corte(resultado, _desborde({'cota': cota}))
        resultado.verificaciones['cota'] = cota
    return _con_corte(resultado, _completo())


# ---------------------------------------------------------------------------
# Integración: reglas simples y compuestas
# ---------------------------------------------------------------------------

# n de cada regla simple (la cantidad de subintervalos de la fórmula cerrada).
N_SIMPLE = {REGLA_TRAPECIO: 1, REGLA_SIMPSON: 2, REGLA_SIMPSON_38: 3}

# Coeficientes de las reglas simples y el factor (numerador y denominador
# de factor·h): trapecio h/2·[f₀ + f₁], Simpson h/3·[f₀ + 4f₁ + f₂] y 3/8,
# 3h/8·[f₀ + 3f₁ + 3f₂ + f₃] (diapositiva, pp. 22 y 23).
COEFICIENTES_SIMPLES = {
    REGLA_TRAPECIO: [1.0, 1.0],
    REGLA_SIMPSON: [1.0, 4.0, 1.0],
    REGLA_SIMPSON_38: [1.0, 3.0, 3.0, 1.0],
}
FACTOR_SIMPLE = {REGLA_TRAPECIO: (1.0, 2.0), REGLA_SIMPSON: (1.0, 3.0), REGLA_SIMPSON_38: (3.0, 8.0)}


def _factor(numerador, denominador, h):
    """factor·h de la regla: h/2, h/3 o (3·h)/8, en ese orden de
    operaciones, como las planillas ((3*B28)/8 en el TP6 Ej. 4)."""
    if numerador == 1.0:
        return h / denominador
    return (numerador * h) / denominador


def _revisar_n(regla, n, campo):
    """Controla n para la regla. Devuelve el Problema, o None.
    En las simples n es el de la fórmula; en el trapecio compuesto, n ≥ 1;
    en Simpson compuesto, n ≥ 2 y par (si no, "Simpson 1/3 compuesto con
    n impar"); y en todas, n ≤ MAX_N. campo: 'n' con una
    expresión, o 'x' con una tabla (n sale de la cantidad de filas)."""
    if regla in REGLAS_SIMPLES:
        if n != N_SIMPLE[regla]:
            return _fuera_de_rango(CAUSA_N_REGLA, {'campo': campo, 'n': n, 'regla': regla,
                                                   'exacto': N_SIMPLE[regla]})
        return None
    minimo = 1 if regla == REGLA_TRAPECIO_COMPUESTO else 2
    if n < minimo:
        return _fuera_de_rango(CAUSA_N_REGLA, {'campo': campo, 'n': n, 'regla': regla, 'minimo': minimo})
    if n > MAX_N:
        return _fuera_de_rango(CAUSA_N_TOPE, {'campo': campo, 'n': n, 'tope': MAX_N})
    # Simpson compuesto suma hasta n/2: n tiene que ser par.
    if regla == REGLA_SIMPSON_COMPUESTO and n % 2 != 0:
        return Problema(r.ERROR_VALIDACION, r.N_IMPAR, '', {'campo': campo, 'n': n, 'regla': regla})
    return None


def _coeficiente_compuesto(regla, i, n):
    """Coeficiente del nodo i en la regla compuesta (solo para la tabla):
    1 en los extremos; 2 en los interiores del trapecio; en Simpson, 4 en
    los impares y 2 en los pares interiores."""
    if i == 0 or i == n:
        return 1.0
    if regla == REGLA_TRAPECIO_COMPUESTO:
        return 2.0
    return 4.0 if i % 2 == 1 else 2.0


def _aplicar_regla(regla, n, h, fx):
    """Aplica la regla a los valores fx (n + 1, en orden) con paso h.

    Devuelve (corchete, factor, resultado, parciales, coeficientes), donde
    el corchete es la suma entre corchetes de la diapositiva, el resultado
    factor·corchete, parciales una lista de pares [nombre, suma] con las
    sumas intermedias de las compuestas y coeficientes el de cada nodo (para
    la tabla). El resultado es None si algo no es finito."""
    parciales = []
    if regla in REGLAS_SIMPLES:
        coeficientes = COEFICIENTES_SIMPLES[regla]
        # [f₀ + c₁f₁ + … + fₙ], de izquierda a derecha (cada producto
        # redondea y se acumula; los coeficientes son enteros exactos).
        corchete = numeros.sumar_productos(coeficientes, fx)
        numerador, denominador = FACTOR_SIMPLE[regla]
        factor = _factor(numerador, denominador, h)
    elif regla == REGLA_TRAPECIO_COMPUESTO:
        coeficientes = [_coeficiente_compuesto(regla, i, n) for i in range(n + 1)]
        # Σ_{j=1}^{n−1} f(xⱼ), de izquierda a derecha.
        interiores = numeros.sumar([fx[j] for j in range(1, n)])
        parciales.append(['suma_interiores', interiores])
        # [f(a) + 2·Σ + f(b)], en el orden de la p. 29.
        corchete = (fx[0] + 2.0 * interiores) + fx[n]
        factor = h / 2.0
    else:
        coeficientes = [_coeficiente_compuesto(regla, i, n) for i in range(n + 1)]
        mitad = n // 2
        # Σ_{j=1}^{n/2−1} f(x₂ⱼ) (pares interiores) y Σ_{j=1}^{n/2} f(x₂ⱼ₋₁)
        # (impares), cada una de izquierda a derecha.
        pares = numeros.sumar([fx[2 * j] for j in range(1, mitad)])
        impares = numeros.sumar([fx[2 * j - 1] for j in range(1, mitad + 1)])
        parciales.append(['suma_pares', pares])
        parciales.append(['suma_impares', impares])
        # [f(a) + 2·Σ pares + 4·Σ impares + f(b)], en el orden de la p. 29.
        corchete = ((fx[0] + 2.0 * pares) + 4.0 * impares) + fx[n]
        factor = h / 3.0
    for nombre, valor in parciales:
        if not es_finito(valor):
            return corchete, factor, None, parciales, coeficientes
    if not es_finito(corchete) or not es_finito(factor):
        return corchete, factor, None, parciales, coeficientes
    resultado = factor * corchete
    if not es_finito(resultado):
        return corchete, factor, None, parciales, coeficientes
    return corchete, factor, resultado, parciales, coeficientes


def _armar_tramos(regla, n, h, fx, resultado_regla):
    """Área de cada tramo de la regla, para el gráfico que llena el área:
    los trapecios h/2·(fᵢ + fᵢ₊₁) del trapecio compuesto, las parábolas
    h/3·(f₂ⱼ + 4f₂ⱼ₊₁ + f₂ⱼ₊₂) de Simpson compuesto, o la regla simple
    entera (su resultado), con el área acumulada de izquierda a derecha.
    Devuelve una lista de [desde, hasta, área, acumulada] (índices de los
    nodos desde 0), o None si algo no es finito. La suma de las áreas puede
    diferir en el último bit del resultado, que sale de la fórmula de la
    diapositiva (solo se muestra)."""
    # Qué nodos abarca cada tramo.
    if regla in REGLAS_SIMPLES:
        piezas = [(0, n)]
    elif regla == REGLA_TRAPECIO_COMPUESTO:
        piezas = [(i, i + 1) for i in range(n)]
    else:
        piezas = [(2 * j, 2 * j + 2) for j in range(n // 2)]
    tramos = []
    acumulada = 0.0
    for desde, hasta in piezas:
        if regla in REGLAS_SIMPLES:
            area = resultado_regla
        elif regla == REGLA_TRAPECIO_COMPUESTO:
            # Trapecio en [xᵢ, xᵢ₊₁].
            area = (h / 2.0) * (fx[desde] + fx[hasta])
        else:
            # Parábola de Simpson en [x₂ⱼ, x₂ⱼ₊₂].
            area = (h / 3.0) * ((fx[desde] + 4.0 * fx[desde + 1]) + fx[hasta])
        acumulada = acumulada + area
        if not es_finito(area) or not es_finito(acumulada):
            return None
        tramos.append([desde, hasta, area, acumulada])
    return tramos


def _exacto(exacto, resultado):
    """Evalúa la integral exacta, una Expresion sin variables (quien llama la
    analiza con variables=(), así una x escrita es "nombre desconocido").
    Las advertencias del intérprete van al Resultado. Devuelve (valor,
    None) o (None, Problema del intérprete con el campo 'exacto')."""
    if _usa_variables(exacto):
        raise ErrorDeUso('el valor exacto no puede depender de una variable')
    evaluacion = expresiones.evaluar(exacto, {})
    for aviso in evaluacion.advertencias:
        agregar_aviso(resultado, aviso)
    if evaluacion.problema is not None:
        return None, _con_campo(evaluacion.problema, 'exacto')
    return evaluacion.valor, None


def _cerrar_integral(resultado, regla, n, h, xs, fx, exacto_valor):
    """Aplica la regla, arma la tabla y las verificaciones y marca el
    Resultado (común a la expresión y a la tabla)."""
    corchete, factor, valor, parciales, coeficientes = _aplicar_regla(regla, n, h, fx)
    if valor is None:
        return _con_corte(resultado, _desborde({'corchete': corchete, 'factor': factor}))
    resultado.columnas = [COL_I, COL_XI, COL_FXI, COL_COEFICIENTE, COL_TERMINO]
    for i in range(n + 1):
        resultado.filas.append([i, xs[i], fx[i], coeficientes[i], coeficientes[i] * fx[i]])
    tramos = _armar_tramos(regla, n, h, fx, valor)
    if tramos is None:
        return _con_corte(resultado, _desborde({'tramos': True}))
    resultado.verificaciones['h'] = h
    resultado.verificaciones['corchete'] = corchete
    resultado.verificaciones['factor'] = factor
    for clave, parcial in parciales:
        resultado.verificaciones[clave] = parcial
    resultado.verificaciones['resultado'] = valor
    resultado.verificaciones['tramos'] = tramos
    if exacto_valor is not None:
        error_absoluto, error_relativo = _errores(exacto_valor, valor)
        resultado.verificaciones['exacto'] = exacto_valor
        resultado.verificaciones['error_absoluto'] = error_absoluto
        resultado.verificaciones['error_relativo'] = error_relativo
    return _con_corte(resultado, _completo())


def _fuente_regla(regla):
    """Fuente de la fórmula de la regla."""
    if regla in REGLAS_SIMPLES:
        return FUENTE_INTEGRACION_SIMPLE
    if regla in REGLAS_COMPUESTAS:
        return FUENTE_INTEGRACION_COMPUESTA
    return FUENTE_TRAMOS


def integrar_expresion(regla, expresion, a, b, n=None, nodos=NODOS_DIAPOSITIVA, exacto=None,
                       version_motor=SELLO_DESARROLLO):
    """∫ₐᵇ f(x) dx con la regla elegida, evaluando la expresión en los nodos.

    Parámetros:
      regla: una de REGLAS_SIMPLES o REGLAS_COMPUESTAS;
      expresion: Expresion de f, de una variable;
      a, b: extremos (floats finitos, a < b);
      n: cantidad de subintervalos (entero); en las simples, None o el de
         la fórmula (1, 2 o 3);
      nodos: NODOS_DIAPOSITIVA (x₀ = a, xₙ = b, xᵢ = a + i·h) o
             NODOS_PLANILLA (x₀ = a, xᵢ₊₁ = xᵢ + h, como el TP6 Ej. 4);
      exacto: Expresion sin variables con el valor exacto, o None.
    h = (b − a)/n.

    Errores de validación: parámetro fuera de rango (a o b no finitos,
    a ≥ b, n no válido para la regla, n mayor que el tope, h sin
    resolución para las x) y
    Simpson compuesto con n impar. Motivos de corte: cálculo completo, el
    del intérprete al evaluar f o el exacto, o desbordamiento.

    Es un generador: entrega (nodos hechos, total) y devuelve el Resultado.
    Tabla: i, xᵢ, f(xᵢ), coeficiente y coeficiente·f(xᵢ). En
    verificaciones: h, corchete, factor, las sumas parciales de las
    compuestas, resultado, tramos y, si se dio, exacto y errores."""
    if regla not in REGLAS_SIMPLES and regla not in REGLAS_COMPUESTAS:
        raise ErrorDeUso('regla de integración desconocida')
    if nodos not in MODOS_NODOS:
        raise ErrorDeUso('modo de nodos desconocido')
    if n is None and regla in REGLAS_SIMPLES:
        n = N_SIMPLE[regla]
    if not isinstance(n, int) or isinstance(n, bool):
        raise ErrorDeUso('n tiene que ser un entero')
    resultado = _nuevo(METODO_INTEGRAL, _fuente_regla(regla), version_motor)
    resultado.parametros = {'regla': regla, 'a': a, 'b': b, 'n': n, 'nodos': nodos, 'con_tabla': False,
                            'con_exacto': exacto is not None}
    # a y b finitos, y a < b; la comparación es exacta.
    problema = _revisar_finitos([('a', a), ('b', b)])
    if problema is not None:
        return _con_error(resultado, problema)
    if not a < b:
        return _con_error(resultado, _fuera_de_rango(CAUSA_A_NO_MENOR_QUE_B,
                                                     {'campo': 'b', 'campo_otro': 'a', 'a': a, 'b': b}))
    problema = _revisar_n(regla, n, 'n')
    if problema is not None:
        return _con_error(resultado, problema)
    # h = (b − a)/n; b − a puede desbordar con extremos enormes.
    h = (b - a) / n
    if not es_finito(h):
        return _con_corte(resultado, _desborde({'a': a, 'b': b, 'n': n}))
    resultado.parametros['h'] = h
    # Los nodos tienen que distinguirse: 8·u·máx(|a|, |b|) ≤ c·h.
    maximo = _maximo_absoluto([a, b])
    if _sin_resolucion(h, maximo):
        return _con_error(resultado, _fuera_de_rango(CAUSA_H_SIN_RESOLUCION,
                                                     {'campo': 'n', 'h': h, 'maximo': maximo,
                                                      'minimo': _minimo_con_resolucion(maximo)}))
    exacto_valor = None
    if exacto is not None:
        exacto_valor, problema = _exacto(exacto, resultado)
        if problema is not None:
            return _con_corte(resultado, problema)
    # Nodos y valores de f, una fila por nodo.
    xs = []
    fx = []
    total = n + 1
    for i in range(total):
        if nodos == NODOS_PLANILLA:
            # Acumulados: x₀ = a y xᵢ = xᵢ₋₁ + h (TP6 Ej. 4, B17 = B16 + $B$15).
            xi = a if i == 0 else xs[i - 1] + h
        elif i == 0:
            xi = a
        elif i == n:
            # La fórmula compuesta escribe f(b): el último nodo es b.
            xi = b
        else:
            # Interiores: a + i·h (i·h y después la suma).
            xi = a + i * h
        valor, problema = _evaluar_en(expresion, xi, resultado, 'expresion')
        if problema is not None:
            # Las filas evaluadas hasta acá quedan en la tabla.
            resultado.columnas = [COL_I, COL_XI, COL_FXI]
            for k in range(len(xs)):
                resultado.filas.append([k, xs[k], fx[k]])
            return _con_corte(resultado, problema)
        xs.append(xi)
        fx.append(valor)
        yield i + 1, total
    return _cerrar_integral(resultado, regla, n, h, xs, fx, exacto_valor)


def integrar_tabla(regla, x, y, exacto=None, version_motor=SELLO_DESARROLLO):
    """∫ f dx desde x₀ hasta xₙ con la regla elegida, a partir de una tabla
    de paso constante (n = filas − 1, h = (xₙ − x₀)/n; las fórmulas usan esa
    h).

    Parámetros:
      regla: una de REGLAS_SIMPLES o REGLAS_COMPUESTAS (para paso
             desigual, trapecio_por_tramos);
      x, y: listas de floats del mismo largo (None en una celda vacía);
      exacto: Expresion sin variables con el valor exacto, o None.

    Errores de validación: celdas vacías, parámetro fuera de rango (n no
    válido para la regla, n mayor que el tope), Simpson compuesto con n
    impar, abscisas desordenadas y paso no constante (que sugiere el
    trapecio por tramos). Motivos de corte: cálculo completo, el del
    intérprete al evaluar el exacto, o desbordamiento.

    Es un generador: entrega (filas hechas, total) y devuelve el Resultado,
    con la misma tabla y las mismas verificaciones que integrar_expresion."""
    if regla not in REGLAS_SIMPLES and regla not in REGLAS_COMPUESTAS:
        raise ErrorDeUso('regla de integración desconocida')
    _revisar_forma(x, y)
    resultado = _nuevo(METODO_INTEGRAL, _fuente_regla(regla), version_motor)
    n = len(x) - 1
    resultado.parametros = {'regla': regla, 'n': n, 'con_tabla': True, 'con_exacto': exacto is not None}
    problema = _revisar_filas(x)
    if problema is None:
        problema = _celdas_vacias([x, y], [COL_X, COL_FX], ['x', 'y'])
    if problema is not None:
        return _con_error(resultado, problema)
    problema = _revisar_n(regla, n, 'x')
    if problema is not None:
        return _con_error(resultado, problema)
    problema = _desordenadas(x)
    if problema is not None:
        return _con_error(resultado, problema)
    h = (x[n] - x[0]) / n
    resultado.parametros['a'] = x[0]
    resultado.parametros['b'] = x[n]
    resultado.parametros['h'] = h
    # xₙ − x₀ puede desbordar con x enormes de signos opuestos.
    if not es_finito(h):
        return _con_corte(resultado, _desborde({'primero': x[0], 'ultimo': x[n]}))
    problema = _paso_no_constante(x, h, METODO_INTEGRAL)
    if problema is not None:
        return _con_error(resultado, problema)
    exacto_valor = None
    if exacto is not None:
        exacto_valor, problema = _exacto(exacto, resultado)
        if problema is not None:
            return _con_corte(resultado, problema)
    # Una entrega por fila (la tabla ya está leída; el despachador cede).
    total = n + 1
    for i in range(total):
        yield i + 1, total
    return _cerrar_integral(resultado, regla, n, h, x, y, exacto_valor)


def trapecio_por_tramos(x, y, exacto=None, version_motor=SELLO_DESARROLLO):
    """∫ f dx desde x₀ hasta xₙ con la regla del trapecio en cada tramo,
    para una tabla de paso desigual: área de cada tramo
    ((xᵢ₊₁ − xᵢ)/2)·(f(xᵢ) + f(xᵢ₊₁)), como la regla simple con h = xᵢ₊₁ − xᵢ
    (diapositiva, p. 22), y el total sumado de izquierda a derecha.
    [aplicación]: es la regla del material aplicada tramo por tramo.

    Errores de validación: celdas vacías, menos de 2 filas (n no válido
    para la regla) y abscisas desordenadas. Motivos de corte: cálculo
    completo, el del intérprete al evaluar el exacto, o desbordamiento.

    Es un generador: entrega (tramos hechos, total) y devuelve el
    Resultado. Tabla: i, xᵢ, f(xᵢ), ancho del tramo [xᵢ, xᵢ₊₁], área del
    tramo y área acumulada (vacíos en la última fila). En verificaciones:
    resultado, tramos y, si se dio, exacto y errores."""
    _revisar_forma(x, y)
    resultado = _nuevo(METODO_INTEGRAL, FUENTE_TRAMOS, version_motor)
    n = len(x) - 1
    resultado.parametros = {'regla': REGLA_TRAPECIO_TRAMOS, 'n': n, 'con_tabla': True,
                            'con_exacto': exacto is not None}
    problema = _revisar_filas(x)
    if problema is None:
        problema = _celdas_vacias([x, y], [COL_X, COL_FX], ['x', 'y'])
    if problema is not None:
        return _con_error(resultado, problema)
    if n < 1:
        return _con_error(resultado, _fuera_de_rango(CAUSA_N_REGLA, {'campo': 'x', 'n': n,
                                                                     'regla': REGLA_TRAPECIO_TRAMOS,
                                                                     'minimo': 1}))
    problema = _desordenadas(x)
    if problema is not None:
        return _con_error(resultado, problema)
    resultado.parametros['a'] = x[0]
    resultado.parametros['b'] = x[n]
    exacto_valor = None
    if exacto is not None:
        exacto_valor, problema = _exacto(exacto, resultado)
        if problema is not None:
            return _con_corte(resultado, problema)
    resultado.columnas = [COL_I, COL_XI, COL_FXI, COL_ANCHO, COL_AREA, COL_ACUMULADA]
    tramos = []
    acumulada = 0.0
    for i in range(n):
        # Regla del trapecio en [xᵢ, xᵢ₊₁]: (ancho/2)·(fᵢ + fᵢ₊₁).
        ancho = x[i + 1] - x[i]
        area = (ancho / 2.0) * (y[i] + y[i + 1])
        acumulada = acumulada + area
        if not es_finito(ancho) or not es_finito(area) or not es_finito(acumulada):
            return _con_corte(resultado, _desborde({'fila': i + 1}))
        resultado.filas.append([i, x[i], y[i], ancho, area, acumulada])
        tramos.append([i, i + 1, area, acumulada])
        yield i + 1, n
    # La última fila no abre ningún tramo.
    resultado.filas.append([n, x[n], y[n], None, None, None])
    resultado.verificaciones['resultado'] = acumulada
    resultado.verificaciones['tramos'] = tramos
    if exacto_valor is not None:
        error_absoluto, error_relativo = _errores(exacto_valor, acumulada)
        resultado.verificaciones['exacto'] = exacto_valor
        resultado.verificaciones['error_absoluto'] = error_absoluto
        resultado.verificaciones['error_relativo'] = error_relativo
    return _con_corte(resultado, _completo())
