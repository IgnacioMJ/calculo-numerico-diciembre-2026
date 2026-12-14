# interpolacion.py — Interpolación (Lagrange y Newton con diferencias
# divididas) y mínimos cuadrados (recta, polinomio de grado 1 a 3,
# exponencial y potencial) de la Unidad 4.
#
# Qué hace:
#   - lagrange: P(x) = Σ f(xᵢ)·Lᵢ(x), con la tabla de la planilla (cada Lᵢ
#     y cada f(xᵢ)·Lᵢ, más el numerador y el denominador de Lᵢ y el
#     cociente f(xᵢ)/Π(xᵢ − xⱼ) de la hoja Lagrange del TP5);
#   - newton: la tabla triangular de diferencias divididas y el polinomio
#     armado con su primera fila, término por término;
#   - minimos_cuadrados: la tabla de sumas de la diapositiva, el sistema de
#     ecuaciones normales, los coeficientes, los residuos y el error
#     cuadrático E, y los pronósticos en los puntos pedidos;
#   - las validaciones que no dejan calcular con datos inválidos (x
#     repetidas, puntos insuficientes, logaritmo de un valor no positivo,
#     grado fuera de rango) y las advertencias (x muy cercanas,
#     extrapolación, pocas cifras confiables). Cada problema de las
#     entradas lleva el campo del formulario que lo causó (CAMPO_*), para
#     que la página lo marque;
#   - parciales_lagrange y parciales_newton: las curvas que la página
#     anima, un sumando o un término por paso, con las mismas operaciones
#     que la tabla.
#
# Los métodos son generadores, como todos los del motor: entregan (hechos,
# total) por cada fila de la tabla y devuelven un ResultadoInterpolacion con
# return.
#
# Precisión: todo en doble, nada se redondea; las sumas son bucles de
# izquierda a derecha (numeros.sumar). En mínimos cuadrados, el error real
# de los coeficientes se mide contra la solución exacta de las mismas
# ecuaciones normales, calculada con enteros y fracciones (ver
# _error_real_coeficientes): así se detecta cuando la forma de la
# diapositiva, sin cambio de escala, pierde las cifras.
#
# Fuentes: diapositivas "Interpolación 2025 UACO" (Lagrange con su Lₖ,
# Newton y la tabla de diferencias divididas) y "Mínimos Cuadrados 2025"
# (ecuaciones normales, solución del caso lineal, linealización exponencial
# y potencial); planillas "excel diferencias divididas" (hojas Lagrange,
# Ejemplo 1 y Ejemplo 2) y "tp n° 5" (hojas Lagrange y diferencias
# divididas).

from . import datos, inexactas, numeros, polinomios, racionales
from . import resultado as r
from .ieee754 import ErrorDeUso, descomponer, es_finito
from .problemas import Problema

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# Variante de esta unidad en las listas cerradas ("cálculo completo",
# "parámetro fuera de rango" y "desbordamiento o resultado no numérico").
VARIANTE = 'interpolación y ajustes'

# Topes: nodos de Lagrange y de diferencias divididas ≤ 50; con menos
# de 2 nodos no hay nada que interpolar.
MIN_NODOS = 2
MAX_NODOS = 50

# Grado del ajuste polinomial: de 1 a 3 (el TP5 pide 1, 2 y 3).
GRADO_MINIMO = 1
GRADO_MAXIMO = 3

# Tope de datos de un ajuste: el de las filas de una tabla.
MAX_DATOS = datos.MAX_FILAS

# Tipos de ajuste de la diapositiva de mínimos cuadrados.
AJUSTE_LINEAL = 'lineal'
AJUSTE_POLINOMIAL = 'polinomial'
AJUSTE_EXPONENCIAL = 'exponencial'
AJUSTE_POTENCIAL = 'potencial'
AJUSTES = (AJUSTE_LINEAL, AJUSTE_POLINOMIAL, AJUSTE_EXPONENCIAL, AJUSTE_POTENCIAL)

# Parámetros de "parámetro fuera de rango" (datos 'parametro').
PARAM_NODOS = 'nodos'      # cantidad de nodos de la interpolación
PARAM_GRADO = 'grado'      # grado del ajuste polinomial
PARAM_DATOS = 'datos'      # cantidad de datos del ajuste

# Campos del formulario de la página: cada
# problema de las entradas lleva en datos['campo'] el campo que lo causó,
# para que la página lo marque. En la página, los ajustes tienen sus propios
# campos (otro ejemplo): el conector traduce estos nombres.
CAMPO_X = 'x'          # la lista de las x
CAMPO_Y = 'y'          # la lista de las y
CAMPO_XE = 'xe'        # el punto (o los puntos) donde se estima
CAMPO_GRADO = 'grado'  # el grado del ajuste polinomial

# Campo de cada parámetro de "parámetro fuera de rango".
_CAMPO_DEL_PARAMETRO = {PARAM_NODOS: CAMPO_X, PARAM_GRADO: CAMPO_GRADO, PARAM_DATOS: CAMPO_X}

# Causas de "datos insuficientes" en mínimos cuadrados (datos 'causa').
CAUSA_POCOS_DATOS = 'pocos datos'                    # datos: cantidad (m), grado (n), minimo (n + 2)
CAUSA_POCAS_ABSCISAS = 'pocas abscisas distintas'    # datos: distintas, grado (n), minimo (n + 1)

# Dónde se produjo un desbordamiento (datos 'etapa' de "desbordamiento o
# resultado no numérico"), con la fila (desde 1) cuando corresponde.
ETAPA_LAGRANGE = 'Lᵢ(x)'
ETAPA_DIFERENCIAS = 'diferencias divididas'
ETAPA_EVALUACION = 'evaluación del polinomio'
ETAPA_SUMAS = 'sumas'
ETAPA_SISTEMA = 'sistema normal'
ETAPA_RESIDUOS = 'residuos'
ETAPA_PRONOSTICO = 'pronóstico'

# Umbrales del error relativo de los coeficientes de un ajuste: con
# más de 10⁻⁶ quedan menos de 6 cifras confiables y se advierte; con más
# de 0,1 no se puede garantizar ninguna y se corta. Leídos desde texto,
# como toda constante del motor.
UMBRAL_POCAS_CIFRAS = numeros.leer_numero('1e-6', '.').valor
UMBRAL_NINGUNA_CIFRA = numeros.leer_numero('0.1', '.').valor

# 8·u = 2⁻⁵⁰ (u = 2⁻⁵³), exacto: la escala de la cota del desarrollo.
_OCHO_U = racionales.a_double((1, 1 << 50))

# Fuentes de cada fórmula, para el campo fuente_formula del Resultado.
FUENTE_LAGRANGE = ('Diapositiva "Interpolación 2025 UACO": P(x) = Σ f(xₖ)·Lₖ(x), con '
                   'Lₖ(x) = Π (x − xᵢ)/(xₖ − xᵢ), i ≠ k. Planillas "excel diferencias divididas" '
                   '(hoja Lagrange) y "tp n° 5" (hoja Lagrange).')
FUENTE_NEWTON = ('Diapositiva "Interpolación 2025 UACO": Pₙ(x) = a₀ + a₁(x − x₀) + … + '
                 'aₙ(x − x₀)…(x − xₙ₋₁), con los aₖ de la primera fila de la tabla de diferencias '
                 'divididas. Planillas "excel diferencias divididas" (hojas Ejemplo 1 y 2) y '
                 '"tp n° 5" (hoja diferencias divididas).')
FUENTE_LINEAL = ('Diapositiva "Mínimos Cuadrados 2025", caso lineal: ecuaciones normales '
                 'a₀·m + a₁·Σxᵢ = Σyᵢ y a₀·Σxᵢ + a₁·Σxᵢ² = Σxᵢyᵢ, y su solución '
                 'a₀ = (Σxᵢ²·Σyᵢ − Σxᵢyᵢ·Σxᵢ)/D y a₁ = (m·Σxᵢyᵢ − Σxᵢ·Σyᵢ)/D, '
                 'con D = m·Σxᵢ² − (Σxᵢ)².')
FUENTE_POLINOMIAL = ('Diapositiva "Mínimos Cuadrados 2025", caso polinomial: '
                     'Σₖ aₖ·Σᵢ xᵢ^(j+k) = Σᵢ yᵢ·xᵢʲ para j = 0, …, n, con n < m − 1. '
                     'El sistema se resuelve con eliminación gaussiana con pivoteo parcial.')
FUENTE_EXPONENCIAL = ('Diapositiva "Mínimos Cuadrados 2025", caso exponencial: de y = b·e^(a·x), '
                      'ln y = ln b + a·x; se ajusta la recta a los datos (xᵢ; ln yᵢ) con el '
                      "procedimiento del modelo lineal y b = e^(b'), con b' = ln b.")
FUENTE_POTENCIAL = ('Diapositiva "Mínimos Cuadrados 2025", caso potencial: de y = b·x^a, '
                    'ln y = ln b + a·ln x; se ajusta la recta a los datos (ln xᵢ; ln yᵢ) con el '
                    "procedimiento del modelo lineal y b = e^(b'), con b' = ln b.")

# Transformaciones visibles de los ajustes linealizados.
TRANSFORMACION_LN_Y = 'Y = ln y'
TRANSFORMACION_LN_X = 'X = ln x'

# Subíndices y superíndices para armar los rótulos de las columnas.
_SUBINDICES = {'0': '₀', '1': '₁', '2': '₂', '3': '₃', '4': '₄',
               '5': '₅', '6': '₆', '7': '₇', '8': '₈', '9': '₉'}
_SUPERINDICES = ['⁰', '¹', '²', '³', '⁴', '⁵', '⁶']

# Sello del motor fuera del sitio armado (py/ui/sello.py vale lo mismo en el
# repositorio); la página pasa el suyo.
VERSION_DESARROLLO = 'desarrollo'


# ---------------------------------------------------------------------------
# Resultado
# ---------------------------------------------------------------------------

class TablaSecundaria:
    """Una tabla más del resultado, además de la principal (columnas y
    filas del Resultado): los términos del polinomio de Newton, el sistema
    normal o los residuos de un ajuste. nombre: rótulo de la tabla;
    columnas: rótulos; filas: listas de valores (float, int, texto o None
    en una celda vacía)."""

    def __init__(self, nombre, columnas, filas):
        self.nombre = nombre
        self.columnas = columnas
        self.filas = filas


class ResultadoInterpolacion(r.Resultado):
    """Resultado con los campos propios de esta unidad:
      tablas: lista de TablaSecundaria;
      x, valor: el punto pedido y P(x) (interpolación); None si no se
                llegó a calcular;
      coeficientes: los del polinomio en potencias de la variable, c₀ +
                    c₁·t + … (en la interpolación, el polinomio
                    desarrollado; en un ajuste, el que se resolvió: en el
                    exponencial y el potencial, [b', a] de ln y = b' + a·t);
      coeficientes_newton: los aₖ de la primera fila de la tabla (Newton);
      b: e^(b') en los ajustes exponencial y potencial (None si no es
         representable o no corresponde);
      error_cuadratico: E = Σ (yᵢ − ŷᵢ)² en la escala original (ajustes);
      pronosticos: lista de [x, ŷ] de los puntos pedidos (ajustes)."""

    def __init__(self, metodo, fuente_formula, version_motor):
        r.Resultado.__init__(self, metodo, fuente_formula, version_motor)
        self.tablas = []
        self.x = None
        self.valor = None
        self.coeficientes = None
        self.coeficientes_newton = None
        self.b = None
        self.error_cuadratico = None
        self.pronosticos = []


# ---------------------------------------------------------------------------
# Problemas: el motor da los datos; el texto lo arma py/ui/catalogo.py
# ---------------------------------------------------------------------------

def _fuera_de_rango(parametro, causa, extra):
    """"Parámetro fuera de rango" de esta unidad, con el parámetro (PARAM_*),
    su campo del formulario, la causa (datos.CAUSA_ENTERO_ENTRE o
    datos.CAUSA_TOPE, con los mismos datos que en la carga) y sus datos
    extra."""
    datos_problema = {'parametro': parametro, 'campo': _CAMPO_DEL_PARAMETRO[parametro], 'causa': causa}
    for clave, valor in extra.items():
        datos_problema[clave] = valor
    return Problema(r.ERROR_VALIDACION, r.FUERA_DE_RANGO, VARIANTE, datos_problema)


def _desbordamiento(etapa, fila):
    """"Desbordamiento o resultado no numérico" de esta unidad: en qué etapa
    (ETAPA_*) y en qué fila (desde 1; 0 si no corresponde)."""
    return Problema(r.MOTIVO_CORTE, r.DESBORDAMIENTO, VARIANTE, {'etapa': etapa, 'fila': fila})


def _completo():
    """"Cálculo completo": terminación normal de la interpolación y de
    los ajustes, que no iteran."""
    return Problema(r.MOTIVO_CORTE, r.CALCULO_COMPLETO, VARIANTE, {})


def _extrapolacion(puntos, minimo, maximo):
    """Aviso "extrapolación" si algún punto pedido cae fuera de
    [mín xᵢ, máx xᵢ]; si no, None. Datos: 'puntos' (los primeros
    datos.MAX_LISTADAS que caen fuera), 'cantidad', 'minimo', 'maximo' y
    'campo' (el de los puntos pedidos). Las comparaciones son exactas
    (decide un aviso, no un valor)."""
    afuera = []
    cantidad = 0
    for punto in puntos:
        if punto < minimo or punto > maximo:
            cantidad += 1
            if len(afuera) < datos.MAX_LISTADAS:
                afuera.append(punto)
    if cantidad == 0:
        return None
    return Problema(r.ADVERTENCIA, r.EXTRAPOLACION, '',
                    {'puntos': afuera, 'cantidad': cantidad, 'minimo': minimo, 'maximo': maximo,
                     'campo': CAMPO_XE})


def _con_campo(problema, campo):
    """El problema con su campo del formulario en datos['campo'] (para los
    que arma datos.py, que no conoce los campos de la página)."""
    problema.datos['campo'] = campo
    return problema


def _vacias(columna_x, columna_y):
    """Error "celdas vacías o no numéricas" de las dos columnas, o
    None. Se marca el campo de la primera celda vacía (columna 1: x; 2: y)."""
    vacias = datos.celdas_vacias(datos.Tabla(datos.TIPO_XY, [columna_x, columna_y]))
    if vacias is None:
        return None
    return _con_campo(vacias, CAMPO_X if vacias.datos['celdas'][0][1] == 1 else CAMPO_Y)


# ---------------------------------------------------------------------------
# Controles de las entradas
# ---------------------------------------------------------------------------

def _revisar_lista(valores):
    """Las listas de datos son de floats finitos o None (celda vacía): lo
    que da numeros.leer_numero. Otra cosa es un error de programación de
    quien llama (ErrorDeUso), no del usuario."""
    for valor in valores:
        if valor is None:
            continue
        if not isinstance(valor, float) or not es_finito(valor):
            raise ErrorDeUso('los datos tienen que ser floats finitos o None')


def _revisar_punto(punto):
    """Un punto donde evaluar tiene que ser un float finito (ErrorDeUso si no)."""
    if not isinstance(punto, float) or not es_finito(punto):
        raise ErrorDeUso('el punto donde evaluar tiene que ser un float finito')


def _columnas(xs, ys, nombres):
    """Arma las dos columnas (x e y) como datos.Columna, para usar los
    controles de datos.py (celdas vacías y x muy cercanas). Los controles
    no miran el origen; se marca 'medido' solo porque Columna lo exige."""
    columna_x = datos.Columna(nombres[0], '')
    columna_y = datos.Columna(nombres[1], '')
    for i in range(len(xs)):
        columna_x.agregar(xs[i], None, datos.ORIGEN_MEDIDO)
        columna_y.agregar(ys[i], None, datos.ORIGEN_MEDIDO)
    return columna_x, columna_y


def _ordenadas(valores):
    """Pares (valor, índice) ordenados: el índice desempata, así el orden
    no depende de la estabilidad del ordenamiento."""
    pares = []
    for i in range(len(valores)):
        pares.append((valores[i], i))
    return sorted(pares)


def _x_repetidas(xs, nombre):
    """Error "x repetidas" si dos nodos tienen la misma x, comparadas en
    forma exacta (0,0 y −0,0 son la misma abscisa); si
    no, None. Datos: 'columna', 'cantidad', 'pares' (los primeros
    datos.MAX_LISTADAS, [fila, fila] contadas desde 1) y 'campo'."""
    ordenadas = _ordenadas(xs)
    cantidad = 0
    pares = []
    for k in range(1, len(ordenadas)):
        # Vecinos en el orden: dos x iguales quedan juntas.
        if ordenadas[k][0] == ordenadas[k - 1][0]:
            cantidad += 1
            if len(pares) < datos.MAX_LISTADAS:
                pares.append([ordenadas[k - 1][1] + 1, ordenadas[k][1] + 1])
    if cantidad == 0:
        return None
    return Problema(r.ERROR_VALIDACION, r.X_REPETIDAS, '',
                    {'columna': nombre, 'cantidad': cantidad, 'pares': pares, 'campo': CAMPO_X})


def _distintas(valores):
    """Cantidad de valores distintos (comparados en forma exacta)."""
    ordenadas = _ordenadas(valores)
    cantidad = 1 if len(ordenadas) > 0 else 0
    for k in range(1, len(ordenadas)):
        if ordenadas[k][0] != ordenadas[k - 1][0]:
            cantidad += 1
    return cantidad


def _revisar_interpolacion(xs, ys, x, nombres):
    """Controles de Lagrange y de Newton. Devuelve (error, avisos): el
    Problema que impide calcular (o None) y la lista de avisos.

    Orden: celdas vacías, cantidad de nodos (de 2 a 50) y x repetidas.
    Avisos: x muy cercanas y extrapolación."""
    if len(xs) != len(ys):
        raise ErrorDeUso('x e y de distinto largo')
    _revisar_lista(xs)
    _revisar_lista(ys)
    _revisar_punto(x)
    columna_x, columna_y = _columnas(xs, ys, nombres)
    vacias = _vacias(columna_x, columna_y)
    if vacias is not None:
        return vacias, []
    n = len(xs)
    if n < MIN_NODOS or n > MAX_NODOS:
        return _fuera_de_rango(PARAM_NODOS, datos.CAUSA_ENTERO_ENTRE,
                               {'minimo': MIN_NODOS, 'maximo': MAX_NODOS, 'cantidad': n}), []
    repetidas = _x_repetidas(xs, nombres[0])
    if repetidas is not None:
        return repetidas, []
    avisos = []
    cercanas = datos.x_muy_cercanas(columna_x)
    if cercanas is not None:
        avisos.append(_con_campo(cercanas, CAMPO_X))
    afuera = _extrapolacion([x], min(xs), max(xs))
    if afuera is not None:
        avisos.append(afuera)
    return None, avisos


# ---------------------------------------------------------------------------
# Rótulos de las columnas
# ---------------------------------------------------------------------------

def _subindice(n):
    """Texto de un entero no negativo con cifras de subíndice (3 → '₃').
    El número pasa a texto con numeros.py, el único módulo que lo hace."""
    texto = numeros.entero_a_texto(n)
    partes = []
    for cifra in texto:
        partes.append(_SUBINDICES[cifra])
    return ''.join(partes)


def _rotulo_diferencia(k):
    """Rótulo de la columna de orden k de la tabla de diferencias divididas,
    como el orden de la tabla de la diapositiva: la fila i tiene
    f[xᵢ, …, xᵢ₊ₖ] (la primera fila son los coeficientes del polinomio)."""
    if k == 0:
        return 'f[xᵢ]'
    if k == 1:
        return 'f[xᵢ, xᵢ₊₁]'
    if k == 2:
        return 'f[xᵢ, xᵢ₊₁, xᵢ₊₂]'
    return 'f[xᵢ, …, xᵢ₊' + _subindice(k) + ']'


def _potencia_rotulo(variable, p):
    """'xᵢ' para p = 1 y 'xᵢ²', 'xᵢ³', … para p ≥ 2 (p ≤ 6, grado ≤ 3)."""
    if p == 1:
        return variable + 'ᵢ'
    return variable + 'ᵢ' + _SUPERINDICES[p]


# ---------------------------------------------------------------------------
# Lagrange
# ---------------------------------------------------------------------------

# Columnas de la tabla de Lagrange: las de la hoja Lagrange de "excel
# diferencias divididas" (i, xi, fi(x), Li, fi(x) * Li), con el numerador
# y el denominador de Lᵢ a la vista y el cociente f(xᵢ)/Π(xᵢ − xⱼ) de la
# hoja Lagrange del TP5 (sus "Coeficientes a_0 … a_3").
COLUMNAS_LAGRANGE = ['i', 'xᵢ', 'f(xᵢ)', 'Πⱼ≠ᵢ(x − xⱼ)', 'Πⱼ≠ᵢ(xᵢ − xⱼ)', 'f(xᵢ)/Πⱼ≠ᵢ(xᵢ − xⱼ)', 'Lᵢ(x)',
                     'f(xᵢ)·Lᵢ(x)']


def _fila_lagrange(xs, ys, x, i):
    """Una fila de la tabla de Lagrange: (numerador, denominador, cociente,
    Lᵢ, término), con Lᵢ(x) = Π_{j≠i}(x − xⱼ) / Π_{j≠i}(xᵢ − xⱼ).

    Los productos van en el orden de los nodos (j creciente), como las
    celdas de la planilla ((x − x₁)·(x − x₂))/((x₀ − x₁)·(x₀ − x₂)): el
    numerador y el denominador por separado y después el cociente.
    Devuelve None si algo no es finito o el denominador se hizo 0 por
    subdesbordamiento (con x distintas, el valor exacto nunca es 0)."""
    numerador = 1.0
    denominador = 1.0
    for j in range(len(xs)):
        if j != i:
            # 1,0·(x − x₀) es exacto, así que el primer factor no agrega redondeo.
            numerador = numerador * (x - xs[j])
            denominador = denominador * (xs[i] - xs[j])
    # Un producto que desborda (inf) o que subdesborda a 0 en el denominador
    # no da un Lᵢ válido: se corta antes de dividir.
    if not es_finito(numerador) or not es_finito(denominador) or denominador == 0.0:
        return None
    # Lᵢ(x): numerador sobre denominador (hoja Lagrange, columna Li).
    l_i = numerador / denominador
    # f(xᵢ)·Lᵢ(x): el término de la suma (columna fi(x) * Li).
    termino = ys[i] * l_i
    # f(xᵢ)/Π(xᵢ − xⱼ): el coeficiente de Π(x − xⱼ) (hoja Lagrange del TP5).
    cociente = ys[i] / denominador
    if not es_finito(l_i) or not es_finito(termino) or not es_finito(cociente):
        return None
    return (numerador, denominador, cociente, l_i, termino)


def evaluar_lagrange(xs, ys, x):
    """P(x) con la fórmula de Lagrange, con las mismas operaciones que la
    tabla (sirve para dibujar la curva). xs distintas y floats finitos (lo
    controla quien llama). Devuelve None si algo no es finito."""
    terminos = []
    for i in range(len(xs)):
        fila = _fila_lagrange(xs, ys, x, i)
        if fila is None:
            return None
        terminos.append(fila[4])
    valor = numeros.sumar(terminos)
    return valor if es_finito(valor) else None


def parciales_lagrange(xs, ys, t):
    """Los sumandos f(xᵢ)·Lᵢ(t) y las sumas parciales f(x₀)·L₀(t) + … +
    f(xᵢ)·Lᵢ(t), para la animación (un sumando más por paso). Usa las
    mismas operaciones que la tabla y que evaluar_lagrange: la última suma
    parcial en el x pedido es P(x) bit a bit. Devuelve (sumandos,
    parciales), dos listas con un valor por nodo; donde algo no es finito
    queda None (y en las sumas parciales siguientes también)."""
    sumandos = []
    parciales = []
    # La suma arranca en 0,0 y suma de izquierda a derecha (numeros.sumar).
    parcial = 0.0
    for i in range(len(xs)):
        fila = _fila_lagrange(xs, ys, t, i)
        sumando = None if fila is None else fila[4]
        if sumando is None or parcial is None:
            parcial = None
        else:
            parcial = parcial + sumando
            if not es_finito(parcial):
                parcial = None
        sumandos.append(sumando)
        parciales.append(parcial)
    return sumandos, parciales


def _producto_desarrollado(xs, excluido, con_signo):
    """Coeficientes (de menor a mayor grado) de Π_{j≠excluido}(t − xⱼ) si
    con_signo, o de Π_{j≠excluido}(t + |xⱼ|) si no (sus coeficientes son
    las sumas de los valores absolutos de lo que se suma en el primero, y
    sirven para acotar su error). Se multiplica de a un factor: si
    q(t) = Σ qₖ·tᵏ, q(t)·(t − c) tiene coeficientes q_{k−1} − c·qₖ.
    Devuelve None si algo no es finito."""
    q = [1.0]
    for j in range(len(xs)):
        if j == excluido:
            continue
        c = xs[j] if con_signo else -abs(xs[j])
        nuevo = []
        for k in range(len(q) + 1):
            # Coeficiente de tᵏ: q_{k−1} (de t·q) menos c·qₖ (de −c·q).
            anterior = q[k - 1] if k >= 1 else 0.0
            actual = q[k] if k < len(q) else 0.0
            nuevo.append(anterior - c * actual)
        q = nuevo
    for valor in q:
        if not es_finito(valor):
            return None
    return q


def desarrollar(xs, ys):
    """Polinomio interpolante desarrollado en potencias de x, de menor a
    mayor grado: P(x) = Σᵢ [f(xᵢ)/Π(xᵢ − xⱼ)]·Π_{j≠i}(x − xⱼ) (la forma con
    los "coeficientes" de la hoja Lagrange del TP5). Es el mismo polinomio
    para Lagrange y para Newton, así que los dos lo toman de acá.

    Solo se muestra: el valor P(x) sale de la tabla de cada método. Con los
    nodos lejos del origen comparados con su separación (por ejemplo, t en
    segundos Unix), el desarrollo pierde cifras por cancelación. Por eso se
    calcula también una cota de su error:

        |ĉₖ − cₖ| ≤ 8·n·u·Sₖ,   Sₖ = Σᵢ |f(xᵢ)/Π(xᵢ − xⱼ)|·Qᵢₖ,

    con Qᵢ los coeficientes de Π_{j≠i}(t + |xⱼ|). Cada cociente lleva a lo
    sumo n redondeos, cada coeficiente del producto a lo sumo 2(n − 1)
    (acotados por Qᵢₖ), el producto uno y la suma n: en total menos de 4n,
    y el factor 2 cubre el redondeo al calcular Sₖ.

    Lo que importa al mostrarlo es cuánto puede errar el polinomio
    desarrollado al evaluarlo donde están los datos (un coeficiente chico
    sin cifras confiables puede pesar mucho multiplicado por tᵏ). Con
    R = máx|xᵢ|, ese error es a lo sumo Σₖ 8·n·u·Sₖ·Rᵏ.

    Devuelve (coeficientes, cota), con la cota relativa
    Σₖ 8·n·u·Sₖ·Rᵏ / máx|yᵢ| (0 si todos los yᵢ son 0). Si la cota pasa de
    UMBRAL_POCAS_CIFRAS (menos de 6 cifras confiables) o algo no es finito,
    los coeficientes son None (la cota es None si no es finita)."""
    n = len(xs)
    coeficientes = [0.0] * n
    escalas = [0.0] * n
    for i in range(n):
        # Cociente f(xᵢ)/Π(xᵢ − xⱼ), con los productos de la tabla.
        denominador = 1.0
        for j in range(n):
            if j != i:
                denominador = denominador * (xs[i] - xs[j])
        if not es_finito(denominador) or denominador == 0.0:
            return None, None
        cociente = ys[i] / denominador
        q = _producto_desarrollado(xs, i, True)
        q_abs = _producto_desarrollado(xs, i, False)
        if not es_finito(cociente) or q is None or q_abs is None:
            return None, None
        for k in range(n):
            # Se acumula nodo por nodo, en el orden de los datos.
            coeficientes[k] = coeficientes[k] + cociente * q[k]
            escalas[k] = escalas[k] + abs(cociente) * q_abs[k]
    for k in range(n):
        if not es_finito(coeficientes[k]) or not es_finito(escalas[k]):
            return None, None
    # Σₖ Sₖ·Rᵏ con la forma anidada (todos los términos son ≥ 0, así que no
    # hay cancelación) y R = máx|xᵢ|.
    radio = 0.0
    mayor_y = 0.0
    for i in range(n):
        radio = max(radio, abs(xs[i]))
        mayor_y = max(mayor_y, abs(ys[i]))
    descendentes = []
    for k in range(n - 1, -1, -1):
        descendentes.append(escalas[k])
    # u = 2⁻⁵³, exacto: 8·n·u = n·2⁻⁵⁰.
    error_en_valor = polinomios.horner(descendentes, radio) * (n * _OCHO_U)
    if not es_finito(error_en_valor):
        return None, None
    if mayor_y == 0.0:
        # Todos los yᵢ son 0: los cocientes y el desarrollo son 0 exactos.
        cota = 0.0
    else:
        cota = error_en_valor / mayor_y
        if not es_finito(cota):
            return None, None
    if cota > UMBRAL_POCAS_CIFRAS:
        return None, cota
    return coeficientes, cota


def lagrange(xs, ys, x, nombres=('x', 'y'), version_motor=VERSION_DESARROLLO):
    """Polinomio interpolante de Lagrange evaluado en x (diapositiva
    "Interpolación 2025 UACO").

    Parámetros:
      xs, ys: listas de floats (o None en una celda vacía), del mismo largo:
              los nodos y sus valores f(xᵢ), en el orden de los datos;
      x: float, el punto donde se aproxima f;
      nombres: los nombres de las columnas x e y, para los mensajes;
      version_motor: el sello del motor (py/ui/sello.py).

    Entrega (fila, total) por cada nodo y devuelve un
    ResultadoInterpolacion con:
      columnas, filas: la tabla de COLUMNAS_LAGRANGE, una fila por nodo;
      valor: P(x) = Σ f(xᵢ)·Lᵢ(x), sumado de izquierda a derecha;
      coeficientes: el polinomio desarrollado (desarrollar; solo para
        mostrar), con su cota en verificaciones['cota_desarrollo'];
      verificaciones['suma_L']: Σ Lᵢ(x), que vale 1 en aritmética exacta.

    Motivos: "cálculo completo" o "desbordamiento o resultado no numérico".
    Errores de validación: celdas vacías, "parámetro fuera de rango"
    (menos de 2 o más de 50 nodos) y "x repetidas". Avisos: x muy cercanas
    y extrapolación. "Coeficientes en las unidades originales no
    representables" (no_calculable) si el desarrollo no es finito o tendría
    menos de 6 cifras confiables."""
    resultado = ResultadoInterpolacion('Polinomio de Lagrange', FUENTE_LAGRANGE, version_motor)
    resultado.parametros = {'x': x}
    resultado.columnas = COLUMNAS_LAGRANGE
    resultado.x = x
    error, avisos = _revisar_interpolacion(xs, ys, x, nombres)
    if error is not None:
        resultado.error_validacion = error
        return resultado
    resultado.advertencias = avisos
    n = len(xs)
    terminos = []
    suma_l = []
    for i in range(n):
        fila = _fila_lagrange(xs, ys, x, i)
        if fila is None:
            resultado.motivo_corte = _desbordamiento(ETAPA_LAGRANGE, i + 1)
            return resultado
        numerador, denominador, cociente, l_i, termino = fila
        resultado.filas.append([i, xs[i], ys[i], numerador, denominador, cociente, l_i, termino])
        terminos.append(termino)
        suma_l.append(l_i)
        yield i + 1, n
    # P(x): la suma de los términos, de izquierda a derecha (como E2+E3+E4).
    valor = numeros.sumar(terminos)
    if not es_finito(valor):
        resultado.motivo_corte = _desbordamiento(ETAPA_EVALUACION, 0)
        return resultado
    resultado.valor = valor
    resultado.verificaciones['suma_L'] = numeros.sumar(suma_l)
    _poner_desarrollo(resultado, xs, ys)
    resultado.motivo_corte = _completo()
    return resultado


def _poner_desarrollo(resultado, xs, ys):
    """Pone en el resultado el polinomio desarrollado y su cota
    (verificaciones['cota_desarrollo']); si no tiene 6 cifras confiables o
    no es representable, "coeficientes en las unidades originales no
    representables" (no_calculable), con la cota en los datos."""
    coeficientes, cota = desarrollar(xs, ys)
    resultado.coeficientes = coeficientes
    resultado.verificaciones['cota_desarrollo'] = cota
    if coeficientes is None:
        resultado.no_calculable.append(Problema(r.NO_CALCULABLE, r.SIN_COEFICIENTES_ORIGINALES, '',
                                                {'cota': cota}))


# ---------------------------------------------------------------------------
# Newton con diferencias divididas
# ---------------------------------------------------------------------------

# Columnas de la tabla de los términos de Newton: aₖ, el producto
# (x − x₀)…(x − xₖ₋₁), el término y la suma parcial Pₖ(x), que es el
# polinomio de grado k (pasa por los primeros k + 1 nodos).
COLUMNAS_TERMINOS = ['k', 'aₖ', 'Π(x − xⱼ), j < k', 'aₖ·Π(x − xⱼ)', 'Pₖ(x)']


def diferencias_divididas(xs, ys):
    """Tabla de diferencias divididas: d[i][k] = f[xᵢ, …, xᵢ₊ₖ], con
    d[i][0] = f(xᵢ) y

        f[xᵢ, …, xᵢ₊ₖ] = (f[xᵢ₊₁, …, xᵢ₊ₖ] − f[xᵢ, …, xᵢ₊ₖ₋₁]) / (xᵢ₊ₖ − xᵢ),

    como las celdas de la planilla (K3 = (J4 − J3)/(I4 − I3)). Las x tienen
    que ser distintas (lo controla quien llama): la resta de dos doubles
    distintos nunca da 0 (gracias a los subnormales). Devuelve (d, k): la
    tabla y la cantidad de órdenes calculados; si algo no es finito, k es
    el orden donde pasó y la tabla llega hasta el anterior."""
    n = len(xs)
    d = []
    for i in range(n):
        d.append([ys[i]])
    for k in range(1, n):
        for i in range(n - k):
            # Numerador: la diferencia de las dos de orden k − 1 vecinas.
            numerador = d[i + 1][k - 1] - d[i][k - 1]
            # Denominador: la x de abajo menos la de arriba del tramo.
            denominador = xs[i + k] - xs[i]
            # Una resta que desborda daría inf, y un cociente con inf abajo
            # daría 0 en silencio: se corta antes de dividir.
            if not es_finito(numerador) or not es_finito(denominador):
                return d, k
            valor = numerador / denominador
            if not es_finito(valor):
                return d, k
            d[i].append(valor)
    return d, n


def evaluar_newton(nodos, coeficientes, x):
    """P(x) con la forma anidada del polinomio de Newton:
    P = aₙ y, para k = n − 1, …, 0, P = P·(x − xₖ) + aₖ. Sirve para
    dibujar la curva y para completar varios puntos de un hueco con los
    mismos coeficientes. Devuelve None si no es finito."""
    n = len(coeficientes)
    p = coeficientes[n - 1]
    for k in range(n - 2, -1, -1):
        p = p * (x - nodos[k]) + coeficientes[k]
    return p if es_finito(p) else None


def parciales_newton(nodos, coeficientes, t):
    """Los polinomios parciales P₀(t), P₁(t), …, Pₙ(t) de Newton (Pₖ pasa
    por los primeros k + 1 nodos), para la animación (un término más por
    paso). Usa las mismas operaciones que la tabla de los términos: el
    producto acumulado (t − x₀)…(t − xₖ₋₁) y la suma de izquierda a
    derecha, así que en el x pedido da la columna Pₖ(x) bit a bit. Devuelve
    una lista con un valor por coeficiente; desde el primero que no es
    finito, None."""
    parciales = []
    producto = 1.0
    parcial = 0.0
    for k in range(len(coeficientes)):
        if parcial is not None:
            if k > 0:
                # Un factor más: (t − xₖ₋₁).
                producto = producto * (t - nodos[k - 1])
            termino = coeficientes[k] * producto
            parcial = parcial + termino
            if not es_finito(producto) or not es_finito(termino) or not es_finito(parcial):
                parcial = None
        parciales.append(parcial)
    return parciales


def newton(xs, ys, x, nombres=('x', 'y'), version_motor=VERSION_DESARROLLO):
    """Polinomio interpolante de Newton con diferencias divididas, evaluado
    en x (diapositiva "Interpolación 2025 UACO").

    Parámetros: como lagrange.

    Entrega (orden, total) por cada columna de la tabla y por cada término,
    y devuelve un ResultadoInterpolacion con:
      columnas, filas: la tabla de diferencias divididas, con la fila i
        [i, xᵢ, f[xᵢ], f[xᵢ, xᵢ₊₁], …] y None en el triángulo vacío;
      coeficientes_newton: la primera fila (a₀, a₁, …, aₙ);
      tablas[0]: los términos aₖ·(x − x₀)…(x − xₖ₋₁) con la suma parcial;
      valor: P(x) = a₀ + a₁(x − x₀) + …, sumando término por término;
      coeficientes: el polinomio desarrollado, el mismo que en lagrange
        (desarrollar; solo para mostrar).

    Motivos, errores y avisos: como lagrange."""
    resultado = ResultadoInterpolacion('Polinomio de Newton (diferencias divididas)', FUENTE_NEWTON, version_motor)
    resultado.parametros = {'x': x}
    resultado.x = x
    error, avisos = _revisar_interpolacion(xs, ys, x, nombres)
    if error is not None:
        resultado.error_validacion = error
        return resultado
    resultado.advertencias = avisos
    n = len(xs)
    # Columnas: i, xᵢ y una por orden, de 0 a n − 1.
    columnas = ['i', 'xᵢ']
    for k in range(n):
        columnas.append(_rotulo_diferencia(k))
    resultado.columnas = columnas
    total = 2 * n - 1
    d, ordenes = diferencias_divididas(xs, ys)
    # Filas de la tabla: lo calculado y None en el triángulo de abajo.
    for i in range(n):
        fila = [i, xs[i]]
        for k in range(n):
            fila.append(d[i][k] if k < len(d[i]) else None)
        resultado.filas.append(fila)
    if ordenes < n:
        resultado.motivo_corte = _desbordamiento(ETAPA_DIFERENCIAS, 0)
        return resultado
    yield n - 1, total
    # Los coeficientes son la primera fila de la tabla (diapositiva).
    coeficientes = d[0]
    resultado.coeficientes_newton = coeficientes
    # Términos: producto acumulado (x − x₀)…(x − xₖ₋₁) y suma parcial Pₖ(x).
    filas_terminos = []
    producto = 1.0
    parcial = 0.0
    for k in range(n):
        if k > 0:
            # Un factor más: (x − xₖ₋₁).
            producto = producto * (x - xs[k - 1])
        termino = coeficientes[k] * producto
        # Pₖ(x) = Pₖ₋₁(x) + aₖ·Π: la suma de izquierda a derecha.
        parcial = parcial + termino
        if not es_finito(producto) or not es_finito(termino) or not es_finito(parcial):
            resultado.tablas.append(TablaSecundaria('Términos del polinomio de Newton', COLUMNAS_TERMINOS,
                                                    filas_terminos))
            resultado.motivo_corte = _desbordamiento(ETAPA_EVALUACION, k + 1)
            return resultado
        filas_terminos.append([k, coeficientes[k], producto, termino, parcial])
        yield n + k, total
    resultado.tablas.append(TablaSecundaria('Términos del polinomio de Newton', COLUMNAS_TERMINOS, filas_terminos))
    resultado.valor = parcial
    _poner_desarrollo(resultado, xs, ys)
    resultado.motivo_corte = _completo()
    return resultado


# ---------------------------------------------------------------------------
# Mínimos cuadrados
# ---------------------------------------------------------------------------

def _revisar_ajuste(xs, ys, tipo, grado, puntos, nombres):
    """Controles de mínimos cuadrados que no dependen de la transformación.
    Devuelve el Problema que impide calcular, o None.

    Orden: celdas vacías, tope de datos, grado de 1 a 3 (solo en el
    polinomial), m > n + 1 datos (la diapositiva pide n < m − 1)
    y logaritmo de un valor no positivo (exponencial y potencial). Las
    abscisas distintas se cuentan después de transformar (minimos_cuadrados)."""
    if len(xs) != len(ys):
        raise ErrorDeUso('x e y de distinto largo')
    if tipo not in AJUSTES:
        raise ErrorDeUso('tipo de ajuste desconocido')
    if not isinstance(grado, int) or isinstance(grado, bool):
        raise ErrorDeUso('el grado tiene que ser un int')
    _revisar_lista(xs)
    _revisar_lista(ys)
    for punto in puntos:
        _revisar_punto(punto)
    if len(xs) > 0:
        columna_x, columna_y = _columnas(xs, ys, nombres)
        vacias = _vacias(columna_x, columna_y)
        if vacias is not None:
            return vacias
    m = len(xs)
    if m > MAX_DATOS:
        return _fuera_de_rango(PARAM_DATOS, datos.CAUSA_TOPE, {'cantidad': m, 'tope': MAX_DATOS})
    if tipo == AJUSTE_POLINOMIAL and (grado < GRADO_MINIMO or grado > GRADO_MAXIMO):
        return _fuera_de_rango(PARAM_GRADO, datos.CAUSA_ENTERO_ENTRE,
                               {'minimo': GRADO_MINIMO, 'maximo': GRADO_MAXIMO, 'cantidad': grado})
    n = grado if tipo == AJUSTE_POLINOMIAL else 1
    if m <= n + 1:
        return Problema(r.ERROR_VALIDACION, r.DATOS_INSUFICIENTES, 'mínimos cuadrados',
                        {'causa': CAUSA_POCOS_DATOS, 'cantidad': m, 'grado': n, 'minimo': n + 2,
                         'campo': CAMPO_X})
    if tipo == AJUSTE_EXPONENCIAL or tipo == AJUSTE_POTENCIAL:
        logaritmos = _logaritmos_no_positivos(xs, ys, tipo, nombres)
        if logaritmos is not None:
            return logaritmos
    # En el potencial, ŷ = e^(b' + a·ln x) pide x > 0 también en los puntos
    # donde se evalúa (datos: 'cantidad', 'puntos', los primeros listados, y
    # 'campo', el de los puntos pedidos).
    if tipo == AJUSTE_POTENCIAL:
        no_positivos = [punto for punto in puntos if punto <= 0.0]
        if len(no_positivos) > 0:
            return Problema(r.ERROR_VALIDACION, r.LOGARITMO_NO_POSITIVO, '',
                            {'cantidad': len(no_positivos), 'puntos': no_positivos[:datos.MAX_LISTADAS],
                             'campo': CAMPO_XE})
    return None


def _logaritmos_no_positivos(xs, ys, tipo, nombres):
    """Error "logaritmo de un valor no positivo" si alguna y ≤ 0 (o,
    en el potencial, alguna x ≤ 0); si no, None. Datos como "celdas vacías":
    'cantidad', 'celdas' (las primeras datos.MAX_LISTADAS, [fila, columna]
    desde 1, por filas), 'nombres' y 'campo' (el de la primera celda)."""
    cantidad = 0
    celdas = []
    for i in range(len(xs)):
        for columna, valor in [(1, xs[i]), (2, ys[i])]:
            if columna == 1 and tipo != AJUSTE_POTENCIAL:
                continue
            if valor <= 0.0:
                cantidad += 1
                if len(celdas) < datos.MAX_LISTADAS:
                    celdas.append([i + 1, columna])
    if cantidad == 0:
        return None
    return Problema(r.ERROR_VALIDACION, r.LOGARITMO_NO_POSITIVO, '',
                    {'cantidad': cantidad, 'celdas': celdas, 'nombres': [nombres[0], nombres[1]],
                     'campo': CAMPO_X if celdas[0][1] == 1 else CAMPO_Y})


def _gauss_pivoteo_parcial(matriz, vector):
    """Resuelve el sistema normal con eliminación gaussiana con pivoteo
    parcial (el pivote es el de mayor |valor| de la columna, desde la fila
    k; en un empate, el de más arriba). matriz: lista de filas; vector: el
    lado derecho. Devuelve la solución, o None si un pivote da 0 o algo no
    es finito (con abscisas distintas el sistema exacto no es singular: un
    pivote 0 en doble quiere decir que se perdieron todas las cifras)."""
    n = len(vector)
    # Matriz ampliada [A | b], copiada para no tocar la tabla del resultado.
    a = []
    for i in range(n):
        a.append(matriz[i] + [vector[i]])
    for k in range(n):
        # Pivoteo parcial: la fila con el mayor |a_ik|, i ≥ k.
        p = k
        for i in range(k + 1, n):
            if abs(a[i][k]) > abs(a[p][k]):
                p = i
        if a[p][k] == 0.0:
            return None
        if p != k:
            a[k], a[p] = a[p], a[k]
        for i in range(k + 1, n):
            # Multiplicador de la fila i y resta de la fila del pivote.
            factor = a[i][k] / a[k][k]
            for j in range(k, n + 1):
                a[i][j] = a[i][j] - factor * a[k][j]
    # Sustitución hacia atrás, de la última incógnita a la primera.
    solucion = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = a[i][n]
        for j in range(i + 1, n):
            s = s - a[i][j] * solucion[j]
        solucion[i] = s / a[i][i]
    for valor in solucion:
        if not es_finito(valor):
            return None
    return solucion


# ---------------------------------------------------------------------------
# Error real de los coeficientes, con enteros y fracciones
# ---------------------------------------------------------------------------

class _SumaExacta:
    """Suma exacta de términos de la forma mantisa·2^exponente (enteros):
    guarda el total como n·2^e, alineando los exponentes con corrimientos.
    Sirve para las sumas de potencias de doubles sin ningún redondeo, sin
    reducir fracciones en cada paso (sería mucho más lento)."""

    def __init__(self):
        self.n = 0
        self.e = 0
        self.vacia = True

    def agregar(self, mantisa, exponente):
        """Suma mantisa·2^exponente (con mantisa entera con signo)."""
        if mantisa == 0:
            return
        if self.vacia:
            self.n = mantisa
            self.e = exponente
            self.vacia = False
        elif exponente < self.e:
            # El nuevo término tiene un exponente menor: se baja el del total.
            self.n = (self.n << (self.e - exponente)) + mantisa
            self.e = exponente
        else:
            self.n = self.n + (mantisa << (exponente - self.e))

    def fraccion(self):
        """El total como fracción reducida."""
        if self.vacia or self.n == 0:
            return racionales.CERO
        if self.e >= 0:
            return (self.n << self.e, 1)
        return racionales.fraccion(self.n, 1 << (-self.e))


def _mantisa_exponente(x):
    """(m, e) enteros con x = m·2^e exactamente (m con el signo de x)."""
    negativo, significando, exponente, _ = descomponer(x)
    return (-significando if negativo else significando), exponente


def _resolver_exacto(matriz, vector):
    """Resuelve un sistema de fracciones en forma exacta (eliminación
    gaussiana: el pivote es el primero no nulo de la columna). Con abscisas
    distintas (controladas antes) el sistema normal exacto no es singular;
    si lo fuera, es un error de programación (ErrorDeUso)."""
    n = len(vector)
    a = []
    for i in range(n):
        a.append(matriz[i] + [vector[i]])
    for k in range(n):
        p = k
        while p < n and racionales.es_cero(a[p][k]):
            p += 1
        if p == n:
            raise ErrorDeUso('sistema normal exacto singular')
        if p != k:
            a[k], a[p] = a[p], a[k]
        for i in range(k + 1, n):
            factor = racionales.cociente(a[i][k], a[k][k])
            for j in range(k, n + 1):
                a[i][j] = racionales.resta(a[i][j], racionales.producto(factor, a[k][j]))
    solucion = [racionales.CERO] * n
    for i in range(n - 1, -1, -1):
        s = a[i][n]
        for j in range(i + 1, n):
            s = racionales.resta(s, racionales.producto(a[i][j], solucion[j]))
        solucion[i] = racionales.cociente(s, a[i][i])
    return solucion


def _error_real_coeficientes(xs, ys, grado, coeficientes):
    """Error de los coeficientes calculados respecto de la solución exacta
    de las mismas ecuaciones normales, armadas con los mismos datos (xs e
    ys ya transformados), en norma ∞ y relativo a ‖c*‖∞:

        error = máx |ĉⱼ − c*ⱼ| / máx |c*ⱼ|.

    Las sumas Σ xᵢ^p y Σ yᵢ·xᵢʲ se hacen sin redondeo, con enteros (cada
    double es m·2^e, así que xᵢ^p = m^p·2^(p·e)), y el sistema se resuelve
    con fracciones. A diferencia del error estimado desde el residuo
    (FERR), este incluye el redondeo al formar las sumas, que es lo
    que falla sin cambio de escala (por ejemplo, una serie en segundos Unix).

    Devuelve (numerador, denominador) como fracciones: error = num/den
    (con den = 0 solo si la solución exacta es 0)."""
    n = grado + 1
    # Sumas exactas: potencias de 0 a 2n y productos y·x^j de 0 a n.
    potencias = []
    for p in range(2 * n - 1):
        potencias.append(_SumaExacta())
    productos = []
    for j in range(n):
        productos.append(_SumaExacta())
    for i in range(len(xs)):
        mx, ex = _mantisa_exponente(xs[i])
        my, ey = _mantisa_exponente(ys[i])
        # x^0 = 1 en cada dato (también si x = 0: la diapositiva suma m).
        mp = 1
        ep = 0
        for p in range(2 * n - 1):
            potencias[p].agregar(mp, ep)
            if p < n:
                productos[p].agregar(my * mp, ey + ep)
            # Siguiente potencia: una multiplicación entera, sin redondeo.
            mp = mp * mx
            ep = ep + ex
    matriz = []
    vector = []
    for j in range(n):
        fila = []
        for k in range(n):
            fila.append(potencias[j + k].fraccion())
        matriz.append(fila)
        vector.append(productos[j].fraccion())
    exacta = _resolver_exacto(matriz, vector)
    numerador = racionales.CERO
    denominador = racionales.CERO
    for j in range(n):
        diferencia = racionales.absoluto(racionales.resta(racionales.de_double(coeficientes[j]), exacta[j]))
        numerador = racionales.maximo(numerador, diferencia)
        denominador = racionales.maximo(denominador, racionales.absoluto(exacta[j]))
    return numerador, denominador


def _supera(numerador, denominador, umbral):
    """True si numerador/denominador > umbral, comparado en forma exacta y
    sin dividir (con denominador 0, solo un numerador positivo supera)."""
    limite = racionales.producto(racionales.de_double(umbral), denominador)
    return racionales.comparar(numerador, limite) > 0


def _error_para_mostrar(numerador, denominador):
    """El error relativo como double, para mostrar (None si no es finito o
    si la solución exacta es 0 y la calculada no)."""
    if racionales.es_cero(denominador):
        return 0.0 if racionales.es_cero(numerador) else None
    return racionales.a_double(racionales.cociente(numerador, denominador))


# ---------------------------------------------------------------------------
# Evaluación de un ajuste
# ---------------------------------------------------------------------------

def evaluar_ajuste(tipo, coeficientes, x):
    """ŷ(x) del ajuste, siempre con la forma que se resolvió:
      lineal y polinomial: c₀ + c₁·x + … con la forma anidada (Horner);
      exponencial: e^(b' + a·x), con coeficientes [b', a];
      potencial: e^(b' + a·ln x), con coeficientes [b', a] y x > 0.
    Devuelve None si el valor no es finito (o si x ≤ 0 en el potencial)."""
    if tipo == AJUSTE_LINEAL or tipo == AJUSTE_POLINOMIAL:
        # polinomios.horner recibe los coeficientes de mayor a menor grado.
        descendentes = []
        for k in range(len(coeficientes) - 1, -1, -1):
            descendentes.append(coeficientes[k])
        valor = polinomios.horner(descendentes, x)
        return valor if es_finito(valor) else None
    if tipo == AJUSTE_POTENCIAL:
        if x <= 0.0:
            return None
        t = inexactas.logaritmo(x)
    else:
        t = x
    # ln ŷ = b' + a·t, y ŷ = e^(ln ŷ).
    exponente = coeficientes[0] + coeficientes[1] * t
    if not es_finito(exponente):
        return None
    try:
        valor = inexactas.exponencial(exponente)
    except OverflowError:
        return None
    return valor if es_finito(valor) else None


def _rotulos_sumas(tipo, n):
    """Columnas de la tabla de sumas (la de la diapositiva y la que se arma
    a mano): i, los datos, la variable transformada si la hay, las
    potencias de 2 a 2n y los productos por y de 1 a n."""
    if tipo == AJUSTE_EXPONENCIAL:
        columnas = ['i', 'xᵢ', 'yᵢ', 'Yᵢ = ln yᵢ']
        variable, respuesta = 'x', 'Y'
    elif tipo == AJUSTE_POTENCIAL:
        columnas = ['i', 'xᵢ', 'yᵢ', 'Xᵢ = ln xᵢ', 'Yᵢ = ln yᵢ']
        variable, respuesta = 'X', 'Y'
    else:
        columnas = ['i', 'xᵢ', 'yᵢ']
        variable, respuesta = 'x', 'y'
    for p in range(2, 2 * n + 1):
        columnas.append(_potencia_rotulo(variable, p))
    for j in range(1, n + 1):
        columnas.append(_potencia_rotulo(variable, j) + '·' + respuesta + 'ᵢ')
    return columnas, variable, respuesta


def minimos_cuadrados(xs, ys, tipo, grado=1, puntos=(), nombres=('x', 'y'), version_motor=VERSION_DESARROLLO):
    """Ajuste por mínimos cuadrados (diapositiva "Mínimos Cuadrados 2025").

    Parámetros:
      xs, ys: listas de floats (o None en una celda vacía), del mismo largo;
      tipo: AJUSTE_LINEAL, AJUSTE_POLINOMIAL, AJUSTE_EXPONENCIAL o
            AJUSTE_POTENCIAL;
      grado: int de 1 a 3, solo para el polinomial (los demás son rectas);
      puntos: floats donde evaluar el ajuste (los pronósticos);
      nombres, version_motor: como lagrange.

    Cómo calcula:
      - lineal, exponencial y potencial: la solución del caso lineal de la
        diapositiva (a₀ y a₁ con D = m·Σx² − (Σx)²), sobre (xᵢ; yᵢ),
        (xᵢ; ln yᵢ) o (ln xᵢ; ln yᵢ);
      - polinomial: las ecuaciones normales Σₖ aₖ·Σxᵢ^(j+k) = Σyᵢ·xᵢʲ,
        resueltas con eliminación gaussiana con pivoteo parcial;
      - las potencias xᵢ^p se calculan multiplicando (xᵢ^(p−1)·xᵢ), con
        operaciones que redondean correctamente, y las sumas son bucles de
        izquierda a derecha en el orden de los datos;
      - el error real de los coeficientes se mide contra la solución
        exacta (_error_real_coeficientes): con más de 10⁻⁶ se advierte
        "pocas cifras confiables" y con más de 0,1 se corta con "no se
        puede garantizar ninguna cifra";
      - ŷ se evalúa con la forma que se resolvió (evaluar_ajuste), y E se
        informa en la escala original de y (en el exponencial y el
        potencial, el ajuste minimiza el error en ln y, no en y).

    Entrega (hechos, total) por cada fila de las sumas y de los residuos, y
    devuelve un ResultadoInterpolacion con:
      columnas, filas: la tabla de sumas, una fila por dato y la última
        con 'Σ' y las sumas;
      tablas: el sistema normal [Σ xᵢ^(j+k) | Σ yᵢ·xᵢʲ] y los residuos
        (ŷᵢ, eᵢ = yᵢ − ŷᵢ y eᵢ², con la suma E al final);
      coeficientes: [a₀, …, aₙ] ([b', a] en el exponencial y el potencial);
      b: e^(b') en el exponencial y el potencial (None si no es
         representable: "coeficientes en las unidades originales no
         representables");
      error_cuadratico: E;
      pronosticos: [x, ŷ] de cada punto pedido;
      verificaciones: 'error_coeficientes' (el error real, para mostrar) y,
        en los casos lineales, 'determinante' (D).

    Errores de validación: celdas vacías, "parámetro fuera de rango"
    (grado, tope de datos), "datos insuficientes" (m ≤ n + 1 o menos de
    n + 1 abscisas distintas) y "logaritmo de un valor no positivo". Avisos:
    "pocas cifras confiables" y "extrapolación". Motivos: "cálculo
    completo", "no se puede garantizar ninguna cifra" y "desbordamiento o
    resultado no numérico"."""
    nombres_metodo = {AJUSTE_LINEAL: 'Mínimos cuadrados: lineal',
                      AJUSTE_POLINOMIAL: 'Mínimos cuadrados: polinomial',
                      AJUSTE_EXPONENCIAL: 'Mínimos cuadrados: exponencial',
                      AJUSTE_POTENCIAL: 'Mínimos cuadrados: potencial'}
    fuentes = {AJUSTE_LINEAL: FUENTE_LINEAL, AJUSTE_POLINOMIAL: FUENTE_POLINOMIAL,
               AJUSTE_EXPONENCIAL: FUENTE_EXPONENCIAL, AJUSTE_POTENCIAL: FUENTE_POTENCIAL}
    if tipo not in AJUSTES:
        raise ErrorDeUso('tipo de ajuste desconocido')
    resultado = ResultadoInterpolacion(nombres_metodo[tipo], fuentes[tipo], version_motor)
    puntos = list(puntos)
    n = grado if tipo == AJUSTE_POLINOMIAL else 1
    resultado.parametros = {'tipo': tipo, 'grado': n, 'puntos': puntos}
    error = _revisar_ajuste(xs, ys, tipo, grado, puntos, nombres)
    if error is not None:
        resultado.error_validacion = error
        return resultado
    m = len(xs)
    total = 2 * m

    # Variables del sistema: X = x o ln x, Y = y o ln y (linealización).
    if tipo == AJUSTE_POTENCIAL:
        resultado.transformaciones = [TRANSFORMACION_LN_X, TRANSFORMACION_LN_Y]
    elif tipo == AJUSTE_EXPONENCIAL:
        resultado.transformaciones = [TRANSFORMACION_LN_Y]
    columnas, variable, respuesta = _rotulos_sumas(tipo, n)
    resultado.columnas = columnas
    equis = []
    yes = []
    for i in range(m):
        equis.append(inexactas.logaritmo(xs[i]) if tipo == AJUSTE_POTENCIAL else xs[i])
        yes.append(inexactas.logaritmo(ys[i]) if tipo == AJUSTE_EXPONENCIAL or tipo == AJUSTE_POTENCIAL else ys[i])

    # Con menos de n + 1 abscisas distintas el sistema normal es singular.
    # Se cuentan sobre X: en el potencial, dos x muy cercanas pueden
    # dar el mismo ln x en doble.
    distintas = _distintas(equis)
    if distintas < n + 1:
        resultado.error_validacion = Problema(r.ERROR_VALIDACION, r.DATOS_INSUFICIENTES, 'mínimos cuadrados',
                                              {'causa': CAUSA_POCAS_ABSCISAS, 'distintas': distintas,
                                               'grado': n, 'minimo': n + 1, 'campo': CAMPO_X})
        return resultado

    # Tabla de sumas: por cada dato, las potencias X^p (p = 2 … 2n) y los
    # productos X^j·Y (j = 1 … n); las columnas X^0 = 1 y X^1 son m y ΣX.
    columnas_suma = []          # una lista por columna de potencias y productos
    for p in range(2 * n + n - 1):
        columnas_suma.append([])
    for i in range(m):
        fila = [i + 1, xs[i], ys[i]]
        if tipo == AJUSTE_EXPONENCIAL:
            fila.append(yes[i])
        elif tipo == AJUSTE_POTENCIAL:
            fila.append(equis[i])
            fila.append(yes[i])
        # Potencias por multiplicación: X^p = X^(p−1)·X (cada paso redondea
        # correctamente; no se usa **, que no está obligado a hacerlo).
        potencia = equis[i]
        potencias = [1.0, potencia]
        for p in range(2, 2 * n + 1):
            potencia = potencia * equis[i]
            potencias.append(potencia)
        valores = []
        for p in range(2, 2 * n + 1):
            valores.append(potencias[p])
        for j in range(1, n + 1):
            valores.append(potencias[j] * yes[i])
        for c in range(len(valores)):
            if not es_finito(valores[c]):
                resultado.motivo_corte = _desbordamiento(ETAPA_SUMAS, i + 1)
                return resultado
            columnas_suma[c].append(valores[c])
        resultado.filas.append(fila + valores)
        yield i + 1, total

    # Las sumas, de izquierda a derecha en el orden de los datos:
    # ΣX y ΣY del sistema, y las de cada columna de potencias y productos.
    suma_x = numeros.sumar(equis)
    suma_y = numeros.sumar(yes)
    sumas = []
    for c in range(len(columnas_suma)):
        sumas.append(numeros.sumar(columnas_suma[c]))
    # Fila Σ con las mismas columnas que los datos: Σx y Σy de los datos
    # originales y, si se transformaron, ΣX y ΣY.
    fila_sumas = ['Σ', numeros.sumar(xs), numeros.sumar(ys)]
    if tipo == AJUSTE_EXPONENCIAL:
        fila_sumas.append(suma_y)
    elif tipo == AJUSTE_POTENCIAL:
        fila_sumas.append(suma_x)
        fila_sumas.append(suma_y)
    fila_sumas = fila_sumas + sumas
    resultado.filas.append(fila_sumas)
    for c in range(1, len(fila_sumas)):
        if not es_finito(fila_sumas[c]):
            resultado.motivo_corte = _desbordamiento(ETAPA_SUMAS, 0)
            return resultado

    # Sistema normal: Σ X^(j+k) (con X^0 sumado m veces y X^1 = ΣX) y Σ Y·X^j.
    m_double = racionales.a_double(racionales.de_entero(m))
    potencias_suma = [m_double, suma_x]
    for p in range(2, 2 * n + 1):
        potencias_suma.append(sumas[p - 2])
    productos_suma = [suma_y]
    for j in range(1, n + 1):
        productos_suma.append(sumas[2 * n - 1 + j - 1])
    matriz = []
    for j in range(n + 1):
        fila = []
        for k in range(n + 1):
            fila.append(potencias_suma[j + k])
        matriz.append(fila)
    columnas_sistema = ['j']
    for k in range(n + 1):
        columnas_sistema.append('a' + _subindice(k))
    columnas_sistema.append('Σ ' + respuesta + 'ᵢ·' + variable + 'ᵢʲ')
    filas_sistema = []
    for j in range(n + 1):
        filas_sistema.append([j] + matriz[j] + [productos_suma[j]])
    resultado.tablas.append(TablaSecundaria('Ecuaciones normales', columnas_sistema, filas_sistema))

    # Coeficientes: la fórmula del caso lineal o Gauss con pivoteo parcial.
    if n == 1 and tipo != AJUSTE_POLINOMIAL:
        # D = m·ΣX² − (ΣX)², y a₀ y a₁ como en la diapositiva.
        determinante = m_double * potencias_suma[2] - suma_x * suma_x
        resultado.verificaciones['determinante'] = determinante
        # Un D infinito daría a₀ = a₁ = 0 en silencio: se corta.
        if not es_finito(determinante):
            resultado.motivo_corte = _desbordamiento(ETAPA_SISTEMA, 0)
            return resultado
        # Con abscisas distintas D > 0 en forma exacta: D ≤ 0 en doble quiere
        # decir que la resta se comió todas las cifras.
        if not determinante > 0.0:
            resultado.motivo_corte = Problema(r.MOTIVO_CORTE, r.NINGUNA_CIFRA, 'ecuaciones normales', {})
            return resultado
        a0 = (potencias_suma[2] * suma_y - productos_suma[1] * suma_x) / determinante
        a1 = (m_double * productos_suma[1] - suma_x * suma_y) / determinante
        coeficientes = [a0, a1]
        if not es_finito(a0) or not es_finito(a1):
            resultado.motivo_corte = _desbordamiento(ETAPA_SISTEMA, 0)
            return resultado
    else:
        coeficientes = _gauss_pivoteo_parcial(matriz, productos_suma)
        if coeficientes is None:
            resultado.motivo_corte = Problema(r.MOTIVO_CORTE, r.NINGUNA_CIFRA, 'ecuaciones normales', {})
            return resultado

    # Error real de los coeficientes contra la solución exacta.
    numerador, denominador = _error_real_coeficientes(equis, yes, n, coeficientes)
    resultado.verificaciones['error_coeficientes'] = _error_para_mostrar(numerador, denominador)
    if _supera(numerador, denominador, UMBRAL_NINGUNA_CIFRA):
        resultado.motivo_corte = Problema(r.MOTIVO_CORTE, r.NINGUNA_CIFRA, 'ecuaciones normales',
                                          {'error': resultado.verificaciones['error_coeficientes']})
        return resultado
    if _supera(numerador, denominador, UMBRAL_POCAS_CIFRAS):
        resultado.advertencias.append(Problema(r.ADVERTENCIA, r.POCAS_CIFRAS, 'ecuaciones normales',
                                               {'error': resultado.verificaciones['error_coeficientes']}))
    resultado.coeficientes = coeficientes

    # b = e^(b') solo como referencia: para evaluar se usa e^(b' + a·t).
    if tipo == AJUSTE_EXPONENCIAL or tipo == AJUSTE_POTENCIAL:
        try:
            b = inexactas.exponencial(coeficientes[0])
        except OverflowError:
            b = None
        if b is None or not es_finito(b) or b == 0.0:
            resultado.no_calculable.append(Problema(r.NO_CALCULABLE, r.SIN_COEFICIENTES_ORIGINALES, '', {}))
        else:
            resultado.b = b

    # Residuos en la escala original: ŷᵢ, eᵢ = yᵢ − ŷᵢ y eᵢ².
    filas_residuos = []
    cuadrados = []
    columnas_residuos = ['i', 'xᵢ', 'yᵢ', 'ŷᵢ', 'eᵢ = yᵢ − ŷᵢ', 'eᵢ²']
    for i in range(m):
        estimado = evaluar_ajuste(tipo, coeficientes, xs[i])
        if estimado is None:
            resultado.tablas.append(TablaSecundaria('Residuos', columnas_residuos, filas_residuos))
            resultado.motivo_corte = _desbordamiento(ETAPA_RESIDUOS, i + 1)
            return resultado
        residuo = ys[i] - estimado
        cuadrado = residuo * residuo
        if not es_finito(residuo) or not es_finito(cuadrado):
            resultado.tablas.append(TablaSecundaria('Residuos', columnas_residuos, filas_residuos))
            resultado.motivo_corte = _desbordamiento(ETAPA_RESIDUOS, i + 1)
            return resultado
        filas_residuos.append([i + 1, xs[i], ys[i], estimado, residuo, cuadrado])
        cuadrados.append(cuadrado)
        yield m + i + 1, total
    # E = Σ eᵢ², de izquierda a derecha.
    error_cuadratico = numeros.sumar(cuadrados)
    filas_residuos.append(['Σ', None, None, None, None, error_cuadratico])
    resultado.tablas.append(TablaSecundaria('Residuos', columnas_residuos, filas_residuos))
    if not es_finito(error_cuadratico):
        resultado.motivo_corte = _desbordamiento(ETAPA_RESIDUOS, 0)
        return resultado
    resultado.error_cuadratico = error_cuadratico

    # Pronósticos: el ajuste en cada punto pedido, con aviso si se extrapola.
    for k in range(len(puntos)):
        estimado = evaluar_ajuste(tipo, coeficientes, puntos[k])
        if estimado is None:
            # Los puntos ≤ 0 del potencial ya se rechazaron al validar: acá
            # solo queda un valor que no es finito.
            resultado.motivo_corte = _desbordamiento(ETAPA_PRONOSTICO, k + 1)
            return resultado
        resultado.pronosticos.append([puntos[k], estimado])
    afuera = _extrapolacion(puntos, min(xs), max(xs))
    if afuera is not None:
        resultado.advertencias.append(afuera)
    resultado.motivo_corte = _completo()
    return resultado
