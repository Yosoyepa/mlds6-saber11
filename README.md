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
| 3. Modelamiento y extracción de características | `docs/modeling/`, `scripts/training/` | Pendiente |
| 4. Despliegue | `docs/deployment/` | Pendiente |
| 5. Evaluación y entrega final | `docs/acceptance/`, `scripts/evaluation/` | Pendiente |

### Hallazgos de la fase 2

- La tabla procesada tiene 53.380 estudiantes, 26 variables predictoras candidatas y ningún valor faltante.
- No responder el cuestionario socioeconómico es una señal de riesgo: la tasa de bajo desempeño sube de 24 % a cerca de 40 %. Por eso los faltantes se conservan como una categoría propia.
- Las variables más asociadas con el bajo desempeño son la edad, la jornada, el departamento, la educación de la madre y los bienes del hogar. Ninguna basta por sí sola.
- Una quinta parte de la variabilidad del objetivo ocurre entre colegios, así que los datos se parten por colegio para evaluar el modelo en instituciones que no ha visto.

El análisis completo está en el [reporte de datos](docs/data/data_summary.md).

## Cómo reproducir

Requiere Python 3.9 o superior y conexión a internet. No se necesitan credenciales.

```bash
git clone https://github.com/Yosoyepa/mlds6-saber11.git
cd mlds6-saber11
pip install -e .
python scripts/data_acquisition/main.py   # 1. descarga los datos de datos.gov.co (cerca de un minuto)
python scripts/preprocessing/main.py      # 2. limpia, transforma y parte los datos
python scripts/eda/main.py                # 3. genera las figuras y tablas del reporte
```

| Paso | Resultado |
| --- | --- |
| 1. Carga | `data/raw/saber11_20224_d7.csv`: 53.407 estudiantes y 51 columnas una vez quitados los duplicados de la fuente |
| 2. Preprocesamiento | `data/processed/saber11_20224_d7_procesado.csv`: 53.380 estudiantes y 33 columnas, sin faltantes |
| 3. Análisis exploratorio | 14 figuras en `docs/data/figuras/` y 21 tablas en `docs/data/tablas/` |

Cada paso está documentado con sus salidas en un notebook ejecutado:

- [`scripts/data_acquisition/carga_de_datos.ipynb`](scripts/data_acquisition/carga_de_datos.ipynb)
- [`scripts/eda/analisis_exploratorio.ipynb`](scripts/eda/analisis_exploratorio.ipynb) (preprocesamiento y análisis exploratorio)

Para ejecutar las pruebas automáticas:

```bash
pip install -e ".[dev]"
pytest
```

## Estructura del repositorio

* `src`: código del proyecto en Python, como el paquete instalable `saber11`.
  * `src/saber11/database`: adquisición y carga de datos.
  * `src/saber11/preprocessing`: limpieza, transformación, partición y manejo de faltantes.
  * `src/saber11/eda`: estadísticas descriptivas y medidas de asociación.
  * `src/saber11/visualization`: gráficas.
* `scripts`: scripts y notebooks que se ejecutan en cada fase.
* `docs`: documentos definidos en la metodología, uno por fase. `docs/data/figuras` y `docs/data/tablas` contienen los resultados del análisis exploratorio.
* `tests`: pruebas automáticas del preprocesamiento y de las estadísticas.
* `data`: datos descargados y procesados. No se versiona en Git; se regenera con los scripts.
* `pyproject.toml`: definición del paquete y sus dependencias.

## Licencia de los datos

Los datos pertenecen al ICFES y se distribuyen bajo licencia [Creative Commons Attribution-ShareAlike 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Este repositorio no redistribuye los datos: contiene el código que los descarga de la fuente oficial.
