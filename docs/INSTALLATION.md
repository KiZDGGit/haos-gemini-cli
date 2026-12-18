# Guía de Instalación y Despliegue de la Suite HAOS (Gemini)

Esta guía describe los pasos necesarios para instalar, configurar y desplegar la suite CLI `haos-gemini` en cualquier entorno local compatible con macOS / Linux.

---

## 1. Prerrequisitos
- Sistema operativo: macOS o Linux.
- Intérprete: **Python 3.8+**.
- Herramientas de red del sistema: `/usr/bin/curl` y `/usr/bin/nc` (netcat).
- Instancia activa de Home Assistant OS con una URL accesible y un Token de Larga Duración (*Long-Lived Access Token*).

---

## 2. Estructura del Espacio de Trabajo
El workspace se organiza de la siguiente manera:
```text
haos-gemini/
├── haos                   # Script wrapper ejecutable en shell
├── scripts/
│   └── haos.py            # Motor principal de la CLI en Python
├── .private/
│   └── access.json        # Credenciales cifradas (excluidas en .gitignore)
├── backups/               # Evidencias y respaldos locales automáticos
├── plans/                 # Planes de diff y candidatos de configuración
└── docs/                  # Documentación técnica y manuales
```

---

## 3. Pasos de Instalación y Configuración

### Paso 1: Clonar o Situarse en el Workspace
Sitúate en el directorio de trabajo asignado:
```bash
cd /ruta/al/workspace/haos-gemini
```

### Paso 2: Asegurar Permisos del Wrapper
Comprueba que el wrapper principal tenga permisos de ejecución:
```bash
chmod +x haos
```

### Paso 3: Configurar Credenciales Privadas
Crea la carpeta privada y el archivo de credenciales `access.json` a partir de tu archivo de entorno o variables de Home Assistant:
```bash
mkdir -p .private
chmod 0700 .private
```

Crea el archivo `.private/access.json` con la siguiente estructura (reemplazando con tu URL y token reales):
```json
{
  "url": "http://TU_IP_DE_HOME_ASSISTANT:8123",
  "token": "TU_LONG_LIVED_ACCESS_TOKEN_AQUI"
}
```

Aplica permisos estrictos de lectura/escritura exclusiva para el usuario (`0600`):
```bash
chmod 600 .private/access.json
```

---

## 4. Verificación de la Instalación
Ejecuta el comando de estado para comprobar que la comunicación REST y WebSocket con Home Assistant responde correctamente:
```bash
./haos status
```

Si la salida devuelve el estado del sistema con éxito (ej. `{"version":"2026.12.2","state":"RUNNING",...}`), la instalación y el enlace con HAOS se han completado correctamente.
