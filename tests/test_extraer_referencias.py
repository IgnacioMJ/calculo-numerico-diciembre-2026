# test_extraer_referencias.py — Pruebas del extractor de planillas
# (herramientas/extraer_referencias.py) y de los JSON que genera.
#
# Qué verifica:
#   - las conversiones de columnas y rangos A1 y el traslado de fórmulas
#     compartidas (referencias relativas y absolutas, literales, funciones
#     como LOG10( que no son celdas);
#   - la deducción del criterio de corte ("<" o "≤") de los rótulos, con las
#     formas que aparecen en las planillas (IF(F17>$G$14,"Continua","Fin") es ≤);
#   - una planilla mínima armada en la prueba (zip con XML) de punta a punta:
#     cadenas compartidas, fórmula compartida, rótulos, textos omitidos y
#     celdas excluidas;
#   - que en el código no haya reglas privadas, y la configuración privada
#     (privado/planillas_privadas.json): sin el archivo, ninguna planilla
#     privada; con él, sus reglas, exclusiones, notas y nombres neutros de
#     hoja; mal formada, se rechaza entera; de punta a punta en una copia,
#     con y sin configuración, sin que el nombre del archivo quede escrito;
#   - que los JSON de tests/referencias/ tengan la forma esperada (bits en
#     hexadecimal, sin textos que no sean rótulos);
#   - que ningún archivo del repositorio tenga datos personales, si existe la
#     lista privado/palabras_prohibidas.txt (en la CI no existe: se omite) y
#     está git (el contenedor de referencia no lo trae: se omite y la revisión
#     vale la de la PC).
# Valores esperados: escritos a mano a partir de la especificación de
# SpreadsheetML y de fórmulas de planillas reales.

import json
import os
import shutil
import subprocess
import sys
import zipfile

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'herramientas'))

import extraer_referencias as er  # noqa: E402


def test_columnas_y_rangos():
    """A ↔ 1, Z ↔ 26, AA ↔ 27, XFD ↔ 16384; un rango da todas sus celdas."""
    for letras, numero in [('A', 1), ('Z', 26), ('AA', 27), ('AZ', 52), ('XFD', 16384)]:
        assert er.columna_a_numero(letras) == numero
        assert er.numero_a_columna(numero) == letras
    assert er.celdas_de_rango('D10:E12') == {'D10', 'D11', 'D12', 'E10', 'E11', 'E12'}
    assert er.celdas_de_rango('F15') == {'F15'}


@pytest.mark.parametrize('formula, dc, df, esperada', [
    ('IF(F17>$G$14,"Continua","Fin")', 0, 1, 'IF(F18>$G$14,"Continua","Fin")'),
    ('B17+$B$15', 0, 1, 'B18+$B$15'),
    ('$A1+A$1', 2, 3, '$A4+C$1'),
    ('LOG10(A2)*EXP(B2)', 1, 1, 'LOG10(B3)*EXP(C3)'),
    ('IF(A1<0,"A1","B2")', 1, 0, 'IF(B1<0,"A1","B2")'),       # los literales no se tocan
    ('Hoja1!B3+B3', 0, 2, 'Hoja1!B5+B5'),
    ('RK4!B5+1', 0, 1, 'RK4!B6+1'),                            # hoja con forma de celda
    ('TP6!A1', 1, 0, 'TP6!B1'),                                # otra hoja con forma de celda
    ("'Hoja 1'!B3+'TP6 x'!C2", 0, 1, "'Hoja 1'!B4+'TP6 x'!C3"),  # hojas entre comillas
    ("'RK4'!B5+'O''Neil'!A1", 0, 1, "'RK4'!B6+'O''Neil'!A2"),     # '' escapada
    ('SUM(C4:C9)', 0, 1, 'SUM(C5:C10)'),
])
def test_trasladar_formula(formula, dc, df, esperada):
    """Las relativas se mueven, las absolutas quedan, LOG10( es una función y
    los nombres de hoja (con forma de celda o entre comillas) no se tocan."""
    assert er.trasladar_formula(formula, dc, df) == esperada


@pytest.mark.parametrize('formula, relacion', [
    ('IF(F4<$I$2,"FIN","SIGO")', '<'),
    ('IF(F17>$G$14,"Continua","Fin")', '≤'),       # rótulos Continua/Fin
    ('IF(F4<=$I$2,"fin","continuar")', '≤'),
    ('IF(F4>=$I$2,"SIGUE","FIN")', '<'),
    ('IF($I$2>F4,"FIN","SIGO")', '<'),             # EMA a la izquierda
    ('IF(I12<0,C12,E12)', None),                    # no es un rótulo
    ('IF(F4<$I$2,"FIN","otro")', None),
])
def test_criterio_de_corte(formula, relacion):
    """El criterio sale de la condición en la que el rótulo dice FIN."""
    criterio = er.criterio_de_corte(formula)
    assert (None if criterio is None else criterio[0]) == relacion


def armar_xlsx(ruta):
    """Planilla mínima: una hoja "Datos" con un número, un texto escrito a
    mano, una fórmula compartida en B2:B3, dos rótulos y un error."""
    libro = ('<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
             'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
             '<sheets><sheet name="Datos" sheetId="1" r:id="rId1"/></sheets></workbook>')
    relaciones = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                  '<Relationship Id="rId1" Type="worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
    cadenas = ('<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
               '<si><t>Alumno X</t></si><si><r><t>SI</t></r><r><t>GO</t></r></si></sst>')
    hoja = ('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1"><v>0.1</v></c></row>'
            '<row r="2"><c r="B2"><f t="shared" ref="B2:B3" si="0">B1*2</f><v>0.2</v></c>'
            '<c r="C2" t="str"><f>IF(B2&lt;$E$1,"fin","continuar")</f><v>continuar</v></c></row>'
            '<row r="3"><c r="B3"><f t="shared" si="0"/><v>0.4</v></c>'
            '<c r="C3" t="s"><v>1</v></c><c r="D3" t="e"><v>#DIV/0!</v></c></row>'
            '</sheetData></worksheet>')
    with zipfile.ZipFile(ruta, 'w') as z:
        z.writestr('xl/workbook.xml', libro)
        z.writestr('xl/_rels/workbook.xml.rels', relaciones)
        z.writestr('xl/sharedStrings.xml', cadenas)
        z.writestr('xl/worksheets/sheet1.xml', hoja)


def test_planilla_minima(tmp_path, monkeypatch):
    """De punta a punta: el texto escrito a mano no se exporta, la fórmula
    compartida se traslada, los rótulos se normalizan (también uno partido en
    dos <t>), el corte es "<" y la celda excluida queda marcada."""
    ruta = tmp_path / 'prueba.xlsx'
    armar_xlsx(str(ruta))
    monkeypatch.setitem(er.EXCLUIDAS, 'prueba', {'Datos': [('B3', 'nota de prueba')]})
    datos, avisos = er.extraer_planilla(str(ruta), 'prueba')
    assert avisos == []
    hoja = datos['hojas'][0]
    filas = {f['fila']: f['celdas'] for f in hoja['filas']}
    assert 'A' not in filas[1] and hoja['textos_omitidos'] == 1
    assert filas[1]['B'] == {'ref': 'B1', 'tipo': 'numero', 'bits': '3fb999999999999a', 'texto_excel': '0.1'}
    assert filas[3]['B']['formula'] == 'B2*2' and filas[3]['B']['excluida'] == 'nota de prueba'
    assert filas[2]['C']['rotulo'] == 'SIGO' and filas[2]['C']['original'] == 'continuar'
    assert filas[3]['C']['rotulo'] == 'SIGO' and filas[3]['C']['original'] == 'SIGO'
    assert filas[3]['D'] == {'ref': 'D3', 'tipo': 'error', 'valor': '#DIV/0!'}
    assert hoja['corte']['relacion'] == '<'
    assert 'Alumno' not in json.dumps(datos, ensure_ascii=False)


def test_reglas_reconocen_por_partes_sin_datos_personales():
    """Las reglas públicas reconocen las planillas por textos genéricos; en
    el código no hay ninguna privada (salen de la configuración privada), y
    una regla privada de prueba se reconoce como privada."""
    assert er.regla_de('TP6 Apellido Nombre - Cálculo Numérico.xlsx') == ('tp6', False)
    assert er.regla_de('otra.xlsx') is None
    assert all(not privada for _, _, _, privada in er.REGLAS)
    reglas = er.REGLAS + [('contiene', 'Examen de prueba', 'privada_z', True)]
    assert er.regla_de('Apellido - Examen de prueba 2026.xlsx', reglas) == ('privada_z', True)
    assert er.regla_de('Apellido - Examen de prueba 2026.xlsx') is None


def escribir_configuracion(ruta, planillas):
    """Escribe una configuración privada de prueba con esas planillas."""
    with open(ruta, 'w', encoding='utf-8') as archivo:
        json.dump({'planillas': planillas}, archivo, ensure_ascii=False)


def test_configuracion_privada(tmp_path):
    """Sin el archivo (la CI) no hay planillas privadas. Con él, cada
    entrada trae sus siete claves: las optativas, vacías si faltan, y las
    exclusiones como pares (rango, nota), como en EXCLUIDAS."""
    assert er.leer_configuracion(str(tmp_path / 'no_esta.json')) == []
    ruta = str(tmp_path / 'configuracion.json')
    escribir_configuracion(ruta, [
        {'modo': 'contiene', 'texto': 'Examen de prueba', 'alias': 'privada_z',
         'excluidas': {'Datos': [['B3', 'nota de prueba']]}, 'notas': {'Datos': ['una nota']},
         'hojas': {'Datos': 'datos de prueba'}},
        {'modo': 'igual', 'texto': 'otro.xlsx', 'alias': 'privada_y'},
    ])
    completa, minima = er.leer_configuracion(ruta)
    assert completa == {'modo': 'contiene', 'texto': 'Examen de prueba', 'alias': 'privada_z',
                        'excluidas': {'Datos': [('B3', 'nota de prueba')]}, 'notas': {'Datos': ['una nota']},
                        'hojas': {'Datos': 'datos de prueba'}}
    assert minima == {'modo': 'igual', 'texto': 'otro.xlsx', 'alias': 'privada_y',
                      'excluidas': {}, 'notas': {}, 'hojas': {}}


@pytest.mark.parametrize('entrada', [
    'no es un objeto',
    {'modo': 'parecido', 'texto': 'x', 'alias': 'privada_z'},                    # modo desconocido
    {'modo': 'igual', 'texto': '', 'alias': 'privada_z'},                        # sin texto
    {'modo': 'igual', 'texto': 'x', 'alias': 'tp9'},                             # alias sin privada_
    {'modo': 'igual', 'texto': 'x', 'alias': 'privada_Z'},                       # mayúscula
    {'modo': 'igual', 'texto': 'x', 'alias': 'privada_z', 'excluidas': {'Datos': ['B3']}},
    {'modo': 'igual', 'texto': 'x', 'alias': 'privada_z', 'notas': {'Datos': 'una nota'}},
    {'modo': 'igual', 'texto': 'x', 'alias': 'privada_z', 'hojas': {'Datos': ''}},
])
def test_configuracion_privada_mal_formada(tmp_path, entrada):
    """Una configuración que no tiene la forma esperada se rechaza entera
    (SystemExit), sin extraer ni escribir nada."""
    ruta = str(tmp_path / 'configuracion.json')
    escribir_configuracion(ruta, [entrada])
    with pytest.raises(SystemExit):
        er.leer_configuracion(ruta)


def test_planilla_privada_con_nombres_neutros(tmp_path):
    """Una planilla privada se escribe con el nombre neutro de cada hoja
    ("hoja N" por su posición, u otro si la configuración lo dice) y con
    las exclusiones y notas de la configuración, que nombran las hojas como
    en la planilla; el nombre original no queda en el JSON. Una hoja de la
    configuración que no existe da un aviso."""
    ruta = str(tmp_path / 'prueba.xlsx')
    armar_xlsx(ruta)
    privada = {'modo': 'igual', 'texto': 'prueba.xlsx', 'alias': 'privada_z',
               'excluidas': {'Datos': [('B3', 'nota de prueba')]}, 'notas': {'Datos': ['una nota']}, 'hojas': {}}
    datos, avisos = er.extraer_planilla(ruta, 'privada_z', privada)
    assert avisos == []
    hoja = datos['hojas'][0]
    assert hoja['nombre'] == 'hoja 1' and hoja['notas'] == ['una nota']
    filas = {f['fila']: f['celdas'] for f in hoja['filas']}
    assert filas[3]['B']['excluida'] == 'nota de prueba'
    assert 'Datos' not in json.dumps(datos, ensure_ascii=False)
    datos, avisos = er.extraer_planilla(ruta, 'privada_z', dict(privada, hojas={'Datos': 'datos de prueba'}))
    assert avisos == [] and datos['hojas'][0]['nombre'] == 'datos de prueba'
    _, avisos = er.extraer_planilla(ruta, 'privada_z', dict(privada, notas={'Otra': ['x']}))
    assert len(avisos) == 1 and '"Otra"' in avisos[0]


def test_principal_con_y_sin_configuracion(tmp_path, monkeypatch, capsys):
    """De punta a punta, en una copia: sin configuración privada (la CI) se
    extrae solo la planilla pública y la privada cuenta como "sin regla";
    con la configuración, la privada va a privado/referencias/ con su alias
    y sus hojas neutras. Ni lo escrito ni lo mostrado tiene el nombre del
    archivo ni el texto de la regla."""
    material = tmp_path / 'material'
    material.mkdir()
    armar_xlsx(str(material / 'excel diferencias divididas.xlsx'))
    armar_xlsx(str(material / 'Alumno - Examen de prueba.xlsx'))
    repositorio = tmp_path / 'repositorio'
    monkeypatch.setattr(er, 'RAIZ', str(repositorio))
    configuracion = str(tmp_path / 'configuracion.json')
    assert er.principal([str(material)], configuracion) == 0
    publica = repositorio / 'tests' / 'referencias' / 'diferencias_divididas.json'
    assert publica.is_file() and not (repositorio / 'privado').exists()
    assert '1 planilla(s) sin regla' in capsys.readouterr().out
    escribir_configuracion(configuracion, [{'modo': 'contiene', 'texto': 'Examen de prueba', 'alias': 'privada_z'}])
    assert er.principal([str(material)], configuracion) == 0
    salida = capsys.readouterr().out
    privada = repositorio / 'privado' / 'referencias' / 'privada_z.json'
    texto = privada.read_text(encoding='utf-8')
    assert json.loads(texto)['hojas'][0]['nombre'] == 'hoja 1'
    # La hoja pública se sigue llamando "Datos"; la privada, no.
    renglon = next(r for r in salida.splitlines() if 'privada_z.json' in r)
    assert 'Datos' not in texto and 'Datos' not in renglon
    for nombre in ('Alumno', 'Examen'):
        assert nombre not in texto and nombre not in salida


CARPETA_REFERENCIAS = os.path.join(RAIZ, 'tests', 'referencias')


@pytest.mark.skipif(not os.path.isdir(CARPETA_REFERENCIAS), reason='todavía no hay referencias extraídas')
def test_forma_de_las_referencias():
    """Cada celda es un número con bits de 16 cifras hexadecimales, un
    rótulo SIGO/FIN, un booleano, un error o una fórmula sin valor."""
    nombres = sorted(n for n in os.listdir(CARPETA_REFERENCIAS) if n.endswith('.json'))
    assert nombres
    for nombre in nombres:
        with open(os.path.join(CARPETA_REFERENCIAS, nombre), encoding='utf-8') as archivo:
            datos = json.load(archivo)
        assert datos['descripcion'] and datos['alias'] + '.json' == nombre
        for hoja in datos['hojas']:
            for fila in hoja['filas']:
                for celda in fila['celdas'].values():
                    assert celda['tipo'] in ('numero', 'rotulo', 'booleano', 'error', 'sin_valor')
                    if celda['tipo'] == 'numero':
                        assert len(celda['bits']) == 16
                        int(celda['bits'], 16)
                    if celda['tipo'] == 'rotulo':
                        assert celda['rotulo'] in ('SIGO', 'FIN')


LISTA_PROHIBIDAS = os.path.join(RAIZ, 'privado', 'palabras_prohibidas.txt')


@pytest.mark.skipif(not os.path.isfile(LISTA_PROHIBIDAS), reason='sin privado/palabras_prohibidas.txt (CI)')
@pytest.mark.skipif(shutil.which('git') is None, reason='sin git (contenedor de referencia): la revisión corre en la PC')
def test_sin_datos_personales_en_el_repositorio():
    """Ningún archivo que git versionaría (seguidos o nuevos no ignorados)
    contiene una palabra de la lista privada."""
    with open(LISTA_PROHIBIDAS, encoding='utf-8') as archivo:
        palabras = [linea.strip().lower() for linea in archivo if linea.strip()]
    salida = subprocess.run(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'],
                            cwd=RAIZ, capture_output=True, check=True).stdout
    encontrados = []
    for ruta in salida.decode('utf-8').split('\0'):
        if not ruta:
            continue
        with open(os.path.join(RAIZ, ruta), 'rb') as archivo:
            contenido = archivo.read().decode('utf-8', 'replace').lower()
        for palabra in palabras:
            if palabra in contenido or palabra in ruta.lower():
                encontrados.append(ruta)
    assert encontrados == []
