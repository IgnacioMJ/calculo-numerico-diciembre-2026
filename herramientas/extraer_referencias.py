# extraer_referencias.py — Extrae los valores de referencia de las planillas
# del curso.
#
# Qué hace: lee cada .xlsx de la carpeta del material, sin librerías externas
# (un .xlsx es un zip con XML: se usan zipfile y xml.etree de CPython), y
# escribe un JSON por planilla con cada fila de cada hoja:
#   - los números como su patrón de 64 bits en hexadecimal, con el
#     texto que guardó Excel;
#   - los rótulos de corte normalizados (SIGO / FIN), nunca otros textos
#     ("toma valores de las celdas, nunca de los rótulos"), así que en el
#     JSON no queda ningún texto escrito a mano;
#   - la fórmula de cada celda, con las fórmulas compartidas de Excel ya
#     trasladadas a cada celda (sirven para identificar el método);
#   - el criterio de corte de cada hoja ("<" o "≤"), deducido de las
#     fórmulas de los rótulos;
#   - las celdas excluidas por errores conocidos, con su nota, y las
#     notas de numeración.
# Las planillas públicas (TP y ejemplos del curso) se escriben en
# tests/referencias/. Las basadas en exámenes son privadas: se escriben en
# privado/referencias/ (en .gitignore), y el repositorio no tiene ni sus
# nombres, ni las reglas que las reconocen, ni lo propio de sus hojas. Todo
# eso está en un archivo de configuración dentro de privado/
# (CONFIGURACION_PRIVADA, ver leer_configuracion); sin ese archivo, como en
# la CI, se extraen solo las públicas. Cada planilla privada lleva un alias
# neutro ("privada_a", "privada_b"…) y sus hojas, nombres neutros ("hoja 1",
# "hoja 2"…, por su posición en el libro, salvo que la configuración diga
# otro). Los nombres de archivo con datos personales nunca se escriben: las
# reglas reconocen cada planilla por una parte del nombre que no tiene datos
# personales.
#
# Uso (en la PC, con CPython):
#   python -I -X utf8 herramientas/extraer_referencias.py <carpeta_material>
#          [--prohibidas <archivo>]
# (lee privado/planillas_privadas.json si existe).
# --prohibidas: archivo de texto (por ejemplo en privado/) con una palabra
# por línea; si alguna aparece en un JSON generado, no se escribe nada y el
# programa falla. Es una red de seguridad para que no se filtren datos
# personales en lo que se versiona.

import json
import os
import re
import struct
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

# Raíz del repositorio (este archivo está en herramientas/).
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Espacios de nombres del XML de Excel (SpreadsheetML).
NS_HOJA = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
NS_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS_PAQUETE = 'http://schemas.openxmlformats.org/package/2006/relationships'

# ---------------------------------------------------------------------------
# Planillas conocidas: cómo se reconocen, su alias y dónde va su JSON
# ---------------------------------------------------------------------------
# Cada regla: (modo, texto, alias, privada). modo 'igual' compara el nombre
# completo del archivo; 'contiene', una parte; 'empieza', el comienzo. Los
# textos no tienen datos personales. Los nombres se comparan en NFC, porque
# Windows puede guardar "é" como un carácter o como "e" + tilde. Acá van
# solo las públicas: las privadas salen de la configuración privada.
MODOS = ('igual', 'contiene', 'empieza')
REGLAS = [
    ('igual', '10_09.xlsx', '10_09', False),
    ('igual', 'Método de Bisección.xlsx', 'metodo_de_biseccion', False),
    ('igual', 'excel diferencias divididas.xlsx', 'diferencias_divididas', False),
    ('igual', 'tp n° 5.xlsx', 'tp5', False),
    ('igual', 'EDO PVI 1 orden.xlsx', 'edo_pvi_1_orden', False),
    ('igual', 'TP7 Calculo Numérico.xlsx', 'tp7', False),
    ('empieza', 'TP6 ', 'tp6', False),
]

# La configuración de las planillas privadas (en privado/, que git ignora).
CONFIGURACION_PRIVADA = os.path.join(RAIZ, 'privado', 'planillas_privadas.json')

# El alias de una planilla privada: "privada_" y un nombre neutro.
ALIAS_PRIVADO = re.compile(r'^privada_[a-z0-9_]+$')

# Normalización de los rótulos de corte.
ROTULOS = {
    'SIGO': 'SIGO', 'SIGA': 'SIGO', 'SIGUE': 'SIGO', 'continuar': 'SIGO',
    'CONTINUAR': 'SIGO', 'Continua': 'SIGO',
    'FIN': 'FIN', 'fin': 'FIN', 'Fin': 'FIN',
}

# Celdas excluidas por errores conocidos de las planillas:
# alias → hoja → lista de (rango, nota). Los valores quedan en el JSON,
# marcados, para que el informe pueda mostrarlos, pero no se comparan.
EXCLUIDAS = {
    'tp6': {
        'Ej1': [
            ('D10:E12', 'La fórmula con término de error evalúa f\'\'(ξ) en la celda del EMA (H8) '
                        'y no en un ξ entre x0 y x0 + h; E se calcula a partir de D.'),
            ('M10:N12', 'Mismo error que D10:E12.'),
        ],
        'Ej 4 f': [
            ('F15', 'Valor exacto tipeado con error relativo de 4,7e-12; se compara contra '
                    '−½·ln 3.'),
        ],
    },
    'tp5': {
        'diferencias divididas': [
            ('C15', 'Evalúa mal el polinomio de Newton (antidiagonal, sin término constante, '
                    'un factor de más); lo correcto es P(1,5) = 4,3675325.'),
        ],
    },
    'edo_pvi_1_orden': {
        'RK4': [('H4:I4', 'El error de la primera fila se calcula contra k1 en vez de contra y.')],
        'Adams': [('J4:K4', 'El error de la primera fila se calcula contra k1 en vez de contra y.')],
    },
    '10_09': {
        'EJERCICIO N°6B': [
            ('I31:I36', 'El rótulo de corte compara contra $M$6, una celda vacía, en vez del EMA '
                        'de L9; los valores numéricos sí se comparan.'),
            ('H44:H46', 'Mismo error que I31:I36.'),
        ],
    },
}

# Notas de numeración y de lectura, por alias y hoja (las
# de las planillas privadas, en la configuración privada).
NOTAS = {
    '10_09': {
        'Práctica 28-04': [
            'Corta con error ≤ EMA (las demás hojas, con <).',
            'Pone x0 en la fila 1: su fila nª es la iteración nª − 1.',
            'F17 y G31 (|x1 − x0|) y sus rótulos G17 y H31 ("Continua") son celdas sin par en el sitio.',
        ],
    },
}

# ---------------------------------------------------------------------------
# Lectura del .xlsx
# ---------------------------------------------------------------------------

def etiqueta(espacio, nombre):
    """Nombre calificado de un elemento XML: {espacio}nombre."""
    return '{' + espacio + '}' + nombre


def texto_de_rich_text(elemento):
    """Junta el texto de un <si> o un <is> (puede venir partido en varios <t>,
    con formato distinto en cada parte)."""
    partes = []
    # Se recorren todos los <t> descendientes, en orden de documento.
    for t in elemento.iter(etiqueta(NS_HOJA, 't')):
        partes.append(t.text or '')
    return ''.join(partes)


def cadenas_compartidas(archivo_zip):
    """Lista de las cadenas compartidas (xl/sharedStrings.xml), si existe."""
    if 'xl/sharedStrings.xml' not in archivo_zip.namelist():
        return []
    raiz = ET.fromstring(archivo_zip.read('xl/sharedStrings.xml'))
    return [texto_de_rich_text(si) for si in raiz.findall(etiqueta(NS_HOJA, 'si'))]


def hojas_del_libro(archivo_zip):
    """Lista de (nombre de la hoja, ruta de su XML dentro del zip), en el
    orden del libro. La ruta sale de las relaciones del libro."""
    libro = ET.fromstring(archivo_zip.read('xl/workbook.xml'))
    relaciones = ET.fromstring(archivo_zip.read('xl/_rels/workbook.xml.rels'))
    # Id de la relación → destino (relativo a xl/, o absoluto si empieza con /).
    destinos = {}
    for rel in relaciones.findall(etiqueta(NS_PAQUETE, 'Relationship')):
        destinos[rel.get('Id')] = rel.get('Target')
    salida = []
    for hoja in libro.find(etiqueta(NS_HOJA, 'sheets')):
        destino = destinos[hoja.get(etiqueta(NS_REL, 'id'))]
        # Un destino absoluto ("/xl/worksheets/sheet1.xml") se usa sin la barra;
        # uno relativo ("worksheets/sheet1.xml") es relativo a xl/.
        ruta = destino[1:] if destino.startswith('/') else 'xl/' + destino
        salida.append((hoja.get('name'), ruta))
    return salida


# ---------------------------------------------------------------------------
# Referencias A1 y traslado de fórmulas compartidas
# ---------------------------------------------------------------------------

def columna_a_numero(letras):
    """'A' → 1, 'Z' → 26, 'AA' → 27 (base 26 sin cero)."""
    numero = 0
    for letra in letras:
        # Cada letra vale de 1 (A) a 26 (Z); se acumula en base 26.
        numero = numero * 26 + (ord(letra) - ord('A') + 1)
    return numero


def numero_a_columna(numero):
    """1 → 'A', 27 → 'AA' (inversa de columna_a_numero)."""
    letras = ''
    while numero > 0:
        # Se resta 1 porque no hay cifra cero: A = 1 … Z = 26.
        numero, resto = divmod(numero - 1, 26)
        letras = chr(ord('A') + resto) + letras
    return letras


# Una celda en notación A1 ("C13"), con sus partes.
PATRON_CELDA = re.compile(r'^([A-Z]{1,3})([0-9]+)$')


def partes_de_celda(referencia):
    """'C13' → (3, 13): número de columna y de fila."""
    coincidencia = PATRON_CELDA.match(referencia)
    if coincidencia is None:
        raise ValueError('referencia no válida: ' + referencia)
    return columna_a_numero(coincidencia.group(1)), int(coincidencia.group(2))


def celdas_de_rango(rango):
    """'D10:E12' → conjunto de referencias {'D10', 'D11', …, 'E12'}."""
    if ':' not in rango:
        return {rango}
    inicio, fin = rango.split(':')
    c1, f1 = partes_de_celda(inicio)
    c2, f2 = partes_de_celda(fin)
    salida = set()
    for columna in range(min(c1, c2), max(c1, c2) + 1):
        for fila in range(min(f1, f2), max(f1, f2) + 1):
            salida.add(numero_a_columna(columna) + str(fila))
    return salida


# Una referencia dentro de una fórmula: un $ opcional, de 1 a 3 letras, otro
# $ opcional y los dígitos de la fila. Las dos condiciones de los costados:
#   (?<![A-Za-z0-9_.$])  — no viene pegada a un identificador (como "LOG10"
#                          dentro de otra palabra);
#   (?![A-Za-z0-9_(!])   — no sigue una letra, un dígito, "(" ni "!": así
#                          "LOG10(" (la función) no se toma como la celda
#                          LOG10, ni un nombre de hoja con forma de celda
#                          ("RK4!B5", "TP6!A1") se toma como una referencia.
# Una referencia con nombre de hoja ("Hoja1!B3", "RK4!B5") también se
# traslada: el "!" se acepta antes de la referencia con un grupo aparte. Los
# nombres de hoja entre comillas simples ('Hoja 1'!B3) se apartan antes,
# como los literales de texto (trasladar_formula).
PATRON_REFERENCIA = re.compile(
    r'(?<![A-Za-z0-9_.$])(!?)(\$?)([A-Z]{1,3})(\$?)([0-9]+)(?![A-Za-z0-9_(!])')

# Lo que no se traslada: un literal entre comillas dobles ("FIN", con ""
# como comilla escapada) o un nombre de hoja entre comillas simples
# ('TP6 Ej1', con '' como comilla escapada). Va en un grupo para que
# re.split lo deje en las posiciones impares.
PATRON_LITERALES = re.compile(r'("(?:[^"]|"")*"' + r"|'(?:[^']|'')*')")


def trasladar_formula(formula, desplazamiento_columnas, desplazamiento_filas):
    """Traslada una fórmula compartida de Excel desde su celda maestra a otra
    celda: las referencias relativas (sin $) se mueven lo mismo que la celda;
    las absolutas ($) quedan fijas. Los literales de texto ("FIN") y los
    nombres de hoja entre comillas simples ('TP6 Ej1') no se tocan."""
    partes = []
    # Se apartan los literales y los nombres de hoja entre comillas
    # (PATRON_LITERALES).
    for indice, trozo in enumerate(PATRON_LITERALES.split(formula)):
        if indice % 2 == 1:
            # Índice impar: es un literal o un nombre de hoja, va tal cual.
            partes.append(trozo)
            continue

        def mover(coincidencia):
            # Grupos: "!" previo, $ de columna, letras, $ de fila, dígitos.
            hoja, fija_col, letras, fija_fila, digitos = coincidencia.groups()
            columna = columna_a_numero(letras)
            fila = int(digitos)
            # Solo se mueve la parte relativa (sin $).
            if fija_col == '':
                columna = columna + desplazamiento_columnas
            if fija_fila == '':
                fila = fila + desplazamiento_filas
            return hoja + fija_col + numero_a_columna(columna) + fija_fila + str(fila)

        partes.append(PATRON_REFERENCIA.sub(mover, trozo))
    return ''.join(partes)


# ---------------------------------------------------------------------------
# Criterio de corte de los rótulos
# ---------------------------------------------------------------------------

# Fórmula de rótulo: IF(a op b, "X", "Y"), con op una comparación de orden.
PATRON_IF_ROTULO = re.compile(
    r'^\s*=?\s*IF\(\s*([^,<>=]+?)\s*(<=|>=|<|>)\s*([^,<>=]+?)\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"\s*\)\s*$',
    re.IGNORECASE)


def criterio_de_corte(formula):
    """Deduce con qué comparación corta un rótulo SIGO/FIN.

    Devuelve (relación, error, ema): relación es '<' si dice FIN cuando
    error < EMA, '≤' si dice FIN cuando error ≤ EMA, o None si la fórmula no
    tiene la forma IF(a op b, "…", "…") con un FIN y un SIGO. Se toma como
    EMA el operando con referencia absoluta ($) y como error el otro."""
    coincidencia = PATRON_IF_ROTULO.match(formula)
    if coincidencia is None:
        return None
    a, operador, b, si_verdadero, si_falso = coincidencia.groups()
    rotulo_v = ROTULOS.get(si_verdadero.strip(' '))
    rotulo_f = ROTULOS.get(si_falso.strip(' '))
    if {rotulo_v, rotulo_f} != {'SIGO', 'FIN'}:
        return None
    # Si el EMA está a la izquierda (b es el error), se da vuelta la
    # comparación para dejarla como "error op EMA".
    if '$' in a and '$' not in b:
        a, b = b, a
        operador = {'<': '>', '>': '<', '<=': '>=', '>=': '<='}[operador]
    # Condición en la que dice FIN: la del IF si FIN es el valor verdadero,
    # o la contraria si FIN es el falso (no(a > b) es a <= b, etc.).
    if rotulo_v == 'FIN':
        condicion_fin = operador
    else:
        condicion_fin = {'<': '>=', '>': '<=', '<=': '>', '>=': '<'}[operador]
    # Solo tiene sentido como corte "error menor que EMA": FIN con < o con <=.
    if condicion_fin == '<':
        return ('<', a, b)
    if condicion_fin == '<=':
        return ('≤', a, b)
    return None


# ---------------------------------------------------------------------------
# Una hoja
# ---------------------------------------------------------------------------

def bits_de_texto(texto):
    """Patrón de 64 bits (hexadecimal) del double que guardó Excel. El texto
    del XML lo escribe Excel con hasta 17 cifras; float() de CPython lo
    redondea correctamente (esta herramienta corre solo en CPython)."""
    return struct.pack('>d', float(texto)).hex()


def leer_hoja(archivo_zip, ruta, compartidas):
    """Lee las celdas de una hoja. Devuelve (celdas, textos_omitidos,
    rotulos_desconocidos): celdas es una lista de diccionarios con 'ref',
    'fila', 'columna', 'tipo' y lo que corresponda a ese tipo."""
    raiz = ET.fromstring(archivo_zip.read(ruta))
    # Fórmulas compartidas: índice si → (celda maestra, fórmula de la maestra).
    maestras = {}
    # Primera pasada: las celdas maestras de cada fórmula compartida (tienen
    # el texto de la fórmula y el atributo ref con el rango que la comparte).
    for c in raiz.iter(etiqueta(NS_HOJA, 'c')):
        f = c.find(etiqueta(NS_HOJA, 'f'))
        if f is not None and f.get('t') == 'shared' and f.text:
            maestras[f.get('si')] = (c.get('r'), f.text)
    celdas = []
    textos_omitidos = 0
    rotulos_desconocidos = []
    for c in raiz.iter(etiqueta(NS_HOJA, 'c')):
        referencia = c.get('r')
        columna, fila = partes_de_celda(referencia)
        tipo = c.get('t', 'n')
        v = c.find(etiqueta(NS_HOJA, 'v'))
        valor = v.text if v is not None else None
        f = c.find(etiqueta(NS_HOJA, 'f'))
        formula = None
        if f is not None:
            if f.text:
                # Fórmula propia (o la maestra de una compartida).
                formula = f.text
            elif f.get('t') == 'shared' and f.get('si') in maestras:
                # Celda que comparte la fórmula: se traslada desde la maestra
                # lo mismo que se movió la celda.
                maestra, texto = maestras[f.get('si')]
                columna_m, fila_m = partes_de_celda(maestra)
                formula = trasladar_formula(texto, columna - columna_m, fila - fila_m)
        celda = {'ref': referencia, 'fila': fila, 'columna': numero_a_columna(columna)}
        if tipo in ('s', 'str', 'inlineStr'):
            # Texto: cadena compartida (s), resultado de fórmula (str) o en línea.
            if tipo == 's':
                texto = compartidas[int(valor)]
            elif tipo == 'inlineStr':
                texto = texto_de_rich_text(c.find(etiqueta(NS_HOJA, 'is')))
            else:
                texto = valor or ''
            limpio = texto.strip(' ')
            if limpio in ROTULOS:
                # Rótulo de corte: se guarda normalizado y el original.
                celda['tipo'] = 'rotulo'
                celda['rotulo'] = ROTULOS[limpio]
                celda['original'] = limpio
            else:
                # Cualquier otro texto no se exporta; si salió de una
                # fórmula IF, puede ser un rótulo que la lista no conoce.
                textos_omitidos += 1
                if formula is not None and 'IF(' in formula.upper():
                    rotulos_desconocidos.append(referencia)
                continue
        elif tipo == 'b':
            celda['tipo'] = 'booleano'
            celda['valor'] = valor == '1'
        elif tipo == 'e':
            celda['tipo'] = 'error'
            celda['valor'] = valor
        elif valor is not None:
            # Número (t="n" o sin t): bits y texto de Excel.
            celda['tipo'] = 'numero'
            celda['bits'] = bits_de_texto(valor)
            celda['texto_excel'] = valor
        elif formula is not None:
            # Fórmula sin valor guardado (no se recalculó al guardar).
            celda['tipo'] = 'sin_valor'
        else:
            # Celda vacía con formato: no se exporta.
            continue
        if formula is not None:
            celda['formula'] = formula
        celdas.append(celda)
    return celdas, textos_omitidos, rotulos_desconocidos


def resumen_de_corte(celdas):
    """Criterio de corte de una hoja, a partir de las fórmulas de sus rótulos:
    'relacion' es '<', '≤', 'mixta' (rótulos con las dos) o None (sin
    rótulos con fórmula); 'por_celda' da el detalle."""
    por_celda = {}
    for celda in celdas:
        if celda.get('tipo') == 'rotulo' and 'formula' in celda:
            criterio = criterio_de_corte(celda['formula'])
            por_celda[celda['ref']] = None if criterio is None else {
                'relacion': criterio[0], 'error': criterio[1], 'ema': criterio[2]}
    relaciones = sorted({c['relacion'] for c in por_celda.values() if c is not None})
    if len(relaciones) == 0:
        relacion = None
    elif len(relaciones) == 1:
        relacion = relaciones[0]
    else:
        relacion = 'mixta'
    sin_criterio = sorted(ref for ref, c in por_celda.items() if c is None)
    return {'relacion': relacion, 'por_celda': por_celda, 'rotulos_sin_criterio': sin_criterio}


def extraer_planilla(ruta, alias, privada=None):
    """Lee una planilla y arma su diccionario de referencias. privada: None
    para una pública (sus exclusiones y notas son las de EXCLUIDAS y NOTAS),
    o la entrada de la configuración privada de esa planilla
    (leer_configuracion): sus exclusiones y notas, y los nombres neutros de
    sus hojas, que son los que se escriben (los avisos, que solo se
    muestran, dicen el nombre original)."""
    archivo_zip = zipfile.ZipFile(ruta)
    compartidas = cadenas_compartidas(archivo_zip)
    hojas = []
    avisos = []
    if privada is None:
        excluidas_alias = EXCLUIDAS.get(alias, {})
        notas_alias = NOTAS.get(alias, {})
    else:
        excluidas_alias = privada['excluidas']
        notas_alias = privada['notas']
    nombres = []
    for posicion, (nombre, ruta_hoja) in enumerate(hojas_del_libro(archivo_zip), start=1):
        nombres.append(nombre)
        celdas, omitidos, desconocidos = leer_hoja(archivo_zip, ruta_hoja, compartidas)
        # Celdas excluidas de esta hoja: se marcan con su nota.
        excluidas = []
        for rango, nota in excluidas_alias.get(nombre, []):
            refs = celdas_de_rango(rango)
            marcadas = 0
            for celda in celdas:
                if celda['ref'] in refs:
                    celda['excluida'] = nota
                    marcadas += 1
            excluidas.append({'rango': rango, 'nota': nota, 'celdas_marcadas': marcadas})
            if marcadas == 0:
                avisos.append(f'{alias} / {nombre}: el rango excluido {rango} no tiene celdas')
        if desconocidos:
            avisos.append(f'{alias} / {nombre}: textos de fórmulas IF que no son rótulos conocidos en '
                          + ', '.join(desconocidos[:10]))
        # Filas: las celdas agrupadas por número de fila, en orden.
        filas = {}
        for celda in celdas:
            filas.setdefault(celda['fila'], []).append(celda)
        # En una planilla privada, el nombre que se escribe es el neutro.
        if privada is None:
            nombre_escrito = nombre
        else:
            nombre_escrito = privada['hojas'].get(nombre, 'hoja ' + str(posicion))
        hojas.append({
            'nombre': nombre_escrito,
            'corte': resumen_de_corte(celdas),
            'excluidas': excluidas,
            'notas': notas_alias.get(nombre, []),
            'textos_omitidos': omitidos,
            'filas': [{'fila': numero, 'celdas': {c['columna']: {k: v for k, v in c.items()
                                                                  if k not in ('fila', 'columna')}
                                                   for c in filas[numero]}}
                      for numero in sorted(filas)],
        })
    # Hojas nombradas en las exclusiones o notas que no existen: es un error
    # del extractor (o la planilla cambió), y se avisa.
    nombres_propios = list(excluidas_alias) + list(notas_alias)
    if privada is not None:
        nombres_propios += list(privada['hojas'])
    for nombre in nombres_propios:
        if nombre not in nombres:
            avisos.append(f'{alias}: la hoja "{nombre}" de las exclusiones, notas o nombres no existe')
    escritos = [h['nombre'] for h in hojas]
    if len(set(escritos)) != len(escritos):
        avisos.append(f'{alias}: dos hojas quedan con el mismo nombre')
    return {
        'descripcion': (f'Valores de referencia de la planilla "{alias}", extraídos por '
                        'herramientas/extraer_referencias.py. Números en '
                        'hexadecimal (patrón de 64 bits); rótulos de corte normalizados a SIGO/FIN; '
                        'sin otros textos.'),
        'alias': alias,
        'hojas': hojas,
    }, avisos


# ---------------------------------------------------------------------------
# Programa
# ---------------------------------------------------------------------------

def nfc(texto):
    """Normalización Unicode NFC (para comparar nombres de archivo)."""
    return unicodedata.normalize('NFC', texto)


def regla_de(nombre, reglas=None):
    """La regla que reconoce un archivo, o None: (alias, privada). reglas:
    lista de (modo, texto, alias, privada); por omisión, REGLAS (las
    públicas)."""
    nombre = nfc(nombre)
    for modo, texto, alias, privada in (REGLAS if reglas is None else reglas):
        texto = nfc(texto)
        if ((modo == 'igual' and nombre == texto) or (modo == 'contiene' and texto in nombre)
                or (modo == 'empieza' and nombre.startswith(texto))):
            return alias, privada
    return None


def buscar_planillas(carpeta, reglas=None):
    """Lista de (ruta, alias, privada) de las planillas que reconocen las
    reglas (por omisión, REGLAS), y cuántas .xlsx no reconoce ninguna (se
    informan sin el nombre, para no mostrar datos personales)."""
    encontradas = []
    sin_regla = 0
    for directorio, _, archivos in os.walk(carpeta):
        for nombre in sorted(archivos):
            if not nombre.lower().endswith('.xlsx') or nombre.startswith('~$'):
                continue
            regla = regla_de(nombre, reglas)
            if regla is None:
                sin_regla += 1
            else:
                encontradas.append((os.path.join(directorio, nombre), regla[0], regla[1]))
    encontradas.sort(key=lambda e: e[1])
    return encontradas, sin_regla


def leer_configuracion(ruta):
    """Las planillas privadas de la configuración en 'ruta' (un JSON en
    privado/), o [] si el archivo no existe (la CI). El JSON es
      {"planillas": [{"modo": "contiene", "texto": "…", "alias": "privada_a",
                      "excluidas": {"<hoja>": [["<rango>", "<nota>"], …]},
                      "notas": {"<hoja>": ["<nota>", …]},
                      "hojas": {"<hoja>": "<nombre neutro>"}}, …]}
    con modo, texto y alias obligatorios (el alias, ALIAS_PRIVADO) y lo
    demás optativo; las hojas se nombran como en la planilla. Devuelve una
    lista de diccionarios con esas siete claves (las optativas, vacías si
    faltan). Una configuración que no tiene esa forma termina con
    SystemExit, sin escribir nada."""
    if not os.path.isfile(ruta):
        return []
    with open(ruta, encoding='utf-8') as archivo:
        datos = json.load(archivo)
    if not isinstance(datos, dict) or not isinstance(datos.get('planillas'), list):
        raise SystemExit('configuración privada sin la lista "planillas"')
    planillas = []
    for numero, entrada in enumerate(datos['planillas'], start=1):
        donde = f'configuración privada, planilla {numero}'
        if not isinstance(entrada, dict):
            raise SystemExit(donde + ': no es un objeto')
        if entrada.get('modo') not in MODOS:
            raise SystemExit(donde + ': "modo" tiene que ser ' + ', '.join(MODOS))
        if not isinstance(entrada.get('texto'), str) or entrada['texto'] == '':
            raise SystemExit(donde + ': falta "texto"')
        if not isinstance(entrada.get('alias'), str) or not ALIAS_PRIVADO.match(entrada['alias']):
            raise SystemExit(donde + ': "alias" tiene que ser privada_ y un nombre (minúsculas, cifras o _)')
        excluidas = entrada.get('excluidas', {})
        notas = entrada.get('notas', {})
        hojas = entrada.get('hojas', {})
        if not (isinstance(excluidas, dict) and all(
                isinstance(pares, list) and all(isinstance(par, list) and len(par) == 2
                                                and all(isinstance(x, str) for x in par) for par in pares)
                for pares in excluidas.values())):
            raise SystemExit(donde + ': "excluidas" tiene que ser {hoja: [[rango, nota], …]}')
        if not (isinstance(notas, dict) and all(
                isinstance(lista, list) and all(isinstance(x, str) for x in lista) for lista in notas.values())):
            raise SystemExit(donde + ': "notas" tiene que ser {hoja: [nota, …]}')
        if not (isinstance(hojas, dict) and all(isinstance(x, str) and x != '' for x in hojas.values())):
            raise SystemExit(donde + ': "hojas" tiene que ser {hoja: nombre neutro}')
        planillas.append({
            'modo': entrada['modo'], 'texto': entrada['texto'], 'alias': entrada['alias'],
            'excluidas': {hoja: [tuple(par) for par in pares] for hoja, pares in excluidas.items()},
            'notas': notas, 'hojas': hojas,
        })
    return planillas


def principal(argumentos, configuracion=CONFIGURACION_PRIVADA):
    """Extrae todas las planillas y escribe los JSON."""
    if len(argumentos) not in (1, 3) or (len(argumentos) == 3 and argumentos[1] != '--prohibidas'):
        raise SystemExit('uso: extraer_referencias.py <carpeta_material> [--prohibidas <archivo>]')
    carpeta = argumentos[0]
    prohibidas = []
    if len(argumentos) == 3:
        with open(argumentos[2], encoding='utf-8') as archivo:
            prohibidas = [linea.strip() for linea in archivo if linea.strip()]
    # Las reglas públicas y, si está la configuración privada, las privadas.
    privadas = {p['alias']: p for p in leer_configuracion(configuracion)}
    reglas = REGLAS + [(p['modo'], p['texto'], p['alias'], True) for p in privadas.values()]
    if len({regla[2] for regla in reglas}) != len(reglas):
        raise SystemExit('dos reglas tienen el mismo alias: revisar las reglas')
    encontradas, sin_regla = buscar_planillas(carpeta, reglas)
    alias_vistos = [e[1] for e in encontradas]
    if len(set(alias_vistos)) != len(alias_vistos):
        raise SystemExit('dos archivos dan el mismo alias: revisar las reglas')
    salidas = []
    todos_los_avisos = []
    for ruta, alias, privada in encontradas:
        datos, avisos = extraer_planilla(ruta, alias, privadas.get(alias))
        todos_los_avisos.extend(avisos)
        destino = os.path.join(RAIZ, 'privado' if privada else 'tests', 'referencias', alias + '.json')
        texto = json.dumps(datos, ensure_ascii=False, allow_nan=False, indent=1)
        # Red de seguridad: ninguna palabra prohibida en lo que se escribe.
        for palabra in prohibidas:
            if palabra.lower() in texto.lower():
                raise SystemExit(f'el JSON de "{alias}" contiene una palabra prohibida: no se escribe nada')
        salidas.append((destino, texto, datos))
    # Recién con todo revisado se escriben los archivos.
    for destino, texto, datos in salidas:
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino, 'w', encoding='utf-8', newline='\n') as archivo:
            archivo.write(texto + '\n')
        numeros = sum(1 for h in datos['hojas'] for f in h['filas'] for c in f['celdas'].values()
                      if c['tipo'] == 'numero')
        cortes = ', '.join(f"{h['nombre'].strip(' ')}: {h['corte']['relacion']}" for h in datos['hojas']
                           if h['corte']['relacion'] is not None)
        print(f"{os.path.relpath(destino, RAIZ)}: {len(datos['hojas'])} hojas, {numeros} números"
              + (f"; corte {cortes}" if cortes else ''))
    if sin_regla:
        print(f'{sin_regla} planilla(s) sin regla (no se extrajeron)')
    for aviso in todos_los_avisos:
        print('AVISO:', aviso)
    return 1 if todos_los_avisos else 0


if __name__ == '__main__':
    sys.exit(principal(sys.argv[1:]))
