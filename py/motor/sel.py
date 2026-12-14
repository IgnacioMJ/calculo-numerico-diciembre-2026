# sel.py — Sistemas de ecuaciones lineales: eliminación gaussiana con pivoteo
# parcial, Jacobi, Gauss-Seidel y SOR, y la red de servidores de la Unidad 3.
#
# Qué hace:
#   - lee una matriz A y un vector b escritos por el usuario, con la gramática
#     estricta de numeros.py, y dice en qué celda está el error;
#   - resuelve Ax = b con eliminación gaussiana con pivoteo parcial y
#     sustitución hacia atrás, dejando en la tabla cada operación de fila;
#   - resuelve Ax = b con Jacobi, Gauss-Seidel y SOR, con la tabla de las
#     planillas (Iteración, X1…Xn, Error, Observación), corte por
#     ‖x⁽ᵏ⁾ − x⁽ᵏ⁻¹⁾‖∞ frente al EMA con "<" o "≤", máximo de iteraciones y
#     el aviso de matriz no estrictamente diagonal dominante;
#   - arma el sistema (I − Pᵀ)x = e de la red de servidores (problema A)
#     con la validación previa: probabilidades no negativas, sumas exactas
#     desde el texto decimal, salida de cada nodo y chequeo estructural (que
#     desde cada nodo se llegue a una salida);
#   - calcula la utilización de cada nodo frente a su capacidad, que es la
#     decisión que se toma con el resultado.
#
# Todos los métodos son generadores: entregan
# (hechos, total) por cada etapa o barrido y devuelven un Resultado
# (motor/resultado.py) con return. Ninguno calcula con datos inválidos: si
# algo no se puede usar, el Resultado trae error_validacion y la tabla vacía.
#
# Fuentes de las fórmulas:
#   - "SEL - Métodos Directos" (diapositivas del curso): eliminación
#     gaussiana, Eᵢ − mᵢₖ·Eₖ → Eᵢ, y pivoteo parcial (p. 14: el pivote de la
#     columna k es el de mayor |aᵢₖ| con k ≤ i ≤ n, y se intercambia Eᵢ ↔ Eₖ);
#   - "SEL - Métodos Iterativos": Jacobi (p. 11), Gauss-Seidel (p. 15), SOR
#     (p. 25), matriz estrictamente diagonal dominante (p. 18 y teorema de la
#     p. 19) y vector residual r = b − A·x* (p. 20);
#   - orden de las sumas: el de las planillas del usuario y de los scripts de
#     Scilab del curso: la suma de los otros términos se
#     acumula de izquierda a derecha y se resta una sola vez; en SOR, ω/aᵢᵢ
#     se calcula primero, como lo agrupa la fórmula "a los fines del
#     cálculo" de Métodos Iterativos (p. 25): (1 − ω)xᵢ⁽ᵏ⁻¹⁾ + (ω/aᵢᵢ)[bᵢ − …];
#   - red de servidores: problema A (xᵢ = eᵢ + Σⱼ pⱼᵢ·xⱼ).

import math

from . import iterativo as it
from . import numeros
from . import racionales
from . import resultado as r
from .ieee754 import ErrorDeUso
from .problemas import Problema

# ---------------------------------------------------------------------------
# Topes y valores por defecto
# ---------------------------------------------------------------------------

# Sistemas generales de hasta 50 × 50.
MAX_N = 50
# Máximo de iteraciones admitido (de 1 a 100.000) y el valor por defecto: los
# comunes de las cinco unidades (motor/iterativo.py). Los
# scripts de Scilab no tienen tope.
MAX_ITERACIONES = it.MAX_ITERACIONES
MAXIMO_POR_DEFECTO = it.MAXIMO_POR_DEFECTO
# Celdas de una tabla de iteraciones (filas × columnas), controlado antes de
# calcular para que ningún cálculo cuelgue la página.
MAX_CELDAS = 2000000

# Comparaciones del criterio de corte (las de motor/iterativo.py): las
# planillas usan "<" y los scripts de Scilab, `while (er > ema)`, cortan con
# "≤".
MENOR = it.MENOR
MENOR_O_IGUAL = it.MENOR_O_IGUAL
COMPARACIONES = it.COMPARACIONES

# Rótulos de la columna Observación: los comunes del sitio (las planillas
# dicen SIGUE o FIN; herramientas/extraer_referencias.py los lleva a SIGO y
# FIN).
SIGO = it.SIGO
FIN = it.FIN

# ---------------------------------------------------------------------------
# Nombres de los métodos, fuentes y columnas
# ---------------------------------------------------------------------------

METODO_GAUSS = 'eliminación gaussiana con pivoteo parcial'
METODO_JACOBI = 'Jacobi'
METODO_GAUSS_SEIDEL = 'Gauss-Seidel'
METODO_SOR = 'SOR'

FUENTE_GAUSS = 'SEL - Métodos Directos: eliminación gaussiana y pivoteo parcial (p. 14)'
FUENTE_JACOBI = 'SEL - Métodos Iterativos: método de Jacobi (p. 11)'
FUENTE_GAUSS_SEIDEL = 'SEL - Métodos Iterativos: método de Gauss-Seidel (p. 15)'
FUENTE_SOR = 'SEL - Métodos Iterativos: método SOR (p. 25)'

# Columnas de los iterativos: Iteración, X1…Xn (las componentes de x⁽ᵏ⁾),
# Error y Observación, una fila por iteración k. "Error" con mayúscula,
# como en las otras cuatro unidades del sitio.
COL_ITERACION = 'Iteración'
COL_ERROR = 'Error'
COL_OBSERVACION = 'Observación'

# Columnas de la eliminación gaussiana: una fila por operación de Métodos
# Directos (Eᵢ − mᵢₖ·Eₖ → Eᵢ, p. 9, y Eᵢ ↔ Eₖ, p. 14): la etapa, qué
# operación, la fila que cambia, la fila pivote, el multiplicador, la fila
# de [A|b] que queda y, en la sustitución hacia atrás, el valor.
COL_ETAPA = 'Etapa'
COL_OPERACION = 'Operación'
COL_FILA = 'Fila'
COL_FILA_PIVOTE = 'Fila pivote'
COL_MULTIPLICADOR = 'Multiplicador'
COL_B = 'b'
COL_VALOR = 'Valor'

# Operaciones de la tabla de Gauss (códigos; el texto lo arma la página).
OP_INICIAL = 'matriz inicial'          # etapa 0: la fila de [A|b] tal como se escribió
OP_INTERCAMBIO = 'intercambio'         # Eₖ ↔ Eₚ (dos filas, una por cada ecuación movida)
OP_ELIMINACION = 'eliminación'         # Eᵢ − mᵢₖ·Eₖ → Eᵢ
OP_SUSTITUCION = 'sustitución'         # xᵢ = (bᵢ − Σⱼ₍ⱼ₎ᵢ₎ aᵢⱼxⱼ)/aᵢᵢ

# Variantes de las listas cerradas que usa este módulo (las de resultado.py).
VARIANTE_SEL = 'SEL'
VARIANTE_DIRECTOS = 'métodos directos de SEL'
VARIANTE_INTERMEDIOS = 'intermedios de SEL'
VARIANTE_DIAGONAL = 'aᵢᵢ = 0'

# ---------------------------------------------------------------------------
# Parámetros y causas de "parámetro fuera de rango", "red inválida" y
# "pivote nulo" (van en los datos del Problema; el texto lo arma el catálogo)
# ---------------------------------------------------------------------------

PARAM_SISTEMA = 'sistema'                       # la matriz A y el vector b
PARAM_MAXIMO = 'máximo de iteraciones'
PARAM_OMEGA = 'ω'
PARAM_X0 = 'x⁽⁰⁾'
PARAM_LLEGADAS = 'llegadas externas'
PARAM_CAPACIDADES = 'capacidades'

# Causas propias de SEL. El catálogo las muestra tal cual, como explicación
# de "parámetro fuera de rango" (ui/catalogo.py, _fuera_de_rango_unidad), así
# que cada una es una frase que se lee sola. Las del EMA y el máximo de
# iteraciones son las comunes de motor/iterativo.py.
CAUSA_TAMANO = 'el sistema tiene que tener de 1 a 50 ecuaciones'                        # n = 0 o n > MAX_N
CAUSA_NO_CUADRADA = 'la matriz tiene que ser cuadrada: un coeficiente por incógnita en cada fila'
CAUSA_LARGO = 'tiene que haber un valor por ecuación'          # b, x⁽⁰⁾, e o las capacidades no tienen n valores
CAUSA_NO_FINITO = 'hay un valor que no es finito'               # inf o NaN (con fila y columna)
CAUSA_NO_POSITIVO = 'cada capacidad tiene que ser mayor que 0'
CAUSA_NEGATIVO = 'las llegadas externas no pueden ser negativas'
CAUSA_OMEGA = 'ω tiene que estar entre 0 y 2, sin incluirlos'   # ω fuera de (0, 2)
CAUSA_CELDAS = 'la tabla tendría demasiadas celdas para la página'   # (máximo + 1)·(n + 3) > MAX_CELDAS

CAUSA_PROBABILIDAD_NEGATIVA = 'probabilidad negativa'
CAUSA_PROBABILIDAD_CHICA = 'probabilidad leída como 0 o subnormal'
CAUSA_SUMA_MAYOR_QUE_1 = 'suma de la fila mayor que 1'
CAUSA_SALIDA_CHICA = 'salida positiva demasiado chica'
CAUSA_SIN_SALIDA = 'nodos que no llegan a ninguna salida'

CAUSA_SINGULAR = 'matriz singular'                                  # primera columna nula (datos sin operar)
CAUSA_SINGULAR_PRECISION = 'matriz singular a la precisión de trabajo'  # columna nula después de operar

# Campos del formulario (datos['campo'] de cada problema, para que la página
# marque el campo). Los del EMA y el máximo ('ema' y
# 'maximo') los pone motor/iterativo.py; CAMPO_MAXIMO es el mismo nombre,
# para el tope de celdas de la tabla.
CAMPO_A = 'A'
CAMPO_B = 'b'
CAMPO_MAXIMO = 'maximo'
CAMPO_X0 = 'x0'
CAMPO_OMEGA = 'omega'
CAMPO_CAPACIDADES = 'capacidades'
CAMPO_P = 'P'
CAMPO_E = 'e'

# ---------------------------------------------------------------------------
# Constantes numéricas, leídas desde texto como toda constante del motor
# ---------------------------------------------------------------------------

# Salida mínima de un nodo de la red: una salida positiva menor que
# 10⁻¹² se rechaza, porque al armar la matriz en doble el redondeo podría
# anularla o volverla dudosa. Es una fracción exacta (1, 10¹²).
SALIDA_MINIMA = racionales.de_decimal(1, -12)

# Unidad de redondeo del doble, u = 2⁻⁵³, exacta: la escala del aviso de
# pivote chico (|pivote| ≤ n·u·sᵢ) y del redondeo del residuo.
U_DOBLE = racionales.a_double((1, 1 << 53))

# Umbral de utilización de la decisión: por encima
# del 80 % de su capacidad, un nodo se considera cerca del límite.
UMBRAL_UTILIZACION = numeros.leer_numero('0.8', '.').valor

# Estados de un nodo según su utilización u = carga/capacidad.
ESTADO_HOLGADO = 'holgado'                 # u ≤ 0,8
ESTADO_AL_LIMITE = 'cerca del límite'      # 0,8 < u < 1
ESTADO_SATURADO = 'saturado'               # u ≥ 1


# ---------------------------------------------------------------------------
# Utilidades comunes
# ---------------------------------------------------------------------------

def nombres_de_variables(n):
    """Rótulos X1…Xn de las columnas, como en las planillas del usuario."""
    return ['X' + numeros.entero_a_texto(j + 1) for j in range(n)]


def _fuera_de_rango(parametro, causa, extra):
    """Problema "parámetro fuera de rango" de SEL, con el parámetro
    (PARAM_*), la causa (CAUSA_*) y los datos extra de la causa."""
    datos = {'parametro': parametro, 'causa': causa}
    for clave, valor in extra.items():
        datos[clave] = valor
    return Problema(r.ERROR_VALIDACION, r.FUERA_DE_RANGO, VARIANTE_SEL, datos)


def _red_invalida(causa, extra):
    """Problema "red con probabilidades inválidas…", con la causa y sus
    datos (fila y columna desde 1, o la lista de nodos)."""
    datos = {'causa': causa}
    for clave, valor in extra.items():
        datos[clave] = valor
    return Problema(r.ERROR_VALIDACION, r.RED_INVALIDA, '', datos)


def _desborde(datos):
    """"Desbordamiento o resultado no numérico" en los intermedios de SEL:
    un producto, una suma, un cociente o un valor nuevo no finito."""
    return Problema(r.MOTIVO_CORTE, r.DESBORDAMIENTO, VARIANTE_INTERMEDIOS, datos)


def _resultado_con_error(metodo, fuente, version, parametros, problema):
    """Resultado de un método que no calcula: trae el error de validación,
    los parámetros recibidos y la tabla vacía."""
    resultado = r.Resultado(metodo, fuente, version)
    resultado.parametros = parametros
    resultado.error_validacion = problema
    return resultado


def validar_sistema(a, b, campo_a=None, campo_b=None):
    """Revisa que A sea cuadrada de n × n con 1 ≤ n ≤ MAX_N, que b tenga n
    valores y que todos sean finitos.

    Parámetros: a, lista de n filas de floats; b, lista de n floats;
    campo_a y campo_b, los nombres que se informan con el error (A y b por
    defecto; P y e en la red de servidores).
    Devuelve: None si el sistema se puede usar, o el Problema "parámetro
    fuera de rango" (variante SEL) con la causa y la ubicación.
    """
    campo_a = CAMPO_A if campo_a is None else campo_a
    campo_b = CAMPO_B if campo_b is None else campo_b
    n = len(a)
    # Tamaño: al menos una ecuación y a lo sumo MAX_N.
    if n < 1 or n > MAX_N:
        return _fuera_de_rango(PARAM_SISTEMA, CAUSA_TAMANO, {'campo': campo_a, 'n': n, 'tope': MAX_N})
    # Cada fila tiene que tener n coeficientes.
    for i in range(n):
        if len(a[i]) != n:
            return _fuera_de_rango(PARAM_SISTEMA, CAUSA_NO_CUADRADA,
                                   {'campo': campo_a, 'fila': i + 1, 'columnas': len(a[i]), 'n': n})
    # b tiene que tener un valor por ecuación.
    if len(b) != n:
        return _fuera_de_rango(PARAM_SISTEMA, CAUSA_LARGO, {'campo': campo_b, 'largo': len(b), 'n': n})
    # Todos los valores finitos (los que vienen de leer_numero ya lo son).
    for i in range(n):
        for j in range(n):
            if not math.isfinite(a[i][j]):
                return _fuera_de_rango(PARAM_SISTEMA, CAUSA_NO_FINITO,
                                       {'campo': campo_a, 'fila': i + 1, 'columna': j + 1})
        if not math.isfinite(b[i]):
            return _fuera_de_rango(PARAM_SISTEMA, CAUSA_NO_FINITO, {'campo': campo_b, 'fila': i + 1})
    return None


def filas_no_dominantes(a):
    """Filas (desde 1) donde no se cumple |aᵢᵢ| > Σⱼ≠ᵢ |aᵢⱼ| (diapositiva de
    Métodos Iterativos, p. 18), evaluado en doble con la suma de izquierda a
    derecha. Lista vacía: la matriz es estrictamente diagonal
    dominante por filas y, por el teorema de la p. 19, Jacobi y Gauss-Seidel
    convergen con cualquier x⁽⁰⁾."""
    n = len(a)
    fallan = []
    for i in range(n):
        # Suma de |aᵢⱼ| fuera de la diagonal, en el orden de las columnas.
        fuera = 0.0
        for j in range(n):
            if j != i:
                fuera = fuera + math.fabs(a[i][j])
        # Desigualdad estricta: con igualdad la fila no es dominante.
        if not math.fabs(a[i][i]) > fuera:
            fallan.append(i + 1)
    return fallan


def residuo(a, b, x):
    """Vector residual r = b − A·x (diapositiva de Métodos Iterativos, p. 20)
    y su norma infinito.

    Cada rᵢ = bᵢ − Σⱼ aᵢⱼxⱼ, con la suma de izquierda a derecha y restada
    una sola vez. Devuelve (r, ‖r‖∞); si algún rᵢ no es
    finito (un x enorme), devuelve (None, None): no hay residuo que mostrar.
    """
    n = len(a)
    r_vector = []
    norma = 0.0
    for i in range(n):
        # Σⱼ aᵢⱼxⱼ acumulada desde 0,0 (numeros.sumar_productos).
        suma = numeros.sumar_productos(a[i], x)
        ri = b[i] - suma
        if not math.isfinite(ri):
            return None, None
        r_vector.append(ri)
        # La norma infinito es el mayor |rᵢ|.
        if math.fabs(ri) > norma:
            norma = math.fabs(ri)
    return r_vector, norma


def _aviso_del_residuo(a, b, x, norma_r, ema, iteracion):
    """La advertencia "error estimado mayor que el EMA" de un iterativo que
    convergió en la iteración dada con x, o None.

    Como r = b − A·x = A·(x* − x), ‖r‖∞ ≤ ‖A‖∞·‖x − x*‖∞: el error real es
    por lo menos ‖r‖∞/‖A‖∞. Si esa cota supera al EMA, el corte por la
    diferencia entre iteraciones se cumplió sin que x esté cerca de la
    solución (por ejemplo, SOR con ω casi 0, que avanza muy poco en cada
    iteración). Antes de comparar, al residuo calculado se le descuenta lo
    que le puede sumar el redondeo, 2·(n + 1)·u·máxᵢ(|bᵢ| + Σⱼ |aᵢⱼ|·|xⱼ|):
    así el aviso no salta por un residuo que es solo redondeo, y cuando
    salta el error es seguro mayor que el EMA.
    datos: iteracion, cota (‖r‖∞/‖A‖∞), norma_residuo y ema.
    """
    if norma_r is None:
        return None
    n = len(a)
    norma_a = 0.0       # ‖A‖∞ = máxᵢ Σⱼ |aᵢⱼ|
    escala = 0.0        # máxᵢ (|bᵢ| + Σⱼ |aᵢⱼ|·|xⱼ|), la escala del redondeo de r
    for i in range(n):
        # Las dos sumas de la fila i, de izquierda a derecha.
        fila = 0.0
        absoluta = math.fabs(b[i])
        for j in range(n):
            fila = fila + math.fabs(a[i][j])
            absoluta = absoluta + math.fabs(a[i][j]) * math.fabs(x[j])
        if fila > norma_a:
            norma_a = fila
        if absoluta > escala:
            escala = absoluta
    # Lo que el redondeo puede sumarle a cada rᵢ calculado (γ₍ₙ₊₁₎ ≤ 2·(n + 1)·u).
    redondeo = 2.0 * (n + 1) * U_DOBLE * escala
    # Aviso solo si aun sin ese redondeo ‖r‖∞ > ‖A‖∞·EMA. Con un desborde
    # (norma o escala infinita) la comparación da falso y no se avisa.
    if not norma_r - redondeo > norma_a * ema:
        return None
    return Problema(r.ADVERTENCIA, r.ERROR_MAYOR_QUE_EMA, '',
                    {'iteracion': iteracion, 'cota': norma_r / norma_a, 'norma_residuo': norma_r, 'ema': ema})


def _verificaciones(a, b, x):
    """Verificaciones a posteriori comunes: la solución calculada, el
    residuo r = b − A·x̂ y ‖r‖∞."""
    r_vector, norma = residuo(a, b, x)
    return {'solucion': list(x), 'residuo': r_vector, 'norma_residuo': norma}


# ---------------------------------------------------------------------------
# Lectura de textos
# ---------------------------------------------------------------------------

class Lectura:
    """Lo leído de una tabla de textos: los valores (lista de listas o
    lista), las entradas para el Resultado (texto, separador y valor de cada
    celda), los avisos de la lectura y el primer error (o None)."""

    def __init__(self, valores, entradas, avisos, problema):
        self.valores = valores
        self.entradas = entradas
        self.avisos = avisos
        self.problema = problema


def _leer_celda(texto, separador, campo, fila, columna, entradas, avisos):
    """Lee una celda con numeros.leer_numero. Agrega su entrada y sus avisos;
    si no es válida, devuelve el Problema de la lectura con el campo, la fila
    y la columna (desde 1; columna None en un vector). Devuelve (valor,
    problema)."""
    lectura = numeros.leer_numero(texto, separador)
    # Avisos de la lectura (bordes quitados, leído como 0 o subnormal).
    for aviso in lectura.avisos:
        aviso.datos['campo'] = campo
        aviso.datos['fila'] = fila
        if columna is not None:
            aviso.datos['columna'] = columna
        avisos.append(aviso)
    if lectura.problema is not None:
        # El Problema de numeros.py (número no válido o largo) con su ubicación.
        lectura.problema.datos['campo'] = campo
        lectura.problema.datos['fila'] = fila
        if columna is not None:
            lectura.problema.datos['columna'] = columna
        return None, lectura.problema
    entradas.append({'campo': campo, 'fila': fila, 'columna': columna,
                     'texto': texto, 'separador': separador, 'valor': lectura.valor})
    return lectura.valor, None


def leer_matriz(textos, separador, campo=CAMPO_A):
    """Lee una matriz escrita como lista de filas de textos.

    Parámetros: textos, lista de filas (listas de str); separador, ',' o '.';
    campo, el nombre que se informa con el error (A o P).
    Devuelve: una Lectura con la lista de filas de floats, o el primer error
    ("número no válido" o "parámetro fuera de rango" por largo) con su fila y
    su columna. No controla que sea cuadrada: eso lo hace validar_sistema.
    """
    valores = []
    entradas = []
    avisos = []
    for i in range(len(textos)):
        fila = []
        for j in range(len(textos[i])):
            valor, problema = _leer_celda(textos[i][j], separador, campo, i + 1, j + 1, entradas, avisos)
            if problema is not None:
                return Lectura(None, entradas, avisos, problema)
            fila.append(valor)
        valores.append(fila)
    return Lectura(valores, entradas, avisos, None)


def leer_vector(textos, separador, campo=CAMPO_B):
    """Lee un vector escrito como lista de textos (b, e, x⁽⁰⁾ o las
    capacidades). Devuelve una Lectura con la lista de floats, o el primer
    error con su posición (fila desde 1)."""
    valores = []
    entradas = []
    avisos = []
    for i in range(len(textos)):
        valor, problema = _leer_celda(textos[i], separador, campo, i + 1, None, entradas, avisos)
        if problema is not None:
            return Lectura(None, entradas, avisos, problema)
        valores.append(valor)
    return Lectura(valores, entradas, avisos, None)


# ---------------------------------------------------------------------------
# Eliminación gaussiana con pivoteo parcial
# ---------------------------------------------------------------------------

def _fila_de_tabla(etapa, operacion, fila, fila_pivote, multiplicador, coeficientes, b_i, valor, n):
    """Arma una fila de la tabla de Gauss: Etapa, Operación, Fila, Fila
    pivote, Multiplicador, X1…Xn (coeficientes de la fila de [A|b]), b y
    Valor. Lo que no corresponde a la operación va como None (celda vacía)."""
    celdas = [etapa, operacion, fila, fila_pivote, multiplicador]
    if coeficientes is None:
        for _ in range(n):
            celdas.append(None)
    else:
        celdas.extend(coeficientes)
    celdas.append(b_i)
    celdas.append(valor)
    return celdas


def _fila_finita(fila, b_i):
    """True si todos los coeficientes de la fila y su bᵢ son finitos."""
    for valor in fila:
        if not math.isfinite(valor):
            return False
    return math.isfinite(b_i)


def _anotar_pivote_chico(resultado, columna, pivote, escala, n):
    """Si |pivote| ≤ n·u·s, con s = máxⱼ |aᵢⱼ| de la fila original del
    pivote, anota la columna en la advertencia "pivote chico respecto
    de su fila" (una sola advertencia, con todas las columnas; el pivote y
    la escala son los del primero). No corta: un pivote chico no prueba que
    la matriz sea singular, pero x puede quedar muy lejos de la solución."""
    if math.fabs(pivote) > n * U_DOBLE * escala:
        return
    for aviso in resultado.advertencias:
        if aviso.codigo == r.PIVOTE_CHICO:
            aviso.datos['columnas'].append(columna)
            return
    resultado.advertencias.append(Problema(r.ADVERTENCIA, r.PIVOTE_CHICO, '',
                                           {'columnas': [columna], 'pivote': pivote, 'escala': escala}))


def eliminacion_gaussiana(a, b, version='desarrollo'):
    """Resuelve Ax = b por eliminación gaussiana con pivoteo parcial y
    sustitución hacia atrás (diapositivas de Métodos Directos).

    Parámetros:
      a: lista de n filas de n floats (no se modifica: se trabaja con una copia);
      b: lista de n floats;
      version: el sello del motor para el Resultado.
    Es un generador: entrega (etapas hechas, n) por cada etapa (n − 1 de
    eliminación y una de sustitución) y devuelve un Resultado.

    Tabla (una fila por operación): la matriz inicial (etapa 0), cada
    intercambio Eₖ ↔ Eₚ (dos filas), cada eliminación Eᵢ − mᵢₖ·Eₖ → Eᵢ con
    la fila que queda, y cada paso de la sustitución con el valor de xᵢ.

    Motivos de corte: "cálculo completo"; "pivote nulo" (todos los candidatos
    de una columna valen 0, con la causa "matriz singular" en la primera
    columna, que son datos sin operar, o "matriz singular a la precisión de
    trabajo" en las siguientes); "desbordamiento o resultado no
    numérico" (un multiplicador, una fila o un xᵢ no finito).
    Advertencia: "pivote chico respecto de su fila" (_anotar_pivote_chico).
    Errores de validación: "parámetro fuera de rango" (sistema mal formado).
    """
    parametros = {'pivoteo': 'parcial'}
    problema = validar_sistema(a, b)
    if problema is not None:
        return _resultado_con_error(METODO_GAUSS, FUENTE_GAUSS, version, parametros, problema)
    n = len(a)
    resultado = r.Resultado(METODO_GAUSS, FUENTE_GAUSS, version)
    resultado.parametros = parametros
    resultado.columnas = ([COL_ETAPA, COL_OPERACION, COL_FILA, COL_FILA_PIVOTE, COL_MULTIPLICADOR]
                          + nombres_de_variables(n) + [COL_B, COL_VALOR])
    filas = resultado.filas
    # Copia de trabajo de [A|b]: m[i] es la fila i de A y v[i] su bᵢ.
    m = [list(a[i]) for i in range(n)]
    v = list(b)
    # Escala de cada fila original, sᵢ = máxⱼ |aᵢⱼ|, y de qué fila original
    # viene cada fila de trabajo (cambia con los intercambios): el pivote
    # chico se mide contra la escala de su fila original.
    escalas = []
    for i in range(n):
        s = 0.0
        for j in range(n):
            if math.fabs(a[i][j]) > s:
                s = math.fabs(a[i][j])
        escalas.append(s)
    origen = list(range(n))
    # Etapa 0: la matriz ampliada tal como se escribió.
    for i in range(n):
        filas.append(_fila_de_tabla(0, OP_INICIAL, i + 1, None, None, list(m[i]), v[i], None, n))

    # Etapas 1 a n − 1: se anula la columna k debajo de la diagonal.
    for k in range(n - 1):
        # Pivoteo parcial (p. 14): el de mayor |aᵢₖ| con k ≤ i < n. Con
        # empate se queda el primero (el de menor índice), como en Burden.
        p = k
        for i in range(k + 1, n):
            if math.fabs(m[i][k]) > math.fabs(m[p][k]):
                p = i
        # Pivote nulo: si el mayor es 0, todos los candidatos valen 0 (== 0
        # exacto). En la primera columna son datos: singular.
        if m[p][k] == 0.0:
            causa = CAUSA_SINGULAR if k == 0 else CAUSA_SINGULAR_PRECISION
            resultado.motivo_corte = Problema(r.MOTIVO_CORTE, r.PIVOTE_NULO, '',
                                              {'causa': causa, 'columna': k + 1})
            return resultado
        # Intercambio Eₖ ↔ Eₚ, si el pivote no está ya en la fila k.
        if p != k:
            m[k], m[p] = m[p], m[k]
            v[k], v[p] = v[p], v[k]
            origen[k], origen[p] = origen[p], origen[k]
            filas.append(_fila_de_tabla(k + 1, OP_INTERCAMBIO, k + 1, p + 1, None, list(m[k]), v[k], None, n))
            filas.append(_fila_de_tabla(k + 1, OP_INTERCAMBIO, p + 1, k + 1, None, list(m[p]), v[p], None, n))
        _anotar_pivote_chico(resultado, k + 1, m[k][k], escalas[origen[k]], n)
        # Eliminación: Eᵢ − mᵢₖ·Eₖ → Eᵢ para cada fila debajo del pivote.
        for i in range(k + 1, n):
            # Multiplicador mᵢₖ = aᵢₖ/aₖₖ (aₖₖ ≠ 0 por el control de arriba).
            mult = m[i][k] / m[k][k]
            if not math.isfinite(mult):
                resultado.motivo_corte = _desborde({'etapa': k + 1, 'fila': i + 1})
                return resultado
            # aᵢₖ queda en 0 por definición de mᵢₖ: se escribe 0 en lugar de
            # aᵢₖ − mᵢₖ·aₖₖ, que en doble puede dejar un resto del orden del
            # redondeo y que la sustitución hacia atrás no usa.
            m[i][k] = 0.0
            # aᵢⱼ − mᵢₖ·aₖⱼ para las columnas a la derecha del pivote.
            for j in range(k + 1, n):
                m[i][j] = m[i][j] - mult * m[k][j]
            # El término independiente se actualiza en cada paso.
            v[i] = v[i] - mult * v[k]
            if not _fila_finita(m[i], v[i]):
                resultado.motivo_corte = _desborde({'etapa': k + 1, 'fila': i + 1})
                return resultado
            filas.append(_fila_de_tabla(k + 1, OP_ELIMINACION, i + 1, k + 1, mult, list(m[i]), v[i], None, n))
        yield k + 1, n

    # El último pivote: si aₙₙ quedó en 0 exacto, no hay sustitución posible.
    # Con n = 1 es la primera columna (dato sin operar).
    if m[n - 1][n - 1] == 0.0:
        causa = CAUSA_SINGULAR if n == 1 else CAUSA_SINGULAR_PRECISION
        resultado.motivo_corte = Problema(r.MOTIVO_CORTE, r.PIVOTE_NULO, '', {'causa': causa, 'columna': n})
        return resultado
    _anotar_pivote_chico(resultado, n, m[n - 1][n - 1], escalas[origen[n - 1]], n)

    # Sustitución hacia atrás: xᵢ = (bᵢ − Σⱼ>ᵢ aᵢⱼxⱼ)/aᵢᵢ, de la última a la
    # primera, con la suma acumulada de izquierda a derecha desde 0,0 y
    # restada una sola vez.
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        suma = 0.0
        for j in range(i + 1, n):
            suma = suma + m[i][j] * x[j]
        x[i] = (v[i] - suma) / m[i][i]
        if not math.isfinite(suma) or not math.isfinite(x[i]):
            resultado.motivo_corte = _desborde({'etapa': n, 'fila': i + 1})
            return resultado
        filas.append(_fila_de_tabla(n, OP_SUSTITUCION, i + 1, None, None, None, None, x[i], n))
    yield n, n

    resultado.motivo_corte = Problema(r.MOTIVO_CORTE, r.CALCULO_COMPLETO, VARIANTE_DIRECTOS, {})
    resultado.verificaciones = _verificaciones(a, b, x)
    return resultado


# ---------------------------------------------------------------------------
# Métodos iterativos: Jacobi, Gauss-Seidel y SOR
# ---------------------------------------------------------------------------

def _validar_iterativo(a, b, ema, comparacion, maximo, x0, omega, con_omega):
    """Validaciones previas de un método iterativo. Devuelve el primer
    Problema o None, con datos['campo'] = el campo del formulario. El orden
    es fijo: el sistema, el EMA y el máximo de iteraciones (lo común de
    motor/iterativo.py), ω (solo en SOR), x⁽⁰⁾ y las celdas de la tabla.

    Lo que la página no puede mandar es un error de programación
    (ValueError, que el despachador informa como "error interno"): una
    comparación que no es "<" ni "≤", un máximo que no es entero o un EMA
    infinito (el lector de números nunca da uno)."""
    problema = validar_sistema(a, b)
    if problema is not None:
        return problema
    n = len(a)
    # El máximo llega como int (Formulario.entero); un bool o un float no.
    if not isinstance(maximo, int) or isinstance(maximo, bool):
        raise ValueError('el máximo de iteraciones tiene que ser un int')
    if math.isinf(ema):
        raise ValueError('EMA infinito')
    # EMA > 0 y máximo de 1 a MAX_ITERACIONES, con los textos comunes del
    # catálogo (campos 'ema' y 'maximo'). La comparación se revisa ahí mismo.
    problema = it.validar_corte(VARIANTE_SEL, ema, maximo, comparacion)
    if problema is not None:
        return problema
    # ω en (0, 2): fuera de ahí SOR no puede converger (teorema de Kahan,
    # ρ(T_ω) ≥ |ω − 1|), y con ω = 0 repetiría x⁽⁰⁾ y diría "convergió".
    if con_omega and (not math.isfinite(omega) or not 0.0 < omega < 2.0):
        return _fuera_de_rango(PARAM_OMEGA, CAUSA_OMEGA, {'campo': CAMPO_OMEGA, 'valor': omega})
    # x⁽⁰⁾, si se da, tiene n valores finitos.
    if x0 is not None:
        if len(x0) != n:
            return _fuera_de_rango(PARAM_X0, CAUSA_LARGO, {'campo': CAMPO_X0, 'largo': len(x0), 'n': n})
        for i in range(n):
            if not math.isfinite(x0[i]):
                return _fuera_de_rango(PARAM_X0, CAUSA_NO_FINITO, {'campo': CAMPO_X0, 'fila': i + 1})
    # Celdas de la tabla: (máximo + 1) filas por (n + 3) columnas.
    celdas = (maximo + 1) * (n + 3)
    if celdas > MAX_CELDAS:
        return _fuera_de_rango(PARAM_MAXIMO, CAUSA_CELDAS, {'campo': CAMPO_MAXIMO, 'celdas': celdas,
                                                             'tope': MAX_CELDAS})
    return None


def _iterar(metodo, fuente, a, b, ema, comparacion, maximo, x0, omega, version):
    """Bucle común de Jacobi, Gauss-Seidel y SOR (generador).

    Barrido k (k ≥ 1), para i = 1…n, con s = Σⱼ≠ᵢ aᵢⱼxⱼ acumulada de
    izquierda a derecha desde 0,0:
      - Jacobi (p. 11): todos los xⱼ de x⁽ᵏ⁻¹⁾; xᵢ = (bᵢ − s)/aᵢᵢ;
      - Gauss-Seidel (p. 15): xⱼ⁽ᵏ⁾ para j < i y xⱼ⁽ᵏ⁻¹⁾ para j > i;
        xᵢ = (bᵢ − s)/aᵢᵢ;
      - SOR (p. 25): s como en Gauss-Seidel;
        xᵢ = (1 − ω)·xᵢ⁽ᵏ⁻¹⁾ + (ω/aᵢᵢ)·(bᵢ − s), con ω/aᵢᵢ calculado
        primero, como lo agrupa la diapositiva (p. 25).
    Después, error = ‖x⁽ᵏ⁾ − x⁽ᵏ⁻¹⁾‖∞ = máxᵢ |xᵢ⁽ᵏ⁾ − xᵢ⁽ᵏ⁻¹⁾|.

    Orden de los controles en cada barrido: 1) cada xᵢ nuevo y el error
    son finitos; 2) el criterio de corte → "convergió" (desde el barrido 1);
    3) el máximo de iteraciones → "máximo de iteraciones alcanzado sin
    converger".
    Después de "convergió", el residuo puede probar que el error es mayor
    que el EMA (_aviso_del_residuo).
    """
    con_omega = metodo == METODO_SOR
    parametros = {'criterio': 'norma infinito de la diferencia', 'ema': ema,
                  'comparacion': comparacion, 'maximo': maximo}
    if con_omega:
        parametros['omega'] = omega
    problema = _validar_iterativo(a, b, ema, comparacion, maximo, x0, omega, con_omega)
    if problema is not None:
        return _resultado_con_error(metodo, fuente, version, parametros, problema)
    n = len(a)
    # x⁽⁰⁾ = 0 por defecto, como en las planillas y en los scripts de Scilab.
    anterior = [0.0] * n if x0 is None else list(x0)
    parametros['x0'] = list(anterior)
    resultado = r.Resultado(metodo, fuente, version)
    resultado.parametros = parametros
    resultado.columnas = [COL_ITERACION] + nombres_de_variables(n) + [COL_ERROR, COL_OBSERVACION]
    # Fila de la iteración 0: x⁽⁰⁾, sin error ni observación (la sucesión
    # {x⁽ᵏ⁾} empieza en k = 0, Métodos Iterativos p. 6).
    resultado.filas.append([0] + list(anterior) + [None, None])

    # Aviso del criterio de la diapositiva (p. 18 y 19): si A no es
    # estrictamente diagonal dominante, la convergencia no está garantizada
    # por ese teorema (el método puede converger igual). El teorema es solo
    # de Jacobi y Gauss-Seidel: en SOR la dominancia no alcanza (depende de
    # ω), así que con SOR no se avisa.
    no_dominantes = [] if con_omega else filas_no_dominantes(a)
    if len(no_dominantes) > 0:
        resultado.advertencias.append(Problema(r.ADVERTENCIA, r.NO_DIAGONAL_DOMINANTE, '',
                                               {'filas': no_dominantes}))

    # Divisor cero: algún aᵢᵢ == 0 (exacto) se revisa antes del primer
    # barrido, y el método termina sin iterar.
    ceros = [i + 1 for i in range(n) if a[i][i] == 0.0]
    if len(ceros) > 0:
        resultado.motivo_corte = Problema(r.MOTIVO_CORTE, r.DIVISOR_CERO, VARIANTE_DIAGONAL, {'filas': ceros})
        resultado.verificaciones = {'solucion': None, 'residuo': None, 'norma_residuo': None}
        return resultado

    usa_nuevos = metodo != METODO_JACOBI
    error = None
    for k in range(1, maximo + 1):
        # actual: el vector que se va llenando en este barrido. En Gauss-Seidel
        # y SOR, sus primeras componentes ya son las nuevas.
        actual = list(anterior)
        for i in range(n):
            # Fuente de los xⱼ: los del barrido anterior (Jacobi) o los más
            # recientes (Gauss-Seidel y SOR: para j < i ya están en actual).
            fuente_x = actual if usa_nuevos else anterior
            # s = Σⱼ≠ᵢ aᵢⱼxⱼ, de izquierda a derecha desde 0,0.
            s = 0.0
            for j in range(n):
                if j != i:
                    s = s + a[i][j] * fuente_x[j]
            if con_omega:
                # (1 − ω)·xᵢ⁽ᵏ⁻¹⁾ + (ω/aᵢᵢ)·(bᵢ − s): primero ω/aᵢᵢ, como lo
                # agrupa la diapositiva (p. 25).
                relajado = (1.0 - omega) * anterior[i]
                factor = omega / a[i][i]
                nuevo = relajado + factor * (b[i] - s)
            else:
                # (bᵢ − s)/aᵢᵢ: la suma se resta una sola vez.
                nuevo = (b[i] - s) / a[i][i]
            # Control 1: el valor nuevo tiene que ser finito. Si un producto,
            # la suma o el cociente no lo es, xᵢ tampoco (inf o NaN se
            # propagan), así que alcanza con revisar xᵢ.
            if not math.isfinite(nuevo):
                resultado.motivo_corte = _desborde({'iteracion': k, 'variable': i + 1})
                resultado.verificaciones = _verificaciones(a, b, anterior)
                return resultado
            actual[i] = nuevo
        # error = ‖x⁽ᵏ⁾ − x⁽ᵏ⁻¹⁾‖∞ = máxᵢ |xᵢ⁽ᵏ⁾ − xᵢ⁽ᵏ⁻¹⁾|, como los scripts de
        # Scilab del curso: er = max(abs(vecXAct - vecXAnt)).
        error = 0.0
        for i in range(n):
            diferencia = math.fabs(actual[i] - anterior[i])
            if diferencia > error:
                error = diferencia
        # La resta de dos finitos puede desbordar (1e308 − (−1e308)).
        if not math.isfinite(error):
            resultado.motivo_corte = _desborde({'iteracion': k, 'variable': None})
            resultado.verificaciones = _verificaciones(a, b, anterior)
            return resultado
        # Control 2: el criterio de corte, desde el barrido 1.
        if it.cumple(error, ema, comparacion):
            resultado.filas.append([k] + list(actual) + [error, FIN])
            resultado.motivo_corte = Problema(r.MOTIVO_CORTE, r.CONVERGIO, VARIANTE_SEL,
                                              {'iteracion': k, 'error': error})
            resultado.verificaciones = _verificaciones(a, b, actual)
            resultado.verificaciones['iteraciones'] = k
            aviso = _aviso_del_residuo(a, b, actual, resultado.verificaciones['norma_residuo'], ema, k)
            if aviso is not None:
                resultado.advertencias.append(aviso)
            return resultado
        resultado.filas.append([k] + list(actual) + [error, SIGO])
        anterior = actual
        yield k, maximo

    # Control 3: se hicieron los barridos permitidos sin cumplir el criterio.
    resultado.motivo_corte = Problema(r.MOTIVO_CORTE, r.MAXIMO_ITERACIONES, VARIANTE_SEL,
                                      {'maximo': maximo, 'error': error})
    resultado.verificaciones = _verificaciones(a, b, anterior)
    resultado.verificaciones['iteraciones'] = maximo
    return resultado


def jacobi(a, b, ema, comparacion=MENOR, maximo=MAXIMO_POR_DEFECTO, x0=None, version='desarrollo'):
    """Método de Jacobi (Métodos Iterativos, p. 11).

    Parámetros: a (n filas de n floats), b (n floats), ema (> 0, en las
    unidades de x), comparacion ("<" o "≤"), maximo (1 a 100.000), x0 (n
    floats o None para x⁽⁰⁾ = 0) y version (sello del motor).
    Generador: entrega (barridos hechos, máximo) y devuelve un Resultado.
    Motivos de corte: "convergió", "máximo de iteraciones alcanzado sin
    converger", "divisor cero" (aᵢᵢ = 0) y "desbordamiento o resultado no
    numérico". Aviso: "la matriz no es estrictamente diagonal dominante por
    filas". Errores de validación: "parámetro fuera de rango".
    """
    return (yield from _iterar(METODO_JACOBI, FUENTE_JACOBI, a, b, ema, comparacion, maximo, x0, None, version))


def gauss_seidel(a, b, ema, comparacion=MENOR, maximo=MAXIMO_POR_DEFECTO, x0=None, version='desarrollo'):
    """Método de Gauss-Seidel (Métodos Iterativos, p. 15): como Jacobi, pero
    cada xᵢ usa los xⱼ ya calculados en el mismo barrido. Mismos parámetros,
    motivos y avisos que jacobi."""
    return (yield from _iterar(METODO_GAUSS_SEIDEL, FUENTE_GAUSS_SEIDEL, a, b, ema, comparacion, maximo, x0,
                               None, version))


def sor(a, b, omega, ema, comparacion=MENOR, maximo=MAXIMO_POR_DEFECTO, x0=None, version='desarrollo'):
    """Método SOR (Métodos Iterativos, p. 25), con el ω elegido.

    ω tiene que estar en (0, 2) ("parámetro fuera de rango"); con ω = 1
    es Gauss-Seidel. Mismos parámetros, motivos y avisos que jacobi.
    """
    return (yield from _iterar(METODO_SOR, FUENTE_SOR, a, b, ema, comparacion, maximo, x0, omega, version))


# ---------------------------------------------------------------------------
# Red de servidores (problema A)
# ---------------------------------------------------------------------------

def decimal_exacto(texto, separador):
    """Valor exacto, como fracción, de un texto que ya pasó la gramática de
    numeros.leer_numero: mantisa·10^exponente con enteros, sin pasar
    por el double. Sirve para sumar probabilidades en forma exacta:
    en doble, 0,6 + 0,3 + 0,1 da 0,9999999999999999.

    Solo se llama con textos válidos que no se leyeron como 0 ni como
    subnormal (armar_red los rechaza antes), así que el exponente está
    acotado y la potencia de 10 es chica.
    """
    limpio = texto.strip(numeros.BORDES)
    largo = len(limpio)
    i = 0
    negativo = False
    # Signo opcional.
    if i < largo and (limpio[i] == '+' or limpio[i] == '-'):
        negativo = limpio[i] == '-'
        i += 1
    # Mantisa: cifras con a lo sumo un separador; cada cifra después del
    # separador baja el exponente en 1.
    mantisa = 0
    decimales = 0
    vio_separador = False
    while i < largo and ('0' <= limpio[i] <= '9' or (limpio[i] == separador and not vio_separador)):
        if limpio[i] == separador:
            vio_separador = True
        else:
            mantisa = mantisa * 10 + (ord(limpio[i]) - 48)
            if vio_separador:
                decimales += 1
        i += 1
    # Exponente opcional: e o E, signo opcional y cifras.
    exponente = 0
    if i < largo and (limpio[i] == 'e' or limpio[i] == 'E'):
        i += 1
        exponente_negativo = False
        if i < largo and (limpio[i] == '+' or limpio[i] == '-'):
            exponente_negativo = limpio[i] == '-'
            i += 1
        while i < largo and '0' <= limpio[i] <= '9':
            exponente = exponente * 10 + (ord(limpio[i]) - 48)
            i += 1
        if exponente_negativo:
            exponente = -exponente
    # Lo que sobra indica que el texto no pasó la gramática: error de uso.
    if i != largo:
        raise ErrorDeUso('decimal_exacto con un texto que no es un número válido')
    if negativo:
        mantisa = -mantisa
    return racionales.de_decimal(mantisa, exponente - decimales)


class Red:
    """La red armada: la matriz A = I − Pᵀ, el vector e de llegadas
    externas, la salida directa de cada nodo (1 − Σⱼ pᵢⱼ, como fracción
    exacta y como double para mostrar), las entradas leídas, los avisos de
    la lectura y el primer error (o None; con error, a, b y salidas son
    None)."""

    def __init__(self, a, b, salidas, salidas_exactas, entradas, avisos, problema):
        self.a = a
        self.b = b
        self.salidas = salidas
        self.salidas_exactas = salidas_exactas
        self.entradas = entradas
        self.avisos = avisos
        self.problema = problema


def _red_con_error(entradas, avisos, problema):
    """Red sin sistema, con el error que impide armarla."""
    return Red(None, None, None, None, entradas, avisos, problema)


def nodos_sin_salida(probabilidades_exactas, salidas_exactas):
    """Nodos (desde 1) desde los que no se llega a ninguna salida (chequeo
    estructural).

    Un nodo tiene salida directa si 1 − Σⱼ pᵢⱼ > 0. Desde i se pasa a j si
    pᵢⱼ > 0 (comparado en forma exacta). Se recorre el grafo al revés desde
    los nodos con salida, con una lista como cola (sin recursión): los
    nodos que no se alcanzan no llegan a ninguna salida, y con ellos I − Pᵀ
    sería singular.
    """
    n = len(salidas_exactas)
    llega = [False] * n
    cola = []
    # Los nodos con salida directa llegan a una salida.
    for i in range(n):
        if racionales.comparar(salidas_exactas[i], racionales.CERO) > 0:
            llega[i] = True
            cola.append(i)
    # Búsqueda en anchura hacia atrás: si j llega y pᵢⱼ > 0, i también llega.
    frente = 0
    while frente < len(cola):
        j = cola[frente]
        frente += 1
        for i in range(n):
            if not llega[i] and racionales.comparar(probabilidades_exactas[i][j], racionales.CERO) > 0:
                llega[i] = True
                cola.append(i)
    return [i + 1 for i in range(n) if not llega[i]]


def armar_red(textos_p, textos_e, separador):
    """Arma el sistema de la red de servidores (problema A).

    Cada nodo i recibe eᵢ peticiones/s de afuera y deriva la fracción pᵢⱼ
    de lo que procesa al nodo j; lo que queda, 1 − Σⱼ pᵢⱼ, sale de la red
    (respuesta al usuario). La carga xᵢ de cada nodo cumple
        xᵢ = eᵢ + Σⱼ pⱼᵢ·xⱼ,   o sea   (I − Pᵀ)x = e.

    Parámetros: textos_p, n filas de n textos (pᵢⱼ, la fila i es el nodo que
    deriva); textos_e, n textos (eᵢ en peticiones/s); separador, ',' o '.'.

    Validación previa, en este orden:
      1. cada texto es un número válido (numeros.leer_numero) y P es n × n
         con 1 ≤ n ≤ MAX_N, y e tiene n valores;
      2. pᵢⱼ ≥ 0, y una probabilidad no nula leída como 0 o como subnormal
         se rechaza (no se puede representar en la matriz);
      3. eᵢ ≥ 0;
      4. cada fila suma ≤ 1, con la suma exacta desde el texto decimal;
      5. la salida 1 − Σⱼ pᵢⱼ, exacta: 0 es válida (el nodo deriva todo),
         pero una positiva menor que 10⁻¹² se rechaza;
      6. desde cada nodo se llega a una salida (chequeo estructural).
    Devuelve una Red. Errores: "número no válido", "parámetro fuera de
    rango" (tamaño o llegadas negativas) y "red con probabilidades
    inválidas…" con la causa.
    """
    entradas = []
    avisos = []
    # 1. Lectura de los textos y forma de la red.
    lectura_p = leer_matriz(textos_p, separador, CAMPO_P)
    entradas.extend(lectura_p.entradas)
    avisos.extend(lectura_p.avisos)
    if lectura_p.problema is not None:
        return _red_con_error(entradas, avisos, lectura_p.problema)
    lectura_e = leer_vector(textos_e, separador, CAMPO_E)
    entradas.extend(lectura_e.entradas)
    avisos.extend(lectura_e.avisos)
    if lectura_e.problema is not None:
        return _red_con_error(entradas, avisos, lectura_e.problema)
    p = lectura_p.valores
    e = lectura_e.valores
    problema = validar_sistema(p, e, CAMPO_P, CAMPO_E)
    if problema is not None:
        return _red_con_error(entradas, avisos, problema)
    n = len(p)

    # 2. Probabilidades no negativas y representables, con su valor exacto.
    exactas = []
    for i in range(n):
        fila = []
        for j in range(n):
            texto = textos_p[i][j]
            if p[i][j] < 0.0:
                return _red_con_error(entradas, avisos,
                                      _red_invalida(CAUSA_PROBABILIDAD_NEGATIVA, {'fila': i + 1, 'columna': j + 1}))
            # Un texto no nulo que se leyó como 0 o como subnormal no se puede
            # representar en la matriz: se rechaza (no se rellena en silencio).
            if _leida_como_chica(lectura_p.avisos, i + 1, j + 1):
                return _red_con_error(entradas, avisos,
                                      _red_invalida(CAUSA_PROBABILIDAD_CHICA, {'fila': i + 1, 'columna': j + 1}))
            if p[i][j] == 0.0:
                # Un 0 (o −0) escrito: exactamente 0.
                fila.append(racionales.CERO)
            else:
                # El valor exacto del texto decimal, para sumar sin redondeo.
                fila.append(decimal_exacto(texto, separador))
        exactas.append(fila)

    # 3. Llegadas externas no negativas (peticiones/s).
    for i in range(n):
        if e[i] < 0.0:
            return _red_con_error(entradas, avisos,
                                  _fuera_de_rango(PARAM_LLEGADAS, CAUSA_NEGATIVO, {'nodo': i + 1, 'valor': e[i]}))

    # 4 y 5. Suma exacta de cada fila y salida directa del nodo.
    salidas_exactas = []
    for i in range(n):
        suma = racionales.CERO
        for j in range(n):
            suma = racionales.suma(suma, exactas[i][j])
        salida = racionales.resta(racionales.UNO, suma)
        signo = racionales.comparar(salida, racionales.CERO)
        if signo < 0:
            return _red_con_error(entradas, avisos, _red_invalida(CAUSA_SUMA_MAYOR_QUE_1, {'fila': i + 1}))
        if signo > 0 and racionales.comparar(salida, SALIDA_MINIMA) < 0:
            return _red_con_error(entradas, avisos, _red_invalida(CAUSA_SALIDA_CHICA, {'fila': i + 1}))
        salidas_exactas.append(salida)

    # 6. Chequeo estructural: desde cada nodo se llega a una salida.
    sin_salida = nodos_sin_salida(exactas, salidas_exactas)
    if len(sin_salida) > 0:
        return _red_con_error(entradas, avisos, _red_invalida(CAUSA_SIN_SALIDA, {'nodos': sin_salida}))

    # Matriz A = I − Pᵀ: aᵢᵢ = 1 − pᵢᵢ y aᵢⱼ = −pⱼᵢ (lo que i recibe de j).
    a = []
    for i in range(n):
        fila = []
        for j in range(n):
            if i == j:
                fila.append(1.0 - p[i][i])
            else:
                fila.append(-p[j][i])
        a.append(fila)
    # La salida como double, solo para mostrar (la decisión usa la exacta).
    salidas = [racionales.a_double(s) for s in salidas_exactas]
    return Red(a, list(e), salidas, salidas_exactas, entradas, avisos, None)


def red_del_sistema(textos_a, textos_b, separador):
    """Revisa si Ax = b es el sistema de una red de servidores, para
    decidir solo con datos del escenario (la página recibe A y b ya armados,
    no P y e, y se pueden editar).

    Con A = I − Pᵀ, la red se lee de A: pⱼᵢ = −aᵢⱼ fuera de la diagonal,
    pᵢᵢ = 1 − aᵢᵢ, y la salida directa del nodo j, 1 − Σᵢ pⱼᵢ, es la suma de
    la columna j de A. Se controla, como en armar_red y con los valores
    exactos de los textos (en doble, 0,7 + 0,2 + 0,1 no da 1):
      1. pᵢⱼ ≥ 0 (aᵢⱼ ≤ 0 fuera de la diagonal y aᵢᵢ ≤ 1);
      2. eᵢ = bᵢ ≥ 0;
      3. ningún nodo deriva más del 100 %: cada columna de A suma ≥ 0;
      4. desde cada nodo se llega a una salida (nodos_sin_salida).
    La salida positiva menor que 10⁻¹² de armar_red no se controla: es por
    la precisión al armar A, y acá A ya está escrita.

    Parámetros: textos_a, n filas de n textos válidos (los que se leyeron
    como A); textos_b, n textos válidos; separador, ',' o '.'.
    Devuelve None si es una red, o el Problema de armar_red con la causa:
    "red con probabilidades inválidas…" (fila y columna de P, o la fila o
    los nodos) o "parámetro fuera de rango" (llegada negativa, con el nodo).
    """
    n = len(textos_a)
    # Valor exacto de cada aᵢⱼ. Un texto que se leyó como 0 (por ejemplo,
    # 1e-400) cuenta como 0, como en la matriz con la que se calculó.
    exactos = []
    for i in range(n):
        fila = []
        for j in range(n):
            if numeros.leer_numero(textos_a[i][j], separador).valor == 0.0:
                fila.append(racionales.CERO)
            else:
                fila.append(decimal_exacto(textos_a[i][j], separador))
        exactos.append(fila)
    # 1. P desde A, en el orden de armar_red (la fila i es el nodo que deriva).
    probabilidades = []
    for i in range(n):
        fila = []
        for j in range(n):
            if i == j:
                pij = racionales.resta(racionales.UNO, exactos[i][i])
            else:
                pij = racionales.negativo(exactos[j][i])
            if racionales.comparar(pij, racionales.CERO) < 0:
                return _red_invalida(CAUSA_PROBABILIDAD_NEGATIVA, {'fila': i + 1, 'columna': j + 1})
            fila.append(pij)
        probabilidades.append(fila)
    # 2. Llegadas externas no negativas.
    for i in range(n):
        if numeros.leer_numero(textos_b[i], separador).valor < 0.0:
            return _fuera_de_rango(PARAM_LLEGADAS, CAUSA_NEGATIVO, {'nodo': i + 1})
    # 3. La salida directa de cada nodo: la suma exacta de su columna de A.
    salidas = []
    for j in range(n):
        suma = racionales.CERO
        for i in range(n):
            suma = racionales.suma(suma, exactos[i][j])
        if racionales.comparar(suma, racionales.CERO) < 0:
            return _red_invalida(CAUSA_SUMA_MAYOR_QUE_1, {'fila': j + 1})
        salidas.append(suma)
    # 4. Chequeo estructural.
    sin_salida = nodos_sin_salida(probabilidades, salidas)
    if len(sin_salida) > 0:
        return _red_invalida(CAUSA_SIN_SALIDA, {'nodos': sin_salida})
    return None


def _leida_como_chica(avisos, fila, columna):
    """True si la lectura de la celda (fila, columna) de P avisó que un
    número no nulo se leyó como 0 o como subnormal."""
    for aviso in avisos:
        if aviso.codigo != r.LEIDO_COMO_CERO and aviso.codigo != r.LEIDO_COMO_SUBNORMAL:
            continue
        if aviso.datos.get('fila') == fila and aviso.datos.get('columna') == columna:
            return True
    return False


# ---------------------------------------------------------------------------
# Decisión: utilización de cada nodo
# ---------------------------------------------------------------------------

class Utilizacion:
    """Utilización de los nodos: uᵢ = xᵢ/cᵢ, el estado de cada uno
    (holgado, cerca del límite o saturado) y el primer error (o None)."""

    def __init__(self, valores, estados, problema):
        self.valores = valores
        self.estados = estados
        self.problema = problema


def utilizacion(cargas, capacidades):
    """Utilización uᵢ = xᵢ/cᵢ de cada nodo frente a su capacidad (cᵢ > 0,
    en peticiones/s) y su estado: holgado si uᵢ ≤ 0,8, cerca del límite si
    0,8 < uᵢ < 1 y saturado si uᵢ ≥ 1. Las
    comparaciones son con el umbral documentado, en doble: la carga ya es
    una aproximación del método.

    Devuelve una Utilizacion; error "parámetro fuera de rango" si las
    capacidades no tienen n valores o alguna no es positiva y finita.
    """
    n = len(cargas)
    if len(capacidades) != n:
        return Utilizacion(None, None, _fuera_de_rango(PARAM_CAPACIDADES, CAUSA_LARGO,
                                                       {'campo': CAMPO_CAPACIDADES, 'largo': len(capacidades),
                                                        'n': n}))
    for i in range(n):
        if not math.isfinite(capacidades[i]) or not capacidades[i] > 0.0:
            return Utilizacion(None, None, _fuera_de_rango(PARAM_CAPACIDADES, CAUSA_NO_POSITIVO,
                                                           {'campo': CAMPO_CAPACIDADES, 'nodo': i + 1,
                                                            'valor': capacidades[i]}))
    valores = []
    estados = []
    for i in range(n):
        u = cargas[i] / capacidades[i]
        valores.append(u)
        if u >= 1.0:
            estados.append(ESTADO_SATURADO)
        elif u > UMBRAL_UTILIZACION:
            estados.append(ESTADO_AL_LIMITE)
        else:
            estados.append(ESTADO_HOLGADO)
    return Utilizacion(valores, estados, None)
