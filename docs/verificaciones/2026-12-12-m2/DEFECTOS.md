# Verificación M2 — defectos (borrador)

## D-M2-1 (ALTA) La actualización F11 → F24b falla en 0016 con datos reales
- Pasos: instalación aquality-f12 en 0012 con dos redes de nombre visible idéntico de 99 caracteres
  (ids 9 y 10, "Red de demostración — Cereté (Córdoba) — sintética, construida con información pública (SSP…",
  la 10 importada otra vez el 5-dic). `docker compose -f docker-compose.prod.yml up -d` con F24b (fdb6daf).
- Evidencia: logs/init_f24b.log. 0013, 0014 y 0015 se aplican; 0016 aborta:
  `StringDataRightTruncation: value too long for type character varying(100)` en
  `UPDATE redes SET nombre = candidato` (alembic/versions/0016_organizaciones_rls.py:281:
  `left(btrim(r.nombre), 190) || ' (' || n || ')'` da 103 caracteres, pero `redes.nombre` es varchar(100)).
- Efecto: el init sale con 1 y api, workers, frontend, martin y caddy quedan en "Created". La base queda en
  0015_renombre_red (0016 se revierte entero por transaction_per_migration). Las imágenes de F11 ya no sirven
  sobre 0015: volver atrás exige restaurar el respaldo.
- Es justo el caso que D-F11-4 quería resolver (nombre repetido tras importar de nuevo); la prueba de F13 usó nombres cortos.

### Datos para reproducirlo en una prueba (pedido por el usuario)
- Columna: `redes.nombre` es `character varying(100)` (antes `municipios.nombre`).
- Nombre de la red 10 antes del arreglo manual (99 caracteres, igual al de la red 9):
  `Red de demostración — Cereté (Córdoba) — sintética, construida con información pública (SSPD, DANE,`
  (código `red_de_demostracion_cerete_cordoba_sintetica_con_2`; guardado en logs/red10_nombre_original.txt).
- Línea: `alembic/versions/0016_organizaciones_rls.py:281`
  `candidato := left(btrim(r.nombre), 190) || ' (' || n || ')';` → 99 + 4 = 103 > 100.
- Error exacto: `psycopg.errors.StringDataRightTruncation: value too long for type character varying(100)`
  `CONTEXT:  SQL statement "UPDATE redes SET nombre = candidato WHERE id = r.id"`
  `PL/pgSQL function inline_code_block line 17 at SQL statement`
- Caso mínimo: dos redes de la misma organización con el mismo nombre de ≥ 97 caracteres en 0015 → `upgrade 0016`.
- Arreglo manual aplicado (decisión del usuario, camino A), sin tocar código:
  `BEGIN; UPDATE redes SET nombre = 'Red de demostración — Cereté v10 (importación 2)' WHERE id = 10; COMMIT;`
  Después, el init siguió de 0015 a 0018 en un solo intento (logs/init_f24b_2.log).
- Gravedad: ALTA (rompe la actualización de una instalación con datos). Corregir en el código antes de M2.

## D-M2-2 (MEDIA) El primer `up -d` tras actualizar falla: la api tarda más que su healthcheck
- Pasos: tras el init, `docker compose up -d` (sin Grafana ni Uptime Kuma) en el PC de 8 GB.
- Evidencia: logs/up_f24b_2.log → `dependency failed to start: container aquality-f12-api-1 is unhealthy`; caddy queda en
  "Created". La api arrancó uvicorn a las 01:12:29 y terminó el startup a las 01:15:49 (3 min 20 s); entre medio,
  `generated new fontManager` (Matplotlib genera su caché de fuentes en cada contenedor nuevo) con worker-sim y
  worker-auditoria al 100 % de CPU. Healthcheck: start_period 40 s + 3 × 30 s ≈ 130 s.
- Un segundo `docker compose up -d caddy` lo arregla. Sugerencia: generar la caché de Matplotlib en la imagen
  (MPLCONFIGDIR) o ampliar start_period de la api.

## D-M2-3 (MEDIA) E2E en el PC: 6 pruebas pierden la contraseña al entrar (login con doble navegación)
- Pasos: `e2e/contenedor.sh --trace off --retries 0` contra la pila de producción (E2E_BASE_URL=E2E_API_URL=https://localhost,
  E2E_MAPA_BASE_LOCAL=1), cuentas admin e ingeniera ficticia por variables de entorno.
- Resultado de la corrida completa: 29 passed, 9 failed, 3 did not run (32,6 min). logs/e2e_corrida1_limpio.log.
- 6 fallos con la misma causa: axe oscuro y claro (pantallas con sesión), anadir-red 10, capas-mapa 18d, cartografia 19a y
  modulos "Telemetría": `page.waitForURL` agota el tiempo tras pulsar "Ingresar". El contexto de error (repetición de
  modulos, test-results/m2-rep) muestra el usuario "admin" escrito, la contraseña VACÍA y el aviso
  "■ Ingresa usuario y contraseña.". Al reproducirlo a mano, `/overview` → `/login?next=%2Foverview` navega dos veces;
  los ayudantes que llenan el formulario apenas aparece `#login-usuario` (apoyo/pantallas.ts:32-41,
  capas-mapa.spec.ts:54, cartografia-mapa.spec.ts:65, anadir-red.spec.ts:62) escriben antes de la segunda navegación.
  El de aquality.spec.ts:26 espera `waitForURL(/\/login/)` y pasa. Repetida aislada, modulos falla igual (determinista aquí).
- Sugerencia: que /login no navegue dos veces, y que los ayudantes esperen la hidratación o el URL final antes de escribir.
- Otros fallos (no defectos del producto):
  - telecontrol 3: sin resultado en 60 s durante la suite; aislada pasa (1/1, 7,5 s). Carga del PC (swap 1,1 GB).
  - regresión visual telemetría oscuro/claro: las referencias esperan la telemetría de prueba sembrada; aquí no se sembró
    (el clasificador de permisos bloqueó correr el script con APP_ENV=test en la pila de producción).
  - 3 "did not run": dependientes en serie de las que fallaron.

### D-M2-3 — ¿le pasa a una persona? (pedido por el usuario) → NO; se queda en MEDIA
- Chromium normal (Playwright local, sin `fill`): se abre la URL, apenas se ve `#login-usuario` se borra el usuario
  prellenado (ver D-M2-4) y se escribe usuario y contraseña con el teclado a 60 ms por tecla; Enter.
- `/login?next=/mapa` ×5 y `/mapa` (redirige al login) ×5: 10/10 con los campos intactos (usuario 5 car., clave 32 car.)
  y entrada a `/mapa`, aunque la página navega 3 y 5 veces (logs/d-m2-3_humano_2.log).
- Solo falla con `page.fill` instantáneo en los ayudantes de la E2E (escriben en el primer render, antes de que termine la
  hidratación y las navegaciones). Defecto de las pruebas; queda MEDIA (rompe 6 E2E en un PC lento).

### D-M2-2 — nota: la caché de Matplotlib se puede generar al construir la imagen
- En la api (y en los workers, misma imagen) Matplotlib 3.11.2 escribe `fontlist-v3.11.0.json` en `/app/.cache/matplotlib`
  (HOME=/app, usuario appuser, MPLCONFIGDIR vacío) la primera vez que se importa, en la capa escribible del contenedor:
  se regenera en cada contenedor nuevo (`generated new fontManager` a las 20:15:40, 3 min después del arranque).
- Sí podría generarse en el build: en Dockerfile.prod, después de `USER appuser` (línea 83), un
  `RUN python -c "import matplotlib.font_manager"` (o fijar `ENV MPLCONFIGDIR=/app/.cache/matplotlib` y generarla ahí).
  Además, o en su lugar, ampliar `start_period` del healthcheck de la api.

## D-M2-4 (MEDIA) La pantalla de login trae el usuario "admin" ya escrito
- `frontend/aquality-web/src/app/(auth)/login/page.tsx:55`: `useState("admin")`.
- Efecto: cualquiera que abra /login ve el nombre de la cuenta de administración (pista para fuerza bruta en un despliegue
  real) y quien escribe su usuario sin borrar antes obtiene "admin<usuario>" (comprobado: "adminadmin", 10/10 sin poder entrar
  en logs/d-m2-3_humano.log). La E2E no lo nota porque `fill` reemplaza el valor.
- Sugerencia: campo vacío (o el último usuario de ese navegador, si se quiere comodidad).

### D-M2-4 — también rompe el guion del video
- `video/demo.spec.ts` escribe el usuario con `pressSequentially` sobre el campo que ya trae "admin": queda "adminadmin" y el
  login falla ("Credenciales incorrectas"; corrida 1 del punto 6, logs/video_run1.log). El video se grabó con una copia local
  no versionada que espera la hidratación (2,5 s) y vacía el campo antes de escribir.

## D-M2-5 (ALTA) Art. 61 en el escenario de empalme: tolerancia de 0 % bajo 10 mca rechaza por centímetros a usuarios que ya estaban en 10 mca
- Auditorías 54 (Z1 diseño), 56 (Z1 con refuerzo) y 58 (Z4 con refuerzo) sobre la red 9, originales con válvulas.
- Mensaje: "Usuario existente pasa de 10.00 a 9.98 mca por el proyecto (mín. 15); fuera de la tolerancia del Art. 61: el
  proyecto lleva el 0.1 % del área existente bajo 10 mca (máx. 0 %)". Z1 diseño: 7 usuarios (HID_0239, N00143, N00612,
  N01376, NV00859, NV00861, NV02578) que bajan 0,01–0,02 m; Z1 con refuerzo: 21 (hasta −0,08 m); Z4 con refuerzo: 93 (hasta −0,37 m).
- Esos usuarios ya incumplían los 15 mca antes del proyecto (10,0–10,25 mca en v10). Un cruce de 1–2 cm del umbral de 10 mca en
  una hora, que el propio estudio atribuye al ciclo de las bombas (RESUMEN.md, nota (*): "la métrica de impacto es la media
  diaria"), basta para RECHAZAR. Es la causa principal de que Z1 diseño, Z1 con refuerzo y Z4 con refuerzo no salgan viables.
- Hace falta una decisión de producto/normativa (tolerancia mínima de cambio, métrica diaria o atribución del incumplimiento
  previo a la red existente). D-F11-9 queda solo parcialmente resuelto.

## D-M2-6 (ALTA) D-F11-10 sigue abierto para dos nudos de empalme
- EMP_TQ_Z1 (empalme del proyecto al tanque elevado TQ_Z1_ELEVADO_500, auditoría 56): Art. 61 QMH 3,11 mca → incumple; su
  presión es la lámina del tanque, no un usuario.
- EMP_1_N00882 (auditoría 58): empalme de calle que la variante deja cerrado con AA_VE1_EMPALME (TCV cerrada, el supuesto lo
  dice); el nudo queda del lado de la red existente y se evalúa como nudo del proyecto: 8,93 mca → incumple.
- Por sí solos bastan para rechazar las dos variantes con refuerzo.

### D-M2-5 — evidencia (pedida por el usuario; sin cambiar código)
Método: `m2/auditorias/analisis_d_m2_5.py`, de solo lectura, corrido en el contenedor worker-auditoria. Lee los proyectos 54, 56 y 58,
arma el mismo modelo acoplado (`motor.modelo_acoplado`, con su `demanda_reemplazada`) y simula 24 h con `motor._correr`, igual
que `esc_empalme`. Reproduce exactamente los usuarios que la plataforma marcó en la hora pésima (7, 21 y 93). Además calcula la
media diaria (horas 0–23) y el mínimo del día por usuario. Área = Σ L/2 de las tuberías de cada nudo existente (185.835 m,
4.975 nudos), el mismo criterio de la plataforma. Bandas del art. 61 en la regla: 15 mca (≤ 10 %), 12 mca (≤ 5 %), 10 mca (0 %);
8 y 5 mca no son bandas de la regla, se informan por pedido. Datos completos: m2/auditorias/analisis_d_m2_5.json.

#### Z1 diseño (auditoría 54) · hora pésima 17 h
Usuarios existentes que el proyecto lleva bajo 10 mca en la hora pésima: 7. Caída máxima en toda la red existente: 1.227 m en la hora pésima, 0.855 m en la media diaria.

| Nudo | Hora pésima antes → después (baja) | Media diaria antes → después (baja) | Mínimo del día antes → después |
|---|---|---|---|
| NV02578 | 10.003 → 9.981 (+0.022) | 11.463 → 11.656 (-0.194) | 9.705 → 9.981 |
| N00143 | 10.004 → 9.984 (+0.020) | 11.877 → 12.055 (-0.177) | 9.863 → 9.984 |
| NV00859 | 10.004 → 9.984 (+0.020) | 11.877 → 12.055 (-0.177) | 9.863 → 9.984 |
| NV00861 | 10.004 → 9.984 (+0.020) | 11.877 → 12.055 (-0.177) | 9.863 → 9.984 |
| N00612 | 10.006 → 9.986 (+0.020) | 12.091 → 12.264 (-0.173) | 9.949 → 9.986 |
| HID_0239 | 10.006 → 9.986 (+0.020) | 12.091 → 12.264 (-0.173) | 9.949 → 9.986 |
| N01376 | 10.013 → 9.991 (+0.022) | 11.473 → 11.666 (-0.194) | 9.715 → 9.991 |

| % del área existente bajo | hora pésima antes → después | media diaria antes → después | llevados por el proyecto: hora / media (nudos) |
|---|---|---|---|
| <15 mca | 82.54 % → 83.71 % | 77.51 % → 77.41 % | 1.166 % (71) / 0.046 % (2) |
| <12 mca | 61.84 % → 61.90 % | 25.80 % → 24.60 % | 1.304 % (30) / 0.032 % (2) |
| <10 mca | 31.00 % → 30.73 % | 2.64 % → 1.95 % | 0.120 % (7) / 0.000 % (0) |
| <8 mca | 4.16 % → 4.02 % | 0.03 % → 0.03 % | 0.044 % (3) / 0.000 % (0) |
| <5 mca | 0.45 % → 0.45 % | 0.03 % → 0.03 % | 0.000 % (0) / 0.000 % (0) |

- Tolerancias del art. 61 en el empalme, hora pésima (como hoy): **INCUMPLE** — 15 mca 1.166 % de 10 % (71 nudos) ✓; 12 mca 1.304 % de 5 % (30 nudos) ✓; 10 mca 0.120 % de 0 % (7 nudos) ✗

- Tolerancias del art. 61 en el empalme, media diaria: **CUMPLE** — 15 mca 0.046 % de 10 % (2 nudos) ✓; 12 mca 0.032 % de 5 % (2 nudos) ✓; 10 mca 0.000 % de 0 % (0 nudos) ✓

#### Z1 con refuerzo (auditoría 56) · hora pésima 17 h
Usuarios existentes que el proyecto lleva bajo 10 mca en la hora pésima: 21. Caída máxima en toda la red existente: 1.185 m en la hora pésima, 0.837 m en la media diaria.

| Nudo | Hora pésima antes → después (baja) | Media diaria antes → después (baja) | Mínimo del día antes → después |
|---|---|---|---|
| NV02578 | 10.003 → 9.923 (+0.081) | 11.463 → 11.493 (-0.030) | 9.705 → 9.141 |
| N00143 | 10.004 → 9.931 (+0.073) | 11.877 → 11.905 (-0.028) | 9.863 → 9.214 |
| NV00859 | 10.004 → 9.931 (+0.073) | 11.877 → 11.905 (-0.028) | 9.863 → 9.214 |
| NV00861 | 10.004 → 9.931 (+0.073) | 11.877 → 11.905 (-0.028) | 9.863 → 9.214 |
| N01376 | 10.013 → 9.933 (+0.081) | 11.473 → 11.503 (-0.030) | 9.715 → 9.151 |
| N00612 | 10.006 → 9.935 (+0.071) | 12.091 → 12.118 (-0.028) | 9.949 → 9.236 |
| HID_0239 | 10.006 → 9.935 (+0.071) | 12.091 → 12.118 (-0.028) | 9.949 → 9.236 |
| NV00905 | 10.028 → 9.956 (+0.071) | 12.062 → 12.090 (-0.028) | 9.947 → 9.252 |
| N01375 | 10.043 → 9.963 (+0.081) | 11.502 → 11.533 (-0.030) | 9.745 → 9.181 |
| NV00272 | 10.043 → 9.968 (+0.075) | 11.597 → 11.626 (-0.029) | 9.811 → 9.235 |
| NV01218 | 10.049 → 9.972 (+0.077) | 11.770 → 11.800 (-0.030) | 9.853 → 9.218 |
| NV00907 | 10.048 → 9.976 (+0.071) | 12.082 → 12.110 (-0.028) | 9.967 → 9.272 |
| … 9 más | baja 0.069–0.081 | baja -0.030–-0.027 (negativo = sube) | |

| % del área existente bajo | hora pésima antes → después | media diaria antes → después | llevados por el proyecto: hora / media (nudos) |
|---|---|---|---|
| <15 mca | 82.54 % → 83.57 % | 77.51 % → 77.52 % | 1.030 % (64) / 0.046 % (2) |
| <12 mca | 61.84 % → 62.20 % | 25.80 % → 25.67 % | 1.589 % (50) / 0.000 % (0) |
| <10 mca | 31.00 % → 31.19 % | 2.64 % → 2.62 % | 0.521 % (21) / 0.000 % (0) |
| <8 mca | 4.16 % → 4.19 % | 0.03 % → 0.03 % | 0.207 % (12) / 0.000 % (0) |
| <5 mca | 0.45 % → 0.45 % | 0.03 % → 0.03 % | 0.000 % (0) / 0.000 % (0) |

- Tolerancias del art. 61 en el empalme, hora pésima (como hoy): **INCUMPLE** — 15 mca 1.030 % de 10 % (64 nudos) ✓; 12 mca 1.589 % de 5 % (50 nudos) ✓; 10 mca 0.521 % de 0 % (21 nudos) ✗

- Tolerancias del art. 61 en el empalme, media diaria: **CUMPLE** — 15 mca 0.046 % de 10 % (2 nudos) ✓; 12 mca 0.000 % de 5 % (0 nudos) ✓; 10 mca 0.000 % de 0 % (0 nudos) ✓

#### Z4 con refuerzo (auditoría 58) · hora pésima 17 h
Usuarios existentes que el proyecto lleva bajo 10 mca en la hora pésima: 93. Caída máxima en toda la red existente: 0.363 m en la hora pésima, 0.024 m en la media diaria.

| Nudo | Hora pésima antes → después (baja) | Media diaria antes → después (baja) | Mínimo del día antes → después |
|---|---|---|---|
| NV02578 | 10.003 → 9.695 (+0.309) | 11.463 → 11.531 (-0.068) | 9.705 → 9.695 |
| N01376 | 10.013 → 9.705 (+0.309) | 11.473 → 11.541 (-0.068) | 9.715 → 9.705 |
| N00143 | 10.004 → 9.725 (+0.280) | 11.877 → 11.940 (-0.063) | 9.863 → 9.717 |
| NV00859 | 10.004 → 9.725 (+0.280) | 11.877 → 11.940 (-0.063) | 9.863 → 9.717 |
| NV00861 | 10.004 → 9.725 (+0.280) | 11.877 → 11.940 (-0.063) | 9.863 → 9.717 |
| N00612 | 10.006 → 9.734 (+0.272) | 12.091 → 12.152 (-0.061) | 9.949 → 9.725 |
| HID_0239 | 10.006 → 9.734 (+0.272) | 12.091 → 12.152 (-0.061) | 9.949 → 9.725 |
| N01375 | 10.043 → 9.734 (+0.309) | 11.502 → 11.571 (-0.068) | 9.745 → 9.734 |
| NV01218 | 10.049 → 9.753 (+0.296) | 11.770 → 11.836 (-0.066) | 9.853 → 9.752 |
| NV00905 | 10.028 → 9.754 (+0.273) | 12.062 → 12.123 (-0.061) | 9.947 → 9.745 |
| NV00272 | 10.043 → 9.754 (+0.289) | 11.597 → 11.662 (-0.065) | 9.811 → 9.754 |
| N00264 | 10.056 → 9.760 (+0.296) | 11.806 → 11.872 (-0.066) | 9.871 → 9.759 |
| … 81 más | baja 0.266–0.310 | baja -0.069–-0.060 (negativo = sube) | |

| % del área existente bajo | hora pésima antes → después | media diaria antes → después | llevados por el proyecto: hora / media (nudos) |
|---|---|---|---|
| <15 mca | 82.54 % → 82.69 % | 77.51 % → 77.52 % | 0.146 % (8) / 0.046 % (2) |
| <12 mca | 61.84 % → 63.75 % | 25.80 % → 25.47 % | 1.943 % (111) / 0.000 % (0) |
| <10 mca | 31.00 % → 32.63 % | 2.64 % → 2.49 % | 1.627 % (93) / 0.000 % (0) |
| <8 mca | 4.16 % → 5.38 % | 0.03 % → 0.03 % | 1.227 % (64) / 0.000 % (0) |
| <5 mca | 0.45 % → 0.49 % | 0.03 % → 0.03 % | 0.038 % (1) / 0.000 % (0) |

- Tolerancias del art. 61 en el empalme, hora pésima (como hoy): **INCUMPLE** — 15 mca 0.146 % de 10 % (8 nudos) ✓; 12 mca 1.943 % de 5 % (111 nudos) ✓; 10 mca 1.627 % de 0 % (93 nudos) ✗

- Tolerancias del art. 61 en el empalme, media diaria: **CUMPLE** — 15 mca 0.046 % de 10 % (2 nudos) ✓; 12 mca 0.000 % de 5 % (0 nudos) ✓; 10 mca 0.000 % de 0 % (0 nudos) ✓

#### Lectura
- En la hora pésima, las bandas de 15 y 12 mca **cumplen** en las tres variantes (1,0–1,9 % del área, máximo 10 % y 5 %). Solo
  falla la de 10 mca, que admite 0 %: basta un nudo que pase de 10,003 a 9,981 mca (−2 cm) para incumplir.
- Los usuarios afectados **ya bajaban de 10 mca otras horas del día sin el proyecto** (mínimo del día antes 9,71–9,95 mca). La
  plataforma solo compara la hora de máxima demanda, en la que esos nudos estaban justo en 10,00–10,05 mca.
- En la **media diaria** su presión **sube** (+0,03 a +0,19 m): con el proyecto y la demanda de N01228 descontada, la red
  existente queda mejor en promedio. Ningún usuario cruza 10 mca en la media y las tres bandas cumplen.
- En la **media diaria** el porcentaje del área bajo 10 mca **baja** en las tres variantes (Z1 diseño 2,64 % → 1,95 %).
- En Z1 diseño el mínimo del día de los 7 usuarios **mejora** (p. ej. NV02578 9,705 → 9,981). En Z1 con refuerzo empeora
  (9,705 → 9,141, el refuerzo toma agua del tanque Z1) y en Z4 con refuerzo queda igual (9,705 → 9,695).
- **Veredicto según la medida:**
  - tolerancias en la hora pésima (como hoy): las tres RECHAZADAS;
  - impacto en la media diaria: el escenario de empalme cumple en las tres, así que **Z1 diseño sería VIABLE**
    (no le queda ningún otro incumplimiento);
  - Z1 con refuerzo y Z4 con refuerzo seguirían RECHAZADAS solo por D-M2-6 (EMP_TQ_Z1 y EMP_1_N00882 en QMH); corregido
    D-M2-6, también serían VIABLES. Es lo esperado.
- La métrica (hora pésima, media diaria, mínimo del día) y si un cruce de centímetros de un nudo que ya estaba en el umbral debe
  bastar es una decisión de producto y normativa; se propone una tolerancia mínima de cambio (p. ej. 0,1 m) o atribuir a la red
  existente el nudo que ya baja del umbral en otra hora sin el proyecto.

### D-M2-6 — por qué se evalúan EMP_TQ_Z1 y EMP_1_N00882, y regla para excluirlos
- **EMP_TQ_Z1** (Z1 con refuerzo, auditoría 56): unión del proyecto con cota 27,74 m y demanda 0. El acople la une con una tubería de
  1 m al tanque elevado TQ_Z1_ELEVADO_500. Hacia el proyecto sigue la válvula AA_VR_REFUERZO (TCV, **abierta**, consigna 0) y
  el refuerzo AA_REFUERZO_TQ_Z1 (530 m, 200 mm). Tiene camino directo a un tanque, así que `sin_servicio_por_diseno`
  (motor.py:413) no lo excluye y `esc_qmh` lo trata como un nudo de consumo del proyecto. Su "presión" (3,11 mca en QMH) es la
  lámina del tanque sobre su cota: no hay ningún usuario ahí.
- **EMP_1_N00882** (Z4 con refuerzo, auditoría 58): unión del proyecto con demanda 0, unida con 1 m a N00882 (red existente). Hacia el
  proyecto sigue AA_VE1_EMPALME (TCV, **Closed** en [STATUS]). `sin_servicio_por_diseno` solo quita los nudos **sin camino** a una
  fuente cuando se quitan los enlaces cerrados. EMP_1_N00882 sigue conectado a la red existente por N00882, así que no se
  excluye y se evalúa como nudo del proyecto. Sus 8,93 mca son la presión de N00882 en Z4: un déficit de la red existente, no del proyecto.
- **Regla propuesta:**
  - los nudos de empalme confirmados (los `nodo_proyecto` de `empalmes`) son frontera, no usuarios del proyecto;
  - en general, cualquier unión del proyecto con demanda 0 cuyo único camino a una fuente pasa por la red existente o por un
    tanque o embalse sin atravesar el proyecto;
  - se excluyen de las presiones del proyecto (QMH, estática e incendio) y se informan aparte;
  - su efecto ya se evalúa en el escenario de empalme, en el nudo existente al que se unen (N00882, el tanque).
  - Así D-F11-10 queda cubierto también cuando el elemento cerrado deja el nudo del lado de la red existente, o cuando el nudo
    cuelga de un tanque.

## D-M2-7 (MEDIA) "Analizar un cierre" en la red de 4.981 nudos volvió a pasar de 20 s (regresión frente a F11)
- Pasos: /watermain, red cerete_demo_v10, tubería P00001 (válvulas del modelo VA00001 y VA00002), en frío y luego tras recargar.
- Evidencia (pantalla / worker [CIERRE]; logs/cierres_p8.log, logs/cierre_red10_P00001.json, capturas_m2_*.json):
  | Red | Frío pantalla | Frío worker | 2.ª pantalla | 2.ª worker | F11 (red 10) |
  |---|---|---|---|---|---|
  | 9 (v10) | 45,7 s | 40,0 s (lectura_y_aislamiento 26,6 · base 7,0 · cierre 4,6) | 4,5 s (*) | 14,1 s (cierre 11,4) | — |
  | 10 (v10, la misma de F11) | 35,4 s | 28,7 s (motor 15,4; ~13 s fuera del motor) | 15,1 s | 14,5 s (cierre 11,7) | 15,4 s / 10,9 s |
  | 12 (sintética 4.806) | 27,2 s | 11,9 s | 13,8 s | 6,4 s | — |
  | 14 (v9, 1.592, solo_tuberia) | 11,6 s | 3,4 s | 8,7 s | 7,4 s | — |
  (*) La 2.ª vez de la red 9 la pantalla mostró el resultado en 4,5 s mientras el worker tardó 14,1 s: el resultado se sirvió
  antes de que terminara la tarea nueva (¿resultado anterior en caché?). Por confirmar.
- Lectura: (1) la primera lectura del modelo en un worker recién arrancado tarda 26,6 s; (2) ~13 s del worker de la red 10 no
  están en el desglose del motor; (3) en las redes v10 la fase "cierre" tarda 10,7–11,7 s cuando se reutiliza la base y 4,6 s
  cuando no; (4) la pantalla agrega 7–15 s al tiempo del worker. Objetivo < 20 s incumplido en las dos redes v10.
- Gravedad: MEDIA (funciona, con un resultado correcto; es rendimiento).

## D-M2-8 (BAJA) Informe previo de "Añadir red": la línea "Sistema detectado: EPSG:9377…" sale dos veces
- Pasos: /anadir-red, subir red_5000.inp o cerete_demo_v10.inp. Tarjeta "Coordenadas": una línea en texto normal y otra igual
  con EPSG:9377 en negrita (captura 02-anadir-red.png).

## D-M2-9 (MEDIA) Severidad de "Presión baja": ▲ (advertencia) en /overview y ■ (alarma) en el mapa para la misma condición
- Pasos: red 9; /overview → "Alertas activas: ▲ Presión baja × 1 (simulación)"; /mapa → "■ Presión bajo la mínima: 4.096 nodos"
  y leyenda "■ Presión bajo 15 mca o anomalía crítica". Además "× 1" en /overview frente a 4.096 nodos en el mapa.
- Evidencia: capturas/revision/overview_red9.png, png/01-mapa.png.
- Riesgo: el operador lee como advertencia lo que el mapa y la norma (Art. 61) tratan como incumplimiento.

## D-M2-10 (BAJA) Comando de telecontrol atascado en "SIMULANDO"
- comandos_scada id 1 (BOMBA_PTAP → closed, red 1, usuario 3) quedó en `pendiente_simulacion` desde 2026-12-12 01:43 UTC
  (corrida E2E del punto 1). /telecontrol lo sigue mostrando como "SIMULANDO" horas después; no hay expiración ni forma de cancelarlo
  desde la lista. No se tocó (dato de la base).
- Evidencia: capturas/revision/telecontrol_red1.png; consulta a comandos_scada.

## D-M2-11 (BAJA) /overview de la red 1: alerta con el código interno y "sin telemetría" a la vez
- "desviacion_telemetria × 36" se muestra con el nombre interno en vez de un texto para personas; y "Estado del gemelo" dice
  "Sin datos de sensores · No llegan datos de sensores de esta red" mientras /telemetria muestra 6 sensores con lecturas (de prueba,
  sembradas). Si la telemetría de prueba se excluye a propósito, el panel debería decirlo ("solo datos de prueba").
- Evidencia: capturas/revision/overview_red1.png, png/05-telemetria.png.

### Observaciones (sin número)
- **Acciones sin confirmación:** "Desactivar usuario" (cierra las sesiones del usuario; reversible) y "Quitar punto" de un plan de visita.
  Con confirmación: telecontrol (window.confirm, R16, con nodos afectados y riesgo), "Simular escenario", "Generar enlace nuevo"
  de visitas; aprobar calibración (frase), firmar y avalar (contraseña), anular (motivo ≥ 5 caracteres).
- El texto de confirmación de telecontrol empieza con "[AQUALITY]" (cosmético).
- El video de demostración (video/demo.spec.ts) también falla al entrar por D-M2-4 (escribe "adminadmin"); se grabó con una copia
  local no versionada que espera la hidratación y vacía el campo.

## D-M2-12 (MEDIA) En este PC el mapa no llega a 50 fps con el flujo animado
- Pasos: Chrome de Windows 11 (8 GB de RAM, con GPU), /mapa con la red v9 (red 14, «Red Cereté profesional v9 (M2, medición)»),
  un minuto de uso; en la consola `document.documentElement.dataset.aqFlujo`.
- Resultado: `"flechas-equipo-lento"`: la animación del flujo se apagó sola porque el mapa no sostuvo 50 fps (lectura del usuario).
- Referencia en WSL sin GPU (red 9, 4.981 nudos): "animado" a 4–8 fps → `flechas-equipo-lento` a los 40 s; con las flechas fijas,
  52–61 fps (logs/flujo_wsl.json).
- Pendiente antes de decidir: medir si **sin animación** el mapa tampoco llega a 50 fps en Chrome de Windows, es decir, si el
  problema es el rendimiento general del mapa con miles de símbolos de alarma ■ y no la animación. Hay que medir los fps con el
  flujo animado y con flechas fijas, en v9 (1.592 nudos) y en la red de 4.981 nudos, en reposo y al arrastrar o hacer zoom.
- Gravedad: MEDIA (la degradación a flechas fijas funciona; el flujo animado no se ve en el equipo objetivo).
