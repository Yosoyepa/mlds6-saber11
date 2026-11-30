"""Gráficas del análisis exploratorio.

Cada función recibe datos ya resumidos (las tablas de ``saber11.eda``) y
devuelve una ``Figure`` de matplotlib; ninguna calcula estadísticas ni escribe
archivos, salvo ``guardar``.

Criterios de diseño comunes a todas las figuras:

* Un solo color de dato (azul). El gris se reserva para el contexto y la línea
  de referencia marca la tasa base, de modo que cada barra se lee contra ella.
* Valores rotulados sobre las marcas, rejilla tenue y sin bordes superfluos.
* Las escalas de color secuenciales usan un solo tono, de claro a oscuro.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Mapping, Optional, Sequence, Union

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Patch

# Paleta
AZUL = "#2a78d6"
GRIS = "#c3c2b7"
SUPERFICIE = "#fcfcfb"
TINTA = "#0b0b0b"
TINTA_SECUNDARIA = "#52514e"
TENUE = "#898781"
REJILLA = "#e1e0d9"
RAMPA_AZUL = LinearSegmentedColormap.from_list(
    "rampa_azul", ["#f3f7fd", "#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
)

Ruta = Union[str, Path]


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------
def aplicar_estilo() -> None:
    """Fija el estilo común de las figuras del proyecto."""
    plt.rcParams.update(
        {
            "figure.facecolor": SUPERFICIE,
            "axes.facecolor": SUPERFICIE,
            "savefig.facecolor": SUPERFICIE,
            "font.family": "sans-serif",
            "font.sans-serif": ["Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans"],
            "font.size": 9,
            "text.color": TINTA,
            "axes.edgecolor": GRIS,
            "axes.labelcolor": TINTA_SECUNDARIA,
            "axes.labelsize": 9,
            "axes.titlesize": 10,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": False,
            "grid.color": REJILLA,
            "grid.linewidth": 0.8,
            "xtick.color": TENUE,
            "ytick.color": TENUE,
            "xtick.labelcolor": TINTA_SECUNDARIA,
            "ytick.labelcolor": TINTA_SECUNDARIA,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "legend.frameon": False,
            "legend.fontsize": 8,
        }
    )


def numero(valor: float, decimales: int = 1) -> str:
    """Formatea un número con coma decimal y punto de miles."""
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", " ").replace(".", ",").replace(" ", ".")


def guardar(figura: Figure, ruta: Ruta, dpi: int = 150) -> Path:
    """Guarda la figura en PNG y la cierra para liberar memoria."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    figura.savefig(ruta, dpi=dpi, bbox_inches="tight")
    plt.close(figura)
    return ruta


def _titular(figura: Figure, titulo: str, subtitulo: Optional[str] = None) -> None:
    """Título en negrilla y subtítulo explicativo, alineados a la izquierda."""
    figura.suptitle(titulo, x=0.01, ha="left", fontsize=12, fontweight="bold")
    if subtitulo:
        figura.supxlabel(subtitulo, x=0.01, ha="left", fontsize=8, color=TINTA_SECUNDARIA)


def _eje_de_barras_horizontales(eje: plt.Axes) -> None:
    """Deja solo la rejilla vertical tenue y quita marcas y bordes sobrantes."""
    eje.xaxis.grid(True)
    eje.set_axisbelow(True)
    eje.spines["left"].set_visible(False)
    eje.spines["bottom"].set_visible(False)
    eje.tick_params(axis="both", length=0)


def _linea_de_referencia(eje: plt.Axes, valor: float, etiqueta: Optional[str] = None) -> None:
    """Línea vertical de referencia (por ejemplo, la tasa base)."""
    eje.axvline(valor, color=TINTA_SECUNDARIA, linewidth=1, zorder=3)
    if etiqueta:
        eje.annotate(
            etiqueta,
            xy=(valor, 1),
            xycoords=("data", "axes fraction"),
            xytext=(3, 2),
            textcoords="offset points",
            fontsize=7.5,
            color=TINTA_SECUNDARIA,
            va="bottom",
        )


def barras_horizontales(
    eje: plt.Axes,
    etiquetas: Sequence[str],
    valores: Sequence[float],
    *,
    color: str = AZUL,
    decimales: int = 1,
    sufijo: str = " %",
    referencia: Optional[float] = None,
    etiqueta_referencia: Optional[str] = None,
    limite: Optional[float] = None,
) -> None:
    """Dibuja barras horizontales rotuladas, con la primera categoría arriba."""
    posiciones = np.arange(len(valores))
    barras = eje.barh(posiciones, valores, height=0.72, color=color, edgecolor=SUPERFICIE, linewidth=1, zorder=2)
    eje.set_yticks(posiciones, labels=list(etiquetas))
    eje.invert_yaxis()
    eje.bar_label(
        barras,
        labels=[f"{numero(valor, decimales)}{sufijo}" for valor in valores],
        padding=3,
        fontsize=7.5,
        color=TINTA,
        zorder=4,
        bbox={"facecolor": SUPERFICIE, "edgecolor": "none", "pad": 0.6},
    )
    eje.set_xlim(0, limite if limite is not None else max(valores) * 1.18)
    _eje_de_barras_horizontales(eje)
    if referencia is not None:
        _linea_de_referencia(eje, referencia, etiqueta_referencia)


# --------------------------------------------------------------------------
# Calidad de los datos
# --------------------------------------------------------------------------
def grafico_faltantes(perfil: pd.DataFrame, nombres: Mapping[str, str]) -> Figure:
    """Porcentaje de valores faltantes de las variables que tienen alguno."""
    con_faltantes = perfil.loc[perfil["faltantes"] > 0].sort_values("faltantes_pct", ascending=False)
    figura, eje = plt.subplots(figsize=(7.5, 0.33 * len(con_faltantes) + 1.3), layout="constrained")
    barras_horizontales(
        eje,
        [nombres.get(variable, variable) for variable in con_faltantes.index],
        con_faltantes["faltantes_pct"].tolist(),
        decimales=2,
    )
    eje.set_xlabel("Porcentaje de filas sin dato")
    _titular(
        figura,
        "Valores faltantes por variable",
        f"{len(con_faltantes)} de {len(perfil)} variables tienen algún faltante; las demás están completas.",
    )
    return figura


def grafico_faltantes_objetivo(tabla: pd.DataFrame, tasa_base: float, nombres: Mapping[str, str]) -> Figure:
    """Tasa de bajo desempeño de quienes responden y quienes no, por variable."""
    figura, eje = plt.subplots(figsize=(7.5, 0.36 * len(tabla) + 1.6), layout="constrained")
    posiciones = np.arange(len(tabla))
    eje.hlines(posiciones, tabla["tasa_con_dato"], tabla["tasa_sin_dato"], color=GRIS, linewidth=2, zorder=1)
    eje.scatter(tabla["tasa_con_dato"], posiciones, s=46, color=GRIS, edgecolor=SUPERFICIE, linewidth=1.5, zorder=2, label="Con dato")
    eje.scatter(tabla["tasa_sin_dato"], posiciones, s=46, color=AZUL, edgecolor=SUPERFICIE, linewidth=1.5, zorder=3, label="Sin dato")
    for posicion, valor in zip(posiciones, tabla["tasa_sin_dato"]):
        eje.annotate(f"{numero(valor)} %", (valor, posicion), xytext=(7, 0), textcoords="offset points", va="center", fontsize=7.5)
    eje.set_yticks(posiciones, labels=[nombres.get(variable, variable) for variable in tabla.index])
    eje.invert_yaxis()
    eje.set_xlim(0, max(tabla["tasa_sin_dato"].max(), tabla["tasa_con_dato"].max()) * 1.2)
    eje.set_xlabel("Estudiantes con bajo desempeño (%)")
    _eje_de_barras_horizontales(eje)
    _linea_de_referencia(eje, tasa_base, f"Tasa base {numero(tasa_base)} %")
    eje.legend(loc="lower right", bbox_to_anchor=(1, 1.01), ncols=2, borderaxespad=0)
    _titular(
        figura,
        "La falta de respuesta es informativa",
        "Tasa de bajo desempeño según si la variable tiene dato o no.",
    )
    return figura


# --------------------------------------------------------------------------
# Variable objetivo y puntajes
# --------------------------------------------------------------------------
def histograma_puntaje(puntaje: pd.Series, umbral: float, ancho: int = 10) -> Figure:
    """Distribución del puntaje global, resaltando la zona de bajo desempeño."""
    inicio = int(np.floor(puntaje.min() / ancho) * ancho)
    cortes = np.arange(min(inicio, umbral - ancho), puntaje.max() + ancho, ancho)
    conteos, bordes = np.histogram(puntaje, bins=cortes)
    colores = [AZUL if borde < umbral else GRIS for borde in bordes[:-1]]

    figura, eje = plt.subplots(figsize=(7.5, 3.6), layout="constrained")
    eje.bar(bordes[:-1], conteos, width=ancho, align="edge", color=colores, edgecolor=SUPERFICIE, linewidth=1, zorder=2)
    eje.axvline(umbral, color=TINTA_SECUNDARIA, linewidth=1, zorder=3)
    eje.annotate(
        f"Umbral: {numero(umbral, 0)} puntos\n(percentil 25 nacional)",
        xy=(umbral, 1),
        xycoords=("data", "axes fraction"),
        xytext=(-6, -4),
        textcoords="offset points",
        va="top",
        ha="right",
        fontsize=8,
        color=TINTA_SECUNDARIA,
    )
    eje.yaxis.grid(True)
    eje.set_axisbelow(True)
    eje.spines["left"].set_visible(False)
    eje.tick_params(axis="both", length=0)
    eje.set_xlabel("Puntaje global (escala de 0 a 500)")
    eje.set_ylabel("Estudiantes")
    proporcion = (puntaje < umbral).mean() * 100
    eje.legend(
        handles=[
            Patch(color=AZUL, label=f"Bajo desempeño ({numero(proporcion)} %)"),
            Patch(color=GRIS, label=f"Resto ({numero(100 - proporcion)} %)"),
        ],
        loc="upper right",
    )
    _titular(figura, "Distribución del puntaje global")
    return figura


def cajas_de_puntajes(datos: pd.DataFrame, nombres: Mapping[str, str]) -> Figure:
    """Diagramas de caja de los puntajes por prueba (escala de 0 a 100)."""
    columnas = list(nombres)
    figura, eje = plt.subplots(figsize=(7.5, 0.5 * len(columnas) + 1.3), layout="constrained")
    eje.boxplot(
        [datos[columna].dropna() for columna in columnas],
        vert=False,
        widths=0.55,
        patch_artist=True,
        boxprops={"facecolor": "#cde2fb", "edgecolor": AZUL, "linewidth": 1},
        medianprops={"color": "#0d366b", "linewidth": 1.6},
        whiskerprops={"color": AZUL, "linewidth": 1},
        capprops={"color": AZUL, "linewidth": 1},
        flierprops={"marker": "o", "markersize": 2, "markerfacecolor": GRIS, "markeredgecolor": "none", "alpha": 0.5},
    )
    eje.set_yticks(np.arange(1, len(columnas) + 1), labels=[nombres[columna] for columna in columnas])
    eje.invert_yaxis()
    eje.set_xlim(-2, 102)
    eje.set_xlabel("Puntaje (escala de 0 a 100)")
    _eje_de_barras_horizontales(eje)
    _titular(
        figura,
        "Puntajes por prueba",
        "La caja abarca del percentil 25 al 75, la línea oscura es la mediana y los puntos son valores atípicos.",
    )
    return figura


# --------------------------------------------------------------------------
# Variables individuales
# --------------------------------------------------------------------------
def grafico_edad(tabla: pd.DataFrame, tasa_base: float) -> Figure:
    """Número de estudiantes y tasa de bajo desempeño por edad (dos paneles)."""
    figura, (arriba, abajo) = plt.subplots(
        2, 1, figsize=(7.5, 5), sharex=True, layout="constrained", height_ratios=[1, 1.25]
    )
    posiciones = np.arange(len(tabla))

    arriba.bar(posiciones, tabla["pct"], width=0.74, color=GRIS, edgecolor=SUPERFICIE, linewidth=1, zorder=2)
    arriba.set_ylabel("Estudiantes (%)")
    arriba.set_title("Distribución por edad")

    barras = abajo.bar(posiciones, tabla["tasa"], width=0.74, color=AZUL, edgecolor=SUPERFICIE, linewidth=1, zorder=2)
    abajo.bar_label(
        barras,
        labels=[numero(valor, 0) for valor in tabla["tasa"]],
        padding=2,
        fontsize=7.5,
        zorder=4,
        bbox={"facecolor": SUPERFICIE, "edgecolor": "none", "pad": 0.6},
    )
    abajo.axhline(tasa_base, color=TINTA_SECUNDARIA, linewidth=1, zorder=3)
    abajo.annotate(
        f"Tasa base\n{numero(tasa_base)} %",
        xy=(1, tasa_base),
        xycoords=("axes fraction", "data"),
        xytext=(5, 0),
        textcoords="offset points",
        ha="left",
        va="center",
        fontsize=7.5,
        color=TINTA_SECUNDARIA,
    )
    abajo.set_ylabel("Con bajo desempeño (%)")
    abajo.set_title("Tasa de bajo desempeño por edad")
    abajo.set_xticks(posiciones, labels=[str(etiqueta) for etiqueta in tabla.index])
    abajo.set_xlabel("Edad en años cumplidos al presentar el examen")

    for eje in (arriba, abajo):
        eje.yaxis.grid(True)
        eje.set_axisbelow(True)
        eje.spines["left"].set_visible(False)
        eje.tick_params(axis="both", length=0)
    return figura


def panel_de_tasas(
    tablas: Dict[str, pd.DataFrame],
    tasa_base: float,
    titulo: str,
    columnas: int = 3,
    minimo: int = 50,
    etiquetas: Optional[Mapping[str, str]] = None,
) -> Figure:
    """Múltiplos pequeños: tasa de bajo desempeño por categoría de cada variable.

    ``tablas`` asocia el nombre de cada variable con su tabla de
    ``tasa_por_categoria``. Las categorías con menos de ``minimo`` casos se
    omiten porque su tasa es inestable. Todos los paneles comparten la escala
    horizontal para que las barras sean comparables entre variables.
    """
    etiquetas = etiquetas or {}
    tablas = {nombre: tabla.loc[tabla["n"] >= minimo] for nombre, tabla in tablas.items()}
    filas = int(np.ceil(len(tablas) / columnas))
    alturas = [
        max(len(tabla) for tabla in list(tablas.values())[fila * columnas : (fila + 1) * columnas])
        for fila in range(filas)
    ]
    limite = max(tabla["tasa"].max() for tabla in tablas.values()) * 1.22

    figura, ejes = plt.subplots(
        filas,
        columnas,
        figsize=(3.75 * columnas, 0.27 * sum(alturas) + 0.95 * filas + 0.6),
        layout="constrained",
        height_ratios=alturas,
        squeeze=False,
    )
    for eje, (nombre, tabla) in zip(ejes.flat, tablas.items()):
        barras_horizontales(
            eje,
            [etiquetas.get(str(categoria), str(categoria)) for categoria in tabla.index],
            tabla["tasa"].tolist(),
            referencia=tasa_base,
            limite=limite,
        )
        eje.set_title(nombre, fontsize=9)
        eje.tick_params(axis="x", labelbottom=False)
    for eje in ejes.flat[len(tablas) :]:
        eje.set_visible(False)
    _titular(
        figura,
        titulo,
        f"Estudiantes con bajo desempeño (%) en cada categoría. La línea vertical es la tasa base ({numero(tasa_base)} %).",
    )
    return figura


def barras_ordenadas(
    tabla: pd.Series,
    titulo: str,
    etiqueta_eje: str,
    *,
    subtitulo: Optional[str] = None,
    decimales: int = 1,
    sufijo: str = " %",
    referencia: Optional[float] = None,
    etiqueta_referencia: Optional[str] = None,
    ancho: float = 7.5,
) -> Figure:
    """Barras horizontales de una serie ya ordenada (rankings)."""
    figura, eje = plt.subplots(figsize=(ancho, 0.27 * len(tabla) + 1.4), layout="constrained")
    barras_horizontales(
        eje,
        [str(etiqueta) for etiqueta in tabla.index],
        tabla.tolist(),
        decimales=decimales,
        sufijo=sufijo,
        referencia=referencia,
        etiqueta_referencia=etiqueta_referencia,
    )
    eje.set_xlabel(etiqueta_eje)
    _titular(figura, titulo, subtitulo)
    return figura


# --------------------------------------------------------------------------
# Relaciones entre variables
# --------------------------------------------------------------------------
def mapa_de_calor(
    matriz: pd.DataFrame,
    titulo: str,
    etiqueta_barra: str,
    *,
    subtitulo: Optional[str] = None,
    decimales: int = 2,
    maximo: Optional[float] = None,
    solo_triangulo_inferior: bool = False,
    etiqueta_x: Optional[str] = None,
    etiqueta_y: Optional[str] = None,
    tamano_celda: float = 0.42,
    fuente: float = 7.0,
) -> Figure:
    """Mapa de calor con escala secuencial de un solo tono y valores rotulados."""
    if solo_triangulo_inferior:
        # La primera fila y la última columna del triángulo quedan vacías: se omiten.
        matriz = matriz.iloc[1:, :-1]
    valores = matriz.to_numpy(dtype="float64")
    if solo_triangulo_inferior:
        valores = np.where(np.tril(np.ones_like(valores, dtype=bool)), valores, np.nan)
    maximo = maximo if maximo is not None else np.nanmax(valores)

    filas, columnas = valores.shape
    figura, eje = plt.subplots(
        figsize=(tamano_celda * columnas + 3.2, tamano_celda * filas + 2.0), layout="constrained"
    )
    imagen = eje.imshow(valores, cmap=RAMPA_AZUL, vmin=0, vmax=maximo, aspect="auto")
    for fila in range(filas):
        for columna in range(columnas):
            valor = valores[fila, columna]
            if np.isnan(valor):
                continue
            eje.text(
                columna,
                fila,
                numero(valor, decimales),
                ha="center",
                va="center",
                fontsize=fuente,
                color="#ffffff" if valor > 0.55 * maximo else TINTA,
            )
    etiquetas_x = [str(c) for c in matriz.columns]
    if max(len(etiqueta) for etiqueta in etiquetas_x) > 3:
        eje.set_xticks(np.arange(columnas), labels=etiquetas_x, rotation=45, ha="right", rotation_mode="anchor")
    else:
        eje.set_xticks(np.arange(columnas), labels=etiquetas_x)
    eje.set_yticks(np.arange(filas), labels=[str(f) for f in matriz.index])
    eje.tick_params(axis="both", length=0)
    for borde in eje.spines.values():
        borde.set_visible(False)
    # Separación de 2 px entre celdas con el color de la superficie.
    eje.set_xticks(np.arange(-0.5, columnas, 1), minor=True)
    eje.set_yticks(np.arange(-0.5, filas, 1), minor=True)
    eje.grid(which="minor", color=SUPERFICIE, linewidth=1.5)
    eje.tick_params(which="minor", length=0)
    if etiqueta_x:
        eje.set_xlabel(etiqueta_x)
    if etiqueta_y:
        eje.set_ylabel(etiqueta_y)
    barra = figura.colorbar(imagen, ax=eje, shrink=0.6, pad=0.02)
    barra.set_label(etiqueta_barra, fontsize=8)
    barra.outline.set_visible(False)
    barra.ax.tick_params(length=0, labelsize=7.5)
    _titular(figura, titulo, subtitulo)
    return figura


def histograma_de_grupos(tasas: pd.Series, tasa_base: float, titulo: str, subtitulo: str, etiqueta_y: str) -> Figure:
    """Distribución de la tasa de bajo desempeño entre grupos (colegios)."""
    figura, eje = plt.subplots(figsize=(7.5, 3.4), layout="constrained")
    eje.hist(tasas, bins=np.arange(0, 105, 5), color=AZUL, edgecolor=SUPERFICIE, linewidth=1, zorder=2)
    eje.axvline(tasa_base, color=TINTA_SECUNDARIA, linewidth=1, zorder=3)
    eje.annotate(
        f"Tasa base {numero(tasa_base)} %",
        xy=(tasa_base, 1),
        xycoords=("data", "axes fraction"),
        xytext=(5, -4),
        textcoords="offset points",
        va="top",
        fontsize=8,
        color=TINTA_SECUNDARIA,
    )
    eje.yaxis.grid(True)
    eje.set_axisbelow(True)
    eje.spines["left"].set_visible(False)
    eje.tick_params(axis="both", length=0)
    eje.set_xlim(0, 100)
    eje.set_xlabel("Estudiantes del colegio con bajo desempeño (%)")
    eje.set_ylabel(etiqueta_y)
    _titular(figura, titulo, subtitulo)
    return figura
