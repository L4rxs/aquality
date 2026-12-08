# Propuesta de evolución de Aquality después de M2
## Plataforma de ingeniería hidráulica colombiana operada parcialmente por un agente de IA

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
| 1 | Definición del producto 1.0 y F28a | alcance, arquitectura del agente, flujos, permisos y contratos | antes de implementar el agente |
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
