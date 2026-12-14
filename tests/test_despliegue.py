"""Pruebas del servicio de despliegue: contrato de entrada, predicción y rutas."""

import asyncio
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from saber11.deployment import entrada, esquemas
from saber11.deployment.agrupacion import Agrupador
from saber11.deployment.configuracion import Configuracion
from saber11.deployment.esquemas import EJEMPLO_ESTUDIANTE, Estudiante
from saber11.deployment.prediccion import ADVERTENCIA_MUNICIPIO, ModeloNoDisponible, Predictor
from saber11.deployment.servicio import crear_aplicacion
from saber11.evaluation.validacion import crear_particiones
from saber11.models import catalogo
from saber11.preprocessing import limpieza as lim
from saber11.training.datos import COLUMNAS_MODELO, Particion
from saber11.training.final import entrenar_modelo_final, guardar_modelo

RAIZ = Path(__file__).resolve().parents[1]
MUNICIPIOS = ["11001", "05001", "73001", "27001"]


def estudiantes_sinteticos(n: int, semilla: int = 0) -> list:
    """Solicitudes válidas con todas las categorías que admite el servicio."""
    generador = np.random.default_rng(semilla)

    def elegir(opciones, con_faltantes=False):
        opciones = [*opciones, None] if con_faltantes else list(opciones)
        return [opciones[i] for i in generador.integers(0, len(opciones), n)]

    columnas = {
        "estu_genero": elegir(esquemas.GENEROS),
        "estu_tipodocumento": elegir(esquemas.DOCUMENTOS),
        "edad": [int(e) for e in generador.integers(15, 24, n)],
        "fami_estratovivienda": elegir(esquemas.ESTRATOS, True),
        "fami_educacionmadre": elegir(esquemas.NIVELES_EDUCACION, True),
        "fami_educacionpadre": elegir(esquemas.NIVELES_EDUCACION, True),
        "fami_personashogar": elegir(esquemas.PERSONAS_HOGAR, True),
        "fami_cuartoshogar": elegir(esquemas.CUARTOS_HOGAR, True),
        "fami_tieneinternet": elegir(esquemas.SI_NO, True),
        "fami_tienecomputador": elegir(esquemas.SI_NO, True),
        "fami_tienelavadora": elegir(esquemas.SI_NO, True),
        "fami_tieneautomovil": elegir(esquemas.SI_NO, True),
        "cole_naturaleza": elegir(esquemas.NATURALEZAS),
        "cole_area_ubicacion": elegir(esquemas.AREAS),
        "cole_genero": elegir(esquemas.GENEROS_COLEGIO),
        "cole_jornada": elegir(esquemas.JORNADAS),
        "cole_cod_mcpio_ubicacion": elegir(MUNICIPIOS),
    }
    return [dict(zip(columnas, fila), id=f"e{i}") for i, fila in enumerate(zip(*columnas.values()))]


@pytest.fixture(scope="module")
def directorio_modelo(tmp_path_factory) -> Path:
    """Modelo pequeño entrenado con datos sintéticos y guardado como el modelo final."""
    solicitudes = estudiantes_sinteticos(600)
    tabla, _ = entrada.preparar([Estudiante(**s) for s in solicitudes])
    for columna in COLUMNAS_MODELO:  # variables que el modelo final excluye y el servicio no recibe
        if columna not in tabla:
            tabla[columna] = "A"
    generador = np.random.default_rng(1)
    riesgo = 0.1 + 0.06 * (tabla["edad"] - 15) + 0.3 * (tabla["fami_tieneinternet"] == "No")
    datos = Particion(
        X=tabla[COLUMNAS_MODELO],
        y=pd.Series((generador.random(len(tabla)) < riesgo).astype(int)),
        grupos=pd.Series(np.repeat(np.arange(60), 10).astype(str)),
    )
    modelo = catalogo.boosting(excluir=catalogo.VARIABLES_EXCLUIDAS)
    descripcion = {"nombre": "Modelo de prueba", "familia": "boosting", "variables_excluidas": list(catalogo.VARIABLES_EXCLUIDAS), "objetivo": lim.OBJETIVO}
    final = entrenar_modelo_final(modelo, datos, crear_particiones(datos.y, datos.grupos), descripcion)
    directorio = tmp_path_factory.mktemp("modelo")
    guardar_modelo(final, directorio)
    return directorio


@pytest.fixture(scope="module")
def predictor(directorio_modelo) -> Predictor:
    return Predictor.cargar(directorio_modelo)


@pytest.fixture()
def cliente(predictor):
    with TestClient(crear_aplicacion(Configuracion(maximo_por_lote=50), predictor)) as cliente:
        yield cliente


# --------------------------------------------------------------------------
# Contrato de entrada
# --------------------------------------------------------------------------
def test_el_esquema_tolera_mayusculas_tildes_y_espacios():
    estudiante = Estudiante(
        **{**EJEMPLO_ESTUDIANTE, "fami_estratovivienda": "  estrato 3 ", "cole_jornada": "manana", "fami_tieneinternet": "SÍ", "cole_cod_mcpio_ubicacion": 5001}
    )
    assert estudiante.fami_estratovivienda == "Estrato 3"
    assert estudiante.cole_jornada == "MAÑANA"
    assert estudiante.fami_tieneinternet == "Si"
    assert estudiante.cole_cod_mcpio_ubicacion == "05001"


def test_las_preguntas_sin_responder_quedan_como_faltantes():
    estudiante = Estudiante(**{**EJEMPLO_ESTUDIANTE, "fami_estratovivienda": "Sin información", "fami_educacionmadre": "", "fami_tieneinternet": None})
    assert estudiante.fami_estratovivienda is None
    assert estudiante.fami_educacionmadre is None
    assert estudiante.fami_tieneinternet is None


def test_los_documentos_poco_frecuentes_se_agrupan_como_en_el_preprocesamiento():
    assert Estudiante(**{**EJEMPLO_ESTUDIANTE, "estu_tipodocumento": "PPT"}).estu_tipodocumento == lim.OTRO


@pytest.mark.parametrize(
    "cambio",
    [
        {"fami_estratovivienda": "Estrato 9"},
        {"estu_genero": None},
        {"cole_cod_mcpio_ubicacion": "00123"},
        {"cole_cod_mcpio_ubicacion": "Ibagué"},
        {"edad": -3},
        {"nombre": "dato que el servicio no debe recibir"},
    ],
)
def test_el_esquema_rechaza_valores_que_el_modelo_no_conoce(cambio):
    with pytest.raises(ValidationError):
        Estudiante(**{**EJEMPLO_ESTUDIANTE, **cambio})


def test_las_categorias_del_servicio_son_las_del_preprocesamiento():
    assert set(esquemas.ESTRATOS) | {lim.SIN_INFORMACION} == set(lim.ORDEN_CATEGORIAS["fami_estratovivienda"])
    assert len(esquemas.DEPARTAMENTOS_POR_CODIGO) == 33


# --------------------------------------------------------------------------
# Preparación de la entrada
# --------------------------------------------------------------------------
def test_preparar_aplica_las_transformaciones_del_preprocesamiento():
    completo = Estudiante(**EJEMPLO_ESTUDIANTE)
    sin_cuestionario = Estudiante(
        estu_genero="M", estu_tipodocumento="CC", edad=99, cole_naturaleza="OFICIAL", cole_area_ubicacion="RURAL",
        cole_genero="MIXTO", cole_jornada="NOCHE", cole_cod_mcpio_ubicacion="27001",
    )  # fmt: skip
    tabla, advertencias = entrada.preparar([completo, sin_cuestionario])

    assert list(tabla.columns) == entrada.COLUMNAS_DISPONIBLES
    assert tabla["fami_num_bienes"].tolist() == [2, entrada.BIENES_POR_DEFECTO]  # internet y lavadora
    assert tabla["edad"].tolist() == [17, entrada.EDAD_POR_DEFECTO]
    assert tabla["edad_imputada"].tolist() == [0, 1]
    assert tabla["cole_depto_ubicacion"].tolist() == ["TOLIMA", "CHOCO"]
    assert tabla.loc[1, "fami_estratovivienda"] == lim.SIN_INFORMACION
    assert not tabla.isna().any().any()
    assert advertencias == [[], [entrada.ADVERTENCIA_EDAD, entrada.ADVERTENCIA_BIENES]]


# --------------------------------------------------------------------------
# Predictor
# --------------------------------------------------------------------------
def test_el_predictor_conserva_el_orden_y_aplica_el_umbral(predictor):
    estudiantes = [Estudiante(**s) for s in estudiantes_sinteticos(40, semilla=5)]
    predicciones = predictor.predecir(estudiantes)
    assert [p.id for p in predicciones] == [e.id for e in estudiantes]
    assert all(0 <= p.probabilidad <= 1 for p in predicciones)
    assert all(p.alerta == (p.probabilidad >= round(predictor.umbral, 4)) or abs(p.probabilidad - predictor.umbral) < 1e-4 for p in predicciones)
    # El resultado de un estudiante no depende de con quién comparte la llamada.
    uno_por_uno = [predictor.predecir([e])[0].probabilidad for e in estudiantes[:5]]
    assert uno_por_uno == [p.probabilidad for p in predicciones[:5]]


def test_el_predictor_avisa_si_el_municipio_no_estuvo_en_el_entrenamiento(predictor):
    desconocido = Estudiante(**{**EJEMPLO_ESTUDIANTE, "cole_cod_mcpio_ubicacion": "99001"})
    assert predictor.predecir([desconocido])[0].advertencias == [ADVERTENCIA_MUNICIPIO]
    assert predictor.predecir([Estudiante(**EJEMPLO_ESTUDIANTE)])[0].advertencias == []


def test_el_predictor_no_carga_un_modelo_con_otra_huella(directorio_modelo, predictor):
    assert Predictor.cargar(directorio_modelo, predictor.sha256).version == predictor.version
    with pytest.raises(ModeloNoDisponible):
        Predictor.cargar(directorio_modelo, "0" * 64)
    with pytest.raises(ModeloNoDisponible):
        Predictor.cargar(directorio_modelo / "no_existe")


# --------------------------------------------------------------------------
# Agrupación de solicitudes simultáneas
# --------------------------------------------------------------------------
def _atender_en_paralelo(agrupador: Agrupador, elementos: list) -> list:
    async def correr():
        await agrupador.iniciar()
        try:
            return await asyncio.gather(*(agrupador.procesar(e) for e in elementos), return_exceptions=True)
        finally:
            await agrupador.detener()

    return asyncio.run(correr())


def test_el_agrupador_reune_lo_que_llega_mientras_el_modelo_esta_ocupado():
    llamadas = []

    def modelo_lento(grupo):
        llamadas.append(len(grupo))
        time.sleep(0.05)
        return [elemento * 10 for elemento in grupo]

    resultados = _atender_en_paralelo(Agrupador(modelo_lento, maximo=8), list(range(20)))

    assert resultados == [elemento * 10 for elemento in range(20)]  # cada solicitud recibe su resultado
    assert sum(llamadas) == 20
    assert len(llamadas) < 20 and max(llamadas) <= 8


def test_el_agrupador_con_maximo_uno_no_agrupa():
    llamadas = []
    resultados = _atender_en_paralelo(Agrupador(lambda grupo: llamadas.append(len(grupo)) or grupo, maximo=1), [1, 2, 3])
    assert resultados == [1, 2, 3] and llamadas == [1, 1, 1]


def test_el_agrupador_con_espera_reune_solicitudes_que_llegan_escalonadas():
    llamadas = []
    agrupador = Agrupador(lambda grupo: llamadas.append(len(grupo)) or grupo, maximo=8, espera=0.5)

    async def correr():
        await agrupador.iniciar()
        try:
            tareas = []
            for elemento in range(3):
                tareas.append(asyncio.create_task(agrupador.procesar(elemento)))
                await asyncio.sleep(0.02)
            return await asyncio.gather(*tareas)
        finally:
            await agrupador.detener()

    assert asyncio.run(correr()) == [0, 1, 2] and llamadas == [3]


def test_un_error_del_modelo_llega_a_las_solicitudes_del_grupo_y_el_servicio_sigue():
    def falla_con_negativos(grupo):
        if any(elemento < 0 for elemento in grupo):
            raise ValueError("entrada inesperada")
        return grupo

    agrupador = Agrupador(falla_con_negativos, maximo=4)

    async def correr():
        await agrupador.iniciar()
        try:
            primero = await asyncio.gather(agrupador.procesar(-1), return_exceptions=True)
            despues = await agrupador.procesar(5)
            return primero, despues
        finally:
            await agrupador.detener()

    primero, despues = asyncio.run(correr())
    assert isinstance(primero[0], ValueError) and despues == 5


# --------------------------------------------------------------------------
# Rutas del servicio
# --------------------------------------------------------------------------
def test_estado_y_ficha_del_modelo(cliente, predictor):
    assert cliente.get("/salud").json() == {"estado": "ok", "modelo": None}
    assert cliente.get("/listo").json() == {"estado": "listo", "modelo": predictor.version}
    ficha = cliente.get("/modelo").json()
    assert ficha["sha256"] == predictor.sha256
    assert ficha["umbral"] == predictor.umbral
    variables = {v["nombre"]: v for v in ficha["variables"]}
    assert variables["estu_genero"]["obligatoria"] and variables["estu_genero"]["valores"] == ["F", "M"]
    assert not variables["fami_estratovivienda"]["obligatoria"]
    assert "Estrato 1" in variables["fami_estratovivienda"]["valores"]


def test_prediccion_individual(cliente, predictor):
    respuesta = cliente.post("/predicciones", json=EJEMPLO_ESTUDIANTE)
    assert respuesta.status_code == 200
    assert float(respuesta.headers["X-Tiempo-Ms"]) > 0
    cuerpo = respuesta.json()
    assert cuerpo["id"] == EJEMPLO_ESTUDIANTE["id"]
    assert cuerpo["modelo"] == predictor.version
    assert cuerpo["probabilidad"] == predictor.predecir([Estudiante(**EJEMPLO_ESTUDIANTE)])[0].probabilidad


def test_una_entrada_invalida_devuelve_422_con_el_campo(cliente):
    respuesta = cliente.post("/predicciones", json={**EJEMPLO_ESTUDIANTE, "cole_jornada": "MADRUGADA"})
    assert respuesta.status_code == 422
    assert respuesta.json()["detail"][0]["loc"] == ["body", "cole_jornada"]


def test_el_lote_coincide_con_las_predicciones_individuales(cliente):
    solicitudes = estudiantes_sinteticos(20, semilla=7)
    lote = cliente.post("/predicciones/lote", json={"estudiantes": solicitudes}).json()
    individuales = [cliente.post("/predicciones", json=s).json()["probabilidad"] for s in solicitudes]
    assert [p["probabilidad"] for p in lote["predicciones"]] == individuales
    assert [p["id"] for p in lote["predicciones"]] == [s["id"] for s in solicitudes]
    assert lote["resumen"]["estudiantes"] == 20
    assert lote["resumen"]["alertas"] == sum(p["alerta"] for p in lote["predicciones"])


def test_el_lote_tiene_un_tamano_maximo(cliente):
    assert cliente.post("/predicciones/lote", json={"estudiantes": estudiantes_sinteticos(51)}).status_code == 413
    assert cliente.post("/predicciones/lote", json={"estudiantes": []}).status_code == 422


def test_los_contadores_reflejan_el_uso(cliente):
    antes = cliente.get("/metricas").json()
    cliente.post("/predicciones/lote", json={"estudiantes": estudiantes_sinteticos(10)})
    despues = cliente.get("/metricas").json()
    assert despues["estudiantes_evaluados"] - antes["estudiantes_evaluados"] == 10
    assert despues["llamadas_al_modelo"] - antes["llamadas_al_modelo"] == 1


def test_con_clave_configurada_las_predicciones_la_exigen(predictor):
    with TestClient(crear_aplicacion(Configuracion(clave_api="secreta"), predictor)) as cliente:
        assert cliente.get("/salud").status_code == 200
        assert cliente.post("/predicciones", json=EJEMPLO_ESTUDIANTE).status_code == 401
        assert cliente.post("/predicciones", json=EJEMPLO_ESTUDIANTE, headers={"X-API-Key": "otra"}).status_code == 401
        assert cliente.post("/predicciones", json=EJEMPLO_ESTUDIANTE, headers={"X-API-Key": "secreta"}).status_code == 200


def test_sin_modelo_el_servicio_vive_pero_no_esta_listo(tmp_path):
    with TestClient(crear_aplicacion(Configuracion(directorio_modelo=tmp_path))) as cliente:
        assert cliente.get("/salud").status_code == 200
        assert cliente.get("/listo").status_code == 503
        assert cliente.post("/predicciones", json=EJEMPLO_ESTUDIANTE).status_code == 503


def test_la_configuracion_se_lee_del_entorno():
    configuracion = Configuracion.desde_entorno(
        {"SABER11_CLAVE_API": " abc ", "SABER11_MAXIMO_POR_LOTE": "200", "SABER11_ORIGENES_CORS": "https://a.co, https://b.co", "SABER11_SHA256_MODELO": "ABC"}
    )
    assert (configuracion.clave_api, configuracion.maximo_por_lote, configuracion.sha256_modelo) == ("abc", 200, "abc")
    assert Configuracion.desde_entorno({"SABER11_AGRUPAR_HASTA": "1"}).agrupar_hasta == 1
    assert configuracion.origenes_cors == ("https://a.co", "https://b.co")
    assert Configuracion.desde_entorno({}) == Configuracion()
    with pytest.raises(ValueError):
        Configuracion.desde_entorno({"SABER11_MAXIMO_POR_LOTE": "0"})


def test_el_servicio_no_arrastra_las_dependencias_de_entrenamiento():
    """La imagen de despliegue no instala matplotlib, requests ni MLflow."""
    codigo = (
        "import sys; import saber11.deployment.servicio; "
        "print([m for m in ('matplotlib', 'requests', 'mlflow', 'saber11.training', 'saber11.database') if m in sys.modules])"
    )
    resultado = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, cwd=RAIZ, env=_entorno_con_src())
    assert resultado.stdout.strip() == "[]", resultado.stdout + resultado.stderr


def _entorno_con_src() -> dict:
    import os

    return {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(RAIZ / "src"), os.environ.get("PYTHONPATH")]))}


# --------------------------------------------------------------------------
# Paridad con la evaluación (requiere los datos y el modelo final)
# --------------------------------------------------------------------------
def test_el_servicio_reproduce_las_predicciones_de_la_evaluacion():
    """Cada estudiante recibe en el servicio la misma probabilidad que en el modelamiento."""
    procesados = list((RAIZ / "data" / "processed").glob("*_procesado.csv"))
    if not procesados or not (RAIZ / "models" / "modelo_final.joblib").exists():
        pytest.skip("Requiere los datos procesados y el modelo final (no están en un clon limpio).")
    from saber11.training.datos import cargar_tabla
    from saber11.training.final import cargar_modelo

    tabla = cargar_tabla(RAIZ / "data" / "raw", RAIZ / "data" / "processed").iloc[::10].reset_index(drop=True)
    final = cargar_modelo(RAIZ / "models")
    campos = [campo for campo in Estudiante.model_fields if campo != "id"]
    estudiantes = [Estudiante(**fila) for fila in tabla[campos].to_dict("records")]

    predicciones = Predictor.cargar(RAIZ / "models").predecir(estudiantes)

    esperada = final.probabilidad(tabla[COLUMNAS_MODELO])
    assert np.array_equal([p.probabilidad for p in predicciones], esperada.round(4))
    assert np.array_equal([p.alerta for p in predicciones], esperada >= final.umbral)
