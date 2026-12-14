# Informe de salida

**Proyecto:** Alerta temprana de bajo desempeño en la prueba Saber 11
**Autor:** Juan Carlos Andrade Unigarro
**Fase:** 5 · Evaluación y entrega final

## Resumen Ejecutivo

El proyecto construyó un modelo que estima, con datos conocidos al momento de la inscripción, la probabilidad de que un estudiante quede en el cuartil inferior del examen Saber 11. Sirve para que una secretaría de educación o un colegio decida a quién ofrecer primero apoyo académico. El modelo está publicado como servicio web y todo el trabajo se reproduce desde el repositorio.

En esta última fase el modelo se volvió a medir con **estudiantes que nunca se habían descargado**: otra muestra de 2022 y el periodo 2019. El modelo, su umbral y las reglas de preparación de datos estaban congelados.

| Pregunta | Respuesta |
| --- | --- |
| ¿El resultado de la partición de prueba fue suerte? | No. Con 21.174 estudiantes nuevos en 1.976 colegios que el modelo no vio, el ROC-AUC es 0,789, el *recall* 0,696 y la precisión 0,467. La partición de prueba había dado 0,788, 0,690 y 0,460 |
| ¿Se sostiene en otro año? | Sí, hacia atrás. Con los estudiantes de 2019 el ROC-AUC es 0,798 y el *recall* 0,733, con probabilidades calibradas. No hay datos posteriores a 2022 para probarlo hacia adelante |
| ¿Cumple los criterios de éxito del marco de proyecto? | Cinco de siete. El *recall* queda en 0,69 a 0,70, justo por debajo de la meta de 0,70, y el modelo supera a la línea base en precisión pero no en *recall*. La nueva muestra confirma los dos resultados |
| ¿Es mejor que lo que se hace hoy? | Sí. Frente a priorizar por estrato, alcanza al 70 % de los estudiantes en riesgo en lugar del 39 %, con 47 % de precisión en lugar de 31 % |
| ¿Cuál es su mayor debilidad? | Detecta al 86 % de los estudiantes rurales en riesgo y solo al 64 % de los urbanos. Además, cuatro de cada diez errores son estudiantes a menos de 20 puntos del corte |

**Recomendación.** El modelo se acepta para su uso previsto: ordenar a los estudiantes por riesgo para repartir cupos de apoyo académico. No se acepta para decisiones individuales de alto impacto ni para negar un servicio, y antes de un uso real falta lo que este proyecto no pudo hacer: validarlo con una secretaría de educación y con un periodo posterior a 2022.

## Resultados del proyecto

### Entregables por etapa

| Etapa | Qué se hizo | Resultado principal | Entregables |
| --- | --- | --- | --- |
| 1. Entendimiento del negocio y carga de datos | Se definió el problema, los usuarios, la variable objetivo y siete criterios de éxito. Se programó la descarga desde datos.gov.co | 53.407 estudiantes del periodo 2022-4, una muestra sistemática y reproducible del 10 % | [Marco de proyecto](../business_understanding/project_charter.md), [diccionario de datos](../data/data_dictionary.md), [`scripts/data_acquisition`](../../scripts/data_acquisition) |
| 2. Preprocesamiento y análisis exploratorio | Limpieza, variable objetivo, tratamiento de faltantes y partición por colegio. 14 figuras y 21 tablas | No responder el cuestionario es una señal de riesgo: la tasa de bajo desempeño sube de 24 % a cerca de 40 % | [Reporte de datos](../data/data_summary.md), [definición de los datos](../data/data_definition.md), [`scripts/preprocessing`](../../scripts/preprocessing), [`scripts/eda`](../../scripts/eda) |
| 3. Modelamiento | Línea base, ingeniería y selección de variables, cuatro familias de modelos, ajuste de hiperparámetros y evaluación en prueba | *Gradient boosting* con 18 variables: ROC-AUC 0,788, *recall* 0,690 y precisión 0,460 | [Línea base](../modeling/baseline_models.md), [reporte del modelo](../modeling/model_report.md), [`scripts/training`](../../scripts/training) |
| 4. Despliegue | Servicio web, imagen de Docker, integración continua, prueba de carga y publicación en Render | El 95 % de las solicitudes en 0,18 s; 210 solicitudes por segundo con 64 clientes | [Documento de despliegue](../deployment/deploymentdoc.md), [`src/saber11/deployment`](../../src/saber11/deployment), [`scripts/deployment`](../../scripts/deployment) |
| 5. Evaluación y entrega final | Nueva medición con datos externos, análisis de errores y este informe | El resultado se repite con estudiantes nuevos y no se degrada en 2019 | Este informe, [`scripts/evaluation`](../../scripts/evaluation), [guion del video](presentacion/guion.md) |

El repositorio tiene 88 pruebas automáticas, una tubería de DVC con seis etapas e integración continua que construye y prueba la imagen del servicio en cada cambio.

### Código de evaluación

| Script | Qué mide | Con qué datos |
| --- | --- | --- |
| [`scripts/evaluation/main.py`](../../scripts/evaluation/main.py) | Métricas con intervalos de confianza, matriz de confusión, calibración, ganancias, subgrupos y criterios de éxito | La partición de prueba: 10.713 estudiantes de 1.833 colegios. Se usó una sola vez, al final del modelamiento |
| [`scripts/evaluation/aceptacion.py`](../../scripts/evaluation/aceptacion.py) | Lo mismo, más los modelos de referencia, la detección por franja de puntaje y las brechas entre grupos con su intervalo | Muestras que no se usaron para construir el modelo. Se descargan de la fuente |

```bash
python scripts/evaluation/main.py                           # partición de prueba
python scripts/evaluation/aceptacion.py                     # muestras nuevas de 2022 y de 2019
python scripts/evaluation/aceptacion.py --extra 20224:1,2   # agrega cualquier otro periodo o muestra
```

Tres decisiones de diseño hacen que la segunda medición sea confiable y que sirva para los años siguientes:

- **Nada se estima con los datos nuevos.** Las medianas de imputación, las categorías y el umbral son los de entrenamiento. Una prueba automática comprueba que la preparación de datos externos reproduce fila por fila la tabla procesada original.
- **Escala con el tamaño de la muestra.** El modelo puntúa por bloques, a unos 90.000 estudiantes por segundo, de modo que la memoria no depende del tamaño del archivo. La evaluación completa de las cinco muestras, 214.000 estudiantes con 500 remuestreos por intervalo, tarda cerca de dos minutos una vez descargados los datos.
- **Sirve para el mantenimiento.** La opción `--extra` evalúa el modelo en servicio con cualquier periodo que publique el ICFES, que es el primer paso del ciclo anual descrito en el [documento de despliegue](../deployment/deploymentdoc.md).

Los intervalos de confianza se calculan remuestreando colegios completos, porque los estudiantes de un mismo colegio no son observaciones independientes. Las tablas quedan en [`tablas/`](tablas) y las figuras en [`figuras/`](figuras).

### Evaluación del modelo final

**Muestras.** El modelo se entrenó con 42.667 estudiantes de 7.326 colegios. Se evaluó con cinco conjuntos distintos:

| Muestra | Estudiantes | Colegios | Tasa de bajo desempeño | ROC-AUC | *Recall* | Precisión | Marcados |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **2022 · partición de prueba (medición oficial)** | 10.713 | 1.833 | 24,7 % | **0,788** (0,774 a 0,800) | **0,690** (0,664 a 0,715) | **0,460** (0,443 a 0,479) | 37,1 % |
| 2022 · estudiantes nuevos, colegios no vistos | 21.174 | 1.976 | 25,0 % | 0,789 (0,779 a 0,799) | 0,696 (0,676 a 0,716) | 0,467 (0,451 a 0,482) | 37,2 % |
| 2022 · estudiantes nuevos, colegios conocidos | 85.382 | 7.933 | 24,9 % | 0,799 (0,794 a 0,804) | 0,705 (0,696 a 0,717) | 0,476 (0,469 a 0,484) | 36,9 % |
| 2019 · colegios no vistos | 10.980 | 1.836 | 26,0 % | 0,798 (0,786 a 0,810) | 0,733 (0,706 a 0,756) | 0,478 (0,458 a 0,497) | 39,9 % |
| 2019 · colegios conocidos | 43.555 | 7.236 | 26,5 % | 0,804 (0,798 a 0,809) | 0,738 (0,725 a 0,749) | 0,486 (0,476 a 0,495) | 40,2 % |

Entre paréntesis, el intervalo de confianza del 95 %. "Colegios no vistos" son los de la partición de prueba: ningún estudiante suyo participó en el entrenamiento. "Colegios conocidos" son aquellos de los que el modelo vio a otros estudiantes.

![Métricas del modelo en cada muestra](figuras/01_metricas_por_muestra.png)

**Frente a los modelos de referencia**, con los estudiantes nuevos de 2022 en colegios no vistos:

| Modelo | ROC-AUC | *Recall* | Precisión | Marcados | Precisión a igual *recall* de 0,70 |
| --- | --- | --- | --- | --- | --- |
| Regla: estrato 1 o sin estrato | 0,55 | 0,389 | 0,307 | 31,6 % | No aplica |
| Línea base: regresión logística | 0,769 | 0,698 | 0,432 | 40,3 % | 0,431 |
| **Modelo final: *gradient boosting*** | **0,789** | **0,696** | **0,467** | **37,2 %** | **0,466** |

### Interpretación de los resultados

**1. La medición oficial no fue suerte.** La muestra nueva tiene el doble de estudiantes que la partición de prueba y ninguno en común con ella. Las tres métricas difieren en menos de 0,01 de la medición oficial y caen dentro de sus intervalos. El resultado del modelo es, por tanto, una propiedad del modelo y no de los 10.713 estudiantes con que se midió.

**2. El *recall* queda justo por debajo de la meta, y ahora se sabe con más certeza.** Las dos mediciones en colegios no vistos dan 0,690 y 0,696. El umbral se fijó para alcanzar 0,70 con las predicciones fuera de muestra del entrenamiento y, al pasar a colegios nuevos, la cobertura cae cerca de medio punto. En la práctica: de cada 10 estudiantes que tendrán bajo desempeño, el modelo marca 7 y deja pasar 3.

**3. Frente a la línea base, el modelo gana en eficiencia, no en cobertura.** Los dos modelos encuentran la misma proporción de estudiantes en riesgo (0,696 y 0,698), pero el modelo final lo hace marcando al 37,2 % de los estudiantes y la línea base al 40,3 %. Por cada 100.000 inscritos son 3.100 estudiantes menos que atender para llegar a los mismos en riesgo. Es una mejora real pero modesta: una regresión logística bien hecha ya captura casi toda la señal de estas variables. En 2019 pasa lo mismo: la línea base cubre un punto más (0,744 frente a 0,733) marcando al 43,8 % de los estudiantes, y el modelo final al 39,9 %.

**4. Frente a la práctica actual, la diferencia es grande.** La regla de priorizar estrato 1 o sin estrato marca a un número parecido de estudiantes (31,6 %) y solo alcanza al 39 % de los que están en riesgo. El modelo alcanza al 70 %.

**5. Conocer el colegio ayuda poco.** Con estudiantes nuevos de colegios de los que el modelo ya vio a otros estudiantes, el ROC-AUC sube de 0,789 a 0,799 y el *recall* de 0,696 a 0,705. La identidad del colegio no es una variable del modelo, así que la mejora es pequeña; la explicación más probable es el municipio, cuya tasa histórica se aprende con los colegios de entrenamiento. Es el escenario más parecido al uso real, en el que una secretaría evalúa cada año a los mismos colegios.

**6. En 2019 el modelo no se degrada.** Aplicado tres años antes del periodo de entrenamiento, discrimina igual o mejor (ROC-AUC 0,798) y sus probabilidades siguen calibradas: estima 26,5 % de bajo desempeño en promedio y se observa 26,0 %. El *recall* sube a 0,733: en 2019 hay más estudiantes bajo los 210 puntos y el modelo marca a más (39,9 %). El cuestionario tampoco cambió: la única categoría que el modelo no conocía son 12 estudiantes sin sexo registrado. Esta prueba mira hacia atrás; dice que la relación entre las variables y el resultado es estable, no que lo seguirá siendo.

![Calibración en 2022 y 2019](figuras/03_calibracion_por_periodo.png)

**7. Los errores se concentran cerca del corte.** El objetivo parte a los estudiantes en un punto fijo, 210, pero el riesgo es gradual:

![Estudiantes marcados según el puntaje que obtuvieron](figuras/02_deteccion_por_puntaje.png)

- El modelo marca al 85 % de quienes sacaron menos de 170 puntos y al 60 % de quienes quedaron entre 200 y 210.
- De los estudiantes en riesgo que no detecta, el 60 % obtuvo entre 190 y 210 puntos: estuvieron a menos de 20 puntos de no contar como bajo desempeño.
- De las falsas alertas, el 59 % obtuvo menos de 250 puntos. No tuvieron bajo desempeño según la definición, pero quedaron en la mitad inferior de la distribución: recibir apoyo no es un desperdicio evidente.
- Entre quienes superaron los 330 puntos, el modelo marca al 6 %.

Parte del error es, entonces, consecuencia de convertir un puntaje continuo en una etiqueta de sí o no, y ningún modelo lo eliminaría.

**8. Las probabilidades sirven para repartir cupos.** Ordenando por probabilidad, en la muestra nueva:

| Se atiende al | Se alcanza a | Tasa de bajo desempeño en el grupo |
| --- | --- | --- |
| 10 % de mayor riesgo | 28 % de los estudiantes en riesgo | 69 % |
| 20 % | 47 % | 59 % |
| 30 % | 61 % | 51 % |
| 40 % | 72 % | 45 % |

Una secretaría con cupos para el 10 % de sus estudiantes acierta en 7 de cada 10 si sigue el orden del modelo. La tasa del grupo es acumulada.

**9. La cobertura no es pareja entre grupos.** Con el mismo umbral, en la muestra nueva:

| Diferencia de *recall* | Valor | Intervalo del 95 % | Partición de prueba |
| --- | --- | --- | --- |
| Zona rural menos urbana | 0,223 | 0,183 a 0,260 | 0,215 |
| Mujeres menos hombres | 0,087 | 0,060 a 0,114 | 0,054 |
| Sector oficial menos no oficial | 0,074 | 0,008 a 0,157 | 0,019 |

- **Zona.** El modelo detecta al 86 % de los estudiantes rurales en riesgo y al 64 % de los urbanos. No es que funcione mejor en el campo: marca a dos de cada tres estudiantes rurales (67 %), porque allí el riesgo de base es 40 %. La brecha se repite con una muestra el doble de grande, así que es estructural.
- **Sexo.** El modelo detecta más a las mujeres en riesgo (73 %) que a los hombres (64 %). La brecha medida ahora, 0,087, es mayor que la de la partición de prueba y su intervalo alcanza 0,10. Es un hallazgo de esta fase.
- **Jornadas nocturna y sabatina.** El modelo marca a más del 91 % de sus estudiantes. Allí no prioriza: señala a casi todos.

### Criterios de éxito

| Criterio | Meta del marco de proyecto | Partición de prueba | Muestra nueva | ¿Cumple? |
| --- | --- | --- | --- | --- |
| Capacidad de discriminación | ROC-AUC ≥ 0,75 | 0,788 | 0,789 | Sí |
| Cobertura de los estudiantes en riesgo | *Recall* ≥ 0,70 | 0,690 | 0,696 | No, por menos de un punto |
| Eficiencia de la focalización | Precisión ≥ 0,40 | 0,460 | 0,467 | Sí |
| Valor frente a la práctica actual | Supera a la regla por estrato y a la línea base en *recall* y precisión | Supera a la regla en ambas; a la línea base solo en precisión | Igual | Parcial |
| Equidad | Brecha de *recall* reportada; si supera 0,10, se revisa el umbral | Zona 0,215: revisada | Zona 0,223 | Sí, como quedó escrito: se reportó y se revisó. La brecha persiste |
| Reproducibilidad | Cada etapa corre con un comando y sin credenciales | Comprobado en un clon limpio | No aplica | Sí |
| Despliegue | Respuesta del servicio en menos de 1 segundo | El 95 % en 0,18 s; 0,54 s con 64 clientes | No aplica | Sí, en mediciones locales |

Cinco criterios cumplidos, uno parcial y uno no cumplido. La muestra nueva no cambia ningún veredicto.

Sobre el criterio de equidad: revisar el umbral significó comparar un umbral único con uno por zona. Con umbrales por zona el *recall* se iguala (0,70 urbano y 0,67 rural), pero la precisión total baja de 0,46 a 0,43 y se marca a más estudiantes. Elegir entre las dos opciones es una decisión de política educativa, no técnica; el servicio opera con el umbral único y el análisis está en el [reporte del modelo](../modeling/model_report.md).

### Relevancia para el negocio

Las cifras siguientes aplican las tasas medidas a los cerca de 534.000 estudiantes de un periodo completo. Son una proyección, no una medición.

| | Regla por estrato | Modelo |
| --- | --- | --- |
| Estudiantes marcados | 169.000 | 199.000 |
| Estudiantes en riesgo alcanzados, de 133.000 | 52.000 | 93.000 |
| Estudiantes marcados que no estaban en riesgo | 117.000 | 106.000 |

Con un esfuerzo parecido, el modelo llega a unos 41.000 estudiantes en riesgo más que la regla. Lo que el proyecto no puede afirmar es cuánto mejora el puntaje de un estudiante por recibir apoyo: eso depende de la intervención, no del modelo.

## Limitaciones del modelo

**De desempeño**

- **Deja pasar a 3 de cada 10 estudiantes en riesgo** y no alcanza la meta de *recall*. Para subirla hay que bajar el umbral y aceptar más falsas alertas: con las variables actuales no hay otra salida.
- **De cada 100 estudiantes marcados, 53 no tendrán bajo desempeño.** Aunque la mayoría queda en la mitad inferior, el modelo no sirve para afirmar nada sobre un estudiante en particular.
- **La ganancia sobre una regresión logística es pequeña** (0,02 de ROC-AUC). El límite lo ponen las variables, no el algoritmo.

**De equidad**

- **Detecta menos a los estudiantes urbanos en riesgo** (64 % frente a 86 % de los rurales), y la brecha se confirmó con datos nuevos.
- **Detecta menos a los hombres en riesgo** (64 % frente a 73 %), con una brecha que puede superar 0,10.
- **En zona rural y en jornadas nocturna y sabatina casi no prioriza**, porque marca a la mayoría de los estudiantes.

**De los datos**

- **Solo usa variables socioeconómicas y del colegio.** No conoce el historial académico del estudiante, que es el mejor predictor de un examen.
- **El objetivo es un corte fijo en 210 puntos**, el percentil 25 de 2022. En otro año ese puntaje separa a una proporción distinta (26 % en 2019), y el corte convierte en errores a estudiantes que quedaron a pocos puntos.
- **El cuestionario es autodeclarado.** Si cambia la forma de diligenciarlo, cambia el significado de no responder, que hoy es una de las señales del modelo.
- **Se entrenó con una muestra del 10 % de un solo periodo**, de calendario A. No se midió cuánto mejoraría con el periodo completo ni cómo se comporta en colegios de calendario B.

**De la validación**

- **No hay validación hacia adelante.** La fuente no tiene periodos posteriores a 2022, ni los de calendario A de 2020 y 2021. La prueba con 2019 muestra estabilidad, pero no cubre los años de pandemia ni garantiza el futuro.
- **No hubo aceptación de un usuario real.** Los criterios los fijó el propio proyecto y ninguna secretaría de educación revisó si el 37 % de estudiantes marcados es una carga que puede atender.
- **Predice, no explica ni mide impacto.** Que un estudiante esté marcado no dice por qué está en riesgo ni si el apoyo le servirá.

**Del despliegue**

- **La instancia pública es de demostración**: plan gratuito, una sola clave compartida y sin monitoreo. Las mediciones de capacidad son locales.

## Posibles mejoras

| Mejora | Por qué | Esfuerzo |
| --- | --- | --- |
| Agregar el desempeño histórico del colegio (su promedio en periodos anteriores) | Está en la misma fuente, se conoce antes de la inscripción y ataca la limitación principal: la falta de información académica | Bajo |
| Entrenar con el periodo completo y con varios años | Hoy se usa el 10 % de un periodo. Más datos estabilizan las tasas por municipio | Bajo |
| Predecir el puntaje o el percentil en lugar de una etiqueta | Evita que estudiantes a pocos puntos del corte cuenten como aciertos o errores | Medio |
| Decidir con la secretaría entre umbral único y umbrales por zona | Los umbrales por zona igualan el *recall*; el costo en precisión ya está medido | Bajo, pero no es una decisión técnica |
| Revisar la brecha entre hombres y mujeres | Apareció en esta fase y está cerca del límite que fijó el proyecto | Medio |
| Evaluar con cada periodo nuevo que publique el ICFES | Es la validación hacia adelante que falta. El comando ya existe: `aceptacion.py --extra` | Bajo |
| Hacer un piloto con una secretaría de educación | Valida si la lista priorizada es útil y permite medir el efecto del apoyo | Alto |
| Explicar cada alerta (por ejemplo, con valores SHAP) | Un orientador necesita saber por qué un estudiante aparece marcado | Medio |
| Pasar el servicio a una instancia paga con clave por usuario y límite de solicitudes | Requisito para un uso real con datos de menores | Medio |

## Lecciones aprendidas

**Sobre los datos**

- **Revisar la fuente antes de confiar en ella.** La API entrega cada registro dos veces. Se detectó al cargar porque el código compara el número de filas con el de identificadores únicos.
- **Un valor faltante puede ser información.** Quienes no responden el cuestionario tienen 40 % de bajo desempeño frente a 24 %. Imputar con el valor más común habría borrado una de las mejores señales.
- **La forma de partir los datos decide qué tan creíble es la evaluación.** Partir por colegio, y no al azar, dio métricas más bajas y más honestas. La muestra nueva lo confirma: los colegios conocidos dan un punto más de ROC-AUC.

**Sobre el modelamiento**

- **Una línea base seria es indispensable.** La regresión logística llegó a 0,77 de ROC-AUC; el mejor modelo, tras ajustar hiperparámetros, a 0,79. Sin la línea base el resultado habría parecido mejor de lo que es.
- **El umbral no se traslada exactamente.** Se fijó para 0,70 de *recall* con las predicciones fuera de muestra y dio 0,69 en colegios nuevos. Una meta que coincide con el punto donde se fija el umbral se incumple la mitad de las veces por azar; convenía fijar el umbral con margen o escribir la meta con tolerancia.
- **No tocar el umbral después de ver la prueba.** Habría bastado moverlo un poco para cumplir la meta. No se hizo, y por eso la segunda medición vale como confirmación.

**Sobre la evaluación**

- **Una sola medición engaña por su precisión aparente.** El intervalo del *recall* en prueba era de 5 puntos. Con una fuente abierta, volver a medir con datos nuevos costó poco y triplicó la evidencia en colegios no vistos.
- **Los criterios de éxito deben vivir en un solo lugar.** El reporte del modelo llegó a evaluar criterios redactados distinto a los del marco de proyecto. Se corrigió en la fase 3 y en esta fase el código genera la tabla con la redacción del marco.

**Sobre el despliegue**

- **Medir antes de optimizar.** La primera versión del servicio atendía 12 solicitudes por segundo sin importar la carga. La medición mostró un costo fijo por llamada al modelo, y agrupar las solicitudes simultáneas lo llevó a 210.
- **La paridad entre entrenamiento y servicio se prueba, no se supone.** El servicio reutiliza las funciones del preprocesamiento y una prueba compara sus probabilidades con las del modelamiento para los 53.380 estudiantes.
- **Un despliegue no está hecho hasta que se prueba desplegado.** La imagen se verificó en la integración continua y la instancia pública con una prueba de humo que conoce la probabilidad esperada.

**Recomendaciones para futuros proyectos**

1. Escribir los criterios de éxito con su tolerancia y con la forma exacta en que se medirán.
2. Reservar desde el inicio una segunda muestra que no se toque hasta el final.
3. Empezar por la línea base y por la regla que usa hoy el negocio.
4. Incluir a un usuario real antes de fijar las metas.
5. Automatizar desde la primera fase: un comando por etapa, pruebas y una tubería que diga qué está desactualizado.

## Impacto del proyecto

**En el negocio.** El proyecto muestra que con datos que el ICFES ya recoge en la inscripción se puede priorizar el apoyo académico mucho mejor que con el estrato: la misma cantidad de cupos llega a casi el doble de estudiantes en riesgo. El costo de operación es marginal: el servicio corre en una instancia gratuita y evalúa un periodo nacional completo en cerca de un minuto.

**Para quien lo use.** Una secretaría de educación obtiene una lista ordenada por riesgo a partir de un archivo con las columnas del ICFES, sin instalar nada ni entregar identificadores de los estudiantes.

**Riesgos de uso.** Una lista de estudiantes "en riesgo" puede estigmatizar. El modelo se construyó para ofrecer apoyo, no para negar cupos ni clasificar colegios, y marca con más frecuencia a estudiantes rurales, de jornadas nocturnas y de hogares con menos recursos. Cualquier uso real necesita reglas sobre quién ve la lista y para qué.

**Áreas de mejora y desarrollo futuro.** Las tres con mayor retorno son agregar el desempeño histórico del colegio, validar con un periodo posterior a 2022 y hacer un piloto con una secretaría. Están descritas en [Posibles mejoras](#posibles-mejoras).

## Conclusiones

1. **El objetivo del proyecto se cumplió en lo esencial.** Hay un modelo que discrimina con ROC-AUC de 0,79, casi duplica la cobertura de la regla por estrato, está desplegado y se reproduce de principio a fin.
2. **El resultado es confiable.** Se repitió con 21.174 estudiantes nuevos en colegios no vistos y no se degradó con los de 2019.
3. **Dos criterios no se cumplen del todo, y así queda reportado.** El *recall* queda en 0,69 a 0,70 y la ventaja sobre la línea base es de eficiencia, no de cobertura.
4. **El límite del modelo está en los datos.** Con variables socioeconómicas el techo está cerca de 0,80 de ROC-AUC. La mejora más prometedora es agregar información académica, empezando por el historial del colegio.
5. **La brecha entre zona rural y urbana es la debilidad más seria** y su solución es una decisión de política, no un ajuste técnico.
6. **Falta la validación que no depende del código:** un periodo posterior a 2022 y un usuario real.

## Presentación del proyecto

- [Video de presentación](presentacion/video_proyecto_saber11.mp4), de menos de cinco minutos, con sus [subtítulos](presentacion/subtitulos.srt).
- [Guion del video](presentacion/guion.md), con el tiempo de cada escena.
- [Diapositivas](presentacion/diapositivas) usadas en el video.

La narración del video es una voz sintética que lee el guion.

## Agradecimientos

- Al **ICFES** y al portal **Datos Abiertos Colombia** (datos.gov.co), por publicar los resultados del examen con licencia abierta. Sin esa fuente no habrían sido posibles ni el proyecto ni la segunda medición de esta fase.
- Al equipo docente del programa **Machine Learning and Data Science** de la Universidad Nacional de Colombia y a **MindLab**, por la metodología y la plantilla sobre la que se organizó el repositorio.
- El proyecto se desarrolló de forma individual y no tuvo patrocinadores ni financiación.
