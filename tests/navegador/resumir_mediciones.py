# resumir_mediciones.py — Resume las mediciones del worker propio.
#
# Qué hace: lee los mediciones-*.json que deja correr_entornos.mjs con
# --prueba mediciones y arma una tabla en Markdown por navegador: arranque,
# ida y vuelta, costo de ceder por paso en cada modo, latidos mientras
# calcula, aviso de silencio, cancelación cooperativa y forzada, reinicio,
# memoria insuficiente, error interno y sello de otra versión. Además
# controla lo que tiene que dar siempre igual (que cada respuesta sea la
# esperada) y termina con código 1 si algo no cumple, para la CI.
# Es una herramienta de prueba: corre en CPython y hace cuentas con floats
# para resumir tiempos (no es el motor).
#
# Uso: python -I -X utf8 tests/navegador/resumir_mediciones.py <carpeta_mediciones> [salida.md]

import json
import os
import sys


def mediana(valores):
    """Mediana de una lista de números (None si está vacía)."""
    if not valores:
        return None
    ordenados = sorted(valores)
    medio = len(ordenados) // 2
    if len(ordenados) % 2 == 1:
        return ordenados[medio]
    return (ordenados[medio - 1] + ordenados[medio]) / 2


def ms(valor, cifras=0):
    """Milisegundos para la tabla, con coma decimal."""
    if valor is None:
        return '—'
    return ('%.' + str(cifras) + 'f') % valor


def coma(texto):
    return texto.replace('.', ',')


def costo_de_ceder(m):
    """µs por paso de cada modo, contra 'sin', con la mediana de las vueltas.
    En 'cada_paso' (que cede de verdad en cada paso) se descuenta el trabajo
    del paso medido en 'sin'."""
    por_modo = {}
    for fila in m['ceder']:
        por_modo.setdefault(fila['modo'], []).append((float(fila['ms']), int(fila['pasos']), int(fila['cesiones'])))
    sin = mediana([ms_ / pasos for ms_, pasos, _ in por_modo['sin']])
    salida = {'sin': sin * 1000.0}
    for modo, filas in por_modo.items():
        if modo == 'sin':
            continue
        salida[modo] = mediana([(ms_ / pasos - sin) * 1000.0 for ms_, pasos, _ in filas])
    return salida


def primeras(cancelaciones):
    """Cuántas cancelaciones vio el worker en la primera cesión después de
    llegar: el tiempo desde la última señal (fase) más la espera hasta
    "cancelado" no llega a 1,5 intervalos (150 ms). Si la vio en la segunda,
    ronda los 200 ms."""
    con_fase = [c for c in cancelaciones if 'fase' in c]
    if not con_fase:
        return '—'
    vistas = [c for c in con_fase if c['ms'] + c['fase'] < 150]
    return str(len(vistas)) + ' de ' + str(len(con_fase))


def controles(nombre, m):
    """Lo que tiene que cumplirse siempre. Devuelve la lista de problemas."""
    problemas = []

    def exigir(condicion, texto):
        if not condicion:
            problemas.append(nombre + ': ' + texto)

    exigir(all(a['arranco'] for a in m['arranques']), 'algún arranque falló')
    exigir(all(e['bien'] for e in m['ecos']), 'alguna ida y vuelta dio otro valor')
    exigir(all(f['tipo'] == 'resultado' for f in m['ceder']), 'alguna medición de ceder no terminó')
    controles_iguales = {f['control'] for f in m['ceder'] if f['modo'] != 'cada_paso'}
    exigir(len(controles_iguales) == 1, 'el resultado de control de ceder cambia según el modo')
    for modo in ('ceder', 'enviar'):
        latidos = m['latidos'][modo]
        exigir(latidos['tipo'] == 'resultado' and latidos['senales'] >= 20 and latidos['mayorHuecoMs'] < 500,
               'latidos con ' + modo + ': ' + json.dumps(latidos))
    exigir(m['silencio']['avisoMs'] is not None and m['silencio']['senales'] == 0, 'no avisó el silencio')
    exigir(all(c['tipo'] == 'cancelado' and not c['deLaPagina'] and c['ms'] < 500 for c in m['cancelacion']),
           'la cancelación cooperativa no anduvo')
    exigir(m['ecoDespuesDeCancelar']['bien'], 'después de cancelar no anduvo')
    exigir(m['forzada']['tipo'] == 'cancelado' and m['forzada']['forzado'] and m['forzada']['eco']['bien'],
           'la cancelación forzada no anduvo')
    exigir(all(r['arranco'] for r in m['reinicios'] + m['reiniciosDespuesDeMemoria']), 'algún reinicio falló')
    exigir(m['memoria']['codigo'] == 'memoria insuficiente' and m['memoria']['descartar'] and m['memoria']['eco']['bien'],
           'memoria insuficiente: ' + json.dumps(m['memoria'], ensure_ascii=False))
    exigir(m['errorInterno']['codigo'] == 'error interno' and m['errorInterno']['detalleConExcepcion']
           and not m['errorInterno']['descartar'] and m['errorInterno']['eco']['bien'], 'error interno')
    # La caída de Pyodide se avisa antes del silencio (5 s), como error
    # interno de la página, y el worker nuevo anda.
    caida = m.get('caida')
    exigir(caida is not None and caida['deLaPagina'] and caida['codigo'] == 'error interno'
           and 'dejó de funcionar' in caida['mensaje'] and caida['descartar'] and not caida['silencio']
           and caida['ms'] < 5000 and caida['arranco'] and caida['eco']['bien'],
           'caída de Pyodide: ' + json.dumps(caida, ensure_ascii=False))
    exigir(m['ecoFinal']['bien'], 'la ida y vuelta final no anduvo')
    exigir(not m['selloDistinto']['arranco'] and m['selloDistinto']['falla'] is not None, 'sello de otra versión')
    exigir(m['fueraDelContrato'] == 0, 'mensajes fuera del contrato')
    lento = m.get('arranqueLento')
    exigir(lento is not None and lento['avisoMs'] is not None and lento['avisoMs'] < 1600
           and 'falla' not in lento['estados'], 'arranque trabado sin aviso: ' + json.dumps(lento))
    return problemas


def resumir(carpeta):
    """Lee las mediciones y devuelve (líneas de Markdown, problemas)."""
    lineas = ['# Mediciones del worker propio', '']
    problemas = []
    for nombre in sorted(os.listdir(carpeta)):
        if not (nombre.startswith('mediciones-') and nombre.endswith('.json')):
            continue
        with open(os.path.join(carpeta, nombre), encoding='utf-8') as archivo:
            datos = json.load(archivo)
        titulo = nombre[len('mediciones-'):-len('.json')]
        lineas.append('## ' + titulo + ' (' + datos['version_navegador'] + ', caché ' + datos.get('cache', 'no')
                      + ', CSP ' + datos.get('csp', 'ninguna') + ')')
        lineas.append('')
        m = datos['mediciones']
        if datos['final'] != 'listo' or m is None:
            problemas.append(titulo + ': la página no terminó (' + datos['final'] + ')')
            lineas.append('No terminó: ' + datos['final'])
            lineas.append('')
            continue
        problemas.extend(controles(titulo, m))
        costo = costo_de_ceder(m)
        cancelaciones = [c['ms'] for c in m['cancelacion']]
        filas = [
            ('Arranque (3 veces)', ' / '.join(ms(a['ms']) for a in m['arranques']) + ' ms'),
            ('Ida y vuelta (mediana de 20)', coma(ms(mediana([e['ms'] for e in m['ecos']]), 1)) + ' ms'),
            ('Paso de 10 unidades, sin ceder', coma(ms(costo['sin'], 2)) + ' µs'),
            ('Costo por paso: leer el reloj de JS en cada paso', coma(ms(costo.get('reloj_js'), 2)) + ' µs'),
            ('Costo por paso: leer perf_counter en cada paso', coma(ms(costo.get('reloj_python'), 2)) + ' µs'),
            ('Costo por paso: toca() (lectura adaptativa)', coma(ms(costo.get('toca'), 2)) + ' µs'),
            ('Costo por paso: await ceder() (una corrutina por paso)', coma(ms(costo.get('await_ceder'), 2)) + ' µs'),
            ('Costo de ceder de verdad (vuelta a JS)', coma(ms(costo.get('cada_paso'), 1)) + ' µs'),
            ('Latidos en 3 s cediendo (mayor hueco)', str(m['latidos']['ceder']['senales']) + ' ('
             + ms(m['latidos']['ceder']['mayorHuecoMs']) + ' ms)'),
            ('Latidos en 3 s sin ceder, solo postMessage (mayor hueco)', str(m['latidos']['enviar']['senales']) + ' ('
             + ms(m['latidos']['enviar']['mayorHuecoMs']) + ' ms)'),
            ('Aviso de silencio (silencioMs = 1000)', ms(m['silencio']['avisoMs']) + ' ms'),
            ('Cancelación cooperativa (mediana / máximo de ' + str(len(cancelaciones)) + ')',
             ms(mediana(cancelaciones)) + ' / ' + ms(max(cancelaciones)) + ' ms'),
            ('Cancelaciones vistas en la primera cesión que sigue', primeras(m['cancelacion'])),
            ('Cancelación forzada: hasta "cancelado" / reinicio', ms(m['forzada']['msHastaCancelado']) + ' / '
             + ms(m['forzada']['msReinicio']) + ' ms'),
            ('Reinicio a pedido (3 veces)', ' / '.join(ms(r['ms']) for r in m['reinicios']) + ' ms'),
            ('Memoria insuficiente: hasta la respuesta / reinicio', ms(m['memoria']['ms']) + ' / '
             + ms(m['memoria']['msReinicio']) + ' ms'),
            ('Reinicio después de la memoria (3 veces)', ' / '.join(ms(r['ms']) for r in m['reiniciosDespuesDeMemoria'])
             + ' ms'),
            ('Error interno: el worker sigue', 'sí' if m['errorInterno']['eco']['bien'] else 'no'),
            ('Sello de otra versión: falla sin reintentar', 'sí' if not m['selloDistinto']['arranco'] else 'no'),
            ('Arranque trabado: aviso (arranqueLentoMs = 1000)',
             ms((m.get('arranqueLento') or {}).get('avisoMs')) + ' ms'),
        ]
        lineas.append('| Medición | Valor |')
        lineas.append('|---|---|')
        for clave, valor in filas:
            lineas.append('| ' + clave + ' | ' + valor + ' |')
        lineas.append('')
    if problemas:
        lineas.append('## Problemas')
        lineas.append('')
        lineas.extend('- ' + p for p in problemas)
    return lineas, problemas


def principal(argumentos):
    if len(argumentos) not in (1, 2):
        print('uso: resumir_mediciones.py <carpeta_mediciones> [salida.md]')
        return 2
    lineas, problemas = resumir(argumentos[0])
    texto = '\n'.join(lineas) + '\n'
    if len(argumentos) == 2:
        with open(argumentos[1], 'w', encoding='utf-8', newline='\n') as archivo:
            archivo.write(texto)
    print(texto)
    return 1 if problemas else 0


if __name__ == '__main__':
    sys.exit(principal(sys.argv[1:]))
