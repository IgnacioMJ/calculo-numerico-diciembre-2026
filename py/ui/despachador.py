# despachador.py — Único despachador de operaciones del worker.
#
# Qué hace:
#   - registra las operaciones del sitio: cada una con una función que
#     calcula (lee los textos del pedido, llama al motor y devuelve objetos
#     de Python) y otra que presenta (pasa el resultado a textos con
#     numeros.py y el catálogo). El sitio usa las dos; el ejecutor de casos
#     (tests/navegador/ejecutor.py) usa la misma de calcular y compara en
#     hexadecimal, así los dos recorren el mismo camino desde los textos
#     del usuario;
#   - recibe cada mensaje de la página (recibir), lo valida con contrato.py
#     y arranca el pedido, o marca la cancelación del pedido en curso;
#   - tiene Cesion.ceder, el único punto donde el cálculo cede el control:
#     cada unos 100 ms manda la señal de vida (latido, o avance si se sabe
#     cuánto falta), devuelve el control a
#     JavaScript con await asyncio.sleep(0) para que llegue un "cancelar", y
#     revisa si llegó. Así no hay tres mecanismos separados y ningún método
#     se olvida de alguno;
#   - atrapa todo lo que no es del cálculo: MemoryError ("memoria
#     insuficiente", con una respuesta mínima y el pedido de descartar el
#     worker) y cualquier otra excepción ("error interno", con el
#     detalle de diagnostico.py).
# Nunca hay dos pedidos en curso: uno que llega mientras se calcula otro es
# un error de la página.
# Los métodos del motor son generadores: cada yield es un paso (hechos,
# total) y el return es el resultado. recorrer() los va pidiendo y cede en
# cada paso; en la PC (pytest) se recorren sin ceder.

import asyncio
import time

from motor import numeros
from motor import resultado as r
from motor.problemas import Problema

from . import catalogo, contrato, diagnostico, sello

# Cada cuánto cede el control el cálculo, en milisegundos ("ceder cada
# unos 100 ms"). La página espera señales de vida con este ritmo.
INTERVALO_MS = 100.0


# Lectura adaptativa del reloj (medida):
# en Pyodide leer el reloj pasa a JavaScript y cuesta tanto o más que un paso
# barato de un método (con núcleos rápidos, de 0,34 a 0,57 µs contra 0,44 µs
# de un paso de 10 operaciones; sin fijar los núcleos, de 2,6 a 4,8 µs contra
# 1,6 µs). Por eso
# toca() cuenta los pasos y lee el reloj cada 'salto' pasos: si entre dos
# lecturas pasó menos de LECTURA_CORTA_MS, duplica el salto (hasta
# SALTO_MAXIMO); si pasó más de LECTURA_LARGA_MS, lo vuelve a 1. Con pasos
# parejos, la cesión se atrasa a lo sumo unos 2 ms; si los pasos se vuelven
# lentos de golpe, a lo sumo SALTO_MAXIMO pasos lentos hasta la próxima
# lectura.
SALTO_MAXIMO = 64
LECTURA_CORTA_MS = 1.0
LECTURA_LARGA_MS = 10.0


def reloj_ms():
    """Reloj del worker en milisegundos: time.perf_counter. Medido:
    leerlo cuesta menos que llamar a
    performance.now de JavaScript, que pasa por el puente entre los dos
    lenguajes en cada paso (en Pyodide, perf_counter usa el mismo reloj por
    dentro)."""
    return time.perf_counter() * 1000.0


class Cancelado(Exception):
    """El usuario pidió cancelar el pedido en curso."""


class Operacion:
    """Una operación del despachador.

    calcular: corrutina (datos, cesion) → objeto de Python con el resultado
              (floats, Problemas); lee los textos del pedido con numeros.py;
    presentar: función (objeto, datos) → dict de textos para la respuesta
               (números pasados a texto con numeros.py; floats solo en
               'geometria', normalizados a [0, 1])."""

    def __init__(self, calcular, presentar):
        self.calcular = calcular
        self.presentar = presentar


# Operaciones registradas: nombre → Operacion. Las registran los módulos de
# operaciones (ui/operaciones.py) al importarse.
OPERACIONES = {}


def registrar(nombre, calcular, presentar):
    """Registra una operación con su nombre (el 'tipo' del pedido)."""
    if nombre == contrato.CANCELAR or nombre in OPERACIONES:
        raise ValueError('operación repetida o reservada')
    OPERACIONES[nombre] = Operacion(calcular, presentar)


class Cesion:
    """Punto único de cesión de un pedido.

    identificador: id del pedido; enviar: función que manda un texto a la
    página (en el worker, postMessage); reloj: función sin argumentos que da
    el tiempo en milisegundos (reloj_ms; las pruebas usan uno falso); intervalo_ms:
    cada cuánto ceder (INTERVALO_MS; con None no cede nunca: es lo que usan
    pytest y el ejecutor de casos en la PC)."""

    def __init__(self, identificador, enviar, reloj, intervalo_ms):
        self.identificador = identificador
        self.enviar = enviar
        self.reloj = reloj
        self.intervalo_ms = intervalo_ms
        # Momento de la última cesión (o del arranque del pedido).
        self.ultima = reloj() if intervalo_ms is not None else 0.0
        # Lectura adaptativa del reloj: momento de la última lectura, pasos
        # entre dos lecturas y pasos que faltan para la próxima.
        self.lectura = self.ultima
        self.salto = 1
        self.cuenta = 1
        # Lo marca recibir() cuando llega "cancelar" con este id.
        self.cancelar = False
        # Cantidad de cesiones hechas (para las mediciones).
        self.cesiones = 0

    def toca(self):
        """True si ya pasaron intervalo_ms desde la última cesión. Es el
        chequeo barato (sincrónico, sin crear una corrutina) que hace
        recorrer() en cada paso: la mayoría de los pasos solo restan 1 a la
        cuenta, y el reloj se lee cada 'salto' pasos (ver SALTO_MAXIMO)."""
        if self.intervalo_ms is None:
            return False
        self.cuenta -= 1
        if self.cuenta > 0:
            return False
        ahora = self.reloj()
        entre = ahora - self.lectura
        self.lectura = ahora
        if entre < LECTURA_CORTA_MS:
            # Lecturas muy seguidas: el próximo salto, del doble.
            if self.salto < SALTO_MAXIMO:
                self.salto = self.salto + self.salto
        elif entre > LECTURA_LARGA_MS:
            # Pasos lentos: leer en cada paso.
            self.salto = 1
        self.cuenta = self.salto
        return ahora - self.ultima >= self.intervalo_ms

    async def ceder(self, hechos, total):
        """Si toca (toca()): cede (ceder_ya). Si no, vuelve enseguida sin
        ceder. Es la forma de ceder desde un bucle propio.

        hechos, total: enteros del avance (total <= 0: no se sabe)."""
        if self.toca():
            await self.ceder_ya(hechos, total)

    async def ceder_ya(self, hechos, total):
        """Manda la señal de vida (avance si total > 0, latido si no),
        devuelve el control a JavaScript y, al volver, revisa si se pidió
        cancelar (Cancelado). Se llama cuando toca() dio True."""
        if total > 0:
            datos = {'hechos': numeros.entero_a_texto(hechos), 'total': numeros.entero_a_texto(total),
                     contrato.GEOMETRIA: {'avance': contrato.fraccion_geometrica(hechos, total)}}
            self.enviar(contrato.armar(sello.SELLO, self.identificador, contrato.AVANCE, datos))
        else:
            self.enviar(contrato.armar(sello.SELLO, self.identificador, contrato.LATIDO, {}))
        # Devuelve el control a JavaScript: ahí el worker atiende los
        # mensajes que llegaron (un "cancelar" marca self.cancelar).
        await asyncio.sleep(0)
        self.cesiones += 1
        self.ultima = self.reloj()
        self.lectura = self.ultima
        if self.cancelar:
            raise Cancelado()


def cesion_sin_ceder(identificador):
    """Cesión que nunca cede ni manda nada (pytest y ejecutor de casos)."""
    return Cesion(identificador, None, None, None)


async def recorrer(generador, cesion):
    """Pide los pasos de un método del motor (un generador) y cede cuando
    toca. Cada paso es un par (hechos, total) de enteros; el valor de return
    del generador es el resultado, que se devuelve. En cada paso solo se
    llama a cesion.toca(): la corrutina de ceder se crea solo cuando hay
    que ceder, porque crearla en cada paso costaba más que el paso de un
    método chico (medido)."""
    while True:
        try:
            hechos, total = next(generador)
        except StopIteration as fin:
            return fin.value
        if cesion.toca():
            await cesion.ceder_ya(hechos, total)


# Pedido en curso: [Cesion o None] y [tarea de asyncio o None]. Listas de un
# elemento para cambiarlas sin "global".
_en_curso = [None]
_tarea = [None]


def _respuesta_error(identificador, problema, descartar, separador):
    """Texto de una respuesta 'error' con un solo problema. descartar: True
    si la página tiene que descartar el worker y crear uno nuevo (después de
    un MemoryError)."""
    datos = {'problemas': [catalogo.a_datos(problema, separador)], 'descartar': descartar}
    return contrato.armar(sello.SELLO, identificador, contrato.ERROR, datos)


def _error_interno(causa, detalle):
    """Problema 'error interno' con su causa y el detalle para reportarlo."""
    return Problema(r.MOTIVO_CORTE, r.ERROR_INTERNO, '', {'causa': causa, 'detalle': detalle})


# Datos de la respuesta de "memoria insuficiente", armados al importar este
# módulo: si llega un MemoryError, solo falta ponerles el id y pasarlos a
# JSON (respuesta mínima, sin tabla parcial).
_MEMORIA = Problema(r.MOTIVO_CORTE, r.MEMORIA_INSUFICIENTE, '', {})
_DATOS_MEMORIA = {'problemas': [catalogo.a_datos(_MEMORIA, '.')], 'descartar': True}

# Respuesta de último recurso, si fallara armar la de un error interno: un
# texto fijo que cumple el contrato (la página lo muestra como error interno).
_ULTIMO_RECURSO = {'problemas': [{'lista': r.MOTIVO_CORTE, 'codigo': r.ERROR_INTERNO, 'variante': '',
                                  'mensaje': 'Error interno: el sitio falló al informar un error.',
                                  'sugerencia': 'Recargá la página; si se repite, reportalo.',
                                  'detalle': ''}],
                   'descartar': True}


def anunciar(enviar):
    """Manda 'listo' con las operaciones que conoce este motor (la página
    controla que estén las que necesita). Lo llama el worker al arrancar."""
    nombres = sorted(list(OPERACIONES.keys()))
    enviar(contrato.armar(sello.SELLO, '', contrato.LISTO, {'operaciones': nombres}))


def recibir(texto, enviar, reloj=reloj_ms):
    """Atiende un mensaje de la página (el worker llama esta función por
    cada uno). Si es un pedido válido, lo arranca como tarea de asyncio y
    vuelve enseguida; si es "cancelar", marca la cancelación del pedido en
    curso con ese id (se ve en la próxima cesión). Un mensaje mal formado,
    un pedido mientras hay otro en curso o una operación desconocida se
    responden con "error interno". No devuelve nada."""
    pedido, problema = contrato.leer_pedido(texto)
    if pedido is None:
        identificador, causa = problema
        enviar(_respuesta_error(identificador, _error_interno(causa, ''), False, '.'))
        return None
    identificador = pedido['id']
    if pedido['tipo'] == contrato.CANCELAR:
        actual = _en_curso[0]
        # Un "cancelar" de otro pedido (que ya terminó) se ignora.
        if actual is not None and actual.identificador == identificador:
            actual.cancelar = True
        return None
    if _en_curso[0] is not None:
        enviar(_respuesta_error(identificador, _error_interno(catalogo.CAUSA_OCUPADO, ''), False, '.'))
        return None
    if pedido['tipo'] not in OPERACIONES:
        enviar(_respuesta_error(identificador, _error_interno(catalogo.CAUSA_OPERACION, ''), False, '.'))
        return None
    cesion = Cesion(identificador, enviar, reloj, INTERVALO_MS)
    _en_curso[0] = cesion
    # Se guarda la tarea para que no la recolecte la memoria mientras corre.
    _tarea[0] = asyncio.ensure_future(atender(pedido, cesion))
    return None


async def responder(operaciones, pedido, cesion):
    """Corre un pedido ya validado con la operación de 'operaciones' (un
    dict nombre → Operacion) y devuelve el texto de su respuesta final:
    resultado, cancelado o error (memoria insuficiente o error interno).
    El sitio la usa con OPERACIONES (atender); el ejecutor de los casos,
    con sus operaciones que provocan esos errores a propósito, así el
    caso pasa por el mismo camino que un pedido de la página."""
    identificador = pedido['id']
    texto = None
    try:
        operacion = operaciones[pedido['tipo']]
        objeto = await operacion.calcular(pedido['datos'], cesion)
        texto = contrato.armar(sello.SELLO, identificador, contrato.RESULTADO,
                               operacion.presentar(objeto, pedido['datos']))
    except Cancelado:
        texto = contrato.armar(sello.SELLO, identificador, contrato.CANCELADO, {})
    except MemoryError:
        # Acá no se arma nada: mientras dura este bloque, la excepción
        # guarda los marcos del cálculo y, con ellos, la memoria que
        # reservó. La respuesta se arma después (texto sigue en None).
        pass
    except Exception as excepcion:
        try:
            texto = _respuesta_error(identificador, _error_interno(catalogo.CAUSA_EXCEPCION,
                                                                   diagnostico.detalle(excepcion)), False, '.')
        except Exception:
            texto = contrato.armar(sello.SELLO, identificador, contrato.ERROR, _ULTIMO_RECURSO)
    if texto is None:
        # MemoryError: respuesta mínima, ya armada al importar este módulo,
        # y la página descarta el worker. Después de un MemoryError, en las
        # pruebas, el pedido siguiente devolvió datos corruptos en Chromium.
        texto = contrato.armar(sello.SELLO, identificador, contrato.ERROR, _DATOS_MEMORIA)
    return texto


async def atender(pedido, cesion):
    """Corre un pedido ya validado y manda su respuesta final (responder)."""
    try:
        texto = await responder(OPERACIONES, pedido, cesion)
    finally:
        # Pase lo que pase, el worker queda libre para el pedido siguiente.
        _en_curso[0] = None
    cesion.enviar(texto)
