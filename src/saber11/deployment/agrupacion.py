"""Agrupa las solicitudes simultáneas en una sola llamada al modelo.

Motivo
------
Cada llamada al modelo cuesta unos 100 ms fijos, lleve un estudiante o mil: el
tiempo se va en preparar la tabla y recorrer el *pipeline*, no en los árboles.
Si cada solicitud individual hace su propia llamada, el servicio atiende unas
ocho por segundo y las demás hacen fila (ver la prueba de carga).

Cómo funciona
-------------
Las solicitudes individuales entran a una cola. Un único ciclo toma todo lo que
haya en la cola y lo evalúa en una sola llamada. Mientras esa llamada corre, las
solicitudes que llegan se acumulan y forman el grupo siguiente.

Por defecto no hay temporizador: si el servicio está desocupado, una solicitud
sola se atiende de inmediato, sin espera añadida. Los grupos solo se forman
cuando hay carga, que es justo cuando hacen falta.

Opcionalmente (``espera``) el ciclo aguarda unos milisegundos después de la
primera solicitud para reunir las que vienen detrás. En la prueba de carga
ayuda con pocos clientes simultáneos y le cuesta ese tiempo a cada solicitud
aislada, por eso viene desactivada.

El modelo corre en un único hilo aparte, para no detener el ciclo que recibe
las solicitudes. Usar más hilos no ayudaría: el trabajo es de CPU y los hilos de
Python no lo reparten entre núcleos. Para usar más núcleos se agregan procesos
o instancias.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Generic, List, Optional, Sequence, Tuple, TypeVar

Entrada = TypeVar("Entrada")
Salida = TypeVar("Salida")


class Agrupador(Generic[Entrada, Salida]):
    """Cola que evalúa por grupos lo que llega mientras el modelo está ocupado.

    Parameters
    ----------
    funcion:
        Recibe una lista de elementos y devuelve un resultado por cada uno, en
        el mismo orden. Es la llamada costosa que conviene compartir.
    maximo:
        Tamaño máximo de un grupo. Con 1, cada solicitud se evalúa sola.
    espera:
        Segundos que el ciclo aguarda, tras la primera solicitud de un grupo,
        a que lleguen más. Con 0 toma solo lo que ya está en la cola.
    """

    def __init__(self, funcion: Callable[[List[Entrada]], Sequence[Salida]], maximo: int = 256, espera: float = 0.0) -> None:
        if maximo < 1:
            raise ValueError("El tamaño máximo del grupo debe ser un entero positivo.")
        self.funcion = funcion
        self.maximo = maximo
        self.espera = max(0.0, espera)
        self._cola: Optional[asyncio.Queue] = None
        self._ciclo: Optional[asyncio.Task] = None
        self._hilo: Optional[ThreadPoolExecutor] = None

    async def iniciar(self) -> None:
        """Crea la cola y arranca el ciclo. Debe llamarse dentro del bucle de eventos."""
        self._cola = asyncio.Queue()
        self._hilo = ThreadPoolExecutor(max_workers=1, thread_name_prefix="modelo")
        self._ciclo = asyncio.create_task(self._atender())

    async def detener(self) -> None:
        """Detiene el ciclo y libera el hilo del modelo."""
        if self._ciclo is not None:
            self._ciclo.cancel()
            try:
                await self._ciclo
            except asyncio.CancelledError:
                pass
        if self._hilo is not None:
            self._hilo.shutdown(wait=False)

    async def procesar(self, elemento: Entrada) -> Salida:
        """Encola un elemento y espera su resultado."""
        futuro: asyncio.Future = asyncio.get_running_loop().create_future()
        await self._cola.put((elemento, futuro))
        return await futuro

    async def ejecutar(self, funcion: Callable[..., Salida], *argumentos) -> Salida:
        """Corre otra llamada en el hilo del modelo, en turno con los grupos.

        La usa la ruta por lotes: su solicitud ya viene agrupada, pero debe
        pasar por el mismo hilo para no competir con las individuales.
        """
        return await asyncio.get_running_loop().run_in_executor(self._hilo, funcion, *argumentos)

    async def _atender(self) -> None:
        bucle = asyncio.get_running_loop()
        while True:
            grupo: List[Tuple[Entrada, asyncio.Future]] = [await self._cola.get()]
            limite = bucle.time() + self.espera
            while len(grupo) < self.maximo:
                try:
                    grupo.append(self._cola.get_nowait())
                except asyncio.QueueEmpty:
                    restante = limite - bucle.time()
                    if restante <= 0:
                        break
                    try:
                        grupo.append(await asyncio.wait_for(self._cola.get(), restante))
                    except asyncio.TimeoutError:
                        break
            # Un cliente que se desconectó deja su futuro cancelado: no se evalúa.
            grupo = [(elemento, futuro) for elemento, futuro in grupo if not futuro.done()]
            if not grupo:
                continue
            try:
                resultados = await bucle.run_in_executor(self._hilo, self.funcion, [elemento for elemento, _ in grupo])
            except Exception as error:  # noqa: BLE001 - el error se entrega a cada solicitud del grupo
                for _, futuro in grupo:
                    if not futuro.done():
                        futuro.set_exception(error)
            else:
                for (_, futuro), resultado in zip(grupo, resultados):
                    if not futuro.done():
                        futuro.set_result(resultado)
