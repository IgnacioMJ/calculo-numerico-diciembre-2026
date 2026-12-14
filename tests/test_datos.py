# test_datos.py — Pruebas de motor/datos.py.
#
# Qué verifica:
#   - que PCG32 (PCG-XSH-RR con la siembra de pcg32_srandom_r) dé la
#     secuencia del programa de demostración de la implementación de
#     referencia (pcg32-demo, semilla 42 y secuencia 54: "0xa15c02b7
#     0x7b47f409 0xba1d3330 0x83d2f293 0xbfa4784b 0xcbed606e"), que
#     uniforme() caiga en [0, 1) con 53 bits, y que entero_hasta() respete
#     su rango;
#   - las normales de Box-Muller contra un vector de referencia; los tipos
#     de datos y sus controles (topes, celdas vacías, reinicios, x muy
#     cercanas, matriz y vector); la lectura de los parámetros del
#     simulador, con un caso por cada control; y la serie del simulador,
#     comparada bit a bit cuando no usa funciones inexactas y con
#     tolerancia cuando las usa.

import math

import pytest

from motor import datos, inexactas, numeros
from motor import resultado as r
from motor.datos import Pcg32, SEMILLA_MAXIMA
from motor.ieee754 import ErrorDeUso, distancia_ulp


def test_secuencia_de_referencia():
    """Las seis primeras salidas de pcg32-demo con semilla 42, secuencia 54."""
    g = Pcg32(42)
    esperado = [0xa15c02b7, 0x7b47f409, 0xba1d3330, 0x83d2f293, 0xbfa4784b, 0xcbed606e]
    assert [g.siguiente_32() for _ in range(6)] == esperado


def test_uniforme_en_rango_y_con_53_bits():
    """u = k / 2**53 con k de 53 bits: en [0, 1) y múltiplo exacto de 2**-53."""
    g = Pcg32(2026)
    for _ in range(10000):
        u = g.uniforme()
        assert 0.0 <= u < 1.0
        assert (u * 2.0 ** 53) == int(u * 2.0 ** 53)


def test_entero_hasta_respeta_el_rango():
    """entero_hasta(n) da enteros de 0 a n − 1, y los recorre todos."""
    g = Pcg32(7)
    vistos = set()
    for _ in range(5000):
        k = g.entero_hasta(10)
        assert 0 <= k < 10
        vistos.add(k)
    assert vistos == set(range(10))


def test_semilla_fuera_de_rango():
    """La semilla va de 0 a 2**64 − 1; fuera de eso es un error de uso
    (la interfaz lo valida antes como "parámetro fuera de rango")."""
    Pcg32(0)
    Pcg32(SEMILLA_MAXIMA)
    with pytest.raises(ErrorDeUso):
        Pcg32(-1)
    with pytest.raises(ErrorDeUso):
        Pcg32(SEMILLA_MAXIMA + 1)


def test_misma_semilla_misma_secuencia():
    """Dos generadores con la misma semilla dan la misma secuencia."""
    a = Pcg32(123456789)
    b = Pcg32(123456789)
    assert [a.siguiente_32() for _ in range(100)] == [b.siguiente_32() for _ in range(100)]


# ---------------------------------------------------------------------------
# Box-Muller
# ---------------------------------------------------------------------------

def _leer(texto):
    """Un double escrito con 17 cifras, leído con el lector propio."""
    return numeros.leer_numero(texto, '.').valor


def test_box_muller_con_el_vector_del_plan():
    """Semilla 42: u₁ y u₂ son exactos (salen de enteros); z₀ y z₁ usan ln,
    cos y sen, así que se aceptan a 1 ulp del vector de referencia (calculado en
    CPython; en este CPython dieron los mismos bits)."""
    g = Pcg32(42)
    u = g.uniforme()
    assert u == _leer('0.6303102186438938')
    assert 1.0 - u == _leer('0.3696897813561062')
    assert g.uniforme() == _leer('0.7270080560068604')
    normales = datos.Normales(Pcg32(42))
    z0 = normales.siguiente()
    z1 = normales.siguiente()
    assert distancia_ulp(z0, _leer('-0.20309084013510822')) <= 1
    assert distancia_ulp(z1, _leer('-1.3960430574418108')) <= 1


def test_box_muller_usa_dos_uniformes_por_par():
    """Cada par consume dos uniformes, en orden: la tercera normal sale del
    tercer y el cuarto uniforme."""
    normales = datos.Normales(Pcg32(7))
    z = [normales.siguiente() for _ in range(4)]
    g = Pcg32(7)
    for _ in range(2):
        g.uniforme()
    u1 = 1.0 - g.uniforme()
    u2 = g.uniforme()
    radio = math.sqrt(-2.0 * math.log(u1))
    assert z[2] == radio * math.cos(2.0 * math.pi * u2)
    assert z[3] == radio * math.sin(2.0 * math.pi * u2)


def test_box_muller_media_y_varianza():
    """Control grueso de la distribución (semilla fija, así que no falla al
    azar): con 20.000 normales, la media queda cerca de 0 y la varianza
    cerca de 1 (el error típico de la media es 1/√20000 ≈ 0,007)."""
    normales = datos.Normales(Pcg32(2026))
    valores = [normales.siguiente() for _ in range(20000)]
    media = numeros.sumar(valores) / 20000.0
    varianza = numeros.sumar([(v - media) * (v - media) for v in valores]) / 19999.0
    assert abs(media) < 0.03
    assert abs(varianza - 1.0) < 0.05


# ---------------------------------------------------------------------------
# Tipos de datos y controles
# ---------------------------------------------------------------------------

def _columna(nombre, valores):
    """Una columna de valores medidos (sin texto original)."""
    columna = datos.Columna(nombre, '')
    for v in valores:
        columna.agregar(v, None, datos.ORIGEN_MEDIDO)
    return columna


def test_columna_guarda_texto_separador_y_origen():
    columna = datos.Columna('x', 'm')
    columna.agregar(0.5, ('0,5', ','), datos.ORIGEN_IMPORTADO)
    columna.agregar(None, None, datos.ORIGEN_MEDIDO)
    assert columna.valores == [0.5, None]
    assert columna.entradas == [('0,5', ','), None]
    assert columna.origenes == [datos.ORIGEN_IMPORTADO, datos.ORIGEN_MEDIDO]
    with pytest.raises(ErrorDeUso):
        columna.agregar(1.0, None, 'inventado')


def test_tabla_exige_columnas_del_mismo_largo():
    with pytest.raises(ErrorDeUso):
        datos.Tabla(datos.TIPO_XY, [_columna('x', [1.0, 2.0]), _columna('y', [1.0])])
    with pytest.raises(ErrorDeUso):
        datos.Tabla(datos.TIPO_XY, [_columna('x', [1.0])])
    with pytest.raises(ErrorDeUso):
        datos.Tabla('otra cosa', [_columna('x', [1.0]), _columna('y', [1.0])])


def test_topes_de_filas_y_columnas():
    """10.000 filas y 50 columnas pasan; 10.001 y 51, no."""
    tabla = datos.Tabla(datos.TIPO_XY, [_columna('x', [0.0] * datos.MAX_FILAS), _columna('y', [0.0] * datos.MAX_FILAS)])
    assert datos.revisar_topes(tabla) is None
    tabla = datos.Tabla(datos.TIPO_XY, [_columna('x', [0.0] * (datos.MAX_FILAS + 1)),
                                        _columna('y', [0.0] * (datos.MAX_FILAS + 1))])
    problema = datos.revisar_topes(tabla)
    assert problema.clave() == (r.ERROR_VALIDACION, r.FUERA_DE_RANGO, r.VARIANTE_CARGA)
    assert problema.datos == {'parametro': datos.PARAM_FILAS, 'causa': datos.CAUSA_TOPE,
                              'cantidad': datos.MAX_FILAS + 1, 'tope': datos.MAX_FILAS}
    columnas = [_columna('c' + numeros.entero_a_texto(j), [1.0]) for j in range(datos.MAX_COLUMNAS)]
    assert datos.revisar_topes(datos.Tabla(datos.TIPO_XY, columnas)) is None
    columnas.append(_columna('otra', [1.0]))
    assert datos.revisar_topes(datos.Tabla(datos.TIPO_XY, columnas)).datos['parametro'] == datos.PARAM_COLUMNAS


def test_celdas_vacias_se_marcan_sin_rellenar():
    """Se informan todas (cantidad) y se listan las primeras MAX_LISTADAS,
    por filas; los valores quedan como estaban."""
    x = _columna('x', [1.0, 2.0, None, 4.0])
    y = _columna('y', [None, 2.0, None, 4.0])
    tabla = datos.Tabla(datos.TIPO_XY, [x, y])
    problema = datos.celdas_vacias(tabla)
    assert problema.clave() == (r.ERROR_VALIDACION, r.CELDAS_VACIAS, '')
    assert problema.datos == {'cantidad': 3, 'celdas': [[1, 2], [3, 1], [3, 2]], 'nombres': ['x', 'y']}
    assert x.valores == [1.0, 2.0, None, 4.0]
    muchas = datos.Tabla(datos.TIPO_XY, [_columna('x', [None] * 30), _columna('y', [1.0] * 30)])
    problema = datos.celdas_vacias(muchas)
    assert problema.datos['cantidad'] == 30 and len(problema.datos['celdas']) == datos.MAX_LISTADAS
    assert datos.celdas_vacias(datos.Tabla(datos.TIPO_XY, [_columna('x', [1.0]), _columna('y', [2.0])])) is None


def test_reinicio_de_contador():
    """Un valor menor que el anterior no vacío es un posible reinicio;
    iguales no; las celdas vacías se saltean."""
    assert datos.reinicios_de_contador(_columna('c', [0.0, 1.0, 1.0, 5.0])) is None
    problema = datos.reinicios_de_contador(_columna('c', [0.0, 3.0, None, 2.0, 4.0, 0.5]))
    assert problema.clave() == (r.ADVERTENCIA, r.REINICIO_CONTADOR, '')
    assert problema.datos == {'columna': 'c', 'cantidad': 2, 'filas': [4, 6]}


def test_x_muy_cercanas():
    """Con rango 1, el umbral es 10⁻⁹: 0,5 y 0,5 + 10⁻¹⁰ están cerca; las x
    iguales son otro error (x repetidas) y no se informan acá."""
    cerca = numeros.leer_numero('0.5000000001', '.').valor
    problema = datos.x_muy_cercanas(_columna('x', [0.0, 0.5, 1.0, cerca]))
    assert problema.clave() == (r.ADVERTENCIA, r.X_MUY_CERCANAS, '')
    assert problema.datos['pares'] == [[2, 4]] and problema.datos['cantidad'] == 1
    assert problema.datos['umbral'] == datos.FACTOR_X_CERCANAS
    assert datos.x_muy_cercanas(_columna('x', [0.0, 0.5, 0.5, 1.0])) is None
    assert datos.x_muy_cercanas(_columna('x', [0.0, 0.25, 1.0])) is None
    assert datos.x_muy_cercanas(_columna('x', [1.0])) is None


def test_x_muy_cercanas_con_rango_que_desborda():
    """Con x cerca de ±1,7·10³⁰⁸, máx − mín desborda: el umbral se escala
    antes de restar y sigue siendo finito."""
    grande = numeros.leer_numero('1.7e308', '.').valor
    problema = datos.x_muy_cercanas(_columna('x', [-grande, grande, 0.0, 1.0]))
    assert problema is not None and math.isfinite(problema.datos['umbral'])
    assert problema.datos['pares'] == [[3, 4]]


def test_matriz_y_vector():
    assert datos.revisar_matriz_vector(datos.MatrizVector([[1.0, 2.0], [3.0, 4.0]], [1.0, 2.0])) is None
    problema = datos.revisar_matriz_vector(datos.MatrizVector([[1.0, 2.0], [3.0]], [1.0, 2.0]))
    assert problema.datos == {'parametro': datos.PARAM_SISTEMA, 'causa': datos.CAUSA_NO_CUADRADA,
                              'fila': 2, 'largo': 1, 'filas': 2}
    problema = datos.revisar_matriz_vector(datos.MatrizVector([[1.0]], [1.0, 2.0]))
    assert problema.datos['causa'] == datos.CAUSA_VECTOR_DISTINTO
    problema = datos.revisar_matriz_vector(datos.MatrizVector([], []))
    assert problema.datos['causa'] == datos.CAUSA_ENTERO_ENTRE and problema.datos['cantidad'] == 0
    n = datos.MAX_SISTEMA + 1
    problema = datos.revisar_matriz_vector(datos.MatrizVector([[1.0] * n for _ in range(n)], [1.0] * n))
    assert problema.datos['maximo'] == datos.MAX_SISTEMA
    problema = datos.revisar_matriz_vector(datos.MatrizVector([[1.0, None], [3.0, 4.0]], [1.0, None]))
    assert problema.clave() == (r.ERROR_VALIDACION, r.CELDAS_VACIAS, '')
    assert problema.datos['celdas'] == [[1, 2], [2, 3]] and problema.datos['nombres'] == ['a1', 'a2', 'b']


def test_funcion_escrita_usa_el_interprete():
    expresion, problema = datos.FuncionEscrita('t*y + 0,5', ',', ('t', 'y')).analizar()
    assert problema is None and expresion is not None
    _, problema = datos.FuncionEscrita('x +', ',', ('x',)).analizar()
    assert problema.codigo == r.EXPRESION_NO_VALIDA


# ---------------------------------------------------------------------------
# Simulador de carga
# ---------------------------------------------------------------------------

def pedido_base(**cambios):
    """Un pedido válido del simulador (textos con coma decimal), con los
    cambios dados."""
    pedido = {'puntos': '5', 't0': '0', 'paso': '1', 'unidad_t': 'min', 'unidad': 'req/s', 'base': '10',
              'tendencia': 'ninguna', 'estacionalidad': False, 'ruido': False, 'contador': False,
              'picos': [], 'huecos': []}
    for clave, valor in cambios.items():
        pedido[clave] = valor
    return pedido


def simular(pedido, separador=','):
    """Lee los parámetros y corre el simulador hasta el final. Devuelve
    (Simulacion, pasos entregados)."""
    parametros, problemas = datos.leer_parametros_carga(pedido, separador)
    assert parametros is not None, problemas
    generador = datos.simular_carga(parametros)
    pasos = []
    while True:
        try:
            pasos.append(next(generador))
        except StopIteration as fin:
            return fin.value, pasos


def columna(simulacion, nombre):
    """Los valores de la columna con ese nombre."""
    for c in simulacion.tabla.columnas:
        if c.nombre == nombre:
            return c.valores
    raise KeyError(nombre)


def test_lineal_exacta_y_sin_inexactas():
    """Sin estacionalidad, ruido ni tendencia exponencial, la serie no usa
    funciones inexactas: valor = base + pendiente·(k·Δt), con t = t₀ + k·Δt,
    comparado bit a bit."""
    antes = inexactas.contador()
    sim, pasos = simular(pedido_base(puntos='4', t0='100', paso='0,1', tendencia='lineal', pendiente='3'))
    assert inexactas.contador() == antes
    assert pasos == [(1, 4), (2, 4), (3, 4), (4, 4)]
    paso = _leer('0.1')
    assert columna(sim, 't') == [100.0 + k * paso for k in range(4)]
    assert columna(sim, 'valor') == [10.0 + 3.0 * (k * paso) for k in range(4)]
    tabla = sim.tabla
    assert tabla.tipo == datos.TIPO_SERIE and sim.problema is None
    assert tabla.columnas[0].unidad == 'min' and tabla.columnas[1].unidad == 'req/s'
    assert tabla.columnas[1].origenes == [datos.ORIGEN_SIMULADO] * 4
    assert tabla.columnas[1].entradas == [None] * 4
    assert tabla.columnas[1].procedencias[datos.ORIGEN_SIMULADO]['pendiente'] == '3'


def test_exponencial_con_tolerancia():
    """base·e^(tasa·d): usa exp, así que se compara a 1 ulp de math.exp."""
    sim, _ = simular(pedido_base(tendencia='exponencial', tasa='0,5'))
    esperado = [10.0 * math.exp(0.5 * k) for k in range(5)]
    for a, b in zip(columna(sim, 'valor'), esperado):
        assert distancia_ulp(a, b) <= 1


def test_estacionalidad_diaria_segun_la_unidad():
    """Con t en horas el período es 24: en t = 6 (un cuarto de día) el seno
    vale 1 y en t = 12, 0 (a la precisión de sin). En minutos, 1440."""
    sim, _ = simular(pedido_base(puntos='3', paso='6', unidad_t='h', estacionalidad=True,
                                 amplitud='2', fase='0'))
    valores = columna(sim, 'valor')
    assert valores[0] == 10.0
    assert abs(valores[1] - 12.0) <= 4e-15 * 12.0
    assert abs(valores[2] - 10.0) <= 4e-15 * 12.0
    sim, _ = simular(pedido_base(puntos='2', paso='360', unidad_t='min', estacionalidad=True,
                                 amplitud='2', fase='0'))
    assert abs(columna(sim, 'valor')[1] - 12.0) <= 4e-15 * 12.0
    # La fase corre la onda: con fase 6 h, el máximo pasa a t = 12.
    sim, _ = simular(pedido_base(puntos='3', paso='6', unidad_t='h', estacionalidad=True,
                                 amplitud='2', fase='6'))
    assert abs(columna(sim, 'valor')[2] - 12.0) <= 4e-15 * 12.0


def test_ruido_con_la_semilla():
    """valor = base + σ·z, con las normales de Box-Muller en orden; la misma
    semilla da la misma serie, y otra semilla, otra."""
    sim, _ = simular(pedido_base(puntos='4', ruido=True, desvio='2', semilla='42'))
    normales = datos.Normales(Pcg32(42))
    assert columna(sim, 'valor') == [10.0 + 2.0 * normales.siguiente() for _ in range(4)]
    otra, _ = simular(pedido_base(puntos='4', ruido=True, desvio='2', semilla='42'))
    assert columna(otra, 'valor') == columna(sim, 'valor')
    distinta, _ = simular(pedido_base(puntos='4', ruido=True, desvio='2', semilla='43'))
    assert columna(distinta, 'valor') != columna(sim, 'valor')


def test_picos_rectangulares():
    """Un pico suma su altura en [inicio, inicio + duración): t = 2 y 3 con
    inicio 2 y duración 2; t = 4 ya no. Dos picos superpuestos se suman."""
    sim, _ = simular(pedido_base(puntos='6', picos=[{'inicio': '2', 'duracion': '2', 'altura': '5'},
                                                    {'inicio': '3', 'duracion': '0,5', 'altura': '-1'}]))
    assert columna(sim, 'valor') == [10.0, 10.0, 15.0, 14.0, 10.0, 10.0]


def test_huecos_dejan_celdas_vacias():
    """Un hueco [desde, hasta] (cerrado) deja vacías esas filas en el valor y
    en el contador; t sigue. Los controles de la tabla los marcan."""
    sim, _ = simular(pedido_base(puntos='5', huecos=[{'desde': '1', 'hasta': '2'}], contador=True))
    assert columna(sim, 't') == [0.0, 1.0, 2.0, 3.0, 4.0]
    assert columna(sim, 'valor') == [10.0, None, None, 10.0, 10.0]
    # La tasa sigue contando durante el hueco: en t = 3 ya se contaron 3 minutos.
    assert columna(sim, 'contador') == [0.0, None, None, 30.0, 40.0]
    problema = datos.celdas_vacias(sim.tabla)
    assert problema.datos['celdas'] == [[2, 2], [2, 3], [3, 2], [3, 3]]


def test_contador_con_reinicios():
    """Cₖ = Cₖ₋₁ + valorₖ₋₁·Δt, y vuelve a 0 en la primera fila con t ≥ un
    reinicio; el control de la tabla avisa ese posible reinicio."""
    sim, _ = simular(pedido_base(puntos='6', paso='2', tendencia='lineal', pendiente='1', contador=True,
                                 reinicios=['5', '5,5']))
    assert columna(sim, 'valor') == [10.0, 12.0, 14.0, 16.0, 18.0, 20.0]
    assert columna(sim, 'contador') == [0.0, 20.0, 44.0, 0.0, 32.0, 68.0]
    problema = datos.reinicios_de_contador(sim.tabla.columnas[2])
    assert problema.datos['filas'] == [4]


def test_contador_con_tasa_negativa_se_corta():
    """Un contador no baja solo: una tasa negativa corta con "parámetro
    fuera de rango" (no se recorta en silencio)."""
    parametros, _ = datos.leer_parametros_carga(pedido_base(base='1', contador=True,
                                                            picos=[{'inicio': '3', 'duracion': '1',
                                                                    'altura': '-2'}]), ',')
    generador = datos.simular_carga(parametros)
    filas = 0
    while True:
        try:
            next(generador)
            filas += 1
        except StopIteration as fin:
            simulacion = fin.value
            break
    assert filas == 3 and simulacion.tabla is None
    assert simulacion.problema.clave() == (r.ERROR_VALIDACION, r.FUERA_DE_RANGO, r.VARIANTE_CARGA)
    assert simulacion.problema.datos == {'parametro': datos.PARAM_SERIE, 'causa': datos.CAUSA_TASA_NEGATIVA,
                                         'fila': 4, 't': 3.0, 'valor': -1.0}


@pytest.mark.parametrize('cambios, componente, fila', [
    ({'t0': '1e308', 'paso': '1e308'}, datos.COMPONENTE_T, 2),
    ({'tendencia': 'exponencial', 'tasa': '800'}, datos.COMPONENTE_TENDENCIA, 2),
    ({'tendencia': 'lineal', 'pendiente': '1e308', 'paso': '1e300'}, datos.COMPONENTE_TENDENCIA, 2),
    ({'base': '1e308', 'picos': [{'inicio': '0', 'duracion': '1', 'altura': '1e308'}]},
     datos.COMPONENTE_VALOR, 1),
    ({'base': '1e300', 'paso': '1e300', 'contador': True}, datos.COMPONENTE_CONTADOR, 2),
])
def test_desbordamientos(cambios, componente, fila):
    """Cada componente que puede dejar de ser finito corta con
    "desbordamiento o resultado no numérico" (variante del simulador)."""
    sim, _ = simular(pedido_base(**cambios))
    assert sim.tabla is None
    assert sim.problema.clave() == (r.MOTIVO_CORTE, r.DESBORDAMIENTO, r.VARIANTE_SIMULADOR)
    assert sim.problema.datos['componente'] == componente and sim.problema.datos['fila'] == fila


def test_angulo_de_la_estacionalidad_siempre_finito():
    """Con la fase más negativa posible y el mayor |t| que admiten la
    resolución y el paso menor que medio día, el ángulo sigue siendo finito
    (por eso no hay control de desborde para él, ver simular_carga)."""
    for t0, paso, unidad in (('0', '6', 'h'), ('4e16', '43000', 's'), ('-4e16', '43000', 's')):
        sim, _ = simular(pedido_base(t0=t0, paso=paso, unidad_t=unidad, estacionalidad=True, amplitud='1',
                                     fase='-1,7976931348623157e308'))
        assert sim.problema is None
        assert all(math.isfinite(v) for v in columna(sim, 'valor'))


@pytest.mark.parametrize('cambios, campo, parametro', [
    ({'picos': [{'inicio': '0', 'duracion': '1', 'altura': '1'}, {'inicio': '2,5', 'duracion': '0,1', 'altura': '1'}]},
     'picos.2.inicio', datos.PARAM_PICO),
    ({'picos': [{'inicio': '5', 'duracion': '1', 'altura': '1'}]}, 'picos.1.inicio', datos.PARAM_PICO),
    ({'huecos': [{'desde': '2,2', 'hasta': '2,8'}]}, 'huecos.1.desde', datos.PARAM_HUECO),
    ({'huecos': [{'desde': '-3', 'hasta': '-1'}]}, 'huecos.1.desde', datos.PARAM_HUECO),
    ({'contador': True, 'reinicios': ['0']}, 'reinicios.1', datos.PARAM_REINICIO),
    ({'contador': True, 'reinicios': ['2', '4,5']}, 'reinicios.2', datos.PARAM_REINICIO),
])
def test_componentes_sin_efecto(cambios, campo, parametro):
    """Un pico o un hueco que no cae en ninguna fila, o un reinicio que no cae
    en una fila después de la primera, no tendría efecto: se informa con su
    campo. t va de 0 a 4."""
    sim, _ = simular(pedido_base(**cambios))
    assert sim.tabla is None and sim.campo == campo
    assert sim.problema.datos == {'parametro': parametro, 'causa': datos.CAUSA_SIN_FILAS,
                                  'indice': int(campo.split('.')[1]), 'primero': 0.0, 'ultimo': 4.0}


def test_componentes_con_efecto_en_el_borde():
    """El borde cuenta: un pico que empieza en el último t, un hueco de un
    solo instante y un reinicio en el último t tienen efecto."""
    sim, _ = simular(pedido_base(picos=[{'inicio': '4', 'duracion': '1', 'altura': '1'}],
                                 huecos=[{'desde': '2', 'hasta': '2'}], contador=True, reinicios=['4']))
    assert sim.problema is None
    assert columna(sim, 'valor') == [10.0, 10.0, None, 10.0, 11.0]
    assert columna(sim, 'contador') == [0.0, 10.0, None, 30.0, 0.0]


def test_paso_sin_resolucion():
    """8·u·máx|t| > 10⁻³·Δt: con t₀ = 10¹⁶ y Δt = 1 los t se repetirían.
    Las marcas de tiempo Unix en segundos con Δt = 60 s sí tienen resolución."""
    problemas = _errores(pedido_base(t0='1e16'))
    assert problemas == [('paso', r.FUERA_DE_RANGO, datos.CAUSA_SIN_RESOLUCION)]
    sim, _ = simular(pedido_base(t0='1700000000', paso='60', unidad_t='s'))
    assert sim.problema is None
    t = columna(sim, 't')
    assert all(t[k + 1] - t[k] == 60.0 for k in range(4))


def test_paso_menor_que_medio_dia_con_estacionalidad():
    """Con estacionalidad diaria, Δt tiene que ser menor que medio día."""
    base = {'estacionalidad': True, 'amplitud': '1', 'fase': '0'}
    for paso, unidad in (('12', 'h'), ('720', 'min'), ('43200', 's'), ('100', 'h')):
        problemas = _errores(pedido_base(paso=paso, unidad_t=unidad, **base))
        assert problemas == [('paso', r.FUERA_DE_RANGO, datos.CAUSA_SUBMUESTREO)]
    sim, _ = simular(pedido_base(paso='11,99', unidad_t='h', **base))
    assert sim.problema is None
    # Sin estacionalidad, un paso de un día es válido.
    sim, _ = simular(pedido_base(paso='24', unidad_t='h'))
    assert sim.problema is None


def test_procedencia_solo_con_lo_que_se_uso():
    """La procedencia guarda los textos que se usaron, no los que la opción
    elegida no lee (una semilla sin ruido, una pendiente sin tendencia)."""
    sim, _ = simular(pedido_base(pendiente='basura', semilla='-5', tasa='1'))
    procedencia = sim.tabla.columnas[1].procedencias[datos.ORIGEN_SIMULADO]
    assert 'semilla' not in procedencia and 'pendiente' not in procedencia and 'tasa' not in procedencia
    assert procedencia['base'] == '10' and procedencia['tendencia'] == 'ninguna'
    sim, _ = simular(pedido_base(ruido=True, desvio='1', semilla='7'))
    assert sim.tabla.columnas[1].procedencias[datos.ORIGEN_SIMULADO]['semilla'] == '7'


def _errores(pedido, separador=','):
    """[(campo, código, causa)] de la lectura de un pedido que no se simula."""
    parametros, problemas = datos.leer_parametros_carga(pedido, separador)
    assert parametros is None
    return [(campo, p.codigo, p.datos.get('causa')) for campo, p in problemas if p.lista != r.ADVERTENCIA]


@pytest.mark.parametrize('cambios, esperado', [
    ({'puntos': '1'}, ('puntos', r.FUERA_DE_RANGO, datos.CAUSA_ENTERO_ENTRE)),
    ({'puntos': '10001'}, ('puntos', r.FUERA_DE_RANGO, datos.CAUSA_ENTERO_ENTRE)),
    ({'puntos': '5,0'}, ('puntos', r.NUMERO_NO_VALIDO, numeros.CAUSA_NO_ENTERO)),
    ({'t0': 'abc'}, ('t0', r.NUMERO_NO_VALIDO, numeros.CAUSA_CARACTER)),
    ({'paso': '0'}, ('paso', r.FUERA_DE_RANGO, datos.CAUSA_POSITIVO)),
    ({'paso': '-1'}, ('paso', r.FUERA_DE_RANGO, datos.CAUSA_POSITIVO)),
    ({'base': '1.5'}, ('base', r.NUMERO_NO_VALIDO, numeros.CAUSA_CARACTER)),
    ({'estacionalidad': True, 'amplitud': '-1', 'fase': '0'},
     ('amplitud', r.FUERA_DE_RANGO, datos.CAUSA_NO_NEGATIVO)),
    ({'ruido': True, 'desvio': '-0,1', 'semilla': '1'}, ('desvio', r.FUERA_DE_RANGO, datos.CAUSA_NO_NEGATIVO)),
    ({'ruido': True, 'desvio': '1', 'semilla': '18446744073709551616'},
     ('semilla', r.FUERA_DE_RANGO, datos.CAUSA_ENTERO_ENTRE)),
    ({'ruido': True, 'desvio': '1', 'semilla': '-1'}, ('semilla', r.FUERA_DE_RANGO, datos.CAUSA_ENTERO_ENTRE)),
    ({'picos': [{'inicio': '1', 'duracion': '0', 'altura': '1'}]},
     ('picos.1.duracion', r.FUERA_DE_RANGO, datos.CAUSA_POSITIVO)),
    ({'picos': [{'inicio': '1e308', 'duracion': '1e308', 'altura': '1'}]},
     ('picos.1.duracion', r.FUERA_DE_RANGO, datos.CAUSA_FIN_NO_FINITO)),
    ({'picos': [{'inicio': '0', 'duracion': '1', 'altura': '1'}] * 101},
     ('picos', r.FUERA_DE_RANGO, datos.CAUSA_TOPE)),
    ({'huecos': [{'desde': '3', 'hasta': '2'}]}, ('huecos.1.hasta', r.FUERA_DE_RANGO, datos.CAUSA_HUECO_INVERTIDO)),
    ({'huecos': [{'desde': '0', 'hasta': '1'}] * 101}, ('huecos', r.FUERA_DE_RANGO, datos.CAUSA_TOPE)),
    ({'contador': True, 'reinicios': ['1'] * 101}, ('reinicios', r.FUERA_DE_RANGO, datos.CAUSA_TOPE)),
    ({'contador': True, 'reinicios': ['-']}, ('reinicios.1', r.NUMERO_NO_VALIDO, numeros.CAUSA_SIN_CIFRAS)),
    ({'unidad': 'u' * (numeros.MAX_CARACTERES + 1)}, ('unidad', r.FUERA_DE_RANGO, numeros.CAUSA_LARGO)),
])
def test_parametros_fuera_de_rango_o_no_validos(cambios, esperado):
    assert _errores(pedido_base(**cambios)) == [esperado]


def test_se_juntan_todos_los_errores():
    """La lectura no se corta en el primer error: informa cada campo."""
    assert [campo for campo, _, _ in _errores(pedido_base(puntos='0', paso='0', base='x'))] == \
        ['puntos', 'paso', 'base']


def test_campos_que_no_se_usan_no_se_leen():
    """Con tendencia "ninguna" no se mira la pendiente, y sin ruido no se
    mira la semilla."""
    sim, _ = simular(pedido_base(pendiente='basura', semilla='-5'))
    assert sim.problema is None


def test_los_avisos_no_impiden_simular():
    """Un borde quitado o un número leído como 0 son avisos: se simula y
    los avisos vuelven con su campo."""
    parametros, problemas = datos.leer_parametros_carga(pedido_base(base=' 10', t0='1e-400'), ',')
    assert parametros is not None
    assert [(campo, p.codigo) for campo, p in problemas] == [('t0', r.LEIDO_COMO_CERO), ('base', r.BORDES_QUITADOS)]


def test_opciones_fuera_de_la_lista_son_error_de_programacion():
    """La página elige unidad, tendencia y booleanos de listas cerradas: otra
    cosa es un error de programación (ValueError → "error interno")."""
    for cambios in ({'unidad_t': 'd'}, {'tendencia': 'cuadrática'}, {'ruido': 'sí'}, {'picos': 'ninguno'},
                    {'picos': ['1']}, {'base': 10}):
        with pytest.raises(ValueError):
            datos.leer_parametros_carga(pedido_base(**cambios), ',')
    with pytest.raises(ErrorDeUso):
        datos.leer_parametros_carga(pedido_base(), ';')


def test_diez_mil_puntos_con_todo():
    """El tope de filas (10.000) con todos los componentes: corre, entrega
    un paso por fila y la serie no tiene valores no finitos."""
    pedido = pedido_base(puntos='10000', paso='1', tendencia='lineal', pendiente='0,001', estacionalidad=True,
                         amplitud='3', fase='0', ruido=True, desvio='0,5', semilla='42', contador=True,
                         picos=[{'inicio': '100', 'duracion': '10', 'altura': '20'}],
                         huecos=[{'desde': '500', 'hasta': '510'}], reinicios=['5000'])
    sim, pasos = simular(pedido)
    assert len(pasos) == 10000 and pasos[9999] == (10000, 10000)
    for c in sim.tabla.columnas:
        assert len(c.valores) == 10000
        assert all(v is None or math.isfinite(v) for v in c.valores)
    assert datos.celdas_vacias(sim.tabla).datos['cantidad'] == 22


# ---------------------------------------------------------------------------
# Lectura de una tabla escrita o pegada
# ---------------------------------------------------------------------------

def columnas_de_texto(*columnas, origen='medido'):
    """Columnas del pedido: (nombre, contador, celdas)."""
    return [{'nombre': n, 'unidad': 'u', 'contador': c, 'celdas': celdas, 'origenes': [origen] * len(celdas)}
            for n, c, celdas in columnas]


def leer(columnas, separador=',', tipo=datos.TIPO_SERIE):
    """Corre leer_tabla hasta el final: (LecturaDeTabla, pasos)."""
    generador = datos.leer_tabla(columnas, separador, tipo)
    pasos = []
    while True:
        try:
            pasos.append(next(generador))
        except StopIteration as fin:
            return fin.value, pasos


def test_leer_tabla_guarda_texto_separador_y_origen():
    lectura, pasos = leer(columnas_de_texto(('t', False, ['0', '0,5']), ('v', False, ['1e3', '  ']),
                                            origen='importado'))
    assert pasos == [(1, 2), (2, 2)]
    t, v = lectura.tabla.columnas
    assert t.valores == [0.0, 0.5] and v.valores == [1000.0, None]
    assert t.entradas == [('0', ','), ('0,5', ',')] and v.entradas == [('1e3', ','), None]
    assert v.origenes == ['importado', 'importado'] and t.unidad == 'u'
    assert [p.codigo for p in lectura.controles] == [r.CELDAS_VACIAS]


def test_leer_tabla_con_punto_decimal():
    lectura, _ = leer(columnas_de_texto(('t', False, ['0.5']), ('v', False, ['1,5'])), separador='.')
    assert lectura.tabla.columnas[0].valores == [0.5] and lectura.tabla.columnas[1].valores == [None]
    assert [(f, c, p.codigo) for f, c, p in lectura.problemas] == [(1, 2, r.NUMERO_NO_VALIDO)]


def test_leer_tabla_lista_primero_los_errores():
    """Con 30 avisos antes de un error, el error se lista igual (primero) y
    los avisos se listan hasta MAX_LISTADAS."""
    lectura, _ = leer(columnas_de_texto(('t', False, [' 1'] * 30 + ['1']), ('v', False, ['1'] * 30 + ['x'])))
    assert lectura.problemas[0][:2] == (31, 2) and lectura.problemas[0][2].codigo == r.NUMERO_NO_VALIDO
    assert len(lectura.problemas) == 1 + datos.MAX_LISTADAS and lectura.omitidos == 30 - datos.MAX_LISTADAS


def test_leer_tabla_lista_hasta_max_listadas():
    """Con 30 celdas no numéricas se listan MAX_LISTADAS y se cuentan las
    demás; el control de celdas vacías las cuenta todas."""
    lectura, _ = leer(columnas_de_texto(('t', False, ['1'] * 30), ('v', False, ['x'] * 30)))
    assert len(lectura.problemas) == datos.MAX_LISTADAS and lectura.omitidos == 30 - datos.MAX_LISTADAS
    assert lectura.controles[0].datos['cantidad'] == 30


def test_leer_tabla_controla_los_topes_antes_de_leer():
    """Con más de MAX_FILAS filas no se lee ninguna (ni se entrega un paso)."""
    filas = datos.MAX_FILAS + 1
    lectura, pasos = leer(columnas_de_texto(('t', False, ['1'] * filas), ('v', False, ['1'] * filas)))
    assert pasos == [] and lectura.tabla is None
    assert [(f, c, p.datos['parametro']) for f, c, p in lectura.problemas] == [(0, 0, datos.PARAM_FILAS)]
    lectura, pasos = leer(columnas_de_texto(*[('c', False, ['1'])] * (datos.MAX_COLUMNAS + 1)))
    assert pasos == [] and lectura.problemas[0][2].datos['parametro'] == datos.PARAM_COLUMNAS
    largo = 'n' * (numeros.MAX_CARACTERES + 1)
    lectura, pasos = leer(columnas_de_texto(('t', False, ['1']), (largo, False, ['1'])))
    assert pasos == [] and [(f, c, p.variante) for f, c, p in lectura.problemas] == [(0, 2, r.VARIANTE_LARGO)]


def test_leer_tabla_controles_de_contador_y_x():
    lectura, _ = leer(columnas_de_texto(('x', False, ['0', '1', '1,0000000001']), ('c', True, ['3', '1', '2'])),
                      tipo=datos.TIPO_XY)
    assert [p.codigo for p in lectura.controles] == [r.REINICIO_CONTADOR, r.X_MUY_CERCANAS]
    # En una serie no se controla "x muy cercanas" (t no es una abscisa de interpolación).
    lectura, _ = leer(columnas_de_texto(('t', False, ['0', '1', '1,0000000001']), ('v', False, ['3', '1', '2'])))
    assert lectura.controles == []


@pytest.mark.parametrize('columnas', [
    'no es lista',
    columnas_de_texto(('t', False, ['1'])),
    columnas_de_texto(('t', False, ['1']), ('v', False, ['1', '2'])),
    columnas_de_texto(('t', 'no', ['1']), ('v', False, ['1'])),
    [{'nombre': 't', 'unidad': '', 'contador': False, 'celdas': ['1'], 'origenes': []},
     {'nombre': 'v', 'unidad': '', 'contador': False, 'celdas': ['1'], 'origenes': ['medido']}],
    columnas_de_texto(('t', False, ['1']), ('v', False, ['1']), origen='inventado'),
    columnas_de_texto(('t', False, [1]), ('v', False, ['1'])),
])
def test_leer_tabla_forma_no_valida_es_error_de_programacion(columnas):
    with pytest.raises(ValueError):
        leer(columnas)
