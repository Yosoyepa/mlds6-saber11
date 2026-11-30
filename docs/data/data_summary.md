# Reporte de Datos

Este documento contiene los resultados del análisis exploratorio de datos del proyecto *Alerta temprana de bajo desempeño en la prueba Saber 11*.

Todo lo que aparece aquí se genera con el código del repositorio:

| Qué | Dónde |
| --- | --- |
| Preprocesamiento | `scripts/preprocessing/main.py` y `src/saber11/preprocessing/` |
| Análisis exploratorio | `scripts/eda/main.py`, `src/saber11/eda/` y `src/saber11/visualization/` |
| Ejecución paso a paso, con salidas | [`scripts/eda/analisis_exploratorio.ipynb`](../../scripts/eda/analisis_exploratorio.ipynb) |
| Figuras de este reporte | [`docs/data/figuras/`](figuras) |
| Tablas completas en CSV | [`docs/data/tablas/`](tablas) |

Dos convenciones de lectura:

- La **calidad de los datos** se analiza sobre los datos cargados, antes del preprocesamiento, porque es lo que justifica cada decisión de limpieza.
- La **relación con la variable objetivo** se analiza solo con la partición de entrenamiento (42.667 estudiantes), para no tomar decisiones mirando el conjunto de prueba.

## Resumen general de los datos

| | Datos cargados | Tabla procesada |
| --- | --- | --- |
| Observaciones (estudiantes) | 53.407 | 53.380 |
| Variables | 51 | 33 |
| Tipos de variable | 44 de texto, 6 numéricas, 1 fecha | 28 de texto, 5 numéricas |
| Celdas con valor faltante | 1,36 % | 0 % |
| Filas sin ningún faltante | 73,46 % | 100 % |

Cada fila es un estudiante que presentó el examen Saber 11 en el periodo 2022-4. Los datos cargados provienen de 106.850 filas del archivo crudo, que se reducen a 53.407 al quitar las copias exactas que publica la fuente.

La tabla procesada conserva:

- **3 columnas de control:** la llave del estudiante, el código del colegio y la partición.
- **2 columnas de resultado:** la variable objetivo `bajo_desempeno` y el puntaje global del que se deriva.
- **26 predictoras candidatas:** 23 categóricas (5 del estudiante, 9 del hogar y 9 del colegio), 2 numéricas (`edad` y `fami_num_bienes`) y 1 indicador de edad imputada.
- **2 códigos geográficos** (departamento y municipio del colegio), reservados para construir variables agregadas.

Las 18 columnas restantes de la fuente se retiran por una de estas razones: son resultados del examen (fuga de información), son constantes, duplican otra variable o son nombres y códigos sin valor predictivo. El detalle de cada variable está en el [diccionario de datos](data_dictionary.md).

**Particiones.** Los colegios se reparten entre entrenamiento y prueba de forma determinista, de modo que todos los estudiantes de un colegio quedan en la misma partición. Las dos son comparables:

| Partición | Estudiantes | % | Colegios | Bajo desempeño | Puntaje global medio |
| --- | --- | --- | --- | --- | --- |
| Entrenamiento | 42.667 | 79,93 % | 7.326 | 25,08 % | 249,87 |
| Prueba | 10.713 | 20,07 % | 1.833 | 24,72 % | 250,68 |

**Distribución de las variables numéricas** (datos cargados):

| Variable | n | Media | Desv. est. | Mín. | P25 | Mediana | P75 | Máx. | Asimetría | Atípicos (regla 1,5 RIC) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Lectura crítica | 53.407 | 52,75 | 10,81 | 0 | 45 | 53 | 61 | 100 | 0,03 | 56 (0,10 %) |
| Matemáticas | 53.407 | 50,56 | 12,25 | 15 | 42 | 51 | 59 | 100 | 0,05 | 121 (0,23 %) |
| Inglés | 53.224 | 49,83 | 13,14 | 0 | 39 | 49 | 58 | 100 | 0,60 | 382 (0,72 %) |
| Ciencias naturales | 53.407 | 49,06 | 10,39 | 0 | 41 | 48 | 56 | 100 | 0,35 | 77 (0,14 %) |
| Sociales y ciudadanas | 53.407 | 47,73 | 11,97 | 0 | 38 | 47 | 57 | 100 | 0,21 | 8 (0,01 %) |
| Puntaje global | 53.407 | 250,04 | 51,97 | 88 | 209 | 247 | 287,5 | 450 | 0,28 | 67 (0,13 %) |
| Edad (años) | 53.400 | 17,26 | 2,92 | 0 | 16 | 17 | 18 | 122 | 8,47 | 1.382 (2,59 %) |

Los puntajes son casi simétricos y tienen muy pocos valores atípicos. La edad, en cambio, tiene una cola larga hacia la derecha y valores imposibles (0 y 122 años), que se tratan en la sección siguiente.

La distribución de las variables categóricas (tamaño, participación y tasa de bajo desempeño de cada categoría) está en [`tablas/tasas_por_categoria.csv`](tablas/tasas_por_categoria.csv) y se resume en la sección de variables individuales.

## Resumen de calidad de los datos

| Problema | Magnitud | Acción tomada |
| --- | --- | --- |
| Filas duplicadas en la fuente | 53.443 de 106.850 filas del archivo crudo (50,0 %). Son copias exactas en las 51 columnas | Se eliminan en la carga. Después no queda ninguna llave repetida |
| Resultados no validados por el ICFES | 27 estudiantes en estado `VALIDEZ OFICINA JURÍDICA` | Se descartan: su puntaje no es definitivo |
| Valores faltantes en variables categóricas | 11 predictoras, entre 3,96 % y 18,10 % de las filas | Se reemplazan por la categoría `Sin información` |
| Fechas de nacimiento ausentes o imposibles | 7 sin fecha, 35 con menos de 14 años y 3 con más de 70 | La edad se anula y se imputa con la mediana de entrenamiento (17 años). Se marca con `edad_imputada` |
| Cuestionario del hogar sin responder | 1.258 estudiantes (2,36 %) no respondieron ninguna de las 9 preguntas | Se conservan con `Sin información`. El número de bienes se imputa con la mediana de entrenamiento (2) en 1.320 filas |
| Categorías muy poco frecuentes | Tipos de documento `PE`, `NUIP`, `PET` y `PPT`, y 13 nacionalidades que en conjunto no llegan al 0,1 % de los casos | Se agrupan en `OTRO` |
| Puntajes en cero | Inglés 84, lectura crítica 6, ciencias naturales 1, sociales 1; puntaje global 0 | Se conservan. Los puntajes por prueba no se usan como predictoras y ningún puntaje global es cero |
| Valores extremos de los puntajes | Menos de 0,8 % por prueba según la regla del rango intercuartílico | Se conservan: están dentro de la escala oficial y son resultados reales |
| Textos con espacios sobrantes | Solo en nombres de colegio y sede | Se normalizan todos los textos; los nombres no pasan a la tabla procesada |

**Valores faltantes.** De las 51 variables, 14 tienen algún faltante. Se concentran en `cole_bilingue` (18,10 %) y en el cuestionario socioeconómico (entre 4 % y 7 %).

![Valores faltantes por variable](figuras/01_faltantes.png)

**Los faltantes no son aleatorios.** Antes de decidir cómo tratarlos se comparó la tasa de bajo desempeño de quienes tienen el dato con la de quienes no:

| Variable | Faltantes | Bajo desempeño con dato | Bajo desempeño sin dato | Diferencia |
| --- | --- | --- | --- | --- |
| Colegio bilingüe | 18,10 % | 23,65 % | 31,11 % | +7,46 pp |
| Estrato de la vivienda | 6,71 % | 23,93 % | 39,96 % | +16,03 pp |
| Tiene internet | 5,95 % | 24,05 % | 40,11 % | +16,06 pp |
| Educación de la madre | 5,86 % | 24,04 % | 40,52 % | +16,48 pp |
| Educación del padre | 5,81 % | 24,09 % | 39,81 % | +15,72 pp |
| Tiene automóvil | 4,58 % | 24,44 % | 36,69 % | +12,25 pp |
| Cuartos del hogar | 4,45 % | 24,62 % | 33,16 % | +8,54 pp |
| Tiene computador | 4,39 % | 24,52 % | 35,51 % | +10,99 pp |
| Tiene lavadora | 4,38 % | 24,53 % | 35,28 % | +10,75 pp |
| Personas en el hogar | 4,28 % | 24,57 % | 34,57 % | +10,00 pp |
| Carácter del colegio | 3,96 % | 24,66 % | 33,27 % | +8,61 pp |

![Tasa de bajo desempeño según si la variable tiene dato](figuras/02_faltantes_objetivo.png)

En todas las variables, quien no responde tiene más riesgo que quien responde. Imputar con la categoría más frecuente borraría esa señal y asignaría a estos estudiantes un perfil de menor riesgo del que tienen. Por eso se optó por una categoría explícita, `Sin información`.

El patrón de no respuesta del cuestionario del hogar confirma lo anterior: el 89,95 % de los estudiantes respondió las 9 preguntas y tiene una tasa de 23,53 %; los 1.258 que no respondieron ninguna llegan a 42,37 %.

**Hallazgos de calidad que se conservan como están:**

- **Estratos 5 y 6.** Tienen más bajo desempeño (31,5 % y 42,9 %) que el estrato 3 (17,6 %), contra lo esperado. Reúnen apenas el 2,4 % de los estudiantes y el patrón sugiere errores de autorreporte. Se dejan como categorías separadas para que el modelo aprenda su comportamiento real.
- **Colegio bilingüe.** La categoría `S` (1,1 % de los casos) tiene la misma tasa que los colegios sin información (31,7 %), superior a la de los no bilingües (23,5 %). La variable parece poco confiable.

## Variable objetivo

La variable objetivo es **`bajo_desempeno`**: vale 1 cuando el puntaje global del estudiante es inferior a 210 puntos y 0 en caso contrario.

El umbral de 210 es el **percentil 25 nacional** del puntaje global en 2022-4. Se calculó sobre el periodo completo (532.792 examinados, consultados a la API de la fuente) y no sobre la muestra, de modo que la definición del objetivo no depende de los datos con que se entrena. En el periodo completo, el 24,97 % de los estudiantes queda por debajo.

| Clase | Estudiantes | % |
| --- | --- | --- |
| 1 - Bajo desempeño | 13.350 | 25,01 % |
| 0 - Resto | 40.030 | 74,99 % |

Hay tres casos negativos por cada positivo. Es un desbalance moderado, propio de cómo se definió el objetivo.

![Distribución del puntaje global](figuras/03_puntaje_global.png)

El puntaje global tiene media 250,0, mediana 247 y desviación estándar 52,0, con una leve asimetría positiva (0,28): la cola de puntajes altos es más larga que la de puntajes bajos. No hay acumulación artificial alrededor del umbral, así que el corte no parte un grupo natural de estudiantes.

**Puntajes por prueba.** Las cinco pruebas tienen distribuciones parecidas, centradas cerca de 50. Inglés es la más dispersa y la única con asimetría apreciable (0,60).

![Puntajes por prueba](figuras/04_puntajes_por_prueba.png)

Los puntajes están muy correlacionados entre sí (entre 0,68 y 0,81) y con el puntaje global (entre 0,80 y 0,92). Esto confirma que son resultados del mismo examen: se conocen al mismo tiempo que el objetivo y por eso ninguno puede usarse como predictora.

![Correlación entre los puntajes](figuras/05_correlacion_puntajes.png)

## Variables individuales

En esta sección, la tasa base es la de la partición de entrenamiento: **25,08 %**. En las figuras, una barra que sobrepasa la línea vertical indica una categoría con más riesgo que el promedio. Las categorías con menos de 50 estudiantes se omiten de las figuras porque su tasa es inestable.

### Edad

| Estadística | Valor |
| --- | --- |
| Media / mediana | 17,27 / 17 años |
| Desviación estándar | 2,89 |
| Rango, después de la limpieza | 14 a 70 años |
| Percentil 25 / percentil 75 | 16 / 18 años |
| Asimetría | 7,98 |

El 71,5 % de los estudiantes tiene 16 o 17 años. La relación con el objetivo es la más fuerte de todas las variables y es creciente: 16,0 % de bajo desempeño a los 16 años, 35,0 % a los 18, 55,9 % a los 20 y 66 % de los 25 en adelante. La edad refleja extraedad, repitencia y retorno al sistema educativo de adultos.

![Distribución y tasa de bajo desempeño por edad](figuras/06_edad.png)

*Transformación sugerida:* por la cola larga, conviene truncar la edad (por ejemplo en 25 años) o agruparla en tramos para los modelos lineales. Los modelos de árboles no lo necesitan.

### Hogar

![Bajo desempeño según las variables del hogar](figuras/07_hogar.png)

- **Educación de los padres.** Es un gradiente casi monótono: de 55,4 % cuando la madre no tiene estudios a 6,5 % cuando tiene posgrado. El riesgo cae en cada nivel educativo adicional.
- **Bienes del hogar.** Tener internet (18,6 % frente a 38,6 %) y computador (16,2 % frente a 34,2 %) separa más que tener lavadora o automóvil. La variable derivada `fami_num_bienes` resume las cuatro: de 39,3 % sin ningún bien a 10,8 % con los cuatro.
- **Estrato.** Baja de 53,6 % (sin estrato) a 17,6 % (estrato 3) y vuelve a subir en los estratos 5 y 6, por el problema de autorreporte ya descrito.
- **Tamaño del hogar.** La relación no es lineal: el menor riesgo está en hogares de 3 a 4 personas (20,1 %) y de 3 cuartos (21,8 %), y sube hacia ambos extremos.

*Transformación sugerida:* las variables ordinales (educación, estrato, personas, cuartos) pueden codificarse con su orden, dejando aparte las respuestas `No sabe`, `No Aplica` y `Sin información`, que no expresan un nivel.

### Colegio

![Bajo desempeño según las características del colegio](figuras/08_colegio.png)

- **Jornada.** Es la variable del colegio con más poder de separación: 11,5 % en jornada completa frente a 53,1 % en sabatina y 55,1 % en nocturna. Estas dos jornadas atienden sobre todo a adultos y jóvenes en extraedad.
- **Zona y sector.** 40,4 % en colegios rurales frente a 21,9 % en urbanos; 27,8 % en oficiales frente a 15,8 % en no oficiales.
- **Género del colegio.** Los colegios femeninos (6,2 %) y masculinos (7,9 %) tienen tasas muy bajas, pero reúnen menos del 3 % de los estudiantes.
- **Calendario.** El 99,5 % es calendario A: la variable casi no varía.

### Estudiante

![Bajo desempeño según las características del estudiante](figuras/09_estudiante.png)

- **Tipo de documento.** Quien se inscribe con cédula de ciudadanía (46,6 %) duplica el riesgo de quien usa tarjeta de identidad (21,4 %). No es un efecto del documento: la cédula indica que el estudiante es mayor de edad.
- **Sexo.** La diferencia es pequeña: 26,6 % en mujeres y 23,2 % en hombres.
- **Nacionalidad, privación de la libertad y municipio de residencia.** Las diferencias son mínimas o afectan a muy pocos estudiantes.

### Departamento

![Bajo desempeño por departamento](figuras/10_departamentos.png)

La geografía marca diferencias grandes: de 11,8 % en Boyacá y 12,0 % en Bogotá a 58,5 % en Chocó y 60,8 % en Amazonas. Los departamentos de la periferia (Amazonía, Pacífico y Caribe) concentran las tasas más altas.

*Transformación sugerida:* con 33 categorías, la codificación *one-hot* genera muchas columnas con pocos casos. Es preferible codificar el departamento con su tasa histórica de bajo desempeño, calculada solo con entrenamiento.

## Ranking de variables

Se ordenaron las 25 variables candidatas según su asociación individual con el objetivo, usando tres medidas:

- **V de Cramér** (con corrección de sesgo): asociación entre dos variables categóricas, de 0 a 1.
- **Información mutua:** porcentaje de la incertidumbre del objetivo que la variable resuelve por sí sola.
- **Brecha:** diferencia entre la tasa más alta y la más baja de sus categorías con al menos 100 estudiantes.

La edad entra agrupada en cinco tramos y el número de bienes como categoría.

| # | Variable | Categorías | V de Cramér | Información mutua | Tasa mínima | Tasa máxima | Brecha |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Edad (grupos) | 5 | 0,271 | 6,00 % | 16,0 % | 65,2 % | 49,2 pp |
| 2 | Jornada | 6 | 0,246 | 5,06 % | 11,5 % | 55,1 % | 43,6 pp |
| 3 | Departamento del colegio | 33 | 0,241 | 5,20 % | 11,8 % | 58,5 % | 46,7 pp |
| 4 | Educación de la madre | 13 | 0,237 | 5,12 % | 6,5 % | 55,4 % | 49,0 pp |
| 5 | Número de bienes del hogar | 5 | 0,233 | 5,02 % | 10,8 % | 39,3 % | 28,5 pp |
| 6 | Tiene internet | 3 | 0,218 | 4,05 % | 18,6 % | 39,9 % | 21,3 pp |
| 7 | Educación del padre | 13 | 0,213 | 4,08 % | 6,5 % | 52,2 % | 45,6 pp |
| 8 | Tiene computador | 3 | 0,209 | 3,94 % | 16,2 % | 35,6 % | 19,4 pp |
| 9 | Tipo de documento | 7 | 0,201 | 3,24 % | 21,4 % | 46,6 % | 25,1 pp |
| 10 | Estrato de la vivienda | 8 | 0,190 | 2,97 % | 17,6 % | 53,6 % | 36,0 pp |
| 11 | Zona del colegio | 2 | 0,162 | 2,15 % | 21,9 % | 40,4 % | 18,5 pp |
| 12 | Personas en el hogar | 6 | 0,140 | 1,68 % | 20,1 % | 45,2 % | 25,1 pp |
| 13 | Tiene lavadora | 3 | 0,128 | 1,40 % | 21,8 % | 35,5 % | 13,7 pp |
| 14 | Sector del colegio | 2 | 0,115 | 1,26 % | 15,8 % | 27,8 % | 11,9 pp |
| 15 | Tiene automóvil | 3 | 0,112 | 1,15 % | 17,3 % | 36,9 % | 19,6 pp |
| 16 | Cuartos del hogar | 7 | 0,097 | 0,81 % | 21,8 % | 39,6 % | 17,8 pp |
| 17 | Colegio bilingüe | 3 | 0,074 | 0,47 % | 23,5 % | 31,8 % | 8,2 pp |
| 18 | Género del colegio | 3 | 0,074 | 0,63 % | 6,2 % | 25,6 % | 19,5 pp |
| 19 | Carácter del colegio | 5 | 0,069 | 0,41 % | 23,5 % | 36,2 % | 12,8 pp |
| 20 | Sede principal | 2 | 0,052 | 0,23 % | 24,6 % | 35,1 % | 10,5 pp |
| 21 | Sexo | 2 | 0,039 | 0,14 % | 23,2 % | 26,6 % | 3,4 pp |
| 22 | Privado de la libertad | 2 | 0,019 | 0,03 % | 25,1 % | 25,1 % | 0,0 pp |
| 23 | Vive en el municipio del colegio | 2 | 0,011 | 0,01 % | 25,0 % | 27,7 % | 2,7 pp |
| 24 | Nacionalidad | 3 | 0,007 | 0,01 % | 25,0 % | 28,7 % | 3,7 pp |
| 25 | Calendario | 3 | 0,000 | 0,00 % | 25,1 % | 29,0 % | 3,9 pp |

![Asociación de cada variable con el bajo desempeño](figuras/11_ranking.png)

Lectura del ranking:

- **Ninguna variable es decisiva por sí sola.** La mejor resuelve apenas el 6 % de la incertidumbre del objetivo. El modelo tendrá que combinar muchas señales moderadas, lo que es coherente con una meta de ROC-AUC de 0,75 y no de 0,95.
- **Las diez primeras mezclan los tres bloques:** estudiante (edad, tipo de documento), colegio (jornada, departamento) y hogar (educación de los padres, bienes, estrato).
- **Las cinco últimas casi no aportan** de forma individual. Se mantienen por ahora porque su costo es mínimo y pueden pesar en combinación con otras; la selección definitiva se hará en el modelamiento.
- El ranking mide **asociación, no causalidad**, y tampoco descuenta la redundancia entre variables, que se examina a continuación.

## Relación entre variables explicativas y variable objetivo

### Redundancia entre predictoras

Como casi todas las predictoras son categóricas, la matriz de correlación se construyó con la V de Cramér en lugar del coeficiente de Pearson.

![Asociación entre las variables predictoras](figuras/12_asociacion_predictoras.png)

| Par de variables | V de Cramér |
| --- | --- |
| Tiene computador y tiene lavadora | 0,708 |
| Tiene computador y tiene automóvil | 0,705 |
| Educación de la madre y tiene internet | 0,704 |
| Educación del padre y tiene internet | 0,690 |
| Estrato de la vivienda y tiene internet | 0,676 |
| Personas en el hogar y tiene computador | 0,657 |
| Tipo de documento y nacionalidad | 0,620 |
| Sector del colegio y jornada | 0,533 |
| Educación de la madre y educación del padre | 0,402 |
| Tipo de documento y edad (grupos) | 0,387 |

Tres conclusiones:

1. **Las variables del hogar forman un bloque redundante.** Parte de esa asociación es real (los hogares con más educación tienen más bienes) y parte la produce la categoría `Sin información`, porque quien deja una pregunta sin responder suele dejar varias. El cuestionario se deja sin responder por bloques: 1.580 estudiantes omitieron a la vez estrato, educación de los padres e internet, y 812 omitieron a la vez computador, lavadora, automóvil, personas y cuartos.
2. **El tipo de documento repite información** de la edad (0,39) y de la nacionalidad (0,62).
3. **El bloque del colegio es más independiente**, salvo sector y jornada (0,53): la jornada completa es propia de los colegios no oficiales (45,9 % de sus estudiantes, frente a 5,7 % en los oficiales).

Esta redundancia no afecta a los modelos de árboles, pero vuelve inestables los coeficientes de una regresión logística. Para la línea base convendrá regularizar o resumir el bloque del hogar.

### Efectos combinados

Las desventajas se acumulan. Al cruzar la educación de la madre con el número de bienes, la tasa de bajo desempeño va de 60 % (madre sin estudios y ningún bien) a 2 % (madre con posgrado y los cuatro bienes). Dentro de cada nivel educativo, tener más bienes reduce el riesgo, y viceversa: las dos variables aportan información propia.

![Bajo desempeño según educación de la madre y bienes del hogar](figuras/13_educacion_madre_bienes.png)

También hay interacción entre zona y sector del colegio. La desventaja rural es exclusiva de los colegios oficiales:

| Sector | Rural | Urbano |
| --- | --- | --- |
| Oficial | 42,2 % (6.980 estudiantes) | 23,9 % (26.065) |
| No oficial | 11,0 % (447) | 16,1 % (9.175) |

Un modelo que solo sume efectos no captará este cruce, lo que favorece a los modelos de árboles o a incluir interacciones explícitas.

### Estructura por colegio

Los estudiantes de un mismo colegio se parecen entre sí. La correlación intraclase del objetivo es **0,215**: cerca de una quinta parte de la variabilidad del bajo desempeño ocurre entre colegios y no entre estudiantes de un mismo colegio.

![Distribución de la tasa de bajo desempeño por colegio](figuras/14_colegios.png)

Entre los 1.314 colegios con al menos 10 estudiantes en la muestra de entrenamiento, la tasa mediana es 19,7 %, el 16,8 % no tiene ningún estudiante con bajo desempeño y el 12,1 % tiene más de la mitad.

Esto tiene dos consecuencias. Primera, confirma la decisión de partir los datos por colegio: si estudiantes del mismo colegio quedaran en entrenamiento y en prueba, la evaluación sería optimista. Segunda, una variable agregada por colegio sería muy informativa, pero la muestra tiene una mediana de 4 estudiantes por colegio, así que esos agregados serían ruidosos; habrá que calcularlos con suavizado, o a nivel de municipio.

## Conclusiones clave

1. **Los datos son suficientes y quedaron limpios.** 53.380 estudiantes, 26 predictoras candidatas y ningún valor faltante en la tabla procesada. El principal defecto de la fuente, las filas duplicadas, se corrige en la carga.
2. **La ausencia de respuesta es una señal de riesgo.** Quien no responde el cuestionario tiene hasta 16 puntos porcentuales más de bajo desempeño. Tratar los faltantes como una categoría propia conserva esa señal.
3. **El objetivo está bien definido y moderadamente desbalanceado** (25 % de positivos). El umbral proviene de la distribución nacional, no de la muestra. No se requiere remuestreo; sí métricas adecuadas (ROC-AUC, PR-AUC, *recall* y precisión) y pesos de clase si el modelo lo necesita.
4. **El riesgo se explica por la suma de muchas señales moderadas.** Edad, jornada, departamento, educación de la madre y bienes del hogar encabezan el ranking, pero ninguna resuelve más del 6 % de la incertidumbre.
5. **Hay redundancia en el bloque del hogar e interacciones reales** (zona con sector, educación con bienes). Ambas cosas favorecen a los modelos de ensamble de árboles sobre la línea base lineal.
6. **El colegio importa** (correlación intraclase de 0,21), lo que respalda la partición por colegio y sugiere probar variables agregadas con suavizado.

### Implicaciones para la fase de modelamiento

| Hallazgo | Decisión para el modelamiento |
| --- | --- |
| Desbalance de 3 a 1 | Evaluar con ROC-AUC, PR-AUC, *recall* y precisión; elegir el umbral de decisión según el criterio de *recall* ≥ 0,70 |
| Predictoras categóricas con hasta 33 niveles | Codificación ordinal para las variables con orden y codificación por tasa objetivo (*target encoding*) para departamento y municipio, ajustada solo con entrenamiento |
| Redundancia del bloque del hogar | Regularización en la regresión logística; comparar con `fami_num_bienes` como resumen |
| Interacciones entre variables | Incluir modelos de ensamble de árboles (bosque aleatorio, *gradient boosting*) |
| Cola larga de la edad | Truncar o agrupar la edad en los modelos lineales |
| Estructura por colegio | Validación cruzada agrupada por colegio dentro de entrenamiento; el conjunto de prueba solo se usa en la evaluación final |
| Variables asociadas a poblaciones vulnerables (zona, departamento, estrato) | Reportar las métricas por subgrupo, como exige el criterio de equidad del marco de proyecto |
