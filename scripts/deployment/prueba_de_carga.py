"""Prueba de carga del servicio.

Arranca el servicio en un puerto libre, lo llama por HTTP como lo haría un
cliente real y mide tiempos de respuesta y capacidad en dos usos:

* **Individual**: clientes simultáneos que piden un estudiante por solicitud.
* **Por lotes**: una solicitud con cientos o miles de estudiantes.

Escribe los resultados en ``docs/deployment/tablas``. El cliente y el servicio
corren en el mismo equipo, así que las cifras no incluyen la red.

Uso (desde la raíz del repositorio)::

    python scripts/deployment/prueba_de_carga.py
    python scripts/deployment/prueba_de_carga.py --segundos 3     # corrida rápida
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
SEMILLA = 42
CLIENTES = [1, 4, 16, 64]
LOTES = [100, 1000, 5000]
MUNICIPIOS = ["11001", "05001", "76001", "08001", "13001", "73001", "27001", "52001"]

#: Configuraciones del servicio que se comparan: nombre y variables de entorno.
VARIANTES: Dict[str, Dict[str, str]] = {
    "Una llamada al modelo por solicitud": {},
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
def resumir(milisegundos: List[float]) -> Dict[str, float]:
    ordenados = np.sort(milisegundos)
    return {
        "mediana_ms": round(float(np.percentile(ordenados, 50)), 1),
        "p95_ms": round(float(np.percentile(ordenados, 95)), 1),
        "p99_ms": round(float(np.percentile(ordenados, 99)), 1),
        "maximo_ms": round(float(ordenados[-1]), 1),
    }


def medir_individual(servicio: Servicio, clientes: int, segundos: float, cuerpos: List[bytes]) -> Dict[str, float]:
    """``clientes`` hilos piden un estudiante por solicitud, sin pausa, durante ``segundos``."""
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
    todos = [t for lista in tiempos for t in lista]
    return {
        "clientes": clientes,
        "solicitudes": len(todos),
        "errores": int(sum(errores)),
        "solicitudes_por_segundo": round(len(todos) / transcurrido, 1),
        **resumir(todos),
    }


def medir_lote(servicio: Servicio, estudiantes: List[dict], repeticiones: int) -> Dict[str, float]:
    """Una solicitud por lotes, repetida; se informa la mediana."""
    cuerpo = json.dumps({"estudiantes": estudiantes}).encode("utf-8")
    conexion = servicio.conectar()
    tiempos, errores = [], 0
    for _ in range(repeticiones + 1):
        inicio = time.perf_counter()
        estado, _ = enviar(conexion, "POST", "/predicciones/lote", cuerpo)
        tiempos.append((time.perf_counter() - inicio) * 1000)
        errores += estado != 200
    conexion.close()
    tiempos = tiempos[1:]  # la primera calienta la conexión
    mediana = statistics.median(tiempos)
    return {
        "estudiantes_por_solicitud": len(estudiantes),
        "repeticiones": repeticiones,
        "errores": errores,
        "mediana_ms": round(mediana, 1),
        "maximo_ms": round(max(tiempos), 1),
        "estudiantes_por_segundo": int(round(len(estudiantes) / (mediana / 1000), -1)),
        "kb_por_solicitud": round(len(cuerpo) / 1024, 1),
    }


def descripcion_del_equipo() -> Dict[str, object]:
    return {
        "sistema": f"{platform.system()} {platform.release()}",
        "procesador": platform.processor() or platform.machine(),
        "nucleos_logicos": os.cpu_count(),
        "python": platform.python_version(),
        "procesos_del_servicio": 1,
    }


def main() -> None:
    analizador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analizador.add_argument("--segundos", type=float, default=8.0, help="Duración de cada medición individual.")
    analizador.add_argument("--repeticiones", type=int, default=7, help="Repeticiones de cada solicitud por lotes.")
    analizador.add_argument("--salida", type=Path, default=DIRECTORIO_TABLAS, help="Carpeta de resultados.")
    argumentos = analizador.parse_args()

    estudiantes = generar_estudiantes(max(LOTES))
    cuerpos = [json.dumps(estudiante).encode("utf-8") for estudiante in estudiantes[:500]]
    individuales, lotes, memoria = [], [], {}

    for variante, entorno in VARIANTES.items():
        with Servicio({**entorno, "SABER11_MAXIMO_POR_LOTE": str(max(LOTES))}) as servicio:
            ficha = json.loads(servicio.pedir("GET", "/modelo")[1])
            en_reposo = servicio.memoria_mb()
            for clientes in CLIENTES:
                fila = medir_individual(servicio, clientes, argumentos.segundos, cuerpos)
                individuales.append({"variante": variante, **fila})
                print(f"[{variante}] {clientes:>3} clientes: {fila['solicitudes_por_segundo']:>7} sol/s | mediana {fila['mediana_ms']} ms | p95 {fila['p95_ms']} ms | errores {fila['errores']}")
            if not lotes:  # la ruta por lotes es la misma en todas las variantes
                for cantidad in LOTES:
                    fila = medir_lote(servicio, estudiantes[:cantidad], argumentos.repeticiones)
                    lotes.append(fila)
                    print(f"lote de {cantidad:>5}: mediana {fila['mediana_ms']} ms | {fila['estudiantes_por_segundo']} estudiantes/s | errores {fila['errores']}")
            memoria[variante] = {"en_reposo_mb": en_reposo, "tras_la_prueba_mb": servicio.memoria_mb()}
            contadores = json.loads(servicio.pedir("GET", "/metricas")[1])
            print(f"[{variante}] memoria {memoria[variante]} | contadores {contadores}")

    argumentos.salida.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(individuales).to_csv(argumentos.salida / "carga_individual.csv", index=False)
    pd.DataFrame(lotes).to_csv(argumentos.salida / "carga_por_lotes.csv", index=False)
    resumen = {
        "equipo": descripcion_del_equipo(),
        "modelo": ficha["version"],
        "segundos_por_medicion": argumentos.segundos,
        "memoria_del_servicio": memoria,
    }
    (argumentos.salida / "carga_resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Resultados en {argumentos.salida}")


if __name__ == "__main__":
    main()
