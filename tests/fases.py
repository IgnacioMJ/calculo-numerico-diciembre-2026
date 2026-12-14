# fases.py — Las fases cerradas: grupos de ítems de motor/resultado.py que
# ya tienen que tener un caso en tests/casos/.
#
# Qué hace: la prueba de un caso por ítem (test_resultado.py) exige, para
# cada ítem de las listas cerradas de motor/resultado.py cuya fase esté acá,
# al menos un caso en tests/casos/ que lo cubra. Los ítems de fases abiertas
# figuran como pendientes en el informe, sin hacer fallar la CI.

# Números de las fases cerradas (los de motor/resultado.py).
FASES_CERRADAS = (0,)
