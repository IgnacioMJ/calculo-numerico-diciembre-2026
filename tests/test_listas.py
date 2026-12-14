# test_listas.py — Las listas y matrices de números de los formularios de las
# unidades (vista.Formulario.lista y .matriz) con renglones o celdas vacías.
#
# Qué verifica (al pegar en una unidad una columna de Excel con celdas
# vacías, los renglones vacíos no pueden desaparecer ni correr los pares x-y
# sin aviso):
#   - un renglón vacío (o solo con espacios, tabuladores o punto y coma)
#     entre renglones con algo escrito es "número no válido" en su campo,
#     con el renglón (o los renglones, con los demás contados), y la lista no
#     se lee;
#   - los renglones vacíos del principio y del final no cuentan, con saltos
#     de línea de Windows (CRLF), de Unix (LF) o CR solo;
#   - una lista en una línea, o en varios renglones con varios números cada
#     uno, se lee como antes;
#   - una columna con un renglón vacío en las dos unidades que leen pares
#     x-y (interpolación y derivación e integración): la página muestra el
#     problema en el campo x y no calcula (si no, emparejaría (15; 60) en
#     lugar de (10; 60), sin ningún problema).
#
# Y las celdas vacías (al pegar una fila de Excel con celdas vacías, los
# tabuladores seguidos no se pueden ignorar: los pares, o los coeficientes
# de una fila de A, se correrían sin aviso):
#   - una celda vacía marcada por tabulador o punto y coma, entre valores o
#     al principio o al final de un renglón con valores, es "número no
#     válido" en su campo, con el renglón y la posición, en las listas y en
#     las matrices;
#   - varios espacios seguidos siguen siendo un solo separador;
#   - una celda vacía en interpolación (en x y en y) y en la A de SEL: la
#     página marca el campo y no calcula.

import pytest

import test_dif_int
import test_interpolacion
import test_sel
from motor import resultado as r
from ui import catalogo, vista

# Un caso de prueba: x con la tercera celda vacía e y con la última,
# copiadas de Excel (CRLF y un salto de línea al final).
X_CON_HUECO = '0\r\n5\r\n\r\n15\r\n20\r\n25\r\n'
Y_CON_HUECO = '38\r\n46\r\n60\r\n66\r\n71\r\n\r\n'

MENSAJE_RENGLON_3 = 'Número no válido: el renglón 3 está vacío.'


def leer(texto, separador=','):
    """La lista del campo x y sus problemas, como (campo, mensaje)."""
    formulario = vista.Formulario({'separador': separador, 'x': texto})
    valores = formulario.lista('x')
    return valores, [(campo, catalogo.mensaje(problema, separador).mensaje)
                     for campo, problema in formulario.problemas]


@pytest.mark.parametrize('fin', ['\r\n', '\n', '\r'])
def test_un_renglon_vacio_en_el_medio_es_un_error(fin):
    """Con cualquier salto de línea, el renglón vacío se marca con su número
    y la lista no se lee (no se saltea ni se rellena)."""
    valores, problemas = leer(fin.join(['0', '5', '', '15', '20', '25', '']))
    assert valores is None
    assert problemas == [('x', MENSAJE_RENGLON_3)]


@pytest.mark.parametrize('vacio', ['', ' ', '\t', ' ; ', ';'])
def test_lo_que_cuenta_como_renglon_vacio(vacio):
    """Un renglón solo con separadores de lista también está vacío."""
    assert leer('1\n' + vacio + '\n2') == (None, [('x', 'Número no válido: el renglón 2 está vacío.')])


def test_los_renglones_vacios_del_principio_y_del_final_no_cuentan():
    assert leer('\r\n \r\n1,5\r\n2\r\n\r\n\r\n') == ([1.5, 2.0], [])
    assert leer(Y_CON_HUECO) == ([38.0, 46.0, 60.0, 66.0, 71.0], [])


def test_las_listas_sin_renglones_vacios_se_leen_como_antes():
    """En una línea, en varios renglones, o con varios números por renglón."""
    assert leer('0 5 10;15') == ([0.0, 5.0, 10.0, 15.0], [])
    assert leer('0\n5\n10') == ([0.0, 5.0, 10.0], [])
    assert leer('0 5 10\r\n15 20') == ([0.0, 5.0, 10.0, 15.0, 20.0], [])
    assert leer('1.5\n2.5', '.') == ([1.5, 2.5], [])
    assert leer('') == ([], [])


def test_varios_renglones_vacios_se_listan_y_los_demas_se_cuentan():
    """Los primeros MAX_RENGLONES_LISTADOS van con su número; los demás, como
    "y N más" (los renglones se cuentan desde 1, con los vacíos del
    principio, como los ve quien los pegó)."""
    assert leer('\n1\n\n\n2\n \n3') == (None, [('x', 'Número no válido: los renglones 3, 4 y 6 están vacíos.')])
    vacios = 15
    formulario = vista.Formulario({'separador': ',', 'x': '\n'.join(['1'] + [''] * vacios + ['2'])})
    assert formulario.lista('x') is None
    [(campo, problema)] = formulario.problemas
    assert problema.datos['cantidad'] == vacios
    assert problema.datos['renglones'] == list(range(2, 2 + catalogo.MAX_RENGLONES_LISTADOS))
    assert catalogo.mensaje(problema, ',').mensaje == (
        'Número no válido: los renglones 2, 3, 4, 5, 6, 7, 8, 9, 10, 11 y 5 más están vacíos.')


def test_el_renglon_vacio_y_un_numero_no_valido_se_marcan_los_dos():
    valores, problemas = leer('1\n\n1.5\n2')
    assert valores is None
    assert [mensaje for _, mensaje in problemas] == [
        'Número no válido: no se esperaba "." en la posición 2.',
        'Número no válido: el renglón 2 está vacío.']


def test_el_mensaje_tiene_sugerencia_con_los_dos_separadores():
    """Es un error de campo como los demás: código "número no válido", con
    sugerencia, y sin números escritos a mano (salen de los datos)."""
    formulario = vista.Formulario({'separador': '.', 'x': '1\n\n2'})
    formulario.lista('x')
    [(campo, problema)] = formulario.problemas
    assert (problema.lista, problema.codigo) == (r.ERROR_VALIDACION, r.NUMERO_NO_VALIDO)
    assert formulario.hay_problemas()
    for separador in ('.', ','):
        texto = catalogo.mensaje(problema, separador)
        assert texto.mensaje == 'Número no válido: el renglón 2 está vacío.'
        assert 'renglón por renglón' in texto.sugerencia


def test_interpolacion_no_corre_los_pares():
    """El caso con renglones vacíos en la interpolación: el problema va al campo
    x y no se calcula nada (ni tabla ni destacado)."""
    respuesta = test_interpolacion.respuesta({'x': X_CON_HUECO, 'y': Y_CON_HUECO})
    assert [(p['campo'], p['codigo'], p['mensaje']) for p in respuesta['problemas']] == [
        ('x', r.NUMERO_NO_VALIDO, MENSAJE_RENGLON_3)]
    assert respuesta['destacado'] is None and respuesta['tabla']['filas'] == []


def test_derivacion_e_integracion_no_corre_los_pares():
    """Lo mismo en la tabla de derivación e integración."""
    respuesta = test_dif_int._respuesta(dict(test_dif_int.EJEMPLO, x=X_CON_HUECO, y=Y_CON_HUECO))
    assert [(p['campo'], p['codigo'], p['mensaje']) for p in respuesta['problemas']] == [
        ('x', r.NUMERO_NO_VALIDO, MENSAJE_RENGLON_3)]
    assert respuesta['destacado'] is None


# ---------------------------------------------------------------------------
# Celdas vacías
# ---------------------------------------------------------------------------

def problemas_de_celdas(formulario):
    """Las celdas vacías anotadas en el formulario ([renglón, posición])."""
    return [problema.datos['celdas'] for _, problema in formulario.problemas
            if problema.datos.get('causa') == catalogo.CAUSA_CELDA_VACIA]


def test_el_caso_revisado_en_una_lista():
    """Una fila de Excel con la segunda celda vacía: no puede dar 0, 5, 20
    y 25 (el 5 pasaría a ser el segundo valor, sin aviso)."""
    assert leer('0\t\t5\t20\t25') == (None, [('x', 'Número no válido: la celda 2 del renglón 1 está vacía.')])


@pytest.mark.parametrize('texto, celdas', [
    ('0\t\t5', [[1, 2]]),         # dos tabuladores seguidos
    ('0;;5', [[1, 2]]),           # dos punto y coma seguidos
    ('0 ; ;5', [[1, 2]]),         # una celda solo con espacios
    ('0\t \t5', [[1, 2]]),
    ('0\t;5', [[1, 2]]),          # tabulador y punto y coma
    ('\t0\t5', [[1, 1]]),         # al principio del renglón
    (';0;5', [[1, 1]]),
    ('0\t5\t', [[1, 3]]),         # al final del renglón
    ('0;5;', [[1, 3]]),
    ('1\n2\t\t3', [[2, 2]]),      # en el segundo renglón
    ('1\r\n2\t\t3', [[2, 2]]),    # con salto de Windows (se cuenta uno)
])
def test_celdas_vacias_en_una_lista(texto, celdas):
    """La celda vacía hace no válida la lista y se informa con su renglón y
    su posición (desde 1, contando las celdas del renglón)."""
    formulario = vista.Formulario({'separador': ',', 'x': texto})
    assert formulario.lista('x') is None
    assert problemas_de_celdas(formulario) == [celdas]
    assert formulario.hay_problemas()


def test_los_espacios_siguen_siendo_un_solo_separador():
    """Varios espacios seguidos (al alinear) no marcan celdas vacías, ni los
    espacios alrededor de un tabulador o de un punto y coma, ni los del
    principio y del final del renglón."""
    assert leer('0   5    20') == ([0.0, 5.0, 20.0], [])
    assert leer('  0 \t 5  ') == ([0.0, 5.0], [])
    assert leer('0 ; 5 ;  20') == ([0.0, 5.0, 20.0], [])
    assert leer('0\t5\r\n20\t25\r\n') == ([0.0, 5.0, 20.0, 25.0], [])


def test_varias_celdas_vacias_se_listan_y_las_demas_se_cuentan():
    """Las primeras MAX_CELDAS_LISTADAS van con su renglón y su posición;
    las demás, como "y N más"."""
    assert leer('\t1\t\t2\t') == (None, [('x', 'Número no válido: están vacías la celda 1 del renglón 1, la celda 3 '
                                           'del renglón 1 y la celda 5 del renglón 1.')])
    vacias = catalogo.MAX_CELDAS_LISTADAS + 2
    formulario = vista.Formulario({'separador': ',', 'x': '1' + '\t' * (vacias + 1) + '2'})
    assert formulario.lista('x') is None
    [(campo, problema)] = formulario.problemas
    assert problema.datos['cantidad'] == vacias
    assert problema.datos['celdas'] == [[1, k] for k in range(2, 2 + catalogo.MAX_CELDAS_LISTADAS)]
    assert catalogo.mensaje(problema, ',').mensaje.endswith('y 2 más.')


def test_la_celda_vacia_tiene_sugerencia_con_los_dos_separadores():
    """Es un error de campo como los demás: "número no válido", con una
    sugerencia que dice que los espacios no separan celdas."""
    formulario = vista.Formulario({'separador': '.', 'x': '1;;2'})
    formulario.lista('x')
    [(campo, problema)] = formulario.problemas
    assert (problema.lista, problema.codigo) == (r.ERROR_VALIDACION, r.NUMERO_NO_VALIDO)
    for separador in ('.', ','):
        texto = catalogo.mensaje(problema, separador)
        assert texto.mensaje == 'Número no válido: la celda 2 del renglón 1 está vacía.'
        assert 'varios seguidos cuentan como uno solo' in texto.sugerencia


def test_celda_vacia_y_renglon_vacio_se_marcan_los_dos():
    valores, problemas = leer('1\t\t2\n\n3')
    assert valores is None
    assert [mensaje for _, mensaje in problemas] == [
        'Número no válido: la celda 2 del renglón 1 está vacía.', 'Número no válido: el renglón 2 está vacío.']


def leer_matriz(texto):
    """La matriz del campo A y las celdas vacías anotadas."""
    formulario = vista.Formulario({'separador': ',', 'A': texto})
    return formulario.matriz('A'), problemas_de_celdas(formulario)


def test_matriz_con_celdas_vacias():
    """En una matriz, una celda vacía correría los coeficientes de columna:
    la matriz no se lee. Los renglones se cuentan como en la lista (un salto
    de Windows es uno solo, también para el número de renglón)."""
    assert leer_matriz('1\t\t2\n3\t4') == (None, [[[1, 2]]])
    assert leer_matriz('1;2;\n3;4') == (None, [[[1, 3]]])
    assert leer_matriz('1\t2\r\n3\t\t4\r\n') == (None, [[[2, 2]]])
    assert leer_matriz('\t1\t2\r\n;3;4') == (None, [[[1, 1], [2, 1]]])


def test_matriz_sin_celdas_vacias_se_lee_como_antes():
    """Espacios alineados, tabuladores, punto y coma y renglones vacíos (que
    en una matriz no corren nada: cada renglón es una fila)."""
    assert leer_matriz('1   2\n3    4') == ([[1.0, 2.0], [3.0, 4.0]], [])
    assert leer_matriz('1\t2\r\n3\t4\r\n') == ([[1.0, 2.0], [3.0, 4.0]], [])
    assert leer_matriz('1; 2\n\n3 ;4') == ([[1.0, 2.0], [3.0, 4.0]], [])


def test_interpolacion_no_corre_los_pares_de_una_fila_de_excel():
    """En la página de interpolación: x e y pegadas como filas de Excel,
    cada una con una celda vacía. Las dos se marcan y no se calcula nada
    (no quedan 4 pares sin ningún problema)."""
    respuesta = test_interpolacion.respuesta({'x': '0\t\t5\t20\t25', 'y': '38\t46\t\t71\t74'})
    assert [(p['campo'], p['codigo'], p['mensaje']) for p in respuesta['problemas']] == [
        ('x', r.NUMERO_NO_VALIDO, 'Número no válido: la celda 2 del renglón 1 está vacía.'),
        ('y', r.NUMERO_NO_VALIDO, 'Número no válido: la celda 3 del renglón 1 está vacía.')]
    assert respuesta['destacado'] is None and respuesta['tabla']['filas'] == []


def test_sel_no_corre_los_coeficientes():
    """En la página de SEL, una celda vacía en la primera fila de A (pegada
    con tabuladores) marca el campo A y no se calcula."""
    renglones = test_sel.EJEMPLO['A'].replace('\r\n', '\n').split('\n')
    numeros = renglones[0].replace(';', ' ').replace('\t', ' ').split()
    renglones[0] = numeros[0] + '\t\t' + '\t'.join(numeros[1:])
    respuesta = test_sel._respuesta(dict(test_sel.EJEMPLO, A='\n'.join(renglones)))
    [problema] = respuesta['problemas']
    assert (problema['campo'], problema['codigo']) == ('A', r.NUMERO_NO_VALIDO)
    assert problema['mensaje'] == 'Número no válido: la celda 2 del renglón 1 está vacía.'
    assert respuesta['destacado'] is None
