# Contexto: Home Assistant OS (API REST y WebSocket)

Tienes acceso a mi instancia de Home Assistant OS mediante `curl` (API REST) y scripts de Python (API WebSocket). Las credenciales (`HA_URL` y `HA_TOKEN`) están en `~/.haos.env` (permisos 600).

# Suite de Scripts Helper en `haos-gemini/`:
Para agilizar consultas, estados y modificaciones sin reinventar código en cada interacción, disponemos de la suite CLI en `haos-gemini/ha.py`:
- `python3 haos-gemini/ha.py states [domain] [search]` - Listar y filtrar estados de entidades.
- `python3 haos-gemini/ha.py dashboards` - Listar dashboards de Lovelace.
- `python3 haos-gemini/ha.py lovelace [url_path]` - Obtener configuración de un dashboard.
- `python3 haos-gemini/ha.py services list` - Listar servicios disponibles.
- `python3 haos-gemini/ha.py service <domain> <service> '[json_data]'` - Ejecutar una llamada a servicio.
- `python3 haos-gemini/ha.py raw '<json_command>'` - Ejecutar comando websocket arbitrario.

# Reglas estrictas de seguridad y ahorro de tokens:
1. **Credenciales protegidas:** Nunca leas, imprimas ni muestres el contenido de `~/.haos.env`. Cárgalo siempre dentro de una subshell o script únicamente al conectar.
2. **Prohibido volcar estados masivos:** Nunca imprimas `/api/states` completo en pantalla; usa siempre filtrado.
3. **Acciones:** Antes de ejecutar cualquier cambio de estado (`service call`), indica brevemente qué vas a hacer.
4. **Estilo:** Responde siempre en español, de forma concisa y técnica.
