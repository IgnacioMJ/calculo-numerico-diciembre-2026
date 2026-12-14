# test_pegado.py — Lo pegado en la tabla desde una planilla (motor/pegado.py)
# y el cambio de separador de la página.
#
# Qué verifica:
#   - el corte en filas y campos con tabuladores, como lo deja Excel (CRLF,
#     comillas con saltos de línea), con CR solo y con renglones vacíos al
#     final; unas comillas sin cerrar no dan error;
#   - el encabezado sugerido, el tamaño y las muestras;
#   - que pasar un texto al otro separador conserve, leído con el separador
#     nuevo, el mismo valor (bit a bit), el mismo problema y los mismos
#     avisos que el original con el suyo, en todos los textos pegados;
#   - las celdas que faltan quedan vacías (no se rellenan), y los nombres
#     del encabezado se completan con '' hasta el ancho de la tabla;
#   - los topes de filas, columnas y caracteres;
#   - que los generadores entreguen avance.
import struct

import pytest

from motor import archivo_csv, datos, numeros, pegado

TAB = chr(9)
CRLF = chr(13) + chr(10)


def correr(generador):
    """Recorre un generador del motor y devuelve (avances, resultado)."""
    avances = []
    try:
        while True:
            avances.append(next(generador))
    except StopIteration as fin:
        return avances, fin.value


def bits(valor):
    """El patrón de 64 bits de un double (None si no hay valor)."""
    return None if valor is None else struct.pack('>d', valor).hex()


def lectura(texto, separador):
    """Valor (bits), error y avisos de leer un texto con un separador."""
    leido = numeros.leer_numero(texto, separador)
    return bits(leido.valor), leido.error, [a.codigo for a in leido.avisos]


def test_corta_como_el_portapapeles_de_excel():
    texto = 'x' + TAB + 'y' + CRLF + '1.5' + TAB + '"a' + CRLF + 'b"' + CRLF + '2' + TAB + '3' + CRLF
    avances, leido = correr(pegado.leer_pegado(texto, '.', '.', True))
    assert leido.problema is None
    assert leido.nombres == ['x', 'y']
    assert leido.filas == [['1.5', 'a' + CRLF + 'b'], ['2', '3']]
    assert len(avances) > 0


def test_cr_solo_y_renglones_vacios_al_final():
    cr = chr(13)
    _, leido = correr(pegado.leer_pegado('1' + TAB + '2' + cr + '3' + TAB + '4' + cr + cr + cr, ',', ',', False))
    assert leido.filas == [['1', '2'], ['3', '4']]


def test_comillas_sin_cerrar_no_dan_error():
    _, leido = correr(pegado.leer_pegado('a' + TAB + '"b' + CRLF + '1' + TAB + '2' + CRLF, ',', ',', False))
    assert leido.problema is None
    assert leido.filas == [['a', '"b'], ['1', '2']]


def test_celdas_que_faltan_quedan_vacias():
    texto = 'n' + CRLF + '1' + TAB + '2' + TAB + '3' + CRLF + '4' + CRLF
    _, leido = correr(pegado.leer_pegado(texto, ',', ',', True))
    assert leido.nombres == ['n', '', '']
    assert leido.filas == [['1', '2', '3'], ['4', '', '']]


def test_vacio():
    _, analisis = correr(pegado.analizar_pegado(''))
    assert (analisis.filas, analisis.columnas, analisis.encabezado, analisis.muestras) == (0, 0, False, [])
    _, leido = correr(pegado.leer_pegado('', ',', ',', False))
    assert (leido.nombres, leido.filas, leido.problema) == ([], [], None)


def test_analizar_sugiere_encabezado_y_da_muestras():
    texto = 't' + TAB + 'latencia' + CRLF + '10' + TAB + '1.25' + CRLF + '50' + TAB + '2.5' + CRLF
    avances, analisis = correr(pegado.analizar_pegado(texto))
    assert analisis.encabezado and analisis.filas == 2 and analisis.columnas == 2
    assert analisis.muestras == ['10', '1.25'] and analisis.problema is None
    assert len(avances) > 0
    # Solo números: sin encabezado. Una sola fila, aunque tenga texto: tampoco
    # (no quedarían datos).
    _, analisis = correr(pegado.analizar_pegado('1' + TAB + '2' + CRLF + '3' + TAB + '4'))
    assert not analisis.encabezado and analisis.filas == 2
    _, analisis = correr(pegado.analizar_pegado('a' + TAB + 'b'))
    assert not analisis.encabezado and analisis.filas == 1


# Textos de las dos clases: números con cada separador, con exponente, con
# signo, con los dos separadores o con un grupo de miles, vacíos, con
# espacios en los bordes y textos que no son números.
TEXTOS = ['1.5', '1,5', '-0.0', '-0,0', '1.234,5', '1,234.5', '1,234', '1.234', '1e3', '1,5E-3', '1.5e+3',
          ',5', '5,', '.5', '5.', ',', '.', '', ' 2,5 ', '1e-400', '1e400', '1e-310', 'texto', '1.2.3',
          '1,2,3', '0x10', '1_000', '+7', '١٢']


@pytest.mark.parametrize('texto', TEXTOS)
@pytest.mark.parametrize('separador_pegado', [',', '.'])
def test_el_otro_separador_conserva_valor_problema_y_avisos(texto, separador_pegado):
    """Pegado con un separador en una página con el otro: el texto que
    queda, leído con el separador de la página, se lee igual que el original
    con el suyo."""
    separador = '.' if separador_pegado == ',' else ','
    _, leido = correr(pegado.leer_pegado(texto + TAB + '1' + CRLF, separador_pegado, separador, False))
    assert lectura(leido.filas[0][0], separador) == lectura(texto, separador_pegado)


def test_con_el_mismo_separador_no_cambia_nada():
    texto = TAB.join(TEXTOS) + CRLF
    _, leido = correr(pegado.leer_pegado(texto, ',', ',', False))
    assert leido.filas == [TEXTOS]


def test_tope_de_filas_y_de_columnas():
    filas = CRLF.join(['1'] * (datos.MAX_FILAS + 1)) + CRLF
    _, leido = correr(pegado.leer_pegado(filas, ',', ',', False))
    assert leido.filas == [] and leido.problema.datos['parametro'] == datos.PARAM_FILAS
    assert leido.problema.datos['cantidad'] == datos.MAX_FILAS + 1
    # Con encabezado, la primera fila no cuenta.
    _, leido = correr(pegado.leer_pegado('n' + CRLF + filas, ',', ',', True))
    assert leido.problema.datos['parametro'] == datos.PARAM_FILAS
    _, leido = correr(pegado.leer_pegado('n' + CRLF + CRLF.join(['1'] * datos.MAX_FILAS), ',', ',', True))
    assert leido.problema is None and len(leido.filas) == datos.MAX_FILAS
    columnas = TAB.join(['1'] * (datos.MAX_COLUMNAS + 1))
    _, analisis = correr(pegado.analizar_pegado(columnas))
    assert analisis.problema.datos['parametro'] == datos.PARAM_COLUMNAS
    _, leido = correr(pegado.leer_pegado(TAB.join(['1'] * datos.MAX_COLUMNAS), ',', ',', False))
    assert leido.problema is None


def test_tope_de_caracteres():
    texto = 'x' * (archivo_csv.MAX_CARACTERES_ARCHIVO + 1)
    _, analisis = correr(pegado.analizar_pegado(texto))
    assert analisis.problema.datos['parametro'] == datos.PARAM_ARCHIVO
    _, leido = correr(pegado.leer_pegado(texto, ',', ',', False))
    assert leido.problema.datos['parametro'] == datos.PARAM_ARCHIVO and leido.filas == []


def test_separador_no_valido_es_error_de_la_pagina():
    with pytest.raises(ValueError):
        correr(pegado.leer_pegado('1', ';', ',', False))


def test_cambiar_separador_de_textos():
    listas = [TEXTOS, ['texto'], []]
    avances, cambiadas = correr(pegado.cambiar_separador_de_textos(listas))
    assert len(avances) >= len(listas)
    # Cambiar dos veces deja los textos como estaban.
    _, de_vuelta = correr(pegado.cambiar_separador_de_textos(cambiadas))
    assert de_vuelta == listas
    for k in range(len(TEXTOS)):
        assert lectura(cambiadas[0][k], '.') == lectura(TEXTOS[k], ',')


def test_cambiar_separador_avisa_cada_mil_textos():
    avances, _ = correr(pegado.cambiar_separador_de_textos([['1'] * 2500]))
    assert avances == [(1000, 2500), (2000, 2500), (2500, 2500)]
