# Guía operativa de convocatorias y financiación no dilutiva para Aquality (producto al 100 %)

> **Naturaleza de este documento:** guía práctica independiente para presentar **Aquality completamente terminada (`E0`–`E6`, hitos `M2`–`M7`)** a convocatorias nacionales, territoriales e internacionales según el calendario anual (`2027–2028`).
> **Relación con el plan técnico:** **no** reemplaza ni altera [`PLAN_MAESTRO.md`](../proximos-pasos/PLAN_MAESTRO.md) ni [`AQUALITY_ROADMAP.md`](AQUALITY_ROADMAP.md); convierte la plataforma terminada (`TRL 7–8`) en expedientes listos para postular según cada ventana de tiempo.
> **Regla de honestidad (`R-PRI-05` / `R-PRI-06`):** los espacios `[INSERTAR MÉTRICA MEDIDA EN M3/M4/M5/M6/M7]` solo se completan con cifras reales extraídas de los informes de verificación; el identificador tributario permanece como `[COMPLETAR AL CONSTITUIR]` hasta su emisión legal; las ventanas no publicadas con día exacto se marcan `[VENTANA ANUAL RECURRENTE — CONFIRMAR TDR VIGENTE]` y todos los montos se expresan en **`COP`** o **`USD`**.

---

## 1. Premisa: qué tiene Aquality al 100 % y alerta de secuencia legal

### 1.1 Activos demostrables al cerrar `E0`–`E6` (`M2`–`M7`)

Al completar todas las fases del [`PLAN_MAESTRO.md`](../proximos-pasos/PLAN_MAESTRO.md), Aquality deja de ser un prototipo y se presenta como una plataforma WaterTech y GovTech soberana de **madurez `TRL 7–8`**, respaldada por artefactos auditables:

| Pilar construido (`E0`–`E6` / Hito) | Capacidad real verificada en código y operación | Evidencia que exige el evaluador de una convocatoria |
|---|---|---|
| **Núcleo hidráulico, cartográfico y normativo (`M2` + `E0`)** | Gemelo digital multiorganización con RLS (PostgreSQL 18 + PostGIS 3.6 + WNTR/EPANET), código estandarizado sin *spanglish* (`E0i1`–`E0i4`), análisis de cierres e impacto incremental (`ADR 0017`), visitas de campo, bitácora SHA-256 inmutable, teselas bajo RLS, cuentas `aqs_` y dictámenes firmados con QR bajo Res. 0330/2017 y Res. 0799/2021. | Diagramas C4 ([`docs/arquitectura/`](../arquitectura/README.md)), demo reproducible sobre red autorizada, certificado de firma digital y trazabilidad SHA-256. |
| **Piloto real validado en campo (`E0d` → `M3` / `R-COMP-01`)** | Campaña real de presión/caudal con prestador colombiano, convenio Ley 1581 firmado, `100 %` de reglas avaladas por ingeniero con matrícula vigente, sectores en banda `N3` y MAE medido. | Carta de validación e informe de piloto (`M3`), acta firmada del operador y métricas reales `[INSERTAR MÉTRICA MEDIDA EN M3]`. |
| **Analítica operativa determinista sin LLM (`E1` → `M4`)** | Pronóstico horario aislado por organización (`SeasonalNaive`, `MSTL`, `MLForecast` con festivos de Colombia), detección de fugas por residuo modelo–medición y caudal mínimo nocturno (CUSUM), calibración de rugosidad por grupos y balance hídrico `IPUF` (CRA) sin PII. | Informe `M4` con reducción de error vs. línea base `[INSERTAR MÉTRICA MEDIDA EN M4]` y pruebas de aislamiento A/B sin datos de suscriptores. |
| **Arnés de herramientas, `MCP`, `EVA` y asistente soberano (`E2`–`E3` → `M5`)** | 11+1 herramientas tipadas (`HER`), servidor `MCP` interno con token `aqs_`, registro encadenado `REG`, orquestador `ORQ` con verificador determinista post-turno (`100 %` fidelidad numérica), modelo local Apache-2.0 sin Internet (`MOD`), filtro `SEU` delante de nube opcional apagada por defecto (`NUB`) y banco `EVA` (`≥ 100` muestras). | Reporte medido `M5` de `EVA` (`100 %` fidelidad numérica, rechazo a inyecciones/acciones prohibidas y latencia p50/p95 `[INSERTAR MÉTRICA MEDIDA EN M5]`). |
| **Telemetría DMZ de solo lectura y flujos supervisados `A2`/`A3` (`E4`–`E5` → `M6`)** | Conectores DMZ OPC UA / MQTT → HTTPS (IEC 62443, cero escrituras OT y cero credenciales SCADA en la nube), vigilancia automática `A3` con cierre motivado, registro normativo versionado (`F22`), borradores `A2` promocionables solo por reautenticación transaccional humana y órdenes de trabajo trazables. | Informe `M6` con prueba negativa de ciberseguridad OT, volumen de series particionadas y ≥ 10 borradores revisados por ingeniero. |
| **Empaquetado sin Internet o en nube única (`E6` → `M7`)** | Instalador/actualizador offline verificable por `SHA256SUMS` y PKI respaldada, mapa sin dependencias externas, la misma imagen desplegable en nube (`ADR 0006`) y `THIRD_PARTY_NOTICES.md` auditado sin licencias contaminantes ni ODbL. | Informe `M7` en VM aislada sin Internet, manifiestos `SHA256SUMS` y matriz legal de licencias OSS. |

---

### 1.2 Alerta crítica de secuencia legal: Fondo Emprender (SENA) vs. Constitución de `Aquality S.A.S.`

Antes de radicar papeles en Cámara de Comercio o abrir la primera postulación, resuelve esta bifurcación legal porque **cambia el orden en que puedes presentar convocatorias**:

```mermaid
flowchart TD
    D{"Decisión legal previa antes de postular"} -->|"Camino A: Aplicar primero a Fondo Emprender SENA"| FE["1. Completar Ruta Emprendedora SENA y verificar TDR del corte (regla de empresa no constituida o tiempo máximo desde constitución)"]
    FE --> FE2["2. Postular plan de negocio en corte Fondo Emprender"]
    FE2 --> FE3["3. Constituir formalmente Aquality S.A.S. (si no estaba constituida) según cronograma del SENA y pasar a iNNpulsa / Minciencias / BID"]
    D -->|"Camino B: Constituir Aquality S.A.S. de inmediato (recomendado si ya hay tracción o no se cumple perfil SENA)"| SAS["1. Constituir Aquality S.A.S. + RUT (NIT definitivo) + Registro de Software DNDA"]
    SAS --> ALL["2. Habilitado desde el día 1 para iNNpulsa, Minciencias, SGR, Microsoft/Google Startups, BID Lab, Imagine H2O, OxI y SECOP II"]
```

- **Por qué importa:** **Fondo Emprender (SENA)** evalúa el perfil académico/emprendedor de quien formula, exige completar la **Ruta Emprendedora SENA** con gestor asignado y cada término de referencia (TDR) restringe si el beneficiario ya tiene empresa constituida o cuánta antigüedad comercial admite. En cambio, **Microsoft for Startups, Google for Startups, iNNpulsa (ALDEA / Emprendimiento Digital), Minciencias, SGR CTeI, Imagine H2O, BID Lab, Obras por Impuestos y SECOP II** exigen **persona jurídica legalmente constituida** (o consorcio con entidad constituida).
- **Regla operativa:** verifica primero tu elegibilidad personal frente al TDR vigente de Fondo Emprender. Si calificas y quieres ese capital semilla condonable, coordina la fecha de constitución con el gestor SENA; si no aplicas o priorizas contratos B2B/GovTech, constituye `Aquality S.A.S.` primero y destraba todas las demás ventanillas desde enero.

---

## 2. Paso 0 — Armado único del "Data Room / Expediente Maestro"

No esperes a que abra una convocatoria con 3 semanas de plazo para redactar anexos desde cero. Construye **una sola carpeta maestra** (actualizable trimestralmente) dividida en cuatro paquetes reutilizables:

### 2.1 Paquete A — Institucional, legal, Propiedad Intelectual y financiero
- [ ] **Existencia y representación legal:** Certificado de Cámara de Comercio (< 30 días al postular), estatutos sociales y acta de nombramiento / representación legal.
- [ ] **Tributario y fiscal:** RUT actualizado (`NIT: [COMPLETAR AL CONSTITUIR]`, códigos CIIU de desarrollo de software y consultoría de ingeniería), estados financieros certificados y seguridad social/parafiscales al día.
- [ ] **Blindaje de Propiedad Intelectual (paso obligatorio antes de consorcios):**
  - [ ] **Registro de Soporte Lógico (Software)** de la plataforma Aquality ante la **Dirección Nacional de Derecho de Autor (DNDA)** de Colombia (trámite oficial gratuito en línea). Acredita titularidad previa (*Background IP*) de la empresa frente a universidades, cooperantes o clientes.
  - [ ] Contratos de cesión de derechos patrimoniales de autor e invención con todo coautor o desarrollador vinculado.
  - [ ] Auditoría limpia de [`THIRD_PARTY_NOTICES.md`](../../THIRD_PARTY_NOTICES.md) verificando cumplimiento estricto de licencias OSS (sin código GPL/AGPL mezclado de forma contaminante y cero archivos derivados de OpenStreetMap ODbL).
- [ ] **Cumplimiento de datos y equipo:** política de tratamiento de datos personales bajo **Ley 1581 de 2012**, hojas de vida normalizadas del equipo fundador e ingeniería (con tarjetas profesionales vigentes y certificaciones reales) y plantilla de presupuesto con cálculo auditable de horas-hombre para contrapartidas en especie.

### 2.2 Paquete B — Dossier técnico y demostración reproducible (`M2`–`M7`)
- [ ] **Resumen ejecutivo (2 páginas, español e inglés):** problema de pérdidas y cumplimiento normativo en acueductos, arquitectura determinista verificada, diferenciador frente a visores genéricos o chats sin motor hidráulico y madurez `TRL 7–8`.
- [ ] **Dossier técnico (8–12 páginas):** diagramas C4 ([`docs/arquitectura/`](../arquitectura/README.md)), seguridad multiorganización por RLS, ciberseguridad OT solo lectura (IEC 62443), modo sin Internet (`R-PRI-04`), verificación determinista de IA sin alucinaciones (`R-PRI-01`) y fichas técnicas de `M4`/`M5`/`M6`/`M7`.
- [ ] **Demo reproducible en vivo y video MP4 (≤ 3 minutos):** instancia de demostración sobre red autorizada (`GUION_DEMO_MINVIVIENDA.md` actualizado a capacidades `E0`–`E6`), acompañada de un PDF de muestra firmado electrónicamente con QR verificable.
- [ ] **Anexo de evaluación IA (`M5`):** tabla con los resultados reales del banco `EVA` (`≥ 100` muestras), demostrando compatibilidad con servidor `MCP` y neutralidad de proveedor (`MOD` local sin egreso y adaptador `NUB` detrás de `SEU`).

### 2.3 Paquete C — Impacto medido y cartas auténticas
- [ ] **Caso piloto documentado (`M3`):** acta firmada de cierre de piloto, informe de calibración en banda `N3`, MAE medido `[INSERTAR MÉTRICA MEDIDA EN M3]` y tiempos comparativos antes/después de diagnóstico/auditoría `[INSERTAR MÉTRICA MEDIDA EN M3]`.
- [ ] **Tres tipos de cartas reales (nunca redactadas como contratos si no lo son):**
  1. **Carta de validación de prestador piloto:** certifica uso real, red modelada y resultados observados en el despliegue `M3`.
  2. **Cartas de intención / adopción de nuevos prestadores o PDA:** confirman disponibilidad de red `.inp`/GIS y necesidad de piloto/escalamiento (clave para BID Lab, Imagine H2O y Colombia Productiva).
  3. **Carta de intención de socio académico (grupo categorizado A1/A/B en Minciencias):** acuerdo marco con facultad de ingeniería civil/sistemas para presentar líneas de I+D+i en Minciencias, SGR CTeI y Horizon Europe sin entregar la titularidad del núcleo comercial.

### 2.4 Paquete D — Portafolio modular de 4 fichas I+D+i pre-formuladas
Mantener redactadas (2–3 páginas c/u en español e inglés, listas para pegar en formularios de Minciencias, SGR o Horizon Europe):
1. **D1 — Calibración e incertidumbre hidráulica en redes con información escasa:** propagación Monte Carlo (`N0`–`N3`) y calibración por grupos de rugosidad.
2. **D2 — Detección temprana de pérdidas técnicas y fugas con telemetría intermitente:** fusión de residuo hidráulico, MNF nocturno con CUSUM y verificación con `IPUF`.
3. **D3 — Arquitectura agéntica neuro-simbólica verificada para cumplimiento regulatorio:** orquestación `MCP` + verificador numérico determinista + banco reproducible `EVA` + filtro `SEU` sin PII.
4. **D4 — Resiliencia operativa de acueductos municipales ante sequía e incidentes críticos:** simulación de cierres incrementales, calidad del agua, telemetría OT pasiva (DMZ) y operación autónoma sin Internet.

---

## 3. Catálogo completo de convocatorias y papel exacto de Aquality

| Categoría | Programa / Convocatoria | Entidad | Beneficio real | ¿Exige socio? | Ventana de calendario | Portal oficial |
|---|---|---|---|---|---|---|
| **Créditos cloud e IA** | **Microsoft for Startups Founders Hub** | Microsoft | Créditos Azure + soporte técnico por niveles de madurez (no es efectivo) | No *(solo empresa/producto propio)* | **Ventanilla continua (todo el año)** | [microsoft.com/en-us/startups](https://www.microsoft.com/en-us/startups) |
| **Créditos cloud e IA** | **Google for Startups Cloud Program** | Google Cloud | Créditos cloud e IA + asesoría técnica según etapa (no es efectivo) | No | **Ventanilla continua (todo el año)** | [cloud.google.com/startup](https://cloud.google.com/startup) |
| **Créditos cloud e IA** | **AWS Activate / Programas AI Builders (p. ej. xAI / Grok for Builders)** | AWS / Proveedores IA | Créditos de cómputo/API o vitrina técnica; integrable vía `MCP` + `NUB` detrás de `SEU` | No | **Ventanilla continua / cohortes** | Portal del programa vigente |
| **Capital semilla (CO)** | **Fondo Emprender** | SENA | Capital semilla condonable (sujeto a metas de empleo, ventas y plan aprobado) | No *(exige Ruta Emprendedora SENA)* | **~12 cortes anuales (nacionales y territoriales, incl. Córdoba)** `[VENTANA ANUAL RECURRENTE — CONFIRMAR TDR VIGENTE]` | [sena.edu.co/empleabilidad/fondo-emprender](https://www.sena.edu.co/empleabilidad/fondo-emprender) |
| **Aceleración y escalamiento (CO)** | **ALDEA / ALDEA+** | iNNpulsa Colombia | Diagnóstico, mentoría experta, conexiones comerciales y voucher de servicios según edición | No *(exige empresa constituida y ventas/tracción según TDR)* | **Cohortes anuales (Q1 y Q3 habituales)** `[VENTANA ANUAL RECURRENTE — CONFIRMAR TDR VIGENTE]` | [innpulsacolombia.com/convocatorias](https://convocatorias.innpulsacolombia.com/) |
| **Emprendimiento digital (CO)** | **Emprendimiento Digital / Sofisticación** | MinTIC / MinCIT / iNNpulsa / Colombia Productiva | Acompañamiento, asistencia técnica o cofinanciación para empresas de software B2B | Depende del TDR *(generalmente empresa constituida + ventas mínimas)* | **Ediciones anuales (Q1–Q3)** `[VENTANA ANUAL RECURRENTE — CONFIRMAR TDR VIGENTE]` | [convocatorias.innpulsacolombia.com](https://convocatorias.innpulsacolombia.com/) |
| **Validación digital (CO)** | **Apps.co y Centros ZASCA Tecnologías** | MinTIC / iNNpulsa | Formación, mentoría comercial y apropiación tecnológica (**cero financiación en efectivo**) | No | **Cortes regionales continuos** | [mintic.gov.co](https://www.mintic.gov.co/) |
| **Territorial Bogotá (CO)** | **ATENEA / Ruta Bogotá E** | Agencia ATENEA / SDDE | Recursos y retos CTI/GovTech distritales | **Solo si existe domicilio/operación comprobada en Bogotá** | **Según agenda distrital anual** `[VENTANA ANUAL RECURRENTE — CONFIRMAR TDR VIGENTE]` | [agenciaatenea.gov.co](https://www.agenciaatenea.gov.co/) |
| **I+D+i nacional (CO)** | **Convocatorias IA / CTeI (Cuenta Transversal / Plan Bienal, ref. Conv. 976)** | Minciencias | Cofinanciación de I+D+i aplicada (referente reciente: eje IA en `COP 16.000` millones sobre `COP 24.000` millones) | **Sí: alianza empresa nacional + universidad / grupo SNCTI avalado** | **Ciclos 2027 (proyección Cuenta Transversal CTeI)** `[VENTANA ANUAL RECURRENTE — CONFIRMAR TDR VIGENTE]` | [minciencias.gov.co/convocatorias](https://minciencias.gov.co/convocatorias) |
| **Regalías I+D+i (CO)** | **SGR CTeI — OCAD CTeI (nacional y departamental, p. ej. Córdoba / Caribe)** | Minciencias / Gobernaciones / DNP | Financiación de proyectos territoriales de gemelos digitales, analítica hídrica y resiliencia | **Sí: entidad territorial / universidad ejecutora + operador aliado** | **Según cortes bienales SGR CTeI (Q1–Q4)** `[VENTANA ANUAL RECURRENTE — CONFIRMAR TDR VIGENTE]` | [minciencias.gov.co/convocatorias/todas](https://minciencias.gov.co/convocatorias/todas) |
| **Aceleradora global agua** | **Imagine H2O Accelerator** | Imagine H2O | Aceleración global líder en WaterTech, pilotos pagados con utilities, visibilidad e inversionistas | No *(favorece cartas de interés/piloto con operadores)* | **Oficial Cohorte 2028:** abre **octubre 2027**, cierra **noviembre 2027** (programa abr–nov 2028) | [imagineh2o.org/apply](https://www.imagineh2o.org/apply/) |
| **Banca multilateral (LatAm)** | **BID Lab / Fuente de Innovación en Agua y Saneamiento** | Grupo BID | Subvenciones/financiamiento para pilotos de agua segura e innovación en prestadores *(marco país anunciado `USD 14.000` millones + **GET Forum 2027 en Medellín**)* | **Sí recomendable: prestador adoptante o entidad ejecutora** | **Retos abiertos por convocatoria + evento Q2/Q3 2027 en Medellín** `[CONFIRMAR TDR VIGENTE]` | [iadb.org/es/como-trabajar-juntos/convocatorias](https://www.iadb.org/es/como-trabajar-juntos/convocatorias) |
| **Banca regional (LatAm)** | **CAF / TNC Fondos de Agua / UNDP / UN-Habitat** | CAF / TNC / ONU | Financiación o contratación de pilotos hídricos, seguridad hídrica y GovTech territorial | **Sí: municipio, Fondo de Agua o agencia ejecutora** | **Por reto/programa específico** `[CONFIRMAR TDR VIGENTE]` | [caf.com](https://www.caf.com/) · [nature.org](https://www.nature.org/) |
| **Impacto tecnológico** | **Google.org Impact Challenge** | Google.org | Subvenciones temáticas de IA para gobierno, clima y ciencia | Depende del reto *(muchos exigen entidad sin ánimo de lucro como líder + startup socia)* | **Por llamada temática** `[CONFIRMAR TDR VIGENTE]` | [google.org/impact-challenges](https://www.google.org/impact-challenges/) |
| **Inversión pública (CO)** | **Obras por Impuestos (ART — Decreto 1625 de 2016)** | ART / MinVivienda / DNP / Contribuyentes | **Contrato como proveedor digital/técnico** dentro de proyecto viabilizado de agua (catastro, diagnóstico, seguimiento, as-built) | **Sí: entidad pública (viabilidad) + empresa contribuyente que financia** | **Oficial Decreto 1625/2016:** Banco Fiducia **15 feb – 31 mar**; Opción Convenio **2 – 31 mar** y **2 – 31 ago** | [renovacionterritorio.gov.co/obras-por-impuestos](https://www.renovacionterritorio.gov.co/obras-por-impuestos) |
| **I+D+i europeo (UE–LatAm)** | **Horizon Europe (Work Programme 2026–2027 — Missions & Cluster 6)** | Comisión Europea | Financiación en consorcio internacional (`digital twins`, IA, agua, adaptación climática) | **Sí: consorcio multi-país (universidades/ciudades/pymes europeas + entidad colombiana)** | **Oficial UE Missions 2027:** Info Days **fin de enero 2027**, apertura **9 feb 2027**, cierre **21 sep 2027** | [Funding & Tenders Portal](https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/home) |
| **Clima y multilateral** | **GCF / GEF / World Bank GWSP** | Organismos climáticos / BM | Participación como **socio técnico o proveedor** de proyectos estructurados por entidades acreditadas | **Sí: entidad acreditada (p. ej. FINDETER, BID, CAF, PNUD) u operador** | **Ciclo continuo vía entidades acreditadas** | [greenclimate.fund](https://www.greenclimate.fund/partners/accredited-entities) · [worldbank.org](https://www.worldbank.org/en/programs/global-water-security-sanitation-partnership) |

---

## 4. Calendario maestro mes a mes (ciclo anual 2027–2028)

La regla clave es **empezar cada postulación 6 a 12 semanas antes del cierre**, nunca el día que sale la noticia.

```mermaid
flowchart LR
    Q1["T1 (Ene–Mar): Data Room + DNDA · Cloud/IA · Info Days UE · Horizon abre 9 feb · OxI 1.er corte 15 feb–31 mar · Q1 SENA/iNNpulsa"] --> Q2["T2 (Abr–Jun): Retos BID Lab/CAF · GET Forum 2027 Medellín · Estructuración SUIFP OxI para agosto · Consorcios SGR"]
    Q2 --> Q3["T3 (Jul–Sep): OxI 2.o corte 2–31 ago · Cierre Horizon Europe 21 sep · 2.a ola nacional iNNpulsa/Minciencias/SENA"]
    Q3 --> Q4["T4 (Oct–Dic): Imagine H2O abre oct y cierra nov · Renovación estados financieros · Preparación año siguiente"]
```

### 4.1 Cronograma operativo detallado (Enero a Diciembre)

| Mes | Ventanas oficiales verificadas y ventanas recurrentes | Pasos concretos a ejecutar ese mes | Entregable de cierre del mes |
|---|---|---|---|
| **Enero** | • **Ventanilla continua:** Microsoft for Startups, Google for Startups, AWS Activate, xAI / Grok for Builders.<br>• **Oficial UE (fin de enero 2027):** *EC Info Days 2027* de Horizon Europe.<br>• **`[RECURRENTE]`:** Preparación Ruta Emprendedora SENA / primeros TDR regionales. | 1. Congelar **Data Room** (`Paquetes A–D`) y radicar registro de software en **DNDA**.<br>2. Aplicar la misma semana a **créditos cloud e IA/MCP** (usando video `M2`–`M7` y reporte `EVA`).<br>3. Asistir en línea a los **Horizon Europe Info Days** y contactar coordinadores de consorcio buscando socio LatAm en gemelos digitales/agua.<br>4. Firmar memorandos de entendimiento (MOU) con 1 universidad SNCTI y 1 prestador para SGR/Minciencias. | Registro DNDA radicado; cuentas de créditos cloud enviadas; 1.er borrador de alianzas académicas y europeas. |
| **Febrero** | • **Oficial UE (9 feb 2027):** apertura convocatorias **Horizon Europe 2027 Missions**.<br>• **Oficial Colombia (15 feb – 31 mar):** publicación Banco de Proyectos **Obras por Impuestos — Opción Fiducia** (Decreto 1625/2016).<br>• **`[RECURRENTE]`:** Aperturas tempranas de **Fondo Emprender** e **iNNpulsa (ALDEA)**. | 1. Confirmar el paquete de trabajo (WP) de Aquality dentro del consorcio **Horizon Europe**.<br>2. Revisar proyectos de agua y saneamiento publicados el 15 feb en el Banco **OxI** y acercar el componente digital Aquality a estructuradores/contribuyentes.<br>3. Radicar postulación a **ALDEA / iNNpulsa** o corte temprano de **Fondo Emprender** si abre TDR nacional/sectorial. | Carta de compromiso en consorcio Horizon; lista corta de 3–5 proyectos OxI elegibles; radicado Q1 iNNpulsa/SENA. |
| **Marzo** | • **Oficial Colombia (2 – 31 mar):** 1.er corte Banco **Obras por Impuestos — Opción Convenio** (ART) y cierre Opción Fiducia (31 mar).<br>• **`[RECURRENTE]`:** Apertura Q1 de **Minciencias** (Plan Bienal / Cuenta Transversal CTeI) y **Emprendimiento Digital MinTIC**. | 1. Cerrar manifestación de interés / alianza de proveedor en proyectos **OxI** de marzo y comenzar con alcaldías PDET/ZOMAC la estructuración técnica en **SUIFP** para futuros cortes.<br>2. Si **Minciencias** abre llamada CTeI/IA (formato de 8 anexos), activar inmediatamente **Paquete D** con la universidad aliada.<br>3. Ejecutar diagnóstico comercial si entró a cohorte iNNpulsa/Apps.co. | Acuerdos comerciales de componente digital en OxI Q1; radicado Q1 MinTIC/Minciencias si abrió TDR. |
| **Abril – Mayo** | • **Oficial Imagine H2O:** inicio anual del programa en abril *(útil para alinear demos y visibilidad)*.<br>• **`[RECURRENTE]`:** Retos **BID Lab / Fuente de Innovación**, **CAF** y **Colombia Productiva**.<br>• **Hito regional 2027:** preparación comercial para **GET Forum 2027 (Medellín)**. | 1. Ajustar **Paquete C** con métricas nuevas de clientes o pilotos acumulados del primer trimestre.<br>2. Postular a convocatorias de **BID Lab / CAF / Colombia Productiva** emparejados con un prestador municipal o regional.<br>3. Redactar capítulo técnico completo de **Horizon Europe** antes de vacaciones europeas de verano.<br>4. Radicar en **MinVivienda / ART / DNP** iniciativas de prefactibilidad/factibilidad para que alcancen viabilidad antes del corte **OxI** de agosto. | Postulaciones BID Lab / CAF enviadas; borrador avanzado de propuesta Horizon Europe; proyectos OxI en trámite DNP. |
| **Junio** | • **`[RECURRENTE]`:** Ventanas intermedias **SGR CTeI departamentales** (OCAD) y **Google.org** / retos temáticos.<br>• **Cierre medio año fiscal:** actualización contable del primer semestre. | 1. Entregar estados financieros intermedios y revisar elegibilidad territorial **SGR CTeI** (p. ej. Córdoba / Caribe) con universidad + gobernación.<br>2. Revisar elegibilidad final del banco de proyectos para el 2.º corte de **Obras por Impuestos**.<br>3. Confirmar participación y agenda de reuniones con adoptantes en el **GET Forum 2027 en Medellín**. | Data Room actualizado al semestre; consorcio SGR estructurado; agenda comercial BID Lab. |
| **Julio** | • **Pre-corte OxI:** verificación final de iniciativas viabilizadas antes de agosto.<br>• **`[RECURRENTE]`:** Preparación de **2.ª ola iNNpulsa / Fondo Emprender / Minciencias**. | 1. Ensamblar presupuestos definitivos con contribuyentes interesados en **Obras por Impuestos** de agosto.<br>2. Congelar presupuesto y cartas de respaldo institucional de **Horizon Europe** (margen de 6–8 semanas antes de septiembre). | Propuestas OxI listas para publicación de agosto; presupuesto Horizon Europe congelado. |
| **Agosto** | • **Oficial Colombia (2 – 31 ago):** 2.º corte anual Banco **Obras por Impuestos — Opción Convenio** (ART — Decreto 1625/2016).<br>• **`[RECURRENTE]`:** Cortes **Fondo Emprender** regionales/nacionales y **SGR CTeI**. | 1. Acompañar a empresas contribuyentes en la **Manifestación de Interés (2–31 ago)** en proyectos de agua con componente digital Aquality.<br>2. Realizar revisión de calidad jurídica y financiera (*red team*) del texto **Horizon Europe**.<br>3. Postular a convocatorias **Fondo Emprender** / **SGR CTeI** abiertas en el corte Q3. | Manifestaciones de interés OxI radicadas; radicado Q3 nacional/regional. |
| **Septiembre** | • **Oficial UE (21 sep 2027):** fecha límite de cierre **Horizon Europe 2027 Missions**.<br>• **Pre-cierre Imagine H2O:** preparación del dossier en inglés para octubre. | 1. Subir y validar propuesta **Horizon Europe** en el *Funding & Tenders Portal* **al menos 72 horas antes del 21 sep**.<br>2. Traducir/actualizar *pitch deck*, caso piloto (`M3`), reporte `EVA` (`M5`), métricas de analítica/telemetría (`M4`/`M6`) y cartas de operadores en **inglés** para **Imagine H2O**. | Comprobante de radicación Horizon Europe; dossier completo en inglés listo para Imagine H2O. |
| **Octubre** | • **Oficial Imagine H2O (`imagineh2o.org/apply/`):** **apertura de aplicaciones (Cohorte 2028)**.<br>• **`[RECURRENTE]`:** Últimos cortes del año en **Fondo Emprender**, **iNNpulsa** y retos territoriales. | 1. Abrir postulación en la plataforma de **Imagine H2O** desde la semana 1 y solicitar revisión previa de mentores o adoptantes aliados.<br>2. Radicar últimas oportunidades del calendario nacional del año en curso (`SENA` / `iNNpulsa`). | Formulario Imagine H2O en borrador completo con cartas de operadores en inglés. |
| **Noviembre** | • **Oficial Imagine H2O:** **cierre oficial de aplicaciones (noviembre 2027 para Cohorte 2028)**.<br>• **Planificación anual:** revisión de presupuesto y metas del año siguiente. | 1. Enviar postulación final a **Imagine H2O** con una semana de anticipación respecto al cierre oficial.<br>2. Recopilar lecciones aprendidas de todas las evaluaciones del año (observaciones de jurados en Minciencias, iNNpulsa, BID). | Comprobante Imagine H2O enviado; tablero anual de retroalimentación actualizado. |
| **Diciembre** | • **Cierre contable y tributario anual.**<br>• **Renovación del Data Room.** | 1. Cerrar facturación/pilotos del año, renovar certificaciones y actualizar **Paquetes A–D** con todas las métricas nuevas medidas.<br>2. Preparar calendario de **Obras por Impuestos (febrero)** y **Horizon Europe / Minciencias (T1)** del año siguiente. | Data Room versión anual +1 listo para enero. |

---

## 5. Playbooks paso a paso por ruta de postulación

Cada ruta resume **qué hacer exactamente** cuando decides postular, asumiendo Aquality al 100 %.

### Ruta 1 — Créditos Cloud y programas AI Builders / MCP *(preparación: 3–5 días)*
- **Aplica a:** Microsoft for Startups, Google for Startups Cloud, AWS Activate, xAI / Grok for Builders y retos equivalentes.
- **Requisitos previos:** empresa constituida (recomendado), dominio propio activo, correo corporativo, sitio web público veraz (sin cifras no medidas) y demo técnica.
- **Paso a paso:**
  1. Verificar en la landing pública y en [`README.md`](../../README.md) que todas las métricas citadas corresponden a informes medidos (`M3`–`M7`).
  2. Preparar video de 2–3 minutos mostrando la arquitectura real: servidor `MCP` (`E2b`), verificador numérico determinista (`E3a`), evaluación `EVA` (`M5`) y funcionamiento híbrido (`MOD` local sin Internet + `NUB` detrás de `SEU`).
  3. Radicar solicitud sin modificar el núcleo del producto ni crear dependencias de nube que rompan [`ADR 0006`](../adr/0006-dos-modos-de-despliegue.md).
- **Ángulo ganador:** plataforma de ingeniería hidráulica en producción donde un proveedor de IA se conecta de forma segura por protocolo abierto `MCP`, auditado con `100 %` de fidelidad numérica por un verificador determinista y aislado por RLS y seudonimización `SEU`.

### Ruta 2 — Fondo Emprender del SENA *(preparación: 6–10 semanas)*
- **Requisitos previos:** cumplir estrictamente el perfil del emprendedor y las reglas de antigüedad societaria del TDR específico; haber completado la **Ruta Emprendedora SENA**.
- **Paso a paso:**
  1. Confirmar si la convocatoria es **nacional sectorial** o **regional/territorial** (p. ej. departamento de operación).
  2. Trabajar con el centro de desarrollo empresarial SENA asignado para validar el plan de negocio con base en el **Paquete A y C** (mercado colombiano de prestadores municipales y PDA, precios reales y metas de empleos técnicos condonables sostenibles).
  3. Verificar que cada gasto del presupuesto corresponda a rubros financiables en el TDR y conservar coherencia con las capacidades verificadas de `M2`–`M7`.
  4. Preparar defensa ante jurado (pitch de 10 minutos con demo en vivo de auditoría hidráulica + firma QR + analítica).
- **Ángulo ganador:** tecnología colombiana desarrollada con rigor normativo local (Res. 0330/2017 y CRA) que genera empleo técnico cualificado y resuelve un problema masivo en acueductos municipales.

### Ruta 3 — iNNpulsa Colombia (ALDEA / Emprendimiento Digital / Colombia Productiva) *(preparación: 3–4 semanas)*
- **Requisitos previos:** `Aquality S.A.S.` constituida, RUT vigente, estados financieros al día y tracción comercial o piloto real medido (`M3` / primeras ventas según TDR).
- **Paso a paso:**
  1. Confirmar operador vigente, etapa aceptada, facturación mínima exigida en el TDR y si la cofinanciación exige contrapartida en efectivo.
  2. Adjuntar el **Paquete A + Paquete B + Paquete C** (destacando acta real de piloto `M3`, ahorro de horas de ingeniería medido en auditorías de proyectos e impacto operativo verificable).
  3. Presentar plan de uso de los mentores o recursos orientado específicamente a **escalamiento comercial con prestadores, PDA y firmas interventoras**.
- **Ángulo ganador:** software B2B colombiano con producto completo (`M2`–`M7`), cliente piloto validado, barrera regulatoria profunda y capacidad probada de despliegue tanto en nube como en servidores locales sin Internet.

### Ruta 4 — Minciencias y SGR CTeI en consorcio *(preparación: 8–12 semanas)*
- **Requisitos previos:** alianza formal previa con **grupo de investigación universitario categorizado (A1/A/B)** y, en SGR CTeI, con **entidad territorial (gobernación/alcaldía) y prestador** donde se desplegará la validación.
- **Paso a paso (tomando como estándar documental los 8 anexos oficiales observados en Minciencias, p. ej. Conv. 976):**
  1. Acordar previamente en memorando la cláusula de **Background IP** (soporte lógico DNDA propiedad exclusiva de `Aquality S.A.S.`) y las reglas sobre *Foreground IP* derivada del proyecto.
  2. Seleccionar la ficha **D1–D4** (`Paquete D`) que coincida exactamente con los ejes del TDR y co-redactar la pregunta científica, metodología, indicadores `TRL` y cronograma con el investigador principal.
  3. Compilar la lista completa de anexos exigidos por este tipo de convocatorias:
     - [ ] **Carta unificada de aval y compromiso institucional** (firmada por representantes legales de universidad, empresa y entidad aliada);
     - [ ] **Carta/certificación de experiencia de la empresa nacional** (con soportes reales de `M3`–`M7` y contratos verificables);
     - [ ] **Hoja de vida del investigador principal** (CvLAC actualizado) y equipo técnico;
     - [ ] **Vinculación de jóvenes investigadores / semilleros** si el TDR lo puntúa o exige;
     - [ ] **Contenido técnico del proyecto** (estado del arte, metodología hidráulica/IA, gestión de datos Ley 1581, plan de pruebas en red real);
     - [ ] **Presupuesto y rubros financiables** (verificando topes de honorarios, equipos, nube y contrapartidas en especie/efectivo);
     - [ ] **Plan de apropiación social y divulgación científica** (talleres con operadores locales y publicaciones abiertas sin exponer código propietario ni secretos).
  4. Radicar en plataforma **SIGP / sistema oficial** mínimo 48 horas antes del cierre para evitar congestión en la firma de avales institucionales.
- **Ángulo ganador:** IA y analítica auditables (**cero alucinaciones** gracias a verificación determinista contra WNTR/EPANET y reglas avaladas), funcionando en hardware local soberano para municipios con conectividad limitada.

### Ruta 5 — Imagine H2O y Banca Multilateral (BID Lab / CAF) *(preparación: 6–8 semanas)*
- **Requisitos previos:** narrativa en inglés impecable (para Imagine H2O y llamadas internacionales BID), caso piloto `M3` documentado y **cartas de prestadores dispuestos a ser sitio de piloto o adopción**.
- **Paso a paso:**
  1. Para **Imagine H2O** (ciclo oct–nov): centrar el formulario en el problema de agua no contabilizada (`IPUF`), tiempos reales de respuesta ante cierres/fugas, economía unitaria para utilities de países emergentes y evidencia de equipo técnico capaz de implementar rápido.
  2. Para **BID Lab / CAF**: vincular formalmente un prestador o asociación municipal como **organización adoptante**, formulando metas medibles en cobertura/continuidad/eficiencia operativa y plan de escalamiento replicable en otros países de América Latina.
  3. Aprovechar eventos sectoriales clave (como el **GET Forum 2027 en Medellín** o ruedas de *Fuente de Innovación*) llevando demostración móvil sin Internet y dictámenes firmados para cerrar socios adoptantes en sitio.
- **Ángulo ganador:** solución WaterTech latinoamericana de despliegue rápido **sin hardware invasivo obligatorio** al arrancar (genera valor desde el día 1 con el archivo `.inp` del operador, y escala luego a telemetría pasiva DMZ IEC 62443).

### Ruta 6 — Obras por Impuestos (ART) y Horizon Europe *(preparación: 10–16 semanas)*
- **A. Obras por Impuestos (como componente digital de proyectos de agua en municipios PDET/ZOMAC):**
  1. Identificar proyectos de agua y saneamiento en prefactibilidad/factibilidad junto a alcaldías, PDA o empresas estructuradoras antes del cierre del banco de proyectos.
  2. Empaquetar Aquality como un **componente presupuestable y verificable** en el marco SUIFP/DNP (p. ej. levantamiento y modelación hidráulica `.inp`/GIS verificada, módulo de auditoría normativa de obra, seguimiento físico-financiero georreferenciado y entrega de gemelo digital *as-built* sin Internet al prestador local).
  3. Conectar o atender a empresas grandes contribuyentes interesadas durante las ventanas legales (**15 feb–31 mar** Fiducia; **2–31 mar** y **2–31 ago** Convenio). **Aquality factura o ejecuta como proveedor/integrador del proyecto aprobado; nunca esperar subvención directa de la ART a la SaaS.**
- **B. Horizon Europe (`Work Programme 2026–2027`, socia tecnológica en consorcio):**
  1. Obtener código **PIC (*Participant Identification Code*)** gratuito en el *Funding & Tenders Portal* desde enero.
  2. A partir de los *Info Days* (fin de enero), ofrecerse a coordinadores europeos como **socio experto en gemelos digitales hidráulicos, datos urbanos en entornos de baja conectividad y validación de campo en América Latina (`Living Lab` / caso piloto)**.
  3. Confirmar en el texto específico del *topic* si Colombia recibe financiación automática de la CE o requiere cofinanciación nacional complementaria (Minciencias).

---

## 6. Reglas de oro: Propiedad Intelectual, contrapartidas y errores que descalifican

### 6.1 Protección de código e IP en consorcios y contratos
- **Regla única de PI:** antes de entregar cualquier documento técnico a un tercero, debe existir el certificado de registro en **DNDA**. En todo convenio con universidades, gobernaciones o consorcios internacionales se estipula por escrito que el núcleo de `Aquality` (`src/`, arquitectura `MCP`, verificador numérico, empaquetado) es **Propiedad Intelectual Previa (*Background IP*)** de propiedad al `100 %` de `Aquality S.A.S.`, y que el proyecto financia únicamente licencias de uso, parametrizaciones o módulos de estudio acotados (*Foreground IP*).

### 6.2 Finanzas, contrapartidas y flujo de caja
- **No confundir beneficios:** créditos cloud (`Microsoft` / `Google`), mentorías (`Apps.co`) y acompañamientos (`ZASCA`) **no pagan nómina ni cuentan como efectivo**.
- **Regla de caja:** nunca postular a una convocatoria cuya contrapartida en efectivo exceda la liquidez comprobada de la empresa. Priorizar contrapartida **en especie valorada** (horas documentadas de ingeniería del equipo sobre nómina existente + infraestructura/licencias ya adquiridas) cuando el TDR lo admita.
- **No contabilizar recursos antes de resolución:** un proyecto adjudicado entra en presupuesto solo tras firma de contrato/convenio y verificación de desembolsos.

### 6.3 Lista de los 10 errores que descalifican o hacen perder el tiempo
1. Postular a **Apps.co** o **Centros ZASCA** esperando capital semilla libre para desarrollo de software.
2. Tratar **Obras por Impuestos**, **GCF**, **GEF** o **World Bank GWSP** como ventanillas directas para startups individuales en lugar de canales estructurados con contribuyentes, entidades territoriales o agencias acreditadas.
3. Confundir **Google.org Impact Challenge** (subvención de impacto con fuerte sesgo a ONGs/consorcios) con **Google for Startups Cloud** (créditos técnicos).
4. Publicar o citar métricas no medidas, tasas de ahorro inventadas o logos de entidades con las que solo hubo conversación informal (`R-PRI-05`).
5. Presentar cartas de interés o memorandos académicos como si fueran contratos comerciales firmados.
6. Constituir la S.A.S. sin revisar antes si se quería competir por un corte específico de **Fondo Emprender** cuya regla de antigüedad/beneficiario lo excluya.
7. Dejar el registro de soporte lógico (**DNDA**) para después de firmar convenio con una universidad en Minciencias/SGR.
8. Armar un proyecto en consola a 5 días del cierre sin contar con las firmas de representantes legales de los socios obligatorios.
9. Comprometer código propietario bajo licencias abiertas incompatibles con la distribución comercial para cumplir un requisito mal interpretado de ciencia abierta.
10. Inventar un número de NIT, o incluir credenciales o identificadores prohibidos dentro de anexos técnicos exportados del repositorio (`R-PRI-06`).

---

## 7. Rutina de vigilancia (30 min/semana), puntuación y plantilla de ficha

### 7.1 Cadencia sostenible para equipo pequeño
- **Cada lunes (30 minutos máximo):** revisar portales nacionales con cambios frecuentes:
  - SENA Fondo Emprender · iNNpulsa / Colombia Productiva · Minciencias / SGR CTeI · SECOP II.
- **Cada 15 días (20 minutos):** revisar banca multilateral y aceleradoras:
  - BID / BID Lab · CAF · Imagine H2O · programas de créditos cloud/IA.
- **Primer lunes de cada mes (30 minutos):** revisar horizonte internacional y territorial:
  - *Funding & Tenders Portal* (Horizon Europe) · Banco de Proyectos ART (Obras por Impuestos) · TNC / GCF / GEF / GWSP.

### 7.2 Matriz de decisión antes de redactar propuesta (mínimo `70/100`)

Si la elegibilidad legal no está verificada o falta el socio obligatorio sin prospecto viable en < 10 días, la oportunidad queda descartada automáticamente (**`0` puntos**) para no quemar semanas del equipo.

| Criterio | Peso | Pregunta de control obligatoria |
|---|---:|---|
| Elegibilidad jurídica, antigüedad y domicilio confirmados | 20 | ¿Cumple `Aquality S.A.S.` y su representante el `100 %` del TDR sin supuestos? |
| Encaje exacto con Aquality (`E0`–`E6` construida) | 20 | ¿La convocatoria financia exactamente despliegue, piloto o I+D+i en agua/IA/datos sin desviarnos del producto? |
| Socio o adoptante real ya asegurado (cuando aplica) | 15 | ¿Ya tenemos contacto dispuesto en universidad, prestador o contribuyente? |
| Capacidad real de cumplir entregables y auditoría | 15 | ¿Podemos entregar todo sin inventar cifras ni prometer actuación física prohibida (`A4`)? |
| Valor neto estratégico / económico | 15 | ¿El beneficio real (efectivo condonable, piloto pagado o contrato) justifica el esfuerzo? |
| Contrapartida y flujo de caja viables | 10 | ¿Cubre el flujo de caja la contrapartida y el tiempo hasta el primer desembolso? |
| Esfuerzo de armado respecto al plazo restante | 5 | ¿Quedan al menos 3 semanas reales (o 6–8 en consorcio) antes del cierre? |
| **Total mínimo para pasar a `PREPARING`** | **≥ 70** | **Por debajo de 70 pasa a `WATCHLIST` o `REJECTED`.** |

### 7.3 Plantilla de ficha por convocatoria detectada (copiar y llenar)

```markdown
### [Nombre oficial de la convocatoria y entidad]
- **Estado:** `WATCHLIST` | `VERIFYING` | `PARTNER_REQUIRED` | `ELIGIBLE` | `PREPARING` | `SUBMITTED` | `AWARDED` | `CLOSED`
- **URL oficial y fecha de revisión:** <url> (revisado: YYYY-MM-DD)
- **Ventana:** Apertura YYYY-MM-DD — Cierre YYYY-MM-DD HH:MM (zona horaria)
- **Tipo de beneficio y monto documentado en TDR:** <efectivo / cofinanciación / crédito / contrato; monto en COP o USD>
- **Contrapartida exigida:** <porcentaje efectivo / especie>
- **Socio obligatorio:** <No / Sí: universidad SNCTI / prestador / contribuyente OxI / consorcio UE>
- **Paquetes del Data Room requeridos:** <Paquete A / B / C / D1-D4>
- **Puntuación matriz (sobre 100):** <__/100> — **Decisión:** <Postular / Descartar>
- **Próxima acción y fecha límite interna (-72 h antes del cierre):** <acción concreta>
```

---

## 8. Portales oficiales de consulta directa

- **SENA — Fondo Emprender:** `https://www.sena.edu.co/empleabilidad/fondo-emprender`
- **iNNpulsa Colombia — Convocatorias y ALDEA:** `https://convocatorias.innpulsacolombia.com/`
- **MinTIC:** `https://www.mintic.gov.co/`
- **Minciencias — Convocatorias CTeI / SGR:** `https://minciencias.gov.co/convocatorias`
- **Agencia de Renovación del Territorio (Obras por Impuestos):** `https://www.renovacionterritorio.gov.co/obras-por-impuestos` y `https://obrasporimpuestos.renovacionterritorio.gov.co/`
- **MinVivienda:** `https://minvivienda.gov.co/`
- **Agencia ATENEA:** `https://www.agenciaatenea.gov.co/`
- **Grupo BID / BID Lab — Convocatorias y Agua:** `https://www.iadb.org/es/como-trabajar-juntos/convocatorias` y `https://www.iadb.org/es/temas/agua-y-saneamiento/iniciativas/fuente-de-innovacion`
- **CAF:** `https://www.caf.com/`
- **Imagine H2O (aceleradora y postulaciones):** `https://www.imagineh2o.org/apply/`
- **Comisión Europea — Funding & Tenders Portal (Horizon Europe):** `https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/home`
- **Microsoft for Startups:** `https://www.microsoft.com/en-us/startups`
- **Google for Startups Cloud:** `https://cloud.google.com/startup`
- **Google.org Impact Challenges:** `https://www.google.org/impact-challenges/`
- **Green Climate Fund / GEF / World Bank GWSP / TNC:** `https://www.greenclimate.fund/partners/accredited-entities` · `https://www.thegef.org/` · `https://www.worldbank.org/en/programs/global-water-security-sanitation-partnership` · `https://www.nature.org/`
