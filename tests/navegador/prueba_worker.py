# prueba_worker.py — Operaciones de prueba y de medición del worker propio.
#
# Qué hace: al importarse (el worker de la prueba lo importa después de
# ui.operaciones, como "extra" de js/worker-arranque.js), registra en el
# despachador del sitio operaciones que solo existen en la prueba:
#   prueba_entornos:  corre un pedido de la prueba de entornos
#                     (pedidos.atender: casos del motor, paridad en lotes,
#                     prueba completa o límite de memoria) y devuelve el
#                     informe como texto JSON. Así los informes salen del
#                     worker propio, por el despachador y el contrato, y
#                     comparar_entornos.py los compara igual;
#   medir_ceder:      una cantidad fija de pasos de trabajo, para medir lo
#                     que cuesta llamar a Cesion.ceder: sin llamarla, con el
#                     reloj de JavaScript (el del despachador), con
#                     time.perf_counter, o cediendo de verdad en cada paso
#                     (intervalo 0: cuánto cuesta volver a JavaScript);
#   medir_bloqueo:    trabaja durante un tiempo dado, cediendo, sin ceder o
#                     solo mandando latidos sin ceder (¿llegan los mensajes
#                     de un bucle síncrono mientras el worker sigue
#                     ocupado?): la página mide los latidos que llegan, el
#                     silencio, la cancelación cooperativa y la forzada;
#   provocar_memoria: reserva memoria hasta el MemoryError, sin atraparlo
#                     ("memoria insuficiente" provocada a propósito);
#   provocar_excepcion: una excepción que no es del cálculo ("error interno"
#                     provocado a propósito);
#   filas_de_prueba:  las filas de una tabla de iteraciones de juguete, con
#                     los números pasados a texto por numeros.py, como las
#                     va a mandar el sitio (para medir cuántas filas aguanta
#                     la página);
#   csv_de_prueba:    el texto de un CSV de números (para medir el camino del CSV);
#   medir_csv:        lee un CSV con numeros.leer_numero, celda por celda,
#                     cediendo como un método.
# Los números de las respuestas van como texto, armados con numeros.py: el
# contrato no admite otros.
# No va al sitio: lo empaqueta herramientas/armar_prueba_navegador.py en
# py/prueba-<sello>.zip de la carpeta servida.

import json
import time

from motor import numeros
from ui import contrato, despachador, sello

import pedidos


def _entero(datos, clave):
    """Entero no negativo de datos[clave] (texto), leído con numeros.py."""
    lectura = numeros.leer_entero(datos[clave])
    if lectura.problema is not None or lectura.valor < 0:
        raise ValueError('entero no válido en ' + clave)
    return lectura.valor


def _texto_de_ms(ms):
    """Milisegundos como texto (cadena más corta, con punto)."""
    return numeros.texto_mas_corto(ms)


def _ahora_ms():
    """Reloj de Python, en milisegundos."""
    return time.perf_counter() * 1000.0


# performance.now de JavaScript, para comparar su costo con el de Python. El
# worker se arranca con jsglobals vacío, así que no se puede importar: lo
# pasa worker-prueba.js después de arrancar (pasar_reloj_js).
_RELOJ_JS = [None]


def pasar_reloj_js(funcion):
    """Guarda la función de JavaScript que da performance.now."""
    _RELOJ_JS[0] = funcion


# ---------------------------------------------------------------------------
# prueba_entornos
# ---------------------------------------------------------------------------

async def calcular_prueba_entornos(datos, cesion):
    """Corre el pedido de la prueba de entornos (datos: los parámetros, todos
    textos) y devuelve el informe en texto JSON."""
    async def ceder():
        # Entre tramos de la prueba: cede solo si pasó el intervalo.
        await cesion.ceder(0, 0)

    def avisar(pasos, memoria):
        # Avance de la prueba del límite, a la consola del worker.
        print('limite: pasos=' + numeros.entero_a_texto(pasos) + ' memoria='
              + ('?' if memoria is None else numeros.entero_a_texto(memoria)))

    return await pedidos.atender(json.dumps(datos), ceder, avisar, 'worker')


def presentar_prueba_entornos(informe, datos):
    return {'informe': informe}


# ---------------------------------------------------------------------------
# medir_ceder
# ---------------------------------------------------------------------------

def _trabajo(unidades, x):
    """Un poco de trabajo de punto flotante (unidades sumas y productos)."""
    for _ in range(unidades):
        x = x * 0.999999 + 1.0
    return x


async def calcular_medir_ceder(datos, cesion):
    """pasos pasos de 'trabajo' unidades cada uno. modo:
      'sin':          nunca mira si toca ceder;
      'reloj_js':     lee el reloj de JavaScript (performance.now) en cada
                      paso y cede cuando pasaron 100 ms;
      'reloj_python': lo mismo con time.perf_counter;
      'toca':         lo que hace recorrer(): cesion.toca() en cada paso
                      (lectura adaptativa del reloj) y ceder_ya() cuando toca;
      'await_ceder':  await cesion.ceder() en cada paso (crea una corrutina
                      por paso; dentro, la misma lectura adaptativa);
      'cada_paso':    cede de verdad en cada paso (intervalo 0).
    Salvo 'toca' y 'await_ceder', usan una cesión propia: esa medición no
    se cancela. El reloj de JavaScript lo pasa worker-prueba.js al arrancar
    (pasar_reloj_js). Devuelve (ms, cesiones, x)."""
    pasos = _entero(datos, 'pasos')
    unidades = _entero(datos, 'trabajo')
    modo = datos['modo']
    if modo == 'reloj_js':
        cesion = despachador.Cesion(cesion.identificador, cesion.enviar, _RELOJ_JS[0], despachador.INTERVALO_MS)
    elif modo == 'reloj_python':
        cesion = despachador.Cesion(cesion.identificador, cesion.enviar, _ahora_ms, despachador.INTERVALO_MS)
    elif modo == 'cada_paso':
        cesion = despachador.Cesion(cesion.identificador, cesion.enviar, cesion.reloj, 0.0)
    elif modo not in ('toca', 'await_ceder', 'sin'):
        raise ValueError('modo desconocido')
    x = 0.0
    inicio = _ahora_ms()
    if modo == 'sin':
        for k in range(pasos):
            x = _trabajo(unidades, x)
    elif modo == 'reloj_js' or modo == 'reloj_python':
        reloj = cesion.reloj
        for k in range(pasos):
            x = _trabajo(unidades, x)
            if reloj() - cesion.ultima >= despachador.INTERVALO_MS:
                await cesion.ceder_ya(k, pasos)
    elif modo == 'toca':
        for k in range(pasos):
            x = _trabajo(unidades, x)
            if cesion.toca():
                await cesion.ceder_ya(k, pasos)
    elif modo == 'await_ceder':
        for k in range(pasos):
            x = _trabajo(unidades, x)
            await cesion.ceder(k, pasos)
    else:
        for k in range(pasos):
            x = _trabajo(unidades, x)
            await cesion.ceder_ya(k, pasos)
    ms = _ahora_ms() - inicio
    return ms, cesion.cesiones, x


def presentar_medir_ceder(resultado, datos):
    ms, cesiones, x = resultado
    return {'ms': _texto_de_ms(ms), 'cesiones': numeros.entero_a_texto(cesiones),
            'control': numeros.texto_mas_corto(x)}


# ---------------------------------------------------------------------------
# medir_bloqueo
# ---------------------------------------------------------------------------

async def calcular_medir_bloqueo(datos, cesion):
    """Trabaja ms milisegundos en pasos de 1000 unidades. modo:
      'ceder':  llama a ceder en cada paso (latido, total 0);
      'sin':    nunca cede ni manda nada;
      'enviar': cada 100 ms manda un latido con enviar, sin ceder el
                control (la página ve si llegan mientras el bucle sigue).
    Devuelve (pasos, ms)."""
    limite = _entero(datos, 'ms') * 1.0
    modo = datos['modo']
    if modo not in ('ceder', 'sin', 'enviar'):
        raise ValueError('modo desconocido')
    x = 0.0
    pasos = 0
    inicio = _ahora_ms()
    ultimo_envio = inicio
    while _ahora_ms() - inicio < limite:
        x = _trabajo(1000, x)
        pasos += 1
        if modo == 'ceder':
            await cesion.ceder(pasos, 0)
        elif modo == 'enviar' and _ahora_ms() - ultimo_envio >= despachador.INTERVALO_MS:
            cesion.enviar(contrato.armar(sello.SELLO, cesion.identificador, contrato.LATIDO, {}))
            ultimo_envio = _ahora_ms()
    return pasos, _ahora_ms() - inicio


def presentar_medir_bloqueo(resultado, datos):
    pasos, ms = resultado
    return {'pasos': numeros.entero_a_texto(pasos), 'ms': _texto_de_ms(ms)}


# ---------------------------------------------------------------------------
# provocar_memoria y provocar_excepcion
# ---------------------------------------------------------------------------

async def calcular_provocar_memoria(datos, cesion):
    """Reserva bloques de 64 MiB hasta que no haya más memoria. No atrapa
    el MemoryError: lo atiende el despachador ("memoria insuficiente")."""
    bloques = []
    while True:
        bloques.append(bytearray(64 * 1024 * 1024))
        await cesion.ceder(len(bloques), 0)


async def calcular_provocar_excepcion(datos, cesion):
    """Una división por cero de enteros, a propósito ("error interno")."""
    return 1 // (len(datos) - len(datos))


async def calcular_provocar_caida(datos, cesion):
    """Hace caer a Pyodide a propósito: json.loads con 100.000 listas
    anidadas desborda la pila de WebAssembly (con 50.000 ya se cae, en
    Chromium y Firefox). El sitio lo evita con
    proyecto.demasiado_anidado; acá se llama a json directamente. El worker
    lo nota y avisa la caída (js/worker-arranque.js). En CPython lanzaría
    RecursionError: solo se usa en el navegador."""
    await cesion.ceder(0, 1)
    return json.loads('[' * 100000 + ']' * 100000)


def presentar_nada(resultado, datos):
    return {}


# ---------------------------------------------------------------------------
# filas_de_prueba, csv_de_prueba y medir_csv
# ---------------------------------------------------------------------------

def _logistica(x):
    """Un paso del mapa logístico con r = 3,9: una sucesión caótica en
    (0, 1), así cada número tiene sus 16 o 17 cifras (filas de ancho real)."""
    return 3.9 * x * (1.0 - x)


def _separador(datos):
    if datos['separador'] not in numeros.SEPARADORES:
        raise ValueError('separador no válido')
    return datos['separador']


async def calcular_filas_de_prueba(datos, cesion):
    """'filas' filas de 6 columnas: k, x_k, x_(k+1), |x_(k+1) − x_k|,
    error relativo y SIGO/FIN, con los números como los muestra el sitio
    (cadena más corta y el separador pedido). Devuelve (filas, ms)."""
    cantidad = _entero(datos, 'filas')
    separador = _separador(datos)
    filas = []
    x = 0.123
    inicio = _ahora_ms()
    for k in range(cantidad):
        siguiente = _logistica(x)
        diferencia = abs(siguiente - x)
        relativo = diferencia / abs(siguiente)
        filas.append([numeros.entero_a_texto(k + 1),
                      numeros.con_separador(numeros.texto_mas_corto(x), separador),
                      numeros.con_separador(numeros.texto_mas_corto(siguiente), separador),
                      numeros.con_separador(numeros.texto_mas_corto(diferencia), separador),
                      numeros.con_separador(numeros.texto_mas_corto(relativo), separador),
                      'FIN' if k + 1 == cantidad else 'SIGO'])
        x = siguiente
        if cesion.toca():
            await cesion.ceder_ya(k, cantidad)
    return filas, _ahora_ms() - inicio


def presentar_filas_de_prueba(resultado, datos):
    filas, ms = resultado
    return {'filas': filas, 'ms': _texto_de_ms(ms)}


async def calcular_csv_de_prueba(datos, cesion):
    """Texto de un CSV de 'filas' filas y 'columnas' columnas de números
    (mapa logístico), con el separador decimal y el delimitador pedidos y
    fin de línea CRLF (como lo guarda Excel en Windows)."""
    cantidad = _entero(datos, 'filas')
    columnas = _entero(datos, 'columnas')
    separador = _separador(datos)
    delimitador = datos['delimitador']
    if delimitador not in (';', ','):
        raise ValueError('delimitador no válido')
    lineas = []
    x = 0.321
    for k in range(cantidad):
        celdas = []
        for j in range(columnas):
            x = _logistica(x)
            celdas.append(numeros.con_separador(numeros.texto_mas_corto(x), separador))
        lineas.append(delimitador.join(celdas))
        if cesion.toca():
            await cesion.ceder_ya(k, cantidad)
    return '\r\n'.join(lineas) + '\r\n'


def presentar_csv_de_prueba(texto, datos):
    return {'texto': texto}


async def calcular_medir_csv(datos, cesion):
    """Lee el texto de un CSV: corta las líneas (CRLF o LF) y las celdas,
    y lee cada celda con numeros.leer_numero, cediendo como un método.
    Devuelve (valores leídos, celdas con problema, ms)."""
    texto = datos['texto']
    separador = _separador(datos)
    delimitador = datos['delimitador']
    inicio = _ahora_ms()
    lineas = texto.split('\n')
    valores = 0
    con_problema = 0
    total = len(lineas)
    for k in range(total):
        linea = lineas[k].rstrip('\r')
        if linea == '':
            continue
        for celda in linea.split(delimitador):
            lectura = numeros.leer_numero(celda, separador)
            if lectura.problema is None:
                valores += 1
            else:
                con_problema += 1
        if cesion.toca():
            await cesion.ceder_ya(k, total)
    return valores, con_problema, _ahora_ms() - inicio


def presentar_medir_csv(resultado, datos):
    valores, con_problema, ms = resultado
    return {'valores': numeros.entero_a_texto(valores), 'conProblema': numeros.entero_a_texto(con_problema),
            'ms': _texto_de_ms(ms)}


despachador.registrar('prueba_entornos', calcular_prueba_entornos, presentar_prueba_entornos)
despachador.registrar('medir_ceder', calcular_medir_ceder, presentar_medir_ceder)
despachador.registrar('medir_bloqueo', calcular_medir_bloqueo, presentar_medir_bloqueo)
despachador.registrar('provocar_memoria', calcular_provocar_memoria, presentar_nada)
despachador.registrar('provocar_excepcion', calcular_provocar_excepcion, presentar_nada)
despachador.registrar('provocar_caida', calcular_provocar_caida, presentar_nada)
despachador.registrar('filas_de_prueba', calcular_filas_de_prueba, presentar_filas_de_prueba)
despachador.registrar('csv_de_prueba', calcular_csv_de_prueba, presentar_csv_de_prueba)
despachador.registrar('medir_csv', calcular_medir_csv, presentar_medir_csv)
