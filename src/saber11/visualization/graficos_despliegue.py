"""Gráfica de la prueba de carga del servicio.

Sigue los criterios de ``saber11.visualization.graficos``: azul para la
configuración que queda en servicio, naranja para la alternativa ensayada y
gris para el punto de partida; cada línea lleva su nombre en el extremo.
"""

from __future__ import annotations

from typing import Mapping, Optional

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from saber11.visualization.graficos import AZUL, SUPERFICIE, TINTA, TINTA_SECUNDARIA, _titular, numero
from saber11.visualization.graficos_modelos import NARANJA, _eje_cartesiano


def _rotulos_sin_solaparse(valores: Mapping[str, float], separacion: float, logaritmica: bool) -> Mapping[str, float]:
    """Altura de cada rótulo de fin de línea, apartando los que quedarían encimados."""
    escala = np.log10 if logaritmica else (lambda v: v)
    inversa = (lambda v: 10**v) if logaritmica else (lambda v: v)
    alturas, anterior = {}, None
    for nombre, valor in sorted(valores.items(), key=lambda par: par[1]):
        posicion = escala(valor) if anterior is None else max(escala(valor), anterior + separacion)
        alturas[nombre] = inversa(posicion)
        anterior = posicion
    return alturas


def capacidad_y_espera(
    tabla: pd.DataFrame,
    en_servicio: str,
    punto_de_partida: str,
    nombres: Optional[Mapping[str, str]] = None,
    meta_ms: float = 1000.0,
) -> Figure:
    """Dos paneles: solicitudes por segundo y espera del 95 % según los clientes simultáneos.

    Parameters
    ----------
    tabla:
        Resultado de la prueba de carga (``carga_individual.csv``).
    en_servicio, punto_de_partida:
        Variantes que se dibujan en azul y en gris; las demás, en naranja.
    nombres:
        Rótulo corto de cada variante.
    meta_ms:
        Tiempo de respuesta máximo del marco de proyecto.
    """
    nombres = dict(nombres or {})
    variantes = list(dict.fromkeys(tabla["variante"]))
    clientes = sorted(tabla["clientes"].unique())
    posiciones = {cantidad: indice for indice, cantidad in enumerate(clientes)}
    colores = {v: AZUL if v == en_servicio else TINTA_SECUNDARIA if v == punto_de_partida else NARANJA for v in variantes}

    figura, (capacidad, espera) = plt.subplots(1, 2, figsize=(10.5, 4.2), layout="constrained")
    finales = {"capacidad": {}, "espera": {}}
    for indice, variante in enumerate(variantes):
        filas = tabla.loc[tabla["variante"] == variante].sort_values("clientes")
        x = [posiciones[c] for c in filas["clientes"]]
        color, grosor = colores[variante], 2.4 if variante == en_servicio else 1.8
        # Los rangos se desplazan un poco para que los de distintas variantes no se tapen.
        corrido = [posicion + 0.07 * (indice - (len(variantes) - 1) / 2) for posicion in x]
        capacidad.vlines(corrido, filas["por_segundo_minimo"], filas["por_segundo_maximo"], color=color, linewidth=1.2, alpha=0.55, zorder=2)
        capacidad.plot(x, filas["solicitudes_por_segundo"], color=color, linewidth=grosor, marker="o", markersize=6, markeredgecolor=SUPERFICIE, markeredgewidth=1.5, zorder=3)
        espera.plot(x, filas["p95_ms"], color=color, linewidth=grosor, marker="o", markersize=6, markeredgecolor=SUPERFICIE, markeredgewidth=1.5, zorder=3)
        finales["capacidad"][variante] = float(filas["solicitudes_por_segundo"].iloc[-1])
        finales["espera"][variante] = float(filas["p95_ms"].iloc[-1])

    ultimo = len(clientes) - 1
    for eje, clave, logaritmica, formato in (
        (capacidad, "capacidad", False, lambda v: numero(v, 0)),
        (espera, "espera", True, lambda v: f"{numero(v / 1000, 1)} s"),
    ):
        _eje_cartesiano(eje)
        eje.set_xticks(range(len(clientes)), labels=[str(c) for c in clientes])
        eje.set_xlim(-0.25, ultimo + 1.9)
        eje.set_xlabel("Clientes simultáneos (cada uno pide un estudiante por solicitud)")
        if logaritmica:
            eje.set_yscale("log")
        minimo, maximo = eje.get_ylim()
        separacion = (np.log10(maximo) - np.log10(minimo)) * 0.125 if logaritmica else (maximo - minimo) * 0.125
        alturas = _rotulos_sin_solaparse(finales[clave], separacion, logaritmica)
        for variante, altura in alturas.items():
            eje.annotate(
                f"{nombres.get(variante, variante)}\n{formato(finales[clave][variante])}",
                (ultimo, altura),
                xytext=(9, 0),
                textcoords="offset points",
                va="center",
                fontsize=7.8,
                color=TINTA,
                fontweight="bold" if variante == en_servicio else "normal",
                linespacing=1.25,
            )

    capacidad.set_ylim(0, capacidad.get_ylim()[1] * 1.08)
    capacidad.set_ylabel("Solicitudes atendidas por segundo")
    capacidad.set_title("Capacidad", loc="left", fontsize=9.5, color=TINTA, fontweight="bold")

    espera.axhline(meta_ms, color=TINTA_SECUNDARIA, linewidth=1, linestyle=(0, (4, 3)), zorder=1)
    espera.annotate(f"Meta del proyecto: {numero(meta_ms / 1000, 0)} s", (-0.2, meta_ms), xytext=(0, 4), textcoords="offset points", fontsize=7.8, color=TINTA_SECUNDARIA)
    espera.set_yticks([50, 100, 200, 500, 1000, 2000, 5000, 10000], labels=["0,05", "0,1", "0,2", "0,5", "1", "2", "5", "10"])
    espera.minorticks_off()
    espera.set_ylabel("Segundos (escala logarítmica)")
    espera.set_title("Tiempo de respuesta del 95 % de las solicitudes", loc="left", fontsize=9.5, color=TINTA, fontweight="bold")

    _titular(
        figura,
        "Agrupar las solicitudes simultáneas multiplica la capacidad del servicio",
        "Un proceso del servicio. Punto: mediana de las rondas; línea vertical: mínimo y máximo entre rondas.",
    )
    return figura
