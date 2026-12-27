# Página pública de Aquality

React + Vite. Describe **solo lo que el producto hace hoy** (R-DEC-10: se corrigió en la fase E0c).

```bash
npm ci
npm run dev      # desarrollo
npm run lint
npm run build    # deja la página en dist/
```

`VITE_CONTACT_EMAIL` (opcional, al compilar) es el correo público de contacto. Sin esa variable la página
no muestra ningún botón de contacto: el formulario anterior aceptaba el correo y no lo enviaba a nadie.

## Qué no puede volver

`python scripts/guardrails.py` (pre-commit y CI) rechaza en esta carpeta:

- cifras sin una medición publicada, como porcentajes, volúmenes o tiempos;
- promesas de precisión, de inmediatez o de «agente de IA»;
- frases que digan que Aquality acciona equipos: registra órdenes y no actúa sobre ellos;
- clientes, logos, avatares o testimonios, y enlaces a otros productos;
- imágenes: las ilustraciones se dibujan en `src/components/ui/ExampleFigure.tsx`, sin cifras y con el rótulo
  «Ilustración de ejemplo». Las capturas anteriores mostraban datos inventados con el nombre de un municipio.
