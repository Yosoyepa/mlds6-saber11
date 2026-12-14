# Guion del video de presentación

**Proyecto:** Alerta temprana de bajo desempeño en la prueba Saber 11
**Duración:** menos de 5 minutos · nueve escenas

Cada escena indica lo que se ve en pantalla y el texto que se dice. Las cifras salen del [informe de salida](../exit_report.md) y de los reportes de cada fase.

| Escena | Tema | Inicio aproximado |
| --- | --- | --- |
| 1 | Título | 0:00 |
| 2 | El problema | 0:12 |
| 3 | Datos y metodología | 0:45 |
| 4 | Lo que mostraron los datos | 1:20 |
| 5 | El modelo | 1:45 |
| 6 | El despliegue | 2:25 |
| 7 | La evaluación final | 3:00 |
| 8 | Interpretación y limitaciones | 3:35 |
| 9 | Mejoras y cierre | 4:20 |

## 1. Título

**En pantalla:** nombre del proyecto, autor, programa y universidad.

> Alerta temprana de bajo desempeño en la prueba Saber 11. Proyecto aplicado del módulo seis del programa Machine Learning and Data Science, de la Universidad Nacional de Colombia.

## 2. El problema

**En pantalla:** medio millón de estudiantes; uno de cada cuatro en el cuartil inferior; la regla actual por estrato.

> Cada año, más de medio millón de estudiantes presentan el examen Saber 11. Uno de cada cuatro queda en el cuartil inferior, y ese resultado pesa en su acceso a la educación superior.
>
> Las secretarías de educación y los colegios tienen cupos limitados de refuerzo académico, y hoy los reparten con reglas simples, como el estrato de la vivienda.
>
> La pregunta del proyecto es esta: con los datos que ya se conocen al momento de la inscripción, meses antes del examen, ¿se puede identificar mejor a quién ofrecerle apoyo primero?

## 3. Datos y metodología

**En pantalla:** fuente de datos, tamaño de la muestra, las cinco fases y la definición del objetivo.

> Los datos son abiertos: los publica el ICFES en el portal datos punto gov punto co. Se trabajó con el periodo 2022, con una muestra reproducible de cincuenta y tres mil estudiantes.
>
> El proyecto siguió la metodología CRISP-DM, organizada con la plantilla del curso, en cinco fases: entendimiento del negocio, análisis de datos, modelamiento, despliegue y evaluación.
>
> El objetivo a predecir es el bajo desempeño: un puntaje global inferior a 210 puntos, que es el percentil 25 nacional. Y solo se usan variables conocidas antes del examen: del estudiante, de su hogar y de su colegio.

## 4. Lo que mostraron los datos

**En pantalla:** tasa de bajo desempeño de quienes responden y no responden el cuestionario; variables más asociadas.

> El análisis exploratorio dejó dos decisiones importantes. Primera: no responder el cuestionario socioeconómico es, en sí mismo, una señal de riesgo. Entre quienes no responden, el bajo desempeño sube de 24 a 40 por ciento. Por eso los datos faltantes se conservaron como una categoría propia.
>
> Segunda: los datos se partieron por colegio, para evaluar el modelo en instituciones que nunca vio.

## 5. El modelo

**En pantalla:** comparación de la regla por estrato, la línea base y el modelo final en la partición de prueba.

> Se empezó con una línea base, una regresión logística, y se compararon cuatro familias de modelos con validación cruzada. El modelo final es un gradient boosting con 18 variables.
>
> En la partición de prueba, más de diez mil estudiantes de colegios no vistos, el modelo alcanza un área bajo la curva ROC de 0,79. Detecta al 69 por ciento de los estudiantes en riesgo, y el 46 por ciento de los que marca efectivamente tiene bajo desempeño.
>
> La regla por estrato, marcando a una cantidad parecida de estudiantes, solo detecta al 39 por ciento. El modelo casi duplica esa cobertura.

## 6. El despliegue

**En pantalla:** arquitectura del servicio, documentación interactiva de la instancia pública y resultados de la prueba de carga.

> El modelo está en servicio. Es una API construida con FastAPI, empaquetada en una imagen de Docker que se construye y se prueba sola en cada cambio, y publicada en Render.
>
> Una secretaría envía un archivo con sus estudiantes y recibe, para cada uno, una probabilidad y una alerta. El servicio responde en menos de dos décimas de segundo. Y al agrupar las solicitudes simultáneas, su capacidad pasó de 12 a 210 solicitudes por segundo.

## 7. La evaluación final

**En pantalla:** figura de las métricas en las cinco muestras, con sus intervalos de confianza.

> En la última fase, la pregunta fue si ese resultado había sido suerte. Se descargaron estudiantes que nunca se habían usado y se volvió a medir, sin tocar el modelo.
>
> Con veintiún mil estudiantes nuevos, en colegios no vistos, el resultado se repite: la misma capacidad de discriminación y una cobertura de casi 70 por ciento. Y con los estudiantes de 2019, tres años antes, el modelo no se degrada y sus probabilidades siguen calibradas.
>
> De los siete criterios de éxito fijados al inicio, el modelo cumple cinco.

## 8. Interpretación y limitaciones

**En pantalla:** figura de detección por franja de puntaje; brecha entre zona rural y urbana.

> ¿Dónde se equivoca? Sobre todo cerca del corte. El modelo marca al 85 por ciento de quienes sacan menos de 170 puntos, pero solo al 60 por ciento de quienes quedan justo debajo de 210.
>
> Las limitaciones son claras. El modelo deja pasar a tres de cada diez estudiantes en riesgo, y por eso no alcanza la meta de cobertura. Detecta al 86 por ciento de los estudiantes rurales en riesgo, pero solo al 64 por ciento de los urbanos. No conoce el historial académico del estudiante. Y no se ha probado con un año posterior a 2022, ni con una secretaría real.
>
> Por eso sirve para priorizar apoyo, no para tomar decisiones sobre un estudiante en particular.

## 9. Mejoras y cierre

**En pantalla:** las tres mejoras, la dirección del repositorio y la del servicio.

> Las mejoras con más retorno son tres: agregar el desempeño histórico de cada colegio, volver a evaluar con cada periodo nuevo que publique el ICFES, y hacer un piloto con una secretaría de educación.
>
> Todo el proyecto es reproducible: el código, los datos, el modelo y la documentación de cada fase están en el repositorio. Gracias.
