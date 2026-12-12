# Video de demostración de Aquality

> F24b. El video **se graba en el PC del usuario**, con el mapa base real de CARTO y la red de
> demostración. En el entorno de desarrollo en la nube el mapa base está bloqueado, por eso
> aquí solo se dejó el guion y el script, sin grabar.

## Qué muestra (≈ 2 min, 1920×1080, tema oscuro)

| # | Escena | Rótulo sobreimpreso | Duración |
|---|---|---|---|
| 1 | Entrada | Aquality · gemelo digital hidráulico para acueductos en Colombia | 5 s |
| 2 | Centro de operaciones | Lo que necesita atención, con su nivel de confianza | 6 s |
| 3 | Lanzador (Ctrl+K, flechas, Esc) | Todos los módulos a un Ctrl+K, agrupados por tarea | 6 s |
| 4 | Mapa | Presión de cada nodo frente a la Res. 0330 y alarmas (■) | 9 s |
| 5 | Telemetría | Cada sensor con su banda; sin lecturas dice «Sin datos de sensores» | 8 s |
| 6 | Cierres | Válvulas reales de aislamiento y zona afectada | 8 s |
| 7 | Auditoría | Cinco escenarios contra el texto literal del RAS | 8 s |
| 8 | Balance y Reportes | IANC; reportes PDF firmados con SHA-256 | 14 s |
| 9 | Firma (si la cuenta la tiene) | Matrícula COPNIA validada y QR de verificación | 8 s |
| 10 | Cierre | El modelo solo cambia con una persona; sin datos, se dice «Sin datos» | 5 s |

Reglas de la [guía de marca](../GUIA_DE_MARCA.md): datos de la red de demostración o de
prueba (rotulados), ningún logo de terceros, ninguna promesa que el producto no cumpla, y
la telemetría de prueba **solo** en una base local de demostración, nunca en producción.

## Cómo grabarlo en el PC

1. Levante la plataforma local (`docker compose up -d`, ver el README raíz) con la red de
   demostración importada y una simulación reciente.
2. Opcional, para que Telemetría muestre tarjetas: en la base **local de demostración**,
   `python -m scripts.sembrar_telemetria_prueba --red <id de la red>` (filas de prueba con
   `muestras = -1`; se borran con `--limpiar`).
3. Cree o use una **cuenta de demostración** (no personal) con rol `admin` o `ingeniero`.
4. En `frontend/aquality-web`, con las credenciales **solo** en variables de entorno:

   ```powershell
   # PowerShell
   $env:VIDEO_USUARIO = "demo_video"
   $env:VIDEO_CLAVE   = Read-Host "Clave" -AsSecureString | ConvertFrom-SecureString -AsPlainText
   npx playwright install chromium   # una vez
   npx playwright test --config playwright.video.config.ts
   ```

   ```bash
   # bash
   export VIDEO_USUARIO=demo_video
   read -rs VIDEO_CLAVE && export VIDEO_CLAVE
   npx playwright test --config playwright.video.config.ts
   ```

5. El video queda en `frontend/aquality-web/videos/salida/**/video.webm` (carpeta ignorada
   por git). Para MP4: `ffmpeg -i video.webm -c:v libx264 -crf 18 -pix_fmt yuv420p aquality-demo.mp4`.

Variables opcionales:

| Variable | Por defecto | Uso |
|---|---|---|
| `VIDEO_BASE_URL` | `http://localhost:3002` | Contra un despliegue (p. ej. `https://localhost` detrás de Caddy). |
| `VIDEO_API_URL` | `VIDEO_BASE_URL` o `http://localhost:8000` | API para elegir la red. |
| `VIDEO_RED` | `cerete` | Código de la red a mostrar. |
| `VIDEO_ROTULOS` | `1` | `0` graba sin rótulos (para subtitular aparte). |
| `VIDEO_VISIBLE` | `0` | `1` abre el navegador a la vista mientras graba. |
| `VIDEO_LENTITUD_MS` | `60` | Pausa entre acciones (ritmo del video). |

Antes de publicarlo, revíselo completo: si alguna pantalla muestra "Sin datos" o un error
de la base local, corrija la base y vuelva a grabar; no se edita el video para ocultarlo.
