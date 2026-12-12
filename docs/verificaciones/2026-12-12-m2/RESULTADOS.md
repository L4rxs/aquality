# Verificación M2 — resultados por punto (borrador)

## Punto 1 — Actualización (real: F11 → F24b, no F27b/F8)
- PC en F11 (d6b4538, Alembic 0012). Respaldo aquality_20261212T005955Z (9,0 MB, sumas OK, copia en %USERPROFILE%\aquality-respaldos\).
- Build api 2 min 48 s, frontend 2 min 50 s (de una en una).
- init 1: 0013–0015 OK, 0016 FALLA (D-M2-1, ALTA). Red 10 renombrada a mano (nombre original en logs/red10_nombre_original.txt).
- init 2: 0016 → 0017 → 0018 en un intento. Conteos iguales; 12 documentos firmados y 11 huellas idénticos; verificación pública igual.
- Humo 15/15. E2E: 29 passed, 9 failed, 3 did not run (D-M2-3 y entorno). D-M2-2 (api lenta al arrancar).

## Punto 2 — QR de un dictamen firmado: OK (teléfono pendiente de dominio real)
- Ingeniera ficticia ing_e2e_m2, perfil 4 "Ingeniera Ficticia M2 (dato de prueba)", PRUEBA-M2-0001, validado por admin.
- Documento 52 (proyecto 53, ejemplo limpio, APROBADO_CON_OBSERVACIONES) firmado 2026-12-12 02:16:58 UTC.
  huella_firma 858236e4b03f308fcfc03f92e699ce4ab64a604a31386070def4bd586eb5a1d3;
  pdf_firmado_sha256 aebc2a798a034a6d4249559a5f6d89190acc91147a42aa497ca53b26cedcab2e (= X-Content-SHA256 = archivo).
- Verificación pública en el PC: valido=true, estado firmado, nombre y matrícula correctos, reglas_avaladas=false (R-8dbc89de5348 sin aval).
- Teléfono: el QR muestra https://localhost/api/v1/auditoria/verificar/<huella>, termina en b5a1d3 (= huella_firma). No se puede
  abrir desde el teléfono (PUBLIC_URL=https://localhost; https por IP falla en TLS). Prueba desde el teléfono pendiente hasta tener dominio real.

## Punto 3 — Altos de las Acacias ORIGINALES con válvulas sobre cerete_demo_v10 (red 9): FALLA (3 de 5 veredictos no coinciden)
- Archivos: los 5 altos_acacias_*.inp de ~/aquality-redes/proyectos/altos_acacias/ (SHA-256 = f11/auditorias/originales.sha256).
- Datos declarados iguales al 5-dic (68.335 hab, urbana, residencial multifamiliar, 16 msnm, 140 L/hab·día, K1 1,2, K2 1,5,
  pérdidas 25 %, hidrantes 150 mm, 1.012 hab/ha). Empalmes iguales. demanda_reemplazada: Z1 → [N01228] (4,35 L/s, según
  FUENTES_Y_SUPUESTOS.md:34 y RESUMEN.md:31); Z4 → [] (S-Z3). Reglas R-8dbc89de5348 SIN aval.
- D-F11-6 corregido: las 4–6 TCV se acoplan con tipo, consigna y estado (AA_VE1_EMPALME "cerrada" en las variantes con refuerzo).
- D-F11-7 corregido: la cobertura de 150 m es solo HIDRANTE_COBERTURA (criterio técnico, advertencia).
- D-F11-8 corregido: "4.35 L/s de demanda base descontados en la copia de la red existente (N01228)".

| Variante | pid/run | Esperado | Obtenido | Qué lo rechaza | Tiempo |
|---|---|---|---|---|---|
| Z1 diseño | 54 | viable | RECHAZADO ✗ | Art. 61 empalme ×7: usuarios existentes 10,00–10,01 → 9,98–9,99 mca ("0,1 % del área bajo 10 mca, máx. 0 %") | 78 s |
| Z1 con errores | 55 | rechazado | RECHAZADO ✓ | Art. 63 D_MIN AA_PA02 50 < 75 mm (E1) + Art. 61 empalme ×7 (igual que diseño). E2 solo como criterio de cobertura (335 m); E3 (cota 0) advertencia | 61 s |
| Z1 con refuerzo | 56 | viable | RECHAZADO ✗ | Art. 61 empalme ×21 (10,0x → 9,93–9,99 mca) + Art. 61 QMH EMP_TQ_Z1 3,11 mca (nudo de conexión al tanque) | 74 s |
| Z4 hipotética | 57 | rechazado | RECHAZADO ✓ | Art. 61 QMH ×33 en el propio proyecto (AA_HID2 3,98 mca; 100 % del área < 10 mca) | 72 s |
| Z4 con refuerzo | 58 | viable | RECHAZADO ✗ | Art. 61 empalme ×93 (10,1–10,25 → 9,72–9,96 mca) + Art. 61 QMH EMP_1_N00882 8,93 mca (empalme de calle detrás de AA_VE1_EMPALME cerrada) | 70 s |
- Detalle: m2/auditorias/resumen_hallazgos.txt y *.resultado.json.

## Punto 4 — Flujo a 60 fps: FALLA → D-M2-12 (MEDIA)
- Chrome de Windows (lectura del usuario), /mapa con la red v9 (red 14) tras un minuto: `dataset.aqFlujo = "flechas-equipo-lento"`.
  La animación se degrada a flechas fijas porque el mapa no llega a 50 fps. Falta medir si sin animación tampoco llega (D-M2-12).
- v9 (`red_cerete_profesional_v9`) no está cargada como red en esta instalación (carpeta huérfana desde F8); se usó la red de
  demostración 9 (cerete_demo_v10, 4.981 nudos), la de más nudos.
- Referencia en WSL (Chromium sin GPU: SwiftShader; con ventana llvmpipe, ver logs): z16, 1 min de uso (arrastrar + rueda cada 6 s).
  aqFlujo: animado (11 s, 8 fps; 26 s, 4 fps) → flechas-equipo-lento (40 s en adelante, 52–61 fps). Heap JS tras GC
  19,8 → 22,1 → 22,5 → 21,5 MB (estable). RSS de Chromium 438 → 869 → 699 MB; RAM disponible en WSL mínima 1.146 MB.
  logs/flujo_wsl.json y logs/flujo_wsl_ram.log.
