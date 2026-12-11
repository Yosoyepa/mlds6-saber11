# Definición de los datos

Este documento define los datos que usa el proyecto *Alerta temprana de bajo desempeño en la prueba Saber 11*: de dónde vienen, cómo se obtienen, en qué archivos y formatos se guardan, qué variables contienen y cómo se relacionan con el objetivo del proyecto. La descripción variable por variable está en el [diccionario de datos](data_dictionary.md) y el análisis de su contenido en el [reporte de datos](data_summary.md).

## Relación de los datos con el proyecto

El proyecto busca estimar, antes del examen, la probabilidad de que un estudiante obtenga un puntaje global bajo en Saber 11, para priorizar programas de refuerzo. Los datos se eligieron y se recortaron en función de ese objetivo:

| Elemento del problema | Cómo lo aportan los datos |
| --- | --- |
| **Unidad de análisis** | Cada fila es un estudiante que presentó el examen. Es la misma unidad sobre la que se tomaría la decisión de apoyo |
| **Variable objetivo** | `bajo_desempeno`, derivada de `punt_global`: 1 si el puntaje es inferior a 210, el percentil 25 nacional del periodo |
| **Variables predictoras** | Datos del estudiante, respuestas del cuestionario socioeconómico del hogar y características del colegio. Todas se registran en la inscripción, semanas antes del examen, así que están disponibles en el momento en que se usaría el modelo |
| **Variables excluidas** | Los puntajes por prueba y el nivel de inglés se conocen junto con el objetivo. Usarlos sería fuga de información |
| **Población** | Estudiantes de colegios de todo el país, de calendario A casi en su totalidad (99,5 %). No incluye a quienes se presentan como individuales |
| **Agrupación** | El código DANE del colegio permite partir los datos por colegio y evaluar el modelo en instituciones que no vio al entrenar, que es su uso real |
| **Vigencia** | El recurso llega hasta 2022. El flujo está parametrizado por periodo para repetirlo cuando se publiquen cohortes nuevas |

## Origen de los datos

- **Fuente.** Conjunto *Resultados únicos Saber 11*, publicado por el Instituto Colombiano para la Evaluación de la Educación (ICFES) en el portal de Datos Abiertos de Colombia: <https://www.datos.gov.co/d/kgxf-xxbe> (identificador del recurso: `kgxf-xxbe`).
- **Contenido.** Resultados individuales y anonimizados del examen Saber 11 de 2010 a 2022: 7.109.704 filas y 51 columnas con datos del estudiante, de su hogar, de su colegio y sus puntajes.
- **Licencia.** Creative Commons Attribution-ShareAlike 4.0. Permite usar y transformar los datos citando la fuente y compartiendo lo derivado bajo la misma licencia.
- **Forma de obtención.** Consulta programática a la API SODA del portal (plataforma Socrata). Es pública y no exige credenciales ni registro. Los datos no se copian a mano ni se guardan en el repositorio: se descargan con el script del proyecto.
- **Recorte que usa el proyecto.**
  - *Periodo 2022-4.* Es la aplicación más reciente del recurso. Usar un solo periodo evita mezclar cohortes y cambios en el cuestionario. Los periodos anteriores a 2014-2 quedan descartados de entrada porque no tienen puntaje global.
  - *Muestra sistemática de 1 de cada 10 examinados.* Se conservan los registros cuyo `estu_consecutivo` termina en el dígito 7. Como el consecutivo se asigna de forma secuencial, el filtro es reproducible sin semilla aleatoria y se aplica en el servidor. El resultado, 53.407 estudiantes, es suficiente para un problema tabular y mantiene la descarga cerca de un minuto.
- **Calidad de la fuente.** El recurso publica dos veces cada registro de los periodos 2019-4 y 2022-4 (1.065.888 filas para 532.792 examinados en 2022-4). El proceso de carga elimina esas copias.

## Flujo de los datos

```text
datos.gov.co (API)
      │  scripts/data_acquisition/main.py
      ▼
data/raw/saber11_20224_d7.csv                     106.850 filas x 51 columnas (tal como llega)
      │  saber11.database.cargar_saber11          quita duplicados exactos y asigna tipos
      ▼
datos cargados (en memoria)                       53.407 filas x 51 columnas
      │  scripts/preprocessing/main.py            limpieza, objetivo, partición y faltantes
      ▼
data/processed/saber11_20224_d7_procesado.csv     53.380 filas x 33 columnas, sin faltantes
      │  scripts/eda/main.py
      ▼
docs/data/figuras/ y docs/data/tablas/            14 figuras y 21 tablas del reporte de datos
```

## Especificación de los scripts para la carga de datos

| Etapa | Script | Módulos que usa |
| --- | --- | --- |
| Carga | `scripts/data_acquisition/main.py` y `scripts/data_acquisition/carga_de_datos.ipynb` | `src/saber11/database/carga.py` |
| Preprocesamiento | `scripts/preprocessing/main.py` | `src/saber11/preprocessing/limpieza.py` y `almacenamiento.py` |
| Análisis exploratorio | `scripts/eda/main.py` y `scripts/eda/analisis_exploratorio.ipynb` | `src/saber11/eda/estadisticas.py`, `src/saber11/eda/reporte.py` y `src/saber11/visualization/graficos.py` |
| Pruebas | `tests/` | Verifican el preprocesamiento y las estadísticas con datos sintéticos |

Funciones principales:

| Función | Qué hace |
| --- | --- |
| `saber11.database.obtener_saber11()` | Descarga los datos crudos si no existen y los devuelve cargados (sin duplicados y con tipos) |
| `saber11.preprocessing.preprocesar(datos)` | Aplica limpieza, transformación, partición y manejo de faltantes. Devuelve la tabla procesada y un informe de lo que hizo cada paso |
| `saber11.preprocessing.guardar_procesado()` y `cargar_procesado()` | Escriben y leen la tabla procesada |
| `saber11.eda.reporte.seccion_*()` | Calculan las tablas y figuras de cada sección del reporte de datos |

Ejecución desde la raíz del repositorio:

```bash
pip install -e .                             # instala el paquete y sus dependencias
python scripts/data_acquisition/main.py      # 1. descarga y carga
python scripts/preprocessing/main.py         # 2. preprocesa
python scripts/eda/main.py                   # 3. genera figuras y tablas
```

Cada script acepta `--help`. Los de preprocesamiento y análisis generan lo que les falte: si no hay datos crudos los descargan, y si no hay tabla procesada la construyen. El script de carga admite otros recortes (`--periodo`, `--digitos`) y el de preprocesamiento otros parámetros (`--umbral`, `--fraccion-prueba`).

Desde Python:

```python
from saber11.database import obtener_saber11
from saber11.preprocessing import preprocesar

crudos = obtener_saber11()            # 53.407 filas x 51 columnas
resultado = preprocesar(crudos)       # resultado.datos: 53.380 filas x 33 columnas
```

## Referencias a rutas o bases de datos origen y destino

| | Origen | Destino intermedio | Destino final |
| --- | --- | --- | --- |
| Ubicación | `https://www.datos.gov.co/resource/kgxf-xxbe.csv` | `data/raw/saber11_20224_d7.csv` | `data/processed/saber11_20224_d7_procesado.csv` |
| Tipo | API REST pública (SODA) | Archivo CSV local | Archivo CSV local |
| Filas | 106.850 (con duplicados) | 106.850 | 53.380 |
| Columnas | 51 | 51 | 33 |

### Rutas de origen de datos

- **Ubicación de los archivos de origen.** Los datos no están en archivos sino en una API. La consulta que define el recorte es:

  ```text
  GET https://www.datos.gov.co/resource/kgxf-xxbe.csv
      ?$where=periodo = '20224' AND (estu_consecutivo like '%7')
      &$order=:id
      &$limit=50000
      &$offset=0, 50000, 100000
  ```

  El conteo previo se obtiene del mismo recurso en formato JSON con `$select=count(*)`. Si se define la variable de entorno `SOCRATA_APP_TOKEN`, se envía como encabezado `X-App-Token`; es opcional y solo amplía el límite de solicitudes.

- **Estructura de los archivos de origen.** Respuesta en CSV con codificación UTF-8, una fila de encabezados y 51 columnas con nombres en minúscula. Todas las columnas están declaradas como texto en el portal, incluidos los puntajes. Los valores faltantes llegan como cadenas vacías. Las variables se agrupan así:

  | Bloque | Variables | Contenido |
  | --- | --- | --- |
  | Identificación y control | 4 | Periodo, identificador anónimo del examinado y estado del resultado |
  | Estudiante | 14 | Sexo, fecha de nacimiento, documento, nacionalidad y lugares de residencia y de presentación |
  | Hogar | 9 | Estrato, educación de los padres, tamaño del hogar y bienes (internet, computador, lavadora, automóvil) |
  | Colegio | 17 | Códigos y nombres, sector, zona, jornada, carácter, calendario y ubicación |
  | Resultados | 7 | Puntaje global, puntajes de las cinco pruebas y nivel de inglés |

- **Procedimientos de transformación y limpieza.** Se aplican en dos momentos.

  *En la carga* (`saber11.database.carga`), lo necesario para que los datos sean fieles a la fuente y utilizables:

  1. *Lectura sin interpretación.* Todas las columnas se leen como texto y solo la cadena vacía se toma como faltante. Así se conservan los ceros a la izquierda de los códigos (por ejemplo, el departamento `05`).
  2. *Verificación de integridad.* Se comprueba que las filas recibidas coincidan con el conteo de la API y que estén las 51 columnas esperadas; si no, la carga se detiene con un error.
  3. *Eliminación de duplicados exactos.* Se quitan las filas idénticas en las 51 columnas (53.443 en el recorte).
  4. *Asignación de tipos.* Los seis puntajes pasan a numéricos y `estu_fechanacimiento` a fecha.

  *En el preprocesamiento* (`saber11.preprocessing.limpieza`), lo que prepara los datos para modelar:

  | Paso | Operación | Efecto en el recorte |
  | --- | --- | --- |
  | 1. Limpieza | Se descartan los resultados que el ICFES no ha validado | 27 filas menos |
  | | Se normalizan los textos (espacios sobrantes) | Sin cambio en las categorías |
  | | Se calcula la edad a septiembre de 2022 y se anulan las menores de 14 o mayores de 70 años | 38 edades anuladas, más 7 sin fecha |
  | 2. Transformación | Se construye el objetivo `bajo_desempeno` con el umbral de 210 puntos | 25,01 % de casos positivos |
  | | Se agrupan en `OTRO` los tipos de documento y nacionalidades poco frecuentes | 7 y 3 categorías, respectivamente |
  | | Se derivan `fami_num_bienes` y `estu_reside_mcpio_colegio` | 2 variables nuevas |
  | 3. Partición | Cada colegio se asigna a entrenamiento o prueba según una huella de su código DANE | 42.667 y 10.713 estudiantes |
  | 4. Faltantes | Las categóricas reciben la categoría `Sin información` | 11 variables |
  | | Las numéricas se imputan con la mediana de entrenamiento | 45 edades (mediana 17) y 1.320 conteos de bienes (mediana 2) |
  | 5. Selección | Se conservan llave, objetivo y predictoras | De 51 a 33 columnas |

  La justificación de cada decisión, con las cifras que la respaldan, está en el [reporte de datos](data_summary.md). Los parámetros que se estiman con los datos (las medianas) se calculan solo con la partición de entrenamiento, para que el conjunto de prueba no intervenga en la preparación.

### Base de datos de destino

- **Base de datos de destino.** El proyecto no usa un motor de base de datos: con 53.380 filas, los archivos planos son suficientes y más fáciles de reproducir. Los datos se guardan en la carpeta `data/` del repositorio, que está excluida de Git (`.gitignore`) para no versionar datos en el control de código. Las figuras y tablas del análisis sí se versionan, en `docs/data/`, porque hacen parte del reporte.

- **Estructura y formato de los archivos.**

  | Archivo | Formato | Contenido |
  | --- | --- | --- |
  | `data/raw/saber11_20224_d7.csv` | CSV, UTF-8, separado por comas, con encabezado. 45,5 MB | Datos crudos tal como los entrega la API: 106.850 filas y 51 columnas de texto |
  | `data/raw/saber11_20224_d7.meta.json` | JSON | Fuente, licencia, consulta, fecha y hora de descarga (UTC), filas, columnas y huella SHA-256 del CSV |
  | `data/processed/saber11_20224_d7_procesado.csv` | CSV, UTF-8, separado por comas, con encabezado. 12,8 MB | Tabla procesada: 53.380 filas y 33 columnas, sin valores faltantes |
  | `data/processed/saber11_20224_d7_procesado.meta.json` | JSON | Informe del preprocesamiento: filas descartadas, valores imputados, umbral, tamaños de las particiones y huella SHA-256 del CSV |
  | `docs/data/figuras/*.png` | PNG, 150 ppp | Las 14 figuras del reporte de datos |
  | `docs/data/tablas/*.csv` y `resumen.json` | CSV y JSON, UTF-8 | Las tablas del análisis exploratorio y sus cifras principales |

  El nombre de los archivos incluye el periodo y los dígitos de la muestra. Si se descarga el periodo completo, el sufijo es `_completo` en lugar de `_d<dígitos>`.

- **Variables de la tabla procesada.** Una fila por estudiante, con llave `estu_consecutivo`:

  | Grupo | Columnas | Tipo |
  | --- | --- | --- |
  | Control | `estu_consecutivo`, `cole_cod_dane_establecimiento`, `particion` | Texto |
  | Resultado | `bajo_desempeno` (objetivo), `punt_global` (referencia; no es predictora) | Entero y decimal |
  | Estudiante | `estu_genero`, `estu_tipodocumento`, `estu_nacionalidad`, `estu_privado_libertad`, `estu_reside_mcpio_colegio`, `edad`, `edad_imputada` | 5 de texto y 2 enteras |
  | Hogar | `fami_estratovivienda`, `fami_educacionmadre`, `fami_educacionpadre`, `fami_personashogar`, `fami_cuartoshogar`, `fami_tieneinternet`, `fami_tienecomputador`, `fami_tienelavadora`, `fami_tieneautomovil`, `fami_num_bienes` | 9 de texto y 1 entera |
  | Colegio | `cole_naturaleza`, `cole_area_ubicacion`, `cole_calendario`, `cole_caracter`, `cole_genero`, `cole_jornada`, `cole_bilingue`, `cole_sede_principal`, `cole_depto_ubicacion` | Texto |
  | Geografía | `cole_cod_depto_ubicacion`, `cole_cod_mcpio_ubicacion` | Texto (códigos DIVIPOLA) |

  Al leer el archivo, los códigos deben tratarse como texto para no perder los ceros a la izquierda; `saber11.preprocessing.cargar_procesado` lo hace.

- **Procedimientos de carga y transformación en el destino.** El archivo crudo se guarda sin modificar, de modo que siempre se pueda volver a lo que entregó la fuente. La eliminación de duplicados y la asignación de tipos se aplican al leerlo, no sobre el archivo. La tabla procesada se regenera por completo en cada ejecución del preprocesamiento; nunca se edita a mano.

- **Reproducibilidad.** Dos descargas independientes del recorte produjeron archivos idénticos, con huella SHA-256 `2581985d3ca86af07a7e0f02bc2fbdd1bbe86c16f79960084685b350e781a588`. El preprocesamiento no usa números aleatorios: la partición sale de una huella del código del colegio, así que el mismo archivo crudo produce siempre la misma tabla procesada. Los archivos `.meta.json` permiten comprobar con qué datos exactos se trabajó. Desde la fase de modelamiento, la tubería completa está descrita en `dvc.yaml` y `dvc.lock` guarda la huella de cada insumo y cada resultado: `dvc status` indica si los datos o el modelo locales corresponden al código actual y `dvc repro` vuelve a ejecutar solo las etapas desactualizadas.
