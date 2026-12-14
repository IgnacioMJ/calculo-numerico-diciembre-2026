# unidad_enl.py — Conector de la unidad de ecuaciones no lineales
# (módulo 1): entre la página enl.html y los motores (motor/biseccion.py,
# de la base, y motor/enl.py).
#
# Qué hace: registra la operación 'enl' en el despachador. Su pedido lleva
# los textos del formulario de enl.html:
#   separador:   ',' o '.' (el de la página);
#   metodo:      uno de los de METODOS (el <select name="metodo">);
#   f:           la función, con la variable x; en punto fijo, para
#                saber si la decisión vale (x* tiene que ser raíz de f);
#   a, b:        el intervalo (bisección y regula falsi);
#   g:           la función de punto fijo, x = g(x);
#   x0:          el punto inicial (punto fijo, Newton-Raphson y secante);
#   x1:          el segundo punto inicial (secante);
#   df:          la derivada escrita (Newton-Raphson);
#   ema, maximo, comparacion: el criterio de corte.
# Cada método lee solo sus campos, así un campo oculto de otro método no da
# problemas. La respuesta es la de ui/vista.py (problemas, destacado,
# decisión, tabla, gráfico y pasos de la animación), que dibuja js/unidad.js.
#
# Situación de Sistemas: ¿cuándo la demanda de un
# servicio web supera la capacidad de los servidores? Con x en horas desde
# el lunes a las 0:00, la raíz de f = D − C dice el día y la hora en que hay
# que tener más capacidad (simplificado).

import math

from motor import biseccion, enl, expresiones, iterativo, numeros
from motor import resultado as r
from motor.ieee754 import es_finito

from . import catalogo, despachador, vista

# Variables que admiten las funciones escritas.
VARIABLES = ('x',)

# Puntos de la curva de f (o de g) en el fondo del gráfico.
PUNTOS_DE_LA_CURVA = 200

# Cifras del valor en el texto de la decisión (el destacado tiene todas).
CIFRAS_DECISION = 4

# Margen del gráfico de los métodos abiertos, como fracción del ancho entre
# el menor y el mayor x de la tabla.
MARGEN = 0.08

# Días de la semana, para leer x (horas desde el lunes a las 0:00) como día
# y hora en la decisión.
DIAS = ('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')
HORAS_POR_DIA = 24
HORAS_POR_SEMANA = 168
MINUTOS_POR_HORA = 60

# Nombre de cada punto de partida en los textos (verificaciones['punto_del_corte']
# y motivo.datos['en'] usan los rótulos de las columnas).
NOMBRES_DE_PUNTOS = {'a': 'el extremo a', 'b': 'el extremo b', 'x₀': 'x₀', 'x₁': 'x₁', 'x': 'x'}


class Corrida:
    """Lo que devuelve calcular: el formulario leído, el método, las
    expresiones que leyó el método (None las que no usa o no se pudieron
    leer) y el Resultado del motor (None si el formulario tuvo problemas)."""

    def __init__(self, formulario, metodo):
        self.formulario = formulario
        self.metodo = metodo
        self.f = None
        self.g = None
        self.df = None
        self.resultado = None


def _criterio(formulario):
    """El criterio de corte común: (ema, maximo, comparacion)."""
    ema = formulario.numero('ema')
    maximo = formulario.entero('maximo')
    comparacion = formulario.opcion('comparacion', iterativo.COMPARACIONES)
    return ema, maximo, comparacion


# ---------------------------------------------------------------------------
# Textos comunes: la decisión, cómo terminó y dónde se detuvo
# ---------------------------------------------------------------------------

def _dos_cifras(n):
    """Un entero de 0 a 59 con dos cifras ('07'), para los minutos."""
    texto = numeros.entero_a_texto(n)
    return '0' + texto if n < 10 else texto


def _dia_y_hora(x):
    """x en horas desde el lunes a las 0:00, como "el martes a las 12:57"
    (los minutos sin redondear hacia arriba, para que "antes de" no se pase),
    o '' si x no cae en la primera semana."""
    if not (es_finito(x) and 0.0 <= x < HORAS_POR_SEMANA):
        return ''
    # Minutos enteros desde el lunes a las 0:00 (math.floor es exacta).
    minutos = math.floor(x * MINUTOS_POR_HORA)
    horas_totales = minutos // MINUTOS_POR_HORA
    # El día, de 0 (lunes) a 6 (domingo), porque x < 168.
    dia = horas_totales // HORAS_POR_DIA
    hora = horas_totales - dia * HORAS_POR_DIA
    minuto = minutos - horas_totales * MINUTOS_POR_HORA
    return 'el ' + DIAS[dia] + ' a las ' + numeros.entero_a_texto(hora) + ':' + _dos_cifras(minuto)


# La decisión vale para la situación de la página y nada más: antes de
# decir cuándo sumar un servidor se comprueba, en este orden, que
#   1. el método convergió (o dio una raíz exacta);
#   2. f es la del problema, D(x) − C, con la capacidad de la página u otra
#      (_capacidad, que la reconoce por lo que vale y no por cómo se
#      escribió);
#   3. x* cae en la semana del problema y está a menos de un minuto de la
#      raíz (_incertidumbre);
#   4. f cambia de signo en x* ± δ, de negativa a positiva: la demanda pasa
#      la capacidad (_cruce);
#   5. es el primer cruce desde el lunes a las 0:00 (_supera_antes).
# Si algo no se cumple, la decisión dice por qué no se decide.

# La demanda D(x) del problema (enl.html), en peticiones/s, con x en horas
# desde el lunes a las 0:00.
DEMANDA = '800 + 5*x + 250*sen(2*pi/24*(x - 9))'

# Una cota de |f'| para f = D − C: |D'(x)| ≤ 5 + 250·2π/24 ≈ 70,45 (la
# pendiente de la tendencia más la mayor de la onda), redondeada hacia
# arriba.
PENDIENTE_MAXIMA = 71.0

# Los tramos en que se revisa f antes de x* (_supera_antes): de una hora al
# principio, partidos a la mitad hasta ANCHO_MINIMO horas.
TRAMO_INICIAL = 1.0
ANCHO_MINIMO = 1e-9

# La decisión dice la hora al minuto: si x* puede estar a más de un minuto
# de la raíz, no se decide.
PRECISION_DECISION = 1.0 / 60.0

# Cómo cruza f el eje en x* (_cruce): la demanda sube y pasa la capacidad,
# baja de la capacidad, o tiene el mismo signo a los dos lados.
SUBE = 'sube'
BAJA = 'baja'
NO_CRUZA = 'no cruza'


# La f del problema se reconoce por lo que vale y no por cómo está escrita
# (sin o sen, 800 o 800,0, los términos en otro orden, π/12 o 2π/24): f es
# D − C si D(x) − f(x) da la misma C en MUESTRAS_SEMANA + 1 puntos de la
# semana. El paso, 168/337 h (unos 30 min), no cae en horas ni en medias
# horas enteras: así una f que difiere de D − C justo entre ellas (por
# ejemplo, con un sen(2πx)) no pasa por casualidad.
MUESTRAS_SEMANA = 337

# "La misma C": todas las diferencias a menos de TOLERANCIA_CAPACIDAD veces
# la escala de lo que se resta (el mayor |D(x)| y C) de la primera. Con las
# escrituras equivalentes, D(x) − f(x) varía a lo sumo 10⁻¹⁵ de esa escala
# (unos pocos ulp, medido con sen(π(x − 9)/12) y sen(πx/12 − 3π/4)); una
# tolerancia mil veces mayor no las rechaza por redondeo. Son unas 2·10⁻⁹
# peticiones/s, nada para el problema, y una f distinta varía mucho más:
# D − C + 10⁻¹⁰·x ya varía 9·10⁻¹², y x² − 2, unas 15 veces la escala.
TOLERANCIA_CAPACIDAD = 1e-12


def _capacidad(f):
    """C si f es D(x) − C, la demanda del problema menos una capacidad
    C > 0; None si es otra función. Se reconoce por lo que vale: D(x) − f(x)
    tiene que dar la misma C en toda la semana (MUESTRAS_SEMANA y
    TOLERANCIA_CAPACIDAD), sin importar cómo se escribió f."""
    demanda, problema = expresiones.analizar(DEMANDA, f.separador, VARIABLES)
    if problema is not None:
        return None
    diferencias = []
    escala = 0.0
    for k in range(MUESTRAS_SEMANA + 1):
        # De 0 a 168 h, con paso 168/337 h (sin redondear: el último es 168).
        t = HORAS_POR_SEMANA * k / MUESTRAS_SEMANA
        en_d = _valor_de_f(demanda, t)
        en_f = _valor_de_f(f, t)
        # Una f que no se puede evaluar en la semana no es D − C.
        if en_d is None or en_f is None:
            return None
        diferencia = en_d - en_f
        if not es_finito(diferencia):
            return None
        diferencias.append(diferencia)
        escala = max(escala, abs(en_d))
    # C es la diferencia en el lunes a las 0:00; las demás se comparan con ella.
    capacidad = diferencias[0]
    # La escala del redondeo: lo más grande que se resta, D(x) o C.
    escala = max(escala, abs(capacidad))
    for diferencia in diferencias:
        if abs(diferencia - capacidad) > TOLERANCIA_CAPACIDAD * escala:
            return None
    # Una capacidad tiene que ser positiva (con C ≤ 0, f = D − C no es el problema).
    if not capacidad > 0.0:
        return None
    return capacidad


def _valor_de_f(f, x):
    """f(x), o None si no se puede evaluar."""
    return expresiones.evaluar(f, {VARIABLES[0]: x}).valor


def _incertidumbre(resultado):
    """δ: hasta dónde puede estar x* de la raíz. Con las dos últimas
    diferencias de la tabla, dₙ y dₙ₋₁, q = dₙ/dₙ₋₁ estima la razón de la
    convergencia; si q < 1, el error es de a lo sumo q/(1 − q)·dₙ (la cota
    de una contracción). δ es el doble del mayor entre ese error, dₙ y el
    EMA, por margen. Con convergencia lenta (q cerca de 1) el error es mucho
    mayor que dₙ: con g = x − f/766, unas 19 veces.
    Sin diferencias (raíz exacta al empezar), δ = 2·EMA."""
    error = resultado.parametros['ema']
    filas = resultado.filas
    if len(filas) > 0 and filas[-1][-2] is not None:
        # La columna Error es la anteúltima en todos los métodos.
        d = filas[-1][-2]
        error = max(error, d)
        if len(filas) > 1 and filas[-2][-2] is not None and d < filas[-2][-2]:
            q = d / filas[-2][-2]
            error = max(error, d * q / (1.0 - q))
    return 2.0 * error


def _cruce(f, raiz, delta):
    """Cómo cruza f el eje en x*, con los signos de f en x* − δ y x* + δ:
    SUBE si pasa de negativa a positiva (la demanda pasa la capacidad), BAJA
    al revés, NO_CRUZA si tiene el mismo signo a los dos lados (una raíz
    doble, que toca la capacidad sin superarla, o un x* que no es raíz de f),
    o None si f no se puede evaluar ahí."""
    antes = _valor_de_f(f, raiz - delta)
    despues = _valor_de_f(f, raiz + delta)
    if antes is None or despues is None:
        return None
    if antes < 0.0 < despues:
        return SUBE
    if antes > 0.0 > despues:
        return BAJA
    return NO_CRUZA


def _supera_antes(f, hasta):
    """Un t de [0, hasta] donde no se puede asegurar que f < 0 (la demanda
    llega a la capacidad, o casi), o None si f < 0 en todo [0, hasta].

    Como |f'| ≤ PENDIENTE_MAXIMA, en un tramo [t₀, t₁] f no pasa de
    (f(t₀) + f(t₁) + PENDIENTE_MAXIMA·(t₁ − t₀))/2: si eso es negativo, f < 0
    en todo el tramo. Si no, el tramo se parte a la mitad, hasta
    ANCHO_MINIMO. Muestrear cada hora no alcanza: con C cerca de un pico, f
    es positiva menos de una hora. Los tramos se revisan de izquierda a
    derecha."""
    if not hasta > 0.0:
        return None
    # Tramos de una hora (el último, más corto) desde el lunes a las 0:00.
    n = math.ceil(hasta / TRAMO_INICIAL)
    puntos = [k * TRAMO_INICIAL for k in range(n)] + [hasta]
    valores = [_valor_de_f(f, t) for t in puntos]
    # Pila de tramos (t₀, f(t₀), t₁, f(t₁)), con el de más a la izquierda arriba.
    pila = [(puntos[k], valores[k], puntos[k + 1], valores[k + 1]) for k in reversed(range(n))]
    while len(pila) > 0:
        t0, f0, t1, f1 = pila.pop()
        if f0 is None or not f0 < 0.0:
            return t0
        if f1 is None or not f1 < 0.0:
            return t1
        # La cota del tramo: si es negativa, f < 0 en todo el tramo.
        if f0 + f1 + PENDIENTE_MAXIMA * (t1 - t0) < 0.0:
            continue
        if t1 - t0 <= ANCHO_MINIMO:
            return t0
        medio = (t0 + t1) / 2.0
        f_medio = _valor_de_f(f, medio)
        pila.append((medio, f_medio, t1, f1))
        pila.append((t0, f0, medio, f_medio))
    return None


def _en_horas(v, x):
    """'x* ≈ 36,96 h': x con CIFRAS_DECISION cifras y el separador de la
    página."""
    return 'x* ≈ ' + numeros.con_separador(numeros.texto_g(x, CIFRAS_DECISION), v.separador) + ' h'


def _cuando(x):
    """' (el martes a las 12:57, contando desde el lunes a las 0:00)', o ''
    si x no cae en la primera semana."""
    cuando = _dia_y_hora(x)
    if cuando == '':
        return ''
    return ' (' + cuando + ', contando desde el lunes a las 0:00)'


def _decision(v, corrida):
    """Qué se decide con la raíz (la situación de Sistemas de la página),
    solo si se cumplen los cinco controles de arriba. Si no, un texto que
    dice por qué no se decide."""
    resultado = corrida.resultado
    raiz = resultado.verificaciones['raiz']
    en_x = _en_horas(v, raiz)
    if resultado.motivo_corte.codigo not in (r.CONVERGIO, r.RAIZ_EXACTA):
        v.decision = ('No se decide con este resultado: el método no convergió, así que ' + en_x + _cuando(raiz)
                      + ' no es una raíz confiable. Subí el máximo de iteraciones o probá con otro punto '
                      'de partida.')
        return
    if _capacidad(corrida.f) is None:
        v.decision = ('No se decide: la decisión es para la f del problema, f(x) = D(x) − C (la demanda de arriba '
                      'menos la capacidad, 1200 u otra). Con esta f, x* es la raíz que se buscó, pero no dice cuándo '
                      'sumar un servidor.')
        return
    delta = _incertidumbre(resultado)
    if not (0.0 <= raiz - delta and raiz + delta < HORAS_POR_SEMANA):
        v.decision = ('No se decide: ' + en_x + ' cae fuera de la semana del problema (de 0 a 168 h, desde el lunes '
                      'a las 0:00).')
        return
    if delta > PRECISION_DECISION:
        v.decision = ('No se decide: ' + en_x + _cuando(raiz) + ' puede estar hasta a '
                      + numeros.con_separador(numeros.texto_g(delta, 2), v.separador) + ' h de la raíz, y la '
                      'decisión da la hora al minuto. Bajá el EMA (por ejemplo, a 0,00001).')
        return
    cruce = _cruce(corrida.f, raiz, delta)
    if cruce is None:
        v.decision = 'No se decide: f no se puede evaluar cerca de ' + en_x + '.'
        return
    if cruce == NO_CRUZA:
        texto = ('No se decide: f tiene el mismo signo a los dos lados de ' + en_x + ', así que ahí la demanda no '
                 'cruza la capacidad: la toca sin superarla (una raíz doble) o x* no es una raíz de f.')
        if corrida.metodo == 'punto_fijo':
            texto += ' Si x* es un punto fijo de g, revisá que g salga de f, por ejemplo g(x) = x − f(x)/40.'
        v.decision = texto
        return
    if cruce == BAJA:
        v.decision = ('No se decide con esta raíz: en ' + en_x + _cuando(raiz) + ' la demanda baja de la capacidad '
                      '(f decrece), así que es el final de un tramo saturado, no el comienzo. Buscá el cruce donde f '
                      'pasa de negativa a positiva.')
        return
    # El primer cruce: f < 0 desde el lunes a las 0:00 hasta x* − δ.
    antes = _supera_antes(corrida.f, raiz - delta)
    if antes == 0.0:
        v.decision = ('No se decide: ya el lunes a las 0:00 la demanda llega a la capacidad (f(0) ≥ 0), así que en '
                      'la semana no hay un primer cruce: la capacidad no alcanza desde el comienzo.')
        return
    if antes is not None:
        v.decision = ('No se decide con esta raíz: en ' + en_x + ' la demanda pasa la capacidad, pero no es el primer '
                      'cruce: antes, ' + _dia_y_hora(antes) + ' (x ≈ '
                      + numeros.con_separador(numeros.texto_g(antes, CIFRAS_DECISION), v.separador) + ' h), la '
                      'demanda ya llega a la capacidad. La página pregunta por el primer cruce: buscalo antes de esa '
                      'hora.')
        return
    # La hora, desde x* − δ: la raíz está entre x* − δ y x* + δ, así que esa
    # hora no se pasa.
    v.decision = ('Con f(x) = D(x) − C, en ' + en_x + _cuando(raiz - delta) + ' la demanda alcanza la capacidad '
                  'por primera vez: antes de esa hora hay que sumar un servidor o activar el autoescalado.')


def _iteracion(k):
    """'en la iteración k', o 'antes de iterar' si k = 0."""
    if k == 0:
        return 'antes de iterar'
    return 'en la iteración ' + vista.texto_de_celda(k, '.')


def _detalle(resultado, comparacion, punto_fijo):
    """Cómo terminó un método (los de motor/enl.py y la bisección, que llama
    x a su punto medio), en una frase, y el estado del destacado (convergió,
    raíz exacta o máximo de iteraciones)."""
    motivo = resultado.motivo_corte
    k = motivo.datos.get('iteracion', 0)
    if motivo.codigo == r.CONVERGIO:
        return ('Convergió en la iteración ' + vista.texto_de_celda(k, '.') + ': |xₙ − xₙ₋₁| ' + comparacion
                + ' EMA.'), vista.OK
    if motivo.codigo == r.RAIZ_EXACTA:
        if motivo.datos['en'] == 'x':
            if punto_fijo:
                return ('Punto fijo exacto: g(x) = x en la iteración ' + vista.texto_de_celda(k, '.')
                        + '.'), vista.OK
            return 'Raíz exacta: f(x) = 0 en la iteración ' + vista.texto_de_celda(k, '.') + '.', vista.OK
        return 'Raíz exacta en ' + NOMBRES_DE_PUNTOS[motivo.datos['en']] + ', sin iterar.', vista.OK
    return ('Se alcanzó el máximo de iteraciones (' + vista.texto_de_celda(k, '.')
            + ') sin cumplir el criterio: el valor es la última aproximación.'), vista.AVISO


def _donde_se_detuvo(corrida, v):
    """Por qué no hay raíz, cuando el método se detuvo antes de terminar
    (fuera del dominio, desbordamiento o divisor cero): el texto del
    destacado en estado de error. El problema del catálogo dice qué
    operación falló; esto agrega dónde (el punto y la iteración)."""
    resultado = corrida.resultado
    motivo = resultado.motivo_corte
    ver = resultado.verificaciones
    if motivo.codigo == r.DIVISOR_CERO and motivo.variante == enl.DIVISOR_NEWTON:
        return ("f'(x) = 0 en x = " + v.numero(motivo.datos['x']) + ' (' + _iteracion(motivo.datos['iteracion'])
                + '): la tangente es horizontal y no corta el eje. Probá con otro x₀.')
    if motivo.codigo == r.DIVISOR_CERO:
        return ('f(x₀) = f(x₁) con x₀ = ' + v.numero(motivo.datos['x0']) + ' y x₁ = ' + v.numero(motivo.datos['x1'])
                + ' (' + _iteracion(motivo.datos['iteracion'])
                + '): la secante es horizontal y no corta el eje. Probá con otros dos puntos.')
    if 'punto_del_corte' in ver:
        punto = ver['punto_del_corte']
        funcion = 'g' if corrida.metodo == 'punto_fijo' else 'f'
        if punto == enl.PUNTO_DERIVADA:
            donde = "f'(x) en x = "
        else:
            donde = funcion + ' en ' + punto + ' = '
        return ('No se pudo evaluar ' + donde + v.numero(ver['x_del_corte']) + ' ('
                + _iteracion(ver['iteracion_del_corte']) + '). El problema de arriba dice por qué.')
    return ('Un cálculo intermedio de la fórmula dio un valor no finito (' + _iteracion(motivo.datos['iteracion'])
            + '). Probá con otros valores iniciales.')


def _destacar(corrida, v):
    """El destacado y la decisión de un método de motor/enl.py. Devuelve
    True si hay raíz, o punto fijo (convergió, raíz exacta o máximo)."""
    resultado = corrida.resultado
    if 'raiz' in resultado.verificaciones:
        raiz = resultado.verificaciones['raiz']
        punto_fijo = corrida.metodo == 'punto_fijo'
        detalle, estado = _detalle(resultado, resultado.parametros['comparacion'], punto_fijo)
        # Punto fijo busca un p con g(p) = p (PF, p. 1); los otros, una raíz de f.
        titulo = 'Punto fijo aproximado x*' if punto_fijo else 'Raíz aproximada x*'
        v.destacar(titulo, raiz, '', detalle, estado)
        _decision(v, corrida)
        return True
    if resultado.motivo_corte is not None:
        v.destacar('Sin raíz aproximada', '—', '', _donde_se_detuvo(corrida, v), vista.ERROR)
    return False


# ---------------------------------------------------------------------------
# Lo común de los gráficos
# ---------------------------------------------------------------------------

def _rango(valores):
    """(desde, hasta) del gráfico: del menor al mayor de los valores finitos,
    con un margen a cada lado (±1 si son todos iguales)."""
    finitos = [x for x in valores if x is not None and es_finito(x)]
    menor = min(finitos)
    mayor = max(finitos)
    # Con las mitades por separado, mayor − menor no desborda.
    margen = (mayor / 2.0 - menor / 2.0) * (2.0 * MARGEN)
    if not margen > 0.0 or not es_finito(menor - margen) or not es_finito(mayor + margen):
        margen = 1.0 if es_finito(menor - 1.0) and es_finito(mayor + 1.0) else 0.0
    return menor - margen, mayor + margen


def _alto(ys):
    """(abajo, arriba): el menor y el mayor valor finito de la curva, con el
    0 incluido (para el área del intervalo)."""
    con_valor = [y for y in ys if y is not None and es_finito(y)] + [0.0]
    return min(con_valor), max(con_valor)


def _curva_de_f(corrida, v, desde, hasta, titulo):
    """Empieza el gráfico con la curva de f entre desde y hasta y la guía
    y = 0. Devuelve (lienzo, ys de la curva)."""
    xs, ys = vista.muestrear(corrida.f, desde, hasta, PUNTOS_DE_LA_CURVA)
    lienzo = v.grafico(titulo, 'x', 'f(x)')
    lienzo.serie(xs, ys, 'serie-1', 'f(x)')
    lienzo.agregar_al_fondo(vista.horizontal('guia', 0.0))
    return lienzo, ys


def _extremo(x, v):
    """Un extremo del gráfico para el resumen, con 4 cifras significativas
    (35,9231697378725 → '35,92'): es un borde del dibujo, no un resultado."""
    return numeros.con_separador(numeros.texto_g(x, 4), v.separador)


def _sigue(resultado, i):
    """True si después de la fila i el método calcula otra iteración (aunque
    se detenga por un problema en ella); False en la fila con FIN y en la
    última, si se llegó al máximo."""
    if resultado.filas[i][-1] == iterativo.FIN:
        return False
    if i < len(resultado.filas) - 1:
        return True
    return resultado.motivo_corte.codigo != r.MAXIMO_ITERACIONES


def _cierre_del_paso(resultado, i):
    """Cómo cierra el texto del paso de la fila i, si el método termina ahí:
    FIN si cumplió el criterio o dio la raíz exacta; SIGO si llegó al
    máximo sin cumplirlo (como en las planillas); y si se detuvo por un
    problema, el destacado dice cuál. '' en las otras filas."""
    if resultado.filas[i][-1] == iterativo.FIN:
        return ' Es la última iteración (FIN).'
    if i < len(resultado.filas) - 1:
        return ''
    if resultado.motivo_corte.codigo == r.MAXIMO_ITERACIONES:
        return ' Es la última iteración: se llegó al máximo sin cumplir el criterio, así que la fila queda SIGO.'
    return ' Después de esta fila el método se detuvo: el destacado dice por qué.'


# ---------------------------------------------------------------------------
# Bisección (motor/biseccion.py, el módulo modelo de la base)
# ---------------------------------------------------------------------------

async def _calcular_biseccion(formulario, corrida, cesion):
    """Lee f, el intervalo y el criterio y corre la bisección (cede el
    control con el despachador mientras itera)."""
    corrida.f = formulario.expresion('f', VARIABLES)
    a = formulario.numero('a')
    b = formulario.numero('b')
    ema, maximo, comparacion = _criterio(formulario)
    if formulario.hay_problemas():
        return None
    return await despachador.recorrer(biseccion.biseccion(corrida.f, a, b, ema, maximo, comparacion), cesion)


def _presentar_biseccion(corrida, v):
    """Destacado, decisión, tabla y animación de la bisección."""
    resultado = corrida.resultado
    if 'raiz' not in resultado.verificaciones:
        # Se detuvo antes de terminar: dónde, con la misma regla que los
        # otros métodos (verificaciones del corte de motor/biseccion.py).
        if resultado.motivo_corte is not None:
            v.destacar('Sin raíz aproximada', '—', '', _donde_se_detuvo(corrida, v), vista.ERROR)
        return
    raiz = resultado.verificaciones['raiz']
    detalle, estado = _detalle(resultado, resultado.parametros['comparacion'], False)
    v.destacar('Raíz aproximada x*', raiz, '', detalle, estado)
    _decision(v, corrida)
    v.tabla(resultado.columnas, resultado.filas)
    if len(resultado.filas) == 0:
        return
    # Gráfico: la curva de f en el intervalo inicial, la guía y = 0 y, en
    # cada paso, el intervalo [a, b], el punto medio x y los anteriores.
    a0 = resultado.filas[0][1]
    b0 = resultado.filas[0][3]
    lienzo, ys = _curva_de_f(corrida, v, a0, b0, 'f(x) y el intervalo de cada iteración')
    lienzo.nombrar('intervalo', 'intervalo [a, b]')
    lienzo.nombrar('actual', 'punto medio x')
    lienzo.nombrar('previo', 'puntos medios anteriores')
    abajo, arriba = _alto(ys)
    anteriores = []
    for i in vista.indices_de_pasos(len(resultado.filas)):
        # Columnas: Iteración, a, x, b, f(a), f(x), f(b), … (x es el punto medio).
        k, a, x, b, fa, fx, fb = resultado.filas[i][:7]
        formas = [vista.area('intervalo', [a, b, b, a], [abajo, abajo, arriba, arriba])]
        formas.extend([vista.punto('previo', xp, yp) for xp, yp in anteriores])
        formas.append(vista.punto('actual', x, fx))
        # El intervalo siguiente, solo si hay otra iteración (como en la
        # regula falsi).
        if fx == 0.0:
            lado = ' f(x) = 0: es la raíz.'
        elif not _sigue(resultado, i):
            lado = ''
        elif (fa < 0.0) != (fx < 0.0):
            lado = ' f(a) y f(x) tienen distinto signo → b = x.'
        else:
            lado = ' f(a) y f(x) tienen el mismo signo → a = x.'
        v.paso('Iteración ' + vista.texto_de_celda(k, '.') + ': [a; b] = [' + v.numero(a) + '; ' + v.numero(b)
               + '], x = ' + v.numero(x) + ', f(x) = ' + v.numero(fx) + '.' + lado + _cierre_del_paso(resultado, i),
               i, formas)
        anteriores.append((x, fx))
    lienzo.resumen = ('La curva de f entre ' + v.numero(a0) + ' y ' + v.numero(b0) + '; cada paso achica el '
                      'intervalo a la mitad donde f cambia de signo.')


# ---------------------------------------------------------------------------
# Regula falsi
# ---------------------------------------------------------------------------

async def _calcular_regula_falsi(formulario, corrida, cesion):
    """Lee f, el intervalo y el criterio y corre la regula falsi."""
    corrida.f = formulario.expresion('f', VARIABLES)
    a = formulario.numero('a')
    b = formulario.numero('b')
    ema, maximo, comparacion = _criterio(formulario)
    if formulario.hay_problemas():
        return None
    return await despachador.recorrer(enl.regula_falsi(corrida.f, a, b, ema, maximo, comparacion), cesion)


def _presentar_regula_falsi(corrida, v):
    """Destacado, decisión, tabla y animación de la regula falsi: en cada
    paso, el intervalo, la recta por (a, f(a)) y (b, f(b)) y su corte x."""
    resultado = corrida.resultado
    _destacar(corrida, v)
    v.tabla(resultado.columnas, resultado.filas)
    if len(resultado.filas) == 0:
        return
    # Columnas: Iteración, a, b, x, f(a), f(b), f(x), f(a)·f(x), Error, Observación.
    a0 = resultado.filas[0][1]
    b0 = resultado.filas[0][2]
    lienzo, ys = _curva_de_f(corrida, v, a0, b0, 'f(x) y la recta de cada iteración')
    lienzo.nombrar('intervalo', 'intervalo [a, b]')
    lienzo.nombrar('serie-3', 'recta por (a, f(a)) y (b, f(b))')
    lienzo.nombrar('actual', 'x de la iteración')
    lienzo.nombrar('previo', 'x anteriores')
    abajo, arriba = _alto(ys)
    anteriores = []
    for i in vista.indices_de_pasos(len(resultado.filas)):
        fila = resultado.filas[i]
        k, a, b, x, fa, fb, fx = fila[:7]
        formas = [vista.area('intervalo', [a, b, b, a], [abajo, abajo, arriba, arriba]),
                  vista.linea('serie-3', [a, b], [fa, fb])]
        formas.extend([vista.punto('previo', xp, yp) for xp, yp in anteriores])
        formas.append(vista.punto('actual', x, fx))
        # El intervalo siguiente, solo si hay otra iteración.
        if not _sigue(resultado, i):
            lado = ''
        elif (fa < 0.0) != (fx < 0.0):
            lado = ' f(a) y f(x) tienen distinto signo → b = x.'
        else:
            lado = ' f(a) y f(x) tienen el mismo signo → a = x.'
        v.paso('Iteración ' + vista.texto_de_celda(k, '.') + ': [a; b] = [' + v.numero(a) + '; ' + v.numero(b)
               + '], la recta corta el eje en x = ' + v.numero(x) + ', f(x) = ' + v.numero(fx) + '.' + lado
               + _cierre_del_paso(resultado, i), i, formas)
        anteriores.append((x, fx))
    lienzo.resumen = ('La curva de f entre ' + v.numero(a0) + ' y ' + v.numero(b0) + '; en cada paso, la recta '
                      'entre los extremos corta el eje en x, y x reemplaza al extremo con el mismo signo de f.')


# ---------------------------------------------------------------------------
# Punto fijo
# ---------------------------------------------------------------------------

async def _calcular_punto_fijo(formulario, corrida, cesion):
    """Lee f, g, x₀ y el criterio y corre punto fijo. El método itera con g;
    f (la ecuación de la que sale g) sirve para saber si la decisión vale."""
    corrida.f = formulario.expresion('f', VARIABLES)
    corrida.g = formulario.expresion('g', VARIABLES)
    x0 = formulario.numero('x0')
    ema, maximo, comparacion = _criterio(formulario)
    if formulario.hay_problemas():
        return None
    return await despachador.recorrer(enl.punto_fijo(corrida.g, x0, ema, maximo, comparacion), cesion)


def _presentar_punto_fijo(corrida, v):
    """Destacado, decisión, tabla y animación de punto fijo: la telaraña
    entre y = g(x) e y = x (de (x₀, x₀) sube o baja a (x₀, g(x₀)) y va en
    horizontal a la diagonal, en (g(x₀), g(x₀)))."""
    resultado = corrida.resultado
    _destacar(corrida, v)
    v.tabla(resultado.columnas, resultado.filas)
    if len(resultado.filas) == 0:
        return
    # Columnas: Iteración, x₀, x = g(x₀), Error, Observación.
    valores = [fila[1] for fila in resultado.filas] + [fila[2] for fila in resultado.filas]
    desde, hasta = _rango(valores)
    xs, ys = vista.muestrear(corrida.g, desde, hasta, PUNTOS_DE_LA_CURVA)
    lienzo = v.grafico('La telaraña de punto fijo: y = g(x) e y = x', 'x', 'y')
    lienzo.serie(xs, ys, 'serie-1', 'y = g(x)')
    lienzo.serie([desde, hasta], [desde, hasta], 'guia', 'y = x')
    lienzo.nombrar('actual', 'paso de la iteración')
    lienzo.nombrar('previo', 'pasos anteriores')
    camino_x = []
    camino_y = []
    for i in vista.indices_de_pasos(len(resultado.filas)):
        fila = resultado.filas[i]
        k, x0, x = fila[:3]
        formas = []
        if len(camino_x) > 0:
            formas.append(vista.linea('previo', list(camino_x), list(camino_y)))
        # De la diagonal a la curva y de la curva a la diagonal.
        formas.append(vista.linea('actual', [x0, x0, x], [x0, x, x]))
        formas.append(vista.punto('actual', x0, x))
        # x pasa a la iteración siguiente solo si la hay.
        siguiente = ' Después x₀ = x.' if _sigue(resultado, i) else ''
        v.paso('Iteración ' + vista.texto_de_celda(k, '.') + ': x₀ = ' + v.numero(x0) + ', x = g(x₀) = '
               + v.numero(x) + '.' + siguiente + _cierre_del_paso(resultado, i), i, formas)
        # El camino que queda para los pasos siguientes (si se saltean
        # filas, el camino se corta con None).
        if len(camino_x) > 0 and camino_x[-1] != x0:
            camino_x.append(None)
            camino_y.append(None)
        camino_x.extend([x0, x0, x])
        camino_y.extend([x0, x, x])
    lienzo.resumen = ('La curva y = g(x) y la diagonal y = x entre ' + _extremo(desde, v) + ' y ' + _extremo(hasta, v)
                      + '; el punto fijo es donde se cortan, y la telaraña muestra si los pasos se acercan.')


# ---------------------------------------------------------------------------
# Newton-Raphson
# ---------------------------------------------------------------------------

async def _calcular_newton(formulario, corrida, cesion):
    """Lee f, f', x₀ y el criterio y corre Newton-Raphson."""
    corrida.f = formulario.expresion('f', VARIABLES)
    corrida.df = formulario.expresion('df', VARIABLES)
    x0 = formulario.numero('x0')
    ema, maximo, comparacion = _criterio(formulario)
    if formulario.hay_problemas():
        return None
    return await despachador.recorrer(enl.newton_raphson(corrida.f, corrida.df, x0, ema, maximo, comparacion),
                                      cesion)


def _presentar_newton(corrida, v):
    """Destacado, decisión, tabla y animación de Newton-Raphson: en cada
    paso, la tangente en (x₀, f(x₀)) hasta su corte con el eje, x."""
    resultado = corrida.resultado
    _destacar(corrida, v)
    v.tabla(resultado.columnas, resultado.filas)
    if len(resultado.filas) == 0:
        return
    # Columnas: Iteración, x₀, f(x₀), f'(x₀), x = x₀ − f(x₀)/f'(x₀), Error, Observación.
    valores = [fila[1] for fila in resultado.filas] + [fila[4] for fila in resultado.filas]
    desde, hasta = _rango(valores)
    lienzo, ys = _curva_de_f(corrida, v, desde, hasta, 'f(x) y la tangente de cada iteración')
    lienzo.nombrar('serie-3', 'tangente en (x₀, f(x₀))')
    lienzo.nombrar('actual', 'x₀ y el corte x')
    lienzo.nombrar('previo', 'x₀ anteriores')
    anteriores = []
    for i in vista.indices_de_pasos(len(resultado.filas)):
        fila = resultado.filas[i]
        k, x0, f0, d0, x = fila[:5]
        formas = [vista.punto('previo', xp, yp) for xp, yp in anteriores]
        formas.append(vista.linea('serie-3', [x0, x], [f0, 0.0]))
        formas.append(vista.punto('actual', x0, f0))
        formas.append(vista.punto('actual', x, 0.0))
        v.paso('Iteración ' + vista.texto_de_celda(k, '.') + ': x₀ = ' + v.numero(x0) + ', f(x₀) = ' + v.numero(f0)
               + ", f'(x₀) = " + v.numero(d0) + '; la tangente corta el eje en x = ' + v.numero(x) + '.'
               + (' Después x₀ = x.' if _sigue(resultado, i) else '') + _cierre_del_paso(resultado, i), i, formas)
        anteriores.append((x0, f0))
    lienzo.resumen = ('La curva de f entre ' + _extremo(desde, v) + ' y ' + _extremo(hasta, v) + '; en cada paso, la '
                      'tangente en (x₀, f(x₀)) corta el eje en el x siguiente.')


# ---------------------------------------------------------------------------
# Secante
# ---------------------------------------------------------------------------

async def _calcular_secante(formulario, corrida, cesion):
    """Lee f, x₀, x₁ y el criterio y corre la secante."""
    corrida.f = formulario.expresion('f', VARIABLES)
    x0 = formulario.numero('x0')
    x1 = formulario.numero('x1')
    ema, maximo, comparacion = _criterio(formulario)
    if formulario.hay_problemas():
        return None
    return await despachador.recorrer(enl.secante(corrida.f, x0, x1, ema, maximo, comparacion), cesion)


def _presentar_secante(corrida, v):
    """Destacado, decisión, tabla y animación de la secante: en cada paso,
    la recta por (x₀, f(x₀)) y (x₁, f(x₁)) hasta su corte con el eje, x."""
    resultado = corrida.resultado
    _destacar(corrida, v)
    v.tabla(resultado.columnas, resultado.filas)
    if len(resultado.filas) == 0:
        return
    # Columnas: Iteración, x₀, x₁, f(x₀), f(x₁), x, Error, Observación.
    valores = ([fila[1] for fila in resultado.filas] + [fila[2] for fila in resultado.filas]
               + [fila[5] for fila in resultado.filas])
    desde, hasta = _rango(valores)
    lienzo, ys = _curva_de_f(corrida, v, desde, hasta, 'f(x) y la secante de cada iteración')
    lienzo.nombrar('serie-3', 'secante por (x₀, f(x₀)) y (x₁, f(x₁))')
    lienzo.nombrar('actual', 'x₀, x₁ y el corte x')
    lienzo.nombrar('previo', 'puntos anteriores')
    anteriores = []
    for i in vista.indices_de_pasos(len(resultado.filas)):
        fila = resultado.filas[i]
        k, x0, x1, f0, f1, x = fila[:6]
        # Los tres puntos están en la misma recta: se dibuja de punta a punta,
        # ordenados por x.
        puntos = sorted([(x0, f0), (x1, f1), (x, 0.0)])
        formas = [vista.punto('previo', xp, yp) for xp, yp in anteriores]
        formas.append(vista.linea('serie-3', [p[0] for p in puntos], [p[1] for p in puntos]))
        formas.append(vista.punto('actual', x0, f0))
        formas.append(vista.punto('actual', x1, f1))
        formas.append(vista.punto('actual', x, 0.0))
        # Los puntos de la iteración siguiente, solo si la hay.
        siguiente = ' Después x₀ = x₁ y x₁ = x.' if _sigue(resultado, i) else ''
        v.paso('Iteración ' + vista.texto_de_celda(k, '.') + ': x₀ = ' + v.numero(x0) + ', x₁ = ' + v.numero(x1)
               + '; la secante corta el eje en x = ' + v.numero(x) + '.' + siguiente
               + _cierre_del_paso(resultado, i), i, formas)
        anteriores.append((x0, f0))
    lienzo.resumen = ('La curva de f entre ' + _extremo(desde, v) + ' y ' + _extremo(hasta, v) + '; en cada paso, la '
                      'recta por los dos últimos puntos corta el eje en el x siguiente.')


# ---------------------------------------------------------------------------
# Textos de los problemas de esta unidad (catálogo)
# ---------------------------------------------------------------------------

def _secante_horizontal(problema, separador):
    """'divisor cero', variante f(x₁) = f(x₀) (secante). datos: iteracion
    (0 antes de iterar), x0 y x1."""
    d = problema.datos
    x0 = vista.texto_de_numero(d['x0'], separador)
    x1 = vista.texto_de_numero(d['x1'], separador)
    return catalogo.Mensaje('Divisor cero: f(x₀) = f(x₁) con x₀ = ' + x0 + ' y x₁ = ' + x1 + ' ('
                            + _iteracion(d['iteracion']) + '), así que la secante no corta el eje.',
                            'Probá con otros dos puntos iniciales, donde f tome valores distintos.', '')


def _tangente_horizontal(problema, separador):
    """'divisor cero', variante f'(x) = 0 (Newton-Raphson). datos:
    iteracion (0 antes de iterar) y x."""
    d = problema.datos
    x = vista.texto_de_numero(d['x'], separador)
    return catalogo.Mensaje("Divisor cero: f'(x) = 0 en x = " + x + ' (' + _iteracion(d['iteracion'])
                            + '), así que la tangente no corta el eje.',
                            'Probá con otro x₀, lejos de los máximos y mínimos de f.', '')


catalogo.registrar({
    (r.MOTIVO_CORTE, r.DIVISOR_CERO, enl.DIVISOR_SECANTE): _secante_horizontal,
    (r.MOTIVO_CORTE, r.DIVISOR_CERO, enl.DIVISOR_NEWTON): _tangente_horizontal,
})


# Métodos de la unidad: clave del <option> → (calcular, presentar), en el
# orden de las diapositivas (bisección, regula falsi, secante, Newton-Raphson
# y punto fijo), el mismo de enl.html.
METODOS = {
    'biseccion': (_calcular_biseccion, _presentar_biseccion),
    'regula_falsi': (_calcular_regula_falsi, _presentar_regula_falsi),
    'secante': (_calcular_secante, _presentar_secante),
    'newton_raphson': (_calcular_newton, _presentar_newton),
    'punto_fijo': (_calcular_punto_fijo, _presentar_punto_fijo),
}


async def calcular_enl(datos, cesion):
    """Lee el método y corre el método elegido, que lee sus propios campos."""
    formulario = vista.Formulario(datos)
    metodo = formulario.opcion('metodo', METODOS)
    corrida = Corrida(formulario, metodo)
    corrida.resultado = await METODOS[metodo][0](formulario, corrida, cesion)
    return corrida


def presentar_enl(corrida, datos):
    """La respuesta de ui/vista.py: problemas, destacado y lo del método."""
    v = vista.Vista(corrida.formulario.separador)
    v.problemas_del_formulario(corrida.formulario)
    if corrida.resultado is not None:
        v.problemas_del_resultado(corrida.resultado)
        METODOS[corrida.metodo][1](corrida, v)
    return v.armar()


despachador.registrar('enl', calcular_enl, presentar_enl)
