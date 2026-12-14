# problemas.py — Forma única de los errores y avisos del motor.
#
# Qué hace: define Problema, el único tipo con el que el motor informa un
# error o un aviso. Tiene la lista cerrada a la que pertenece
# (motivo_corte, error_validacion, no_calculable o advertencias), el código
# con el nombre completo, la variante ('' si no tiene) y los datos
# tipados que hacen falta para explicarlo: posiciones y topes como enteros,
# valores como floats y lo escrito por el usuario como texto.
#
# El motor nunca arma el texto del mensaje: eso lo hace el catálogo de
# py/ui/catalogo.py, con numeros.py para los números, en el
# idioma y con el separador decimal de la página. Así un tope como el de
# 1000 caracteres vive en un solo lugar (la constante del motor) y no
# repetido en los textos.


class Problema:
    """Un error o un aviso del motor, con datos tipados.

    lista: la lista cerrada (resultado.MOTIVO_CORTE,
           ERROR_VALIDACION, NO_CALCULABLE o ADVERTENCIA);
    codigo: el código, con el nombre completo (por ejemplo,
            resultado.NUMERO_NO_VALIDO);
    variante: la variante del ítem del registro ('' si no tiene);
    datos: diccionario nombre → valor. Los valores son enteros (posición,
           fila, columna, tope), floats (valores del cálculo, que la
           interfaz pasa a texto con numeros.py), textos escritos por el
           usuario, códigos de causa (textos fijos que el catálogo conoce) o
           listas de esos tipos. Nunca un mensaje ya armado.
    """

    def __init__(self, lista, codigo, variante, datos):
        self.lista = lista
        self.codigo = codigo
        self.variante = variante
        self.datos = datos

    def clave(self):
        """Lista, código y variante: la clave del ítem en el registro de
        resultado.py (sirve para controlar que el código exista)."""
        return (self.lista, self.codigo, self.variante)
