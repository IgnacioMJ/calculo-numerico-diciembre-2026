# datos.py — Tipos de datos, generador pseudoaleatorio y simulador de carga.
#
# Qué hace:
#   - el generador PCG32 (lo usan también los casos al azar de la prueba
#     de entornos) y las normales de Box-Muller;
#   - los tipos de datos: columnas con el origen de cada
#     valor, la tabla (serie temporal o tabla x-y), la matriz con su vector
#     y la función escrita, con los controles que no dependen del método:
#     topes, celdas vacías, posibles reinicios de un contador y x muy
#     cercanas. Nada se rellena ni se corrige solo: cada control
#     devuelve un Problema (motor/problemas.py) y la decisión es del usuario;
#   - el simulador de carga: lee los parámetros como texto,
#     los controla y genera la serie paso a paso (un generador, como los
#     métodos: el despachador cede entre filas).
# El lector y el escritor de CSV están en motor/archivo_csv.py.
#
# Fuentes: PCG-XSH-RR de pcg-c-basic (pcg_basic.c, de M. E. O'Neill), con la
# siembra de pcg32_srandom_r y la secuencia fija en 54, como en su
# pcg32-demo.c; Box-Muller con el orden y los uniformes que se describen en
# Normales. Nada de esto sale del material del curso: es [aplicación]. Las
# decisiones del simulador (forma de los picos, huecos, contador) son propias
# del sitio.

import math

from . import expresiones, inexactas, numeros, racionales
from . import resultado as r
from .ieee754 import ErrorDeUso
from .problemas import Problema

# Multiplicador del generador lineal congruencial de PCG32 (pcg_basic.c).
_MULTIPLICADOR = 6364136223846793005
# Secuencia fija (54, como en pcg32-demo.c): el incremento es (54 << 1) | 1 = 109.
_INCREMENTO = (54 << 1) | 1
# Máscaras para trabajar módulo 2**64 y 2**32 con enteros de Python.
_MASCARA_64 = (1 << 64) - 1
_MASCARA_32 = (1 << 32) - 1
# Semilla máxima admitida: 2**64 - 1.
SEMILLA_MAXIMA = _MASCARA_64
# 2**53, el denominador de los doubles en [0, 1).
_DOS_53 = 1 << 53


class Pcg32:
    """Generador PCG32 (PCG-XSH-RR) con enteros: da la misma secuencia en
    cualquier entorno (no se usa `random`, que es distinto en MicroPython).

    La semilla es el `initstate` de pcg32_srandom_r (no el estado): con 42,
    el estado queda en 1753877967969059832 y las primeras salidas son
    0xa15c02b7, 0x7b47f409, 0xba1d3330, ... (vector de prueba).
    """

    def __init__(self, semilla):
        # La semilla tiene que ser un entero de 0 a 2**64 - 1 (fuera de eso,
        # el motor da "parámetro fuera de rango" antes de llegar acá).
        if semilla < 0 or semilla > SEMILLA_MAXIMA:
            raise ErrorDeUso('semilla fuera de 0 a 2**64 - 1')
        # Siembra de pcg32_srandom_r: estado 0, un paso, se suma la semilla,
        # otro paso.
        self.estado = 0
        self.siguiente_32()
        self.estado = (self.estado + semilla) & _MASCARA_64
        self.siguiente_32()

    def siguiente_32(self):
        """Devuelve la siguiente salida de 32 bits (pcg32_random_r)."""
        anterior = self.estado
        # Avance del generador lineal congruencial, módulo 2**64.
        self.estado = (anterior * _MULTIPLICADOR + _INCREMENTO) & _MASCARA_64
        # XSH: xorshift alto del estado anterior, quedándose con 32 bits.
        desplazado = (((anterior >> 18) ^ anterior) >> 27) & _MASCARA_32
        # RR: rotación a la derecha según los 5 bits más altos del estado anterior.
        rotacion = anterior >> 59
        return ((desplazado >> rotacion) | (desplazado << ((-rotacion) & 31))) & _MASCARA_32

    def entero_53(self):
        """Entero de 53 bits con dos salidas seguidas s1 y s2:
        (s1 >> 5)·2**26 + (s2 >> 6), los 27 bits altos de la primera y los
        26 altos de la segunda (como genrand_res53 de Mersenne Twister)."""
        s1 = self.siguiente_32()
        s2 = self.siguiente_32()
        return (s1 >> 5) * (1 << 26) + (s2 >> 6)

    def uniforme(self):
        """Double en [0, 1): entero_53() / 2**53. La división es exacta
        porque el numerador es un entero menor que 2**53; se hace con
        racionales.a_double para no pasar enteros a float con float()."""
        return racionales.a_double((self.entero_53(), _DOS_53))

    def entero_hasta(self, n):
        """Entero en [0, n), para n >= 1, por rechazo (sin sesgo): se toman
        los bits necesarios y se descarta lo que pasa de n. Solo enteros."""
        if n < 1:
            raise ErrorDeUso('entero_hasta necesita n >= 1')
        # Cantidad de bits para cubrir n - 1.
        bits = racionales.cant_bits(n - 1)
        while True:
            # Se juntan salidas de 32 bits hasta tener los bits pedidos.
            valor = 0
            juntados = 0
            while juntados < bits:
                valor = (valor << 32) | self.siguiente_32()
                juntados += 32
            # Se dejan solo los bits necesarios (los más bajos).
            valor = valor & ((1 << bits) - 1) if bits > 0 else 0
            if valor < n:
                return valor


# ---------------------------------------------------------------------------
# Normales de Box-Muller
# ---------------------------------------------------------------------------

# 2π como 2·math.pi: el producto por 2 es exacto.
_DOS_PI = 2.0 * math.pi


class Normales:
    """Normales estándar de Box-Muller sobre un Pcg32.

    Cada par sale de dos uniformes seguidos: u₁ = 1 − u, en (0, 1] (exacto,
    porque u = k/2**53 con k < 2**53; así nunca se calcula log(0)), y u₂, el
    double siguiente. Con r = √(−2·ln u₁), las normales son
    z₀ = r·cos(2π·u₂) y z₁ = r·sen(2π·u₂), y se entregan en ese orden.
    Vector de prueba (semilla 42, en CPython): u₁ = 0,3696897813561062,
    u₂ = 0,7270080560068604, z₀ = −0,20309084013510822 y
    z₁ = −1,3960430574418108. ln, cos y sen pueden diferir en el último
    dígito entre entornos: las pruebas que regeneran series comparan con
    tolerancia."""

    def __init__(self, generador):
        self.generador = generador
        # La segunda normal del par, esperando su turno (o None).
        self.pendiente = None

    def siguiente(self):
        """La siguiente normal estándar."""
        if self.pendiente is not None:
            z = self.pendiente
            self.pendiente = None
            return z
        # u₁ en (0, 1]: 1 − u es exacto (u es múltiplo de 2**-53 y menor que 1).
        u1 = 1.0 - self.generador.uniforme()
        # u₂: el double siguiente de la secuencia, en [0, 1).
        u2 = self.generador.uniforme()
        # r = √(−2·ln u₁): ln u₁ ≤ 0, así que el radicando es ≥ 0.
        radio = math.sqrt(-2.0 * inexactas.logaritmo(u1))
        # Ángulo 2π·u₂ (un solo producto).
        angulo = _DOS_PI * u2
        self.pendiente = radio * inexactas.seno(angulo)
        return radio * inexactas.coseno(angulo)


# ---------------------------------------------------------------------------
# Topes y orígenes
# ---------------------------------------------------------------------------

# Topes: filas de datos (tabla o CSV) ≤ 10.000 y columnas ≤ 50;
# sistemas generales (no los del disipador) de hasta 50 × 50.
MAX_FILAS = 10000
MAX_COLUMNAS = 50
MAX_SISTEMA = 50
# Tope propio del simulador: picos,
# huecos y reinicios del contador, cada lista con a lo sumo 100 elementos.
MAX_COMPONENTES = 100
# Cuántas celdas o filas se listan en un aviso (el total va aparte).
MAX_LISTADAS = 20
# Factor del umbral de "x muy cercanas": |xᵢ − xⱼ| < 10⁻⁹·(máx x − mín x).
FACTOR_X_CERCANAS = 1e-9

# Origen de cada valor. Los estimados se muestran distinto y nunca se
# mezclan en silencio con los medidos.
ORIGEN_MEDIDO = 'medido'          # escrito o pegado por el usuario
ORIGEN_IMPORTADO = 'importado'    # leído de un CSV o de un .json
ORIGEN_SIMULADO = 'simulado'      # del simulador, con parámetros y semilla
ORIGEN_ESTIMADO = 'estimado'      # calculado por un método (columna derivada)
ORIGENES = (ORIGEN_MEDIDO, ORIGEN_IMPORTADO, ORIGEN_SIMULADO, ORIGEN_ESTIMADO)

# Tipos de datos.
TIPO_SERIE = 'serie temporal'
TIPO_XY = 'tabla x-y'
TIPO_MATRIZ = 'matriz y vector'
TIPO_FUNCION = 'función escrita'
TIPOS_DE_TABLA = (TIPO_SERIE, TIPO_XY)


# ---------------------------------------------------------------------------
# Columnas y tablas
# ---------------------------------------------------------------------------

class Columna:
    """Una columna de datos con el origen de cada valor.

    nombre, unidad: textos (la unidad puede ser '');
    valores: lista de floats, con None en una celda vacía o no numérica (no
             se rellena);
    entradas: lista con el texto original de cada celda y el separador con
              el que se escribió, (texto, separador), o None si el valor no
              tiene texto original (simulado o estimado);
    origenes: lista con el origen de cada valor (ORIGENES);
    procedencias: dict origen → detalle de ese origen en la columna (en
                  'simulado', los parámetros tal como se escribieron y la
                  semilla; en 'estimado', el método y sus parámetros);
    contador: True si es un contador acumulado, marcado por el usuario o
              por el simulador (se controla si baja). Viaja en el CSV
              del sitio y en el proyecto."""

    def __init__(self, nombre, unidad):
        self.nombre = nombre
        self.unidad = unidad
        self.valores = []
        self.entradas = []
        self.origenes = []
        self.procedencias = {}
        self.contador = False

    def agregar(self, valor, entrada, origen):
        """Agrega una celda: valor (float o None), entrada ((texto,
        separador) o None) y su origen."""
        if origen not in ORIGENES:
            raise ErrorDeUso('origen desconocido')
        self.valores.append(valor)
        self.entradas.append(entrada)
        self.origenes.append(origen)

    def cantidad(self):
        """Cantidad de celdas."""
        return len(self.valores)


class Tabla:
    """Serie temporal (t, valor, unidad) o tabla x-y: la primera
    columna es t o x y las demás, valores (tipo: TIPO_SERIE o TIPO_XY).
    Todas las columnas tienen la misma cantidad de celdas."""

    def __init__(self, tipo, columnas):
        if tipo not in TIPOS_DE_TABLA:
            raise ErrorDeUso('tipo de tabla desconocido')
        if len(columnas) < 2:
            raise ErrorDeUso('una tabla necesita al menos dos columnas')
        filas = columnas[0].cantidad()
        for columna in columnas:
            if columna.cantidad() != filas:
                raise ErrorDeUso('columnas de distinto largo')
        self.tipo = tipo
        self.columnas = columnas

    def cantidad_filas(self):
        """Cantidad de filas de datos."""
        return self.columnas[0].cantidad()


class MatrizVector:
    """Matriz A (lista de filas) y vector b de un sistema. Las celdas son
    floats, o None si están vacías o no son numéricas."""

    def __init__(self, filas, vector):
        self.filas = filas
        self.vector = vector


class FuncionEscrita:
    """Una función escrita: el texto, el separador con el que se
    escribió y las variables que admite (por ejemplo, ('x',) o ('t', 'y'))."""

    def __init__(self, texto, separador, variables):
        self.texto = texto
        self.separador = separador
        self.variables = variables

    def analizar(self):
        """(Expresion, None) o (None, Problema), con el intérprete de expresiones.py."""
        return expresiones.analizar(self.texto, self.separador, self.variables)


# ---------------------------------------------------------------------------
# Controles de los datos: devuelven un Problema o None
# ---------------------------------------------------------------------------

# Parámetros y topes que nombra "parámetro fuera de rango" en la carga de
# datos (el catálogo, py/ui/catalogo.py, tiene el texto de cada uno).
PARAM_FILAS = 'filas'
PARAM_COLUMNAS = 'columnas'
PARAM_SISTEMA = 'sistema'
PARAM_VECTOR = 'vector'
PARAM_PUNTOS = 'puntos'
PARAM_PASO = 'paso'
PARAM_AMPLITUD = 'amplitud'
PARAM_DESVIO = 'desvio'
PARAM_SEMILLA = 'semilla'
PARAM_PICOS = 'picos'
PARAM_PICO_DURACION = 'pico.duracion'
PARAM_HUECOS = 'huecos'
PARAM_HUECO_HASTA = 'hueco.hasta'
PARAM_REINICIOS = 'reinicios'
PARAM_PICO = 'pico'          # un pico de la lista (con 'indice')
PARAM_HUECO = 'hueco'        # un hueco de la lista (con 'indice')
PARAM_REINICIO = 'reinicio'  # un reinicio de la lista (con 'indice')
PARAM_SERIE = 'serie'    # la serie simulada (tasa negativa con contador)
PARAM_ARCHIVO = 'archivo'  # un CSV (motor/archivo_csv.py)

# Causas de "parámetro fuera de rango" en la carga de datos.
CAUSA_ENTERO_ENTRE = 'entero entre'          # datos: minimo, maximo y, si hace falta, cantidad
CAUSA_POSITIVO = 'mayor que 0'
CAUSA_NO_NEGATIVO = 'mayor o igual que 0'
CAUSA_TOPE = 'tope'                          # datos: cantidad y tope (enteros)
CAUSA_HUECO_INVERTIDO = 'hueco invertido'    # desde > hasta
CAUSA_FIN_NO_FINITO = 'fin no finito'        # inicio + duración de un pico
CAUSA_NO_CUADRADA = 'matriz no cuadrada'     # datos: fila, largo y filas (n)
CAUSA_VECTOR_DISTINTO = 'vector de otro largo'  # datos: cantidad y tope (= n)
CAUSA_TASA_NEGATIVA = 'tasa negativa en el contador'  # datos: fila, t y valor
CAUSA_SIN_FILAS = 'sin filas'                # datos: indice, primero y ultimo (t)
CAUSA_SIN_RESOLUCION = 'paso sin resolución'  # datos: maximo (|t|) y minimo (paso)
CAUSA_SUBMUESTREO = 'estacionalidad submuestreada'  # datos: limite (entero) y unidad
CAUSA_TOPE_ARCHIVO = 'tope del archivo'      # datos: tope y, si se sabe, cantidad (caracteres)

# Componentes del simulador que pueden desbordar ("desbordamiento o
# resultado no numérico", variante del simulador).
COMPONENTE_T = 't'
COMPONENTE_TENDENCIA = 'tendencia'
COMPONENTE_VALOR = 'valor'
COMPONENTE_CONTADOR = 'contador'


def fuera_de_rango(parametro, causa, extra):
    """Problema "parámetro fuera de rango" de la carga de datos, con
    el parámetro (PARAM_*), la causa (CAUSA_*) y los datos extra de la causa
    (dict; 'indice', 1, 2, … para un elemento de una lista, si hace falta)."""
    datos = {'parametro': parametro, 'causa': causa}
    for clave, valor in extra.items():
        datos[clave] = valor
    return Problema(r.ERROR_VALIDACION, r.FUERA_DE_RANGO, r.VARIANTE_CARGA, datos)


def revisar_topes(tabla):
    """"Parámetro fuera de rango" si la tabla pasa de MAX_FILAS filas o de
    MAX_COLUMNAS columnas; si no, None."""
    if tabla.cantidad_filas() > MAX_FILAS:
        return fuera_de_rango(PARAM_FILAS, CAUSA_TOPE, {'cantidad': tabla.cantidad_filas(), 'tope': MAX_FILAS})
    if len(tabla.columnas) > MAX_COLUMNAS:
        return fuera_de_rango(PARAM_COLUMNAS, CAUSA_TOPE, {'cantidad': len(tabla.columnas), 'tope': MAX_COLUMNAS})
    return None


def celdas_vacias(tabla):
    """"Celdas vacías o no numéricas" si alguna celda de la tabla es
    None; si no, None. No se rellena nada: se pide una decisión (borrar la
    fila o completarla). Datos: 'cantidad' (total), 'celdas' (las primeras
    MAX_LISTADAS, como [fila, columna], contadas desde 1, por filas) y
    'nombres' (los nombres de las columnas)."""
    cantidad = 0
    listadas = []
    for i in range(tabla.cantidad_filas()):
        for j in range(len(tabla.columnas)):
            if tabla.columnas[j].valores[i] is None:
                cantidad += 1
                if len(listadas) < MAX_LISTADAS:
                    listadas.append([i + 1, j + 1])
    if cantidad == 0:
        return None
    nombres = [columna.nombre for columna in tabla.columnas]
    return Problema(r.ERROR_VALIDACION, r.CELDAS_VACIAS, '',
                    {'cantidad': cantidad, 'celdas': listadas, 'nombres': nombres})


def reinicios_de_contador(columna):
    """Aviso "posible reinicio de un contador" si en la columna (un
    contador acumulado) un valor es menor que el anterior no vacío; si no,
    None. No se corrige solo. La comparación es exacta: un contador nunca
    baja. Datos: 'columna' (nombre), 'cantidad' y 'filas' (las primeras
    MAX_LISTADAS donde baja, contadas desde 1)."""
    anterior = None
    cantidad = 0
    filas = []
    for i in range(columna.cantidad()):
        valor = columna.valores[i]
        if valor is None:
            continue
        if anterior is not None and valor < anterior:
            cantidad += 1
            if len(filas) < MAX_LISTADAS:
                filas.append(i + 1)
        anterior = valor
    if cantidad == 0:
        return None
    return Problema(r.ADVERTENCIA, r.REINICIO_CONTADOR, '',
                    {'columna': columna.nombre, 'cantidad': cantidad, 'filas': filas})


def x_muy_cercanas(columna):
    """Aviso "x muy cercanas" si dos x distintas de la columna están a
    menos de 10⁻⁹·(máx x − mín x); si no, None. El umbral es una
    heurística: el polinomio de
    interpolación puede volverse inestable. Las x iguales son otro error
    ("x repetidas", de la interpolación) y no se informan acá.

    Se ordenan los pares (x, fila), así no hay empates, y se miran los
    vecinos: si x_a < x_b < x_c y x_c − x_a está bajo el umbral, x_b − x_a
    también. Datos: 'columna', 'umbral', 'cantidad' y 'pares' (los primeros
    MAX_LISTADAS, [fila, fila] contadas desde 1)."""
    puntos = []
    for i in range(columna.cantidad()):
        if columna.valores[i] is not None:
            puntos.append((columna.valores[i], i))
    if len(puntos) < 2:
        return None
    puntos = sorted(puntos)
    minimo = puntos[0][0]
    maximo = puntos[len(puntos) - 1][0]
    umbral = FACTOR_X_CERCANAS * (maximo - minimo)
    # Si el rango desborda (x cerca de ±1,8·10³⁰⁸), se escala antes de restar.
    if not math.isfinite(umbral):
        umbral = FACTOR_X_CERCANAS * maximo - FACTOR_X_CERCANAS * minimo
    cantidad = 0
    pares = []
    for k in range(1, len(puntos)):
        diferencia = puntos[k][0] - puntos[k - 1][0]
        # Diferencia 0: x repetidas (otro error); solo las distintas y cercanas.
        if 0.0 < diferencia < umbral:
            cantidad += 1
            if len(pares) < MAX_LISTADAS:
                pares.append([puntos[k - 1][1] + 1, puntos[k][1] + 1])
    if cantidad == 0:
        return None
    return Problema(r.ADVERTENCIA, r.X_MUY_CERCANAS, '',
                    {'columna': columna.nombre, 'umbral': umbral, 'cantidad': cantidad, 'pares': pares})


def revisar_matriz_vector(sistema):
    """Controles de una matriz con su vector: que la matriz sea
    cuadrada, que n no pase de MAX_SISTEMA, que el vector tenga n
    elementos y que no haya celdas vacías. Devuelve el primer Problema o
    None. En "celdas vacías", la columna n + 1 es la del vector."""
    n = len(sistema.filas)
    if n == 0 or n > MAX_SISTEMA:
        return fuera_de_rango(PARAM_SISTEMA, CAUSA_ENTERO_ENTRE, {'minimo': 1, 'maximo': MAX_SISTEMA, 'cantidad': n})
    for i in range(n):
        if len(sistema.filas[i]) != n:
            return fuera_de_rango(PARAM_SISTEMA, CAUSA_NO_CUADRADA,
                                  {'fila': i + 1, 'largo': len(sistema.filas[i]), 'filas': n})
    if len(sistema.vector) != n:
        return fuera_de_rango(PARAM_VECTOR, CAUSA_VECTOR_DISTINTO, {'cantidad': len(sistema.vector), 'tope': n})
    cantidad = 0
    listadas = []
    for i in range(n):
        celdas = sistema.filas[i] + [sistema.vector[i]]
        for j in range(n + 1):
            if celdas[j] is None:
                cantidad += 1
                if len(listadas) < MAX_LISTADAS:
                    listadas.append([i + 1, j + 1])
    if cantidad == 0:
        return None
    nombres = ['a' + numeros.entero_a_texto(j + 1) for j in range(n)] + ['b']
    return Problema(r.ERROR_VALIDACION, r.CELDAS_VACIAS, '',
                    {'cantidad': cantidad, 'celdas': listadas, 'nombres': nombres})


# ---------------------------------------------------------------------------
# Simulador de carga
# ---------------------------------------------------------------------------

# Unidades de t y el período de la estacionalidad diaria en esa unidad
# (enteros exactos: un día).
UNIDADES_T = ('s', 'min', 'h')
_DIA = {'s': 86400.0, 'min': 1440.0, 'h': 24.0}
# Medio día en cada unidad (entero, para el mensaje): con un paso de medio
# día o más, la onda diaria no se puede representar (cada período tendría
# a lo sumo dos muestras y se confundiría con una onda más lenta).
_MEDIO_DIA = {'s': 43200, 'min': 720, 'h': 12}

# Resolución de t (el criterio para el paso constante): si 8·u·máx|t| > c·Δt,
# con u = 2⁻⁵³ y c = 10⁻³, los t no tienen resolución para ese paso (se repiten o el paso deja de ser constante).
C_RESOLUCION = 1e-3
_OCHO_U = racionales.a_double((1, 1 << 50))   # 8·u = 2⁻⁵⁰, exacto

# Tendencias.
TENDENCIA_NINGUNA = 'ninguna'
TENDENCIA_LINEAL = 'lineal'
TENDENCIA_EXPONENCIAL = 'exponencial'
TENDENCIAS = (TENDENCIA_NINGUNA, TENDENCIA_LINEAL, TENDENCIA_EXPONENCIAL)

# Nombres de las columnas que arma el simulador.
COLUMNA_T = 't'
COLUMNA_VALOR = 'valor'
COLUMNA_CONTADOR = 'contador'


class ParametrosCarga:
    """Parámetros del simulador ya leídos y controlados. En 'textos'
    quedan los textos y opciones que se usaron, tal como llegaron: van a la
    procedencia de la serie y a la exportación."""

    def __init__(self):
        self.puntos = 0               # cantidad de filas (entero)
        self.t0 = 0.0                 # t de la primera fila
        self.paso = 0.0               # Δt (> 0)
        self.unidad_t = 'min'         # 's', 'min' o 'h'
        self.unidad = ''              # unidad del valor (texto)
        self.base = 0.0
        self.tendencia = TENDENCIA_NINGUNA
        self.pendiente = 0.0          # lineal: por unidad de t
        self.tasa = 0.0               # exponencial: por unidad de t
        self.estacionalidad = False
        self.amplitud = 0.0           # ≥ 0
        self.fase = 0.0               # en unidades de t
        self.ruido = False
        self.desvio = 0.0             # ≥ 0
        self.semilla = 0              # entero de 0 a 2**64 − 1
        self.picos = []               # (inicio, fin, altura), fin = inicio + duración
        self.huecos = []              # (desde, hasta)
        self.contador = False
        self.reinicios = []           # t de cada reinicio
        self.textos = {}


def _opcion(pedido, clave, opciones):
    """La opción pedido[clave], que tiene que estar en opciones (si no, es
    un error de programación de la página: ValueError, "error interno")."""
    valor = pedido.get(clave)
    if valor not in opciones:
        raise ValueError('opción no válida en ' + clave)
    return valor


def _booleano(pedido, clave):
    """pedido[clave] como booleano (True o False; si no, ValueError)."""
    valor = pedido.get(clave)
    if valor is not True and valor is not False:
        raise ValueError('se esperaba true o false en ' + clave)
    return valor


def _lista(pedido, clave):
    """pedido[clave] como lista (si falta, lista vacía; si no es lista,
    ValueError)."""
    valor = pedido.get(clave, [])
    if not isinstance(valor, list):
        raise ValueError('se esperaba una lista en ' + clave)
    return valor


def _texto_de(origen, clave, campo):
    """El texto origen[clave] (si falta o no es texto, ValueError: error de
    programación de la página)."""
    valor = origen.get(clave)
    if not isinstance(valor, str):
        raise ValueError('falta el texto ' + campo)
    return valor


class _Lector:
    """Junta los problemas de la lectura de los parámetros, cada uno con su
    campo (el nombre con el que la página ubica el control)."""

    def __init__(self, separador):
        self.separador = separador
        self.problemas = []   # pares (campo, Problema)

    def numero(self, origen, clave, campo):
        """Lee un real del texto origen[clave]. Devuelve el float o None (y
        anota el problema). Los avisos de la lectura también se anotan."""
        lectura = numeros.leer_numero(_texto_de(origen, clave, campo), self.separador)
        for aviso in lectura.avisos:
            self.problemas.append((campo, aviso))
        if lectura.problema is not None:
            self.problemas.append((campo, lectura.problema))
            return None
        return lectura.valor

    def entero(self, origen, clave, campo):
        """Lee un entero del texto origen[clave] (o None, con el problema)."""
        lectura = numeros.leer_entero(_texto_de(origen, clave, campo))
        for aviso in lectura.avisos:
            self.problemas.append((campo, aviso))
        if lectura.problema is not None:
            self.problemas.append((campo, lectura.problema))
            return None
        return lectura.valor

    def fuera(self, campo, parametro, causa, extra):
        """Anota "parámetro fuera de rango"."""
        self.problemas.append((campo, fuera_de_rango(parametro, causa, extra)))


def _texto_largo(texto):
    """Problema "parámetro fuera de rango" de un texto que pasa de
    MAX_CARACTERES caracteres (variante largo, como en numeros.py)."""
    return Problema(r.ERROR_VALIDACION, r.FUERA_DE_RANGO, r.VARIANTE_LARGO,
                    {'causa': numeros.CAUSA_LARGO, 'tope': numeros.MAX_CARACTERES, 'largo': len(texto)})


def _campo(lista, indice, clave):
    """Nombre del campo de un elemento de una lista: 'picos.2.altura'."""
    return lista + '.' + numeros.entero_a_texto(indice) + '.' + clave


def leer_parametros_carga(pedido, separador):
    """Lee y controla los parámetros del simulador.

    pedido: dict con los textos de cada campo y las opciones:
      'puntos' (entero de 2 a MAX_FILAS), 't0', 'paso' (> 0),
      'unidad_t' ('s', 'min' o 'h'), 'unidad' (texto del valor, puede ser
      ''), 'base', 'tendencia' (TENDENCIAS) con 'pendiente' (lineal) o
      'tasa' (exponencial), 'estacionalidad' (booleano) con 'amplitud'
      (≥ 0) y 'fase', 'ruido' (booleano) con 'desvio' (≥ 0) y 'semilla'
      (entero de 0 a 2**64 − 1), 'picos' (lista de {'inicio', 'duracion'
      (> 0), 'altura'}), 'huecos' (lista de {'desde', 'hasta'}, con
      desde ≤ hasta), 'contador' (booleano) y 'reinicios' (lista de textos,
      los t de cada reinicio; solo con contador).
      Los campos que la opción elegida no usa no se leen.
    separador: el separador decimal de la página (',' o '.').
    Devuelve (ParametrosCarga, []) o (None, problemas), con problemas una
    lista de pares (campo, Problema): "número no válido" o "parámetro fuera
    de rango", y también los avisos de la lectura (bordes quitados,
    leído como 0), que no impiden simular (entonces vuelven junto con los
    parámetros)."""
    if separador not in numeros.SEPARADORES:
        raise ErrorDeUso('separador decimal no válido')
    lector = _Lector(separador)
    p = ParametrosCarga()
    # Opciones (las elige la página de una lista cerrada).
    p.unidad_t = _opcion(pedido, 'unidad_t', UNIDADES_T)
    p.tendencia = _opcion(pedido, 'tendencia', TENDENCIAS)
    p.estacionalidad = _booleano(pedido, 'estacionalidad')
    p.ruido = _booleano(pedido, 'ruido')
    p.contador = _booleano(pedido, 'contador')
    p.unidad = _texto_de(pedido, 'unidad', 'unidad')
    if len(p.unidad) > numeros.MAX_CARACTERES:
        lector.problemas.append(('unidad', _texto_largo(p.unidad)))
    # Cantidad de puntos: entero de 2 a MAX_FILAS.
    puntos = lector.entero(pedido, 'puntos', 'puntos')
    if puntos is not None:
        if puntos < 2 or puntos > MAX_FILAS:
            lector.fuera('puntos', PARAM_PUNTOS, CAUSA_ENTERO_ENTRE, {'minimo': 2, 'maximo': MAX_FILAS})
        p.puntos = puntos
    # t inicial y paso Δt > 0.
    t0 = lector.numero(pedido, 't0', 't0')
    paso = lector.numero(pedido, 'paso', 'paso')
    if paso is not None and not paso > 0.0:
        lector.fuera('paso', PARAM_PASO, CAUSA_POSITIVO, {})
    p.base = lector.numero(pedido, 'base', 'base')
    # Tendencia: solo se lee el coeficiente de la elegida.
    if p.tendencia == TENDENCIA_LINEAL:
        p.pendiente = lector.numero(pedido, 'pendiente', 'pendiente')
    elif p.tendencia == TENDENCIA_EXPONENCIAL:
        p.tasa = lector.numero(pedido, 'tasa', 'tasa')
    # Estacionalidad diaria: amplitud ≥ 0 y fase.
    if p.estacionalidad:
        p.amplitud = lector.numero(pedido, 'amplitud', 'amplitud')
        if p.amplitud is not None and p.amplitud < 0.0:
            lector.fuera('amplitud', PARAM_AMPLITUD, CAUSA_NO_NEGATIVO, {})
        p.fase = lector.numero(pedido, 'fase', 'fase')
    # Ruido gaussiano: desvío ≥ 0 y semilla de 0 a 2**64 − 1.
    if p.ruido:
        p.desvio = lector.numero(pedido, 'desvio', 'desvio')
        if p.desvio is not None and p.desvio < 0.0:
            lector.fuera('desvio', PARAM_DESVIO, CAUSA_NO_NEGATIVO, {})
        semilla = lector.entero(pedido, 'semilla', 'semilla')
        if semilla is not None:
            if semilla < 0 or semilla > SEMILLA_MAXIMA:
                lector.fuera('semilla', PARAM_SEMILLA, CAUSA_ENTERO_ENTRE, {'minimo': 0, 'maximo': SEMILLA_MAXIMA})
            p.semilla = semilla
    # Picos: inicio, duración > 0 y altura; el fin, inicio + duración, finito.
    picos = _lista(pedido, 'picos')
    if len(picos) > MAX_COMPONENTES:
        lector.fuera('picos', PARAM_PICOS, CAUSA_TOPE, {'cantidad': len(picos), 'tope': MAX_COMPONENTES})
        picos = []
    for k in range(len(picos)):
        if not isinstance(picos[k], dict):
            raise ValueError('pico no válido')
        indice = k + 1
        inicio = lector.numero(picos[k], 'inicio', _campo('picos', indice, 'inicio'))
        duracion = lector.numero(picos[k], 'duracion', _campo('picos', indice, 'duracion'))
        altura = lector.numero(picos[k], 'altura', _campo('picos', indice, 'altura'))
        if duracion is not None and not duracion > 0.0:
            lector.fuera(_campo('picos', indice, 'duracion'), PARAM_PICO_DURACION, CAUSA_POSITIVO, {'indice': indice})
            duracion = None
        if inicio is not None and duracion is not None and altura is not None:
            fin = inicio + duracion
            if not math.isfinite(fin):
                lector.fuera(_campo('picos', indice, 'duracion'), PARAM_PICO_DURACION, CAUSA_FIN_NO_FINITO,
                             {'indice': indice})
            else:
                p.picos.append((inicio, fin, altura))
    # Huecos: desde ≤ hasta.
    huecos = _lista(pedido, 'huecos')
    if len(huecos) > MAX_COMPONENTES:
        lector.fuera('huecos', PARAM_HUECOS, CAUSA_TOPE, {'cantidad': len(huecos), 'tope': MAX_COMPONENTES})
        huecos = []
    for k in range(len(huecos)):
        if not isinstance(huecos[k], dict):
            raise ValueError('hueco no válido')
        indice = k + 1
        desde = lector.numero(huecos[k], 'desde', _campo('huecos', indice, 'desde'))
        hasta = lector.numero(huecos[k], 'hasta', _campo('huecos', indice, 'hasta'))
        if desde is not None and hasta is not None:
            if desde > hasta:
                lector.fuera(_campo('huecos', indice, 'hasta'), PARAM_HUECO_HASTA, CAUSA_HUECO_INVERTIDO,
                             {'indice': indice})
            else:
                p.huecos.append((desde, hasta))
    # Reinicios del contador (solo con contador).
    if p.contador:
        reinicios = _lista(pedido, 'reinicios')
        if len(reinicios) > MAX_COMPONENTES:
            lector.fuera('reinicios', PARAM_REINICIOS, CAUSA_TOPE, {'cantidad': len(reinicios),
                                                                     'tope': MAX_COMPONENTES})
            reinicios = []
        for k in range(len(reinicios)):
            campo = 'reinicios.' + numeros.entero_a_texto(k + 1)
            # Cada reinicio es un texto suelto: se lee como el campo 'valor'
            # de un dict de un elemento, con el mismo lector.
            momento = lector.numero({'valor': reinicios[k]}, 'valor', campo)
            if momento is not None:
                p.reinicios.append(momento)
    p.t0 = t0
    p.paso = paso
    # Estacionalidad diaria: el paso tiene que ser menor que medio día.
    if p.estacionalidad and paso is not None and paso >= _MEDIO_DIA[p.unidad_t]:
        lector.fuera('paso', PARAM_PASO, CAUSA_SUBMUESTREO, {'limite': _MEDIO_DIA[p.unidad_t], 'unidad': p.unidad_t})
    # Resolución de t: con t₀, el paso y los puntos ya válidos.
    if t0 is not None and paso is not None and paso > 0.0 and 2 <= p.puntos <= MAX_FILAS:
        ultimo = t0 + (p.puntos - 1) * paso
        # Si el último t desborda, lo informa la simulación (desbordamiento
        # de t). Para eso, (puntos − 1)·Δt tiene que ser del orden de t₀, y
        # entonces el paso tiene resolución de sobra.
        if math.isfinite(ultimo):
            maximo = max(abs(t0), abs(ultimo))
            if _OCHO_U * maximo > C_RESOLUCION * paso:
                lector.fuera('paso', PARAM_PASO, CAUSA_SIN_RESOLUCION,
                             {'maximo': maximo, 'minimo': _OCHO_U * maximo / C_RESOLUCION})
    # Con algún error (no un aviso), no se simula.
    for campo, problema in lector.problemas:
        if problema.lista != r.ADVERTENCIA:
            return None, lector.problemas
    p.textos = _procedencia(pedido, p, separador)
    return p, lector.problemas


# Campos que el simulador siempre lee, y los que lee según la opción.
_CAMPOS_SIEMPRE = ('puntos', 't0', 'paso', 'unidad_t', 'unidad', 'base', 'tendencia', 'estacionalidad',
                   'ruido', 'contador', 'picos', 'huecos')


def _procedencia(pedido, p, separador):
    """Los textos y opciones que de verdad se usaron, tal como llegaron (la
    procedencia de una serie simulada): sin los campos que la opción
    elegida no lee (por ejemplo, la semilla sin ruido), y con el separador
    decimal con el que se escribieron, para volver a leerlos con el suyo."""
    usados = list(_CAMPOS_SIEMPRE)
    if p.tendencia == TENDENCIA_LINEAL:
        usados.append('pendiente')
    elif p.tendencia == TENDENCIA_EXPONENCIAL:
        usados.append('tasa')
    if p.estacionalidad:
        usados.extend(['amplitud', 'fase'])
    if p.ruido:
        usados.extend(['desvio', 'semilla'])
    if p.contador:
        usados.append('reinicios')
    procedencia = {}
    for clave in usados:
        if clave in pedido:
            procedencia[clave] = pedido[clave]
    # De cada pico y cada hueco, solo los campos que se leyeron (un campo
    # de más en el pedido no pasa a la procedencia ni a la exportación).
    for lista, claves in (('picos', ('inicio', 'duracion', 'altura')), ('huecos', ('desde', 'hasta'))):
        elementos = []
        for elemento in pedido[lista]:
            copia = {}
            for clave in claves:
                copia[clave] = elemento[clave]
            elementos.append(copia)
        procedencia[lista] = elementos
    procedencia['separador'] = separador
    return procedencia


class Simulacion:
    """Lo que devuelve simular_carga: la tabla (o None), el problema que
    cortó la simulación (o None) y, si es de un parámetro, su campo (el
    nombre con el que la página ubica el control; si no, '')."""

    def __init__(self, tabla, problema, campo=''):
        self.tabla = tabla
        self.problema = problema
        self.campo = campo


def _desborde(fila, t, componente):
    """"Desbordamiento o resultado no numérico" del simulador: la fila
    (desde 1), su t (o None si el que no es finito es t) y el componente."""
    datos = {'fila': fila, 'componente': componente}
    if t is not None:
        datos['t'] = t
    return Problema(r.MOTIVO_CORTE, r.DESBORDAMIENTO, r.VARIANTE_SIMULADOR, datos)


def simular_carga(p):
    """Genera la serie del simulador de carga. Es un generador: entrega
    (filas hechas, total) por cada fila y devuelve una Simulacion.

    Para la fila k (k = 0 … puntos − 1), con d = k·Δt y t = t₀ + d (la
    convención a + i·h, sin acumular pasos):
      tendencia:  base (ninguna), base + pendiente·d (lineal) o
                  base·e^(tasa·d) (exponencial);
      estacional: amplitud·sen(2π·(t − fase)/P), con P un día en la unidad
                  de t (86400 s, 1440 min o 24 h);
      picos:      + altura si inicio ≤ t < inicio + duración (un pulso
                  rectangular), en el orden de la lista;
      ruido:      + desvío·z, con z la normal siguiente de Box-Muller.
    valor = (((tendencia + estacional) + pico₁ + … + picoₘ) + ruido), sumado
    en ese orden. Un componente que no se eligió no se calcula: sin
    estacionalidad, ruido ni tendencia exponencial, la serie no usa
    funciones inexactas y da los mismos bits en cualquier entorno.
    Huecos: si desde ≤ t ≤ hasta para algún hueco, la medición se pierde (la
    celda queda vacía, None; la tasa verdadera sigue contando en el
    contador).
    Contador (opcional): C₀ = 0 y Cₖ = Cₖ₋₁ + valorₖ₋₁·Δt (lo que se contó
    en [tₖ₋₁, tₖ) con la tasa de la fila anterior). En la primera fila con
    t ≥ un reinicio, el contador vuelve a 0. Un contador no puede bajar por
    sí solo: si la tasa simulada da negativa en alguna fila, la simulación
    se corta con "parámetro fuera de rango" (causa tasa negativa).
    Las comparaciones con los t de picos, huecos y reinicios son exactas: son
    los momentos que elige el usuario. Cada pico y cada hueco tiene que caer
    en al menos una fila, y cada reinicio en una fila después de la primera
    (en la primera el contador ya vale 0): si no, no tendría ningún efecto,
    y eso se informa como "parámetro fuera de rango" (causa sin filas) en
    vez de pasar en silencio. Dos reinicios que caen en la misma fila son
    un solo reinicio.
    Si un t, un componente o el valor no es finito, se corta con
    "desbordamiento o resultado no numérico" (variante del simulador)."""
    total = p.puntos
    columna_t = Columna(COLUMNA_T, p.unidad_t)
    columna_valor = Columna(COLUMNA_VALOR, p.unidad)
    columna_contador = Columna(COLUMNA_CONTADOR, '') if p.contador else None
    if columna_contador is not None:
        # Marcada como contador: el CSV y el proyecto lo guardan.
        columna_contador.contador = True
    normales = Normales(Pcg32(p.semilla)) if p.ruido else None
    periodo = _DIA[p.unidad_t]
    # Reinicios ordenados (con el índice como desempate) y el próximo a usar.
    reinicios = sorted([(p.reinicios[k], k) for k in range(len(p.reinicios))])
    proximo = 0
    # Qué picos, huecos y reinicios tuvieron efecto en alguna fila.
    picos_usados = [False] * len(p.picos)
    huecos_usados = [False] * len(p.huecos)
    reinicios_usados = [False] * len(p.reinicios)
    contador = 0.0
    anterior = None   # valor de la fila anterior (para el contador)
    for k in range(total):
        fila = k + 1
        # d = k·Δt (k ≤ 10.000, exacto como double) y t = t₀ + d.
        d = k * p.paso
        t = p.t0 + d
        if not math.isfinite(t):
            return Simulacion(None, _desborde(fila, None, COMPONENTE_T))
        # Tendencia.
        if p.tendencia == TENDENCIA_LINEAL:
            tendencia = p.base + p.pendiente * d
        elif p.tendencia == TENDENCIA_EXPONENCIAL:
            # Como en el intérprete: se atrapan ArithmeticError y
            # ValueError (exp desbordado da OverflowError en CPython) y
            # después se controla que el resultado sea finito.
            try:
                tendencia = p.base * inexactas.exponencial(p.tasa * d)
            except (ArithmeticError, ValueError):
                return Simulacion(None, _desborde(fila, t, COMPONENTE_TENDENCIA))
        else:
            tendencia = p.base
        if not math.isfinite(tendencia):
            return Simulacion(None, _desborde(fila, t, COMPONENTE_TENDENCIA))
        valor = tendencia
        # Estacionalidad diaria: (t − fase)/P y después el ángulo 2π·(…).
        # El ángulo siempre es finito: con estacionalidad, Δt < medio día y
        # la resolución (8·u·máx|t| ≤ 10⁻³·Δt) dejan |t| < 5·10¹⁶, así que
        # |t − fase| no pasa del mayor double (sumar 5·10¹⁶ a un número
        # cercano a 1,8·10³⁰⁸ no lo cambia), y dividido por P ≥ 24 y
        # multiplicado por 2π sigue siendo finito. Un valor que desborda lo
        # atrapa el control del valor, más abajo.
        if p.estacionalidad:
            angulo = _DOS_PI * ((t - p.fase) / periodo)
            valor = valor + p.amplitud * inexactas.seno(angulo)
        # Picos rectangulares, en el orden de la lista.
        for j in range(len(p.picos)):
            inicio, fin, altura = p.picos[j]
            if inicio <= t < fin:
                valor = valor + altura
                picos_usados[j] = True
        # Ruido gaussiano.
        if normales is not None:
            valor = valor + p.desvio * normales.siguiente()
        if not math.isfinite(valor):
            return Simulacion(None, _desborde(fila, t, COMPONENTE_VALOR))
        # Contador: suma lo contado en [tₖ₋₁, tₖ) y vuelve a 0 en un reinicio.
        if columna_contador is not None:
            if valor < 0.0:
                return Simulacion(None, fuera_de_rango(PARAM_SERIE, CAUSA_TASA_NEGATIVA,
                                                       {'fila': fila, 't': t, 'valor': valor}))
            if anterior is not None:
                contador = contador + anterior * p.paso
            reinicia = False
            while proximo < len(reinicios) and t >= reinicios[proximo][0]:
                reinicia = True
                # En la primera fila no tiene efecto: el contador ya vale 0.
                reinicios_usados[reinicios[proximo][1]] = fila > 1
                proximo += 1
            if reinicia:
                contador = 0.0
            if not math.isfinite(contador):
                return Simulacion(None, _desborde(fila, t, COMPONENTE_CONTADOR))
        anterior = valor
        # Hueco: la medición de esta fila se pierde (celda vacía).
        perdida = False
        for j in range(len(p.huecos)):
            desde, hasta = p.huecos[j]
            if desde <= t <= hasta:
                perdida = True
                huecos_usados[j] = True
        columna_t.agregar(t, None, ORIGEN_SIMULADO)
        columna_valor.agregar(None if perdida else valor, None, ORIGEN_SIMULADO)
        if columna_contador is not None:
            columna_contador.agregar(None if perdida else contador, None, ORIGEN_SIMULADO)
        yield fila, total
    # Un pico, un hueco o un reinicio sin efecto se informa (el primero).
    primero = columna_t.valores[0]
    ultimo = columna_t.valores[total - 1]
    for usados, parametro, campo in ((picos_usados, PARAM_PICO, 'picos.{}.inicio'),
                                     (huecos_usados, PARAM_HUECO, 'huecos.{}.desde'),
                                     (reinicios_usados, PARAM_REINICIO, 'reinicios.{}')):
        for j in range(len(usados)):
            if not usados[j]:
                indice = numeros.entero_a_texto(j + 1)
                return Simulacion(None, fuera_de_rango(parametro, CAUSA_SIN_FILAS,
                                                       {'indice': j + 1, 'primero': primero, 'ultimo': ultimo}),
                                  campo.replace('{}', indice))
    columnas = [columna_t, columna_valor]
    if columna_contador is not None:
        columnas.append(columna_contador)
    # La procedencia: los parámetros que se usaron, tal como se escribieron.
    for columna in columnas:
        columna.procedencias[ORIGEN_SIMULADO] = p.textos
    return Simulacion(Tabla(TIPO_SERIE, columnas), None)


# ---------------------------------------------------------------------------
# Lectura de una tabla escrita o pegada
# ---------------------------------------------------------------------------

class LecturaDeTabla:
    """Lo que devuelve leer_tabla.

    tabla: la Tabla leída (o None si pasa de los topes);
    problemas: lista de (fila, columna, Problema) de las celdas, contadas
               desde 1 (fila 0 y columna 0 si el problema es de toda la
               tabla, como un tope): primero los errores ("número no
               válido") y después los avisos de la lectura, a lo sumo
               MAX_LISTADAS de cada uno, para que los avisos no tapen la
               ubicación de los errores;
    omitidos: cuántos problemas de celdas no se listaron (de los dos);
    controles: los Problemas de los controles de los datos (celdas vacías o no
               numéricas, posibles reinicios, x muy cercanas)."""

    def __init__(self, tabla, problemas, omitidos, controles):
        self.tabla = tabla
        self.problemas = problemas
        self.omitidos = omitidos
        self.controles = controles


def _es_vacia(texto):
    """True si la celda no tiene nada más que espacios, tabulaciones o
    saltos de línea ASCII (los bordes de numeros.BORDES)."""
    return len(texto.strip(numeros.BORDES)) == 0


def _revisar_forma(columnas):
    """Controla la forma que manda la página (si no, ValueError: error de
    programación, "error interno"): una lista de al menos dos columnas, cada
    una con nombre, unidad y contador, y celdas y orígenes del mismo largo."""
    if not isinstance(columnas, list) or len(columnas) < 2:
        raise ValueError('una tabla necesita al menos dos columnas')
    largo = None
    for columna in columnas:
        if not isinstance(columna, dict):
            raise ValueError('columna no válida')
        _texto_de(columna, 'nombre', 'nombre')
        _texto_de(columna, 'unidad', 'unidad')
        _booleano(columna, 'contador')
        celdas = _lista(columna, 'celdas')
        origenes = _lista(columna, 'origenes')
        if len(origenes) != len(celdas):
            raise ValueError('celdas y orígenes de distinto largo')
        if largo is None:
            largo = len(celdas)
        elif len(celdas) != largo:
            raise ValueError('columnas de distinto largo')
    return largo


def leer_tabla(columnas, separador, tipo):
    """Lee una tabla escrita o pegada: cada celda con la gramática estricta
    de numeros.py y el separador decimal de la página, sin rellenar ni
    corregir nada. Es un generador: entrega (filas leídas, total) por fila y
    devuelve una LecturaDeTabla.

    columnas: lista de dicts con 'nombre', 'unidad', 'contador' (True si
      es un contador acumulado, para el control de reinicios), 'celdas' (los
      textos tal como se escribieron) y 'origenes' (uno de ORIGENES por
      celda: lo decide la página, por ejemplo 'medido' o 'importado');
    separador: ',' o '.';
    tipo: TIPO_SERIE o TIPO_XY (en la tabla x-y, la primera columna se
      controla con "x muy cercanas").
    Los topes se controlan antes de leer: con más de MAX_FILAS filas
    o MAX_COLUMNAS columnas, o con un nombre o una unidad de más de
    MAX_CARACTERES caracteres, no se lee nada. Una celda vacía (o solo con
    espacios) queda vacía, sin texto original; una que no es un número
    también queda vacía, pero guarda su texto y su problema."""
    if separador not in numeros.SEPARADORES:
        raise ErrorDeUso('separador decimal no válido')
    if tipo not in TIPOS_DE_TABLA:
        raise ValueError('tipo de tabla desconocido')
    filas = _revisar_forma(columnas)
    for columna in columnas:
        for origen in columna['origenes']:
            if origen not in ORIGENES:
                raise ValueError('origen desconocido')
    # Topes antes de leer: una tabla enorme no se recorre.
    if len(columnas) > MAX_COLUMNAS:
        return LecturaDeTabla(None, [(0, 0, fuera_de_rango(PARAM_COLUMNAS, CAUSA_TOPE,
                                                           {'cantidad': len(columnas), 'tope': MAX_COLUMNAS}))],
                              0, [])
    if filas > MAX_FILAS:
        return LecturaDeTabla(None, [(0, 0, fuera_de_rango(PARAM_FILAS, CAUSA_TOPE,
                                                           {'cantidad': filas, 'tope': MAX_FILAS}))], 0, [])
    # Nombres y unidades: a lo sumo MAX_CARACTERES caracteres, como todo
    # texto. El problema va en la fila 0 de esa columna.
    largos = []
    for j in range(len(columnas)):
        for clave in ('nombre', 'unidad'):
            texto = columnas[j][clave]
            if len(texto) > numeros.MAX_CARACTERES:
                largos.append((0, j + 1, _texto_largo(texto)))
    if len(largos) > 0:
        return LecturaDeTabla(None, largos, 0, [])
    leidas = [Columna(c['nombre'], c['unidad']) for c in columnas]
    for j in range(len(columnas)):
        leidas[j].contador = columnas[j]['contador']
    errores = []
    avisos = []
    omitidos = 0
    for i in range(filas):
        for j in range(len(columnas)):
            texto = columnas[j]['celdas'][i]
            if not isinstance(texto, str):
                raise ValueError('celda que no es texto')
            origen = columnas[j]['origenes'][i]
            # Vacía: sin valor y sin texto original.
            if _es_vacia(texto):
                leidas[j].agregar(None, None, origen)
                continue
            lectura = numeros.leer_numero(texto, separador)
            # Los problemas de la celda, con su ubicación: hasta MAX_LISTADAS
            # errores y MAX_LISTADAS avisos; los demás solo se cuentan.
            if lectura.problema is not None:
                if len(errores) < MAX_LISTADAS:
                    errores.append((i + 1, j + 1, lectura.problema))
                else:
                    omitidos += 1
            for aviso in lectura.avisos:
                if len(avisos) < MAX_LISTADAS:
                    avisos.append((i + 1, j + 1, aviso))
                else:
                    omitidos += 1
            leidas[j].agregar(lectura.valor, (texto, separador), origen)
        yield i + 1, filas
    tabla = Tabla(tipo, leidas)
    controles = []
    vacias = celdas_vacias(tabla)
    if vacias is not None:
        controles.append(vacias)
    for j in range(len(columnas)):
        if leidas[j].contador:
            reinicio = reinicios_de_contador(leidas[j])
            if reinicio is not None:
                controles.append(reinicio)
    if tipo == TIPO_XY:
        cercanas = x_muy_cercanas(leidas[0])
        if cercanas is not None:
            controles.append(cercanas)
    return LecturaDeTabla(tabla, errores + avisos, omitidos, controles)
