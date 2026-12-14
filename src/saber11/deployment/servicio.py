"""Servicio web del modelo de alerta temprana.

Rutas
-----
``GET  /salud``                El proceso responde (sonda de vida).
``GET  /listo``                El modelo está cargado y puede predecir (sonda de disponibilidad).
``GET  /modelo``               Qué modelo está en servicio y qué datos recibe.
``POST /predicciones``         Predicción de un estudiante.
``POST /predicciones/lote``    Predicción de muchos estudiantes en una llamada.
``GET  /metricas``             Contadores de uso del proceso.
``GET  /docs``                 Documentación interactiva (OpenAPI).

El servicio no guarda estado entre solicitudes ni almacena los datos que
recibe: cada instancia es intercambiable y se puede escalar agregando copias.

Las solicitudes individuales que coinciden en el tiempo se evalúan juntas en
una sola llamada al modelo (ver ``saber11.deployment.agrupacion``).
"""

from __future__ import annotations

import logging
import secrets
import threading
import time
from contextlib import asynccontextmanager
from typing import Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Security, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader

import saber11
from saber11.deployment import esquemas
from saber11.deployment.agrupacion import Agrupador
from saber11.deployment.configuracion import Configuracion
from saber11.deployment.prediccion import ModeloNoDisponible, Predictor

logger = logging.getLogger("saber11.servicio")

DESCRIPCION = """
Estima, **antes del examen**, la probabilidad de que un estudiante quede en el
cuartil inferior del puntaje global de la prueba Saber 11, a partir de datos
socioeconómicos y del colegio. Sirve para **priorizar apoyo académico**, no
para tomar decisiones individuales de alto impacto.

El servicio no recibe nombres ni documentos, y no almacena los datos enviados.
"""
REPORTE = "https://github.com/Yosoyepa/mlds6-saber11/blob/main/docs/modeling/model_report.md"

_encabezado_de_clave = APIKeyHeader(name="X-API-Key", auto_error=False, description="Clave del servicio, si está configurada.")


class Contadores:
    """Uso acumulado del proceso. Seguro entre hilos."""

    def __init__(self) -> None:
        self._candado = threading.Lock()
        self._valores: Dict[str, float] = {
            "solicitudes_de_prediccion": 0,
            "estudiantes_evaluados": 0,
            "alertas_emitidas": 0,
            "llamadas_al_modelo": 0,
            "segundos_en_el_modelo": 0.0,
        }
        self.inicio = time.time()

    def sumar(self, **incrementos: float) -> None:
        with self._candado:
            for nombre, valor in incrementos.items():
                self._valores[nombre] += valor

    def leer(self) -> Dict[str, float]:
        with self._candado:
            valores = dict(self._valores)
        valores["segundos_en_el_modelo"] = round(valores["segundos_en_el_modelo"], 3)
        valores["segundos_en_servicio"] = round(time.time() - self.inicio, 1)
        return valores


def _configurar_registro(nivel: str) -> None:
    """Envía los mensajes del paquete a la salida de errores, que es lo que recogen las plataformas."""
    registro = logging.getLogger("saber11")
    registro.setLevel(nivel)
    if not registro.handlers:
        manejador = logging.StreamHandler()
        manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        registro.addHandler(manejador)
        registro.propagate = False


def _variables() -> List[esquemas.Variable]:
    """Describe los campos de entrada a partir del esquema, para ``GET /modelo``."""
    esquema = esquemas.Estudiante.model_json_schema()
    obligatorias = set(esquema.get("required", []))
    variables = []
    for nombre, detalle in esquema["properties"].items():
        opciones = [detalle, *detalle.get("anyOf", [])]
        valores = next((opcion["enum"] for opcion in opciones if "enum" in opcion), None)
        variables.append(
            esquemas.Variable(
                nombre=nombre,
                obligatoria=nombre in obligatorias,
                valores=valores,
                descripcion=detalle.get("description", ""),
            )
        )
    return variables


def crear_aplicacion(configuracion: Optional[Configuracion] = None, predictor: Optional[Predictor] = None) -> FastAPI:
    """Construye la aplicación.

    Parameters
    ----------
    configuracion:
        Por defecto se lee de las variables de entorno.
    predictor:
        Modelo ya cargado. Solo se pasa en las pruebas; en servicio se carga
        al arrancar desde ``configuracion.directorio_modelo``.
    """
    configuracion = configuracion or Configuracion.desde_entorno()
    _configurar_registro(configuracion.nivel_de_registro)

    @asynccontextmanager
    async def ciclo_de_vida(aplicacion: FastAPI):
        aplicacion.state.predictor = predictor
        if predictor is None:
            try:
                aplicacion.state.predictor = Predictor.cargar(configuracion.directorio_modelo, configuracion.sha256_modelo)
            except ModeloNoDisponible as error:
                # El proceso sigue vivo para que /listo informe el motivo; no atiende predicciones.
                logger.error("El servicio arranca sin modelo: %s", error)
        if not configuracion.clave_api:
            logger.warning("SABER11_CLAVE_API no está definida: las rutas de predicción quedan abiertas.")
        agrupador = Agrupador(lambda grupo: evaluar(aplicacion.state.predictor, grupo, solicitudes=len(grupo)), configuracion.agrupar_hasta, configuracion.espera_de_agrupacion_ms / 1000)
        aplicacion.state.agrupador = agrupador
        await agrupador.iniciar()
        try:
            yield
        finally:
            await agrupador.detener()

    aplicacion = FastAPI(
        title="Alerta temprana Saber 11",
        description=DESCRIPCION,
        version=saber11.__version__,
        lifespan=ciclo_de_vida,
    )
    aplicacion.state.configuracion = configuracion
    aplicacion.state.contadores = Contadores()
    if configuracion.origenes_cors:
        aplicacion.add_middleware(
            CORSMiddleware,
            allow_origins=list(configuracion.origenes_cors),
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "X-API-Key"],
        )

    @aplicacion.middleware("http")
    async def medir(solicitud: Request, continuar):
        inicio = time.perf_counter()
        respuesta = await continuar(solicitud)
        milisegundos = (time.perf_counter() - inicio) * 1000
        respuesta.headers["X-Tiempo-Ms"] = f"{milisegundos:.1f}"
        # Se registra la ruta y el resultado, nunca el contenido de la solicitud.
        logger.info("%s %s -> %d en %.1f ms", solicitud.method, solicitud.url.path, respuesta.status_code, milisegundos)
        return respuesta

    async def exigir_clave(clave: Optional[str] = Security(_encabezado_de_clave)) -> None:
        esperada = configuracion.clave_api
        if esperada and not (clave and secrets.compare_digest(clave.encode(), esperada.encode())):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Falta el encabezado X-API-Key o su valor no es válido.")

    async def obtener_predictor(solicitud: Request) -> Predictor:
        disponible = solicitud.app.state.predictor
        if disponible is None:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "El modelo no está cargado.")
        return disponible

    def evaluar(modelo: Predictor, estudiantes: List[esquemas.Estudiante], solicitudes: int = 1) -> List[esquemas.Prediccion]:
        """Llama al modelo. Corre en el hilo del modelo, nunca en el bucle de eventos."""
        inicio = time.perf_counter()
        predicciones = modelo.predecir(estudiantes)
        aplicacion.state.contadores.sumar(
            solicitudes_de_prediccion=solicitudes,
            estudiantes_evaluados=len(predicciones),
            alertas_emitidas=sum(p.alerta for p in predicciones),
            llamadas_al_modelo=1,
            segundos_en_el_modelo=time.perf_counter() - inicio,
        )
        return predicciones

    @aplicacion.get("/", include_in_schema=False)
    async def inicio() -> Dict[str, str]:
        return {"servicio": aplicacion.title, "version": aplicacion.version, "documentacion": "/docs", "modelo": "/modelo"}

    @aplicacion.get("/salud", response_model=esquemas.Salud, tags=["Estado"], summary="El proceso responde")
    async def salud() -> esquemas.Salud:
        return esquemas.Salud(estado="ok")

    @aplicacion.get("/listo", response_model=esquemas.Salud, tags=["Estado"], summary="El modelo está cargado")
    async def listo(modelo: Predictor = Depends(obtener_predictor)) -> esquemas.Salud:
        return esquemas.Salud(estado="listo", modelo=modelo.version)

    @aplicacion.get("/metricas", tags=["Estado"], summary="Contadores de uso del proceso")
    async def metricas() -> Dict[str, float]:
        return aplicacion.state.contadores.leer()

    @aplicacion.get("/modelo", response_model=esquemas.FichaModelo, tags=["Modelo"], summary="Modelo en servicio y datos que recibe")
    async def ficha(modelo: Predictor = Depends(obtener_predictor)) -> esquemas.FichaModelo:
        datos = modelo.ficha
        return esquemas.FichaModelo(
            nombre=str(datos.get("nombre", "")),
            version=modelo.version,
            sha256=modelo.sha256,
            entrenado_utc=str(datos.get("entrenado_utc", "")),
            scikit_learn=str(datos.get("scikit_learn", "")),
            objetivo=f"{datos.get('objetivo', 'bajo_desempeno')}: puntaje global inferior a {datos.get('umbral_bajo_desempeno', '')}",
            umbral=modelo.umbral,
            recall_objetivo=float(datos.get("recall_objetivo", 0)),
            estudiantes_entrenamiento=int(datos.get("estudiantes_entrenamiento", 0)),
            validacion_cruzada=dict(datos.get("validacion_cruzada", {})),
            variables=_variables(),
            reporte=REPORTE,
        )

    @aplicacion.post(
        "/predicciones",
        response_model=esquemas.RespuestaIndividual,
        tags=["Predicción"],
        summary="Predicción de un estudiante",
        dependencies=[Depends(exigir_clave)],
    )
    async def predecir_uno(estudiante: esquemas.Estudiante, modelo: Predictor = Depends(obtener_predictor)) -> esquemas.RespuestaIndividual:
        prediccion = await aplicacion.state.agrupador.procesar(estudiante)
        return esquemas.RespuestaIndividual(**prediccion.model_dump(), umbral=modelo.umbral, modelo=modelo.version)

    @aplicacion.post(
        "/predicciones/lote",
        response_model=esquemas.RespuestaLote,
        tags=["Predicción"],
        summary="Predicción de muchos estudiantes",
        dependencies=[Depends(exigir_clave)],
    )
    async def predecir_lote(solicitud: esquemas.SolicitudLote, modelo: Predictor = Depends(obtener_predictor)) -> esquemas.RespuestaLote:
        cantidad = len(solicitud.estudiantes)
        if cantidad > configuracion.maximo_por_lote:
            raise HTTPException(
                413,
                f"La solicitud trae {cantidad} estudiantes; el máximo por lote es {configuracion.maximo_por_lote}.",
            )
        predicciones = await aplicacion.state.agrupador.ejecutar(evaluar, modelo, solicitud.estudiantes)
        alertas = sum(p.alerta for p in predicciones)
        return esquemas.RespuestaLote(
            predicciones=predicciones,
            resumen=esquemas.ResumenLote(estudiantes=cantidad, alertas=alertas, tasa_de_alertas=round(alertas / cantidad, 4)),
            umbral=modelo.umbral,
            modelo=modelo.version,
        )

    return aplicacion
