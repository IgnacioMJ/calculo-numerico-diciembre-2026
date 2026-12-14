# unidad_edo.py — Conector de la unidad de ecuaciones diferenciales
# ordinarias (Unidad 6): entre la página edo.html
# y el motor motor/edo.py.
#
# Qué hace: registra la operación 'edo' en el despachador. Su pedido lleva
# los textos del formulario de edo.html:
#   separador: ',' o '.' (el de la página);
#   metodo:    el PROBLEMA (una clave de METODOS): 'servidor', 'gusano' o
#              'propia'. Se usa el <select name="metodo"> porque js/unidad.js
#              muestra los campos con data-metodos según ese select: así cada
#              problema muestra solo sus datos;
#   esquema:   el método numérico (una clave de ESQUEMAS): 'comparar' (los
#              tres), 'euler', 'euler_mejorado' o 'rk4';
#   servidor:  T0, Tamb, k, c, P, Tpeligro, tf_servidor y h_servidor;
#   gusano:    N, I0, beta, umbral, tf_gusano y h_gusano;
#   propia:    f (con t e y), exacta (con t, opcional), t0, y0, tf, h,
#              limite (opcional) y modo_t ('diapositiva' o 'planilla'). La
#              exacta del ejemplo no se compara si cambian f o la condición
#              inicial (EJEMPLO_F, EJEMPLO_EXACTA).
# La respuesta es la de ui/vista.py (problemas, destacado, decisión, tabla,
# gráfico y pasos de la animación), que dibuja js/unidad.js.
#
# El gráfico: la solución exacta de fondo, la línea del umbral (la
# temperatura peligrosa o la cantidad de equipos) y, en cada paso, las
# curvas de los métodos elegidos hasta ese nodo, con su punto actual.
# Situación de Sistemas: temperatura de un servidor cuando falla su propia
# refrigeración y propagación de un gusano en una red.

import math

from motor import edo, expresiones, numeros
from motor import resultado as r
from motor.ieee754 import es_finito

from . import despachador, vista

# Métodos numéricos que se pueden elegir (<select name="esquema">).
ESQUEMAS = {
    'comparar': edo.METODOS,
    'euler': (edo.EULER,),
    'euler_mejorado': (edo.EULER_MEJORADO,),
    'rk4': (edo.RK4,),
}

# Nombres cortos de los métodos (leyenda, columnas y textos) y su color.
NOMBRE_CORTO = {edo.EULER: 'Euler', edo.EULER_MEJORADO: 'Euler mejorado', edo.RK4: 'RK4'}
CLASE = {edo.EULER: 'serie-1', edo.EULER_MEJORADO: 'serie-2', edo.RK4: 'serie-3'}

# Cómo avanza t en la EDO propia (<select name="modo_t">).
MODOS_T = {'diapositiva': edo.MODO_DIAPOSITIVA, 'planilla': edo.MODO_PLANILLA}

# Puntos de la curva exacta en el fondo del gráfico.
PUNTOS_DE_LA_CURVA = 200

# Pasos de la animación como máximo. Cada paso lleva las curvas hasta su
# nodo (la página muestra solo la capa del paso), así que el tamaño crece
# con el cuadrado de los pasos: con más nodos se animan nodos repartidos.
MAX_PASOS_ANIMADOS = 120

# Cifras significativas de los números en los textos (la tabla tiene todas).
CIFRAS = 4
CIFRAS_PASO = 6

# El ejemplo con que abre «EDO propia» en edo.html (TP7, Ej 1 c):
# y' = 1 + y/t con y(1) = 2, de solución exacta y = t·(2 + ln t). Si el
# usuario cambia f o la condición inicial y deja esa exacta, no se compara
# contra ella: sería el error contra una función que no es la solución.
EJEMPLO_F = '1 + y/t'
EJEMPLO_EXACTA = 't*(2 + ln(t))'
EJEMPLO_PVI = "y' = 1 + y/t con y(1) = 2"

# Cuánto puede diferir la exacta en t₀ de y₀ (relativo a máx(1, |y₀|)) para
# decir que cumple y(t₀) = y₀: el redondeo de evaluarla, con mucho margen.
# Con 15 cifras en el aviso, una diferencia mayor que esa siempre se ve.
TOLERANCIA_CONDICION_INICIAL = 1e-9
CIFRAS_CONDICION_INICIAL = 15

# Antes de decidir, el resultado tiene que ser posible y coherente con la
# exacta; si no, la decisión no queda en OK:
#   TOLERANCIA_CRUCE: diferencia relativa entre el cruce del método y el de
#     la exacta a partir de la cual el del método no se adopta (la decisión
#     sale de la exacta y queda en AVISO). El ejemplo da 0,7 % (RK4, h = 5);
#   TOLERANCIA_RANGO: cuánto puede salir un valor del rango en que queda la
#     solución del modelo (T entre T₀ y Teq, I entre 0 y N), relativo a la
#     escala del rango: el redondeo, con mucho margen;
#   ERROR_QUE_NO_SIGUE: en la EDO propia con exacta, el error real máximo,
#     relativo al mayor |y exacto|, a partir del cual el método no sigue a la
#     solución (por ejemplo, y' = −50·y con Euler y h = 0,1).
TOLERANCIA_CRUCE = 0.05
TOLERANCIA_RANGO = 1e-9
ERROR_QUE_NO_SIGUE = 0.5


class Planteo:
    """El problema leído del formulario, listo para el motor.

    clave: 'servidor', 'gusano' o 'propia';
    unidad_t, unidad_y, nombre_y: para los textos y los ejes;
    campos: campo del motor ('tf', 'h') → campo del formulario;
    modelo: el edo.Modelo (servidor y gusano) o None;
    problema: el error del modelo (Problema con su campo) o None;
    f, exacta, constantes, t0, tf, h, y0, modo, umbral: lo que recibe el
    motor y el umbral de la decisión (None si no hay);
    exacta_del_ejemplo: True si en la EDO propia quedó la exacta del ejemplo
    con otra EDO o condición inicial (exacta queda en None: no se compara);
    exacta_en_t0: en la EDO propia, el valor de la exacta escrita en t₀
    cuando no cumple y(t₀) = y₀ (se compara igual), o None."""

    def __init__(self, clave, unidad_t, unidad_y, nombre_y, campos):
        self.clave = clave
        self.unidad_t = unidad_t
        self.unidad_y = unidad_y
        self.nombre_y = nombre_y
        self.campos = campos
        self.modelo = None
        self.problema = None
        self.f = None
        self.exacta = None
        self.constantes = {}
        self.t0 = 0.0
        self.tf = None
        self.h = None
        self.y0 = None
        self.modo = edo.MODO_DIAPOSITIVA
        self.umbral = None
        self.exacta_del_ejemplo = False
        self.exacta_en_t0 = None


class Corrida:
    """Lo que devuelve calcular: el formulario leído, el planteo (o None si
    el formulario tuvo problemas), el esquema y los Resultados del motor, uno
    por método (vacío si no se calculó)."""

    def __init__(self, formulario, planteo, esquema, resultados):
        self.formulario = formulario
        self.planteo = planteo
        self.esquema = esquema
        self.resultados = resultados


def _vacio(texto):
    """True si el campo opcional quedó vacío (o con solo espacios)."""
    return texto.strip(numeros.BORDES) == ''


def _g(x, separador, cifras=CIFRAS):
    """Un número para los textos, con 'cifras' significativas."""
    return numeros.con_separador(numeros.texto_g(x, cifras), separador)


def _con_unidad(texto, unidad):
    """El número con su unidad, si tiene."""
    return texto if unidad == '' else texto + ' ' + unidad


def _plazo_en_minutos(minutos):
    """El plazo de la guardia, redondeado hacia abajo (el lado seguro): con
    21,97 min queda '21 minutos', no 22. Con menos de un minuto, en segundos.
    El cruce siempre es positivo (el motor pide T₀ menor que el apagado)."""
    if minutos >= 1.0:
        enteros = math.floor(minutos)
        return numeros.entero_a_texto(enteros) + (' minuto' if enteros == 1 else ' minutos')
    segundos = math.floor(minutos * 60.0)
    return numeros.entero_a_texto(segundos) + (' segundo' if segundos == 1 else ' segundos')


def _plazo_en_horas(horas):
    """El plazo para aislar la red, redondeado hacia abajo al minuto (el lado
    seguro): con 7,766 h queda '7 h 45 min', no '7,8 h'. Con menos de un
    minuto, en segundos. El cruce siempre es positivo (umbral mayor que I₀)."""
    minutos = math.floor(horas * 60.0)
    if minutos < 1:
        return numeros.entero_a_texto(math.floor(horas * 3600.0)) + ' s'
    # Horas enteras y los minutos que sobran.
    enteras = minutos // 60
    resto = minutos % 60
    if enteras == 0:
        return numeros.entero_a_texto(resto) + ' min'
    if resto == 0:
        return numeros.entero_a_texto(enteras) + ' h'
    return numeros.entero_a_texto(enteras) + ' h ' + numeros.entero_a_texto(resto) + ' min'


# ---------------------------------------------------------------------------
# Lectura de cada problema (devuelve el Planteo, o None si hay problemas)
# ---------------------------------------------------------------------------

def _leer_modelo(formulario, campos, campo_tf, campo_h):
    """Los valores del modelo, tf y h, o (None, None, None) si alguno no se
    pudo leer (los problemas quedan en el formulario, con su campo)."""
    valores = {}
    for campo in campos:
        valores[campo] = formulario.numero(campo)
    tf = formulario.numero(campo_tf)
    h = formulario.numero(campo_h)
    if formulario.hay_problemas():
        return None, None, None
    return valores, tf, h


def _con_modelo(planteo, modelo, tf, h):
    """Completa el planteo con el modelo armado (o con su problema)."""
    planteo.modelo = modelo
    if modelo.problema is not None:
        planteo.problema = modelo.problema
        return planteo
    planteo.f = modelo.f
    planteo.exacta = modelo.exacta
    planteo.constantes = modelo.constantes
    planteo.tf = tf
    planteo.h = h
    planteo.y0 = modelo.y0
    planteo.umbral = modelo.umbral
    return planteo


def _leer_servidor(formulario):
    """Problema A: la temperatura del servidor (t en minutos)."""
    valores, tf, h = _leer_modelo(formulario, edo.CAMPOS_SERVIDOR, 'tf_servidor', 'h_servidor')
    if valores is None:
        return None
    planteo = Planteo('servidor', 'min', '°C', 'T', {'tf': 'tf_servidor', 'h': 'h_servidor'})
    return _con_modelo(planteo, edo.modelo_servidor(valores), tf, h)


def _leer_gusano(formulario):
    """Problema B: los equipos infectados (t en horas)."""
    valores, tf, h = _leer_modelo(formulario, edo.CAMPOS_GUSANO, 'tf_gusano', 'h_gusano')
    if valores is None:
        return None
    planteo = Planteo('gusano', 'h', 'equipos', 'I', {'tf': 'tf_gusano', 'h': 'h_gusano'})
    return _con_modelo(planteo, edo.modelo_gusano(valores), tf, h)


def _es_la_del_ejemplo(expresion, texto, variables):
    """True si la expresión escrita es la del ejemplo (texto), salvo
    espacios y paréntesis de más: compara las dos interpretadas."""
    ejemplo, problema = expresiones.analizar(texto, expresion.separador, variables)
    return problema is None and ejemplo.interpretada == expresion.interpretada


def _cumple_la_condicion_inicial(en_t0, y0):
    """True si la exacta en t₀ (en_t0, None si no tiene valor ahí) es y₀,
    salvo el redondeo de evaluarla."""
    return en_t0 is not None and abs(en_t0 - y0) <= TOLERANCIA_CONDICION_INICIAL * max(1.0, abs(y0))


def _revisar_la_exacta(planteo, f, exacta, t0, y0):
    """La exacta contra la que se compara, o None. La del ejemplo sirve solo
    para la EDO del ejemplo: con otra f, o si no cumple y(t₀) = y₀ (otra
    condición inicial), no se compara y se avisa. Una exacta escrita por el
    usuario se compara siempre; si no cumple y(t₀) = y₀, se avisa."""
    en_t0 = edo.evaluar_exacta(exacta, {}, t0)
    cumple = _cumple_la_condicion_inicial(en_t0, y0)
    if _es_la_del_ejemplo(exacta, EJEMPLO_EXACTA, edo.VARIABLES_EXACTA):
        if cumple and _es_la_del_ejemplo(f, EJEMPLO_F, edo.VARIABLES_F):
            return exacta
        planteo.exacta_del_ejemplo = True
        return None
    if not cumple and en_t0 is not None:
        planteo.exacta_en_t0 = en_t0
    return exacta


def _leer_propia(formulario):
    """Una EDO escrita por el usuario (como las del TP7), con su solución
    exacta y un límite opcionales."""
    f = formulario.expresion('f', edo.VARIABLES_F)
    exacta = None
    if not _vacio(formulario.texto('exacta')):
        exacta = formulario.expresion('exacta', edo.VARIABLES_EXACTA)
    t0 = formulario.numero('t0')
    y0 = formulario.numero('y0')
    tf = formulario.numero('tf')
    h = formulario.numero('h')
    limite = None
    if not _vacio(formulario.texto('limite')):
        limite = formulario.numero('limite')
    modo = MODOS_T[formulario.opcion('modo_t', MODOS_T)]
    if formulario.hay_problemas():
        return None
    planteo = Planteo('propia', '', '', 'y', {})
    if exacta is not None:
        exacta = _revisar_la_exacta(planteo, f, exacta, t0, y0)
    planteo.f = f
    planteo.exacta = exacta
    planteo.t0 = t0
    planteo.tf = tf
    planteo.h = h
    planteo.y0 = y0
    planteo.modo = modo
    planteo.umbral = limite
    return planteo


# ---------------------------------------------------------------------------
# Presentación común: tabla, gráfico y pasos
# ---------------------------------------------------------------------------

def _columna(resultado, nombre):
    """Índice de una columna del resultado, o None si no la tiene."""
    if nombre in resultado.columnas:
        return resultado.columnas.index(nombre)
    return None


def _tabla_comparada(corrida):
    """(columnas, filas) de la comparación de los tres métodos: por nodo, t,
    la exacta (si hay) y el y de cada método con su error real."""
    resultados = corrida.resultados
    con_exacta = corrida.planteo.exacta is not None
    columnas = [edo.COL_ITERACION, edo.COL_T]
    if con_exacta:
        columnas.append(edo.COL_EXACTA)
    for resultado in resultados:
        columnas.append(NOMBRE_CORTO[resultado.metodo])
        if con_exacta:
            columnas.append('error real ' + NOMBRE_CORTO[resultado.metodo])
    cantidad = 0
    for resultado in resultados:
        cantidad = max(cantidad, len(resultado.filas))
    filas = []
    for i in range(cantidad):
        # t y la exacta salen del primer método que llegó a ese nodo (los
        # tres usan los mismos nodos y la misma fórmula exacta).
        t = None
        exacta = None
        for resultado in resultados:
            if i < len(resultado.filas) and t is None:
                t = resultado.filas[i][1]
                columna_exacta = _columna(resultado, edo.COL_EXACTA)
                if columna_exacta is not None:
                    exacta = resultado.filas[i][columna_exacta]
        fila = [i, t]
        if con_exacta:
            fila.append(exacta)
        for resultado in resultados:
            tiene = i < len(resultado.filas)
            fila.append(resultado.filas[i][2] if tiene else None)
            if con_exacta:
                columna_error = _columna(resultado, edo.COL_ERROR)
                fila.append(resultado.filas[i][columna_error] if tiene else None)
        filas.append(fila)
    return columnas, filas


def _indices(cantidad):
    """Los nodos que se animan: todos si son a lo sumo MAX_PASOS_ANIMADOS;
    si no, MAX_PASOS_ANIMADOS repartidos, con el primero y el último."""
    if cantidad <= MAX_PASOS_ANIMADOS:
        return list(range(cantidad))
    return [k * (cantidad - 1) // (MAX_PASOS_ANIMADOS - 1) for k in range(MAX_PASOS_ANIMADOS)]


def _curva_exacta(planteo):
    """La solución exacta en PUNTOS_DE_LA_CURVA + 1 puntos parejos de t₀ a
    tf (None donde no está definida: la línea se corta)."""
    xs = []
    ys = []
    t0 = planteo.t0
    tf = planteo.tf
    # Con las mitades por separado, tf − t₀ no desborda (como vista.muestrear).
    paso = tf / PUNTOS_DE_LA_CURVA - t0 / PUNTOS_DE_LA_CURVA
    for i in range(PUNTOS_DE_LA_CURVA + 1):
        t = tf if i == PUNTOS_DE_LA_CURVA else t0 + i * paso
        xs.append(t)
        ys.append(edo.evaluar_exacta(planteo.exacta, planteo.constantes, t))
    return xs, ys


def _texto_de_fila(columnas, fila, separador):
    """El texto de un paso: las celdas de su fila (sin la iteración), cada
    una con su columna."""
    partes = []
    for j in range(1, len(columnas)):
        valor = fila[j]
        if valor is None:
            continue
        partes.append(columnas[j] + ' = ' + _g(valor, separador, CIFRAS_PASO))
    return 'Nodo ' + numeros.entero_a_texto(fila[0]) + ': ' + '; '.join(partes) + '.'


def _graficar(corrida, v, columnas, filas, cruces):
    """El gráfico: la exacta y el umbral de fondo y, en cada paso, las
    curvas de los métodos hasta el nodo, con su punto. cruces: método →
    Cruce o None (el texto del paso marca el primer nodo que llega)."""
    planteo = corrida.planteo
    eje_t = 't' if planteo.unidad_t == '' else 't (' + planteo.unidad_t + ')'
    eje_y = planteo.nombre_y if planteo.unidad_y == '' else planteo.nombre_y + ' (' + planteo.unidad_y + ')'
    lienzo = v.grafico(_titulo_del_grafico(planteo), eje_t, eje_y)
    if planteo.exacta is not None:
        xs, ys = _curva_exacta(planteo)
        lienzo.serie(xs, ys, 'serie-4', 'solución exacta')
    if planteo.umbral is not None:
        lienzo.agregar_al_fondo(vista.horizontal('guia', planteo.umbral))
        lienzo.nombrar('guia', _nombre_del_umbral(planteo, v.separador))
    for resultado in corrida.resultados:
        lienzo.nombrar(CLASE[resultado.metodo], NOMBRE_CORTO[resultado.metodo])
    indices = _indices(len(filas))
    for k in range(len(indices)):
        i = indices[k]
        formas = []
        for resultado in corrida.resultados:
            # La curva del método por los nodos animados hasta el actual.
            hasta = [j for j in indices[:k + 1] if j < len(resultado.filas)]
            xs = [resultado.filas[j][1] for j in hasta]
            ys = [resultado.filas[j][2] for j in hasta]
            if len(hasta) == 0:
                continue
            formas.append(vista.linea(CLASE[resultado.metodo], xs, ys))
            formas.append(vista.punto(CLASE[resultado.metodo], xs[-1], ys[-1]))
        texto = _texto_de_fila(columnas, filas[i], v.separador)
        for resultado in corrida.resultados:
            cruce = cruces.get(resultado.metodo)
            if cruce is not None and cruce.nodo == i and i > 0:
                texto += (' ' + NOMBRE_CORTO[resultado.metodo] + ' pasa ' + _texto_del_umbral(planteo, v.separador)
                          + ' en este nodo.')
        v.paso(texto, i, formas)
    lienzo.resumen = ('La solución de cada método nodo por nodo, de t = ' + _g(planteo.t0, v.separador) + ' a t = '
                      + _g(planteo.tf, v.separador) + ' con h = ' + _g(planteo.h, v.separador)
                      + (', contra la solución exacta.' if planteo.exacta is not None else '.'))


def _titulo_del_grafico(planteo):
    """Título del gráfico según el problema."""
    if planteo.clave == 'servidor':
        return 'Temperatura del servidor sin su refrigeración'
    if planteo.clave == 'gusano':
        return 'Equipos infectados por el gusano'
    return 'Solución aproximada y(t)'


def _texto_del_umbral(planteo, separador):
    """El umbral con su unidad, para los textos."""
    return _con_unidad(_g(planteo.umbral, separador), planteo.unidad_y)


def _nombre_del_umbral(planteo, separador):
    """El umbral en la leyenda del gráfico: qué es y cuánto vale."""
    if planteo.clave == 'servidor':
        nombre = 'apagado térmico'
    elif planteo.clave == 'gusano':
        nombre = 'umbral para aislar los segmentos'
    else:
        nombre = 'límite'
    return nombre + ' (' + _texto_del_umbral(planteo, separador) + ')'


# ---------------------------------------------------------------------------
# Destacado y decisión de cada problema
# ---------------------------------------------------------------------------

def _comparacion_de_cruces(corrida, cruces, separador):
    """' Euler: 19,2 min; Euler mejorado: 22,4 min.' con los cruces de los
    otros métodos ('' si hay uno solo)."""
    otros = []
    unidad = corrida.planteo.unidad_t
    for resultado in corrida.resultados[:-1]:
        cruce = cruces.get(resultado.metodo)
        valor = 'no llega' if cruce is None else _con_unidad(_g(cruce.t_interpolado, separador), unidad)
        otros.append(NOMBRE_CORTO[resultado.metodo] + ': ' + valor)
    if len(otros) == 0:
        return ''
    return ' ' + '; '.join(otros) + '.'


def _detalle_del_cruce(corrida, cruces, cruce, exacto, separador):
    """Cómo se obtuvo el cruce del método principal y con qué compararlo."""
    planteo = corrida.planteo
    principal = corrida.resultados[-1]
    texto = (NOMBRE_CORTO[principal.metodo] + ' con un paso de ' + _con_unidad(_g(planteo.h, separador), planteo.unidad_t)
             + ': el primer nodo que llega es t = ' + _con_unidad(_g(cruce.t_nodo, separador), planteo.unidad_t)
             + ', y el valor sale de interpolar en línea recta con el nodo anterior.')
    if exacto is not None:
        texto += ' Solución exacta: ' + _con_unidad(_g(exacto, separador), planteo.unidad_t) + '.'
    elif planteo.modelo is not None:
        texto += ' La solución exacta no llega: con este paso, el cruce es un error del método.'
    return texto + _comparacion_de_cruces(corrida, cruces, separador)


def _estado(corrida):
    """OK si los métodos llegaron al final del intervalo; AVISO si alguno
    cortó antes (el motivo va en los problemas)."""
    for resultado in corrida.resultados:
        if resultado.motivo_corte is None or resultado.motivo_corte.codigo != r.CALCULO_COMPLETO:
            return vista.AVISO
    return vista.OK


def _sin_cruce(corrida, cruces, exacto, separador):
    """(título, valor, detalle) cuando el método principal no llega al umbral
    dentro de [t₀, tf] y la solución exacta sí llega, en t = exacto. Si la
    exacta llega después de tf, falta intervalo; si llega antes, es el error
    del método con este paso (o el cálculo cortó antes del final)."""
    planteo = corrida.planteo
    principal = corrida.resultados[-1]
    umbral = _texto_del_umbral(planteo, separador)
    exacta = _con_unidad(_g(exacto, separador), planteo.unidad_t)
    if exacto > planteo.tf:
        return ('No llega a ' + umbral + ' antes de', planteo.tf,
                'La solución exacta llega en t = ' + exacta + ', después del tiempo final: ampliá el tiempo final '
                'para verlo.')
    if principal.motivo_corte.codigo != r.CALCULO_COMPLETO:
        # El último nodo calculado (columna t de la última fila).
        return ('El cálculo cortó sin llegar a ' + umbral + ', en t =', principal.filas[-1][1],
                'Ver el problema. La solución exacta llega en t = ' + exacta + '.')
    texto = (NOMBRE_CORTO[principal.metodo] + ' con un paso de ' + _con_unidad(_g(planteo.h, separador), planteo.unidad_t)
             + ' no llega dentro del intervalo, pero la solución exacta sí, en t = ' + exacta + ': es el error del '
             'método con este paso. ')
    if principal.metodo == edo.RK4:
        texto += 'Con un h más chico, el cálculo se acerca a la exacta y llega a detectarlo.'
    else:
        texto += ('Con un h más chico, o con un método de mayor orden como RK4, el cálculo se acerca a la exacta y '
                  'llega a detectarlo.')
    return ('Con este paso no llega a ' + umbral + ' antes de', planteo.tf,
            texto + _comparacion_de_cruces(corrida, cruces, separador))


def _sin_margen(margen, peligro):
    """True si el equilibrio queda en la temperatura de apagado salvo el
    redondeo del double (por ejemplo, con la carga en 75 % del ejemplo)."""
    return margen <= 1e-12 * max(1.0, abs(peligro))


def _bajar_la_carga(planteo, valores, s):
    """Qué se puede hacer con la carga cuando el servidor llega al apagado
    térmico. Solo muestra cargas posibles (entre 0 y 100 %): la cuenta
    k·(Tpeligro − Tamb)/c puede dar fuera de ese rango (ver
    edo.modelo_servidor)."""
    peligro = _texto_del_umbral(planteo, s)
    if valores['carga_segura'] == edo.CARGA_NINGUNA:
        # Tamb ≥ Tpeligro: ni sin carga el equilibrio queda por debajo.
        return (' Bajar la carga no alcanza: ni en 0 % el equilibrio queda por debajo de ' + peligro + ', porque el '
                'aire de la sala ya está a ' + _g(planteo.constantes['Tamb'], s) + ' °C.')
    if valores['carga_segura'] == edo.CARGA_PARCIAL:
        return (' Si no se puede migrar, bajar la carga por debajo de ' + _g(valores['carga_maxima'], s) + ' % deja '
                'el equilibrio debajo de ' + peligro + ', y el servidor no llega a apagarse.')
    # CARGA_TODA: con la carga de los datos no debería llegar (solo por el
    # redondeo en el borde); no hay nada que sugerir sobre la carga.
    return ''


def _cruce_coherente(cruce, exacto):
    """True si el cruce del método queda a menos de TOLERANCIA_CRUCE
    (relativo) del de la exacta: solo entonces se adopta para decidir."""
    return abs(cruce.t_interpolado - exacto) <= TOLERANCIA_CRUCE * abs(exacto)


def _lejos_de_la_exacta(corrida, cruce, exacto, separador):
    """'Con este paso, Euler mejorado da 33,33 min, 11 min más tarde que la
    solución exacta (21,97 min): …' cuando el cruce no es coherente."""
    unidad = corrida.planteo.unidad_t
    diferencia = cruce.t_interpolado - exacto
    lado = ' más tarde' if diferencia > 0.0 else ' más temprano'
    return ('Con este paso, ' + NOMBRE_CORTO[corrida.resultados[-1].metodo] + ' da '
            + _con_unidad(_g(cruce.t_interpolado, separador), unidad) + ', '
            + _con_unidad(_g(abs(diferencia), separador, 2), unidad) + lado + ' que la solución exacta ('
            + _con_unidad(_g(exacto, separador), unidad) + '): se aleja más de '
            + _g(TOLERANCIA_CRUCE * 100.0, separador) + ' %, así que no se adopta. ')


def _achicar_h(corrida):
    """Qué hacer para que el método confirme la exacta."""
    if corrida.resultados[-1].metodo == edo.RK4:
        return 'Para que el método lo confirme, achicá h.'
    return 'Para que el método lo confirme, achicá h o usá RK4.'


def _destacar_servidor(corrida, v, cruces):
    """¿Cuándo llega el servidor a la temperatura peligrosa? El cruce del
    método se adopta solo si es coherente con el de la exacta; la guardia se
    cuenta con el menor de los dos (el lado seguro)."""
    planteo = corrida.planteo
    s = v.separador
    valores = planteo.modelo.valores
    peligro = _texto_del_umbral(planteo, s)
    principal = corrida.resultados[-1]
    cruce = cruces.get(principal.metodo)
    exacto = valores['cruce_exacto']
    if cruce is not None:
        # Si la exacta no llega, el cruce es un error del método: se avisa.
        coherente = exacto is not None and _cruce_coherente(cruce, exacto)
        v.destacar('Llega a ' + peligro + ' a los', _g(cruce.t_interpolado, s), 'min',
                   _detalle_del_cruce(corrida, cruces, cruce, exacto, s),
                   _estado(corrida) if coherente else vista.AVISO)
        if exacto is None:
            v.decision = ('Con este paso, el cruce es un error del método: la solución exacta tiende a Teq = '
                          + _g(valores['equilibrio'], s) + ' °C y no pasa de ' + peligro + '. Con un h más chico '
                          'desaparece.')
            return
        guardia = ('para migrar las máquinas virtuales a otro servidor o apagar los servicios en orden, antes '
                   'del apagado térmico, que llega a los ')
        if coherente:
            # El menor de los dos cruces (el lado seguro), redondeado hacia abajo.
            primero = min(cruce.t_interpolado, exacto)
            v.decision = ('La guardia tiene ' + _plazo_en_minutos(primero) + ' ' + guardia + _g(primero, s) + ' min.'
                          + _bajar_la_carga(planteo, valores, s))
        else:
            v.decision = (_lejos_de_la_exacta(corrida, cruce, exacto, s) + 'Según la solución exacta, la guardia '
                          'tiene ' + _plazo_en_minutos(exacto) + ' ' + guardia + _g(exacto, s) + ' min. '
                          + _achicar_h(corrida) + _bajar_la_carga(planteo, valores, s))
        return
    if exacto is not None:
        # La exacta llega y el método no: falta intervalo o es el error del método.
        titulo, valor, detalle = _sin_cruce(corrida, cruces, exacto, s)
        v.destacar(titulo, _g(valor, s), 'min', detalle, vista.AVISO)
        v.decision = ('La guardia tiene ' + _plazo_en_minutos(exacto) + ' antes del apagado térmico, que según la '
                      'solución exacta llega a los ' + _g(exacto, s) + ' min')
        if exacto <= planteo.tf:
            v.decision += ': con este paso el método no lo avisa a tiempo, así que hay que achicar h antes de confiar en él'
        v.decision += '.' + _bajar_la_carga(planteo, valores, s)
        return
    # El equilibrio no pasa de la temperatura de apagado: no llega nunca.
    teq = valores['equilibrio']
    margen = planteo.umbral - teq
    detalle = ('Con la carga en ' + _g(planteo.constantes['P'], s) + ' %, el equilibrio Teq = Tamb + c·P/k queda en '
               + _g(teq, s) + ' °C')
    sin_margen = _sin_margen(margen, planteo.umbral)
    if sin_margen:
        detalle += ', justo en ' + peligro + ': no la pasa, pero queda sin margen.'
    else:
        detalle += ', ' + _g(margen, s) + ' °C por debajo de ' + peligro + '.'
    al_final = principal.verificaciones.get('exacta_final')
    if al_final is not None:
        detalle += ' A los ' + _g(planteo.tf, s) + ' min ya está en ' + _g(al_final, s) + ' °C.'
    titulo = 'En el límite: se estabiliza en' if sin_margen else 'No llega a ' + peligro + ': se estabiliza en'
    v.destacar(titulo, _g(teq, s), '°C', detalle, vista.AVISO if sin_margen else _estado(corrida))
    if sin_margen:
        v.decision = ('El servidor queda en el límite: no llega a apagarse, pero sin ningún margen (un poco más de '
                      'carga, o de temperatura en la sala, y se apaga). Conviene bajar la carga o reparar la '
                      'refrigeración del servidor.')
    elif valores['carga_segura'] == edo.CARGA_TODA:
        v.decision = ('El servidor aguanta sin su refrigeración aun a plena carga: con el 100 % el equilibrio no pasa '
                      'de ' + peligro + '. No hace falta apagarlo, pero conviene reparar la refrigeración.')
    else:
        # CARGA_PARCIAL (con CARGA_NINGUNA el equilibrio no queda por debajo).
        v.decision = ('Con esta carga el servidor aguanta sin su refrigeración: no hace falta apagarlo. Antes de subir '
                      'la carga por encima de ' + _g(valores['carga_maxima'], s) + ' % hay que reparar la '
                      'refrigeración.')


def _texto_del_pico(valores, separador):
    """El pico del contagio (I = N/2). Con I₀ ≥ N/2 la hora de la inflexión
    da ≤ 0: el pico ya pasó al detectarlo (o es justo entonces)."""
    tasa = _g(valores['tasa_maxima'], separador) + ' equipos por hora'
    hora = valores['hora_inflexion']
    if hora < 0.0:
        return (' El pico del contagio, de ' + tasa + ' con la mitad de la red infectada, ya pasó al detectarlo: '
                'desde ahí el contagio se desacelera.')
    if hora == 0.0:
        return (' El pico del contagio, de ' + tasa + ' con la mitad de la red infectada, es justo al detectarlo: '
                'desde ahí el contagio se desacelera.')
    return ' En el pico, en t = ' + _g(hora, separador) + ' h, se infectan ' + tasa + '.'


def _destacar_gusano(corrida, v, cruces):
    """¿Cuándo llega la infección al umbral? (por defecto, la mitad de la red).
    El cruce del método se adopta solo si es coherente con el de la exacta;
    la hora es la menor de las dos (el lado seguro)."""
    planteo = corrida.planteo
    s = v.separador
    valores = planteo.modelo.valores
    umbral = _texto_del_umbral(planteo, s)
    cruce = cruces.get(corrida.resultados[-1].metodo)
    exacto = valores['cruce_exacto']
    pico = _texto_del_pico(valores, s)
    if cruce is None:
        titulo, valor, detalle = _sin_cruce(corrida, cruces, exacto, s)
        v.destacar(titulo, _g(valor, s), 'h', detalle, vista.AVISO)
        v.decision = ('Hay que aislar los segmentos de la red antes de que pasen ' + _plazo_en_horas(exacto)
                      + ' desde que se lo detecta (según la solución exacta, el umbral se cruza en t = '
                      + _g(exacto, s) + ' h)')
        if exacto <= planteo.tf:
            v.decision += ': con este paso, el método no llega al umbral dentro del intervalo y la alarma llegaría tarde'
        v.decision += '.' + pico
        return
    coherente = _cruce_coherente(cruce, exacto)
    v.destacar('Llega a ' + umbral + ' infectados a las', _g(cruce.t_interpolado, s), 'h',
               _detalle_del_cruce(corrida, cruces, cruce, exacto, s),
               _estado(corrida) if coherente else vista.AVISO)
    aislar = 'aislar los segmentos y bloquear el puerto del gusano antes de que pasen '
    if not coherente:
        v.decision = (_lejos_de_la_exacta(corrida, cruce, exacto, s) + 'Según la solución exacta, hay que ' + aislar
                      + _plazo_en_horas(exacto) + ' desde que se lo detecta (el umbral se cruza en t = '
                      + _g(exacto, s) + ' h). ' + _achicar_h(corrida) + pico)
        return
    tarde = ''
    euler = cruces.get(edo.EULER)
    if euler is not None and len(corrida.resultados) > 1 and euler.t_interpolado > exacto:
        # La logística es convexa hasta N/2: ahí la pendiente del principio
        # de cada paso es la más baja del paso, y Euler se queda corto.
        tarde = (' Con Euler y este paso, la alarma llegaría ' + _g(euler.t_interpolado - exacto, s, 2)
                 + ' h tarde: mientras el contagio se acelera, hasta que está infectada la mitad de la red, la '
                 'pendiente del principio de cada paso es la más baja del paso, y Euler se queda corto.')
    # El menor de los dos cruces (el lado seguro), redondeado hacia abajo.
    primero = min(cruce.t_interpolado, exacto)
    v.decision = ('Hay que ' + aislar + _plazo_en_horas(primero) + ' desde que se lo detecta (el umbral se cruza en '
                  't = ' + _g(primero, s) + ' h).' + pico + tarde)


def _aviso_de_la_exacta(planteo, separador):
    """'' o el aviso sobre la exacta escrita en la EDO propia: la del ejemplo
    con otra EDO (no se compara) o una del usuario que no cumple y(t₀) = y₀
    (se compara igual). Los valores, con CIFRAS_CONDICION_INICIAL cifras: la
    diferencia que se avisa siempre se ve."""
    if planteo.exacta_del_ejemplo:
        return (' La solución exacta es la del ejemplo (' + EJEMPLO_PVI + ') y no corresponde a esta EDO: escribí '
                'la tuya o borrala. Mientras tanto no se compara contra ella.')
    if planteo.exacta_en_t0 is not None:
        return (' La solución exacta escrita no cumple y(t₀) = y₀: en t = '
                + _g(planteo.t0, separador, CIFRAS_CONDICION_INICIAL) + ' da '
                + _g(planteo.exacta_en_t0, separador, CIFRAS_CONDICION_INICIAL) + ', y y₀ = '
                + _g(planteo.y0, separador, CIFRAS_CONDICION_INICIAL) + '. El error real se mide contra ella: '
                'revisala.')
    return ''


def _destacar_propia(corrida, v, cruces):
    """La EDO propia: el cruce del límite, si se escribió, o y(tf). Con un
    aviso sobre la exacta escrita, el estado es AVISO."""
    planteo = corrida.planteo
    s = v.separador
    principal = corrida.resultados[-1]
    cruce = cruces.get(principal.metodo)
    aviso = _aviso_de_la_exacta(planteo, s)
    estado = _estado(corrida) if aviso == '' else vista.AVISO
    if planteo.umbral is not None and cruce is not None:
        v.destacar('La aproximación llega a ' + _g(planteo.umbral, s) + ' en t ≈', _g(cruce.t_interpolado, s), '',
                   _detalle_del_cruce(corrida, cruces, cruce, None, s) + aviso, estado)
        v.decision = ('Con ' + NOMBRE_CORTO[principal.metodo] + ' y h = ' + _g(planteo.h, s) + ', la aproximación '
                      'pasa el límite entre los nodos t = ' + _g(principal.filas[cruce.nodo - 1][1], s) + ' y t = '
                      + _g(cruce.t_nodo, s) + '.') if cruce.nodo > 0 else \
            'La condición inicial ya está en el límite.'
        return
    ultima = principal.filas[-1]
    pasos = len(principal.filas) - 1
    detalle = (NOMBRE_CORTO[principal.metodo] + ' con h = ' + _g(planteo.h, s) + ', '
               + numeros.entero_a_texto(pasos) + (' paso.' if pasos == 1 else ' pasos.'))
    if principal.motivo_corte.codigo != r.CALCULO_COMPLETO:
        detalle += ' El cálculo cortó antes del final del intervalo (ver el problema).'
    error = principal.verificaciones.get('error_final')
    if error is not None:
        detalle += ' Error real en el último nodo: ' + _g(error, s) + '.'
    if planteo.umbral is not None:
        detalle += ' No llega a ' + _g(planteo.umbral, s) + ' en el intervalo.'
    v.destacar('y(' + _g(ultima[1], s) + ') ≈', ultima[2], '', detalle + aviso, estado)
    v.decision = _decision_del_orden(corrida)


# Cociente esperado del error global al dividir h a la mitad: 2^orden
# (Euler orden 1, Euler mejorado 2, RK4 4), aproximadamente con h chico.
COCIENTE_A_LA_MITAD = {edo.EULER: '2', edo.EULER_MEJORADO: '4', edo.RK4: '16'}
ORDEN_GLOBAL = {edo.EULER: 'h', edo.EULER_MEJORADO: 'h²', edo.RK4: 'h⁴'}


def _decision_del_orden(corrida):
    """Qué muestra el error real: el orden del error global, que vale
    aproximadamente con h chico. Sin la exacta no hay error real (ni con
    la del ejemplo en otra EDO, que no se compara)."""
    if corrida.planteo.exacta_del_ejemplo:
        return ('Sin error real: escribí la solución exacta de tu EDO para ver cuánto se aleja cada método y cómo '
                'baja el error al achicar h.')
    if corrida.planteo.exacta is None:
        return ('Sin la solución exacta no hay error real: escribila para ver cuánto se aleja cada método y cómo '
                'baja el error al achicar h.')
    if len(corrida.resultados) > 1:
        return ('La tabla compara los métodos nodo por nodo con el error real. El error global de Euler es de orden h, '
                'el de Euler mejorado de orden h² y el de RK4 de orden h⁴: aproximadamente, con h chico, al dividir '
                'h a la mitad el error se divide por cerca de 2, 4 y 16.')
    metodo = corrida.resultados[-1].metodo
    return ('Probá con la mitad del paso: el error global de ' + NOMBRE_CORTO[metodo] + ' es de orden '
            + ORDEN_GLOBAL[metodo] + ', así que, aproximadamente, con h chico, el error real se divide por cerca de '
            + COCIENTE_A_LA_MITAD[metodo] + '.')


# ---------------------------------------------------------------------------
# Antes de decidir: que los valores sean posibles
# ---------------------------------------------------------------------------

def _rango_de_la_solucion(planteo, separador):
    """(menor, mayor, texto) del rango en que queda la solución del modelo:
    la temperatura va de T₀ hacia Teq sin pasarlos; los infectados quedan
    entre 0 y N. None en la EDO propia (no tiene un rango conocido)."""
    if planteo.clave == 'servidor':
        t0 = planteo.y0
        teq = planteo.modelo.valores['equilibrio']
        return (min(t0, teq), max(t0, teq), 'la temperatura va de T₀ = ' + _g(t0, separador) + ' °C hacia Teq = '
                + _g(teq, separador) + ' °C sin pasarlos')
    if planteo.clave == 'gusano':
        n = planteo.constantes['N']
        return 0.0, n, 'los infectados quedan entre 0 y M = ' + _g(n, separador)
    return None


def _fuera_del_rango(resultado, menor, mayor):
    """Los valores de y del método fuera de [menor, mayor], salvo el
    redondeo: el más bajo, el más alto o los dos ([] si todos quedan)."""
    margen = TOLERANCIA_RANGO * max(1.0, abs(menor), abs(mayor))
    ys = [fila[2] for fila in resultado.filas if isinstance(fila[2], float) and es_finito(fila[2])]
    salidos = []
    if len(ys) > 0 and min(ys) < menor - margen:
        salidos.append(min(ys))
    if len(ys) > 0 and max(ys) > mayor + margen:
        salidos.append(max(ys))
    return salidos


def _error_que_no_sigue(resultado):
    """En la EDO propia con exacta: el mayor error real del método si pasa
    ERROR_QUE_NO_SIGUE del mayor |y exacto|, o None (lo sigue, o no hay
    exacta con qué comparar)."""
    i_exacta = _columna(resultado, edo.COL_EXACTA)
    i_error = _columna(resultado, edo.COL_ERROR)
    if i_exacta is None or i_error is None:
        return None
    escala = 0.0
    error = 0.0
    for fila in resultado.filas:
        if isinstance(fila[i_exacta], float):
            escala = max(escala, abs(fila[i_exacta]))
        if isinstance(fila[i_error], float):
            error = max(error, fila[i_error])
    if escala > 0.0 and error > ERROR_QUE_NO_SIGUE * escala:
        return error
    return None


def _lo_que_da_la_exacta(planteo, separador):
    """La solución exacta del modelo, para la decisión neutra ('' en la EDO
    propia)."""
    if planteo.modelo is None:
        return ''
    valores = planteo.modelo.valores
    exacto = valores['cruce_exacto']
    if exacto is None:
        return ('La solución exacta tiende a Teq = ' + _g(valores['equilibrio'], separador) + ' °C y no pasa de '
                + _texto_del_umbral(planteo, separador) + '. ')
    cuando = ' a los ' if planteo.clave == 'servidor' else ' a las '
    return ('La solución exacta llega a ' + _texto_del_umbral(planteo, separador) + cuando
            + _con_unidad(_g(exacto, separador), planteo.unidad_t) + '. ')


def _controlar_lo_posible(corrida, v):
    """Antes de dejar la decisión: si algún método da valores imposibles
    (fuera del rango del modelo) o, en la EDO propia, no sigue a la exacta,
    el destacado pasa a AVISO con el motivo. Si es el método de la decisión,
    la decisión queda neutra: con este paso no se decide."""
    planteo = corrida.planteo
    s = v.separador
    if v.destacado is None:
        return
    rango = _rango_de_la_solucion(planteo, s)
    partes = []
    principal_no_sigue = False
    for resultado in corrida.resultados:
        if rango is not None:
            salidos = _fuera_del_rango(resultado, rango[0], rango[1])
            if len(salidos) == 0:
                continue
            textos = [_con_unidad(_g(y, s), planteo.unidad_y) for y in salidos]
            partes.append(NOMBRE_CORTO[resultado.metodo] + ' llega a ' + ' y a '.join(textos))
        else:
            error = _error_que_no_sigue(resultado)
            if error is None:
                continue
            partes.append(NOMBRE_CORTO[resultado.metodo] + ' tiene un error real de ' + _g(error, s))
        if resultado is corrida.resultados[-1]:
            principal_no_sigue = True
    if len(partes) == 0:
        return
    paso = _con_unidad(_g(planteo.h, s), planteo.unidad_t)
    if rango is not None:
        motivo = ' Con un paso de ' + paso + ', ' + '; '.join(partes) + ': no es posible, porque ' + rango[2] + '.'
    else:
        motivo = (' Con un paso de ' + paso + ', ' + '; '.join(partes) + ', más de la mitad del tamaño de la solución '
                  'exacta.')
    v.destacado['detalle'] += motivo + ' Con este paso, el método no sigue a la solución: achicá h.'
    v.destacado['estado'] = vista.AVISO
    if principal_no_sigue:
        v.decision = ('Con este paso no se decide nada: ' + NOMBRE_CORTO[corrida.resultados[-1].metodo] + ' no sigue '
                      'a la solución. ' + _lo_que_da_la_exacta(planteo, s) + 'Achicá h y volvé a calcular.')


# Problemas de la unidad: clave del <option> de <select name="metodo"> →
# (leer, destacar). El método numérico se elige con ESQUEMAS.
METODOS = {
    'servidor': (_leer_servidor, _destacar_servidor),
    'gusano': (_leer_gusano, _destacar_gusano),
    'propia': (_leer_propia, _destacar_propia),
}


async def calcular_edo(datos, cesion):
    """Lee el problema y el método y corre cada método elegido (cede el
    control con el despachador mientras calcula)."""
    formulario = vista.Formulario(datos)
    clave = formulario.opcion('metodo', METODOS)
    esquema = formulario.opcion('esquema', ESQUEMAS)
    planteo = METODOS[clave][0](formulario)
    resultados = []
    if planteo is None or planteo.problema is not None:
        return Corrida(formulario, planteo, esquema, resultados)
    for metodo in ESQUEMAS[esquema]:
        generador = edo.resolver(metodo, planteo.f, planteo.t0, planteo.tf, planteo.h, planteo.y0, planteo.exacta,
                                 planteo.modo, planteo.constantes)
        resultado = await despachador.recorrer(generador, cesion)
        resultados.append(resultado)
        # Un error de validación (h, intervalo) es el mismo para los tres.
        if resultado.error_validacion is not None:
            break
    return Corrida(formulario, planteo, esquema, resultados)


def _problemas_de_los_resultados(corrida, v):
    """Los problemas de los Resultados, una vez cada aviso: el error de
    validación (con el campo del formulario de ese problema), los cortes
    antes del final y las advertencias."""
    planteo = corrida.planteo
    vistos = []
    cortes = []
    for resultado in corrida.resultados:
        error = resultado.error_validacion
        if error is not None:
            campo = error.datos.get('campo', '')
            v.problema(error, planteo.campos.get(campo, campo))
        motivo = resultado.motivo_corte
        # Un corte que se repite en otro método (la misma f, el mismo punto)
        # se muestra una vez.
        if motivo is not None and motivo.codigo != r.CALCULO_COMPLETO and motivo.clave() not in cortes:
            cortes.append(motivo.clave())
            # En la EDO propia, un problema del intérprete es de f.
            campo = 'f' if planteo.clave == 'propia' and motivo.variante == r.VARIANTE_INTERPRETE else ''
            v.problema(motivo, campo)
        for aviso in resultado.advertencias:
            if aviso.codigo not in vistos:
                vistos.append(aviso.codigo)
                v.problema(aviso)


def presentar_edo(corrida, datos):
    """La respuesta de ui/vista.py: problemas, destacado, decisión, tabla y
    gráfico con sus pasos."""
    v = vista.Vista(corrida.formulario.separador)
    v.problemas_del_formulario(corrida.formulario)
    planteo = corrida.planteo
    if planteo is None:
        return v.armar()
    if planteo.problema is not None:
        v.problema(planteo.problema)
        return v.armar()
    _problemas_de_los_resultados(corrida, v)
    if len(corrida.resultados) == 0 or corrida.resultados[0].error_validacion is not None:
        return v.armar()
    if len(corrida.resultados[0].filas) == 0:
        return v.armar()
    # La tabla: la del método (columnas de la planilla) o la comparación.
    if len(corrida.resultados) == 1:
        columnas = corrida.resultados[0].columnas
        filas = corrida.resultados[0].filas
    else:
        columnas, filas = _tabla_comparada(corrida)
    v.tabla(columnas, filas)
    cruces = {}
    if planteo.umbral is not None:
        for resultado in corrida.resultados:
            cruces[resultado.metodo] = edo.primer_cruce(resultado, planteo.umbral)
    METODOS[planteo.clave][1](corrida, v, cruces)
    _controlar_lo_posible(corrida, v)
    _graficar(corrida, v, columnas, filas, cruces)
    return v.armar()


despachador.registrar('edo', calcular_edo, presentar_edo)
