# test_catalogo.py — Prueba del catálogo de mensajes.
#
# Qué verifica:
#   - que cada ítem de las listas cerradas de una fase cerrada
#     (tests/fases.py) tenga su texto en py/ui/catalogo.py, y que el
#     catálogo no tenga ítems que no están en el registro;
#   - que cada causa (CAUSA_*) y cada operación (OPERACION_* y las binarias)
#     que da el motor tenga su texto: para cada una hay una entrada real que
#     la produce, y la prueba falla si aparece una causa nueva sin entrada;
#   - que los números de los mensajes salgan de los datos del Problema
#     (topes y posiciones) y con el separador de la página, nunca escritos
#     a mano en el texto (por ejemplo, el tope 1000 repetido);
#   - lo mismo con la carga de datos: cada causa, parámetro y
#     componente de motor/datos.py, desde una entrada real;
#   - que todos los casos de tests/casos/ se presenten sin errores.

import asyncio
import glob
import json
import os

import pytest

from fases import FASES_CERRADAS
from motor import archivo_csv, datos, expresiones, numeros
from motor import resultado as r
from motor.problemas import Problema
from ui import catalogo, contrato, despachador, operaciones  # noqa: F401 (registra las operaciones)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _constantes(modulo, prefijo):
    """Valores de las constantes de un módulo cuyo nombre empieza con el prefijo."""
    return {getattr(modulo, nombre) for nombre in dir(modulo) if nombre.startswith(prefijo)}


def _texto_completo(problema, separador=','):
    """Mensaje y sugerencia de un Problema, controlando que no estén vacíos."""
    texto = catalogo.mensaje(problema, separador)
    assert texto.mensaje != ''
    assert texto.mensaje[-1] == '.'
    return texto


# ---------------------------------------------------------------------------
# Ítems de las listas cerradas
# ---------------------------------------------------------------------------

def test_items_de_fases_cerradas_tienen_texto():
    claves = set(catalogo.claves_con_mensaje())
    faltan = [item.clave() for item in r.REGISTRO if item.fase in FASES_CERRADAS and item.clave() not in claves]
    assert faltan == []


def test_catalogo_solo_tiene_items_registrados():
    registrados = {item.clave() for item in r.REGISTRO}
    assert [clave for clave in catalogo.claves_con_mensaje() if clave not in registrados] == []


def test_separador_no_valido():
    problema = Problema(r.ADVERTENCIA, r.CERO_A_LA_CERO, '', {})
    with pytest.raises(ValueError):
        catalogo.mensaje(problema, ';')


def test_item_sin_texto_es_un_error():
    """Un ítem que el catálogo no conoce da KeyError (el despachador lo
    informa como "error interno")."""
    with pytest.raises(KeyError):
        catalogo.mensaje(Problema(r.ERROR_VALIDACION, r.N_IMPAR, '', {}), ',')


# ---------------------------------------------------------------------------
# Causas y operaciones del motor: una entrada real para cada una
# ---------------------------------------------------------------------------

# Causa de numeros.py → (texto, separador). CAUSA_NO_ENTERO va con leer_entero.
ENTRADAS_NUMERO = {
    numeros.CAUSA_SIN_CIFRAS: ('-', ','),
    numeros.CAUSA_EXPONENTE_SIN_CIFRAS: ('1e', ','),
    numeros.CAUSA_CARACTER: ('1.234,5', ','),
    numeros.CAUSA_NO_FINITO: ('1,8e308', ','),
    numeros.CAUSA_NO_ENTERO: ('4e1', None),
    numeros.CAUSA_LARGO: ('1' * (numeros.MAX_CARACTERES + 1), ','),
}

# Causa de expresiones.py → texto (con separador coma y la variable x).
ENTRADAS_EXPRESION = {
    expresiones.CAUSA_DOS_SEPARADORES: '1,2,3',
    expresiones.CAUSA_LITERAL: '1e400',
    expresiones.CAUSA_NOMBRE: 'y',
    expresiones.CAUSA_PUNTO_Y_COMA: 'sin(1;2)',
    expresiones.CAUSA_OTRO_SEPARADOR: '1.5',
    expresiones.CAUSA_SEPARADOR_SOLO: 'x+,',
    expresiones.CAUSA_CARACTER: 'x#2',
    expresiones.CAUSA_LARGO: 'x+' * (expresiones.MAX_CARACTERES // 2) + 'x',
    expresiones.CAUSA_VACIA: '   ',
    expresiones.CAUSA_SIN_ARGUMENTO: 'sin x',
    expresiones.CAUSA_CIERRE_SIN_OPERANDO: '(x+)',
    expresiones.CAUSA_CIERRE_SIN_ABRIR: 'x)',
    expresiones.CAUSA_OPERADOR_SIN_OPERANDO: '*x',
    expresiones.CAUSA_ANIDAMIENTO: '(' * (expresiones.MAX_ANIDAMIENTO + 1) + 'x' + ')' * (expresiones.MAX_ANIDAMIENTO + 1),
    expresiones.CAUSA_TERMINA_SIN_OPERANDO: 'x+',
    expresiones.CAUSA_SIN_CERRAR: '(x',
    expresiones.CAUSA_FALTA_OPERADOR: '2x',
}

# Operación que corta la evaluación → (expresión, valor de x como texto).
ENTRADAS_OPERACION = {
    expresiones.OPERACION_DIVISION_POR_CERO: ('1/x', '0'),
    expresiones.OPERACION_BASE_NEGATIVA: ('(-8)^(1/3)', '0'),
    expresiones.OPERACION_CERO_A_NEGATIVO: ('x^(-1)', '0'),
    expresiones.OPERACION_LOGARITMO: ('ln(x)', '-1'),
    expresiones.OPERACION_RAIZ: ('raiz(x)', '-4'),
    expresiones.OPERACION_FUNCION: ('exp(x)', '710'),
    'suma': ('x+x', '1e308'),
    'resta': ('-x-x', '1e308'),
    'producto': ('x*x', '1e200'),
    'cociente': ('x/(1/x)', '1e300'),
    'potencia': ('x^2', '1e200'),
}


def test_hay_una_entrada_para_cada_causa_y_operacion():
    """Si el motor agrega una causa u operación, hay que agregar su entrada
    acá (y su texto al catálogo)."""
    assert set(ENTRADAS_NUMERO) == _constantes(numeros, 'CAUSA_')
    assert set(ENTRADAS_EXPRESION) == _constantes(expresiones, 'CAUSA_')
    binarias = {'suma', 'resta', 'producto', 'cociente', 'potencia'}
    assert set(ENTRADAS_OPERACION) == _constantes(expresiones, 'OPERACION_') | binarias


@pytest.mark.parametrize('causa', sorted(ENTRADAS_NUMERO))
def test_causas_de_numeros(causa):
    texto, separador = ENTRADAS_NUMERO[causa]
    lectura = numeros.leer_entero(texto) if separador is None else numeros.leer_numero(texto, separador)
    assert lectura.problema.datos['causa'] == causa
    for separador_pagina in numeros.SEPARADORES:
        _texto_completo(lectura.problema, separador_pagina)


@pytest.mark.parametrize('causa', sorted(ENTRADAS_EXPRESION))
def test_causas_de_expresiones(causa):
    expresion, problema = expresiones.analizar(ENTRADAS_EXPRESION[causa], ',', ('x',))
    assert expresion is None and problema.datos['causa'] == causa
    texto = _texto_completo(problema)
    # Toda "expresión no válida" lleva una sugerencia.
    if problema.codigo == r.EXPRESION_NO_VALIDA:
        assert texto.sugerencia != ''


@pytest.mark.parametrize('operacion', sorted(ENTRADAS_OPERACION))
def test_operaciones_de_la_evaluacion(operacion):
    texto, x = ENTRADAS_OPERACION[operacion]
    expresion, problema = expresiones.analizar(texto, ',', ('x',))
    assert problema is None
    evaluacion = expresiones.evaluar(expresion, {'x': numeros.leer_numero(x, ',').valor})
    assert evaluacion.problema.datos['operacion'] == operacion
    mensaje = _texto_completo(evaluacion.problema)
    assert mensaje.sugerencia != ''


# ---------------------------------------------------------------------------
# Los números salen de los datos, con el separador de la página
# ---------------------------------------------------------------------------

def test_tope_de_largo_sale_de_los_datos():
    """El tope no está escrito en el catálogo: con otro tope en los datos,
    el mensaje dice ese otro."""
    problema = Problema(r.ERROR_VALIDACION, r.FUERA_DE_RANGO, r.VARIANTE_LARGO,
                        {'causa': numeros.CAUSA_LARGO, 'tope': 7, 'largo': 8})
    texto = catalogo.mensaje(problema, ',')
    assert 'tiene 8 caracteres y el máximo es 7' in texto.mensaje
    assert numeros.entero_a_texto(numeros.MAX_CARACTERES) not in texto.mensaje + texto.sugerencia


def test_tope_de_anidamiento_sale_de_los_datos():
    problema = Problema(r.ERROR_VALIDACION, r.EXPRESION_NO_VALIDA, '',
                        {'causa': expresiones.CAUSA_ANIDAMIENTO, 'tope': 3, 'posicion': 4})
    texto = catalogo.mensaje(problema, ',')
    assert texto.mensaje.startswith('Expresión no válida en la posición 4: anidamiento mayor que el máximo (3)')


def test_posicion_y_separador_de_miles():
    lectura = numeros.leer_numero('1.234,5', ',')
    texto = catalogo.mensaje(lectura.problema, ',')
    assert texto.mensaje == 'Número no válido: no se esperaba "." en la posición 2.'
    assert 'miles' in texto.sugerencia and '2,5' in texto.sugerencia


def test_caracter_invisible_se_describe():
    lectura = numeros.leer_numero(' 12', ',')
    texto = catalogo.mensaje(lectura.problema, ',')
    assert texto.mensaje == 'Número no válido: no se esperaba un espacio no separable en la posición 1.'


def test_valores_con_el_separador_de_la_pagina():
    expresion, _ = expresiones.analizar('ln(x)', ',', ('x',))
    evaluacion = expresiones.evaluar(expresion, {'x': numeros.leer_numero('-0,5', ',').valor})
    assert catalogo.mensaje(evaluacion.problema, ',').mensaje == \
        'Fuera del dominio: logaritmo de un valor no positivo: ln(-0,5).'
    assert catalogo.mensaje(evaluacion.problema, '.').mensaje == \
        'Fuera del dominio: logaritmo de un valor no positivo: ln(-0.5).'


def test_sugerencias_del_nombre_desconocido():
    def sugerencia(texto):
        _, problema = expresiones.analizar(texto, ',', ('x',))
        return catalogo.mensaje(problema, ',').sugerencia
    assert sugerencia('Sin(x)') == '¿Quisiste escribir sin? Las mayúsculas cuentan.'
    assert sugerencia('xy') == 'Si es un producto, escribí el * explícito: x*y.'
    assert 'raiz3' in sugerencia('max(x)')


def test_error_interno_explica_cada_causa():
    """Todas las causas de "error interno" (las del contrato y las del
    despachador) tienen su explicación."""
    causas = _constantes(contrato, 'CAUSA_') | {catalogo.CAUSA_EXCEPCION, catalogo.CAUSA_OCUPADO,
                                                catalogo.CAUSA_OPERACION}
    for causa in causas:
        problema = Problema(r.MOTIVO_CORTE, r.ERROR_INTERNO, '', {'causa': causa, 'detalle': 'd'})
        texto = catalogo.mensaje(problema, ',')
        assert 'causa no registrada' not in texto.mensaje
        assert texto.detalle == 'd'


# ---------------------------------------------------------------------------
# Todos los casos se presentan
# ---------------------------------------------------------------------------

def _casos():
    for ruta in sorted(glob.glob(os.path.join(RAIZ, 'tests', 'casos', '*.json'))):
        with open(ruta, encoding='utf-8') as archivo:
            for caso in json.load(archivo)['casos']:
                yield caso


@pytest.mark.parametrize('caso', list(_casos()), ids=lambda caso: caso['nombre'])
def test_cada_caso_se_presenta(caso):
    """calcular + presentar de cada caso da una respuesta que cumple el
    contrato, con un mensaje por problema. Los casos por el despachador
    dan una respuesta de error: se controla el texto entero, con el
    mensaje, la sugerencia y el detalle de cada problema."""
    import ejecutor
    datos = ejecutor.datos_del_pedido(caso['entradas'])
    if caso.get('por_el_despachador', False):
        pedido = {'id': 'caso', 'tipo': caso['operacion'], 'datos': datos}
        texto = asyncio.run(despachador.responder(ejecutor.operaciones_del_caso(), pedido,
                                                  despachador.cesion_sin_ceder('caso')))
        mensaje = json.loads(texto)
        assert mensaje['tipo'] == contrato.ERROR and contrato.revisar_valores(mensaje['datos'], True) is None
        for problema in mensaje['datos']['problemas']:
            assert problema['mensaje'] != '' and problema['sugerencia'] != ''
        return
    operacion = despachador.OPERACIONES[caso['operacion']]
    objeto = asyncio.run(operacion.calcular(datos, despachador.cesion_sin_ceder('caso')))
    presentado = operacion.presentar(objeto, datos)
    contrato.armar('s', 'caso', contrato.RESULTADO, presentado)
    for problema in presentado['problemas']:
        assert problema['mensaje'] != ''


# ---------------------------------------------------------------------------
# Carga de datos: una entrada real para cada causa, parámetro y
# componente de motor/datos.py
# ---------------------------------------------------------------------------

def _pedido(**cambios):
    """Un pedido válido del simulador, con los cambios dados."""
    pedido = {'puntos': '5', 't0': '0', 'paso': '1', 'unidad_t': 'min', 'unidad': '', 'base': '10',
              'tendencia': 'ninguna', 'estacionalidad': False, 'ruido': False, 'contador': False,
              'picos': [], 'huecos': []}
    for clave, valor in cambios.items():
        pedido[clave] = valor
    return pedido


def _simulacion(pedido):
    """La Simulacion de un pedido válido, corrida hasta el final."""
    parametros, _ = datos.leer_parametros_carga(pedido, ',')
    generador = datos.simular_carga(parametros)
    while True:
        try:
            next(generador)
        except StopIteration as fin:
            return fin.value


def _columna(nombre, valores):
    columna = datos.Columna(nombre, '')
    for v in valores:
        columna.agregar(v, None, datos.ORIGEN_MEDIDO)
    return columna


def problemas_de_carga():
    """Problemas reales de la carga de datos: de la lectura de parámetros,
    de los controles de las tablas y del simulador."""
    salida = []
    pedidos = [
        _pedido(puntos='1'), _pedido(paso='0'),
        _pedido(estacionalidad=True, amplitud='-1', fase='0'),
        _pedido(ruido=True, desvio='-1', semilla='99999999999999999999'),
        _pedido(picos=[{'inicio': '0', 'duracion': '1', 'altura': '1'}] * 101),
        _pedido(picos=[{'inicio': '1', 'duracion': '0', 'altura': '1'},
                       {'inicio': '1e308', 'duracion': '1e308', 'altura': '1'}]),
        _pedido(huecos=[{'desde': '0', 'hasta': '1'}] * 101),
        _pedido(huecos=[{'desde': '2', 'hasta': '1'}]),
        _pedido(contador=True, reinicios=['1'] * 101),
        _pedido(t0='1e16'),
        _pedido(paso='12', unidad_t='h', estacionalidad=True, amplitud='1', fase='0'),
    ]
    for pedido in pedidos:
        parametros, problemas = datos.leer_parametros_carga(pedido, ',')
        assert parametros is None
        salida.extend(problema for _, problema in problemas)
    filas = datos.MAX_FILAS + 1
    salida.append(datos.revisar_topes(datos.Tabla(datos.TIPO_XY, [_columna('x', [0.0] * filas),
                                                                  _columna('y', [0.0] * filas)])))
    columnas = [_columna('c', [1.0]) for _ in range(datos.MAX_COLUMNAS + 1)]
    salida.append(datos.revisar_topes(datos.Tabla(datos.TIPO_XY, columnas)))
    salida.append(datos.revisar_matriz_vector(datos.MatrizVector([], [])))
    salida.append(datos.revisar_matriz_vector(datos.MatrizVector([[1.0, 2.0], [3.0]], [1.0, 2.0])))
    salida.append(datos.revisar_matriz_vector(datos.MatrizVector([[1.0]], [1.0, 2.0])))
    salida.append(datos.revisar_matriz_vector(datos.MatrizVector([[None]], [1.0])))
    salida.append(datos.celdas_vacias(datos.Tabla(datos.TIPO_XY, [_columna('x', [1.0, None]),
                                                                  _columna('y', [None, 2.0])])))
    salida.append(datos.reinicios_de_contador(_columna('c', [1.0, 0.0])))
    salida.append(archivo_csv.archivo_grande(None))
    salida.append(archivo_csv.archivo_grande(archivo_csv.MAX_CARACTERES_ARCHIVO + 1))
    salida.append(datos.x_muy_cercanas(_columna('x', [0.0, 1.0, 1e-12])))
    for cambios in ({'t0': '1e308', 'paso': '1e308'}, {'tendencia': 'exponencial', 'tasa': '800'},
                    {'base': '1e308', 'picos': [{'inicio': '0', 'duracion': '1', 'altura': '1e308'}]},
                    {'base': '1e300', 'paso': '1e300', 'contador': True},
                    {'base': '1', 'contador': True, 'picos': [{'inicio': '1', 'duracion': '1', 'altura': '-2'}]},
                    {'picos': [{'inicio': '2,5', 'duracion': '0,1', 'altura': '1'}]},
                    {'huecos': [{'desde': '2,2', 'hasta': '2,8'}]},
                    {'contador': True, 'reinicios': ['50']}):
        salida.append(_simulacion(_pedido(**cambios)).problema)
    return salida


def test_cada_causa_parametro_y_componente_de_la_carga_tiene_texto():
    """Si datos.py agrega una causa, un parámetro o un componente, hay que
    agregar su entrada acá y su texto al catálogo."""
    problemas = problemas_de_carga()
    causas, parametros, componentes = set(), set(), set()
    for problema in problemas:
        _texto_completo(problema, ',')
        _texto_completo(problema, '.')
        if problema.variante == r.VARIANTE_CARGA:
            causas.add(problema.datos['causa'])
            parametros.add(problema.datos['parametro'])
        if problema.variante == r.VARIANTE_SIMULADOR:
            componentes.add(problema.datos['componente'])
    assert causas == _constantes(datos, 'CAUSA_')
    assert parametros == _constantes(datos, 'PARAM_')
    assert componentes == _constantes(datos, 'COMPONENTE_')


def test_mensajes_de_la_carga():
    """Textos completos de algunos ítems, con los números de los datos y el
    separador de la página."""
    parametros, problemas = datos.leer_parametros_carga(_pedido(puntos='1'), ',')
    texto = catalogo.mensaje(problemas[0][1], ',')
    assert texto.mensaje == 'Parámetro fuera de rango: la cantidad de puntos tiene que ser un entero de 2 a 10000.'
    assert texto.sugerencia == 'Elegí un entero de 2 a 10000.'
    vacias = datos.celdas_vacias(datos.Tabla(datos.TIPO_XY, [_columna('x', [1.0, None]),
                                                             _columna('y', [None, 2.0])]))
    assert catalogo.mensaje(vacias, ',').mensaje == \
        'Celdas vacías o no numéricas: 2 celdas, en fila 1 (y) y fila 2 (x).'
    muchas = datos.celdas_vacias(datos.Tabla(datos.TIPO_XY, [_columna('x', [None] * 25), _columna('y', [1.0] * 25)]))
    assert catalogo.mensaje(muchas, ',').mensaje.endswith('fila 20 (x) y 5 más.')
    reinicio = datos.reinicios_de_contador(_columna('contador', [1.0, 0.0, 3.0, 2.0]))
    assert catalogo.mensaje(reinicio, ',').mensaje == \
        'Posible reinicio de un contador: en la columna contador, el valor baja en las filas 2 y 4.'
    negativa = _simulacion(_pedido(base='1', contador=True,
                                   picos=[{'inicio': '1,5', 'duracion': '1', 'altura': '-2,5'}])).problema
    assert catalogo.mensaje(negativa, ',').mensaje == (
        'Parámetro fuera de rango: con el contador, el valor es una tasa y no puede ser negativo, '
        'pero en la fila 3 (t = 2,0) da -1,5.')
    cercanas = datos.x_muy_cercanas(_columna('x', [0.0, 1.0, 1e-12]))
    assert catalogo.mensaje(cercanas, ',').mensaje == (
        'X muy cercanas: en la columna x, filas 1 y 3 están a menos de 1e-09 '
        '(una milmillonésima del rango de las x).')
    desborde = _simulacion(_pedido(tendencia='exponencial', tasa='800')).problema
    assert catalogo.mensaje(desborde, '.').mensaje == (
        'Desbordamiento o resultado no numérico: en la fila 2 (t = 1.0), la tendencia no da un número finito.')


# ---------------------------------------------------------------------------
# Unidades: textos comunes pedidos por las unidades
# ---------------------------------------------------------------------------

def _mensaje_de(lista, codigo, variante, datos_problema):
    """Mensaje y sugerencia de un Problema, con coma decimal."""
    texto = catalogo.mensaje(Problema(lista, codigo, variante, datos_problema), ',')
    return texto.mensaje, texto.sugerencia


def test_fuera_de_rango_de_las_unidades():
    from motor import edo
    fuera = (r.ERROR_VALIDACION, r.FUERA_DE_RANGO)
    # Interpolación: las tres causas de motor/datos.py, con sus datos.
    assert _mensaje_de(*fuera, 'interpolación y ajustes', {
        'parametro': 'nodos', 'campo': 'x', 'causa': datos.CAUSA_ENTERO_ENTRE, 'minimo': 2, 'maximo': 50,
        'cantidad': 1})[0] == 'Parámetro fuera de rango: la cantidad de puntos tiene que ser de 2 a 50 y es 1.'
    assert _mensaje_de(*fuera, 'interpolación y ajustes', {
        'parametro': 'datos', 'campo': 'x', 'causa': datos.CAUSA_TOPE, 'cantidad': 12, 'tope': 10}) == (
        'Parámetro fuera de rango: hay 12 datos y el tope es 10.', 'Usá menos datos.')
    assert _mensaje_de(*fuera, 'interpolación y ajustes', {'campo': 'plazo', 'causa': datos.CAUSA_NO_NEGATIVO})[0] == (
        'Parámetro fuera de rango: el plazo de entrega tiene que ser mayor o igual que 0.')
    # Una causa propia de la unidad va sin el campo: la página pone su
    # etiqueta delante del mensaje.
    assert _mensaje_de(*fuera, 'SEL', {'campo': 'b', 'causa': 'tiene que haber un valor por ecuación'})[0] == (
        'Parámetro fuera de rango: tiene que haber un valor por ecuación.')
    assert _mensaje_de(*fuera, 'EDO', {'campo': 'h', 'causa': edo.CAUSA_H_NO_POSITIVO})[0] == (
        'Parámetro fuera de rango: el paso h tiene que ser mayor que 0.')
    # Nombres propios de SEL y comunes (x₀ fuera de SEL), donde el texto
    # nombra el campo.
    no_negativo = datos.CAUSA_NO_NEGATIVO
    assert _mensaje_de(*fuera, 'SEL', {'campo': 'x0', 'causa': no_negativo})[0] == (
        'Parámetro fuera de rango: x⁽⁰⁾ tiene que ser mayor o igual que 0.')
    assert _mensaje_de(*fuera, 'derivación, integración y cotas', {'campo': 'x0', 'causa': no_negativo})[0] == (
        'Parámetro fuera de rango: x₀ tiene que ser mayor o igual que 0.')
    # EDO: sugerencia por causa.
    assert _mensaje_de(*fuera, 'EDO', {'campo': 'h', 'causa': edo.CAUSA_H_NO_POSITIVO})[1] == 'Escribí un paso positivo.'
    assert _mensaje_de(*fuera, 'EDO', {'campo': 'k', 'causa': edo.CAUSA_NO_POSITIVO})[1] == 'Revisá el dato marcado.'


def test_desbordamiento_de_las_unidades():
    corte = (r.MOTIVO_CORTE, r.DESBORDAMIENTO)
    assert _mensaje_de(*corte, 'intermedios de derivación e integración', {'fila': 3, 'suma': 1.0, 'divisor': 0.0})[0] == (
        'Desbordamiento o resultado no numérico: un cálculo intermedio de la fórmula dio un valor no finito (fila 3).')
    assert _mensaje_de(*corte, 'intermedios de EDO', {'paso': 4, 'cuenta': 'y + f(t,y)·h'})[0] == (
        'Desbordamiento o resultado no numérico: en el paso 4 la cuenta y + f(t,y)·h dio un valor no finito.')
    # El de interpolación lo registra su conector cuando el ítem está en el registro.
    assert catalogo.tiene_mensaje((r.MOTIVO_CORTE, r.DESBORDAMIENTO, 'interpolación y ajustes'))
