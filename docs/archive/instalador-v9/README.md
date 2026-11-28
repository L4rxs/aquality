# Instalador y utilidades de la versión 9 (histórico)

Scripts del instalador "de un clic" de la versión 9 (BlueMetrics): instalación con
servicio `systemd`, actualización desde GHCR, desinstalación, semilla, diagnóstico
(`doctor.sh`), humo antiguo, validador de `.env` y simulacro de incidente, más el
flujo de publicación (`release.yml`) que los empaquetaba.

Se archivaron en F10a porque apuntan a contenedores (`bm_postgres`, `bm_app`,
`bm_celery_sim`), usuarios (`bluemetrics_user`) y rutas que ya no existen desde F1, y el
flujo de publicación descargaba un `install.sh` de la raíz que tampoco existía. No
funcionan con el despliegue actual.

El camino vigente es `docker-compose.prod.yml` con su servicio `init`, los scripts de
`scripts/` (respaldo, restauración, simulacro, humo) y `docs/operacion/`. El paquete de
instalación en servidores del operador se construye en F20 (plan maestro).
