# Alerta temprana de bajo desempeño en la prueba Saber 11

Proyecto aplicado del módulo 6, *Metodologías Ágiles para el Desarrollo de Proyectos de Machine Learning*, del Programa de Formación en Machine Learning y Data Science (MLDS) de la Universidad Nacional de Colombia.

**Autor:** Juan Carlos Andrade Unigarro

## De qué trata

El puntaje del examen Saber 11 condiciona el acceso a la educación superior en Colombia y está muy asociado a condiciones que se conocen antes de la prueba: en los datos de 2022, el 40 % de los estudiantes de colegios rurales quedó en el cuartil inferior nacional, frente al 22 % de los urbanos.

El proyecto construye un modelo de clasificación que estima, con la información disponible al inscribirse al examen (cuestionario socioeconómico y características del colegio), la probabilidad de que un estudiante obtenga un puntaje global bajo, para que secretarías de educación y colegios prioricen sus programas de refuerzo.

- **Datos:** [Resultados únicos Saber 11](https://www.datos.gov.co/d/kgxf-xxbe), ICFES, portal de Datos Abiertos de Colombia (licencia CC BY-SA 4.0). Periodo 2022-4, muestra de 53.407 estudiantes y 51 variables.
- **Objetivo del modelo:** `bajo_desempeno`, que vale 1 cuando el puntaje global es inferior a 210 puntos, el percentil 25 nacional.
- **Metodología:** CRISP-DM, organizado con la plantilla [TDSP](https://github.com/mindlab-unal/tdsp_template) del programa.

## Estado del proyecto

| Fase | Entregables | Estado |
| --- | --- | --- |
| 1. Entendimiento del negocio y carga de datos | [Marco de proyecto](docs/business_understanding/project_charter.md) · [Diccionario de datos](docs/data/data_dictionary.md) · [Código de carga](scripts/data_acquisition/) | Entregada |
| 2. Preprocesamiento y análisis exploratorio | [Reporte de datos](docs/data/data_summary.md) · [Definición de los datos](docs/data/data_definition.md) · [Código de preprocesamiento](scripts/preprocessing/) · [Código de análisis exploratorio](scripts/eda/) | Entregada |
| 3. Modelamiento y extracción de características | [Reporte de línea base](docs/modeling/baseline_models.md) · [Reporte del modelo final](docs/modeling/model_report.md) · [Código de modelamiento](scripts/training/) · [Código de evaluación](scripts/evaluation/) | Entregada |
| 4. Despliegue | [Documento de despliegue e infraestructura](docs/deployment/deploymentdoc.md) · [Código del servicio](src/saber11/deployment/) · [Scripts de despliegue](scripts/deployment/) · [`Dockerfile`](Dockerfile) | Entregada |
| 5. Evaluación y entrega final | [Informe de salida](docs/acceptance/exit_report.md) · [Código de evaluación](scripts/evaluation/) · [Guion del video de presentación](docs/acceptance/presentacion/guion.md) | Entregada |

### Resultados de la fase 5

El modelo, congelado, se volvió a medir con estudiantes que nunca se habían descargado:

| Muestra | Estudiantes | ROC-AUC | *Recall* | Precisión |
| --- | --- | --- | --- | --- |
| 2022 · partición de prueba (medición oficial) | 10.713 | 0,788 | 0,690 | 0,460 |
| 2022 · estudiantes nuevos, colegios no vistos | 21.174 | 0,789 | 0,696 | 0,467 |
| 2022 · estudiantes nuevos, colegios conocidos | 85.382 | 0,799 | 0,705 | 0,476 |
| 2019 · colegios no vistos | 10.980 | 0,798 | 0,733 | 0,478 |

- El resultado de la partición de prueba se repite con el doble de estudiantes y no se degrada con los de 2019, tres años antes del entrenamiento.
- Los veredictos no cambian: de los 7 criterios de éxito se cumplen 5, uno en parte y uno no. El *recall* queda en 0,69 a 0,70 y la línea base lo iguala, aunque marcando a más estudiantes.
- Cuatro de cada diez errores son estudiantes a menos de 20 puntos del corte de 210.
- La brecha de *recall* entre zona rural (0,86) y urbana (0,64) se confirma, y aparece una entre mujeres (0,73) y hombres (0,64).
- El [informe de salida](docs/acceptance/exit_report.md) interpreta los resultados y detalla limitaciones, mejoras y lecciones aprendidas.
- El video de presentación sigue este [guion](docs/acceptance/presentacion/guion.md) y se entrega aparte, por enlace.

### Resultados de la fase 4

El modelo se expone como un servicio web (FastAPI) empaquetado en una imagen de Docker. Mediciones en el equipo de desarrollo, sin red de por medio:

| Uso | Resultado |
| --- | --- |
| Un estudiante por solicitud | Mediana de 63 ms; el 95 % en menos de 0,19 s |
| 64 clientes simultáneos | 210 solicitudes por segundo; el 95 % en menos de 0,55 s |
| Lote de 5.000 estudiantes | Mediana de 0,44 s |

- El servicio devuelve exactamente la misma probabilidad que el modelamiento para los 53.380 estudiantes de la tabla procesada.
- Agrupar las solicitudes simultáneas en una sola llamada al modelo multiplicó por 17 la capacidad con 64 clientes (de 12 a 210 solicitudes por segundo).
- Se comprobó en local y la imagen se construye y se prueba en la integración continua. Hay una instancia de demostración en el plan gratuito de Render, <https://saber11-alerta.onrender.com> ([documentación interactiva](https://saber11-alerta.onrender.com/docs)): se suspende tras 15 minutos sin uso y las predicciones exigen clave. Superó la prueba de humo; los tiempos de esta tabla no se midieron allí.
- El [documento de despliegue](docs/deployment/deploymentdoc.md) cubre infraestructura, seguridad, instalación, uso, mantenimiento y costos (entre 0 y 13 USD al mes según la opción).

### Resultados de la fase 3

Evaluación sobre 10.713 estudiantes de 1.833 colegios que el modelo no vio:

| Modelo | ROC-AUC | *Recall* | Precisión | Estudiantes marcados |
| --- | --- | --- | --- | --- |
| Regla: estrato 1 o sin estrato | 0,554 | 0,388 | 0,313 | 30,6 % |
| Línea base: regresión logística | 0,771 | 0,705 | 0,432 | 40,3 % |
| **Modelo final: *gradient boosting*** | **0,788** | **0,690** | **0,460** | **37,1 %** |

- El modelo final usa 18 variables y casi duplica la cobertura de la regla por estrato con mejor precisión.
- Sus probabilidades están bien calibradas y responde en cerca de 0,1 segundos por estudiante.
- De los 7 criterios de éxito del marco de proyecto cumple 5, uno en parte y uno no; el de despliegue se midió en la fase 4. El *recall* queda un punto por debajo de la meta de 0,70 y el modelo supera a la línea base en precisión pero no en *recall*. La brecha de *recall* entre zona rural (0,85) y urbana (0,64) se revisó y persiste. Todo se analiza en el [reporte del modelo final](docs/modeling/model_report.md).

### Hallazgos de la fase 2

- La tabla procesada tiene 53.380 estudiantes, 26 variables predictoras candidatas y ningún valor faltante.
- No responder el cuestionario socioeconómico es una señal de riesgo: la tasa de bajo desempeño sube de 24 % a cerca de 40 %. Por eso los faltantes se conservan como una categoría propia.
- Las variables más asociadas con el bajo desempeño son la edad, la jornada, el departamento, la educación de la madre y los bienes del hogar. Ninguna basta por sí sola.
- Una quinta parte de la variabilidad del objetivo ocurre entre colegios, así que los datos se parten por colegio para evaluar el modelo en instituciones que no ha visto.

## Cómo reproducir

Requiere Python 3.9 o superior y conexión a internet. No se necesitan credenciales.

```bash
git clone https://github.com/Yosoyepa/mlds6-saber11.git
cd mlds6-saber11
pip install -e .
python scripts/data_acquisition/main.py   # 1. descarga los datos de datos.gov.co (cerca de un minuto)
python scripts/preprocessing/main.py      # 2. limpia, transforma y parte los datos
python scripts/eda/main.py                # 3. genera las figuras y tablas del reporte de datos
python scripts/training/main.py           # 4. compara modelos y entrena el modelo final (cerca de 25 minutos)
python scripts/evaluation/main.py         # 5. evalúa el modelo final en la partición de prueba
python scripts/evaluation/aceptacion.py   # 6. lo vuelve a medir con muestras nuevas de 2022 y de 2019 (descarga cerca de 140 MB)
```

| Paso | Resultado |
| --- | --- |
| 1. Carga | `data/raw/saber11_20224_d7.csv`: 53.407 estudiantes y 51 columnas una vez quitados los duplicados de la fuente |
| 2. Preprocesamiento | `data/processed/saber11_20224_d7_procesado.csv`: 53.380 estudiantes y 33 columnas, sin faltantes |
| 3. Análisis exploratorio | 14 figuras en `docs/data/figuras/` y 21 tablas en `docs/data/tablas/` |
| 4. Modelamiento | Tablas de cada experimento en `docs/modeling/tablas/` y modelo final en `models/` |
| 5. Evaluación | Tablas `07_*` y 7 figuras en `docs/modeling/figuras/` |
| 6. Aceptación | 9 tablas y un resumen en `docs/acceptance/tablas/`, y 3 figuras en `docs/acceptance/figuras/` |

Los resultados del repositorio se obtuvieron con Python 3.12 y las versiones de [`requirements.txt`](requirements.txt). Para reconstruir exactamente ese entorno, reemplace `pip install -e .` por `pip install -r requirements.txt` seguido de `pip install -e . --no-deps`.

El modelamiento se puede ejecutar por etapas con `--etapa` (`linea_base`, `caracteristicas`, `seleccion`, `modelos`, `ajuste`, `final`).

Cada fase está documentada con sus salidas en un notebook ejecutado:

- [`scripts/data_acquisition/carga_de_datos.ipynb`](scripts/data_acquisition/carga_de_datos.ipynb)
- [`scripts/eda/analisis_exploratorio.ipynb`](scripts/eda/analisis_exploratorio.ipynb)
- [`scripts/training/modelamiento.ipynb`](scripts/training/modelamiento.ipynb)

### Herramientas opcionales

```bash
pip install -e ".[dev]"            # pruebas automáticas
pytest

pip install -e ".[tuberia]"        # tubería reproducible con DVC
dvc status                         # ¿los datos y el modelo corresponden al código actual?
dvc repro                          # ejecuta solo las etapas desactualizadas

pip install -e ".[servicio]"       # servicio web (FastAPI)
python scripts/deployment/prueba_de_carga.py

pip install -e ".[experimentos]"   # registro de experimentos y versiones del modelo en MLflow
python scripts/training/main.py --mlflow          # al entrenar
python scripts/training/registrar_en_mlflow.py    # con los resultados ya versionados, sin reentrenar
mlflow ui --backend-store-uri sqlite:///mlflow.db
```

Cada ejecución de MLflow lleva el commit de Git, la versión de los datos según `dvc.lock` y la fase de TDSP, y el modelo final queda como versión del modelo registrado `saber11-bajo-desempeno` con el alias `produccion`. El resumen y las capturas están en [docs/modeling/mlflow](docs/modeling/mlflow/README.md).

### Servir el modelo

El modelo final viene en el repositorio, así que el servicio se puede arrancar sin descargar datos ni entrenar:

```bash
pip install -r requirements-servicio.txt
pip install -e . --no-deps
python scripts/deployment/main.py                                   # http://127.0.0.1:8000/docs
python scripts/deployment/prueba_de_humo.py                         # comprueba el servicio
python scripts/deployment/puntuar_archivo.py docs/deployment/ejemplos/estudiantes.csv resultado.csv
```

Con Docker: `docker build -t saber11-alerta .` y `docker run --rm -p 8000:8000 saber11-alerta`. Los detalles están en el [documento de despliegue](docs/deployment/deploymentdoc.md).

### Usar el modelo entrenado

```python
from saber11.training.final import cargar_modelo

final = cargar_modelo("models")
probabilidad = final.probabilidad(estudiantes)   # probabilidad de bajo desempeño
alerta = final.alerta(estudiantes)               # 1 si supera el umbral de operación
```

## Estructura del repositorio

* `src`: código del proyecto en Python, como el paquete instalable `saber11`.
  * `src/saber11/database`: adquisición y carga de datos.
  * `src/saber11/preprocessing`: limpieza, extracción y selección de características.
  * `src/saber11/eda`: estadísticas descriptivas y medidas de asociación.
  * `src/saber11/models`: modelos de referencia y catálogo de modelos.
  * `src/saber11/training`: comparación de experimentos, ajuste de hiperparámetros y modelo final.
  * `src/saber11/evaluation`: métricas, validación cruzada por colegio y evaluación en prueba.
  * `src/saber11/deployment`: servicio web que expone el modelo.
  * `src/saber11/visualization`: gráficas.
* `scripts`: scripts y notebooks que se ejecutan en cada fase.
* `docs`: documentos definidos en la metodología, uno por fase, con sus figuras y tablas. En `docs/acceptance/presentacion` está el guion del video del proyecto.
* `tests`: pruebas automáticas.
* `dvc.yaml` y `dvc.lock`: tubería reproducible y huella de cada insumo y resultado.
* `data`: datos. No se versionan en Git; se regeneran con los scripts.
* `models`: modelo final que sirve el despliegue, con su ficha.
* `Dockerfile`, `render.yaml` y `.github/workflows/ci.yml`: imagen del servicio, despliegue en Render e integración continua.
* `pyproject.toml`: definición del paquete y sus dependencias. `requirements.txt` y `requirements-servicio.txt` fijan las versiones exactas con que se probaron el análisis y el servicio.

## Licencia de los datos

Los datos pertenecen al ICFES y se distribuyen bajo licencia [Creative Commons Attribution-ShareAlike 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Este repositorio no redistribuye los datos: contiene el código que los descarga de la fuente oficial.
