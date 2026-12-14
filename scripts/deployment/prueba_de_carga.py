"""Prueba de carga del servicio.

Arranca el servicio en un puerto libre, lo llama por HTTP como lo haría un
cliente real y mide tiempos de respuesta y capacidad en dos usos:

* **Individual**: clientes simultáneos que piden un estudiante por solicitud.
* **Por lotes**: una solicitud con cientos o miles de estudiantes.

Compara tres configuraciones del servicio. Las deja arrancadas a la vez y las
mide intercaladas en varias rondas, porque el rendimiento del equipo cambia de
un minuto a otro y medirlas una detrás de otra favorecería a alguna.

Escribe los resultados en ``docs/deployment/tablas``. El cliente y el servicio
corren en el mismo equipo, así que las cifras no incluyen la red.

Uso (desde la raíz del repositorio)::

    python scripts/deployment/prueba_de_carga.py
    python scripts/deployment/prueba_de_carga.py --rondas 1 --segundos 3     # corrida rápida
    python scripts/deployment/prueba_de_carga.py --solo-figura               # redibuja sin medir
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import platform
import socket
import statistics
import subprocess
import sys
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]

try:
    import saber11  # noqa: F401
except ModuleNotFoundError:
    sys.path.insert(0, str(RAIZ / "src"))

from saber11.deployment import esquemas  # noqa: E402

DIRECTORIO_TABLAS = RAIZ / "docs" / "deployment" / "tablas"
DIRECTORIO_FIGURAS = RAIZ / "docs" / "deployment" / "figuras"
SEMILLA = 42
CLIENTES = [1, 4, 16, 64]
LOTES = [100, 1000, 5000]
MUNICIPIOS = ["11001", "05001", "76001", "08001", "13001", "73001", "27001", "52001"]

#: Configuraciones del servicio que se comparan: nombre y variables de entorno.
VARIANTES: Dict[str, Dict[str, str]] = {
    "Una llamada al modelo por solicitud": {"SABER11_AGRUPAR_HASTA": "1"},
    "Solicitudes simultáneas agrupadas": {"SABER11_AGRUPAR_HASTA": "256"},
    "Agrupadas, con espera de 20 ms": {"SABER11_AGRUPAR_HASTA": "256", "SABER11_ESPERA_DE_AGRUPACION_MS": "20"},
}
#: La configuración por defecto del servicio; con ella se mide la ruta por lotes y la memoria.
VARIANTE_EN_SERVICIO = "Solicitudes simultáneas agrupadas"
PUNTO_DE_PARTIDA = "Una llamada al modelo por solicitud"
ROTULOS = {
    PUNTO_DE_PARTIDA: "Sin agrupar",
    VARIANTE_EN_SERVICIO: "Agrupadas",
    "Agrupadas, con espera de 20 ms": "Agrupadas, espera 20 ms",
}


def generar_estudiantes(n: int, semilla: int = SEMILLA) -> List[dict]:
    """Solicitudes válidas con valores al azar de cada categoría admitida."""
    generador = np.random.default_rng(semilla)

    def elegir(opciones, con_faltantes=False):
        opciones = [*opciones, None] if con_faltantes else list(opciones)
        return [opciones[i] for i in generador.integers(0, len(opciones), n)]

    columnas = {
        "estu_genero": elegir(esquemas.GENEROS),
        "estu_tipodocumento": elegir(esquemas.DOCUMENTOS),
        "edad": [int(e) for e in generador.integers(15, 22, n)],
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


# --------------------------------------------------------------------------
# Servicio bajo prueba
# --------------------------------------------------------------------------
def puerto_libre() -> int:
    with socket.socket() as conexion:
        conexion.bind(("127.0.0.1", 0))
        return conexion.getsockname()[1]


class Servicio:
    """Proceso del servicio, arrancado para la prueba y detenido al terminar."""

    def __init__(self, entorno: Dict[str, str]) -> None:
        self.puerto = puerto_libre()
        variables = {**os.environ, "SABER11_NIVEL_DE_REGISTRO": "WARNING", **entorno}
        variables.pop("SABER11_CLAVE_API", None)
        self.proceso = subprocess.Popen(
            [sys.executable, str(RAIZ / "scripts" / "deployment" / "main.py"), "--port", str(self.puerto)],
            env=variables,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def __enter__(self) -> "Servicio":
        limite = time.time() + 90
        while time.time() < limite:
            if self.proceso.poll() is not None:
                raise RuntimeError("El servicio terminó antes de estar listo.")
            try:
                if self.pedir("GET", "/listo")[0] == 200:
                    return self
            except OSError:
                pass
            time.sleep(0.3)
        self.__exit__(None, None, None)
        raise RuntimeError("El servicio no estuvo listo en 90 segundos.")

    def __exit__(self, *_) -> None:
        self.proceso.terminate()
        try:
            self.proceso.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.proceso.kill()

    def conectar(self) -> http.client.HTTPConnection:
        return http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=120)

    def pedir(self, metodo: str, ruta: str, cuerpo: Optional[bytes] = None):
        conexion = self.conectar()
        try:
            return enviar(conexion, metodo, ruta, cuerpo)
        finally:
            conexion.close()

    def memoria_mb(self) -> Optional[float]:
        """Memoria residente del proceso del servicio, si ``psutil`` está instalado."""
        try:
            import psutil
        except ImportError:
            return None
        # En Windows el ejecutable del entorno virtual lanza el intérprete como proceso hijo.
        principal = psutil.Process(self.proceso.pid)
        procesos = [principal, *principal.children(recursive=True)]
        return round(sum(p.memory_info().rss for p in procesos) / 2**20, 1)


def enviar(conexion: http.client.HTTPConnection, metodo: str, ruta: str, cuerpo: Optional[bytes] = None):
    encabezados = {"Content-Type": "application/json"} if cuerpo else {}
    conexion.request(metodo, ruta, body=cuerpo, headers=encabezados)
    respuesta = conexion.getresponse()
    return respuesta.status, respuesta.read()


# --------------------------------------------------------------------------
# Mediciones
# --------------------------------------------------------------------------
def percentiles(milisegundos: List[float]) -> Dict[str, float]:
    ordenados = np.sort(milisegundos)
    return {
        "mediana_ms": round(float(np.percentile(ordenados, 50)), 1),
        "p95_ms": round(float(np.percentile(ordenados, 95)), 1),
        "p99_ms": round(float(np.percentile(ordenados, 99)), 1),
        "maximo_ms": round(float(ordenados[-1]), 1),
    }


def medir_individual(servicio: Servicio, clientes: int, segundos: float, cuerpos: List[bytes]) -> Dict[str, object]:
    """``clientes`` hilos piden un estudiante por solicitud, sin pausa, durante ``segundos``.

    Devuelve los tiempos de cada solicitud (ms), los errores, las solicitudes
    por segundo y cuántas solicitudes atendió el servicio por llamada al modelo.
    """
    tiempos: List[List[float]] = [[] for _ in range(clientes)]
    errores = [0] * clientes
    partida = threading.Barrier(clientes + 1)
    fin = [0.0]

    def cliente(numero: int) -> None:
        conexion = servicio.conectar()
        partida.wait()
        posicion = numero
        while time.perf_counter() < fin[0]:
            inicio = time.perf_counter()
            try:
                estado, _ = enviar(conexion, "POST", "/predicciones", cuerpos[posicion % len(cuerpos)])
            except (OSError, http.client.HTTPException):
                # Conexión cortada: cuenta como error y el cliente se reconecta.
                estado = 0
                conexion.close()
                conexion = servicio.conectar()
            tiempos[numero].append((time.perf_counter() - inicio) * 1000)
            errores[numero] += estado != 200
            posicion += clientes
        conexion.close()

    antes = json.loads(servicio.pedir("GET", "/metricas")[1])
    hilos = [threading.Thread(target=cliente, args=(numero,)) for numero in range(clientes)]
    for hilo in hilos:
        hilo.start()
    fin[0] = time.perf_counter() + segundos + 60  # se ajusta al dar la partida
    partida.wait()
    inicio = time.perf_counter()
    fin[0] = inicio + segundos
    for hilo in hilos:
        hilo.join()
    transcurrido = time.perf_counter() - inicio
    despues = json.loads(servicio.pedir("GET", "/metricas")[1])

    todos = [t for lista in tiempos for t in lista]
    llamadas = despues["llamadas_al_modelo"] - antes["llamadas_al_modelo"]
    atendidas = despues["solicitudes_de_prediccion"] - antes["solicitudes_de_prediccion"]
    return {
        "tiempos": todos,
        "errores": int(sum(errores)),
        "por_segundo": len(todos) / transcurrido,
        "por_llamada": atendidas / llamadas if llamadas else 0.0,
    }


def medir_lote(servicio: Servicio, cuerpo: bytes, repeticiones: int) -> Dict[str, object]:
    """Envía varias veces la misma solicitud por lotes; devuelve los tiempos (ms) y los errores."""
    conexion = servicio.conectar()
    tiempos, errores = [], 0
    for _ in range(repeticiones + 1):
        inicio = time.perf_counter()
        estado, _ = enviar(conexion, "POST", "/predicciones/lote", cuerpo)
        tiempos.append((time.perf_counter() - inicio) * 1000)
        errores += estado != 200
    conexion.close()
    return {"tiempos": tiempos[1:], "errores": errores}  # la primera calienta la conexión


def descripcion_del_equipo() -> Dict[str, object]:
    return {
        "sistema": f"{platform.system()} {platform.release()}",
        "procesador": platform.processor() or platform.machine(),
        "nucleos_logicos": os.cpu_count(),
        "python": platform.python_version(),
        "procesos_del_servicio": 1,
    }


def dibujar(directorio_tablas: Path) -> Path:
    """Dibuja la figura del reporte a partir de la tabla de resultados."""
    import matplotlib

    matplotlib.use("Agg")  # se dibuja a archivo: no requiere entorno gráfico
    from saber11.visualization import graficos
    from saber11.visualization.graficos_despliegue import capacidad_y_espera

    graficos.aplicar_estilo()
    tabla = pd.read_csv(directorio_tablas / "carga_individual.csv")
    figura = capacidad_y_espera(tabla, VARIANTE_EN_SERVICIO, PUNTO_DE_PARTIDA, ROTULOS)
    return graficos.guardar(figura, DIRECTORIO_FIGURAS / "01_prueba_de_carga.png")


def main() -> None:
    analizador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analizador.add_argument("--solo-figura", action="store_true", help="No mide: vuelve a dibujar la figura con la tabla guardada.")
    analizador.add_argument("--segundos", type=float, default=5.0, help="Duración de cada medición individual.")
    analizador.add_argument("--rondas", type=int, default=3, help="Veces que se repite cada medición.")
    analizador.add_argument("--repeticiones", type=int, default=3, help="Repeticiones de cada lote en cada ronda.")
    analizador.add_argument("--salida", type=Path, default=DIRECTORIO_TABLAS, help="Carpeta de resultados.")
    argumentos = analizador.parse_args()
    if argumentos.solo_figura:
        print(f"Figura en {dibujar(argumentos.salida)}")
        return

    estudiantes = generar_estudiantes(max(LOTES))
    cuerpos = [json.dumps(estudiante).encode("utf-8") for estudiante in estudiantes[:500]]
    cuerpos_de_lote = {n: json.dumps({"estudiantes": estudiantes[:n]}).encode("utf-8") for n in LOTES}
    individual: Dict[tuple, List[dict]] = {}
    por_lotes: Dict[int, List[dict]] = {n: [] for n in LOTES}

    with ExitStack() as abiertos:
        # Todas las variantes quedan arrancadas y se miden intercaladas, ronda por ronda: el
        # rendimiento del equipo cambia con el tiempo y así cada comparación se hace en
        # condiciones parecidas.
        servicios = {
            variante: abiertos.enter_context(Servicio({**entorno, "SABER11_MAXIMO_POR_LOTE": str(max(LOTES))}))
            for variante, entorno in VARIANTES.items()
        }
        referencia = servicios[VARIANTE_EN_SERVICIO]
        ficha = json.loads(referencia.pedir("GET", "/modelo")[1])
        memoria = {"en_reposo_mb": referencia.memoria_mb()}

        for ronda in range(1, argumentos.rondas + 1):
            for clientes in CLIENTES:
                for variante, servicio in servicios.items():
                    medicion = medir_individual(servicio, clientes, argumentos.segundos, cuerpos)
                    individual.setdefault((variante, clientes), []).append(medicion)
                    print(f"ronda {ronda} | {variante:<38} | {clientes:>3} clientes | {medicion['por_segundo']:>6.1f} sol/s | mediana {np.median(medicion['tiempos']):>7.1f} ms", flush=True)
            for cantidad in LOTES:
                medicion = medir_lote(referencia, cuerpos_de_lote[cantidad], argumentos.repeticiones)
                por_lotes[cantidad].append(medicion)
                print(f"ronda {ronda} | lote de {cantidad:>5} | mediana {np.median(medicion['tiempos']):>7.1f} ms", flush=True)
        memoria["tras_la_prueba_mb"] = referencia.memoria_mb()

    filas = []
    for (variante, clientes), mediciones in individual.items():
        capacidad = [m["por_segundo"] for m in mediciones]
        filas.append(
            {
                "variante": variante,
                "clientes": clientes,
                "solicitudes": sum(len(m["tiempos"]) for m in mediciones),
                "errores": sum(m["errores"] for m in mediciones),
                "solicitudes_por_segundo": round(statistics.median(capacidad), 1),
                "por_segundo_minimo": round(min(capacidad), 1),
                "por_segundo_maximo": round(max(capacidad), 1),
                **percentiles([t for m in mediciones for t in m["tiempos"]]),
                "solicitudes_por_llamada_al_modelo": round(statistics.median(m["por_llamada"] for m in mediciones), 1),
            }
        )
    tabla_individual = pd.DataFrame(filas).sort_values(["variante", "clientes"], key=lambda s: s.map({v: i for i, v in enumerate(VARIANTES)}) if s.name == "variante" else s)

    filas = []
    for cantidad, mediciones in por_lotes.items():
        tiempos = [t for m in mediciones for t in m["tiempos"]]
        mediana = statistics.median(tiempos)
        filas.append(
            {
                "estudiantes_por_solicitud": cantidad,
                "solicitudes": len(tiempos),
                "errores": sum(m["errores"] for m in mediciones),
                "mediana_ms": round(mediana, 1),
                "minimo_ms": round(min(tiempos), 1),
                "maximo_ms": round(max(tiempos), 1),
                "estudiantes_por_segundo": int(round(cantidad / (mediana / 1000), -1)),
                "kb_por_solicitud": round(len(cuerpos_de_lote[cantidad]) / 1024, 1),
            }
        )
    tabla_lotes = pd.DataFrame(filas)

    argumentos.salida.mkdir(parents=True, exist_ok=True)
    tabla_individual.to_csv(argumentos.salida / "carga_individual.csv", index=False)
    tabla_lotes.to_csv(argumentos.salida / "carga_por_lotes.csv", index=False)
    resumen = {
        "equipo": descripcion_del_equipo(),
        "modelo": ficha["version"],
        "rondas": argumentos.rondas,
        "segundos_por_medicion": argumentos.segundos,
        "variante_en_servicio": VARIANTE_EN_SERVICIO,
        "memoria_del_servicio": memoria,
    }
    (argumentos.salida / "carga_resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    print(tabla_individual.drop(columns=["solicitudes"]).to_string(index=False))
    print(tabla_lotes.to_string(index=False))
    print(f"Memoria del servicio: {memoria}. Resultados en {argumentos.salida}")
    print(f"Figura en {dibujar(argumentos.salida)}")


if __name__ == "__main__":
    main()
