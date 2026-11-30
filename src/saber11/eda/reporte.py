"""Secciones del análisis exploratorio.

Cada función ``seccion_*`` calcula las tablas y dibuja las figuras de una
sección del reporte de datos (``docs/data/data_summary.md``) y las devuelve en
un objeto ``Seccion``. El script ``scripts/eda/main.py`` las guarda en disco y
el notebook ``scripts/eda/analisis_exploratorio.ipynb`` las muestra, de modo
que ambos producen exactamente los mismos resultados.

Convención: la calidad de los datos se analiza sobre los datos cargados
(antes del preprocesamiento) y la relación con la variable objetivo se analiza
solo con la partición de entrenamiento, para no mirar el conjunto de prueba.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict

import pandas as pd
from matplotlib.figure import Figure

from saber11.eda import estadisticas as est
from saber11.preprocessing import limpieza as lim
from saber11.visualization import graficos as graf

# --------------------------------------------------------------------------
# Nombres para mostrar
# --------------------------------------------------------------------------
NOMBRES = {
    "estu_genero": "Sexo",
    "estu_tipodocumento": "Tipo de documento",
    "estu_nacionalidad": "Nacionalidad",
    "estu_privado_libertad": "Privado de la libertad",
    "estu_reside_mcpio_colegio": "Vive en el municipio del colegio",
    "estu_fechanacimiento": "Fecha de nacimiento",
    "edad": "Edad",
    "edad_grupo": "Edad (grupos)",
    "fami_estratovivienda": "Estrato de la vivienda",
    "fami_educacionmadre": "Educación de la madre",
    "fami_educacionpadre": "Educación del padre",
    "fami_personashogar": "Personas en el hogar",
    "fami_cuartoshogar": "Cuartos del hogar",
    "fami_tieneinternet": "Tiene internet",
    "fami_tienecomputador": "Tiene computador",
    "fami_tienelavadora": "Tiene lavadora",
    "fami_tieneautomovil": "Tiene automóvil",
    "fami_num_bienes": "Número de bienes del hogar",
    "cole_naturaleza": "Sector del colegio",
    "cole_area_ubicacion": "Zona del colegio",
    "cole_calendario": "Calendario",
    "cole_caracter": "Carácter del colegio",
    "cole_genero": "Género del colegio",
    "cole_jornada": "Jornada",
    "cole_bilingue": "Colegio bilingüe",
    "cole_sede_principal": "Sede principal",
    "cole_depto_ubicacion": "Departamento del colegio",
    "desemp_ingles": "Nivel de inglés",
    "punt_ingles": "Inglés",
    "punt_matematicas": "Matemáticas",
    "punt_lectura_critica": "Lectura crítica",
    "punt_sociales_ciudadanas": "Sociales y ciudadanas",
    "punt_c_naturales": "Ciencias naturales",
    "punt_global": "Puntaje global",
}

PRUEBAS = {
    columna: NOMBRES[columna]
    for columna in ["punt_lectura_critica", "punt_matematicas", "punt_ingles", "punt_c_naturales", "punt_sociales_ciudadanas"]
}

ETIQUETAS_CORTAS = {
    "Secundaria (Bachillerato) incompleta": "Secundaria incompleta",
    "Secundaria (Bachillerato) completa": "Secundaria completa",
    "Técnica o tecnológica incompleta": "Técnica o tecnol. incompleta",
    "Técnica o tecnológica completa": "Técnica o tecnol. completa",
    "Educación profesional incompleta": "Profesional incompleta",
    "Educación profesional completa": "Profesional completa",
    "TÉCNICO/ACADÉMICO": "TÉCNICO Y ACADÉMICO",
}

CORTES_EDAD = [0, 16, 17, 18, 20, 200]
ETIQUETAS_EDAD = ["14 a 16", "17", "18", "19 a 20", "21 o más"]
MINIMO_ESTUDIANTES_POR_COLEGIO = 10
MINIMO_ESTUDIANTES_POR_DEPARTAMENTO = 50


@dataclass
class Seccion:
    """Tablas y figuras de una sección del análisis."""

    tablas: Dict[str, pd.DataFrame] = field(default_factory=dict)
    figuras: Dict[str, Figure] = field(default_factory=dict)
    resumen: Dict[str, object] = field(default_factory=dict)


def _entrenamiento(procesados: pd.DataFrame) -> pd.DataFrame:
    return procesados.loc[procesados[lim.PARTICION] == lim.ENTRENAMIENTO]


def _tasa_base(datos: pd.DataFrame) -> float:
    return float(datos[lim.OBJETIVO].mean() * 100)


def _con_grupo_de_edad(datos: pd.DataFrame) -> pd.DataFrame:
    """Agrega la edad por grupos y el número de bienes como categoría."""
    datos = datos.copy()
    datos["edad_grupo"] = est.discretizar(datos["edad"], CORTES_EDAD, ETIQUETAS_EDAD)
    datos["fami_num_bienes"] = datos["fami_num_bienes"].astype(str)
    return datos


# --------------------------------------------------------------------------
# 1. Resumen general
# --------------------------------------------------------------------------
def seccion_general(crudos: pd.DataFrame, procesados: pd.DataFrame) -> Seccion:
    """Dimensiones, tipos de variable y particiones."""
    seccion = Seccion()
    seccion.tablas["perfil_datos_cargados"] = est.perfil_columnas(crudos)
    seccion.tablas["perfil_datos_procesados"] = est.perfil_columnas(procesados)
    seccion.tablas["resumen_numerico"] = est.resumen_numerico(
        crudos.assign(edad=lim.calcular_edad(crudos["estu_fechanacimiento"])),
        [*PRUEBAS, "punt_global", "edad"],
    )

    particiones = procesados.groupby(lim.PARTICION).agg(
        estudiantes=(lim.LLAVE, "size"),
        colegios=(lim.COLUMNA_COLEGIO, "nunique"),
        tasa_bajo_desempeno=(lim.OBJETIVO, "mean"),
        puntaje_global_medio=(lim.COLUMNA_PUNTAJE, "mean"),
    )
    particiones["estudiantes_pct"] = (particiones["estudiantes"] / len(procesados) * 100).round(2)
    particiones["tasa_bajo_desempeno"] = (particiones["tasa_bajo_desempeno"] * 100).round(2)
    particiones["puntaje_global_medio"] = particiones["puntaje_global_medio"].round(2)
    seccion.tablas["particiones"] = particiones

    seccion.resumen = {
        "filas_cargadas": int(len(crudos)),
        "columnas_cargadas": int(crudos.shape[1]),
        "filas_procesadas": int(len(procesados)),
        "columnas_procesadas": int(procesados.shape[1]),
        "tipos_cargados": crudos.dtypes.astype(str).value_counts().to_dict(),
    }
    return seccion


# --------------------------------------------------------------------------
# 2. Calidad de los datos
# --------------------------------------------------------------------------
def seccion_calidad(crudos: pd.DataFrame, filas_archivo_crudo: int) -> Seccion:
    """Faltantes, duplicados, valores inválidos y extremos."""
    seccion = Seccion()
    perfil = est.perfil_columnas(crudos)
    objetivo = lim.construir_objetivo(crudos[lim.COLUMNA_PUNTAJE])
    tasa_base = float(objetivo.mean() * 100)

    seccion.figuras["01_faltantes"] = graf.grafico_faltantes(perfil, NOMBRES)

    relevantes = perfil.index[perfil["faltantes_pct"] >= 1].tolist()
    faltantes_objetivo = est.faltantes_frente_al_objetivo(crudos, relevantes, objetivo)
    seccion.tablas["faltantes_frente_al_objetivo"] = faltantes_objetivo
    seccion.figuras["02_faltantes_objetivo"] = graf.grafico_faltantes_objetivo(faltantes_objetivo, tasa_base, NOMBRES)

    # Patrón de no respuesta del cuestionario socioeconómico.
    columnas_hogar = [c for c in crudos.columns if c.startswith("fami_")]
    sin_responder = crudos[columnas_hogar].isna().sum(axis=1).rename("preguntas_sin_responder")
    patron = objetivo.groupby(sin_responder).agg(estudiantes="size", tasa_bajo_desempeno="mean")
    patron["estudiantes_pct"] = (patron["estudiantes"] / len(crudos) * 100).round(2)
    patron["tasa_bajo_desempeno"] = (patron["tasa_bajo_desempeno"] * 100).round(2)
    seccion.tablas["patron_no_respuesta_hogar"] = patron[["estudiantes", "estudiantes_pct", "tasa_bajo_desempeno"]]

    # Edades fuera del rango verosímil.
    edad = lim.calcular_edad(crudos["estu_fechanacimiento"])
    seccion.tablas["edades_invalidas"] = pd.DataFrame(
        {
            "estudiantes": {
                "Sin fecha de nacimiento": int(edad.isna().sum()),
                f"Menor de {lim.EDAD_MINIMA} años": int((edad < lim.EDAD_MINIMA).sum()),
                f"Mayor de {lim.EDAD_MAXIMA} años": int((edad > lim.EDAD_MAXIMA).sum()),
            }
        }
    )

    # Puntajes en cero: posibles pruebas no respondidas.
    ceros = pd.Series({columna: int((crudos[columna] == 0).sum()) for columna in [*PRUEBAS, "punt_global"]})
    seccion.tablas["puntajes_en_cero"] = ceros.rename("estudiantes").to_frame()

    seccion.resumen = {
        "filas_archivo_crudo": int(filas_archivo_crudo),
        "duplicados_exactos": int(filas_archivo_crudo - len(crudos)),
        "llaves_repetidas": int(crudos[lim.LLAVE].duplicated().sum()),
        "variables_con_faltantes": int((perfil["faltantes"] > 0).sum()),
        "celdas_faltantes_pct": round(float(crudos.isna().to_numpy().mean() * 100), 2),
        "filas_completas_pct": round(float(crudos.notna().all(axis=1).mean() * 100), 2),
        "sin_cuestionario_hogar": int((sin_responder == len(columnas_hogar)).sum()),
        "resultados_no_publicados": int((crudos["estu_estadoinvestigacion"] != lim.ESTADO_VALIDO).sum()),
        "tasa_base_datos_cargados": round(tasa_base, 2),
    }
    return seccion


# --------------------------------------------------------------------------
# 3. Variable objetivo
# --------------------------------------------------------------------------
def seccion_objetivo(crudos: pd.DataFrame, procesados: pd.DataFrame) -> Seccion:
    """Distribución del puntaje global, de la clase y de los puntajes por prueba."""
    seccion = Seccion()
    puntaje = procesados[lim.COLUMNA_PUNTAJE]

    seccion.figuras["03_puntaje_global"] = graf.histograma_puntaje(puntaje, lim.UMBRAL_BAJO_DESEMPENO)
    seccion.figuras["04_puntajes_por_prueba"] = graf.cajas_de_puntajes(crudos, PRUEBAS)

    clases = procesados[lim.OBJETIVO].map({1: "1 - Bajo desempeño", 0: "0 - Resto"})
    seccion.tablas["distribucion_objetivo"] = est.distribucion_categorica(clases.rename(lim.OBJETIVO)).sort_index()

    columnas = [*PRUEBAS, "punt_global"]
    correlacion = crudos[columnas].corr(method="pearson").round(3)
    seccion.tablas["correlacion_puntajes"] = correlacion
    nombres = [NOMBRES[c] for c in columnas]
    seccion.figuras["05_correlacion_puntajes"] = graf.mapa_de_calor(
        correlacion.set_axis(nombres, axis=0).set_axis(nombres, axis=1),
        "Correlación entre los puntajes",
        "Correlación de Pearson",
        subtitulo="Los puntajes están muy correlacionados entre sí: son resultados del mismo examen, no predictoras.",
        maximo=1,
        solo_triangulo_inferior=True,
        tamano_celda=0.62,
        fuente=8,
    )

    seccion.resumen = {
        "umbral": lim.UMBRAL_BAJO_DESEMPENO,
        "tasa_bajo_desempeno_pct": round(_tasa_base(procesados), 2),
        "puntaje_global_media": round(float(puntaje.mean()), 2),
        "puntaje_global_mediana": float(puntaje.median()),
        "puntaje_global_desv_est": round(float(puntaje.std()), 2),
        "puntaje_global_asimetria": round(float(puntaje.skew()), 3),
        "razon_de_clases": round(float((1 - procesados[lim.OBJETIVO].mean()) / procesados[lim.OBJETIVO].mean()), 2),
    }
    return seccion


# --------------------------------------------------------------------------
# 4. Variables individuales
# --------------------------------------------------------------------------
def seccion_variables(procesados: pd.DataFrame) -> Seccion:
    """Distribución de cada predictora y su relación con el objetivo."""
    seccion = Seccion()
    datos = _con_grupo_de_edad(_entrenamiento(procesados))
    tasa_base = _tasa_base(datos)

    tablas = {
        columna: est.tasa_por_categoria(datos, columna, lim.OBJETIVO, lim.ORDEN_CATEGORIAS.get(columna))
        for columna in [*lim.COLUMNAS_CATEGORICAS, "fami_num_bienes", "edad_grupo"]
    }
    tablas["fami_num_bienes"] = tablas["fami_num_bienes"].sort_index()
    tablas["edad_grupo"] = tablas["edad_grupo"].loc[ETIQUETAS_EDAD]
    seccion.tablas["tasas_por_categoria"] = pd.concat(tablas, names=["variable", "categoria"])

    def panel(columnas, titulo, n_columnas=3):
        return graf.panel_de_tasas(
            {NOMBRES[c]: tablas[c] for c in columnas}, tasa_base, titulo, columnas=n_columnas, etiquetas=ETIQUETAS_CORTAS
        )

    # Edad año a año (los mayores de 24 se agrupan).
    edad = datos["edad"].clip(upper=25).map(lambda valor: "25 o más" if valor == 25 else str(int(valor)))
    orden_edad = [str(valor) for valor in range(lim.EDAD_MINIMA, 25)] + ["25 o más"]
    tabla_edad = est.tasa_por_categoria(datos.assign(edad_anios=edad), "edad_anios", lim.OBJETIVO, orden_edad)
    tabla_edad.index.name = "edad"
    seccion.tablas["tasa_por_edad"] = tabla_edad
    seccion.figuras["06_edad"] = graf.grafico_edad(tabla_edad, tasa_base)

    # Primero las variables ordinales y después las binarias, para que cada
    # fila del panel tenga variables con un número parecido de categorías.
    ordinales = [c for c in lim.CATEGORICAS_HOGAR if c not in lim.COLUMNAS_BIENES]
    seccion.figuras["07_hogar"] = panel(
        [*ordinales, "fami_num_bienes", *lim.COLUMNAS_BIENES],
        "Hogar: bajo desempeño según el cuestionario socioeconómico",
    )
    colegio = [c for c in lim.CATEGORICAS_COLEGIO if c != "cole_depto_ubicacion"]
    seccion.figuras["08_colegio"] = panel(colegio, "Colegio: bajo desempeño según sus características", n_columnas=4)
    seccion.figuras["09_estudiante"] = panel(
        lim.CATEGORICAS_ESTUDIANTE, "Estudiante: bajo desempeño según sus características"
    )

    departamentos = tablas["cole_depto_ubicacion"]
    departamentos = departamentos.loc[departamentos["n"] >= MINIMO_ESTUDIANTES_POR_DEPARTAMENTO, "tasa"]
    departamentos.index = [str(nombre).title() for nombre in departamentos.index]
    seccion.figuras["10_departamentos"] = graf.barras_ordenadas(
        departamentos,
        "Bajo desempeño por departamento del colegio",
        "Estudiantes con bajo desempeño (%)",
        subtitulo=f"Departamentos con al menos {MINIMO_ESTUDIANTES_POR_DEPARTAMENTO} estudiantes en la muestra de entrenamiento.",
        referencia=tasa_base,
        etiqueta_referencia=f"Tasa base {graf.numero(tasa_base)} %",
    )

    seccion.tablas["resumen_edad_y_bienes"] = est.resumen_numerico(_entrenamiento(procesados), lim.COLUMNAS_NUMERICAS)
    seccion.resumen = {"tasa_base_entrenamiento_pct": round(tasa_base, 2), "filas_entrenamiento": int(len(datos))}
    return seccion


# --------------------------------------------------------------------------
# 5. Ranking de variables
# --------------------------------------------------------------------------
def seccion_ranking(procesados: pd.DataFrame) -> Seccion:
    """Ordena las predictoras por su asociación con el objetivo."""
    seccion = Seccion()
    datos = _con_grupo_de_edad(_entrenamiento(procesados))
    columnas = [*lim.COLUMNAS_CATEGORICAS, "fami_num_bienes", "edad_grupo"]

    ranking = est.ranking_de_variables(datos, columnas, lim.OBJETIVO)
    ranking.insert(0, "nombre", [NOMBRES[variable] for variable in ranking.index])
    seccion.tablas["ranking_de_variables"] = ranking
    seccion.figuras["11_ranking"] = graf.barras_ordenadas(
        ranking.set_index("nombre")["v_cramer"],
        "Asociación de cada variable con el bajo desempeño",
        "V de Cramér (0 = sin asociación, 1 = asociación perfecta)",
        subtitulo="Calculado con la partición de entrenamiento. Mide asociación individual, no efecto causal.",
        decimales=3,
        sufijo="",
    )
    seccion.resumen = {"variables_evaluadas": len(columnas)}
    return seccion


# --------------------------------------------------------------------------
# 6. Relaciones entre variables
# --------------------------------------------------------------------------
def seccion_relaciones(procesados: pd.DataFrame) -> Seccion:
    """Redundancia entre predictoras, efectos combinados y estructura por colegio."""
    seccion = Seccion()
    datos = _con_grupo_de_edad(_entrenamiento(procesados))
    tasa_base = _tasa_base(datos)
    columnas = [c for c in [*lim.COLUMNAS_CATEGORICAS, "fami_num_bienes", "edad_grupo"] if c != "cole_depto_ubicacion"]

    matriz = est.matriz_de_asociacion(datos, columnas)
    seccion.tablas["asociacion_entre_predictoras"] = matriz
    pares = est.pares_mas_asociados(matriz, minimo=0.3)
    seccion.tablas["pares_mas_asociados"] = pares.assign(
        variable_1=pares["variable_1"].map(NOMBRES), variable_2=pares["variable_2"].map(NOMBRES)
    )
    nombres = [NOMBRES[c] for c in columnas]
    seccion.figuras["12_asociacion_predictoras"] = graf.mapa_de_calor(
        matriz.set_axis(nombres, axis=0).set_axis(nombres, axis=1),
        "Asociación entre las variables predictoras",
        "V de Cramér",
        subtitulo="Valores altos indican variables redundantes entre sí.",
        maximo=1,
        solo_triangulo_inferior=True,
        fuente=6.5,
    )

    # Efecto combinado: educación de la madre y bienes del hogar.
    cruce = est.tabla_cruzada_de_tasas(datos, "fami_educacionmadre", "fami_num_bienes", lim.OBJETIVO)
    orden = [nivel for nivel in lim.ORDEN_CATEGORIAS["fami_educacionmadre"] if nivel in cruce["tasa"].index]
    tasas = cruce["tasa"].loc[orden].where(cruce["n"].loc[orden] >= 50)
    seccion.tablas["tasa_educacion_madre_por_bienes"] = tasas
    seccion.tablas["casos_educacion_madre_por_bienes"] = cruce["n"].loc[orden]
    seccion.figuras["13_educacion_madre_bienes"] = graf.mapa_de_calor(
        tasas.dropna(how="all").rename(index=ETIQUETAS_CORTAS),
        "Bajo desempeño según educación de la madre y bienes del hogar",
        "Con bajo desempeño (%)",
        subtitulo="Solo se muestran los cruces con al menos 50 estudiantes.",
        decimales=0,
        etiqueta_x="Número de bienes del hogar (internet, computador, lavadora, automóvil)",
        tamano_celda=0.5,
        fuente=8,
    )

    # Efecto combinado: sector y zona del colegio.
    zona = est.tabla_cruzada_de_tasas(datos, "cole_naturaleza", "cole_area_ubicacion", lim.OBJETIVO)
    seccion.tablas["tasa_sector_por_zona"] = zona["tasa"]
    seccion.tablas["casos_sector_por_zona"] = zona["n"]

    # Estructura por colegio.
    icc = est.correlacion_intraclase(datos, lim.COLUMNA_COLEGIO, lim.OBJETIVO)
    colegios = est.tasas_por_grupo(datos, lim.COLUMNA_COLEGIO, lim.OBJETIVO, minimo=MINIMO_ESTUDIANTES_POR_COLEGIO)
    seccion.tablas["tasa_por_colegio"] = colegios["tasa"].describe().round(2).to_frame("tasa_bajo_desempeno")
    seccion.figuras["14_colegios"] = graf.histograma_de_grupos(
        colegios["tasa"],
        tasa_base,
        "Los colegios difieren mucho entre sí",
        f"Colegios con al menos {MINIMO_ESTUDIANTES_POR_COLEGIO} estudiantes en la muestra de entrenamiento ({len(colegios)} colegios).",
        "Colegios",
    )

    tamanos = datos.groupby(lim.COLUMNA_COLEGIO).size()
    seccion.resumen = {
        "correlacion_intraclase": round(icc, 3),
        "colegios_entrenamiento": int(tamanos.size),
        "mediana_estudiantes_por_colegio": float(tamanos.median()),
        "colegios_con_minimo_de_estudiantes": int(len(colegios)),
        "colegios_sin_bajo_desempeno_pct": round(float((colegios["tasa"] == 0).mean() * 100), 1),
        "colegios_con_mas_de_la_mitad_pct": round(float((colegios["tasa"] > 50).mean() * 100), 1),
    }
    return seccion
