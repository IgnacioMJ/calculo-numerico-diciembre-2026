# test_biseccion.py — Prueba del módulo modelo de las unidades: la
# bisección (py/motor/biseccion.py), su conector (py/ui/unidad_enl.py) y lo
# común de las unidades (py/motor/iterativo.py y py/ui/vista.py).
#
# Qué verifica:
#   - la planilla de bisección (tests/referencias/
#     metodo_de_biseccion.json: x³ − 2 en [1, 2], EMA 10⁻¹⁵, "<"): las 50
#     iteraciones, celda por celda: a, x (el punto medio), b y el error bit
#     a bit; f(a), f(x) y f(b) a lo sumo a 1 ulp de x³ (la potencia de Excel
#     y la de pow no redondean igual), salvo el f(x) = 0 que Excel
#     muestra en la iteración 50 por su ajuste a cero de las restas casi
#     nulas (el valor exacto es 1,18·10⁻¹⁵; el del sitio se controla con
#     fracciones);
#     SIGO/FIN en las mismas columnas;
#   - contra una bisección independiente, escrita acá de nuevo en Python
#     común, en 300 corridas al azar (funciones con + − · /, que dan los
#     mismos bits en el intérprete y en Python): las mismas filas bit a bit,
#     la misma Observación y el mismo motivo;
#   - cada final posible: raíz exacta en un extremo, en los dos y en una
#     iteración, sin cambio de signo, fuera del dominio en un extremo,
#     desbordamiento de a + b, máximo de iteraciones (con el aviso de la
#     cota, y SIGO en la última fila: FIN es solo el criterio cumplido o la
#     raíz exacta) y los parámetros fuera de rango;
#   - el n exacto con fracciones y la diferencia entre "<" y "≤";
#   - la operación 'enl' por el despachador: la respuesta cumple el
#     contrato (geometría en [0, 1], todo lo demás texto), los problemas
#     traen su campo, y hay un paso de la animación por fila; el último
#     paso dice FIN, o que se llegó al máximo (SIGO);
#   - lo común de vista.py: listas y matrices escritas, números no finitos
#     en la tabla, el mensaje genérico y el reparto de los pasos.

import asyncio
import json
from fractions import Fraction
import os
import random
import struct

from motor import biseccion, expresiones, iterativo
from motor import resultado as r
from motor.problemas import Problema
from ui import catalogo, contrato, despachador, operaciones, vista  # noqa: F401 (registra las operaciones)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def correr(generador):
    """Recorre un método del motor y devuelve su Resultado."""
    while True:
        try:
            next(generador)
        except StopIteration as fin:
            return fin.value


def f_de(texto):
    """La expresión analizada (con punto decimal y la variable x)."""
    expresion, problema = expresiones.analizar(texto, '.', ('x',))
    assert problema is None
    return expresion


def bits(x):
    """El patrón de 64 bits de un double, en hexadecimal."""
    return struct.pack('>d', x).hex()


# ---------------------------------------------------------------------------
# La planilla de bisección
# ---------------------------------------------------------------------------

def _columnas_de_la_planilla():
    """Las columnas de la hoja de la planilla, en orden (B, C, …, AY), y sus
    celdas por fila."""
    with open(os.path.join(RAIZ, 'tests', 'referencias', 'metodo_de_biseccion.json'), encoding='utf-8') as archivo:
        hoja = json.load(archivo)['hojas'][0]
    filas = {fila['fila']: fila['celdas'] for fila in hoja['filas']}
    columnas = sorted(filas[5], key=lambda c: (len(c), c))
    return columnas, filas


# Un ulp de los números de [2, 4): la potencia x³ de la planilla (x³ ≈ 2 cerca
# de la raíz) la calculan Excel y pow sin obligación de redondear igual.
_ULP_DE_DOS = 2.0 ** -51


def test_reproduce_la_planilla():
    """a, x, b y el error, bit a bit en las 50 iteraciones (las decisiones son
    las mismas); f(a), f(x) y f(b), bit a bit o a 1 ulp de x³ (por x^3), y el
    0 de Excel en la iteración 50 contra el valor bien redondeado; el
    producto, con el mismo signo; SIGO y FIN en las mismas columnas."""
    columnas, filas = _columnas_de_la_planilla()
    ema = struct.unpack('>d', bytes.fromhex(filas[1]['D']['bits']))[0]
    resultado = correr(biseccion.biseccion(f_de('x^3 - 2'), 1.0, 2.0, ema, 100, '<'))
    assert len(resultado.filas) == len(columnas) == 50
    assert resultado.motivo_corte.codigo == r.CONVERGIO
    distintas = 0
    for k, columna in enumerate(columnas):
        fila = resultado.filas[k]

        def de_la_planilla(numero_de_fila):
            celda = filas[numero_de_fila].get(columna)
            return None if celda is None else struct.unpack('>d', bytes.fromhex(celda['bits']))[0]
        # Fila de la planilla → columna de la tabla: a, x, b y el error, exactos.
        for fila_planilla, indice in {4: 1, 5: 2, 6: 3, 11: 8}.items():
            valor = de_la_planilla(fila_planilla)
            if valor is None:
                # La planilla no tiene error en la iteración 1.
                assert fila_planilla == 11 and k == 0 and fila[indice] is None
            else:
                assert bits(fila[indice]) == bits(valor), (columna, fila_planilla)
        # f(a), f(x) y f(b): a lo sumo 1 ulp de x³.
        for fila_planilla, indice in {7: 4, 8: 5, 9: 6}.items():
            valor = de_la_planilla(fila_planilla)
            if bits(fila[indice]) != bits(valor):
                distintas += 1
                x = fila[indice - 3]
                if valor == 0.0:
                    # Excel muestra 0 en una resta casi nula (su ajuste a cero
                    # de las restas con cancelación): en la iteración 50,
                    # x³ − 2 vale exactamente 1,18·10⁻¹⁵. El sitio da x³ bien
                    # redondeado menos 2 (resta exacta), que es lo correcto.
                    assert fila[indice] == float(Fraction(x) ** 3) - 2.0 != 0.0, (columna, fila_planilla)
                else:
                    assert abs(fila[indice] - valor) <= _ULP_DE_DOS, (columna, fila_planilla)
        # El producto, con el mismo signo que el de la planilla (o 0 donde
        # Excel puso f(x) = 0).
        producto = de_la_planilla(10)
        assert fila[7] == fila[4] * fila[5]
        assert producto == 0.0 or (fila[7] < 0) == (producto < 0)
        rotulo = filas[12].get(columna, {}).get('rotulo')
        if rotulo is not None:
            assert fila[9] == rotulo, columna
    assert resultado.filas[-1][9] == iterativo.FIN
    assert distintas <= 12


# ---------------------------------------------------------------------------
# Contra una bisección independiente
# ---------------------------------------------------------------------------

def biseccion_independiente(f, a, b, ema, maximo, menor_o_igual):
    """Bisección escrita de nuevo, sin el motor: devuelve (filas, motivo).
    Las mismas reglas del sitio (extremos ya revisados por quien llama), y la
    Observación de las planillas: FIN solo con f(x) = 0 o el criterio
    cumplido; en el máximo, SIGO."""
    fa, fb = f(a), f(b)
    filas = []
    anterior = None
    for k in range(1, maximo + 1):
        x = (a + b) / 2
        fx = f(x)
        error = None if anterior is None else abs(x - anterior)
        filas.append([k, a, x, b, fa, fx, fb, fa * fx, error, 'SIGO'])
        if fx == 0:
            filas[-1][9] = 'FIN'
            return filas, r.RAIZ_EXACTA
        if error is not None and (error <= ema if menor_o_igual else error < ema):
            filas[-1][9] = 'FIN'
            return filas, r.CONVERGIO
        if k == maximo:
            return filas, r.MAXIMO_ITERACIONES
        if (fa < 0) != (fx < 0):
            b, fb = x, fx
        else:
            a, fa = x, fx
        anterior = x
    raise AssertionError('no terminó')


def test_igual_a_una_biseccion_independiente():
    azar = random.Random(20261210)
    corridas = 0
    while corridas < 300:
        # f(x) = (x − p)·(x − q)·s + t, con raíces que pueden caer o no en [a, b].
        p, q = azar.uniform(-50, 50), azar.uniform(-50, 50)
        s = azar.choice([1.0, -1.0, 0.5, 3.0])
        a = azar.uniform(-60, 60)
        b = a + azar.uniform(0.001, 80)
        texto = '(x - (' + repr(p) + '))*(x - (' + repr(q) + '))*' + repr(s) + ' + 0.25'
        def f(x):
            return (x - p) * (x - q) * s + 0.25
        if f(a) == 0 or f(b) == 0 or (f(a) < 0) == (f(b) < 0):
            continue
        ema = azar.choice([1e-3, 1e-6, 1e-10, 1e-14])
        maximo = azar.choice([5, 40, 100])
        comparacion = azar.choice(iterativo.COMPARACIONES)
        resultado = correr(biseccion.biseccion(f_de(texto), a, b, ema, maximo, comparacion))
        filas, motivo = biseccion_independiente(f, a, b, ema, maximo, comparacion == '≤')
        assert resultado.motivo_corte.codigo == motivo
        assert len(resultado.filas) == len(filas)
        for propia, otra in zip(resultado.filas, filas):
            assert propia[0] == otra[0] and propia[9] == otra[9]
            for x, y in zip(propia[1:9], otra[1:9]):
                assert (x is None and y is None) or bits(x) == bits(y)
        corridas += 1


# ---------------------------------------------------------------------------
# Finales posibles y validación
# ---------------------------------------------------------------------------

def _corrida(texto, a, b, ema=1e-6, maximo=40, comparacion='<'):
    return correr(biseccion.biseccion(f_de(texto), a, b, ema, maximo, comparacion))


def test_raiz_exacta_en_un_extremo_y_en_los_dos():
    resultado = _corrida('x - 1', 1.0, 2.0)
    assert resultado.motivo_corte.codigo == r.RAIZ_EXACTA
    assert resultado.motivo_corte.datos['en'] == 'a' and resultado.filas == []
    assert resultado.verificaciones['raiz'] == 1.0
    resultado = _corrida('(x - 1)*(x - 2)', 1.0, 2.0)
    assert resultado.motivo_corte.datos['en'] == 'a'
    assert [p.codigo for p in resultado.advertencias] == [r.DOS_EXTREMOS_RAIZ]


def test_raiz_exacta_en_una_iteracion():
    resultado = _corrida('x - 0.75', 0.0, 1.0)
    assert resultado.motivo_corte.codigo == r.RAIZ_EXACTA
    # El punto medio se llama x, como en la diapositiva (ENL, p. 14).
    assert resultado.motivo_corte.datos == {'en': 'x', 'iteracion': 2}
    assert len(resultado.filas) == 2 and resultado.filas[1][2] == 0.75
    assert resultado.filas[1][9] == iterativo.FIN and resultado.filas[0][9] == iterativo.SIGO


def test_sin_cambio_de_signo():
    resultado = _corrida('x*x + 1', -1.0, 1.0)
    assert resultado.error_validacion.codigo == r.SIN_CAMBIO_DE_SIGNO
    assert resultado.error_validacion.datos['campo'] == 'b' and resultado.filas == []


def test_fuera_del_dominio_en_un_extremo_y_en_una_iteracion():
    # Dónde se detuvo: el punto, su x y la iteración (0 antes de iterar).
    resultado = _corrida('1/(x - 1)', 1.0, 2.0)
    assert resultado.motivo_corte.codigo == r.FUERA_DEL_DOMINIO
    ver = resultado.verificaciones
    assert (ver['punto_del_corte'], ver['x_del_corte'], ver['iteracion_del_corte']) == ('a', 1.0, 0)
    resultado = _corrida('1/(x - 2)', 1.0, 2.0)
    ver = resultado.verificaciones
    assert (ver['punto_del_corte'], ver['x_del_corte'], ver['iteracion_del_corte']) == ('b', 2.0, 0)
    # En [0, 1], el punto medio de la iteración 1 es 0,5, donde 1/(x − 0,5)
    # no está definida (f(0) y f(1) tienen distinto signo).
    resultado = _corrida('1/(x - 0.5)', 0.0, 1.0)
    ver = resultado.verificaciones
    assert (ver['punto_del_corte'], ver['x_del_corte'], ver['iteracion_del_corte']) == ('x', 0.5, 1)
    assert resultado.filas == []


def test_desborda_a_mas_b():
    resultado = _corrida('x - 1.4e308', 1e308, 1.5e308)
    assert resultado.motivo_corte.codigo == r.DESBORDAMIENTO
    assert resultado.motivo_corte.variante == 'intermedios de ENL'


def test_maximo_de_iteraciones_con_el_aviso_de_la_cota():
    resultado = _corrida('x*x - 2', 1.0, 2.0, ema=1e-10, maximo=5)
    assert resultado.motivo_corte.codigo == r.MAXIMO_ITERACIONES
    # Sin converger, ninguna fila dice FIN: en las planillas, FIN es solo
    # la fila donde se cumple el criterio.
    assert len(resultado.filas) == 5
    assert [fila[9] for fila in resultado.filas] == [iterativo.SIGO] * 5
    assert [p.codigo for p in resultado.advertencias] == [r.COTA_BISECCION]
    assert resultado.advertencias[0].datos['necesarias'] == resultado.verificaciones['iteraciones_necesarias'] == 34


def test_parametros_fuera_de_rango():
    casos = [((2.0, 1.0, 1e-6, 40), iterativo.CAUSA_INTERVALO, 'b'),
             ((1.0, 2.0, 0.0, 40), iterativo.CAUSA_EMA, 'ema'),
             ((1.0, 2.0, -1e-3, 40), iterativo.CAUSA_EMA, 'ema'),
             ((1.0, 2.0, 1e-6, 0), iterativo.CAUSA_MAXIMO, 'maximo'),
             ((1.0, 2.0, 1e-6, iterativo.MAX_ITERACIONES + 1), iterativo.CAUSA_MAXIMO, 'maximo')]
    for (a, b, ema, maximo), causa, campo in casos:
        problema = _corrida('x*x - 2', a, b, ema=ema, maximo=maximo).error_validacion
        assert problema.codigo == r.FUERA_DE_RANGO and problema.variante == 'ENL'
        assert problema.datos['causa'] == causa and problema.datos['campo'] == campo


def test_n_exacto_con_fracciones():
    # (b − a)/EMA es exactamente 1024: con "<" hacen falta 11 mitades y con "≤", 10.
    assert biseccion.iteraciones_necesarias(0.0, 1.024, 1e-3, '<') == 11
    assert biseccion.iteraciones_necesarias(0.0, 1.024, 1e-3, '≤') == 10
    assert iterativo.cumple(1e-3, 1e-3, '≤') and not iterativo.cumple(1e-3, 1e-3, '<')


# ---------------------------------------------------------------------------
# La operación 'enl' por el despachador
# ---------------------------------------------------------------------------

EJEMPLO = {'separador': ',', 'metodo': 'biseccion', 'f': '500 + 20*x + 60*sen(2*pi*(x - 9)/24) - 850',
           'a': '0', 'b': '24', 'ema': '0,0001', 'maximo': '40', 'comparacion': '<'}


def _respuesta(datos):
    operacion = despachador.OPERACIONES['enl']
    objeto = asyncio.run(operacion.calcular(datos, despachador.cesion_sin_ceder('prueba')))
    return operacion.presentar(objeto, datos)


def test_la_respuesta_del_ejemplo_cumple_el_contrato():
    respuesta = _respuesta(EJEMPLO)
    assert contrato.revisar_valores(respuesta, True) is None
    assert respuesta['problemas'] == []
    assert respuesta['destacado']['estado'] == vista.OK
    assert respuesta['destacado']['valor'] == '14,523284912109375'
    tabla = respuesta['tabla']
    assert tabla['columnas'] == biseccion.COLUMNAS_BISECCION
    # Las columnas de la planilla: a, x, b, f(a), f(x), f(b), f(a)·f(x).
    assert tabla['columnas'][1:8] == ['a', 'x', 'b', 'f(a)', 'f(x)', 'f(b)', 'f(a)·f(x)']
    assert tabla['filas'][0][:4] == ['1', '0,0', '12,0', '24,0']
    assert tabla['filas'][-1][9] == 'FIN'
    # Un paso por fila, cada uno con su fila, y las formas de cada paso.
    assert [p['fila'] for p in respuesta['pasos']] == [str(i) for i in range(len(tabla['filas']))]
    assert len(respuesta['geometria']['grafico']['pasos']) == len(tabla['filas'])
    assert respuesta['grafico']['leyenda'][0] == {'texto': 'f(x)', 'clase': 'serie-1'}
    # El último paso dice FIN y no elige otro intervalo.
    assert respuesta['pasos'][-1]['texto'].endswith('. Es la última iteración (FIN).')
    assert '→' not in respuesta['pasos'][-1]['texto'] and '→' in respuesta['pasos'][0]['texto']


def test_el_maximo_sin_converger_queda_sigo():
    """Con máximo 5, la bisección del ejemplo no converge: la última fila
    queda SIGO (error > EMA), el destacado avisa que se llegó al máximo y el
    último paso lo dice, sin FIN."""
    respuesta = _respuesta(dict(EJEMPLO, maximo='5'))
    assert contrato.revisar_valores(respuesta, True) is None
    assert [fila[9] for fila in respuesta['tabla']['filas']] == ['SIGO'] * 5
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert respuesta['destacado']['detalle'].startswith('Se alcanzó el máximo de iteraciones (5)')
    ultimo = respuesta['pasos'][-1]['texto']
    assert ultimo.endswith('se llegó al máximo sin cumplir el criterio, así que la fila queda SIGO.')
    assert 'FIN' not in ultimo and '→' not in ultimo


def test_los_problemas_traen_su_campo():
    respuesta = _respuesta(dict(EJEMPLO, a='uno', maximo='4e1'))
    assert [(p['campo'], p['codigo']) for p in respuesta['problemas']] == [
        ('a', r.NUMERO_NO_VALIDO), ('maximo', r.NUMERO_NO_VALIDO)]
    assert respuesta['destacado'] is None and respuesta['tabla']['filas'] == []
    respuesta = _respuesta(dict(EJEMPLO, b='5'))
    assert [(p['campo'], p['codigo']) for p in respuesta['problemas']] == [('b', r.SIN_CAMBIO_DE_SIGNO)]
    respuesta = _respuesta(dict(EJEMPLO, f='2x'))
    assert [(p['campo'], p['codigo']) for p in respuesta['problemas']] == [('f', r.EXPRESION_NO_VALIDA)]
    respuesta = _respuesta(dict(EJEMPLO, ema='0'))
    assert respuesta['problemas'][0]['mensaje'] == 'Parámetro fuera de rango: el EMA tiene que ser mayor que 0.'


def test_el_destacado_dice_donde_se_detuvo():
    respuesta = _respuesta(dict(EJEMPLO, f='1/(x - 0,5)', a='0', b='1'))
    assert [p['codigo'] for p in respuesta['problemas']] == [r.FUERA_DEL_DOMINIO]
    assert respuesta['destacado']['estado'] == vista.ERROR
    assert respuesta['destacado']['detalle'] == ('No se pudo evaluar f en x = 0,5 (en la iteración 1). '
                                                 'El problema de arriba dice por qué.')


def test_maximo_alcanzado_da_un_aviso_en_el_destacado():
    respuesta = _respuesta(dict(EJEMPLO, maximo='3'))
    assert respuesta['destacado']['estado'] == vista.AVISO
    assert [p['codigo'] for p in respuesta['problemas']] == [r.COTA_BISECCION]


# ---------------------------------------------------------------------------
# Lo común de vista.py
# ---------------------------------------------------------------------------

def test_listas_y_matrices_escritas():
    formulario = vista.Formulario({'separador': ',', 'l': '1,5; 2\n 3', 'm': '1 2;3\n\n4,5 5 6\r\n', 'mal': '1 x 3'})
    assert formulario.lista('l') == [1.5, 2.0, 3.0]
    assert formulario.matriz('m') == [[1.0, 2.0, 3.0], [4.5, 5.0, 6.0]]
    assert not formulario.hay_problemas()
    assert formulario.lista('mal') is None
    assert [(c, p.codigo) for c, p in formulario.problemas] == [('mal', r.NUMERO_NO_VALIDO)]


def test_celdas_no_finitas_y_mensaje_generico():
    assert vista.texto_de_celda(float('inf'), ',') == '∞'
    assert vista.texto_de_celda(-float('inf'), ',') == '−∞'
    assert vista.texto_de_celda(None, ',') == '' and vista.texto_de_celda(3, ',') == '3'
    # Un ítem que ninguna unidad registra (el criterio relativo de ENL).
    clave = (r.MOTIVO_CORTE, r.DIVISOR_CERO, 'xᵣ = 0')
    assert not catalogo.tiene_mensaje(clave)
    problema = Problema(clave[0], clave[1], clave[2], {'campo': 'x0', 'x': 1.5})
    datos = vista.problema_a_datos(problema, ',')
    assert datos['mensaje'] == 'Divisor cero, xᵣ = 0 (x = 1,5).' and datos['campo'] == 'x0'


def test_reparto_de_los_pasos():
    assert vista.indices_de_pasos(3) == [0, 1, 2]
    indices = vista.indices_de_pasos(100000)
    assert len(indices) == vista.MAX_PASOS and indices[0] == 0 and indices[-1] == 99999
    assert indices == sorted(set(indices))
