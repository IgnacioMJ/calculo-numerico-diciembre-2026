# test_sin_recursion.py — Ninguna función recursiva en el motor.
#
# Qué verifica: arma el grafo de llamadas de py/motor/ y py/ui/ con el
# módulo ast y busca ciclos (una función que se llama a sí misma, o dos que
# se llaman entre sí, también entre módulos). La profundidad de la pila de
# llamadas es distinta en cada entorno, así que el motor usa pilas
# explícitas.
#
# Qué llamadas ve:
#   - f(...) a una función del mismo módulo (o traída con from . import f);
#   - modulo.f(...) a un módulo del propio motor importado con import o
#     from . import modulo;
#   - self.f(...) a un método de la misma clase.
# Las demás (métodos de otros objetos, funciones pasadas como argumento)
# no se pueden resolver con ast: esos casos se revisan a mano.

import ast
import os

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETAS = [('motor', os.path.join(RAIZ, 'py', 'motor')), ('ui', os.path.join(RAIZ, 'py', 'ui'))]


def _modulos():
    """(paquete.modulo, ruta) de cada archivo .py de py/motor y py/ui."""
    modulos = []
    for paquete, carpeta in CARPETAS:
        for nombre in sorted(os.listdir(carpeta)):
            if nombre.endswith('.py'):
                modulos.append((paquete + '.' + nombre[:-3], os.path.join(carpeta, nombre)))
    return modulos


def _importados(arbol, modulo):
    """Nombres locales → módulo o función del motor que traen los imports
    del módulo: {'datos': 'motor.datos', 'f': 'motor.numeros.f'}."""
    paquete = modulo.split('.')[0]
    nombres = {}
    for nodo in arbol.body:
        if isinstance(nodo, ast.ImportFrom):
            # from . import x / from .m import x / from motor import x / from motor.m import x
            if nodo.level == 1:
                base = paquete + ('.' + nodo.module if nodo.module else '')
            elif nodo.module is not None and nodo.module.split('.')[0] in ('motor', 'ui'):
                base = nodo.module
            else:
                continue
            for alias in nodo.names:
                nombres[alias.asname or alias.name] = base + '.' + alias.name
        elif isinstance(nodo, ast.Import):
            for alias in nodo.names:
                if alias.name.split('.')[0] in ('motor', 'ui'):
                    nombres[alias.asname or alias.name] = alias.name
    return nombres


def _grafo():
    """Aristas llamador → llamado, con nombres calificados
    (motor.datos.leer_tabla, motor.datos.Columna.agregar)."""
    aristas = {}
    for modulo, ruta in _modulos():
        with open(ruta, encoding='utf-8') as archivo:
            arbol = ast.parse(archivo.read())
        importados = _importados(arbol, modulo)
        # Funciones de primer nivel y métodos de cada clase.
        definiciones = []
        for nodo in arbol.body:
            if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
                definiciones.append((modulo + '.' + nodo.name, None, nodo))
            elif isinstance(nodo, ast.ClassDef):
                for metodo in nodo.body:
                    if isinstance(metodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        definiciones.append((modulo + '.' + nodo.name + '.' + metodo.name, nodo.name, metodo))
        propias = {d[0].split('.')[-1] for d in definiciones if d[1] is None}
        for nombre, clase, funcion in definiciones:
            llamados = set()
            for hijo in ast.walk(funcion):
                if not isinstance(hijo, ast.Call):
                    continue
                f = hijo.func
                if isinstance(f, ast.Name):
                    if f.id in propias:
                        llamados.add(modulo + '.' + f.id)
                    elif f.id in importados:
                        llamados.add(importados[f.id])
                elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
                    if f.value.id == 'self' and clase is not None:
                        llamados.add(modulo + '.' + clase + '.' + f.attr)
                    elif f.value.id in importados:
                        llamados.add(importados[f.value.id] + '.' + f.attr)
            aristas[nombre] = llamados
    return aristas


def _ciclos(aristas):
    """Los ciclos del grafo (cada uno como lista de nombres), con un
    recorrido en profundidad con pila explícita."""
    estado = {}  # nombre → 1 en el camino actual, 2 terminado
    ciclos = []
    for inicio in sorted(aristas):
        if estado.get(inicio) == 2:
            continue
        camino = [inicio]
        estado[inicio] = 1
        pendientes = [sorted(aristas.get(inicio, ()))]
        while len(pendientes) > 0:
            if len(pendientes[-1]) == 0:
                estado[camino.pop()] = 2
                pendientes.pop()
                continue
            siguiente = pendientes[-1].pop()
            if estado.get(siguiente) == 1:
                ciclos.append(camino[camino.index(siguiente):] + [siguiente])
            elif estado.get(siguiente) is None and siguiente in aristas:
                estado[siguiente] = 1
                camino.append(siguiente)
                pendientes.append(sorted(aristas[siguiente]))
    return ciclos


def test_el_grafo_ve_las_llamadas():
    """El grafo resuelve las tres formas de llamada (si no, la prueba de
    abajo aprobaría sin mirar nada)."""
    aristas = _grafo()
    # f(...) del mismo módulo.
    assert 'motor.datos.celdas_vacias' in aristas['motor.datos.leer_tabla']
    # modulo.f(...) de otro módulo del motor.
    assert 'motor.numeros.leer_numero' in aristas['motor.datos.leer_tabla']
    # self.f(...) en un método.
    assert 'motor.datos.Pcg32.siguiente_32' in aristas['motor.datos.Pcg32.entero_53']
    # from . import x de otro módulo.
    assert 'motor.racionales.a_double' in aristas['motor.datos.Pcg32.uniforme']


def test_ciclos_detectados_en_un_ejemplo():
    """El detector encuentra la recursión directa y la mutua."""
    assert _ciclos({'a': {'a'}}) == [['a', 'a']]
    assert len(_ciclos({'a': {'b'}, 'b': {'c'}, 'c': {'a'}})) == 1
    assert _ciclos({'a': {'b'}, 'b': set()}) == []


def test_ninguna_funcion_recursiva_en_el_motor():
    ciclos = _ciclos(_grafo())
    if ciclos:
        pytest.fail('funciones recursivas (5.1): ' + '; '.join(' → '.join(c) for c in ciclos))
