# resultado.py — Modelo Resultado y las cuatro listas cerradas.
#
# Qué hace:
#   - define los códigos de las cuatro listas cerradas (motivo_corte,
#     error_validacion, no_calculable y advertencias), con el nombre
#     completo, que es el que se muestra en pantalla y el que usan los casos
#     de prueba;
#   - registra cada ítem con la fase (el grupo de métodos) que lo
#     implementa. Una variante de otro grupo va por separado, con el suyo
#     (por ejemplo, "divisor cero" con f' en ENL y con aᵢᵢ en SEL); la
#     prueba de la CI exige un caso por ítem desde que su fase está en
#     FASES_CERRADAS (tests/fases.py);
#   - define la clase Resultado con sus campos.
# Usa solo lo que trae MicroPython (sin dataclasses ni enum).

# Nombres de las cuatro listas (las claves del registro).
MOTIVO_CORTE = 'motivo_corte'
ERROR_VALIDACION = 'error_validacion'
NO_CALCULABLE = 'no_calculable'
ADVERTENCIA = 'advertencias'

# ---------------------------------------------------------------------------
# Códigos (nombre completo)
# ---------------------------------------------------------------------------

# motivo_corte
CALCULO_COMPLETO = 'cálculo completo'
CONVERGIO = 'convergió'
RAIZ_EXACTA = 'raíz exacta'
MAXIMO_ITERACIONES = 'máximo de iteraciones alcanzado sin converger'
DIVISOR_CERO = 'divisor cero'
PIVOTE_NULO = 'pivote nulo'
NINGUNA_CIFRA = 'no se puede garantizar ninguna cifra'
FUERA_DEL_DOMINIO = 'fuera del dominio'
DESBORDAMIENTO = 'desbordamiento o resultado no numérico'
MEMORIA_INSUFICIENTE = 'memoria insuficiente'
ERROR_INTERNO = 'error interno'

# error_validacion
SIN_CAMBIO_DE_SIGNO = 'sin cambio de signo en [a, b]'
NUMERO_NO_VALIDO = 'número no válido'
EXPRESION_NO_VALIDA = 'expresión no válida'
X_REPETIDAS = 'x repetidas'
ABSCISAS_DESORDENADAS = 'abscisas que no están en orden estrictamente creciente'
PASO_NO_CONSTANTE = 'paso no constante'
N_IMPAR = 'Simpson 1/3 compuesto con n impar'
LOGARITMO_NO_POSITIVO = 'logaritmo de un valor no positivo'
RED_INVALIDA = 'red con probabilidades inválidas, con una salida positiva demasiado chica o con nodos sin salida'
HIPOTESIS_NO_CUMPLIDAS = 'hipótesis del problema no cumplidas'
FUERA_DE_RANGO = 'parámetro fuera de rango'
DATOS_INSUFICIENTES = 'datos insuficientes'
PUNTO_AMBIGUO = 'punto ambiguo'
FUERA_DEL_RANGO_MEDIDO = 'fuera del rango medido'
CELDAS_VACIAS = 'celdas vacías o no numéricas'
# Un CSV que no se puede leer como tabla (comillas sin cerrar, filas con
# distinta cantidad de campos, separadores que no se pueden confirmar). La causa va en los datos del
# Problema (motor/problemas.py).
CSV_MAL_FORMADO = 'CSV mal formado'
# Avisos de la exportación para Excel y de un CSV del sitio que se volvió a
# guardar desde Excel.
CSV_GUARDADO_DESDE_EXCEL = 'CSV del sitio guardado desde Excel'
REDONDEADOS_PARA_EXCEL = 'valores redondeados a 15 cifras para Excel'
FUERA_DE_EXCEL = 'valores que Excel no lee como número'
# Un proyecto .json que no se puede abrir (no es JSON, no es un proyecto del
# sitio, un campo que no tiene la forma del formato). La causa va en los datos del Problema.
PROYECTO_MAL_FORMADO = 'proyecto mal formado'

# no_calculable
SIN_RHO = 'no se pudo calcular ρ(T)'
SIN_FERR = 'no se pudo estimar el error (FERR)'
SIN_H_OPTIMO = 'h óptimo no definido: con M = 0 no hay error de truncamiento'
SIN_SKEEL = 'no se pudo calcular el número de condición de Skeel'
SIN_COEFICIENTES_ORIGINALES = 'coeficientes en las unidades originales no representables'
SIN_OMEGA_OPTIMO = 'ω óptimo no disponible'
SIN_ORDEN = 'no se puede estimar el orden α'
SIN_DISTANCIA = 'no se puede estimar la distancia a la raíz'

# Variantes que usan los Problemas del motor (motor/problemas.py), con el
# mismo texto que en el registro de abajo.
VARIANTE_LARGO = 'largo de expresiones y números'
VARIANTE_INTERPRETE = 'intérprete'
VARIANTE_CARGA = 'semilla y topes de datos'
# El simulador de carga puede desbordar con parámetros válidos (una
# tendencia exponencial larga, un desvío enorme).
VARIANTE_SIMULADOR = 'simulador de carga'

# advertencias (las de los datos coinciden con los avisos de numeros.py)
LEIDO_COMO_CERO = 'número distinto de 0 leído como 0'
LEIDO_COMO_SUBNORMAL = 'número leído como subnormal (con menos precisión)'
BORDES_QUITADOS = 'espacios de los bordes quitados'
X_MUY_CERCANAS = 'x muy cercanas'
REINICIO_CONTADOR = 'posible reinicio de un contador'
DERIVADA_NO_COINCIDE = 'derivada escrita que no coincide con la numérica'
PUNTOS_OMITIDOS = 'puntos omitidos en el chequeo de la derivada'
M_ESTIMADA = 'M estimada por muestreo (estimación, no cota)'
CERO_A_LA_CERO = '0^0 tomado como 1 por convención'
COTA_BISECCION = 'cota de bisección mayor que el máximo de iteraciones'
DOS_EXTREMOS_RAIZ = 'los dos extremos son raíz'
HIPOTESIS_PUNTO_FIJO = 'hipótesis de punto fijo que no se cumplen en algún punto de la muestra'
RAICES_SIN_DETECTAR = 'raíces que pueden quedar sin detectar entre dos muestras del tanteo'
DISCO_SE_LLENA = 'el disco se llena aun sin crecimiento'
EXTRAPOLACION_TENDENCIA = 'extrapolación de la tendencia'
X1_CERO_RELATIVO = 'x₁ = 0 con el criterio relativo'
RHO_MAYOR_QUE_1 = 'ρ(T) ≥ 1: no se espera convergencia'
NO_DIAGONAL_DOMINANTE = 'la matriz no es estrictamente diagonal dominante por filas'
RUNGE = 'Runge'
EXTRAPOLACION = 'extrapolación'
SUBDESBORDAMIENTO = 'subdesbordamiento'
PIVOTE_CHICO = 'pivote chico respecto de su fila'
CONVERGENCIA_DUDOSA = 'convergencia dudosa'
POSIBLE_POLO = 'posible discontinuidad o polo'
POCAS_CIFRAS = 'pocas cifras confiables'
ERROR_MAYOR_QUE_EMA = 'error estimado mayor que el EMA'


class Item:
    """Un ítem de una lista cerrada: la lista, el código, la variante (''
    si no tiene) y la fase que lo implementa."""

    def __init__(self, lista, codigo, variante, fase):
        self.lista = lista
        self.codigo = codigo
        self.variante = variante
        self.fase = fase

    def clave(self):
        """Clave única del ítem: lista, código y variante."""
        return (self.lista, self.codigo, self.variante)


def _items(lista, filas):
    """Arma los ítems de una lista a partir de filas (código, variante, fase)."""
    return [Item(lista, codigo, variante, fase) for codigo, variante, fase in filas]


# ---------------------------------------------------------------------------
# Registro: cada ítem con su fase (0 cimientos, 1 carga de datos, 2 ENL,
# 3 laboratorio de precisión, 4 SEL, 5 interpolación y mínimos cuadrados,
# 6 diferenciación e integración, 7 EDO)
# ---------------------------------------------------------------------------

REGISTRO = (
    _items(MOTIVO_CORTE, [
        (CALCULO_COMPLETO, 'métodos directos de SEL', 4),
        (CALCULO_COMPLETO, 'interpolación y ajustes', 5),
        (CALCULO_COMPLETO, 'derivación e integración', 6),
        (CALCULO_COMPLETO, 'EDO hasta el final del intervalo', 7),
        (CONVERGIO, 'ENL', 2),
        (CONVERGIO, 'SEL', 4),
        (CONVERGIO, 'circuito RL de EDO 2026', 7),
        (RAIZ_EXACTA, '', 2),
        (MAXIMO_ITERACIONES, 'ENL', 2),
        (MAXIMO_ITERACIONES, 'SEL', 4),
        (DIVISOR_CERO, "f'(x) = 0", 2),
        (DIVISOR_CERO, "(f')² − f·f'' = 0", 2),
        (DIVISOR_CERO, 'f(x₁) = f(x₀)', 2),
        (DIVISOR_CERO, 'xᵣ = 0', 2),
        (DIVISOR_CERO, 'aᵢᵢ = 0', 4),
        (PIVOTE_NULO, '', 4),
        (NINGUNA_CIFRA, 'SEL', 4),
        (NINGUNA_CIFRA, 'ecuaciones normales', 5),
        (FUERA_DEL_DOMINIO, VARIANTE_INTERPRETE, 0),
        (FUERA_DEL_DOMINIO, 'ENL', 2),
        (DESBORDAMIENTO, VARIANTE_INTERPRETE, 0),
        (DESBORDAMIENTO, 'intermedios de ENL', 2),
        (DESBORDAMIENTO, 'intermedios de SEL', 4),
        # Las variantes de los motores de interpolación, de derivación e
        # integración y de EDO.
        (DESBORDAMIENTO, 'interpolación y ajustes', 5),
        (DESBORDAMIENTO, 'intermedios de derivación e integración', 6),
        (DESBORDAMIENTO, 'intermedios de EDO', 7),
        (DESBORDAMIENTO, VARIANTE_SIMULADOR, 1),
        # Los da el worker (ui/despachador.py).
        (MEMORIA_INSUFICIENTE, '', 1),
        (ERROR_INTERNO, '', 1),
    ])
    + _items(ERROR_VALIDACION, [
        (SIN_CAMBIO_DE_SIGNO, '', 2),
        (NUMERO_NO_VALIDO, '', 0),
        (EXPRESION_NO_VALIDA, '', 0),
        (X_REPETIDAS, '', 5),
        (ABSCISAS_DESORDENADAS, 'splines', 5),
        (ABSCISAS_DESORDENADAS, 'reglas compuestas y derivación', 6),
        (ABSCISAS_DESORDENADAS, 'serie P(t)', 7),
        (PASO_NO_CONSTANTE, '', 6),
        (N_IMPAR, '', 6),
        (LOGARITMO_NO_POSITIVO, '', 5),
        (RED_INVALIDA, '', 4),
        (HIPOTESIS_NO_CUMPLIDAS, '', 2),
        (FUERA_DE_RANGO, VARIANTE_LARGO, 0),
        (FUERA_DE_RANGO, VARIANTE_CARGA, 1),
        (FUERA_DE_RANGO, 'ENL', 2),
        (FUERA_DE_RANGO, 'k dígitos', 3),
        (FUERA_DE_RANGO, 'SEL', 4),
        (FUERA_DE_RANGO, 'interpolación y ajustes', 5),
        (FUERA_DE_RANGO, 'derivación, integración y cotas', 6),
        (FUERA_DE_RANGO, 'EDO', 7),
        (DATOS_INSUFICIENTES, 'mínimos cuadrados', 5),
        (DATOS_INSUFICIENTES, 'derivación', 6),
        (PUNTO_AMBIGUO, '', 6),
        (FUERA_DEL_RANGO_MEDIDO, '', 7),
        (CELDAS_VACIAS, '', 1),
        (CSV_MAL_FORMADO, '', 1),
        (PROYECTO_MAL_FORMADO, '', 1),
    ])
    + _items(NO_CALCULABLE, [
        (SIN_RHO, '', 4),
        (SIN_FERR, '', 4),
        (SIN_H_OPTIMO, '', 6),
        (SIN_SKEEL, '', 4),
        (SIN_COEFICIENTES_ORIGINALES, '', 5),
        (SIN_OMEGA_OPTIMO, '', 4),
        (SIN_ORDEN, '', 2),
        (SIN_DISTANCIA, '', 2),
    ])
    + _items(ADVERTENCIA, [
        (LEIDO_COMO_CERO, '', 0),
        (LEIDO_COMO_SUBNORMAL, '', 0),
        (BORDES_QUITADOS, '', 0),
        (X_MUY_CERCANAS, '', 1),
        (REINICIO_CONTADOR, '', 1),
        (CSV_GUARDADO_DESDE_EXCEL, '', 1),
        (REDONDEADOS_PARA_EXCEL, '', 1),
        (FUERA_DE_EXCEL, '', 1),
        (DERIVADA_NO_COINCIDE, '', 2),
        (PUNTOS_OMITIDOS, '', 2),
        (M_ESTIMADA, '', 6),
        (CERO_A_LA_CERO, '', 0),
        (COTA_BISECCION, '', 2),
        (DOS_EXTREMOS_RAIZ, '', 2),
        (HIPOTESIS_PUNTO_FIJO, '', 2),
        (RAICES_SIN_DETECTAR, '', 2),
        (DISCO_SE_LLENA, '', 2),
        (EXTRAPOLACION_TENDENCIA, '', 2),
        (X1_CERO_RELATIVO, '', 2),
        (RHO_MAYOR_QUE_1, '', 4),
        (NO_DIAGONAL_DOMINANTE, '', 4),
        (RUNGE, '', 5),
        (EXTRAPOLACION, '', 5),
        (SUBDESBORDAMIENTO, '', 3),
        (PIVOTE_CHICO, '', 4),
        (CONVERGENCIA_DUDOSA, '', 2),
        (POSIBLE_POLO, '', 2),
        (POCAS_CIFRAS, 'métodos directos', 4),
        (POCAS_CIFRAS, 'ecuaciones normales', 5),
        (ERROR_MAYOR_QUE_EMA, '', 4),
    ])
)


def items_de_fase(fase):
    """Ítems del registro que implementa la fase dada."""
    return [item for item in REGISTRO if item.fase == fase]


class Resultado:
    """Resultado de un método. Los campos con lista cerrada guardan
    códigos de este módulo, nunca texto armado aparte."""

    def __init__(self, metodo, fuente_formula, version_motor):
        self.metodo = metodo                      # nombre del método
        self.fuente_formula = fuente_formula      # de qué parte del material sale
        self.version_motor = version_motor        # commit del motor
        self.entradas = []                        # texto original, separador y valor interpretado
        self.transformaciones = []                # por ejemplo, el cambio de escala
        self.parametros = {}                      # EMA, criterio, comparación, máximo, modo…
        self.columnas = []                        # nombres de columna como en las planillas
        self.filas = []                           # tabla de iteraciones
        self.motivo_corte = None                  # código de MOTIVO_CORTE y su detalle
        self.error_validacion = None              # código de ERROR_VALIDACION y su detalle
        self.no_calculable = []                   # códigos de NO_CALCULABLE con su detalle
        self.advertencias = []                    # códigos de ADVERTENCIA con su detalle
        self.verificaciones = {}                  # f(x*), δ, residuo, FERR, error real…
