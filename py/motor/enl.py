# enl.py — Métodos de la Unidad 2 del material (ecuaciones no lineales):
# regula falsi, punto fijo, Newton-Raphson y secante. La bisección está en
# motor/biseccion.py y no se repite acá.
#
# Qué hace: cada método resuelve f(x) = 0 (o x = g(x), en punto fijo) y es
# un generador: cada yield es un paso (hechos, total) para que el despachador
# ceda el control (ui/despachador.py), y el return es el Resultado
# (motor/resultado.py) con la tabla de iteraciones completa, con las columnas
# de las planillas del usuario, el motivo de corte de la lista cerrada
# y, si no se pudo calcular, el error de validación que dice por qué.
#
# Fórmulas (diapositivas "ENL 2025 - UNPA" y "Punto Fijo y Convergencia
# Métodos ENL"; se escriben en el mismo orden que la diapositiva, que es el
# de las planillas "Regula Falsi" y "EJERCICIO N°5" de 10_09):
#   - regula falsi:   x = b − f(b)·(b − a)/(f(b) − f(a)); si f(a)·f(x) < 0,
#                     b = x; si no, a = x (se comparan signos, abajo);
#   - punto fijo:     x = g(x₀); después x₀ = x;
#   - Newton-Raphson: x = x₀ − f(x₀)/f'(x₀); después x₀ = x;
#   - secante:        x = x₁ − f(x₁)·(x₁ − x₀)/(f(x₁) − f(x₀)); después
#                     x₀ = x₁ y x₁ = x.
#
# Reglas comunes (orden de los controles en cada iteración):
#   - el criterio de corte es el de las planillas: |xₙ − xₙ₋₁| comparado con
#     el EMA con "<" o con "≤" (la hoja "Práctica 28-04" corta con ≤). La
#     primera diferencia es la de la iteración 2, en todos los métodos, como
#     en las planillas: en la iteración 1 la columna Error queda vacía;
#   - antes de iterar se revisa el punto de partida (los extremos en regula
#     falsi, x₀ en Newton, x₀ y x₁ en la secante): f tiene que estar definida
#     y dar un número finito ("fuera del dominio" o "desbordamiento o
#     resultado no numérico" si no); si f vale 0 ahí, termina sin iterar con
#     "raíz exacta"; y si el divisor del primer paso vale 0, con "divisor
#     cero". En punto fijo no hay nada que revisar antes: g(x₀) es el x de la
#     iteración 1;
#   - en cada iteración, en este orden: los intermedios de la fórmula y el x
#     nuevo son finitos y f(x) está definida y es finita; f(x) == 0 → "raíz
#     exacta" (en punto fijo, x == x₀); desde la iteración 2, el criterio →
#     "convergió"; la iteración número máximo → "máximo de iteraciones
#     alcanzado sin converger"; y por último lo que necesita el paso
#     siguiente (f'(x) en Newton y su divisor, f(x₁) − f(x₀) en la secante):
#     si no se puede, "fuera del dominio" o "divisor cero";
#   - las comparaciones con 0 (raíz exacta y divisor cero) son exactas
#     (== 0), porque lo que se evita es dividir por cero;
#   - una fila entra en la tabla cuando todas sus celdas están calculadas, y
#     la Observación dice SIGO o FIN. Como en las planillas, FIN es solo la
#     fila donde se cumple el criterio o se llega a la raíz exacta. Si se
#     llega al máximo sin converger, o el método se detiene por un problema
#     (fuera del dominio, desbordamiento, divisor cero), la última fila
#     queda SIGO: el criterio no se cumplió, y el motivo dice por qué se
#     detuvo (lo mismo que Sistemas lineales, motor/sel.py).
# Nada se redondea: las celdas son los doubles calculados; el redondeo para
# mostrar lo hace la interfaz con numeros.py.
#
# Las piezas comunes: el criterio
# de corte, la validación del EMA, del máximo y del intervalo, SIGO/FIN y los
# motivos vienen de motor/iterativo.py, y la evaluación de f con sus avisos,
# de motor/biseccion.py.

from . import iterativo as it
from . import resultado as r
from .biseccion import evaluar
from .ieee754 import es_finito
from .problemas import Problema

# Variante del registro de motor/resultado.py para esta unidad.
VARIANTE = 'ENL'

# Variantes de "divisor cero" del registro, con el mismo texto.
DIVISOR_NEWTON = "f'(x) = 0"
DIVISOR_SECANTE = 'f(x₁) = f(x₀)'

# Variante de "desbordamiento o resultado no numérico" de los intermedios de
# la fórmula de un método (f(b) − f(a), f(x₁) − f(x₀), el cociente de
# Newton y el x nuevo).
VARIANTE_INTERMEDIOS = 'intermedios de ENL'

# Nombres de los puntos donde puede cortar un método, para
# verificaciones['punto_del_corte'] (son los rótulos de las columnas).
PUNTO_A = 'a'
PUNTO_B = 'b'
PUNTO_X = 'x'
PUNTO_X0 = 'x₀'
PUNTO_X1 = 'x₁'
PUNTO_DERIVADA = "f'(x)"

# ---------------------------------------------------------------------------
# Columnas de las tablas (los rótulos de las planillas del usuario)
# ---------------------------------------------------------------------------

# Regula falsi: hojas "Regula Falsi" y "EJERCICIO N°5" de 10_09 (a, b, x,
# f(a), f(b), f(x), f(a)*f(x), error, observaciones).
COLUMNAS_REGULA_FALSI = ['Iteración', 'a', 'b', 'x', 'f(a)', 'f(b)', 'f(x)', 'f(a)·f(x)', 'Error',
                         'Observación']
# Punto fijo: xₙ = g(xₙ₋₁) desde un valor inicial, como la lista de
# iteraciones de las diapositivas de punto fijo (p. 4): el x anterior (x₀),
# el nuevo (x = g(x₀)), y el Error y la Observación de las otras tablas.
COLUMNAS_PUNTO_FIJO = ['Iteración', 'x₀', 'x = g(x₀)', 'Error', 'Observación']
# Newton-Raphson: 10_09, EJERCICIO N°6B (Iteraciones, x_0, f(x_0), f'(x_0), x,
# error, Observaciones); la columna x lleva la fórmula de la diapositiva.
COLUMNAS_NEWTON = ['Iteración', 'x₀', 'f(x₀)', "f'(x₀)", "x = x₀ − f(x₀)/f'(x₀)", 'Error', 'Observación']
# Secante: 10_09, EJERCICIO N°6B (Iteraciones, x_0, x_1, f(x_0), f(x_1), X,
# Error Absoluto, Observaciones).
COLUMNAS_SECANTE = ['Iteración', 'x₀', 'x₁', 'f(x₀)', 'f(x₁)', 'x', 'Error', 'Observación']

# De qué parte del material sale cada fórmula (Resultado.fuente_formula).
FUENTE_REGULA_FALSI = 'Diapositivas de ENL: regula falsi, x = b − f(b)·(b − a)/(f(b) − f(a))'
FUENTE_PUNTO_FIJO = 'Diapositivas de punto fijo: x = g(x₀)'
FUENTE_NEWTON = "Diapositivas de ENL: Newton-Raphson, x = x₀ − f(x₀)/f'(x₀)"
FUENTE_SECANTE = 'Diapositivas de ENL: secante, x = x₁ − f(x₁)·(x₁ − x₀)/(f(x₁) − f(x₀))'


# El signo, como el de motor/biseccion.py (allá es privado, así que se repite).
def _signo(v):
    """−1, 0 o 1 según el signo de v (float finito)."""
    if v > 0.0:
        return 1
    if v < 0.0:
        return -1
    return 0


# ---------------------------------------------------------------------------
# Piezas propias de esta unidad
# ---------------------------------------------------------------------------

def _nuevo_resultado(nombre, fuente, columnas, ema, maximo, comparacion):
    """Resultado vacío del método, con los parámetros del criterio de corte
    y las columnas de su tabla."""
    resultado = r.Resultado(nombre, fuente, '')
    resultado.parametros = {'ema': ema, 'maximo': maximo, 'comparacion': comparacion}
    resultado.columnas = list(columnas)
    return resultado


def _corte_en_punto(resultado, punto, nombre, x, iteracion):
    """El método corta porque una función no está definida (o no da un
    número finito) en x: el motivo es el Problema del intérprete ("fuera del
    dominio" o "desbordamiento o resultado no numérico", variante
    "intérprete"), y las verificaciones dicen dónde fue: el nombre del punto
    (una columna, o "f'(x)" si fue la derivada), el x y la iteración (0 si
    fue antes de iterar). La última fila de la tabla, si la hay, queda con
    SIGO: el criterio no se cumplió."""
    resultado.motivo_corte = punto.problema
    resultado.verificaciones['punto_del_corte'] = nombre
    resultado.verificaciones['x_del_corte'] = x
    resultado.verificaciones['iteracion_del_corte'] = iteracion
    return resultado


def _desborde(resultado, iteracion, datos):
    """El método corta porque un intermedio de su fórmula (una resta, un
    cociente o el x nuevo) no es un número finito. La fila de esa
    iteración no llega a la tabla."""
    completos = dict(datos)
    completos['iteracion'] = iteracion
    resultado.motivo_corte = it.motivo(r.DESBORDAMIENTO, VARIANTE_INTERMEDIOS, completos)
    return resultado


def _cierre(resultado, k, f_x, error, ema, maximo, comparacion, raiz_exacta):
    """Los controles de cierre después de completar la fila de la
    iteración k (la última de la tabla): raíz exacta (raiz_exacta es True si
    f(x) == 0, o en punto fijo si x == x₀), el criterio (desde la iteración
    2, cuando hay error) y el máximo. Si alguno corta, deja el motivo y
    devuelve True; si no, False. La Observación pasa a FIN solo con la raíz
    exacta o el criterio cumplido, como en las planillas; en el máximo sin
    converger, la fila queda SIGO."""
    if raiz_exacta:
        resultado.motivo_corte = it.motivo(r.RAIZ_EXACTA, '', {'en': PUNTO_X, 'iteracion': k})
    elif error is not None and it.cumple(error, ema, comparacion):
        resultado.motivo_corte = it.motivo(r.CONVERGIO, VARIANTE, {'iteracion': k})
    elif k == maximo:
        resultado.motivo_corte = it.motivo(r.MAXIMO_ITERACIONES, VARIANTE, {'iteracion': k})
        return True
    else:
        return False
    # Raíz exacta o criterio cumplido: la fila de la iteración k dice FIN.
    resultado.filas[-1][-1] = it.FIN
    return True


def _raiz(resultado, x, f_x):
    """Guarda la aproximación final y f en ella (f_x es None en punto fijo,
    donde la tabla no evalúa una f)."""
    resultado.verificaciones['raiz'] = x
    if f_x is not None:
        resultado.verificaciones['f_raiz'] = f_x
    return resultado


def _producto(p, q):
    """p·q para la columna f(a)·f(x), que solo se muestra (la decisión usa
    los signos). Si el producto desborda, la celda queda vacía (None)
    en vez de guardar un infinito que no se puede mostrar."""
    producto = p * q
    if not es_finito(producto):
        return None
    return producto


# ---------------------------------------------------------------------------
# Regula falsi
# ---------------------------------------------------------------------------

def regula_falsi(f, a, b, ema, maximo, comparacion):
    """Regula falsi de f en [a, b] (generador; el return es el Resultado).

    f: expresión analizada (una variable); a, b, ema: floats finitos, con
    a < b y EMA > 0 (si no, error de validación); maximo: int de 1 a
    MAX_ITERACIONES; comparacion: '<' o '≤'. Que sean números lo controla
    la interfaz al leerlos; acá se validan los rangos.

    Tabla: Iteración, a, b, x, f(a), f(b), f(x), f(a)·f(x), Error y
    Observación. Motivos posibles: raíz exacta, convergió, máximo de
    iteraciones, fuera del dominio y desbordamiento (de f o de los
    intermedios); errores de validación: parámetro fuera de rango y sin
    cambio de signo en [a, b]. "Divisor cero" no puede pasar: después de
    revisar los extremos, f(a) y f(b) son no nulos y de signo opuesto, así
    que f(b) − f(a) nunca da 0."""
    resultado = _nuevo_resultado('regula falsi', FUENTE_REGULA_FALSI, COLUMNAS_REGULA_FALSI,
                                 ema, maximo, comparacion)
    problema = it.validar_intervalo(VARIANTE, a, b, 'a', 'b') or it.validar_corte(VARIANTE, ema, maximo, comparacion)
    if problema is not None:
        resultado.error_validacion = problema
        return resultado
    # Los extremos, antes del cambio de signo: definidos y finitos.
    fa = evaluar(f, a, resultado)
    if fa.problema is not None:
        return _corte_en_punto(resultado, fa, PUNTO_A, a, 0)
    fb = evaluar(f, b, resultado)
    if fb.problema is not None:
        return _corte_en_punto(resultado, fb, PUNTO_B, b, 0)
    # Un extremo que es raíz termina sin iterar (si son los dos, se informa
    # a y se avisa por b).
    if fa.valor == 0.0 or fb.valor == 0.0:
        en = PUNTO_A if fa.valor == 0.0 else PUNTO_B
        if fa.valor == 0.0 and fb.valor == 0.0:
            resultado.advertencias.append(Problema(r.ADVERTENCIA, r.DOS_EXTREMOS_RAIZ, '', {'a': a, 'b': b}))
        resultado.motivo_corte = it.motivo(r.RAIZ_EXACTA, '', {'en': en})
        return _raiz(resultado, a if en == PUNTO_A else b, 0.0)
    # Bolzano: sin cambio de signo no hay garantía de raíz en [a, b].
    if _signo(fa.valor) == _signo(fb.valor):
        resultado.error_validacion = Problema(r.ERROR_VALIDACION, r.SIN_CAMBIO_DE_SIGNO, '',
                                              {'campo': 'b', 'a': a, 'b': b, 'fa': fa.valor, 'fb': fb.valor})
        return resultado
    anterior = None   # x de la iteración anterior
    for k in range(1, maximo + 1):
        yield k, maximo
        # Intermedios de la fórmula de la diapositiva (si uno no es
        # finito, corta). Con f(b) − f(a) infinito, sin este control la
        # cuerda repetiría x = b y diría "convergió" lejos de la raíz. Los
        # extremos van como 'izquierdo' y 'derecho': con 'a' y 'b', el texto
        # del catálogo explicaría "a + b", la cuenta de la bisección.
        ancho = b - a
        denominador = fb.valor - fa.valor
        if not es_finito(ancho) or not es_finito(denominador):
            return _desborde(resultado, k, {'izquierdo': a, 'derecho': b})
        # x = b − f(b)·(b − a)/(f(b) − f(a)), en el orden de la diapositiva y
        # de las planillas: primero el producto, después el cociente y por
        # último la resta.
        x = b - fb.valor * ancho / denominador
        if not es_finito(x):
            return _desborde(resultado, k, {'izquierdo': a, 'derecho': b})
        fx = evaluar(f, x, resultado)
        if fx.problema is not None:
            return _corte_en_punto(resultado, fx, PUNTO_X, x, k)
        # Error = |xₖ − xₖ₋₁|, desde la iteración 2.
        error = None if anterior is None else abs(x - anterior)
        resultado.filas.append([k, a, b, x, fa.valor, fb.valor, fx.valor, _producto(fa.valor, fx.valor),
                                error, it.SIGO])
        if _cierre(resultado, k, fx.valor, error, ema, maximo, comparacion, fx.valor == 0.0):
            return _raiz(resultado, x, fx.valor)
        # El intervalo siguiente: el lado donde f cambia de signo. Es la regla
        # de la planilla (f(a)·f(x) < 0 → b = x) comparando signos, porque el
        # producto puede dar 0 por subdesbordamiento.
        if _signo(fa.valor) != _signo(fx.valor):
            b = x
            fb = fx
        else:
            a = x
            fa = fx
        anterior = x
    # No se llega: la última iteración (k = máximo) siempre termina.
    raise ValueError('la regula falsi terminó sin motivo')


# ---------------------------------------------------------------------------
# Punto fijo
# ---------------------------------------------------------------------------

def punto_fijo(g, x0, ema, maximo, comparacion):
    """Iteración de punto fijo xₖ = g(xₖ₋₁) desde x₀ (generador; el return
    es el Resultado).

    g: expresión analizada (una variable); x0, ema: floats finitos, con
    EMA > 0; maximo: int de 1 a MAX_ITERACIONES; comparacion: '<' o '≤'.

    Tabla: Iteración, x₀ (el x de la iteración anterior), x = g(x₀), Error y
    Observación. Motivos posibles: raíz exacta (g(x₀) == x₀: x₀ es raíz de
    x − g(x)), convergió, máximo de iteraciones (por ejemplo, una g
    que oscila), y fuera del dominio o desbordamiento de g (una g que
    diverge termina desbordando). Error de validación: parámetro fuera de
    rango. Las hipótesis del teorema (g(x) ∈ [a, b] y |g'(x)| ≤ k < 1) no se
    revisan: si no se cumplen, el método puede no converger, y la tabla lo
    muestra."""
    resultado = _nuevo_resultado('punto fijo', FUENTE_PUNTO_FIJO, COLUMNAS_PUNTO_FIJO, ema, maximo, comparacion)
    problema = it.validar_corte(VARIANTE, ema, maximo, comparacion)
    if problema is not None:
        resultado.error_validacion = problema
        return resultado
    # Antes de la iteración 1 no hay nada que evaluar: g(x₀) es su x.
    x = x0
    for k in range(1, maximo + 1):
        yield k, maximo
        # x nuevo = g(x anterior): el intérprete controla el dominio y que
        # sea finito (si g diverge, termina por desbordamiento).
        gx = evaluar(g, x, resultado)
        if gx.problema is not None:
            return _corte_en_punto(resultado, gx, PUNTO_X0, x, k)
        x_nuevo = gx.valor
        # Error = |xₖ − xₖ₋₁|, desde la iteración 2 (en la 1, x₀ es un dato).
        error = None if k == 1 else abs(x_nuevo - x)
        resultado.filas.append([k, x, x_nuevo, error, it.SIGO])
        # Raíz exacta: g(x) == x, comparado en forma exacta.
        if _cierre(resultado, k, None, error, ema, maximo, comparacion, x_nuevo == x):
            return _raiz(resultado, x_nuevo, None)
        x = x_nuevo
    raise ValueError('el punto fijo terminó sin motivo')


# ---------------------------------------------------------------------------
# Newton-Raphson
# ---------------------------------------------------------------------------

def newton_raphson(f, df, x0, ema, maximo, comparacion):
    """Newton-Raphson de f desde x₀, con la derivada f' escrita por el
    usuario (generador; el return es el Resultado).

    f, df: expresiones analizadas (una variable), f y f'; x0, ema: floats
    finitos, con EMA > 0; maximo: int de 1 a MAX_ITERACIONES; comparacion:
    '<' o '≤'.

    Tabla: Iteración, x₀ (el x anterior), f(x₀), f'(x₀), x (el nuevo), Error
    y Observación. Motivos posibles: raíz exacta (también en x₀, sin
    iterar), convergió, máximo de iteraciones, divisor cero (f'(x) = 0, en
    x₀ sin iterar o en un x calculado), fuera del dominio y desbordamiento
    (de f, de f' o de los intermedios). Error de validación: parámetro fuera
    de rango."""
    resultado = _nuevo_resultado('Newton-Raphson', FUENTE_NEWTON, COLUMNAS_NEWTON, ema, maximo, comparacion)
    problema = it.validar_corte(VARIANTE, ema, maximo, comparacion)
    if problema is not None:
        resultado.error_validacion = problema
        return resultado
    # El punto de partida, con los controles de cada iteración: f
    # definida y finita en x₀, f(x₀) == 0 → raíz exacta sin iterar, y
    # después f'(x₀), con su divisor.
    fx = evaluar(f, x0, resultado)
    if fx.problema is not None:
        return _corte_en_punto(resultado, fx, PUNTO_X0, x0, 0)
    if fx.valor == 0.0:
        resultado.motivo_corte = it.motivo(r.RAIZ_EXACTA, '', {'en': PUNTO_X0})
        return _raiz(resultado, x0, 0.0)
    dfx = evaluar(df, x0, resultado)
    if dfx.problema is not None:
        return _corte_en_punto(resultado, dfx, PUNTO_DERIVADA, x0, 0)
    if dfx.valor == 0.0:
        resultado.motivo_corte = it.motivo(r.DIVISOR_CERO, DIVISOR_NEWTON, {'iteracion': 0, 'x': x0})
        return resultado
    x = x0
    for k in range(1, maximo + 1):
        yield k, maximo
        # x = x₀ − f(x₀)/f'(x₀): el cociente y la resta, con sus controles
        # (un f' muy chico no es 0, pero el cociente puede desbordar).
        cociente = fx.valor / dfx.valor
        x_nuevo = x - cociente
        if not es_finito(cociente) or not es_finito(x_nuevo):
            return _desborde(resultado, k, {'x': x})
        # Error = |xₖ − xₖ₋₁|, desde la iteración 2 (como el Newton de la hoja
        # EJERCICIO N°6B de 10_09, que deja vacía la celda de la iteración 1).
        error = None if k == 1 else abs(x_nuevo - x)
        # La fila ya está completa: f(x_nuevo) va en la fila siguiente.
        resultado.filas.append([k, x, fx.valor, dfx.valor, x_nuevo, error, it.SIGO])
        f_nuevo = evaluar(f, x_nuevo, resultado)
        if f_nuevo.problema is not None:
            return _corte_en_punto(resultado, f_nuevo, PUNTO_X, x_nuevo, k)
        if _cierre(resultado, k, f_nuevo.valor, error, ema, maximo, comparacion, f_nuevo.valor == 0.0):
            return _raiz(resultado, x_nuevo, f_nuevo.valor)
        # Lo que necesita el paso siguiente: f'(x_nuevo)
        # definida y finita, y distinta de 0.
        df_nuevo = evaluar(df, x_nuevo, resultado)
        if df_nuevo.problema is not None:
            return _corte_en_punto(resultado, df_nuevo, PUNTO_DERIVADA, x_nuevo, k)
        if df_nuevo.valor == 0.0:
            # La fila k queda con SIGO: no cumplió el criterio, y el paso
            # siguiente no se puede dar.
            resultado.motivo_corte = it.motivo(r.DIVISOR_CERO, DIVISOR_NEWTON, {'iteracion': k, 'x': x_nuevo})
            return resultado
        x = x_nuevo
        fx = f_nuevo
        dfx = df_nuevo
    raise ValueError('Newton-Raphson terminó sin motivo')


# ---------------------------------------------------------------------------
# Secante
# ---------------------------------------------------------------------------

def secante(f, x0, x1, ema, maximo, comparacion):
    """Método de la secante desde x₀ y x₁ (generador; el return es el
    Resultado).

    f: expresión analizada (una variable); x0, x1, ema: floats finitos, con
    EMA > 0; maximo: int de 1 a MAX_ITERACIONES; comparacion: '<' o '≤'.

    La iteración k calcula x_(k+1) a partir de x_(k−1) y x_k, como la hoja
    EJERCICIO N°6B: la 1 da x₂ sin diferencia (x₁ es un dato) y la 2 da x₃
    con la primera, |x₃ − x₂|.

    Tabla: Iteración, x₀, x₁ (los dos últimos puntos), f(x₀), f(x₁), x (el
    nuevo), Error y Observación. Motivos posibles: raíz exacta (también en
    x₀ o x₁, sin iterar; si son los dos, se informa x₀ y se avisa por x₁),
    convergió, máximo de iteraciones, divisor cero (f(x₁) = f(x₀)), fuera
    del dominio y desbordamiento (de f o de los intermedios). Error de
    validación: parámetro fuera de rango."""
    resultado = _nuevo_resultado('secante', FUENTE_SECANTE, COLUMNAS_SECANTE, ema, maximo, comparacion)
    problema = it.validar_corte(VARIANTE, ema, maximo, comparacion)
    if problema is not None:
        resultado.error_validacion = problema
        return resultado
    # Los dos puntos de partida: definidos y finitos.
    f0 = evaluar(f, x0, resultado)
    if f0.problema is not None:
        return _corte_en_punto(resultado, f0, PUNTO_X0, x0, 0)
    f1 = evaluar(f, x1, resultado)
    if f1.problema is not None:
        return _corte_en_punto(resultado, f1, PUNTO_X1, x1, 0)
    # Un punto de partida que es raíz termina sin iterar (si son los dos, se
    # informa x₀ y se avisa por x₁, como con los extremos de bisección).
    if f0.valor == 0.0 or f1.valor == 0.0:
        en = PUNTO_X0 if f0.valor == 0.0 else PUNTO_X1
        if f0.valor == 0.0 and f1.valor == 0.0:
            resultado.advertencias.append(Problema(r.ADVERTENCIA, r.DOS_EXTREMOS_RAIZ, '', {'a': x0, 'b': x1}))
        resultado.motivo_corte = it.motivo(r.RAIZ_EXACTA, '', {'en': en})
        return _raiz(resultado, x0 if en == PUNTO_X0 else x1, 0.0)
    # El divisor del primer paso (con x₀ = x₁ también da 0).
    if f1.valor == f0.valor:
        resultado.motivo_corte = it.motivo(r.DIVISOR_CERO, DIVISOR_SECANTE, {'iteracion': 0, 'x0': x0, 'x1': x1})
        return resultado
    for k in range(1, maximo + 1):
        yield k, maximo
        # Intermedios de la fórmula: la resta de las f y la de los x.
        denominador = f1.valor - f0.valor
        paso = x1 - x0
        if not es_finito(denominador) or not es_finito(paso):
            return _desborde(resultado, k, {'x0': x0, 'x1': x1})
        # x = x₁ − f(x₁)·(x₁ − x₀)/(f(x₁) − f(x₀)), en el orden de la
        # diapositiva: primero el producto, después el cociente y la resta.
        x = x1 - f1.valor * paso / denominador
        if not es_finito(x):
            return _desborde(resultado, k, {'x0': x0, 'x1': x1})
        # Error = |x_(k+1) − x_k|, desde la iteración 2.
        error = None if k == 1 else abs(x - x1)
        # La fila ya está completa: f(x) va en la fila siguiente.
        resultado.filas.append([k, x0, x1, f0.valor, f1.valor, x, error, it.SIGO])
        fx = evaluar(f, x, resultado)
        if fx.problema is not None:
            return _corte_en_punto(resultado, fx, PUNTO_X, x, k)
        if _cierre(resultado, k, fx.valor, error, ema, maximo, comparacion, fx.valor == 0.0):
            return _raiz(resultado, x, fx.valor)
        # El divisor del paso siguiente, f(x) − f(x₁), comparado en forma
        # exacta.
        if fx.valor == f1.valor:
            # La fila k queda con SIGO, como en Newton-Raphson.
            resultado.motivo_corte = it.motivo(r.DIVISOR_CERO, DIVISOR_SECANTE, {'iteracion': k, 'x0': x1, 'x1': x})
            return resultado
        x0 = x1
        f0 = f1
        x1 = x
        f1 = fx
    raise ValueError('la secante terminó sin motivo')
