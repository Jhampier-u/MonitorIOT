# Resultados de la comparación de modelos

Generado por `tools/benchmark/benchmark.py`. Cada fila es una ejecución completa del agente.

| Modelo | Caso | XMI válido | Errores antes de corregir | Correcciones | Flujos (esperados) | Dispositivos (esperados) | Llamadas | Tiempo |
|---|---|---|---|---|---|---|---|---|
| ollama:glm4:9b | bodega_vacunas | ❌ no se pudo construir | 10 | 3 | 0 (2) | 0 (3) | 7 | 5.0 min |
| ollama:glm4:9b | parqueadero | ❌ no se pudo construir | 10 | 3 | 0 (2) | 0 (3) | 7 | 4.1 min |
| ollama:glm4:9b | aula | ❌ no se pudo construir | 10 | 3 | 0 (1) | 0 (2) | 7 | 3.1 min |
| ollama:qwen3:8b | bodega_vacunas | ❌ no se pudo construir | 10 | 3 | 0 (2) | 0 (3) | 7 | 50.2 min |
| ollama:qwen3:8b | parqueadero | ❌ no se pudo construir | 10 | 3 | 0 (2) | 0 (3) | 7 | 42.8 min |

## Resumen por modelo

| Modelo | XMI válidos | Tiempo promedio | Correcciones promedio |
|---|---|---|---|
| ollama:glm4:9b | 0/3 (0 %) | 4.0 min | 3.0 |
| ollama:qwen3:8b | 0/2 (0 %) | 46.5 min | 3.0 |
