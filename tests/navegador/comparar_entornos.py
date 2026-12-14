# comparar_entornos.py — Compara los informes de la prueba de entornos del
# navegador con la referencia de CPython.
#
# Qué hace: lee resultados_cpython.json (referencia) y los informe-*.json que
# deja correr_entornos.mjs, y arma un resumen (JSON y Markdown) con:
#   - lo que tiene que dar igual bit a bit o carácter a carácter (el lector
#     propio, las cadenas propias, sqrt, los enteros) y cuántos casos difieren;
#   - las funciones de math y ** dentro de 1 ulp (contra CPython en Linux;
#     si la referencia es de Windows, el resultado queda como provisional);
#   - lo informativo: float(), repr y %g nativos de cada entorno, excepciones,
#     módulos, recursión;
#   - el rendimiento, la memoria, los dos pedidos seguidos y el límite de memoria.
# Las cadenas de prueba no se guardan en los informes: se regeneran acá con
# generador_casos (mismo PCG32 y misma semilla) para mostrar ejemplos.
#
# Uso: python -I -X utf8 tests/navegador/comparar_entornos.py <referencia.json>
#          <carpeta_informes> <salida.json> <salida.md>

import json
import os
import sys

# Rutas de los módulos (con -I no se agrega la carpeta del script a sys.path).
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RAIZ, 'py'))
sys.path.insert(0, os.path.join(RAIZ, 'tests', 'navegador'))

from motor.ieee754 import distancia_ulp, double_de_hex  # noqa: E402
import ejecutor  # noqa: E402
import generador_casos  # noqa: E402
import prueba_entornos  # noqa: E402

# Cuántos ejemplos de cada diferencia se muestran.
EJEMPLOS = 8

# Claves de matemáticas en el orden del informe; sqrt se compara bit a bit.
CLAVES_MATEMATICAS = ['sqrt', 'sin', 'cos', 'tan', 'sin_grande', 'exp', 'log', 'log10',
                      'pot_2', 'pot_3', 'pot_entero_2', 'pot_base']

# Secciones que tienen que dar idéntico entre dos pedidos seguidos.
SECCIONES_DE_RESULTADOS = ['lector', 'lector_coma', 'formato', 'matematicas', 'interprete',
                           'excepciones', 'enteros']


def leer_json(ruta):
    """Lee un archivo JSON en UTF-8."""
    with open(ruta, encoding='utf-8') as archivo:
        return json.load(archivo)


def indices_distintos(a, b):
    """Índices donde dos listas difieren (en el largo de la más corta)."""
    return [i for i in range(min(len(a), len(b))) if a[i] != b[i]]


def es_hex_double(texto):
    """True si el texto es un patrón de 16 cifras hexadecimales."""
    return len(texto) == 16 and all(c in '0123456789abcdef' for c in texto)


# ---------------------------------------------------------------------------
# La referencia contra CPython mismo (float(), repr y %g)
# ---------------------------------------------------------------------------

def revisar_referencia(ref):
    """En la referencia: el lector propio contra float() de CPython y las
    cadenas propias contra repr y %g de CPython. Las diferencias del lector
    solo pueden ser cadenas que la gramática estricta rechaza a propósito."""
    cantidad = ref['parametros']['cantidad']
    cadenas = generador_casos.cadenas_lector(cantidad, prueba_entornos.SEMILLA)
    propio = ref['lector']['propio']
    nativo = ref['lector']['nativo']
    aceptadas_distintas = []
    rechazadas = {}
    for i, valor in enumerate(propio):
        if es_hex_double(valor):
            if valor != nativo[i]:
                aceptadas_distintas.append({'cadena': cadenas[i], 'propio': valor, 'float': nativo[i]})
        else:
            # Rechazada por el lector propio: se agrupa por motivo, con lo que
            # da float() de CPython.
            grupo = rechazadas.setdefault(valor, {'cantidad': 0, 'float_acepta': 0, 'ejemplos': []})
            grupo['cantidad'] += 1
            if not nativo[i].startswith('exc:'):
                grupo['float_acepta'] += 1
            if len(grupo['ejemplos']) < EJEMPLOS:
                grupo['ejemplos'].append({'cadena': cadenas[i], 'float': nativo[i]})
    formato = ref['formato']
    cadenas_distintas = {}
    for propia, nativa in [('corta', 'nativo_repr'), ('g17', 'nativo_g17'), ('g15', 'nativo_g15')]:
        distintos = indices_distintos(formato[propia], formato[nativa])
        cadenas_distintas[propia] = {
            'cantidad': len(distintos),
            'ejemplos': [{'double': formato['entrada'][i], 'propia': formato[propia][i],
                          'cpython': formato[nativa][i]} for i in distintos[:EJEMPLOS]],
        }
    # Lotes de la paridad: el mismo control (propio contra float, repr y %g).
    lotes = {}
    for semilla, lote in ref.get('paridad', {}).items():
        aceptadas = sum(1 for v in lote['lector']['propio'] if es_hex_double(v))
        distintas = sum(1 for p, n in zip(lote['lector']['propio'], lote['lector']['nativo'])
                        if es_hex_double(p) and p != n)
        lotes[semilla] = {
            'cadenas': len(lote['lector']['propio']), 'aceptadas': aceptadas,
            'aceptadas_distintas_de_float': distintas,
            'formato_distinto_de_cpython': sum(
                len(indices_distintos(lote['formato'][p], lote['formato'][n]))
                for p, n in [('corta', 'nativo_repr'), ('g17', 'nativo_g17'), ('g15', 'nativo_g15')]),
        }
    return {
        'lotes_paridad': lotes,
        'cadenas_lector': len(propio),
        'aceptadas': sum(1 for v in propio if es_hex_double(v)),
        'aceptadas_distintas_de_float': aceptadas_distintas[:EJEMPLOS],
        'cantidad_aceptadas_distintas_de_float': len(aceptadas_distintas),
        'rechazadas_por_motivo': rechazadas,
        'doubles_formato': len(formato['entrada']),
        'cadenas_propias_vs_cpython': cadenas_distintas,
        'plataforma': ref.get('plataforma_detalle'),
    }


# ---------------------------------------------------------------------------
# Un informe del navegador contra la referencia
# ---------------------------------------------------------------------------

def comparar_lista(nombre, propia, referencia, ejemplos_de):
    """Cuenta las diferencias de una lista con el prefijo de la referencia.
    Una lista vacía es un error: sin casos no hay nada comparado."""
    if not propia:
        return {'error': f'{nombre}: el informe no trae casos'}
    if len(propia) > len(referencia):
        return {'error': f'{nombre}: la referencia tiene menos casos ({len(referencia)}) que el informe ({len(propia)})'}
    distintos = indices_distintos(propia, referencia)
    return {'casos': len(propia), 'distintos': len(distintos),
            'ejemplos': [ejemplos_de(i) for i in distintos[:EJEMPLOS]]}


def comparar_matematicas(mat, ref_mat):
    """sqrt bit a bit y las demás dentro de 1 ulp, función por función."""
    salida = {'entradas_iguales': True, 'funciones': {}}
    for clave in list(ref_mat['entradas'].keys()):
        if mat['entradas'].get(clave) != ref_mat['entradas'][clave]:
            salida['entradas_iguales'] = False
    for clave in CLAVES_MATEMATICAS:
        propios = mat['resultados'][clave]
        referencia = ref_mat['resultados'][clave]
        conteo = {'casos': len(propios), 'iguales': 0, 'a_1_ulp': 0, 'a_mas_de_1_ulp': 0,
                  'distinto_tipo': 0, 'max_ulp': 0, 'ejemplos': []}
        for i in range(len(propios)):
            a = propios[i]
            b = referencia[i]
            if a == b:
                conteo['iguales'] += 1
                continue
            # Los dos son floats: se mide la distancia en ulp.
            if a.startswith('ok:') and b.startswith('ok:') and es_hex_double(a[3:]) and es_hex_double(b[3:]):
                d = distancia_ulp(double_de_hex(a[3:]), double_de_hex(b[3:]))
                if d > conteo['max_ulp']:
                    conteo['max_ulp'] = d
                if d <= 1:
                    conteo['a_1_ulp'] += 1
                else:
                    conteo['a_mas_de_1_ulp'] += 1
            else:
                conteo['distinto_tipo'] += 1
            if len(conteo['ejemplos']) < EJEMPLOS:
                conteo['ejemplos'].append({'x': mat['entradas'][clave][i], 'entorno': a, 'referencia': b})
        salida['funciones'][clave] = conteo
    return salida


def comparar_interprete(propio, referencia):
    """Paridad del intérprete: los resultados exactos (sin
    operaciones inexactas) bit a bit, y los errores, los motivos y la marca
    de inexacto idénticos. En los inexactos solo se cuentan los ulp, como
    dato: en una expresión compuesta, el ulp de diferencia que puede dar cada
    función (eso lo controla la sección de matemáticas, función por función)
    se agranda con las operaciones siguientes, por ejemplo con una resta que
    casi se anula."""
    casos = (generador_casos.EXPRESIONES_FIJAS + generador_casos.expresiones_de_anidamiento()
             + generador_casos.expresiones_al_azar(referencia['casos'] - len(generador_casos.EXPRESIONES_FIJAS)
                                                  - len(generador_casos.expresiones_de_anidamiento()),
                                                  prueba_entornos.SEMILLA + 3))
    conteo = {'casos': len(propio['resultados']), 'iguales': 0, 'exactos_distintos': 0,
              'inexactos_a_1_ulp': 0, 'inexactos_a_mas_de_1_ulp': 0, 'max_ulp': 0,
              'motivo_o_error_distinto': 0, 'marca_inexacta_distinta': 0, 'ejemplos': []}
    for i in range(min(len(propio['resultados']), len(referencia['resultados']))):
        a = propio['resultados'][i]
        b = referencia['resultados'][i]
        inexacta = propio['inexacta'][i] or referencia['inexacta'][i]
        if propio['inexacta'][i] != referencia['inexacta'][i]:
            conteo['marca_inexacta_distinta'] += 1
        if a == b:
            conteo['iguales'] += 1
            continue
        if a.startswith('ok:') and b.startswith('ok:'):
            d = distancia_ulp(double_de_hex(a[3:]), double_de_hex(b[3:]))
            conteo['max_ulp'] = max(conteo['max_ulp'], d)
            if not inexacta:
                conteo['exactos_distintos'] += 1
            elif d <= 1:
                conteo['inexactos_a_1_ulp'] += 1
            else:
                conteo['inexactos_a_mas_de_1_ulp'] += 1
        else:
            conteo['motivo_o_error_distinto'] += 1
        if len(conteo['ejemplos']) < EJEMPLOS:
            conteo['ejemplos'].append({'expresion': casos[i][0], 'x': casos[i][1],
                                       'entorno': a, 'referencia': b})
    return conteo


def comparar_lote(inf, ref):
    """Un lote de paridad del navegador contra el mismo lote de CPython: el
    lector (con avisos), el lector con coma y las tres cadenas propias,
    bit a bit y carácter a carácter. Las cadenas se regeneran con la semilla
    para los ejemplos."""
    semilla = inf['semilla']
    clave = str(semilla)
    if clave not in ref.get('paridad', {}):
        return {'error': f'la referencia no tiene el lote de semilla {semilla}'}
    rl = ref['paridad'][clave]
    cadenas = generador_casos.cadenas_lector(inf['cantidad'], semilla)
    lector = inf['lector']
    salida = {
        'semilla': semilla, 'cantidad': inf['cantidad'],
        'lector': comparar_lista(
            'lector', [p + '|' + a for p, a in zip(lector['propio'], lector['avisos'])],
            [p + '|' + a for p, a in zip(rl['lector']['propio'], rl['lector']['avisos'])],
            lambda i: {'cadena': cadenas[i], 'entorno': lector['propio'][i], 'referencia': rl['lector']['propio'][i]}),
        'lector_coma': comparar_lista(
            'lector_coma', inf['lector_coma']['propio'], rl['lector_coma']['propio'],
            lambda i: {'cadena': cadenas[i].replace('.', ','), 'entorno': inf['lector_coma']['propio'][i],
                       'referencia': rl['lector_coma']['propio'][i]}),
        'formato_entradas_iguales': inf['formato']['entrada'] == rl['formato']['entrada'],
        'tiempos_ms': inf['tiempos_ms'],
        'memoria_al_empezar': inf.get('memoria_al_empezar'),
    }
    for propia in ['corta', 'g17', 'g15']:
        salida['formato_' + propia] = comparar_lista(
            propia, inf['formato'][propia], rl['formato'][propia],
            lambda i, p=propia: {'double': inf['formato']['entrada'][i], 'entorno': inf['formato'][p][i],
                                 'referencia': rl['formato'][p][i]})
    partes = [salida['lector'], salida['lector_coma']] + [salida['formato_' + p] for p in ['corta', 'g17', 'g15']]
    # El lote tiene que traer todas las cadenas del mismo lote de la
    # referencia (comparar_lista acepta un prefijo, que acá no alcanza).
    if len(lector['propio']) != len(rl['lector']['propio']):
        salida['error'] = (f"el lote {semilla} trae {len(lector['propio'])} cadenas y la referencia "
                           f"{len(rl['lector']['propio'])}")
    salida['paridad_aprobada'] = ('error' not in salida and salida['formato_entradas_iguales']
                                  and all('error' not in x and x['distintos'] == 0 for x in partes))
    return salida


def comparar_casos(inf, ref):
    """Los casos del motor contra la corrida de CPython del
    mismo ejecutor: si la cuenta no usó operaciones inexactas (en ninguno de
    los dos), el valor tiene que dar los mismos bits; si las usó, a lo sumo
    1 ulp, y las columnas de una serie, con la tolerancia que
    declara el caso; se informa la mayor diferencia medida
    en las columnas, en u·M. Los errores, motivos, avisos y advertencias,
    siempre idénticos."""
    if 'casos' not in ref:
        return {'error': 'la referencia no tiene los casos'}
    salida = {'casos': 0, 'iguales': 0, 'inexactos_a_1_ulp': 0, 'inexactos_columnas': 0,
              'columnas_max_u': 0.0, 'distintos': 0, 'ejemplos': []}
    for archivo, datos in inf['archivos'].items():
        referencia = ref['casos']['archivos'].get(archivo, {'casos': []})['casos']
        nombres_ref = {c['nombre']: c['salida'] for c in referencia}
        for caso in datos['casos']:
            salida['casos'] += 1
            a = caso['salida']
            b = nombres_ref.get(caso['nombre'])
            if b is None:
                salida['distintos'] += 1
                salida['ejemplos'].append({'caso': caso['nombre'], 'problema': 'no está en la referencia'})
                continue
            if a == b:
                salida['iguales'] += 1
                continue
            # Distintos: se acepta solo una diferencia de valor de 1 ulp en
            # una cuenta inexacta, con todo lo demás igual.
            resto_a = {k: v for k, v in a.items() if k != 'valor'}
            resto_b = {k: v for k, v in b.items() if k != 'valor'}
            inexacta = a.get('inexacta') or b.get('inexacta')
            if (resto_a == resto_b and inexacta and a.get('valor') is not None and b.get('valor') is not None
                    and distancia_ulp(double_de_hex(a['valor']), double_de_hex(b['valor'])) <= 1):
                salida['inexactos_a_1_ulp'] += 1
                continue
            # Una serie con funciones inexactas: todo igual salvo las
            # columnas, que van con tolerancia.
            resto_a = {k: v for k, v in a.items() if k != 'columnas'}
            resto_b = {k: v for k, v in b.items() if k != 'columnas'}
            if resto_a == resto_b and inexacta and 'columnas' in a and 'columnas' in b:
                diferencia = ejecutor.diferencia_de_columnas(a['columnas'], b['columnas'])
                if diferencia is not None:
                    salida['columnas_max_u'] = max(salida['columnas_max_u'], diferencia)
                # La tolerancia la declara el caso; sin ella, no hay.
                tolerancia = b.get('tolerancia_columnas_u')
                if tolerancia is not None and ejecutor.columnas_cercanas(a['columnas'], b['columnas'], tolerancia):
                    salida['inexactos_columnas'] += 1
                    continue
            salida['distintos'] += 1
            if len(salida['ejemplos']) < EJEMPLOS:
                salida['ejemplos'].append({'caso': caso['nombre'], 'entorno': a, 'referencia': b})
    # Casos de la referencia que el entorno no corrió: también son distintos
    # (el conjunto de casos tiene que ser el mismo en los dos lados).
    for archivo, datos in ref['casos']['archivos'].items():
        corridos = {c['nombre'] for c in inf['archivos'].get(archivo, {'casos': []})['casos']}
        for caso in datos['casos']:
            if caso['nombre'] not in corridos:
                salida['distintos'] += 1
                if len(salida['ejemplos']) < EJEMPLOS:
                    salida['ejemplos'].append({'caso': caso['nombre'], 'problema': 'el entorno no lo corrió'})
    salida['aprobada'] = salida['distintos'] == 0 and salida['casos'] > 0
    return salida


def resumen_memoria(medicion):
    """Mínimo y máximo de la memoria al empezar los tramos y máximo al terminarlos."""
    inicio = [m for m in medicion['memoria_inicio_tramo'] if m is not None]
    fin = [m for m in medicion['memoria_fin_tramo'] if m is not None]
    return {
        'inicio_min': min(inicio) if inicio else None,
        'inicio_max': max(inicio) if inicio else None,
        'fin_max': max(fin) if fin else None,
        'pico_tracemalloc': medicion.get('pico_tracemalloc'),
    }


def comparar_informe(inf, ref):
    """Compara un informe completo (o chico) con la referencia."""
    cadenas = generador_casos.cadenas_lector(ref['parametros']['cantidad'], prueba_entornos.SEMILLA)
    lector = inf['lector']
    rl = ref['lector']
    salida = {
        'epsilon_ok': inf['entorno']['epsilon_potencia'] == 52 and inf['entorno']['struct_d_bytes'] == 8,
        'lector': comparar_lista(
            'lector', [p + '|' + a for p, a in zip(lector['propio'], lector['avisos'])],
            [p + '|' + a for p, a in zip(rl['propio'], rl['avisos'])],
            lambda i: {'cadena': cadenas[i], 'entorno': lector['propio'][i], 'referencia': rl['propio'][i]}),
        'lector_coma': comparar_lista(
            'lector_coma', inf['lector_coma']['propio'], ref['lector_coma']['propio'],
            lambda i: {'cadena': cadenas[i].replace('.', ','), 'entorno': inf['lector_coma']['propio'][i],
                       'referencia': ref['lector_coma']['propio'][i]}),
        'float_nativo': comparar_lista(
            'float_nativo', lector['nativo'], rl['nativo'],
            lambda i: {'cadena': cadenas[i], 'entorno': lector['nativo'][i], 'cpython': rl['nativo'][i]}),
    }
    formato = inf['formato']
    rf = ref['formato']
    salida['formato_entradas_iguales'] = formato['entrada'] == rf['entrada'][:len(formato['entrada'])]
    for propia, nativa in [('corta', 'nativo_repr'), ('g17', 'nativo_g17'), ('g15', 'nativo_g15')]:
        salida['formato_' + propia] = comparar_lista(
            propia, formato[propia], rf[propia],
            lambda i, p=propia: {'double': formato['entrada'][i], 'entorno': formato[p][i], 'referencia': rf[p][i]})
        salida['formato_' + nativa] = comparar_lista(
            nativa, formato[nativa], rf[nativa],
            lambda i, n=nativa: {'double': formato['entrada'][i], 'entorno': formato[n][i], 'cpython': rf[n][i]})
    salida['matematicas'] = comparar_matematicas(inf['matematicas'], ref['matematicas'])
    if 'interprete' in ref:
        if 'interprete' in inf:
            salida['interprete'] = comparar_interprete(inf['interprete'], ref['interprete'])
        else:
            # Sin la sección no se comparó el intérprete: no se aprueba.
            salida['error'] = 'el informe no trae la sección del intérprete'
    salida['enteros_iguales'] = inf['enteros'] == ref['enteros']
    salida['excepciones'] = inf['excepciones']
    salida['modulos'] = inf['modulos']
    salida['recursion'] = inf['recursion']
    salida['tiempos_ms'] = inf['tiempos_ms']
    salida['memoria_al_empezar'] = inf.get('memoria_al_empezar')
    if 'rendimiento' in inf:
        rend = inf['rendimiento']
        salida['rendimiento'] = {}
        for clave in ['sor_tridiagonal_200', 'sor_tridiagonal_200_sin_tramos', 'gs_denso_50']:
            salida['rendimiento'][clave] = {
                'barridos': rend[clave]['barridos'],
                'por_tramo': rend[clave]['por_tramo'],
                'ms_total': rend[clave]['ms_total'],
                'ms_por_barrido': rend[clave]['ms_por_barrido'],
                'memoria': resumen_memoria(rend[clave]),
            }
        salida['rendimiento']['numeros_por_unidad'] = rend['numeros_por_unidad']
        # Los informes anteriores a esta medición no la traen.
        salida['rendimiento']['evaluar_expresion'] = rend.get('evaluar_expresion')
    return salida


def paridad_aprobada(c):
    """True si todo lo que tiene que dar igual dio igual, y cada función
    inexacta suelta (sin, cos, tan, exp, log, log10, **) dio a lo sumo 1 ulp
    y el mismo tipo de resultado que CPython. Las expresiones
    compuestas del intérprete quedan como dato (ver comparar_interprete)."""
    if 'error' in c:
        return False
    partes = [c['lector'], c['lector_coma'], c['formato_corta'], c['formato_g17'], c['formato_g15']]
    if any('error' in p or p['distintos'] != 0 for p in partes):
        return False
    sqrt = c['matematicas']['funciones']['sqrt']
    # Funciones sueltas: más de 1 ulp, o un resultado de otro tipo (por
    # ejemplo, error en un lado y número en el otro), hace fallar.
    for nombre, f in c['matematicas']['funciones'].items():
        if f['a_mas_de_1_ulp'] != 0 or f['distinto_tipo'] != 0:
            return False
    if 'interprete' in c:
        i = c['interprete']
        if i['exactos_distintos'] or i['motivo_o_error_distinto'] or i['marca_inexacta_distinta']:
            return False
    return (c['epsilon_ok'] and c['formato_entradas_iguales'] and c['enteros_iguales']
            and c['matematicas']['entradas_iguales'] and sqrt['iguales'] == sqrt['casos'])


def max_ulp_inexactas(c):
    """Máximo de ulp y casos a más de 1 ulp entre las funciones que no son sqrt."""
    maximo = 0
    mas_de_1 = 0
    distinto_tipo = 0
    for clave in CLAVES_MATEMATICAS[1:]:
        f = c['matematicas']['funciones'][clave]
        maximo = max(maximo, f['max_ulp'])
        mas_de_1 += f['a_mas_de_1_ulp']
        distinto_tipo += f['distinto_tipo']
    return maximo, mas_de_1, distinto_tipo


def sin_tiempos(informe):
    """Las secciones de resultados de un informe (sin tiempos ni memoria)."""
    return {clave: informe.get(clave) for clave in SECCIONES_DE_RESULTADOS}


def comparar_archivo(datos, ref):
    """Compara todos los informes de una combinación (archivo informe-*.json)."""
    salida = {
        'combinacion': f"{datos['navegador']} {datos['entorno']} {datos['modo']} {datos['prueba']}",
        'navegador': datos['navegador'], 'version_navegador': datos['version_navegador'],
        'entorno': datos['entorno'], 'modo': datos['modo'], 'prueba': datos['prueba'],
        'final': datos['final'], 'caida': datos['caida'], 'ms_total': datos['ms_total'],
        'resumen_js': datos['resumen_js'], 'errores': datos['errores'],
        'pedidos_externos_bloqueados': datos['pedidos_externos_bloqueados'],
        'avance_limite_ultimo': datos['avance_limite'][-1] if datos['avance_limite'] else None,
        'avance_limite_pasos': len(datos['avance_limite']),
        'pedidos': [],
    }
    for informe in datos['informes']:
        if 'fallo' in informe:
            salida['pedidos'].append({'fallo': informe['fallo'], 'detalle': informe.get('detalle')})
        elif informe.get('tipo') == 'casos':
            c = comparar_casos(informe, ref)
            c['tipo'] = 'casos'
            salida['pedidos'].append(c)
        elif informe.get('tipo') == 'paridad':
            c = comparar_lote(informe, ref)
            c['tipo'] = 'paridad'
            salida['pedidos'].append(c)
        elif informe.get('tipo') == 'limite':
            salida['pedidos'].append({'limite': {k: informe[k] for k in
                                                 ['resultado', 'detalle', 'pasos', 'floats_por_paso', 'ms']}})
        else:
            c = comparar_informe(informe, ref)
            c['tipo'] = informe.get('tipo')
            c['paridad_aprobada'] = paridad_aprobada(c)
            salida['pedidos'].append(c)
    # Dos pedidos completos seguidos: los resultados tienen que ser idénticos.
    completos = [i for i in datos['informes'] if i.get('tipo') == 'completa']
    if len(completos) >= 2:
        salida['segundo_pedido_identico'] = sin_tiempos(completos[0]) == sin_tiempos(completos[1])
    return salida


# ---------------------------------------------------------------------------
# Resumen en Markdown
# ---------------------------------------------------------------------------

def texto_ms(valor, decimales=1):
    """Milisegundos con 'decimales' decimales, o '—' si no hay dato."""
    if valor is None:
        return '—'
    return f'{valor:.{decimales}f}'


def texto_bytes(valor):
    """Bytes en MB con un decimal, o '—'."""
    if valor is None:
        return '—'
    return f'{valor / 1e6:.1f} MB'


def texto_interprete(p):
    """Celda del intérprete en la tabla de paridad."""
    if 'interprete' not in p:
        return '—'
    i = p['interprete']
    return (f"{i['exactos_distintos']} / {i['motivo_o_error_distinto']} / {i['inexactos_a_mas_de_1_ulp']} "
            f"(de {i['casos']}; máx. {i['max_ulp']} ulp)")


def markdown_casos(resumen):
    """Tabla de los casos del motor, si se corrieron."""
    filas = []
    for comb in resumen['combinaciones']:
        for p in comb['pedidos']:
            if p.get('tipo') == 'casos':
                if 'error' in p:
                    filas.append(f"| {comb['combinacion']} | — | — | — | — | {p['error']} |")
                else:
                    # Las series inexactas: cuántas y la mayor
                    # diferencia medida, en u·M (tolerancia: ejecutor.py).
                    columnas = f"{p.get('inexactos_columnas', 0)} (máx. {p.get('columnas_max_u', 0.0):.3g} u·M)"
                    filas.append(f"| {comb['combinacion']} | {p['casos']} | {p['iguales']} | {p['inexactos_a_1_ulp']} "
                                 f"| {columnas} | {p['distintos']} |")
    if not filas:
        return []
    lineas = ['## Casos del motor contra CPython (tiene que dar 0 distintos)\n',
              '| Combinación | Casos | Iguales | Inexactos a 1 ulp | Series inexactas con tolerancia | Distintos |',
              '|---|---|---|---|---|---|']
    lineas.extend(filas)
    lineas.append('')
    return lineas


def markdown_lotes(resumen):
    """Tabla de la paridad por lotes (lectura y formato), si hay lotes."""
    lineas = []
    filas = []
    for comb in resumen['combinaciones']:
        lotes = [p for p in comb['pedidos'] if p.get('tipo') == 'paridad']
        if not lotes:
            continue
        casos = 0
        distintos = 0
        errores = 0
        aprobados = 0
        ms_lote = []
        for p in lotes:
            if 'error' in p:
                errores += 1
                continue
            casos += p['cantidad']
            for parte in ['lector', 'lector_coma', 'formato_corta', 'formato_g17', 'formato_g15']:
                if 'error' in p[parte]:
                    errores += 1
                else:
                    distintos += p[parte]['distintos']
            aprobados += 1 if p['paridad_aprobada'] else 0
            ms_lote.append(p['tiempos_ms']['lector'] + p['tiempos_ms']['formato'])
        fallos = sum(1 for p in comb['pedidos'] if 'fallo' in p)
        filas.append(f"| {comb['combinacion']} | {len(lotes)} | {casos} | {distintos} | {errores + fallos} "
                     f"| {aprobados} de {len(lotes)} | {texto_ms(min(ms_lote) if ms_lote else None, 0)} "
                     f"– {texto_ms(max(ms_lote) if ms_lote else None, 0)} |")
    if not filas:
        return lineas
    ref_lotes = resumen['referencia'].get('lotes_paridad', {})
    lineas.append('## Paridad por lotes: lectura y formato (tiene que dar 0 diferencias)\n')
    lineas.append(f"En la referencia, {len(ref_lotes)} lotes: "
                  f"{sum(l['cadenas'] for l in ref_lotes.values())} cadenas, "
                  f"{sum(l['aceptadas_distintas_de_float'] for l in ref_lotes.values())} aceptadas con bits distintos de float() "
                  f"y {sum(l['formato_distinto_de_cpython'] for l in ref_lotes.values())} cadenas propias distintas de repr/%g.\n")
    lineas.append('| Combinación | Lotes | Cadenas y doubles | Diferencias (lector, coma, corta, 17, 15) | Errores | Lotes aprobados | ms por lote (mín – máx) |')
    lineas.append('|---|---|---|---|---|---|---|')
    lineas.extend(filas)
    lineas.append('')
    return lineas


def markdown(resumen):
    """Arma las tablas del resumen."""
    lineas = []
    ref = resumen['referencia']
    plataforma = ref['plataforma'] or {}
    lineas.append('# Prueba de entornos: resumen\n')
    lineas.append(f"Referencia: CPython {plataforma.get('python')} en {plataforma.get('sistema')} "
                  f"({plataforma.get('maquina')}, libc {plataforma.get('libc')}); "
                  f"extensiones de la CPU: {plataforma.get('extensiones_cpu')}. "
                  + ('Vale para las funciones de math.' if plataforma.get('vale_para_matematicas')
                     else '**No vale para las funciones de math (no es Linux): las columnas de ulp son provisionales.**'))
    lineas.append('')
    lineas.append(f"En la referencia, el lector propio aceptó {ref['aceptadas']} de {ref['cadenas_lector']} cadenas "
                  f"y {ref['cantidad_aceptadas_distintas_de_float']} dieron bits distintos de float() de CPython. "
                  'Las cadenas propias contra repr, %.17g y %.15g de CPython difieren en: '
                  + ', '.join(f"{k} {v['cantidad']}" for k, v in ref['cadenas_propias_vs_cpython'].items())
                  + f" (de {ref['doubles_formato']} doubles).")
    lineas.append('')
    lineas.append('Rechazadas por el lector propio, por motivo (y cuántas acepta float() de CPython):')
    lineas.append('')
    for motivo, grupo in ref['rechazadas_por_motivo'].items():
        ejemplos = ', '.join(repr(e['cadena']) for e in grupo['ejemplos'][:4])
        lineas.append(f"- {motivo}: {grupo['cantidad']} (float() acepta {grupo['float_acepta']}); ej.: {ejemplos}")
    lineas.append('')
    lineas.extend(markdown_lotes(resumen))
    lineas.extend(markdown_casos(resumen))
    lineas.append('## Paridad con CPython (tiene que dar 0 diferencias)\n')
    lineas.append('| Combinación | Pedido | Lector | Lector coma | Corta | 17 cifras | 15 cifras | sqrt | Intérprete: exactos ≠ / motivo ≠ / compuestas > 1 ulp (dato) | Enteros | ¿Aprobada? |')
    lineas.append('|---|---|---|---|---|---|---|---|---|---|---|')
    for comb in resumen['combinaciones']:
        for n, p in enumerate(comb['pedidos']):
            if 'lector' not in p or p.get('tipo') == 'paridad':
                continue
            sqrt = p['matematicas']['funciones']['sqrt']
            lineas.append(
                f"| {comb['combinacion']} | {n + 1} ({p['tipo']}) | {p['lector'].get('distintos')} de {p['lector'].get('casos')} "
                f"| {p['lector_coma'].get('distintos')} | {p['formato_corta'].get('distintos')} "
                f"| {p['formato_g17'].get('distintos')} | {p['formato_g15'].get('distintos')} "
                f"| {sqrt['casos'] - sqrt['iguales']} de {sqrt['casos']} "
                f"| {texto_interprete(p)} | {'iguales' if p['enteros_iguales'] else 'DISTINTOS'} "
                f"| {'sí' if p['paridad_aprobada'] else '**NO**'} |")
    lineas.append('')
    lineas.append('## Funciones inexactas (dentro de 1 ulp de la referencia) y lo nativo del entorno (informativo)\n')
    lineas.append('| Combinación | máx. ulp (sin sqrt) | casos > 1 ulp | tipo distinto | float() nativo ≠ CPython | repr nativo ≠ CPython | %.17g nativo ≠ | %.15g nativo ≠ |')
    lineas.append('|---|---|---|---|---|---|---|---|')
    for comb in resumen['combinaciones']:
        p = next((p for p in comb['pedidos'] if 'matematicas' in p), None)
        if p is None:
            continue
        maximo, mas_de_1, distinto_tipo = max_ulp_inexactas(p)
        lineas.append(
            f"| {comb['combinacion']} | {maximo} | {mas_de_1} | {distinto_tipo} | {p['float_nativo'].get('distintos')} "
            f"| {p['formato_nativo_repr'].get('distintos')} | {p['formato_nativo_g17'].get('distintos')} "
            f"| {p['formato_nativo_g15'].get('distintos')} |")
    lineas.append('')
    lineas.append('## Tiempos, bloqueo de la página y memoria\n')
    lineas.append('| Combinación | Arranque (ms) | Pedidos (ms) | Bloqueo máx. al arrancar (ms) | Bloqueo máx. en pedidos (ms) '
                  '| SOR N=200 (ms/barrido) | GS 50×50 (ms/barrido) | lectura (µs/número) | texto 17 (µs) | más corta (µs) '
                  '| evaluar expresión analizada (µs) | 2.º pedido idéntico |')
    lineas.append('|---|---|---|---|---|---|---|---|---|---|---|---|')
    for comb in resumen['combinaciones']:
        js = comb['resumen_js'] or {}
        p = next((p for p in comb['pedidos'] if 'rendimiento' in p), None)
        rend = p['rendimiento'] if p else None
        pedidos_ms = ' / '.join(texto_ms(m, 0) for m in js.get('msPedidos', []))
        lineas.append(
            f"| {comb['combinacion']} | {texto_ms(js.get('msArranque'), 0)} | {pedidos_ms} "
            f"| {texto_ms(js.get('bloqueoArranqueMs'), 0)} | {texto_ms(js.get('bloqueoPedidosMs'), 0)} "
            f"| {texto_ms(rend['sor_tridiagonal_200']['ms_por_barrido'], 3) if rend else '—'} "
            f"| {texto_ms(rend['gs_denso_50']['ms_por_barrido'], 3) if rend else '—'} "
            f"| {texto_ms(rend['numeros_por_unidad']['ms_por_lectura'] * 1000, 1) if rend else '—'} "
            f"| {texto_ms(rend['numeros_por_unidad']['ms_por_texto_17'] * 1000, 1) if rend else '—'} "
            f"| {texto_ms(rend['numeros_por_unidad']['ms_por_texto_mas_corto'] * 1000, 1) if rend else '—'} "
            f"| {texto_ms(rend['evaluar_expresion']['ms_por_evaluacion'] * 1000, 1) if rend and rend.get('evaluar_expresion') else '—'} "
            f"| {comb.get('segundo_pedido_identico', '—')} |")
    lineas.append('')
    lineas.append('Memoria de los núcleos (MicroPython: gc.mem_alloc(); Pyodide: tracemalloc en una pasada aparte):\n')
    lineas.append('| Combinación | Memoria al empezar cada pedido | SOR en tramos: al empezar tramo (mín–máx) / al terminar (máx) | SOR sin tramos: al terminar | GS en tramos: al terminar (máx) |')
    lineas.append('|---|---|---|---|---|')
    for comb in resumen['combinaciones']:
        con_rend = [p for p in comb['pedidos'] if 'rendimiento' in p]
        if not con_rend:
            continue
        r = con_rend[0]['rendimiento']
        al_empezar = ' / '.join(texto_bytes(p.get('memoria_al_empezar')) for p in comb['pedidos'] if 'matematicas' in p)
        s = r['sor_tridiagonal_200']['memoria']
        s2 = r['sor_tridiagonal_200_sin_tramos']['memoria']
        g = r['gs_denso_50']['memoria']
        lineas.append(f"| {comb['combinacion']} | {al_empezar} | {texto_bytes(s['inicio_min'])}–{texto_bytes(s['inicio_max'])} / "
                      f"{texto_bytes(s['fin_max'])} | {texto_bytes(s2['fin_max'])} | {texto_bytes(g['fin_max'])} |")
    limites = [c for c in resumen['combinaciones'] if c['prueba'] == 'limite']
    if limites:
        lineas.append('')
        lineas.append('## Límite de memoria\n')
        lineas.append('| Combinación | Final de la página | Resultado del pedido | Pasos | Último aviso en consola | Pedido chico después |')
        lineas.append('|---|---|---|---|---|---|')
        for comb in limites:
            lim = next((p['limite'] for p in comb['pedidos'] if 'limite' in p), None)
            chica = next((p for p in comb['pedidos'] if p.get('tipo') == 'chica'), None)
            ultimo = comb['avance_limite_ultimo']['texto'] if comb['avance_limite_ultimo'] else '—'
            lineas.append(f"| {comb['combinacion']} | {comb['final'][:60]}{' (pestaña caída)' if comb['caida'] else ''} "
                          f"| {lim['resultado'] + ' ' + lim['detalle'] if lim else '—'} | {lim['pasos'] if lim else '—'} "
                          f"| {ultimo} | {('paridad ' + ('sí' if chica['paridad_aprobada'] else 'NO')) if chica else '—'} |")
    lineas.append('')
    lineas.append('## Excepciones y operaciones fuera de dominio (informativo)\n')
    vistos = {}
    for comb in resumen['combinaciones']:
        p = next((p for p in comb['pedidos'] if 'excepciones' in p), None)
        if p is not None and comb['entorno'] not in vistos:
            vistos[comb['entorno']] = p['excepciones']
    columnas = ['cpython'] + list(vistos.keys())
    vistos['cpython'] = resumen['referencia_excepciones']
    lineas.append('| Operación | ' + ' | '.join(columnas) + ' |')
    lineas.append('|---|' + '---|' * len(columnas))
    for i, (nombre, _) in enumerate(vistos['cpython']):
        lineas.append(f'| `{nombre}` | ' + ' | '.join(
            vistos[c][i][1] if i < len(vistos[c]) else '—' for c in columnas) + ' |')
    lineas.append('')
    lineas.append('## Errores, consola y pedidos externos\n')
    for comb in resumen['combinaciones']:
        lineas.append(f"- {comb['combinacion']}: final {comb['final'][:80]!r}; errores {comb['errores'] + (comb['resumen_js'] or {}).get('errores', [])}; "
                      f"pedidos externos bloqueados {comb['pedidos_externos_bloqueados']}")
    return '\n'.join(lineas) + '\n'


def principal(argumentos):
    """Compara todos los informes de la carpeta y escribe los resúmenes."""
    if len(argumentos) != 4:
        raise SystemExit('uso: comparar_entornos.py <referencia.json> <carpeta_informes> <salida.json> <salida.md>')
    ref = leer_json(argumentos[0])
    combinaciones = []
    for nombre in sorted(os.listdir(argumentos[1])):
        if nombre.startswith('informe-') and nombre.endswith('.json'):
            combinaciones.append(comparar_archivo(leer_json(os.path.join(argumentos[1], nombre)), ref))
    resumen = {'referencia': revisar_referencia(ref), 'referencia_excepciones': ref['excepciones'],
               'referencia_modulos': ref['modulos'], 'referencia_recursion': ref['recursion'],
               'combinaciones': combinaciones}
    with open(argumentos[2], 'w', encoding='utf-8', newline='\n') as archivo:
        json.dump(resumen, archivo, ensure_ascii=False, indent=1)
    texto = markdown(resumen)
    with open(argumentos[3], 'w', encoding='utf-8', newline='\n') as archivo:
        archivo.write(texto)
    print(texto)
    # Código de salida para la CI: 1 si algo no pasó.
    problemas = problemas_del_resumen(resumen)
    for problema in problemas:
        print('PROBLEMA:', problema)
    return 1 if problemas else 0


def problemas_de_la_referencia(ref):
    """Lo que hace fallar en la propia referencia de CPython: cadenas
    que el lector propio acepta con otros bits que float(), y cadenas propias
    distintas de repr y %g, en la corrida principal y en cada lote."""
    problemas = []
    if ref is None:
        return problemas
    if ref['cantidad_aceptadas_distintas_de_float']:
        problemas.append(f"referencia: {ref['cantidad_aceptadas_distintas_de_float']} cadenas aceptadas "
                         'con otros bits que float()')
    for propia, conteo in ref['cadenas_propias_vs_cpython'].items():
        if conteo['cantidad']:
            problemas.append(f"referencia: {conteo['cantidad']} cadenas '{propia}' distintas de CPython")
    for semilla, lote in ref['lotes_paridad'].items():
        if lote['aceptadas_distintas_de_float']:
            problemas.append(f"referencia, lote {semilla}: {lote['aceptadas_distintas_de_float']} cadenas "
                             'aceptadas con otros bits que float()')
        if lote['formato_distinto_de_cpython']:
            problemas.append(f"referencia, lote {semilla}: {lote['formato_distinto_de_cpython']} cadenas "
                             'propias distintas de CPython')
    return problemas


def problemas_del_resumen(resumen):
    """Lista de lo que hace fallar la corrida:
      - en la referencia: el lector propio o las cadenas propias distintos
        de CPython (problemas_de_la_referencia);
      - carpeta sin informes;
      - combinaciones que no terminaron con "Prueba terminada." (la página
        marca data-listo también cuando el worker falla), sin las mediciones
        de la página, con errores de la página o de Playwright, o sin ningún
        pedido corrido;
      - menos o más informes que pedidos, lotes que faltan o se repiten
        respecto de la referencia, y un pedido de casos que no sea uno solo;
      - pedidos externos, pedidos con fallo o con error, paridad no aprobada
        (incluida una función suelta a más de 1 ulp) y casos distintos o que
        faltan.
    La prueba del límite de memoria y los tiempos no hacen fallar: se miden
    (la prueba del límite puede terminar con el worker caído a propósito)."""
    problemas = problemas_de_la_referencia(resumen.get('referencia'))
    # Sin informes no hay nada aprobado (por ejemplo, si la página no llegó a
    # escribir ninguno).
    if not resumen['combinaciones']:
        problemas.append('no hay informes en la carpeta')
    for comb in resumen['combinaciones']:
        nombre = comb['combinacion']
        if comb['errores']:
            problemas.append(f'{nombre}: errores de la página')
        if comb['prueba'] != 'limite':
            if comb['caida'] or not comb['final'].startswith('listo'):
                problemas.append(f"{nombre}: no terminó ({comb['final']})")
            resumen_js = comb['resumen_js']
            if resumen_js is None:
                problemas.append(f'{nombre}: la página no dejó sus mediciones')
            else:
                if resumen_js.get('errores'):
                    problemas.append(f"{nombre}: errores de la página ({resumen_js['errores'][0][:200]})")
                esperados = resumen_js.get('pedidosEsperados')
                if esperados is not None and esperados != len(comb['pedidos']):
                    problemas.append(f"{nombre}: {len(comb['pedidos'])} informes para {esperados} pedidos")
            if not comb['pedidos']:
                problemas.append(f'{nombre}: no corrió ningún pedido')
            if comb['prueba'] == 'paridad':
                # Cada lote de la referencia, una sola vez.
                corridos = [str(p.get('semilla')) for p in comb['pedidos'] if p.get('tipo') == 'paridad']
                referencia = sorted((resumen.get('referencia') or {}).get('lotes_paridad', {}).keys())
                if sorted(corridos) != referencia:
                    problemas.append(f'{nombre}: los lotes corridos ({len(corridos)}) no son los de la '
                                     f'referencia ({len(referencia)})')
            if comb['prueba'] == 'casos':
                if [p.get('tipo') for p in comb['pedidos']] != ['casos']:
                    problemas.append(f'{nombre}: la prueba de casos tiene que tener un solo pedido de casos')
        if comb['pedidos_externos_bloqueados']:
            problemas.append(f'{nombre}: intentó pedidos fuera del servidor local')
        for n, p in enumerate(comb['pedidos']):
            if 'fallo' in p:
                problemas.append(f"{nombre}: el pedido {n + 1} falló ({p['fallo']})")
            elif 'limite' in p:
                continue
            elif 'error' in p:
                problemas.append(f"{nombre}: el pedido {n + 1}: {p['error']}")
            elif 'paridad_aprobada' in p and not p['paridad_aprobada']:
                problemas.append(f'{nombre}: el pedido {n + 1} no aprobó la paridad')
            elif p.get('tipo') == 'casos' and 'aprobada' not in p:
                problemas.append(f'{nombre}: el pedido {n + 1} de casos no trae su resultado')
            elif p.get('tipo') == 'casos' and not p['aprobada']:
                problemas.append(f"{nombre}: {p['distintos']} casos distintos de CPython")
        if comb.get('segundo_pedido_identico') is False:
            problemas.append(f'{nombre}: el segundo pedido no dio lo mismo que el primero')
    return problemas


if __name__ == '__main__':
    sys.exit(principal(sys.argv[1:]))
