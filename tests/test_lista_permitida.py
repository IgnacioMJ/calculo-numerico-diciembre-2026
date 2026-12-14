# test_lista_permitida.py — Prueba con ast de la lista permitida del motor.
#
# Qué verifica, en py/motor/ y py/ui/ con sus subcarpetas (salvo
# py/ui/diagnostico.py):
#   - imports: solo módulos de la lista permitida, o del propio paquete si
#     son relativos; "from m import x" se controla como m.x; "import *" no;
#     py/ui además importa módulos del motor con import absoluto (from motor
#     import x, from motor.x import y), y el motor nunca importa py/ui;
#   - py/ui tiene una lista algo más amplia (MODULOS_UI, BUILTINS_UI,
#     METODOS_UI): json para el contrato, asyncio y time.perf_counter para
#     ceder el control y next/StopIteration para recorrer los métodos del
#     motor, que son generadores;
#   - nombres (Name.id) y atributos (Attribute.attr): los de builtins y los
#     de módulos externos tienen que estar en la lista; los que define el
#     propio motor no se controlan;
#   - nombres rechazados en cualquier lugar: sum, fsum, round, getattr,
#     setattr, eval, exec, compile, globals, locals, vars, print, pow y los
#     de doble guion bajo salvo __init__;
#   - ** y **= solo en inexactas.py (entre floats) y en numeros.py,
#     racionales.py y aritmetica_k.py (entre enteros: eso se
#     revisa a mano); las funciones inexactas de math solo en inexactas.py;
#   - strip, lstrip, rstrip, split y rsplit siempre con un argumento que no
#     sea None y sin argumentos por nombre;
#   - fuera de numeros.py: ni repr ni format (como nombres), ni str salvo
#     como segundo argumento de isinstance, ni .format, ni "texto" % …, ni
#     f-strings con campos; fuera de numeros.py y racionales.py, tampoco
#     float ni int (salvo en isinstance);
#   - los literales float tienen a lo sumo 15 cifras significativas (una
#     constante más larga se escribe como texto y se lee con numeros.py).
# Usa ast y no una búsqueda de texto: el texto da falsos positivos en
# comentarios y cadenas, y no ve un alias. Busca errores involuntarios, no
# un intento de esquivarla (eso se revisa a mano en cada módulo).

import ast
import builtins
import os

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETAS = [os.path.join(RAIZ, 'py', 'motor'), os.path.join(RAIZ, 'py', 'ui')]
EXCEPTUADOS = {os.path.join('py', 'ui', 'diagnostico.py')}

# Funciones de math que IEEE 754 no obliga a redondear correctamente: solo
# se usan en inexactas.py. Cualquier otra de math que no esté
# en MATH_EXACTAS también queda afuera.
MATH_INEXACTAS = {'sin', 'cos', 'tan', 'exp', 'log', 'log10'}
MATH_EXACTAS = {'sqrt', 'fabs', 'floor', 'ceil', 'trunc', 'copysign', 'isfinite',
                'isinf', 'isnan', 'pi', 'e'}

# Módulos externos permitidos y sus nombres permitidos.
MODULOS = {
    'math': MATH_EXACTAS | MATH_INEXACTAS,
    'struct': {'pack', 'unpack', 'calcsize'},
}

# Nombres de builtins permitidos (str, int y float tienen reglas aparte).
BUILTINS = {
    'len', 'range', 'abs', 'isinstance', 'list', 'tuple', 'dict', 'set', 'min', 'max',
    'chr', 'ord', 'enumerate', 'zip', 'reversed', 'sorted', 'bool', 'str', 'int', 'float',
    'Exception', 'ArithmeticError', 'ValueError', 'OverflowError', 'ZeroDivisionError',
    'MemoryError', 'RuntimeError', 'TypeError', 'object',
}

# Métodos de tipos integrados permitidos (listas, cadenas, diccionarios).
METODOS = {
    'append', 'pop', 'insert', 'extend', 'reverse', 'index', 'count', 'replace', 'join',
    'startswith', 'endswith', 'find', 'strip', 'lstrip', 'rstrip', 'split', 'rsplit',
    'keys', 'values', 'items', 'get', 'copy', 'add', 'remove',
}

# Lo que py/ui agrega a las listas del motor. json: leer y armar los
# mensajes del contrato (contrato.py) y el proyecto .json (operaciones.py,
# que con JSONDecodeError, .lineno y .colno dice dónde está el error de un
# archivo escrito a mano); asyncio y time.perf_counter: ceder el
# control a JavaScript cada unos 100 ms (despachador.py); next,
# StopIteration y .value: recorrer los métodos del motor, que son
# generadores.
MODULOS_UI = {
    'json': {'loads', 'dumps', 'JSONDecodeError'},
    'asyncio': {'sleep', 'ensure_future'},
    'time': {'perf_counter'},
}
BUILTINS_UI = {'next', 'StopIteration'}
METODOS_UI = {'value', 'lineno', 'colno'}

# Nombres rechazados en cualquier lugar.
RECHAZADOS = {'sum', 'fsum', 'round', 'getattr', 'setattr', 'eval', 'exec', 'compile',
              'globals', 'locals', 'vars', 'print', 'pow'}

# Métodos de cadena que necesitan un argumento explícito.
CORTES = {'strip', 'lstrip', 'rstrip', 'split', 'rsplit'}

# Dónde se permite ** (y **=): entre floats en inexactas.py; entre enteros
# con exponente no negativo en estos tres (eso se revisa a mano).
CON_POTENCIA = {'inexactas.py', 'numeros.py', 'racionales.py', 'aritmetica_k.py'}


def archivos(carpetas=None):
    """Rutas de los .py controlados, también en las subcarpetas (os.walk),
    en orden fijo. carpetas: las que se recorren (por defecto, CARPETAS)."""
    salida = []
    for carpeta in (CARPETAS if carpetas is None else carpetas):
        if not os.path.isdir(carpeta):
            continue
        for actual, subcarpetas, nombres in os.walk(carpeta):
            # Orden fijo: os.walk sigue el orden de la lista de subcarpetas.
            subcarpetas.sort()
            for nombre in sorted(nombres):
                ruta = os.path.join(actual, nombre)
                relativa = os.path.relpath(ruta, RAIZ)
                if nombre.endswith('.py') and relativa not in EXCEPTUADOS:
                    salida.append(ruta)
    return salida


def modulos_de(paquete):
    """Nombres de los módulos de py/<paquete> (para los imports relativos y,
    en py/ui, los absolutos del motor)."""
    carpeta = os.path.join(RAIZ, 'py', paquete)
    return {nombre[:-3] for nombre in os.listdir(carpeta) if nombre.endswith('.py')}


def modulos_del_motor():
    """Nombres de los módulos del motor."""
    return modulos_de('motor')


def paquete_de(ruta):
    """'ui' si la ruta está en py/ui; 'motor' en cualquier otro caso (las
    pruebas de la prueba usan nombres sueltos como 'otro.py')."""
    partes = os.path.normpath(ruta).split(os.sep)
    return 'ui' if len(partes) >= 2 and partes[-2] == 'ui' else 'motor'


def nombres_propios(arboles):
    """Nombres que define el propio motor: funciones, clases, parámetros,
    variables, atributos asignados (self.x = …) y alias de imports. Esos no
    se controlan contra la lista."""
    propios = set()
    for arbol in arboles:
        for nodo in ast.walk(arbol):
            if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                propios.add(nodo.name)
            elif isinstance(nodo, ast.arg):
                propios.add(nodo.arg)
            elif isinstance(nodo, ast.Name) and isinstance(nodo.ctx, ast.Store):
                propios.add(nodo.id)
            elif isinstance(nodo, ast.Attribute) and isinstance(nodo.ctx, ast.Store):
                propios.add(nodo.attr)
            elif isinstance(nodo, ast.ExceptHandler) and nodo.name:
                propios.add(nodo.name)
            elif isinstance(nodo, ast.alias):
                propios.add(nodo.asname or nodo.name.split('.')[0])
    return propios


def cifras_significativas(texto):
    """Cifras significativas de un literal float escrito (sin signo, sin
    exponente, sin ceros a la izquierda ni a la derecha)."""
    mantisa = texto.lower().split('e')[0].replace('_', '')
    cifras = mantisa.replace('.', '').lstrip('0').rstrip('0')
    return len(cifras)


class Revisor(ast.NodeVisitor):
    """Recorre un archivo y junta los problemas."""

    def __init__(self, ruta, propios, del_motor, texto, del_paquete=None):
        self.ruta = ruta
        self.nombre = os.path.basename(ruta)
        self.propios = propios
        self.del_motor = del_motor
        self.texto = texto
        # En py/ui valen las listas ampliadas y los imports relativos son de
        # los módulos de py/ui; en el motor, los del motor.
        self.en_ui = paquete_de(ruta) == 'ui'
        self.del_paquete = (del_motor if del_paquete is None else del_paquete)
        self.modulos = dict(MODULOS)
        self.builtins = set(BUILTINS)
        self.metodos = set(METODOS)
        if self.en_ui:
            self.modulos.update(MODULOS_UI)
            self.builtins |= BUILTINS_UI
            self.metodos |= METODOS_UI
        self.problemas = []
        self.alias_modulos = {}         # alias local → módulo externo
        self.en_isinstance = set()      # ids de nodos que son 2.º argumento de isinstance

    def problema(self, nodo, mensaje):
        """Anota un problema con su línea."""
        self.problemas.append(f'{self.ruta}:{nodo.lineno}: {mensaje}')

    def visit_Import(self, nodo):
        for alias in nodo.names:
            if alias.name not in self.modulos:
                self.problema(nodo, f'import no permitido: {alias.name}')
            self.alias_modulos[alias.asname or alias.name] = alias.name
        self.generic_visit(nodo)

    def import_del_motor(self, modulo, nombre):
        """True si "from modulo import nombre" trae algo del motor desde py/ui:
        from motor import x (x, módulo del motor) o from motor.x import y."""
        if not self.en_ui or modulo is None:
            return False
        partes = modulo.split('.')
        if partes[0] != 'motor':
            return False
        if len(partes) == 1:
            return nombre in self.del_motor
        return len(partes) == 2 and partes[1] in self.del_motor

    def visit_ImportFrom(self, nodo):
        for alias in nodo.names:
            if alias.name == '*':
                self.problema(nodo, 'from … import * no se permite')
                continue
            if nodo.level > 0:
                # Relativo: solo módulos del propio paquete (motor o ui).
                modulo = nodo.module or alias.name
                if nodo.level > 1 or modulo.split('.')[0] not in self.del_paquete:
                    self.problema(nodo, f'import relativo de algo que no es del paquete: {modulo}')
                continue
            if self.import_del_motor(nodo.module, alias.name):
                continue
            if nodo.module not in self.modulos or alias.name not in self.modulos[nodo.module]:
                self.problema(nodo, f'nombre no permitido: {nodo.module}.{alias.name}')
            elif nodo.module == 'math' and alias.name in MATH_INEXACTAS and self.nombre != 'inexactas.py':
                self.problema(nodo, f'math.{alias.name} es inexacta: solo en inexactas.py')
        self.generic_visit(nodo)

    def visit_Call(self, nodo):
        funcion = nodo.func
        # isinstance(x, str/int/float): el segundo argumento queda permitido.
        if isinstance(funcion, ast.Name) and funcion.id == 'isinstance' and len(nodo.args) == 2:
            segundo = nodo.args[1]
            elementos = segundo.elts if isinstance(segundo, ast.Tuple) else [segundo]
            for elemento in elementos:
                self.en_isinstance.add(id(elemento))
        # strip, split y compañía con un argumento explícito, no None, sin nombre.
        if isinstance(funcion, ast.Attribute) and funcion.attr in CORTES:
            if (len(nodo.args) == 0 or nodo.keywords
                    or (isinstance(nodo.args[0], ast.Constant) and nodo.args[0].value is None)):
                self.problema(nodo, f'.{funcion.attr}() necesita un argumento explícito que no sea None')
        self.generic_visit(nodo)

    def visit_Name(self, nodo):
        nombre = nodo.id
        if nombre in RECHAZADOS:
            self.problema(nodo, f'nombre rechazado: {nombre}')
        elif nombre.startswith('__') and nombre.endswith('__') and nombre != '__init__':
            self.problema(nodo, f'nombre con doble guion bajo: {nombre}')
        elif nombre in ('repr', 'format') and self.nombre != 'numeros.py':
            self.problema(nodo, f'{nombre} solo en numeros.py (los números pasan a texto ahí)')
        elif nombre == 'str' and self.nombre != 'numeros.py' and id(nodo) not in self.en_isinstance:
            self.problema(nodo, 'str solo en numeros.py o como segundo argumento de isinstance')
        elif (nombre in ('float', 'int') and self.nombre not in ('numeros.py', 'racionales.py')
              and id(nodo) not in self.en_isinstance):
            self.problema(nodo, f'{nombre} solo en numeros.py y racionales.py (conversiones propias)')
        elif (hasattr(builtins, nombre) and nombre not in self.builtins and nombre not in self.propios
              and nombre not in ('True', 'False', 'None')):
            self.problema(nodo, f'builtin fuera de la lista permitida: {nombre}')
        self.generic_visit(nodo)

    def visit_Attribute(self, nodo):
        atributo = nodo.attr
        if atributo.startswith('__') and atributo.endswith('__') and atributo != '__init__':
            self.problema(nodo, f'atributo con doble guion bajo: {atributo}')
        elif isinstance(nodo.value, ast.Name) and nodo.value.id in self.alias_modulos:
            # Atributo de un módulo externo: se controla el nombre calificado.
            modulo = self.alias_modulos[nodo.value.id]
            # Un módulo fuera de la lista no tiene nombres permitidos (el
            # import ya se marcó; acá se marca también el atributo).
            if atributo not in self.modulos.get(modulo, ()):
                self.problema(nodo, f'nombre no permitido: {modulo}.{atributo}')
            elif modulo == 'math' and atributo in MATH_INEXACTAS and self.nombre != 'inexactas.py':
                self.problema(nodo, f'math.{atributo} es inexacta: solo en inexactas.py')
        elif atributo == 'format' and self.nombre != 'numeros.py':
            self.problema(nodo, '.format solo en numeros.py')
        elif atributo not in self.propios and atributo not in self.metodos:
            self.problema(nodo, f'atributo fuera de la lista permitida: .{atributo}')
        self.generic_visit(nodo)

    def visit_BinOp(self, nodo):
        if isinstance(nodo.op, ast.Pow) and self.nombre not in CON_POTENCIA:
            self.problema(nodo, '** fuera de inexactas.py (usar inexactas.potencia)')
        if (isinstance(nodo.op, ast.Mod) and isinstance(nodo.left, ast.Constant)
                and isinstance(nodo.left.value, str) and self.nombre != 'numeros.py'):
            self.problema(nodo, '"texto" % … solo en numeros.py')
        self.generic_visit(nodo)

    def visit_AugAssign(self, nodo):
        if isinstance(nodo.op, ast.Pow) and self.nombre not in CON_POTENCIA:
            self.problema(nodo, '**= fuera de inexactas.py')
        self.generic_visit(nodo)

    def visit_JoinedStr(self, nodo):
        if self.nombre != 'numeros.py' and any(isinstance(v, ast.FormattedValue) for v in nodo.values):
            self.problema(nodo, 'f-string con campos solo en numeros.py')
        self.generic_visit(nodo)

    def visit_Constant(self, nodo):
        if isinstance(nodo.value, float):
            escrito = ast.get_source_segment(self.texto, nodo) or ''
            if cifras_significativas(escrito) > 15:
                self.problema(nodo, f'literal float de más de 15 cifras: {escrito} (escribirlo como texto)')
        self.generic_visit(nodo)


def revisar():
    """Revisa todos los archivos y devuelve la lista de problemas."""
    textos = {}
    arboles = {}
    for ruta in archivos():
        with open(ruta, encoding='utf-8') as archivo:
            textos[ruta] = archivo.read()
        arboles[ruta] = ast.parse(textos[ruta], ruta)
    propios = nombres_propios(arboles.values())
    del_motor = modulos_del_motor()
    del_ui = modulos_de('ui')
    problemas = []
    for ruta, arbol in arboles.items():
        relativa = os.path.relpath(ruta, RAIZ)
        del_paquete = del_ui if paquete_de(relativa) == 'ui' else del_motor
        revisor = Revisor(relativa, propios, del_motor, textos[ruta], del_paquete)
        # Primera pasada: los isinstance (para que visit_Name los vea antes).
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Call):
                funcion = nodo.func
                if isinstance(funcion, ast.Name) and funcion.id == 'isinstance' and len(nodo.args) == 2:
                    segundo = nodo.args[1]
                    for elemento in (segundo.elts if isinstance(segundo, ast.Tuple) else [segundo]):
                        revisor.en_isinstance.add(id(elemento))
        revisor.visit(arbol)
        problemas.extend(revisor.problemas)
    return problemas


def test_el_motor_cumple_la_lista_permitida():
    """Ningún problema en py/motor/ ni en py/ui/."""
    problemas = revisar()
    assert problemas == [], '\n'.join(problemas)


@pytest.mark.parametrize('codigo, archivo', [
    ('x = sum([1.0])', 'otro.py'),
    ('s = sum', 'otro.py'),
    ('import math\ny = math.fsum([1.0])', 'otro.py'),
    ('import math as m\ny = m.exp(1.0)', 'otro.py'),
    ('from math import exp', 'otro.py'),
    ('from cmath import sqrt', 'otro.py'),
    ('y = 2.0 ** 0.5', 'otro.py'),
    ('y = 2.0\ny **= 2.0', 'otro.py'),
    ('t = " a ".strip()', 'otro.py'),
    ('t = "a b".split(None)', 'otro.py'),
    ('t = "a b".split(sep=" ")', 'otro.py'),
    ('t = repr(1.0)', 'otro.py'),
    ('r = repr', 'otro.py'),
    ('t = str(1.0)', 'otro.py'),
    ('t = "%g" % 1.0', 'otro.py'),
    ('t = f"{1.0}"', 'otro.py'),
    ('t = "{}".format(1.0)', 'otro.py'),
    ('t = float("1")', 'otro.py'),
    ('t = locals()', 'otro.py'),
    ('t = (1).__class__', 'otro.py'),
    ('t = "a".splitlines()', 'otro.py'),
    ('t = "1".isdigit()', 'otro.py'),
    ('t = 0.12345678901234567', 'otro.py'),
    ('from os import path', 'otro.py'),
    ('import os\nx = os.getcwd()', 'otro.py'),   # da problemas, no un KeyError
    # Lo que se agrega para py/ui no vale en el motor.
    ('import json', 'otro.py'),
    ('import asyncio', 'otro.py'),
    ('x = next(iter([]))', 'otro.py'),
    ('from ui import contrato', 'otro.py'),
    ('from motor import numeros', 'otro.py'),
    # Y en py/ui sigue prohibido lo demás.
    ('import os', os.path.join('py', 'ui', 'otro.py')),
    ('import json\nx = json.load(None)', os.path.join('py', 'ui', 'otro.py')),
    ('import asyncio\nasyncio.run(None)', os.path.join('py', 'ui', 'otro.py')),
    ('from motor import noexiste', os.path.join('py', 'ui', 'otro.py')),
    ('from motor.numeros.x import y', os.path.join('py', 'ui', 'otro.py')),
    ('from .. import motor', os.path.join('py', 'ui', 'otro.py')),
    ('from . import numeros', os.path.join('py', 'ui', 'otro.py')),
    ('t = str(1.0)', os.path.join('py', 'ui', 'otro.py')),
    ('t = f"{1.0}"', os.path.join('py', 'ui', 'otro.py')),
])
def test_la_prueba_detecta(codigo, archivo, tmp_path):
    """Cada construcción prohibida se detecta (la prueba de la prueba)."""
    arbol = ast.parse(codigo)
    del_paquete = modulos_de('ui') if paquete_de(archivo) == 'ui' else modulos_del_motor()
    revisor = Revisor(archivo, nombres_propios([arbol]), modulos_del_motor(), codigo, del_paquete)
    revisor.visit(arbol)
    assert revisor.problemas, codigo


def test_modulo_no_permitido_marca_import_y_atributo():
    """import os y os.getcwd() dan dos problemas con su mensaje, no un
    KeyError."""
    codigo = 'import os\nx = os.getcwd()'
    arbol = ast.parse(codigo)
    revisor = Revisor('otro.py', nombres_propios([arbol]), modulos_del_motor(), codigo)
    revisor.visit(arbol)
    assert len(revisor.problemas) == 2
    assert 'import no permitido: os' in revisor.problemas[0]
    assert 'nombre no permitido: os.getcwd' in revisor.problemas[1]


def test_recorre_subcarpetas(tmp_path):
    """Un .py dentro de una subcarpeta también se revisa, no solo los del
    primer nivel."""
    (tmp_path / 'sub').mkdir()
    (tmp_path / 'a.py').write_text('x = 1\n', encoding='utf-8')
    (tmp_path / 'sub' / 'b.py').write_text('y = 2\n', encoding='utf-8')
    (tmp_path / 'sub' / 'notas.txt').write_text('no es Python\n', encoding='utf-8')
    nombres = [os.path.relpath(ruta, tmp_path) for ruta in archivos([str(tmp_path)])]
    assert nombres == ['a.py', os.path.join('sub', 'b.py')]


def test_permitidos_no_se_marcan():
    """Construcciones permitidas: isinstance con float, strip con argumento,
    ** entre enteros en numeros.py, math.sqrt y un literal corto."""
    codigo = ('import math\n'
              'def f(x):\n'
              '    ok = isinstance(x, float)\n'
              '    t = " a ".strip(" ")\n'
              '    return math.sqrt(2.0) + 0.1\n')
    arbol = ast.parse(codigo)
    revisor = Revisor('otro.py', nombres_propios([arbol]), modulos_del_motor(), codigo)
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name) and nodo.func.id == 'isinstance':
            revisor.en_isinstance.add(id(nodo.args[1]))
    revisor.visit(arbol)
    assert revisor.problemas == []
    arbol = ast.parse('y = 10 ** 3')
    revisor = Revisor('numeros.py', set(), modulos_del_motor(), 'y = 10 ** 3')
    revisor.visit(arbol)
    assert revisor.problemas == []


def test_permitidos_en_ui_no_se_marcan():
    """En py/ui: json, asyncio, next/StopIteration, imports del motor
    (absolutos) y de py/ui (relativos), y una función async propia."""
    codigo = ('import asyncio\n'
              'import json\n'
              'from motor import numeros\n'
              'from motor.problemas import Problema\n'
              'from . import contrato\n'
              'async def ceder():\n'
              '    await asyncio.sleep(0)\n'
              'async def f(g):\n'
              '    await ceder()\n'
              '    try:\n'
              '        x = next(g)\n'
              '    except StopIteration as fin:\n'
              '        return fin.value\n'
              '    return json.dumps(json.loads("[]"))\n')
    arbol = ast.parse(codigo)
    ruta = os.path.join('py', 'ui', 'otro.py')
    revisor = Revisor(ruta, nombres_propios([arbol]), modulos_del_motor(), codigo, modulos_de('ui'))
    revisor.visit(arbol)
    assert revisor.problemas == []
