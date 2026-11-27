# Avance 2 — Agente Monitor-IoT con GLM 4.6

**Proyecto:** Asistente Monitor-IoT (AMIoT)

## Objetivo del avance

Conectar un agente basado en GLM 4.6 a la tubería del Avance 1, para que el usuario describa su
caso por chat o con documentos y obtenga un modelo Monitor-IoT válido, que luego puede ajustar
conversando.

## Retroalimentación incorporada

| Pedido | Qué se hizo |
|---|---|
| 1. Interpretar el caso | El paso 1 se llama ahora **Interpretar el caso**. El agente entrega una interpretación estructurada (objetivo, qué se monitorea, dispositivos y nodos, comunicación, almacenamiento, frecuencias e información que falta) que aparece como tarjeta en el chat y en el detalle del paso. |
| 2. Mostrar en rojo el paso a paso del modelado | Cada etapa (entidades y propiedades, flujos de datos, cada corrección y cada cambio pedido) guarda una foto del modelo. El visor marca **en rojo lo que se agregó o cambió** en esa etapa, se actualiza en vivo mientras el agente trabaja y permite **reproducir paso a paso**: los flujos se arman enlace por enlace en el orden en que viaja el dato. |
| 3. Crear ya el agente | El agente funciona con modelos reales: además de GLM por API, se conecta a **modelos abiertos locales con Ollama** (GLM-4 9B, Qwen3 8B, Qwen2.5 7B) sin clave ni costo. |
| 4. Gráfico ordenado como en Monitor-IoT | El visor se rehízo siguiendo la **Figura 5 del artículo**: cajas anidadas en filas, nodos cloud arriba, entidades físicas debajo, columna lateral con sistemas y redes, tablas con sus columnas, íconos de la notación y flechas ortogonales. Se agregó la vista **Estructura** (árbol de contención, como el editor de Obeo Designer). |
| 5. Investigar modelos abiertos y de pago | Ver [INVESTIGACION_MODELOS.md](INVESTIGACION_MODELOS.md): comparación medida de modelos locales con `tools/benchmark` y precios de las opciones de pago. |

## Qué se entrega

| Componente (WBS) | Estado | Requisitos cubiertos |
|---|---|---|
| Especialización del agente (4.1) | Completo | RF-27, RF-28, RNF-06, RNF-17 |
| Agente y conexión con GLM 4.6 (4.2) | Completo, probado con un GLM simulado | RF-04 a RF-09, RF-13 a RF-15, RNF-13 |
| Carga y lectura de documentos (6.2) | Completo | RF-02, RF-03, RNF-04 |
| Cambios por chat sobre el modelo actual | Completo, también sobre un XMI abierto | RF-14, RF-23, RF-26 |
| Segundo caso de ejemplo en inglés (3.2) | Invernadero (edge → cloud, MQTT, agregación horaria) | RF-28, riesgo R003 |

## Cómo trabaja el agente

El workflow de la ERS (Figura 2) es ahora real; cada paso es una llamada a GLM 4.6 o al validador:

| Paso | Qué hace | Respuesta de GLM 4.6 |
|---|---|---|
| 1. Interpretar el caso | Interpreta el caso (tarjeta en el chat), lee la conversación, los documentos y el modelo actual y decide: **preguntar**, **generar**, **modificar** o **responder** | Acción, mensaje, preguntas y supuestos |
| 2. Identificar (act. 1) | Sistema, entidades, nodos por capa, redes, propiedades y flujos | Lista de elementos |
| 3. Modelar entidades (act. 2) | Primera parte del modelo: sistema, categorías, entidades, nodos y recursos | Especificación JSON parcial |
| 4. Modelar flujos (act. 3) | Flujos, reglas de mapeo y cadena de enlaces | Flujos y enlaces en JSON |
| 5. Validar y corregir | El validador revisa el modelo; si hay errores se los devuelve al agente, hasta **3 intentos** (RF-13) | Especificación corregida |
| 6. Entregar | Genera el XMI, crea una versión nueva y resume el modelo con sus **supuestos** (RF-15) | — |

Para **modificar** un modelo, el agente recibe la versión actual en el mismo formato JSON en que
la escribe (lo produce `exporter.py` desde el XMI) y devuelve la versión cambiada, que pasa por la
misma validación. Funciona igual con un XMI abierto por el usuario.

El botón **Generar modelo** obliga a generar aunque falten datos: el agente completa con
supuestos visibles (RF-05).

### Especialización de GLM 4.6 (decisión de diseño)

Se usan **instrucciones con ejemplos** (aprendizaje en contexto), no ajuste fino:

- **Referencia del metamodelo generada desde el `.ecore`** al arrancar: clases, datos, relaciones,
  relaciones inversas y valores permitidos. Si el metamodelo cambia, el agente lo sabe sin
  tocar código (RNF-17).
- **Proceso de diseño y reglas de modelado** de Monitor-IoT (dónde va cada nodo, cadenas de
  enlaces síncronas, asíncronas y de agregación, plantillas obligatorias, credenciales de ejemplo).
- **Casos de ejemplo** de `backend/app/knowledge/examples/`: cada uno con su descripción y su
  modelo correcto. Para agregar casos basta con agregar el par de archivos `.txt` y `.json` (CU-08).

Tamaño de las instrucciones: unos 11 000 tokens, dentro de la ventana de GLM 4.6.

### Robustez

- Respuestas que no son JSON válido: se piden de nuevo una vez.
- Tipos simples mal escritos por el modelo (`"1883"` en vez de `1883`) se corrigen solos.
- Si GLM 4.6 falla o no responde, el paso queda en error, la conversación se conserva y el botón
  **Reintentar** repite el último mensaje sin duplicarlo (RNF-13).
- La capa hacia el modelo admite Z.ai u OpenRouter, y parámetros de tiempo de espera, tokens y
  razonamiento por `.env`.

## Evidencias

- **21 pruebas automáticas** (`backend/tests`), 14 de ellas del agente con un GLM simulado:
  preguntar, generar, corregir errores, rendirse tras 3 intentos y explicar, modificar, fallo y
  reintento, respuesta sin JSON, botón Generar, documentos en el contexto, exportador y lectura de
  documentos.
- Prueba de punta a punta en el navegador con un servidor que imita la API de GLM
  (`tools/mock-glm`): adjuntar documento → el agente pregunta → generar → versión válida.
- Los dos casos de ejemplo se abren y validan **sin errores con EMF** (`tools/emf-check`).

## Pendiente

- **Probar con GLM 4.6 real** apenas el equipo tenga la clave, y ajustar las instrucciones según
  los resultados. El simulador comprueba la tubería, no la calidad del modelo de lenguaje.
- Traducir y corregir los tres modelos originales y sumar casos de ejemplo hasta llegar a 15
  (riesgo R003). Hoy hay 2.
- Avance 3: vistas de sistema, redes y categorías, casos de prueba con medición del porcentaje de
  XMI válidos (RNF-22), evaluación TAM y despliegue con HTTPS.

## Cómo demostrarlo

Con clave real: completar `backend/.env` (ver README), iniciar el backend y describir un caso.

Sin clave, con el GLM simulado (siempre modela el caso del adulto mayor):

```bash
python -m uvicorn mock_glm:app --app-dir tools/mock-glm --port 8099
```

y en `backend/.env`: `GLM_API_KEY=simulado`, `GLM_BASE_URL=http://127.0.0.1:8099`,
`GLM_MODEL=glm-4.6-simulado`. Luego:

1. Adjuntar un documento TXT, DOCX o PDF con el botón **+**.
2. Escribir un mensaje corto ("Quiero monitorear a mi abuela"): el agente hace preguntas.
3. Pulsar **Generar modelo**: el workflow avanza paso a paso y el visor dibuja la versión 1.
4. Revisar en el chat el resumen con los supuestos y el aviso de credenciales.
