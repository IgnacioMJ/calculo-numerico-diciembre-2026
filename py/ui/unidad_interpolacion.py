# unidad_interpolacion.py — Conector de la unidad de interpolación y
# mínimos cuadrados (Unidad 4): entre la página
# interpolacion.html y el motor motor/interpolacion.py.
#
# Qué hace: registra la operación 'interpolacion' en el despachador. Su
# pedido lleva los textos del formulario de interpolacion.html:
#   separador: ',' o '.' (el de la página);
#   metodo:    una de las claves de METODOS (el <select name="metodo">);
#   Lagrange y Newton (el hueco en el monitoreo):
#     x, y:    los puntos medidos (listas);
#     xe:      el x donde se estima;
#     umbral:  el umbral de alerta con que se decide;
#   mínimos cuadrados (la tendencia del tráfico):
#     x_ajuste, y_ajuste: los datos (listas);
#     pronostico:         los x donde se pronostica (lista);
#     umbral_ajuste:      el umbral que no hay que pasar;
#     plazo:              lo que tarda la ampliación, en unidades de x;
#     grado:              el grado del polinomio (solo 'polinomio').
# Los dos grupos tienen campos con nombres distintos para que cada uno
# tenga su propio ejemplo en la página (el hueco de CPU y el tráfico del
# enlace). El motor marca sus problemas con los campos x, y, xe y grado
# (interpolacion.CAMPO_*); en los ajustes se traducen con CAMPOS_AJUSTE.
# La respuesta es la de ui/vista.py (problemas, destacado, decisión, tabla,
# gráfico y pasos de la animación), que dibuja js/unidad.js.
#
# También registra en el catálogo los textos de los problemas de esta unidad
# que el catálogo común no tiene.
# Situación de Sistemas: huecos en el monitoreo y tendencia del tráfico.
# La animación sale de la tabla calculada.

from motor import datos, interpolacion, numeros
from motor import resultado as r
from motor.ieee754 import es_finito
from motor.problemas import Problema

from . import catalogo, despachador, sello, vista

# Nombres de las columnas x e y en los mensajes (los rótulos de la página).
NOMBRES = ('x', 'y')

# Claves de los métodos (las del <option> de interpolacion.html).
METODO_LAGRANGE = 'lagrange'
METODO_NEWTON = 'newton'
TIPOS_DE_AJUSTE = {
    'recta': interpolacion.AJUSTE_LINEAL,
    'polinomio': interpolacion.AJUSTE_POLINOMIAL,
    'exponencial': interpolacion.AJUSTE_EXPONENCIAL,
    'potencial': interpolacion.AJUSTE_POTENCIAL,
}

# Campos de la página de los ajustes, por campo del motor.
CAMPOS_AJUSTE = {
    interpolacion.CAMPO_X: 'x_ajuste',
    interpolacion.CAMPO_Y: 'y_ajuste',
    interpolacion.CAMPO_XE: 'pronostico',
    interpolacion.CAMPO_GRADO: 'grado',
}

# Tramos de las curvas del gráfico (se evalúan PUNTOS_DE_LA_CURVA + 1 x).
PUNTOS_DE_LA_CURVA = 200

# Cifras de los valores en los textos de la decisión y del destacado (el
# valor destacado y la tabla tienen todas).
CIFRAS_TEXTO = 5

# El polinomio desarrollado se escribe en el detalle si tiene a lo sumo
# estos términos (con más, el texto no se puede leer).
MAX_TERMINOS_DEL_TEXTO = 6

# En los ajustes, los residuos anteriores quedan dibujados en cada paso si
# se animan a lo sumo estos datos (con más, solo el del paso: el gráfico
# llevaría demasiadas formas).
MAX_RESIDUOS_ACUMULADOS = 50

# Clase de color del error del dato del paso (y del cruce del último paso)
# en el gráfico de los ajustes: amarillo, porque 'actual' es bermellón, el
# mismo color que la curva del ajuste (serie-2).
CLASE_DEL_RESIDUO = 'serie-8'

# El cruce del ajuste con el umbral se busca sobre la curva (no en la lista
# de pronósticos): un barrido de TRAMOS_DEL_BARRIDO tramos y bisección en
# el primero donde ŷ llega al umbral.
TRAMOS_DEL_BARRIDO = 1000

# Rango posible del uso de CPU (%), el dato del hueco: fuera de él, P(x*)
# no es una estimación posible y no se decide.
CPU_MINIMA = 0.0
CPU_MAXIMA = 100.0

# "Datos insuficientes" cuando x e y no tienen la misma cantidad de
# valores: el ítem (y su texto) es el de mínimos cuadrados del catálogo.
VARIANTE_DATOS = 'mínimos cuadrados'
CAUSA_CANTIDADES_DISTINTAS = 'cantidades distintas de x y de y'

# Los ajustes con que se compara el elegido: (método, grado, nombre en el
# texto), de menos a más parámetros. La referencia es el primero (el más
# simple) cuyo E no pasa MARGEN_DE_LA_REFERENCIA veces el menor E de los
# otros: un parámetro más que baja E un poco no se justifica. Si el E del
# elegido pasa FACTOR_DE_RESERVA veces el de la referencia, la decisión
# lleva una reserva: sigue mal a los datos.
AJUSTES_A_COMPARAR = (
    ('recta', 1, 'la recta'),
    ('exponencial', 1, 'la exponencial'),
    ('potencial', 1, 'la potencial'),
    ('polinomio', 2, 'el polinomio de grado 2'),
    ('polinomio', 3, 'el polinomio de grado 3'),
)
MARGEN_DE_LA_REFERENCIA = 1.1
FACTOR_DE_RESERVA = 2.0

_SUBINDICES = '₀₁₂₃₄₅₆₇₈₉'
_SUPERINDICES = '⁰¹²³⁴⁵⁶⁷⁸⁹'


class Corrida:
    """Lo que devuelve calcular: el formulario leído, el método, lo leído
    que hace falta para presentar (dict) y el Resultado del motor (o None
    si el formulario tuvo problemas)."""

    def __init__(self, formulario, metodo, leido, resultado):
        self.formulario = formulario
        self.metodo = metodo
        self.leido = leido
        self.resultado = resultado


# ---------------------------------------------------------------------------
# Textos chicos
# ---------------------------------------------------------------------------

def _cifras(texto, tabla):
    """Las cifras de un entero escrito, cambiadas por las de la tabla
    (subíndices o superíndices)."""
    salida = ''
    for c in texto:
        salida += tabla[ord(c) - ord('0')]
    return salida


def _subindice(n):
    """Un entero no negativo como subíndice (12 → '₁₂')."""
    return _cifras(numeros.entero_a_texto(n), _SUBINDICES)


def _corto(x, separador):
    """Un valor con CIFRAS_TEXTO cifras significativas, para los textos (se
    marca con ≈ donde se usa)."""
    if not es_finito(x):
        return vista.texto_de_numero(x, separador)
    return numeros.con_separador(numeros.texto_g(x, CIFRAS_TEXTO), separador)


def _con_signo(texto, primero):
    """Un término de una suma escrita: ' + 3' o ' − 3' (o '−3' si es el
    primero). texto es el número ya escrito, con '-' si es negativo."""
    negativo = texto.startswith('-')
    absoluto = texto[1:] if negativo else texto
    if primero:
        return ('−' if negativo else '') + absoluto
    return (' − ' if negativo else ' + ') + absoluto


def _parentesis_si_negativo(texto):
    """El número escrito, entre paréntesis si es negativo ("1 / (-2)")."""
    return '(' + texto + ')' if texto.startswith('-') else texto


def _potencia(variable, k):
    """'' para k = 0, '·x' para k = 1 y '·x³' para k ≥ 2."""
    if k == 0:
        return ''
    if k == 1:
        return '·' + variable
    return '·' + variable + _cifras(numeros.entero_a_texto(k), _SUPERINDICES)


def _polinomio(coeficientes, variable, separador):
    """c₀ + c₁·x + c₂·x² + … con CIFRAS_TEXTO cifras (los coeficientes
    exactamente 0 no se escriben, salvo si son todos)."""
    texto = ''
    for k in range(len(coeficientes)):
        if coeficientes[k] == 0.0:
            continue
        texto += _con_signo(_corto(coeficientes[k], separador), texto == '') + _potencia(variable, k)
    return texto if texto != '' else '0'


def _tiene(problemas, codigo):
    """True si algún problema de la lista tiene ese código."""
    for problema in problemas:
        if problema.codigo == codigo:
            return True
    return False


def _tabla_secundaria(resultado, nombre):
    """La tabla secundaria del resultado con ese nombre, o None."""
    for tabla in resultado.tablas:
        if tabla.nombre == nombre:
            return tabla
    return None


def _muestras(desde, hasta, cantidad):
    """cantidad + 1 abscisas parejas de desde a hasta, con las mismas
    cuentas que vista.muestrear (la última es hasta)."""
    # Con las mitades por separado, hasta − desde no desborda.
    paso = hasta / cantidad - desde / cantidad
    xs = []
    for i in range(cantidad + 1):
        xs.append(hasta if i == cantidad else desde + i * paso)
    return xs


def _misma_cantidad(formulario, xs, ys, campo_x, campo_y):
    """Error "datos insuficientes" en la lista más corta si x e y no tienen
    la misma cantidad de valores. Cada x va con la y de su renglón: con una
    lista más corta no se sabe qué valor falta, así que no se completa ni se
    empareja nada (con celdas vacías agregadas al final, el aviso señalaría
    filas que no son las que faltan)."""
    if xs is None or ys is None or len(xs) == len(ys):
        return
    campo = campo_x if len(xs) < len(ys) else campo_y
    formulario.problemas.append((campo, Problema(r.ERROR_VALIDACION, r.DATOS_INSUFICIENTES, VARIANTE_DATOS,
                                                 {'causa': CAUSA_CANTIDADES_DISTINTAS, 'cantidad_x': len(xs),
                                                  'cantidad_y': len(ys)})))


def _problemas_del_resultado(v, resultado, traduccion, sin_campo):
    """Como Vista.problemas_del_resultado, pero con el campo del motor
    traducido al de la página (traduccion: dict campo del motor → campo de
    la página; los que no están quedan igual). Los códigos de sin_campo van
    a la lista sin marcar ningún campo."""
    problemas = []
    if resultado.error_validacion is not None:
        problemas.append(resultado.error_validacion)
    motivo = resultado.motivo_corte
    if motivo is not None and motivo.codigo not in vista.MOTIVOS_DEL_DESTACADO:
        problemas.append(motivo)
    problemas.extend(resultado.no_calculable)
    problemas.extend(resultado.advertencias)
    for problema in problemas:
        campo = problema.datos.get('campo', '')
        if problema.codigo in sin_campo:
            # Va a la lista con su texto, pero sin marcar el campo.
            datos_problema = vista.problema_a_datos(problema, v.separador)
            datos_problema['campo'] = ''
            v.problemas.append(datos_problema)
        else:
            v.problema(problema, traduccion.get(campo, campo))


# ---------------------------------------------------------------------------
# Lagrange y Newton: el hueco en el monitoreo
# ---------------------------------------------------------------------------

async def _calcular_interpolacion(formulario, metodo, cesion):
    """Lee los puntos, el x y el umbral, y corre Lagrange o Newton (cede el
    control con el despachador mientras arma la tabla)."""
    xs = formulario.lista('x')
    ys = formulario.lista('y')
    xe = formulario.numero('xe')
    umbral = formulario.numero('umbral')
    _misma_cantidad(formulario, xs, ys, 'x', 'y')
    if formulario.hay_problemas():
        return None, {}
    funcion = interpolacion.lagrange if metodo == METODO_LAGRANGE else interpolacion.newton
    resultado = await despachador.recorrer(funcion(xs, ys, xe, NOMBRES, sello.SELLO), cesion)
    return resultado, {'xs': xs, 'ys': ys, 'umbral': umbral}


def _medido_en(xs, ys, x):
    """La y medida en x si x es uno de los datos (con x repetidas, que los
    ajustes aceptan, la mayor), o None."""
    medido = None
    for i in range(len(xs)):
        if xs[i] == x and (medido is None or ys[i] > medido):
            medido = ys[i]
    return medido


def _fuera_de(valores, minimo, maximo):
    """Los [fila, valor] (filas desde 1) de los valores fuera de
    [minimo, maximo]."""
    fuera = []
    for i in range(len(valores)):
        if valores[i] < minimo or valores[i] > maximo:
            fuera.append([i + 1, valores[i]])
    return fuera


def _no_positivos(valores):
    """Los [fila, valor] (filas desde 1) de los valores ≤ 0."""
    fuera = []
    for i in range(len(valores)):
        if valores[i] <= 0.0:
            fuera.append([i + 1, valores[i]])
    return fuera


def _filas_en_texto(fuera, v):
    """El primer valor fuera del escenario con su fila, y cuántos más hay:
    'la fila 1 (y = -50,0)' o 'la fila 1 (y = -50,0) y 2 valores más'."""
    texto = 'la fila ' + numeros.entero_a_texto(fuera[0][0]) + ' (y = ' + v.numero(fuera[0][1]) + ')'
    if len(fuera) > 1:
        texto += ' y ' + _plural(len(fuera) - 1, 'valor más', 'valores más')
    return texto


def _destacar_interpolacion(corrida, v):
    """Destacado y decisión: P(x*) y si llega al umbral de alerta. Antes de
    decidir, que los datos sean los del escenario: cada y medida y el
    umbral, usos de CPU posibles, de 0 a 100 %. Y que P(x*) sea una
    estimación posible: sin extrapolar, en un x* que no sea un dato medido
    y con la CPU entre 0 y 100 %. Si no, el cálculo se muestra igual, pero la decisión
    dice por qué no decide, y el destacado queda en aviso, nunca en verde."""
    resultado = corrida.resultado
    xs = corrida.leido['xs']
    umbral = corrida.leido['umbral']
    n = len(xs)
    xe = v.numero(resultado.x)
    medido = _medido_en(xs, corrida.leido['ys'], resultado.x)
    fuera_de_rango = resultado.valor < CPU_MINIMA or resultado.valor > CPU_MAXIMA
    # Las y medidas que no son un uso de CPU posible, con su fila.
    datos_imposibles = _fuera_de(corrida.leido['ys'], CPU_MINIMA, CPU_MAXIMA)
    umbral_imposible = umbral < CPU_MINIMA or umbral > CPU_MAXIMA
    partes = ['Polinomio de grado ≤ ' + numeros.entero_a_texto(n - 1) + ' por los '
              + numeros.entero_a_texto(n) + ' puntos']
    if corrida.metodo == METODO_LAGRANGE:
        # La verificación de la planilla: Σ Lᵢ(x) = 1 en aritmética exacta.
        partes.append('Σ Lᵢ(' + xe + ') = ' + v.numero(resultado.verificaciones['suma_L']))
    if resultado.coeficientes is not None and len(resultado.coeficientes) <= MAX_TERMINOS_DEL_TEXTO:
        partes.append('P(x) ≈ ' + _polinomio(resultado.coeficientes, 'x', v.separador))
    estado = vista.OK
    if len(datos_imposibles) > 0:
        partes.append('Hay datos fuera de 0 a 100 %: no son usos de CPU posibles')
        estado = vista.AVISO
    elif umbral_imposible:
        partes.append('El umbral está fuera de 0 a 100 %: no es un uso de CPU posible')
        estado = vista.AVISO
    elif _tiene(resultado.advertencias, r.EXTRAPOLACION):
        partes.append('El x a estimar está fuera de los datos: es una extrapolación')
        estado = vista.AVISO
    elif medido is not None:
        partes.append('El x a estimar es un dato medido')
        estado = vista.AVISO
    elif fuera_de_rango:
        partes.append('Fuera de 0 a 100 %: no es un uso de CPU posible')
        estado = vista.AVISO
    v.destacar('P(' + xe + ')', resultado.valor, '', '. '.join(partes) + '.', estado)
    estimado = 'P(' + xe + ') ≈ ' + _corto(resultado.valor, v.separador)
    # El umbral con su unidad, como en el campo "Umbral de alerta (%)".
    texto_umbral = _corto(umbral, v.separador) + ' %'
    if len(datos_imposibles) > 0:
        # Un dato fuera de 0 a 100 % no es de la CPU del escenario: P(x*) se
        # calcula igual, pero no dice nada sobre el hueco.
        if len(datos_imposibles) == 1:
            verbo = ' está fuera de 0 a 100 %: no es un uso de CPU posible'
        else:
            verbo = ' están fuera de 0 a 100 %: no son usos de CPU posibles'
        v.decision = ('No se decide: en la columna y, ' + _filas_en_texto(datos_imposibles, v) + verbo + '. Con '
                      'esos datos, ' + estimado + ' no dice nada sobre la CPU del hueco: revisalos.')
    elif umbral_imposible:
        # Un umbral fuera de 0 a 100 % no es un límite de alerta de la CPU.
        v.decision = ('No se decide: un umbral de alerta de ' + texto_umbral + ' está fuera de 0 a 100 %: no es '
                      'un uso de CPU posible. Escribí un umbral entre 0 y 100.')
    elif medido is not None and not _tiene(resultado.advertencias, r.EXTRAPOLACION):
        # En un nodo, P reproduce la medición: no hay nada que estimar.
        v.decision = ('x = ' + xe + ' es un dato medido (y = ' + v.numero(medido) + '): P(' + xe + ') reproduce '
                      'la medición, no la estima, así que no completa ningún hueco. El hueco está entre dos datos, '
                      'donde falta la medición: x* tiene que caer ahí.')
    elif fuera_de_rango and not _tiene(resultado.advertencias, r.EXTRAPOLACION):
        # El polinomio oscila entre los datos (Runge): el valor no es posible.
        v.decision = (estimado + ' está fuera de lo posible para el uso de CPU (de 0 a 100 %): el polinomio oscila '
                      'entre los datos y no sirve como estimación del hueco, así que no se decide nada. Probá con '
                      'menos puntos: los vecinos del hueco, dos de cada lado.')
    elif _tiene(resultado.advertencias, r.EXTRAPOLACION):
        # Fuera de los datos no hay hueco que completar: la comparación con
        # el umbral se informa, pero no decide nada.
        comparacion = ' llega al umbral de ' if resultado.valor >= umbral else ' queda por debajo del umbral de '
        v.decision = (estimado + comparacion + texto_umbral + ', pero x = ' + xe + ' está fuera de los datos (van '
                      'de ' + v.numero(min(xs)) + ' a ' + v.numero(max(xs)) + '): es una extrapolación, no la '
                      'estimación de un hueco, y puede estar muy lejos del valor real. No sirve para completar '
                      'el hueco ni para decidir si se abre un incidente: x* tiene que quedar entre los datos.')
    elif resultado.valor >= umbral:
        # Un solo punto del hueco que llegue al umbral alcanza para el incidente.
        v.decision = (estimado + ' llega al umbral de ' + texto_umbral + ': en x = ' + xe + ' la CPU pudo pasar '
                      'el límite de alerta, así que se abre un incidente para revisar el proceso por lotes.')
    else:
        # Por debajo, la decisión es solo sobre el punto evaluado: el
        # polinomio puede llegar al umbral en otro x del mismo hueco.
        v.decision = (estimado + ' queda por debajo del umbral de ' + texto_umbral + ': en x = ' + xe
                      + ' no hay alerta, y ese valor completa el hueco, marcado como estimado (no medido). Esto '
                      'vale solo para x = ' + xe + ': los otros x del hueco se calculan cambiando x*, y si '
                      'alguno llega a ' + texto_umbral + ', se abre un incidente.')


def _grafico_interpolacion(corrida, v, titulo):
    """El gráfico de Lagrange y de Newton: los puntos medidos, el umbral y
    el x pedido en el fondo. Devuelve (lienzo, ts): las abscisas de las
    curvas van de la menor a la mayor x (incluido el x pedido)."""
    resultado = corrida.resultado
    xs = corrida.leido['xs']
    ys = corrida.leido['ys']
    desde = min(xs + [resultado.x])
    hasta = max(xs + [resultado.x])
    ts = _muestras(desde, hasta, PUNTOS_DE_LA_CURVA)
    lienzo = v.grafico(titulo, 'x', 'y')
    for i in range(len(xs)):
        lienzo.agregar_al_fondo(vista.punto('serie-1', xs[i], ys[i]))
    lienzo.nombrar('serie-1', 'puntos medidos')
    lienzo.agregar_al_fondo(vista.horizontal('guia', corrida.leido['umbral']))
    lienzo.nombrar('guia', 'umbral de alerta')
    lienzo.agregar_al_fondo(vista.vertical('intervalo', resultado.x))
    lienzo.nombrar('intervalo', 'x a estimar')
    return lienzo, ts


def _presentar_lagrange(corrida, v):
    """Tabla de los Lᵢ, destacado y animación: un sumando f(xᵢ)·Lᵢ(x) por
    paso, con la suma de los que van."""
    resultado = corrida.resultado
    v.tabla(resultado.columnas, resultado.filas)
    if resultado.valor is None:
        return
    _destacar_interpolacion(corrida, v)
    xs = corrida.leido['xs']
    ys = corrida.leido['ys']
    xe = resultado.x
    lienzo, ts = _grafico_interpolacion(corrida, v, 'Polinomio de Lagrange: un sumando por paso')
    lienzo.nombrar('serie-3', 'sumando f(xᵢ)·Lᵢ(x)')
    lienzo.nombrar('serie-2', 'suma de los sumandos hasta el paso')
    lienzo.nombrar('serie-4', 'nodo del paso')
    lienzo.nombrar('actual', 'suma en el x a estimar')
    # Las curvas: para cada t, los sumandos y las sumas parciales (motor).
    curvas = []
    for t in ts:
        curvas.append(interpolacion.parciales_lagrange(xs, ys, t))
    en_xe = interpolacion.parciales_lagrange(xs, ys, xe)[1]
    texto_xe = v.numero(xe)
    n = len(xs)
    for k in vista.indices_de_pasos(n):
        _, x, y, numerador, denominador, _, l_k, sumando = resultado.filas[k]
        sub = _subindice(k)
        formas = [
            vista.linea('serie-3', ts, [c[0][k] for c in curvas]),
            vista.linea('serie-2', ts, [c[1][k] for c in curvas]),
            vista.punto('serie-4', x, y),
            vista.punto('actual', xe, en_xe[k]),
        ]
        suma = ('P(' + texto_xe + ') = ' if k == n - 1 else 'suma hasta acá: ') + v.numero(en_xe[k])
        v.paso('Nodo ' + numeros.entero_a_texto(k) + ' (x' + sub + ' = ' + v.numero(x) + ', y' + sub + ' = '
               + v.numero(y) + '): L' + sub + '(' + texto_xe + ') = ' + v.numero(numerador) + ' / '
               + _parentesis_si_negativo(v.numero(denominador)) + ' = ' + v.numero(l_k) + '; f(x' + sub + ')·L' + sub + ' = '
               + v.numero(sumando) + '; ' + suma + '.', k, formas)
    lienzo.resumen = ('Los puntos medidos y, en cada paso, un sumando f(xᵢ)·Lᵢ(x) más: Lᵢ vale 1 en xᵢ y 0 en '
                      'los demás nodos, así que la suma de todos pasa por los ' + numeros.entero_a_texto(n)
                      + ' puntos.')


def _rotulo_coeficiente(k):
    """'a₂ = f[x₀, x₁, x₂]' (con '…' desde 4 nodos)."""
    if k == 0:
        nodos = 'x₀'
    elif k == 1:
        nodos = 'x₀, x₁'
    elif k == 2:
        nodos = 'x₀, x₁, x₂'
    else:
        nodos = 'x₀, …, x' + _subindice(k)
    return 'a' + _subindice(k) + ' = f[' + nodos + ']'


def _rotulo_producto(k):
    """El producto del término k: '', '(x − x₀)', '(x − x₀)(x − x₁)' o
    '(x − x₀)…(x − xₖ₋₁)'."""
    if k == 0:
        return ''
    if k == 1:
        return '(x − x₀)'
    if k == 2:
        return '(x − x₀)(x − x₁)'
    return '(x − x₀)…(x − x' + _subindice(k - 1) + ')'


def _presentar_newton(corrida, v):
    """Tabla de diferencias divididas, destacado y animación: un término por
    paso, del polinomio P₀ (un punto) al Pₙ (todos)."""
    resultado = corrida.resultado
    v.tabla(resultado.columnas, resultado.filas)
    if resultado.valor is None:
        return
    _destacar_interpolacion(corrida, v)
    xs = corrida.leido['xs']
    ys = corrida.leido['ys']
    xe = resultado.x
    lienzo, ts = _grafico_interpolacion(corrida, v, 'Polinomio de Newton: un término por paso')
    lienzo.nombrar('serie-2', 'Pₖ(x), el polinomio del paso')
    lienzo.nombrar('previo', 'Pₖ₋₁(x), el del paso anterior')
    # Verde (serie-3): 'previo' (Pₖ₋₁) ya usa el púrpura de serie-4.
    lienzo.nombrar('serie-3', 'puntos por los que ya pasa')
    lienzo.nombrar('actual', 'Pₖ en el x a estimar')
    coeficientes = resultado.coeficientes_newton
    curvas = []
    for t in ts:
        curvas.append(interpolacion.parciales_newton(xs, coeficientes, t))
    terminos = _tabla_secundaria(resultado, 'Términos del polinomio de Newton').filas
    texto_xe = v.numero(xe)
    n = len(xs)
    for k in vista.indices_de_pasos(n):
        _, a_k, producto, termino, parcial = terminos[k]
        formas = []
        if k > 0:
            formas.append(vista.linea('previo', ts, [c[k - 1] for c in curvas]))
        formas.append(vista.linea('serie-2', ts, [c[k] for c in curvas]))
        for j in range(k + 1):
            formas.append(vista.punto('serie-3', xs[j], ys[j]))
        formas.append(vista.punto('actual', xe, parcial))
        sub = _subindice(k)
        # El nodo que entra en este paso: su fila es la que se resalta.
        nodo = 'x' + sub + ' = ' + v.numero(xs[k])
        if k == 0:
            entra = 'se empieza por el nodo ' + nodo + '. '
            de_donde = ''
            texto_termino = ''
            por = 'el primer punto'
        else:
            entra = 'se agrega el nodo ' + nodo + '. '
            # aₖ no está en la fila del nodo: es la diferencia dividida de
            # la primera fila (columna k).
            de_donde = ', de la primera fila de la tabla'
            texto_termino = ('; a' + sub + '·' + _rotulo_producto(k) + ' = ' + v.numero(a_k) + ' · '
                             + _parentesis_si_negativo(v.numero(producto)) + ' = ' + v.numero(termino))
            por = 'los ' + numeros.entero_a_texto(k + 1) + ' primeros puntos'
        v.paso('k = ' + numeros.entero_a_texto(k) + ': ' + entra + _rotulo_coeficiente(k) + ' = '
               + v.numero(a_k) + de_donde + texto_termino + '; P' + sub + '(' + texto_xe + ') = '
               + v.numero(parcial) + ' (pasa por ' + por + ').', k, formas)
    lienzo.resumen = ('Cada paso suma el término aₖ·(x − x₀)…(x − xₖ₋₁), que vale 0 en los nodos anteriores: '
                      'el polinomio pasa por un punto más sin perder los que ya tenía.')


# ---------------------------------------------------------------------------
# Mínimos cuadrados: la tendencia del tráfico
# ---------------------------------------------------------------------------

async def _calcular_ajuste(formulario, metodo, cesion):
    """Lee los datos, los pronósticos, el umbral, el plazo y (en el
    polinomio) el grado, y corre el ajuste."""
    xs = formulario.lista('x_ajuste')
    ys = formulario.lista('y_ajuste')
    puntos = formulario.lista('pronostico')
    umbral = formulario.numero('umbral_ajuste')
    plazo = formulario.numero('plazo')
    grado = formulario.entero('grado') if metodo == 'polinomio' else 1
    # Un plazo negativo no tiene sentido para la decisión.
    if plazo is not None and plazo < 0.0:
        formulario.problemas.append(('plazo', Problema(r.ERROR_VALIDACION, r.FUERA_DE_RANGO, interpolacion.VARIANTE,
                                                       {'causa': datos.CAUSA_NO_NEGATIVO, 'campo': 'plazo'})))
    _misma_cantidad(formulario, xs, ys, 'x_ajuste', 'y_ajuste')
    if formulario.hay_problemas():
        return None, {}
    generador = interpolacion.minimos_cuadrados(xs, ys, TIPOS_DE_AJUSTE[metodo], grado, puntos, NOMBRES,
                                                sello.SELLO)
    resultado = await despachador.recorrer(generador, cesion)
    otros = []
    if resultado.error_cuadratico is not None:
        otros = await _otros_ajustes(xs, ys, metodo, grado, cesion)
    return resultado, {'xs': xs, 'ys': ys, 'puntos': puntos, 'umbral': umbral, 'plazo': plazo, 'otros': otros}


def _modelo_de(metodo, grado):
    """El modelo de un método y grado: la recta es el polinomio de grado 1."""
    if metodo == 'recta':
        return ('polinomio', 1)
    return (metodo, grado)


async def _otros_ajustes(xs, ys, metodo, grado, cesion):
    """El E de los otros ajustes de AJUSTES_A_COMPARAR con los mismos datos,
    sin pronósticos: [nombre, E] de los que se pudieron calcular (con y ≤ 0
    no hay exponencial, con pocos datos no hay grado 3, …)."""
    otros = []
    for otro, otro_grado, nombre in AJUSTES_A_COMPARAR:
        if _modelo_de(otro, otro_grado) == _modelo_de(metodo, grado):
            continue
        generador = interpolacion.minimos_cuadrados(xs, ys, TIPOS_DE_AJUSTE[otro], otro_grado, [], NOMBRES,
                                                    sello.SELLO)
        resultado = await despachador.recorrer(generador, cesion)
        if resultado.error_cuadratico is not None:
            otros.append([nombre, resultado.error_cuadratico])
    return otros


def _modelo(resultado, separador):
    """El ajuste escrito con CIFRAS_TEXTO cifras: 'ŷ = a₀ + a₁·x + …',
    'ŷ = b·e^(a·x)' o 'ŷ = b·x^(a)' (con b no representable, la forma que
    se resolvió: 'ln ŷ = b' + a·x')."""
    tipo = resultado.parametros['tipo']
    coeficientes = resultado.coeficientes
    if tipo == interpolacion.AJUSTE_LINEAL or tipo == interpolacion.AJUSTE_POLINOMIAL:
        return 'ŷ = ' + _polinomio(coeficientes, 'x', separador)
    variable = 'x' if tipo == interpolacion.AJUSTE_EXPONENCIAL else 'ln x'
    if resultado.b is None:
        return 'ln ŷ = ' + _polinomio(coeficientes, variable, separador)
    a = _corto(coeficientes[1], separador)
    if tipo == interpolacion.AJUSTE_EXPONENCIAL:
        return 'ŷ = ' + _corto(resultado.b, separador) + '·e^(' + a + '·x)'
    return 'ŷ = ' + _corto(resultado.b, separador) + '·x^(' + a + ')'


def _valor_del_ajuste(resultado, x):
    """ŷ(x) del ajuste, o None si no es representable."""
    return interpolacion.evaluar_ajuste(resultado.parametros['tipo'], resultado.coeficientes, x)


def _biseccion(resultado, umbral, a, b):
    """El cruce entre a (ŷ < umbral) y b (ŷ ≥ umbral), con bisección (Unidad
    1) hasta que el punto medio sea a o b: el menor double de [a, b] con
    ŷ ≥ umbral, a 1 ulp. Un ŷ no representable cuenta como que llega."""
    while True:
        # Con las mitades por separado, a + b no desborda.
        medio = a / 2.0 + b / 2.0
        if medio <= a or medio >= b:
            return b
        valor = _valor_del_ajuste(resultado, medio)
        if valor is None or valor >= umbral:
            b = medio
        else:
            a = medio


def _primer_cruce(resultado, umbral, desde, hasta):
    """Dónde llega el ajuste al umbral por primera vez en (desde, hasta],
    con ŷ(desde) < umbral: un barrido de TRAMOS_DEL_BARRIDO tramos y
    bisección en el primero donde ŷ llega. Devuelve [x del cruce, None],
    [None, None] si no llega, o [None, t] si ŷ(t) no es representable (no
    se puede decidir). Un polinomio que pase el umbral y vuelva entre dos
    muestras del barrido no se ve: el cruce que se busca es el de la
    tendencia."""
    if not hasta > desde:
        return [None, None]
    ts = _muestras(desde, hasta, TRAMOS_DEL_BARRIDO)
    for i in range(1, len(ts)):
        valor = _valor_del_ajuste(resultado, ts[i])
        if valor is None:
            return [None, ts[i]]
        if valor >= umbral:
            return [_biseccion(resultado, umbral, ts[i - 1], ts[i]), None]
    return [None, None]


def _baja(resultado, x):
    """True si el ajuste baja en x (pendiente negativa). En los polinomios,
    p'(x) con Horner; en la exponencial y la potencial (x > 0), el signo de
    la pendiente es el de a (b = e^(b') es positivo)."""
    tipo = resultado.parametros['tipo']
    coeficientes = resultado.coeficientes
    if tipo == interpolacion.AJUSTE_LINEAL or tipo == interpolacion.AJUSTE_POLINOMIAL:
        pendiente = 0.0
        for k in range(len(coeficientes) - 1, 0, -1):
            pendiente = pendiente * x + k * coeficientes[k]
        return pendiente < 0.0
    return coeficientes[1] < 0.0


def _veces(factor, separador):
    """Un cociente para el texto ("3,8", "73", "1234"): 2 cifras
    significativas, o las de su parte entera si tiene más, para que no
    quede en notación científica."""
    cifras = 2
    limite = 100.0
    while factor >= limite and cifras < 17:
        limite = limite * 10.0
        cifras = cifras + 1
    return numeros.con_separador(numeros.texto_g(factor, cifras), separador)


def _referencia(otros):
    """El ajuste con que se compara el elegido: [nombre, E] del primero de
    otros (están de menos a más parámetros) cuyo E no pasa
    MARGEN_DE_LA_REFERENCIA veces el menor; None si no hay otros."""
    menor = None
    for _, otro in otros:
        if menor is None or otro < menor:
            menor = otro
    for nombre, otro in otros:
        if otro <= MARGEN_DE_LA_REFERENCIA * menor:
            return [nombre, otro]
    return None


def _reserva(corrida, v):
    """La reserva de la decisión cuando otro ajuste sigue mucho mejor a los
    datos (el E de este pasa FACTOR_DE_RESERVA veces el de la referencia);
    '' si no."""
    error = corrida.resultado.error_cuadratico
    mejor = _referencia(corrida.leido['otros'])
    if mejor is None or error <= FACTOR_DE_RESERVA * mejor[1]:
        return ''
    if mejor[1] == 0.0:
        comparacion = (mejor[0] + ' pasa exactamente por los datos (E = 0) y este ajuste no (E = '
                       + _corto(error, v.separador) + ')')
    else:
        # "el de la recta", pero "el del polinomio" (de + el = del).
        de = 'del ' + mejor[0][3:] if mejor[0].startswith('el ') else 'de ' + mejor[0]
        comparacion = ('su E es unas ' + _veces(error / mejor[1], v.separador) + ' veces el ' + de + ' ('
                       + _corto(error, v.separador) + ' contra ' + _corto(mejor[1], v.separador) + ')')
    return (' Ojo: ' + comparacion + '. Este ajuste sigue mal a los datos: conviene decidir con '
            + mejor[0] + '.')


def _no_se_decide(corrida, v, modelo, motivo):
    """Destacado E, en aviso, y la decisión neutra: por qué no se decide."""
    v.destacar('Error cuadrático E', corrida.resultado.error_cuadratico, '', modelo + '.', vista.AVISO)
    v.decision = motivo


def _ya_pasa(corrida, v, modelo, umbral, reserva):
    """La decisión cuando el tráfico ya pasa el umbral en el último dato (el
    medido o el ajuste). Si el ajuste sube, la ampliación ya hace falta; si
    baja, un pronóstico que baja no pide ampliación y no se decide. Devuelve
    el cruce para el gráfico ([x, ŷ], si el ajuste llegó al umbral dentro
    de los datos) o None."""
    resultado = corrida.resultado
    xs = corrida.leido['xs']
    ultimo = max(xs)
    plazo = corrida.leido['plazo']
    # El umbral con su unidad, como en el campo "Umbral (Mbps)".
    texto_umbral = _corto(umbral, v.separador) + ' Mbps'
    ahora = ('en el último dato, x = ' + v.numero(ultimo) + ', el medido es '
             + v.numero(_medido_en(xs, corrida.leido['ys'], ultimo)) + ' y el ajuste da ŷ ≈ '
             + _corto(_valor_del_ajuste(resultado, ultimo), v.separador))
    if _baja(resultado, ultimo):
        _no_se_decide(corrida, v, modelo, 'Con ' + modelo + ', el tráfico ya pasa ' + texto_umbral + ' (' + ahora
                      + '), pero el ajuste baja: un pronóstico que baja no pide una ampliación. Se decide con los '
                      'próximos datos.' + reserva)
        return None
    # Dónde llegó el ajuste al umbral, si fue dentro de los datos.
    primero = min(xs)
    cruce = None
    if _valor_del_ajuste(resultado, primero) < umbral:
        cruce = _primer_cruce(resultado, umbral, primero, ultimo)[0]
    texto = 'Con ' + modelo + ', el tráfico ya pasa ' + texto_umbral + ' (' + ahora + ')'
    if cruce is not None:
        texto += (', y el ajuste llega a ' + texto_umbral + ' en x ≈ ' + _corto(cruce, v.separador) + ' (el pedido '
                  'vencía en x ≈ ' + _corto(cruce - plazo, v.separador) + ')')
    v.decision = (texto + ': la ampliación ya hace falta. Pedida ahora, con un plazo de entrega de '
                  + v.numero(plazo) + ' meses, llega en x = ' + v.numero(ultimo + plazo) + '.' + reserva)
    error = 'E = ' + _corto(resultado.error_cuadratico, v.separador)
    if cruce is None:
        v.destacar('Error cuadrático E', resultado.error_cuadratico, '', modelo + '.', vista.AVISO)
        return None
    v.destacar('x donde el ajuste llega a ' + texto_umbral, cruce, '', modelo + '; ' + error + '.', vista.AVISO)
    return [cruce, _valor_del_ajuste(resultado, cruce)]


def _destacar_ajuste(corrida, v, modelo):
    """Destacado y decisión: si hay que pedir la ampliación y cuándo.
    Devuelve el cruce del ajuste con el umbral ([x, ŷ], para el gráfico) o
    None.

    El cruce se busca sobre la curva ajustada, no en la lista de
    pronósticos: la decisión no depende de qué x se escriban. Una
    ampliación pedida con el último dato llega en último + plazo, así que se
    pide ya si el ajuste llega al umbral antes; si no, la lista solo alarga
    el horizonte en que se busca cuándo pedirla. Antes de decidir: que los
    datos sean los del escenario (el tráfico medido y el umbral, positivos;
    el plazo negativo ya es un error del formulario), que los pronósticos
    sean representables y que
    el ajuste sea representable donde se busca. Si no, el cálculo se muestra
    igual, pero la decisión dice por qué no decide, y nunca en verde."""
    resultado = corrida.resultado
    leido = corrida.leido
    umbral = leido['umbral']
    plazo = leido['plazo']
    xs = leido['xs']
    # El umbral con su unidad, como en el campo "Umbral (Mbps)".
    texto_umbral = _corto(umbral, v.separador) + ' Mbps'
    # El tráfico medido que no es positivo, con su fila (la exponencial y la
    # potencial ya lo rechazan al validar, porque toman ln y).
    datos_imposibles = _no_positivos(leido['ys'])
    if len(datos_imposibles) > 0:
        verbo = ' no lo es' if len(datos_imposibles) == 1 else ' no lo son'
        _no_se_decide(corrida, v, modelo, 'No se decide: el tráfico medido tiene que ser positivo, pero en la '
                      'columna y, ' + _filas_en_texto(datos_imposibles, v) + verbo + '. Con esos datos, el '
                      'ajuste no describe el tráfico del enlace: revisalos.')
        return None
    if umbral <= 0.0:
        _no_se_decide(corrida, v, modelo, 'No se decide: el umbral tiene que ser un tráfico positivo, y es '
                      + texto_umbral + '. Escribí un umbral mayor que 0.')
        return None
    motivo = resultado.motivo_corte
    if motivo is not None and motivo.codigo == r.DESBORDAMIENTO:
        # Un pronóstico no representable: la lista quedó a medias.
        donde = ''
        resto = ''
        if motivo.datos.get('etapa') == interpolacion.ETAPA_PRONOSTICO:
            fila = motivo.datos['fila']
            donde = ' en x = ' + v.numero(leido['puntos'][fila - 1])
            if fila < len(leido['puntos']):
                resto = ', y los que siguen en la lista no se calcularon'
        _no_se_decide(corrida, v, modelo, 'No se puede decidir: con ' + modelo + ', el pronóstico' + donde + ' no '
                      'se puede representar en doble precisión (desborda)' + resto + '. Sacá ese x de la lista o '
                      'usá x más cerca de los datos.')
        return None
    reserva = _reserva(corrida, v)
    ultimo = max(xs)
    # El ajuste o el dato medido ya pasan el umbral en el último dato.
    if _valor_del_ajuste(resultado, ultimo) >= umbral or _medido_en(xs, leido['ys'], ultimo) >= umbral:
        return _ya_pasa(corrida, v, modelo, umbral, reserva)
    # Primero, hasta donde llegaría una ampliación pedida hoy; si no llega,
    # hasta el mayor x pronosticado (si es más lejos).
    hasta_el_pedido = ultimo + plazo
    cruce, malo = _primer_cruce(resultado, umbral, ultimo, hasta_el_pedido)
    horizonte = hasta_el_pedido
    if cruce is None and malo is None and len(leido['puntos']) > 0 and max(leido['puntos']) > horizonte:
        horizonte = max(leido['puntos'])
        cruce, malo = _primer_cruce(resultado, umbral, hasta_el_pedido, horizonte)
    if malo is not None:
        _no_se_decide(corrida, v, modelo, 'No se puede decidir: con ' + modelo + ', ŷ no se puede representar en '
                      'doble precisión en x = ' + v.numero(malo) + ', antes de llegar a ' + texto_umbral + '. Usá x '
                      'más cerca de los datos o un plazo de entrega más corto.')
        return None
    estado = vista.OK
    if _tiene(resultado.advertencias, r.POCAS_CIFRAS) or len(resultado.no_calculable) > 0 or reserva != '':
        estado = vista.AVISO
    texto_plazo = v.numero(plazo)
    texto_horizonte = v.numero(horizonte)
    if cruce is None:
        if horizonte == hasta_el_pedido:
            cual = ' (el último dato más el plazo de entrega: cuando llegaría una ampliación pedida hoy)'
        else:
            cual = ' (el mayor x pronosticado)'
        v.destacar('Error cuadrático E', resultado.error_cuadratico, '',
                   modelo + '. Queda por debajo de ' + texto_umbral + ' desde el último dato hasta x = '
                   + texto_horizonte + '.', estado)
        texto = 'Con ' + modelo + ', el ajuste '
        if _baja(resultado, ultimo):
            texto += 'baja y '
        texto += ('queda por debajo de ' + texto_umbral + ' desde el último dato hasta x = ' + texto_horizonte
                  + cual)
        if reserva == '':
            v.decision = (texto + ': por ahora no hace falta pedir la ampliación. El pronóstico se revisa con cada '
                          'dato nuevo.')
        else:
            v.decision = texto + ': con este ajuste no haría falta pedir la ampliación.' + reserva
        return None
    # El ajuste llega al umbral en x = cruce, después del último dato: el
    # pedido va un plazo de entrega antes.
    pedido = cruce - plazo
    texto_cruce = _corto(cruce, v.separador)
    cuenta = ' (' + texto_cruce + ' − ' + texto_plazo + ')'
    texto = ('Con ' + modelo + ', el ajuste llega a ' + texto_umbral + ' en x ≈ ' + texto_cruce + ': con un plazo '
             'de entrega de ' + texto_plazo + ' meses, ')
    if pedido < ultimo:
        texto += ('la ampliación se tendría que haber pedido en x ≈ ' + _corto(pedido, v.separador) + cuenta
                  + ', antes del último dato (x = ' + v.numero(ultimo) + '). Ya es tarde: pedida ahora, llega en '
                  'x = ' + v.numero(hasta_el_pedido) + ', y el ajuste pasa ' + texto_umbral + ' desde x ≈ '
                  + texto_cruce + '.')
        estado = vista.AVISO
    elif pedido == ultimo:
        texto += ('la ampliación se pide en x = ' + v.numero(pedido) + cuenta + ', que es el último dato: hay que '
                  'pedirla ya.')
    else:
        texto += 'la ampliación se pide a más tardar en x ≈ ' + _corto(pedido, v.separador) + cuenta + '.'
    texto += (' Es una extrapolación (los datos van de x = ' + v.numero(min(xs)) + ' a ' + v.numero(ultimo)
              + '): se revisa con cada dato nuevo.')
    error = 'E = ' + _corto(resultado.error_cuadratico, v.separador)
    v.destacar('x donde el ajuste llega a ' + texto_umbral, cruce, '', modelo + '; ' + error + '.', estado)
    v.decision = texto + reserva
    return [cruce, _valor_del_ajuste(resultado, cruce)]


def _tabla_ajuste(resultado):
    """La tabla de la página: la de sumas (una fila por dato y la de Σ) con
    ŷᵢ, eᵢ y eᵢ² de la de residuos al costado; E queda en la fila Σ."""
    residuos = _tabla_secundaria(resultado, 'Residuos')
    if residuos is None:
        return resultado.columnas, resultado.filas
    columnas = list(resultado.columnas) + residuos.columnas[3:]
    filas = []
    for i in range(len(resultado.filas)):
        extra = residuos.filas[i][3:] if i < len(residuos.filas) else [None, None, None]
        filas.append(list(resultado.filas[i]) + list(extra))
    return columnas, filas


def _linealizado(resultado):
    """True en la exponencial y la potencial, que se resuelven con la recta
    de ln y."""
    tipo = resultado.parametros['tipo']
    return tipo == interpolacion.AJUSTE_EXPONENCIAL or tipo == interpolacion.AJUSTE_POTENCIAL


def _ecuaciones_normales(resultado, v):
    """'Ecuaciones normales: 10·a₀ + 55·a₁ = 5152; … Solución: a₀ = …, a₁ = ….'"""
    sistema = _tabla_secundaria(resultado, 'Ecuaciones normales')
    incognitas = sistema.columnas[1:len(sistema.columnas) - 1]
    ecuaciones = []
    for fila in sistema.filas:
        texto = ''
        for k in range(len(incognitas)):
            texto += _con_signo(v.numero(fila[1 + k]), k == 0) + '·' + incognitas[k]
        ecuaciones.append(texto + ' = ' + v.numero(fila[len(fila) - 1]))
    solucion = []
    for k in range(len(incognitas)):
        solucion.append(incognitas[k] + ' = ' + v.numero(resultado.coeficientes[k]))
    texto = 'Ecuaciones normales: ' + '; '.join(ecuaciones) + '. Solución: ' + ', '.join(solucion)
    if _linealizado(resultado):
        # La recta de los linealizados da a y b' = ln b; luego b = e^(b')
        # (U5, pp. 28 y 30).
        texto += " (b' = ln b = a₀, a = a₁)"
        if resultado.b is not None:
            texto += "; b = e^(b') = " + v.numero(resultado.b)
    return texto + '.'


def _presentar_ajuste(corrida, v):
    """Tabla de sumas y residuos, destacado y animación: el residuo de cada
    dato y, al final, el sistema normal, E y el cruce del umbral."""
    resultado = corrida.resultado
    columnas, filas = _tabla_ajuste(resultado)
    v.tabla(columnas, filas)
    if resultado.error_cuadratico is None:
        return
    modelo = _modelo(resultado, v.separador)
    cruce = _destacar_ajuste(corrida, v, modelo)
    xs = corrida.leido['xs']
    ys = corrida.leido['ys']
    puntos = corrida.leido['puntos']
    tipo = resultado.parametros['tipo']
    # La curva del ajuste, de la menor a la mayor x (datos, pronósticos y
    # el cruce con el umbral, que puede quedar después del último pronóstico).
    extremos = xs + puntos + ([cruce[0]] if cruce is not None else [])
    ts = _muestras(min(extremos), max(extremos), PUNTOS_DE_LA_CURVA)
    curva = [interpolacion.evaluar_ajuste(tipo, resultado.coeficientes, t) for t in ts]
    lienzo = v.grafico('Datos, ajuste y pronósticos', 'x', 'y')
    for i in range(len(xs)):
        lienzo.agregar_al_fondo(vista.punto('serie-1', xs[i], ys[i]))
    lienzo.nombrar('serie-1', 'datos medidos')
    lienzo.serie(ts, curva, 'serie-2', 'ajuste')
    for x, y in resultado.pronosticos:
        lienzo.agregar_al_fondo(vista.punto('serie-3', x, y))
    if len(resultado.pronosticos) > 0:
        lienzo.nombrar('serie-3', 'pronósticos')
    lienzo.agregar_al_fondo(vista.horizontal('guia', corrida.leido['umbral']))
    lienzo.nombrar('guia', 'umbral')
    lienzo.nombrar(CLASE_DEL_RESIDUO, 'error del dato del paso (residuo)')
    lienzo.nombrar('previo', 'errores de los datos anteriores')
    if cruce is not None:
        lienzo.nombrar('intervalo', 'el ajuste llega al umbral')
    # Un paso por dato (con su residuo) y uno más para la fila Σ; con más de
    # vista.MAX_PASOS filas, las que elige vista.indices_de_pasos.
    residuos = _tabla_secundaria(resultado, 'Residuos').filas
    m = len(xs)
    indices = vista.indices_de_pasos(m + 1)
    acumular = len(indices) <= MAX_RESIDUOS_ACUMULADOS
    anteriores = []
    for i in indices:
        if i == m:
            break
        _, x, y, estimado, residuo, cuadrado = residuos[i]
        formas = list(anteriores) if acumular else []
        formas.append(vista.linea(CLASE_DEL_RESIDUO, [x, x], [y, estimado]))
        formas.append(vista.punto(CLASE_DEL_RESIDUO, x, estimado))
        v.paso('Dato ' + numeros.entero_a_texto(i + 1) + ': x = ' + v.numero(x) + ', y = ' + v.numero(y)
               + '; ŷ = ' + v.numero(estimado) + '; error del dato e = y − ŷ = ' + v.numero(residuo)
               + ' (residuo); e² = ' + v.numero(cuadrado) + '.', i, formas)
        anteriores.append(vista.linea('previo', [x, x], [y, estimado]))
    # El último paso: la fila Σ, con el sistema normal, E y el cruce.
    formas = list(anteriores) if acumular else []
    texto = _ecuaciones_normales(resultado, v) + ' E = Σ eᵢ² = ' + v.numero(resultado.error_cuadratico) + '.'
    if cruce is not None:
        formas.append(vista.vertical('intervalo', cruce[0]))
        formas.append(vista.punto(CLASE_DEL_RESIDUO, cruce[0], cruce[1]))
        texto += (' El ajuste llega a ' + _corto(corrida.leido['umbral'], v.separador) + ' Mbps en x = '
                  + v.numero(cruce[0]) + ' (ŷ = ' + v.numero(cruce[1]) + ').')
    v.paso(texto, m, formas)
    cada_paso = ('Cada paso marca el error de un dato, e = y − ŷ (residuo): la distancia vertical entre el dato y '
                 'el ajuste.')
    if _linealizado(resultado):
        # La recta de ln y minimiza los cuadrados en ln y, no E (U5, p. 27).
        variable = 'x' if tipo == interpolacion.AJUSTE_EXPONENCIAL else 'ln x'
        lienzo.resumen = ('Los datos, el ajuste y los pronósticos. El ajuste sale de la recta de mínimos cuadrados '
                          'de ln y contra ' + variable + ', que minimiza Σ (ln yᵢ − ln ŷᵢ)², no E; E = Σ (yᵢ − ŷᵢ)² '
                          'se calcula después, en la escala de y, para comparar ajustes. ' + cada_paso)
    else:
        lienzo.resumen = 'Los datos, la curva que minimiza E = Σ (yᵢ − ŷᵢ)² y los pronósticos. ' + cada_paso


# ---------------------------------------------------------------------------
# La operación
# ---------------------------------------------------------------------------

# Métodos de la unidad: clave del <option> → (calcular, presentar).
METODOS = {
    METODO_LAGRANGE: (_calcular_interpolacion, _presentar_lagrange),
    METODO_NEWTON: (_calcular_interpolacion, _presentar_newton),
    'recta': (_calcular_ajuste, _presentar_ajuste),
    'polinomio': (_calcular_ajuste, _presentar_ajuste),
    'exponencial': (_calcular_ajuste, _presentar_ajuste),
    'potencial': (_calcular_ajuste, _presentar_ajuste),
}


async def calcular_interpolacion(datos_pedido, cesion):
    """Lee el método y corre el elegido."""
    formulario = vista.Formulario(datos_pedido)
    metodo = formulario.opcion('metodo', METODOS)
    resultado, leido = await METODOS[metodo][0](formulario, metodo, cesion)
    return Corrida(formulario, metodo, leido, resultado)


def presentar_interpolacion(corrida, datos_pedido):
    """La respuesta de ui/vista.py: problemas (cada uno con su campo de la
    página), destacado y lo del método."""
    v = vista.Vista(corrida.formulario.separador)
    v.problemas_del_formulario(corrida.formulario)
    if corrida.resultado is not None:
        if corrida.metodo in TIPOS_DE_AJUSTE:
            # Pronosticar es casi siempre extrapolar: el aviso va a la lista,
            # pero no marca el campo de los pronósticos como si fuera un error.
            _problemas_del_resultado(v, corrida.resultado, CAMPOS_AJUSTE, (r.EXTRAPOLACION,))
        else:
            _problemas_del_resultado(v, corrida.resultado, {}, ())
        METODOS[corrida.metodo][1](corrida, v)
    return v.armar()


# ---------------------------------------------------------------------------
# Textos de los problemas de esta unidad
# ---------------------------------------------------------------------------

def _mayuscula(texto):
    """La primera letra en mayúscula, si es una letra ASCII (como el
    catálogo: upper no está en la lista permitida)."""
    if len(texto) > 0 and 'a' <= texto[0] <= 'z':
        return chr(ord(texto[0]) - 32) + texto[1:]
    return texto


def _frase(codigo, explicacion):
    """"Código: explicación." con el nombre completo del código."""
    return _mayuscula(codigo) + ': ' + explicacion + '.'


def _enumerar(partes):
    """"a", "a y b", "a, b y c"."""
    if len(partes) == 1:
        return partes[0]
    return ', '.join(partes[:len(partes) - 1]) + ' y ' + partes[len(partes) - 1]


def _con_resto(partes, cantidad):
    """Las partes listadas y las que faltan, contadas: "a, b y 7 más"."""
    if cantidad > len(partes):
        return ', '.join(partes) + ' y ' + numeros.entero_a_texto(cantidad - len(partes)) + ' más'
    return _enumerar(partes)


def _plural(cantidad, singular, plural):
    """"1 valor" o "3 valores"."""
    return numeros.entero_a_texto(cantidad) + ' ' + (singular if cantidad == 1 else plural)


# Sugerencia común cuando las ecuaciones normales pierden cifras.
_SUGERENCIA_CORRER = ('Restale a x un valor cercano a sus datos (por ejemplo, x − 2015 en vez del año, o minutos '
                      'desde el inicio en vez de la hora Unix) o bajá el grado.')


def _texto_x_repetidas(problema, separador):
    """'x repetidas': qué filas tienen la misma x. datos: columna, cantidad
    y pares ([fila, fila], desde 1)."""
    d = problema.datos
    pares = [numeros.entero_a_texto(a) + ' y ' + numeros.entero_a_texto(b) for a, b in d['pares']]
    if d['cantidad'] == 1:
        explicacion = 'en la columna ' + d['columna'] + ', las filas ' + pares[0] + ' tienen la misma x'
    else:
        explicacion = ('en la columna ' + d['columna'] + ' hay ' + numeros.entero_a_texto(d['cantidad'])
                       + ' pares de filas con la misma x (filas ' + _con_resto(pares, d['cantidad']) + ')')
    return catalogo.Mensaje(_frase(r.X_REPETIDAS, explicacion),
                            'Con dos x iguales, el denominador de Lᵢ (xᵢ − xⱼ) y el de la diferencia dividida '
                            '(xᵢ₊ₖ − xᵢ) valen 0. Dejá una sola medición por x.', '')


def _texto_datos_insuficientes(problema, separador):
    """'datos insuficientes' de mínimos cuadrados. datos: causa
    (interpolacion.CAUSA_*), grado, minimo y cantidad o distintas; o, con
    x e y de distinta cantidad (CAUSA_CANTIDADES_DISTINTAS, en los cuatro
    métodos), cantidad_x y cantidad_y."""
    d = problema.datos
    if d['causa'] == CAUSA_CANTIDADES_DISTINTAS:
        explicacion = ('x tiene ' + _plural(d['cantidad_x'], 'valor', 'valores') + ' e y tiene '
                       + _plural(d['cantidad_y'], 'valor', 'valores'))
        return catalogo.Mensaje(_frase(r.DATOS_INSUFICIENTES, explicacion),
                                'Cada x va con la y de su mismo renglón. Completá la lista más corta o borrá lo que '
                                'sobra en la otra: el sitio no adivina qué valor falta ni corre los pares.', '')
    modelo ='una recta' if d['grado'] == 1 else 'un polinomio de grado ' + numeros.entero_a_texto(d['grado'])
    if d['causa'] == interpolacion.CAUSA_POCOS_DATOS:
        explicacion = ('para ajustar ' + modelo + ' hacen falta al menos ' + numeros.entero_a_texto(d['minimo'])
                       + ' datos y hay ' + numeros.entero_a_texto(d['cantidad']))
        sugerencia = ('Con n + 1 datos, el polinomio de grado n pasa por todos: eso es interpolación (Lagrange o '
                      'Newton), no un ajuste. Sumá datos o bajá el grado.')
    else:
        explicacion = ('para ajustar ' + modelo + ' hacen falta al menos ' + numeros.entero_a_texto(d['minimo'])
                       + ' x distintas y hay ' + numeros.entero_a_texto(d['distintas']))
        sugerencia = ('Con menos x distintas, las ecuaciones normales no tienen una única solución. Sumá '
                      'mediciones en otras x o bajá el grado.')
    return catalogo.Mensaje(_frase(r.DATOS_INSUFICIENTES, explicacion), sugerencia, '')


def _texto_logaritmo(problema, separador):
    """'logaritmo de un valor no positivo' (exponencial y potencial). datos:
    cantidad y celdas ([fila, columna]) con nombres, o puntos."""
    d = problema.datos
    if 'celdas' in d:
        partes = ['fila ' + numeros.entero_a_texto(f) + ' (' + d['nombres'][c - 1] + ')' for f, c in d['celdas']]
        explicacion = _plural(d['cantidad'], 'valor', 'valores') + ' ≤ 0, en ' + _con_resto(partes, d['cantidad'])
    else:
        partes = [vista.texto_de_numero(p, separador) for p in d['puntos']]
        explicacion = ('el pronóstico en x = ' + _con_resto(partes, d['cantidad'])
                       + ' pide el logaritmo de un x ≤ 0')
    return catalogo.Mensaje(_frase(r.LOGARITMO_NO_POSITIVO, explicacion),
                            'Los ajustes exponencial y potencial toman ln y (y el potencial, también ln x): '
                            'necesitan valores positivos. Probá con la recta o el polinomio.', '')


def _texto_extrapolacion(problema, separador):
    """'extrapolación': los x pedidos fuera de los datos. datos: puntos (los
    primeros), cantidad, minimo y maximo."""
    d = problema.datos
    partes = [vista.texto_de_numero(p, separador) for p in d['puntos'][:3]]
    explicacion = ('x = ' + _con_resto(partes, d['cantidad']) + (' cae' if d['cantidad'] == 1 else ' caen')
                   + ' fuera de los datos, que van de ' + vista.texto_de_numero(d['minimo'], separador) + ' a '
                   + vista.texto_de_numero(d['maximo'], separador))
    return catalogo.Mensaje(_frase(r.EXTRAPOLACION, explicacion),
                            'Fuera de los datos nada sostiene al polinomio ni al ajuste: tomalo como un pronóstico '
                            'y revisalo cuando llegue el dato real.', '')


def _texto_error(d, separador):
    """' (error relativo de los coeficientes ≈ 3e-07)' o '' si no se sabe."""
    error = d.get('error')
    if error is None or not es_finito(error):
        return ''
    return ' (error relativo de los coeficientes ≈ ' + numeros.con_separador(numeros.texto_g(error, 2), separador) + ')'


def _texto_ninguna_cifra(problema, separador):
    """'no se puede garantizar ninguna cifra' de las ecuaciones normales.
    datos: error, si se pudo medir."""
    explicacion = 'las ecuaciones normales perdieron todas las cifras' + _texto_error(problema.datos, separador)
    return catalogo.Mensaje(_frase(r.NINGUNA_CIFRA, explicacion), _SUGERENCIA_CORRER, '')


def _texto_pocas_cifras(problema, separador):
    """'pocas cifras confiables' de las ecuaciones normales. datos: error."""
    explicacion = ('los coeficientes tienen menos de 6 cifras confiables' + _texto_error(problema.datos, separador))
    return catalogo.Mensaje(_frase(r.POCAS_CIFRAS, explicacion), _SUGERENCIA_CORRER, '')


def _texto_sin_coeficientes(problema, separador):
    """'coeficientes en las unidades originales no representables': el
    polinomio desarrollado de la interpolación (datos: cota) o b = e^(b')
    de un ajuste (sin datos)."""
    d = problema.datos
    if 'cota' in d:
        explicacion = 'el polinomio desarrollado en potencias de x tendría menos de 6 cifras confiables'
        if d['cota'] is not None and es_finito(d['cota']):
            explicacion += (' (cota del error relativo ≈ '
                            + numeros.con_separador(numeros.texto_g(d['cota'], 2), separador) + ')')
        sugerencia = ('El valor estimado no cambia: sale de la tabla, sin desarrollar. Para ver los coeficientes, '
                      'restale a x un valor cercano a los datos.')
    else:
        explicacion = "b = e^(b') no se puede representar en doble precisión"
        sugerencia = ("Los pronósticos sí se calculan, con e^(b' + a·x) en la exponencial y e^(b' + a·ln x) en la "
                      'potencial. Restale a x un valor cercano a los datos.')
    return catalogo.Mensaje(_frase(r.SIN_COEFICIENTES_ORIGINALES, explicacion), sugerencia, '')


catalogo.registrar({
    (r.ERROR_VALIDACION, r.X_REPETIDAS, ''): _texto_x_repetidas,
    (r.ERROR_VALIDACION, r.DATOS_INSUFICIENTES, 'mínimos cuadrados'): _texto_datos_insuficientes,
    (r.ERROR_VALIDACION, r.LOGARITMO_NO_POSITIVO, ''): _texto_logaritmo,
    (r.ADVERTENCIA, r.EXTRAPOLACION, ''): _texto_extrapolacion,
    (r.MOTIVO_CORTE, r.NINGUNA_CIFRA, 'ecuaciones normales'): _texto_ninguna_cifra,
    (r.ADVERTENCIA, r.POCAS_CIFRAS, 'ecuaciones normales'): _texto_pocas_cifras,
    (r.NO_CALCULABLE, r.SIN_COEFICIENTES_ORIGINALES, ''): _texto_sin_coeficientes,
})


def _texto_desbordamiento(problema, separador):
    """'desbordamiento o resultado no numérico' de esta unidad. datos: etapa
    (interpolacion.ETAPA_*) y fila (desde 1; 0 si no corresponde)."""
    d = problema.datos
    donde = d['etapa'] if d['fila'] == 0 else d['etapa'] + ', fila ' + numeros.entero_a_texto(d['fila'])
    return catalogo.Mensaje(_frase(r.DESBORDAMIENTO, 'un cálculo intermedio dio un valor no finito (' + donde + ')'),
                            'Los valores no entran en la doble precisión. Probá con los datos en otra escala (por '
                            'ejemplo, en miles) o con x corrida cerca de 0.', '')


# El ítem "desbordamiento" de esta unidad falta en resultado.REGISTRO: su
# texto se registra solo cuando el ítem exista; hasta entonces se ve con el
# mensaje genérico.
_DESBORDAMIENTO = (r.MOTIVO_CORTE, r.DESBORDAMIENTO, interpolacion.VARIANTE)
if _DESBORDAMIENTO in [item.clave() for item in r.REGISTRO]:
    catalogo.registrar({_DESBORDAMIENTO: _texto_desbordamiento})

despachador.registrar('interpolacion', calcular_interpolacion, presentar_interpolacion)
