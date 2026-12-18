# Manual de la Suite CLI para Home Assistant OS (HAOS)

Este documento detalla la arquitectura, diseño y uso de la suite de herramientas CLI ubicada en el directorio de trabajo del workspace (`haos-gemini/`).

## 1. Filosofía y Objetivos
- **Independencia**: Funciona con Python 3 estándar y herramientas del sistema (`curl`, `nc`), sin dependencias pesadas de ESPHome u otros proyectos.
- **Ahorro Estricto de Tokens**: Las respuestas voluminosas se truncan, paginan y resumen en formato JSON compacto, mientras que los datos completos de evidencia se guardan localmente en directorios privados (`backups/`, `plans/`).
- **Seguridad de Credenciales**: Las credenciales de acceso (`HA_URL` y `HA_TOKEN`) se almacenan de forma privada en `.private/access.json` con permisos estrictos (`0600`), evitando su exposición en el historial o en llamadas a la API de los LLMs.

---

## 2. Catálogo de Comandos de `./haos`

| Comando | Descripción | Ejemplo de Uso |
| :--- | :--- | :--- |
| `status` | Resumen rápido de salud del sistema, versión y add-ons. | `./haos status` |
| `states` | Consulta y filtrado de estados de entidades. | `./haos states --domain sensor --search temperatura` |
| `services` | Listado y filtrado de servicios disponibles en HA. | `./haos services list --domain light` |
| `dashboards` | Listado de paneles de Lovelace registrados. | `./haos dashboards` |
| `lovelace` | Obtención de la configuración de un dashboard. | `./haos lovelace dashboard-termo` |
| `service` | Ejecución de un servicio de HA (puede activar dispositivos). | `./haos service light turn_on '{"entity_id":"light.salon"}'` |
| `raw` | Ejecución de comandos WebSocket nativos de HA en crudo. | `./haos raw '{"type":"get_config"}'` |
| `logs` | Consulta de los registros del sistema de HA. | `./haos logs` |
| `check` | Validación de la sintaxis de configuración sin recargar. | `./haos check` |
| `read` | Lectura segura de un archivo de configuración remoto. | `./haos read /homeassistant/configuration.yaml` |
| `backup` | Generación de snapshot local de ficheros clave y salud. | `./haos backup` |
| `plan` | Preparación local de un candidato de cambio con diff. | `./haos plan /homeassistant/configuration.yaml candidato.yaml` |
| `verify-plan`| Verificación de integridad desde la preparación del plan. | `./haos verify-plan plans/20261218T...` |
| `show` | Inspección local de resultados guardados sin consultar HA. | `./haos show backups/.../states.private.json` |

---

## 3. Control de Salida y Presupuesto de Tokens
Todas las consultas admiten parámetros estándar para optimizar tokens:
- `--output [compact|file|full]` (Por defecto `compact`).
- `--fields <campos>` (Ej: `--fields entity_id,state`).
- `--select <ruta.json>` (Selección de subrutas).
- `--limit <n>` (Número máximo de filas, por defecto 10).
- `--offset <n>` (Paginación).
- `--max-chars <n>` (Presupuesto de caracteres, por defecto 1800).
