# referencia_cpython.py — Genera resultados_cpython.json, la referencia de la
# prueba de entornos.
#
# Qué hace: corre prueba_entornos.correr en CPython, con los mismos casos
# que el navegador (salen de PCG32 con una semilla fija, así que no hace
# falta guardarlos), y escribe el informe con los datos de la plataforma.
# La referencia que vale es la del contenedor Linux fijado por digest
# (glibc); en Windows solo vale para el lector y el formato, que no dependen
# de la biblioteca matemática. El archivo no se versiona (.gitignore)
# y nunca va a _site/.
#
# Uso: python -I -X utf8 tests/navegador/referencia_cpython.py <salida.json> [cantidad [lotes cantidad_por_lote]]

import asyncio
import json
import os
import platform
import sys

# Raíz del repositorio y rutas de los módulos (con -I no se agrega la
# carpeta del script a sys.path, así que se agregan a mano).
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RAIZ, 'py'))
sys.path.insert(0, os.path.join(RAIZ, 'tests', 'navegador'))

import prueba_entornos  # noqa: E402  (va después de armar sys.path)
import ejecutor  # noqa: E402


async def ceder():
    """En CPython no hace falta devolver el control a nadie."""
    return None


def extensiones_cpu():
    """Extensiones de la CPU que elige la glibc para algunas funciones
    (el informe anota FMA y AVX2). Solo en Linux (/proc/cpuinfo)."""
    try:
        with open('/proc/cpuinfo', encoding='ascii', errors='replace') as archivo:
            for linea in archivo:
                if linea.startswith('flags'):
                    banderas = linea.split(':', 1)[1].split()
                    return {nombre: (nombre in banderas)
                            for nombre in ['fma', 'fma4', 'avx', 'avx2', 'avx512f', 'sse2']}
    except OSError:
        pass
    return None


def plataforma():
    """Datos de la plataforma donde se generó la referencia."""
    return {
        'sistema': platform.system(),
        'version_sistema': platform.release(),
        'maquina': platform.machine(),
        'python': platform.python_version(),
        'compilador': platform.python_compiler(),
        'libc': ' '.join(platform.libc_ver()) if platform.system() == 'Linux' else None,
        'procesador': platform.processor(),
        'extensiones_cpu': extensiones_cpu(),
        'vale_para_matematicas': platform.system() == 'Linux',
    }


def principal(argumentos):
    """Corre la prueba y escribe el informe en la ruta pedida."""
    if len(argumentos) not in (1, 2, 4):
        raise SystemExit('uso: referencia_cpython.py <salida.json> [cantidad [lotes cantidad_por_lote]]')
    salida = argumentos[0]
    cantidad = int(argumentos[1]) if len(argumentos) >= 2 else 100000
    informe = asyncio.run(prueba_entornos.correr(cantidad, ceder, False, 1))
    # Lotes de la paridad de lectura y formato (los mismos que corre el navegador).
    if len(argumentos) == 4:
        informe['paridad'] = {}
        for k in range(int(argumentos[2])):
            semilla = prueba_entornos.SEMILLA_LOTES + k
            informe['paridad'][str(semilla)] = asyncio.run(
                prueba_entornos.correr_paridad(int(argumentos[3]), semilla, ceder))
    # Los casos del motor de tests/casos/ con el mismo ejecutor.
    carpeta_casos = os.path.join(RAIZ, 'tests', 'casos')
    archivos = {}
    for nombre in sorted(os.listdir(carpeta_casos)):
        if nombre.endswith('.json'):
            with open(os.path.join(carpeta_casos, nombre), encoding='utf-8') as archivo:
                archivos[nombre] = archivo.read()
    informe['casos'] = asyncio.run(ejecutor.correr(archivos, ceder))
    informe['tipo'] = 'referencia'
    informe['modo'] = 'cpython'
    informe['plataforma_detalle'] = plataforma()
    with open(salida, 'w', encoding='utf-8', newline='\n') as archivo:
        json.dump(informe, archivo)
    print(salida, informe['lector_cadenas'], 'cadenas;',
          len(informe['formato']['entrada']), 'doubles;', plataforma()['sistema'])


if __name__ == '__main__':
    principal(sys.argv[1:])
