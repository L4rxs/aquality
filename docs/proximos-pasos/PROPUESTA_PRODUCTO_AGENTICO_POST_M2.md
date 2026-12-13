# Propuesta de evolución de Aquality después de M2
## Plataforma de ingeniería hidráulica colombiana operada parcialmente por un agente de IA

> **Nota de vigencia (post-PR #16):** esta propuesta fue evaluada formalmente en la sección `R-PRO` de [`docs/horizonte/AQUALITY_ROADMAP.md`](../horizonte/AQUALITY_ROADMAP.md) (`PR #16`, `e9f8713`) y **no es fuente operativa de trabajo**. La única fuente operativa vigente es [`docs/proximos-pasos/PLAN_MAESTRO.md`](PLAN_MAESTRO.md) junto con su espejo [`docs/proximos-pasos/plan.yaml`](plan.yaml).

> **Tipo de documento:** propuesta estratégica, de producto y arquitectura para la siguiente versión del Plan Maestro  
> **Estado:** propuesta; no es una fase aprobada ni una especificación de implementación cerrada  
> **Ubicación prevista:** `docs/proximos-pasos/PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md`  
> **Rama donde se incorpora esta propuesta:** `fase/F24b-modulos-animaciones`  
> **Momento de aplicación:** después del cierre de F24b, la verificación local correspondiente y la integración M2 realizada por el usuario  
> **Relación con la documentación vigente:** complementa, pero no modifica, `PLAN_MAESTRO.md`, `PRODUCT.md`, `docs/arquitectura/` ni los ADR existentes.

---

# 1. Resumen ejecutivo

Aquality no debe evolucionar únicamente como otro gemelo digital hidráulico con mapas, simulaciones, tableros y reportes. La visión propuesta es convertirlo en una **plataforma de ingeniería y operación de sistemas de agua en Colombia en la que un agente de inteligencia artificial sea una parte nativa del producto y pueda ejecutar, bajo permisos y controles verificables, una parte sustancial del trabajo que hoy realizan ingenieros y operadores entre los distintos módulos**.

El agente no debe ser un chatbot superpuesto a la interfaz ni una demostración aislada que consulta documentos. Debe entender el contexto de la organización, la red seleccionada, el estado del modelo hidráulico, la calidad de los datos, las tareas en curso, los permisos del usuario y las reglas colombianas aplicables. Debe poder invocar las capacidades reales de Aquality, interpretar sus resultados, enlazar evidencia y coordinar flujos de trabajo.

La recomendación cambia deliberadamente el enfoque de desarrollo:

1. **Construir primero una plataforma funcional, integrada y cercana a un producto comercial final antes de iniciar el piloto con un operador.** El piloto no debe ser el lugar donde se descubra que faltan módulos fundamentales, controles de acceso, instalador, documentación o flujos de trabajo básicos.
2. **Diseñar la arquitectura para el agente inmediatamente después de M2.** No se debe terminar toda la plataforma y luego intentar acoplar un agente a posteriori. Los contratos, permisos, herramientas, eventos y fuentes de evidencia deben contemplarse desde la planificación posterior a M2.
3. **Desarrollar en paralelo las capacidades de ingeniería, la base colombiana de conocimiento y el agente supervisado**, reutilizando los servicios ya existentes. La IA y Codex pueden acelerar mucho la implementación, las pruebas, la documentación y la integración; esa capacidad permite aspirar a un producto inicial mucho más completo que un MVP tradicional.
4. **Mantener una puerta de entrada exigente al piloto.** El producto debe superar pruebas automatizadas, hidráulicas, de seguridad, rendimiento, instalación y aceptación interna antes de operar con datos y procesos de un cliente. Las pruebas no se posponen: se realizan continuamente. Lo que se pospone hasta estar listo es el piloto externo.
5. **Entregar autonomía progresiva, no autonomía irrestricta.** El agente puede comenzar consultando, analizando y preparando borradores; después podrá ejecutar tareas reversibles autorizadas; los cambios del modelo aprobado, los dictámenes profesionales y la actuación física sobre infraestructura seguirán sujetos a aprobaciones y controles explícitos.

La tesis central es:

> **El MVP de Aquality debe ser un producto inicial de calidad casi final, con un alcance funcional deliberadamente seleccionado, una arquitectura extensible y un agente integrado desde su diseño. El piloto validará el producto completo en condiciones reales; no será una excusa para terminar de construir sus fundamentos.**

Esto no significa desarrollar de antemano cualquier función imaginable. Significa completar con profundidad los flujos esenciales del producto y dejar como opcionales únicamente las capacidades cuya necesidad dependa de un contrato, una infraestructura o una condición operativa concreta.

---

# 2. Decisión estratégica: qué producto queremos construir

## 2.1. Definición propuesta

**Aquality es una plataforma de inteligencia operativa e ingeniería hidráulica para operadores de acueducto, consultores, interventores y entidades públicas de Colombia. Mantiene y utiliza modelos hidráulicos verificables, integra información geoespacial, de campo, operativa y normativa, y contiene un agente de IA que ayuda a interpretar la situación de una red, ejecutar herramientas autorizadas y coordinar procesos de ingeniería bajo supervisión humana.**

La definición contiene cuatro capacidades inseparables:

- **Representar:** conocer la red, sus activos, sectores, topología, datos, modelos, mediciones y versiones.
- **Calcular:** ejecutar simulaciones, cierres, análisis, calibraciones, balances y pronósticos con motores verificables.
- **Interpretar:** relacionar resultados, datos, incertidumbre, regulación colombiana e historial operativo.
- **Actuar dentro de límites:** preparar y ejecutar tareas permitidas, solicitar aprobaciones cuando sean necesarias, registrar sus acciones y comprobar sus resultados.

La diferencia no consiste simplemente en que el usuario pueda escribir preguntas en lenguaje natural. Consiste en que el agente pueda **hacer trabajo real dentro de la plataforma** y que sus resultados sean reproducibles, auditables y útiles para la operación.

## 2.2. Qué no debe ser Aquality

Aquality no debe convertirse en:

- Un chatbot genérico que responde preguntas sobre hidráulica sin consultar la red real.
- Un buscador documental que cita normas, pero no conecta esas normas con los cálculos, activos y procesos de la plataforma.
- Una interfaz conversacional que inventa caudales, presiones, indicadores, mediciones o estados.
- Un sistema que simula datos faltantes como si fueran mediciones reales.
- Un agente con acceso libre a SQL, al sistema de archivos, al shell del servidor o a las credenciales del operador.
- Un conjunto de agentes autónomos conversando entre sí sin una responsabilidad, un permiso y un resultado verificable.
- Un sistema de control físico que pueda modificar bombas o válvulas por iniciativa propia.
- Un SaaS que obligue a todos los operadores colombianos a entregar información sensible a un proveedor externo de modelos.

La interfaz conversacional debe ser una forma de operar Aquality, no una segunda aplicación desconectada de sus módulos.

## 2.3. La diferenciación colombiana

La especialización colombiana debe estar en el dominio, los datos, los procedimientos y los resultados; no solamente en traducir la interfaz al español.

La plataforma debe contemplar, según aplique y con verificación profesional:

- Reglamento Técnico del Sector de Agua Potable y Saneamiento Básico (RAS) y sus actos modificatorios o complementarios.
- Resoluciones y disposiciones sectoriales pertinentes, incluidas las referencias que ya mantiene Aquality a las Resoluciones 0330 de 2017 y 0799 de 2021.
- Criterios, indicadores, reportes y obligaciones de la CRA y la SSPD, incluidos los formatos o sistemas de reporte que correspondan al operador.
- Reglas para prestadores, municipios, proyectos, interventorías y demás actores, sin asumir que una misma obligación aplica a todos.
- Ley 1581 de 2012 y las disposiciones de protección de datos personales que correspondan.
- Lineamientos de seguridad y privacidad de la información de MinTIC, cuando resulten aplicables al cliente o a la relación contractual.
- Sistemas de referencia geodésicos usados en Colombia, especialmente MAGNA-SIRGAS y EPSG:9377 cuando corresponda, conservando siempre el CRS de origen y la transformación efectuada.
- Idioma y formatos de Colombia, hora America/Bogota, unidades de ingeniería, calendario y contexto territorial.

No se declarará que Aquality cumple una obligación regulatoria por el simple hecho de tener una pantalla o una regla configurada. Cada obligación debe tener una fuente vigente, una interpretación aprobada por quien corresponda, evidencia de implementación y una prueba.

Tampoco se afirmará que Aquality es la única plataforma de este tipo en Colombia sin una investigación competitiva documentada. La aspiración debe convertirse en una hipótesis de diferenciación que pueda contrastarse con productos locales e internacionales.

---

# 3. Por qué conviene pensar en un producto casi final antes del piloto

## 3.1. Un MVP no tiene por qué ser un prototipo desechable

El concepto tradicional de MVP suele llevar a construir una versión mínima, incompleta y barata para comprobar si alguien manifiesta interés. En un software empresarial de ingeniería hidráulica, esa interpretación puede producir un resultado engañoso.

Un operador no evalúa únicamente una pantalla o una simulación. Evalúa si puede:

- importar y mantener sus redes;
- identificar qué datos son confiables;
- consultar una situación hidráulica;
- investigar un problema;
- preparar trabajo de campo;
- contrastar el modelo contra mediciones;
- producir informes que pueda revisar y utilizar;
- administrar usuarios y permisos;
- proteger información sensible;
- recuperar el servicio ante una falla;
- instalar y operar el sistema en su entorno;
- justificar técnica y económicamente la adquisición.

Si el piloto recibe solamente una demostración visual con procesos manuales detrás, la retroalimentación no representará el uso real del producto. Si recibe módulos inconexos, la experiencia será insuficiente para medir el valor de la plataforma completa.

Por eso, el MVP propuesto debe ser un **producto inicial integrado y de calidad de producción**, aunque su alcance comercial inicial esté limitado a un tipo de operador, un municipio, una o pocas redes y un conjunto definido de flujos.

## 3.2. La IA y Codex modifican la economía del desarrollo, no eliminan el trabajo de ingeniería

Las herramientas de IA de programación permiten reducir el costo y el tiempo de tareas como:

- generar estructuras y componentes repetitivos;
- implementar endpoints siguiendo contratos definidos;
- crear pruebas unitarias, de integración y E2E;
- documentar APIs, módulos y decisiones;
- revisar inconsistencias entre frontend y backend;
- migrar código y actualizar dependencias;
- construir datos y escenarios de prueba;
- desarrollar scripts de despliegue y diagnóstico;
- analizar errores y proponer correcciones;
- implementar módulos en paralelo con una división clara del trabajo.

Esto justifica pensar en una plataforma más ambiciosa que un MVP convencional. No obstante, el costo de escribir código no es el costo total de entregar software confiable.

Siguen siendo trabajos críticos:

- definir correctamente los requisitos del operador;
- decidir qué significa cada dato y qué fuente lo respalda;
- validar el comportamiento hidráulico;
- comprobar los cambios generados por IA;
- revisar seguridad, aislamiento entre organizaciones y privacidad;
- probar instalaciones y restauraciones reales;
- verificar normativa vigente;
- comprobar que los usuarios pueden completar el trabajo;
- asumir la responsabilidad de decisiones profesionales y operativas.

La IA reduce fricción de implementación; **no sustituye la autoridad técnica, la verificación de resultados ni la responsabilidad del producto**.

### Regla de trabajo

La velocidad de generación de código nunca debe convertirse en velocidad de aceptación de código. Cada contribución generada o asistida por IA debe pasar por los mismos criterios de tipos, revisión, pruebas, seguridad, rendimiento y documentación que cualquier otra contribución.

## 3.3. Qué debe estar completo antes del piloto

El piloto no debería comenzar con las siguientes carencias:

- módulos esenciales sin implementar o que solo muestran datos de ejemplo;
- importación de redes sin validación suficiente;
- simulaciones no comparadas con resultados de referencia;
- ausencia de trazabilidad del origen y calidad de la información;
- reglas normativas sin fuente, vigencia o revisión;
- agente que no respeta roles y aislamiento organizacional;
- tareas largas sin estados, errores y reintentos entendibles;
- falta de respaldo y restauración ensayados;
- ausencia de monitoreo, soporte y procedimiento de actualización;
- fallas conocidas de accesibilidad o seguridad de severidad relevante;
- reportes cuya información no pueda verificarse;
- falta de una guía para que el operador use el producto sin depender permanentemente de quien lo desarrolló.

El piloto sí debe servir para comprobar aspectos que no se pueden demostrar plenamente en laboratorio: integración con el entorno del operador, datos reales, tiempos de trabajo, adopción, ahorro, necesidades imprevistas y disposición de pago.

## 3.4. Las pruebas no se dejan para el final

La expresión «tener la plataforma lista antes de hacer pruebas» debe interpretarse como **tener la plataforma funcional antes del piloto externo**, no como desarrollar todo sin probarlo.

Las pruebas deben acompañar cada fase:

- pruebas unitarias desde la implementación de cada función;
- pruebas de integración entre servicios y base de datos;
- pruebas de contrato para las herramientas del agente;
- comparación hidráulica contra casos conocidos;
- pruebas E2E de los flujos completos;
- pruebas de roles, RLS y aislamiento entre organizaciones;
- pruebas de seguridad y abuso de herramientas;
- pruebas de carga, memoria y rendimiento;
- pruebas de instalación, actualización y restauración;
- pruebas de evaluación del agente con casos de referencia.

Una plataforma no se vuelve confiable por someterla a una gran prueba al final. Se vuelve confiable porque cada pieza se verifica mientras se construye y luego se comprueba de extremo a extremo.

---

# 4. Lectura del punto de partida de Aquality

Esta sección describe capacidades que aparecen en la documentación vigente de la rama F24b. No equivale a una auditoría nueva de cada línea de código ni afirma que todas estén verificadas en un entorno de cliente.

## 4.1. Fortalezas que deben reutilizarse

Aquality ya contiene fundamentos que hacen viable construir un agente integrado:

| Fundamento | Valor para el agente |
|---|---|
| FastAPI con routers y servicios | Permite exponer operaciones de negocio controladas como herramientas |
| Servicios separados de la presentación | Evita que el agente dependa de componentes visuales |
| Celery y tareas rastreadas | Permite coordinar simulaciones, auditorías, calibraciones y procesos prolongados |
| PostgreSQL y PostGIS | Proporcionan el contexto estructurado de redes, activos y organizaciones |
| Row-Level Security | Aporta una barrera importante para separar datos de clientes |
| Roles y sesiones | Permiten ejecutar herramientas con la identidad y autorización del usuario |
| Bitácora | Permite reconstruir quién solicitó, aprobó y ejecutó una acción |
| WNTR y EPANET en backend | Proporcionan cálculos hidráulicos reproducibles fuera del modelo de lenguaje |
| Reglas normativas editables | Permiten separar la configuración técnica de las reglas fijas en el código |
| Confianza N0–N3 | Permite comunicar la calidad y limitaciones de la información |
| Repositorio de modelos y almacenamiento de objetos | Permite conservar versiones, artefactos y huellas |
| Informes y dictámenes verificables | Proporcionan resultados profesionales y rastreables |
| Despliegue con el mismo código | Permite estudiar modelos externos y locales sin bifurcar el producto |

El agente debe apoyarse en estos componentes. No debe reemplazarlos con lógica paralela ni duplicar las reglas hidráulicas o normativas.

## 4.2. Brecha entre el producto documentado y el producto deseado

La documentación actual define Aquality como un gemelo digital hidráulico para operadores y proyectistas. La IA existente está descrita principalmente como analítica sobre telemetría real, por ejemplo STUMPY y N-HiTS.

Eso no equivale a un agente que pueda:

- entender instrucciones en lenguaje natural;
- reconocer la organización, red, modelo y módulo activos;
- decidir qué herramientas necesita;
- consultar servicios de dominio;
- ejecutar tareas y seguir su estado;
- comparar resultados con datos de campo;
- recuperar normativa versionada;
- proponer y ejecutar flujos con permisos;
- explicar cada conclusión con sus fuentes;
- solicitar una aprobación humana;
- retomar un trabajo y dejar una bitácora completa.

La brecha es de arquitectura, producto y operación; no se resuelve instalando un SDK de agentes o agregando una caja de chat.

## 4.3. Principios actuales que deben conservarse

El agente debe heredar y reforzar, no debilitar, las decisiones ya tomadas:

1. **Cero datos inventados:** sin medición, mostrar «Sin datos»; una estimación debe aparecer como estimación.
2. **El modelo hidráulico aprobado manda:** ninguna respuesta del agente modifica por sí misma el modelo activo.
3. **La norma colombiana es un dato versionado:** no se codifican umbrales ni artículos como conocimiento implícito del modelo de lenguaje.
4. **El cálculo hidráulico permanece en el backend:** el LLM interpreta y coordina; WNTR/EPANET calcula.
5. **La persona y la organización gobiernan los permisos:** el agente nunca obtiene privilegios superiores a los autorizados.
6. **La evidencia acompaña a la conclusión:** cada resultado importante indica de dónde proviene.
7. **El mismo núcleo debe poder instalarse localmente y en nube:** ningún proveedor de IA debe convertirse en una dependencia exclusiva e ineludible.
8. **Los cambios importantes tienen aprobación registrada:** particularmente los cambios del modelo, los dictámenes y cualquier futura orden de control.

---

# 5. Arquitectura objetivo del agente

## 5.1. El agente como componente nativo, no como aplicación aparte

El agente debe vivir dentro de la interfaz de Aquality y compartir el contexto de trabajo con los módulos existentes.

La experiencia ideal permite al usuario:

- conversar desde cualquier módulo;
- preguntar por la red que está consultando;
- pedir que se analice una alerta seleccionada;
- solicitar un escenario desde el mapa;
- pedir que se prepare una visita desde un nodo o sector;
- convertir un análisis en un borrador de informe;
- revisar qué herramientas se ejecutaron y por qué;
- abrir directamente los resultados producidos en sus módulos correspondientes.

El agente no debe mantener una copia informal del estado del frontend. El contexto importante debe resolverse y comprobarse en el backend.

### Contexto mínimo de cada interacción

Cada solicitud debe estar vinculada, según aplique, a:

- usuario autenticado;
- organización activa;
- roles y permisos vigentes;
- red seleccionada;
- versión del modelo y estado de aprobación;
- módulo o recurso de origen;
- tarea o expediente asociado;
- fecha y zona horaria;
- fuentes de datos disponibles;
- nivel de confianza de la información;
- políticas de uso aplicables.

El servidor debe volver a verificar ese contexto antes de cada invocación de herramienta. No se debe confiar en que el navegador, el prompt o el modelo de lenguaje suministren una organización o un rol correctos.

## 5.2. Bloques de arquitectura propuestos

### A. Interfaz de agente

Responsabilidades:

- conversación contextual;
- historial de sesiones con alcance organizacional;
- tarjetas de herramientas y tareas en curso;
- presentación de fuentes, supuestos y resultados;
- visualización de escenarios y artefactos;
- revisión y aprobación de acciones;
- explicación de errores y límites;
- acceso al historial de acciones.

No debe convertirse en una pantalla de chat aislada. Debe poder mostrar un gráfico, un resultado de simulación, una zona del mapa o un documento generado y enlazarlo con el módulo responsable.

### B. Orquestador

Responsabilidades:

- interpretar la intención;
- identificar el contexto de la solicitud;
- seleccionar una herramienta del catálogo autorizado;
- validar que la herramienta y el usuario tienen permisos;
- construir argumentos tipados;
- gestionar tareas largas;
- presentar resultados al usuario;
- pedir aprobación cuando corresponda;
- registrar la decisión, el resultado y los errores.

El orquestador no ejecuta SQL arbitrario ni comandos del sistema. Tampoco decide por sí solo que una acción profesional o física está autorizada.

### C. Pasarela de modelos

Se recomienda una capa de abstracción para que Aquality pueda utilizar diferentes proveedores o modelos sin reescribir el producto.

Debe contemplar:

- proveedores comerciales externos;
- despliegue privado o modelo local cuando el cliente lo requiera;
- selección de modelo por tarea, costo, latencia y política;
- límites de tokens, tiempo y presupuesto;
- telemetría de consumo;
- manejo de fallos y reintentos;
- control de versiones;
- protección de datos antes de enviar contexto a un proveedor externo.

La posibilidad de operar sin Internet es un requisito relevante de F20. No implica que cualquier modelo local vaya a ofrecer la misma calidad. La compatibilidad, el hardware, el tiempo de respuesta y la evaluación de calidad deben medirse. La plataforma debe poder funcionar sin un proveedor externo cuando el modo contratado y sus capacidades así lo exijan.

### D. Catálogo de herramientas de Aquality

Es la interfaz entre el agente y las operaciones del dominio.

Las herramientas deben invocar servicios existentes o servicios de dominio nuevos. No deben llamar a SQL libre, manipular directamente archivos de modelos ni saltarse la lógica de negocio.

Primer catálogo candidato:

| Dominio | Herramientas candidatas | Control esencial |
|---|---|---|
| Redes | listar redes, consultar ficha, consultar activos y sectores | alcance de organización y permisos |
| Modelos | consultar versiones, confianza y estado de aprobación | el agente no promueve el modelo |
| Hidráulica | simular escenario, analizar cierre, comparar resultados | parámetros validados y trazabilidad |
| Normativa | buscar regla, artículo, vigencia y fuente | fuente y aplicabilidad verificadas |
| Auditoría | revisar expediente, listar hallazgos y preparar borrador | dictamen final bajo responsabilidad profesional |
| Campo | proponer puntos, preparar visita y comparar mediciones | plan y mediciones identificados |
| Calibración | analizar candidato, calcular diferencias y preparar informe | aprobación humana para promoverlo |
| Alertas | explicar alerta, agrupar eventos y proponer investigación | evidencia y estado de los sensores |
| Reportes | preparar informe y anexos | el borrador no se presenta como firmado |
| Administración | consultar estado, tareas y salud autorizada | sin secretos ni acciones privilegiadas |

Cada herramienta debe contar con:

- nombre y propósito inequívocos;
- esquema de entrada y salida tipado;
- validación de argumentos;
- permisos requeridos;
- alcance de organización y red;
- política de lectura, escritura o aprobación;
- límites de ejecución;
- idempotencia cuando corresponda;
- tratamiento de errores;
- evento de auditoría;
- pruebas de autorización y abuso;
- versión del contrato.

### E. Recuperación de conocimiento y evidencia

El agente necesita dos fuentes de contexto diferentes:

1. **Datos estructurados de la plataforma:** redes, activos, resultados, mediciones, tareas, alertas, versiones del modelo, reglas, usuarios y organizaciones.
2. **Conocimiento documental controlado:** normas, manuales, procedimientos, guías del operador, especificaciones, informes aprobados y documentos de referencia.

No se deben mezclar como si tuvieran la misma autoridad.

La búsqueda documental puede apoyarse en recuperación semántica, pero los datos estructurados y las reglas activas deben consultarse en sus fuentes oficiales dentro de Aquality.

### F. Registro de ejecución y auditoría del agente

Debe conservar, con política de retención definida:

- quién inició la solicitud;
- a qué organización y red pertenecía;
- qué contexto se utilizó;
- qué modelo y versión procesaron la solicitud;
- qué herramientas se seleccionaron;
- argumentos relevantes, con protección de datos sensibles;
- permisos comprobados;
- resultados y errores;
- fuentes consultadas;
- aprobaciones y rechazos;
- artefactos producidos;
- marcas de tiempo y relación con tareas Celery.

No es necesario guardar indiscriminadamente cada dato personal o cada token de conversación. La política debe equilibrar trazabilidad, privacidad, seguridad, costo y retención.

## 5.3. Un agente principal antes que una arquitectura de muchos agentes

La recomendación inicial es un **agente orquestador principal con herramientas y flujos especializados**, no una flota de agentes autónomos.

Los módulos hidráulico, normativo, documental y de campo pueden ofrecer servicios especializados sin convertirse necesariamente en agentes independientes.

¿Por qué?

- Es más sencillo controlar permisos y contexto.
- Es más fácil reproducir errores.
- Se reduce el número de interacciones impredecibles.
- Se mantiene una bitácora más comprensible.
- La evaluación del comportamiento es más directa.
- Se evita pagar latencia y tokens por conversaciones internas innecesarias.

La separación en agentes especializados se justificará solo cuando una evaluación demuestre una ventaja concreta que compense la complejidad.

## 5.4. Memoria: contexto útil, no memoria indiscriminada

Se deben distinguir:

- **Contexto de sesión:** lo necesario para continuar la conversación actual.
- **Contexto de trabajo:** expediente, red, simulación o visita a la que pertenece el trabajo.
- **Preferencias de organización:** nomenclatura, formatos, criterios internos autorizados y configuraciones del cliente.
- **Conocimiento institucional aprobado:** procedimientos y documentos con dueño, vigencia y alcance.
- **Memoria operacional:** hechos históricos confirmados que se necesitan para explicar cambios o continuar un proceso.

Toda memoria persistente debe ser:

- delimitada por organización;
- filtrada por permisos;
- atribuible a una fuente;
- editable o revocable según la política;
- versionada cuando afecte resultados;
- protegida para impedir recuperación entre clientes;
- distinguida de una inferencia o hipótesis.

No se debe permitir que una conversación de un operador contamine el contexto de otra organización. Tampoco se debe convertir cada afirmación del usuario en una verdad institucional.

## 5.5. Esquema lógico de interacción

El siguiente flujo representa el comportamiento esperado, no una implementación ya existente:

    Usuario autenticado
        |
        v
    Interfaz contextual de Aquality
        |
        v
    Orquestador del agente
        |
        +--> comprobar usuario, organización, red y permisos
        |
        +--> consultar datos estructurados y conocimiento autorizado
        |
        +--> seleccionar herramientas tipadas
        |
        +--> solicitar aprobación si la política lo exige
        |
        v
    Servicios de dominio de Aquality
        |
        +--> WNTR / EPANET
        +--> PostGIS / repositorio de modelos
        +--> normativa y auditoría
        +--> campo / calibración / reportes
        |
        v
    Resultado estructurado + fuentes + incertidumbre
        |
        v
    Bitácora, artefactos y tareas
        |
        v
    Respuesta contextual y siguiente acción autorizada

La respuesta del LLM nunca sustituye el resultado determinista del servicio. Si el servicio hidráulico falla, el agente debe comunicar que no obtuvo un resultado, no completar la respuesta con una cifra inventada.

---

# 6. Autonomía progresiva y límites

La autonomía debe definirse como una política explícita del producto, no como una instrucción en el prompt.

## 6.1. Niveles propuestos

| Nivel | Nombre | Capacidades | Ejemplo |
|---|---|---|---|
| A0 | Asistente informativo | explica conceptos, navega documentación y resume información autorizada | explicar qué significa N2 |
| A1 | Analista contextual | consulta datos, relaciona fuentes y ejecuta análisis de solo lectura | explicar una alerta con su historial |
| A2 | Ejecutor supervisado | ejecuta herramientas no destructivas y prepara artefactos | simular un cierre y generar un borrador |
| A3 | Coordinador autorizado | encadena tareas aprobadas, crea planes y ejecuta procesos reversibles dentro de límites | preparar visita, ejecutar simulación y organizar informe |
| A4 | Operación restringida | acciones operacionales muy delimitadas bajo autorización formal, salvaguardas independientes y supervisión | futuro conector de solo lectura o acciones de control expresamente autorizadas |

El producto inicial debería llegar a A2 y algunos flujos A3 no destructivos. No debe perseguir A4 para demostrar que tiene un agente.

## 6.2. Acciones que siempre deben requerir controles especiales

Como mínimo:

- promover o reemplazar el modelo hidráulico activo;
- cambiar la red activa o modificar elementos permanentes del modelo;
- aprobar una calibración;
- emitir o firmar un dictamen profesional;
- modificar reglas normativas;
- eliminar o alterar información relevante para auditoría;
- cambiar permisos, usuarios o configuración de seguridad;
- enviar órdenes a sistemas de control;
- modificar parámetros operativos que afecten el servicio.

Las aprobaciones deben quedar vinculadas a la identidad de quien aprueba, el contenido exacto, la versión del modelo, los supuestos, la fecha y el resultado.

Una confirmación genérica como «sí, continúa» no debe autorizar una operación cuyo objeto cambió después de mostrar la solicitud.

## 6.3. Política de ejecución segura

Para cada acción:

1. El agente propone una operación concreta.
2. El backend valida el permiso del usuario y el alcance organizacional.
3. La herramienta valida el estado del recurso y sus precondiciones.
4. Se calcula una vista previa o simulación, cuando aplique.
5. El sistema determina si requiere aprobación.
6. El usuario ve el efecto, los datos y los riesgos antes de aprobar.
7. La ejecución registra una clave de idempotencia y un identificador de tarea.
8. Se comprueba el resultado.
9. La bitácora conserva la solicitud, la aprobación y el resultado.
10. El agente explica lo que efectivamente ocurrió y lo que no ocurrió.

Para errores, reintentos y operaciones repetidas se deben definir estados claros. Una tarea no puede ejecutarse dos veces por el simple hecho de que el agente repitió una llamada tras perder la conexión.

## 6.4. Separación entre recomendación y actuación física

El telecontrol actual de Aquality es un registro de órdenes, no una actuación física. Esa distinción se conserva.

Un agente puede:

- analizar una condición;
- evaluar escenarios;
- recomendar una operación;
- registrar un borrador de orden;
- pedir aprobación;
- comprobar que la orden fue recibida o registrada, si existe una integración autorizada.

No puede declarar que una válvula fue cerrada o una bomba fue detenida si no hay confirmación confiable del sistema de control. La eventual escritura hacia SCADA requiere un diseño específico, aprobación, controles de seguridad industrial y pruebas independientes; no es una extensión automática del agente conversacional.

---

# 7. Flujos de trabajo que justifican el agente

El agente debe demostrar utilidad mediante procesos completos, no por la calidad de una conversación aislada.

## 7.1. Investigación de baja presión

**Solicitud de ejemplo:** «Investiga por qué está cayendo la presión en el sector norte y dime qué debemos comprobar».

Flujo esperado:

1. Identificar organización, red y sector.
2. Comprobar que el modelo activo está aprobado y consultar su nivel de confianza.
3. Consultar mediciones reales disponibles y su calidad.
4. Identificar intervalos sin datos y sensores fuera de servicio.
5. Consultar alertas, cierres, eventos y visitas relevantes.
6. Ejecutar análisis hidráulicos autorizados con los datos y escenarios pertinentes.
7. Separar causas confirmadas, hipótesis y causas que requieren medición.
8. Proponer puntos de visita y mediciones justificadas.
9. Preparar un plan de visita para revisión.
10. Entregar un resumen con evidencia, incertidumbre y siguientes pasos.

**Resultado:** expediente de investigación con referencias a la red, resultados, alertas y plan sugerido.

El agente no debe declarar una causa confirmada si solo dispone de una simulación o de un sensor aislado.

## 7.2. Análisis de cierre de una tubería

**Solicitud de ejemplo:** «Evalúa el efecto de cerrar este tramo y prepara una alternativa».

Flujo:

1. Resolver el tramo seleccionado en el mapa.
2. Verificar la red, la topología, las válvulas y la versión del modelo.
3. Obtener la condición base.
4. Ejecutar el análisis de cierre mediante el servicio de Aquality.
5. Comparar presiones y nodos afectados.
6. Identificar limitaciones del modelo y datos faltantes.
7. Proponer escenarios alternativos cuando sea técnicamente justificable.
8. Mostrar la zona de impacto y los resultados.
9. Preparar un borrador de análisis para aprobación.

**Resultado:** escenario reproducible y reporte trazable; no una instrucción de operación física.

## 7.3. Auditoría de un proyecto o ampliación

**Solicitud de ejemplo:** «Revisa este diseño y prepara los hallazgos para la interventoría».

Flujo:

1. Identificar el expediente y sus documentos.
2. Consultar las reglas aplicables, con fuente, artículo, vigencia y ámbito.
3. Ejecutar el motor de auditoría.
4. Agrupar hallazgos por gravedad y tipo de fuente.
5. Diferenciar incumplimiento normativo, criterio de ingeniería, alerta y dato faltante.
6. Explicar la evidencia exacta de cada hallazgo.
7. Preparar un borrador de dictamen.
8. Solicitar revisión y firma del profesional responsable.

**Resultado:** borrador técnico y evidencia verificable. El agente no se atribuye matrícula, juicio ni firma profesional.

## 7.4. Calibración y campaña de campo

**Solicitud de ejemplo:** «Prepara una campaña para mejorar la calibración de este sector».

Flujo:

1. Identificar la versión del modelo y la confianza actual.
2. Revisar dónde hay diferencias entre valores simulados y mediciones.
3. Identificar cobertura y calidad de lecturas.
4. Proponer puntos de medición con justificación.
5. Generar un plan de visita y los instrumentos requeridos.
6. Incorporar lecturas al expediente cuando sean registradas.
7. Comparar el candidato con el modelo vigente.
8. Preparar el informe de sensibilidad y mejora del error.
9. Solicitar aprobación del ingeniero para promover el candidato.

**Resultado:** cadena de calibración documentada; no una modificación silenciosa del modelo activo.

## 7.5. Investigación de una anomalía o posible fuga

**Solicitud de ejemplo:** «Revisa las anomalías de caudal nocturno de esta semana».

Flujo:

1. Consultar si existe telemetría real para el intervalo.
2. Verificar sincronización, continuidad, calibración y estado de sensores.
3. Consultar los algoritmos de detección con sus métricas conocidas.
4. Calcular o recuperar residuos frente al gemelo.
5. Cruzar con balance hídrico y sectorización si los datos lo permiten.
6. Agrupar eventos, descartar duplicados y priorizar investigaciones.
7. Preparar hipótesis y puntos de verificación.

**Resultado:** alerta explicada con evidencia. Si no hay telemetría suficiente, el agente debe decirlo y no producir una detección ficticia.

## 7.6. Informe para gerencia o entidad pública

**Solicitud de ejemplo:** «Prepara el informe mensual del estado de la red».

Flujo:

1. Confirmar periodo, red y destinatario.
2. Recuperar indicadores y fuentes autorizadas.
3. Comprobar vacíos de información.
4. Separar valores medidos, simulados y estimados.
5. Preparar gráficos, tablas y anexos.
6. Mostrar referencias y advertencias.
7. Generar un borrador.
8. Solicitar revisión y aprobación antes de emitirlo.

**Resultado:** informe reproducible, con fecha, periodo, fuentes y versión de datos.

## 7.7. Asistente de gestión de redes y activos

**Solicitud de ejemplo:** «Dime qué sectores tienen más información incompleta».

Flujo:

1. Consultar completitud del catastro y del modelo.
2. Aplicar reglas de calidad de datos.
3. Clasificar faltantes por activos, geometría, atributos y conectividad.
4. Ordenar por impacto potencial en análisis y operación.
5. Proponer campañas de levantamiento.
6. Crear borradores de tareas y asignaciones.

**Resultado:** plan priorizado de mejora del catastro, con explicación de criterios.

---

# 8. Núcleo colombiano de conocimiento y regulación

El conocimiento colombiano debe convertirse en una capacidad de producto gobernada, no en un conjunto de PDFs dentro de un prompt.

## 8.1. Registro normativo versionado

Cada fuente normativa debería tener, según corresponda:

- identificador único;
- entidad emisora;
- número y año;
- título;
- enlace o ubicación de la fuente oficial;
- fecha de publicación;
- fecha de vigencia y, si aplica, derogatoria;
- jurisdicción y ámbito de aplicación;
- artículos, anexos o numerales relevantes;
- estado de revisión;
- relación con normas anteriores o posteriores;
- responsable de revisión;
- fecha de última validación;
- reglas operativas derivadas;
- pruebas asociadas.

Cada regla técnica que use el motor o el agente debe enlazar con su fuente. No basta con guardar «presión mínima = valor»; debe indicarse de dónde sale, para qué población o contexto aplica, quién lo confirmó y cuándo.

## 8.2. Separar cuatro categorías de conocimiento

1. **Obligación normativa:** tiene fuente jurídica vigente y aplicabilidad confirmada.
2. **Criterio técnico profesional:** regla de ingeniería adoptada o aprobada por un profesional competente.
3. **Procedimiento del operador:** política interna o flujo contractual del cliente.
4. **Recomendación analítica:** conclusión o hipótesis basada en datos, simulación o experiencia.

El agente debe etiquetar la categoría y no presentar una recomendación como obligación legal.

## 8.3. Flujo de actualización normativa

1. Detectar una fuente nueva o un cambio potencial.
2. Recuperar la fuente oficial y conservar su versión.
3. Comparar el cambio con las reglas existentes.
4. Identificar módulos, cálculos, reportes y clientes afectados.
5. Preparar propuesta de ajuste.
6. Someterla a revisión jurídica, sectorial o profesional según la materia.
7. Aprobar la nueva versión de regla.
8. Ejecutar pruebas de regresión.
9. Publicar la vigencia y comunicar el cambio.

El agente puede acelerar el análisis documental y preparar una propuesta; no debe convertir automáticamente una norma recién encontrada en una regla de producción.

## 8.4. Fuentes y límites

Se debe priorizar la fuente oficial: Diario Oficial, entidades emisoras y repositorios institucionales que correspondan. Los resúmenes, artículos, blogs o documentos de terceros pueden orientar la búsqueda, pero no deben reemplazar la fuente primaria.

El corpus debe respetar derechos de autor, licencias, condiciones de acceso y restricciones de redistribución. La recuperación documental no autoriza a copiar o distribuir indiscriminadamente documentos.

---

# 9. Requisitos transversales para un producto casi final

## 9.1. Integridad de los datos

Todo resultado debe poder clasificarse como:

- medición observada;
- dato importado;
- dato derivado;
- resultado simulado;
- estimación;
- pronóstico;
- hipótesis;
- recomendación.

Se requiere procedencia de datos: fuente, fecha, método de importación, transformación, unidad, CRS cuando aplique, calidad y versión.

El agente debe mostrar los datos que faltan y explicar cómo afectan la conclusión.

## 9.2. Confianza hidráulica

La confianza N0–N3 debe convertirse en contexto operativo del agente. No es suficiente mostrar una etiqueta.

El agente debe tener acceso a:

- nivel de confianza;
- criterios que lo produjeron;
- datos disponibles;
- mediciones de referencia;
- antigüedad de la evidencia;
- versión del modelo;
- estado de calibración;
- discrepancias conocidas.

Las respuestas deben ajustar su lenguaje a esa evidencia. Una simulación con modelo sin validar no debe expresarse con la misma certeza que un resultado contrastado con campaña de campo.

## 9.3. Seguridad y aislamiento

El agente debe respetar el sistema de seguridad existente y ampliarlo donde sea necesario:

- autorización en servidor para cada herramienta;
- aislamiento real por organización en las consultas, tareas, cachés, archivos y resultados;
- propagación de identidad y alcance hasta los workers;
- validación de propiedad de los recursos;
- límites de frecuencia y consumo;
- protección ante prompt injection en documentos y archivos;
- separación de instrucciones del sistema y contenido recuperado;
- validación estricta de archivos, argumentos y salidas;
- secretos fuera del contexto del modelo;
- control de acceso a conversaciones y artefactos;
- registro y alertas de invocaciones inusuales.

El contenido de un archivo, norma, comentario, PDF o resultado externo se considera dato no confiable. Nunca puede conceder permisos ni sustituir las políticas del servidor.

## 9.4. Seguridad industrial

Si en el futuro se integra SCADA:

- iniciar con lectura de solo lectura;
- segmentar redes y credenciales;
- aplicar principios de mínimo privilegio;
- separar las funciones del agente de la lógica de control;
- exigir doble aprobación para acciones de escritura;
- comprobar el estado del sistema antes y después;
- mantener mecanismos de parada y procedimientos manuales;
- revisar los requisitos aplicables de ciberseguridad industrial, incluida IEC 62443 según el alcance;
- someter la integración a revisión especializada.

Un agente LLM no debe estar en el lazo de control determinista de una bomba o válvula.

## 9.5. Observabilidad y operación

F23 debe contemplar también el ciclo de vida del agente:

- latencia por modelo y herramienta;
- errores de invocación;
- tareas iniciadas, terminadas y fallidas;
- profundidad de colas;
- tokens y costo por organización;
- respuestas sin fuente;
- acciones rechazadas por permisos;
- aprobaciones y cancelaciones;
- calidad de recuperación documental;
- evaluación periódica de respuestas;
- incidentes de seguridad;
- degradación del proveedor o modelo.

El cliente debe poder saber cuándo el agente está disponible, qué capacidades tiene, qué modelo utiliza y qué datos envía fuera de su infraestructura.

## 9.6. Portabilidad

La pasarela de modelos y el almacenamiento de conocimiento deben respetar la estrategia de F20 y F21:

- mismo núcleo de producto;
- configuración por entorno;
- secretos gestionados fuera del código;
- backend de modelos intercambiable;
- posibilidad de despliegue privado;
- modo degradado cuando un proveedor externo no está disponible;
- capacidad de exportar datos, historiales y artefactos según el contrato;
- ninguna integración exclusiva que impida instalación local.

La elección entre proveedor externo y modelo local debe hacerse con pruebas comparables de calidad, latencia, costo, privacidad y operación.

## 9.7. Experiencia de usuario

La experiencia del agente debe ser coherente con F24:

- panel persistente, pero no invasivo;
- acceso contextual desde mapa y módulos;
- estados de ejecución claros;
- fuentes visibles y navegables;
- separación visual entre dato, cálculo, estimación y recomendación;
- acciones pendientes de aprobación claramente identificadas;
- artefactos que se abren en el módulo correspondiente;
- accesibilidad WCAG 2.1 AA;
- funcionamiento con teclado y lectores de pantalla;
- respeto por movimiento reducido;
- no mostrar animaciones como sustituto de progreso real.

---

# 10. Propuesta de evolución del Plan Maestro después de M2

Esta sección es una propuesta de reordenamiento. No debe sustituir automáticamente las fases actuales: primero se debe revisar el estado real de M2, la verificación local, los dependientes y los contratos del primer piloto.

## 10.1. Principio de planificación

El objetivo no es terminar un conjunto de features aisladas. El objetivo es alcanzar un **candidato de producto 1.0 listo para un piloto controlado**.

Se recomienda organizar el trabajo en tres líneas coordinadas:

- **Producto e ingeniería hidráulica:** completar los flujos que usa el operador.
- **Agente y conocimiento colombiano:** convertir las capacidades de Aquality en herramientas y procesos supervisados.
- **Preparación empresarial:** seguridad, normativa, instalación, soporte, rendimiento y operación.

Cada línea debe tener hitos verificables y dependencias explícitas.

## 10.2. Orden macro propuesto

| Orden | Bloque | Resultado esperado | Condición |
|---|---|---|---|
| 0 | Cierre M2 | F24b, verificación del PC y fusión a main por el usuario | Según `1.3 del Plan Maestro |
| 0.5 | **F29 — investigación integral del ecosistema** | evaluación de los 17 proyectos, código, arquitectura, flujos, datos, licencias y patrones reutilizables; informe y decisiones recomendadas | después de M2; antes de adoptar o incorporar cualquier componente externo; puede ejecutarse en paralelo con planificación no dependiente de estas decisiones |
| 1 | Definición del producto 1.0 y F28a | alcance, arquitectura del agente, flujos, permisos y contratos | antes de implementar el agente; utilizar las conclusiones de F29 cuando afecten al diseño |
| 2 | F14, F16 y F15 | analítica útil, calibración y detección con condiciones reales claramente delimitadas | datos de referencia y telemetría |
| 3 | F17 | modelo real, campaña de campo, calibración y error documentado | convenio y acceso a datos |
| 4 | F22 — base colombiana | normativa versionada, privacidad, accesibilidad y reportes confirmados | revisión de especialistas |
| 5 | F23 — calidad de producto | observabilidad, seguridad, rendimiento, cobertura y documentación | continuo y completo antes del piloto |
| 6 | F28b–F28e | agente integrado, herramientas, flujos supervisados y evaluaciones | servicios y permisos estables |
| 7 | F20 | instalación, actualización, operación y restauración en el entorno objetivo | infraestructura definida |
| 8 | F21a | primer despliegue cloud si el piloto o contrato lo requiere | proveedor decidido por necesidad real |
| 9 | Puerta de preparación para piloto | producto funcional, validado, instalable y operable | todos los criterios de salida cumplidos |
| 10 | Piloto controlado | validación en operación real, adopción, resultados y valor económico | convenio con operador |
| 11 | F21b / F18 / F19 | segundo proveedor, SCADA y escalado temporal según demanda | decisión basada en el piloto y contratos |

Este orden permite empezar a diseñar el agente inmediatamente después de M2, construirlo en paralelo con los servicios que necesita y no iniciar el piloto hasta que el producto tenga suficiente madurez.

## 10.3. F28 — Agente Aquality integrado

Se propone introducir una nueva familia de fases después de M2. La numeración F28 es tentativa y debe confirmarse al actualizar el Plan Maestro.

### F28a — Arquitectura, contratos y diseño funcional del agente

**Objetivo:** definir la manera en que el agente utilizará Aquality sin duplicar la lógica de negocio ni debilitar permisos.

**Por qué se necesita:** comenzar con prompts y una interfaz de chat produciría una integración acoplada, difícil de probar y peligrosa de ampliar. Primero se necesita definir las herramientas, la identidad, la autorización, el contexto y el registro de acciones.

**Alcance propuesto:**

- Casos de uso prioritarios y perfiles de usuario.
- Mapa de capacidades existentes que serán herramientas.
- Catálogo inicial de herramientas y contratos tipados.
- Matriz de permisos por rol, organización y red.
- Clasificación de operaciones de solo lectura, no destructivas, reversibles y de aprobación.
- Modelo de contexto de sesión y expediente.
- Política de fuentes y evidencia.
- Niveles A0–A4 de autonomía.
- Arquitectura de pasarela de modelos.
- Requisitos para instalación privada y funcionamiento sin Internet.
- Modelo de amenazas y casos de prompt injection.
- Política de memoria y retención.
- Estrategia de evaluaciones automáticas del agente.
- ADR que documenten las decisiones que cambien arquitectura.

**Fuera de alcance:** agente autónomo completo, acceso SQL directo, escritura SCADA, múltiples agentes independientes o memoria global no delimitada.

**Hecho cuando:**

- todos los casos de uso iniciales tienen flujo, permisos y resultado esperado;
- cada herramienta tiene contrato, dueño, autorización y pruebas previstas;
- se conoce cómo se registran y auditan las acciones;
- existe una decisión documentada sobre modelos externos y locales;
- la arquitectura no depende de un único proveedor de LLM.

### F28b — Fundamento técnico y experiencia nativa

**Objetivo:** construir el plano de ejecución del agente como componente real de Aquality.

**Alcance propuesto:**

- interfaz contextual dentro de Aquality;
- servicio de orquestación en backend;
- pasarela de modelos con configuración por entorno;
- sesiones, conversaciones y ejecuciones delimitadas por organización;
- catálogo de herramientas registrado y versionado;
- validación de argumentos y salidas;
- comprobación de permisos en servidor;
- seguimiento de tareas largas con Celery;
- gestión de timeout, cancelación, reintentos e idempotencia;
- registro de uso, costo y latencia;
- presentación de fuentes y artefactos;
- pruebas de aislamiento y seguridad;
- modo de indisponibilidad del proveedor;
- configuración de límites por organización y usuario.

**Hecho cuando:**

- un usuario autorizado puede iniciar una interacción contextual;
- el agente puede consultar una herramienta de solo lectura;
- un usuario sin permiso no puede acceder a un recurso por medio del agente;
- no hay cruce de datos entre organizaciones;
- tareas largas conservan estado y pueden consultarse;
- los errores se muestran sin inventar resultados;
- las ejecuciones quedan registradas y son reproducibles hasta donde lo permitan los proveedores.

### F28c — Conocimiento colombiano y recuperación de evidencia

**Objetivo:** conectar al agente con conocimiento nacional e institucional gobernado.

**Alcance propuesto:**

- registro documental con fuente, versión, fecha, ámbito y estado;
- extracción y segmentación de documentos;
- búsqueda por palabras clave y recuperación semántica;
- vínculo entre cada regla operativa y el artículo o criterio que la sustenta;
- clasificación de norma, criterio profesional, procedimiento interno y recomendación;
- filtro por vigencia, jurisdicción, tipo de entidad y aplicabilidad;
- vista previa de fuentes y citas dentro de la interfaz;
- revisión humana para incorporar nuevas reglas;
- protección contra instrucciones maliciosas dentro de documentos;
- permisos por organización para manuales y documentos internos.

**Hecho cuando:**

- el agente responde preguntas de un conjunto de evaluación usando fuentes correctas;
- cada afirmación normativa relevante muestra su referencia;
- los documentos vencidos o no aplicables se identifican;
- una fuente no revisada no se convierte silenciosamente en regla de producción;
- las consultas de una organización no recuperan documentos privados de otra.

### F28d — Flujos de ingeniería supervisados

**Objetivo:** permitir que el agente coordine actividades completas utilizando los módulos existentes.

**Prioridad de flujos:**

1. investigar presión baja;
2. analizar cierres y alternativas;
3. preparar campañas de campo;
4. apoyar calibración;
5. explicar alertas de telemetría;
6. preparar auditorías y borradores;
7. preparar informes gerenciales y regulatorios;
8. analizar calidad del catastro.

**Alcance propuesto:**

- planes de ejecución legibles antes de iniciar tareas relevantes;
- herramientas de dominio con resultados estructurados;
- encadenamiento limitado por políticas;
- revisión y aprobación de artefactos;
- trazabilidad entre conversación, herramienta, tarea y reporte;
- reanudación de trabajos;
- estados de éxito parcial y error;
- cancelación;
- comparación de resultados antes y después;
- vínculo desde la conversación a mapa y módulo.

**Hecho cuando:**

- los flujos seleccionados se ejecutan de extremo a extremo;
- los resultados pueden abrirse en los módulos responsables;
- cada conclusión importante conserva fuentes y supuestos;
- las aprobaciones se registran;
- los casos de error, datos faltantes y falta de permisos están probados.

### F28e — Evaluación, seguridad y confiabilidad del agente

**Objetivo:** demostrar que el agente es suficientemente consistente y seguro para ser utilizado con datos reales de un operador.

**Alcance propuesto:**

- conjunto de preguntas y tareas de referencia escrito por dominio;
- casos de respuesta correcta, respuesta insuficiente y abstención;
- evaluación de selección de herramientas;
- evaluación de argumentos;
- evaluación de citas y recuperación;
- evaluación de permisos;
- pruebas de prompt injection;
- pruebas de aislamiento entre organizaciones;
- pruebas de repetición e idempotencia;
- pruebas de cancelación y errores de proveedor;
- límites de costo, latencia y consumo;
- revisión de respuestas hidráulicas por comparación con los servicios deterministas;
- revisión de conclusiones normativas por responsables;
- evaluación de usabilidad con usuarios internos;
- regresión de comportamiento por versión de modelo y prompt.

**Hecho cuando:**

- se publican métricas y umbrales de aceptación por flujo;
- las herramientas privilegiadas no se pueden invocar sin autorización;
- los casos críticos de alucinación, fuga de datos y ejecución duplicada están cubiertos;
- las respuestas pueden abstenerse cuando la evidencia es insuficiente;
- cada versión puede compararse con la evaluación anterior;
- un cambio de modelo no se despliega sin evaluación.

### F28f — Autonomía operativa limitada

**Objetivo:** permitir que el agente coordine procesos recurrentes de manera proactiva y dentro de políticas explícitas.

**Alcance condicionado:**

- investigar alertas nuevas;
- preparar reportes recurrentes;
- detectar datos faltantes;
- proponer campañas de medición;
- ejecutar análisis programados de solo lectura;
- agrupar y priorizar tareas;
- avisar de vencimientos o condiciones de revisión;
- preparar acciones para aprobación.

No se incluye escritura automática a SCADA ni aprobación autónoma de modelos o dictámenes.

**Hecho cuando:**

- cada ejecución tiene una política, un alcance y un presupuesto;
- existe un mecanismo de pausa y revocación;
- el usuario conoce qué tareas corre el agente;
- las acciones están registradas;
- hay pruebas de fallos y límites de frecuencia;
- el operador puede desactivar la autonomía sin perder acceso al resto de Aquality.

### F28g — Optimización y especialización avanzada

Solo después de evaluar el uso real se considerarán:

- agentes especializados separados;
- planificación de tareas más complejas;
- memoria institucional ampliada;
- modelos especializados o ajustados;
- ejecución local acelerada;
- flujos interorganizacionales;
- capacidades multimodales sobre planos, imágenes o documentos;
- recomendaciones proactivas de mantenimiento.

Estas funciones no deben formar parte del primer hito por novedad tecnológica. Deben entrar cuando haya evidencia de valor y un caso de uso medible.

---

# 11. Cómo integrar F14–F23 con F28

El agente debe construirse mientras maduran los módulos, no después de que todos queden congelados. Para evitar bloquear el trabajo, cada módulo debe publicar contratos estables y estados explícitos.

| Fase actual | Relación con el agente | Recomendación |
|---|---|---|
| F14 — pronóstico | herramienta de pronóstico con métricas y periodo evaluado | conservar; publicar resultados estructurados |
| F15 — fugas | herramienta de investigación de anomalías | conservar; solo con telemetría y evidencias |
| F16 — calibración | herramienta de comparación y análisis de candidato | conservar; separar preparar de aprobar |
| F17 — datos reales | base de evaluación técnica y contexto real del agente | tratar como prioridad de producto y puerta prepiloto |
| F18 — SCADA | fuente futura de eventos y, eventualmente, control | lectura primero; escritura fuera del alcance inicial |
| F19 — TimescaleDB | soporte para series de alta frecuencia | decidir por volumen y necesidad real |
| F20 — instalación local | modo privado de la plataforma y agente | prepiloto si ese será el entorno del operador |
| F21a — primer proveedor cloud | despliegue SaaS inicial | realizar si el piloto o el contrato lo requiere |
| F21b — segundo proveedor cloud | portabilidad adicional | puede ir después del primer piloto si no es requisito contractual |
| F22 — cumplimiento colombiano | base legal y operativa del conocimiento | adelantar los fundamentos que afecten datos y agente |
| F23 — calidad continua | observabilidad y evaluación del agente | ampliar el alcance desde el diseño de F28 |
| F24 — diseño | interfaz nativa del agente | aprovechar el lenguaje visual establecido |

## 11.1. Qué partes de F22 deben existir antes del piloto

Como mínimo:

- inventario y clasificación de datos personales;
- finalidades, base contractual y política de tratamiento aplicable;
- aviso y mecanismos de atención de derechos cuando correspondan;
- retención y eliminación;
- separación de datos por organización;
- control de acceso a conversaciones y artefactos;
- definición de qué datos pueden salir a un proveedor externo;
- accesibilidad de flujos críticos;
- revisión de obligaciones sectoriales aplicables;
- revisión profesional de referencias normativas que generen conclusiones.

La revisión jurídica debe confirmar qué obligaciones aplican al proveedor, al operador y a la entidad pública, porque no todas son idénticas.

## 11.2. Qué partes de F23 deben adelantarse

La observabilidad y seguridad no deben dejarse para el cierre. Desde el inicio de F28 deben existir:

- identificador de interacción;
- identificador de ejecución;
- vínculo con tareas Celery;
- logs estructurados;
- métricas de uso y fallo;
- trazas de herramientas;
- evaluación de respuestas;
- auditoría;
- límites de consumo;
- escaneo de dependencias e imágenes;
- pruebas de carga.

La prueba de carga de 50.000 nodos propuesta en F23 debe mantenerse como prueba de capacidad de plataforma. No sustituye las pruebas con los tamaños de red y el hardware del operador piloto.

---

# 12. Definición del producto inicial casi final

Para evitar que «pensar en grande» se convierta en alcance infinito, se recomienda clasificar el producto 1.0 por prioridades.

## 12.1. Capacidades indispensables para el producto 1.0

### Plataforma e ingeniería

- autenticación, roles y aislamiento por organización;
- administración de usuarios;
- importación universal de redes con informe previo;
- control de versiones del modelo;
- mapas, activos, sectores y cartografía;
- simulación hidráulica;
- análisis de cierres;
- escenarios;
- telemetría y visualización cuando existan datos;
- auditoría de diseños;
- visitas y mediciones de campo;
- calibración;
- alertas;
- balance y calidad según disponibilidad de datos;
- reportes;
- bitácora y trazabilidad;
- respaldo y restauración;
- documentación y manuales;
- monitoreo y soporte;
- instalación reproducible.

### Agente

- interfaz contextual;
- consultas sobre redes y resultados;
- recuperación documental;
- consulta de normativa versionada;
- herramientas de análisis hidráulico;
- seguimiento de tareas;
- explicación de alertas;
- preparación de visitas;
- elaboración de borradores e informes;
- aprobación humana;
- citas y referencias;
- historial de acciones;
- evaluaciones automatizadas;
- controles de seguridad y costos.

### Calidad empresarial

- pruebas automatizadas;
- pruebas hidráulicas;
- E2E;
- pruebas de aislamiento;
- accesibilidad;
- rendimiento;
- gestión de secretos;
- políticas de datos;
- instalación y actualización;
- restauración ensayada;
- manuales de operación y administración;
- capacitación inicial;
- procedimiento de incidentes.

## 12.2. Capacidades condicionales, no bloqueantes salvo contrato

- escritura SCADA;
- control físico automatizado;
- TimescaleDB para grandes volúmenes de telemetría;
- segundo proveedor de nube antes de demostrar el primero;
- Kubernetes;
- enjambres de agentes;
- entrenamiento o ajuste fino de modelos propios;
- automatizaciones que cambien estados operativos sin aprobación.

Estas capacidades pueden desarrollarse sin rediseñar el núcleo, siempre que los contratos y la arquitectura hayan previsto su incorporación.

## 12.3. Diferencia entre producto casi final y alcance infinito

Un producto casi final debe resolver de punta a punta los problemas elegidos. No necesita incorporar todas las integraciones posibles.

El criterio es: **no dejar incompleto el flujo que se va a vender, pero tampoco construir una integración sin comprador, datos, contrato o necesidad operativa demostrada**.

---

# 13. Puerta de preparación para el piloto

El piloto debe empezar cuando Aquality pueda operar con seriedad en un entorno delimitado. Se propone la siguiente lista de salida.

## 13.1. Producto funcional

- [ ] Los módulos que forman parte del alcance 1.0 están implementados.
- [ ] Los flujos principales se completan sin instrucciones manuales del desarrollador.
- [ ] Los estados vacíos, errores y falta de datos son honestos.
- [ ] La interfaz y los manuales están en español de Colombia.
- [ ] El agente opera desde el contexto de los módulos.
- [ ] Los resultados del agente se abren en los módulos correspondientes.
- [ ] Los artefactos se pueden revisar y aprobar.
- [ ] La demostración usa redes y datos autorizados y correctamente rotulados.

## 13.2. Ingeniería y datos

- [ ] El modelo real del operador está incorporado mediante autorización formal.
- [ ] El CRS y las transformaciones están documentados.
- [ ] Se conoce la calidad y procedencia del catastro.
- [ ] La campaña de medición está documentada.
- [ ] La calibración se compara con mediciones reales.
- [ ] El error del modelo está documentado.
- [ ] Se distinguen datos medidos, importados, simulados, estimados y pronosticados.
- [ ] Se han probado escenarios hidráulicos representativos.
- [ ] Los resultados tienen revisión de un profesional competente.

## 13.3. Agente

- [ ] Las herramientas están versionadas y tienen permisos de servidor.
- [ ] No existe acceso SQL o shell arbitrario para el agente.
- [ ] No hay cruce de datos entre organizaciones.
- [ ] Las fuentes y versiones se muestran.
- [ ] El agente se abstiene ante evidencia insuficiente.
- [ ] Los flujos prioritarios tienen evaluación de referencia.
- [ ] Las acciones protegidas requieren aprobación.
- [ ] Las tareas largas se rastrean y pueden cancelarse cuando proceda.
- [ ] Los costos y límites de consumo son medibles.
- [ ] El proveedor de modelos y el manejo de datos están definidos contractualmente.

## 13.4. Seguridad, cumplimiento y operación

- [ ] No existen vulnerabilidades críticas o altas sin tratamiento aprobado.
- [ ] Los controles de acceso y RLS están probados.
- [ ] Las políticas y avisos aplicables están publicados.
- [ ] Las reglas colombianas están verificadas por las personas responsables.
- [ ] La accesibilidad de los flujos críticos está comprobada.
- [ ] Los respaldos se restauran en un entorno separado.
- [ ] La actualización de versión está ensayada.
- [ ] El sistema tiene monitoreo y alertas.
- [ ] Existe un procedimiento de soporte e incidentes.
- [ ] La instalación en el entorno objetivo está documentada.
- [ ] Existe un responsable técnico y un responsable funcional durante el piloto.

## 13.5. Criterio de aprobación de la puerta

No se debe iniciar el piloto externo con defectos críticos de seguridad, integridad de datos o cálculos hidráulicos, ni con funciones centrales que no puedan completarse.

Los riesgos residuales no críticos deben estar escritos, tener responsable, mitigación y aceptación explícita. La decisión de salida debe ser conjunta entre responsable del producto, responsable técnico y representante del operador.

---

# 14. El piloto: qué debe validar y qué no

## 14.1. El piloto no será el MVP

Cuando inicie el piloto, el producto debe contar ya con una línea base funcional. El piloto debe validar:

- compatibilidad con el entorno del operador;
- calidad y disponibilidad de datos reales;
- desempeño en el tamaño y complejidad de sus redes;
- utilidad real de los flujos del agente;
- reducción de tiempos de análisis y preparación;
- facilidad de adopción;
- calidad de los reportes;
- necesidades de integración;
- requisitos de soporte;
- valor económico y disposición de pago.

No debe ser el primer lugar donde se descubre que no hay control de acceso, no existe un respaldo, el mapa no funciona o el agente puede consultar datos de otra organización.

## 14.2. Alcance controlado del primer piloto

Se recomienda seleccionar:

- un operador o entidad;
- una organización;
- una o pocas redes con alcance definido;
- un conjunto de usuarios y roles;
- uno o dos problemas operativos cuantificables;
- flujos del agente que puedan evaluarse;
- un periodo y una línea base;
- un acuerdo de tratamiento, uso y propiedad de datos.

La selección debe depender del acceso real a datos, la voluntad de colaboración y el problema con mayor valor, no solamente de la disponibilidad de una demostración.

## 14.3. Indicadores para evaluar el piloto

| Dimensión | Indicador |
|---|---|
| Hidráulica | error entre presión simulada y medida, por zona y periodo |
| Datos | completitud, validez, antigüedad y cobertura de activos |
| Operación | tiempo para investigar una alerta o analizar un cierre |
| Campo | porcentaje de mediciones completadas y útiles |
| Agente | tasa de tareas completadas correctamente |
| Agente | selección correcta de herramientas y calidad de argumentos |
| Seguridad | intentos no autorizados bloqueados y ausencia de fuga entre organizaciones |
| Uso | usuarios activos y frecuencia de uso de flujos concretos |
| Negocio | horas ahorradas, costo del proceso y disposición de pago |
| Plataforma | disponibilidad, latencia, fallos y tiempo de recuperación |
| Adopción | tareas que los usuarios pueden completar sin asistencia del desarrollador |

Los objetivos numéricos deben acordarse antes del piloto con el operador. No deben inventarse resultados después de observar los datos.

## 14.4. Resultado esperado

Al finalizar el piloto debe existir una decisión fundamentada:

- convertir a contrato y ampliar el despliegue;
- corregir brechas concretas y repetir una fase delimitada;
- ajustar el segmento o el problema;
- detener una capacidad que no demuestra valor.

Un piloto exitoso no significa que el agente tenga autonomía total. Significa que la plataforma entrega valor medible, se integra en el trabajo del operador y puede mantenerse de forma segura.

---

# 15. Riesgos principales y mitigaciones

| Riesgo | Por qué importa | Mitigación |
|---|---|---|
| Sobreingeniería del agente | se puede gastar en infraestructura conversacional que no mejora el trabajo | construir un orquestador y herramientas concretas; medir valor por flujo |
| Código generado sin revisión | la IA acelera errores tanto como implementaciones correctas | pruebas, revisión, CI, análisis estático y aceptación por responsable |
| Alucinación hidráulica | una respuesta convincente puede inducir una mala decisión | cálculos deterministas, procedencia, incertidumbre y abstención |
| Normativa incorrecta o desactualizada | puede producir dictámenes o recomendaciones erróneas | fuente oficial, versiones, revisión responsable y pruebas |
| Fuga entre operadores | información de redes e infraestructura es sensible | RLS, autorización por herramienta, pruebas adversariales y auditoría |
| Dependencia de proveedor de IA | cambios de precio, disponibilidad o privacidad | pasarela de modelos y opción privada/local evaluada |
| Costos variables del agente | conversaciones y ejecuciones pueden disparar consumo | presupuestos por organización, caché segura, límites y métricas |
| Latencia | un flujo puede requerir varias llamadas y simulaciones | Celery, estados, paralelismo controlado y UX de progreso real |
| Automatización incorrecta | una operación puede afectar el servicio | autonomía progresiva, aprobaciones y separación de SCADA |
| Datos reales insuficientes | el agente puede amplificar las limitaciones del gemelo | F17, N0–N3, control de calidad y mensajes de abstención |
| Alcance indefinido | el producto nunca llega a piloto | alcance 1.0, capacidades condicionales y puerta de salida |
| Piloto usado como desarrollo | se perjudica la confianza del operador | producto funcional y pruebas internas antes del piloto |

---

# 16. Cómo aprovechar Codex y otras IA durante el desarrollo

La IA debe formar parte del proceso de ingeniería de Aquality, no ser una excusa para relajar sus estándares.

## 16.1. Trabajo apropiado para agentes de desarrollo

- implementar tareas delimitadas a partir de contratos claros;
- crear pruebas para servicios y herramientas;
- actualizar documentación y diagramas;
- detectar acoplamientos y duplicación;
- preparar migraciones con revisión humana;
- construir evaluaciones de agente;
- revisar accesibilidad;
- analizar logs y errores;
- comparar resultados de pruebas;
- automatizar verificaciones repetitivas;
- proponer mejoras de rendimiento.

## 16.2. Trabajo que debe conservar aprobación humana

- definir una regla hidráulica;
- interpretar una obligación normativa;
- decidir que un modelo representa la red real;
- aprobar una calibración;
- firmar un dictamen profesional;
- decidir el nivel de riesgo aceptable;
- autorizar acceso a datos de un cliente;
- habilitar escritura hacia sistemas operacionales;
- aprobar una migración destructiva o un cambio de seguridad.

## 16.3. Contrato para tareas asistidas por IA

Toda tarea técnica debe incluir:

- objetivo y alcance;
- archivos y módulos permitidos;
- dependencias;
- comportamiento esperado;
- casos límite;
- pruebas requeridas;
- restricciones de arquitectura;
- definición de terminado;
- documentación a actualizar.

El agente de desarrollo no debe decidir por su cuenta que una fase está terminada. Debe aportar evidencia de pruebas y cambios, y una persona o proceso de aceptación debe comprobarla.

## 16.4. Medición de productividad real

Conviene medir:

- tiempo desde especificación hasta integración;
- porcentaje de tareas que pasan CI a la primera;
- defectos encontrados en revisión;
- defectos posteriores a integración;
- tiempo invertido en corrección;
- cobertura de pruebas útiles;
- costo de modelos y herramientas;
- mantenimiento producido por decisiones de implementación;
- tiempo de revisión humana.

La métrica no es líneas de código generadas ni cantidad de commits. Es capacidad funcional entregada con calidad sostenible.

---

# 17. Decisiones que deberían convertirse en ADR

Una vez aprobada esta propuesta y antes de implementar F28, se recomienda preparar ADR independientes para:

1. **Agente como componente nativo de Aquality:** responsabilidades y límites.
2. **Pasarela de modelos:** proveedores, selección, despliegue privado y comportamiento sin conexión.
3. **Catálogo de herramientas:** contratos, versionamiento, permisos e idempotencia.
4. **Identidad y contexto:** propagación de usuario, organización, red y expediente.
5. **Memoria y recuperación:** separación por organización, fuentes, retención y revocación.
6. **Aprobación de acciones:** niveles de autonomía y operaciones protegidas.
7. **Auditoría del agente:** eventos, artefactos, trazas y protección de datos.
8. **Evaluación de agentes:** corpus de pruebas, umbrales, regresión y cambios de modelos.
9. **Conocimiento normativo colombiano:** registro, vigencia, revisión y trazabilidad.
10. **Despliegue privado de IA:** compatibilidad con F20 y opciones externas/locales.

No se deben crear los diez ADR por adelantado sin decisiones concretas. Cada uno se escribe cuando exista suficiente información para tomar y justificar una decisión.

---

# 18. Definición de terminado para la nueva visión

La visión de plataforma agéntica no se considera implementada cuando hay una caja de chat que responde. Se considera alcanzada la primera entrega cuando:

- el agente está integrado en la interfaz y comparte el contexto de Aquality;
- comprende el usuario, la organización, la red, el modelo y el módulo activo;
- utiliza un catálogo limitado y versionado de herramientas de dominio;
- no puede saltarse los permisos del backend;
- puede completar varios flujos de ingeniería de principio a fin;
- sigue tareas largas y recupera resultados;
- distingue datos reales, simulaciones, estimaciones e hipótesis;
- enlaza fuentes y evidencia;
- consulta conocimiento colombiano versionado;
- prepara artefactos dentro de los módulos de Aquality;
- solicita aprobación para las operaciones protegidas;
- registra cada ejecución y resultado;
- supera pruebas de aislamiento, seguridad, hidráulica y evaluación;
- tiene límites de costos y una configuración de modelo operable;
- puede funcionar en la modalidad de despliegue acordada;
- dispone de manuales y soporte;
- demuestra utilidad con usuarios representativos.

La definición de terminado debe aplicarse por flujo, no como una afirmación general de que «la IA funciona».

---

# 19. Recomendación final

Se recomienda adoptar la siguiente dirección después de M2:

1. **No comenzar el piloto con una plataforma a medio hacer.** Preparar primero un candidato 1.0 funcional, integrado, seguro, documentado y operable.
2. **No esperar a que F14–F23 estén todas cerradas para diseñar el agente.** Iniciar F28a inmediatamente después de M2 y desarrollar las capacidades del agente en paralelo con la maduración de los módulos.
3. **Usar la IA para ampliar la ambición del producto**, no para saltarse ingeniería, revisión, pruebas o responsabilidad profesional.
4. **Priorizar los flujos que resuelven trabajo real:** investigación hidráulica, cierres, campo, calibración, auditoría y reportes.
5. **Integrar Colombia en el núcleo del producto:** normas versionadas, contexto territorial, reglas verificadas, formatos y procedimientos del sector.
6. **Mantener autonomía gradual:** consultas, análisis y borradores primero; ejecución supervisada después; ninguna actuación física autónoma como requisito del producto inicial.
7. **Hacer F17 antes de la puerta del piloto** para demostrar que el gemelo representa razonablemente la red real dentro de un error medido y conocido.
8. **Completar F20 para el entorno de despliegue elegido** y ejecutar F21a solo cuando el modelo comercial y el contrato justifiquen la nube.
9. **Mantener F18 y F19 condicionadas** a la demanda real de integración y volumen de telemetría.
10. **Medir el valor antes de ampliar el alcance:** el producto debe ahorrar tiempo, mejorar decisiones, elevar trazabilidad o reducir costos en procesos que el operador reconoce.

La visión no es reducir Aquality a un prototipo para comprobar si gusta. Es construir una plataforma de ingeniería seria, con una arquitectura capaz de incorporar un agente como operador digital supervisado y especializado en el sector colombiano.

**El piloto debe ser la primera validación externa de un producto que ya funciona; no la primera oportunidad de terminarlo.**

---

# 20. Referencias internas para revisar al actualizar el Plan Maestro

Este documento se elaboró a partir de la documentación existente en la rama F24b y debe leerse junto con:

- `docs/proximos-pasos/PLAN_MAESTRO.md` — estado, dependencias, decisiones y fases F14–F24.
- `docs/horizonte/ROADMAP_EVOLUCION.md` — evolución y decisiones de despliegue.
- `PRODUCT.md` — definición actual del producto y sus restricciones.
- `docs/arquitectura/README.md` — contexto, contenedores y componentes.
- `docs/adr/README.md` — decisiones de arquitectura aceptadas.
- `docs/operacion/` — instalación, respaldo y operación, según las guías disponibles.
- `DESIGN.md` — sistema visual y accesibilidad.
- `docs/piloto/` — material y guion del piloto actual.

## Nota de gobernanza

Esta propuesta se incorpora en F24b para que sea revisada al cerrar M2. **No altera el estado de las fases, no declara F28 aprobada, no modifica el orden vigente ni autoriza comenzar un despliegue o una integración con sistemas de un operador.**

Después de M2, el usuario debe decidir si se adopta total o parcialmente. Si se aprueba, el Plan Maestro se actualiza en una fase propia, con dependencias, alcance, criterios de aceptación, decisiones ADR y estado verificable. Hasta entonces, `PLAN_MAESTRO.md` sigue siendo la fuente de verdad operativa.


---

# 21. Plan de ejecución comercial y de producto: Aquality 1.0 + GovTech

> Propósito: convertir la visión en capacidades, entregables, cuentas objetivo, decisiones y tareas concretas que puedan ser ejecutadas por el equipo o por agentes de desarrollo e investigación.
>
> Regla: ninguna capacidad nueva se aprueba solo porque sea técnicamente atractiva. Debe estar asociada a un actor comprador, un problema verificable, un flujo de trabajo, un resultado medible y un responsable.

## 21.1. Arquitectura de producto y líneas comerciales

Aquality debe conservar un único núcleo tecnológico y ofrecer tres soluciones:

1. **Aquality Utility:** gestión técnica y operativa para prestadores.
2. **Aquality Territorio:** planeación, diagnóstico, seguimiento y evidencia para departamentos, gestores PDA y municipios.
3. **Aquality Ingeniería:** herramientas para consultores, diseñadores e interventores.

El agente es transversal. Cambia herramientas, permisos, fuentes y contexto según la organización y el rol. No crear tres productos independientes ni tres agentes con bases de datos separadas sin necesidad demostrada.

~~~mermaid
flowchart TB
    U[Usuarios y organizaciones] --> UI[Interfaz Aquality]
    UI --> AG[Agente Aquality]
    UI --> UT[Aquality Utility]
    UI --> TE[Aquality Territorio]
    UI --> IN[Aquality Ingeniería]
    AG --> OR[Orquestador y políticas]
    OR --> TO[Catálogo de herramientas]
    TO --> HY[Servicios hidráulicos]
    TO --> GIS[GIS y activos]
    TO --> PR[Proyectos, contratos y evidencias]
    TO --> NO[Normativa y procedimientos]
    TO --> RE[Reportes y analítica]
    HY --> DB[(Núcleo de datos y PostGIS)]
    GIS --> DB
    PR --> DB
    NO --> KB[(Conocimiento versionado)]
    RE --> DB
    OR --> AU[Auditoría, permisos y aprobaciones]
~~~

### Componentes comunes

- Identidad, organizaciones, roles y permisos.
- Redes, activos, sistemas, territorios y geometrías.
- Modelos, simulaciones y resultados hidráulicos.
- Evidencias, documentos, versiones y trazabilidad.
- Catálogo de herramientas y ejecución del agente.
- Auditoría, aprobaciones, notificaciones y reportes.
- Administración, instalación, observabilidad y seguridad.

### Componentes específicos

| Solución | Contexto y flujos | Límite |
|---|---|---|
| Utility | operación, presión, caudal, sectores, pérdidas, campo, calibración y telemetría | no convertirse en SCADA ni ERP del prestador |
| Territorio | municipios, sistemas rurales, cartera de proyectos, contratos, hitos, interventoría y resultados | no duplicar SINAS, SECOP ni ERP financiero público |
| Ingeniería | expedientes, diseños, cálculos, auditorías, versiones y entregables | no sustituir firma ni responsabilidad profesional |

**Justificación:** compartir el núcleo reduce costos de desarrollo y mantenimiento. Separar contextos evita que una alcaldía vea información operativa privada de un prestador o que un contratista tenga permisos de supervisor público.

---

# 22. Mapa comercial de Colombia: segmentos, territorios y cuentas objetivo

## 22.1. Naturaleza del mapa

La siguiente priorización es una hipótesis de prospección, no un censo de compradores ni una afirmación de presupuesto disponible. Una brecha de agua no demuestra capacidad de compra.

Cada cuenta debe verificarse en RUPS, SINAS, SECOP II, PAA, presupuesto, PGEI/PAEI, Plan de Desarrollo, web institucional y entrevistas. Registrar fecha y fuente de cada dato.

### Señales oficiales para orientar la prospección

- SINAS tiene como objeto planear, priorizar y monitorear proyectos de inversión en infraestructura de agua y saneamiento: https://sinas.minvivienda.gov.co/
- Sus módulos oficiales incluyen planeación estratégica, gestión de inversión, gestión de programas y proyectos, monitoreo y evaluación y gestión de infraestructura geográfica: https://ventanilla.minvivienda.gov.co/es/viceministerio-de-agua-y-saneamiento-basico/sinas-sistema-de-inversiones-en-agua-potable-y-saneamiento-basico
- Los PDA armonizan recursos, regionalización y sostenibilidad de la prestación. Sus instrumentos incluyen PGEI, PAEI, aseguramiento, gestión social, ambiental y del riesgo: https://minvivienda.gov.co/viceministerio-de-agua-y-saneamiento-basico-planes-departamentales-de-agua
- El monitoreo SGP-APSB 2025 reporta brechas rurales y diferencias entre municipios. Utilizarlo para orientar investigación, no para inferir capacidad de pago: https://ventanilla.minvivienda.gov.co/sites/default/files/2026-07/informe-nacional-monitoreo-sgp-apsb-2025_16072026.pdf
- El boletín RUPS de Superservicios de octubre de 2025 permite identificar prestadores y categorías; depurar por servicio, municipio, tamaño, estado y duplicados: https://www.superservicios.gov.co/sites/default/files/2025-12/Caracteristicas-de-los-prestadores-de-servicios-publicos-domiciliarios-de-AAA-a-30-de-octubre-2025.pdf
- SINAS identifica interoperabilidad con SUI y GESPROY-SGR. No asumir APIs públicas sin verificar documentación técnica y autorización: https://sinas.minvivienda.gov.co/

## 22.2. Segmentos y unidad de venta

| Segmento | Unidad de venta | Usuario principal | Comprador económico | Solución |
|---|---|---|---|---|
| Prestador grande/mediano | empresa o área de prestación | dirección técnica y operación | gerencia / dirección financiera | Utility |
| Prestador pequeño | agrupación o esquema regional | operador y equipo técnico | gestor regional / alcaldía / PDA según competencias | Utility compartido |
| Gestor PDA | departamento y municipios vinculados | equipo PDA y aseguramiento | gerente / estructura competente | Territorio |
| Gobernación | programa departamental | planeación e infraestructura | ordenador del gasto / dependencia competente | Territorio regional |
| Alcaldía | municipio | planeación, infraestructura y servicios públicos | ordenador del gasto / secretaría competente | Territorio municipal |
| Consultora/interventoría | firma o proyecto | ingenieros y directores de proyecto | gerente / director de contrato | Ingeniería |
| Entidad nacional | programa o entidad | equipo sectorial y de información | dependencia competente | Territorio / interoperabilidad |

## 22.3. Priorización territorial inicial

La prioridad combina brechas sectoriales, posibilidad de agregación mediante PDA, encaje hidráulico/GIS y posibilidad de obtener una referencia. Los niveles son hipótesis que deben validarse con datos y entrevistas.

| Prioridad | Región / departamentos | Razón para investigar | Primer comprador a identificar | Solución |
|---|---|---|---|---|
| P0 | Córdoba | cercanía operativa, conocimiento local y posibilidad de primer caso | Aguas de Córdoba S.A. E.S.P. (gestor PDA documentado), Gobernación, alcaldías y prestadores | Utility + Territorio |
| P1 | Sucre, Bolívar, Magdalena, La Guajira | investigar brechas rurales, saneamiento, continuidad e infraestructura por municipio | gestores PDA, gobernaciones y prestadores ancla | Territorio + Utility |
| P1 | Chocó, Cauca, Nariño | dispersión territorial y brechas rurales; posible solución regional | gestores PDA, gobernaciones y prestadores | Territorio |
| P1 | Antioquia | escala y diversidad de prestadores; oportunidad de consultoras y operadores | prestadores medianos/grandes, Gobernación y gestores | Utility + Ingeniería |
| P2 | Cundinamarca, Boyacá, Santander, Valle del Cauca y Eje Cafetero | ecosistemas de prestadores, consultoría y capacidad técnica | empresas de servicios públicos, gobernaciones y consultoras | Utility + Ingeniería |
| P2 | Caquetá, Putumayo, Guaviare, Meta, Casanare, Amazonas, Guainía, Vaupés y Vichada | sistemas dispersos, conectividad y sostenibilidad; posible compra agregada | gestores, gobernaciones y programas regionales | Territorio compartido |

P0 y P1 indican orden de investigación, no clasificación oficial de necesidad o presupuesto. Priorizar municipios y sistemas concretos con evidencia.

~~~mermaid
flowchart TD
    CO[Colombia: mercado APSB]
    CO --> CAR[Caribe]
    CO --> PAC[Pacífico]
    CO --> AND[Andina]
    CO --> ORI[Orinoquía y Amazonía]
    CAR --> C0[Córdoba: primera referencia]
    CAR --> C1[Sucre, Bolívar, Magdalena, La Guajira]
    PAC --> P1[Chocó, Cauca, Nariño]
    AND --> A1[Antioquia]
    AND --> A2[Cundinamarca, Boyacá, Santander, Valle y Eje Cafetero]
    ORI --> O1[Meta, Casanare, Caquetá, Putumayo y Amazonía]
    C0 --> PDA[Gestor PDA + Gobernación + municipios + prestadores]
    C1 --> PDA
    P1 --> PDA
    A1 --> OPS[Operadores y consultoras]
    A2 --> OPS
    O1 --> PDA
~~~

## 22.4. Primera lista de cuentas: Córdoba

Córdoba debe ser el primer territorio de investigación y prospección para reducir costos de desplazamiento, aprovechar conocimiento local y construir una referencia replicable. Esto no implica asumir acceso comercial o institucional.

| Cuenta candidata | Tipo | Problema que investigar | Producto de entrada | Validación obligatoria |
|---|---|---|---|---|
| Aguas de Córdoba S.A. E.S.P. | gestor PDA | diagnóstico regional, cartera de proyectos, aseguramiento, seguimiento y evidencia | Territorio | confirmar estructura, contratación, PGEI/PAEI vigente y necesidad prioritaria |
| Gobernación de Córdoba | entidad territorial | seguimiento departamental y priorización de inversiones | Territorio | identificar dependencia, competencia, presupuesto y proceso |
| Alcaldía de Cereté | municipio | catastro, diagnóstico, inundación/drenaje donde aplique, proyectos y seguimiento | Territorio / Utility según prestador | identificar prestador, activos, proyectos y responsable |
| Alcaldía de Montería | municipio | planeación de infraestructura y seguimiento de proyectos | Territorio | identificar dependencia, sistemas y proyectos |
| Alcaldías de Ciénaga de Oro, Sahagún y San Carlos | municipios | diagnóstico de sistemas, activos, necesidades y proyectos | Territorio | validar datos, gestor, prestador y capacidad de compra |
| Prestadores activos en RUPS de Cereté, Montería y municipios priorizados | operadores | pérdidas, presión, catastro, modelo y operación | Utility | confirmar razón social, actividad y área de prestación |
| Consultoras e interventorías con contratos APSB en Córdoba | firmas | auditoría, diseños, evidencia de obra e informes | Ingeniería | identificar procesos SECOP y adjudicatarios vigentes |

Aguas de Córdoba S.A. E.S.P. aparece como gestor del PDA de Córdoba en documentación sectorial oficial. Confirmar vigencia, representante y situación contractual antes de cualquier acercamiento: https://www.minvivienda.gov.co/sites/default/files/documentos/informe-cgr-cdvsb-012-2024-ac-aef-apsb-cordoba_0.pdf

No inventar nombres de prestadores, gerentes, funcionarios, presupuestos ni contactos. Completar la lista desde RUPS vigente y fuentes institucionales.

## 22.5. Cuentas ancla por departamento

Investigar cinco tipos de cuenta en cada departamento:

1. Gobernación: dependencia responsable de agua, infraestructura, planeación o servicios públicos.
2. Gestor PDA: razón social, naturaleza jurídica, municipios vinculados, gerente vigente, PGEI/PAEI y proyectos.
3. Prestador ancla: uno o dos operadores con escala, datos y capacidad técnica.
4. Municipios asociados: tres a cinco con necesidades verificables.
5. Consultora/interventoría: firma con experiencia reciente en proyectos APSB.

Meta inicial: cartera de 30–50 cuentas investigadas, no envío masivo de mensajes.

---

# 23. Sistema de inteligencia comercial: qué investigar y cómo priorizar

## 23.1. Fuentes de investigación

| Fuente | Datos que extraer | Uso |
|---|---|---|
| RUPS / Superservicios | prestadores, servicios, municipios, tamaño y estado | identificar operadores |
| SINAS / MinVivienda | iniciativas, proyectos, necesidades, metas, reportes y gestores | identificar demanda pública |
| SUI | indicadores reportados por prestadores y entidades | detectar brechas y calidad de datos |
| SECOP II | procesos, contratos, objetos, presupuestos, adjudicatarios y cronogramas | identificar compras y aliados |
| Planes de Desarrollo | metas y programas de agua y saneamiento | vincular con prioridades |
| PGEI / PAEI de PDA | inversiones, componentes, cronogramas y municipios | encontrar comprador regional |
| SGP-APSB | monitoreo, uso de recursos e indicadores | priorizar asistencia técnica |
| DNP / SGR / GESPROY | proyectos financiados con regalías y ejecución | localizar proyectos y actores |
| POT y gestión del riesgo | expansión, amenazas, inundaciones y ordenamiento | detectar casos GIS/hidráulicos |
| Informes de gestión | resultados, brechas, proyectos y compromisos | preparar propuesta |

Priorizar descargas públicas, portales oficiales, formatos autorizados y solicitudes institucionales. No utilizar credenciales ajenas ni automatizar accesos contrarios a condiciones de uso.

## 23.2. Registro CRM obligatorio por cuenta

Cada cuenta debe registrar:

- ID, nombre legal y tipo de entidad.
- NIT cuando sea dato público pertinente.
- Departamento y municipios atendidos.
- Sitio web oficial y fuente de verificación.
- Gestor PDA y relación institucional.
- Prestadores asociados.
- Suscriptores o tamaño, solo si está verificado.
- Sistemas y activos conocidos.
- Proyectos APSB vigentes.
- Necesidades identificadas y evidencia.
- Indicadores disponibles y sus fechas.
- Presupuesto identificado y vigencia.
- Plan anual de adquisiciones.
- Procesos SECOP relacionados.
- Contratistas e interventores.
- Dependencia responsable y cargo comprador.
- Contacto institucional público.
- Solución propuesta y caso de uso.
- Madurez de datos y capacidad de compra.
- Ruta contractual posible.
- Competidores y sistemas actuales.
- Próximo paso, responsable y fecha.
- Estado de relación y confianza de la información.

## 23.3. Puntuación de oportunidad

Puntuar de 0 a 100:

| Factor | Peso |
|---|---:|
| Problema técnico y evidencia | 20 |
| Encaje con Aquality 1.0 | 15 |
| Capacidad de compra y presupuesto | 15 |
| Acceso a datos e implementación | 15 |
| Comprador y patrocinador identificados | 10 |
| Ruta contractual viable | 10 |
| Replicación regional | 10 |
| Ventana temporal de compra | 5 |
| **Total** | **100** |

- 80–100: cuenta prioritaria para propuesta formal.
- 60–79: descubrimiento y validación.
- 40–59: mantener en investigación.
- Menos de 40: no invertir tiempo comercial significativo.

Una variable desconocida no se puntúa como favorable. Registrar «sin información» y reducir la confianza de la puntuación.

~~~mermaid
flowchart LR
    S[Cuenta identificada] --> R[Investigación de fuentes]
    R --> D[Problema confirmado]
    D --> B[Comprador y presupuesto]
    B --> C[Descubrimiento técnico]
    C --> P[Propuesta y alcance]
    P --> K[Ruta contractual]
    K --> V[Contrato o piloto pagado]
    V --> I[Implementación]
    I --> M[Medición de resultados]
    M --> N[Renovación y expansión]
~~~

No calificar como oportunidad una entidad que solo mostró interés en una demostración. Se requiere problema, responsable, ruta de compra y siguiente acción.

---

# 24. Qué debe construirse para Aquality Territorio

La línea GovTech debe gestionar un ciclo de vida técnico que conecte territorio, infraestructura, inversión y evidencia.

## 24.1. Módulos Territorio

| Módulo | Capacidades mínimas | Resultado |
|---|---|---|
| Catálogo territorial | departamentos, municipios, veredas, centros poblados, áreas de prestación y geometría | contexto espacial |
| Registro de sistemas | acueductos, alcantarillados, soluciones rurales, plantas, tanques, estaciones y fuentes | inventario |
| Catastro de activos | geometría, atributos, estado, fecha, fuente, precisión y evidencia | activos trazables |
| Diagnóstico | brechas, riesgos, cobertura, continuidad, calidad y completitud | diagnóstico por sistema |
| Cartera de proyectos | problema, alternativa, localización, población, costo estimado, etapa y responsable | cartera priorizada |
| Seguimiento de proyectos | contrato, hitos, cronograma, avance reportado, evidencia y alertas | seguimiento técnico |
| Visitas y evidencia | formularios, geolocalización, fotos, documentos, mediciones y autoría | evidencia de campo |
| Interventoría técnica | diseños, cantidades, cambios, pruebas, no conformidades y entregables | expediente técnico |
| Recepción y as-built | activos entregados, planos, coordenadas, pruebas y transferencia al prestador | catastro actualizado |
| Indicadores y reportes | metas, indicadores, fuentes, periodo y metodología | reportes verificables |
| Agente territorial | consulta, análisis, priorización explicable y preparación documental | asistencia al equipo |

## 24.2. Modelo de datos territorial mínimo

Crear entidades de dominio con identificadores, historial, permisos y relaciones. No almacenar todo en un único JSON o documentos sin estructura.

- Territory: departamento, municipio, vereda, centro poblado y geometría.
- ServiceProvider: prestador, identificación, servicios, áreas de prestación y fuente RUPS.
- WaterSystem: sistema de acueducto, alcantarillado, saneamiento o solución rural.
- Asset: activo, tipo, geometría, atributos, estado, fuente y precisión.
- Project: necesidad, alternativa, objetivo, población beneficiaria, etapa y localización.
- Contract: proceso, contrato, objeto, valor, plazo, contratista, interventor y fuente pública.
- ProjectMilestone: hito, fecha planeada, fecha real, estado y responsable.
- Evidence: archivo, fotografía, acta, medición, ubicación, autor, fecha y hash.
- FieldVisit: visita, equipo, puntos, hallazgos, mediciones y evidencias.
- TechnicalReview: revisión, profesional responsable, hallazgos y decisión.
- FundingSource: fuente, vigencia, valor y condiciones de uso.
- Indicator: nombre, definición, unidad, fórmula, periodo, fuente y confianza.
- NormativeSource: norma, artículo, vigencia, ámbito, revisión y fuente oficial.
- AgentRun: usuario, organización, objetivo, herramientas, resultados, aprobaciones y trazas.

Cada entidad debe soportar procedencia, versionamiento y permisos. Datos públicos y datos operativos sensibles deben clasificarse por separado.

## 24.3. Flujo de proyecto público

~~~mermaid
flowchart TD
    N[Necesidad territorial] --> D[Diagnóstico técnico y evidencia]
    D --> A[Alternativas]
    A --> P[Priorización y cartera]
    P --> F[Formulación y estructuración]
    F --> E[Evaluación y viabilización por autoridad competente]
    E --> C[Contratación en sistema oficial]
    C --> O[Ejecución de obra]
    O --> S[Supervisión e interventoría]
    S --> R[Pruebas y recibo]
    R --> AS[As-built y actualización del catastro]
    AS --> T[Transferencia al prestador]
    T --> M[Seguimiento del servicio]
    AG[Agente Aquality] -. asiste con evidencia .-> D
    AG -. prepara análisis .-> A
    AG -. revisa consistencia .-> P
    AG -. organiza documentos .-> F
    AG -. analiza evidencias .-> S
    AG -. prepara expediente .-> R
    AG -. verifica trazabilidad .-> AS
~~~

Aquality acompaña y documenta el proceso; no sustituye competencias de formulación, evaluación, viabilización, contratación, supervisión o aprobación de la entidad.

## 24.4. Seguimiento de obra: especificación mínima

Construir seguimiento físico y técnico, no una plataforma de contratación pública.

Debe permitir:

- relacionar proyecto con contrato y localización;
- asociar tramos, activos y frentes de obra;
- registrar hitos y cronograma base;
- separar avance reportado de avance verificado;
- adjuntar actas, fotografías y mediciones georreferenciadas;
- registrar cantidades, pruebas y no conformidades;
- comparar diseños aprobados con cambios documentados;
- registrar interventor, supervisor y responsable de cada evidencia;
- generar alertas por retrasos, evidencia faltante y discrepancias;
- preparar informes;
- conservar historial de cambios y aprobaciones.

No calcular «avance físico real» solo a partir de fotografías o texto del contratista. La regla de medición debe estar definida por el contrato y validada por supervisor/interventor.

## 24.5. Priorización de inversiones: especificación mínima

Soportar criterios configurables y aprobados por la entidad:

- población beneficiaria;
- brecha de cobertura;
- continuidad y calidad;
- riesgo sanitario y ambiental;
- vulnerabilidad territorial;
- condición y criticidad de activos;
- madurez de estudios y diseños;
- disponibilidad de predios y permisos;
- costo de ciclo de vida;
- sostenibilidad operativa;
- posibilidad de financiación;
- articulación con PGEI, PAEI, planes de desarrollo y otros instrumentos.

El resultado debe ser una matriz de criterios, pesos, fuentes, datos faltantes y escenarios. El agente puede explicar la clasificación y preparar alternativas, pero no asignar presupuesto ni sustituir al comité o autoridad competente.

---

# 25. Agente transversal: herramientas y casos de uso

## 25.1. Herramientas de dominio candidatas

| Herramienta | Entrada | Salida verificable | Permiso |
|---|---|---|---|
| get_territory_context | territorio / organización | contexto y fuentes | lectura |
| list_service_providers | municipio / servicio | prestadores verificados | lectura |
| get_water_system | sistema | ficha, activos y calidad | lectura |
| get_project_record | proyecto | estado, hitos, contrato y evidencia | lectura |
| compare_project_evidence | proyecto y periodo | discrepancias y faltantes | lectura/análisis |
| prepare_field_visit | sistema/proyecto/puntos | borrador de visita | crear borrador |
| run_hydraulic_scenario | red, modelo y escenario | resultado WNTR/EPANET | simulación |
| query_normative_source | tema, jurisdicción y fecha | fuente y artículos vigentes | lectura |
| rank_investment_options | proyectos y criterios aprobados | matriz explicable | análisis |
| draft_technical_report | expediente y fuentes | borrador de informe | crear borrador |
| create_review_task | hallazgo y responsable | tarea pendiente | crear tarea |
| export_official_format | conjunto validado | archivo estructurado | exportar |

Son contratos candidatos, no endpoints existentes. Ajustarlos a las convenciones del repositorio.

## 25.2. Casos de uso obligatorios del agente territorial

1. Resumir estado de proyectos de agua del municipio y mostrar fuentes.
2. Identificar proyectos sin evidencia georreferenciada reciente.
3. Comparar avance reportado y evidencia por frente de obra.
4. Preparar visita técnica para verificar activos entregados.
5. Priorizar alternativas con criterios aprobados.
6. Identificar información faltante para formular un proyecto.
7. Preparar borrador de informe para comité.
8. Relacionar contrato con activos y sistemas que debe entregar.
9. Detectar diferencias entre diseño aprobado y as-built recibido.
10. Preparar paquete de actualización catastral y transferencia al prestador.

Cada caso debe tener dataset de prueba, resultado esperado, fuentes, permisos, límites y criterio de aceptación.

## 25.3. Límites del agente territorial

- No certificar viabilidad de proyectos.
- No declarar cumplimiento legal sin regla y revisión.
- No modificar presupuestos ni asignar recursos.
- No adjudicar contratos ni evaluar proponentes autónomamente.
- No aprobar cuentas, actas o pagos.
- No reemplazar supervisión o interventoría.
- No firmar documentos profesionales.
- No alterar datos oficiales de SINAS, SUI, SECOP o GESPROY.
- No presentar evidencia no verificada como prueba de ejecución.
- No crear rankings opacos de municipios o comunidades.

---

# 26. Interoperabilidad con sistemas oficiales

Aquality debe ser una capa complementaria y especializada. No construir un clon de SINAS, SUI, SECOP II ni GESPROY-SGR.

| Sistema | Relación prevista | Qué construir | Restricción |
|---|---|---|---|
| SINAS | proyectos, necesidades, metas e infraestructura | importación/exportación autorizada, mapeo y conciliación | no asumir API ni escribir sin autorización |
| SUI | prestadores e indicadores | conectores de lectura o carga de archivos oficiales | conservar fuente, periodo y corte |
| SECOP II | procesos, contratos y documentos públicos | consulta y vinculación del expediente | no ejecutar acciones de contratación |
| GESPROY-SGR | proyectos financiados con regalías | intercambio autorizado y referencias | no duplicar reporte oficial |
| Datos Abiertos | conjuntos territoriales y sectoriales | ingestión con metadatos, licencia y fecha | respetar licencias y calidad |
| GIS oficiales | límites y cartografía base | conectores de capas y metadatos | registrar CRS, fuente y vigencia |

### Patrón de adaptadores

Cada adaptador debe registrar origen, responsable, método de acceso, licencia, fecha de actualización, formato, esquema, mapeo, CRS, unidades, validaciones, errores, deduplicación, procedencia y política de actualización.

~~~mermaid
flowchart LR
    EXT[Fuentes oficiales: SINAS / SUI / SECOP / SGR / GIS] --> AD[Adaptadores]
    AD --> VAL[Validación y normalización]
    VAL --> PR[Procedencia, licencia y fecha]
    PR --> CORE[Núcleo Aquality]
    CORE --> UI[Utility / Territorio / Ingeniería]
    CORE --> AG[Agente]
    CORE --> EXP[Exportación autorizada]
    EXP --> EXT
~~~

No diseñar sincronización bidireccional hasta confirmar que el sistema fuente ofrece mecanismo y autorización. El primer alcance debe ser consulta, importación y exportación de formatos permitidos.

---

# 27. Preparación GovTech y contratación pública

## 27.1. Paquete de contratación que debe existir

Preparar una carpeta técnica y comercial versionada:

- ficha del producto y alcance;
- arquitectura de referencia;
- requisitos de infraestructura;
- modalidad SaaS, nube privada o instalación local;
- matriz de responsabilidades proveedor/entidad;
- ficha de seguridad y privacidad;
- inventario de datos y flujos hacia proveedores de IA;
- política de tratamiento y acuerdos aplicables;
- SLA, disponibilidad, soporte y mantenimiento;
- continuidad, respaldo y restauración;
- implementación y cronograma;
- migración e interoperabilidad;
- manuales de usuario, administración y operación;
- capacitación;
- matriz de riesgos;
- metodología de aceptación;
- precios y estructura de costos;
- licenciamiento, propiedad intelectual y portabilidad;
- plan de salida y exportación;
- perfiles profesionales;
- referencias y resultados demostrables.

La documentación debe servir para estudios previos y análisis del sector de cada entidad. No redactar especificaciones restrictivas para direccionar contratación; describir resultados, requisitos y estándares verificables.

## 27.2. Ruta contractual por cuenta

1. Identificar naturaleza jurídica y régimen de contratación.
2. Identificar dependencia con la necesidad y ordenador del gasto.
3. Consultar Plan Anual de Adquisiciones y presupuesto.
4. Consultar procesos SECOP relacionados y contratos anteriores.
5. Identificar modalidad y requisitos con el equipo contractual.
6. Definir si se compra software, nube, implementación, consultoría o solución integral.
7. Identificar aliados e integradores sin simular experiencia o habilitación.
8. Preparar propuesta funcional, técnica y económica.
9. Participar en el proceso formal aplicable.
10. Documentar obligaciones, entregables, aceptación, propiedad de datos y soporte.

No asumir contratación directa por tratarse de software, innovación o IA. La modalidad la determina la entidad según régimen y hechos del proceso.

## 27.3. Seguridad y gobierno de IA pública

Revisar y aplicar el marco que corresponda a cada entidad, incluyendo:

- MSPI;
- lineamientos MinTIC de seguridad y privacidad para IA publicados en 2026;
- guía ética para IA en entidades públicas;
- Ley 1581 de 2012 y regulación complementaria;
- gestión de riesgos, incidentes, monitoreo y robustez;
- transparencia sobre el uso de IA;
- explicabilidad y revisión humana;
- protección de información reservada e infraestructura crítica.

Fuentes:
- https://www.mintic.gov.co/portal/715/w3-article-437197.html
- https://www.mintic.gov.co/portal/715/w3-article-425888.html
- https://gobiernodigital.mintic.gov.co/seguridadyprivacidad/portal/Estrategias/MSPI/
- https://www.colombiacompra.gov.co/secop/secop-ii

---

# 28. Plan de trabajo para construir y vender Aquality Territorio

Esta secuencia se activa después de que Aquality 1.0 Utility/Agent supere su puerta de preparación para piloto. El diseño de dominio y contratos puede iniciarse antes, pero no debe retrasar el producto base.

## T0 — Descubrimiento comercial y validación

**Objetivo:** verificar quién tiene el problema, presupuesto, autoridad y ruta de compra.

Tareas:
- construir base de 30–50 cuentas;
- descargar y depurar RUPS;
- consultar reportes SINAS y SGP-APSB;
- extraer proyectos y procesos SECOP por departamento;
- identificar gestores PDA vigentes;
- entrevistar usuarios técnicos y compradores;
- validar tres problemas prioritarios;
- documentar sistemas existentes y procesos manuales;
- identificar presupuesto y ventana de compra;
- elegir dos cuentas ancla.

Entregables:
- CRM con fuentes;
- mapa comercial versionado;
- matriz de necesidades;
- mapa de compradores;
- competidores y sustitutos;
- hipótesis de precio y contratación;
- problemas priorizados.

Criterio de salida:
- dos cuentas con problema, responsable y ruta de descubrimiento confirmados;
- una oportunidad territorial con comprador institucional identificado;
- no construir módulos sin evidencia de necesidad.

## T1 — Diseño funcional y modelo territorial

Tareas:
- definir roles de departamento, PDA, municipio, prestador, contratista, interventor y supervisor;
- definir segregación;
- definir entidades territorio, sistema, activo, proyecto, contrato, hito y evidencia;
- diseñar estados y flujos;
- definir exportaciones e integraciones;
- documentar permisos y aprobaciones;
- prototipar flujos críticos;
- elaborar ADR.

Entregables: especificación funcional, modelo ER, matriz de roles, contratos API, diagramas, prototipos y ADR aprobados.

## T2 — Núcleo territorial y catastro

Tareas:
- catálogo territorial;
- registro de prestadores y sistemas;
- importación de activos y redes;
- CRS y transformaciones documentadas;
- calidad, procedencia y versiones;
- documentos y evidencias;
- completitud y vacíos;
- diagnóstico básico por sistema.

Entregables: inventario territorial, mapa de sistemas, fichas de prestador/activo, informe de calidad e importador validado.

## T3 — Cartera y seguimiento de proyectos

Tareas:
- cartera de proyectos;
- relaciones entre proyectos, sistemas, activos y territorios;
- contratos e interventores;
- hitos, cronogramas y estados;
- evidencia de campo;
- comparación de avance reportado/verificado;
- cambios, pruebas y no conformidades;
- informes;
- cierre y as-built.

Entregables: cartera, seguimiento, expediente digital, visor geográfico, reportes e historial auditable.

## T4 — Agente territorial

Tareas:
- herramientas territoriales tipadas;
- recuperación de normas y documentos;
- diez casos de uso prioritarios;
- planes de ejecución legibles;
- borradores y matrices;
- aprobación de acciones protegidas;
- evaluaciones y regresión;
- pruebas de segregación.

Entregables: agente contextual, catálogo de herramientas, evaluaciones, matriz de permisos, bitácora y flujos de informe/priorización.

## T5 — Interoperabilidad y despliegue

Tareas:
- adaptadores priorizados;
- formatos y licencias;
- instalación, actualización y respaldo;
- integración con sistemas del cliente;
- soporte y SLA;
- capacitación;
- documentación;
- recuperación e incidentes.

Entregables: conectores, guía de interoperabilidad, paquete de instalación, manuales e informe de aceptación.

## T6 — Piloto territorial controlado

Alcance: un gestor PDA o departamento, dos o tres municipios, sistemas y proyectos delimitados, roles diferenciados, uno o dos flujos de agente y línea base acordada.

Medir:
- activos con información suficiente;
- tiempo de diagnóstico e informes;
- proyectos con evidencia geográfica;
- discrepancias entre avance reportado y verificado;
- tareas del agente correctas;
- horas ahorradas;
- adopción;
- costo de implementación y soporte;
- satisfacción y continuidad.

Criterio de salida: resultados medibles, aceptación institucional, costo conocido, ruta contractual de continuidad y decisión de ampliar/corregir/detener.

---

# 29. Qué construir primero, después y qué no construir

## P0 — necesario para primer caso GovTech

- CRM y mapa comercial con fuentes.
- Modelo territorial y registro de sistemas.
- Catastro georreferenciado con procedencia y calidad.
- Cartera de proyectos APSB.
- Relación entre proyecto, contrato, activos y territorio.
- Seguimiento físico y técnico.
- Evidencia georreferenciada de campo.
- Reportes y expedientes.
- Agente para consulta, análisis, visitas e informes.
- Roles, permisos, segregación y auditoría.
- Exportación y formatos abiertos.
- Paquete de contratación y seguridad.

## P1 — después de validar P0

- Adaptadores SINAS/SUI/SECOP/GESPROY según disponibilidad y autorización.
- Captura offline de campo.
- Saneamiento rural.
- Inventario de PTAR y sistemas no convencionales.
- Riesgo de inundación y drenaje pluvial.
- Comparación diseño/obra/as-built.
- Priorización multicriterio configurable.
- Portal público de transparencia con datos agregados y autorizados.

## P2 — no bloquear producto

- Analítica predictiva territorial avanzada.
- Simulación regional de múltiples municipios.
- Modelos especializados por infraestructura.
- Automatizaciones proactivas de cartera.
- Agentes especializados múltiples.
- Escritura a sistemas externos.
- Control operativo de infraestructura.

## No construir

- Clon de SINAS.
- Clon de SECOP II.
- ERP financiero público.
- Contabilidad, pagos o nómina.
- Motor autónomo de adjudicación.
- Firma o certificación profesional del agente.
- Portal que exponga detalles sensibles de infraestructura.
- Integraciones no autorizadas o scraping contrario a condiciones de uso.
- Plataforma genérica de gestión municipal fuera de agua y saneamiento.

**Justificación:** Aquality debe ganar por profundidad sectorial y por unir evidencia técnica con decisiones de infraestructura. Construir sistemas institucionales genéricos aumenta el alcance, el costo y diluye la diferenciación.

---

# 30. Indicadores de producto, mercado y negocio

## Mercado
- cuentas investigadas con fuente;
- cuentas con comprador identificado;
- oportunidades calificadas;
- reuniones de descubrimiento;
- propuestas;
- procesos SECOP relevantes;
- conversión por segmento;
- duración del ciclo de venta;
- costo de adquisición;
- ventas directas frente a alianzas.

## Utility
- redes incorporadas y calidad evaluada;
- modelos calibrados y nivel de confianza;
- escenarios ejecutados;
- tiempo de análisis;
- alertas investigadas;
- reportes utilizados;
- horas ahorradas;
- renovaciones y expansión.

## Territorio
- municipios y sistemas inventariados;
- activos con geometría y atributos válidos;
- proyectos vinculados a sistemas;
- proyectos con evidencia geográfica;
- hitos con soporte;
- discrepancias entre avance reportado y verificado;
- tiempo de informes;
- visitas registradas;
- activos recibidos y transferidos;
- cobertura de información.

## Agente
- éxito por flujo;
- selección correcta de herramientas;
- exactitud de argumentos;
- conclusiones con evidencia;
- abstenciones correctas;
- errores críticos;
- invocaciones bloqueadas por permisos;
- incidentes de privacidad;
- latencia;
- costo por tarea;
- tareas que requieren corrección humana.

## Finanzas
- ARR y MRR por solución;
- ingreso de implementación;
- margen bruto de software y servicios;
- infraestructura por cliente;
- costo de modelos por cliente;
- soporte;
- tiempo de implantación;
- renovación y expansión;
- concentración de ingresos públicos;
- cartera y tiempo de pago.

Cada indicador debe tener fórmula, unidad, fuente, periodo, responsable y objetivo. No utilizar cantidad de conversaciones o módulos como prueba de éxito comercial.

---

# 31. Plan comercial de 90 días

Este plan es investigación y validación comercial, no cronograma de desarrollo.

| Periodo | Actividades | Entregable |
|---|---|---|
| Días 1–15 | recopilar RUPS, SINAS, SGP-APSB, PDA, PGEI/PAEI, PAA y SECOP para Córdoba | base de cuentas Córdoba |
| Días 16–30 | identificar 10–15 cuentas, responsables, proyectos y problemas | CRM con evidencia |
| Días 31–45 | entrevistar usuarios técnicos y compradores; validar flujos y datos | mapa de necesidades |
| Días 46–60 | elegir caso Utility y Territorio; estimar costos y alcance | dos propuestas de descubrimiento |
| Días 61–75 | preparar demostraciones con datos autorizados y entregables concretos | demo orientada a problema |
| Días 76–90 | buscar piloto pagado o diagnóstico contratado y alianza de implementación | oportunidad formal |

No iniciar construcción completa de Territorio solo porque el mercado parezca grande. Validar qué módulo se compra primero y quién lo paga.

---

# 32. Reglas para agentes de IA y Codex que ejecuten este plan

1. Separar hechos oficiales, inferencias y supuestos.
2. Registrar fecha de consulta y URL de cada fuente.
3. No inventar entidades, funcionarios, presupuestos, contratos o contactos.
4. No tratar un registro RUPS como cliente único sin depuración.
5. No interpretar brecha social como capacidad de pago.
6. No asumir que un proceso SECOP es oportunidad abierta sin revisar estado y cronograma.
7. No afirmar que SINAS, SUI o SECOP exponen APIs sin comprobar documentación y autorización.
8. No diseñar integraciones antes de estudiar formatos, licencias y permisos.
9. No puntuar variables desconocidas como favorables.
10. No modificar PLAN_MAESTRO.md ni estados de fase sin aprobación explícita.
11. No crear módulos nuevos sin caso de uso y comprador.
12. Entregar evidencia, criterios de aceptación, riesgos y decisiones pendientes.

Cada tarea técnica debe incluir: ID, problema y usuario, resultado, evidencia, dependencias, entradas/salidas, permisos, pruebas, criterios de aceptación, fuera de alcance, documentación a actualizar, riesgos y decisión humana requerida.

---

# 33. Decisiones que deben tomarse después de M2

1. Confirmar Utility, Territorio e Ingeniería.
2. Confirmar aprobación y orden de F28.
3. Aprobar la puerta de preparación de Aquality 1.0.
4. Aprobar el alcance mínimo de Territorio.
5. Decidir si Córdoba será primer territorio de prospección.
6. Seleccionar primer caso Utility y primer caso GovTech.
7. Definir despliegue cloud, privado o híbrido.
8. Definir presupuesto y responsable de investigación comercial.
9. Aprobar límites de interoperabilidad y lista de no construcción.
10. Definir qué resultados habilitan el piloto externo.

No aprobar una fase por entusiasmo. Se aprueba cuando hay problema demostrado, usuario y comprador, datos accesibles, solución viable, alcance estimable, riesgos y permisos definidos, resultados medibles y criterio de aceptación.

---

# 34. Fuentes externas de referencia para el mapa comercial

Consultar de nuevo antes de cada ciclo de prospección porque datos, funcionarios, proyectos, gestores, procesos y presupuestos cambian.

- SINAS — MinVivienda: https://sinas.minvivienda.gov.co/
- Módulos y alcance SINAS: https://ventanilla.minvivienda.gov.co/es/viceministerio-de-agua-y-saneamiento-basico/sinas-sistema-de-inversiones-en-agua-potable-y-saneamiento-basico
- Planes Departamentales de Agua: https://minvivienda.gov.co/viceministerio-de-agua-y-saneamiento-basico-planes-departamentales-de-agua
- Boletín RUPS 2025 — Superservicios: https://www.superservicios.gov.co/sites/default/files/2025-12/Caracteristicas-de-los-prestadores-de-servicios-publicos-domiciliarios-de-AAA-a-30-de-octubre-2025.pdf
- Informe SGP-APSB 2025: https://ventanilla.minvivienda.gov.co/sites/default/files/2026-07/informe-nacional-monitoreo-sgp-apsb-2025_16072026.pdf
- SECOP II — Colombia Compra Eficiente: https://www.colombiacompra.gov.co/secop/secop-ii
- Datos Abiertos Colombia: https://www.datos.gov.co/
- Lineamientos seguridad y privacidad IA — MinTIC: https://www.mintic.gov.co/portal/715/w3-article-437197.html
- Guía ética IA entidades públicas — MinTIC: https://www.mintic.gov.co/portal/715/w3-article-425888.html
- Evidencia documental gestor PDA Córdoba: https://www.minvivienda.gov.co/sites/default/files/documentos/informe-cgr-cdvsb-012-2024-ac-aef-apsb-cordoba_0.pdf

Los informes RUPS, SGP-APSB y registros de proyectos corresponden a periodos específicos. Datos históricos de avance PDA no son presupuesto vigente. Verificar estado actual del gestor, PGEI/PAEI, Plan de Desarrollo, PAA, presupuesto y procesos.

---

# 35. Resultado que debe producir esta propuesta

El trabajo derivado de este documento debe producir:

1. **Aquality 1.0:** plataforma Utility/Agent estable, probada e instalable.
2. **Arquitectura F28:** agente integrado, herramientas, permisos, evaluaciones y autonomía controlada.
3. **Aquality Territorio:** módulo sectorial para sistemas, proyectos, contratos, evidencia y seguimiento.
4. **Aquality Ingeniería:** espacio de trabajo para consultores e interventores.
5. **Base comercial Colombia:** CRM de 30–50 cuentas verificadas y priorizadas.
6. **Mapa regional:** gestores PDA, gobernaciones, municipios, prestadores y consultoras.
7. **Paquete GovTech:** seguridad, privacidad, arquitectura, contratación, SLA, soporte y portabilidad.
8. **Conectores autorizados:** SINAS, SUI, SECOP, GESPROY y GIS según disponibilidad y permisos.
9. **Dos casos demostrables:** uno Utility y uno Territorio.
10. **Puerta de piloto:** producto funcional, evidencia, seguridad, aceptación y medición.
11. **Modelo económico:** precios, implementación, soporte, consumo IA, márgenes y renovación.
12. **Plan de expansión:** replicación regional basada en referencias y contratos.

La decisión de construir una capacidad debe rastrearse desde el problema del comprador hasta el módulo, la herramienta del agente, los datos necesarios, las pruebas y el indicador de valor.

**Prioridad: construir y vender una plataforma vertical de agua y saneamiento que funcione de extremo a extremo. El mapa comercial debe orientar qué se construye; el producto no debe obligar al mercado a adaptarse a funcionalidades que nadie ha pedido.**


---

# 36. Estrategia de convocatorias, financiación no dilutiva y aceleración

## 36.1. Objetivo

Aquality debe mantener una cartera permanente de convocatorias, aceleradoras, fondos de innovación, alianzas de investigación, retos de innovación pública y créditos tecnológicos. Estas oportunidades deben acelerar el producto, I+D+i, pilotos con prestadores y entidades territoriales, acceso a mercado y expansión WaterTech/GovTech.

**Fecha de referencia de esta revisión: 8 de diciembre de 2026.** La inclusión de un programa no significa que esté abierto hoy, que Aquality sea elegible ni que el apoyo sea dinero en efectivo. Cada edición tiene sus propios términos, beneficiarios, plazos, gastos elegibles, contrapartidas y obligaciones.

La función de esta cartera es convertir los programas en objetivos de preparación. No se debe desviar el roadmap para perseguir convocatorias sin encaje.

## 36.2. Clasificación de instrumentos

~~~mermaid
flowchart TD
    O[Oportunidades de financiación y aceleración] --> C[Capital semilla y cofinanciación]
    O --> A[Aceleración y acceso a mercado]
    O --> R[I+D+i y consorcios]
    O --> P[Pilotos y retos de innovación]
    O --> T[Créditos cloud y soporte técnico]
    O --> I[Financiación de infraestructura pública]
    C --> FE[Fondo Emprender / iNNpulsa]
    A --> AL[ALDEA / Apps.co / Imagine H2O]
    R --> SGR[SGR CTeI / Horizon Europe]
    P --> BID[BID Lab / CAF / retos GovTech]
    T --> CL[Google Cloud / Microsoft for Startups]
    I --> OXI[Obras por Impuestos / GCF / GEF]
~~~

| Instrumento | Beneficio posible | Acceso habitual |
|---|---|---|
| Capital semilla y cofinanciación | financiar actividades empresariales elegibles | empresa o beneficiario que cumple TDR |
| Aceleración | mentoría, conexiones, validación y preparación comercial | postulación directa |
| I+D+i | investigación, desarrollo y validación científica | alianza, consorcio y proyecto estructurado |
| Pilotos | acceso a cliente, sitio de prueba y posible apoyo económico/técnico | entidad adoptante y socio tecnológico |
| Créditos tecnológicos | nube, IA, datos y soporte de arquitectura | empresa elegible y verificación |
| Financiación de infraestructura | proyectos públicos de agua donde Aquality puede ser proveedor | entidad pública, contribuyente, agencia acreditada o ejecutor |

## 36.3. Programas de Colombia

### A. Capital semilla, aceleración y emprendimiento digital

| Programa | Encaje para Aquality | Objetivo concreto | Cautelas |
|---|---|---|---|
| Fondo Emprender — SENA | creación y puesta en marcha de empresa tecnológica | capital semilla condonable sujeto a metas y plan aprobado | verificar perfil de beneficiario, formación admitida, antigüedad, convocatoria, empleos y gastos. Un título universitario no garantiza elegibilidad |
| ALDEA / ALDEA+ — iNNpulsa | startup innovadora que requiere acelerar y conectar con mercado | mentoría, diagnóstico, expertos, conexiones y escalamiento | confirmar nombre vigente, edición, etapa, ventas y si existe convocatoria abierta. No asumir que ALDEA+ es una ventanilla permanente |
| Emprendimiento Digital — MinTIC / MinCIT / iNNpulsa | empresa con producto digital y potencial de escalamiento | acompañamiento, fortalecimiento comercial y recursos si la edición los contempla | verificar requisitos de constitución, ventas y validación. La edición Modelo de Negocio 2026 exigía producto validado y ventas mínimas; sus plazos publicados deben tratarse como históricos |
| Apps.co — MinTIC | validación de modelo y fortalecimiento de negocio digital | formación, mentoría, acompañamiento y rutas de crecimiento | no es capital semilla ni subvención directa. MinTIC aclara que el programa no entrega financiación directa |
| Centros ZASCA / Centros de Fortalecimiento Productivo — Tecnologías | apropiación tecnológica y productividad digital | asistencia técnica, capacidades empresariales y adopción tecnológica | no confundir con subvención libre para desarrollar software. Verificar territorio, cupos y perfil de MiPyme/unidad productiva |
| Colombia Productiva / iNNpulsa — sofisticación e innovación | sofisticación de producto, productividad y mejora tecnológica | convocatorias de cofinanciación o asistencia técnica que admitan empresas de software | comprobar operador, vigencia, contrapartida, tamaño empresarial y gastos elegibles. No asumir que existe una convocatoria permanente bajo el nombre histórico |
| ATENEA / Secretaría Distrital de Desarrollo Económico / Ruta Bogotá E | emprendimiento tecnológico, CTI y GovTech | programas distritales, retos y acompañamiento | elegibilidad territorial condicionada a Bogotá; confirmar domicilio, operación y población objetivo |
| SGR CTeI — Minciencias | gemelos digitales, analítica hídrica, IA, resiliencia y capacidades territoriales | proyecto de I+D+i con universidad, empresa, entidad territorial y actores exigidos | no es subvención individual para una startup. Exige alianza, demanda territorial, madurez tecnológica, presupuesto y reglas SGR |

Portales y fuentes:
- Fondo Emprender: https://www.sena.edu.co/empleabilidad/fondo-emprender
- Convocatorias iNNpulsa: https://convocatorias.innpulsacolombia.com/
- Emprendimiento Digital MinTIC: https://www.mintic.gov.co/portal/715/w3-article-433759.html
- Apps.co y preguntas frecuentes MinTIC: https://mintic.gov.co/portal/inicio/Atencion-y-Servicio-a-la-Ciudadania/Preguntas-frecuentes/
- ZASCA Tecnologías, ejemplo de oferta territorial: https://convocatorias.innpulsacolombia.com/convocatoria/zasca-tecnologias-arauca-2026-inscribete-150-cupos-disponibles-6iydow
- Minciencias: https://minciencias.gov.co/convocatorias
- ATENEA: https://www.agenciaatenea.gov.co/
- Bogotá, oportunidades de emprendimiento: https://bogota.gov.co/mi-ciudad/educacion/alcaldia-de-bogota-abre-millonaria-convocatoria-para-emprendedores

### B. Instrumentos para proyectos territoriales

| Instrumento | Encaje | Papel de Aquality | Límite |
|---|---|---|---|
| Obras por Impuestos — ART / sector agua | proyectos de agua y saneamiento en territorios elegibles | proveedor, consultor, integrador o ejecutor de componente digital aprobado | no es una subvención directa a Aquality; el contribuyente financia un proyecto elegible y se contrata según el mecanismo |
| PDA y proyectos departamentales | catastro, diagnóstico, seguimiento de obra y fortalecimiento institucional | proveedor de software, ingeniería o implementación | depende de presupuesto, competencia, estructuración y contratación |
| SGR inversión / CTeI | digitalización territorial, resiliencia hídrica e innovación | socio tecnológico de proyecto estructurado | financia proyectos aprobados, no una licencia comercial aislada |
| Cooperación climática | resiliencia, adaptación, cuencas, sistemas rurales | proveedor o socio técnico de un proyecto | normalmente canalizado por entidades públicas, agencias o consorcios |

Para Obras por Impuestos, identificar contribuyentes, estructuradores y entidades territoriales con proyectos elegibles. Ofrecer un componente presupuestable y medible —inventario georreferenciado, seguimiento de activos, evidencia de ejecución y transferencia as-built— dentro del proyecto. No asumir que el mecanismo financia el desarrollo general del SaaS.

Fuentes:
- ART, explicación del mecanismo: https://www.renovacionterritorio.gov.co/atencion-y-servicios-la-ciudadania/preguntas-y-respuestas-frecuentes
- MinVivienda: https://minvivienda.gov.co/

## 36.4. Programas y oportunidades internacionales

| Programa | Encaje para Aquality | Vía de acceso | Cautelas |
|---|---|---|---|
| BID Lab / BID | agua segura, resiliencia de prestadores, innovación pública y tecnología para servicios | retos específicos, alianza con prestador/municipio/empresa social o socio implementador | no hay una subvención universal abierta a cualquier startup. Revisar objeto y beneficiarios de cada llamada |
| CAF | seguridad hídrica, innovación pública, GovTech y transformación territorial | retos, innovación abierta y alianzas con gobiernos/proyectos | tratar como canal de asociación y proyectos, no como fondo permanente de libre postulación |
| World Bank — GWSP | evidencia, conocimiento, fortalecimiento institucional y operaciones de agua | socio técnico, proveedor o participante en proyectos y operaciones de país | es una plataforma de conocimiento, asistencia y apoyo a operaciones; no una subvención genérica directa para startups |
| Imagine H2O | encaje directo con WaterTech y comercialización de tecnología para agua | aceleradora, red de adoptantes, mentores, visibilidad y acceso a pilotos | abierta a startups globales según criterios publicados. Preparar producto, evidencia y disponibilidad para clientes del sector; verificar calendario de cohorte |
| TNC / Fondos de Agua | datos, sostenibilidad de cuencas y seguridad hídrica | alianza con Fondos de Agua, autoridades ambientales y operadores | no es una aceleradora general de SaaS; proponer caso concreto de datos, monitoreo o gestión de cuenca |
| Google.org Impact Challenge | IA para gobierno, ciencia, clima e impacto social según reto | postulación al reto temático correspondiente | elegibilidad variable; algunos retos favorecen entidades sin ánimo de lucro o consorcios. Separar Google.org de Google for Startups |
| Google for Startups Cloud Program | nube, datos, IA y despliegue | solicitud de créditos y soporte cloud | sujeto a etapa y requisitos. Créditos no son efectivo ni pagan nómina o ventas |
| Microsoft for Startups | Azure, IA, datos, arquitectura y acceso a recursos técnicos | postulación como empresa de software elegible | verificar constitución, propiedad del producto y límites. Los beneficios crecen según verificación y uso; no asumir monto máximo garantizado |
| UNDP Accelerator Labs | retos de innovación pública, resiliencia y servicios | alianza con laboratorio, ciudad, agencia o convocatoria específica | no es una subvención abierta permanente para startups |
| UN-Habitat | retos urbanos, servicios básicos, resiliencia y acceso a agua | alianza con ciudad, programa o convocatoria | requiere reto y programa activo; no asumir financiación directa |
| Green Climate Fund (GCF) | resiliencia hídrica, adaptación y monitoreo climático | socio de proyectos presentados por entidades acreditadas | propuestas canalizadas mediante entidades acreditadas; no es capital semilla directo |
| Global Environment Facility (GEF) | biodiversidad, aguas internacionales, clima y proyectos ambientales | socio técnico de agencia implementadora, gobierno u organización elegible | financia proyectos ambientales estructurados, no SaaS comercial directamente |
| Horizon Europe | gemelos digitales, IA, agua, clima, infraestructura y resiliencia | socio tecnológico en consorcio internacional | Colombia puede participar en la mayoría de convocatorias y puede ser elegible a financiación bajo reglas aplicables; cada topic define consorcio, actividades y presupuesto |

Fuentes:
- BID convocatorias: https://www.iadb.org/es/como-trabajar-juntos/convocatorias
- CAF: https://www.caf.com/
- GWSP: https://www.worldbank.org/en/programs/global-water-security-sanitation-partnership
- Imagine H2O: https://www.imagineh2o.org/accelerator/ y https://www.imagineh2o.org/apply/
- TNC: https://www.nature.org/
- Google.org: https://www.google.org/impact-challenges/
- Google Cloud Startups: https://cloud.google.com/startup
- Microsoft for Startups: https://www.microsoft.com/en-us/startups
- Elegibilidad Microsoft: https://learn.microsoft.com/en-us/azure/signups/startup-help
- UNDP Accelerator Labs: https://acceleratorlabs.undp.org/
- UN-Habitat: https://unhabitat.org/
- GCF entidades acreditadas: https://www.greenclimate.fund/partners/accredited-entities
- GEF: https://www.thegef.org/
- Horizon Europe y cooperación con América Latina: https://research-and-innovation.ec.europa.eu/strategy/strategy-research-and-innovation/europe-world/international-cooperation/regional-dialogues-and-international-organisations/latin-america-and-caribbean_en
- Portal Funding & Tenders: https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/home

## 36.5. Correcciones para evitar errores de elegibilidad

1. Apps.co: acompañamiento y validación; no presentarlo como capital semilla.
2. ZASCA: centros de fortalecimiento productivo y apropiación tecnológica; no asumir dinero libre para desarrollo de software.
3. Obras por Impuestos: mecanismo para financiar proyectos territoriales; Aquality podría ser proveedor o socio implementador, no beneficiario automático.
4. GWSP: plataforma de conocimiento, asistencia y apoyo a operaciones del Banco Mundial; no es una convocatoria genérica de subvenciones directas.
5. GCF y GEF: financiación canalizada mediante entidades y proyectos elegibles; no son capital semilla.
6. TNC / Fondos de Agua: oportunidad de alianza aplicada a cuencas, no necesariamente aceleradora ni fondo empresarial.
7. Google.org Impact Challenge: retos temáticos con elegibilidad variable. Google.org ofrece subvenciones de impacto; Google for Startups ofrece apoyo tecnológico/créditos.
8. Microsoft AI for Earth: no tratar el antiguo nombre como convocatoria vigente separada. Investigar Microsoft for Startups y programas ambientales que anuncie Microsoft.
9. Horizon Europe: participación internacional posible, pero depende del topic y consorcio. Verificar financiación para entidad colombiana en cada convocatoria.
10. ALDEA+: confirmar denominación, continuidad, operador y edición. Registrar ALDEA como línea de oportunidad, no como convocatoria abierta sin TDR.
11. Colombia Productiva: verificar quién opera la oferta vigente, ya que programas y nombres institucionales cambian.
12. ATENEA / Ruta Bogotá E: confirmar vínculo territorial y requisitos de Bogotá.

---

# 37. Expediente que Aquality debe preparar para postular

No esperar a que se abra una convocatoria para empezar a crear documentos. Mantener un paquete maestro actualizable.

## 37.1. Paquete institucional

- empresa constituida cuando el instrumento lo exija;
- RUT, NIT, Cámara de Comercio y representación legal;
- certificaciones tributarias, laborales y de seguridad social aplicables;
- estados financieros y certificaciones contables;
- estructura accionaria y beneficiarios finales cuando se soliciten;
- experiencia y contratos demostrables;
- hojas de vida y dedicación del equipo;
- titularidad del software y propiedad intelectual;
- declaraciones de conflictos, inhabilidades y sanciones;
- capacidad de contrapartida;
- políticas de datos, seguridad y cumplimiento.

No fabricar experiencia, ventas, empleos, clientes, cartas de intención ni certificaciones. Diferenciar prototipo, producto desplegado, piloto, contrato y venta.

## 37.2. Paquete técnico

- descripción de Utility, Territorio e Ingeniería;
- problema, usuarios y propuesta de valor;
- arquitectura y diagramas;
- demostración reproducible;
- APIs e interoperabilidad;
- arquitectura de IA, controles y evaluaciones;
- modelo de datos y procedencia;
- seguridad, privacidad y segregación;
- despliegue cloud/privado;
- pruebas y métricas;
- mantenimiento y soporte;
- madurez tecnológica (TRL cuando aplique);
- licencias de terceros y OSS;
- continuidad, respaldo y portabilidad.

## 37.3. Paquete de impacto

- línea base del sistema o territorio;
- problema cuantificado y fuente;
- población y prestadores beneficiarios;
- indicadores antes/después;
- reducción de tiempo de diagnóstico e informes;
- calidad y completitud catastral;
- trazabilidad de proyectos;
- detección de inconsistencias;
- beneficios de continuidad, pérdidas, energía o resiliencia solo cuando se midan;
- metodología de medición;
- cartas de interés o compromiso auténticas;
- sostenibilidad posterior a la financiación.

No afirmar que Aquality reduce pérdidas, mejora continuidad o evita inundaciones sin medición. En etapa temprana, presentarlo como hipótesis y objetivo de validación.

## 37.4. Paquete I+D+i

Preparar líneas de investigación separables:

1. Gemelo hidráulico calibrable con incertidumbre explícita.
2. Fusión de GIS, telemetría y datos de campo.
3. Detección de anomalías y pérdidas validada en sistemas reales.
4. Priorización de inversiones con criterios transparentes.
5. IA asistiva para expedientes, evidencia y seguimiento de infraestructura.
6. Resiliencia de sistemas ante sequía, inundación y eventos extremos.
7. Modelos interoperables para prestadores y territorios.

Cada línea requiere pregunta de investigación, estado del arte, hipótesis, metodología, datos, socio académico, plan de trabajo, presupuesto, TRL, resultados, transferencia y explotación comercial.

---

# 38. Gestión y puntuación de convocatorias

## 38.1. Puntuación sobre 100

| Criterio | Peso |
|---|---:|
| Elegibilidad legal e institucional confirmada | 20 |
| Encaje con producto y objetivo | 20 |
| Capacidad de cumplir entregables | 15 |
| Valor económico o estratégico neto | 15 |
| Tiempo y esfuerzo de postulación | 10 |
| Acceso a socio, cliente o territorio | 10 |
| Contrapartida y flujo de caja viables | 5 |
| Reutilización comercial de resultados | 5 |
| **Total** | **100** |

Si la elegibilidad no está confirmada, no tratar la oportunidad como lista. Si exige contrapartida sin flujo de caja, clasificar como no viable. No contar recursos como adjudicados hasta tener resolución y condiciones. Los créditos cloud no son ingresos ni efectivo.

## 38.2. Estados de seguimiento

- WATCHLIST: programa identificado, sin convocatoria aplicable confirmada.
- VERIFYING: comprobando TDR, elegibilidad y fechas.
- ELIGIBLE: requisitos preliminares confirmados documentalmente.
- PREPARING: expediente y propuesta en elaboración.
- SUBMITTED: postulación presentada y comprobante guardado.
- AWARDED: adjudicación formal verificada.
- REJECTED: no seleccionado o no elegible.
- CLOSED: convocatoria cerrada.
- PARTNER_REQUIRED: requiere consorcio, cliente, universidad, entidad pública o agencia acreditada.

No utilizar estado OPEN sin URL oficial, fechas, zona horaria y TDR vigentes.

## 38.3. Registro obligatorio por oportunidad

- nombre oficial, institución y operador;
- URL oficial y fecha de última revisión;
- estado, edición y fechas;
- país y territorio elegible;
- tipo de beneficiario;
- etapa, antigüedad, ventas, empleo o TRL requerido;
- actividades y costos elegibles;
- monto y cofinanciación solo si están documentados;
- contrapartida y flujo de caja;
- documentos;
- socio obligatorio;
- entregables y propiedad intelectual;
- obligaciones de sostenibilidad;
- responsable, puntuación y próxima acción;
- decisión de postular o descartar;
- fuente de cada dato.

## 38.4. Flujo de inteligencia

~~~mermaid
flowchart TD
    SRC[Fuentes oficiales] --> DISC[Detectar oportunidad]
    DISC --> TDR[Obtener TDR y anexos]
    TDR --> EL[Evaluar elegibilidad]
    EL -->|No cumple| NO[Descartar y documentar]
    EL -->|Falta socio| PART[Buscar universidad, entidad o cliente]
    EL -->|Cumple| SCORE[Puntuar oportunidad]
    PART --> SCORE
    SCORE -->|Baja prioridad| WATCH[Watchlist]
    SCORE -->|Prioridad aprobada| DOC[Preparar expediente]
    DOC --> REV[Revisión legal, técnica y financiera]
    REV --> SUB[Presentar postulación]
    SUB --> RES[Seguimiento]
    RES -->|Adjudicada| EXEC[Ejecutar y medir]
    RES -->|No adjudicada| LEARN[Registrar evaluación y mejorar]
~~~

## 38.5. Cadencia de vigilancia

- Semanal: SENA/Fondo Emprender, iNNpulsa, MinTIC, Minciencias, MinCIT, ATENEA y Secretaría de Desarrollo Económico de Bogotá.
- Quincenal: BID/BID Lab, CAF, Imagine H2O, Google for Startups y Microsoft for Startups.
- Mensual: Horizon Europe, GCF, GEF, GWSP, UNDP, UN-Habitat y TNC.
- Extraordinaria: cuando una entidad cliente o socio anuncie un reto de innovación relacionado con Aquality.

Vigilar convocatorias con fecha y TDR verificables, no simples noticias de política pública.

---

# 39. Cartera priorizada de objetivos

Esta secuencia orienta la preparación; no promete adjudicación.

## Prioridad inmediata: reducir costos y fortalecer producto

1. Microsoft for Startups: evaluar elegibilidad y solicitar créditos si Aquality cumple; no migrar arquitectura solo por recibirlos.
2. Google for Startups Cloud: evaluar créditos de nube e IA; evitar duplicar infraestructura.
3. Apps.co: buscar acompañamiento comercial y validación si hay cohorte adecuada; no presupuestar efectivo.
4. iNNpulsa / Emprendimiento Digital: preparar empresa, ventas y evidencia para próxima edición pertinente.
5. Fondo Emprender: confirmar perfil de beneficiario antes de formular plan.
6. ALDEA: comprobar ruta y convocatoria vigente.

## Prioridad alta: agua, mercado y pilotos

7. Imagine H2O: preparar caso de uso con operador, evidencia del producto y propuesta de piloto.
8. BID Lab / BID: vigilar retos de agua segura, resiliencia, servicios públicos e innovación subnacional; buscar entidad adoptante.
9. CAF: mapear programas de seguridad hídrica, innovación pública y proyectos territoriales.
10. ZASCA: evaluar acceso a centros y acompañamiento donde Aquality cumpla criterios.
11. ATENEA / Ruta Bogotá E: aplicar solo si se cumplen requisitos territoriales.
12. Colombia Productiva / iNNpulsa: revisar convocatorias de sofisticación que acepten software B2B.

## Prioridad I+D+i

13. Minciencias / SGR CTeI: formar consorcio con universidad, entidad territorial y prestador. Formular proyecto de gemelo hidráulico, resiliencia o IA aplicada a sistemas reales.
14. Horizon Europe: buscar consorcio europeo-latinoamericano y topics de agua, clima, digital twins, IA y resiliencia.
15. TNC / Fondos de Agua: proponer analítica geoespacial y seguimiento de cuencas con socio y caso concreto.
16. UNDP Accelerator Labs / UN-Habitat: identificar retos urbanos y de acceso a agua.
17. GWSP: acercarse a operaciones, equipos de agua del Banco Mundial y gobiernos cliente para participar como proveedor o socio técnico.

## Prioridad estratégica de largo plazo

18. Obras por Impuestos: identificar proyectos de agua en municipios elegibles y empresas contribuyentes.
19. GCF / GEF: desarrollar alianzas con entidades acreditadas y agencias implementadoras.
20. Google.org Impact Challenge: aplicar solo a retos cuya elegibilidad admita a Aquality o a su consorcio y cuyo objeto coincida.

| Etapa Aquality | Objetivo | Instrumentos | Evidencia necesaria |
|---|---|---|---|
| Inicio | validar modelo y financiar costos elegibles | Apps.co, Fondo Emprender si elegible, rutas locales | equipo, plan, problema, prototipo |
| Empresa constituida / producto inicial | reducir gasto tecnológico y acelerar ventas | Microsoft, Google Cloud, ALDEA, iNNpulsa | sociedad, titularidad, demo y plan |
| Producto desplegable | conseguir adoptantes y pilotos | Imagine H2O, BID Lab, CAF, retos GovTech | producto estable, caso y socio |
| I+D+i con aliados | financiar desarrollo científico y validación | SGR CTeI, Horizon Europe, cooperación | universidad, entidad pública, metodología, TRL |
| Escalamiento | desplegar en territorios | PDA, Obras por Impuestos, GCF/GEF mediante entidades elegibles | referencias, resultados, costos y socio |

---

# 40. Capacidades que debe tener Aquality para competir por estos apoyos

Las convocatorias deben influir en preparación y documentación, no justificar funcionalidades sin demanda.

Mantener estos activos:

1. Demo Utility reproducible: red autorizada, modelo, escenario, análisis e informe.
2. Demo Territorio: sistema, activos, proyecto, contrato, hitos y evidencia geográfica.
3. Agente demostrable: tareas con herramientas, permisos, trazas y evaluación.
4. Caso de impacto: línea base, problema, metodología y resultados medidos.
5. Dataset de evaluación: datos anonimizados o autorizados y pruebas reproducibles.
6. Socios: al menos una universidad, un prestador y una entidad territorial potencial.
7. Cartas institucionales auténticas: interés, colaboración, acceso a datos o intención de piloto; no presentarlas como contratos.
8. Presupuesto modular: personal, software, nube, datos, equipos, viajes, pruebas, contrapartida y costos indirectos según TDR.
9. Plan de sostenibilidad: continuidad al terminar la financiación.
10. Plan de explotación comercial: licencias, implementación, soporte, propiedad intelectual y expansión.
11. Matriz de madurez tecnológica: estado real y TRL cuando se solicite.
12. Gobernanza de consorcio: roles, propiedad intelectual, datos, publicaciones, compras, contrapartidas y distribución de resultados.

~~~mermaid
flowchart LR
    CALL[Convocatoria y TDR] --> NEED[Problema financiable]
    NEED --> CASE[Caso de uso Aquality]
    CASE --> CAP[Capacidad de producto]
    CAP --> DATA[Datos y socio adoptante]
    DATA --> PILOT[Piloto y validación]
    PILOT --> IMP[Indicadores de impacto]
    IMP --> SCALE[Comercialización y escalamiento]
~~~

**Regla final:** una convocatoria puede acelerar una parte del roadmap, pero no debe dictar toda la arquitectura ni desviar Aquality de su mercado. La prioridad sigue siendo construir un producto útil para operadores y entidades territoriales, demostrarlo con datos y convertir los pilotos en contratos sostenibles.


---

# 41. Publicación de Aquality 1.0: dominio, web corporativa y plataforma

## 41.1. Objetivo

Aquality debe tener una presencia digital pública y una plataforma operativa accesible desde un dominio propio. La publicación no es un detalle cosmético: es parte de la infraestructura comercial, institucional y técnica del producto.

La presencia pública debe permitir que un operador, municipio, PDA, interventoría, aliado o financiador pueda:

1. Entender qué problema resuelve Aquality y para quién.
2. Conocer las líneas Utility, Territorio e Ingeniería.
3. Ver demostraciones controladas del producto y casos de uso.
4. Solicitar una reunión, demostración o diagnóstico.
5. Consultar información institucional, seguridad, privacidad y contacto.

La aplicación debe permitir a usuarios autorizados iniciar sesión y trabajar con sus organizaciones, redes, proyectos, activos, evidencias, modelos y agente, según permisos.

**Criterio:** no publicar una web que prometa funciones inexistentes. El contenido comercial debe reflejar capacidades implementadas, probadas y disponibles; diferenciar claramente funcionalidades activas, en beta, demostraciones y roadmap.

## 41.2. Arquitectura de dominios recomendada

Comprar un dominio principal de marca y reservar subdominios para separar los servicios. La disponibilidad de cada nombre debe comprobarse en el registrador antes de comprar; este documento no afirma que ningún dominio esté libre.

Propuesta de estructura:

~~~mermaid
flowchart TB
    ROOT[aquality.com] --> WWW[www.aquality.com<br/>Web pública]
    ROOT --> APP[app.aquality.com<br/>Plataforma SaaS]
    ROOT --> API[api.aquality.com<br/>API backend]
    ROOT --> DOCS[docs.aquality.com<br/>Documentación y ayuda]
    ROOT --> STATUS[status.aquality.com<br/>Estado del servicio]
    ROOT --> STG[staging.aquality.com<br/>Preproducción privada]
    ROOT --> MAIL[Correo corporativo<br/>hola@ / soporte@ / seguridad@]
~~~

La estructura es conceptual. Si el dominio finalmente elegido es `.co` o `.com.co`, todos los subdominios deben usar ese dominio raíz.

Separación recomendada:

- **Web pública:** páginas de producto, segmentos, casos de uso, demostraciones, contacto, documentación comercial y contenido institucional.
- **Aplicación SaaS:** autenticación, multi-organización, módulos Utility/Territorio/Ingeniería, agente y administración.
- **API:** endpoints del backend, protegidos por autenticación, autorización, límites de uso y políticas de seguridad.
- **Documentación:** guías de usuario, onboarding, notas de versión y documentación técnica pública seleccionada. No publicar diagramas sensibles, credenciales, datos de clientes ni detalles de infraestructura crítica.
- **Status:** disponibilidad de servicios e incidentes sin revelar información operativa sensible.
- **Staging:** entorno no indexable, con datos sintéticos y acceso restringido.
- **Correo:** correo corporativo bajo el dominio, separado de cuentas personales.

No es obligatorio crear todos los subdominios el primer día. Se reservan en el diseño para evitar migraciones y mantener una estructura coherente.

## 41.3. Elección y compra del dominio

### Prioridad de extensiones

Orden sugerido:

1. `.com`: primera opción para una marca tecnológica con ambición internacional. Es fácil de reconocer y no limita Aquality al mercado colombiano.
2. `.co`: alternativa corta y asociada a Colombia, pero también utilizada internacionalmente. Puede ser una compra defensiva si el presupuesto lo permite.
3. `.com.co`: opción local para reforzar presencia colombiana, pero menos compacta.
4. Otras extensiones como `.tech`, `.app` o `.io`: solo si tienen sentido de marca, disponibilidad y costo de renovación razonable. No deben reemplazar automáticamente al dominio principal.

**Recomendación:** intentar asegurar primero `aquality.com`. Si no está disponible o su precio de reventa es elevado, evaluar una variante de marca breve y pronunciable, y comprobar también el `.co` correspondiente. No pagar una prima alta por un dominio sin validar antes marca, titularidad y alternativas. No asumir que `aquality.com`, `aquality.co` ni ninguna variante están disponibles.

### Registradores sugeridos

**Primera opción técnica: Cloudflare Registrar**

- Página: https://www.cloudflare.com/products/registrar/
- Tarifas: https://www.cloudflare.com/products/registrar/ o https://pricing.registrar.cloudflare.com/
- Cloudflare anuncia registro y renovación al costo mayorista, sin recargo de registrador, e incluye DNS, DNSSEC y redacción de datos WHOIS donde aplique.
- Es especialmente interesante si Aquality usará Cloudflare para DNS, CDN, WAF y protección perimetral.
- Restricción operativa importante: Cloudflare Registrar requiere utilizar los nameservers de Cloudflare; tenerlo presente si se desea administrar DNS autoritativo en otro proveedor.
- La tabla consultada muestra como referencias en USD, sujetas a cambios: `.com` alrededor de USD 11.17/año, `.co` alrededor de USD 30/año y `.com.co` alrededor de USD 15/año. Verificar precio final, impuestos, disponibilidad y condiciones antes de pagar.

**Alternativa sencilla: Namecheap**

- Página: https://www.namecheap.com/domains/
- Tiene buscador de dominios, gestión de DNS y privacidad de dominio gratuita en extensiones elegibles.
- Comparar siempre el precio de renovación, no solo la promoción del primer año. Los descuentos de entrada pueden no reflejar el costo recurrente.
- Es una opción válida si se prefiere un registrador tradicional y no se quiere depender del requisito de nameservers de Cloudflare Registrar.

**Alternativa colombiana: Mi.com.co o Imagina Colombia**

- Mi.com.co: https://mi.com.co/precios
- Imagina Colombia: https://www.imaginacolombia.com/dominios
- Ofrecen precios publicados en pesos colombianos y soporte local. Conviene compararlos si se prioriza facturación, atención y acompañamiento local.
- Revisar precio de renovación, IVA, privacidad, administración DNS, política de transferencia y costos de restauración.

### Regla de compra

No decidir por el precio promocional. Registrar por un período inicial de 1–2 años si el costo es razonable, activar renovación automática y recordatorios, y documentar el costo recurrente. Antes del pago:

- Confirmar disponibilidad y precio de registro y renovación.
- Verificar que el dominio no tenga historial problemático ni conflictos evidentes de marca.
- Revisar variantes ortográficas y posibles confusiones al pronunciarlo.
- Comprobar que el nombre coincida con la marca y redes sociales que Aquality utilizará.
- Confirmar que la cuenta registrante y los datos de titularidad queden bajo control de la empresa o del fundador designado, nunca de una agencia o desarrollador externo.
- Guardar factura, comprobante, acceso de recuperación y datos de titularidad en un repositorio seguro.

## 41.4. Propiedad, seguridad y continuidad del dominio

El dominio es un activo crítico de la empresa. Su pérdida puede interrumpir la web, la plataforma, el correo y la confianza comercial.

Controles obligatorios:

1. Cuenta de registrador dedicada a Aquality, con correo corporativo de recuperación que no dependa exclusivamente del propio dominio.
2. MFA fuerte, preferiblemente llave de seguridad o passkey.
3. Contraseña única guardada en un gestor empresarial.
4. Bloqueo de transferencia activado.
5. Renovación automática y alertas de vencimiento.
6. DNSSEC activado cuando la configuración y el proveedor lo soporten correctamente.
7. Acceso administrativo limitado a fundadores y responsables autorizados.
8. Inventario de dominios, registrador, titular, vencimiento, nameservers y responsables.
9. Procedimiento de recuperación de cuenta y cambio de titularidad documentado.
10. No entregar credenciales maestras a contratistas; utilizar permisos delegados.

El registro del dominio no equivale al registro de la marca. Antes de invertir en publicidad y expansión, realizar búsqueda de antecedentes y evaluar el registro de la marca Aquality ante la SIC en Colombia, además de revisar conflictos en mercados objetivo.

## 41.5. Web pública: contenido mínimo de lanzamiento

La web debe ser una herramienta de ventas B2B/GovTech, no solo una página visual.

Mapa de páginas:

| Página | Objetivo | Contenido requerido |
|---|---|---|
| Inicio | Explicar la propuesta de valor | Problema, solución, segmentos y CTA de demostración |
| Plataforma | Presentar el producto | Capturas reales, módulos, arquitectura funcional y límites |
| Aquality Utility | Operadores de acueducto/alcantarillado | Redes, activos, modelo hidráulico, operación y agente |
| Aquality Territorio | Entidades territoriales y PDA | Diagnóstico, priorización, proyectos, contratos y evidencias |
| Aquality Ingeniería | Consultores e interventores | Auditoría, revisión, modelación, trazabilidad e informes |
| Agente de IA | Explicar la capacidad diferencial | Casos de uso, herramientas, permisos, trazas y aprobación humana |
| Casos de uso | Aterrizar el valor | Problema, datos requeridos, flujo, resultado y limitaciones |
| Seguridad y datos | Generar confianza | Aislamiento por organización, control de acceso, auditoría y tratamiento de datos |
| Recursos | Facilitar evaluación | Guías, notas técnicas, glosario, documentación pública |
| Nosotros | Legitimidad institucional | Empresa/equipo, propósito, contacto y aliados reales |
| Contacto | Convertir interés | Formulario, correo corporativo y solicitud de demo |

Requisitos de contenido:

- Redacción en español colombiano, con opción de inglés cuando el producto esté preparado para atender mercado internacional.
- Evitar cifras de ahorro, precisión o impacto no medidas.
- No inventar clientes, alianzas, certificaciones, contratos ni testimonios.
- Diferenciar una demostración con datos sintéticos de un caso real autorizado.
- No publicar nombres, topología, presiones, vulnerabilidades o datos operativos de redes reales sin autorización expresa.
- Toda afirmación técnica debe poder relacionarse con una función implementada y una prueba.
- Incluir llamadas a la acción concretas: solicitar demostración, diagnóstico técnico o reunión institucional.

## 41.6. Plataforma SaaS: publicación y despliegue

La aplicación debe publicarse como producto independiente de la web pública. No se debe confundir el sitio comercial con la plataforma de trabajo.

Arquitectura lógica de publicación:

~~~mermaid
flowchart TB
    USER[Usuarios y clientes] --> DNS[DNS y protección perimetral]
    DNS --> WEB[Web pública]
    DNS --> APP[Frontend SaaS]
    APP --> AUTH[Autenticación y sesiones]
    APP --> API[API FastAPI]
    API --> DB[(PostgreSQL + PostGIS)]
    API --> QUEUE[Valkey / cola]
    QUEUE --> WORKERS[Workers Celery]
    WORKERS --> EPANET[EPANET / WNTR]
    API --> MAP[Martin / servicios geoespaciales]
    API --> AUDIT[Auditoría y trazabilidad]
    API --> OBS[Logs, métricas y alertas]
~~~

Principios de despliegue:

- Mantener el backend, base de datos, workers y motor hidráulico en infraestructura controlada y reproducible.
- La web pública puede utilizar hosting estático o plataforma administrada compatible con el framework elegido.
- El frontend SaaS debe desplegarse con variables de entorno separadas por entorno.
- No exponer PostgreSQL, Valkey, paneles administrativos ni servicios internos directamente a Internet.
- TLS/HTTPS obligatorio.
- Secretos en gestor de secretos o variables seguras del proveedor, nunca en Git.
- Migraciones de base de datos versionadas y ejecutadas con procedimiento controlado.
- Backups automáticos cifrados y pruebas periódicas de restauración.
- Health checks, monitoreo de errores, latencia, colas, workers, consumo y disponibilidad.
- Separar desarrollo, staging y producción.
- Utilizar datos sintéticos o anonimizados en entornos no productivos.
- Mantener rollback documentado para frontend, backend y migraciones compatibles.
- Configurar límites de uso y protección contra abuso en API y agente.
- Aplicar RLS y aislamiento multi-organización de acuerdo con las ADR vigentes.

No elegir proveedor de nube únicamente por créditos gratuitos. Comparar costo recurrente, región y residencia de datos, soporte, disponibilidad, backups, transferencia de datos, facilidad de despliegue y posibilidad de migrar. Los créditos de aceleradoras son temporales y no deben ocultar el costo real de operar Aquality.

## 41.7. Correo corporativo y autenticación del dominio

Configurar cuentas funcionales mínimas:

- `hola@dominio`: contacto comercial.
- `ventas@dominio`: oportunidades y demostraciones.
- `soporte@dominio`: soporte de clientes.
- `seguridad@dominio`: reportes de seguridad y vulnerabilidades.
- `privacidad@dominio`: solicitudes de privacidad y datos personales.

No es necesario crear una cuenta individual para cada función desde el inicio; se pueden usar alias o grupos con responsables definidos.

Configurar y verificar:

- SPF para autorizar proveedores de envío.
- DKIM para firmar mensajes.
- DMARC inicialmente en modo de monitoreo y luego política más estricta cuando los remitentes legítimos estén identificados.
- MX del proveedor de correo.
- Revisión periódica de reportes DMARC.
- MFA para todas las cuentas.
- Recuperación de acceso que no dependa del mismo buzón que se está recuperando.

No publicar registros SPF, DKIM o MX de ejemplo como si fueran valores reales: deben copiarse exactamente desde el proveedor de correo elegido.

## 41.8. SEO, analítica y conversión comercial

Antes de publicar:

- Definir títulos, descripciones y URLs legibles por cada página.
- Crear sitemap.xml y robots.txt.
- Configurar canonical URLs, Open Graph y favicon.
- Optimizar rendimiento móvil, imágenes y Core Web Vitals.
- Añadir datos estructurados solo cuando correspondan al contenido real.
- Verificar Search Console y herramienta de analítica con configuración de privacidad adecuada.
- Medir eventos: solicitud de demo, envío de contacto, clic en correo, descarga de ficha y registro/inicio de sesión.
- No instalar rastreadores innecesarios ni recopilar datos personales sin base y aviso adecuados.
- Evitar indexación de app privada, staging, endpoints y documentación interna.

SEO inicial orientado a búsquedas reales del mercado colombiano: software para acueductos, modelación hidráulica, catastro de redes, gestión de activos de acueducto, diagnóstico de pérdidas, seguimiento técnico de proyectos de agua y saneamiento. No saturar textos con palabras clave ni prometer posicionamiento garantizado.

## 41.9. Cumplimiento, privacidad y confianza institucional

Antes de abrir registros o formularios:

1. Publicar política de tratamiento de datos personales y aviso de privacidad conforme al marco colombiano aplicable, incluida la Ley 1581 de 2012 y sus normas reglamentarias.
2. Definir responsable del tratamiento, finalidades, canales de consulta/reclamo, retención y medidas de seguridad.
3. Publicar términos de uso de la plataforma y reglas de uso del agente.
4. Definir contrato de tratamiento de datos y responsabilidades cuando Aquality procese información por cuenta de un operador o entidad.
5. Establecer clasificación de datos: públicos, internos, confidenciales y críticos.
6. Obtener autorización para usar logos, marcas, imágenes, mapas, datos y testimonios de terceros.
7. Revisar licencias de datos geográficos y atribuciones, incluidas fuentes OpenStreetMap cuando correspondan.
8. No utilizar datos de infraestructura crítica en demos públicas.
9. Documentar canales para incidentes, solicitudes de titulares y eliminación/exportación de datos.
10. Revisar accesibilidad, especialmente navegación por teclado, contraste y formularios.

Los documentos legales deben revisarse con asesoría competente antes de ofrecer el servicio a entidades públicas o procesar datos reales. Una plantilla genérica no reemplaza el análisis contractual y de protección de datos.

## 41.10. Fases de publicación y criterios de aceptación

| Fase | Trabajo | Criterio de salida |
|---|---|---|
| D0 — Marca y dominio | Validar nombre, disponibilidad, antecedentes y registrar dominio | Dominio bajo control de Aquality, MFA, bloqueo y renovación |
| D1 — Infraestructura DNS | Nameservers, DNSSEC, TLS, correo y subdominios | DNS verificado, HTTPS activo y correo autenticado |
| D2 — Web pública | Diseño, contenido, responsive, SEO, contacto | Páginas completas, enlaces y formularios probados |
| D3 — Plataforma | Despliegue de frontend, API, base de datos, workers y motor | Entorno de producción reproducible y accesible |
| D4 — Seguridad y operación | Backups, restore, monitoreo, logs, permisos, rate limits | Pruebas de seguridad y recuperación aprobadas |
| D5 — Lanzamiento controlado | Invitación a usuarios autorizados y soporte | Sin defectos críticos, onboarding documentado |
| D6 — Lanzamiento público | Anuncio, demo, canales comerciales y documentación | Sitio indexable, plataforma estable y canal de soporte activo |

## 41.11. Pruebas obligatorias antes del lanzamiento

- Resolución DNS desde diferentes redes.
- Certificados TLS y redirección HTTP a HTTPS.
- Funcionamiento de todos los formularios y correos.
- Pruebas de registro, inicio/cierre de sesión, recuperación y MFA según política.
- Pruebas de aislamiento entre organizaciones y roles.
- Pruebas de autorización de API y protección de endpoints.
- Pruebas de carga representativas y límites de concurrencia.
- Ejecución de simulaciones EPANET/WNTR en entorno productivo controlado.
- Manejo de errores de workers, reintentos y colas.
- Backup y restauración comprobados.
- Verificación de logs sin contraseñas, tokens ni datos sensibles.
- Escaneo de dependencias, contenedores y configuración.
- Accesibilidad básica y rendimiento móvil.
- Prueba de navegación de extremo a extremo.
- Prueba de que staging y rutas privadas no se indexen.

El lanzamiento no debe considerarse aprobado solo porque la página carga. La aplicación debe superar pruebas funcionales, de seguridad, recuperación y aislamiento multi-tenant.

## 41.12. Responsables y artefactos que deben quedar construidos

Artefactos de ingeniería:

- Inventario de dominios y DNS.
- Diagrama de arquitectura de publicación.
- Infraestructura como código o configuración reproducible.
- Pipelines CI/CD con gates de pruebas.
- Configuración documentada de secretos y variables de entorno.
- Runbooks de despliegue, rollback, backup y restore.
- Monitorización, alertas y página de estado.
- Política de acceso y matriz de permisos.
- Evidencia de pruebas de aislamiento y seguridad.

Artefactos comerciales:

- Web corporativa terminada.
- Fichas de Utility, Territorio e Ingeniería.
- Demo guiada con datos sintéticos o autorizados.
- Video corto de producto cuando exista una versión estable.
- Formulario y CRM de oportunidades.
- Presentación institucional y ficha técnica descargable.
- Política de privacidad, términos y canales de contacto.
- Manual de onboarding y soporte.

## 41.13. Prioridad y presupuesto

Prioridad P0 antes de presentar Aquality públicamente como plataforma disponible:

- Dominio principal.
- DNS, HTTPS y correo corporativo.
- Web pública con afirmaciones verificables.
- Aplicación publicada en entorno de producción.
- Seguridad, aislamiento multi-organización, backups y monitoreo.
- Formularios y canal de soporte funcional.
- Documentos mínimos de privacidad y términos revisados.

Prioridad P1:

- Dominio defensivo adicional si el presupuesto lo permite.
- Documentación pública, status page, SEO avanzado y analítica.
- Video de demostración, recursos y portal de ayuda.
- Inglés y materiales para alianzas internacionales.

Prioridad P2:

- Blog técnico, centro de recursos ampliado, comunidad y automatizaciones de marketing.

**Presupuesto:** mantener separado el costo anual de dominio/correo del costo mensual de hosting, base de datos, almacenamiento, observabilidad, correo transaccional y soporte. Registrar costos en COP y USD, incluyendo impuestos, renovación y tipo de cambio. No fijar un presupuesto de infraestructura definitivo hasta medir consumo real con cargas representativas.

## 41.14. Secuencia de ejecución para el equipo y agentes de IA

~~~mermaid
flowchart TD
    A[Validar nombre y marca] --> B[Consultar disponibilidad y renovación]
    B --> C[Comprar dominio y asegurar titularidad]
    C --> D[Configurar DNS, DNSSEC y TLS]
    D --> E[Configurar correo y autenticación]
    E --> F[Construir web pública]
    F --> G[Desplegar plataforma SaaS]
    G --> H[Configurar monitoreo, backup y seguridad]
    H --> I[Pruebas funcionales y de aislamiento]
    I --> J{¿Pasa criterios de lanzamiento?}
    J -- No --> K[Corregir y repetir pruebas]
    K --> I
    J -- Sí --> L[Lanzamiento controlado]
    L --> M[Publicación y captación comercial]
~~~

Reglas para Codex y agentes:

- No comprar dominios ni aceptar términos de proveedores sin aprobación humana explícita.
- No modificar DNS de producción sin revisión y plan de reversión.
- No publicar secretos, tokens, datos de clientes ni capturas con información sensible.
- No afirmar que el dominio está disponible sin una consulta real al registrador.
- No desplegar a producción si fallan gates críticos de CI, seguridad, aislamiento o backup.
- Mantener cambios de infraestructura revisables y versionados.
- Toda tarea debe producir evidencia: configuración, prueba, captura, log sanitizado o documento.
- Separar tareas de web pública, plataforma, DNS, correo, seguridad y operación para que puedan ejecutarse y probarse independientemente.

## 41.15. Decisiones recomendadas

1. Buscar primero `aquality.com`; si no está disponible o tiene precio de reventa desproporcionado, comparar alternativas de marca y asegurar una extensión principal coherente.
2. Usar Cloudflare como primera opción de registrador/DNS si el dominio y el requisito de nameservers encajan con la arquitectura; comparar Namecheap y registradores colombianos antes de pagar.
3. Mantener web pública y aplicación SaaS separadas, por ejemplo `www` y `app`.
4. Publicar solo después de superar los criterios técnicos, de seguridad y de contenido de este apartado.
5. Tratar el dominio, la marca, las cuentas cloud y las cuentas del registrador como activos empresariales con titularidad y recuperación controladas.
6. No comprometerse con un gasto alto de nube o una suite de marketing antes de tener usuarios y carga reales.

**Resultado esperado:** Aquality dispone de una identidad digital profesional, dominio propio, web pública que convierte interés en reuniones, plataforma SaaS accesible y segura, correo corporativo y una operación de publicación que puede mantenerse y escalarse sin depender de una sola persona.

### Fuentes de referencia para dominio y registro

- Cloudflare Registrar y características: https://www.cloudflare.com/domains/
- Tabla de precios de extensiones de Cloudflare: https://pricing.registrar.cloudflare.com/
- Requisito y proceso de transferencia a Cloudflare: https://developers.cloudflare.com/registrar/get-started/transfer-domain-to-cloudflare/
- Namecheap y precios de dominios: https://www.namecheap.com/domains/
- Mi.com.co: https://mi.com.co/precios
- Imagina Colombia: https://www.imaginacolombia.com/dominios

Los precios cambian y pueden variar por extensión, impuestos, promociones, tipo de cambio y renovación. Consultar el precio final en el momento de compra.


---

# 42. Auditoría técnica y de producto del repositorio — corte 8-dic-2026

## 42.1. Alcance, método y límites de esta auditoría

**Repositorio:** `L4rxs/aquality`  
**Rama examinada:** `fase/F24b-modulos-animaciones`  
**Commit examinado:** `a04ac50815f53d20714baa3f97d05f7dcdebc8d9`  
**PR asociado:** #13, abierto y en borrador, hacia `main`.  
**Fecha de corte:** 8 de diciembre de 2026.

Se examinó el árbol completo del repositorio (1.459 archivos versionados en el árbol de esta revisión), se clasificaron sus principales áreas y se inspeccionaron archivos representativos de producto, arquitectura, infraestructura, frontend, landing, seguridad, pruebas, migraciones, CI y Plan Maestro. Se contrastaron además el estado del PR y los trabajos de CI disponibles en GitHub.

**Importante:** esto es una auditoría remota estática y documental con inspección dirigida de rutas críticas. No equivale a ejecutar el repositorio completo en un entorno limpio, revisar línea por línea los 1.459 archivos, probar contra una base real ni hacer una auditoría de penetración. No se modificó código ni se ejecutaron pruebas localmente. Las conclusiones se clasifican por evidencia y deben actualizarse cuando termine el CI de este commit y se realice la verificación en el PC/servidor.

Distribución del árbol observado:

| Área | Archivos |
|---|---:|
| Frontend completo | 440 |
| Backend `src/` | 139 |
| Pruebas `tests/` | 86 |
| Documentación `docs/` | 380 |
| Migraciones `alembic/` | 21 |
| Skills y reglas de agentes `.agents/` | 252 |
| Resto (configuración, infraestructura, modelos y otros) | 161 |
| **Total** | **1.459** |

Los conteos son archivos versionados, no líneas de código, pruebas ejecutadas ni funcionalidades terminadas.

## 42.2. Resumen ejecutivo: qué existe realmente en el repositorio

El repositorio ya contiene una base de producto sustancial, no un prototipo vacío:

- Backend Python/FastAPI, servicios de dominio, routers, tareas Celery y motor hidráulico EPANET/WNTR.
- Frontend de aplicación en Next.js 16 + React 19, con rutas de módulos, autenticación, componentes de mapa y pruebas Vitest.
- Una landing antigua separada en React + Vite, que el usuario ha decidido retirar y no mantener. La presencia web comercial se construirá desde cero como un producto nuevo, especificado en la sección 44.
- PostgreSQL 18 + PostGIS 3.6, migraciones Alembic, Redis/Valkey, Martin, Caddy y workers.
- Compose de desarrollo y producción, Dockerfiles, scripts de respaldo/restauración y CI con pruebas, seguridad y smoke tests.
- Corpus y pruebas de importación EPANET, pruebas de seguridad de rutas y módulos funcionales documentados.
- ADR de arquitectura, Plan Maestro, PRODUCT.md, DESIGN.md y una biblioteca amplia de instrucciones/skills para agentes.

**Conclusión:** el principal trabajo no consiste en empezar Aquality 1.0 desde cero. Consiste en cerrar brechas de validación, coherencia comercial, publicación, evidencia con datos reales y gobernanza del roadmap. La existencia de código o pantallas no demuestra por sí sola que cada función esté lista para producción o que tenga validación de campo.

## 42.3. Matriz de estado observada

Estados utilizados:

- **Existe en repositorio:** se encontró código, configuración o documentación que respalda la capacidad.
- **Parcial / requiere verificación:** hay implementación o pruebas, pero falta evidencia de extremo a extremo, validación operativa o aceptación.
- **Pendiente / no demostrado:** no se encontró evidencia suficiente para afirmar que está terminado.
- **Bloqueante de publicación:** no debe presentarse al mercado como capacidad disponible hasta corregirse.

| Capacidad | Evidencia encontrada | Estado de auditoría | Siguiente acción |
|---|---|---|---|
| API y servicios hidráulicos | `src/api`, `src/epanet`, `src/core`, routers, servicios y tasks | Existe en repositorio | Confirmar CI y pruebas completas |
| Aplicación de operación | `frontend/aquality-web`, Next.js, rutas de overview, mapa, auditoría, campo, calibración, etc. | Existe en repositorio | Validar flujos E2E y aceptación de UX |
| Landing comercial | `frontend/aquality-landing`, React/Vite, secciones de marketing | Existe, pero es borrador no publicable | Corregir afirmaciones, CTA, navegación e integración |
| Motor EPANET/WNTR | `src/epanet`, importación, simulación, corpus | Existe; cobertura amplia documentada | Confirmar resultados y licencias del corpus |
| Multi-organización y RLS | ADR 0016, pruebas F13, rutas y aislamiento descritos | Implementación documentada | Repetir pruebas de aislamiento con CI y despliegue |
| Autenticación y roles | `tests/test_f02_seguridad_acceso.py`, roles, cookies y rutas públicas definidas | Implementación documentada | Revisión de seguridad y pruebas integrales |
| Auditoría normativa y firma | `PRODUCT.md`, F27, servicios, reglas y pruebas | Existe con asuntos profesionales pendientes | Validar texto normativo y reglas con ingeniero competente |
| Telemetría real | PRODUCT.md indica que aún no existe telemetría real | Pendiente | Conseguir datos autorizados y ejecutar F17 |
| Calibración aprobada con campaña real | PRODUCT.md indica que aún no hay calibración aprobada con campaña de campo | Pendiente | Campaña de medición, calibración y aprobación |
| Predicción y anomalías IA | N-HiTS/STUMPY condicionados a telemetría real | Parcial / sin evidencia real suficiente | No vender precisión predictiva hasta validarla |
| SCADA real | F18 condicional | Pendiente | No prometer integración física hasta construir y probar con operador |
| Telecontrol físico | PRODUCT.md dice que hoy es registro de órdenes, no actuación física | No implementado como control físico | Mantener lenguaje de simulación/registro; no afirmar control remoto real |
| Aquality Territorio / GovTech | Propuesta de producto y modelo de dominio en este documento; no se evidencia un módulo completo equivalente en el árbol inspeccionado | Propuesta, no producto terminado | Construir MVP territorial después de validar Utility y un adoptante |
| Instalador/on-prem para operador | Compose de producción y dos modos documentados; F20 sigue pendiente en Plan Maestro | Parcial / pendiente de aceptación operativa | Ejecutar F20, instalación limpia y soporte |
| Nube AWS/Azure multi-cliente | Arquitectura portable documentada; F21a/F21b pendientes | Parcial / no validado comercial-operativamente | Seleccionar proveedor y validar despliegue, costos y recuperación |
| Landing y dominio públicos | No se encontró despliegue público conectado a dominio en la configuración examinada | Pendiente | Completar sección 41 y gates de publicación |
| Agente autónomo Aquality 1.0 | Se describe en esta propuesta, pero no se encontró una implementación integral de orquestador y catálogo de herramientas equivalente a F28 en el árbol inspeccionado | Propuesta de roadmap | Construir por herramientas tipadas, permisos, trazas y evaluación; no anunciarlo como existente |

La matriz separa deliberadamente código, validación técnica, datos de campo y disponibilidad comercial. No se debe cambiar un estado a “hecho” solo porque existe una pantalla, una ruta API o un documento de diseño.

## 42.4. Hallazgos P0: riesgos del producto y criterios obligatorios para la nueva web

**Decisión del usuario (8-dic-2026):** la landing actual `frontend/aquality-landing` se considera legado desechable. Se eliminará posteriormente y no se invertirá trabajo en corregirla, conectarla al despliegue ni completar sus formularios, navegación, metadatos o diseño. La nueva web comercial se construirá desde cero; su alcance obligatorio está en la sección 44.

Por tanto, los hallazgos que siguen sobre componentes concretos de la landing antigua son **hallazgos históricos del código legado, no tareas de reparación**. No deben bloquear el desarrollo del producto ni generar trabajo de refactor sobre esa aplicación.

### P0.1 — Retirar la landing antigua sin contaminar la nueva

La aplicación `frontend/aquality-landing` contiene una prueba social no demostrada, CTA no funcional, navegación incompleta, un enlace de demo a Qatium, métricas de IA no verificadas y gráficos aleatorios.

**Acción:** no corregirla. Mantenerla fuera de cualquier despliegue público y, cuando se autorice la limpieza del repositorio, eliminar el proyecto legado, sus assets y dependencias exclusivas, comprobando antes que ningún workflow, Dockerfile, script o documento lo consuma. La nueva web no debe reutilizar sus claims, logos, textos, gráficos ni componentes sin una revisión expresa.

### P0.2 — Claims de producto: requisito para cualquier comunicación nueva

La landing antigua afirma 95 % de precisión, detección inferior a una hora, predicción entrenada con históricos y operación remota de válvulas/bombas. Esas afirmaciones no están respaldadas por la evidencia de producto inspeccionada. `PRODUCT.md` condiciona STUMPY/N-HiTS a telemetría real y define telecontrol como registro de órdenes, no como actuación física.

**Acción para la nueva web:** cada afirmación debe pasar por una matriz `claim → capacidad implementada → prueba reproducible → evidencia → aprobación`. No publicar métricas, clientes, logos, resultados, integraciones ni disponibilidad que no estén acreditados. Separar con claridad simulación, estimación, dato medido, alerta y diagnóstico confirmado. Mostrar mocks como ilustrativos y nunca como resultados reales.

### P0.3 — Nueva web pública separada de la aplicación operativa

La aplicación de producto `frontend/aquality-web` es el frontend operativo Next.js. La nueva web comercial será un proyecto independiente, construido desde cero y con su propio ciclo de diseño, contenido, pruebas y publicación. La decisión final de framework se documenta en la sección 44; no se hereda automáticamente React/Vite de la landing antigua.

**Acción:** diseñar y aprobar arquitectura pública, rutas, dominio, despliegue, formularios y medición antes de implementar. Mantener la plataforma privada y sus rutas autenticadas fuera de indexación pública.

### P0.4 — CI y calidad de la nueva web

La landing antigua no tiene un job equivalente de pruebas/build dentro del CI principal. Esto no justifica repararla.

**Acción:** la nueva web debe nacer con lint, typecheck, unit tests, build reproducible, pruebas E2E de navegación y formularios, accesibilidad automatizada y validación de enlaces. Añadir estos jobs al CI desde el primer incremento funcional.

### P0.5 — Contacto, privacidad y conversión

El formulario antiguo no envía datos y no debe rescatarse.

**Acción:** la nueva web tendrá un flujo real de contacto/demo: validación, consentimiento y aviso de privacidad, protección anti-spam, registro auditable, entrega al CRM o bandeja comercial y confirmación verificable. Si no existe backend/CRM listo, empezar con un canal de contacto explícito y funcional; no simular una lista de espera.

## 42.5. Hallazgos P1: arquitectura, publicación y gobierno

## 42.5. Hallazgos P1: arquitectura, publicación y gobierno

### P1.1 — Separación entre aplicación operativa y nueva web comercial

La arquitectura objetivo será de dos superficies independientes:
- Aplicación operativa: `frontend/aquality-web`, Next.js 16, con autenticación y datos privados.
- Nueva web comercial: proyecto nuevo, sin dependencia de la landing antigua, con contenido público, SEO, captación y documentación comercial.

La separación es deliberada. Se compartirán tokens de marca, tipografía y principios de diseño cuando convenga, pero no se acoplarán los ciclos de despliegue ni se expondrán componentes internos de la aplicación.

**Decisión requerida:** aprobar el framework y la estrategia de dominio de la nueva web conforme a la sección 44.

### P1.2 — La arquitectura actual usa un solo origen

El `Caddyfile` examinado enruta:
- `/api/*` y `/health` a FastAPI;
- `/tiles/*` a Martin con `forward_auth`;
- `/` al frontend Next.js.

La configuración actual documenta un solo `DOMAIN` y un origen compartido. La propuesta de sección 41 plantea `www`, `app`, `api`, etc. como arquitectura objetivo. No son todavía la configuración implementada.

**Acción requerida:** decidir entre:
1. mismo dominio con landing en raíz y aplicación en `/app` (requiere ajustar routing y evitar colisiones), o
2. subdominios separados, por ejemplo `www` y `app`, con API detrás de un origen definido.

La nueva web comercial debe considerarse un origen público independiente. La opción preferida a evaluar es `www` (o dominio raíz) para la web y `app` para la plataforma, manteniendo API y teselas detrás de la configuración segura del producto. La opción de subdominios exige revisar cookies de sesión, SameSite/Secure, CORS, CSRF, callbacks OAuth, URLs públicas de QR, enlaces de visita y origen de teselas. No cambiar DNS hasta que esta matriz esté probada.

### P1.3 — Identidad Aquality está distribuida en identificadores técnicos

Se encontraron referencias de marca/nombre en:
- `pyproject.toml` (`name = "aquality"` y descripción);
- `frontend/aquality-web/package.json` (`aquality-web`);
- `frontend/aquality-landing/package.json` (`aquality-landing`);
- `docker-compose.yml`, `docker-compose.prod.yml`, imágenes y nombre de proyecto;
- `.env.example` (base de datos, bucket, registry y URL);
- `Caddyfile`, `Dockerfile.prod`, labels y comentarios;
- `PRODUCT.md`, `README.md`, assets y componente `AqualityLogo`;
- eventos y claves frontend como `aq-unauthorized` y `aq-theme`.

**Conclusión sobre Aquarity:** el cambio de marca es viable, pero no debe hacerse con reemplazo global ciego. Separar:
- identidad visible (logo, textos, metadata, correos, dominio);
- nombres de paquetes e imágenes;
- nombres persistentes (bases, buckets, volúmenes, redes, etiquetas, rutas);
- nombres de eventos y contratos API;
- historial Git y repositorio.

Mantener nombres persistentes antiguos puede ser la opción segura para instalaciones ya desplegadas. ADR 0008 documenta que los volúmenes de producción con prefijo `aquality_` no se migran a `aq_`. Cualquier renombre debe tener plan de compatibilidad, migración, respaldo y rollback. La identidad comercial no debe obligar a cambiar IDs internos que no ve el cliente.

**Acción requerida:** antes de elegir dominio, ejecutar un inventario automatizado de todas las apariciones en el árbol, variables, workflows, imágenes, infraestructura y documentación. Preparar un mapa de sustitución y pruebas. No reescribir el historial Git salvo decisión explícita.

### P1.4 — README contiene badges estáticos que no son evidencia del CI actual

El README muestra badges de “7 trabajos en verde” y “1.015 pruebas”. Son imágenes/badges estáticos escritos en Markdown; no constituyen por sí solos un reporte dinámico ni prueban el estado del commit actual.

**Acción requerida:** sustituir por badges enlazados a workflows reales o mostrar estado del último workflow con una fuente automática. Publicar número de tests únicamente desde el resultado de ejecución correspondiente, indicando skips cuando proceda.

### P1.5 — Documentación de la landing sigue siendo plantilla

`frontend/aquality-landing/README.md` conserva el texto por defecto de Vite/React. No describe cómo instalar, probar, compilar, configurar ni publicar la landing.

**Acción requerida:** crear README operativo con Node requerido, comandos, variables, pruebas, build, hosting, rutas, analítica y rollback.

### P1.6 — Plan Maestro y propuesta de producto necesitan una decisión de precedencia

`AGENTS.md` y `PLAN_MAESTRO.md` ordenan a los agentes seguir el Plan Maestro como fuente de verdad y tomar la primera fase pendiente. El Plan Maestro sigue titulado “post-piloto” y conserva M2 como puerta de integración; la propuesta de este documento define una visión de producto casi 1.0 antes de piloto, además de Utility/Territorio/Ingeniería y el agente.

**Acción requerida:** no permitir que los agentes ejecuten simultáneamente dos roadmaps contradictorios. Después de la auditoría, el usuario debe aprobar cuál documento gobierna. Hasta entonces, esta propuesta es estrategia y especificación, no autorización para marcar fases hechas ni fusionar PR.

## 42.6. Estado del PR y CI en el momento de la auditoría

PR #13:
- Estado: abierto, **draft**.
- Rama: `fase/F24b-modulos-animaciones`.
- Destino: `main`.
- 49 commits, 481 archivos modificados, 19.759 adiciones y 4.045 eliminaciones en el momento de la consulta.
- No fusionado; el Plan Maestro exige aprobación del usuario para M2.

Workflow observado para el commit de corte `a04ac508...`:
- Frontend Tests (TypeScript/React): **success**.
- Calidad (pre-commit): **success**.
- Security Scanning (gitleaks y Trivy): **success**.
- Backend Tests (Redis): **in_progress**.
- Backend Tests (Valkey): **in_progress**.
- E2E (Playwright, axe AA y regresión visual): **in_progress**.
- Producción (imágenes, Compose, smoke y backup/restore): **in_progress**.

Los pasos iniciales de base de datos y Alembic, inicialización y preparación del worker habían terminado correctamente en los trabajos backend; el job E2E había inicializado plataforma y telemetría de prueba; el job de producción aún estaba construyendo imágenes. **No se debe declarar CI verde ni F24b terminada con estos estados.** Consultar de nuevo el workflow antes de tomar decisiones.

En un workflow anterior de esta rama hubo fallos en backend Redis/Valkey y E2E, según el registro de ejecución ya revisado. La causa raíz no se da por conocida hasta inspeccionar los logs del job fallido.

Enlaces de evidencia:
- PR: https://github.com/L4rxs/aquality/pull/13
- Workflow del commit auditado: https://github.com/L4rxs/aquality/actions/runs/48132896559
- Workflow anterior: https://github.com/L4rxs/aquality/actions/runs/48132456600

## 42.7. Riesgos técnicos que requieren pruebas, no solo lectura documental

| Riesgo | Por qué importa | Prueba necesaria |
|---|---|---|
| Aislamiento multi-tenant | Exposición cruzada de redes, activos, archivos o teselas | Tests negativos entre organizaciones para API, SQL/RLS, Celery, Martin y almacén |
| Sesiones y dominios | Un cambio a subdominios puede romper cookies, CORS o CSRF | E2E con dominio real de staging y cookies seguras |
| Firma y verificación | Dictámenes tienen responsabilidad profesional y evidencia inmutable | Firma, revocación, QR, hash, permisos y auditoría de extremo a extremo |
| Modelos hidráulicos | Modelo importado no necesariamente representa la red física | Comparación con mediciones autorizadas, topología y aprobación de ingeniero |
| CRS / georreferenciación | Datos MAGNA-SIRGAS pueden dañarse si solo se asigna CRS en lugar de reproyectar | Corpus por EPSG, control de coordenadas y puntos de referencia conocidos |
| Respaldo y restauración | La instalación debe recuperarse sin pérdida silenciosa | Restauración limpia y en sitio, hashes, conteos y smoke tests |
| Dependencias y supply chain | Versiones nuevas de Python/Node/Postgres requieren compatibilidad | Lockfiles, hashes, escáneres, SBOM y rebuild reproducible |
| Carga y workers | Simulaciones y auditorías pueden consumir memoria y bloquear colas | Prueba concurrente con redes grandes, límites, colas y recuperación |
| Licencias de datasets | Algunas redes del corpus no tienen licencia de datos verificada | Matriz de redistribución y exclusión de material no autorizado de demos |
| Claims comerciales | Prometer capacidades no validadas crea riesgo contractual y reputacional | Matriz claim → función → prueba → evidencia → aprobación |

## 42.8. Backlog de convergencia derivado de la auditoría

Prioridades:

### P0 — Producto, nueva web y publicación

1. Cerrar el CI de F24b, inspeccionar fallos y ejecutar la verificación local/PC exigida por el Plan Maestro.
2. No reparar la landing antigua; mantenerla fuera de producción y planificar su eliminación segura del repositorio.
3. Aprobar identidad, arquitectura de información, diseño y stack de la nueva web según la sección 44.
4. Construir la nueva web comercial desde cero, con páginas, contenido, navegación y responsive definidos.
5. Implementar contacto/demo real, privacidad, consentimiento, anti-spam y registro de leads.
6. Aplicar la matriz de claims: no logos, clientes, cifras de IA, resultados ni integraciones sin evidencia y autorización.
7. Añadir CI propio para la nueva web: lint, typecheck, tests, build, E2E, accesibilidad y enlaces.
8. Definir dominio, despliegue, SEO, metadatos, sitemap, robots y analítica respetuosa de privacidad.
9. Resolver las reglas RAS que el Plan Maestro deja pendientes de revisión profesional antes de usar dictámenes como producto comercial.
10. Obtener datos reales autorizados y planificar F17 antes de vender predicción o calibración validada.

### P1 — Antes de escalar a clientes y entidades públicas

11. Consolidar arquitectura web pública + aplicación + API y sus dominios.
12. Completar F20 (instalación on-prem) con instalación limpia, actualización, soporte y rollback.
13. Completar F22 (protección de datos, accesibilidad y regulación) con revisión legal/técnica.
14. Completar F23 (observabilidad, seguridad de dependencias, carga y documentación).
15. Probar multi-tenant de extremo a extremo en un entorno desplegado.
16. Definir y ejecutar estrategia de migración de marca Aquality/Aquarity antes de compra de dominio.
17. Publicar la nueva web con README, pipeline de despliegue, analítica, monitorización y rollback.
18. Sustituir badges estáticos por estado CI automático y métricas de tests reales.
19. Validar costos reales de infraestructura con carga representativa y preparar SLA/soporte.

### P2 — Después de demostrar adopción de Utility

20. Construir Territorio como módulo basado en un adoptante regional y un caso de uso real.
21. Construir el agente por herramientas tipadas, permisos, trazas y evaluación; no como chatbot superficial.
22. Avanzar SCADA, telemetría y analítica avanzada solo con operador, protocolos, datos y casos de uso confirmados.
23. Expandir a PTAR, alcantarillado y drenaje únicamente con modelos y pruebas específicas de esos dominios.

**Regla de priorización:** la nueva web es un entregable del lanzamiento 1.0 y debe construirse en paralelo con la preparación comercial, pero no debe retrasar la validación hidráulica, seguridad, instalación y soporte del producto. La landing antigua no forma parte del alcance de reparación.

## 42.9. Criterio de aceptación de la auditoría completa

Esta revisión no se considera auditoría técnica final hasta completar:

- [ ] Descargar/checkout del commit exacto en entorno aislado.
- [ ] Ejecutar todos los jobs del CI y conservar logs/artifacts.
- [ ] Ejecutar suite backend con Redis y Valkey y explicar cualquier diferencia.
- [ ] Ejecutar E2E dos veces seguidas, axe AA y regresión visual.
- [ ] Construir y probar landing de manera independiente.
- [ ] Ejecutar compose de producción desde entorno limpio.
- [ ] Completar backup, restauración limpia y restauración en sitio.
- [ ] Ejecutar escaneo de secretos, dependencias, imágenes y configuración.
- [ ] Revisar todos los endpoints y roles, incluidos WebSockets si existen.
- [ ] Revisar RLS y accesos indirectos a través de workers, Martin y almacenamiento.
- [ ] Revisar migraciones Alembic y compatibilidad de actualización desde instalación anterior.
- [ ] Ejecutar corpus EPANET completo y registrar redes/licencias.
- [ ] Hacer prueba de carga y recuperación de workers.
- [ ] Verificar en PC/servidor con capturas y datos autorizados.
- [ ] Entregar inventario automatizado de todas las referencias de marca para Aquality → Aquarity.
- [ ] Registrar defectos con severidad, evidencia, responsable y criterio de cierre.

## 42.10. Diagrama de decisión: de repositorio a producto publicable

~~~mermaid
flowchart TD
    REPO[Repositorio y rama exacta] --> STATIC[Auditoría estática y documental]
    STATIC --> MATRIX[Matriz: existe / parcial / pendiente / bloqueante]
    MATRIX --> FIXP0[Corregir P0: landing, claims, CI, seguridad]
    FIXP0 --> CI[CI completo y repetible]
    CI --> DEPLOY[Compose de producción limpio]
    DEPLOY --> RESTORE[Backup, restore y rollback]
    RESTORE --> DATA[Datos reales autorizados y validación de ingeniería]
    DATA --> GATE{¿Cumple gates técnicos y de producto?}
    GATE -- No --> BACKLOG[Backlog priorizado con evidencia]
    BACKLOG --> FIXP0
    GATE -- Sí --> BRAND[Decisión final de marca y dominio]
    BRAND --> WEB[Web pública + plataforma publicada]
    WEB --> PILOT[Piloto externo con alcance y soporte]
    PILOT --> CONTRACT[Conversión a contrato y renovación]
~~~

## 42.11. Instrucción para Codex y agentes de IA

Antes de implementar una tarea derivada de esta propuesta:

1. Leer `AGENTS.md`, `docs/proximos-pasos/PLAN_MAESTRO.md`, `PRODUCT.md`, `DESIGN.md` y ADR relacionadas.
2. Inspeccionar el código existente y sus tests antes de crear archivos o duplicar módulos.
3. Clasificar la tarea como corrección, refactor, integración, nueva capacidad o documentación.
4. Identificar qué evidencia demuestra el estado actual.
5. No inferir que un módulo está terminado por el nombre de una ruta, componente o archivo.
6. No cambiar datos persistentes, nombres de volúmenes, esquema, contratos API ni DNS con reemplazos globales.
7. Para cada cambio, añadir pruebas y actualizar documentación que quedó obsoleta.
8. Ejecutar el subconjunto de pruebas relevante y el CI completo antes de solicitar aceptación.
9. No marcar fases del Plan Maestro como hechas sin cumplir sus criterios de aceptación y aprobación humana.
10. Reportar con claridad qué se ejecutó, qué no pudo ejecutarse y qué queda sin verificar.

**Regla central:** el roadmap se deriva de evidencia del repositorio y de validación con usuarios/datos reales. El código existente se reutiliza cuando cumple los criterios; se corrige cuando falla; se reemplaza solo con justificación técnica. No reconstruir por preferencia estética ni anunciar capacidades que todavía no están demostradas.

---

## 42.12. Protocolo permanente de registro y seguimiento de hallazgos

Esta auditoría no debe quedar como una fotografía aislada. Cada revisión posterior del repositorio debe actualizar este mismo documento y conservar un historial comprensible de los problemas relevantes.

### Registro obligatorio por hallazgo

| Campo | Qué debe documentarse |
|---|---|
| ID | Identificador estable (por ejemplo, `AUD-001`) |
| Fecha y revisión | Fecha, rama y commit exacto inspeccionado |
| Ubicación | Ruta del archivo, módulo, función o flujo afectado; líneas cuando sea posible |
| Evidencia | Error reproducible, resultado de CI, prueba, configuración o fragmento concreto que sustente el hallazgo |
| Clasificación | Bug confirmado, vulnerabilidad, riesgo, deuda técnica, inconsistencia documental o capacidad pendiente |
| Severidad | P0 bloqueante/crítico, P1 alto, P2 medio o P3 bajo |
| Impacto | Consecuencia técnica, operativa, de seguridad, datos, experiencia o negocio |
| Reproducción | Pasos, entorno, comando y resultado esperado/observado, cuando aplique |
| Recomendación | Corrección o mitigación concreta, con dependencias y criterios de aceptación |
| Estado | Abierto, en análisis, en corrección, corregido, verificado o aceptado con riesgo |
| Verificación | PR/commit, pruebas ejecutadas y evidencia que demuestra el cierre |

### Reglas para no confundir evidencia con suposiciones

1. No llamar bug confirmado a algo inferido solo por lectura parcial; clasificarlo como riesgo o hipótesis pendiente de verificación.
2. No declarar una corrección como cerrada porque exista un commit: ejecutar la prueba pertinente y registrar el resultado.
3. Separar fallas reproducibles de funcionalidades no implementadas, limitaciones conocidas y decisiones deliberadas de arquitectura.
4. Registrar también fallas detectadas en CI, despliegue, migraciones, dependencias, Docker/Compose, seguridad, permisos multi-tenant, datos, UX y documentación cuando tengan impacto relevante.
5. Evitar copiar hallazgos duplicados: actualizar el registro existente y conservar su trazabilidad.
6. No incluir secretos, credenciales, datos personales ni detalles sensibles de infraestructura de clientes en este documento.
7. En cada auditoría, actualizar la fecha de corte, rama, commit, método, límites y estado del CI. Indicar qué pruebas se ejecutaron realmente y cuáles no.
8. Mantener una lista de hallazgos abiertos y una lista de cierres verificados; no borrar silenciosamente un problema histórico.
9. Si un hallazgo cambia de severidad o alcance, explicar por qué y dejar constancia.
10. Priorizar por riesgo real para usuarios, datos, seguridad y operación, no por facilidad o atractivo técnico.

**Criterio de cierre:** un hallazgo solo pasa a «verificado» cuando existe evidencia suficiente de que la causa fue corregida y las pruebas relevantes pasan en el entorno indicado. Si no puede reproducirse o comprobarse, debe quedar explícitamente como pendiente de validación.

---

# 43. Orden de trabajo recomendado después de la auditoría

La landing antigua se descarta y no se repara. La nueva web comercial se construye desde cero conforme a la sección 44. La presencia pública debe nacer alineada con las capacidades demostrables de Aquality/Aquarity y separada de la aplicación operativa.

Orden recomendado:

1. **Cerrar la evidencia del commit actual:** terminar CI y registrar causas raíz de los fallos; completar la verificación local exigida para M2.
2. **Ejecutar F29 — investigación del ecosistema tecnológico:** analizar los 17 proyectos con evidencia de repositorio, arquitectura, flujos, código, datos, licencias y mantenimiento. La fase no implementa ni incorpora tecnología; entrega un informe para decidir qué patrones, componentes o estándares merecen una evaluación posterior.
3. **Congelar claims comerciales:** definir qué capacidades pueden comunicarse con evidencia y qué capacidades siguen en desarrollo.
4. **Aprobar marca y arquitectura web:** verificar Aquality/Aquarity, antecedentes de marca y dominios; decidir framework, estructura de páginas, hosting y separación `www` / `app`.
5. **Construir la nueva web desde cero:** UX/UI, contenido, páginas de producto, casos de uso, contacto, privacidad, SEO, accesibilidad, analítica y CI.
6. **Completar gates operativos:** F20, F22, F23, backup/restore, aislamiento multi-tenant y seguridad.
7. **Validar con un operador:** obtener datos autorizados, ejecutar F17, documentar límites y construir un caso de uso medible.
8. **Publicar Aquality/Aquarity 1.0:** web pública y aplicación operativa coherentes, con soporte, seguridad y contenido verificable.
9. **Ejecutar piloto externo:** con producto funcional, alcance contractual y soporte definidos.
10. **Convertir el piloto en contrato recurrente:** medir adopción, tiempo ahorrado, calidad de decisiones, retención y margen.
11. **Expandir Territorio y agente:** priorizar con evidencia de demanda y capacidad de entrega.

Este orden no cambia automáticamente los estados de `PLAN_MAESTRO.md`; requiere la decisión del usuario sobre cómo reconciliar el plan histórico, M2 y esta propuesta post-M2.

---

# 44. Nueva web comercial — construir desde cero (reemplazo de la landing heredada)

## 44.1. Decisión de alcance

La landing ubicada en `frontend/aquality-landing` es un artefacto heredado que el usuario planea eliminar. **No se debe reparar, rediseñar ni migrar por partes.** Se construirá una web nueva, desde cero, con identidad, arquitectura de información, sistema visual, contenido y componentes propios.

La nueva web no es la aplicación de operación ni un dashboard público. Su trabajo es explicar el producto, demostrar credibilidad, convertir visitantes relevantes en conversaciones comerciales y servir como puerta de entrada a la plataforma.

Separación de responsabilidades:

- **Web pública:** adquisición, explicación, casos de uso, confianza, documentación comercial y contacto.
- **Aplicación `app`:** autenticación, datos de operadores, redes, simulaciones, informes, campo y herramientas de ingeniería.
- **API/servicios:** lógica de negocio y datos; no exponer secretos ni endpoints privados a la web pública.

## 44.2. Objetivos y públicos

Públicos prioritarios:
1. Empresas de servicios públicos de acueducto y alcantarillado.
2. Gerencias técnicas, operaciones, planeación, pérdidas y mantenimiento.
3. Municipios, departamentos, gestores PDA y entidades territoriales.
4. Consultoras, diseñadores e interventores de proyectos hidráulicos.
5. Socios tecnológicos, universidades y aliados de implementación.

La web debe permitir que cada público identifique rápidamente:
- qué problema resuelve la plataforma;
- para qué tipo de organización sirve;
- qué datos requiere y qué entrega;
- qué funciones están disponibles hoy y cuáles dependen de telemetría o integración;
- cómo se implementa, protege y soporta;
- cómo solicitar una demostración o diagnóstico.

No debe intentar vender todos los módulos a todos los públicos en la primera pantalla.

## 44.3. Arquitectura de información propuesta

~~~mermaid
flowchart TD
    HOME[Inicio] --> SOL[Soluciones]
    HOME --> PLAT[Plataforma]
    HOME --> SECT[Industrias y entidades]
    HOME --> CASOS[Casos de uso]
    HOME --> RECURSOS[Recursos]
    HOME --> NOS[Empresa]
    HOME --> CONTACT[Solicitar diagnóstico / demo]
    SOL --> UT[Utility]
    SOL --> TER[Territorio]
    SOL --> ING[Ingeniería]
    PLAT --> CORE[Gemelo hidráulico y GIS]
    PLAT --> AGENT[Agente técnico, cuando esté disponible]
    PLAT --> DATA[Datos, integraciones y seguridad]
    SECT --> ESP[Operadores]
    SECT --> GOV[Municipios y PDA]
    SECT --> CONS[Consultoras e interventoría]
    CASOS --> PRESS[Presión y continuidad]
    CASOS --> CLOSE[Cierres y escenarios]
    CASOS --> AUD[Auditoría y validación]
    CASOS --> FIELD[Trabajo de campo]
    RECURSOS --> DOCS[Guías y documentación]
    RECURSOS --> INS[Notas técnicas]
~~~

Páginas mínimas del lanzamiento:
- **Inicio:** propuesta de valor, problemas, resumen de capacidades verificadas y CTA.
- **Plataforma:** arquitectura funcional, módulos disponibles, requisitos de datos y límites.
- **Soluciones:** Utility, Territorio e Ingeniería, presentadas como líneas de producto con estado real claramente indicado.
- **Casos de uso:** presión, cierres, escenarios, inventario GIS, auditoría, campo y reportes, únicamente cuando exista evidencia demostrable.
- **Sectores:** operadores, entidades territoriales/PDA y firmas de ingeniería.
- **Seguridad y despliegue:** aislamiento, control de acceso, trazabilidad, despliegue cloud/on-prem solo en la medida que esté validado.
- **Recursos:** artículos técnicos, guías, glosario y documentación pública seleccionada.
- **Empresa:** misión, equipo, contacto institucional y datos legales solo cuando estén confirmados.
- **Contacto:** solicitar demo, diagnóstico o conversación técnica.

No crear página de precios públicos hasta que exista política comercial y modelo de costos validados. No publicar nombres de clientes, testimonios o casos sin autorización.

## 44.4. Mensaje central y reglas de contenido

Posicionamiento propuesto:

**“Infraestructura digital para entender, modelar y gestionar sistemas de agua.”**

La web debe comunicar que Aquality/Aquarity conecta información geográfica, modelos hidráulicos y flujos de ingeniería para ayudar a operadores y entidades a tomar decisiones con evidencia.

Pilares de mensaje:
- **Conocimiento de la red:** inventario GIS, estructura de activos y calidad de datos.
- **Ingeniería hidráulica:** simulación EPANET/WNTR, escenarios y análisis de operación.
- **Gestión y evidencia:** auditorías, trabajo de campo, trazabilidad y documentación.
- **Inteligencia asistida:** agente técnico y analítica, solo en las capacidades efectivamente implementadas y validadas.
- **Gobierno del dato:** permisos, procedencia, confianza, aprobaciones humanas y seguridad.

Matriz obligatoria de contenido:

| Tipo de afirmación | Condición para publicarla |
|---|---|
| Funcionalidad disponible | Código implementado + prueba reproducible + demo funcional |
| Métrica de precisión/ahorro | Dataset, método, baseline, período, métrica y aprobación documentados |
| Integración con tercero | Integración ejecutada y probada; aclarar alcance y versión |
| Cliente/aliado/testimonio | Relación real y autorización escrita para publicar |
| Cumplimiento normativo | Revisión profesional/legal y alcance exacto; no decir “certificado” sin certificación |
| IA predictiva | Datos reales suficientes, evaluación independiente y límites explicados |
| Telecontrol | Distinguir simulación, orden registrada y actuación física real |
| Disponibilidad cloud/on-prem | Instalación, monitoreo, backup, soporte y recuperación probados |

La web debe evitar absolutos como “predice cualquier fuga”, “elimina pérdidas”, “controla toda la red” o “cumple toda la normativa”. Las limitaciones deben explicarse sin debilitar la propuesta: una plataforma de ingeniería seria muestra la procedencia y la confianza de sus resultados.

## 44.5. Diseño y experiencia de usuario

Diseñar un sistema visual nuevo, no una copia de la landing heredada:
- identidad visual sobria, tecnológica y vinculada al agua/infraestructura;
- tipografía legible y jerarquía consistente;
- mapas, redes, diagramas y visualizaciones reales como recursos visuales principales;
- animación discreta, con respeto a `prefers-reduced-motion`;
- diseño responsive mobile-first;
- contraste WCAG 2.2 AA como objetivo de aceptación;
- componentes accesibles por teclado y lectores de pantalla;
- evitar dashboards falsos o gráficas aleatorias usadas como prueba del producto.

El diseño debe priorizar claridad y confianza institucional por encima de efectos visuales. Las imágenes de la plataforma deben proceder de una demo real con datos sintéticos claramente identificados o de datos autorizados y anonimizados.

Entregables de diseño:
1. mapa del sitio y flujos;
2. wireframes desktop/mobile;
3. tokens de color, tipografía, espaciado y componentes;
4. prototipo navegable de páginas principales;
5. revisión de contenido y claims antes de frontend;
6. criterios de aceptación de accesibilidad y responsive.

## 44.6. Arquitectura técnica y despliegue

La decisión de framework se toma comparando el stack actual, mantenibilidad, SEO, rendimiento y capacidad del equipo. No se debe heredar automáticamente Vite ni añadir una tercera tecnología por preferencia estética.

Requisitos técnicos:
- renderizado apropiado para SEO (SSR/SSG según página);
- TypeScript y componentes mantenibles;
- contenido desacoplado de componentes cuando facilite actualización;
- formularios conectados a un backend seguro o proveedor CRM autorizado;
- validación server-side, rate limiting y anti-spam;
- consentimiento y política de tratamiento de datos colombiana;
- analítica con minimización de datos y configuración de privacidad;
- metadatos, Open Graph, canonical, sitemap.xml y robots.txt;
- rendimiento Core Web Vitals y optimización de imágenes;
- CSP y cabeceras seguras compatibles con recursos externos realmente usados;
- entornos local, staging y producción;
- secretos solo en backend/gestor de secretos;
- logs, monitorización, backups de contenido/configuración y rollback.

Arquitectura de dominios objetivo a evaluar:
- `www.<dominio>` o dominio raíz: web pública.
- `app.<dominio>`: aplicación operativa.
- API: mismo origen seguro de la app o subdominio dedicado solo después de probar CORS, cookies, CSRF y autenticación.
- `docs.<dominio>`: documentación pública opcional.

No fijar dominio, DNS, proveedor ni nombre comercial definitivo hasta completar la revisión de marca y la decisión Aquality/Aquarity. La web pública no debe compartir sesiones, almacenamiento de navegador ni permisos de la aplicación privada.

## 44.7. Captación comercial y CRM

El CTA principal debe ser una acción concreta: **“Solicitar diagnóstico”** o **“Solicitar demostración técnica”**. Elegir una principal y una secundaria; no crear formularios diferentes sin necesidad.

Campos iniciales mínimos:
- nombre y correo profesional;
- organización y cargo;
- tipo de organización;
- municipio/departamento;
- necesidad principal;
- consentimiento de tratamiento de datos.

No solicitar contraseñas, archivos sensibles, planos de redes críticas ni credenciales SCADA mediante el formulario público.

Flujo:

~~~mermaid
flowchart TD
    VIS[Visitante] --> FORM[Formulario público]
    FORM --> VALID[Validación y anti-spam]
    VALID --> CONS[Registro de consentimiento]
    CONS --> CRM[CRM / bandeja comercial]
    CRM --> ACK[Confirmación al visitante]
    CRM --> TRIAGE[Clasificación por segmento y necesidad]
    TRIAGE --> MEET[Reunión de descubrimiento]
    MEET --> QUAL[Calificación técnica y comercial]
    QUAL --> PILOT[Propuesta de diagnóstico o piloto]
~~~

El lead debe tener estado, fecha, origen, segmento, necesidad, responsable y próxima acción. La web no debe afirmar “solicitud recibida” si el backend no confirmó el registro.

## 44.8. SEO, analítica y confianza

SEO:
- investigación de términos por intención: software de gestión de acueductos, modelación hidráulica, gemelo digital hidráulico, GIS de redes, gestión de pérdidas, monitoreo de proyectos de agua;
- una intención principal por página;
- títulos/descripciones únicos;
- enlaces internos claros;
- datos estructurados solo cuando correspondan;
- sitemap y Search Console;
- contenido técnico original, no páginas creadas solo para posicionar.

Analítica:
- medir visitas por página, CTA, formularios completados y origen de leads;
- no recopilar datos sensibles de redes, usuarios finales ni infraestructura crítica;
- documentar cookies y consentimiento cuando aplique;
- definir retención y acceso a métricas.

Confianza:
- datos legales y contacto institucional verificados;
- política de privacidad, tratamiento de datos y términos;
- página de seguridad con controles reales, no certificaciones inventadas;
- changelog o novedades cuando haya releases públicas;
- documentación técnica seleccionada sin revelar topología, credenciales, vulnerabilidades ni detalles operativos de clientes.

## 44.9. Plan de construcción por fases

| Fase | Trabajo | Resultado |
|---|---|---|
| W0 — Estrategia | Marca, público, propuesta de valor, claims, dominio y arquitectura | Brief aprobado |
| W1 — Contenido | Sitemap, textos, casos de uso y matriz de evidencia | Contenido aprobado |
| W2 — Diseño | Wireframes, sistema visual, responsive y prototipo | Diseño aprobado |
| W3 — Base técnica | Repositorio/app, framework, CI, hosting de staging, SEO técnico | Esqueleto desplegado |
| W4 — Páginas | Inicio, plataforma, soluciones, sectores, casos, empresa y contacto | Sitio navegable |
| W5 — Conversión | Formulario, CRM, privacidad, anti-spam y notificaciones | Captación funcional |
| W6 — Calidad | E2E, accesibilidad, rendimiento, seguridad, enlaces y SEO | Release candidate |
| W7 — Publicación | DNS, TLS, analítica, monitorización y rollback | Web pública 1.0 |
| W8 — Optimización | Analizar leads, entrevistas y conversión; mejorar contenido | Iteración basada en datos |

Cada fase termina con evidencia: PR, tests, capturas, URL de staging o producción y aprobación humana. No declarar terminada una fase solo por haber generado componentes.

## 44.10. Criterios de aceptación de la nueva web 1.0

- [ ] Identidad y dominio aprobados después de revisión de marca.
- [ ] Sitemap y público objetivo definidos.
- [ ] Todas las páginas principales implementadas y navegables.
- [ ] Contenido revisado por producto/ingeniería y claims vinculados a evidencia.
- [ ] Ningún logo, cliente, cifra o testimonio sin autorización y soporte.
- [ ] Formularios funcionales, con consentimiento, anti-spam y confirmación real.
- [ ] Leads llegan al destino comercial acordado y se pueden rastrear.
- [ ] App privada separada y no indexada.
- [ ] Diseño responsive en móviles, tabletas y escritorio.
- [ ] WCAG 2.2 AA revisado con pruebas automáticas y manuales.
- [ ] SEO técnico, sitemap, robots, canonical y Open Graph.
- [ ] Rendimiento medido en páginas representativas.
- [ ] CI: lint, typecheck, tests, build, E2E y accesibilidad.
- [ ] Staging y producción con TLS, headers, logs y monitorización.
- [ ] Backups/rollback y responsable de operación definidos.
- [ ] Política de privacidad, términos y contacto institucional publicados.
- [ ] README operativo y guía de publicación actualizados.

## 44.11. Eliminación segura de la landing antigua

La eliminación se ejecutará como tarea independiente, después de confirmar referencias:

1. Buscar imports, workflows, Dockerfiles, compose, scripts, documentación y enlaces que mencionen `frontend/aquality-landing`.
2. Confirmar que no se publica desde ningún entorno y que no contiene contenido o recursos que deban archivarse.
3. Eliminar el directorio y dependencias exclusivas; actualizar lockfiles y scripts raíz.
4. Retirar assets duplicados o no autorizados.
5. Ejecutar CI completo y buscar referencias residuales.
6. Registrar el cambio en Git; no reescribir historia.
7. Verificar que el build de la aplicación operativa y despliegue de backend no dependían de la landing.

No borrar el frontend operativo `frontend/aquality-web`. Son aplicaciones distintas.

## 44.12. Instrucción para agentes de IA

Cuando se implemente la nueva web:
- no leer ni copiar la landing heredada como fuente de diseño o contenido;
- usar la sección 44 como especificación y pedir aprobación para decisiones no resueltas;
- inspeccionar el stack y los workflows raíz antes de crear un proyecto;
- evitar duplicar sistemas de diseño, formularios, analítica o componentes;
- construir páginas con datos y capturas reales o demos sintéticas claramente rotuladas;
- nunca inventar clientes, métricas, precios, certificaciones, casos ni integraciones;
- entregar cada fase con pruebas, capturas y URL verificable;
- mantener separación estricta entre web pública y aplicación privada.

**Resultado buscado:** una presencia web nueva, profesional y técnicamente coherente, que venda la capacidad real de la plataforma, atraiga operadores y entidades territoriales adecuados y convierta el interés en oportunidades comerciales trazables.

---



# 45. Benchmark de proyectos abiertos y referencias para la arquitectura de Aquality

**Fecha de revisión de fuentes:** 8 de diciembre de 2026.  
**Alcance:** evaluación documental de los 17 proyectos enumerados por el usuario. Se revisaron documentación y repositorios oficiales disponibles; esto no equivale a una auditoría completa de código, pruebas de rendimiento ni revisión jurídica de licencias.

## 45.1. Conclusión ejecutiva

Aquality no debe reemplazar su arquitectura por una de estas plataformas ni instalar todas en paralelo. La lista mezcla motores hidráulicos, bibliotecas científicas, sistemas GIS, plataformas IoT, brokers de mensajería, visores 3D, prototipos académicos y un competidor comercial. No son alternativas equivalentes.

La recomendación es usar un **modelo de referencias por capas**:

- **Motor de cálculo:** mantener EPANET como formato y base de interoperabilidad; evaluar OWA-EPANET 2.3.x como motor avanzado, sin abandonar EPANET 2.2 en producción hasta superar pruebas de regresión.
- **Automatización y análisis hidráulico:** mantener WNTR como interfaz científica Python y orquestación de simulaciones.
- **Referencia funcional de gestión integral de redes:** GISWATER, especialmente su modelado de activos, flujos de ingeniería, esquema de datos y conexión GIS–EPANET–SWMM. No copiar su arquitectura completa ni sustituir automáticamente el modelo PostGIS propio de Aquality.
- **Interoperabilidad:** estudiar y mapear los FIWARE Smart Data Models para agua; adoptar sus conceptos y esquemas donde aporten interoperabilidad.
- **Web cartográfica:** conservar Next.js + MapLibre + Martin como base 2D actual. Considerar CesiumJS solo para casos 3D que realmente aporten información; evaluar TerriaJS para un portal territorial de capas, no como reemplazo automático de la aplicación de operación.
- **Telemetría futura:** MQTT/Mosquitto puede ser una capa de transporte. Solo cuando exista telemetría de un operador se debe comparar si basta con un broker y servicios propios o si se necesita una plataforma IoT como OpenRemote, ThingsBoard o Ditto.
- **Ciberseguridad industrial:** DHALSIM es una referencia para crear un entorno de pruebas de co-simulación hidráulica y redes de control; no es el núcleo funcional de Aquality.
- **Producto y experiencia de usuario:** Qatium sirve como benchmark comercial de flujos y UX; no es software abierto ni arquitectura para copiar.

**Decisión principal:** si se elige un solo proyecto como referencia de producto de agua, estudiar **GISWATER**. Si se elige la base técnica del gemelo hidráulico, guiarse por la combinación **OWA-EPANET + WNTR**. Son decisiones distintas y complementarias.

## 45.2. Evaluación individual de los 17 proyectos

| N.º | Proyecto | Qué aporta realmente | Evaluación para Aquality | Decisión |
|---:|---|---|---|---|
| 1 | EPANET (EPA) | Motor y formato de referencia para hidráulica y calidad del agua en redes a presión; interoperabilidad mediante INP y Toolkit. | Es la base científica y de intercambio que Aquality ya utiliza. | **Conservar como estándar de compatibilidad.** |
| 2 | OWA-EPANET | Implementación comunitaria del motor con funcionalidades ampliadas. La rama 2.3 incorpora PDD, FAVAD para fugas dependientes de presión, válvula posicional y balance de flujo. | Puede aportar mejoras para modelos avanzados, pero la diferencia de versión importa: Aquality documenta hoy WNTR/EPANET 2.2. | **Evaluar como evolución del motor**, mediante adaptador y pruebas comparativas; no actualizar a ciegas. |
| 3 | EPANET-UI | Aplicación de escritorio multiplataforma para construir, editar, simular y visualizar modelos; utiliza OWA-EPANET 2.3 y soporta MSX e importación GIS/CAD/CSV. | Es una herramienta de ingeniería de escritorio, no un backend SaaS ni un componente de Next.js. Sirve para estudiar edición, informes y experiencia de modelación. | **Usar como referencia y banco de comparación**, no integrar su UI en Aquality. |
| 4 | EPANET-RTX | Biblioteca de extensión para mover datos entre una base SCADA, análisis de series temporales y un solver hidráulico. | La descripción como “extensión oficial de la EPA” es imprecisa: el repositorio es de OpenWaterAnalytics y documenta un equipo de varias instituciones y organizaciones. Encaja como referencia futura para el flujo telemetría–modelo. | **Estudiar en F18/F19**, después de definir conectores y datos reales; comprobar compatibilidad y estado de mantenimiento antes de incorporarlo. |
| 5 | WNTR | Biblioteca Python compatible con EPANET para crear/modificar redes, simular hidráulica y calidad, introducir fugas/averías, probar reparaciones y medir resiliencia. | Encaja directamente con Python, FastAPI, Celery y el motor existente. No es por sí mismo una plataforma de IA ni un detector de fugas entrenado. | **Conservar como pieza central de cálculo y análisis.** |
| 6 | GISWATER | Solución especializada de ciclo integral del agua construida alrededor de QGIS, PostgreSQL/PostGIS y lógica Python/PL-SQL; conecta EPANET, SWMM, GIS y procesos de ingeniería. | Es el referente de dominio más cercano al producto completo Utility. Su arquitectura está centrada en QGIS y un modelo de base de datos propio; Aquality ya tiene aplicación web y servicios propios. Su licencia principal es GPL-3.0. | **Estudiar a fondo como referencia funcional y de modelo de dominio; no hacer un fork ni importar su esquema completo sin ADR y análisis de licencia.** |
| 7 | DHALSIM | Co-simulación de WNTR/EPANET con Mininet y MiniCPS para emular sistemas de control industrial y capturar tráfico de PLC, SCADA y equipos de red. | Tiene orientación de investigación y ciberseguridad de sistemas ciberfísicos. No es una plataforma SCADA de producción ni un producto listo para instalar al operador. | **Referencia para laboratorio de seguridad y pruebas de F18/F23.** |
| 8 | DigitalTwin-Water-ML | Repositorio de investigación con notebooks y modelos LSTM/Prophet para pronóstico de consumo y análisis de fugas, con datos de poblaciones españolas. Licencia MIT indicada en el repositorio. | Puede ayudar a estudiar experimentos de series temporales, variables exógenas y métricas. No demuestra rendimiento generalizable a Colombia ni equivale a un producto de ML desplegable y validado. | **Usar como referencia experimental y baseline**, no copiar sus modelos a producción sin backtesting local. |
| 9 | Water Twin (juniormeme/watertwin) | Aplicación demostrativa con un modelo hidráulico propio simplificado, interfaz de monitoreo, escenarios y visualización 3D; simula bombas, válvulas y tanques sin sensores físicos. | Es útil para inspirarse en escenarios y presentación 3D, pero la telemetría es simulada y el modelo descrito usa integración Euler Forward y comunicación local por archivos; no es un motor EPANET ni un gemelo validado de una red real. El repositorio pide consultar al autor sobre la licencia. | **No reutilizar código ni tratarlo como referencia de exactitud hidráulica.** Solo inspiración conceptual después de revisión. |
| 10 | Eclipse Ditto | Framework de gemelos de dispositivos: estado reportado/deseado, APIs HTTP/WebSocket/SSE, conexiones MQTT/Kafka/AMQP y políticas de acceso. Licencia EPL-2.0. | Resuelve estado y sincronización de activos conectados; no ejecuta cálculos hidráulicos, no sustituye WNTR y no es una aplicación water utility terminada. Añadirlo duplicaría parte del dominio y operación actual. | **Mantener como opción futura si la gestión de estado de dispositivos físicos se vuelve compleja.** |
| 11 | FIWARE | Ecosistema de componentes y estándares para contexto e interoperabilidad. Su repositorio SmartWater contiene modelos para distribución, consumo, aguas residuales, calidad y gestión EPANET. | Los modelos de datos son especialmente relevantes para normalizar intercambio entre operadores, municipios, sensores y sistemas externos. Adoptar FIWARE completo ahora añadiría un context broker y otra arquitectura de datos sin necesidad demostrada. | **Priorizar Smart Data Models como referencia de interoperabilidad**, no desplegar todo FIWARE en el MVP. |
| 12 | OpenRemote | Plataforma IoT con modelo de activos, reglas, protocolos, APIs, mapas, dashboards, multi-tenancy y gateways. Su núcleo se publica bajo AGPLv3. | Es una solución amplia para administrar IoT y automatizaciones, pero duplicaría usuarios, roles, activos, reglas y parte de la interfaz de Aquality. AGPLv3 requiere evaluar cuidadosamente modificaciones y software que interactúe estrechamente con la plataforma. | **No incorporarla ahora. Compararla en una decisión futura de plataforma IoT.** |
| 13 | ThingsBoard Community Edition | Plataforma IoT para dispositivos, telemetría, reglas, alarmas y dashboards; soporta MQTT y otros protocolos. | Técnicamente es útil para prototipar adquisición y visualización. Advertencia importante: desde ThingsBoard 4.4 el repositorio declara Business Source License 1.1 (BUSL), una licencia source-available; versiones anteriores a 4.4 permanecen bajo Apache 2.0. No asumir que la edición actual tiene las mismas libertades comerciales de versiones anteriores. | **Solo prueba de concepto aislada, previa revisión de la licencia exacta y sus límites comerciales.** |
| 14 | CesiumJS | Biblioteca JavaScript para globos, mapas 3D, terreno, 3D Tiles, modelos glTF y visualización espacio-temporal; Apache 2.0. | Puede ser útil para estaciones, plantas, terreno, infraestructura superficial o grandes escenas 3D. No aporta por sí sola modelación hidráulica ni reemplaza GIS/PostGIS. | **Evaluar únicamente ante un caso 3D concreto. MapLibre sigue siendo suficiente para la cartografía 2D actual.** |
| 15 | TerriaJS | Framework para exploradores de catálogos geoespaciales 2D/3D, federación de capas y datos temporales; se apoya en Cesium y tiene fallback 2D. | Es interesante para un portal Aquality Territorio con muchas capas, fuentes públicas y datos de varias entidades. Puede resultar excesivo para la interfaz técnica de Utility. | **Estudiar como referencia o posible base de un visor territorial separado**, no sumarlo al mapa operativo sin justificarlo. |
| 16 | Eclipse Mosquitto | Broker MQTT ligero que implementa MQTT 5.0, 3.1.1 y 3.1. | Es una pieza de transporte pub/sub, no una plataforma de gemelo digital, gestor de activos, almacenamiento histórico ni motor hidráulico. Puede convivir con la arquitectura actual. | **Candidato para el futuro pipeline de telemetría**, cuando existan dispositivos y una necesidad operativa real. |
| 17 | Qatium | Plataforma comercial de agua; ofrece visualización de redes, construcción de modelos desde GIS, conexión AMI/SCADA, anomalías y escenarios. | Es el benchmark comercial más cercano a la experiencia de operador que Aquality quiere ofrecer. No es open source ni una base para reutilización de código. Sus páginas oficiales del plan gratuito muestran límites distintos (una página indica 5.000 puntos/1 usuario y otra Q-one hasta 8.000 puntos/3 usuarios); confirmar condiciones directamente antes de depender de ese plan. | **Usar para benchmarking funcional, UX, onboarding y prioridades de valor. No copiar código ni asumir condiciones comerciales permanentes.** |

## 45.3. Qué significa esta evaluación para la arquitectura actual

La arquitectura documentada de Aquality ya contiene:

- Backend Python/FastAPI y tareas Celery.
- WNTR/EPANET 2.2 como motor hidráulico.
- PostgreSQL 18 + PostGIS 3.6.
- Next.js 16 + React 19.
- MapLibre GL y Martin para cartografía/teselas.
- Almacenamiento de objetos y despliegue en Docker Compose.

Por tanto, la integración recomendada no es sustituir componentes, sino definir límites y contratos:

~~~mermaid
flowchart TB
    GIS[GIS / Catastro / archivos INP] --> ING[Ingesta y validación Aquality]
    SDM[FIWARE Smart Water Models] -. mapeo e interoperabilidad .-> ING
    ING --> PG[(PostgreSQL + PostGIS)]
    PG --> MODEL[Modelo hidráulico versionado]
    MODEL --> WNTR[WNTR / EPANET]
    OWA[OWA-EPANET 2.3.x] -. motor alternativo bajo evaluación .-> WNTR
    WNTR --> RESULTS[Resultados y métricas verificadas]
    RESULTS --> API[FastAPI + Celery]
    API --> WEB[Next.js + MapLibre + Martin]
    SCADA[SCADA / sensores futuros] --> MQTT[Mosquitto / MQTT]
    MQTT --> ADAPT[Adaptador de telemetría]
    ADAPT --> PG
    ADAPT --> TS[Series temporales y calidad de datos]
    TS --> RESULTS
    SECURITY[DHALSIM] -. pruebas de laboratorio .-> SCADA
    TERRIA[TerriaJS / CesiumJS] -. visor 3D o territorial opcional .-> WEB
~~~

Reglas de arquitectura:

1. El archivo INP continúa siendo un formato de intercambio, no el único modelo de datos interno de Aquality.
2. El modelo de red, sus versiones, aprobación, procedencia y confianza continúan bajo gobierno de Aquality.
3. No debe existir un segundo sistema de verdad para activos hidráulicos si no hay una necesidad explícita.
4. Los motores hidráulicos deben ejecutarse detrás de contratos y pruebas comparables; el frontend no debe ejecutar cálculos distintos a los del backend.
5. Los datos de telemetría deben conservar origen, instante, unidad, calidad, dispositivo, organización y trazabilidad antes de alimentar simulaciones o ML.
6. MQTT transporta eventos; el broker no sustituye la validación, persistencia, normalización ni evaluación hidráulica.
7. Los agentes de IA deben invocar herramientas de dominio de Aquality con permisos, no operar directamente sobre Ditto, Mosquitto, SCADA o la base de datos.
8. No añadir dos plataformas que resuelvan la misma capa sin una ADR que justifique el costo y el dueño operativo.

## 45.4. Decisiones recomendadas por horizonte

| Horizonte | Acción | Referencias | Resultado |
|---|---|---|---|
| Ahora / F23 | Documentar contratos hidráulicos, corpus y pruebas de regresión para versiones de EPANET | EPANET, OWA-EPANET, WNTR | Motor reproducible y comparabilidad |
| Ahora / F23 | Comparar procesos de inventario, topología, edición, GIS y ciclo de ingeniería | GISWATER | Backlog funcional basado en prácticas de dominio |
| Ahora / F22/F28c | Mapear entidades de Aquality a modelos SmartWater | FIWARE Smart Data Models | Interoperabilidad sin cambiar el núcleo |
| Ahora / producto | Analizar journeys de importación, escenarios, aislamiento y anomalías | EPANET-UI, Qatium | Mejora de UX guiada por tareas |
| Laboratorio futuro | Reproducir escenarios de pérdida de conectividad, amenazas y tráfico industrial | DHALSIM | Pruebas de seguridad ciberfísica |
| Cuando haya sensores / F18 | Diseñar ingesta autenticada, MQTT, validación, persistencia y reconciliación de estado | Mosquitto; EPANET-RTX; Ditto | Telemetría real con trazabilidad |
| Si se requiere IoT amplio | Comparar construir internamente frente a OpenRemote o ThingsBoard con costo total y licencia | OpenRemote, ThingsBoard | Decisión explícita de arquitectura IoT |
| Cuando exista caso 3D | Prototipo aislado con terreno, plantas o infraestructura 3D | CesiumJS | Validar utilidad antes de añadir complejidad |
| Desarrollo de Territorio | Prototipo de catálogo de capas y datos federados | TerriaJS; FIWARE | Portal territorial, si el caso de uso lo justifica |
| I+D / ML | Reproducir baselines, medir contra series locales y comparar con modelos actuales | DigitalTwin-Water-ML; WNTR | Evidencia antes de activar predicciones |

## 45.5. Advertencias de compatibilidad y licencias

- **OWA-EPANET vs WNTR:** las capacidades de OWA 2.3.x no implican que todo el stack WNTR de Aquality pueda cambiar de versión sin ajustes. La documentación consultada de WNTR describe compatibilidad explícita con EPANET 2.0.12 y 2.2; probar el vínculo con OWA 2.3.x por separado.
- **EPANET-UI:** es una interfaz de escritorio nueva dentro del ecosistema OpenWaterAnalytics, no el frontend web de Aquality. Su código declara MIT y utiliza OWA-EPANET 2.3.
- **GISWATER:** GPL-3.0. Antes de copiar, modificar o incorporar código o componentes del proyecto en un producto propietario, revisar obligaciones de distribución y arquitectura con asesoría jurídica. Una interoperabilidad por formatos o APIs no debe confundirse automáticamente con incorporar código GPL.
- **OpenRemote:** AGPLv3; revisar especialmente cualquier modificación, servicio de red o software que interactúe estrechamente con componentes de OpenRemote. La propia página de licenciamiento distingue interacción vía API de integración estrecha.
- **Eclipse Ditto:** EPL-2.0; revisar avisos y dependencias de terceros para cualquier distribución.
- **ThingsBoard:** fijar versión exacta y leer licencia aplicable. Desde 4.4, el repositorio declara BUSL 1.1; no tratarlo como Apache 2.0 para nuevos despliegues.
- **Water Twin:** el README pide contactar al autor sobre licencia. No reutilizar ni distribuir código hasta recibir autorización o una licencia inequívoca.
- **DigitalTwin-Water-ML:** el repositorio indica MIT, pero la licencia del código no valida la calidad, procedencia o autorización de los datos de ejemplo.
- **Qatium:** producto propietario. La comparación se limita a capacidades visibles y condiciones comerciales públicas; no se reutilizan sus activos, marca ni código.

## 45.6. Fuentes oficiales consultadas

- [EPA EPANET](https://www.epa.gov/water-research/epanet)
- [OWA-EPANET y versiones](https://github.com/OpenWaterAnalytics/EPANET/releases)
- [EPANET-UI de OpenWaterAnalytics](https://github.com/OpenWaterAnalytics/EPANET-UI)
- [WNTR documentación](https://usepa.github.io/WNTR/)
- [WNTR compatibilidad y descripción](https://github.com/USEPA/WNTR/blob/main/documentation/overview.rst)
- [EPANET-RTX](https://github.com/OpenWaterAnalytics/epanet-rtx)
- [Giswater](https://www.giswater.org/software/)
- [Giswater repositorios](https://github.com/Giswater)
- [DHALSIM](https://github.com/Critical-Infrastructure-Systems-Lab/DHALSIM)
- [DigitalTwin-Water-ML](https://github.com/Homaei/DigitalTwin-Water-ML)
- [Water Twin](https://github.com/juniormeme/watertwin)
- [Eclipse Ditto](https://eclipse.dev/ditto/)
- [FIWARE SmartWater](https://github.com/smart-data-models/SmartWater)
- [OpenRemote](https://docs.openremote.io/docs/introduction/)
- [Licenciamiento OpenRemote](https://openremote.io/open-source/)
- [ThingsBoard](https://github.com/thingsboard/thingsboard)
- [Licencia y cambios ThingsBoard 4.4](https://thingsboard.io/blog/one-thingsboard-source-available/)
- [CesiumJS](https://cesium.com/platform/cesiumjs)
- [TerriaJS](https://docs.terria.io/)
- [Eclipse Mosquitto](https://mosquitto.org/)
- [Qatium platform](https://qatium.com/platform/)
- [Qatium free plan](https://qatium.com/products/free-plan/)
- [Qatium pricing](https://qatium.com/pricing/)

**Resultado de la decisión:** GISWATER será el principal referente de producto y procesos del dominio; OWA-EPANET + WNTR seguirá siendo la referencia del núcleo hidráulico; FIWARE SmartWater será la referencia de interoperabilidad. El resto se adopta solo como biblioteca, laboratorio, benchmark o componente condicional, evitando convertir Aquality en una colección de plataformas superpuestas.

---



# 46. F29 — Investigación integral de proyectos y tecnologías de código abierto para Aquality

**Estado:** fase propuesta; pendiente de aprobación e incorporación formal al `PLAN_MAESTRO.md`.  
**Tipo de fase:** investigación, arquitectura comparativa, revisión de código y evaluación tecnológica.  
**Naturaleza:** una sola fase F29, sin subfases F29a/F29b y sin implementación de producto.  
**Universo de estudio:** los 17 proyectos de la sección 45.  
**Resultado esperado:** evidencia suficiente para decidir qué debemos aprender, reutilizar legalmente, adaptar, interoperar, tomar como referencia o descartar.

## 46.1. Objetivo

Realizar una investigación técnica profunda y sistemática de los 17 proyectos identificados en la sección 45 para determinar **qué podemos aprovechar de su código, arquitectura, algoritmos, modelos de datos, protocolos, procesos de trabajo, experiencia de usuario, pruebas y decisiones de ingeniería**.

La fase no parte de la premisa de que debamos instalar o integrar esas tecnologías. Su propósito es entender cómo están construidas, cómo se utilizan, qué resuelven bien, qué limitaciones tienen y qué ideas pueden orientar la evolución de Aquality.

La investigación debe comparar cada proyecto con el código y la arquitectura reales de Aquality, identificar duplicaciones y brechas, y producir recomendaciones trazables. Una recomendación de reutilización no equivale a una autorización de integración.

## 46.2. Principios y límites de la fase

1. **Investigar antes de adoptar:** ningún proyecto queda seleccionado para integración por aparecer en la lista ni por la conclusión preliminar de la sección 45.
2. **Inspeccionar más allá del README:** revisar código, estructura, dependencias, pruebas, documentación de arquitectura, ejemplos, issues y releases disponibles.
3. **Diferenciar inspiración de reutilización:** una idea de diseño, un patrón arquitectónico, un estándar y una pieza de código tienen implicaciones distintas.
4. **Comparar contra Aquality real:** estudiar qué ya está resuelto en FastAPI, Celery, WNTR/EPANET, PostgreSQL/PostGIS, Next.js, MapLibre y Martin; evitar duplicar funciones.
5. **Verificar versión y fecha:** registrar repositorio upstream, versión/tag y commit exacto analizado, fecha de consulta y estado de mantenimiento.
6. **Tratar licencias como un requisito técnico:** revisar licencia del repositorio, archivos, dependencias, ejemplos y datos por separado; escalar a revisión jurídica cuando exista duda.
7. **No comprometer la arquitectura:** las conclusiones serán insumos para ADR o decisiones posteriores, no cambios automáticos de arquitectura.
8. **No comprometer el producto:** no modificar código de Aquality, esquema de base de datos, contratos API, Docker/Compose, dependencias, frontend, infraestructura o despliegues durante F29.
9. **Experimentos aislados permitidos:** se pueden instalar, ejecutar y medir proyectos en un entorno desechable separado, con datos sintéticos o públicos autorizados. No conectar ese laboratorio a datos de clientes, credenciales, SCADA ni servicios de producción.
10. **No contribuir ni redistribuir sin autorización:** no publicar forks, parches, imágenes, paquetes o código derivado como parte de Aquality durante esta fase.
11. **Documentar incertidumbre:** un aspecto no comprobado queda como pendiente de verificación, no como hecho.
12. **No hay adopción obligatoria:** el resultado válido de investigar un proyecto puede ser no utilizarlo.

**Fuera de alcance explícito:** integrar bibliotecas o servicios en Aquality; desplegar brokers o plataformas IoT; cambiar el motor EPANET; migrar modelos de datos; crear conectores de producción; desarrollar módulos nuevos; rediseñar la interfaz por imitación; habilitar SCADA o telecontrol; contratar licencias; anunciar compatibilidad con terceros; o hacer cambios directos en el Plan Maestro y en el código.

## 46.3. Proyectos incluidos en el estudio

Los 17 proyectos siguientes forman un alcance cerrado para esta fase. Si durante la investigación aparece una dependencia o proyecto adicional, se puede documentar como referencia secundaria, pero no ampliar el alcance principal sin una decisión expresa.

| N.º | Proyecto | Dimensiones específicas que deben investigarse |
|---:|---|---|
| 1 | **EPANET (EPA)** | Arquitectura del motor y Toolkit; estructura INP; representación de nodos, tuberías, bombas, válvulas, patrones, controles y calidad; solvers; unidades; límites; pruebas de referencia; compatibilidad y evolución de versiones. |
| 2 | **OWA-EPANET** | Diferencias de código y comportamiento frente a EPANET EPA; cambios por versión; PDD, FAVAD, válvulas y otras extensiones; API, compilación y bindings; compatibilidad con WNTR; rendimiento y equivalencia numérica sobre el corpus de Aquality. |
| 3 | **EPANET-UI** | Arquitectura de la aplicación de escritorio; edición de redes; interacción con el motor OWA; importación GIS/CAD/CSV; validación y visualización; flujos de trabajo de modelador; funcionalidades que Aquality podría aprender sin copiar la interfaz. |
| 4 | **EPANET-RTX** | Diseño del ciclo SCADA–series temporales–modelo; sincronización de observaciones; alineación temporal; calibración/estimación; adaptadores, APIs y supuestos; mecanismos de calidad y tratamiento de datos faltantes; límites de uso y mantenimiento. |
| 5 | **WNTR** | Arquitectura interna, modelos de red y simulación; integración con EPANET; fugas, roturas, resiliencia, aislamiento y escenarios; algoritmos y estructuras reutilizables; extensibilidad, pruebas, rendimiento y compatibilidad de motores. |
| 6 | **GISWATER** | Modelo de datos y topología; relaciones entre activos; procesos de edición y validación GIS; reglas de conectividad; integración QGIS/PostGIS; EPANET y SWMM; ciclo de vida de proyectos; formularios, roles, trazabilidad, automatización, APIs y prácticas de ingeniería. |
| 7 | **DHALSIM** | Arquitectura de co-simulación hidráulica y de control; WNTR/EPANET, Mininet y MiniCPS; representación de PLC/SCADA; escenarios, tráfico, fallos y amenazas; reproducibilidad de experimentos y utilidad para pruebas de ciberseguridad industrial. |
| 8 | **DigitalTwin-Water-ML** | Procedencia y estructura de datos; preparación de series; variables exógenas; LSTM/Prophet u otros modelos existentes; división temporal de entrenamiento/prueba; prevención de fuga de datos; métricas, baselines, incertidumbre y reproducibilidad. |
| 9 | **Water Twin** | Alcance real del simulador; modelo físico utilizado y simplificaciones; bucle temporal; separación entre mediciones simuladas y reales; arquitectura de visualización 3D; comunicación entre módulos; utilidad de patrones visuales y limitaciones para representar redes reales. |
| 10 | **Eclipse Ditto** | Modelo de gemelo y estado reportado/deseado; Thing/Policy; APIs; conectores; MQTT y otros protocolos; sincronización; seguridad; escalabilidad; operación; límites frente al modelo hidráulico y duplicación con el dominio actual de Aquality. |
| 11 | **FIWARE Smart Data Models / SmartWater** | Entidades, atributos, relaciones, unidades y convenciones; modelos para distribución, consumo, saneamiento y calidad; NGSI-LD/NGSI-v2 cuando corresponda; mapeo con entidades Aquality; interoperabilidad, versionado y validación de esquemas. |
| 12 | **OpenRemote** | Modelo de activos; reglas y automatizaciones; protocolos y gateways; usuarios y multi-tenancy; mapa y dashboards; APIs; despliegue; extensibilidad; requisitos operativos y consecuencias de licencia. |
| 13 | **ThingsBoard Community Edition** | Ingesta y almacenamiento de telemetría; perfiles de dispositivos; reglas, alarmas y dashboards; MQTT y otros conectores; multi-tenancy; APIs; arquitectura y consumo de recursos; diferencias por versión y régimen de licencia aplicable. |
| 14 | **CesiumJS** | Arquitectura del visor; terreno, globo, 3D Tiles, glTF y entidades; sistemas de coordenadas; rendimiento y streaming; integración con React/Next.js; accesibilidad e interacción; valor sobre MapLibre para cada caso 3D propuesto. |
| 15 | **TerriaJS** | Arquitectura de catálogo; fuentes geoespaciales federadas; configuración de capas; metadatos; tiempo; integración Cesium/2D; extensión y tematización; aplicabilidad para un visor de Aquality Territorio frente a construir sobre MapLibre. |
| 16 | **Eclipse Mosquitto** | Arquitectura del broker; MQTT 5.0 y 3.1.1; autenticación, autorización y TLS; persistencia, QoS, sesiones, retained messages, bridge y alta disponibilidad; monitorización; operación y límites de responsabilidad frente a la ingesta Aquality. |
| 17 | **Qatium** | Flujos visibles de importación, preparación de redes, mapa, escenarios y colaboración; onboarding; modelos de interacción; manejo de errores y confianza; comparación funcional con Aquality. Solo benchmark de producto: no se presume acceso a su código propietario ni se intentan eludir restricciones de acceso. |

## 46.4. Método de investigación obligatorio para cada proyecto

Cada uno de los 17 proyectos debe estudiarse con una ficha homogénea que contenga:

### A. Identidad y mantenimiento
- Nombre oficial, organización, repositorio upstream y documentación primaria.
- Versión estable más reciente y commit/tag concreto inspeccionado.
- Fecha de última actividad relevante, cadencia de releases y compatibilidad declarada.
- Mantenedores, contribuyentes, comunidad, proceso de contribución y señales de continuidad.
- Issues y pull requests relevantes: abiertos, cerrados, regresiones y problemas sin resolver.
- Dependencias abandonadas, versiones obsoletas, avisos de seguridad y vulnerabilidades conocidas.

### B. Arquitectura y estructura del código
- Lenguajes, frameworks, servicios y procesos.
- Estructura de carpetas y módulos; responsabilidades y límites.
- Diagramas de componentes, datos y secuencia cuando la complejidad lo amerite.
- Puntos de entrada, APIs, SDKs, CLI, plugins, extensiones y contratos.
- Persistencia, modelo de datos, migraciones y estrategias de versionado.
- Protocolos, formatos de intercambio y mecanismos de integración.
- Estrategias de configuración, despliegue, observabilidad y recuperación.
- Decisiones arquitectónicas explícitas e implícitas.

### C. Cómo se utiliza realmente
- Requisitos previos e instalación reproducible.
- Flujo completo desde la entrada de datos hasta el resultado.
- Perfiles de usuario y operaciones que soporta.
- Caso de uso principal y límites de aplicación.
- Ejemplos, demos, datasets, formatos de entrada/salida y resultados.
- Qué parte es interactiva, qué parte es automatizable y qué necesita aprobación humana.
- Diferencias entre la demostración publicada y las capacidades comprobables.

### D. Revisión de código y calidad
- Módulos concretos que implementan las capacidades importantes.
- Algoritmos relevantes, estructuras de datos y decisiones técnicas.
- Calidad y cobertura de pruebas; pruebas unitarias, integración, E2E y regresión.
- Reproducibilidad de resultados y posibilidad de validar contra casos conocidos.
- Rendimiento medido o publicado, configuración del benchmark y límites de comparación.
- Manejo de errores, concurrencia, estados parciales, idempotencia y recuperación.
- Seguridad de autenticación, autorización, aislamiento, secretos y comunicaciones.
- Riesgos de supply chain, dependencias y configuración predeterminada.
- Código candidato a reutilización y costo de aislarlo de dependencias no deseadas.

### E. Licenciamiento y posibilidad legal de uso
- Licencia declarada del repositorio y su versión.
- Licencia de subdirectorios, módulos, assets, ejemplos, fuentes y datasets.
- Licencias de dependencias directas y transitivas.
- Obligaciones ante modificación, distribución, uso como servicio de red, atribución, avisos y publicación de código fuente.
- Restricciones de marca, patentes, datos, modelos entrenados y documentación.
- Compatibilidad preliminar con el carácter propietario/comercial de Aquality.
- Riesgo y necesidad de revisión jurídica antes de copiar, modificar, enlazar o distribuir.
- Ausencia de licencia: tratar como **sin permiso de reutilización** hasta aclaración del titular.

La etiqueta “open source” de una página, un repositorio público o la disponibilidad de descarga no sustituyen la comprobación de licencia. Un software source-available no se debe clasificar automáticamente como open source.

### F. Aplicabilidad a Aquality
- Qué problema de Aquality podría resolver.
- Qué capacidad ya existe y qué brecha permanece.
- Qué patrón, algoritmo, contrato, modelo de datos o flujo se podría aprender.
- Qué código específico podría reutilizarse, si la licencia lo permite.
- Qué habría que adaptar y qué dependencias arrastraría.
- Qué se duplicaría o se volvería más complejo.
- Qué impacto tendría en rendimiento, seguridad, soporte, operación, costos y experiencia.
- Si conviene construir internamente, usar como servicio, adoptar un estándar o no hacer nada.

## 46.5. Comparaciones transversales que F29 debe producir

Además de las fichas individuales, la investigación debe resolver comparaciones entre proyectos, con pruebas y evidencia cuando sea viable:

1. **Motores hidráulicos:** EPANET EPA frente a OWA-EPANET; compatibilidad real con WNTR; precisión, comportamiento, tiempos y resultados sobre el mismo corpus INP.
2. **Edición y gestión de modelos:** EPANET-UI frente a los flujos de GISWATER y los procesos actuales de Aquality.
3. **Gestión GIS de redes:** modelo de datos, topología, validaciones, edición, historial y reglas de integridad en GISWATER frente a PostGIS/Aquality.
4. **Integración hidráulica y GIS:** patrones para mantener coherencia entre geometría, topología, identificadores, atributos y archivo INP.
5. **Telemetría y gemelo vivo:** EPANET-RTX, Mosquitto, Ditto, OpenRemote, ThingsBoard y FIWARE; distinguir transporte, ingesta, estado de activos, contexto, persistencia, motor y visualización.
6. **Interoperabilidad:** modelos SmartWater de FIWARE frente a entidades y contratos de Aquality; producir una matriz de equivalencias y atributos faltantes.
7. **Machine Learning:** DigitalTwin-Water-ML frente a los métodos y servicios de Aquality; definir qué datos, baselines, validaciones temporales y métricas se necesitarían para afirmar valor.
8. **Seguridad ciberfísica:** DHALSIM y patrones relevantes para proteger futuras conexiones con SCADA, PLC, gateways y sensores.
9. **Visores 2D/3D:** MapLibre actual frente a CesiumJS y TerriaJS; casos en que 3D aporta valor operativo o territorial y costo de complejidad.
10. **UX y producto comercial:** EPANET-UI, GISWATER y Qatium como referencias de tareas, flujos, feedback y colaboración, respetando sus diferencias y la condición propietaria de Qatium.

Los benchmarks hidráulicos, de ML y rendimiento solo se considerarán válidos cuando el equipo registre datasets, hardware, versiones, configuración, pasos y métricas. Una demo visual no demuestra rendimiento ni precisión.

## 46.6. Matriz de evaluación y clasificación final

Cada proyecto recibirá una evaluación argumentada en estos criterios:

| Criterio | Pregunta que debe responder |
|---|---|
| Afinidad de dominio | ¿Resuelve problemas de agua e ingeniería que Aquality necesita? |
| Calidad de arquitectura | ¿Sus límites y componentes son comprensibles y mantenibles? |
| Calidad del código | ¿Hay pruebas, tipado, manejo de errores y separación de responsabilidades? |
| Madurez | ¿Tiene releases, mantenimiento, documentación y comunidad suficientes? |
| Interoperabilidad | ¿Ofrece formatos y APIs abiertos y estables? |
| Calidad técnica | ¿Hay evidencia reproducible de exactitud, rendimiento o confiabilidad? |
| Seguridad | ¿Sus controles y dependencias son adecuados para infraestructura crítica? |
| Licencia | ¿Es compatible con reutilización y comercialización por Aquality? |
| Costo total | ¿Qué complejidad de despliegue, soporte, infraestructura y actualización añade? |
| Diferenciación | ¿Aporta una capacidad que Aquality no resuelve ya? |

No se debe convertir la evaluación en un ranking simplista de popularidad. Se registrará una conclusión y una categoría de decisión:

- **Reutilizar código:** solo si la pieza es técnicamente adecuada y la licencia y dependencias permiten el uso previsto.
- **Adaptar un patrón o algoritmo:** replicar el enfoque con implementación propia, respetando licencias y derechos aplicables.
- **Adoptar un estándar o modelo de datos:** interoperar sin importar una plataforma completa.
- **Consumir como servicio/componente externo:** solo si se demuestra una ventaja y se analiza dependencia, costo, seguridad y salida.
- **Usar como benchmark de producto:** aprender de flujos y experiencia, sin copiar código o activos.
- **Mantener en observación:** valor potencial, pero falta madurez, necesidad o evidencia.
- **Descartar para Aquality:** no encaja, duplica funciones, tiene riesgos o costo mayor que el valor.

Toda puntuación, si se usa, debe incluir criterio, evidencia y justificación. No habrá selección automática por promedio.

## 46.7. Entregables obligatorios de F29

Todos los resultados principales deben quedar incorporados en este mismo documento, en el apartado de resultados de F29, sin dispersar la decisión en notas personales o conversaciones.

1. **17 fichas de investigación:** una por proyecto, con versión/commit, estructura, arquitectura, flujos, código relevante, pruebas, mantenimiento, licencia, riesgos y aplicabilidad.
2. **Mapa del ecosistema:** diagrama de cómo cada proyecto cubre motores, GIS, datos, telemetría, ML, visualización, seguridad y producto.
3. **Comparación técnica:** resultados de las comparaciones transversales de la sección 46.5.
4. **Mapa de capacidades Aquality:** función actual, brecha, referencia investigada, decisión y evidencia.
5. **Matriz de licencias y dependencias:** repositorio, versión, licencia, módulos, dependencias, obligaciones y dictamen preliminar.
6. **Inventario de código candidato:** ruta exacta en el repositorio externo, commit, función, dependencias, licencia y razón para revisarlo. No basta recomendar “usar GISWATER”; se debe especificar qué módulo o patrón se estudió y qué aporta.
7. **Diagramas de arquitectura y procesos:** los necesarios para explicar los enfoques relevantes y compararlos con Aquality.
8. **Registro de riesgos:** seguridad, mantenimiento, compatibilidad, lock-in, rendimiento, datos, licencias y costo de operación.
9. **Recomendación por proyecto:** reutilizar, adaptar, adoptar estándar, servicio externo, benchmark, observar o descartar.
10. **Decisiones pendientes:** preguntas que requieren pruebas adicionales, asesoría legal, datos de operador o aprobación del responsable del producto.
11. **Propuestas de ADR posteriores:** únicamente cuando una decisión afecte arquitectura; F29 no aprueba ni implementa esas decisiones.
12. **Conclusión ejecutiva:** qué aprendimos, qué no conviene usar, qué vale la pena probar después y por qué.

## 46.8. Plan de ejecución dentro de la única fase

F29 es una sola fase. Los siguientes frentes son actividades internas de investigación, no subfases ni nuevos identificadores F:

| Frente de trabajo | Actividad | Evidencia/resultado |
|---|---|---|
| Inventario | fijar upstream, versiones, commits, licencias y dependencias | registro reproducible de los 17 proyectos |
| Inspección | leer arquitectura, código, documentación, pruebas, issues y releases | fichas técnicas individuales |
| Ejecución aislada | levantar ejemplos o demos en laboratorio sin conectarlos a Aquality | notas de reproducción y limitaciones |
| Ingeniería hidráulica | comparar EPANET, OWA, WNTR, RTX y GISWATER | matriz de capacidades y resultados comparables |
| GIS y modelos de datos | estudiar GISWATER y FIWARE SmartWater | mapas de entidades, topología y equivalencias |
| IoT y tiempo real | comparar RTX, Mosquitto, Ditto, OpenRemote, ThingsBoard y FIWARE | diagramas de arquitectura y responsabilidades |
| IA y resiliencia | estudiar ML y DHALSIM | reproducibilidad, requisitos de datos y seguridad |
| Visualización y UX | estudiar EPANET-UI, CesiumJS, TerriaJS y Qatium | comparación de tareas, interacción y valor |
| Síntesis | contrastar todo contra Aquality y clasificar opciones | matriz de decisión y recomendación final |

Se puede paralelizar la investigación, pero toda conclusión debe integrarse en una sola ficha y una sola matriz final. No crear F29a, F29b ni ramas de implementación para cada tecnología.

## 46.9. Criterios de aceptación — Definition of Done

F29 se considera terminada cuando:

- [ ] Los 17 proyectos tienen ficha de investigación completa.
- [ ] Cada ficha identifica repositorio upstream, versión/commit y fecha inspeccionada.
- [ ] Se inspeccionó código real en los proyectos con código accesible; cuando no existe acceso al código, como en Qatium, se documenta esa limitación.
- [ ] Las capacidades declaradas se separan de las observadas y reproducidas.
- [ ] Se analizaron arquitectura, modelo de datos, APIs, protocolos y forma de uso.
- [ ] Se investigaron pruebas, mantenimiento, issues, releases y riesgos de seguridad.
- [ ] La licencia se verificó por versión y se registraron dependencias relevantes; las dudas jurídicas quedaron explícitas.
- [ ] Se hicieron comparaciones hidráulicas reproducibles donde procedía, con corpus, configuración y resultados documentados.
- [ ] Se elaboró el mapa de equivalencias GISWATER/FIWARE/Aquality.
- [ ] Se elaboró el análisis comparativo de telemetría e IoT sin confundir broker, contexto, almacenamiento y motor.
- [ ] Se evaluaron las necesidades reales de 3D frente al mapa 2D actual.
- [ ] Cada proyecto tiene una decisión argumentada: reutilizar, adaptar, estándar, servicio, benchmark, observar o descartar.
- [ ] Cada recomendación identifica beneficios, limitaciones, costo operativo, riesgos y dependencias.
- [ ] Las recomendaciones que afecten arquitectura se prepararon como propuestas para ADR, sin aplicarlas.
- [ ] Los resultados y fuentes se incorporaron al mismo documento central.
- [ ] No se modificó código, base de datos, dependencias, infraestructura ni despliegue de Aquality durante esta fase.

**Criterio de calidad:** una ficha no está completa si solo resume la página del proyecto. Debe permitir a otro ingeniero localizar la versión revisada, repetir las observaciones principales, comprender qué parte del código o proceso se estudió y entender por qué se recomienda o descarta para Aquality.

## 46.10. Resultado y puerta de salida

Al finalizar F29 debe existir una base objetiva para responder:

1. ¿Qué partes de GISWATER vale la pena estudiar como modelo de dominio, topología, GIS y procesos de ingeniería?
2. ¿Qué capacidades de OWA-EPANET merecen un ensayo frente al motor actual, y qué riesgos introduce su combinación con WNTR?
3. ¿Qué podemos aprender de EPANET-UI sin abandonar nuestra experiencia web?
4. ¿Cómo diseñaríamos telemetría real con RTX, MQTT y un pipeline propio, y en qué punto Ditto/OpenRemote/ThingsBoard añadirían valor?
5. ¿Qué modelos FIWARE SmartWater podemos mapear para interoperar sin ceder el gobierno del modelo de datos?
6. ¿Qué algoritmos de ML son reproducibles con datos de operadores colombianos y cuáles son solo demostraciones?
7. ¿Qué casos justifican CesiumJS o TerriaJS frente a MapLibre?
8. ¿Qué patrones de DHALSIM necesitamos para validar la seguridad de futuras integraciones industriales?
9. ¿Qué experiencias de Qatium y EPANET-UI mejoran la usabilidad de Aquality sin copiar activos protegidos?
10. ¿Qué código se puede reutilizar legal y técnicamente, qué se debe reimplementar como patrón y qué conviene no incorporar?

La puerta de salida de F29 es un **informe de investigación aprobado**, no una versión de software. La autorización para integrar, reemplazar o desplegar una tecnología requerirá una decisión posterior, un ADR cuando corresponda, criterios de aceptación, pruebas propias y aprobación del usuario.

**Regla final:** F29 compra conocimiento, no dependencias. Su éxito se mide por la calidad de las decisiones que permite tomar y por evitar integraciones innecesarias, no por la cantidad de repositorios descargados o tecnologías instaladas.

---
