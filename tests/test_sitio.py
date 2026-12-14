# test_sitio.py — Controles del sitio publicado y de la capa de interfaz.
#
# Qué verifica:
#   - que _site/ (armado por herramientas/armar_sitio.py en una carpeta
#     temporal) no tenga tests/, herramientas/, docs/, privado/,
#     ejemplos/parciales/ ni archivos ocultos, y sí index.html y css/;
#   - que el motor vaya solo empaquetado (py/motor-<sello>.zip, sin los .py
#     sueltos), con todos los .py de py/motor/ y py/ui/, el sello en
#     ui/sello.py y en js/sello.js, y que el paquete sea determinista;
#   - que el sello de git lleve la huella de los cambios sin commit, y que
#     en el sitio armado cada CSS y JS propio se pida con ?v=<sello> (en las
#     páginas y en los import), sin tocar las fuentes ni js/vendor/;
#   - que rearmar funcione con la carpeta del sitio abierta por otro proceso
#     (su directorio de trabajo, como un servidor que sirve desde _site/):
#     la carpeta queda y cambia lo de adentro; que un armado que falla no
#     toque el sitio, y que un reemplazo que falla a mitad se deshaga y deje
#     el armado nuevo completo en <destino>.nuevo;
#   - que, si MathJax y Pyodide están instalados (npm ci), _site/ los tenga
#     en js/vendor/ (MathJax sin los archivos para Node, con la fuente
#     CHTML, y que index.html lo cargue desde ahí después de su
#     configuración; Pyodide solo con lo necesario para arrancar);
#   - que JavaScript nunca pase números a texto: en js/ (con subcarpetas,
#     .js y .mjs, salvo js/vendor/) y en
#     los scripts de los .html publicados no aparecen toFixed, toPrecision,
#     toExponential, toLocaleString, toString, String(, Intl.NumberFormat,
#     plantillas con ${…} ni JSON.stringify (este último solo en
#     js/contrato.js, que antes controla que no haya números), salvo dentro
#     de la función coordenadaSvg de js/graficos-svg.js, delimitada por sus
#     comentarios marcadores, y coordenadaSvg no aparece en otro archivo;
#   - que la página escriba en el documento solo con js/escribir.js (que
#     rechaza lo que no es texto): fuera de ese archivo no hay textContent,
#     innerText, innerHTML, outerHTML, insertAdjacent…, document.write,
#     nodeValue, createTextNode, setAttribute, .value =, append, prepend,
#     replaceChildren, replaceWith, before ni after;
#   - que escribir.js rechace los números (con Node, si está), y que
#     coordenadaSvg escriba solo coordenadas de 0 a 1 en un elemento SVG.
#   - que ninguna página publicada enlace la carga de datos (carga.html, que
#     se sigue armando) y que el menú sea el mismo en las siete páginas: el
#     inicio y las cinco unidades, con aria-current en la entrada propia.

import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'herramientas'))

import armar_sitio  # noqa: E402

# Lo que nunca puede estar en _site/.
PROHIBIDAS = ['tests', 'herramientas', 'docs', 'privado', os.path.join('ejemplos', 'parciales')]

# Conversiones de número a texto de JavaScript: los métodos, las
# plantillas con ${…} y JSON.stringify.
CONVERSIONES = re.compile(r'toFixed|toPrecision|toExponential|toLocaleString|toString|String\(|Intl\.NumberFormat'
                          r'|\$\{|JSON\.stringify')

# JSON.stringify se permite solo acá: arma los mensajes del contrato después
# de controlar que no lleven números (armarPedido) o con textos fijos.
CON_STRINGIFY = {os.path.join('js', 'contrato.js')}

# Escrituras en el documento: solo en js/escribir.js.
ESCRITURAS = re.compile(r'\.textContent\s*\+?=|\.innerText\s*\+?=|\.innerHTML|\.outerHTML|insertAdjacent'
                        r'|document\.write|\.nodeValue\s*\+?=|createTextNode|\.setAttribute\('
                        r'|\.value\s*\+?=(?!=)|\.(?:append|prepend|replaceChildren|replaceWith|before|after)\(')
ESCRITOR = os.path.join('js', 'escribir.js')

# Marcadores de la única excepción.
INICIO_EXCEPCION = '// INICIO coordenadaSvg'
FIN_EXCEPCION = '// FIN coordenadaSvg'


def test_site_solo_lo_publicable(tmp_path):
    """_site/ tiene lo publicable y nada de lo prohibido."""
    destino = armar_sitio.armar(str(tmp_path / '_site'), con_vendor=os.path.isdir(armar_sitio.MATHJAX),
                                sello='prueba')
    assert os.path.isfile(os.path.join(destino, 'index.html'))
    assert os.path.isdir(os.path.join(destino, 'css'))
    for prohibida in PROHIBIDAS:
        assert not os.path.exists(os.path.join(destino, prohibida)), prohibida
    for directorio, carpetas, archivos in os.walk(destino):
        for nombre in carpetas + archivos:
            assert not nombre.startswith('.'), os.path.join(directorio, nombre)
            assert nombre != '__pycache__'


@pytest.mark.skipif(not os.path.isdir(armar_sitio.MATHJAX), reason='sin node_modules/ (contenedor de referencia)')
def test_site_trae_mathjax_local(tmp_path):
    """MathJax va en js/vendor/, sin lo de Node, y index.html lo carga de ahí."""
    destino = armar_sitio.armar(str(tmp_path / '_site'), sello='prueba')
    vendor = os.path.join(destino, 'js', 'vendor')
    assert os.path.isfile(os.path.join(vendor, 'mathjax', 'tex-chtml.js'))
    assert os.path.isfile(os.path.join(vendor, 'mathjax', 'sre', 'mathmaps', 'es.json'))
    assert os.path.isfile(os.path.join(vendor, '@mathjax', 'mathjax-newcm-font', 'chtml.js'))
    assert os.path.isdir(os.path.join(vendor, '@mathjax', 'mathjax-newcm-font', 'chtml', 'woff2'))
    for nombre in os.listdir(os.path.join(vendor, 'mathjax')):
        assert not nombre.startswith('node-main') and not nombre.startswith('require.'), nombre
    with open(os.path.join(destino, 'index.html'), encoding='utf-8') as archivo:
        html = archivo.read()
    # La configuración es propia (lleva el sello); MathJax no (js/vendor/).
    configuracion = html.index('src="js/mathjax-config.js?v=prueba"')
    componente = html.index('src="js/vendor/mathjax/tex-chtml.js"')
    assert configuracion < componente


    # Pyodide: solo lo que hace falta para arrancar sin paquetes extra.
    assert sorted(os.listdir(os.path.join(vendor, 'pyodide'))) == sorted(armar_sitio.ARCHIVOS_PYODIDE)


def test_site_sin_vendor_en_el_contenedor(tmp_path):
    """Sin MathJax ni Pyodide (con_vendor=False) el sitio se arma igual,
    sin js/vendor/."""
    destino = armar_sitio.armar(str(tmp_path / '_site'), con_vendor=False, sello='prueba')
    assert not os.path.exists(os.path.join(destino, 'js', 'vendor'))


def test_motor_solo_empaquetado_con_su_sello(tmp_path):
    """py/ tiene solo el paquete del sello; adentro están todos los .py de
    py/motor/ y py/ui/ (sin __pycache__), con el sello en ui/sello.py, y la
    página tiene el mismo en js/sello.js."""
    destino = armar_sitio.armar(str(tmp_path / '_site'), con_vendor=False, sello='abc123-modificado')
    assert os.listdir(os.path.join(destino, 'py')) == ['motor-abc123-modificado.zip']
    with zipfile.ZipFile(os.path.join(destino, 'py', 'motor-abc123-modificado.zip')) as paquete:
        nombres = paquete.namelist()
        sello_py = paquete.read('ui/sello.py').decode('utf-8')
        motor_numeros = paquete.read('motor/numeros.py')
        infos = paquete.infolist()
    esperados = []
    for carpeta in armar_sitio.PAQUETE_MOTOR:
        for nombre in os.listdir(os.path.join(armar_sitio.RAIZ, 'py', carpeta)):
            if nombre.endswith('.py'):
                esperados.append(carpeta + '/' + nombre)
    assert nombres == sorted(esperados)
    assert "SELLO = 'abc123-modificado'" in sello_py
    with open(os.path.join(armar_sitio.RAIZ, 'py', 'motor', 'numeros.py'), 'rb') as archivo:
        assert motor_numeros == archivo.read()
    assert all(info.date_time == armar_sitio.FECHA_ZIP for info in infos)
    with open(os.path.join(destino, 'js', 'sello.js'), encoding='utf-8') as archivo:
        assert "export const SELLO = 'abc123-modificado';" in archivo.read()
    # Ni el sello de desarrollo ni los .py sueltos llegan al sitio.
    with open(os.path.join(armar_sitio.RAIZ, 'js', 'sello.js'), encoding='utf-8') as archivo:
        assert "export const SELLO = 'desarrollo';" in archivo.read()
    assert not os.path.exists(os.path.join(destino, 'py', 'motor'))


def test_paquete_determinista(tmp_path):
    """Dos armados con el mismo sello dan el mismo .zip, byte a byte."""
    bytes_de = []
    for nombre in ('a', 'b'):
        destino = armar_sitio.armar(str(tmp_path / nombre), con_vendor=False, sello='prueba')
        with open(os.path.join(destino, 'py', 'motor-prueba.zip'), 'rb') as archivo:
            bytes_de.append(archivo.read())
    assert bytes_de[0] == bytes_de[1]


@pytest.mark.parametrize('sello', ['', 'Mayus', '../x', 'a' * 65, 'con espacio'])
def test_sello_no_valido(sello, tmp_path):
    with pytest.raises(SystemExit):
        armar_sitio.armar(str(tmp_path / '_site'), con_vendor=False, sello=sello)


def contenido(carpeta):
    """Cada archivo de 'carpeta' (ruta relativa con /) con sus bytes."""
    archivos = {}
    for directorio, _, nombres in os.walk(carpeta):
        for nombre in nombres:
            ruta = os.path.join(directorio, nombre)
            with open(ruta, 'rb') as archivo:
                archivos[os.path.relpath(ruta, carpeta).replace(os.sep, '/')] = archivo.read()
    return archivos


def sin_hermanas(destino):
    """True si no quedó ninguna de las carpetas del reemplazo."""
    return not any(os.path.exists(destino + sufijo)
                   for sufijo in (armar_sitio.SUFIJO_NUEVO, armar_sitio.SUFIJO_VIEJO))


def test_rearmar_con_la_carpeta_abierta(tmp_path):
    """Rearmar funciona aunque otro proceso tenga la carpeta del sitio como
    directorio de trabajo (como "python -m http.server" desde _site/): en
    Windows eso impide quitarla, y el sitio no puede quedar vacío. La carpeta
    queda y cambia lo de adentro."""
    destino = str(tmp_path / '_site')
    armar_sitio.armar(destino, con_vendor=False, sello='viejo')
    # El otro proceso avisa cuando ya arrancó (con la carpeta como
    # directorio de trabajo) y espera hasta que se le cierre la entrada.
    otro = subprocess.Popen([sys.executable, '-I', '-c', "import sys; print('listo', flush=True); sys.stdin.read()"],
                            cwd=destino, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert otro.stdout.readline().strip() == 'listo'
        if os.name == 'nt':
            # La prueba reproduce el bloqueo: la carpeta no se puede renombrar
            # (ni quitar) mientras el otro proceso la tiene abierta.
            with pytest.raises(PermissionError):
                os.rename(destino, destino + '.otra')
        assert armar_sitio.armar(destino, con_vendor=False, sello='nuevo') == destino
    finally:
        otro.stdin.close()
        otro.wait(timeout=30)
    with open(os.path.join(destino, 'js', 'sello.js'), encoding='utf-8') as archivo:
        assert "export const SELLO = 'nuevo';" in archivo.read()
    assert os.listdir(os.path.join(destino, 'py')) == ['motor-nuevo.zip']
    assert sin_hermanas(destino)


def test_un_armado_que_falla_no_toca_el_sitio(tmp_path, monkeypatch):
    """Si el armado falla, el sitio queda como estaba y no quedan restos."""
    destino = str(tmp_path / '_site')
    armar_sitio.armar(destino, con_vendor=False, sello='viejo')
    antes = contenido(destino)

    def fallar(*argumentos):
        raise RuntimeError('falla a propósito')

    monkeypatch.setattr(armar_sitio, 'sellar_direcciones', fallar)
    with pytest.raises(RuntimeError):
        armar_sitio.armar(destino, con_vendor=False, sello='nuevo')
    assert contenido(destino) == antes
    assert sin_hermanas(destino)


def test_un_reemplazo_que_falla_vuelve_atras(tmp_path, monkeypatch):
    """Si una movida del reemplazo falla a mitad (aquí, js/ del armado
    nuevo, cuando ya se movieron otras cosas), se deshace: el sitio queda
    como estaba, el armado nuevo queda completo en <destino>.nuevo y el
    mensaje lo dice. Al reintentar sin el bloqueo, se pone el sitio nuevo."""
    destino = str(tmp_path / '_site')
    nuevo = destino + armar_sitio.SUFIJO_NUEVO
    armar_sitio.armar(destino, con_vendor=False, sello='viejo')
    antes = contenido(destino)
    mover = armar_sitio.mover

    def mover_con_bloqueo(origen, hacia):
        if origen == os.path.join(nuevo, 'js'):
            raise PermissionError(32, 'bloqueado a propósito')
        mover(origen, hacia)

    monkeypatch.setattr(armar_sitio, 'mover', mover_con_bloqueo)
    with pytest.raises(SystemExit) as salida:
        armar_sitio.armar(destino, con_vendor=False, sello='nuevo')
    assert 'quedó como estaba' in str(salida.value) and nuevo in str(salida.value)
    assert contenido(destino) == antes
    armado = contenido(nuevo)
    assert "export const SELLO = 'nuevo';" in armado['js/sello.js'].decode('utf-8')
    assert 'py/motor-nuevo.zip' in armado and set(armado) == {
        ruta.replace('viejo', 'nuevo') for ruta in antes}
    assert not os.path.exists(destino + armar_sitio.SUFIJO_VIEJO)
    # Sin el bloqueo, rearmar pone el sitio nuevo y borra lo que había quedado.
    monkeypatch.setattr(armar_sitio, 'mover', mover)
    armar_sitio.armar(destino, con_vendor=False, sello='nuevo')
    assert contenido(destino) == armado
    assert sin_hermanas(destino)


@pytest.mark.skipif(os.name != 'nt', reason='el bloqueo de un archivo abierto es de Windows')
def test_un_archivo_abierto_que_no_se_suelta(tmp_path, monkeypatch):
    """Un archivo del sitio abierto todo el tiempo (como uno que un servidor
    manda) impide mover su carpeta: después de los reintentos, el reemplazo
    se deshace y el sitio queda como estaba."""
    destino = str(tmp_path / '_site')
    armar_sitio.armar(destino, con_vendor=False, sello='viejo')
    antes = contenido(destino)
    monkeypatch.setattr(armar_sitio, 'REINTENTOS', 3)
    monkeypatch.setattr(armar_sitio, 'ESPERA', 0.01)
    with open(os.path.join(destino, 'css', 'tokens.css'), 'rb'):
        with pytest.raises(SystemExit) as salida:
            armar_sitio.armar(destino, con_vendor=False, sello='nuevo')
    assert 'quedó como estaba' in str(salida.value)
    assert contenido(destino) == antes


@pytest.mark.skipif(shutil.which('git') is None, reason='sin git (contenedor de referencia)')
def test_sello_de_git():
    """El sello de git es el commit abreviado, solo o con "-modificado-" y la
    huella de los cambios (8 cifras hexadecimales)."""
    try:
        commit = subprocess.run(['git', 'rev-parse', '--short=12', 'HEAD'], cwd=armar_sitio.RAIZ,
                                check=True, capture_output=True, text=True).stdout.strip()
    except subprocess.CalledProcessError:
        pytest.skip('sin repositorio de git')
    sello = armar_sitio.calcular_sello()
    assert re.fullmatch(re.escape(commit) + r'(-modificado-[0-9a-f]{8})?', sello), sello
    assert armar_sitio.SELLO_VALIDO.match(sello)


def test_huella_de_cambios(tmp_path):
    """La huella cambia con el contenido de un archivo cambiado y con la
    lista de cambios, y es la misma con el mismo contenido. Un renombre
    (R) trae la ruta de origen, que se saltea."""
    (tmp_path / 'css').mkdir()
    hoja = tmp_path / 'css' / 'a.css'
    hoja.write_bytes(b'p { color: red }\n')
    salida = b' M css/a.css\0'
    primera = armar_sitio.huella_de_cambios(salida, str(tmp_path))
    assert re.fullmatch(r'[0-9a-f]{8}', primera)
    assert armar_sitio.huella_de_cambios(salida, str(tmp_path)) == primera
    hoja.write_bytes(b'p { color: blue }\n')
    segunda = armar_sitio.huella_de_cambios(salida, str(tmp_path))
    assert segunda != primera
    # Otro archivo en la lista (aunque no exista: un borrado) cambia la huella.
    assert armar_sitio.huella_de_cambios(salida + b' D css/b.css\0', str(tmp_path)) != segunda
    # Renombre: "R  nuevo\0viejo\0"; se lee el nuevo, no el viejo.
    renombre = b'R  css/a.css\0css/viejo.css\0'
    con_a = armar_sitio.huella_de_cambios(renombre, str(tmp_path))
    hoja.write_bytes(b'p { color: green }\n')
    assert armar_sitio.huella_de_cambios(renombre, str(tmp_path)) != con_a


# Direcciones de un CSS o un JS en una página: cualquier href o src, con o
# sin comillas (más amplia que la de armar_sitio, para que no se escape
# ninguna).
DIRECCION_EN_HTML = re.compile(r'''\b(?:href|src)\s*=\s*["']?([^"'\s>]+\.(?:css|js|mjs)(?:[?#][^"'\s>]*)?)''')
# Direcciones relativas de un módulo en el código: cualquier texto entre
# comillas que empiece con ./ o ../ y nombre un .js o un .mjs.
DIRECCION_EN_JS = re.compile(r'''["'](\.\.?/[^"'\s]+?\.(?:js|mjs)(?:[?#][^"'\s]*)?)["']''')


def test_direcciones_con_el_sello(tmp_path):
    """En el sitio armado, cada CSS y JS propio se pide con ?v=<sello>: en
    las páginas y en los import de js/; lo de js/vendor/ va sin sello. Las
    páginas y los módulos fuente no cambian."""
    destino = armar_sitio.armar(str(tmp_path / '_site'), con_vendor=False, sello='prueba')
    vistas = 0
    for relativa in archivos_html():
        with open(os.path.join(destino, relativa), encoding='utf-8') as archivo:
            texto = archivo.read()
        for direccion in DIRECCION_EN_HTML.findall(texto):
            vistas += 1
            if '/vendor/' in '/' + direccion:
                assert '?' not in direccion, relativa + ': ' + direccion
            else:
                assert direccion.endswith('?v=prueba'), relativa + ': ' + direccion
        # La fuente, sin sello.
        with open(os.path.join(RAIZ, relativa), encoding='utf-8') as archivo:
            assert '?v=' not in archivo.read(), relativa
    for relativa in archivos_js():
        with open(os.path.join(destino, relativa), encoding='utf-8') as archivo:
            codigo = sin_comentarios(archivo.read())
        for direccion in DIRECCION_EN_JS.findall(codigo):
            vistas += 1
            if '/vendor/' in direccion:
                assert '?' not in direccion, relativa + ': ' + direccion
            else:
                assert direccion.endswith('?v=prueba'), relativa + ': ' + direccion
    # Que la prueba haya visto algo (las 7 páginas tienen sus CSS y JS).
    assert vistas > 40


def test_sellar_texto():
    """Lo que se sella y lo que no: href y src relativos con comillas dobles
    o simples; import estáticos, dinámicos y de varias líneas; no las
    direcciones absolutas, las de otro servidor, las de js/vendor/ ni las
    que ya traen ? o #."""
    html = ('<link href="css/a.css"><script src=\'js/b.js\'></script><script src="js/vendor/c.js"></script>'
            '<script src="https://x.org/d.js"></script><a href="enl.html"></a><link href="/e.css">'
            '<script src="js/f.js?x=1"></script>')
    assert armar_sitio.sellar_texto(html, armar_sitio.REFERENCIA_HTML, 's1') == (
        '<link href="css/a.css?v=s1"><script src=\'js/b.js?v=s1\'></script><script src="js/vendor/c.js"></script>'
        '<script src="https://x.org/d.js"></script><a href="enl.html"></a><link href="/e.css">'
        '<script src="js/f.js?x=1"></script>')
    js = ("import { a } from './a.js';\nimport {\n  b,\n} from \"../b.mjs\";\nimport './c.js';\n"
          "const d = await import('./d.js');\nimport { e } from './vendor/e.mjs';\npyodide.pyimport('sys');\n")
    assert armar_sitio.sellar_texto(js, armar_sitio.REFERENCIA_JS, 's1') == (
        "import { a } from './a.js?v=s1';\nimport {\n  b,\n} from \"../b.mjs?v=s1\";\nimport './c.js?v=s1';\n"
        "const d = await import('./d.js?v=s1');\nimport { e } from './vendor/e.mjs';\npyodide.pyimport('sys');\n")


def scripts_de_html(texto):
    """Contenido de los <script> de un .html (sin los de src)."""
    return re.findall(r'<script\b[^>]*>(.*?)</script>', texto, flags=re.S | re.I)


def quitar_excepcion(texto):
    """El texto de js/graficos-svg.js sin la función coordenadaSvg."""
    if INICIO_EXCEPCION not in texto:
        return texto
    inicio = texto.index(INICIO_EXCEPCION)
    fin = texto.index(FIN_EXCEPCION, inicio)
    return texto[:inicio] + texto[fin + len(FIN_EXCEPCION):]


def sin_comentarios(texto):
    """El código sin comentarios de bloque ni de línea (los de línea, solo
    si empiezan la línea o van después de un espacio: así no se corta una
    dirección como 'http://…'). Alcanza para el código propio."""
    texto = re.sub(r'/\*.*?\*/', '', texto, flags=re.S)
    return re.sub(r'(^|\s)//[^\n]*', r'\1', texto)


def archivos_js():
    """Rutas relativas de los .js y .mjs de js/ y sus subcarpetas, salvo
    js/vendor/ (lo copia armar_sitio.py de node_modules/)."""
    salida = []
    for actual, carpetas, nombres in os.walk(os.path.join(RAIZ, 'js')):
        carpetas[:] = sorted(c for c in carpetas if c != 'vendor')
        for nombre in sorted(nombres):
            if nombre.endswith('.js') or nombre.endswith('.mjs'):
                salida.append(os.path.relpath(os.path.join(actual, nombre), RAIZ))
    return salida


def archivos_html():
    """Rutas relativas de los .html que se publican (raíz, teoria/,
    ejemplos/ y las demás carpetas de armar_sitio, sin js/vendor/)."""
    salida = [n for n in armar_sitio.ARCHIVOS if n.endswith('.html') and os.path.isfile(os.path.join(RAIZ, n))]
    for carpeta in armar_sitio.CARPETAS:
        for actual, carpetas, nombres in os.walk(os.path.join(RAIZ, carpeta)):
            carpetas[:] = sorted(c for c in carpetas if c != 'vendor')
            for nombre in sorted(nombres):
                if nombre.endswith('.html'):
                    salida.append(os.path.relpath(os.path.join(actual, nombre), RAIZ))
    return salida


def problemas_de_codigo(relativa, texto):
    """Conversiones y escrituras prohibidas en el código de un archivo."""
    problemas = []
    # La excepción se quita antes que los comentarios: sus marcadores son
    # comentarios (en el orden inverso, la excepción nunca se aplicaría).
    if relativa == os.path.join('js', 'graficos-svg.js'):
        texto = quitar_excepcion(texto)
    texto = sin_comentarios(texto)
    if relativa != os.path.join('js', 'graficos-svg.js') and 'coordenadaSvg' in texto:
        problemas.append(relativa + ': usa coordenadaSvg fuera de graficos-svg.js')
    for encontrado in CONVERSIONES.findall(texto):
        if not (encontrado == 'JSON.stringify' and relativa in CON_STRINGIFY):
            problemas.append(relativa + ': ' + encontrado)
    if relativa != ESCRITOR:
        problemas.extend(relativa + ': ' + e for e in ESCRITURAS.findall(texto))
    return problemas


def test_javascript_no_pasa_numeros_a_texto():
    """Ninguna conversión de número a texto ni escritura directa en el
    documento en js/ ni en los .html publicados."""
    encontrados = []
    for relativa in archivos_js():
        with open(os.path.join(RAIZ, relativa), encoding='utf-8') as archivo:
            encontrados.extend(problemas_de_codigo(relativa, archivo.read()))
    for relativa in archivos_html():
        with open(os.path.join(RAIZ, relativa), encoding='utf-8') as archivo:
            for script in scripts_de_html(archivo.read()):
                encontrados.extend(problemas_de_codigo(relativa, script))
    assert encontrados == []


@pytest.mark.parametrize('codigo', [
    'const t = `${x}`;',
    'const t = x.toString();',
    'const t = String(x);',
    'const t = JSON.stringify({ x });',
    'e.textContent = x;',
    'e.textContent += x;',
    'e.innerHTML = x;',
    "e.setAttribute('aria-valuenow', x);",
    'e.append(x);',
    'e.value = x;',
    'document.write(x);',
])
def test_la_prueba_de_javascript_detecta(codigo):
    """La prueba de la prueba: cada construcción se detecta en un archivo
    cualquiera de js/ (no en los dos exceptuados) y en js/graficos-svg.js
    fuera de coordenadaSvg."""
    assert problemas_de_codigo(os.path.join('js', 'otro.js'), codigo) != []
    assert problemas_de_codigo(os.path.join('js', 'graficos-svg.js'), codigo) != []


def test_la_prueba_detecta_coordenadasvg_fuera_de_lugar():
    """coordenadaSvg no se usa fuera de js/graficos-svg.js, y dentro de ese
    archivo lo prohibido fuera de sus marcadores se detecta."""
    assert problemas_de_codigo(os.path.join('js', 'otro.js'), "coordenadaSvg(e, 'points', [0]);") != []
    codigo = (INICIO_EXCEPCION + '\nfunction coordenadaSvg(e, a, v) { e.setAttribute(a, v.join(" ")); }\n'
              + FIN_EXCEPCION + "\ne.setAttribute('x', String(v));\n")
    assert problemas_de_codigo(os.path.join('js', 'graficos-svg.js'), codigo) == [
        os.path.join('js', 'graficos-svg.js') + ': String(',
        os.path.join('js', 'graficos-svg.js') + ': .setAttribute(']


def test_la_prueba_de_javascript_admite():
    """Comparar valores, comentarios que nombran lo prohibido y las dos
    excepciones (escribir.js escribe; contrato.js usa JSON.stringify)."""
    codigo = ('if (e.value === x) {}\n'
              '// nunca e.textContent = x ni `${x}`\n'
              "const u = 'http://127.0.0.1/';\n")
    assert problemas_de_codigo(os.path.join('js', 'otro.js'), codigo) == []
    assert problemas_de_codigo(ESCRITOR, 'e.textContent = t;') == []
    assert problemas_de_codigo(os.path.join('js', 'contrato.js'), 'JSON.stringify(m);') == []
    # La excepción: dentro de los marcadores de coordenadaSvg.
    codigo = (INICIO_EXCEPCION + '\nfunction coordenadaSvg(e, a, v) { e.setAttribute(a, String(v[0])); }\n'
              + FIN_EXCEPCION + "\ncoordenadaSvg(l, 'points', p);\n")
    assert problemas_de_codigo(os.path.join('js', 'graficos-svg.js'), codigo) == []


@pytest.mark.skipif(shutil.which('node') is None, reason='sin Node (contenedor de referencia)')
def test_escribir_rechaza_lo_que_no_es_texto():
    """escribir.js escribe textos y rechaza números (corre en Node con un
    elemento de juguete): el texto, los atributos, el valor de un campo y lo
    que se agrega o reemplaza; la barra de avance acepta solo un número de
    0 a 1."""
    programa = (
        "import { escribirTexto, escribirAtributo, escribirValor, agregar, reemplazar, escribirAvance,"
        " escribirEstilo } from './js/escribir.js';\n"
        "globalThis.Node = class {};\n"
        "const e = { textContent: '', value: '', atributos: {}, setAttribute(n, v) { this.atributos[n] = v; },\n"
        "  estilo: {}, style: { setProperty(n, v) { e.estilo[n] = v; } } };\n"
        "escribirTexto(e, '0,1'); escribirAtributo(e, 'aria-valuenow', '3'); escribirValor(e, '2,5');\n"
        "escribirEstilo(e, '--posicion', '37.5%');\n"
        "let rechazos = 0;\n"
        "for (const intento of [() => escribirTexto(e, 0.1), () => escribirAtributo(e, 'a', 3),\n"
        "  () => escribirTexto(e, null), () => escribirAtributo(e, 1, 'x'), () => escribirValor(e, 2.5),\n"
        "  () => agregar(e, 'texto'), () => reemplazar(e, 7), () => escribirAvance(e, '0,5'),\n"
        "  () => escribirAvance(e, 1.5), () => escribirAvance(e, Number.NaN),\n"
        "  () => escribirEstilo(e, '--posicion', 0.375), () => escribirEstilo(e, 'left', '1px')]) {\n"
        "  try { intento(); } catch (error) { if (error instanceof TypeError) rechazos += 1; }\n"
        "}\n"
        "process.stdout.write(JSON.stringify([e.textContent, e.value, e.atributos, e.estilo, rechazos]));\n")
    salida = subprocess.run(['node', '--input-type=module', '-e', programa], cwd=RAIZ, capture_output=True,
                            text=True, encoding='utf-8', timeout=60)
    assert salida.returncode == 0, salida.stderr
    assert json.loads(salida.stdout) == ['0,1', '2,5', {'aria-valuenow': '3'}, {'--posicion': '37.5%'}, 12]


@pytest.mark.skipif(shutil.which('node') is None, reason='sin Node (contenedor de referencia)')
def test_coordenadasvg_solo_escribe_coordenadas():
    """coordenadaSvg (js/graficos-svg.js, la única excepción) escribe
    'points' de un elemento SVG con números de 0 a 1 y rechaza lo demás: un
    número fuera de [0, 1], NaN, un texto, otro atributo y un elemento que no
    es SVG."""
    programa = (
        "globalThis.SVGElement = class { constructor() { this.atributos = {}; }"
        " setAttribute(n, v) { this.atributos[n] = v; } };\n"
        "const { coordenadaSvg } = await import('./js/graficos-svg.js');\n"
        "const e = new SVGElement();\n"
        "coordenadaSvg(e, 'points', [0, 0.5, 1, 0.25]);\n"
        "let rechazos = 0;\n"
        "for (const intento of [() => coordenadaSvg(e, 'points', [1.5]), () => coordenadaSvg(e, 'points', [-0.1]),\n"
        "  () => coordenadaSvg(e, 'points', [Number.NaN]), () => coordenadaSvg(e, 'points', ['0.5']),\n"
        "  () => coordenadaSvg(e, 'aria-label', [0.5]), () => coordenadaSvg({ setAttribute() {} }, 'points', [0])]) {\n"
        "  try { intento(); } catch (error) { if (error instanceof TypeError) rechazos += 1; }\n"
        "}\n"
        "process.stdout.write(JSON.stringify([e.atributos, rechazos]));\n")
    salida = subprocess.run(['node', '--input-type=module', '-e', programa], cwd=RAIZ, capture_output=True,
                            text=True, encoding='utf-8', timeout=60)
    assert salida.returncode == 0, salida.stderr
    assert json.loads(salida.stdout) == [{'points': '0 0.5 1 0.25'}, 6]


@pytest.mark.skipif(shutil.which('node') is None, reason='sin Node (contenedor de referencia)')
def test_almacen_guarda_con_prefijo_y_avisa_la_cuota():
    """almacen.js corre en Node con un localStorage de juguete: guarda
    con el prefijo, lee y borra; con la cuota llena devuelve 'cuota' y deja
    lo de antes; si el almacenamiento no se puede usar, 'no disponible';
    rechaza lo que no es texto."""
    programa = (
        "const datos = new Map();\n"
        "const juguete = {\n"
        "  setItem(k, v) { if (v.length > 10) throw new DOMException('llena', 'QuotaExceededError'); datos.set(k, v); },\n"
        "  getItem(k) { return datos.has(k) ? datos.get(k) : null; },\n"
        "  removeItem(k) { datos.delete(k); },\n"
        "};\n"
        "let bloqueado = false;\n"
        "globalThis.window = { get localStorage() {\n"
        "  if (bloqueado) throw new DOMException('bloqueado', 'SecurityError'); return juguete; } };\n"
        "const a = await import('./js/almacen.js');\n"
        "const r = [];\n"
        "r.push(a.guardar('proyecto', 'corto'), [...datos.keys()], a.leer('proyecto'), a.leer('otro'));\n"
        "r.push(a.guardar('proyecto', 'muy largo para la cuota'), a.leer('proyecto'));\n"
        "r.push(a.borrar('proyecto'), a.leer('proyecto'));\n"
        "bloqueado = true;\n"
        "r.push(a.guardar('proyecto', 'x'), a.leer('proyecto'), a.borrar('proyecto'));\n"
        "bloqueado = false;\n"
        "let rechazos = 0;\n"
        "for (const intento of [() => a.guardar('p', 0.1), () => a.guardar(1, 'x'), () => a.leer(null)]) {\n"
        "  try { intento(); } catch (error) { if (error instanceof TypeError) rechazos += 1; }\n"
        "}\n"
        "r.push(rechazos);\n"
        "process.stdout.write(JSON.stringify(r));\n")
    salida = subprocess.run(['node', '--input-type=module', '-e', programa], cwd=RAIZ, capture_output=True,
                            text=True, encoding='utf-8', timeout=60)
    assert salida.returncode == 0, salida.stderr
    no_disponible = {'ok': False, 'motivo': 'no disponible'}
    assert json.loads(salida.stdout) == [
        {'ok': True}, ['simulador-mn:proyecto'], {'ok': True, 'texto': 'corto'}, {'ok': True, 'texto': None},
        {'ok': False, 'motivo': 'cuota'}, {'ok': True, 'texto': 'corto'},
        {'ok': True}, {'ok': True, 'texto': None},
        no_disponible, no_disponible, no_disponible,
        3]


# Política de seguridad de contenido de las páginas. Las dos excepciones son
# de MathJax: estilos en elementos <style> y su worker de voz creado desde un
# blob.
POLITICA = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "worker-src 'self' blob:; connect-src 'self'; img-src 'self'; font-src 'self'; "
            "object-src 'none'; base-uri 'none'; form-action 'none'")
META_CSP = re.compile(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">')


def test_paginas_con_la_misma_politica():
    """Cada .html publicado y la página de prueba del worker llevan una sola
    etiqueta meta con la política, antes de cualquier script, y la política
    no admite eval ni otros servidores."""
    paginas = archivos_html() + [os.path.join('tests', 'navegador', 'worker.html')]
    assert os.path.join('index.html') in paginas
    for relativa in paginas:
        with open(os.path.join(RAIZ, relativa), encoding='utf-8') as archivo:
            texto = archivo.read()
        politicas = META_CSP.findall(texto)
        assert politicas == [POLITICA], relativa
        assert texto.index('Content-Security-Policy') < texto.index('<script'), relativa
    for prohibido in ['unsafe-eval', '*', 'http:', 'https:', 'data:']:
        assert prohibido not in POLITICA


# ---------------------------------------------------------------------------
# El menú común, sin la carga de datos
# ---------------------------------------------------------------------------

# Un enlace a la carga de datos: href con carga.html (también "./carga.html",
# con #ancla o ?consulta, sin comillas o en mayúsculas). Lo que sigue no
# puede seguir el nombre del archivo (así "carga.html.bak" es otro).
ENLACE_A_LA_CARGA = re.compile(r'''href\s*=\s*["']?(\./)?carga\.html(?![\w.-])''', re.I)
# El menú de una página y cada entrada: dirección, aria-current y texto.
MENU = re.compile(r'<nav aria-label="Secciones">(.*?)</nav>', re.S)
ENTRADA = re.compile(r'<li><a href="([^"]+)"( aria-current="page")?>([^<]+)</a></li>')


def menu_de(texto):
    """Las entradas del único menú de la página: (dirección, texto, si es la
    página actual)."""
    [menu] = MENU.findall(texto)
    return [(href, nombre, actual != '') for href, actual, nombre in ENTRADA.findall(menu)]


@pytest.mark.parametrize('texto', ['<a href="carga.html">x</a>', "<a href='./carga.html#tabla'>x</a>",
                                   '<a href=carga.html>x</a>', '<A HREF="Carga.html?v=1">x</A>'])
def test_la_prueba_del_enlace_a_la_carga_detecta(texto):
    assert ENLACE_A_LA_CARGA.search(texto)


@pytest.mark.parametrize('texto', ['<p>carga.html</p>', '<a href="descarga.html">x</a>',
                                   '<a href="carga.html.bak">x</a>'])
def test_la_prueba_del_enlace_a_la_carga_admite(texto):
    assert not ENLACE_A_LA_CARGA.search(texto)


def test_ninguna_pagina_enlaza_la_carga_de_datos():
    """La carga de datos no se ofrece en el sitio:
    ningún .html publicado la enlaza, ni el menú ni la portada, y ningún
    JavaScript propio arma un enlace a ella. La página se sigue armando, así
    sus pruebas (carga.mjs, axe) siguen andando con su dirección."""
    assert 'carga.html' in armar_sitio.ARCHIVOS
    for relativa in archivos_html():
        with open(os.path.join(RAIZ, relativa), encoding='utf-8') as archivo:
            assert not ENLACE_A_LA_CARGA.search(archivo.read()), relativa
    for relativa in archivos_js():
        with open(os.path.join(RAIZ, relativa), encoding='utf-8') as archivo:
            assert 'carga.html' not in sin_comentarios(archivo.read()), relativa


def test_el_menu_es_el_mismo_en_todas_las_paginas():
    """Las siete páginas de la raíz tienen el mismo menú: el inicio y las
    cinco unidades, en ese orden. Cada página que figura en él lleva
    aria-current en su propia entrada, y solo en esa; la carga de datos no
    figura, y su menú no marca ninguna."""
    paginas = [n for n in armar_sitio.ARCHIVOS if n.endswith('.html')]
    assert len(paginas) == 7
    menus = {}
    for pagina in paginas:
        with open(os.path.join(RAIZ, pagina), encoding='utf-8') as archivo:
            menus[pagina] = menu_de(archivo.read())
    comun = [(href, nombre) for href, nombre, _ in menus['index.html']]
    assert [href for href, _ in comun] == ['index.html', 'enl.html', 'sel.html', 'interpolacion.html',
                                           'dif_int.html', 'edo.html']
    for pagina, menu in menus.items():
        assert [(href, nombre) for href, nombre, _ in menu] == comun, pagina
        marcadas = [href for href, _, actual in menu if actual]
        assert marcadas == ([pagina] if pagina != 'carga.html' else []), pagina
