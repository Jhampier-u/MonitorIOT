# Asistente Monitor-IoT

Aplicación web con un agente inteligente (GLM 4.6) que genera modelos de arquitecturas de
monitoreo IoT en formato XMI, conformes al metamodelo **Monitor-IoT**. El usuario describe su
caso por chat y obtiene un modelo validado, dibujado en pantalla y listo para abrir en Obeo
Designer.

El metamodelo y su notación gráfica son de L. Erazo-Garzón, P. Cedillo, G. Rossi y J. Moyano,
*"A Domain-Specific Language for Modeling IoT System Architectures That Support Monitoring"*,
IEEE Access, vol. 10, pp. 61639-61665, 2022. DOI: 10.1109/ACCESS.2022.3181166.

**Equipo:** Juan Pedro Pesántez, Joaquín Méndez, Jordan Quizhpi y Anaela Romero.

---

## Estado del proyecto

El proyecto se entrega en tres avances.

| Avance | Contenido | Estado |
|---|---|---|
| **1. Base técnica** | Lector del metamodelo, generador y validador XMI, interfaz web (chat, workflow y visor), caso de ejemplo del artículo | ✅ Entregado |
| **2. Agente GLM 4.6** | El agente genera el modelo desde el caso del usuario, documentos PDF/DOCX/TXT, aclaraciones, supuestos, corrección automática y ajustes por chat | ✅ Entregado (probado con GLM simulado) |
| **3. Pulido y despliegue** | Vistas de sistema, redes y categorías, casos de prueba, evaluación TAM, publicación con HTTPS | ⏳ Pendiente |

Detalle de cada avance: [Avance 1](docs/AVANCE_1.md) · [Avance 2](docs/AVANCE_2.md) ·
Presentación del Avance 1: [docs/presentacion/Avance1_Asistente_Monitor-IoT.pptx](docs/presentacion/Avance1_Asistente_Monitor-IoT.pptx)

---

## Especificaciones técnicas

| Parte | Tecnología |
|---|---|
| Backend | Python 3.11 o superior, FastAPI, Uvicorn, pypdf y python-docx (lectura de documentos) |
| Frontend | Node.js 18 o superior, React 18, Vite 5, TypeScript; diagrama SVG propio con la distribución de la Figura 5 del artículo |
| Modelo de lenguaje | GLM por API compatible con OpenAI (Z.ai u OpenRouter) o modelos abiertos locales con Ollama |
| Especialización del agente | Instrucciones con ejemplos: referencia del metamodelo generada desde el `.ecore` + casos de ejemplo |
| Metamodelo | `tesismetamodelo.ecore` (espacio de nombres `http://www.uazuay.edu.ec/MonitorIoT`) |
| Formato de salida | XMI 2.0, extensiones `.MonitorIoT` o `.xmi` |
| Verificación opcional con EMF | Java 11 o superior y los jars de EMF de Obeo Designer |
| Navegadores | Chrome, Edge o Firefox actuales; resolución mínima 1366 × 768 |
| Sistemas operativos probados | Windows 11 (también funciona en macOS y Linux) |

### Estructura del repositorio

```
backend/                  API en Python (FastAPI)
  app/metamodel.py        Lee tesismetamodelo.ecore (base de todo lo demás)
  app/model.py            Modelo en memoria y referencias por posición
  app/builder.py          Especificación JSON del agente → modelo (relaciones opuestas e ids)
  app/xmi.py              Escritor y lector XMI compatibles con Obeo Designer
  app/validator.py        Validador independiente: metamodelo + coherencia del monitoreo
  app/sessions.py         Sesiones, versiones del modelo y pasos del workflow
  app/exporter.py         Modelo → especificación JSON (para modificar modelos por chat)
  app/documents.py        Texto de documentos PDF, DOCX y TXT
  app/agent/agent.py      Agente: workflow de 6 pasos, corrección automática y cambios por chat
  app/agent/prompts.py    Especialización: reglas de modelado, referencia del metamodelo y ejemplos
  app/agent/llm.py        Capa intermedia hacia el LLM (Z.ai, OpenRouter u Ollama local)
  app/stages.py           Etapas del modelado y qué cambió en cada una (se marca en rojo)
  app/knowledge/test_cases/  Casos de prueba para comparar modelos (distintos de los ejemplos)
  app/knowledge/          Metamodelo y casos de ejemplo en inglés
  tests/                  Pruebas automáticas
frontend/                 Interfaz web: chat, workflow y visor gráfico
tools/emf-check/          Verificación de un XMI con EMF real
tools/mock-glm/           Servidor que imita la API de GLM para probar sin clave
tools/benchmark/          Comparación de modelos de lenguaje con los casos de prueba
docs/                     Documentación y presentación de cada avance
```

---

## Cómo ejecutarlo en otra máquina

### 1. Instalar los requisitos

- **Git**: https://git-scm.com
- **Python 3.11 o superior**: https://www.python.org/downloads (en Windows, marcar
  *Add Python to PATH* durante la instalación).
- **Node.js 18 o superior** (versión LTS): https://nodejs.org

Comprobar en una terminal:

```bash
git --version
python --version
node --version
```

En macOS y Linux usar `python3` en lugar de `python` en todos los comandos.

### 2. Descargar el proyecto

```bash
git clone https://github.com/Jhampier-u/MonitorIOT.git
cd MonitorIOT
```

### 3. Instalar el backend

Se recomienda un entorno virtual para no mezclar librerías con otros proyectos.

Windows (PowerShell):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
```

macOS / Linux:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd ..
```

Si PowerShell no permite activar el entorno, ejecutar una vez
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### 4. Compilar la interfaz web

```bash
cd frontend
npm install
npm run build
cd ..
```

Esto crea `frontend/dist`, que el backend sirve automáticamente.

### 5. Iniciar la aplicación

Con el entorno virtual activado:

```bash
cd backend
python -m uvicorn app.main:app --port 8000
```

Abrir **http://localhost:8000** en el navegador.

### 6. Conectar GLM 4.6 (necesario para el agente)

Sin clave, el sistema funciona en **modo demostración**: el chat responde con instrucciones,
se puede cargar el caso de ejemplo y se pueden abrir XMI existentes. Para activar el agente:

1. Copiar `backend/.env.example` como `backend/.env`.
2. Completar la clave y el proveedor:

   | Proveedor | `GLM_API_KEY` | `GLM_BASE_URL` | `GLM_MODEL` |
   |---|---|---|---|
   | Z.ai (por defecto) | clave de https://z.ai | `https://api.z.ai/api/paas/v4` | `glm-4.6` |
   | OpenRouter | clave de https://openrouter.ai | `https://openrouter.ai/api/v1` | `z-ai/glm-4.6` |

   Opcionales: `GLM_TIMEOUT` (segundos por llamada, 300), `GLM_MAX_TOKENS` (32000) y
   `GLM_THINKING=disabled` para respuestas más rápidas en Z.ai.
3. Reiniciar el backend. El chat mostrará "Agente: glm-4.6" en lugar de "Modo demostración".

El archivo `.env` está en `.gitignore`: **nunca** debe subirse al repositorio.

#### Usar un modelo abierto local (sin clave ni costo)

Instalar Ollama (https://ollama.com), descargar un modelo y configurar `backend/.env`:

```bash
ollama pull glm4:9b
```

```
LLM_PROVIDER=ollama
OLLAMA_MODEL=glm4:9b
OLLAMA_NUM_CTX=32768
```

Necesita una GPU con al menos 8 GB. Es más lento que una API (varios minutos por caso); ver la
comparación en [docs/INVESTIGACION_MODELOS.md](docs/INVESTIGACION_MODELOS.md).

#### Probar el agente sin clave (GLM simulado)

`tools/mock-glm` imita la API de GLM con respuestas fijas: siempre modela el caso del adulto
mayor. Sirve para probar la interfaz y el workflow, no la calidad del modelo de lenguaje.

```bash
python -m uvicorn mock_glm:app --app-dir tools/mock-glm --port 8099
```

Y en `backend/.env`: `GLM_API_KEY=simulado`, `GLM_BASE_URL=http://127.0.0.1:8099`,
`GLM_MODEL=glm-4.6-simulado`. Iniciar el backend en otra terminal.

---

## Qué probar en el Avance 1

1. Pulsar **Cargar caso de ejemplo** (o escribir *ejemplo* en el chat): el workflow avanza paso
   a paso, el chat muestra un resumen y el visor dibuja la arquitectura.
2. En el visor: elegir un flujo para resaltar su camino, hacer clic en un elemento para ver sus
   datos y usar los botones de zoom.
3. Revisar las pestañas **Validación** y **XMI**.
4. Descargar el modelo como `.MonitorIoT` o `.xmi` y abrirlo en Obeo Designer.
5. Con el botón **+** abrir un XMI existente (por ejemplo, `ModeloP.MonitorIoT` del proyecto
   original) para ver cómo se informan sus errores. Al descargar un modelo inválido, el sistema
   advierte antes.

Hay XMI de ejemplo ya generados en `docs/ejemplos/`.

## Qué probar en el Avance 2 (agente)

Con `backend/.env` configurado (GLM real o simulado):

1. Adjuntar con el botón **+** uno o varios documentos PDF, DOCX o TXT con la descripción del caso;
   aparecen sobre el campo de mensaje y se pueden quitar con **×**.
2. Describir el caso en el chat. Si falta información, el agente pregunta.
3. Responder, o pulsar **Generar modelo** para que complete lo que falte con supuestos visibles.
4. Leer la tarjeta **Así interpreté su caso** (paso 1) y seguir el workflow: cada paso muestra qué
   identificó o modeló el agente (botón *Ver detalle*).
5. Mirar el visor mientras el agente trabaja: cada etapa aparece con **lo nuevo en rojo**. Al
   terminar, la barra **Etapas** permite ver cada una y **Reproducir paso a paso** arma los flujos
   enlace por enlace. La pestaña **Estructura** muestra el modelo como árbol.
6. Pedir cambios por chat, por ejemplo *"agrega un sensor de humedad al dormitorio"*: se crea una
   versión nueva; las anteriores se pueden ver y descargar desde el selector de versiones.
7. También se pueden pedir cambios sobre un XMI abierto con el botón **+**.

---

## Desarrollo

Para trabajar en la interfaz con recarga automática, dejar el backend corriendo en el puerto
8000 y en otra terminal:

```bash
cd frontend
npm run dev
```

Abrir http://localhost:5173 (las llamadas a `/api` se redirigen al backend).

### Pruebas automáticas

```bash
cd backend
python -m pytest -q
```

### Verificar un XMI con EMF (opcional)

Comprueba que un XMI se abre y valida con EMF, la librería que usa Obeo Designer. Requiere
Java 11 o superior y los jars de EMF, que vienen en la carpeta `plugins` de Obeo Designer.

Windows (separador `;`):

```powershell
$P = "C:\ruta\a\ObeoDesigner\plugins"
java -cp "$P\org.eclipse.emf.common_2.16.0.v20190625-1131.jar;$P\org.eclipse.emf.ecore_2.19.0.v20190822-1451.jar;$P\org.eclipse.emf.ecore.xmi_2.16.0.v20190528-0725.jar" tools/emf-check/EmfCheck.java backend/app/knowledge/tesismetamodelo.ecore docs/ejemplos/EmergencyCase.MonitorIoT
```

En macOS y Linux el separador del classpath es `:`. Las versiones de los jars pueden variar
según la instalación de Obeo Designer.

### Formato que entrega el agente

El agente no escribe el XMI directamente. Entrega una especificación JSON con el modelo como
árbol; cada objeto lleva su clase en `eClass`, una `key` opcional y referencias a otras keys.
El generador calcula las referencias por posición, completa las relaciones de doble sentido y
asigna los identificadores. Ver el ejemplo completo en
`backend/app/knowledge/examples/emergency_case.json` y la explicación en
`backend/app/builder.py`.

---

## Problemas frecuentes

| Problema | Solución |
|---|---|
| La página muestra "Not Found" en http://localhost:8000 | Falta compilar la interfaz: `npm run build` dentro de `frontend`, y reiniciar el backend |
| `python` no se reconoce | Reinstalar Python marcando *Add Python to PATH*, o usar `py` en Windows / `python3` en macOS y Linux |
| `ModuleNotFoundError: fastapi` | Activar el entorno virtual antes de iniciar el backend |
| El puerto 8000 está ocupado | Iniciar con `--port 8001` y abrir http://localhost:8001 |
| El chat dice "modo demostración" | Es lo esperado sin `GLM_API_KEY` en `backend/.env`; si ya la puso, reinicie el backend |
| "La clave de acceso a GLM 4.6 no es válida" | Revise `GLM_API_KEY` y que `GLM_BASE_URL` corresponda al proveedor de esa clave |
| El agente tarda varios minutos | Es normal en casos grandes (4 llamadas a GLM o más). Pruebe `GLM_THINKING=disabled` |
| "Un documento no contiene texto" | El PDF es una imagen escaneada; copie el texto en un TXT o en el chat |
