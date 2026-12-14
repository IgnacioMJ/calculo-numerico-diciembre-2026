# prueba_entornos.py — Prueba de entornos: MicroPython vs Pyodide.
#
# Qué hace: corre las comprobaciones de los entornos y devuelve un informe (dict
# serializable a JSON). El mismo código corre:
#   - en CPython (la referencia: en el contenedor Linux fijado vale para todo;
#     en Windows, solo para lo que no depende de la biblioteca matemática);
#   - en el navegador: con Pyodide, en el worker propio del sitio
#     (prueba_worker.py); el código también admite MicroPython.
# La comparación no se hace acá: la hace comparar_entornos.py, campo por
# campo, contra el informe de CPython (correr_entornos.mjs solo corre la
# página con Playwright y guarda los informes).
# Se compara bit a bit solo lo correctamente redondeado.
# Usa solo lo que trae MicroPython. Devuelve el control a JavaScript con
# `await ceder()` cada cierta cantidad de pasos (en MicroPython la
# memoria de una llamada se libera recién al volver a JavaScript).

import sys
import math
import struct

from motor import numeros, racionales, expresiones, inexactas
from motor.ieee754 import hex_de, double_de_hex
from motor.datos import Pcg32
import generador_casos as gen

# Semilla fija de los casos al azar (cualquier entorno genera los mismos).
SEMILLA = 2026

# Cada cuántos casos se devuelve el control a JavaScript.
PASOS_POR_TRAMO = 500


# ---------------------------------------------------------------------------
# Utilidades de entorno: tiempo, memoria y nombre
# ---------------------------------------------------------------------------

def nombre_entorno():
    """'micropython', 'pyodide' o 'cpython'."""
    nombre = sys.implementation.name
    if nombre == 'cpython' and sys.platform == 'emscripten':
        return 'pyodide'
    return nombre


def _reloj():
    """Devuelve una función que da milisegundos: performance.now() del
    navegador en MicroPython, o time.perf_counter en CPython y en Pyodide: el
    worker propio carga Pyodide con jsglobals vacío, así que su
    módulo js no tiene performance; perf_counter usa el mismo reloj por
    dentro (emscripten lo toma de performance.now).
    Se decide por el entorno y no por si "import js" funciona: en la PC, la
    carpeta js/ del repositorio se importa como paquete vacío si la carpeta
    actual está en sys.path (python -m pytest sin -I)."""
    if nombre_entorno() == 'micropython':
        import js
        rendimiento = js.performance
        return lambda: rendimiento.now()
    import time
    return lambda: time.perf_counter() * 1000.0


ahora_ms = _reloj()


def memoria_en_uso():
    """Bytes en uso del heap de Python, si el entorno lo informa:
    gc.mem_alloc() en MicroPython; tracemalloc en CPython y Pyodide (si se
    activó con iniciar_medicion_memoria). None si no se puede medir."""
    if nombre_entorno() == 'micropython':
        import gc
        return gc.mem_alloc()
    try:
        import tracemalloc
        if tracemalloc.is_tracing():
            return tracemalloc.get_traced_memory()[0]
    except ImportError:
        pass
    return None


def pico_memoria():
    """Pico de memoria de tracemalloc (CPython y Pyodide), o None."""
    try:
        import tracemalloc
        if tracemalloc.is_tracing():
            return tracemalloc.get_traced_memory()[1]
    except ImportError:
        pass
    return None


def iniciar_medicion_memoria():
    """Activa tracemalloc donde existe (CPython y Pyodide)."""
    try:
        import tracemalloc
        if not tracemalloc.is_tracing():
            tracemalloc.start()
        tracemalloc.reset_peak()
    except (ImportError, AttributeError):
        pass


def terminar_medicion_memoria():
    """Apaga tracemalloc (hace más lento todo lo que corre mientras está
    activo, así que los tiempos se miden con él apagado)."""
    try:
        import tracemalloc
        if tracemalloc.is_tracing():
            tracemalloc.stop()
    except ImportError:
        pass


def _resultado_float(x):
    """Texto de un resultado para el informe: el patrón hexadecimal si es un
    float, o una descripción del tipo si no lo es (por ejemplo, un complejo)."""
    if isinstance(x, float):
        return hex_de(x)
    if isinstance(x, bool):
        return 'bool:' + ('1' if x else '0')
    if isinstance(x, int):
        return 'int:' + str(x)
    return 'tipo:' + type(x).__name__


def _probar(funcion):
    """Ejecuta funcion() y devuelve 'ok:<resultado>' o 'exc:<clase>'."""
    try:
        return 'ok:' + _resultado_float(funcion())
    except Exception as e:
        return 'exc:' + type(e).__name__


# ---------------------------------------------------------------------------
# Secciones de la prueba
# ---------------------------------------------------------------------------

def seccion_entorno():
    """Datos del entorno y comprobación de que el float es doble precisión."""
    uno = 1.0
    eps = 1.0
    # Se busca el menor 2**-k con 1 + 2**-k != 1: en doble precisión es 2**-52.
    k = 0
    while uno + eps / 2.0 != uno:
        eps = eps / 2.0
        k += 1
    return {
        'nombre': nombre_entorno(),
        'version': sys.version,
        'implementacion': str(sys.implementation),
        'plataforma': sys.platform,
        'epsilon_potencia': k,                      # 52 en doble precisión
        'epsilon_hex': hex_de(eps),
        'struct_d_bytes': struct.calcsize('d'),     # 8 en doble precisión
    }


async def seccion_lector(cadenas, ceder, con_nativo):
    """Lee cada cadena con numeros.leer_numero (separador punto) y, si
    con_nativo, también con float() del entorno (solo informativo: el motor
    nunca usa float() sobre el texto)."""
    propio = []
    avisos = []
    nativo = []
    for i, texto in enumerate(cadenas):
        lectura = numeros.leer_numero(texto, '.')
        if lectura.error is not None:
            propio.append('E:' + lectura.error)
        else:
            propio.append(hex_de(lectura.valor))
        avisos.append('|'.join([aviso.codigo for aviso in lectura.avisos]))
        if con_nativo:
            try:
                valor = float(texto)
                nativo.append(hex_de(valor))
            except Exception as e:
                nativo.append('exc:' + type(e).__name__)
        if (i + 1) % PASOS_POR_TRAMO == 0:
            await ceder()
    return {'propio': propio, 'avisos': avisos, 'nativo': nativo}


async def seccion_lector_coma(cadenas, ceder):
    """Las mismas cadenas con coma en lugar de punto, leídas con separador
    coma: tienen que dar los mismos bits que con punto."""
    propio = []
    for i, texto in enumerate(cadenas):
        lectura = numeros.leer_numero(texto.replace('.', ','), ',')
        if lectura.error is not None:
            propio.append('E:' + lectura.error)
        else:
            propio.append(hex_de(lectura.valor))
        if (i + 1) % PASOS_POR_TRAMO == 0:
            await ceder()
    return {'propio': propio}


async def seccion_formato(valores, ceder, con_nativo):
    """Las tres cadenas de numeros.py (más corta, 17 y 15 cifras) de cada
    double y, si con_nativo, las del entorno (repr, '%.17g' y '%.15g')."""
    salida = {'entrada': [], 'corta': [], 'g17': [], 'g15': [],
              'nativo_repr': [], 'nativo_g17': [], 'nativo_g15': []}
    for i, x in enumerate(valores):
        salida['entrada'].append(hex_de(x))
        salida['corta'].append(numeros.texto_mas_corto(x))
        salida['g17'].append(numeros.texto_17(x))
        salida['g15'].append(numeros.texto_15(x))
        if con_nativo:
            salida['nativo_repr'].append(repr(x))
            salida['nativo_g17'].append('%.17g' % x)
            salida['nativo_g15'].append('%.15g' % x)
        if (i + 1) % PASOS_POR_TRAMO == 0:
            await ceder()
    return salida


async def seccion_matematicas(cantidad, ceder):
    """sqrt (se compara bit a bit) y sin, cos, tan, exp, log, log10 y **
    (se comparan dentro de 1 ulp contra CPython en Linux), en dominios
    elegidos. Las entradas salen de PCG32 con +, - y ×, idénticas en todos."""
    g = Pcg32(SEMILLA + 1)
    entradas = {
        'sqrt': gen.doubles_positivos_al_azar(g, cantidad),
        'sin': gen.doubles_en_intervalo(g, cantidad, -10.0, 10.0),
        'cos': gen.doubles_en_intervalo(g, cantidad, -10.0, 10.0),
        'tan': gen.doubles_en_intervalo(g, cantidad, -10.0, 10.0),
        'sin_grande': gen.doubles_en_intervalo(g, cantidad, -1.0e6, 1.0e6),
        'exp': gen.doubles_en_intervalo(g, cantidad, -700.0, 700.0),
        'log': gen.doubles_positivos_al_azar(g, cantidad),
        'log10': gen.doubles_positivos_al_azar(g, cantidad),
        'pot_2': gen.doubles_en_intervalo(g, cantidad, 5.0e-6, 2.0e5),
        'pot_3': gen.doubles_en_intervalo(g, cantidad, 5.0e-6, 2.0e5),
        'pot_entero_2': gen.doubles_en_intervalo(g, cantidad, 5.0e-6, 2.0e5),
        'pot_base': gen.doubles_en_intervalo(g, cantidad, 1.0e-3, 100.0),
    }
    exponentes = gen.doubles_en_intervalo(g, cantidad, -10.0, 10.0)
    funciones = {
        'sqrt': math.sqrt, 'sin': math.sin, 'cos': math.cos, 'tan': math.tan,
        'sin_grande': math.sin, 'exp': math.exp, 'log': math.log, 'log10': math.log10,
        'pot_2': lambda x: x ** 2.0, 'pot_3': lambda x: x ** 3.0,
        'pot_entero_2': lambda x: x ** 2,
    }
    salida = {'entradas': {}, 'resultados': {}}
    contador = 0
    # Se recorren las claves en un orden fijo (una lista, no un dict: en
    # MicroPython un dict no conserva el orden de inserción).
    claves = ['sqrt', 'sin', 'cos', 'tan', 'sin_grande', 'exp', 'log', 'log10',
              'pot_2', 'pot_3', 'pot_entero_2', 'pot_base']
    for clave in claves:
        xs = entradas[clave]
        salida['entradas'][clave] = [hex_de(x) for x in xs]
        resultados = []
        for j, x in enumerate(xs):
            if clave == 'pot_base':
                y = exponentes[j]
                resultados.append(_probar(lambda: x ** y))
            else:
                f = funciones[clave]
                resultados.append(_probar(lambda: f(x)))
            contador += 1
            if contador % PASOS_POR_TRAMO == 0:
                await ceder()
        salida['resultados'][clave] = resultados
    salida['entradas']['exponentes_pot_base'] = [hex_de(y) for y in exponentes]
    return salida


async def seccion_interprete(cantidad, ceder):
    """Paridad del intérprete: casos fijos de dominio y desborde,
    las expresiones límite del anidamiento y expresiones al azar. Cada
    resultado es 'E:<código>' (error al analizar), 'M:<motivo>|<operación>'
    (motivo al evaluar) u 'ok:<bits>', y se anota si la evaluación usó
    alguna operación inexacta (el contador de inexactas.py avanzó): los
    exactos se comparan bit a bit y los inexactos dentro de 1 ulp."""
    casos = gen.EXPRESIONES_FIJAS + gen.expresiones_de_anidamiento() + gen.expresiones_al_azar(cantidad, SEMILLA + 3)
    resultados = []
    inexacta = []
    for i, (texto, x) in enumerate(casos):
        expresion, error = expresiones.analizar(texto, ',', ('x',))
        antes = inexactas.contador()
        if error is not None:
            resultados.append('E:' + error.codigo)
        else:
            evaluacion = expresiones.evaluar(expresion, {'x': x})
            if evaluacion.motivo is not None:
                datos = evaluacion.problema.datos
                resultados.append('M:' + evaluacion.motivo + '|' + datos['operacion'] + '|' + datos['escrito'])
            else:
                resultados.append('ok:' + hex_de(evaluacion.valor))
        inexacta.append(inexactas.contador() != antes)
        if (i + 1) % PASOS_POR_TRAMO == 0:
            await ceder()
    return {'casos': len(casos), 'resultados': resultados, 'inexacta': inexacta}


def seccion_excepciones():
    """Cómo responde cada entorno a operaciones fuera de dominio o que
    desbordan: el motor no confía en el tipo de excepción, y esto
    documenta por qué."""
    inf = 1.0e308 * 10.0
    pruebas = [
        ('exp(709.8)', lambda: math.exp(709.8)),
        ('exp(710)', lambda: math.exp(710.0)),
        ('exp(-1000)', lambda: math.exp(-1000.0)),
        ('(-8.0)**(1/3)', lambda: (-8.0) ** (1.0 / 3.0)),
        ('0.0**-1.0', lambda: 0.0 ** -1.0),
        ('0.0**0.0', lambda: 0.0 ** 0.0),
        ('(1+5.6e33)**18', lambda: (1.0 + 5.6e33) ** 18),
        ('0.5**-2000', lambda: 0.5 ** -2000),
        ('(-2.0)**1e20', lambda: (-2.0) ** 1.0e20),
        ('10.0**400', lambda: 10.0 ** 400),
        ('2.0**1024', lambda: 2.0 ** 1024),
        ('pow(2.0, 0.5)', lambda: pow(2.0, 0.5)),
        ('log(0.0)', lambda: math.log(0.0)),
        ('log(-1.0)', lambda: math.log(-1.0)),
        ('log10(0.0)', lambda: math.log10(0.0)),
        ('sqrt(-1.0)', lambda: math.sqrt(-1.0)),
        ('1.0/0.0', lambda: 1.0 / 0.0),
        ('1e308*10', lambda: 1.0e308 * 10.0),
        ('sin(inf)', lambda: math.sin(inf)),
        ('isfinite(10**400)', lambda: math.isfinite(10 ** 400)),
        ('float(10**400)', lambda: float(10 ** 400)),
        ('float(2**53+1)', lambda: float(2 ** 53 + 1)),
        ('float(10**23)', lambda: float(10 ** 23)),
        ('float(2**64-1)', lambda: float(2 ** 64 - 1)),
        ('2**53+1 > 2.0**53', lambda: 2 ** 53 + 1 > 2.0 ** 53),
        ('(10**40+1)/10**20', lambda: (10 ** 40 + 1) / 10 ** 20),
        ('(10**30)**-1', lambda: (10 ** 30) ** -1),
        ('round(2894.995, 2)', lambda: round(2894.995, 2)),
        ('round(0.125, 2)', lambda: round(0.125, 2)),
        ('round(2.5)', lambda: round(2.5)),
        ('sum([0.1]*10)', lambda: sum([0.1] * 10)),
        ('numeros.sumar([0.1]*10)', lambda: numeros.sumar([0.1] * 10)),
        ('int("1_2")', lambda: int('1_2')),
        ('int("_12")', lambda: int('_12')),
        ('int("\\uff11\\uff12")', lambda: int('１２')),
        ('float("1_234.5")', lambda: float('1_234.5')),
        ('float("1__2")', lambda: float('1__2')),
        ('float("nan")', lambda: float('nan')),
        ('float("\\uff11\\uff12")', lambda: float('１２')),
        ('float("\\U0001d7cf\\U0001d7d0")', lambda: float('\U0001d7cf\U0001d7d0')),
        ('float("1e400")', lambda: float('1e400')),
    ]
    salida = []
    for nombre, funcion in pruebas:
        salida.append([nombre, _probar(funcion)])
    # Métodos de texto que el motor excluye o restringe.
    textos = [
        ('"\\v12\\f".strip()', lambda: '\v12\f'.strip()),
        ('"\\u00a012".strip()', lambda: ' 12'.strip()),
        ('"a b".strip(None)', lambda: 'a b'.strip(None)),
        ('"a\\vb".splitlines()', lambda: 'a\vb'.splitlines()),
        ('"\\uff11".isdigit()', lambda: '１'.isdigit()),
        ('orden de dict {b,a,c}', lambda: list({'b': 1, 'a': 2, 'c': 3}.keys())),
    ]
    for nombre, funcion in textos:
        try:
            r = funcion()
            if isinstance(r, list):
                r = '[' + ','.join([str(len(e)) + ':' + _texto_seguro(e) for e in r]) + ']'
            elif isinstance(r, bool):
                r = 'bool:' + ('1' if r else '0')
            else:
                r = _texto_seguro(r)
            salida.append([nombre, 'ok:' + r])
        except Exception as e:
            salida.append([nombre, 'exc:' + type(e).__name__])
    return salida


def _texto_seguro(t):
    """Cadena con los caracteres no imprimibles escritos como \\uXXXX."""
    partes = []
    for c in t:
        codigo = ord(c)
        if 32 <= codigo < 127:
            partes.append(c)
        else:
            partes.append('\\u' + ('0000' + _hex_corto(codigo))[-4:])
    return ''.join(partes)


def _hex_corto(n):
    """Hexadecimal de un entero no negativo, con un bucle propio."""
    cifras = '0123456789abcdef'
    if n == 0:
        return '0'
    salida = []
    while n > 0:
        salida.append(cifras[n & 15])
        n >>= 4
    salida.reverse()
    return ''.join(salida)


def seccion_enteros():
    """Enteros de precisión arbitraria (el motor depende de eso)."""
    a = 2 ** 200
    b = (10 ** 30) ** 3
    c = racionales.mcd(2 ** 100 * 3 ** 50, 2 ** 60 * 3 ** 80)
    return {
        '2**200': str(a),
        '(10**30)**3': str(b),
        'mcd': str(c),
        '-7 // 2': str(-7 // 2),
        '-7 % 2': str(-7 % 2),
        '-(10**40) // 3': str(-(10 ** 40) // 3),
        '(-(10**40)) % 3': str((-(10 ** 40)) % 3),
        '2**4000 >> 3990': str(2 ** 4000 >> 3990),
    }


def seccion_modulos():
    """Qué trae cada entorno (para la lista permitida)."""
    def tiene(modulo, atributo):
        try:
            m = __import__(modulo)
            return hasattr(m, atributo)
        except ImportError:
            return False

    def importa(modulo):
        try:
            __import__(modulo)
            return True
        except ImportError:
            return False

    return {
        'math.isqrt': tiene('math', 'isqrt'),
        'math.fsum': tiene('math', 'fsum'),
        'math.gcd': tiene('math', 'gcd'),
        'math.isfinite': tiene('math', 'isfinite'),
        'math.copysign': tiene('math', 'copysign'),
        'float.as_integer_ratio': hasattr(1.0, 'as_integer_ratio'),
        'int.bit_length': hasattr(1, 'bit_length'),
        'int.from_bytes': hasattr(int, 'from_bytes'),
        'struct': importa('struct'),
        'json': importa('json'),
        'cmath': importa('cmath'),
        'decimal': importa('decimal'),
        'fractions': importa('fractions'),
        'csv': importa('csv'),
        'traceback': importa('traceback'),
        'tracemalloc': importa('tracemalloc'),
        'asyncio': importa('asyncio'),
        'sys.print_exception': hasattr(sys, 'print_exception'),
        'RecursionError': _existe_nombre('RecursionError'),
    }


def _existe_nombre(nombre):
    """True si el nombre existe en builtins."""
    try:
        import builtins
        return hasattr(builtins, nombre)
    except ImportError:
        return False


def seccion_recursion():
    """Profundidad de recursión que soporta el entorno (el motor no usa
    recursión; esto mide el margen y el error que da al agotarse)."""
    profundidad = [0]

    def bajar(n):
        profundidad[0] = n
        return bajar(n + 1) + 1

    try:
        bajar(1)
        return {'error': None, 'profundidad': profundidad[0]}
    except RuntimeError as e:
        mensaje = e.args[0] if len(e.args) > 0 else ''
        return {'error': type(e).__name__, 'mensaje': str(mensaje), 'profundidad': profundidad[0]}


# ---------------------------------------------------------------------------
# Rendimiento y memoria: núcleos de prueba
# ---------------------------------------------------------------------------

def _tridiagonal(n):
    """Matriz tridiagonal del disipador (2 en la diagonal, -1 al lado), b = 1."""
    return ([-1.0] * n, [2.0] * n, [-1.0] * n, [1.0] * n)


def barrido_sor_tridiagonal(inf_, diag, sup, b, x, w):
    """Un barrido de SOR sobre una tridiagonal (con la suma única restada una
    vez y ω/aii primero). Devuelve ‖x_nuevo - x‖∞."""
    n = len(diag)
    diferencia = 0.0
    for i in range(n):
        s = 0.0
        if i > 0:
            s = s + inf_[i] * x[i - 1]
        if i < n - 1:
            s = s + sup[i] * x[i + 1]
        nuevo = (1.0 - w) * x[i] + (w / diag[i]) * (b[i] - s)
        d = nuevo - x[i]
        if d < 0.0:
            d = -d
        if d > diferencia:
            diferencia = d
        x[i] = nuevo
    return diferencia


def barrido_gs_denso(a, b, x):
    """Un barrido de Gauss-Seidel sobre una matriz densa (recorre la matriz
    entera). Devuelve ‖x_nuevo - x‖∞."""
    n = len(b)
    diferencia = 0.0
    for i in range(n):
        fila = a[i]
        s = 0.0
        for j in range(n):
            if j != i:
                s = s + fila[j] * x[j]
        nuevo = (b[i] - s) / fila[i]
        d = nuevo - x[i]
        if d < 0.0:
            d = -d
        if d > diferencia:
            diferencia = d
        x[i] = nuevo
    return diferencia


def _matriz_densa(n):
    """Matriz densa diagonal dominante de n × n (para que GS converja)."""
    a = []
    for i in range(n):
        fila = []
        for j in range(n):
            if i == j:
                fila.append(2.0 * n)
            else:
                fila.append(1.0 / (1.0 + i + j))
        a.append(fila)
    return a


async def _correr_tramos(barrido, total, por_tramo, ceder):
    """Corre 'total' barridos en tramos de 'por_tramo', devolviendo el
    control a JavaScript entre tramos. Devuelve la memoria en uso al empezar
    y al terminar cada tramo (antes de ceder), como máximo 20 de cada una."""
    memoria_inicio = []
    memoria_fin = []
    hechos = 0
    while hechos < total:
        if len(memoria_inicio) < 20:
            memoria_inicio.append(memoria_en_uso())
        tramo = por_tramo if total - hechos >= por_tramo else total - hechos
        for _ in range(tramo):
            barrido()
        hechos += tramo
        if len(memoria_fin) < 20:
            memoria_fin.append(memoria_en_uso())
        await ceder()
    return memoria_inicio, memoria_fin


async def medir_barridos(nombre, barrido, total, por_tramo, ceder):
    """Mide el tiempo de 'total' barridos en tramos de 'por_tramo' y la
    memoria al empezar y al terminar cada tramo.

    En MicroPython la memoria sale de gc.mem_alloc(), que no hace más lenta
    la corrida, así que se mide en la misma pasada. En CPython y Pyodide
    sale de tracemalloc, que sí la hace más lenta: el tiempo se mide con
    tracemalloc apagado y la memoria en una pasada aparte con los mismos
    tramos (hasta 20 tramos), con tracemalloc prendido."""
    t0 = ahora_ms()
    memoria_inicio, memoria_fin = await _correr_tramos(barrido, total, por_tramo, ceder)
    t1 = ahora_ms()
    pico = None
    if nombre_entorno() != 'micropython':
        iniciar_medicion_memoria()
        tope = por_tramo * 20
        memoria_inicio, memoria_fin = await _correr_tramos(
            barrido, total if total < tope else tope, por_tramo, ceder)
        pico = pico_memoria()
        terminar_medicion_memoria()
    return {
        'nombre': nombre,
        'barridos': total,
        'por_tramo': por_tramo,
        'ms_total': t1 - t0,
        'ms_por_barrido': (t1 - t0) / total,
        'memoria_inicio_tramo': memoria_inicio,
        'memoria_fin_tramo': memoria_fin,
        'pico_tracemalloc': pico,
    }


async def seccion_rendimiento(ceder, escala):
    """Núcleos de las cargas más pesadas del sitio, con los tiempos por
    unidad para extrapolar a los topes."""
    salida = {}
    # SOR sobre la tridiagonal del disipador con N = 200.
    inf_, diag, sup, b = _tridiagonal(200)
    x = [0.0] * 200
    salida['sor_tridiagonal_200'] = await medir_barridos(
        'SOR tridiagonal N=200',
        lambda: barrido_sor_tridiagonal(inf_, diag, sup, b, x, 1.9),
        2000 * escala, 200, ceder)
    # La misma cantidad sin tramos: un solo tramo con todos los barridos,
    # para ver cuánto crece la memoria dentro de una llamada.
    x2 = [0.0] * 200
    salida['sor_tridiagonal_200_sin_tramos'] = await medir_barridos(
        'SOR tridiagonal N=200, sin tramos',
        lambda: barrido_sor_tridiagonal(inf_, diag, sup, b, x2, 1.9),
        2000 * escala, 2000 * escala, ceder)
    # Gauss-Seidel sobre un sistema denso de 50 × 50.
    a = _matriz_densa(50)
    bd = [1.0] * 50
    xd = [0.0] * 50
    salida['gs_denso_50'] = await medir_barridos(
        'Gauss-Seidel denso 50x50',
        lambda: barrido_gs_denso(a, bd, xd),
        200 * escala, 20, ceder)
    # Lectura y escritura de números como en un CSV de 10.000 × 50:
    # se mide el costo por número con números de 17 cifras.
    g = Pcg32(SEMILLA + 2)
    valores = gen.doubles_en_intervalo(g, 2000, -1.0e6, 1.0e6)
    textos = [numeros.texto_17(v) for v in valores]
    await ceder()
    t0 = ahora_ms()
    for i, t in enumerate(textos):
        numeros.leer_numero(t, '.')
        if (i + 1) % PASOS_POR_TRAMO == 0:
            await ceder()
    t1 = ahora_ms()
    for i, v in enumerate(valores):
        numeros.texto_17(v)
        if (i + 1) % PASOS_POR_TRAMO == 0:
            await ceder()
    t2 = ahora_ms()
    for i, v in enumerate(valores):
        numeros.texto_mas_corto(v)
        if (i + 1) % PASOS_POR_TRAMO == 0:
            await ceder()
    t3 = ahora_ms()
    salida['numeros_por_unidad'] = {
        'cantidad': len(valores),
        'ms_por_lectura': (t1 - t0) / len(valores),
        'ms_por_texto_17': (t2 - t1) / len(valores),
        'ms_por_texto_mas_corto': (t3 - t2) / len(valores),
    }
    # Evaluación de una expresión ya analizada, como en cada paso de una EDO,
    # de una regla compuesta o del tanteo: se analiza una vez y se
    # evalúa en 2000 puntos de [-5, 5].
    expresion, error = expresiones.analizar('exp(-x/3)*cos(2*x) - x^3/7 + sqrt(abs(x))', '.')
    # La expresión es fija: si no se analiza, es un error de la prueba.
    if error is not None:
        raise ValueError('la expresión de la medición no es válida')
    puntos = gen.doubles_en_intervalo(g, 2000, -5.0, 5.0)
    await ceder()
    t4 = ahora_ms()
    for i, p in enumerate(puntos):
        expresiones.evaluar(expresion, {'x': p})
        if (i + 1) % PASOS_POR_TRAMO == 0:
            await ceder()
    t5 = ahora_ms()
    salida['evaluar_expresion'] = {
        'cantidad': len(puntos),
        'ms_por_evaluacion': (t5 - t4) / len(puntos),
    }
    return salida


# ---------------------------------------------------------------------------
# Corrida completa
# ---------------------------------------------------------------------------

async def correr(cantidad, ceder, con_rendimiento=True, escala=1):
    """Corre todas las secciones y devuelve el informe.

    Parámetros:
      cantidad: cuántas cadenas y cuántos doubles (al menos los fijos);
      ceder: corrutina que devuelve el control a JavaScript;
      con_rendimiento: si se miden tiempos y memoria;
      escala: multiplica la cantidad de barridos de los núcleos.
    """
    tiempos = {}
    informe = {'entorno': seccion_entorno(), 'parametros': {
        'cantidad': cantidad, 'semilla': SEMILLA, 'escala': escala}}
    # Memoria en uso al empezar el pedido (para ver si un segundo pedido
    # empieza con la memoria del primero ya liberada).
    informe['memoria_al_empezar'] = memoria_en_uso()
    con_nativo = True

    t = ahora_ms()
    cadenas = gen.cadenas_lector(cantidad, SEMILLA)
    informe['lector_cadenas'] = len(cadenas)
    tiempos['generar_cadenas'] = ahora_ms() - t
    await ceder()

    t = ahora_ms()
    informe['lector'] = await seccion_lector(cadenas, ceder, con_nativo)
    tiempos['lector'] = ahora_ms() - t

    t = ahora_ms()
    informe['lector_coma'] = await seccion_lector_coma(cadenas, ceder)
    tiempos['lector_coma'] = ahora_ms() - t

    t = ahora_ms()
    valores = gen.doubles_formato(cantidad, SEMILLA)
    tiempos['generar_doubles'] = ahora_ms() - t
    await ceder()

    t = ahora_ms()
    informe['formato'] = await seccion_formato(valores, ceder, con_nativo)
    tiempos['formato'] = ahora_ms() - t

    t = ahora_ms()
    informe['matematicas'] = await seccion_matematicas(2000, ceder)
    tiempos['matematicas'] = ahora_ms() - t

    t = ahora_ms()
    informe['interprete'] = await seccion_interprete(2000, ceder)
    tiempos['interprete'] = ahora_ms() - t

    informe['excepciones'] = seccion_excepciones()
    informe['enteros'] = seccion_enteros()
    informe['modulos'] = seccion_modulos()
    informe['recursion'] = seccion_recursion()
    await ceder()

    if con_rendimiento:
        t = ahora_ms()
        informe['rendimiento'] = await seccion_rendimiento(ceder, escala)
        tiempos['rendimiento'] = ahora_ms() - t
    informe['tiempos_ms'] = tiempos
    return informe


# ---------------------------------------------------------------------------
# Paridad por lotes (al menos 100.000 cadenas al azar en cada entorno)
# ---------------------------------------------------------------------------
# Con MicroPython, guardar los resultados de 100.000 casos en un solo pedido
# agranda el heap y la recolección de memoria se vuelve cada vez más lenta
# (con 5 veces más casos, el formato tardó 16 veces más).
# Por eso la paridad se corre en lotes: cada pedido usa su propia semilla y
# devuelve sus resultados, y entre pedidos el control vuelve a JavaScript y
# la memoria se libera. La referencia de CPython corre los mismos lotes.

# Primera semilla de los lotes (la del lote k es SEMILLA_LOTES + k).
SEMILLA_LOTES = 5000


async def correr_paridad(cantidad, semilla, ceder):
    """Solo la lectura (con punto y con coma) y el formato, con las cadenas
    y los doubles de la semilla dada."""
    tiempos = {}
    informe = {'entorno': seccion_entorno(), 'semilla': semilla, 'cantidad': cantidad,
               'memoria_al_empezar': memoria_en_uso()}
    t = ahora_ms()
    cadenas = gen.cadenas_lector(cantidad, semilla)
    await ceder()
    informe['lector'] = await seccion_lector(cadenas, ceder, True)
    informe['lector_coma'] = await seccion_lector_coma(cadenas, ceder)
    cadenas = None
    tiempos['lector'] = ahora_ms() - t
    t = ahora_ms()
    valores = gen.doubles_formato(cantidad, semilla)
    await ceder()
    informe['formato'] = await seccion_formato(valores, ceder, True)
    tiempos['formato'] = ahora_ms() - t
    informe['tiempos_ms'] = tiempos
    return informe


# ---------------------------------------------------------------------------
# Límite de memoria (qué pasa al llegar al límite)
# ---------------------------------------------------------------------------

def probar_limite(avisar, por_paso, tope_pasos):
    """Reserva floats sin devolver el control a JavaScript hasta llegar al
    límite de memoria del entorno o a 'tope_pasos' pasos de 'por_paso'
    floats cada uno. Cada float sale de dos operaciones, así que en
    MicroPython también queda la basura intermedia (que no se recolecta
    dentro de la llamada). No da por hecho que aparece MemoryError:
    informa lo que pase. 'avisar(pasos, memoria)' se llama después de cada
    paso (manda el avance a la consola, que Playwright lee aunque la
    pestaña se cuelgue o se cierre)."""
    bloques = []
    pasos = 0
    t0 = ahora_ms()
    try:
        while pasos < tope_pasos:
            base = pasos * 1.0
            bloques.append([base + i * 0.5 for i in range(por_paso)])
            pasos += 1
            avisar(pasos, memoria_en_uso())
        resultado = 'tope alcanzado sin error'
        detalle = ''
    except MemoryError as e:
        resultado = 'MemoryError'
        detalle = str(e)
    except Exception as e:
        resultado = 'exc:' + type(e).__name__
        detalle = str(e)
    t1 = ahora_ms()
    # Se suelta la memoria reservada antes de responder.
    bloques = None
    return {'resultado': resultado, 'detalle': detalle, 'pasos': pasos,
            'floats_por_paso': por_paso, 'ms': t1 - t0}
