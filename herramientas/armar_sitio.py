# armar_sitio.py — Arma la carpeta que se publica en GitHub Pages.
#
# Qué hace:
#   - copia a _site/ solo lo que se publica: index.html, css/, js/,
#     teoria/ y ejemplos/ (sin ejemplos/parciales/: lo basado en los
#     parciales queda fuera de lo publicado). Nunca copia tests/,
#     herramientas/ ni privado/, ni archivos ocultos (upload-pages-artifact los excluye
#     desde su v4) ni __pycache__;
#   - empaqueta py/motor/ y py/ui/ en un solo archivo, py/motor-<sello>.zip,
#     que el worker baja y descomprime. El sello es el commit
#     (abreviado a 12 cifras; si hay cambios sin commit en lo que se publica,
#     con "-modificado-" y una huella de 8 cifras de esos cambios, así cada
#     armado con cambios distintos tiene su propio sello): va en el nombre
#     del paquete, en py/ui/sello.py dentro del paquete y en js/sello.js, y
#     el contrato lo controla en cada mensaje. Así, una página guardada
#     de otra versión nunca usa un motor que no es el suyo. El .zip es
#     determinista: mismo contenido, mismos bytes con el mismo Python (orden,
#     fechas y permisos fijos);
#   - agrega "?v=<sello>" a la dirección de cada CSS y JS propio: en los
#     href y src de las páginas y en los import entre módulos de js/. Sin
#     eso, después de una actualización el navegador puede sacar de su caché
#     el CSS o el JS viejo sin pedirlo (lo hace con los archivos que el
#     servidor no marca con un vencimiento) y mostrar la página nueva con
#     los estilos o el código viejos. Con el sello, cada versión pide sus
#     propios archivos. Las páginas fuente no cambian: solo las del sitio
#     armado. El worker ya va con su sello (?sello=, lo pone js/motor.js) y
#     js/carga.js pide los ejemplos con ?v=. Lo de js/vendor/ no se sella:
#     son versiones fijas que cargan sus propias piezas con rutas relativas,
#     y sellar solo la entrada mezclaría versiones;
#   - copia de node_modules/ (versiones fijadas en package-lock.json,
#     instaladas con npm ci) a js/vendor/: MathJax (sin los archivos para
#     Node, y de la fuente solo la salida CHTML) y Pyodide (solo lo que hace
#     falta para cargarlo sin paquetes extra). El sitio no pide nada a otro
#     servidor.
#   - arma todo en una carpeta hermana, <destino>.nuevo, y solo si el
#     armado termina bien pone eso en el destino: mueve lo viejo a
#     <destino>.viejo, lo nuevo al destino y después borra las dos. La
#     carpeta del destino no se quita: en Windows no se puede quitar
#     mientras otro programa la tiene abierta (un "python -m http.server"
#     que sirve desde ahí), y quitarla dejaría el sitio vacío. Si el armado
#     falla, el destino queda como estaba; si falla el reemplazo (un archivo
#     abierto que no se suelta), se vuelve atrás y el armado completo queda
#     en <destino>.nuevo para reintentar.
# tests/test_sitio.py controla el resultado.
#
# Uso: python -I -X utf8 herramientas/armar_sitio.py [carpeta_destino]
# (por defecto, _site/ en la raíz del repositorio). El sello sale de git; si
# git no está, termina con un error (para publicar hace falta el commit).

import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile

# Raíz del repositorio (este archivo está en herramientas/).
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Archivos y carpetas de la raíz que se publican tal cual (los que falten se
# saltean). py/ no se copia: va empaquetado (CARPETA_PAQUETES).
# Van las páginas de las cinco unidades.
ARCHIVOS = ['index.html', 'carga.html', 'enl.html', 'sel.html', 'interpolacion.html', 'dif_int.html', 'edo.html']
CARPETAS = ['css', 'js', 'teoria', 'ejemplos']

# Carpeta del sitio con los paquetes de Python, y lo que va en el del motor
# (las carpetas de py/ que se empaquetan, con su nombre dentro del .zip).
CARPETA_PAQUETES = 'py'
PAQUETE_MOTOR = ['motor', 'ui']

# Lo que se mira para saber si el sello lleva "-modificado": todo lo que se
# publica, más py/ (que va en el paquete).
PUBLICADO = ARCHIVOS + CARPETAS + [CARPETA_PAQUETES]

# Un sello válido: letras minúsculas, cifras y guiones (como en
# js/worker-arranque.js, que arma rutas con él).
SELLO_VALIDO = re.compile(r'^[0-9a-z-]{1,64}$')

# Las carpetas hermanas del destino durante el reemplazo: el armado nuevo y
# lo viejo que se saca (en el repositorio, _site.nuevo/ y _site.viejo/, en
# .gitignore).
SUFIJO_NUEVO = '.nuevo'
SUFIJO_VIEJO = '.viejo'

# Reintentos de cada movida: en Windows no se puede mover un archivo (ni la
# carpeta que lo tiene) mientras un servidor lo está mandando, y eso dura
# poco. 20 veces cada 0,1 s: hasta 2 s por archivo.
REINTENTOS = 20
ESPERA = 0.1

# Fecha fija de cada archivo dentro del .zip (la mínima del formato).
FECHA_ZIP = (1980, 1, 1, 0, 0, 0)

# Cifras de la huella de los cambios sin commit que va en el sello.
CIFRAS_HUELLA = 8

# Las direcciones de CSS y JS que se sellan (?v=<sello>).
#   En las páginas: un atributo href o src, con comillas dobles o simples,
#   cuyo valor termina en .css, .js o .mjs, sin "?" ni "#" (grupos: lo que
#   va antes de la dirección con la comilla, la dirección y la comilla de
#   cierre).
REFERENCIA_HTML = re.compile(r'''(\b(?:href|src)=(["']))([^"'?#\s]+\.(?:css|js|mjs))(\2)''')
#   En los módulos: la dirección relativa (./ o ../) de un import estático
#   (from '…' o import '…') o dinámico (import('…')), con los mismos grupos.
REFERENCIA_JS = re.compile(r'''(\b(?:from|import)\s*\(?\s*(["']))(\.\.?/[^"'?#\s]+\.(?:js|mjs))(\2)''')

# Pyodide: de dónde sale en node_modules/, qué archivos hacen falta para
# cargarlo sin paquetes extra (el intérprete, la biblioteca estándar y el
# índice de paquetes, que loadPyodide lee al arrancar) y adónde van.
PYODIDE = os.path.join(RAIZ, 'node_modules', 'pyodide')
ARCHIVOS_PYODIDE = ['pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'python_stdlib.zip',
                    'pyodide-lock.json']

# MathJax: de dónde sale en node_modules/ y adónde va en el sitio.
MATHJAX = os.path.join(RAIZ, 'node_modules', 'mathjax')
FUENTE = os.path.join(RAIZ, 'node_modules', '@mathjax', 'mathjax-newcm-font')
DESTINO_VENDOR = os.path.join('js', 'vendor')


def ignorar_mathjax(directorio, nombres):
    """Lo que no se copia de MathJax: los archivos para Node (node-main*,
    require*), la documentación y el package.json."""
    fuera = set()
    for nombre in nombres:
        if (nombre.startswith('node-main') or nombre.startswith('require.')
                or nombre.endswith('.md') or nombre == 'package.json' or nombre.startswith('.')):
            fuera.add(nombre)
    return fuera


def copiar_mathjax(destino):
    """Copia MathJax y la salida CHTML de su fuente a js/vendor/ de
    'destino'. Falla si no está instalado (hay que correr npm ci)."""
    if not os.path.isdir(MATHJAX) or not os.path.isdir(FUENTE):
        raise SystemExit('falta MathJax en node_modules/: correr npm ci')
    vendor = os.path.join(destino, DESTINO_VENDOR)
    shutil.copytree(MATHJAX, os.path.join(vendor, 'mathjax'), ignore=ignorar_mathjax)
    # De la fuente, solo lo que pide la salida CHTML: chtml.js y chtml/.
    fuente = os.path.join(vendor, '@mathjax', 'mathjax-newcm-font')
    os.makedirs(fuente)
    shutil.copy2(os.path.join(FUENTE, 'chtml.js'), os.path.join(fuente, 'chtml.js'))
    shutil.copytree(os.path.join(FUENTE, 'chtml'), os.path.join(fuente, 'chtml'))


def copiar_pyodide(destino):
    """Copia los archivos de Pyodide a js/vendor/pyodide/ de 'destino'.
    Falla si no está instalado (hay que correr npm ci)."""
    if not os.path.isdir(PYODIDE):
        raise SystemExit('falta Pyodide en node_modules/: correr npm ci')
    carpeta = os.path.join(destino, DESTINO_VENDOR, 'pyodide')
    os.makedirs(carpeta)
    for nombre in ARCHIVOS_PYODIDE:
        shutil.copy2(os.path.join(PYODIDE, nombre), os.path.join(carpeta, nombre))


def huella_de_cambios(salida, raiz=RAIZ):
    """Las primeras CIFRAS_HUELLA cifras hexadecimales del SHA-256 de lo que
    git informa como cambiado: 'salida' es la de git status --porcelain=v1
    -z (bytes, rutas relativas a 'raiz'), y se le suma el contenido de cada
    archivo cambiado que existe. Así dos armados con cambios distintos sin
    commit dan sellos distintos, y el mismo contenido da el mismo sello."""
    resumen = hashlib.sha256(salida)
    entradas = salida.split(b'\0')
    k = 0
    while k < len(entradas):
        entrada = entradas[k]
        k += 1
        # Cada entrada es "XY ruta"; las vacías (el final) no cuentan.
        if len(entrada) < 4:
            continue
        estado, ruta = entrada[:2], entrada[3:]
        # Un renombre o una copia traen después la ruta de origen: se saltea.
        if estado[:1] in (b'R', b'C'):
            k += 1
        completa = os.path.join(raiz, os.fsdecode(ruta))
        if os.path.isfile(completa):
            with open(completa, 'rb') as archivo:
                resumen.update(b'\0' + ruta + b'\0' + archivo.read())
    return resumen.hexdigest()[:CIFRAS_HUELLA]


def calcular_sello():
    """El sello de versión: el commit de git abreviado a 12 cifras; si lo
    que se publica tiene cambios sin commit (también archivos nuevos), con
    "-modificado-" y la huella de esos cambios (huella_de_cambios). Sin git,
    SystemExit."""
    try:
        commit = subprocess.run(['git', 'rev-parse', '--short=12', 'HEAD'], cwd=RAIZ, check=True,
                                capture_output=True, text=True).stdout.strip()
        cambios = subprocess.run(['git', 'status', '--porcelain=v1', '-z', '--untracked-files=all', '--']
                                 + PUBLICADO, cwd=RAIZ, check=True, capture_output=True).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit('no se pudo leer el commit con git: ' + str(error))
    if cambios.strip(b'\0') == b'':
        return commit
    return commit + '-modificado-' + huella_de_cambios(cambios)


def archivos_del_paquete(carpetas):
    """Pares (nombre dentro del .zip, ruta) de los .py de py/<carpeta>/ y
    sus subcarpetas, en orden fijo, sin __pycache__."""
    pares = []
    for carpeta in carpetas:
        base = os.path.join(RAIZ, 'py', carpeta)
        for actual, subcarpetas, nombres in os.walk(base):
            subcarpetas[:] = sorted(n for n in subcarpetas if n != '__pycache__' and not n.startswith('.'))
            for nombre in sorted(nombres):
                if nombre.endswith('.py'):
                    ruta = os.path.join(actual, nombre)
                    relativa = os.path.relpath(ruta, os.path.join(RAIZ, 'py'))
                    pares.append((relativa.replace(os.sep, '/'), ruta))
    return sorted(pares)


def texto_sello_py(sello):
    """Contenido de ui/sello.py dentro del paquete."""
    return ('# sello.py — Sello de versión del motor, escrito por herramientas/armar_sitio.py\n'
            '# Tiene que coincidir con el de js/sello.js de la página.\n'
            "SELLO = '" + sello + "'\n")


def texto_sello_js(sello):
    """Contenido de js/sello.js en el sitio."""
    return ('// sello.js — Sello de versión de la página, escrito por herramientas/armar_sitio.py\n'
            '// Tiene que coincidir con el del paquete del motor.\n'
            "export const SELLO = '" + sello + "';\n")


def armar_paquete(ruta_zip, pares, reemplazos):
    """Arma un .zip determinista con los pares (nombre dentro del .zip,
    ruta): nombres en orden, fecha fija, permisos 644 y compresión deflate
    de nivel 9. Con el mismo Python, el mismo contenido da los mismos bytes
    (otra versión de zlib podría comprimir distinto). reemplazos: nombre
    dentro del .zip → texto que va en lugar del archivo (para el sello).
    Los archivos van con sus bytes tal cual (el repositorio fija fin de
    línea LF en .gitattributes)."""
    with zipfile.ZipFile(ruta_zip, 'w') as paquete:
        for nombre, ruta in sorted(pares):
            if nombre in reemplazos:
                contenido = reemplazos[nombre].encode('utf-8')
            else:
                with open(ruta, 'rb') as archivo:
                    contenido = archivo.read()
            info = zipfile.ZipInfo(nombre, date_time=FECHA_ZIP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 3            # Unix: el mismo valor en Windows y en Linux
            paquete.writestr(info, contenido, compresslevel=9)


def ignorar(directorio, nombres):
    """Lo que no se copia: ocultos, cachés y ejemplos/parciales/."""
    fuera = set()
    for nombre in nombres:
        if nombre.startswith('.') or nombre == '__pycache__' or nombre.endswith('.pyc'):
            fuera.add(nombre)
        # Los ejemplos basados en parciales no se publican.
        if os.path.basename(directorio) == 'ejemplos' and nombre == 'parciales':
            fuera.add(nombre)
    return fuera


def _normalizada(ruta):
    """La ruta absoluta, sin enlaces y con las mayúsculas de Windows
    unificadas, para comparar rutas sin que importe cómo se escribieron."""
    return os.path.normcase(os.path.realpath(os.path.abspath(ruta)))


def _contiene(padre, hija):
    """True si 'hija' es 'padre' o está dentro de ella (rutas normalizadas).
    En unidades distintas, commonpath falla: entonces no la contiene."""
    try:
        return os.path.commonpath([padre, hija]) == padre
    except ValueError:
        return False


def revisar_destino(destino, propia='_site'):
    """Controla que se pueda borrar 'destino' antes de armar el sitio ahí, y
    devuelve su ruta absoluta. Un borrado equivocado no tiene vuelta. Se
    permite:
      - la carpeta 'propia' del repositorio: el _site/ o, para las carpetas
        del reemplazo, _site.nuevo/ y _site.viejo/;
      - una carpeta fuera del repositorio que no lo contenga y no sea la raíz
        de una unidad, si no existe, está vacía o tiene solo lo que deja este
        programa (un sitio armado antes).
    Cualquier otra cosa termina con SystemExit, sin borrar nada."""
    absoluta = os.path.abspath(destino)
    normal = _normalizada(destino)
    raiz = _normalizada(RAIZ)
    if normal == _normalizada(os.path.join(RAIZ, propia)):
        return absoluta
    if _contiene(raiz, normal):
        raise SystemExit('destino no permitido (dentro del repositorio, salvo ' + propia + '/): ' + absoluta)
    if _contiene(normal, raiz):
        raise SystemExit('destino no permitido (contiene el repositorio): ' + absoluta)
    if os.path.dirname(normal) == normal:
        raise SystemExit('destino no permitido (raíz de una unidad): ' + absoluta)
    if os.path.isdir(absoluta):
        ajenos = sorted(set(os.listdir(absoluta)) - set(PUBLICADO))
        if ajenos:
            raise SystemExit('destino no permitido (tiene archivos que no son de un sitio armado: '
                             + ', '.join(ajenos[:5]) + '): ' + absoluta)
    elif os.path.exists(absoluta):
        raise SystemExit('destino no permitido (es un archivo): ' + absoluta)
    return absoluta


def _se_sella(direccion):
    """True si la dirección es de un archivo propio del sitio: relativa (sin
    esquema como https: y sin empezar con /) y fuera de js/vendor/."""
    return ':' not in direccion and not direccion.startswith('/') and '/vendor/' not in '/' + direccion


def sellar_texto(texto, patron, sello):
    """El texto con "?v=<sello>" después de cada dirección que encuentra
    'patron' (REFERENCIA_HTML o REFERENCIA_JS) y que se sella."""
    def poner(encontrado):
        direccion = encontrado.group(3)
        if not _se_sella(direccion):
            return encontrado.group(0)
        return encontrado.group(1) + direccion + '?v=' + sello + encontrado.group(4)
    return patron.sub(poner, texto)


def sellar_direcciones(destino, sello):
    """Sella las direcciones de CSS y JS de las páginas (.html) y de los
    módulos (.js y .mjs de js/, sin js/vendor/) ya copiados a 'destino'.
    Lee y escribe en UTF-8 sin tocar los fines de línea."""
    for actual, carpetas, nombres in os.walk(destino):
        # js/vendor/ (si ya está) no se toca.
        carpetas[:] = sorted(c for c in carpetas if os.path.join(actual, c) != os.path.join(destino, DESTINO_VENDOR))
        for nombre in sorted(nombres):
            if nombre.endswith('.html'):
                patron = REFERENCIA_HTML
            elif nombre.endswith('.js') or nombre.endswith('.mjs'):
                patron = REFERENCIA_JS
            else:
                continue
            ruta = os.path.join(actual, nombre)
            with open(ruta, encoding='utf-8', newline='') as archivo:
                texto = archivo.read()
            sellado = sellar_texto(texto, patron, sello)
            if sellado != texto:
                with open(ruta, 'w', encoding='utf-8', newline='') as archivo:
                    archivo.write(sellado)


def armar_en(carpeta, con_vendor, sello):
    """Arma el sitio en 'carpeta', que ya existe y está vacía."""
    for nombre in ARCHIVOS:
        origen = os.path.join(RAIZ, nombre)
        if os.path.isfile(origen):
            shutil.copy2(origen, os.path.join(carpeta, nombre))
    for subcarpeta in CARPETAS:
        origen = os.path.join(RAIZ, subcarpeta)
        if os.path.isdir(origen):
            shutil.copytree(origen, os.path.join(carpeta, subcarpeta), ignore=ignorar)
    # El sello de la página (js/sello.js) y el paquete del motor con el suyo.
    with open(os.path.join(carpeta, 'js', 'sello.js'), 'w', encoding='utf-8', newline='\n') as archivo:
        archivo.write(texto_sello_js(sello))
    os.makedirs(os.path.join(carpeta, CARPETA_PAQUETES))
    armar_paquete(os.path.join(carpeta, CARPETA_PAQUETES, 'motor-' + sello + '.zip'),
                  archivos_del_paquete(PAQUETE_MOTOR), {'ui/sello.py': texto_sello_py(sello)})
    # Cada CSS y JS propio, con el sello en la dirección (antes de copiar
    # js/vendor/, que no se sella).
    sellar_direcciones(carpeta, sello)
    if con_vendor:
        copiar_mathjax(carpeta)
        copiar_pyodide(carpeta)


def mover(origen, destino):
    """Mueve un archivo o una carpeta a 'destino', que no existe (en la misma
    unidad: es un cambio de nombre, no una copia). Si Windows lo tiene
    bloqueado (PermissionError: un servidor lo está mandando), reintenta
    REINTENTOS veces cada ESPERA segundos antes de rendirse."""
    for intento in range(REINTENTOS):
        try:
            os.replace(origen, destino)
            return
        except PermissionError:
            if intento == REINTENTOS - 1:
                raise
            time.sleep(ESPERA)


def reemplazar_contenido(destino, nuevo, viejo):
    """Pone en 'destino' el sitio armado en 'nuevo' sin quitar la carpeta
    'destino' (que otro programa puede tener abierta): saca lo de adentro a
    'viejo', que no existe, y mete lo de 'nuevo'. Si una movida falla (o se
    corta con Ctrl+C), deshace las anteriores: el destino queda como estaba,
    'nuevo' queda completo para reintentar, y termina con SystemExit y un
    mensaje que lo dice. Si todo sale bien, borra 'nuevo' (ya vacía) y
    'viejo'; si no puede borrar 'viejo', solo avisa: el sitio ya está."""
    os.makedirs(destino, exist_ok=True)
    os.makedirs(viejo)
    sacados = []  # Nombres que pasaron del destino a 'viejo'.
    puestos = []  # Nombres que pasaron de 'nuevo' al destino.
    try:
        for nombre in sorted(os.listdir(destino)):
            mover(os.path.join(destino, nombre), os.path.join(viejo, nombre))
            sacados.append(nombre)
        for nombre in sorted(os.listdir(nuevo)):
            mover(os.path.join(nuevo, nombre), os.path.join(destino, nombre))
            puestos.append(nombre)
    except BaseException as error:
        # Volver atrás en el orden inverso: lo nuevo a 'nuevo' y lo viejo al
        # destino. Lo que no se pueda volver se anota para decirlo.
        sin_volver = []
        for nombre in reversed(puestos):
            try:
                mover(os.path.join(destino, nombre), os.path.join(nuevo, nombre))
            except OSError:
                sin_volver.append(os.path.join(destino, nombre))
        for nombre in reversed(sacados):
            try:
                mover(os.path.join(viejo, nombre), os.path.join(destino, nombre))
            except OSError:
                sin_volver.append(os.path.join(viejo, nombre))
        causa = ('no se pudo poner el sitio nuevo en ' + destino
                 + ' (' + (str(error) or type(error).__name__) + ')')
        if sin_volver:
            raise SystemExit(causa + ', y tampoco se pudo volver todo atrás: quedaron fuera de lugar '
                             + ', '.join(sin_volver) + '. Lo que falta del sitio viejo está en ' + viejo
                             + ' y lo que falta del nuevo, en ' + nuevo
                             + '. Cerrá lo que tenga abierto un archivo del sitio y volvé a armar.') from error
        os.rmdir(viejo)
        raise SystemExit(causa + '. El sitio quedó como estaba y el armado nuevo, completo, quedó en '
                         + nuevo + '. Cerrá lo que tenga abierto un archivo del sitio y volvé a armar.') from error
    os.rmdir(nuevo)
    try:
        shutil.rmtree(viejo)
    except OSError as error:
        print('aviso: el sitio nuevo quedó puesto, pero no se pudo borrar ' + viejo + ' (' + str(error)
              + '); se borra en el próximo armado.', file=sys.stderr)


def armar(destino, con_vendor=True, sello=None):
    """Arma el sitio y lo pone en la carpeta 'destino' (si revisar_destino lo
    permite), sin quitarla: lo arma en <destino>.nuevo y, solo si eso
    termina bien, reemplaza lo de adentro del destino
    (reemplazar_contenido). Si el armado falla, el destino queda como
    estaba. Devuelve su ruta. con_vendor=False arma el sitio sin MathJax ni
    Pyodide (lo usa la prueba en el contenedor de referencia, que no tiene
    node_modules/). sello: el de la versión (por defecto, el de git,
    calcular_sello)."""
    if sello is None:
        sello = calcular_sello()
    if not SELLO_VALIDO.match(sello):
        raise SystemExit('sello no válido: ' + sello)
    destino = revisar_destino(destino)
    # Las carpetas hermanas del reemplazo, con los mismos controles que el
    # destino (en el repositorio, solo _site.nuevo/ y _site.viejo/). Van al
    # lado del destino, no adentro: revisar_destino devuelve la ruta sin
    # barra final.
    nuevo = revisar_destino(destino + SUFIJO_NUEVO, '_site' + SUFIJO_NUEVO)
    viejo = revisar_destino(destino + SUFIJO_VIEJO, '_site' + SUFIJO_VIEJO)
    # Lo que haya quedado de un armado anterior que no terminó.
    for carpeta in (nuevo, viejo):
        if os.path.isdir(carpeta):
            shutil.rmtree(carpeta)
    os.makedirs(nuevo)
    try:
        armar_en(nuevo, con_vendor, sello)
    except BaseException:
        # El armado falló: el destino no se tocó, y el armado a medias se borra.
        shutil.rmtree(nuevo, ignore_errors=True)
        raise
    reemplazar_contenido(destino, nuevo, viejo)
    return destino

if __name__ == '__main__':
    if len(sys.argv) > 2:
        raise SystemExit('uso: armar_sitio.py [carpeta_destino]')
    print(armar(sys.argv[1] if len(sys.argv) == 2 else os.path.join(RAIZ, '_site')))
