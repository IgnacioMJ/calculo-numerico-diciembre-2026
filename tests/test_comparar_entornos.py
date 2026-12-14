# test_comparar_entornos.py — Lo que hace fallar la comparación entre
# entornos.
#
# Qué verifica, con resúmenes armados a mano (sin correr el navegador):
#   - que una función inexacta suelta a más de 1 ulp, o con un resultado de
#     otro tipo que CPython, desapruebe la paridad;
#   - que un caso de la referencia que el entorno no corrió cuente como
#     distinto;
#   - que una carpeta sin informes sea un problema (y no salga con 0);
#   - que una combinación cuyo worker no arrancó o se cayó, sin pedidos, con
#     menos informes que pedidos o con lotes distintos de los de la
#     referencia sea un problema, aunque la página haya marcado data-listo;
#   - que el lector propio distinto de float(), o las cadenas propias
#     distintas de repr y %g, en la referencia, sean un problema;
#   - que una lista vacía o un informe sin la sección del intérprete no
#     aprueben.

import copy

import comparar_entornos


def funcion(casos, iguales, a_1_ulp=0, a_mas_de_1_ulp=0, distinto_tipo=0):
    """Conteo de una función como lo arma comparar_matematicas."""
    return {'casos': casos, 'iguales': iguales, 'a_1_ulp': a_1_ulp, 'a_mas_de_1_ulp': a_mas_de_1_ulp,
            'distinto_tipo': distinto_tipo, 'max_ulp': 0, 'ejemplos': []}


def comparacion_aprobada():
    """Comparación de un pedido completo en la que todo dio bien."""
    sin_diferencias = {'distintos': 0}
    return {
        'lector': dict(sin_diferencias), 'lector_coma': dict(sin_diferencias),
        'formato_corta': dict(sin_diferencias), 'formato_g17': dict(sin_diferencias),
        'formato_g15': dict(sin_diferencias),
        'matematicas': {'entradas_iguales': True, 'funciones': {
            'sqrt': funcion(10, 10),
            'sin': funcion(10, 9, a_1_ulp=1),
        }},
        'epsilon_ok': True, 'formato_entradas_iguales': True, 'enteros_iguales': True,
    }


def test_paridad_aprobada_con_1_ulp():
    """Una función suelta a 1 ulp sigue aprobada."""
    assert comparar_entornos.paridad_aprobada(comparacion_aprobada()) is True


def test_funcion_a_mas_de_1_ulp_desaprueba():
    """Una función suelta a 2 ulp o más desaprueba la paridad."""
    c = copy.deepcopy(comparacion_aprobada())
    c['matematicas']['funciones']['sin'] = funcion(10, 9, a_mas_de_1_ulp=1)
    assert comparar_entornos.paridad_aprobada(c) is False


def test_funcion_con_otro_tipo_desaprueba():
    """Error en un entorno y número en el otro desaprueba la paridad."""
    c = copy.deepcopy(comparacion_aprobada())
    c['matematicas']['funciones']['sin'] = funcion(10, 9, distinto_tipo=1)
    assert comparar_entornos.paridad_aprobada(c) is False


def test_caso_que_falta_cuenta_como_distinto():
    """Si el entorno corrió menos casos que la referencia, no se aprueba."""
    salida = {'valor': '0x1.8p+1'}
    referencia = {'casos': {'archivos': {'fase0.json': {'casos': [
        {'nombre': 'corrido', 'salida': salida},
        {'nombre': 'no corrido', 'salida': salida},
    ]}}}}
    informe = {'archivos': {'fase0.json': {'casos': [{'nombre': 'corrido', 'salida': salida}]}}}
    resultado = comparar_entornos.comparar_casos(informe, referencia)
    assert resultado['iguales'] == 1
    assert resultado['distintos'] == 1
    assert resultado['aprobada'] is False


def test_carpeta_sin_informes_es_un_problema():
    """Sin ningún informe, la comparación no puede salir aprobada."""
    assert comparar_entornos.problemas_del_resumen({'combinaciones': []}) == ['no hay informes en la carpeta']


def referencia_limpia(lotes=('5000', '5001')):
    """Resumen de revisar_referencia sin diferencias, con los lotes dados."""
    return {
        'cantidad_aceptadas_distintas_de_float': 0,
        'cadenas_propias_vs_cpython': {p: {'cantidad': 0, 'ejemplos': []} for p in ('corta', 'g17', 'g15')},
        'lotes_paridad': {s: {'aceptadas_distintas_de_float': 0, 'formato_distinto_de_cpython': 0} for s in lotes},
    }


def combinacion(prueba='paridad', final='listo', pedidos=None, errores_js=None, esperados=None):
    """Una combinación como la arma comparar_archivo, con todo bien salvo lo pedido."""
    if pedidos is None:
        pedidos = [{'tipo': 'paridad', 'semilla': 5000, 'paridad_aprobada': True},
                   {'tipo': 'paridad', 'semilla': 5001, 'paridad_aprobada': True}]
    return {
        'combinacion': f'chromium py worker {prueba}', 'prueba': prueba, 'final': final, 'caida': False,
        'errores': [], 'pedidos_externos_bloqueados': [], 'pedidos': pedidos,
        'resumen_js': {'errores': errores_js or [],
                       'pedidosEsperados': len(pedidos) if esperados is None else esperados},
    }


def test_corrida_completa_sin_problemas():
    """La combinación de referencia (dos lotes, los dos de la referencia) no da problemas."""
    resumen = {'referencia': referencia_limpia(), 'combinaciones': [combinacion()]}
    assert comparar_entornos.problemas_del_resumen(resumen) == []


def test_worker_que_no_arranco_es_un_problema():
    """La página marcó data-listo, pero el worker no arrancó: sin pedidos y
    con el error en resumen_js (no puede salir con 0)."""
    comb = combinacion(final='fallo de la página: El worker no arrancó.', pedidos=[],
                       errores_js=['no arrancó el worker: TypeError'], esperados=2)
    problemas = comparar_entornos.problemas_del_resumen({'referencia': referencia_limpia(), 'combinaciones': [comb]})
    texto = ' | '.join(problemas)
    assert 'no terminó' in texto
    assert 'errores de la página (no arrancó el worker' in texto
    assert 'no corrió ningún pedido' in texto
    assert '0 informes para 2 pedidos' in texto


def test_worker_caido_a_mitad_es_un_problema():
    """Un lote de dos y un error del worker: faltan informes y lotes."""
    comb = combinacion(pedidos=[{'tipo': 'paridad', 'semilla': 5000, 'paridad_aprobada': True}],
                       errores_js=['error del worker: memoria'], esperados=2)
    problemas = comparar_entornos.problemas_del_resumen({'referencia': referencia_limpia(), 'combinaciones': [comb]})
    texto = ' | '.join(problemas)
    assert 'errores de la página' in texto
    assert '1 informes para 2 pedidos' in texto
    assert 'los lotes corridos (1) no son los de la referencia (2)' in texto


def test_lote_repetido_no_reemplaza_al_que_falta():
    """Dos veces el lote 5000 y nunca el 5001: los lotes no son los de la referencia."""
    lote = {'tipo': 'paridad', 'semilla': 5000, 'paridad_aprobada': True}
    comb = combinacion(pedidos=[lote, dict(lote)])
    problemas = comparar_entornos.problemas_del_resumen({'referencia': referencia_limpia(), 'combinaciones': [comb]})
    assert any('los lotes corridos' in p for p in problemas)


def test_prueba_de_casos_con_un_solo_pedido():
    """La prueba de casos tiene que traer un solo pedido de casos."""
    comb = combinacion(prueba='casos', pedidos=[])
    problemas = comparar_entornos.problemas_del_resumen({'referencia': referencia_limpia(), 'combinaciones': [comb]})
    assert any('un solo pedido de casos' in p for p in problemas)


def test_la_prueba_del_limite_no_hace_fallar_por_terminar_mal():
    """La prueba del límite de memoria se mide: el worker caído no es un problema."""
    comb = combinacion(prueba='limite', final='fallo de la página: El worker falló.',
                       pedidos=[{'limite': {}}], errores_js=['error del worker: memoria'])
    assert comparar_entornos.problemas_del_resumen({'referencia': referencia_limpia(), 'combinaciones': [comb]}) == []


def test_referencia_distinta_de_cpython_es_un_problema():
    """El lector propio con otros bits que float(), o una cadena propia
    distinta de repr o %g, en la corrida principal o en un lote, hace fallar."""
    for cambio in ['principal', 'cadena', 'lote_lector', 'lote_formato']:
        ref = referencia_limpia()
        if cambio == 'principal':
            ref['cantidad_aceptadas_distintas_de_float'] = 1
        elif cambio == 'cadena':
            ref['cadenas_propias_vs_cpython']['g15']['cantidad'] = 1
        elif cambio == 'lote_lector':
            ref['lotes_paridad']['5001']['aceptadas_distintas_de_float'] = 1
        else:
            ref['lotes_paridad']['5000']['formato_distinto_de_cpython'] = 1
        problemas = comparar_entornos.problemas_del_resumen({'referencia': ref, 'combinaciones': [combinacion()]})
        assert len(problemas) == 1 and problemas[0].startswith('referencia'), (cambio, problemas)


def test_lista_vacia_es_un_error():
    """Una lista sin casos no se cuenta como cero diferencias."""
    assert 'error' in comparar_entornos.comparar_lista('lector', [], ['a'], lambda i: i)


def test_informe_sin_interprete_no_aprueba():
    """Una comparación marcada con error (por ejemplo, sin la sección del
    intérprete) no aprueba la paridad."""
    c = copy.deepcopy(comparacion_aprobada())
    c['error'] = 'el informe no trae la sección del intérprete'
    assert comparar_entornos.paridad_aprobada(c) is False
