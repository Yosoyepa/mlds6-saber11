"""Gráficas de la evaluación de aceptación.

Siguen los criterios de ``saber11.visualization.graficos``: un color por
significado (azul para lo que se quiere, naranja para el contraste), rótulos
directos en lugar de leyenda y un solo eje por panel.
"""

from __future__ import annotations

from typing import Mapping, Sequence

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from saber11.visualization.graficos import AZUL, SUPERFICIE, TINTA, TINTA_SECUNDARIA, _titular, numero
from saber11.visualization.graficos_modelos import NARANJA, _eje_cartesiano

LINEA_PUNTEADA = (0, (4, 3))


def metricas_por_muestra(
    tabla: pd.DataFrame,
    metricas: Mapping[str, str],
    metas: Mapping[str, float],
    destacada: str,
) -> Figure:
    """Un panel por métrica: valor e intervalo de confianza del modelo en cada muestra.

    Parameters
    ----------
    tabla:
        Una fila por muestra (el índice es su nombre) con las columnas
        ``<metrica>``, ``<metrica>_inferior`` y ``<metrica>_superior``.
    metricas:
        Columna → título del panel.
    metas:
        Columna → meta del marco de proyecto.
    destacada:
        Muestra de la medición oficial, que se resalta.
    """
    nombres = list(tabla.index)
    posiciones = np.arange(len(nombres))[::-1]
    figura, ejes = plt.subplots(1, len(metricas), figsize=(11, 0.62 * len(nombres) + 1.9), sharey=True, layout="constrained")
    for eje, (columna, titulo) in zip(np.atleast_1d(ejes), metricas.items()):
        _eje_cartesiano(eje)
        eje.yaxis.grid(False)
        meta = metas[columna]
        eje.axvline(meta, color=TINTA_SECUNDARIA, linewidth=1, linestyle=LINEA_PUNTEADA, zorder=1)
        eje.annotate(
            f"Meta {numero(meta, 2)}", (meta, 1), xycoords=("data", "axes fraction"), xytext=(0, 3),
            textcoords="offset points", ha="center", fontsize=7.5, color=TINTA_SECUNDARIA,
        )
        for nombre, y in zip(nombres, posiciones):
            fila = tabla.loc[nombre]
            oficial = nombre == destacada
            eje.hlines(y, fila[f"{columna}_inferior"], fila[f"{columna}_superior"], color=AZUL, linewidth=2, alpha=0.45, zorder=2)
            eje.scatter(
                [fila[columna]], [y], s=70 if oficial else 48, color=AZUL, edgecolor=SUPERFICIE, linewidth=1.5, zorder=3,
            )
            eje.annotate(
                numero(fila[columna], 3), (fila[f"{columna}_superior"], y), xytext=(6, 0), textcoords="offset points",
                va="center", fontsize=8, color=TINTA, fontweight="bold" if oficial else "normal",
            )
        minimo = min(float(tabla[f"{columna}_inferior"].min()), meta)
        maximo = max(float(tabla[f"{columna}_superior"].max()), meta)
        margen = (maximo - minimo) * 0.12
        eje.set_xlim(minimo - margen, maximo + margen * 3.2)
        eje.xaxis.set_major_formatter(lambda valor, _: numero(valor, 2))
        eje.set_title(titulo, loc="left", fontsize=9.5, color=TINTA, fontweight="bold", pad=14)
    primero = np.atleast_1d(ejes)[0]
    primero.set_yticks(posiciones, labels=nombres)
    primero.set_ylim(-0.6, len(nombres) - 0.4)
    for rotulo, nombre in zip(primero.get_yticklabels(), nombres):
        rotulo.set_color(TINTA)
        rotulo.set_fontweight("bold" if nombre == destacada else "normal")
    _titular(
        figura,
        "El resultado de la partición de prueba se repite con estudiantes que el modelo nunca vio",
        "Punto: valor medido. Línea: intervalo de confianza del 95 %, remuestreando colegios. En negrilla, la medición oficial.",
    )
    return figura


def deteccion_por_puntaje(tabla: pd.DataFrame, corte: float, minimo_de_estudiantes: int = 200) -> Figure:
    """Porcentaje de estudiantes que el modelo marca en cada franja del puntaje global.

    ``tabla`` es el resultado de ``saber11.evaluation.externa.deteccion_por_puntaje``.
    Las franjas con pocos estudiantes se omiten.
    """
    filas = tabla.loc[np.isfinite(tabla["desde"]) & np.isfinite(tabla["hasta"]) & (tabla["estudiantes"] >= minimo_de_estudiantes)]
    ancho = float((filas["hasta"] - filas["desde"]).iloc[0])
    centros = (filas["desde"] + filas["hasta"]) / 2
    colores = [AZUL if bajo else NARANJA for bajo in filas["bajo_desempeno"]]

    figura, eje = plt.subplots(figsize=(10, 4.4), layout="constrained")
    _eje_cartesiano(eje)
    eje.xaxis.grid(False)
    eje.bar(centros, filas["porcentaje_marcado"], width=ancho * 0.86, color=colores, zorder=2)
    for indice, (x, valor) in enumerate(zip(centros, filas["porcentaje_marcado"])):
        if indice % 2 == 0:
            eje.annotate(f"{numero(valor, 0)} %", (x, valor), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=7.5, color=TINTA)

    eje.axvline(corte, color=TINTA_SECUNDARIA, linewidth=1, linestyle=LINEA_PUNTEADA, zorder=3)
    eje.annotate(
        f"Corte de bajo desempeño: {numero(corte, 0)} puntos", (corte, 1), xycoords=("data", "axes fraction"),
        xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8, color=TINTA_SECUNDARIA,
    )
    eje.annotate(
        "Bajo desempeño:\nmarcarlos es acertar", (float(filas["desde"].min()), 1), xycoords=("data", "axes fraction"),
        xytext=(0, -6), textcoords="offset points", va="top", ha="left", fontsize=8.5, color=AZUL, fontweight="bold",
    )
    eje.annotate(
        "Sobre el corte:\nmarcarlos es una falsa alerta", (float(filas["hasta"].max()), 1), xycoords=("data", "axes fraction"),
        xytext=(0, -6), textcoords="offset points", va="top", ha="right", fontsize=8.5, color=NARANJA, fontweight="bold",
    )
    eje.set_xticks(np.arange(float(filas["desde"].min()), float(filas["hasta"].max()) + 1, ancho * 2))
    eje.set_ylim(0, 112)
    eje.set_yticks(range(0, 101, 20))
    eje.set_xlabel("Puntaje global que obtuvo el estudiante")
    eje.set_ylabel("Estudiantes marcados por el modelo (%)")
    _titular(
        figura,
        "Los errores del modelo se concentran cerca del corte",
        "Cada barra agrupa a los estudiantes de una franja de 10 puntos. Estudiantes nuevos de 2022 en colegios que el modelo no vio.",
    )
    return figura


def calibracion_por_muestra(curvas: Mapping[str, pd.DataFrame], colores: Sequence[str] = (AZUL, NARANJA)) -> Figure:
    """Probabilidad estimada frente a tasa observada, una línea por muestra.

    ``curvas`` relaciona el rótulo de cada muestra con su tabla de calibración
    (``saber11.evaluation.metricas.tabla_de_calibracion``).
    """
    figura, eje = plt.subplots(figsize=(6.4, 5.4), layout="constrained")
    _eje_cartesiano(eje)
    maximo = max(float(max(tabla["probabilidad_media"].max(), tabla["tasa_observada"].max())) for tabla in curvas.values()) * 1.08
    eje.plot([0, maximo], [0, maximo], color=TINTA_SECUNDARIA, linewidth=1, linestyle=LINEA_PUNTEADA, zorder=1)
    eje.annotate(
        "Calibración perfecta", (maximo * 0.60, maximo * 0.60), xytext=(8, -10), textcoords="offset points",
        fontsize=7.8, color=TINTA_SECUNDARIA,
    )
    for (nombre, tabla), color in zip(curvas.items(), colores):
        eje.plot(
            tabla["probabilidad_media"], tabla["tasa_observada"], color=color, linewidth=2, marker="o", markersize=6,
            markeredgecolor=SUPERFICIE, markeredgewidth=1.5, zorder=3, label=nombre,
        )
    # Las dos líneas casi coinciden, así que se identifican con leyenda y no con rótulos en el extremo.
    eje.legend(loc="upper left", fontsize=8.5, labelcolor=TINTA, handlelength=2.2)
    eje.set_xlim(0, maximo)
    eje.set_ylim(0, maximo)
    formato = lambda valor, _: f"{numero(valor * 100, 0)} %"  # noqa: E731
    eje.xaxis.set_major_formatter(formato)
    eje.yaxis.set_major_formatter(formato)
    eje.set_xlabel("Probabilidad de bajo desempeño que estima el modelo")
    eje.set_ylabel("Estudiantes que tuvieron bajo desempeño")
    _titular(
        figura,
        "Las probabilidades del modelo se cumplen en 2022 y también en 2019",
        "Cada punto es un decil de riesgo, en colegios que el modelo no vio. Sobre la diagonal, lo estimado coincide con lo observado.",
    )
    return figura
