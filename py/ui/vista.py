# vista.py — Lo común de las páginas de las unidades.
#
# Qué hace: lo que repite el conector de cada unidad (py/ui/unidad_*.py)
# entre el pedido de la página y la respuesta del worker.
#   1. Formulario: lee los campos del pedido (textos del usuario) con el
#      lector de números (numeros.py), el intérprete de expresiones
#      (expresiones.py) y listas o matrices de números escritas en un área
#      de texto. Cada problema queda con el nombre de su campo ('campo'),
#      para que la página lo marque.
#   2. Vista: arma la respuesta de una unidad con una forma única, la que
#      dibuja js/unidad.js:
#        problemas:  los de la lectura y los del Resultado, con su mensaje
#                    (catálogo) y el campo, si lo tienen;
#        destacado:  el resultado principal (título, valor, unidad, detalle y
#                    estado: 'ok', 'aviso' o 'error') o None;
#        decision:   qué decisión de Sistemas se toma con el resultado ('' si
#                    no hay resultado);
#        tabla:      columnas y filas, todo como texto (cadena más corta
#                    de ida y vuelta, con el separador de la página);
#        grafico:    los textos del gráfico (título, ejes, leyenda, resumen) o
#                    None;
#        pasos:      un texto por paso de la animación, con la fila de la
#                    tabla que le corresponde (como texto, '' si ninguna);
#        geometria:  {'grafico': marcas, fondo y una lista de formas por
#                    paso}, con cada coordenada ya en [0, 1].
#   3. Lienzo: el gráfico. Se le pasan series y formas en las unidades del
#      problema (x e y como floats) y él elige los ejes (ui/grafico.py) y
#      pasa todo a [0, 1]. JavaScript solo dibuja.
# Las formas son 'linea' (una polilínea), 'punto' (se ve como un círculo) y
# 'area' (un polígono relleno). Las clases de color son las de CLASES, que
# css/unidades.css pinta con los tokens de diseño. La animación sale de la
# tabla calculada.

from motor import expresiones, numeros
from motor import resultado as r
from motor.ieee754 import es_finito
from motor.problemas import Problema

from . import catalogo, grafico

# Clases de color de las formas y de la leyenda (css/unidades.css).
# 'serie-8' (amarillo) es para cuando 'actual' (bermellón, como 'serie-2')
# se confundiría con otra serie del mismo gráfico: por ejemplo, el error del
# dato del paso junto al ajuste en la interpolación.
CLASES = ('serie-1', 'serie-2', 'serie-3', 'serie-4', 'guia', 'intervalo', 'actual', 'previo', 'serie-8')

# Estados del resultado destacado.
OK = 'ok'
AVISO = 'aviso'
ERROR = 'error'

# Pasos de la animación como máximo: con más filas se toman filas
# repartidas (siempre la primera y la última).
MAX_PASOS = 400

# Motivos de corte que terminan bien o que se explican en el destacado: no
# van a la lista de problemas.
MOTIVOS_DEL_DESTACADO = (r.CALCULO_COMPLETO, r.CONVERGIO, r.RAIZ_EXACTA, r.MAXIMO_ITERACIONES)

# Caracteres que separan los números de una lista o de una fila de matriz
# (la coma no, porque puede ser el separador decimal).
_SEPARADORES_DE_LISTA = (' ', '\t', ';')

# Los que separan celdas (como al pegar de Excel): dos seguidos marcan una
# celda vacía. El espacio separa números pero no celdas: varios espacios
# seguidos son un solo separador (es lo normal al alinear).
_SEPARADORES_DE_CELDA = ('\t', ';')


def _tiene_algo(renglon):
    """True si el renglón tiene algún carácter que no separa números (un
    número, o algo que se va a marcar como número no válido)."""
    for c in renglon:
        if c not in _SEPARADORES_DE_LISTA:
            return True
    return False


def _celdas_vacias(renglon):
    """Las posiciones (desde 1) de las celdas vacías de un renglón con
    algo escrito. Las celdas las separan el tabulador y el punto y coma: una
    celda sin nada (o solo con espacios) entre dos de ellos, antes del
    primero o después del último está vacía. Un renglón sin tabuladores ni
    punto y coma es una sola celda, y uno sin nada escrito no tiene celdas
    vacías (es un renglón vacío, que ve Formulario.lista)."""
    if not _tiene_algo(renglon):
        return []
    vacias = []
    posicion = 1          # la celda que se está recorriendo
    con_algo = False      # si esa celda tiene algo que no es espacio
    hubo_separador = False
    for c in renglon:
        if c in _SEPARADORES_DE_CELDA:
            # Termina una celda: vacía si no tuvo nada más que espacios.
            if not con_algo:
                vacias.append(posicion)
            posicion += 1
            con_algo = False
            hubo_separador = True
        elif c != ' ':
            con_algo = True
    # La última celda (después del último separador), si hubo separadores.
    if hubo_separador and not con_algo:
        vacias.append(posicion)
    return vacias


def texto_de_numero(x, separador):
    """Un double como texto para la página: la cadena más corta de ida y
    vuelta con el separador de la página. Un valor no finito (por
    ejemplo, un producto que desborda en una columna informativa) se
    muestra como '∞', '−∞' o 'no es un número': nunca se pasa a texto con
    numeros.py, que lo rechaza."""
    if es_finito(x):
        return numeros.con_separador(numeros.texto_mas_corto(x), separador)
    if x > 0.0:
        return '∞'
    if x < 0.0:
        return '−∞'
    return 'no es un número'


def texto_de_celda(valor, separador):
    """Una celda de la tabla como texto: float con texto_de_numero, int con
    numeros.entero_a_texto, texto tal cual y None como celda vacía."""
    if valor is None:
        return ''
    if isinstance(valor, bool):
        return 'sí' if valor else 'no'
    if isinstance(valor, str):
        return valor
    if isinstance(valor, int):
        return numeros.entero_a_texto(valor)
    return texto_de_numero(valor, separador)


def _generico(problema, separador):
    """Mensaje de un problema que el catálogo todavía no sabe explicar (un
    motor de unidad nuevo): el nombre del código y sus datos simples. Así
    nunca queda un error sin mostrar; la unidad registra su texto propio
    con catalogo.registrar."""
    partes = []
    for clave, valor in problema.datos.items():
        if clave == 'campo' or isinstance(valor, list) or isinstance(valor, dict):
            continue
        partes.append(clave + ' = ' + texto_de_celda(valor, separador))
    detalle = '' if len(partes) == 0 else ' (' + ', '.join(partes) + ')'
    codigo = problema.codigo
    # Primera letra en mayúscula, si es una letra ASCII (como el catálogo).
    if len(codigo) > 0 and 'a' <= codigo[0] <= 'z':
        codigo = chr(ord(codigo[0]) - 32) + codigo[1:]
    variante = '' if problema.variante == '' else ', ' + problema.variante
    return {'lista': problema.lista, 'codigo': problema.codigo, 'variante': problema.variante,
            'mensaje': codigo + variante + detalle + '.',
            'sugerencia': 'Revisá los datos.', 'detalle': ''}


def problema_a_datos(problema, separador, campo=''):
    """El problema como dict del contrato (catálogo, o el genérico si no
    tiene texto), con 'campo': el del argumento, o el de sus datos, o ''."""
    if catalogo.tiene_mensaje(problema.clave()):
        datos = catalogo.a_datos(problema, separador)
    else:
        datos = _generico(problema, separador)
    if campo == '':
        campo = problema.datos.get('campo', '')
    datos['campo'] = campo if isinstance(campo, str) else ''
    return datos


def indices_de_pasos(cantidad):
    """Las filas que se animan de una tabla de 'cantidad' filas: todas si
    son a lo sumo MAX_PASOS; si no, MAX_PASOS repartidas, con la primera y
    la última."""
    if cantidad <= MAX_PASOS:
        return list(range(cantidad))
    indices = []
    for k in range(MAX_PASOS):
        # Reparto con enteros: k·(cantidad − 1)/(MAX_PASOS − 1), hacia abajo.
        indices.append(k * (cantidad - 1) // (MAX_PASOS - 1))
    return indices


# ---------------------------------------------------------------------------
# 1. Formulario
# ---------------------------------------------------------------------------

class Formulario:
    """Los campos de un pedido de una unidad (datos del contrato: textos).

    separador: el separador decimal de la página (datos['separador']);
    problemas: pares (campo, Problema) de lo que no se pudo leer."""

    def __init__(self, datos):
        self.datos = datos
        self.separador = self.opcion('separador', numeros.SEPARADORES)
        self.problemas = []

    def texto(self, campo):
        """El texto del campo. Si falta o no es texto, ValueError: es un
        error de la página (sube como "error interno")."""
        valor = self.datos.get(campo)
        if not isinstance(valor, str):
            raise ValueError('falta el texto ' + campo)
        return valor

    def opcion(self, campo, opciones):
        """El texto del campo, que tiene que ser una de las opciones (un
        <select> de la página; otra cosa es un error de la página)."""
        valor = self.texto(campo)
        if valor not in opciones:
            raise ValueError('opción no válida en ' + campo)
        return valor

    def _anotar(self, campo, lectura):
        """Anota el problema y los avisos de una Lectura de numeros.py."""
        for aviso in lectura.avisos:
            self.problemas.append((campo, aviso))
        if lectura.problema is not None:
            self.problemas.append((campo, lectura.problema))

    def numero(self, campo):
        """El campo leído como número, o None si no es válido."""
        lectura = numeros.leer_numero(self.texto(campo), self.separador)
        self._anotar(campo, lectura)
        return lectura.valor

    def entero(self, campo):
        """El campo leído como entero (por ejemplo, el máximo de
        iteraciones), o None si no es válido."""
        lectura = numeros.leer_entero(self.texto(campo))
        self._anotar(campo, lectura)
        return lectura.valor

    def expresion(self, campo, variables):
        """El campo analizado como expresión con esas variables, o
        None si no es válida."""
        expresion, problema = expresiones.analizar(self.texto(campo), self.separador, variables)
        if problema is not None:
            self.problemas.append((campo, problema))
            return None
        for aviso in expresion.advertencias:
            self.problemas.append((campo, aviso))
        return expresion

    def _anotar_celdas_vacias(self, campo, vacias):
        """Anota el problema de las celdas vacías de un campo (vacias:
        pares [renglón, posición], desde 1), si hay alguna."""
        if len(vacias) == 0:
            return
        self.problemas.append((campo, Problema(
            r.ERROR_VALIDACION, r.NUMERO_NO_VALIDO, '',
            {'causa': catalogo.CAUSA_CELDA_VACIA, 'cantidad': len(vacias),
             'celdas': vacias[:catalogo.MAX_CELDAS_LISTADAS]})))

    def _numeros_de(self, campo, texto):
        """Los números de un texto separados por espacios, tabulaciones o
        punto y coma. Devuelve la lista o None si alguno no es válido."""
        valores = []
        valido = True
        pieza = ''
        for c in texto + ' ':
            if c in _SEPARADORES_DE_LISTA:
                if pieza != '':
                    lectura = numeros.leer_numero(pieza, self.separador)
                    self._anotar(campo, lectura)
                    if lectura.valor is None:
                        valido = False
                    else:
                        valores.append(lectura.valor)
                pieza = ''
            else:
                pieza += c
        return valores if valido else None

    def lista(self, campo):
        """Una lista de números escrita en una línea o en varias (separados
        por espacios, punto y coma o saltos de línea), o None si alguno no
        es válido.
        Un renglón vacío (o solo con espacios, tabuladores o punto y coma) entre dos
        renglones con algo escrito también la hace no válida ("número no
        válido", causa catalogo.CAUSA_RENGLON_VACIO, con los renglones):
        al pegar una columna de Excel con celdas vacías, saltearlo correría
        los pares x-y sin aviso. Los
        renglones vacíos del principio y del final no cuentan (Excel termina
        lo copiado con un salto de línea).
        Por lo mismo, una celda vacía en un renglón con valores (dos
        tabuladores o dos punto y coma seguidos, o uno al principio o al
        final) también la hace no válida (causa catalogo.CAUSA_CELDA_VACIA,
        con el renglón y la posición). Varios
        espacios seguidos siguen siendo un solo separador."""
        # "\r\n" (Windows) y "\r" solo cuentan como un salto de línea.
        texto = self.texto(campo).replace('\r\n', '\n').replace('\r', '\n')
        renglones = texto.split('\n')
        # Los renglones con algo escrito (índices desde 0).
        escritos = [i for i in range(len(renglones)) if _tiene_algo(renglones[i])]
        vacios = []
        if len(escritos) > 0:
            for i in range(escritos[0] + 1, escritos[len(escritos) - 1]):
                if not _tiene_algo(renglones[i]):
                    vacios.append(i + 1)
        # Las celdas vacías de cada renglón con algo escrito.
        celdas_vacias = []
        for i in range(len(renglones)):
            for posicion in _celdas_vacias(renglones[i]):
                celdas_vacias.append([i + 1, posicion])
        valores = self._numeros_de(campo, ' '.join(renglones))
        self._anotar_celdas_vacias(campo, celdas_vacias)
        if len(celdas_vacias) > 0:
            valores = None
        if len(vacios) == 0:
            return valores
        self.problemas.append((campo, Problema(
            r.ERROR_VALIDACION, r.NUMERO_NO_VALIDO, '',
            {'causa': catalogo.CAUSA_RENGLON_VACIO, 'cantidad': len(vacios),
             'renglones': vacios[:catalogo.MAX_RENGLONES_LISTADOS]})))
        return None

    def matriz(self, campo):
        """Una matriz: una fila por línea, con los números separados por
        espacios, tabuladores o punto y coma (las líneas vacías no cuentan).
        Devuelve la lista de filas, o None si algún número no es válido o
        si una fila tiene una celda vacía (dos tabuladores o dos punto y
        coma seguidos, o uno al principio o al final: correría los
        coeficientes de columna; causa catalogo.CAUSA_CELDA_VACIA, con el
        renglón y la posición). Que las filas tengan el mismo largo lo
        controla la unidad (es un problema suyo)."""
        # "\r\n" (Windows) y "\r" solo cuentan como un salto de línea.
        texto = self.texto(campo).replace('\r\n', '\n').replace('\r', '\n')
        filas = []
        valido = True
        celdas_vacias = []
        for i, linea in enumerate(texto.split('\n')):
            for posicion in _celdas_vacias(linea):
                celdas_vacias.append([i + 1, posicion])
            fila = self._numeros_de(campo, linea)
            if fila is None:
                valido = False
            elif len(fila) > 0:
                filas.append(fila)
        self._anotar_celdas_vacias(campo, celdas_vacias)
        return filas if valido and len(celdas_vacias) == 0 else None

    def hay_problemas(self):
        """True si algún campo no se pudo leer (los avisos no cuentan)."""
        for campo, problema in self.problemas:
            if problema.lista != r.ADVERTENCIA:
                return True
        return False


# ---------------------------------------------------------------------------
# 2. Lienzo (el gráfico)
# ---------------------------------------------------------------------------

class Forma:
    """Una forma del gráfico en unidades del problema: tipo ('linea',
    'punto', 'area', 'vertical' u 'horizontal'), clase (una de CLASES) y
    las coordenadas xs e ys (listas de floats; None corta una línea)."""

    def __init__(self, tipo, clase, xs, ys):
        if clase not in CLASES:
            raise ValueError('clase de forma no válida')
        self.tipo = tipo
        self.clase = clase
        self.xs = xs
        self.ys = ys


def linea(clase, xs, ys):
    """Una línea por los puntos (xs, ys); un None en ys la corta."""
    return Forma('linea', clase, xs, ys)


def punto(clase, x, y):
    """Un punto (se dibuja como un círculo)."""
    return Forma('punto', clase, [x], [y])


def area(clase, xs, ys):
    """Un polígono relleno con esos vértices."""
    return Forma('area', clase, xs, ys)


def vertical(clase, x):
    """Una recta vertical en x, de borde a borde del gráfico."""
    return Forma('vertical', clase, [x], [])


def horizontal(clase, y):
    """Una recta horizontal en y, de borde a borde del gráfico."""
    return Forma('horizontal', clase, [], [y])


def _usable(v):
    """True si v es un float finito (los demás no se dibujan)."""
    return v is not None and es_finito(v)


class Lienzo:
    """Un gráfico x-y con un fondo fijo (las series) y formas por paso de
    la animación."""

    def __init__(self, titulo, titulo_x, titulo_y):
        self.titulo = titulo
        self.titulo_x = titulo_x
        self.titulo_y = titulo_y
        self.fondo = []
        self.leyenda = []
        self.pasos = []
        self.resumen = ''

    def serie(self, xs, ys, clase, nombre):
        """Una serie del fondo (por ejemplo, la curva de f) con su nombre en
        la leyenda ('' para no ponerla)."""
        self.fondo.append(linea(clase, xs, ys))
        if nombre != '':
            self.leyenda.append({'texto': nombre, 'clase': clase})

    def agregar_al_fondo(self, forma):
        """Una forma fija (por ejemplo, el eje y = 0 como guía)."""
        self.fondo.append(forma)

    def nombrar(self, clase, nombre):
        """Una entrada de la leyenda para las formas de los pasos."""
        self.leyenda.append({'texto': nombre, 'clase': clase})

    def paso(self, formas):
        """Las formas de un paso de la animación (en el mismo orden que los
        textos de Vista.paso)."""
        self.pasos.append(formas)

    def _extremos(self):
        """Mínimo y máximo de x y de y de todo lo dibujable (None si no hay
        nada)."""
        xs = []
        ys = []
        for forma in self.fondo + [f for paso in self.pasos for f in paso]:
            if forma.tipo != 'horizontal':
                xs.extend([x for x in forma.xs if _usable(x)])
            if forma.tipo != 'vertical':
                ys.extend([y for y in forma.ys if _usable(y)])
        if len(xs) == 0 or len(ys) == 0:
            return None
        return min(xs), max(xs), min(ys), max(ys)

    def _geometria_de(self, forma, eje_x, eje_y):
        """La forma pasada a [0, 1]: una lista de dicts {forma, clase,
        puntos} (una línea con huecos da varias)."""
        if forma.tipo == 'vertical':
            x = grafico.fraccion(forma.xs[0], eje_x)
            return [{'forma': 'linea', 'clase': forma.clase, 'puntos': [x, 0.0, x, 1.0]}]
        if forma.tipo == 'horizontal':
            y = grafico.fraccion_invertida(forma.ys[0], eje_y)
            return [{'forma': 'linea', 'clase': forma.clase, 'puntos': [0.0, y, 1.0, y]}]
        salida = []
        tramo = []
        for i in range(len(forma.xs)):
            if not (_usable(forma.xs[i]) and _usable(forma.ys[i])):
                if len(tramo) > 0:
                    salida.append(tramo)
                    tramo = []
                continue
            tramo.append(grafico.fraccion(forma.xs[i], eje_x))
            tramo.append(grafico.fraccion_invertida(forma.ys[i], eje_y))
        if len(tramo) > 0:
            salida.append(tramo)
        # Un punto (o un tramo de un solo punto) va repetido: la página lo
        # dibuja como una línea de largo 0 con las puntas redondeadas.
        return [{'forma': forma.tipo, 'clase': forma.clase, 'puntos': t + t if len(t) == 2 else t}
                for t in salida]

    def armar(self, separador):
        """(textos, geometria) del gráfico, o (None, None) si no hay nada
        que dibujar."""
        extremos = self._extremos()
        if extremos is None:
            return None, None
        eje_x = grafico.eje(extremos[0], extremos[1], grafico.MAXIMO_MARCAS_X)
        eje_y = grafico.eje(extremos[2], extremos[3], grafico.MAXIMO_MARCAS_Y)
        fondo = []
        for forma in self.fondo:
            fondo.extend(self._geometria_de(forma, eje_x, eje_y))
        pasos = []
        for formas in self.pasos:
            dibujo = []
            for forma in formas:
                dibujo.extend(self._geometria_de(forma, eje_x, eje_y))
            pasos.append(dibujo)
        marcas_x = [grafico.fraccion(v, eje_x) for v in eje_x.marcas]
        marcas_y = [grafico.fraccion_invertida(v, eje_y) for v in eje_y.marcas]
        geometria = {'marcas_x': marcas_x, 'marcas_y': marcas_y, 'fondo': fondo, 'pasos': pasos}
        textos = {
            'titulo': self.titulo,
            'eje_x': {'titulo': self.titulo_x,
                      'rotulos': [numeros.con_separador(t, separador) for t in eje_x.rotulos],
                      'posiciones': [numeros.texto_mas_corto(f * 100.0) + '%' for f in marcas_x]},
            'eje_y': {'titulo': self.titulo_y,
                      'rotulos': [numeros.con_separador(t, separador) for t in eje_y.rotulos],
                      'posiciones': [numeros.texto_mas_corto(f * 100.0) + '%' for f in marcas_y]},
            'leyenda': self.leyenda,
            'resumen': self.resumen,
        }
        return textos, geometria


# ---------------------------------------------------------------------------
# 3. Vista (la respuesta de una unidad)
# ---------------------------------------------------------------------------

class Vista:
    """La respuesta de una unidad para js/unidad.js (ver el encabezado)."""

    def __init__(self, separador):
        self.separador = separador
        self.problemas = []
        self.destacado = None
        self.decision = ''
        self.columnas = []
        self.filas = []
        self.lienzo = None
        self.textos_de_pasos = []

    def problema(self, problema, campo=''):
        """Suma un Problema (con el campo del formulario, si es de uno)."""
        self.problemas.append(problema_a_datos(problema, self.separador, campo))

    def problemas_del_formulario(self, formulario):
        """Suma los problemas de la lectura de los campos."""
        for campo, problema in formulario.problemas:
            self.problema(problema, campo)

    def problemas_del_resultado(self, resultado):
        """Suma los problemas de un Resultado (motor/resultado.py): el error
        de validación, el motivo de corte si no es uno de los que explica el
        destacado, lo no calculable y las advertencias. Cada uno puede ser
        un Problema o None."""
        if resultado.error_validacion is not None:
            self.problema(resultado.error_validacion)
        motivo = resultado.motivo_corte
        if motivo is not None and motivo.codigo not in MOTIVOS_DEL_DESTACADO:
            self.problema(motivo)
        for problema in resultado.no_calculable:
            self.problema(problema)
        for problema in resultado.advertencias:
            self.problema(problema)

    def destacar(self, titulo, valor, unidad, detalle, estado):
        """El resultado principal: título ('Raíz aproximada'), valor (float,
        o texto ya armado), unidad ('' si no tiene), detalle (cómo terminó)
        y estado (OK, AVISO o ERROR)."""
        if estado not in (OK, AVISO, ERROR):
            raise ValueError('estado no válido')
        texto = valor if isinstance(valor, str) else texto_de_numero(valor, self.separador)
        self.destacado = {'titulo': titulo, 'valor': texto, 'unidad': unidad, 'detalle': detalle,
                          'estado': estado}

    def tabla(self, columnas, filas):
        """La tabla de iteraciones: nombres de las columnas y filas con
        floats, ints, textos o None (se pasan a texto con texto_de_celda)."""
        self.columnas = list(columnas)
        self.filas = [[texto_de_celda(v, self.separador) for v in fila] for fila in filas]

    def grafico(self, titulo, titulo_x, titulo_y):
        """Empieza el gráfico y devuelve su Lienzo."""
        self.lienzo = Lienzo(titulo, titulo_x, titulo_y)
        return self.lienzo

    def paso(self, texto, fila, formas):
        """Un paso de la animación: su texto, la fila de la tabla que
        resalta (int desde 0, o None) y sus formas en el lienzo."""
        if self.lienzo is None:
            raise ValueError('el paso necesita un gráfico')
        self.textos_de_pasos.append({'texto': texto, 'fila': '' if fila is None else numeros.entero_a_texto(fila)})
        self.lienzo.paso(formas)

    def numero(self, x):
        """Atajo para los textos: un double con el separador de la página."""
        return texto_de_numero(x, self.separador)

    def armar(self):
        """El dict de la respuesta (datos del resultado del contrato)."""
        textos = None
        geometria = {'grafico': None}
        if self.lienzo is not None:
            textos, dibujo = self.lienzo.armar(self.separador)
            geometria = {'grafico': dibujo}
        return {
            'problemas': self.problemas,
            'destacado': self.destacado,
            'decision': self.decision,
            'tabla': {'columnas': self.columnas, 'filas': self.filas},
            'grafico': textos,
            'pasos': self.textos_de_pasos if textos is not None else [],
            'geometria': geometria,
        }


def muestrear(f, desde, hasta, cantidad):
    """La curva de f (expresión de una variable) en 'cantidad' + 1 puntos
    parejos de desde a hasta, para el fondo del gráfico. Donde f no está
    definida o desborda, el punto queda en None (la línea se corta)."""
    xs = []
    ys = []
    # Con las mitades por separado, hasta − desde no desborda.
    paso = hasta / cantidad - desde / cantidad
    for i in range(cantidad + 1):
        x = hasta if i == cantidad else desde + i * paso
        evaluacion = expresiones.evaluar(f, {f.variables[0]: x})
        xs.append(x)
        ys.append(evaluacion.valor)
    return xs, ys
