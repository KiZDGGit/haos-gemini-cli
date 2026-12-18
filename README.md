# HAOS Gemini CLI (`haos-gemini-cli`)

Espacio de trabajo independiente (`haos-gemini/`) para gestionar Home Assistant OS mediante la herramienta unificada `./haos`.

## Comandos Principales

```sh
./haos status
./haos states --match automation.
./haos states sensor.temperatura --fields entity_id,state
./haos states --domain sensor --search temperatura
./haos services list
./haos dashboards
./haos lovelace dashboard-termo
./haos raw '{"type":"get_config"}'
./haos logs
./haos check
./haos backup
./haos show backups/FECHA/states.private.json
```

## Características
- Credenciales protegidas en `.private/access.json` (permisos 600).
- Salida JSON compacta optimizada para ahorrar tokens, con almacenamiento local privado de evidencias en `backups/` y `plans/`.
- Independiente de otros proyectos.
