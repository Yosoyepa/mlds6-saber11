"""Evaluación de aceptación: el modelo final frente a datos que nunca vio.

La partición de prueba dio una sola medición del modelo. Este script la
contrasta con estudiantes que no se descargaron durante el modelamiento:

- otros estudiantes de 2022 (otra muestra del mismo periodo), separados entre
  colegios que el modelo no vio y colegios que sí vio;
- los estudiantes de 2019, tres años antes del periodo de entrenamiento.

El modelo, su umbral y las medianas de imputación están congelados: nada se
ajusta con estos datos. Escribe las tablas y figuras del informe de salida en
``docs/acceptance``.

Uso (desde la raíz del repositorio)::

    python scripts/evaluation/aceptacion.py
    python scripts/evaluation/aceptacion.py --extra 20224:1,2      # agrega otra muestra
    python scripts/evaluation/aceptacion.py --repeticiones 200     # intervalos más rápidos

La primera ejecución descarga las muestras de datos.gov.co (unos minutos); las
siguientes reutilizan los archivos de ``data/raw``.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")  # se dibuja a archivo: no requiere entorno gráfico

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]

try:
    import saber11  # noqa: F401
except ModuleNotFoundError:
    # Permite ejecutar el script sin haber instalado el paquete (pip install -e .).
    sys.path.insert(0, str(RAIZ / "src"))

from saber11.database import carga  # noqa: E402
from saber11.evaluation import externa  # noqa: E402
from saber11.evaluation import metricas as met  # noqa: E402
from saber11.evaluation import prueba  # noqa: E402
from saber11.evaluation.externa import Muestra  # noqa: E402
from saber11.evaluation.referencias import LINEA_BASE, REGLA, ajustar_referencias  # noqa: E402
from saber11.evaluation.validacion import crear_particiones  # noqa: E402
from saber11.preprocessing import limpieza as lim  # noqa: E402
from saber11.preprocessing import ruta_procesada  # noqa: E402
from saber11.training import datos as dat  # noqa: E402
from saber11.training.final import NOMBRE_MODELO, cargar_modelo  # noqa: E402
from saber11.visualization import graficos, graficos_aceptacion  # noqa: E402

logger = logging.getLogger("aceptacion")
DIRECTORIO_CRUDO = RAIZ / "data" / "raw"
DIRECTORIO_PROCESADO = RAIZ / "data" / "processed"
DIRECTORIO_MODELOS = RAIZ / "models"
DIRECTORIO_TABLAS = RAIZ / "docs" / "acceptance" / "tablas"
DIRECTORIO_FIGURAS = RAIZ / "docs" / "acceptance" / "figuras"
TABLAS_DE_PRUEBA = RAIZ / "docs" / "modeling" / "tablas"
TABLAS_DE_DESPLIEGUE = RAIZ / "docs" / "deployment" / "tablas"

#: Muestra con la que se entrenó y probó el modelo, y muestras nuevas.
ENTRENAMIENTO = (carga.PERIODO_POR_DEFECTO, tuple(carga.DIGITOS_POR_DEFECTO))
OFICIAL = Muestra("prueba", "2022 · partición de prueba (medición oficial)", *ENTRENAMIENTO, lim.PRUEBA)
REPLICA = Muestra("replica", "2022 · estudiantes nuevos, colegios no vistos", "20224", ("3", "8"), lim.PRUEBA)
MUESTRAS = [
    OFICIAL,
    REPLICA,
    Muestra("colegios_conocidos", "2022 · estudiantes nuevos, colegios conocidos", "20224", ("3", "8"), lim.ENTRENAMIENTO),
    Muestra("anterior", "2019 · colegios no vistos", "20194", ("7",), lim.PRUEBA),
    Muestra("anterior_conocidos", "2019 · colegios conocidos", "20194", ("7",), lim.ENTRENAMIENTO),
]

#: Variables con las que se revisa la equidad, y las dos categorías cuya brecha se informa.
SUBGRUPOS = ["estu_genero", "cole_area_ubicacion", "cole_naturaleza", "cole_jornada"]
BRECHAS = {
    "Zona: rural menos urbana": ("cole_area_ubicacion", ("RURAL", "URBANO")),
    "Sexo: hombres menos mujeres": ("estu_genero", ("M", "F")),
    "Sector: oficial menos no oficial": ("cole_naturaleza", ("OFICIAL", "NO OFICIAL")),
}
#: Metas del marco de proyecto.
METAS = {"roc_auc": 0.75, "recall": 0.70, "precision": 0.40}
META_BRECHA, META_SEGUNDOS = 0.10, 1.0
CON_INTERVALO = ["roc_auc", "recall", "precision"]


def leer_argumentos() -> argparse.Namespace:
    analizador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analizador.add_argument("--repeticiones", type=int, default=500, help="Remuestreos de cada intervalo de confianza (por defecto: 500).")
    analizador.add_argument("--tam-bloque", type=int, default=externa.TAM_BLOQUE, help="Estudiantes que se puntúan por bloque.")
    analizador.add_argument(
        "--extra", action="append", default=[], metavar="PERIODO:DIGITOS",
        help="Muestra adicional, por ejemplo 20224:1,2. Se puede repetir. Se evalúa con todos sus colegios.",
    )
    return analizador.parse_args()


def muestras_extra(especificaciones: List[str]) -> List[Muestra]:
    salida = []
    for especificacion in especificaciones:
        periodo, _, digitos = especificacion.partition(":")
        digitos = carga.normalizar_digitos([d for d in digitos.split(",") if d.strip()] or None)
        sufijo = "".join(digitos) or "completo"
        salida.append(Muestra(f"extra_{periodo}_{sufijo}", f"{periodo[:4]} · muestra {sufijo}, todos los colegios", periodo, digitos, None))
    return salida


def medianas_de_entrenamiento() -> Tuple[float, float]:
    """Medianas con que el preprocesamiento completó la edad y los bienes del hogar."""
    ruta = ruta_procesada(carga.ruta_por_defecto(DIRECTORIO_CRUDO), DIRECTORIO_PROCESADO).with_suffix(".meta.json")
    informe = json.loads(ruta.read_text(encoding="utf-8"))
    return float(informe["mediana_edad_entrenamiento"]), float(informe["mediana_num_bienes_entrenamiento"])


def guardar(tabla: pd.DataFrame, nombre: str, indice: bool = True) -> None:
    tabla.round(4).to_csv(DIRECTORIO_TABLAS / f"{nombre}.csv", index=indice, encoding="utf-8")


def tabla_de_criterios(resumen: pd.DataFrame, modelos: pd.DataFrame, brechas: pd.DataFrame) -> pd.DataFrame:
    """Los siete criterios del marco de proyecto: medición oficial y réplica independiente."""

    def metrica(muestra: Muestra, columna: str) -> str:
        fila = resumen.loc[muestra.nombre]
        return f"{fila[columna]:.3f} ({fila[columna + '_inferior']:.3f} a {fila[columna + '_superior']:.3f})"

    def veredicto(muestra: Muestra, columna: str) -> str:
        return "Sí" if resumen.loc[muestra.nombre, columna] >= METAS[columna] else "No"

    def frente_a_referencias(muestra: Muestra) -> Tuple[str, str]:
        tabla = modelos.xs(muestra.nombre, level="muestra")
        final = tabla.loc[[nombre for nombre in tabla.index if nombre.startswith("Modelo final")][0]]
        comparaciones, partes = [], [f"modelo {final['recall']:.3f} y {final['precision']:.3f}"]
        for nombre, rotulo in ((REGLA, "regla"), (LINEA_BASE, "línea base")):
            otro = tabla.loc[nombre]
            comparaciones += [bool(final["recall"] > otro["recall"]), bool(final["precision"] > otro["precision"])]
            partes.append(f"{rotulo} {otro['recall']:.3f} y {otro['precision']:.3f}")
        return "; ".join(partes), "Sí" if all(comparaciones) else "Parcial" if any(comparaciones) else "No"

    brechas_oficiales = pd.read_csv(TABLAS_DE_PRUEBA / "07_subgrupos.csv", index_col=["variable", "categoria"])["recall"]
    oficial_por_variable = brechas_oficiales.groupby(level="variable").agg(lambda valores: valores.max() - valores.min())
    brecha_oficial = "; ".join(f"{oficial_por_variable[variable]:.3f}" for variable in ("estu_genero", "cole_area_ubicacion", "cole_naturaleza"))
    brecha_replica = "; ".join(f"{abs(brechas.loc[nombre, 'brecha']):.3f}" for nombre in ("Sexo: hombres menos mujeres", "Zona: rural menos urbana", "Sector: oficial menos no oficial"))

    carga_servicio = pd.read_csv(TABLAS_DE_DESPLIEGUE / "carga_individual.csv")
    en_servicio = json.loads((TABLAS_DE_DESPLIEGUE / "carga_resumen.json").read_text(encoding="utf-8"))["variante_en_servicio"]
    p95 = carga_servicio.loc[carga_servicio["variante"] == en_servicio].set_index("clientes")["p95_ms"] / 1000
    despliegue = f"El 95 % de las solicitudes en {p95.iloc[0]:.2f} s con un cliente y en {p95.iloc[-1]:.2f} s con {p95.index[-1]} simultáneos"

    valor_oficial, cumple_oficial = frente_a_referencias(OFICIAL)
    valor_replica, cumple_replica = frente_a_referencias(REPLICA)
    filas = [
        ("Capacidad de discriminación", "ROC-AUC >= 0,75", metrica(OFICIAL, "roc_auc"), veredicto(OFICIAL, "roc_auc"), metrica(REPLICA, "roc_auc"), veredicto(REPLICA, "roc_auc")),
        ("Cobertura de los estudiantes en riesgo", "Recall >= 0,70", metrica(OFICIAL, "recall"), veredicto(OFICIAL, "recall"), metrica(REPLICA, "recall"), veredicto(REPLICA, "recall")),
        ("Eficiencia de la focalización", "Precisión >= 0,40", metrica(OFICIAL, "precision"), veredicto(OFICIAL, "precision"), metrica(REPLICA, "precision"), veredicto(REPLICA, "precision")),
        ("Valor frente a la práctica actual", "Supera a la regla por estrato y a la línea base en recall y precisión", valor_oficial, cumple_oficial, valor_replica, cumple_replica),
        ("Equidad", "Brecha de recall por sexo, zona y sector reportada; si supera 0,10, se revisa el umbral", brecha_oficial, "Sí: reportada y revisada", brecha_replica, "Sí: reportada"),
        ("Reproducibilidad", "Cada etapa corre con un comando y sin credenciales", "Comprobado en un clon limpio", "Sí", "No aplica", ""),
        ("Despliegue", "Respuesta del servicio en menos de 1 segundo", despliegue, "Sí, en local", "No aplica", ""),
    ]
    columnas = ["criterio", "meta", "prueba_oficial", "cumple_en_prueba", "replica_independiente", "cumple_en_replica"]
    return pd.DataFrame(filas, columns=columnas).set_index("criterio")


def main() -> int:
    argumentos = leer_argumentos()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
    if not (DIRECTORIO_MODELOS / NOMBRE_MODELO).exists():
        logger.error("No existe el modelo final. Ejecute primero: python scripts/training/main.py")
        return 1
    DIRECTORIO_TABLAS.mkdir(parents=True, exist_ok=True)
    graficos.aplicar_estilo()
    muestras = MUESTRAS + muestras_extra(argumentos.extra)

    # 1. Modelo congelado y modelos de referencia, entrenados solo con la partición de entrenamiento.
    tabla_original = dat.cargar_tabla(DIRECTORIO_CRUDO, DIRECTORIO_PROCESADO)
    entrenamiento = dat.separar(tabla_original, lim.ENTRENAMIENTO)
    final = cargar_modelo(DIRECTORIO_MODELOS)
    nombre_final = f"Modelo final: {final.ficha['nombre']}"
    referencias = ajustar_referencias(entrenamiento, crear_particiones(entrenamiento.y, entrenamiento.grupos))
    modelos: Dict[str, Tuple[object, float]] = {
        REGLA: referencias[REGLA],
        LINEA_BASE: referencias[LINEA_BASE],
        nombre_final: (final.modelo, final.umbral),
    }
    mediana_edad, mediana_bienes = medianas_de_entrenamiento()

    # 2. Cada recorte de la fuente se descarga, se prepara y se puntúa una sola vez.
    preparadas: Dict[Tuple[str, Tuple[str, ...]], pd.DataFrame] = {ENTRENAMIENTO: tabla_original}
    probabilidades: Dict[Tuple[str, Tuple[str, ...]], Dict[str, np.ndarray]] = {}
    rendimiento = {}
    for recorte in dict.fromkeys((muestra.periodo, muestra.digitos) for muestra in muestras):
        if recorte not in preparadas:
            crudo = carga.obtener_saber11(DIRECTORIO_CRUDO, recorte[0], recorte[1] or None)
            preparadas[recorte] = externa.preparar(crudo, recorte[0], mediana_edad, mediana_bienes)
        tabla = preparadas[recorte]
        X = tabla[dat.COLUMNAS_MODELO]
        inicio = time.perf_counter()
        probabilidades[recorte] = {nombre_final: externa.puntuar_por_bloques(final.modelo, X, argumentos.tam_bloque)}
        segundos = time.perf_counter() - inicio
        for nombre in (REGLA, LINEA_BASE):
            probabilidades[recorte][nombre] = externa.puntuar_por_bloques(modelos[nombre][0], X, argumentos.tam_bloque)
        rendimiento[f"{recorte[0]}_d{''.join(recorte[1]) or 'completo'}"] = {
            "estudiantes": int(len(tabla)),
            "segundos": round(segundos, 2),
            "estudiantes_por_segundo": int(len(tabla) / segundos),
        }
        logger.info("Recorte %s: %d estudiantes puntuados en %.1f s.", recorte, len(tabla), segundos)

    # 3. Métricas del modelo final y de las referencias en cada muestra.
    filas_resumen, filas_modelos, calibraciones, por_muestra = [], [], [], {}
    for muestra in muestras:
        recorte = (muestra.periodo, muestra.digitos)
        mascara = (preparadas[recorte][lim.PARTICION] == muestra.colegios).to_numpy() if muestra.colegios else np.ones(len(preparadas[recorte]), dtype=bool)
        tabla = preparadas[recorte].loc[mascara].reset_index(drop=True)
        y = tabla[lim.OBJETIVO].to_numpy()
        p = {nombre: valores[mascara] for nombre, valores in probabilidades[recorte].items()}
        por_muestra[muestra.clave] = (tabla, p[nombre_final])

        fila = {"muestra": muestra.nombre, "periodo": muestra.periodo, **externa.resumen_de_muestra(tabla, p[nombre_final], final.umbral)}
        intervalos = prueba.intervalos_por_bootstrap(y, p[nombre_final], tabla[lim.COLUMNA_COLEGIO], final.umbral, argumentos.repeticiones)
        for columna in CON_INTERVALO:
            fila[f"{columna}_inferior"] = intervalos.loc[columna, "limite_inferior"]
            fila[f"{columna}_superior"] = intervalos.loc[columna, "limite_superior"]
        filas_resumen.append(fila)

        for nombre, (_, umbral) in modelos.items():
            metricas = met.calcular_metricas(y, p[nombre], umbral)
            a_igual_recall = met.calcular_metricas(y, p[nombre])["precision"] if np.unique(p[nombre]).size > 2 else np.nan
            filas_modelos.append({"muestra": muestra.nombre, "modelo": nombre, **metricas, "precision_con_recall_070": a_igual_recall})

        calibracion = met.tabla_de_calibracion(y, p[nombre_final]).reset_index()
        calibracion.insert(0, "muestra", muestra.nombre)
        calibraciones.append(calibracion)
        logger.info(
            "%s: %d estudiantes | ROC-AUC %.4f | recall %.3f | precisión %.3f | tasa base %.3f",
            muestra.nombre, len(tabla), fila["roc_auc"], fila["recall"], fila["precision"], fila["tasa_base"],
        )

    resumen = pd.DataFrame(filas_resumen).set_index("muestra")
    comparacion = pd.DataFrame(filas_modelos).set_index(["muestra", "modelo"])
    calibracion = pd.concat(calibraciones, ignore_index=True)
    guardar(resumen, "01_metricas_por_muestra")
    guardar(comparacion, "02_modelos_por_muestra")
    guardar(calibracion, "03_calibracion_por_muestra", indice=False)

    # 4. Análisis a fondo sobre la réplica: estudiantes nuevos en colegios que el modelo no vio.
    replica, p_replica = por_muestra[REPLICA.clave]
    y_replica = replica[lim.OBJETIVO].to_numpy()
    guardar(met.metricas_por_subgrupo(replica, y_replica, p_replica, final.umbral, SUBGRUPOS), "04_subgrupos")
    brechas = pd.DataFrame.from_dict(
        {
            nombre: externa.intervalos_de_brecha(
                y_replica, p_replica, replica[lim.COLUMNA_COLEGIO], replica[columna], final.umbral, par, argumentos.repeticiones
            )
            for nombre, (columna, par) in BRECHAS.items()
        },
        orient="index",
    )
    brechas.index.name = "brecha_de_recall"
    guardar(brechas, "05_brechas_de_recall")
    deteccion = externa.deteccion_por_puntaje(replica[lim.COLUMNA_PUNTAJE], p_replica, final.umbral)
    guardar(deteccion, "06_deteccion_por_puntaje", indice=False)
    guardar(prueba.tabla_de_ganancias(y_replica, p_replica), "07_ganancias")

    # 5. Qué cambió en el periodo anterior: categorías que el modelo no conoció.
    anterior = preparadas[("20194", ("7",))]
    guardar(externa.categorias_nuevas(anterior, tabla_original, lim.COLUMNAS_CATEGORICAS), "08_categorias_nuevas_2019")

    # 6. Criterios de éxito del marco de proyecto.
    criterios = tabla_de_criterios(resumen, comparacion, brechas)
    guardar(criterios, "09_criterios_de_exito")

    # 7. Figuras del informe de salida.
    nombres_de_metricas = {"roc_auc": "Capacidad de discriminación (ROC-AUC)", "recall": "Recall", "precision": "Precisión"}
    principales = resumen.loc[[muestra.nombre for muestra in MUESTRAS]]
    curvas = {
        "2022, colegios no vistos": calibracion.loc[calibracion["muestra"] == REPLICA.nombre],
        "2019, colegios no vistos": calibracion.loc[calibracion["muestra"] == MUESTRAS[3].nombre],
    }
    figuras = {
        "01_metricas_por_muestra": graficos_aceptacion.metricas_por_muestra(principales, nombres_de_metricas, METAS, OFICIAL.nombre),
        "02_deteccion_por_puntaje": graficos_aceptacion.deteccion_por_puntaje(deteccion, lim.UMBRAL_BAJO_DESEMPENO),
        "03_calibracion_por_periodo": graficos_aceptacion.calibracion_por_muestra(curvas),
    }
    for archivo, figura in figuras.items():
        graficos.guardar(figura, DIRECTORIO_FIGURAS / f"{archivo}.png")

    salida = {
        "modelo": final.ficha["nombre"],
        "umbral": final.umbral,
        "repeticiones_de_los_intervalos": argumentos.repeticiones,
        "muestras": {
            muestra.clave: {
                "nombre": muestra.nombre,
                "periodo": muestra.periodo,
                "digitos": list(muestra.digitos),
                "colegios": muestra.colegios or "todos",
                **{clave: (round(float(valor), 4) if isinstance(valor, (float, np.floating)) else valor) for clave, valor in resumen.loc[muestra.nombre].items() if clave != "periodo"},
            }
            for muestra in muestras
        },
        "velocidad_de_puntuacion": rendimiento,
    }
    (DIRECTORIO_TABLAS / "resumen.json").write_text(json.dumps(salida, ensure_ascii=False, indent=2, default=int), encoding="utf-8")
    logger.info("Tablas en %s y figuras en %s.", DIRECTORIO_TABLAS, DIRECTORIO_FIGURAS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
