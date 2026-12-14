# test_archivo_csv.py — Pruebas de motor/archivo_csv.py.
#
# Qué verifica:
#   - el lector de registros (RFC 4180): un campo con el separador, uno con
#     comillas, uno con un salto de línea y uno escrito como ="…" (los
#     casos difíciles del formato), CRLF, LF y CR, y los dos errores de comillas;
#   - ="…" y ="…"&"…": el corte en 255 unidades UTF-16 sin separar un par
#     sustituto, las comillas duplicadas después de partir y un ""&""
#     dentro de un literal, que no es una unión de trozos;
#   - las sugerencias de separadores y de encabezado, sin tomar "1,234"
#     como indicio del separador decimal;
#   - el ida y vuelta de la exportación común: los mismos bits (también
#     −0,0, subnormales y el mayor double), los mismos orígenes, nombres,
#     unidades, tipo y procedencias;
#   - "exportar para Excel": 15 cifras con los separadores de la PC, los
#     textos envueltos, la marca de orden de bytes y sus dos avisos; la
#     reimportación que deshace ="…" solo con la marca envuelta, y el aviso
#     de un archivo que Excel volvió a guardar;
#   - que un texto que empieza con =" vuelve igual en la exportación común;
#   - cada causa de "CSV mal formado" y los topes.

import struct

import pytest

from motor import archivo_csv as csv_sitio
from motor import datos, numeros
from motor import resultado as r
from motor.ieee754 import ErrorDeUso


def correr(generador):
    """Corre un generador del motor hasta el final y devuelve su valor."""
    while True:
        try:
            next(generador)
        except StopIteration as fin:
            return fin.value


def bits(x):
    """Patrón de 64 bits de un double (None si la celda está vacía)."""
    if x is None:
        return None
    return struct.pack('>d', x)


def partir(texto, delimitador=';'):
    return correr(csv_sitio.partir(texto, delimitador))


def tabla_de(columnas, tipo=datos.TIPO_SERIE):
    """Una Tabla con columnas (nombre, unidad, valores, origen, procedencia)."""
    leidas = []
    for nombre, unidad, valores, origen, procedencia in columnas:
        c = datos.Columna(nombre, unidad)
        for v in valores:
            c.agregar(v, None, origen)
        if procedencia is not None:
            c.procedencias[origen] = procedencia
        leidas.append(c)
    return datos.Tabla(tipo, leidas)


def exportar(tabla, excel=False, delimitador=';', separador='.'):
    return correr(csv_sitio.escribir_csv(tabla, 'prueba', excel, delimitador, separador))


def importar(texto, delimitador=';', separador='.', encabezado=True, tipo=datos.TIPO_XY, codificacion='UTF-8'):
    return correr(csv_sitio.leer_csv(texto, delimitador, separador, encabezado, tipo, codificacion))


def misma_tabla(a, b):
    """Compara dos tablas: tipo, nombres, unidades, marcas de contador,
    bits, orígenes y procedencias."""
    assert a.tipo == b.tipo
    assert len(a.columnas) == len(b.columnas)
    for ca, cb in zip(a.columnas, b.columnas):
        assert (ca.nombre, ca.unidad, ca.contador) == (cb.nombre, cb.unidad, cb.contador)
        assert [bits(v) for v in ca.valores] == [bits(v) for v in cb.valores]
        assert ca.origenes == cb.origenes
        assert ca.procedencias == cb.procedencias


# ---------------------------------------------------------------------------
# Registros y campos
# ---------------------------------------------------------------------------

def test_registros_simples_con_crlf_lf_y_cr():
    for fin in ('\r\n', '\n', '\r'):
        registros, problema = partir('a;b' + fin + '1;2' + fin)
        assert problema is None and registros == [['a', 'b'], ['1', '2']]
    # La última línea sin fin de línea, y una línea vacía en el medio.
    registros, _ = partir('a;b\r\n\r\n1;2')
    assert registros == [['a', 'b'], [''], ['1', '2']]


def test_los_cuatro_campos_de_3_4():
    """Un campo con el separador, uno con comillas, uno con un salto de
    línea y uno escrito como ="…" (con sus comillas duplicadas)."""
    texto = '"x;y";"di ""hola""";"dos\r\nlíneas";"=""-x^2+2"""\r\n1;2;3;4\r\n'
    registros, problema = partir(texto)
    assert problema is None
    assert registros == [['x;y', 'di "hola"', 'dos\r\nlíneas', '="-x^2+2"'], ['1', '2', '3', '4']]


def test_comilla_en_medio_de_un_campo_sin_comillas_y_campos_vacios():
    registros, _ = partir('5" pulgadas;;\n;x\n')
    assert registros == [['5" pulgadas', '', ''], ['', 'x']]
    # El delimitador al final de un campo entre comillas deja un campo vacío.
    registros, _ = partir('"a";\n')
    assert registros == [['a', '']]


def test_comillas_sin_cerrar_y_texto_despues_de_las_comillas():
    registros, problema = partir('a;b\n1;"2\n3;4\n')
    assert registros is None and problema.codigo == r.CSV_MAL_FORMADO
    assert problema.datos == {'causa': csv_sitio.CAUSA_COMILLAS_SIN_CERRAR, 'fila': 2, 'campo': 2}
    registros, problema = partir('a;b\n"1"x;2\n')
    assert problema.datos == {'causa': csv_sitio.CAUSA_TEXTO_TRAS_COMILLAS, 'fila': 2, 'campo': 1}


def test_delimitador_no_valido_es_error_de_uso():
    with pytest.raises(ErrorDeUso):
        partir('a', '\t')


# ---------------------------------------------------------------------------
# ="…" de "exportar para Excel"
# ---------------------------------------------------------------------------

def test_envolver_y_desenvolver():
    assert csv_sitio.envolver('-x^2+2') == '="-x^2+2"'
    assert csv_sitio.envolver('di "a"') == '="di ""a"""'
    assert csv_sitio.envolver('') == '=""'
    for texto in ('-x^2+2', 'di "a"', '', '0123456', '1-2', '="a"'):
        assert csv_sitio.desenvolver(csv_sitio.envolver(texto)) == texto
    # No tienen la forma exacta: no se tocan.
    for campo in ('-x^2+2', '=x+1', '="a', '="a"b', '="a"&', '="a"&b', '= "a"', '"a"'):
        assert csv_sitio.desenvolver(campo) is None


def test_comillas_duplicadas_con_y_entre_literales():
    """Un ""&"" dentro de un literal es texto: ="aaa""&""bbb" es aaa"&"bbb
    (Excel lo muestra así), no "aaa" unido a "bbb"."""
    assert csv_sitio.desenvolver('="aaa""&""bbb"') == 'aaa"&"bbb'
    assert csv_sitio.desenvolver('="aaa"&"bbb"') == 'aaabbb'


def test_trozos_de_255_unidades_sin_partir_un_par_sustituto():
    # 300 letras: un trozo de 255 y otro de 45.
    campo = csv_sitio.envolver('a' * 300)
    assert campo == '="' + 'a' * 255 + '"&"' + 'a' * 45 + '"'
    # 255 unidades con 10 comillas: entra en un trozo (se cuenta el texto
    # sin duplicar las comillas).
    texto = '"' * 10 + 'b' * 245
    assert csv_sitio.envolver(texto).count('&') == 0
    # 127 emojis (254 unidades) y una letra: 255 unidades, un trozo; 128
    # emojis (256 unidades): dos trozos, cortados entre dos emojis.
    assert csv_sitio.envolver('😀' * 127 + 'a').count('&') == 0
    campo = csv_sitio.envolver('😀' * 128)
    assert campo == '="' + '😀' * 127 + '"&"😀"'
    # 1000 caracteres (el tope), con comillas en un borde de trozo.
    texto = ('x' * 254 + '"') * 4
    assert csv_sitio.desenvolver(csv_sitio.envolver(texto)) == texto


# ---------------------------------------------------------------------------
# Sugerencias
# ---------------------------------------------------------------------------

def test_sugerencias_de_un_csv_de_excel_argentino():
    analisis = correr(csv_sitio.analizar('t;valor\r\n0;1,5\r\n1;2,25\r\n'))
    assert (analisis.sitio, analisis.delimitador, analisis.separador, analisis.encabezado) == \
        (False, ';', ',', True)
    assert analisis.muestras == ['0', '1,5']


def test_sugerencias_con_coma_entre_campos_y_sin_encabezado():
    analisis = correr(csv_sitio.analizar('0,1.5\n1,2.25\n'))
    assert (analisis.delimitador, analisis.separador, analisis.encabezado) == (',', '.', False)


def test_un_grupo_de_miles_no_es_indicio():
    """"1,234" (así guarda Excel el formato #,##0) no sugiere la coma."""
    analisis = correr(csv_sitio.analizar('x;y\n1;1,234\n2;5,678\n'))
    assert analisis.separador == ''
    # Con un decimal que no tiene la forma de miles, sí.
    analisis = correr(csv_sitio.analizar('x;y\n1;1,234\n2;5,5\n'))
    assert analisis.separador == ','
    # Indicios de los dos: no se sugiere ninguno.
    analisis = correr(csv_sitio.analizar('x;y\n1;1,5\n2;5.5\n'))
    assert analisis.separador == ''


def test_sugerencias_de_una_exportacion_del_sitio():
    tabla = tabla_de([('t', 's', [0.0, 1.0], 'medido', None), ('v', '', [0.5, 2.0], 'medido', None)])
    comun = exportar(tabla).texto
    analisis = correr(csv_sitio.analizar(comun))
    assert (analisis.sitio, analisis.excel, analisis.delimitador, analisis.separador) == \
        (True, csv_sitio.EXPORTACION_COMUN, ';', '.')
    assert analisis.muestras == ['0', '0.5']
    excel = exportar(tabla, excel=True, delimitador=';', separador=',').texto
    analisis = correr(csv_sitio.analizar(excel))
    assert (analisis.sitio, analisis.excel, analisis.delimitador, analisis.separador) == \
        (True, csv_sitio.EXPORTACION_EXCEL, ';', ',')


def test_sugerencias_de_un_archivo_demasiado_grande():
    analisis = correr(csv_sitio.analizar('a' * (csv_sitio.MAX_CARACTERES_ARCHIVO + 1)))
    assert analisis.problema.datos['causa'] == datos.CAUSA_TOPE_ARCHIVO


# ---------------------------------------------------------------------------
# Ida y vuelta de la exportación común
# ---------------------------------------------------------------------------

DIFICILES = [0.1, 1.0 / 3.0, -0.0, 0.0, 5e-324, 2.2250738585072014e-308, 1.7976931348623157e308,
             -1.7976931348623157e308, 0.1 + 0.2, 1e23, 123456789012345680.0, 1e-5]


def test_ida_y_vuelta_comun_da_los_mismos_bits():
    x = [float(k) for k in range(len(DIFICILES))]
    tabla = tabla_de([('x', 'ms', x, 'medido', None), ('y', 'MB/s', DIFICILES, 'medido', None)], datos.TIPO_XY)
    escritura = exportar(tabla)
    assert escritura.problemas == [] and not escritura.texto.startswith(csv_sitio.BOM)
    # Cada número con 17 cifras ("-0" para −0,0) y punto decimal.
    assert '\r\n-0\r\n' not in escritura.texto and ';-0\r\n' in escritura.texto
    assert ';0.10000000000000001\r\n' in escritura.texto
    lectura = importar(escritura.texto, encabezado=False, tipo=datos.TIPO_SERIE)
    assert lectura.problemas == [] and lectura.sitio and lectura.version == 'prueba'
    # El tipo, los nombres y las unidades salen del archivo, no del pedido.
    misma_tabla(lectura.lectura.tabla, tabla)


def test_ida_y_vuelta_de_una_serie_simulada_con_todo():
    pedido = {'puntos': '200', 't0': '1700000000', 'paso': '60', 'unidad_t': 's', 'unidad': 'req/s', 'base': '50',
              'tendencia': 'exponencial', 'tasa': '0,0001', 'estacionalidad': True, 'amplitud': '10',
              'fase': '3600', 'ruido': True, 'desvio': '2,5', 'semilla': '18446744073709551615',
              'contador': True, 'reinicios': ['1700006000'],
              'picos': [{'inicio': '1700003000', 'duracion': '600', 'altura': '-20'}],
              'huecos': [{'desde': '1700001000', 'hasta': '1700001200'}], 'sobrante': 'no se usa'}
    parametros, problemas = datos.leer_parametros_carga(pedido, ',')
    assert parametros is not None, problemas
    simulacion = correr(datos.simular_carga(parametros))
    tabla = simulacion.tabla
    escritura = exportar(tabla)
    # La procedencia se escribe una vez y las otras columnas la nombran.
    assert escritura.texto.count('misma procedencia') == 2
    # La columna del contador (la 3) va marcada.
    assert tabla.columnas[2].contador and escritura.texto.count('\r\ncontador;') == 1
    assert '\r\ncontador;3\r\n' in escritura.texto
    lectura = importar(escritura.texto)
    assert lectura.problemas == []
    misma_tabla(lectura.lectura.tabla, tabla)
    procedencia = lectura.lectura.tabla.columnas[1].procedencias[datos.ORIGEN_SIMULADO]
    assert procedencia['semilla'] == '18446744073709551615' and procedencia['separador'] == ','
    assert procedencia['picos'] == [{'inicio': '1700003000', 'duracion': '600', 'altura': '-20'}]
    assert procedencia['estacionalidad'] is True and 'sobrante' not in procedencia
    # Las celdas del hueco vuelven vacías.
    assert lectura.lectura.tabla.columnas[1].valores.count(None) == 4


def test_origenes_mezclados_y_procedencias_distintas():
    procedencia_a = {'metodo': 'spline', 'lista': [], 'vacio': {}, 'anidado': {'b': [True, 'x']}}
    tabla = tabla_de([('x', '', [1.0, 2.0, 3.0], 'medido', None), ('y', '', [1.0, 2.0, 3.0], 'medido', None)])
    tabla.columnas[1].origenes = ['medido', 'estimado', 'medido']
    tabla.columnas[1].procedencias = {'estimado': procedencia_a, 'medido': {'nota': ''}}
    tabla.columnas[0].procedencias = {'medido': {'nota': 'otra'}}
    lectura = importar(exportar(tabla).texto)
    misma_tabla(lectura.lectura.tabla, tabla)


def test_un_texto_que_empieza_con_igual_vuelve_igual_en_la_comun():
    """La exportación común no envuelve ni desenvuelve nada."""
    tabla = tabla_de([('="a"', '=x+1', [1.0], 'medido', None), ('b;c', 'di "u"', [2.0], 'medido', None)])
    lectura = importar(exportar(tabla).texto)
    misma_tabla(lectura.lectura.tabla, tabla)


def test_exportar_con_celdas_no_numericas_no_escribe():
    columnas = [{'nombre': 'x', 'unidad': '', 'contador': False, 'celdas': ['1', '1.5', '  '],
                 'origenes': ['medido'] * 3},
                {'nombre': 'y', 'unidad': '', 'contador': False, 'celdas': ['1', '2', '3'],
                 'origenes': ['medido'] * 3}]
    lectura = correr(datos.leer_tabla(columnas, ',', datos.TIPO_XY))
    escritura = exportar(lectura.tabla)
    assert escritura.texto == ''
    assert escritura.problemas[0].codigo == r.CELDAS_VACIAS
    assert escritura.problemas[0].datos['celdas'] == [[2, 1]]
    assert escritura.problemas[0].datos['motivo'] == csv_sitio.MOTIVO_EXPORTAR


def test_la_comun_no_acepta_otros_separadores():
    tabla = tabla_de([('x', '', [1.0], 'medido', None), ('y', '', [1.0], 'medido', None)])
    with pytest.raises(ErrorDeUso):
        exportar(tabla, excel=False, delimitador=',', separador='.')


# ---------------------------------------------------------------------------
# "Exportar para Excel"
# ---------------------------------------------------------------------------

def test_exportar_para_excel():
    tabla = tabla_de([('Iteración', 's', [0.0, 1.0, 2.0, 3.0], 'medido', None),
                      ('-x^2+2', '', [0.1 + 0.2, 1e308, 5e-324, -0.5], 'medido', None)])
    escritura = exportar(tabla, excel=True, delimitador=';', separador=',')
    texto = escritura.texto
    assert texto.startswith(csv_sitio.BOM)
    # Los textos envueltos (con las comillas de RFC 4180 por fuera).
    assert '"=""Iteración"""' in texto and '"=""-x^2+2"""' in texto
    assert '"=""simulador de métodos numéricos""";"=""1"""' in texto
    # Los números, con 15 cifras y la coma decimal, sin envolver.
    assert '\r\n3;-0,5\r\n' in texto and '\r\n0;0,3\r\n' in texto
    # 0,1 + 0,2 necesita 17 cifras; 5·10⁻³²⁴ con 15 (4,94065645841247e-324)
    # vuelve al mismo subnormal, pero Excel no lo lee, como 10³⁰⁸.
    codigos = [(p.codigo, p.datos['celdas']) for p in escritura.problemas]
    assert codigos == [(r.REDONDEADOS_PARA_EXCEL, [[1, 2]]), (r.FUERA_DE_EXCEL, [[2, 2], [3, 2]])]


def test_mayor_double_con_15_cifras_no_es_finito():
    tabla = tabla_de([('x', '', [1.0], 'medido', None), ('y', '', [1.7976931348623157e308], 'medido', None)])
    escritura = exportar(tabla, excel=True, delimitador=';', separador='.')
    assert ';1.79769313486232e+308\r\n' in escritura.texto
    assert [p.codigo for p in escritura.problemas] == [r.REDONDEADOS_PARA_EXCEL, r.FUERA_DE_EXCEL]


def test_reimportar_la_de_excel_desenvuelve_los_textos():
    tabla = tabla_de([('0123456', '1-2', [0.5, 1.25], 'medido', {'semilla': '18446744073709551615',
                                                                  'expresion': 'a' * 300}),
                      ('="a"', '', [3.0, 4.0], 'medido', None)])
    texto = exportar(tabla, excel=True, delimitador=';', separador=',').texto
    lectura = importar(texto, separador=',')
    assert lectura.problemas == []
    misma_tabla(lectura.lectura.tabla, tabla)


def test_reimportar_una_guardada_de_nuevo_desde_excel():
    """Con la marca sin envolver (Excel escribe lo que muestra), no se
    deshace nada y se avisa. El ="a" que Excel volvió a escribir como
    =""a"" (con la forma exacta) queda como texto."""
    texto = ('simulador de métodos numéricos;1;;;;\r\nversión del motor;x;;;;\r\nexportación;para Excel;;;;\r\n'
             'separador de campos;,;;;;\r\nseparador decimal;.;;;;\r\ntipo;tabla x-y;;;;\r\nfilas;1;;;;\r\n'
             'columnas;2;;;;\r\norigen;1;medido;1;1;\r\norigen;2;medido;1;1;\r\n;;;;;\r\n'
             '"=""a""";b;;;;\r\n;;;;;\r\n0,5;1;;;;\r\n')
    lectura = importar(texto, delimitador=';', separador=',')
    assert [p.codigo for p in lectura.problemas] == [r.CSV_GUARDADO_DESDE_EXCEL]
    columnas = lectura.lectura.tabla.columnas
    assert columnas[0].nombre == '="a"' and columnas[0].valores == [0.5]


# ---------------------------------------------------------------------------
# Otros CSV
# ---------------------------------------------------------------------------

def test_csv_de_excel_con_encabezado():
    lectura = importar('t;valor\r\n0;1,5\r\n1;2,25\r\n', separador=',', codificacion='Windows-1252')
    tabla = lectura.lectura.tabla
    assert [c.nombre for c in tabla.columnas] == ['t', 'valor'] and tabla.columnas[1].valores == [1.5, 2.25]
    assert tabla.columnas[0].origenes == ['importado', 'importado']
    assert tabla.columnas[0].procedencias == {'importado': {
        'separador de campos': ';', 'separador decimal': ',', 'codificación': 'Windows-1252', 'encabezado': True}}


def test_csv_sin_encabezado_con_nombres_generados_y_renglon_final_en_blanco():
    lectura = importar('0,1.5\n1,2.25\n\n\n', delimitador=',', encabezado=False)
    tabla = lectura.lectura.tabla
    assert [c.nombre for c in tabla.columnas] == ['columna 1', 'columna 2']
    assert tabla.columnas[0].valores == [0.0, 1.0]


def test_celdas_que_no_son_numeros_y_miles():
    """"1.234,5" con coma decimal no es un número (no se adivinan miles)."""
    lectura = importar('x;y\n1;1.234,5\n2;3\n', separador=',')
    problemas = lectura.lectura.problemas
    assert problemas[0][:2] == (1, 2) and problemas[0][2].codigo == r.NUMERO_NO_VALIDO


@pytest.mark.parametrize('texto, delimitador, separador, causa', [
    ('a;b\n1;2;3\n', ';', '.', csv_sitio.CAUSA_CAMPOS_DISTINTOS),
    ('a\n1\n', ';', '.', csv_sitio.CAUSA_POCAS_COLUMNAS),
    ('a;b\n', ';', '.', csv_sitio.CAUSA_SIN_DATOS),
    ('', ';', '.', csv_sitio.CAUSA_SIN_DATOS),
    ('a,b\n1,2\n', ',', ',', csv_sitio.CAUSA_SEPARADORES),
    ('a;b\n"1;2\n', ';', '.', csv_sitio.CAUSA_COMILLAS_SIN_CERRAR),
])
def test_csv_mal_formado(texto, delimitador, separador, causa):
    lectura = importar(texto, delimitador=delimitador, separador=separador)
    assert lectura.lectura is None
    assert lectura.problemas[0].codigo == r.CSV_MAL_FORMADO and lectura.problemas[0].datos['causa'] == causa


def test_topes_del_csv():
    lectura = importar('a' * (csv_sitio.MAX_CARACTERES_ARCHIVO + 1))
    assert lectura.problemas[0].datos['causa'] == datos.CAUSA_TOPE_ARCHIVO
    lectura = importar(';'.join(['1'] * (datos.MAX_COLUMNAS + 1)) + '\n', encabezado=False)
    assert lectura.problemas[0].datos['causa'] == datos.CAUSA_TOPE
    lectura = importar('1;2\n' * (datos.MAX_FILAS + 1), encabezado=False)
    assert lectura.lectura.problemas[0][2].datos['causa'] == datos.CAUSA_TOPE


# ---------------------------------------------------------------------------
# Exportaciones del sitio que se cambiaron
# ---------------------------------------------------------------------------

def _comun_simple():
    tabla = tabla_de([('x', '', [1.0, 2.0], 'medido', None), ('y', '', [3.0, 4.0], 'medido', None)])
    return exportar(tabla).texto


@pytest.mark.parametrize('cambio, causa', [
    (('simulador de métodos numéricos;1', 'simulador de métodos numéricos;2'), csv_sitio.CAUSA_FORMATO),
    (('filas;2', 'filas;3'), csv_sitio.CAUSA_FILAS_DECLARADAS),
    (('filas;2', 'filas;dos'), csv_sitio.CAUSA_METADATO),
    (('tipo;serie temporal', 'tipo;otra'), csv_sitio.CAUSA_METADATO),
    (('origen;2;medido;1;2', 'origen;2;medido;2;2'), csv_sitio.CAUSA_METADATO),
    (('origen;2;medido;1;2', 'origen;2;adivinado;1;2'), csv_sitio.CAUSA_METADATO),
    (('columnas;2\r\n', 'columnas;2\r\nclave rara;x\r\n'), csv_sitio.CAUSA_METADATO),
    (('columnas;2\r\n', 'columnas;2\r\ncolumnas;2\r\n'), csv_sitio.CAUSA_METADATO),
    (('exportación;común', 'exportación;otra'), csv_sitio.CAUSA_METADATO),
    (('separador de campos;";"', 'separador de campos;","'), csv_sitio.CAUSA_METADATO),
    (('\r\n2;4\r\n', '\r\n'), csv_sitio.CAUSA_FILAS_DECLARADAS),
    # Enteros con ceros a la izquierda: el sitio no los escribe así.
    (('filas;2', 'filas;02'), csv_sitio.CAUSA_METADATO),
    (('origen;2;medido;1;2', 'origen;02;medido;1;2'), csv_sitio.CAUSA_METADATO),
    (('origen;2;medido;1;2', 'origen;2;medido;01;2'), csv_sitio.CAUSA_METADATO),
    # El registro de contador: una columna que existe, en orden
    # creciente, sin repetir y sin campos de más.
    (('columnas;2\r\n', 'columnas;2\r\ncontador;3\r\n'), csv_sitio.CAUSA_METADATO),
    (('columnas;2\r\n', 'columnas;2\r\ncontador;0\r\n'), csv_sitio.CAUSA_METADATO),
    (('columnas;2\r\n', 'columnas;2\r\ncontador;02\r\n'), csv_sitio.CAUSA_METADATO),
    (('columnas;2\r\n', 'columnas;2\r\ncontador;dos\r\n'), csv_sitio.CAUSA_METADATO),
    (('columnas;2\r\n', 'columnas;2\r\ncontador;2\r\ncontador;2\r\n'), csv_sitio.CAUSA_METADATO),
    (('columnas;2\r\n', 'columnas;2\r\ncontador;2\r\ncontador;1\r\n'), csv_sitio.CAUSA_METADATO),
    (('columnas;2\r\n', 'columnas;2\r\ncontador;2;x\r\n'), csv_sitio.CAUSA_METADATO),
    (('columnas;2\r\n', 'columnas;2\r\ncontador\r\n'), csv_sitio.CAUSA_METADATO),
])
def test_exportacion_del_sitio_cambiada(cambio, causa):
    texto = _comun_simple()
    viejo, nuevo = cambio
    assert texto.count(viejo) == 1, viejo
    lectura = importar(texto.replace(viejo, nuevo))
    assert lectura.lectura is None and lectura.problemas[0].datos['causa'] == causa


@pytest.mark.parametrize('filas_extra', [
    ['procedencia;1;medido;a;lista;2', 'procedencia;1;medido;a.1;texto;x'],          # falta un elemento
    ['procedencia;1;medido;a;texto;x', 'procedencia;1;medido;a;texto;y'],            # clave repetida
    ['procedencia;1;medido;a;booleano;quizás'],
    ['procedencia;1;medido;a.b;texto;x'],                                             # sin su objeto
    ['procedencia;1;medido;a;texto;x', 'procedencia;2;medido;b;texto;y', 'procedencia;1;medido;c;texto;z'],
    ['misma procedencia;2;medido;1'],                                                 # la 1 no tiene
    ['procedencia;1;medido;a;objeto;1'] + ['procedencia;1;medido;a' + '.b' * k + ';objeto;1' for k in range(1, 9)]
    + ['procedencia;1;medido;a' + '.b' * 9 + ';texto;x'],                              # demasiado profunda
])
def test_procedencias_no_validas(filas_extra):
    texto = _comun_simple().replace('origen;2;medido;1;2\r\n',
                                    'origen;2;medido;1;2\r\n' + '\r\n'.join(filas_extra) + '\r\n')
    lectura = importar(texto)
    assert lectura.lectura is None and lectura.problemas[0].datos['causa'] == csv_sitio.CAUSA_METADATO


# ---------------------------------------------------------------------------
# Mensajes del catálogo
# ---------------------------------------------------------------------------

def _causas_del_modulo():
    return {getattr(csv_sitio, n) for n in dir(csv_sitio) if n.startswith('CAUSA_')}


def test_cada_causa_de_csv_mal_formado_tiene_texto():
    """Si archivo_csv.py agrega una causa, hay que agregar su texto."""
    from ui import catalogo
    extra = {'fila': 3, 'campo': 2, 'cantidad': 1, 'esperada': 2, 'formato': '9', 'clave': 'filas',
             'declaradas': 5, 'encontradas': 4}
    for causa in _causas_del_modulo():
        problema = csv_sitio.mal_formado(causa, extra)
        for separador in (',', '.'):
            texto = catalogo.mensaje(problema, separador)
            assert texto.mensaje.startswith('CSV mal formado: ') and texto.sugerencia != ''


def test_mensajes_de_los_avisos_del_csv():
    from ui import catalogo
    tabla = tabla_de([('x', '', [0.0, 1.0], 'medido', None), ('y', '', [0.1 + 0.2, 1e308], 'medido', None)])
    avisos = exportar(tabla, excel=True, delimitador=';', separador=',').problemas
    textos = [catalogo.mensaje(p, ',').mensaje for p in avisos]
    assert textos == [
        'Valores redondeados a 15 cifras para Excel: 1 valor necesita 16 o 17 cifras y Excel lee a lo sumo 15, '
        'así que llegan redondeados: fila 1 (y).',
        'Valores que Excel no lee como número: 1 valor queda fuera de lo que Excel lee como número '
        '(de 2,2251·10⁻³⁰⁸ a 10³⁰⁸ en valor absoluto): fila 2 (y).']


# ---------------------------------------------------------------------------
# Procedencias profundas (sin recursión: _aplanar y _leer_valor usan una pila)
# ---------------------------------------------------------------------------

def _anidada(niveles):
    """Un valor de procedencia con 'niveles' niveles: listas y objetos
    alternados, con un texto al fondo (niveles = 1 es solo el texto)."""
    valor = 'fondo'
    for k in range(niveles - 1):
        valor = [valor, True] if k % 2 == 0 else {'h': valor, 'otro': ''}
    return valor


def test_procedencia_de_8_niveles_vuelve_igual():
    """MAX_PROFUNDIDAD es 8: el valor de primer nivel cuenta como 1."""
    procedencia = {'a': _anidada(csv_sitio.MAX_PROFUNDIDAD), 'b': [], 'c': {}}
    tabla = tabla_de([('t', '', [0.0, 1.0], 'simulado', procedencia), ('v', '', [2.0, 3.0], 'medido', None)])
    texto = exportar(tabla).texto
    leida = correr(csv_sitio.leer_csv(texto, ';', '.', True, datos.TIPO_XY, 'UTF-8'))
    assert leida.problemas == []
    assert leida.lectura.tabla.columnas[0].procedencias == {'simulado': procedencia}


def test_procedencia_de_9_niveles_no_se_exporta():
    """Más profunda que MAX_PROFUNDIDAD, el lector no la volvería a leer: es
    un error de la página ("error interno"), no un archivo a medias."""
    tabla = tabla_de([('t', '', [0.0], 'simulado', {'a': _anidada(csv_sitio.MAX_PROFUNDIDAD + 1)}),
                      ('v', '', [2.0], 'medido', None)])
    with pytest.raises(ValueError):
        exportar(tabla)


def test_procedencia_de_9_niveles_escrita_a_mano_es_mal_formado():
    """Un archivo cambiado a mano con 9 niveles es "metadato no válido"."""
    tabla = tabla_de([('t', '', [0.0], 'simulado', {'a': _anidada(csv_sitio.MAX_PROFUNDIDAD)}),
                      ('v', '', [2.0], 'medido', None)])
    texto = exportar(tabla).texto
    # Se agrega un nivel más en el fondo: la última fila de texto pasa a ser
    # una lista de un elemento con ese texto adentro.
    lineas = texto.split('\r\n')
    k = max(i for i in range(len(lineas)) if lineas[i].endswith(';texto;fondo'))
    ruta = lineas[k].split(';')[3]
    lineas[k] = lineas[k].replace(';texto;fondo', ';lista;1')
    lineas.insert(k + 1, 'procedencia;1;simulado;' + ruta + '.1;texto;fondo')
    leida = correr(csv_sitio.leer_csv('\r\n'.join(lineas), ';', '.', True, datos.TIPO_XY, 'UTF-8'))
    assert [(p.codigo, p.datos['causa']) for p in leida.problemas] == [(r.CSV_MAL_FORMADO, csv_sitio.CAUSA_METADATO)]
