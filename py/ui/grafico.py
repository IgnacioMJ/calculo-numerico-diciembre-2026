# grafico.py — Geometría y textos de los gráficos de línea (el gráfico del
# simulador de carga, "ves en vivo").
#
# Qué hace: para una serie (x, y) con celdas vacías, elige las marcas de los
# ejes, arma sus rótulos y el resumen en texto con numeros.py y pasa cada
# punto a coordenadas de dibujo en [0, 1] (la geometría del contrato).
# JavaScript solo dibuja (js/graficos-svg.js): no hace ninguna cuenta.
#
# Marcas de un eje: valores decimales "redondos" k·m·10^e, con m de 1, 2 o 5
# y el paso m·10^e más chico que deja a lo sumo MAXIMO_MARCAS_X (o _Y)
# marcas. Se eligen con fracciones exactas (motor/racionales.py), sin
# logaritmos, y el eje va de la primera a la última marca, que encierran
# los datos. Si todos los valores son iguales, el eje se abre una potencia
# de 10 a cada lado (o 1, si el valor es 0).
#
# Coordenadas: x crece a la derecha e y hacia abajo, como en SVG: 0 es el
# borde izquierdo (o el de arriba) del área del gráfico y 1 el derecho (o el
# de abajo). Para un v entre los extremos del eje, desde y hasta (doubles):
#     f(v) = (v/2 − desde/2) / (hasta/2 − desde/2)
# Las mitades evitan que hasta − desde desborde (de −1,7·10³⁰⁸ a 1,7·10³⁰⁸).
# Con desde ≤ v ≤ hasta, el redondeo de cada operación es monótono, así que
# el numerador queda entre 0 y el denominador, y f entre 0 y 1. Son
# coordenadas para dibujar: el redondeo mueve el trazo una fracción de
# píxel, y de ahí no se lee ningún número (los que se leen van como texto).
# Las posiciones de los rótulos van como texto de CSS ("37.5%"), con punto.

from motor import numeros, racionales

# Marcas como máximo en cada eje: en x, menos, porque los rótulos van uno al
# lado del otro y la página se lee también a 320 px (criterio 1.4.10 de WCAG).
MAXIMO_MARCAS_X = 5
MAXIMO_MARCAS_Y = 7

# Cifras significativas de los números del resumen (un resumen se lee;
# la tabla tiene todas las cifras).
CIFRAS_RESUMEN = 6

# Mantisas de los pasos de las marcas, en orden creciente.
_MANTISAS = (1, 2, 5)

# Candidatos de paso que se prueban como mucho (alcanzan 4: ver _paso).
_MAXIMO_CANDIDATOS = 12


class Eje:
    """Un eje: sus extremos (doubles, desde ≤ hasta), los valores de sus
    marcas (doubles, de desde a hasta) y sus rótulos (textos con punto)."""

    def __init__(self, desde, hasta, marcas, rotulos):
        self.desde = desde
        self.hasta = hasta
        self.marcas = marcas
        self.rotulos = rotulos


def _piso(fraccion):
    """Piso de una fracción (numerador, denominador > 0)."""
    return fraccion[0] // fraccion[1]


def _techo(fraccion):
    """Techo de una fracción (numerador, denominador > 0)."""
    return -((-fraccion[0]) // fraccion[1])


def eje(minimo, maximo, maximo_marcas):
    """El eje de unos datos que van de minimo a maximo (doubles finitos,
    minimo ≤ maximo), con a lo sumo maximo_marcas marcas (al menos 4)."""
    lo = racionales.de_double(minimo)
    hi = racionales.de_double(maximo)
    if racionales.comparar(lo, hi) == 0:
        # Sin rango: se abre una potencia de 10 a cada lado (la de la
        # primera cifra del valor), o 1 si el valor es 0.
        if racionales.es_cero(lo):
            unidad = racionales.UNO
        else:
            unidad = racionales.de_decimal(1, numeros.exponente_decimal(racionales.absoluto(lo)))
        lo = racionales.resta(lo, unidad)
        hi = racionales.suma(hi, unidad)
    mantisa, exponente, desde, hasta = _paso(lo, hi, maximo_marcas)
    marcas = []
    rotulos = []
    for k in range(desde, hasta + 1):
        # El valor exacto de la marca, k·m·10^e, y el double más cercano.
        valor = racionales.a_double(racionales.de_decimal(k * mantisa, exponente))
        # Una marca fuera del rango de los doubles (cerca de 1,8·10³⁰⁸) no
        # se dibuja: ese extremo del eje queda en el dato.
        if valor is not None:
            marcas.append(valor)
            rotulos.append(numeros.texto_decimal(k * mantisa, exponente))
    inicio = racionales.a_double(racionales.de_decimal(desde * mantisa, exponente))
    fin = racionales.a_double(racionales.de_decimal(hasta * mantisa, exponente))
    # Los extremos encierran los datos: desde·paso ≤ minimo y redondear es
    # monótono, así que el double de la primera marca no pasa del mínimo.
    return Eje(minimo if inicio is None else inicio, maximo if fin is None else fin, marcas, rotulos)


def _paso(lo, hi, maximo_marcas):
    """El paso m·10^e más chico (m de 1, 2 o 5) con el que de lo a hi
    (fracciones, lo < hi) caben a lo sumo maximo_marcas marcas. Devuelve
    (m, e, desde, hasta): las marcas son k·m·10^e para k de desde a hasta.

    Con n = hasta − desde intervalos, hace falta n ≥ ancho/paso, así que el
    paso no puede ser menor que ancho/(maximo − 1); se empieza por el
    primer candidato que no es menor. Como n < ancho/paso + 2 y cada
    candidato al menos duplica el anterior, a lo sumo 4 prueban la cuenta
    (con 4 marcas o más)."""
    ancho = racionales.resta(hi, lo)
    minimo = racionales.cociente(ancho, racionales.de_entero(maximo_marcas - 1))
    # 10^e ≤ mínimo < 10^(e+1): el candidato 1·10^(e+1) ya no es menor.
    e = numeros.exponente_decimal(minimo)
    for indice in range(_MAXIMO_CANDIDATOS):
        mantisa = _MANTISAS[indice % 3]
        exponente = e + indice // 3
        paso = racionales.de_decimal(mantisa, exponente)
        if racionales.comparar(paso, minimo) < 0:
            continue
        desde = _piso(racionales.cociente(lo, paso))
        hasta = _techo(racionales.cociente(hi, paso))
        if hasta - desde + 1 <= maximo_marcas:
            return mantisa, exponente, desde, hasta
    raise numeros.ErrorDeUso('no se encontró el paso de las marcas')


def fraccion(valor, eje_):
    """La coordenada de dibujo de valor en el eje, de 0 (desde) a 1 (hasta).
    Si el eje no tiene ancho como double (un valor subnormal), 0,5."""
    denominador = eje_.hasta / 2.0 - eje_.desde / 2.0
    if denominador == 0.0:
        return 0.5
    return (valor / 2.0 - eje_.desde / 2.0) / denominador


def fraccion_invertida(valor, eje_):
    """Como fraccion, pero 0 en hasta y 1 en desde: el eje vertical, que en
    SVG crece hacia abajo."""
    denominador = eje_.hasta / 2.0 - eje_.desde / 2.0
    if denominador == 0.0:
        return 0.5
    return (eje_.hasta / 2.0 - valor / 2.0) / denominador


def _posicion(f):
    """La posición de un rótulo como texto de CSS: "37.5%" (con punto)."""
    return numeros.texto_mas_corto(f * 100.0) + '%'


def titulo_de_columna(nombre, unidad):
    """Nombre y unidad, como en la tabla: "t (min)", o el nombre solo."""
    if unidad == '':
        return nombre
    return nombre + ' (' + unidad + ')'


def _numero_del_resumen(valor, separador):
    """El valor con CIFRAS_RESUMEN cifras y el separador de la página, y si
    quedó redondeado (si el texto no vuelve al mismo double)."""
    texto = numeros.texto_g(valor, CIFRAS_RESUMEN)
    redondeado = numeros.leer_numero(texto, '.').valor != valor
    return numeros.con_separador(texto, separador), redondeado


def _cantidad(n, singular, plural):
    """"1 punto", "288 puntos"."""
    return numeros.entero_a_texto(n) + ' ' + (singular if n == 1 else plural)


def _resumen(xs, columna_x, ys, columna_y, separador):
    """El resumen en texto del gráfico: cuántos puntos, de dónde a
    dónde va x, entre qué valores va y, y cuántas celdas están vacías."""
    nombre_x, unidad_x = columna_x
    nombre_y, unidad_y = columna_y
    x_desde, redondeado_1 = _numero_del_resumen(xs[0], separador)
    x_hasta, redondeado_2 = _numero_del_resumen(xs[len(xs) - 1], separador)
    sufijo_x = '' if unidad_x == '' else ' ' + unidad_x
    partes = [_cantidad(len(xs), 'punto', 'puntos') + ', con «' + nombre_x + '» de ' + x_desde + ' a '
              + x_hasta + sufijo_x + '.']
    redondeados = redondeado_1 or redondeado_2
    con_valor = [y for y in ys if y is not None]
    if len(con_valor) == 0:
        partes.append('Todas las celdas de «' + nombre_y + '» están vacías.')
    else:
        y_minimo, redondeado_3 = _numero_del_resumen(min(con_valor), separador)
        y_maximo, redondeado_4 = _numero_del_resumen(max(con_valor), separador)
        sufijo_y = '' if unidad_y == '' else ' ' + unidad_y
        partes.append('«' + nombre_y + '» va de ' + y_minimo + ' a ' + y_maximo + sufijo_y + '.')
        redondeados = redondeados or redondeado_3 or redondeado_4
        vacias = len(ys) - len(con_valor)
        if vacias == 0:
            partes.append('Ninguna celda vacía.')
        else:
            partes.append(_cantidad(vacias, 'celda vacía', 'celdas vacías') + ' (la línea se corta).')
    if redondeados:
        partes.append('Números redondeados a ' + numeros.entero_a_texto(CIFRAS_RESUMEN)
                      + ' cifras; la tabla tiene todas.')
    return ' '.join(partes)


def grafico_de_serie(xs, columna_x, ys, columna_y, separador):
    """El gráfico de línea de ys según xs: xs, doubles finitos (al menos
    uno); ys, doubles finitos o None (celda vacía), del mismo largo;
    columna_x y columna_y, pares (nombre, unidad).

    Devuelve (geometria, textos):
      geometria: 'segmentos' (una lista [x₀, y₀, x₁, y₁, …] por cada tramo
        sin celdas vacías; un punto suelto va repetido, para que se vea),
        'marcas_x' y 'marcas_y' (las coordenadas de las marcas);
      textos: 'titulo', 'eje_x' y 'eje_y' (cada uno con 'titulo', 'rotulos'
        con el separador de la página y 'posiciones', textos de CSS) y
        'resumen'.
    """
    eje_x = eje(min(xs), max(xs), MAXIMO_MARCAS_X)
    con_valor = [y for y in ys if y is not None]
    eje_y = eje(min(con_valor), max(con_valor), MAXIMO_MARCAS_Y) if len(con_valor) > 0 else None
    segmentos = []
    tramo = []
    for i in range(len(xs)):
        if ys[i] is None:
            if len(tramo) > 0:
                segmentos.append(tramo)
                tramo = []
            continue
        tramo.append(fraccion(xs[i], eje_x))
        tramo.append(fraccion_invertida(ys[i], eje_y))
    if len(tramo) > 0:
        segmentos.append(tramo)
    for j in range(len(segmentos)):
        if len(segmentos[j]) == 2:
            # Un punto suelto: el tramo de largo 0 se dibuja como un punto
            # (con las puntas redondeadas de la línea).
            segmentos[j] = segmentos[j] + segmentos[j]
    marcas_x = [fraccion(v, eje_x) for v in eje_x.marcas]
    marcas_y = [] if eje_y is None else [fraccion_invertida(v, eje_y) for v in eje_y.marcas]
    geometria = {'segmentos': segmentos, 'marcas_x': marcas_x, 'marcas_y': marcas_y}
    titulo_x = titulo_de_columna(columna_x[0], columna_x[1])
    titulo_y = titulo_de_columna(columna_y[0], columna_y[1])
    textos = {
        'titulo': titulo_y + ' según ' + titulo_x,
        'eje_x': {
            'titulo': titulo_x,
            'rotulos': [numeros.con_separador(t, separador) for t in eje_x.rotulos],
            'posiciones': [_posicion(f) for f in marcas_x],
        },
        'eje_y': {
            'titulo': titulo_y,
            'rotulos': [] if eje_y is None else [numeros.con_separador(t, separador) for t in eje_y.rotulos],
            'posiciones': [_posicion(f) for f in marcas_y],
        },
        'resumen': _resumen(xs, columna_x, ys, columna_y, separador),
    }
    return geometria, textos
