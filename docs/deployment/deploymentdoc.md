# Despliegue de modelos

**Proyecto:** Alerta temprana de bajo desempeño en la prueba Saber 11
**Autor:** Juan Carlos Andrade Unigarro
**Fase:** 4 · Despliegue

Este documento describe cómo se pone en servicio el modelo final de la [fase de modelamiento](../modeling/model_report.md): la infraestructura que necesita, el código que lo expone y los pasos para instalarlo, configurarlo, usarlo y mantenerlo.

## Resumen

El modelo se expone como un **servicio web** (API REST con FastAPI) empaquetado en una **imagen de Docker**. Recibe los datos socioeconómicos y del colegio de uno o de miles de estudiantes y devuelve, para cada uno, la probabilidad de quedar en el cuartil inferior del examen y una alerta.

| Qué | Resultado |
| --- | --- |
| Paridad con la evaluación | Con los 53.380 estudiantes de la tabla procesada, el servicio devuelve la misma probabilidad que el modelamiento (diferencia máxima 0) |
| Tiempo de respuesta, un estudiante | Mediana de 63 ms; el 95 % en menos de 0,19 s |
| Tiempo de respuesta, 64 clientes simultáneos | El 95 % en menos de 0,55 s, con 210 solicitudes por segundo |
| Lote de 5.000 estudiantes | Mediana de 0,44 s (unos 11.000 estudiantes por segundo) |
| Memoria del proceso | 190 a 220 MB |
| Arranque | 3 a 4 segundos hasta atender la primera solicitud |
| Costo de infraestructura | Entre 0 y 13 USD al mes, según la opción ([detalle](#costos)) |

Las cifras de tiempo se midieron en el equipo de desarrollo, con el cliente y el servicio en la misma máquina: no incluyen la red.

**Qué se comprobó y qué no.**

| Elemento | Estado |
| --- | --- |
| Servicio en local (Windows 11, Python 3.12) | Comprobado: 29 pruebas automáticas, prueba de humo por HTTP y prueba de carga |
| Imagen de Docker | Comprobado en GitHub Actions, que la construye, la arranca y le corre la prueba de humo en cada cambio: 153 MB, usuario sin privilegios y la probabilidad esperada para el estudiante de ejemplo. En el equipo de desarrollo no hay Docker |
| Despliegue en la nube | Comprobado. El servicio está publicado en el plan gratuito de Render: <https://saber11-alerta.onrender.com>. La prueba de humo se superó contra esa dirección el 14 de diciembre de 2026: modelo publicado, probabilidad esperada para el estudiante de ejemplo (0,2526), lote en orden, rechazo de valores desconocidos (422) y de solicitudes sin clave (401). **No se hizo una prueba de carga allí.** Google Cloud Run quedó documentado, no ejecutado |

## Infraestructura

- **Nombre del modelo:** Alerta temprana Saber 11. Versión en servicio: `boosting-2026-12-11-447dff1e` (*gradient boosting* de scikit-learn con 18 variables y umbral de operación 0,254).

- **Plataforma de despliegue:** un contenedor Docker, que corre igual en tres escenarios. El servicio no depende de ningún proveedor.

  | Escenario | Plataforma | Cuándo conviene |
  | --- | --- | --- |
  | Equipo o servidor de la secretaría | Docker, o Python 3.12 directamente | Los datos no deben salir de la entidad; uso ocasional por una sola persona |
  | Nube, pago por uso (**referencia**) | Google Cloud Run | Varias secretarías comparten el servicio; se apaga solo cuando nadie lo usa |
  | Nube, tarifa fija | Render | Se quiere el despliegue más simple posible, conectado al repositorio |

  La plataforma de referencia es un servicio de contenedores que **escala a cero**, porque el uso previsto es esporádico: una secretaría evalúa su listado de inscritos una o dos veces al año, antes del examen. Un servidor encendido todo el año para eso sería gasto sin uso.

- **Requisitos técnicos:**

  | Requisito | Valor |
  | --- | --- |
  | Lenguaje | Python 3.12 |
  | Librerías | fastapi 0.167.0, uvicorn 0.56.0, pydantic 2.14.4, scikit-learn 1.9.1, pandas 3.1.1, numpy 2.5.5, scipy 1.18.1, joblib 1.6.0 ([`requirements-servicio.txt`](../../requirements-servicio.txt)) |
  | Imagen base | `python:3.12-slim` |
  | CPU | 1 vCPU por instancia. No usa GPU |
  | Memoria | 512 MB bastan (el proceso ocupa 190 a 220 MB); 1 GB deja margen para lotes grandes |
  | Disco | Solo la imagen: 153 MB según `docker image inspect` en GitHub Actions (según la configuración de Docker, esa cifra puede ser la de las capas comprimidas). El servicio no escribe en disco |
  | Red | Un puerto HTTP (8000 por defecto). No hace llamadas salientes |
  | Estado | Ninguno: no usa base de datos ni almacenamiento |

  La versión de scikit-learn debe ser la misma con la que se entrenó el modelo; queda escrita en [`models/modelo_final.json`](../../models/modelo_final.json).

- **Requisitos de seguridad:**

  | Riesgo | Medida |
  | --- | --- |
  | Uso por terceros no autorizados | Las rutas de predicción exigen una clave en el encabezado `X-API-Key` (variable `SABER11_CLAVE_API`). La comparación es de tiempo constante |
  | Datos interceptados en tránsito | El servicio habla HTTP; el cifrado (HTTPS) lo pone la plataforma: Cloud Run y Render lo incluyen. En un servidor propio hace falta un *proxy* con certificado |
  | Exposición de datos personales | El servicio no recibe nombres ni documentos y rechaza cualquier campo que no conozca. No guarda las solicitudes y el registro anota la ruta, el resultado y el tiempo, nunca el contenido |
  | Entradas malformadas o maliciosas | Cada campo se valida contra las categorías de entrenamiento; un lote admite como máximo 5.000 estudiantes |
  | Modelo alterado | Un archivo `joblib` ejecuta código al abrirse. El servicio solo abre el modelo que viene dentro de la imagen y puede exigir su huella SHA-256 (`SABER11_SHA256_MODELO`) |
  | Contenedor comprometido | Corre con un usuario sin privilegios y no necesita escribir en disco |
  | Dependencias vulnerables | Versiones fijas; se actualizan de forma deliberada y la integración continua las prueba |
  | Llamadas desde páginas web ajenas | CORS cerrado por defecto; se abre por lista de orígenes (`SABER11_ORIGENES_CORS`) |

  Aunque no viajen identificadores, las respuestas socioeconómicas de un menor son datos personales en cuanto alguien las asocia a un estudiante. Quien opere el servicio responde por ese tratamiento según la Ley 1581 de 2012. Por eso el cliente incluido envía solo las columnas del modelo y deja el identificador en el equipo de la secretaría. Google Cloud Run no tiene región en Colombia; las de Latinoamérica son São Paulo, Santiago y México.

  Lo que el servicio **no** hace y debe resolver la plataforma: limitar la cantidad de solicitudes por cliente y manejar una clave distinta por usuario.

- **Diagrama de arquitectura:**

  ```mermaid
  flowchart TB
      subgraph DES["Desarrollo"]
          D["Datos abiertos del ICFES"] --> T["Tubería DVC: preprocesamiento y entrenamiento"]
          T --> M[("Modelo final y su ficha")]
      end
      subgraph GH["GitHub"]
          R["Repositorio"] --> CI["Integración continua: pruebas, imagen y prueba de humo"]
      end
      M --> R
      CI --> I["Imagen de Docker"]
      subgraph PLA["Plataforma de contenedores"]
          H["Entrada HTTPS"] --> S1["Instancia 1: FastAPI y modelo en memoria"]
          H --> S2["Instancia N"]
          S1 --> L["Registros de la plataforma"]
          S2 --> L
      end
      I --> S1
      I --> S2
      U["Secretaría de educación: archivo CSV o formulario"] -- "JSON y clave" --> H
  ```

  Dentro de cada instancia, una solicitud individual sigue este camino:

  ```mermaid
  sequenceDiagram
      participant C as Cliente
      participant A as Servicio (recibe solicitudes)
      participant Q as Cola
      participant M as Hilo del modelo
      C->>A: POST /predicciones
      A->>A: Verifica la clave y valida los campos
      A->>Q: Encola al estudiante
      Note over Q,M: El hilo toma todo lo que hay en la cola
      Q->>M: Grupo de estudiantes
      M->>M: Prepara la tabla y llama al modelo una vez
      M-->>A: Una predicción por estudiante
      A-->>C: Probabilidad, alerta y advertencias
  ```

## Código de despliegue

- **Archivo principal:** [`scripts/deployment/main.py`](../../scripts/deployment/main.py) arranca el servidor. La aplicación está en [`src/saber11/deployment/servicio.py`](../../src/saber11/deployment/servicio.py).

- **Rutas de acceso a los archivos:**

  | Archivo | Función |
  | --- | --- |
  | [`src/saber11/deployment/servicio.py`](../../src/saber11/deployment/servicio.py) | Rutas HTTP, clave de acceso, registro y contadores |
  | [`src/saber11/deployment/esquemas.py`](../../src/saber11/deployment/esquemas.py) | Contrato de entrada y salida; categorías admitidas |
  | [`src/saber11/deployment/entrada.py`](../../src/saber11/deployment/entrada.py) | Convierte las solicitudes en la tabla del modelo, con las funciones del preprocesamiento |
  | [`src/saber11/deployment/prediccion.py`](../../src/saber11/deployment/prediccion.py) | Carga el modelo, comprueba su huella y predice |
  | [`src/saber11/deployment/agrupacion.py`](../../src/saber11/deployment/agrupacion.py) | Reúne las solicitudes simultáneas en una llamada al modelo |
  | [`src/saber11/deployment/configuracion.py`](../../src/saber11/deployment/configuracion.py) | Lee las variables de entorno |
  | [`models/modelo_final.joblib`](../../models/modelo_final.joblib) y [`modelo_final.json`](../../models/modelo_final.json) | Modelo entrenado y su ficha |
  | [`Dockerfile`](../../Dockerfile) y [`.dockerignore`](../../.dockerignore) | Imagen del servicio |
  | [`render.yaml`](../../render.yaml) | Descripción del servicio para Render |
  | [`requirements-servicio.txt`](../../requirements-servicio.txt) | Dependencias del servicio, con versión exacta |
  | [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) | Integración continua |
  | [`scripts/deployment/prueba_de_humo.py`](../../scripts/deployment/prueba_de_humo.py) | Comprueba un servicio ya desplegado |
  | [`scripts/deployment/puntuar_archivo.py`](../../scripts/deployment/puntuar_archivo.py) | Cliente: evalúa un archivo CSV |
  | [`scripts/deployment/prueba_de_carga.py`](../../scripts/deployment/prueba_de_carga.py) | Mide tiempos de respuesta y capacidad |
  | [`tests/test_despliegue.py`](../../tests/test_despliegue.py) | Pruebas automáticas del servicio |

- **Variables de entorno:** todas son opcionales.

  | Variable | Por defecto | Para qué sirve |
  | --- | --- | --- |
  | `SABER11_CLAVE_API` | sin clave | Clave que deben enviar los clientes. **Obligatoria fuera de un equipo local** |
  | `SABER11_DIRECTORIO_MODELO` | `models` | Carpeta con el modelo y su ficha |
  | `SABER11_SHA256_MODELO` | sin comprobar | Huella esperada del modelo; si no coincide, el servicio no lo carga |
  | `SABER11_MAXIMO_POR_LOTE` | `5000` | Estudiantes que admite una solicitud por lotes |
  | `SABER11_AGRUPAR_HASTA` | `256` | Solicitudes individuales que se evalúan juntas, como mucho. Con `1` no se agrupan |
  | `SABER11_ESPERA_DE_AGRUPACION_MS` | `0` | Milisegundos que el servicio aguarda para reunir más solicitudes |
  | `SABER11_ORIGENES_CORS` | ninguno | Orígenes web autorizados, separados por coma |
  | `SABER11_NIVEL_DE_REGISTRO` | `INFO` | Detalle del registro |
  | `HOST` | `127.0.0.1` (`0.0.0.0` en la imagen) | Interfaz de red |
  | `PORT` | `8000` | Puerto. Las plataformas de contenedores lo fijan ellas mismas |
  | `WEB_CONCURRENCY` | `1` | Procesos del servicio dentro de una instancia |

### Rutas del servicio

| Ruta | Qué hace | Clave |
| --- | --- | --- |
| `GET /salud` | Responde si el proceso está vivo | No |
| `GET /listo` | Responde 200 si el modelo está cargado y 503 si no | No |
| `GET /modelo` | Versión, huella y umbral del modelo, y la lista de campos con sus valores admitidos | No |
| `POST /predicciones` | Predicción de un estudiante | Sí |
| `POST /predicciones/lote` | Predicción de hasta 5.000 estudiantes | Sí |
| `GET /metricas` | Contadores de uso del proceso | No |
| `GET /docs` | Documentación interactiva generada del código | No |

### Datos de entrada

Los campos se llaman igual que las variables de los archivos del ICFES. Son 17, más un identificador opcional.

| Campo | Obligatorio | Valores |
| --- | --- | --- |
| `estu_genero` | Sí | `F`, `M` |
| `estu_tipodocumento` | Sí | `TI`, `CC`, `CR`, `NES`, `CE`, `PEP`; cualquier otro se agrupa en `OTRO` |
| `edad` | No | Años cumplidos en la fecha del examen |
| `fami_estratovivienda` | No | `Sin Estrato`, `Estrato 1` a `Estrato 6` |
| `fami_educacionmadre`, `fami_educacionpadre` | No | Diez niveles, de `Ninguno` a `Postgrado`, más `No sabe` y `No Aplica` |
| `fami_personashogar` | No | `1 a 2`, `3 a 4`, `5 a 6`, `7 a 8`, `9 o más` |
| `fami_cuartoshogar` | No | `Uno`, `Dos`, `Tres`, `Cuatro`, `Cinco`, `Seis o mas` |
| `fami_tieneinternet`, `fami_tienecomputador`, `fami_tienelavadora`, `fami_tieneautomovil` | No | `Si`, `No` |
| `cole_naturaleza` | Sí | `OFICIAL`, `NO OFICIAL` |
| `cole_area_ubicacion` | Sí | `URBANO`, `RURAL` |
| `cole_genero` | Sí | `MIXTO`, `FEMENINO`, `MASCULINO` |
| `cole_jornada` | Sí | `MAÑANA`, `TARDE`, `UNICA`, `COMPLETA`, `SABATINA`, `NOCHE` |
| `cole_cod_mcpio_ubicacion` | Sí | Código DANE de cinco dígitos del municipio del colegio |
| `id` | No | Texto de hasta 64 caracteres que se devuelve tal cual; no debe ser un dato personal |

Reglas que conviene conocer:

- **Las preguntas del cuestionario pueden faltar.** Un campo ausente, vacío o `Sin información` se trata como pregunta sin responder, que es una categoría con la que el modelo se entrenó. No se imputa con el valor más común, porque no responder es informativo.
- **La escritura se tolera, el significado no.** `estrato 2`, `MANANA` y `sí` se aceptan. Un valor que no existe (`Estrato 9`) se rechaza con el código 422 y la lista de opciones válidas.
- **El departamento se deduce** de los dos primeros dígitos del código del municipio.
- **La lavadora no es una variable del modelo**, pero cuenta para el número de bienes del hogar, que sí lo es.
- **Las advertencias** de la respuesta dicen qué se completó: una edad ausente o fuera de 14 a 70 años se reemplaza por 17, y un municipio que no estuvo en el entrenamiento recibe la tasa media nacional.

### Eficiencia y escalabilidad

**El punto de partida.** Cada llamada al modelo cuesta unos 100 ms fijos, lleve un estudiante o mil: el tiempo se va en preparar la tabla y recorrer el *pipeline*, no en los árboles. La primera versión del servicio hacía una llamada por solicitud. Respondía bien a un cliente, pero con varios simultáneos seguía atendiendo unas 10 solicitudes por segundo y las demás hacían fila.

**El cambio.** Las solicitudes individuales que coinciden en el tiempo se reúnen y se evalúan en una sola llamada, en un único hilo. No hay temporizador: una solicitud aislada se atiende de inmediato y los grupos solo se forman cuando hay carga.

![Capacidad y tiempo de respuesta según los clientes simultáneos](figuras/01_prueba_de_carga.png)

| Clientes simultáneos | Sin agrupar: solicitudes/s | Sin agrupar: p95 | Agrupadas: solicitudes/s | Agrupadas: p95 | Solicitudes por llamada al modelo |
| --- | --- | --- | --- | --- | --- |
| 1 | 11 | 0,21 s | 8 | 0,18 s | 1 |
| 4 | 14 | 0,51 s | 27 | 0,26 s | 2 |
| 16 | 10 | 2,2 s | 78 | 0,31 s | 8 |
| 64 | 12 | 8,5 s | 210 | 0,54 s | 31 |

Con 64 clientes la capacidad se multiplica por 17 y el tiempo de respuesta del 95 % baja de 8,5 a 0,54 segundos. Con un solo cliente no hay diferencia real: los dos valores caen dentro de la variación entre rondas.

**Lo que se probó y no quedó por defecto.** Aguardar 20 ms para reunir más solicitudes mejora la capacidad con 4 y 16 clientes (38 frente a 27 y 125 frente a 78 solicitudes por segundo), pero sube la mediana de una solicitud aislada de 63 a 88 ms. Como el uso previsto es de poca concurrencia, queda como opción (`SABER11_ESPERA_DE_AGRUPACION_MS`).

**La ruta por lotes** es la forma eficiente de evaluar un listado:

| Estudiantes por solicitud | Mediana | Mínimo a máximo | Estudiantes por segundo | Tamaño de la solicitud |
| --- | --- | --- | --- | --- |
| 100 | 0,08 s | 0,06 a 0,14 s | 1.220 | 53 KB |
| 1.000 | 0,19 s | 0,12 a 0,27 s | 5.160 | 0,5 MB |
| 5.000 | 0,44 s | 0,32 a 0,95 s | 11.340 | 2,7 MB |

A ese ritmo, los cerca de 534.000 inscritos de un periodo completo se evalúan en 107 solicitudes y alrededor de un minuto, con una sola instancia.

**Cómo leer estas cifras.** La prueba ([`prueba_de_carga.py`](../../scripts/deployment/prueba_de_carga.py)) llama al servicio por HTTP con un solo proceso, mide las variantes intercaladas en tres rondas y guarda los resultados en [`tablas/`](tablas). El equipo de desarrollo tiene núcleos de distinto rendimiento y los tiempos cambian hasta el doble de una ronda a otra; por eso la tabla informa la mediana y la figura muestra el rango. En una instancia de nube de 1 vCPU los tiempos serán mayores; hay que repetir la prueba allí antes de dimensionar.

**Cómo se escala.**

| Necesidad | Acción |
| --- | --- |
| Más solicitudes por segundo | Agregar instancias. El servicio no guarda estado, así que cualquier instancia atiende cualquier solicitud; en Cloud Run es `--max-instances` |
| Usar más núcleos de una misma máquina | `WEB_CONCURRENCY=N` arranca N procesos; cada uno carga su copia del modelo (unos 220 MB) |
| Evaluar un listado grande | Usar la ruta por lotes, no miles de solicitudes individuales |
| Que un lote grande no demore las solicitudes individuales | Un lote ocupa el hilo del modelo hasta 1 segundo. Si conviven los dos usos, separar instancias o bajar `SABER11_MAXIMO_POR_LOTE` |

**Criterio de despliegue del marco de proyecto.** La meta era un tiempo de respuesta menor de 1 segundo por solicitud. Se cumple en las mediciones locales: 0,18 s para el 95 % de las solicitudes individuales, 0,54 s con 64 clientes simultáneos y 0,44 s de mediana para un lote de 5.000 (0,95 s el más lento de nueve). Dos salvedades: no incluyen la red, y en una plataforma que escala a cero la primera solicitud tras un periodo sin uso espera además el arranque de la instancia, de varios segundos.

## Documentación del despliegue

### Instrucciones de instalación

**Opción A. Con Python, sin Docker.** Es la forma comprobada en el equipo de desarrollo.

```bash
git clone https://github.com/Yosoyepa/mlds6-saber11.git
cd mlds6-saber11
python -m venv .venv
source .venv/bin/activate            # En Windows: .venv\Scripts\activate
pip install -r requirements-servicio.txt
pip install -e . --no-deps
python scripts/deployment/main.py    # http://127.0.0.1:8000/docs
```

**Opción B. Con Docker.**

```bash
git clone https://github.com/Yosoyepa/mlds6-saber11.git
cd mlds6-saber11
docker build -t saber11-alerta .
docker run --rm -p 8000:8000 -e SABER11_CLAVE_API=<clave> saber11-alerta
```

El modelo viene en el repositorio: no hace falta descargar datos ni entrenar.

**Opción C. Google Cloud Run.** Pasos documentados, no ejecutados en este proyecto; conviene contrastarlos con la documentación vigente de Google Cloud. Requiere un proyecto con facturación activa y la herramienta `gcloud`.

```bash
# 1. La clave del servicio se guarda como secreto, no como texto en el comando.
python -c "import secrets; print(secrets.token_urlsafe(32))" | gcloud secrets create saber11-clave-api --data-file=-

# 2. Construir desde el Dockerfile y desplegar.
gcloud run deploy saber11-alerta \
  --source . \
  --region southamerica-east1 \
  --cpu 1 --memory 1Gi \
  --min-instances 0 --max-instances 3 --concurrency 80 \
  --port 8000 \
  --set-secrets SABER11_CLAVE_API=saber11-clave-api:latest \
  --set-env-vars SABER11_SHA256_MODELO=447dff1eec488c1d34ba89e80740849877866c7916af676ce9bd2412dd7821c9 \
  --allow-unauthenticated
```

`--allow-unauthenticated` deja pasar las solicitudes hasta el servicio, que es quien exige la clave. `--concurrency 80` permite que una instancia reciba varias solicitudes a la vez, que es lo que aprovecha la agrupación.

**Opción D. Render.** Es la opción ejecutada en este proyecto, el 14 de diciembre de 2026, con el plan gratuito. El archivo [`render.yaml`](../../render.yaml) describe el servicio: construye la imagen desde el `Dockerfile`, usa `/listo` como comprobación de salud, fija la huella del modelo y hace que Render genere `SABER11_CLAVE_API`, de modo que la clave no se escribe en ningún archivo. En el panel de Render: *New* → *Blueprint* → elegir el repositorio → *Deploy Blueprint*. El primer despliegue tardó cerca de un minuto y no pidió medio de pago. La prueba de humo contra la dirección pública se superó completa. La clave generada se consulta en la pestaña *Environment* del servicio.

El repositorio se agregó a Render como repositorio público, sin darle acceso a la cuenta de GitHub. Por eso **los cambios no se despliegan solos**: tras subir un cambio hay que pulsar *Manual Deploy* en el panel. Para que Render despliegue cada cambio aprobado por la integración continua, como pide `render.yaml`, hay que autorizar su aplicación de GitHub sobre el repositorio.

**Después de instalar, en cualquier opción,** se corre la prueba de humo contra la dirección del servicio:

```bash
python scripts/deployment/prueba_de_humo.py --url <dirección> --clave <clave>
```

Comprueba que el servicio está listo, que el estudiante de ejemplo recibe la probabilidad esperada para el modelo publicado (0,2526), que un lote conserva el orden, que un valor desconocido se rechaza y que sin clave no se predice.

### Instrucciones de configuración

1. **Definir la clave.** Generarla con `python -c "import secrets; print(secrets.token_urlsafe(32))"` y entregarla al servicio en `SABER11_CLAVE_API` por el mecanismo de secretos de la plataforma. No se escribe en el repositorio ni en la imagen. Para cambiarla basta redefinir la variable y reiniciar.
2. **Fijar la huella del modelo** en `SABER11_SHA256_MODELO`. La huella del modelo publicado está en [`models/README.md`](../../models/README.md) y el servicio la informa en `GET /modelo`.
3. **Ajustar el tamaño de los lotes** con `SABER11_MAXIMO_POR_LOTE` si la plataforma limita el tamaño de las solicitudes: 5.000 estudiantes ocupan 2,7 MB.
4. **Abrir CORS** solo si una página web va a llamar al servicio desde el navegador: `SABER11_ORIGENES_CORS=https://<dominio>`.
5. **Sondas.** `/salud` como sonda de vida y `/listo` como sonda de disponibilidad. La imagen ya trae una comprobación sobre `/listo`.
6. **Recursos.** 1 vCPU y 512 MB a 1 GB por instancia. Con `WEB_CONCURRENCY=N`, N núcleos y unos 220 MB por proceso.

El umbral de operación (0,254) no es una variable de entorno: forma parte del modelo, porque se fijó con las predicciones fuera de muestra del entrenamiento. Cambiarlo es una decisión de modelamiento que debe quedar en el reporte del modelo, no un ajuste de configuración.

### Instrucciones de uso

**Un estudiante.** El ejemplo está en [`ejemplos/estudiante.json`](ejemplos/estudiante.json).

```bash
curl -X POST http://127.0.0.1:8000/predicciones \
  -H "Content-Type: application/json" -H "X-API-Key: <clave>" \
  --data-binary @docs/deployment/ejemplos/estudiante.json
```

```json
{
  "id": "fila-001",
  "probabilidad": 0.2526,
  "alerta": false,
  "advertencias": [],
  "umbral": 0.2543508588710381,
  "modelo": "boosting-2026-12-11-447dff1e"
}
```

**Un listado.** El cliente incluido lee un CSV con las columnas del ICFES, lo envía por lotes y devuelve el mismo archivo con tres columnas más. Solo viajan las columnas del modelo: cualquier otra, incluido el identificador propio, se queda en el equipo y se copia al resultado.

```bash
python scripts/deployment/puntuar_archivo.py docs/deployment/ejemplos/estudiantes.csv resultado.csv \
  --url http://127.0.0.1:8000 --clave <clave>
```

| id | probabilidad | alerta | advertencias |
| --- | --- | --- | --- |
| fila-001 | 0,2526 | No | |
| fila-002 | 0,7582 | Si | |
| fila-003 | 0,0118 | No | |
| fila-004 | 0,3488 | Si | edad ausente o fuera de 14 a 70 años: se usó 17; sin respuestas sobre los bienes del hogar: se usó 2 |

**Desde otro programa**, la ruta por lotes recibe `{"estudiantes": [ ... ]}` y devuelve las predicciones en el mismo orden, con un resumen:

```python
import requests

respuesta = requests.post(
    "http://127.0.0.1:8000/predicciones/lote",
    json={"estudiantes": [estudiante_1, estudiante_2]},
    headers={"X-API-Key": clave},
    timeout=60,
)
respuesta.raise_for_status()
for prediccion in respuesta.json()["predicciones"]:
    print(prediccion["id"], prediccion["probabilidad"], prediccion["alerta"])
```

**Cómo leer la respuesta.**

- `probabilidad` es la probabilidad estimada de quedar en el cuartil inferior nacional del puntaje global. Está bien calibrada: de cada 100 estudiantes con 0,30, cerca de 30 terminan con bajo desempeño.
- `alerta` es verdadera cuando la probabilidad alcanza el umbral. Con ese umbral el modelo marca cerca del 37 % de los estudiantes, entre ellos el 69 % de quienes tendrán bajo desempeño; el 46 % de los marcados lo tiene.
- Para repartir cupos limitados sirve más ordenar por `probabilidad` que usar la alerta.
- La respuesta dice con qué `modelo` y qué `umbral` se calculó, para poder auditarla después.

El modelo prioriza apoyo académico; no debe usarse para negar cupos ni para decisiones individuales de alto impacto. En colegios rurales marca a dos de cada tres estudiantes y detecta menos a los estudiantes urbanos en riesgo (64 %); las limitaciones están en el [reporte del modelo](../modeling/model_report.md).

**Códigos de respuesta.**

| Código | Significado | Qué hacer |
| --- | --- | --- |
| 200 | Predicción calculada | |
| 401 | Falta la clave o no es válida | Revisar el encabezado `X-API-Key` |
| 413 | El lote supera el máximo | Partir el listado; el cliente incluido ya lo hace |
| 422 | Un campo falta o tiene un valor desconocido | La respuesta indica el campo y las opciones válidas |
| 503 | El modelo no está cargado | Revisar el registro del servicio y `GET /listo` |

### Instrucciones de mantenimiento

**Qué vigilar.**

| Señal | Dónde se ve | Cuándo actuar |
| --- | --- | --- |
| Disponibilidad | `GET /listo` | Cualquier respuesta distinta de 200 |
| Tiempo de respuesta | Encabezado `X-Tiempo-Ms` y registro del servicio | El 95 % por encima de 1 segundo |
| Errores | Códigos 5xx en el registro | Cualquier 5xx: el servicio no debería producirlos |
| Solicitudes rechazadas | Proporción de 422 | Un aumento repentino indica que cambió el formato de los datos de origen |
| Tasa de alertas | `alertas_emitidas / estudiantes_evaluados` en `GET /metricas` | Lejos del 37 % esperado en una población como la de entrenamiento |
| Datos incompletos | Advertencias en las respuestas | Muchos municipios desconocidos o edades ausentes |

`GET /metricas` cuenta lo ocurrido en un proceso desde que arrancó y se reinicia con él. Para un historial hay que usar los registros de la plataforma.

**Cuándo reentrenar.** El desempeño real solo se conoce cuando el ICFES publica los resultados, meses después del examen. El ciclo natural es anual:

1. Al publicarse un periodo nuevo, evaluar con él el modelo en servicio: `python scripts/evaluation/aceptacion.py --extra <AAAAP>:7` descarga la muestra y calcula las mismas métricas del [informe de salida](../acceptance/exit_report.md).
2. Reentrenar si el ROC-AUC baja de 0,75 o el *recall* de 0,65, si cambian las categorías del cuestionario o, en todo caso, una vez al año.

**Cómo publicar un modelo nuevo.**

1. Descargar el periodo y regenerar todo: `python scripts/data_acquisition/main.py --periodo <AAAAP>` y `dvc repro`.
2. Revisar los reportes de modelamiento y evaluación.
3. Si cambiaron las medianas de entrenamiento, actualizar `EDAD_POR_DEFECTO` y `BIENES_POR_DEFECTO` en [`entrada.py`](../../src/saber11/deployment/entrada.py).
4. Anotar la huella nueva en [`models/README.md`](../../models/README.md) y la probabilidad del estudiante de ejemplo en `PROBABILIDAD_ESPERADA` de la prueba de humo.
5. Subir el cambio. La integración continua ejecuta las pruebas, construye la imagen y le corre la prueba de humo.
6. Desplegar la imagen nueva, actualizar `SABER11_SHA256_MODELO` y correr la prueba de humo contra el servicio.

**Cómo volver atrás.** Cada imagen corresponde a un commit y contiene su modelo, así que basta desplegar la imagen anterior. En Cloud Run las revisiones previas se conservan y el tráfico se devuelve con `gcloud run services update-traffic saber11-alerta --to-revisions <revisión>=100`.

**Actualización de dependencias.** Cada trimestre, o antes si se publica una vulnerabilidad: cambiar las versiones en `requirements-servicio.txt`, dejar que la integración continua corra las pruebas y la prueba de humo, y desplegar. scikit-learn es la excepción: su versión solo cambia junto con un reentrenamiento, porque el modelo guardado depende de ella.

**Fallas previsibles.**

| Síntoma | Causa probable | Solución |
| --- | --- | --- |
| `GET /listo` responde 503 | No se encontró el modelo o su huella no coincide | El motivo está en el registro. Revisar `SABER11_DIRECTORIO_MODELO` y `SABER11_SHA256_MODELO` |
| Todas las predicciones responden 401 | La clave del cliente no es la del servicio | Comparar con `SABER11_CLAVE_API` |
| Muchas respuestas 422 | El archivo de origen cambió la escritura de una categoría | Leer el detalle del error y corregir el archivo; si la categoría es nueva, hay que reentrenar |
| Respuestas lentas con muchos clientes | Una sola instancia saturada | Agregar instancias o usar la ruta por lotes |
| La primera solicitud tarda varios segundos | La plataforma había apagado la instancia | Es el costo de escalar a cero; se evita con una instancia mínima, que sí se cobra |
| El contenedor se reinicia por memoria | Lotes grandes con 512 MB | Subir a 1 GB o bajar `SABER11_MAXIMO_POR_LOTE` |

### Costos

Precios en dólares, sin impuestos, consultados el 13 de diciembre de 2026 en las páginas oficiales de cada proveedor. Cambian con el tiempo: hay que confirmarlos antes de contratar.

**Infraestructura, por opción.**

| Opción | Costo mensual | Qué incluye | Límite principal |
| --- | --- | --- | --- |
| Equipo o servidor de la secretaría | 0 USD adicionales | Usa un equipo existente | Lo mantiene la propia entidad; sin HTTPS si no se configura |
| Google Cloud Run, escala a cero | Cerca de 0 USD con el uso previsto | Pago por segundo de uso, HTTPS, registros | La primera solicitud tras un periodo sin uso espera el arranque |
| Google Cloud Run, una instancia siempre encendida | Unos 13 USD (1 vCPU y 1 GB en `us-central1`) | Lo anterior, sin espera de arranque | Se paga aunque nadie lo use |
| Render, plan gratuito | 0 USD | 512 MB y 0,1 CPU, HTTPS | Se suspende tras 15 minutos sin tráfico y tarda cerca de un minuto en volver; con 0,1 CPU una predicción puede superar el segundo |
| Render, plan de 0,5 CPU y 512 MB | 7 USD | Siempre encendido, HTTPS | Media CPU: tiempos mayores que los medidos |
| GitHub: repositorio, integración continua y registro de imágenes | 0 USD | Repositorio público | Para un repositorio privado hay una cuota mensual |

**Cómo se calcula Cloud Run.** Con facturación por solicitud se paga el tiempo en que la instancia atiende solicitudes.

| Concepto | `us-central1` | `southamerica-east1` (São Paulo) |
| --- | --- | --- |
| vCPU por segundo | 0,000024 USD | 0,0000336 USD |
| Memoria, GiB por segundo | 0,0000025 USD | 0,0000035 USD |
| Solicitudes | 0,40 USD por millón | 0,40 USD por millón |
| Capa gratuita mensual | 180.000 vCPU-segundo, 360.000 GiB-segundo y 2 millones de solicitudes | Se aplica como descuento a precios de `us-central1` |
| Almacenamiento de la imagen (Artifact Registry) | 0,10 USD por GiB al mes; los primeros 0,5 GiB son gratis, y la imagen ocupa 153 MB | Igual |

Supuesto: en una instancia de 1 vCPU, un lote de 1.000 estudiantes ocupa 1 segundo de CPU. Es cinco veces lo medido en local (0,19 s), para dejar margen.

| Escenario | Uso | Costo en São Paulo, antes de la capa gratuita |
| --- | --- | --- |
| Una secretaría evalúa 20.000 estudiantes en un mes | 20 lotes, 20 segundos de CPU | Menos de 0,01 USD |
| Evaluación nacional, 534.000 estudiantes | 534 lotes, 534 segundos de CPU | 0,02 USD |
| Uso interactivo intenso: un millón de solicitudes individuales al mes, de 0,15 s | 150.000 segundos de CPU | 6 USD |

Los dos primeros quedan muy por debajo de la capa gratuita. La instancia siempre encendida cuesta 0,0000025 USD por vCPU-segundo y por GiB-segundo en reposo: 2.592.000 segundos al mes dan unos 13 USD. Ese precio es el de `us-central1`; el de São Paulo no se confirmó.

**Mantenimiento.** El costo que no desaparece es el tiempo de una persona. Estimación propia, no medida:

| Tarea | Frecuencia | Horas al año |
| --- | --- | --- |
| Revisar registros, tiempos y tasa de alertas | Mensual, media hora | 6 |
| Actualizar dependencias y redesplegar | Trimestral, 2 horas | 8 |
| Reentrenar con el periodo nuevo, evaluar y publicar | Anual | 8 |
| **Total** | | **22** |

El reentrenamiento completo tarda unos 25 minutos de cómputo en un portátil y no necesita infraestructura adicional.

## Limitaciones del despliegue

- **La instancia pública es de demostración.** Corre en el plan gratuito de Render, con 0,1 CPU: se suspende tras 15 minutos sin uso y la primera solicitud siguiente puede tardar cerca de un minuto. Allí solo se corrió la prueba de humo: sus dos llamadas al modelo tomaron unos 0,3 segundos cada una, sin contar la red, frente a 0,1 en local. Las cifras de capacidad de este documento son locales.
- **Las mediciones son locales**, con cliente y servicio en la misma máquina y un procesador cuyos tiempos varían hasta el doble entre rondas.
- **Un solo hilo de modelo por proceso.** Un lote grande retrasa hasta 1 segundo las solicitudes individuales que lleguen mientras se evalúa.
- **Una sola clave compartida**, sin límite de solicitudes por cliente ni usuarios individuales.
- **Los contadores viven en memoria**, por proceso, y se pierden al reiniciar.
- **El desempeño real del modelo no se observa en línea**: el resultado del examen se conoce meses después.
