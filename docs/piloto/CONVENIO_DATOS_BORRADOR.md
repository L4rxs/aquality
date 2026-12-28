# Convenio de transmisión de datos personales: borrador

> ## ⚠ REQUIERE REVISIÓN JURÍDICA
>
> **No lo firme ni lo envíe como definitivo.** Lo preparó un equipo técnico, no un abogado. Las normas citadas y su vigencia deben comprobarse. Los espacios entre corchetes están sin llenar a propósito.
>
> El convenio firmado se archiva fuera del repositorio.

**Entre:**

- **[NOMBRE DEL OPERADOR]**, NIT [●], representado por [●], en adelante **el Responsable**; y
- **Aquality S.A.S. (en constitución)**, NIT [● pendiente], representada por [●], en adelante **el Encargado**.

> *Para el abogado:* la sociedad aún está en constitución. ¿Quién puede firmar y responder mientras tanto?

## 1. Objeto

El Responsable entrega al Encargado los datos del Anexo 1 para que los trate por su cuenta y solo para los fines de la cláusula 3, según la Ley 1581 de 2012 y el Decreto 1377 de 2013 (compilado en el Decreto 1074 de 2015).

## 2. Papel de cada parte

- El Responsable decide para qué se usan los datos y responde por tener la autorización de los titulares o la base legal que la reemplace.
- El Encargado los trata solo según este convenio y las instrucciones escritas del Responsable.
- Los datos siguen siendo del Responsable. Este convenio no cede su propiedad.

## 3. Para qué se pueden usar

1. Construir, calibrar y consultar el modelo hidráulico de la red del Responsable.
2. Planear y registrar mediciones de campo.
3. Preparar auditorías, dictámenes y reportes para el Responsable.
4. Dar soporte y mantener la seguridad de la plataforma.

**No se pueden usar** para publicidad, venta o cesión a terceros, evaluación de suscriptores, ni entrenamiento de modelos de inteligencia artificial. Tampoco para publicar el caso o el nombre del Responsable sin su autorización escrita.

## 4. Obligaciones del Encargado

1. Tratar los datos según la ley, este convenio y la política de tratamiento del Responsable.
2. Mantener la confidencialidad, también después de terminado el convenio.
3. Aplicar las medidas de seguridad del Anexo 2.
4. Avisar al Responsable de cualquier incidente de seguridad en un plazo máximo de [● horas] desde que lo conozca, con lo que se sepa hasta ese momento.
5. Trasladar al Responsable las consultas y reclamos de los titulares en [● días hábiles] y ayudar a responderlos.
6. No contratar a otros para tratar los datos sin autorización escrita. Los que se autoricen van en el Anexo 3.
7. Permitir que el Responsable verifique el cumplimiento, con aviso de [● días].

## 5. Obligaciones del Responsable

1. Entregar solo los datos necesarios, sin nombres, cédulas, teléfonos ni direcciones.
2. Reemplazar el número de cuenta por un código y conservar la tabla de equivalencias.
3. Informar al Encargado las correcciones y las solicitudes de supresión.
4. Tener y publicar su política de tratamiento de datos.
5. Administrar quién de su personal tiene cuenta y retirar a quien ya no deba entrar.

## 6. Dónde están los datos

Servidor: [del Responsable / en la nube, proveedor ●]. País: [●].

> *Para el abogado:* si el servidor o los respaldos quedan fuera de Colombia hay transmisión internacional. Confirmar las condiciones aplicables.

## 7. Duración, devolución y eliminación

- Duración: [●].
- Al terminar, el Encargado devuelve los datos en [formato ●] y los elimina en [● días], incluidos los respaldos, y entrega constancia.
- Se exceptúa lo que la ley obligue a conservar: [●].

> *Para el abogado:* los dictámenes firmados y el registro de accesos están protegidos contra cambios y borrado dentro de la plataforma. Contienen datos del ingeniero que firma y de los usuarios. Hay que definir cuánto se conservan y cómo se atiende una solicitud de supresión.

## 8. Responsabilidad, ley aplicable y controversias

[● Lo redacta el abogado.]

## 9. Firmas

| Por el Responsable | Por el Encargado |
|---|---|
| Nombre: [●] | Nombre: [●] |
| Cargo: [●] | Cargo: [●] |
| Fecha: [●] | Fecha: [●] |

---

## Anexo 1. Datos que se entregan

| Dato | ¿Puede señalar a una persona? | Para qué |
|---|---|---|
| Modelo de la red | En general no | Simular |
| Consumo mensual por conexión, con código y ubicación | **Sí**, por la ubicación | Repartir la demanda y calibrar |
| Lecturas de presión y caudal | En general no | Comparar con el modelo |
| Usuarios de la plataforma: nombre, correo, rol, accesos y dirección IP | **Sí** | Control de acceso |
| Perfil del ingeniero: nombre, matrícula, certificado y firma escaneada | **Sí** | Firmar documentos |

El programa suma el consumo por nodo de la red y por mes, y guarda esa suma. No guarda el código de conexión ni la ubicación de cada una, y borra el archivo CSV después de leerlo. En un nodo con una sola conexión, la suma equivale al consumo de esa conexión.

## Anexo 2. Medidas de seguridad que tiene hoy la plataforma

- Conexión cifrada (HTTPS) y una cuenta por persona, con roles.
- Cada organización ve solo sus datos; la base de datos lo impone.
- Contraseña de nuevo para aprobar modelos y firmar.
- Registro de accesos que no se puede modificar.
- Respaldos cifrados. La clave la guarda [quien se acuerde].
- La plataforma no envía los datos a servicios externos de inteligencia artificial.

El disco del servidor no se cifra desde la plataforma: depende de cómo se instale. [Definir.]

## Anexo 3. Terceros autorizados

| Tercero | Servicio | País |
|---|---|---|
| [● proveedor del servidor] | [●] | [●] |
| [● proveedor de los respaldos] | [●] | [●] |

El mapa de fondo se descarga de un servicio externo (CARTO, con datos de OpenStreetMap). Ese servicio recibe la dirección IP del equipo que consulta y la zona del mapa que está viendo, no los datos de la red.

Si se activan los avisos por Telegram o por correo, el texto de cada alerta (red, elemento y presión) pasa por ese proveedor. Vienen apagados; si se usan, agréguelos a la tabla.

## Lista para el abogado

- [ ] Vigencia y numeración actual de las normas citadas.
- [ ] Si este documento basta como contrato de transmisión (artículo 25 del Decreto 1377 de 2013).
- [ ] Autorización de los suscriptores o base legal para usar su consumo con este fin.
- [ ] Plazos de aviso de incidentes y quién reporta a la Superintendencia de Industria y Comercio.
- [ ] Registro Nacional de Bases de Datos: si aplica y a quién.
- [ ] Obligaciones propias si el operador es una entidad pública.
- [ ] Capacidad de Aquality S.A.S. para firmar mientras está en constitución.
- [ ] Responsabilidad, seguros y solución de controversias.
