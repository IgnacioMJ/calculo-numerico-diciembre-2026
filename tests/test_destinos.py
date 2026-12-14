# test_destinos.py — Protección de las carpetas que borran las herramientas.
#
# Qué verifica: que herramientas/armar_sitio.py y
# herramientas/armar_prueba_navegador.py se nieguen a borrar una carpeta
# equivocada: la raíz del repositorio o algo dentro de él (salvo _site/ para
# el sitio, y _site.nuevo/ o _site.viejo/ solo cuando armar_sitio las pide
# para el reemplazo), una carpeta que contiene al repositorio (como su carpeta
# padre), la misma ruta escrita con otras mayúsculas, una carpeta con
# archivos ajenos o un archivo. Solo se llama a revisar_destino, que decide
# sin borrar nada.

import os
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'herramientas'))

import armar_prueba_navegador  # noqa: E402
import armar_sitio  # noqa: E402

HERRAMIENTAS = [armar_sitio, armar_prueba_navegador]


@pytest.mark.parametrize('herramienta', HERRAMIENTAS)
def test_rechaza_el_repositorio_y_lo_que_lo_contiene(herramienta):
    """La raíz, una carpeta del repositorio y su carpeta padre se rechazan."""
    for destino in [RAIZ, os.path.join(RAIZ, 'docs'), os.path.join(RAIZ, 'py', 'motor'),
                    os.path.join(RAIZ, '.git'), os.path.dirname(RAIZ)]:
        with pytest.raises(SystemExit):
            herramienta.revisar_destino(destino)


@pytest.mark.parametrize('herramienta', HERRAMIENTAS)
def test_rechaza_la_raiz_con_otras_mayusculas(herramienta):
    """En Windows, la misma ruta con otras mayúsculas también se rechaza."""
    if os.name != 'nt':
        pytest.skip('las mayúsculas solo se unifican en Windows')
    with pytest.raises(SystemExit):
        herramienta.revisar_destino(RAIZ.upper())


@pytest.mark.parametrize('herramienta', HERRAMIENTAS)
def test_rechaza_una_carpeta_con_archivos_ajenos(herramienta, tmp_path):
    """Una carpeta con algo que la herramienta no deja (como un trabajo
    práctico) no se borra; tampoco un archivo."""
    (tmp_path / 'trabajo.docx').write_text('no borrar', encoding='utf-8')
    with pytest.raises(SystemExit):
        herramienta.revisar_destino(str(tmp_path))
    with pytest.raises(SystemExit):
        herramienta.revisar_destino(str(tmp_path / 'trabajo.docx'))


@pytest.mark.parametrize('herramienta', HERRAMIENTAS)
def test_acepta_una_carpeta_nueva_o_vacia(herramienta, tmp_path):
    """Una carpeta que no existe o está vacía, fuera del repositorio, se acepta."""
    assert herramienta.revisar_destino(str(tmp_path / 'nueva')) == str(tmp_path / 'nueva')
    assert herramienta.revisar_destino(str(tmp_path)) == str(tmp_path)


def test_sitio_acepta_su_site_y_uno_armado_antes(tmp_path):
    """El sitio se puede armar en el _site/ del repositorio y encima de un
    sitio armado antes (solo trae lo que deja armar_sitio)."""
    assert armar_sitio.revisar_destino(os.path.join(RAIZ, '_site')) == os.path.join(RAIZ, '_site')
    # Las carpetas del reemplazo, solo si se las nombra como propias: por
    # omisión, dentro del repositorio solo vale _site/.
    nuevo = os.path.join(RAIZ, '_site.nuevo')
    assert armar_sitio.revisar_destino(nuevo, '_site.nuevo') == nuevo
    with pytest.raises(SystemExit):
        armar_sitio.revisar_destino(nuevo)
    with pytest.raises(SystemExit):
        armar_sitio.revisar_destino(os.path.join(RAIZ, 'docs'), '_site.nuevo')
    (tmp_path / 'css').mkdir()
    (tmp_path / 'index.html').write_text('<!doctype html>', encoding='utf-8')
    assert armar_sitio.revisar_destino(str(tmp_path)) == str(tmp_path)


def test_prueba_rechaza_el_site_y_acepta_una_armada_antes(tmp_path):
    """La carpeta de la prueba del navegador nunca va dentro del repositorio
    (tampoco en _site/), y se puede volver a armar encima de una anterior."""
    with pytest.raises(SystemExit):
        armar_prueba_navegador.revisar_destino(os.path.join(RAIZ, '_site'))
    (tmp_path / armar_prueba_navegador.PREFIJO).mkdir()
    assert armar_prueba_navegador.revisar_destino(str(tmp_path)) == str(tmp_path)
    # Una carpeta vendor/ no es de esta herramienta: no se borra.
    (tmp_path / 'vendor').mkdir()
    with pytest.raises(SystemExit):
        armar_prueba_navegador.revisar_destino(str(tmp_path))
