# polinomios.py — Evaluación con la forma anidada (Horner): valor y derivada.
#
# Qué hace: evalúa un polinomio y su derivada con la forma anidada, que
# además de ahorrar operaciones evita las potencias con ** (que no redondean
# correctamente). Incluye la forma fijada del problema B de la Unidad 2
# (el disco que se llena en 18 meses): la forma queda fijada porque otra
# algebraicamente igual cambia el último dígito y, con eso, los conteos de
# "convergió" y "raíz exacta" del problema.
# Fuente: forma anidada de la Clase 1 (Unidad 1).


def horner(coeficientes, t):
    """Valor del polinomio c0·t^n + c1·t^(n−1) + … + cn en t, con la forma
    anidada: p = c0 y, para cada coeficiente siguiente c, p = p·t + c.

    coeficientes: lista de floats, del de mayor grado al término independiente
    (al menos uno)."""
    p = coeficientes[0]
    for k in range(1, len(coeficientes)):
        p = p * t + coeficientes[k]
    return p


def horner_con_derivada(coeficientes, t):
    """Valor y derivada del polinomio en t, con la forma anidada simultánea:
    se empieza con p = c0 y dp = 0 y, para cada coeficiente siguiente c, se
    hace primero dp = dp·t + p y después p = p·t + c (en ese orden, que es el
    fijado para el problema B). Devuelve (p, dp)."""
    p = coeficientes[0]
    dp = 0.0
    for k in range(1, len(coeficientes)):
        # La derivada usa el p anterior: por eso va primero.
        dp = dp * t + p
        p = p * t + coeficientes[k]
    return p, dp


def disco(tasa, carga_inicial, altas, capacidad):
    """f(r) y f'(r) del problema B: con D_{k+1} = (1 + r)·D_k + a,
    f(r) = D₀·(1+r)¹⁸ + a·Σ_{k=0}^{17}(1+r)^k − C, con la forma fijada:
    q = 1 + r, p = D₀ y dp = 0; 18 veces dp = dp·q + p y p = p·q + a; al final
    f = p − C y f' = dp (la derivada respecto de q es la misma que respecto
    de r, porque dq/dr = 1).

    Parámetros: tasa r (por mes), carga_inicial D₀, altas a (por mes) y
    capacidad C, en las mismas unidades de datos. Devuelve (f, f').
    El método que la usa controla que r > −1 y que todo sea finito."""
    q = 1.0 + tasa
    # D₀ seguido de 18 coeficientes a: es Horner sobre D₀·q¹⁸ + a·q¹⁷ + … + a.
    coeficientes = [carga_inicial] + [altas] * 18
    p, dp = horner_con_derivada(coeficientes, q)
    return p - capacidad, dp
