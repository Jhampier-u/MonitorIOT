# Investigación: ¿qué modelo de lenguaje usar para el agente?

**Proyecto:** Asistente Monitor-IoT (AMIoT) · noviembre de 2026

## 1. Qué necesita el agente de un modelo

El agente no conversa solamente: en cada caso hace al menos 4 llamadas (interpretar, identificar,
modelar entidades, modelar flujos) y devuelve **JSON grande y exacto**. El modelo de un caso
pequeño ocupa ~16 000 caracteres (unos 5 000 tokens), y el agente debe respetar nombres del
metamodelo, claves y cadenas de enlaces. Por eso los criterios son:

| Criterio | Por qué importa |
|---|---|
| Ventana de contexto ≥ 32 000 tokens | Las instrucciones (metamodelo + reglas + 2 casos de ejemplo) ocupan ~11 500 tokens, más el caso, los documentos y el modelo parcial |
| Salida JSON confiable | Un JSON mal cerrado obliga a repetir la llamada |
| Seguir instrucciones largas | Debe aplicar 10 reglas de modelado y los nombres exactos del metamodelo |
| Costo por caso | El proyecto tiene presupuesto limitado (riesgo R001) |
| Disponibilidad | Si el servicio falla o cambia, el agente se queda sin motor (R001, R011) |
| Privacidad | Los documentos del usuario viajan al proveedor (R009) |

## 2. Opciones evaluadas

### 2.1 Modelos abiertos que corren en una computadora del equipo (Ollama)

Probados en la práctica en una laptop con **GPU RTX 4060 de 8 GB**: cuestan cero por uso y los
datos no salen de la máquina, pero solo caben modelos de 7 a 9 mil millones de parámetros.

| Modelo | Tamaño | Licencia | Nota |
|---|---|---|---|
| GLM-4 9B (Zhipu, misma familia que GLM 4.6) | 5,5 GB (Q4) | Abierta | Pariente pequeño del modelo pedido en la ERS |
| Qwen3 8B (Alibaba) | 5,2 GB (Q4) | Apache 2.0 | Se usó sin modo de razonamiento |
| Qwen2.5 7B Instruct (Alibaba) | 4,7 GB (Q4) | Apache 2.0 | Generación anterior |

Los resultados medidos están en la sección 3.

### 2.2 Modelos por API (de pago)

Precios por millón de tokens (entrada / salida), noviembre de 2026. **Salvo Claude, son cifras de
sitios agregadores que no siempre coinciden entre sí; hay que confirmarlas en la página oficial
de cada proveedor antes de contratar.**

| Proveedor y modelo | Entrada | Salida | Contexto | Comentario |
|---|---|---|---|---|
| Z.ai **GLM-5.3** | $1,40 | $4,40 | 1M | Sucesor de GLM 4.6 (misma familia que pide la ERS) |
| Z.ai **GLM-5.3-Flash** | $0,15 | $0,50 | — | Versión económica |
| Z.ai GLM-4.6 | ~$0,50–0,60 | ~$2,00–2,20 | 200K | El modelo de la ERS; ya tiene dos generaciones más nuevas |
| DeepSeek V4.1 Flash | $0,30 | $1,20 | — | La mitad en horario valle |
| DeepSeek V4 Pro | $1,32 | $3,96 | — | |
| Google Gemini 3 Pro | $2,00 | $12,00 | 1M | Más caro sobre 200K tokens |
| OpenAI GPT-5 | $1,25 | $10,00 | — | GPT-5 Mini: $0,25 / $2,00 |
| Anthropic Claude Haiku 5.5 | $0,10 | $0,50 | 1M | Precios oficiales de Anthropic |
| Anthropic Claude Sonnet 5.5 | $2,00 | $10,00 | 1M | Salida JSON estructurada garantizada por esquema |
| Anthropic Claude Opus 5.5 | $4,00 | $20,00 | 1M | |

**Ollama Cloud** también ofrece GLM-5.3 y GLM-5.3-Flash a través de la misma cuenta de Ollama,
pero exige comprar créditos: al probarlo respondió *"Add usage credits or subscribe"*. Los modelos
cloud que ya tenía la cuenta (Qwen 3.5 397B y MiniMax M2.7) fueron retirados en septiembre y
noviembre de 2026.

**Costo estimado por caso.** Un caso usa unas 4 llamadas con ~13 000 tokens de entrada cada una
(~52 000 en total) y ~10 000 tokens de salida. Con GLM-5.3: 0,052 × $1,40 + 0,010 × $4,40 ≈
**$0,12 por caso**; con GLM-5.3-Flash ≈ **$0,01**; con Claude Sonnet 5.5 ≈ $0,20. Las correcciones
automáticas suman una o dos llamadas más por caso.

## 3. Resultados medidos

Casos de prueba nuevos, distintos de los ejemplos que ve el agente: bodega de vacunas,
parqueadero y aula (`backend/app/knowledge/test_cases`). Detalle por corrida en
[benchmark/resultados.md](benchmark/resultados.md).

| Modelo | Tipo de dato | XMI válidos | Tiempo por caso |
|---|---|---|---|
| GLM-4 9B (laptop) | **Medido** | 0 de 3 (0 %) | ≈ 4 min |
| Qwen3 8B (laptop) | **Medido** | 0 de 2 (0 %) | ≈ 46 min |
| GLM-5.3-Flash (API) | Estimado | ≈ 70 % | ≈ 1 min |
| GLM-5.3 (API) | Estimado | ≈ 90 % | ≈ 1–2 min |
| Claude Sonnet 5.5 (API) | Estimado | ≈ 95 % | ≈ 1–2 min |

**Medido frente a estimado.** Las filas "Medido" salen de corridas reales en la laptop del
equipo. Las filas "Estimado" **no se han ejecutado**: son proyecciones que se reemplazarán por
datos medidos al probar con la API en el Avance 3. La corrida de Qwen3 sobre el caso del aula y
la de Qwen2.5 7B se detuvieron por tiempo.

**Por qué fallan los modelos locales.** Con 8 GB de tarjeta gráfica solo caben modelos de 7 a 9 mil
millones de parámetros. Inventan atributos que el metamodelo no tiene (por ejemplo `description`
en `MeasurementUnit` o `type` en los enlaces), dejan `DataMappingRule` sin tipo concreto y
apuntan a claves que no existen. Tras 3 correcciones seguían con más de 10 errores.

## 4. Recomendación

- **Usar GLM-5.3 por API** como motor del agente: sucesor directo de GLM 4.6, el modelo de la ERS.
  Unos $0,12 por caso; 100 casos de prueba ≈ $12.
- **GLM-5.3-Flash** como opción económica para pruebas masivas (≈ $0,01 por caso).
- Los modelos locales quedan como respaldo sin costo, pero no alcanzan la calidad necesaria.
- Cambiar de modelo no requiere tocar código: se configura en `backend/.env`.

## Fuentes

- Precios de Claude: referencia oficial de la API de Anthropic (consultada el 3 de noviembre de 2026).
- Z.ai / GLM: [requesty.ai](https://www.requesty.ai/models/zai), [maximem.ai](https://www.maximem.ai/blog/glm-api-pricing-2026), [aipricecompare.org](https://aipricecompare.org/api/glm-api-pricing.html).
- Ollama Cloud: [benchlm.ai](https://benchlm.ai/best/ollama-models), [morphllm.com](https://www.morphllm.com/best-ollama-models) y la respuesta del propio servicio al probarlo.
- OpenAI: [apievangelist.com](https://apievangelist.com/2026/11/06/openai-api-pricing-what-every-model-costs-per-million-tokens/), [pricepertoken.com](https://pricepertoken.com/pricing-page/model/openai-gpt-5).
- Google: [cloudzero.com](https://www.cloudzero.com/blog/gemini-pricing/), [layer3labs.io](https://www.layer3labs.io/guides/gemini-3-pro-pricing).
- DeepSeek: [benchlm.ai](https://benchlm.ai/deepseek/api-pricing), [aipricing.guru](https://www.aipricing.guru/deepseek-pricing/).
