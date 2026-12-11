"""Gráficas de la fase de modelamiento.

Siguen los mismos criterios de ``saber11.visualization.graficos``: azul para
lo que se quiere destacar, gris para el contexto, valores rotulados y rejilla
tenue. Cuando hay dos series que comparar se usan azul y naranja, con su
nombre rotulado sobre la propia marca.
"""

from __future__ import annotations

from typing import Mapping, Optional, Sequence, Tuple

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from sklearn.metrics import precision_recall_curve, roc_curve

from saber11.visualization.graficos import (
    AZUL,
    GRIS,
    SUPERFICIE,
    TINTA,
    TINTA_SECUNDARIA,
    _eje_de_barras_horizontales,
    _linea_de_referencia,
    _titular,
    barras_horizontales,
    numero,
)

NARANJA = "#eb6834"


def _eje_cartesiano(eje: plt.Axes) -> None:
    """Rejilla tenue en ambos ejes y sin bordes ni marcas sobrantes."""
    eje.grid(True)
    eje.set_axisbelow(True)
    for borde in eje.spines.values():
        borde.set_visible(False)
    eje.tick_params(axis="both", length=0)


def comparacion_de_modelos(
    tabla: pd.DataFrame,
    destacado: str,
    titulo: str,
    meta: Optional[float] = None,
    metrica: str = "roc_auc",
    etiqueta: str = "ROC-AUC en validación cruzada (media y una desviación estándar)",
) -> Figure:
    """Puntos con barra de error: rendimiento de cada modelo en validación.

    La barra muestra una desviación estándar entre particiones, que es la
    escala contra la que hay que leer las diferencias entre modelos.
    """
    tabla = tabla.sort_values(f"{metrica}_media", ascending=False)
    posiciones = np.arange(len(tabla))
    colores = [AZUL if nombre == destacado else TINTA_SECUNDARIA for nombre in tabla.index]

    figura, eje = plt.subplots(figsize=(7.5, 0.42 * len(tabla) + 1.5), layout="constrained")
    for posicion, (nombre, fila), color in zip(posiciones, tabla.iterrows(), colores):
        media, desviacion = fila[f"{metrica}_media"], fila[f"{metrica}_desv"]
        eje.errorbar(media, posicion, xerr=desviacion, fmt="o", color=color, markersize=6, elinewidth=1.5, capsize=3, zorder=3)
        eje.annotate(numero(media, 3), (media + desviacion, posicion), xytext=(7, 0), textcoords="offset points", va="center", fontsize=7.5)
    eje.set_yticks(posiciones, labels=list(tabla.index))
    eje.invert_yaxis()
    minimo = (tabla[f"{metrica}_media"] - tabla[f"{metrica}_desv"]).min()
    maximo = (tabla[f"{metrica}_media"] + tabla[f"{metrica}_desv"]).max()
    margen = (maximo - minimo) * 0.12
    eje.set_xlim(min(minimo, meta if meta is not None else minimo) - margen, maximo + margen * 2.2)
    eje.set_ylim(len(tabla) - 0.4, -0.6)
    eje.set_xlabel(etiqueta)
    _eje_de_barras_horizontales(eje)
    if meta is not None:
        _linea_de_referencia(eje, meta, f"Meta {numero(meta, 2)}")
    _titular(figura, titulo)
    return figura


def importancia_de_variables(importancia: pd.DataFrame, nombres: Mapping[str, str], prescindibles: Sequence[str] = ()) -> Figure:
    """Caída del ROC-AUC al desordenar cada variable (importancia por permutación)."""
    etiquetas = [nombres.get(variable, variable) for variable in importancia.index]
    colores = [GRIS if variable in set(prescindibles) else AZUL for variable in importancia.index]
    figura, eje = plt.subplots(figsize=(7.5, 0.27 * len(importancia) + 1.5), layout="constrained")
    barras_horizontales(eje, etiquetas, (importancia["caida_roc_auc"].clip(lower=0) + 0.0).tolist(), decimales=4, sufijo="")
    for barra, color in zip(eje.patches, colores):
        barra.set_color(color)
        barra.set_edgecolor(SUPERFICIE)
    eje.set_xlabel("Caída del ROC-AUC al desordenar la variable")
    _titular(
        figura,
        "Importancia de cada variable para el modelo",
        "En gris, las variables que se excluyen del modelo final por no aportar.",
    )
    return figura


def curva_de_subconjuntos(tabla: pd.DataFrame, elegido: int) -> Figure:
    """ROC-AUC según el número de variables, tomadas en orden de importancia."""
    tabla = tabla.sort_values("variables")
    figura, eje = plt.subplots(figsize=(7.5, 3.6), layout="constrained")
    eje.fill_between(
        tabla["variables"],
        tabla["roc_auc_media"] - tabla["roc_auc_desv"],
        tabla["roc_auc_media"] + tabla["roc_auc_desv"],
        color="#cde2fb",
        linewidth=0,
        zorder=1,
    )
    eje.plot(tabla["variables"], tabla["roc_auc_media"], color=AZUL, linewidth=2, marker="o", markersize=5, zorder=3)
    fila = tabla.loc[tabla["variables"] == elegido].iloc[0]
    eje.scatter([elegido], [fila["roc_auc_media"]], s=90, color=AZUL, edgecolor=SUPERFICIE, linewidth=2, zorder=4)
    eje.annotate(
        f"{elegido} variables: {numero(fila['roc_auc_media'], 3)}",
        (elegido, fila["roc_auc_media"]),
        xytext=(0, -16),
        textcoords="offset points",
        ha="center",
        va="top",
        fontsize=8,
    )
    eje.set_xticks(tabla["variables"])
    eje.set_xlabel("Número de variables, en orden de importancia")
    eje.set_ylabel("ROC-AUC en validación")
    _eje_cartesiano(eje)
    _titular(
        figura,
        "El rendimiento se estabiliza con pocas variables",
        "La banda es una desviación estándar entre particiones.",
    )
    return figura


def curvas_roc_y_pr(
    y: Sequence[int],
    series: Mapping[str, Sequence[float]],
    punto: Optional[Tuple[str, float, float, float]] = None,
    umbral: Optional[float] = None,
) -> Figure:
    """Curvas ROC y de precisión y *recall* de hasta dos modelos.

    Parameters
    ----------
    y:
        Clase real.
    series:
        Probabilidades de cada modelo, por nombre. El primero se dibuja en
        azul (el que se destaca) y el segundo en gris.
    punto:
        ``(nombre, tasa_de_falsos_positivos, recall, precision)`` de una regla
        sin probabilidad graduable, que se dibuja como un punto.
    umbral:
        Umbral de operación del primer modelo, que se marca sobre sus curvas.
    """
    y = np.asarray(y).astype(int)
    colores = [AZUL, TINTA_SECUNDARIA]
    figura, (roc, pr) = plt.subplots(1, 2, figsize=(9.5, 4.2), layout="constrained")

    roc.plot([0, 1], [0, 1], color=GRIS, linewidth=1, zorder=1)
    pr.axhline(y.mean(), color=GRIS, linewidth=1, zorder=1)
    pr.annotate(f"Tasa base {numero(y.mean() * 100)} %", (0, y.mean()), xytext=(6, -11), textcoords="offset points", ha="left", fontsize=7.5, color=TINTA_SECUNDARIA)

    for indice, ((nombre, probabilidad), color) in enumerate(zip(series.items(), colores)):
        probabilidad = np.asarray(probabilidad, dtype="float64")
        falsos, verdaderos, _ = roc_curve(y, probabilidad)
        precision, recall, _ = precision_recall_curve(y, probabilidad)
        roc.plot(falsos, verdaderos, color=color, linewidth=2, zorder=3 - indice, label=nombre)
        pr.plot(recall, precision, color=color, linewidth=2, zorder=3 - indice, label=nombre)
        if indice == 0 and umbral is not None:
            marcados = probabilidad >= umbral
            tasa_falsos = (marcados & (y == 0)).sum() / (y == 0).sum()
            recall_umbral = (marcados & (y == 1)).sum() / (y == 1).sum()
            precision_umbral = (marcados & (y == 1)).sum() / marcados.sum()
            for eje, x, valor in ((roc, tasa_falsos, recall_umbral), (pr, recall_umbral, precision_umbral)):
                eje.scatter([x], [valor], s=70, color=color, edgecolor=SUPERFICIE, linewidth=2, zorder=5)
            roc.annotate("Umbral de operación", (tasa_falsos, recall_umbral), xytext=(8, -4), textcoords="offset points", va="top", fontsize=7.5)
            pr.annotate("Umbral de operación", (recall_umbral, precision_umbral), xytext=(8, 4), textcoords="offset points", fontsize=7.5)

    if punto is not None:
        nombre, tasa_falsos, recall_regla, precision_regla = punto
        for eje, x, valor in ((roc, tasa_falsos, recall_regla), (pr, recall_regla, precision_regla)):
            eje.scatter([x], [valor], s=60, marker="D", color=NARANJA, edgecolor=SUPERFICIE, linewidth=1.5, zorder=5, label=nombre)

    roc.set_xlabel("Tasa de falsos positivos")
    roc.set_ylabel("Recall (tasa de verdaderos positivos)")
    roc.set_title("Curva ROC")
    pr.set_xlabel("Recall")
    pr.set_ylabel("Precisión")
    pr.set_title("Curva de precisión y recall")
    for eje in (roc, pr):
        eje.set_xlim(0, 1)
        eje.set_ylim(0, 1.02)
        _eje_cartesiano(eje)
    roc.legend(loc="lower right")
    return figura


def grafico_de_calibracion(tabla: pd.DataFrame) -> Figure:
    """Probabilidad estimada frente a tasa observada, por deciles de riesgo."""
    figura, eje = plt.subplots(figsize=(5.2, 4.6), layout="constrained")
    limite = max(tabla["probabilidad_media"].max(), tabla["tasa_observada"].max()) * 100 * 1.08
    eje.plot([0, limite], [0, limite], color=GRIS, linewidth=1, zorder=1)
    eje.annotate("Calibración perfecta", (limite * 0.72, limite * 0.72), xytext=(6, -10), textcoords="offset points", fontsize=7.5, color=TINTA_SECUNDARIA)
    eje.plot(tabla["probabilidad_media"] * 100, tabla["tasa_observada"] * 100, color=AZUL, linewidth=2, marker="o", markersize=6, zorder=3)
    eje.set_xlim(0, limite)
    eje.set_ylim(0, limite)
    eje.set_xlabel("Probabilidad media estimada (%)")
    eje.set_ylabel("Estudiantes con bajo desempeño observados (%)")
    _eje_cartesiano(eje)
    _titular(figura, "Calibración del modelo", "Cada punto es un decil de estudiantes, ordenados por riesgo estimado.")
    return figura


def precision_y_recall_por_umbral(y: Sequence[int], probabilidad: Sequence[float], umbral: float) -> Figure:
    """Cómo cambian la precisión y el *recall* al mover el umbral de decisión."""
    precision, recall, umbrales = precision_recall_curve(np.asarray(y).astype(int), np.asarray(probabilidad, dtype="float64"))
    figura, eje = plt.subplots(figsize=(7.5, 3.8), layout="constrained")
    eje.plot(umbrales, recall[:-1], color=AZUL, linewidth=2, zorder=3)
    eje.plot(umbrales, precision[:-1], color=NARANJA, linewidth=2, zorder=3)
    eje.axvline(umbral, color=TINTA_SECUNDARIA, linewidth=1, zorder=2)
    eje.annotate(f"Umbral elegido: {numero(umbral, 3)}", (umbral, 1.0), xytext=(5, -2), textcoords="offset points", va="top", fontsize=8, color=TINTA_SECUNDARIA)

    posicion = int(np.searchsorted(umbrales, 0.62))
    eje.annotate("Recall", (umbrales[posicion], recall[posicion]), xytext=(4, 6), textcoords="offset points", fontsize=8.5, color=TINTA, fontweight="bold")
    eje.annotate("Precisión", (umbrales[posicion], precision[posicion]), xytext=(4, -12), textcoords="offset points", fontsize=8.5, color=TINTA, fontweight="bold")
    eje.set_xlim(0, min(1.0, float(np.quantile(probabilidad, 0.999)) + 0.05))
    eje.set_ylim(0, 1.02)
    eje.set_xlabel("Umbral de probabilidad a partir del cual se marca al estudiante")
    eje.set_ylabel("Proporción")
    _eje_cartesiano(eje)
    _titular(figura, "Precisión y recall según el umbral de decisión", "Línea azul: recall. Línea naranja: precisión.")
    return figura


def metrica_por_subgrupo(tabla: pd.DataFrame, columna: str, referencia: float, titulo: str, etiqueta: str, etiqueta_referencia: str) -> Figure:
    """Barras de una métrica en cada subgrupo, contra el valor global."""
    etiquetas = [f"{variable}: {categoria}" for variable, categoria in tabla.index]
    figura, eje = plt.subplots(figsize=(7.5, 0.3 * len(tabla) + 1.5), layout="constrained")
    barras_horizontales(
        eje,
        etiquetas,
        (tabla[columna] * 100).tolist(),
        referencia=referencia * 100,
        etiqueta_referencia=etiqueta_referencia,
        limite=100,
    )
    eje.set_xlabel(etiqueta)
    _titular(figura, titulo)
    return figura
