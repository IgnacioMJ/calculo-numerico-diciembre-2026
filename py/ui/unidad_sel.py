# unidad_sel.py — Conector de la unidad de sistemas de ecuaciones lineales
# (Unidad 3): entre la página sel.html y el motor motor/sel.py.
#
# Qué hace: registra la operación 'sel' en el despachador. Su pedido lleva
# los textos del formulario de sel.html:
#   separador:    ',' o '.' (el de la página);
#   metodo:       uno de los de METODOS (el <select name="metodo">);
#   A:            la matriz, una fila por renglón (Formulario.matriz);
#   b:            los términos independientes (Formulario.lista);
#   x0:           x⁽⁰⁾ de los iterativos; vacío es x⁽⁰⁾ = 0;
#   omega:        el ω de SOR;
#   ema, maximo, comparacion: el criterio de corte de los iterativos;
#   capacidades:  la capacidad de cada nodo en peticiones/s; vacío si no se
#                 quiere la decisión;
#   nombres:      el nombre de cada nodo, separados por «;»; vacío si no se
#                 quieren (el eje del gráfico y la decisión los usan).
# La respuesta es la de ui/vista.py (problemas, destacado, decisión, tabla,
# gráfico y pasos de la animación), que dibuja js/unidad.js.
#
# Los gráficos:
#   - Gauss: la matriz ampliada [A | b] como una grilla, con un cuadro por
#     coeficiente distinto de 0, en cada operación de fila de la tabla. Se ve
#     la fila que cambia, la fila pivote y cómo se vacía el triángulo de
#     abajo; después, la sustitución hacia atrás fila por fila;
#   - Jacobi, Gauss-Seidel y SOR: una barra por incógnita (la carga de cada
#     nodo) en cada iteración, x⁽ᵏ⁻¹⁾ como puntos y la capacidad de cada
#     nodo como una raya, si se escribió (la barra que llega a su capacidad
#     cambia de color).
# Los ejes marcan cada columna y cada ecuación de la grilla (x₁ … xₙ, b y
# E₁ … Eₙ) y cada nodo de las barras (los nombres, si se escribieron, van en
# el título del eje), en lugar de las marcas automáticas de vista (0, 2,
# 4…), que no caen en ellos.
# La decisión de Sistemas: la utilización uᵢ = xᵢ/cᵢ de cada nodo
# (motor/sel.py, utilizacion) dice cuál se satura primero. Se toma solo con
# una solución: Gauss completo sin pivote chico, o un iterativo que
# convergió sin que el residuo lo desmienta. Si no, un texto que dice por qué
# no se puede decidir.
# Situación de Sistemas: flujo de peticiones en una red de servidores.

from motor import iterativo, numeros, sel
from motor import resultado as r

from . import catalogo, despachador, grafico, vista

# Cifras de los números en el texto de la decisión (el destacado y la tabla
# tienen todas).
CIFRAS_DECISION = 4

# Incógnitas que entran en el destacado y en el texto de cada paso: con más,
# el vector se lee en la tabla.
MAX_N_TEXTO = 6

# Ecuaciones hasta las que se dibuja la grilla de Gauss: con n = 10 son 110
# cuadros por paso y menos de 90 pasos; con n = 50 serían cientos de miles
# de formas, demasiado para la respuesta.
MAX_N_GRILLA = 10

# Medio lado del cuadro de un coeficiente y media barra de un nodo, en las
# unidades del gráfico (de una columna a la siguiente hay 1).
MEDIO_CUADRO = 0.4
MEDIA_BARRA = 0.3
MEDIA_RAYA = 0.45       # la raya de la capacidad, un poco más ancha que la barra

# Nodos hasta los que el eje de las barras marca cada uno (con más, las
# marcas automáticas de vista: los rótulos no entrarían).
MAX_N_MARCAS = 10

# El error está estancado si en la segunda mitad de las iteraciones bajó
# menos que esta fracción: a ese ritmo, que baje a la mitad llevaría más de
# 10⁸ veces esas iteraciones, muchas más que las que admite la página
# (motor/sel.py, MAX_CELDAS). Con ρ(T) = 1 queda igual o cambia en el
# redondeo.
DESCENSO_MINIMO = 1e-9

# Dígitos como subíndices y superíndices, para los textos (E₂, x⁽¹²⁾).
_SUBINDICES = {'0': '₀', '1': '₁', '2': '₂', '3': '₃', '4': '₄', '5': '₅', '6': '₆', '7': '₇', '8': '₈', '9': '₉'}
_SUPERINDICES = {'0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴', '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸',
                 '9': '⁹'}


class Corrida:
    """Lo que devuelve calcular: el formulario leído, el método, las
    capacidades (lista o None), los nombres de los nodos (lista de textos o
    None), n (las ecuaciones de A, o None si no se pudo leer) y el Resultado
    del motor (o None si el formulario tuvo problemas)."""

    def __init__(self, formulario, metodo, capacidades, nombres, n, resultado):
        self.formulario = formulario
        self.metodo = metodo
        self.capacidades = capacidades
        self.nombres = nombres
        self.n = n
        self.resultado = resultado


# ---------------------------------------------------------------------------
# Textos
# ---------------------------------------------------------------------------

def _subindice(k):
    """El entero k ≥ 0 escrito con subíndices (12 → '₁₂')."""
    return ''.join([_SUBINDICES[c] for c in numeros.entero_a_texto(k)])


def _iteracion(k):
    """x⁽ᵏ⁾ con k en superíndice, entre paréntesis (como en las diapositivas)."""
    return 'x⁽' + ''.join([_SUPERINDICES[c] for c in numeros.entero_a_texto(k)]) + '⁾'


def _entero(k):
    """Un entero como texto, con numeros.py."""
    return numeros.entero_a_texto(k)


def _corto(x, separador):
    """Un double con CIFRAS_DECISION cifras significativas, para la decisión
    (solo se muestra: el cálculo no se redondea)."""
    return numeros.con_separador(numeros.texto_g(x, CIFRAS_DECISION), separador)


def _vector(v, valores):
    """'(x₁; x₂; …)' con todas las cifras (la cadena más corta de ida y
    vuelta) y el separador de la página. El ';' separa las componentes,
    porque la coma puede ser el separador decimal."""
    return '(' + '; '.join([v.numero(x) for x in valores]) + ')'


def _lista_de_nodos(nodos):
    """'2, 3 y 5' (o 'ninguno')."""
    if len(nodos) == 0:
        return 'ninguno'
    textos = [_entero(i) for i in nodos]
    if len(textos) == 1:
        return textos[0]
    return ', '.join(textos[:-1]) + ' y ' + textos[-1]


def _tiene(problemas, codigo):
    """Si la lista de problemas tiene uno con ese código."""
    for problema in problemas:
        if problema.codigo == codigo:
            return True
    return False


def _frase(codigo, explicacion):
    """"Código: explicación." con la primera letra en mayúscula, como los
    textos del catálogo."""
    if len(codigo) > 0 and 'a' <= codigo[0] <= 'z':
        codigo = chr(ord(codigo[0]) - 32) + codigo[1:]
    return codigo + ': ' + explicacion + '.'


# ---------------------------------------------------------------------------
# Textos de los problemas del motor que el catálogo de la base no tiene.
# "Parámetro fuera de rango" de SEL ya tiene texto en la base: muestra la
# causa del motor tal cual (motor/sel.py, CAUSA_*).
# ---------------------------------------------------------------------------

def _divisor_cero_diagonal(problema, separador):
    """'divisor cero' con aᵢᵢ = 0: Jacobi, Gauss-Seidel y SOR dividen por la
    diagonal. datos: filas (desde 1)."""
    filas = problema.datos['filas']
    nombres = ['a' + _subindice(i) + _subindice(i) for i in filas]
    if len(nombres) == 1:
        cuales = nombres[0] + ' = 0'
    else:
        cuales = ', '.join(nombres[:-1]) + ' y ' + nombres[-1] + ' valen 0'
    return catalogo.Mensaje(_frase(r.DIVISOR_CERO, cuales + ', y Jacobi, Gauss-Seidel y SOR dividen por aᵢᵢ'),
                            'Reordená las ecuaciones para que la diagonal no tenga ceros, o usá Gauss con '
                            'pivoteo parcial.', '')


def _pivote_nulo(problema, separador):
    """'pivote nulo' de Gauss: todos los candidatos de una columna valen 0.
    datos: causa (sel.CAUSA_SINGULAR o CAUSA_SINGULAR_PRECISION) y columna."""
    d = problema.datos
    explicacion = ('en la columna ' + _entero(d['columna']) + ' todos los candidatos a pivote valen 0: '
                   + d['causa'])
    if d['causa'] == sel.CAUSA_SINGULAR:
        sugerencia = ('La incógnita x' + _subindice(d['columna']) + ' no aparece en ninguna ecuación: el '
                      'sistema no tiene solución única.')
    else:
        sugerencia = ('Las ecuaciones son dependientes (una es combinación de las otras), o casi: el sistema '
                      'no tiene solución única.')
    return catalogo.Mensaje(_frase(r.PIVOTE_NULO, explicacion), sugerencia, '')


def _desbordamiento_sel(problema, separador):
    """'desbordamiento o resultado no numérico' en un intermedio de SEL.
    datos: iteracion y variable (iterativos; variable None si fue el error)
    o etapa y fila (Gauss)."""
    d = problema.datos
    if 'iteracion' in d:
        que = 'el error' if d['variable'] is None else 'x' + _subindice(d['variable'])
        explicacion = 'en la iteración ' + _entero(d['iteracion']) + ', ' + que + ' dio un valor que no es finito'
        sugerencia = ('Las iteraciones crecen sin límite. Reordená las ecuaciones para que en cada fila |aᵢᵢ| '
                      'sea mayor que la suma de los otros |aᵢⱼ|, probá otro ω si es SOR, o usá la eliminación '
                      'gaussiana con pivoteo parcial.')
    else:
        explicacion = ('en la etapa ' + _entero(d['etapa']) + ', la fila ' + _entero(d['fila'])
                       + ' dio un valor que no es finito')
        sugerencia = 'Probá con coeficientes más chicos (dividí cada ecuación por un mismo número).'
    return catalogo.Mensaje(_frase(r.DESBORDAMIENTO, explicacion), sugerencia, '')


def _no_diagonal_dominante(problema, separador):
    """El aviso de la diapositiva (Métodos Iterativos, p. 18 y 19): sin
    diagonal estrictamente dominante, |aᵢᵢ| > Σⱼ≠ᵢ |aᵢⱼ|, no está garantizado
    que Jacobi y Gauss-Seidel converjan (el motor no lo da con SOR, que el
    teorema no cubre). datos: filas (desde 1) donde no se cumple."""
    filas = problema.datos['filas']
    donde = ('en la fila ' if len(filas) == 1 else 'en las filas ') + _lista_de_nodos(filas)
    explicacion = (donde + ', |aᵢᵢ| no es mayor que la suma de los otros |aᵢⱼ|: no se cumple la condición de la '
                   'diapositiva que garantiza que Jacobi y Gauss-Seidel converjan (pueden converger igual)')
    return catalogo.Mensaje(_frase(r.NO_DIAGONAL_DOMINANTE, explicacion),
                            'Si no converge, reordená las ecuaciones para que en cada fila |aᵢᵢ| sea mayor que la '
                            'suma de los otros |aᵢⱼ|.', '')


def _pivote_chico(problema, separador):
    """'pivote chico respecto de su fila' de Gauss: |pivote| ≤ n·u·s,
    con s el mayor |aᵢⱼ| de la fila original del pivote. datos: columnas
    (desde 1), y pivote y escala del primero."""
    d = problema.datos
    columnas = d['columnas']
    donde = ('en la columna ' if len(columnas) == 1 else 'en las columnas ') + _lista_de_nodos(columnas)
    explicacion = (donde + ', el pivote es del orden del redondeo frente a los coeficientes de su fila (vale '
                   + _corto(d['pivote'], separador) + ' y el mayor de su fila, ' + _corto(d['escala'], separador)
                   + '). La matriz es singular o casi, y x puede estar muy lejos de la solución: mirá el residuo')
    return catalogo.Mensaje(_frase(r.PIVOTE_CHICO, explicacion),
                            'Revisá si una ecuación es combinación de las otras: en ese caso el sistema no tiene '
                            'solución única.', '')


def _error_mayor_que_ema(problema, separador):
    """'error estimado mayor que el EMA' de un iterativo que convergió: el
    residuo prueba que el error real es mayor que el EMA (motor/sel.py,
    _aviso_del_residuo). datos: iteracion, cota (‖r‖∞/‖A‖∞), norma_residuo y
    ema."""
    d = problema.datos
    explicacion = ('el residuo ‖b − A·x‖∞ = ' + _corto(d['norma_residuo'], separador) + ' muestra que '
                   + _iteracion(d['iteracion']) + ' está a por lo menos ' + _corto(d['cota'], separador)
                   + ' de la solución exacta (el error es por lo menos ‖r‖∞/‖A‖∞, con r = b − Ax el vector '
                   'residual), más que el EMA (' + _corto(d['ema'], separador) + '). El corte se cumplió porque '
                   'el método avanzó muy poco entre dos iteraciones, no porque haya llegado')
    return catalogo.Mensaje(_frase(r.ERROR_MAYOR_QUE_EMA, explicacion),
                            'En SOR, probá otro ω; si no, achicá el EMA.', '')


catalogo.registrar({
    (r.MOTIVO_CORTE, r.DIVISOR_CERO, sel.VARIANTE_DIAGONAL): _divisor_cero_diagonal,
    (r.MOTIVO_CORTE, r.PIVOTE_NULO, ''): _pivote_nulo,
    (r.MOTIVO_CORTE, r.DESBORDAMIENTO, sel.VARIANTE_INTERMEDIOS): _desbordamiento_sel,
    (r.ADVERTENCIA, r.NO_DIAGONAL_DOMINANTE, ''): _no_diagonal_dominante,
    (r.ADVERTENCIA, r.PIVOTE_CHICO, ''): _pivote_chico,
    (r.ADVERTENCIA, r.ERROR_MAYOR_QUE_EMA, ''): _error_mayor_que_ema,
})


# ---------------------------------------------------------------------------
# Lectura del formulario y cálculo
# ---------------------------------------------------------------------------

def _lista_opcional(formulario, campo):
    """Una lista que se puede dejar vacía (x⁽⁰⁾, capacidades): None si no se
    escribió nada o si no se pudo leer (el problema queda anotado en el
    formulario), o la lista."""
    valores = formulario.lista(campo)
    if valores is None or len(valores) == 0:
        return None
    return valores


def _leer_corte(formulario):
    """El EMA, el máximo, la comparación y x⁽⁰⁾ (None: x⁽⁰⁾ = 0) de los
    iterativos."""
    ema = formulario.numero('ema')
    maximo = formulario.entero('maximo')
    comparacion = formulario.opcion('comparacion', iterativo.COMPARACIONES)
    x0 = _lista_opcional(formulario, 'x0')
    return ema, maximo, comparacion, x0


async def _calcular_gauss(formulario, a, b, cesion):
    """Gauss con pivoteo parcial: no tiene más parámetros que A y b."""
    if formulario.hay_problemas():
        return None
    return await despachador.recorrer(sel.eliminacion_gaussiana(a, b), cesion)


async def _calcular_jacobi(formulario, a, b, cesion):
    """Jacobi con el criterio de corte del formulario."""
    ema, maximo, comparacion, x0 = _leer_corte(formulario)
    if formulario.hay_problemas():
        return None
    return await despachador.recorrer(sel.jacobi(a, b, ema, comparacion, maximo, x0), cesion)


async def _calcular_gauss_seidel(formulario, a, b, cesion):
    """Gauss-Seidel con el criterio de corte del formulario."""
    ema, maximo, comparacion, x0 = _leer_corte(formulario)
    if formulario.hay_problemas():
        return None
    return await despachador.recorrer(sel.gauss_seidel(a, b, ema, comparacion, maximo, x0), cesion)


async def _calcular_sor(formulario, a, b, cesion):
    """SOR con su ω y el criterio de corte del formulario."""
    omega = formulario.numero('omega')
    ema, maximo, comparacion, x0 = _leer_corte(formulario)
    if formulario.hay_problemas():
        return None
    return await despachador.recorrer(sel.sor(a, b, omega, ema, comparacion, maximo, x0), cesion)


# ---------------------------------------------------------------------------
# La decisión: qué nodo se satura primero
# ---------------------------------------------------------------------------

def _nodo(corrida, i):
    """'el nodo i', con su nombre si se escribió: 'el nodo 5 (base de datos)'."""
    texto = 'el nodo ' + _entero(i)
    if corrida.nombres is not None:
        texto += ' (' + corrida.nombres[i - 1] + ')'
    return texto


def _usos(corrida, uso, s):
    """' Uso de cada nodo: u₁ ≈ 35,23 % (balanceador); …': la utilización de
    todos los nodos, redondeada solo para leerla (el ';' separa, porque la
    coma puede ser el separador decimal)."""
    partes = []
    for i in range(len(uso.valores)):
        # uᵢ en por ciento y, si se escribió, el nombre del nodo.
        parte = 'u' + _subindice(i + 1) + ' ≈ ' + _corto(uso.valores[i] * 100.0, s) + ' %'
        if corrida.nombres is not None:
            parte += ' (' + corrida.nombres[i] + ')'
        partes.append(parte)
    return ' Uso de cada nodo: ' + '; '.join(partes) + '.'


def _textos_de_la_matriz(texto):
    """Los textos de los números de un campo, fila por fila, partidos como
    en vista.Formulario.matriz: un renglón por fila (sin los vacíos) y los
    números separados por espacios, tabulaciones o «;»."""
    filas = []
    for linea in texto.replace('\r', '\n').split('\n'):
        fila = []
        pieza = ''
        for c in linea + ' ':
            if c in (' ', '\t', ';'):
                if pieza != '':
                    fila.append(pieza)
                pieza = ''
            else:
                pieza += c
        if len(fila) > 0:
            filas.append(fila)
    return filas


def _por_que_no_es_una_red(corrida, x):
    """Por qué los datos no son los del escenario o las cargas x no son
    posibles (una frase), o None si se puede decidir. La decisión vale para
    una red de servidores: A = I − Pᵀ con una P de ruteo válida y b ≥ 0
    (motor/sel.py, red_del_sistema), y cargas no negativas."""
    formulario = corrida.formulario
    textos_a = _textos_de_la_matriz(formulario.texto('A'))
    textos_b = [texto for fila in _textos_de_la_matriz(formulario.texto('b')) for texto in fila]
    problema = sel.red_del_sistema(textos_a, textos_b, formulario.separador)
    if problema is not None:
        d = problema.datos
        if d['causa'] == sel.CAUSA_NEGATIVO:
            return 'la llegada de afuera d' + _nodo(corrida, d['nodo']) + ' (en b) es negativa'
        if d['causa'] == sel.CAUSA_PROBABILIDAD_NEGATIVA:
            i, j = d['fila'], d['columna']
            if i == j:
                return ('el coeficiente de la diagonal de la fila ' + _entero(i) + ' de A es mayor que 1: '
                        + _nodo(corrida, i) + ' se mandaría a sí mismo una fracción negativa')
            return ('el coeficiente de la fila ' + _entero(j) + ', columna ' + _entero(i) + ' de A es positivo: '
                    + _nodo(corrida, i) + ' le mandaría a' + _nodo(corrida, j)[1:] + ' una fracción negativa de '
                    'lo que procesa')
        if d['causa'] == sel.CAUSA_SUMA_MAYOR_QUE_1:
            return ('la columna ' + _entero(d['fila']) + ' de A suma menos que 0: ' + _nodo(corrida, d['fila'])
                    + ' derivaría más del 100 % de lo que procesa, y la red crearía peticiones')
        return ('desde ' + ('el nodo ' if len(d['nodos']) == 1 else 'los nodos ') + _lista_de_nodos(d['nodos'])
                + ' no se llega a ninguna salida: las peticiones darían vueltas para siempre')
    # Con una red, la solución exacta no es negativa; una carga negativa no
    # es posible.
    for i in range(len(x)):
        if x[i] < 0.0:
            return ('la carga d' + _nodo(corrida, i + 1) + ' da negativa (' + _corto(x[i], corrida.formulario.separador)
                    + ' peticiones/s), y eso no es posible')
    return None


def _decidir(corrida, v, x):
    """Escribe en v.decision qué se decide con las cargas x, que tienen que
    ser una solución (los que llaman lo controlan): con las capacidades, la
    utilización uᵢ = xᵢ/cᵢ de cada nodo y cuál se satura primero
    (motor/sel.py, utilizacion: holgado hasta el 80 %, cerca del límite
    hasta el 100 %, saturado desde ahí). Antes, que los datos sean los de
    una red y las cargas sean posibles; si no, la decisión es neutra, con
    el motivo. Un problema con las capacidades se suma a la lista."""
    s = v.separador
    motivo = _por_que_no_es_una_red(corrida, x)
    if motivo is not None:
        v.decision = ('Con estos datos no se decide qué nodo se satura, porque ' + motivo + '. La decisión es para una '
                      'red de servidores: A = I − Pᵀ, con cada fracción pᵢⱼ ≥ 0 y ningún nodo que derive más '
                      'del 100 % de lo que procesa, y llegadas b ≥ 0.')
        return
    if corrida.capacidades is None:
        v.decision = ('Escribí la capacidad de cada nodo (peticiones/s) para ver su utilización uᵢ = xᵢ/Cᵢ '
                      'y cuál se satura primero.')
        return
    uso = sel.utilizacion(x, corrida.capacidades)
    if uso.problema is not None:
        v.problema(uso.problema)
        return
    n = len(x)
    # El nodo más exigido: el de mayor utilización (el primero si empatan).
    peor = 0
    for i in range(1, n):
        if uso.valores[i] > uso.valores[peor]:
            peor = i
    saturados = [i + 1 for i in range(n) if uso.estados[i] == sel.ESTADO_SATURADO]
    al_limite = [i + 1 for i in range(n) if uso.estados[i] == sel.ESTADO_AL_LIMITE]
    # Las cuentas del más exigido, redondeadas solo para leerlas.
    nodo = _nodo(corrida, peor + 1)
    cuentas = ('procesa ' + _corto(x[peor], s) + ' peticiones/s y su capacidad es '
               + _corto(corrida.capacidades[peor], s) + ' (u' + _subindice(peor + 1) + ' ≈ '
               + _corto(uso.valores[peor] * 100.0, s) + ' %)')
    resto = ('Saturados: ' + _lista_de_nodos(saturados) + '. Cerca del límite (más del 80 %): '
             + _lista_de_nodos(al_limite) + '.')
    if len(saturados) > 0:
        # El consejo de la caché solo tiene sentido si el saturado es la base.
        consejo = ' (por ejemplo, que la caché acierte más)' if 'base de datos' in nodo else ''
        v.decision = ('Se satura primero ' + nodo + ': ' + cuentas + '. Hay que darle más '
                      'capacidad o bajarle la carga antes del pico' + consejo + '. ' + resto + _usos(corrida, uso, s))
    elif len(al_limite) > 0:
        v.decision = ('Ningún nodo pasa su capacidad, pero ' + nodo + ' está cerca del límite: ' + cuentas
                      + '. Conviene sumarle capacidad antes de que crezca la demanda. ' + resto + _usos(corrida, uso, s))
    else:
        v.decision = ('Todos los nodos quedan por debajo del 80 % de su capacidad: la red aguanta el pico. El '
                      'más exigido es ' + nodo + ': ' + cuentas + '.' + _usos(corrida, uso, s))


# ---------------------------------------------------------------------------
# Gauss con pivoteo parcial: destacado, tabla y la grilla de [A | b]
# ---------------------------------------------------------------------------

def _cuadro(clase, j, i):
    """El cuadro del coeficiente de la fila i y la columna j: centrado en
    (j, −i), así la fila 1 queda arriba como en la matriz."""
    return vista.area(clase, [j - MEDIO_CUADRO, j + MEDIO_CUADRO, j + MEDIO_CUADRO, j - MEDIO_CUADRO],
                      [-i - MEDIO_CUADRO, -i - MEDIO_CUADRO, -i + MEDIO_CUADRO, -i + MEDIO_CUADRO])


def _cuadros(matriz, n, cambian, pivote, resueltas):
    """Las formas de un paso: un cuadro por coeficiente distinto de 0 de las
    filas ya escritas de [A | b]. Clase: 'serie-2' las filas que cambian,
    'intervalo' la fila pivote, 'serie-3' las filas con xᵢ ya calculado y
    'serie-1' las demás. Un 0 exacto no se dibuja: así se ve cómo se vacía
    el triángulo de abajo."""
    formas = []
    for i in range(1, n + 1):
        fila = matriz[i - 1]
        if fila is None:
            continue
        if i in cambian:
            clase = 'serie-2'
        elif i == pivote:
            clase = 'intervalo'
        elif i in resueltas:
            clase = 'serie-3'
        else:
            clase = 'serie-1'
        for j in range(1, n + 2):
            if fila[j - 1] != 0.0:
                formas.append(_cuadro(clase, j, i))
    return formas


def _texto_gauss(v, fila, n):
    """El texto del paso de una fila de la tabla de Gauss."""
    etapa, operacion, i, otra, multiplicador = fila[:5]
    ei = 'E' + _subindice(i)
    if operacion == sel.OP_INICIAL:
        return 'Matriz ampliada [A | b]: la ecuación ' + ei + ' como se escribió.'
    if operacion == sel.OP_INTERCAMBIO:
        return ('Etapa ' + _entero(etapa) + ', pivoteo parcial: ' + ei + ' ↔ E' + _subindice(otra)
                + '. El pivote es el de mayor magnitud de la columna ' + _entero(etapa) + ' desde la diagonal '
                'hacia abajo, máx |aᵢₖ| con k ≤ i ≤ n, y pasa a la diagonal.')
    if operacion == sel.OP_ELIMINACION:
        ik = _subindice(i) + _subindice(etapa)
        texto = ('Etapa ' + _entero(etapa) + ': ' + ei + ' − m' + ik + '·E' + _subindice(etapa) + ' → ' + ei
                 + ', con m' + ik + ' = a' + ik + '/a' + _subindice(etapa) + _subindice(etapa) + ' = '
                 + v.numero(multiplicador) + '.')
        # Con m = 0 (exacto: aᵢₖ ya era 0) la fila no cambia.
        if multiplicador == 0.0:
            return texto + ' a' + ik + ' ya era 0: la fila no cambia.'
        return texto + ' Así a' + ik + ' queda en 0.'
    # xᵢ = (bᵢ − aᵢ,ᵢ₊₁·xᵢ₊₁ − … − aᵢₙ·xₙ)/aᵢᵢ, con los términos ya conocidos
    # (a lo sumo dos escritos; con más, el primero, "…" y el último).
    terminos = ['a' + _subindice(i) + _subindice(j) + '·x' + _subindice(j) for j in range(i + 1, n + 1)]
    if len(terminos) > 2:
        terminos = [terminos[0], '…', terminos[-1]]
    diagonal = 'a' + _subindice(i) + _subindice(i)
    if len(terminos) == 0:
        formula = 'b' + _subindice(i) + '/' + diagonal
    else:
        formula = '(b' + _subindice(i) + ' − ' + ' − '.join(terminos) + ')/' + diagonal
    return 'Sustitución hacia atrás: x' + _subindice(i) + ' = ' + formula + ' = ' + v.numero(fila[-1]) + '.'


def _grilla_de_gauss(resultado, n, v):
    """La animación de Gauss: la matriz ampliada en cada fila de la tabla.
    Recorre todas las filas para llevar el estado de [A | b] y dibuja las de
    vista.indices_de_pasos."""
    lienzo = v.grafico('La matriz ampliada [A | b] en cada operación de fila', 'columna: coeficiente de xⱼ, y b',
                       'ecuación Eᵢ')
    # La raya que separa A de b, y los corchetes de la matriz: van de 0,5 a
    # n + 1,5 en x y de −n − 0,5 a −0,5 en y, así los extremos del dibujo
    # (y el eje que arma vista) no dependen de qué coeficientes valen 0.
    lienzo.agregar_al_fondo(vista.vertical('guia', n + 0.5))
    for borde, adentro in ((0.5, 0.65), (n + 1.5, n + 1.35)):
        lienzo.agregar_al_fondo(vista.linea('guia', [adentro, borde, borde, adentro],
                                            [-0.5, -0.5, -n - 0.5, -n - 0.5]))
    lienzo.nombrar('serie-1', 'coeficiente distinto de 0')
    lienzo.nombrar('serie-2', 'fila que cambia en este paso')
    lienzo.nombrar('intervalo', 'fila pivote')
    lienzo.nombrar('serie-3', 'fila con xᵢ ya calculado')
    # El estado de [A | b]: la fila i (coeficientes y bᵢ), o None si
    # todavía no se escribió; y las filas con xᵢ ya calculado.
    matriz = [None] * n
    resueltas = []
    elegidas = set(vista.indices_de_pasos(len(resultado.filas)))
    for indice in range(len(resultado.filas)):
        fila = resultado.filas[indice]
        operacion = fila[1]
        i = fila[2]
        otra = fila[3]
        cambian = [i]
        pivote = None
        if operacion == sel.OP_SUSTITUCION:
            resueltas.append(i)
        elif operacion == sel.OP_INTERCAMBIO:
            # El intercambio ocupa dos filas de la tabla (una por ecuación).
            # Con la primera ya se intercambia todo, así el dibujo nunca
            # muestra una ecuación repetida; la segunda no cambia nada.
            if i < otra:
                matriz[i - 1], matriz[otra - 1] = matriz[otra - 1], matriz[i - 1]
            matriz[i - 1] = fila[5:5 + n + 1]
            cambian = [i, otra]
        else:
            matriz[i - 1] = fila[5:5 + n + 1]
            if operacion == sel.OP_ELIMINACION:
                pivote = otra
        if indice in elegidas:
            v.paso(_texto_gauss(v, fila, n), indice, _cuadros(matriz, n, cambian, pivote, resueltas))
    lienzo.resumen = ('Cada paso es una fila de la tabla: el pivoteo parcial sube a la diagonal el de mayor '
                      'magnitud de la columna k desde la diagonal hacia abajo, la eliminación vacía la columna '
                      'debajo del pivote y la sustitución hacia atrás despeja de xₙ a x₁.')


def _poner_marcas(respuesta, eje, desde, hasta, valores, rotulos):
    """Cambia las marcas automáticas del eje ('x' o 'y') del gráfico de la
    respuesta por una en cada uno de los valores, con su rótulo. desde y
    hasta son los extremos de lo dibujado en ese eje: con ellos se rehace el
    mismo eje que armó vista (grafico.eje), así cada marca cae en su lugar."""
    if eje == 'x':
        medida = grafico.eje(desde, hasta, grafico.MAXIMO_MARCAS_X)
        fracciones = [grafico.fraccion(valor, medida) for valor in valores]
    else:
        medida = grafico.eje(desde, hasta, grafico.MAXIMO_MARCAS_Y)
        fracciones = [grafico.fraccion_invertida(valor, medida) for valor in valores]
    textos = respuesta['grafico']['eje_' + eje]
    textos['rotulos'] = list(rotulos)
    textos['posiciones'] = [numeros.texto_mas_corto(f * 100.0) + '%' for f in fracciones]
    respuesta['geometria']['grafico']['marcas_' + eje] = fracciones


def _marcas_de_la_grilla(n):
    """Las marcas de la grilla de Gauss: x₁ … xₙ y b en x (la columna j en
    x = j), y E₁ … Eₙ en y (la ecuación i en y = −i). Los extremos son los
    de los corchetes de la matriz (_grilla_de_gauss)."""
    def ajustar(respuesta):
        _poner_marcas(respuesta, 'x', 0.5, n + 1.5, [j for j in range(1, n + 2)],
                      ['x' + _subindice(j) for j in range(1, n + 1)] + ['b'])
        _poner_marcas(respuesta, 'y', -n - 0.5, -0.5, [-i for i in range(1, n + 1)],
                      ['E' + _subindice(i) for i in range(1, n + 1)])
    return ajustar


def _presentar_gauss(corrida, v):
    """Destacado, decisión, tabla y animación de Gauss. Devuelve el ajuste
    de las marcas de los ejes (para la respuesta ya armada), o None si no
    dibujó la grilla."""
    resultado = corrida.resultado
    n = len(resultado.columnas) - 7     # Etapa, Operación, Fila, Fila pivote, Multiplicador, X1…Xn, b, Valor
    if resultado.motivo_corte is not None and resultado.motivo_corte.codigo == r.CALCULO_COMPLETO:
        x = resultado.verificaciones['solucion']
        detalle = 'Cálculo completo: eliminación gaussiana con pivoteo parcial y sustitución hacia atrás.'
        norma = resultado.verificaciones['norma_residuo']
        if norma is not None:
            detalle += ' Vector residual r = b − Ax: ‖r‖∞ = ' + v.numero(norma) + '.'
        valor = _vector(v, x) if n <= MAX_N_TEXTO else 'x₁ … x' + _subindice(n) + ': en la tabla'
        # Un pivote del orden del redondeo: la cuenta terminó, pero x puede
        # no ser la solución (matriz singular o casi). No se decide con él.
        if _tiene(resultado.advertencias, r.PIVOTE_CHICO):
            detalle += (' Pero hubo un pivote del orden del redondeo: la matriz es singular o casi, y este x puede '
                        'estar muy lejos de la solución.')
            v.destacar('x calculado', valor, '', detalle, vista.AVISO)
            v.decision = ('Hubo un pivote del orden del redondeo (la matriz es singular o casi): con este x no se '
                          'puede decidir qué nodo se satura.')
        else:
            v.destacar('Solución x', valor, '', detalle, vista.OK)
            _decidir(corrida, v, x)
    v.tabla(resultado.columnas, resultado.filas)
    if len(resultado.filas) == 0 or n > MAX_N_GRILLA:
        return None
    _grilla_de_gauss(resultado, n, v)
    return _marcas_de_la_grilla(n)


# ---------------------------------------------------------------------------
# Jacobi, Gauss-Seidel y SOR: destacado, tabla y las barras de cada iteración
# ---------------------------------------------------------------------------

def _barra(clase, i, valor):
    """La barra del nodo i, de 0 a valor."""
    return vista.area(clase, [i - MEDIA_BARRA, i + MEDIA_BARRA, i + MEDIA_BARRA, i - MEDIA_BARRA],
                      [0.0, 0.0, valor, valor])


def _texto_iteracion(v, fila, n, comparacion):
    """El texto del paso de una fila de la tabla de un iterativo."""
    k = fila[0]
    x = fila[1:n + 1]
    vector = (' = ' + _vector(v, x)) if n <= MAX_N_TEXTO else ''
    if k == 0:
        return 'Iteración 0: ' + _iteracion(0) + vector + ', el punto de partida.'
    texto = ('Iteración ' + _entero(k) + ': ' + _iteracion(k) + vector + '; ‖' + _iteracion(k) + ' − '
             + _iteracion(k - 1) + '‖∞ = ' + v.numero(fila[n + 1]))
    if fila[n + 2] == sel.FIN:
        return texto + ' ' + comparacion + ' EMA → FIN.'
    return texto + ' → SIGO.'


# Cómo calcula cada iterativo, para el resumen del gráfico.
_RESUMENES = {
    'jacobi': ('En cada iteración, cada xᵢ se calcula con los valores de la anterior: en la red, una ronda en la '
               'que cada nodo recalcula su carga con lo que le mandaban los demás.'),
    'gauss_seidel': ('Cada xᵢ usa los valores ya calculados en la misma iteración, que probablemente sean '
                     'mejores aproximaciones: en general acelera respecto de Jacobi, pero no siempre.'),
    'sor': ('Como Gauss-Seidel, y además cada xᵢ se relaja con ω. Con ω > 1 (sobrerrelajación) el paso es más '
            'largo que el de Gauss-Seidel, para acelerar un sistema que con Gauss-Seidel ya converge; con '
            '0 < ω < 1 (subrelajación), más corto, para que converjan algunos que con Gauss-Seidel no '
            'convergen. Que acelere depende de ω: con uno mal elegido, SOR tarda más que Gauss-Seidel.'),
}


def _barras(corrida, resultado, n, v):
    """La animación de un iterativo: las barras de x⁽ᵏ⁾ en cada fila de la
    tabla (las de vista.indices_de_pasos), con x⁽ᵏ⁻¹⁾ como puntos y las
    capacidades como rayas."""
    # Los nombres van en el título del eje, que se parte en renglones: en
    # las marcas no entran (un rótulo no se parte y el lugar de una barra
    # es angosto).
    titulo_x = 'nodo i'
    if corrida.nombres is not None:
        titulo_x += ': ' + ' · '.join([_entero(i + 1) + ' ' + corrida.nombres[i] for i in range(n)])
    lienzo = v.grafico('Cada xᵢ en cada iteración (la carga de cada nodo)', titulo_x, 'xᵢ (peticiones/s)')
    capacidades = corrida.capacidades
    if capacidades is not None and len(capacidades) != n:
        capacidades = None
    if capacidades is not None:
        for i in range(n):
            lienzo.agregar_al_fondo(vista.linea('serie-3', [i + 1 - MEDIA_RAYA, i + 1 + MEDIA_RAYA],
                                                [capacidades[i], capacidades[i]]))
        lienzo.nombrar('serie-3', 'capacidad Cᵢ del nodo')
    lienzo.nombrar('serie-2', 'xᵢ en esta iteración')
    if capacidades is not None:
        lienzo.nombrar('intervalo', 'xᵢ que llega a su capacidad')
    lienzo.nombrar('previo', 'xᵢ en la iteración anterior')
    comparacion = resultado.parametros['comparacion']
    for indice in vista.indices_de_pasos(len(resultado.filas)):
        fila = resultado.filas[indice]
        formas = []
        for i in range(n):
            valor = fila[1 + i]
            llena = capacidades is not None and valor >= capacidades[i]
            formas.append(_barra('intervalo' if llena else 'serie-2', i + 1, valor))
        # x⁽ᵏ⁻¹⁾: la fila anterior de la tabla (aunque no sea un paso).
        if indice > 0:
            anterior = resultado.filas[indice - 1]
            for i in range(n):
                formas.append(vista.punto('previo', i + 1, anterior[1 + i]))
        v.paso(_texto_iteracion(v, fila, n, comparacion), indice, formas)
    lienzo.resumen = _RESUMENES[corrida.metodo]
    if corrida.metodo == 'sor':
        lienzo.resumen += ' Acá ω = ' + v.numero(resultado.parametros['omega']) + '.'
    return _marcas_de_las_barras(n, capacidades is not None)


def _marcas_de_las_barras(n, con_rayas):
    """Las marcas del eje x de las barras: una por nodo, 1 a n (en x = i;
    los nombres van en el título del eje); None con más de MAX_N_MARCAS
    nodos. Los extremos son los de las barras o, si están, los de las rayas
    de las capacidades (_barras), calculados como en las formas."""
    if n > MAX_N_MARCAS:
        return None
    media = MEDIA_RAYA if con_rayas else MEDIA_BARRA
    rotulos = [_entero(i) for i in range(1, n + 1)]

    # Lo que se devuelve: con la respuesta ya armada, cambia las marcas del
    # eje x por una en cada nodo (1 … n), entre los extremos del dibujo
    # (1 − media y n + media).
    def ajustar(respuesta):
        _poner_marcas(respuesta, 'x', 0 + 1 - media, n - 1 + 1 + media, [i for i in range(1, n + 1)], rotulos)
    return ajustar


def _marcha_del_error(corrida, v, resultado, n):
    """Cómo cambió la columna Error (la diferencia entre dos iteraciones, no
    la distancia a la solución) cuando se alcanzó el máximo: si creció
    desde la iteración 1, las iteraciones se separan cada vez más; si en la
    segunda mitad no bajó (o bajó menos que DESCENSO_MINIMO), está
    estancado y más iteraciones no alcanzan; si bajó, le faltan
    iteraciones."""
    primera = resultado.filas[1]
    ultima = resultado.filas[-1]
    k = ultima[0]
    # Con una sola iteración no hay marcha que contar.
    if k == 1:
        return 'Con una sola iteración, el error es ' + v.numero(ultima[n + 1]) + ': probá con más iteraciones.'
    if corrida.metodo == 'sor':
        sugerencia = 'Probá otro ω.'
    else:
        sugerencia = ('Reordená las ecuaciones para que en cada fila |aᵢᵢ| sea mayor que la suma de los otros '
                      '|aᵢⱼ|, o probá otro método.')
    if ultima[n + 1] > primera[n + 1]:
        return ('El error (la diferencia entre dos iteraciones) creció de ' + v.numero(primera[n + 1])
                + ' (iteración 1) a ' + v.numero(ultima[n + 1]) + ' (iteración ' + _entero(k) + '): las '
                'iteraciones se separan cada vez más. ' + sugerencia)
    # La fila de la iteración del medio (la fila 0 es x⁽⁰⁾, sin error).
    medio = resultado.filas[(k + 1) // 2]
    desde = ('de ' + v.numero(medio[n + 1]) + ' (iteración ' + _entero(medio[0]) + ') a '
             + v.numero(ultima[n + 1]) + ' (iteración ' + _entero(k) + ')')
    if ultima[n + 1] >= medio[n + 1] * (1.0 - DESCENSO_MINIMO):
        return ('El error (la diferencia entre dos iteraciones) no baja: pasó ' + desde + '. Las iteraciones no '
                'se acercan, así que con más iteraciones tampoco llega al EMA. ' + sugerencia)
    return ('El error bajó de ' + v.numero(primera[n + 1]) + ' (iteración 1) a ' + v.numero(ultima[n + 1])
            + ' (iteración ' + _entero(k) + '), pero no llegó al EMA: probá con más iteraciones.')


def _presentar_iterativo(corrida, v):
    """Destacado, decisión, tabla y animación de Jacobi, Gauss-Seidel y SOR.
    Devuelve el ajuste de las marcas del eje x (para la respuesta ya
    armada), o None."""
    resultado = corrida.resultado
    n = len(resultado.columnas) - 3     # Iteración, X1…Xn, Error, Observación
    motivo = resultado.motivo_corte
    if motivo is not None and motivo.codigo in (r.CONVERGIO, r.MAXIMO_ITERACIONES):
        ultima = resultado.filas[-1]
        x = ultima[1:n + 1]
        k = ultima[0]
        error = v.numero(ultima[n + 1])
        # El residuo puede probar que x⁽ᵏ⁾ no es la solución aunque el corte
        # se haya cumplido (motor/sel.py, _aviso_del_residuo).
        desmentido = _tiene(resultado.advertencias, r.ERROR_MAYOR_QUE_EMA)
        if motivo.codigo == r.CONVERGIO:
            detalle = ('Convergió en la iteración ' + _entero(k) + ': ‖' + _iteracion(k) + ' − ' + _iteracion(k - 1)
                       + '‖∞ = ' + error + ' ' + resultado.parametros['comparacion'] + ' EMA.')
            estado = vista.OK
        else:
            detalle = ('Se alcanzó el máximo de iteraciones (' + _entero(k) + ') sin cumplir el criterio: el valor '
                       'es la última aproximación. ' + _marcha_del_error(corrida, v, resultado, n))
            estado = vista.AVISO
        norma = resultado.verificaciones['norma_residuo']
        if norma is not None:
            detalle += ' Vector residual r = b − A' + _iteracion(k) + ': ‖r‖∞ = ' + v.numero(norma) + '.'
        if desmentido:
            detalle += ' Pero el residuo muestra que el error es mayor que el EMA: este x no es la solución.'
            estado = vista.AVISO
        valor = _vector(v, x) if n <= MAX_N_TEXTO else 'x₁ … x' + _subindice(n) + ': en la última fila'
        # "Solución aproximada" solo si convergió y el residuo no lo desmiente.
        if motivo.codigo == r.MAXIMO_ITERACIONES:
            titulo = 'Última iteración ' + _iteracion(k) + ' (no convergió)'
        elif desmentido:
            titulo = 'Última iteración ' + _iteracion(k) + ' (no es la solución)'
        else:
            titulo = 'Solución aproximada ' + _iteracion(k)
        v.destacar(titulo, valor, '', detalle, estado)
        # La decisión, solo con una solución.
        if motivo.codigo == r.MAXIMO_ITERACIONES:
            v.decision = ('No convergió: con este x no se puede decidir qué nodo se satura. Hace falta una '
                          'solución, no una aproximación a mitad de camino.')
        elif desmentido:
            v.decision = ('El residuo muestra que ' + _iteracion(k) + ' no es la solución, aunque el corte se '
                          'cumplió: con este x no se puede decidir qué nodo se satura.')
        else:
            _decidir(corrida, v, x)
    v.tabla(resultado.columnas, resultado.filas)
    if len(resultado.filas) == 0:
        return None
    return _barras(corrida, resultado, n, v)


# ---------------------------------------------------------------------------
# La operación
# ---------------------------------------------------------------------------

# Métodos de la unidad: clave del <option> → (calcular, presentar).
METODOS = {
    'gauss': (_calcular_gauss, _presentar_gauss),
    'jacobi': (_calcular_jacobi, _presentar_iterativo),
    'gauss_seidel': (_calcular_gauss_seidel, _presentar_iterativo),
    'sor': (_calcular_sor, _presentar_iterativo),
}


def _leer_nombres(formulario):
    """Los nombres de los nodos: el texto del campo partido en «;», sin los
    blancos de los costados. None si no se escribió ninguno."""
    nombres = [nombre.strip(' \t\r\n') for nombre in formulario.texto('nombres').split(';')]
    if len(nombres) == 1 and nombres[0] == '':
        return None
    return nombres


def _revisar_nombres(corrida):
    """Los nombres son solo rótulos: si no son uno por nodo (otro sistema
    que el del ejemplo) o alguno está vacío, no se usan, sin marcar un
    problema que obligue a borrarlos."""
    if corrida.nombres is None:
        return
    vacios = [nombre for nombre in corrida.nombres if nombre == '']
    if corrida.n is None or len(corrida.nombres) != corrida.n or len(vacios) > 0:
        corrida.nombres = None


async def calcular_sel(datos, cesion):
    """Lee el método, A, b y las capacidades, y corre el método elegido."""
    formulario = vista.Formulario(datos)
    metodo = formulario.opcion('metodo', METODOS)
    a = formulario.matriz('A')
    b = formulario.lista('b')
    capacidades = _lista_opcional(formulario, 'capacidades')
    nombres = _leer_nombres(formulario)
    n = None if a is None else len(a)
    calcular = METODOS[metodo][0]
    return Corrida(formulario, metodo, capacidades, nombres, n, await calcular(formulario, a, b, cesion))


def presentar_sel(corrida, datos):
    """La respuesta de ui/vista.py: problemas, destacado y lo del método."""
    v = vista.Vista(corrida.formulario.separador)
    v.problemas_del_formulario(corrida.formulario)
    if corrida.resultado is None:
        return v.armar()
    v.problemas_del_resultado(corrida.resultado)
    _revisar_nombres(corrida)
    ajustar_marcas = METODOS[corrida.metodo][1](corrida, v)
    respuesta = v.armar()
    if ajustar_marcas is not None and respuesta['grafico'] is not None:
        ajustar_marcas(respuesta)
    return respuesta


despachador.registrar('sel', calcular_sel, presentar_sel)
