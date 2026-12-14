# Paquete del puente con la página. Corre dentro del worker, junto con el
# motor: recibe los pedidos de la página (texto JSON), llama al motor y
# devuelve las respuestas con cada número ya convertido a texto por
# motor/numeros.py. No toca la página: eso lo hace JavaScript. Tampoco
# importa nada del navegador (ni js ni pyodide), así que corre igual en la
# PC con pytest.
