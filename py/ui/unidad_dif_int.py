# unidad_dif_int.py — Conector de la unidad de diferenciación e integración
# numéricas (Unidad 5): entre la página
# dif_int.html y el motor motor/dif_int.py.
#
# Qué hace: registra la operación 'dif_int' en el despachador. Su pedido
# lleva los textos del formulario de dif_int.html (la página manda todos los
# campos; cada método lee los suyos):
#   separador:  ',' o '.' (el de la página);
#   metodo:     uno de los de METODOS (el <select name="metodo">);
#   derivación: x e y (la tabla, dos listas), f (la función, con la variable
#               x), puntos (2, 3 o 5, por posición), formula (en un punto),
#               x0 y h (el punto y el paso), exacta (f' exacta, opcional),
#               exacta_segunda (f'' exacta, opcional: solo con la fórmula de
#               la derivada segunda), contador ('si' o 'no': avisa si el
#               contador baja) y umbral (opcional: desde qué tasa se decide
#               algo). contador también en la derivada en un punto desde la
#               tabla;
#   integración: xi e yi (la tabla), fi (la función), a, b y n, y exacto (el
#               valor exacto de la integral, opcional, sin variables).
# La respuesta es la de ui/vista.py (problemas, destacado, decisión, tabla,
# gráfico y pasos de la animación), que dibuja js/unidad.js.
#
# Los Problemas del motor traen en datos['campo'] el parámetro que los
# causó; los que en la página se llaman de otra manera se traducen con
# TRADUCCIONES antes de mostrarlos (las tablas de la integración son xi e
# yi, porque el ejemplo integra otra tabla: la velocidad, no el contador).
# Los textos de los problemas de esta unidad que el catálogo no tenía se
# registran acá.
#
# Situación de Sistemas: la tasa de un respaldo nocturno desde el contador
# de la interfaz (derivada) y el volumen transferido para el cupo mensual
# (integral). La animación sale de la tabla calculada.

from motor import dif_int, expresiones, numeros
from motor import resultado as r
from motor.ieee754 import es_finito

from . import catalogo, despachador, sello, vista

# Variables que admiten las funciones (f, fi y las derivadas exactas).
VARIABLES = ('x',)
# El valor exacto de la integral es un número: una expresión sin variables.
SIN_VARIABLES = ()

# Puntos de la curva de una función en el fondo del gráfico.
PUNTOS_DE_LA_CURVA = 200
# Con más filas que estas, los puntos de la tabla no se dibujan uno por uno
# (queda la línea que los une).
MAX_PUNTOS_DIBUJADOS = 200
# Vértices del área ya sumada como máximo (se toman repartidos; solo dibujo).
MAX_VERTICES_ACUMULADA = 200
# Muestras de cada parábola de Simpson en el dibujo, y cuántos puntos en
# total como máximo (con más parábolas, se dibujan como segmentos).
MUESTRAS_PARABOLA = 12
MAX_PUNTOS_PARABOLAS = 2400

# Cifras de los valores en el texto de la decisión (el destacado tiene todas):
# con 6, hasta 999 999 se escriben sin notación científica.
CIFRAS_DECISION = 6

# El umbral del ejemplo (MB/s): el 80 % del enlace de 100 Mbit/s = 12,5 MB/s.
# La decisión nombra ese 80 % solo con este umbral.
UMBRAL_EJEMPLO = 10.0

# La decisión con el volumen: la copia de una noche, por 30 noches, contra
# el cupo mensual de 1 TB (1000 GB, como lo cuentan los proveedores). Desde
# el 80 % del cupo se dice que se acerca.
NOCHES = 30
CUPO_GB = 1000.0
CERCA_DEL_CUPO = 0.8

# El ejemplo de dif_int.html, el que tiene la página al abrir (la prueba
# controla que sea el mismo; las expresiones, escritas con punto decimal).
# Una exacta del ejemplo vale solo para los datos del ejemplo: si se cambia
# la tabla, la función o [a, b] y queda la exacta del ejemplo, no se compara
# (el error sería contra otro problema) y se avisa. x₀, h y n no cuentan: la
# exacta de una derivada es una función de x, que vale en cualquier x₀, y la
# integral exacta no depende del paso; cambiarlos es el experimento que
# propone la página (el error según h o n).
EJEMPLO_X = [0.0, 300.0, 600.0, 900.0, 1200.0, 1500.0, 1800.0, 2100.0, 2400.0, 2700.0, 3000.0, 3300.0, 3600.0]
EJEMPLO_Y = [5130482.117, 5131185.219, 5132910.121, 5135254.776, 5137975.330, 5140923.878, 5144010.712,
             5147181.420, 5150403.000, 5153655.436, 5156926.587, 5160209.090, 5163498.477]
EJEMPLO_F = '5130482.117 + 11*(x - 600*(1 - exp(-x/600)))'
EJEMPLO_EXACTA = '11*(1 - exp(-x/600))'
EJEMPLO_EXACTA_SEGUNDA = '11/600*exp(-x/600)'
EJEMPLO_XI = EJEMPLO_X
EJEMPLO_YI = [0.000, 4.328, 6.953, 8.546, 9.511, 10.097, 10.452, 10.668, 10.799, 10.878, 10.926, 10.955, 10.973]
EJEMPLO_FI = '11*(1 - exp(-x/600))'
EJEMPLO_A = 0.0
EJEMPLO_B = 3600.0
EJEMPLO_EXACTO = '11*(3600 - 600*(1 - exp(-6)))'

# Cómo se nombra cada campo de exacta en el aviso de la exacta del ejemplo.
NOMBRES_DE_EXACTAS = {
    'exacta': 'La derivada exacta',
    'exacta_segunda': 'La derivada segunda exacta',
    'exacto': 'La integral exacta',
}

# Opciones de los <select> de dif_int.html.
PUNTOS = {'2': 2, '3': 3, '5': 5}
FORMULAS = {
    '2': dif_int.FORMULA_2,
    '3-no-centrada': dif_int.FORMULA_3_NO_CENTRADA,
    '3-centrada': dif_int.FORMULA_3_CENTRADA,
    '5-no-centrada': dif_int.FORMULA_5_NO_CENTRADA,
    '5-centrada': dif_int.FORMULA_5_CENTRADA,
    'segunda': dif_int.FORMULA_SEGUNDA,
}
CONTADOR = {'si': True, 'no': False}

# Cómo se escribe el divisor de cada primera derivada (d·h, con d = 1, 2 o
# 12) en los textos; la segunda divide por h².
DIVISORES = {1.0: 'h', 2.0: '(2h)', 12.0: '(12h)'}

# Campos de la página que se llaman distinto del parámetro del motor.
TRADUCCION_DERIVADA = {'expresion': 'f'}
TRADUCCION_INTEGRAL = {'x': 'xi', 'y': 'yi', 'expresion': 'fi'}


class Corrida:
    """Lo que devuelve calcular: el formulario leído, el método, el
    Resultado del motor (o None si el formulario tuvo problemas) y lo que
    hace falta para presentar (extra: la función, el umbral, la regla…)."""

    def __init__(self, formulario, metodo, resultado, extra):
        self.formulario = formulario
        self.metodo = metodo
        self.resultado = resultado
        self.extra = extra


# ---------------------------------------------------------------------------
# Lectura de los campos
# ---------------------------------------------------------------------------

def _vacio(formulario, campo):
    """True si el campo quedó en blanco: vacío o solo espacios, tabulaciones
    o saltos de línea (los campos opcionales)."""
    return formulario.texto(campo).strip(' \t\r\n') == ''


def _numero_opcional(formulario, campo):
    """El número del campo, o None si quedó en blanco."""
    if _vacio(formulario, campo):
        return None
    return formulario.numero(campo)


def _expresion_opcional(formulario, campo, variables):
    """La expresión del campo, o None si quedó en blanco."""
    if _vacio(formulario, campo):
        return None
    return formulario.expresion(campo, variables)


def _tabla(formulario, campo_x, campo_y):
    """Las dos columnas de una tabla escrita (listas de números). Si una es
    más corta, se completa con celdas vacías (None): así el motor dice
    cuáles faltan ("celdas vacías o no numéricas"), sin rellenar nada.
    Devuelve (x, y), o (None, None) si algún número no es válido."""
    x = formulario.lista(campo_x)
    y = formulario.lista(campo_y)
    if x is None or y is None:
        return None, None
    while len(x) < len(y):
        x.append(None)
    while len(y) < len(x):
        y.append(None)
    return x, y


def _decision_numero(valor, separador):
    """Un valor con CIFRAS_DECISION cifras para el texto de la decisión."""
    return numeros.con_separador(numeros.texto_g(valor, CIFRAS_DECISION), separador)


def _completo(resultado):
    """True si el método terminó bien (cálculo completo)."""
    return resultado.motivo_corte is not None and resultado.motivo_corte.codigo == r.CALCULO_COMPLETO


def _con_exacta(v, verificaciones, clave, rotulo):
    """El texto "; <rótulo> …, error absoluto …" si hay valor exacto
    (clave: 'exacta' o 'exacto'; rótulo: 'exacta', "f''(x₀) exacta"…), o ''."""
    if clave not in verificaciones:
        return ''
    return ('; ' + rotulo + ' ' + v.numero(verificaciones[clave]) + ', error absoluto '
            + v.numero(verificaciones['error_absoluto']))


def _forma(expresion):
    """La expresión sin cómo se escribió: cada pieza de su notación polaca
    con su clase y su valor (el número, el nombre de la variable, función o
    constante, o el operador). Dos expresiones con la misma forma son la
    misma cuenta, con o sin espacios y con cualquier separador decimal."""
    return [[pieza[0], pieza[1]] for pieza in expresion.polaca]


def _forma_del_ejemplo(texto, variables):
    """La forma de una expresión del ejemplo (escrita con punto decimal)."""
    expresion, problema = expresiones.analizar(texto, '.', variables)
    return _forma(expresion)


FORMA_F = _forma_del_ejemplo(EJEMPLO_F, VARIABLES)
FORMA_EXACTA = _forma_del_ejemplo(EJEMPLO_EXACTA, VARIABLES)
FORMA_EXACTA_SEGUNDA = _forma_del_ejemplo(EJEMPLO_EXACTA_SEGUNDA, VARIABLES)
FORMA_FI = _forma_del_ejemplo(EJEMPLO_FI, VARIABLES)
FORMA_EXACTO = _forma_del_ejemplo(EJEMPLO_EXACTO, SIN_VARIABLES)


def _exacta_del_ejemplo(exacta, forma_del_ejemplo, datos_del_ejemplo):
    """True si la exacta escrita es la del ejemplo (la misma forma) y los
    datos no son los del ejemplo (datos_del_ejemplo es False): esa exacta es
    de otro problema y no se compara."""
    return exacta is not None and not datos_del_ejemplo and _forma(exacta) == forma_del_ejemplo


def _destacar(v, titulo, valor, detalle, extra, aviso):
    """El destacado del resultado. aviso: una frase más ('' si no hay),
    por ejemplo, que el valor no vale como tasa de un contador. Si la exacta
    escrita era la del ejemplo con otros datos (extra['exacta_ajena']: su
    campo), no se comparó, y el detalle lo dice. Con cualquiera de los dos,
    el estado es AVISO (nunca OK)."""
    texto = detalle
    if aviso != '':
        texto += ' ' + aviso
    campo = extra['exacta_ajena']
    if campo != '':
        texto += (' ' + NOMBRES_DE_EXACTAS[campo]
                  + ' es la del ejemplo y no corresponde a estos datos: escribí la tuya o borrala.')
    v.destacar(titulo, valor, '', texto, vista.OK if texto == detalle else vista.AVISO)


# ---------------------------------------------------------------------------
# Las tasas de un contador que no valen (un reinicio, o una tasa negativa)
# ---------------------------------------------------------------------------

def _texto_de_filas(numeros_de_fila):
    """'la fila 5' o 'las filas 2 y 4 a 7' (los tramos seguidos de tres o
    más filas, con "a"). numeros_de_fila: crecientes, desde 1."""
    if len(numeros_de_fila) == 1:
        return 'la fila ' + numeros.entero_a_texto(numeros_de_fila[0])
    partes = []
    i = 0
    while i < len(numeros_de_fila):
        # k: la última fila del tramo seguido que empieza en i.
        k = i
        while k + 1 < len(numeros_de_fila) and numeros_de_fila[k + 1] == numeros_de_fila[k] + 1:
            k += 1
        if k - i >= 2:
            partes.append(numeros.entero_a_texto(numeros_de_fila[i]) + ' a '
                          + numeros.entero_a_texto(numeros_de_fila[k]))
        else:
            for m in range(i, k + 1):
                partes.append(numeros.entero_a_texto(numeros_de_fila[m]))
        i = k + 1
    if len(partes) == 1:
        return 'las filas ' + partes[0]
    return 'las filas ' + ', '.join(partes[:len(partes) - 1]) + ' y ' + partes[len(partes) - 1]


def _bajadas(ys):
    """Las filas (desde 1) donde el contador baja: f(xᵢ) < f(xᵢ₋₁), en el
    orden de la tabla (el criterio del aviso de reinicio)."""
    return [i + 1 for i in range(1, len(ys)) if ys[i] < ys[i - 1]]


def _abarca(desde, hasta, bajadas):
    """True si las filas desde…hasta (desde 1) tienen lecturas de los dos
    lados de una bajada: alguna fila b de bajadas con desde < b ≤ hasta."""
    for b in bajadas:
        if desde < b <= hasta:
            return True
    return False


def _motivo_no_valen(bajadas, con_reinicio, negativas):
    """Por qué no valen esas filas de la derivación por posición, en una o
    dos frases ('' si valen todas)."""
    texto = ''
    if len(con_reinicio) > 0:
        uno = len(con_reinicio) == 1
        texto += ('No ' + ('vale ' if uno else 'valen ') + _texto_de_filas(con_reinicio) + ': el contador baja en '
                  + _texto_de_filas(bajadas) + ' (posible reinicio) y '
                  + ('su fórmula usa' if uno else 'sus fórmulas usan') + ' lecturas de los dos lados.')
    if len(negativas) > 0:
        uno = len(negativas) == 1
        texto += ((' ' if texto != '' else '') + 'No ' + ('vale ' if uno else 'valen ') + _texto_de_filas(negativas)
                  + ': ' + ('da' if uno else 'dan') + ' una tasa negativa, que un contador no puede tener.')
    return texto


# ---------------------------------------------------------------------------
# Datos posibles en el escenario: antes de decidir (la regla común de las
# unidades). Si un dato no es posible, la decisión no se toma y dice cuál y
# por qué; el cálculo, la tabla y el gráfico se muestran igual.
# ---------------------------------------------------------------------------

# Por qué no son posibles (el final de cada motivo).
NO_NEGATIVO_CONTADOR = 'un contador de bytes no puede ser negativo'
NO_NEGATIVA_VELOCIDAD = 'una velocidad de transferencia no puede ser negativa'
NO_BAJA_CONTADOR = 'un contador de bytes no baja'

# El comienzo de la decisión neutra por datos que no son posibles, y la
# frase que se suma al destacado (que pasa a aviso).
NO_SE_DECIDE = 'No se decide con estos datos.'
AVISO_NO_SE_DECIDE = 'No se decide con estos datos: ver la decisión.'


def _no_se_decide(motivos):
    """La decisión neutra: NO_SE_DECIDE y un motivo por oración."""
    return NO_SE_DECIDE + ' ' + ' '.join(motivos)


def _primer_negativo(v, sujeto, xs, valores, con_fila, porque):
    """El motivo del primer valor negativo de valores (que no pueden
    serlo), o '' si no hay ninguno: "<sujeto> vale … en x = … (fila k), y
    hay N valores negativos: <porque>." con_fila: True si los valores son
    las filas de la tabla escrita (se dice la fila, desde 1)."""
    negativos = [i for i in range(len(valores)) if valores[i] < 0.0]
    if len(negativos) == 0:
        return ''
    i = negativos[0]
    texto = (sujeto + ' vale ' + _decision_numero(valores[i], v.separador) + ' en x = '
             + _decision_numero(xs[i], v.separador))
    if con_fila:
        texto += ' (fila ' + numeros.entero_a_texto(i + 1) + ')'
    if len(negativos) > 1:
        texto += ', y hay ' + numeros.entero_a_texto(len(negativos)) + ' valores negativos'
    return texto + ': ' + porque + '.'


def _motivos_posicion(v, umbral, filas, contador):
    """Los datos de la derivación por posición que no son posibles: un
    umbral que no es positivo (es una tasa de transferencia) y, con un
    contador, un valor negativo. Lista de oraciones (vacía si todo es
    posible)."""
    motivos = []
    # `not umbral > 0` también rechaza un NaN.
    if umbral is not None and not umbral > 0.0:
        motivos.append('El umbral es ' + _decision_numero(umbral, v.separador)
                       + ': el de una tasa de transferencia tiene que ser positivo.')
    if contador:
        motivo = _primer_negativo(v, 'El contador', [fila[1] for fila in filas], [fila[2] for fila in filas],
                                  True, NO_NEGATIVO_CONTADOR)
        if motivo != '':
            motivos.append(motivo)
    return motivos


def _filas_que_no_valen(resultado, contador):
    """Con un contador (contador True), las filas de la derivación por
    posición cuya tasa no es físicamente posible: las que usan lecturas de
    los dos lados de una bajada (posible reinicio) y las que dan una tasa
    negativa. Devuelve (bajadas, con_reinicio, negativas), filas desde 1."""
    if not contador:
        return [], [], []
    filas = resultado.filas
    bajadas = _bajadas([fila[2] for fila in filas])
    nodos = resultado.verificaciones['nodos_por_fila']
    con_reinicio = []
    negativas = []
    for i in range(len(filas)):
        # Los nodos de cada fila van en orden creciente (las centradas no
        # usan la fila del centro): la fórmula abarca de la primera a la última.
        if _abarca(nodos[i][0], nodos[i][len(nodos[i]) - 1], bajadas):
            con_reinicio.append(i + 1)
        elif filas[i][5] < 0.0:
            negativas.append(i + 1)
    return bajadas, con_reinicio, negativas


def _con_cota(v, cota):
    """El texto "; cota del error …" si se dio M (cota no es None), o ''."""
    if cota is None:
        return ''
    return '; cota del error ' + v.numero(cota)


def _puntos_de_la_tabla(lienzo, xs, ys, clase):
    """Los puntos de una tabla en el fondo (si no son demasiados)."""
    if len(xs) > MAX_PUNTOS_DIBUJADOS:
        return
    for i in range(len(xs)):
        lienzo.agregar_al_fondo(vista.punto(clase, xs[i], ys[i]))


# ---------------------------------------------------------------------------
# Derivación por posición (TP6 Ej. 2): la tasa en cada lectura del contador
# ---------------------------------------------------------------------------

async def _calcular_posicion(formulario, cesion):
    """Lee la tabla, la cantidad de puntos, la exacta, M (la cota de la
    derivada del término de error), el contador y el umbral, y corre la
    derivación por posición."""
    x, y = _tabla(formulario, 'x', 'y')
    puntos = PUNTOS[formulario.opcion('puntos', PUNTOS)]
    exacta = _expresion_opcional(formulario, 'exacta', VARIABLES)
    cota_m = _numero_opcional(formulario, 'cota_m')
    contador = CONTADOR[formulario.opcion('contador', CONTADOR)]
    umbral = _numero_opcional(formulario, 'umbral')
    extra = {'x': x, 'y': y, 'umbral': umbral, 'exacta_ajena': '', 'contador': contador,
             'del_ejemplo': x == EJEMPLO_X and y == EJEMPLO_Y}
    if formulario.hay_problemas():
        return None, extra
    if _exacta_del_ejemplo(exacta, FORMA_EXACTA, extra['del_ejemplo']):
        exacta = None
        extra['exacta_ajena'] = 'exacta'
    generador = dif_int.derivar_por_posicion(x, y, puntos, exacta=exacta, cota_m=cota_m, contador=contador,
                                             nombre='y', version_motor=sello.SELLO)
    return await despachador.recorrer(generador, cesion), extra


def _cruce(filas, umbral):
    """Primera fila (índice desde 0) cuya derivada aproximada (columna 5)
    llega al umbral, y si después se queda en el umbral o por encima.
    Devuelve (índice o None, se_queda)."""
    for i in range(len(filas)):
        if filas[i][5] >= umbral:
            se_queda = True
            for k in range(i + 1, len(filas)):
                if filas[k][5] < umbral:
                    se_queda = False
            return i, se_queda
    return None, False


def _decision_posicion(v, filas, umbral, no_valen, del_ejemplo):
    """La decisión con el umbral: desde qué lectura la tasa lo alcanza.
    no_valen: (bajadas, con_reinicio, negativas) de _filas_que_no_valen.
    Esas filas no entran: si el cruce puede estar en ellas (alguna está
    antes de la primera fila que vale y llega, o ninguna llega), la
    decisión es neutra, con el motivo. del_ejemplo: True con la tabla del
    ejemplo (la hora en que termina la copia limitada es la del ejemplo)."""
    bajadas, con_reinicio, negativas = no_valen
    motivo = _motivo_no_valen(bajadas, con_reinicio, negativas)
    no_cuentan = con_reinicio + negativas
    sugerencia = ' Si fue un reinicio, calculá cada tramo por separado.' if len(con_reinicio) > 0 else ''
    if umbral is None:
        return ('La derivada del contador es la tasa de transferencia: comparala con la capacidad del enlace '
                'para saber si se satura (en el ejemplo, 100 Mbit/s = 12,5 MB/s).'
                + ('' if motivo == '' else ' ' + motivo + sugerencia))
    # El umbral con su unidad, como en el campo "Umbral de la tasa, en MB/s".
    texto_umbral = _decision_numero(umbral, v.separador) + ' MB/s'
    validas = [fila for fila in filas if fila[0] not in no_cuentan]
    i, se_queda = _cruce(validas, umbral)
    if i is None:
        if len(validas) == 0:
            return 'No se decide si la tasa llega al umbral de ' + texto_umbral + '. ' + motivo + sugerencia
        # La mayor tasa de las filas que valen (la primera que la alcanza).
        mayor = 0
        for k in range(1, len(validas)):
            if validas[k][5] > validas[mayor][5]:
                mayor = k
        texto_mayor = ('la mayor es ≈ ' + _decision_numero(validas[mayor][5], v.separador) + ' MB/s, en x = '
                       + _decision_numero(validas[mayor][1], v.separador) + ' (fila '
                       + numeros.entero_a_texto(validas[mayor][0]) + ')')
        if motivo != '':
            return ('No se decide si la tasa llega al umbral de ' + texto_umbral + '. ' + motivo
                    + ' En las demás no llega (' + texto_mayor + '), pero puede llegar en las que no valen.'
                    + sugerencia)
        return 'La tasa no llega al umbral de ' + texto_umbral + ': ' + texto_mayor + '.'
    texto_cruce = ('x = ' + _decision_numero(validas[i][1], v.separador) + ' (fila '
                   + numeros.entero_a_texto(validas[i][0]) + ')')
    # El cruce depende de las filas que no valen si alguna está antes.
    for numero in no_cuentan:
        if numero < validas[i][0]:
            return ('No se decide desde qué lectura la tasa llega al umbral de ' + texto_umbral + '. ' + motivo
                    + ' La primera fila que vale y llega es la de ' + texto_cruce
                    + ', pero el cruce puede estar en las que no valen.' + sugerencia)
    texto = 'La tasa llega al umbral de ' + texto_umbral + ' en ' + texto_cruce
    texto += ' y no vuelve a bajar.' if se_queda else ', aunque después vuelve a bajar.'
    # El 80 % del enlace es el del umbral del ejemplo: con otro umbral no se
    # dice. La hora en que termina la copia limitada, solo con sus datos.
    if umbral == UMBRAL_EJEMPLO:
        texto += (' Con el enlace del ejemplo, de ' + numeros.con_separador('12.5', v.separador) + ' MB/s, '
                  'ese umbral es el 80 %: desde ahí la copia compite con el resto del tráfico, y se limita en el '
                  'programa de copias (por ejemplo, a 8 MB/s')
        if del_ejemplo:
            texto += (': con el volumen del ejemplo, la copia termina cerca de las 03:14, dentro de la ventana '
                      'de copias de 02:00 a 04:00')
        texto += ').'
    if motivo != '':
        texto += ' ' + motivo + (' La decisión no la cuenta.' if len(no_cuentan) == 1 else ' La decisión no las cuenta.')
    return texto


def _h_de_la_fila(fila, h):
    """El h con que la fila usa su fórmula: −h en la regresiva (la misma
    fórmula con h < 0, Diferenciación pp. 7 y 20), h en las demás."""
    if fila[4] == dif_int.SENTIDO_REGRESIVA:
        return -h
    return h


def _presentar_posicion(corrida, v):
    """Destacado, decisión, tabla y animación (la recta de pendiente f'(xᵢ)
    en cada fila)."""
    resultado = corrida.resultado
    v.tabla(resultado.columnas, resultado.filas)
    if not _completo(resultado) or len(resultado.filas) == 0:
        return
    filas = resultado.filas
    h = resultado.parametros['h']
    ultima = filas[len(filas) - 1]
    no_valen = _filas_que_no_valen(resultado, corrida.extra['contador'])
    no_cuentan = no_valen[1] + no_valen[2]
    detalle = ('Con la ' + ultima[3] + ' (' + ultima[4] + ') y h = ' + v.numero(_h_de_la_fila(ultima, h))
               + ('; exacta ' + v.numero(ultima[6]) + ', error absoluto ' + v.numero(ultima[7])
                  if resultado.parametros['con_exacta'] else '')
               + _con_cota(v, ultima[len(ultima) - 1] if resultado.columnas[-1] == dif_int.COL_COTA else None)
               + '.')
    motivos = _motivos_posicion(v, corrida.extra['umbral'], filas, corrida.extra['contador'])
    # Con filas que no valen como tasa, o datos que no son posibles, el
    # destacado avisa (nunca en OK).
    aviso = ''
    if ultima[0] in no_cuentan:
        aviso = 'Esta fila no vale como tasa: ver la decisión.'
    elif len(no_cuentan) > 0:
        aviso = ('Hay filas que no valen como tasa (' + _texto_de_filas(sorted(no_cuentan))
                 + '): ver la decisión.')
    elif len(motivos) > 0:
        aviso = AVISO_NO_SE_DECIDE
    _destacar(v, "f'(x) en la última fila (x = " + v.numero(ultima[1]) + ')', ultima[5], detalle, corrida.extra,
              aviso)
    if len(motivos) > 0:
        # Datos que no son posibles: no se decide, y si además hay filas
        # que no valen, también se dice cuáles.
        motivo_filas = _motivo_no_valen(no_valen[0], no_valen[1], no_valen[2])
        v.decision = _no_se_decide(motivos) + ('' if motivo_filas == '' else ' ' + motivo_filas)
    else:
        v.decision = _decision_posicion(v, filas, corrida.extra['umbral'], no_valen, corrida.extra['del_ejemplo'])
    # Gráfico: los datos y, en cada paso, la recta con la pendiente
    # aproximada por (xᵢ, f(xᵢ)), de xᵢ − h a xᵢ + h (dentro de la tabla), y
    # los puntos que usó la fórmula.
    xs = [fila[1] for fila in filas]
    ys = [fila[2] for fila in filas]
    nodos = resultado.verificaciones['nodos_por_fila']
    lienzo = v.grafico("f(x) y la recta de pendiente f'(xᵢ) en cada fila", 'x', 'f(x)')
    lienzo.serie(xs, ys, 'serie-1', 'f(x), la tabla')
    _puntos_de_la_tabla(lienzo, xs, ys, 'serie-1')
    lienzo.nombrar('actual', "recta de pendiente f'(xᵢ) aproximada")
    lienzo.nombrar('previo', 'puntos que usa la fórmula')
    primero = xs[0]
    ultimo = xs[len(xs) - 1]
    for i in vista.indices_de_pasos(len(filas)):
        xi = xs[i]
        yi = ys[i]
        pendiente = filas[i][5]
        izquierda = max(primero, xi - h)
        derecha = min(ultimo, xi + h)
        # La recta y = f(xᵢ) + f'(xᵢ)·(x − xᵢ) en los dos extremos (solo dibujo).
        recta = vista.linea('actual', [izquierda, derecha],
                            [yi + pendiente * (izquierda - xi), yi + pendiente * (derecha - xi)])
        formas = [recta]
        formas.extend([vista.punto('previo', xs[k - 1], ys[k - 1]) for k in nodos[i]])
        formas.append(vista.punto('actual', xi, yi))
        usadas = nodos[i]
        texto = ('Fila ' + numeros.entero_a_texto(filas[i][0]) + ': x = ' + v.numero(xi) + ', ' + filas[i][3]
                 + ' (' + filas[i][4] + ' con h = ' + v.numero(_h_de_la_fila(filas[i], h)) + ', filas '
                 + numeros.entero_a_texto(usadas[0]) + ' a '
                 + numeros.entero_a_texto(usadas[len(usadas) - 1]) + "): f'(x) ≈ " + v.numero(pendiente))
        if resultado.parametros['con_exacta']:
            texto += ', exacta ' + v.numero(filas[i][6])
        if filas[i][0] in no_cuentan:
            texto += '. No vale como tasa (ver la decisión)'
        v.paso(texto + '.', i, formas)
    lienzo.resumen = ('Los valores de la tabla unidos por una línea; cada paso muestra la recta con la pendiente '
                      'que da la fórmula en esa fila y los puntos que usa.')


# ---------------------------------------------------------------------------
# Derivación en un punto (TP6 Ej. 3): la tasa en un momento elegido
# ---------------------------------------------------------------------------

async def _calcular_punto_tabla(formulario, cesion):
    """Lee la tabla, la fórmula, x0, h y la exacta, y deriva en x0
    buscando los valores en la tabla."""
    x, y = _tabla(formulario, 'x', 'y')
    contador = CONTADOR[formulario.opcion('contador', CONTADOR)]
    return await _calcular_punto(formulario, cesion, x, y, None, x == EJEMPLO_X and y == EJEMPLO_Y, contador)


async def _calcular_punto_funcion(formulario, cesion):
    """Lee la función, la fórmula, x0, h y la exacta, y deriva en x0
    evaluando la función."""
    f = formulario.expresion('f', VARIABLES)
    return await _calcular_punto(formulario, cesion, None, None, f, f is not None and _forma(f) == FORMA_F, False)


async def _calcular_punto(formulario, cesion, x, y, f, datos_del_ejemplo, contador):
    """Lo común de las dos derivadas en un punto. La exacta es la del campo
    de la derivada que se calcula: exacta_segunda con la fórmula de la
    derivada segunda, exacta con las demás. datos_del_ejemplo: True si la
    tabla o la función son las del ejemplo; contador: True si la tabla es
    un contador acumulado (solo desde la tabla)."""
    codigo = FORMULAS[formulario.opcion('formula', FORMULAS)]
    x0 = formulario.numero('x0')
    h = formulario.numero('h')
    if codigo == dif_int.FORMULA_SEGUNDA:
        campo_exacta = 'exacta_segunda'
        forma_del_ejemplo = FORMA_EXACTA_SEGUNDA
    else:
        campo_exacta = 'exacta'
        forma_del_ejemplo = FORMA_EXACTA
    exacta = _expresion_opcional(formulario, campo_exacta, VARIABLES)
    cota_m = _numero_opcional(formulario, 'cota_m')
    # Los problemas del motor con la exacta traen el campo 'exacta': van al
    # campo que se leyó.
    extra = {'x': x, 'y': y, 'f': f, 'exacta_ajena': '', 'contador': contador,
             'traduccion': {'expresion': 'f', 'exacta': campo_exacta}}
    if formulario.hay_problemas():
        return None, extra
    if _exacta_del_ejemplo(exacta, forma_del_ejemplo, datos_del_ejemplo):
        exacta = None
        extra['exacta_ajena'] = campo_exacta
    generador = dif_int.derivar_en_un_punto(codigo, x0, h, x=x, y=y, expresion=f, exacta=exacta, cota_m=cota_m,
                                            contador=contador, nombre='y', version_motor=sello.SELLO)
    return await despachador.recorrer(generador, cesion), extra


def _y_en(xs, ys, x0):
    """f(x0) para anclar la recta en el dibujo: el valor de la tabla si x0
    está en ella, o la recta entre las dos filas vecinas (solo dibujo; None
    fuera de la tabla)."""
    for i in range(len(xs) - 1):
        if xs[i] <= x0 <= xs[i + 1]:
            if x0 == xs[i]:
                return ys[i]
            if x0 == xs[i + 1]:
                return ys[i + 1]
            return ys[i] + (ys[i + 1] - ys[i]) * ((x0 - xs[i]) / (xs[i + 1] - xs[i]))
    return None


def _comparacion_exacta(v, ver, segunda):
    """' La derivada (segunda) exacta es …: la aproximación queda por
    debajo (o por encima), a …' si se dio la exacta; si no, ''. Compara los
    valores calculados, sin cuentas nuevas."""
    if 'exacta' not in ver:
        return ''
    nombre = 'derivada segunda exacta' if segunda else 'derivada exacta'
    if ver['aproximacion'] == ver['exacta']:
        return ' Coincide con la ' + nombre + '.'
    lado = 'por debajo' if ver['aproximacion'] < ver['exacta'] else 'por encima'
    return (' La ' + nombre + ' es ' + _decision_numero(ver['exacta'], v.separador) + ': la aproximación queda '
            + lado + ', a ' + _decision_numero(ver['error_absoluto'], v.separador) + '.')


def _decision_punto(v, formula_usada, x0, h, ver):
    """La decisión de la derivada en un punto, con la fórmula que se usó:
    la segunda dice por su signo si la tasa sube o baja; la primera, según
    sea centrada, progresiva (h > 0) o regresiva (h < 0), qué lecturas usa
    y si sirve para una alarma en vivo."""
    texto_x0 = _decision_numero(x0, v.separador)
    aproximacion = ver['aproximacion']
    texto_valor = _decision_numero(aproximacion, v.separador)
    if formula_usada.segunda:
        # f'' del contador es la derivada de la tasa: su signo dice si sube.
        texto = 'En x₀ = ' + texto_x0 + ' la derivada segunda es ≈ ' + texto_valor
        if aproximacion > 0.0:
            texto += ', positiva: la tasa sube (la transferencia acelera).'
        elif aproximacion < 0.0:
            texto += ', negativa: la tasa baja (la transferencia se frena).'
        else:
            texto += ': con ese h, la fórmula no ve que la tasa cambie.'
        return texto + _comparacion_exacta(v, ver, True)
    texto = 'En x₀ = ' + texto_x0 + ' la tasa es ≈ ' + texto_valor + ', con la ' + formula_usada.codigo
    if formula_usada.centrada:
        texto += (': usa lecturas de los dos lados de x₀. Sirve para el análisis del día siguiente, no para '
                  'una alarma en vivo, que todavía no tiene las lecturas posteriores.')
    elif h > 0.0:
        texto += (' y h > 0, que da la progresiva: usa x₀ y lecturas posteriores, así que tampoco sirve para '
                  'una alarma en vivo.')
    elif formula_usada.codigo == dif_int.FORMULA_2:
        texto += (' y h < 0, que da la regresiva: usa x₀ y la lectura anterior. Es la cuenta de los monitores '
                  '(el cambio por segundo de Zabbix, irate de Prometheus) con las dos últimas lecturas.')
    else:
        texto += (' y h < 0, que da la regresiva: usa x₀ y lecturas anteriores, las únicas que tiene una '
                  'alarma en vivo.')
    return texto + _comparacion_exacta(v, ver, False)


def _motivos_punto(v, corrida, xs_nodos, fs_nodos):
    """Los datos de la derivada en un punto que no son posibles (lista de
    oraciones, vacía si todo es posible). Con la tabla de un contador, un
    valor negativo en la tabla. Con la función, que en el escenario es el
    contador: un valor negativo en los nodos, o que baje entre dos nodos."""
    if corrida.resultado.parametros['con_tabla']:
        if not corrida.extra['contador']:
            return []
        motivo = _primer_negativo(v, 'El contador', corrida.extra['x'], corrida.extra['y'], True,
                                  NO_NEGATIVO_CONTADOR)
        return [] if motivo == '' else [motivo]
    motivos = []
    motivo = _primer_negativo(v, 'f(x)', xs_nodos, fs_nodos, False, NO_NEGATIVO_CONTADOR)
    if motivo != '':
        motivos.append(motivo)
    # Los nodos van en orden creciente de x: un contador no baja.
    for k in range(1, len(fs_nodos)):
        if fs_nodos[k] < fs_nodos[k - 1]:
            motivos.append('f(x) baja de ' + _decision_numero(fs_nodos[k - 1], v.separador) + ' a '
                           + _decision_numero(fs_nodos[k], v.separador) + ' entre x = '
                           + _decision_numero(xs_nodos[k - 1], v.separador) + ' y x = '
                           + _decision_numero(xs_nodos[k], v.separador) + ': ' + NO_BAJA_CONTADOR + '.')
            break
    return motivos


def _no_vale_en_un_punto(corrida, filas, segunda, aproximacion):
    """Por qué la derivada en un punto no es físicamente posible como tasa
    (o derivada de la tasa) de un contador, y qué hacer: (motivo,
    sugerencia), o ('', '') si vale. Desde la tabla de un contador: no vale
    si las lecturas que usa abarcan una bajada (posible reinicio), ni si la
    derivada primera da negativa. Desde la función (el contador del
    escenario): no vale si la derivada primera da negativa."""
    if not corrida.resultado.parametros['con_tabla']:
        if not segunda and aproximacion < 0.0:
            return ('da una tasa negativa, que un contador no puede tener',
                    ' Revisá f(x): en este problema es un contador, que no baja.')
        return '', ''
    if not corrida.extra['contador']:
        return '', ''
    # Las filas de la tabla que usa la fórmula (columna 2, desde 1).
    usadas = [fila[2] for fila in filas]
    desde = min(usadas)
    hasta = max(usadas)
    bajadas = [b for b in _bajadas(corrida.extra['y']) if desde < b <= hasta]
    if len(bajadas) > 0:
        return ('las lecturas que usa (' + _texto_de_filas(list(range(desde, hasta + 1)))
                + ') abarcan una bajada del contador en ' + _texto_de_filas(bajadas) + ' (posible reinicio)',
                ' Elegí un x₀ y un h cuyas lecturas queden de un solo lado del reinicio.')
    if not segunda and aproximacion < 0.0:
        return ('da una tasa negativa, que un contador no puede tener',
                ' Revisá las lecturas, o probá otra fórmula u otro h.')
    return '', ''


def _presentar_punto(corrida, v):
    """Destacado, decisión, tabla y animación de la derivada en un punto:
    un paso por nodo y, al final, la recta con la pendiente aproximada."""
    resultado = corrida.resultado
    filas = list(resultado.filas)
    if not _completo(resultado):
        v.tabla(resultado.columnas, filas)
        return
    ver = resultado.verificaciones
    parametros = resultado.parametros
    formula_usada = dif_int.formula(parametros['formula'])
    segunda = formula_usada.segunda
    x0 = parametros['x0']
    h = parametros['h']
    con_tabla = parametros['con_tabla']
    # Columnas de x, f y coeficiente·f según venga de la tabla o de la función.
    col_x = 3 if con_tabla else 1
    col_f = 4 if con_tabla else 2
    nombre = "f''(x₀)" if segunda else "f'(x₀)"
    divisor = 'h²' if segunda else DIVISORES[formula_usada.divisor]
    # Dos filas más: la suma Σ coeficiente·f y el cociente Σ/(d·h).
    ancho = len(resultado.columnas)
    suma = [None] * ancho
    suma[0] = 'Σ'
    suma[ancho - 1] = ver['suma']
    cociente = [None] * ancho
    cociente[0] = 'Σ/' + divisor
    cociente[ancho - 2] = ver['divisor']
    cociente[ancho - 1] = ver['aproximacion']
    v.tabla(resultado.columnas, filas + [suma, cociente])
    # Con un contador, el resultado tiene que ser físicamente posible: si
    # no, el destacado avisa y la decisión es neutra, con el motivo.
    # Los nodos, en orden creciente de x (como la tabla).
    xs_nodos = [fila[col_x] for fila in filas]
    fs_nodos = [fila[col_f] for fila in filas]
    # Primero, que los datos sean posibles; después, que lo sea el
    # resultado. Si no, el destacado avisa y la decisión es neutra, con el
    # motivo.
    motivos = _motivos_punto(v, corrida, xs_nodos, fs_nodos)
    motivo, sugerencia = _no_vale_en_un_punto(corrida, filas, segunda, ver['aproximacion'])
    que_es = 'la derivada de la tasa' if segunda else 'la tasa'
    if len(motivos) > 0:
        aviso = AVISO_NO_SE_DECIDE
    elif motivo != '':
        aviso = 'No es ' + que_es + ': ' + motivo + '.'
    else:
        aviso = ''
    _destacar(v, nombre + ' aproximada (x₀ = ' + v.numero(x0) + ')', ver['aproximacion'],
              'Con la ' + formula_usada.codigo + ' y h = ' + v.numero(h)
              + _con_exacta(v, ver, 'exacta', nombre + ' exacta') + _con_cota(v, ver.get('cota')) + '.',
              corrida.extra, aviso)
    if len(motivos) > 0:
        v.decision = _no_se_decide(motivos)
    elif motivo == '':
        v.decision = _decision_punto(v, formula_usada, x0, h, ver)
    else:
        v.decision = ('No se decide con esta derivada: ' + motivo + ', así que ≈ '
                      + _decision_numero(ver['aproximacion'], v.separador) + ' no es ' + que_es + '.' + sugerencia)
    # Gráfico: la curva (o los datos) y un paso por nodo; en el último, la
    # recta con la pendiente aproximada por (x₀, f(x₀)).
    desde = min(xs_nodos + [x0])
    hasta = max(xs_nodos + [x0])
    margen = abs(h)
    lienzo = v.grafico(nombre + ' con la ' + formula_usada.codigo, 'x', 'f(x)')
    y0 = None
    if con_tabla:
        xs = corrida.extra['x']
        ys = corrida.extra['y']
        lienzo.serie(xs, ys, 'serie-1', 'f(x), la tabla')
        _puntos_de_la_tabla(lienzo, xs, ys, 'serie-1')
        y0 = _y_en(xs, ys, x0)
    else:
        f = corrida.extra['f']
        xs, ys = vista.muestrear(f, desde - margen, hasta + margen, PUNTOS_DE_LA_CURVA)
        lienzo.serie(xs, ys, 'serie-1', 'f(x)')
        y0 = expresiones.evaluar(f, {f.variables[0]: x0}).valor
    lienzo.nombrar('actual', 'nodo de este paso' if segunda else "nodo de este paso y la recta de pendiente f'(x₀)")
    lienzo.nombrar('previo', 'nodos anteriores')
    for k in range(len(filas)):
        formas = [vista.punto('previo', xs_nodos[i], fs_nodos[i]) for i in range(k)]
        formas.append(vista.punto('actual', xs_nodos[k], fs_nodos[k]))
        texto = ('j = ' + numeros.entero_a_texto(filas[k][0]) + ': x = ' + v.numero(xs_nodos[k]) + ', f(x) = '
                 + v.numero(fs_nodos[k]) + ', coeficiente ' + v.numero(filas[k][col_f + 1]) + '.')
        if k == len(filas) - 1:
            texto += (' Σ = ' + v.numero(ver['suma']) + ' y ' + nombre + ' ≈ Σ/' + divisor + ' = '
                      + v.numero(ver['aproximacion']) + '.')
            if not segunda and y0 is not None and es_finito(y0):
                # La recta y = f(x₀) + f'(x₀)·(x − x₀), de punta a punta de los nodos (solo dibujo).
                pendiente = ver['aproximacion']
                formas.append(vista.linea('actual', [desde, hasta],
                                          [y0 + pendiente * (desde - x0), y0 + pendiente * (hasta - x0)]))
        v.paso(texto, k, formas)
    lienzo.resumen = ('Los nodos x₀ + j·h que usa la fórmula, uno por paso; al final, la recta con la pendiente '
                      'aproximada.' if not segunda else 'Los nodos x₀ + j·h que usa la fórmula, uno por paso.')


# ---------------------------------------------------------------------------
# Integración: trapecio y Simpson compuestos, y trapecio por tramos
# ---------------------------------------------------------------------------

def _calculador_tabla(regla):
    """El calcular de una regla compuesta sobre la tabla xi, yi."""
    async def calcular(formulario, cesion):
        x, y = _tabla(formulario, 'xi', 'yi')
        exacto = _expresion_opcional(formulario, 'exacto', SIN_VARIABLES)
        extra = {'regla': regla, 'f': None, 'exacta_ajena': ''}
        if formulario.hay_problemas():
            return None, extra
        if _exacta_del_ejemplo(exacto, FORMA_EXACTO, x == EJEMPLO_XI and y == EJEMPLO_YI):
            exacto = None
            extra['exacta_ajena'] = 'exacto'
        generador = dif_int.integrar_tabla(regla, x, y, exacto=exacto, version_motor=sello.SELLO)
        return await despachador.recorrer(generador, cesion), extra
    return calcular


def _calculador_funcion(regla):
    """El calcular de una regla compuesta sobre la función fi en [a, b]."""
    async def calcular(formulario, cesion):
        f = formulario.expresion('fi', VARIABLES)
        a = formulario.numero('a')
        b = formulario.numero('b')
        n = formulario.entero('n')
        exacto = _expresion_opcional(formulario, 'exacto', SIN_VARIABLES)
        extra = {'regla': regla, 'f': f, 'exacta_ajena': ''}
        if formulario.hay_problemas():
            return None, extra
        del_ejemplo = _forma(f) == FORMA_FI and a == EJEMPLO_A and b == EJEMPLO_B
        if _exacta_del_ejemplo(exacto, FORMA_EXACTO, del_ejemplo):
            exacto = None
            extra['exacta_ajena'] = 'exacto'
        generador = dif_int.integrar_expresion(regla, f, a, b, n, exacto=exacto, version_motor=sello.SELLO)
        return await despachador.recorrer(generador, cesion), extra
    return calcular


async def _calcular_tramos(formulario, cesion):
    """Trapecio por tramos sobre la tabla xi, yi (paso desigual)."""
    x, y = _tabla(formulario, 'xi', 'yi')
    exacto = _expresion_opcional(formulario, 'exacto', SIN_VARIABLES)
    extra = {'regla': dif_int.REGLA_TRAPECIO_TRAMOS, 'f': None, 'exacta_ajena': ''}
    if formulario.hay_problemas():
        return None, extra
    if _exacta_del_ejemplo(exacto, FORMA_EXACTO, x == EJEMPLO_XI and y == EJEMPLO_YI):
        exacto = None
        extra['exacta_ajena'] = 'exacto'
    generador = dif_int.trapecio_por_tramos(x, y, exacto=exacto, version_motor=sello.SELLO)
    return await despachador.recorrer(generador, cesion), extra


def _parabola(x0, x2, f0, f1, f2, muestras):
    """Puntos de la parábola de Simpson por (x0, f0), (punto medio, f1) y
    (x2, f2), con s = 0 … 2 en pasos de la mitad: p = f0 + s·(f1 − f0) +
    s(s − 1)/2·(f2 − 2f1 + f0) (solo dibujo). Devuelve (xs, ys) sin el
    primer punto (lo pone el tramo anterior)."""
    xs = []
    ys = []
    mitad = (x2 - x0) / 2.0
    for k in range(1, muestras + 1):
        s = 2.0 * k / muestras
        xs.append(x2 if k == muestras else x0 + s * mitad)
        ys.append(f0 + s * (f1 - f0) + (s * (s - 1.0) / 2.0) * ((f2 - 2.0 * f1) + f0))
    return xs, ys


def _contorno(regla, xs, fx):
    """La curva de arriba de las áreas (trapecios: los nodos unidos;
    Simpson: las parábolas), para dibujar. Devuelve (cx, cy, posicion):
    posicion[k] es el índice en cx del nodo k (solo los bordes de tramo)."""
    n = len(xs) - 1
    cx = [xs[0]]
    cy = [fx[0]]
    posicion = {0: 0}
    if regla == dif_int.REGLA_SIMPSON_COMPUESTO:
        muestras = MUESTRAS_PARABOLA if (n // 2) * MUESTRAS_PARABOLA <= MAX_PUNTOS_PARABOLAS else 2
        for j in range(n // 2):
            px, py = _parabola(xs[2 * j], xs[2 * j + 2], fx[2 * j], fx[2 * j + 1], fx[2 * j + 2], muestras)
            cx.extend(px)
            cy.extend(py)
            posicion[2 * j + 2] = len(cx) - 1
        return cx, cy, posicion
    for k in range(1, n + 1):
        cx.append(xs[k])
        cy.append(fx[k])
        posicion[k] = k
    return cx, cy, posicion


def _area_bajo(cx, cy, desde, hasta, maximo):
    """El polígono entre el eje y la curva (cx, cy) de los índices desde a
    hasta, con a lo sumo 'maximo' vértices de la curva (repartidos, siempre
    con los extremos). Devuelve (xs, ys)."""
    cantidad = hasta - desde + 1
    if cantidad <= maximo:
        indices = list(range(desde, hasta + 1))
    else:
        indices = [desde + (k * (cantidad - 1)) // (maximo - 1) for k in range(maximo)]
    xs = [cx[desde]] + [cx[i] for i in indices] + [cx[hasta]]
    ys = [0.0] + [cy[i] for i in indices] + [0.0]
    return xs, ys


def _motivos_integral(v, filas, con_tabla, area):
    """Los datos de la integral que no son posibles (lista de oraciones,
    vacía si todo es posible): una velocidad negativa (en la tabla, con su
    fila; con la función, en un nodo), un volumen que no es positivo, o que
    por 30 noches no es un número finito. Las cuentas son solo para este
    texto."""
    motivos = []
    motivo = _primer_negativo(v, 'La velocidad' if con_tabla else 'f(x)', [fila[1] for fila in filas],
                              [fila[2] for fila in filas], con_tabla, NO_NEGATIVA_VELOCIDAD)
    if motivo != '':
        motivos.append(motivo)
    # `not area > 0` también rechaza un NaN.
    if not area > 0.0:
        motivos.append('El volumen da ≈ ' + _decision_numero(area, v.separador)
                       + ': el de una copia tiene que ser positivo.')
    elif not es_finito(area * NOCHES / 1000.0):
        motivos.append('Por 30 noches, el volumen no es un número finito.')
    return motivos


def _decision_integral(v, area):
    """La decisión con el volumen (positivo, y finito por 30 noches: lo
    controla antes _motivos_integral): si el área es la copia de una noche
    (en MB), por 30 noches, contra el cupo de 1 TB. Las cuentas son solo
    para este texto: no vuelven a la tabla ni al destacado."""
    sep = v.separador
    texto = 'El área es ≈ ' + _decision_numero(area, sep) + '.'
    # MB de una noche → GB de 30 noches, y la fracción del cupo.
    mes = area * NOCHES / 1000.0
    fraccion = mes / CUPO_GB
    texto += (' Si es la copia de una noche en MB (en el ejemplo, de 02:00 a 03:00), por 30 noches son ≈ '
              + _decision_numero(mes, sep) + ' GB: el ' + numeros.con_separador(numeros.texto_g(fraccion * 100.0, 3), sep)
              + ' % del cupo mensual de 1 TB (1000 GB).')
    if fraccion >= 1.0:
        return texto + ' Pasa el cupo: hace falta la copia incremental o el plan siguiente.'
    if fraccion >= CERCA_DEL_CUPO:
        return texto + ' Se acerca al cupo: conviene la copia incremental o el plan siguiente.'
    return texto + ' Queda margen en el cupo.'


def _regla_con_articulo(regla, n):
    """La regla con su artículo, para el texto del resultado y el título del
    gráfico, y si es una fórmula cerrada simple. Con n = 1, el trapecio
    compuesto es la regla del trapecio, y con n = 2, Simpson 1/3 compuesto es
    la regla de Simpson (diapositivas de Integración, p. 22): se nombran así,
    como en el material. El cálculo es el mismo."""
    if regla == dif_int.REGLA_TRAPECIO_COMPUESTO and n == 1:
        return 'la regla del trapecio', True
    if regla == dif_int.REGLA_SIMPSON_COMPUESTO and n == 2:
        return 'la regla de Simpson 1/3', True
    return 'el ' + regla, False


def _presentar_integral(corrida, v):
    """Destacado, decisión, tabla y animación de una integral: un paso por
    tramo, con el área de ese tramo y la ya sumada."""
    resultado = corrida.resultado
    regla = corrida.extra['regla']
    tramos_por_fila = regla == dif_int.REGLA_TRAPECIO_TRAMOS
    if not _completo(resultado):
        v.tabla(resultado.columnas, resultado.filas)
        return
    ver = resultado.verificaciones
    parametros = resultado.parametros
    filas = resultado.filas
    n = parametros['n']
    filas_tabla = list(filas)
    if not tramos_por_fila:
        # Dos filas más: el corchete Σ coeficiente·f y factor·Σ (h/2 o h/3).
        filas_tabla.append(['Σ', None, None, None, ver['corchete']])
        etiqueta = 'h/2·Σ' if regla == dif_int.REGLA_TRAPECIO_COMPUESTO else 'h/3·Σ'
        filas_tabla.append([etiqueta, None, None, ver['factor'], ver['resultado']])
    v.tabla(resultado.columnas, filas_tabla)
    # La regla con su nombre: la fórmula cerrada simple con n = 1 o 2.
    con_la_regla, simple = _regla_con_articulo(regla, n)
    if tramos_por_fila:
        detalle = 'Trapecio en cada uno de los ' + numeros.entero_a_texto(n) + ' tramos'
    elif simple:
        # «Con la regla del trapecio (n = 1) y h = 2,0».
        detalle = ('Con ' + con_la_regla + ' (n = ' + numeros.entero_a_texto(n) + ') y h = '
                   + v.numero(ver['h']))
    else:
        detalle = ('Con ' + con_la_regla + ', n = ' + numeros.entero_a_texto(n) + ' y h = '
                   + v.numero(ver['h']))
    # Con la tabla escrita, cada fila del motor es una fila de la tabla;
    # con la función, un nodo.
    motivos = _motivos_integral(v, filas, corrida.extra['f'] is None, ver['resultado'])
    _destacar(v, 'Integral aproximada', ver['resultado'], detalle + _con_exacta(v, ver, 'exacto', 'exacta') + '.',
              corrida.extra, '' if len(motivos) == 0 else AVISO_NO_SE_DECIDE)
    v.decision = _decision_integral(v, ver['resultado']) if len(motivos) == 0 else _no_se_decide(motivos)
    # Gráfico: la función (o los datos), y en cada paso el área del tramo y
    # la ya sumada, sobre la curva que usa la regla.
    xs = [fila[1] for fila in filas]
    fx = [fila[2] for fila in filas]
    lienzo = v.grafico('El área de cada tramo con ' + con_la_regla, 'x', 'f(x)')
    f = corrida.extra['f']
    if f is not None:
        cx_f, cy_f = vista.muestrear(f, xs[0], xs[n], PUNTOS_DE_LA_CURVA)
        lienzo.serie(cx_f, cy_f, 'serie-1', 'f(x)')
    else:
        lienzo.serie(xs, fx, 'serie-1', 'f(x), la tabla')
    _puntos_de_la_tabla(lienzo, xs, fx, 'serie-1')
    lienzo.agregar_al_fondo(vista.horizontal('guia', 0.0))
    # La recta y = 0 también va en la leyenda: el área de cada tramo llega
    # hasta ella (como el umbral en EDO).
    lienzo.nombrar('guia', 'y = 0')
    lienzo.nombrar('intervalo', 'área del tramo de este paso')
    lienzo.nombrar('serie-4', 'área ya sumada')
    cx, cy, posicion = _contorno(dif_int.REGLA_TRAPECIO_COMPUESTO if tramos_por_fila else regla, xs, fx)
    tramos = ver['tramos']
    for t in vista.indices_de_pasos(len(tramos)):
        desde, hasta, area, acumulada = tramos[t]
        formas = []
        if desde > 0:
            ax, ay = _area_bajo(cx, cy, 0, posicion[desde], MAX_VERTICES_ACUMULADA)
            formas.append(vista.area('serie-4', ax, ay))
        px, py = _area_bajo(cx, cy, posicion[desde], posicion[hasta], MAX_VERTICES_ACUMULADA)
        formas.append(vista.area('intervalo', px, py))
        texto = ('Tramo ' + numeros.entero_a_texto(t + 1) + ' de ' + numeros.entero_a_texto(len(tramos)) + ': ['
                 + v.numero(xs[desde]) + '; ' + v.numero(xs[hasta]) + '], área ≈ ' + v.numero(area)
                 + ', acumulada ≈ ' + v.numero(acumulada) + '.')
        # La fila que se resalta: la que abre el tramo (por tramos) o la que lo cierra.
        v.paso(texto, desde if tramos_por_fila else hasta, formas)
    lienzo.resumen = ('Cada paso pinta el área de un tramo (un trapecio o una parábola de Simpson) y deja '
                      'sombreada la ya sumada; el total es la integral aproximada.')


# ---------------------------------------------------------------------------
# Textos de los problemas de esta unidad que el catálogo no tenía
# ---------------------------------------------------------------------------

def _frase(codigo, explicacion):
    """"Código: explicación." con la primera letra en mayúscula (como el
    catálogo)."""
    if len(codigo) > 0 and 'a' <= codigo[0] <= 'z':
        codigo = chr(ord(codigo[0]) - 32) + codigo[1:]
    return codigo + ': ' + explicacion + '.'


def _paso_no_constante(problema, separador):
    """'paso no constante'. datos: causa, metodo (derivación por
    posición o integración) y, según la causa, fila, paso, h y tolerancia,
    o h, maximo y minimo. Con pasos distintos a propósito, sugiere lo que el
    sitio ofrece para ese método: la derivada en un punto desde la tabla, o
    el trapecio por tramos."""
    d = problema.datos
    if d['causa'] == dif_int.CAUSA_PASO_SIN_RESOLUCION:
        explicacion = ('con x de magnitud ' + vista.texto_de_numero(d['maximo'], separador)
                       + ', un paso de ' + vista.texto_de_numero(d['h'], separador)
                       + ' no se distingue (hace falta un paso de al menos '
                       + vista.texto_de_numero(d['minimo'], separador) + ')')
        return catalogo.Mensaje(_frase(r.PASO_NO_CONSTANTE, explicacion),
                                'Restá un origen a las x (por ejemplo, contá los segundos desde la primera '
                                'lectura).', '')
    explicacion = ('de la fila ' + numeros.entero_a_texto(d['fila'] - 1) + ' a la '
                   + numeros.entero_a_texto(d['fila']) + ' las x avanzan '
                   + vista.texto_de_numero(d['paso'], separador) + ' y el paso de la tabla es '
                   + vista.texto_de_numero(d['h'], separador))
    if d.get('metodo') == dif_int.METODO_POSICION:
        alternativa = 'la derivada en un punto desde la tabla, que no necesita paso constante'
    else:
        alternativa = 'el trapecio por tramos'
    return catalogo.Mensaje(_frase(r.PASO_NO_CONSTANTE, explicacion),
                            'Corregí la x de esa fila; si la tabla tiene pasos distintos a propósito, usá '
                            + alternativa + '.', '')


def _n_impar(problema, separador):
    """'Simpson 1/3 compuesto con n impar'. datos: n y regla."""
    d = problema.datos
    explicacion = 'hay ' + numeros.entero_a_texto(d['n']) + ' subintervalos, y la regla los toma de a dos'
    return catalogo.Mensaje(_frase(r.N_IMPAR, explicacion),
                            'Usá un n par (con una tabla: agregá o sacá una fila), o el trapecio.', '')


def _datos_insuficientes(problema, separador):
    """'datos insuficientes' de la derivación. datos: necesarias, cantidad
    y puntos (por posición), o faltan y cantidad (en un punto, con tabla)."""
    d = problema.datos
    if 'necesarias' in d:
        explicacion = ('la fórmula de ' + numeros.entero_a_texto(d['puntos']) + ' puntos necesita al menos '
                       + numeros.entero_a_texto(d['necesarias']) + ' filas y la tabla tiene '
                       + numeros.entero_a_texto(d['cantidad']))
        return catalogo.Mensaje(_frase(r.DATOS_INSUFICIENTES, explicacion),
                                'Agregá filas a la tabla o elegí una fórmula de menos puntos.', '')
    faltan = [vista.texto_de_numero(x, separador) for x in d['faltan'][:3]]
    explicacion = 'la tabla no tiene ' + ('el punto x = ' if d['cantidad'] == 1 else 'los puntos x = ')
    explicacion += '; '.join(faltan) + (' …' if d['cantidad'] > 3 else '')
    return catalogo.Mensaje(_frase(r.DATOS_INSUFICIENTES, explicacion),
                            'Elegí un x₀ y un h cuyos puntos x₀ + j·h estén en la tabla, u otra fórmula.', '')


def _desordenadas(problema, separador):
    """'abscisas que no están en orden estrictamente creciente' de las
    reglas compuestas y la derivación. datos: filas (las dos del primer par
    que no cumple xᵢ < xᵢ₊₁)."""
    filas = problema.datos['filas']
    explicacion = ('las x de las filas ' + numeros.entero_a_texto(filas[0]) + ' y '
                   + numeros.entero_a_texto(filas[1]) + ' no crecen')
    return catalogo.Mensaje(_frase(r.ABSCISAS_DESORDENADAS, explicacion),
                            'Ordená la tabla por x y sacá las x repetidas: el sitio no la ordena solo.', '')


def _punto_ambiguo(problema, separador):
    """'punto ambiguo': un x₀ + j·h coincide con más de una fila (dentro de
    la tolerancia). datos: x, filas y cantidad."""
    d = problema.datos
    filas = [numeros.entero_a_texto(f) for f in d['filas']]
    explicacion = ('x = ' + vista.texto_de_numero(d['x'], separador) + ' coincide con las filas '
                   + ', '.join(filas) + ' de la tabla')
    return catalogo.Mensaje(_frase(r.PUNTO_AMBIGUO, explicacion),
                            'Revisá las x repetidas o casi iguales: el sitio no elige una por su cuenta.', '')


catalogo.registrar({
    (r.ERROR_VALIDACION, r.PASO_NO_CONSTANTE, ''): _paso_no_constante,
    (r.ERROR_VALIDACION, r.N_IMPAR, ''): _n_impar,
    (r.ERROR_VALIDACION, r.DATOS_INSUFICIENTES, dif_int.VARIANTE_DATOS): _datos_insuficientes,
    (r.ERROR_VALIDACION, r.ABSCISAS_DESORDENADAS, dif_int.VARIANTE_ORDEN): _desordenadas,
    (r.ERROR_VALIDACION, r.PUNTO_AMBIGUO, ''): _punto_ambiguo,
})


# ---------------------------------------------------------------------------
# La operación
# ---------------------------------------------------------------------------

# Métodos de la unidad: clave del <option> → (calcular, presentar, traducción
# de los campos).
METODOS = {
    'posicion': (_calcular_posicion, _presentar_posicion, TRADUCCION_DERIVADA),
    'punto_tabla': (_calcular_punto_tabla, _presentar_punto, TRADUCCION_DERIVADA),
    'punto_funcion': (_calcular_punto_funcion, _presentar_punto, TRADUCCION_DERIVADA),
    'trapecio_tabla': (_calculador_tabla(dif_int.REGLA_TRAPECIO_COMPUESTO), _presentar_integral,
                       TRADUCCION_INTEGRAL),
    'simpson_tabla': (_calculador_tabla(dif_int.REGLA_SIMPSON_COMPUESTO), _presentar_integral,
                      TRADUCCION_INTEGRAL),
    'trapecio_funcion': (_calculador_funcion(dif_int.REGLA_TRAPECIO_COMPUESTO), _presentar_integral,
                         TRADUCCION_INTEGRAL),
    'simpson_funcion': (_calculador_funcion(dif_int.REGLA_SIMPSON_COMPUESTO), _presentar_integral,
                        TRADUCCION_INTEGRAL),
    'tramos': (_calcular_tramos, _presentar_integral, TRADUCCION_INTEGRAL),
}


def _traducir_campos(resultado, traduccion):
    """Pone en cada Problema del Resultado el nombre del campo de la página
    (los del motor son los de sus parámetros)."""
    problemas = [resultado.error_validacion, resultado.motivo_corte]
    problemas.extend(resultado.no_calculable)
    problemas.extend(resultado.advertencias)
    for problema in problemas:
        if problema is None:
            continue
        campo = problema.datos.get('campo')
        if campo in traduccion:
            problema.datos['campo'] = traduccion[campo]


async def calcular_dif_int(datos, cesion):
    """Lee el método y corre el elegido."""
    formulario = vista.Formulario(datos)
    metodo = formulario.opcion('metodo', METODOS)
    resultado, extra = await METODOS[metodo][0](formulario, cesion)
    return Corrida(formulario, metodo, resultado, extra)


def presentar_dif_int(corrida, datos):
    """La respuesta de ui/vista.py: problemas, destacado y lo del método."""
    v = vista.Vista(corrida.formulario.separador)
    v.problemas_del_formulario(corrida.formulario)
    if corrida.resultado is not None:
        # La derivada en un punto dice su traducción (la exacta depende de
        # la fórmula); los demás métodos usan la de METODOS.
        traduccion = corrida.extra['traduccion'] if 'traduccion' in corrida.extra else METODOS[corrida.metodo][2]
        _traducir_campos(corrida.resultado, traduccion)
        v.problemas_del_resultado(corrida.resultado)
        METODOS[corrida.metodo][1](corrida, v)
    return v.armar()


despachador.registrar('dif_int', calcular_dif_int, presentar_dif_int)
