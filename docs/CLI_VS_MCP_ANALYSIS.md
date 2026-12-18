# Análisis Comparativo: Suite CLI Custom vs Modelo MCP (Model Context Protocol) en HAOS

Este documento analiza las ventajas, inconvenientes y diferencias técnicas entre utilizar nuestra **Suite CLI Custom (`./haos`)** frente a una arquitectura basada en **Model Context Protocol (MCP)** para la gestión y asistencia en Home Assistant OS.

---

## 1. Definición de Arquitecturas

- **Suite CLI Custom (`./haos`)**:
  - Una herramienta de línea de comandos en Python estándar que interactúa con la REST API y WebSocket API de Home Assistant mediante `curl` y `nc`.
  - El control de tokens, filtrado, paginación y almacenamiento de evidencias se realiza en el cliente local de forma determinista antes de alimentar al LLM.

- **Model Context Protocol (MCP)**:
  - Un protocolo abierto estándar (creado por Anthropic) que permite a los LLMs conectarse a fuentes de datos y herramientas mediante un servidor MCP dedicado que expone "Tools" y "Resources" estructurados de forma nativa en el protocolo de chat.

---

## 2. Tabla Comparativa

| Criterio | Suite CLI Custom (`./haos`) | Servidor MCP para HAOS |
| :--- | :--- | :--- |
| **Control de Tokens** | **Excelente (nativo)**: Truncado estricto, paginación y presupuestos de caracteres programados a medida. | **Dependiente del Servidor MCP**: Requiere que el servidor implemente filtrado fino, de lo contrario puede saturar la ventana de contexto. |
| **Persistencia y Evidencias** | **Robusta**: Guarda automáticamente cada respuesta en archivos locales privados (`backups/`, `plans/`) para consulta posterior con `show`. | **Volátil por defecto**: Las llamadas devuelven respuestas al contexto de la sesión, requiriendo lógica adicional para persistir evidencias en disco. |
| **Seguridad y Credenciales** | **Aislada localmente**: Tokens en `.private/access.json` (0600), ejecutados exclusivamente mediante subprocesos locales sin intermediarios de red. | **Gestión de Daemon/Servidor**: Requiere un proceso daemon en ejecución permanente con acceso a credenciales en memoria. |
| **Facilidad de Auditoría** | **Alta**: Cada comando ejecutado deja un rastro exacto en archivos JSON locales y en el historial de la terminal. | **Abstracción del Protocolo**: Las llamadas ocurren mediante JSON-RPC a través de transporte MCP (stdio o SSE), dificultando la inspección directa. |
| **Dependencias y Mantenimiento** | **Mínimas**: Python estándar + `curl` / `nc` de macOS. Cero librerías externas complejas. | **Medias/Altas**: Dependencia de librerías de cliente/servidor MCP, gestión de eventos asíncronos y ciclo de vida de daemons. |
| **Flexibilidad para el LLM** | **Determinista**: El agente ejecuta comandos CLI estructurados. | **Nativa en Protocolo**: El LLM descubre herramientas dinámicamente mediante esquemas JSON expuestos por el servidor MCP. |

---

## 3. Conclusión y Recomendación

Para entornos técnicos donde el **ahorro estricto de tokens**, la **auditoría local forense** de cada comando y la **simplicidad sin daemons en segundo plano** son prioritarios (como el flujo de trabajo en Gemini CLI), la **Suite CLI Custom (`./haos`)** ofrece un control superior y más transparente que un servidor MCP genérico.

Por otro lado, MCP brilla en ecosistemas multi-agente altamente estandarizados donde múltiples clientes necesitan descubrir capacidades de forma interactiva. Para nuestra gestión de HAOS, la CLI custom combina lo mejor de la automatización segura y la eficiencia de tokens.
