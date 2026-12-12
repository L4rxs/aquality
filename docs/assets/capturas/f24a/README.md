# Capturas de F24a: cartografía de la red (antes y después)

Tomadas el 6-dic-2026 en el entorno de la nube con la build de producción (`next start`), Chromium
sin GPU, 1440 × 900 a escala 2 (reducidas a 1600 px de ancho, WebP). Solo redes de demostración o
sintéticas del corpus, nunca datos de un operador. **El mapa base de CARTO no es accesible desde la
nube**: el fondo es el gris liso del tema (la atribución "© OpenStreetMap © CARTO" se ve igual). Las
capturas con el mapa base real se toman en el PC del usuario antes de M2.

"Antes" es `fase/F13-organizaciones-rls` (`3f4992d`); "después" es esta rama con los ajustes aprobados.

| Archivo | Qué muestra (texto alternativo) |
|---|---|
| `*-mapa-v9-z14.webp` | Cereté v9 a z14: grosor de tubería por diámetro, ■ rojos de presión bajo el mínimo reducidos por zoom (sin ocultarse), tanque con su ficha, sectores con contorno discontinuo y nombre completo, leyenda automática plegada. |
| `*-mapa-v9-z16.webp` | Cereté v9 a z16: sentido del caudal, sectores "San Jose", "Zona Comercial", "20 de Julio" y "Miraflores" con su nombre completo a lo largo del contorno, leyenda abajo a la derecha. En esta máquina sin GPU el vigilante de fluidez pasa a flechas fijas; con GPU se ve la raya animada. |
| `*-mapa-sintetica-z16.webp` | Red sintética de 5.000 nodos a z16: válvulas de cierre visibles solo desde z17 (aquí no aparecen), uniones como punto neutro. |
| `*-mapa-v9-bomba-z17.webp` | Estación de bombeo de v9 a z17: ficha de bomba con su etiqueta encima, sin taparse. |
| `despues-movimiento-reducido-mapa-v9-bomba-z17.webp` | La misma vista con `prefers-reduced-motion`: flechas fijas. |
| `*-mapa-monteria-valvulas-z17.webp` | Corpus "Montería válvulas" a z17: válvulas por tipo (PRV, PSV, FCV, TCV, GPV y de cierre) con su símbolo, cerradas con el corbatín relleno. |
| `*-mapa-hidrantes-z18.webp` | Red de ejemplo con hidrantes de `[TAGS]` a z18: símbolo de hidrante en lugar del círculo genérico. |
| `*-watermain-v9.webp` | `/watermain` con el resultado del cierre de ACR_COR_MARTINEZ: zona de cierre con trama roja y rótulo "■ Zona de cierre · 72 sin servicio", encuadrada en el área visible entre el panel del módulo y el inspector. |
| `*-watermain-v9-zona.webp` | Acercamiento a la zona de cierre: trama diagonal que deja ver la red debajo, contorno continuo y nodos sin servicio con ■. |
