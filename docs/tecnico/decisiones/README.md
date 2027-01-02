# Registro de decisiones técnicas (ADR)

Cada decisión importante se guarda en un archivo `NNNN-titulo-breve.md` con estas secciones:

- **Estado:** propuesta, aceptada, reemplazada por NNNN
- **Contexto:** qué problema había
- **Decisión:** qué se eligió

Las decisiones no se borran. Si una cambia, se escribe una nueva que reemplaza a la anterior.

## Índice

| N.º | Decisión | Estado | Fecha |
|---|---|---|---|
| [0001](0001-flujo-de-trabajo-git.md) | Flujo de trabajo con Git: GitHub Flow | Aceptada | 2026-11-09 |
| [0002](0002-sitio-estatico-sin-servidor.md) | Sitio estático en GitHub Pages, sin servidor ni base de datos | Aceptada | 2026-10-29 |
| [0003](0003-recolector-python-sin-dependencias.md) | Recolector en Python solo con la biblioteca estándar | Aceptada | 2026-10-29 |
| [0004](0004-fuentes-base-y-sellos.md) | ORCID y OpenAlex como fuentes base; las demás, como sellos de verificación | Aceptada | 2026-11-02 |
| [0005](0005-no-inventar-datos.md) | No inventar datos: corregir solo quitando, uniendo o renombrando | Aceptada | 2026-10-29 |
| [0006](0006-recuperar-citas-sin-sumarlas-al-perfil.md) | Recuperar las citas de obras solo en ORCID, sin sumarlas al perfil | Aceptada | 2026-11-17 |
| [0007](0007-clave-de-openalex.md) | Clave de OpenAlex como secreto de GitHub | Aceptada | 2026-11-17 |
| [0008](0008-ia-gemini-y-busqueda-web.md) | IA con Gemini y búsqueda web para completar lo que no tienen las fuentes | Aceptada | 2026-11-09 |
| [0009](0009-proteccion-ante-caidas-bruscas.md) | Protección ante caídas bruscas en las fuentes: retener y avisar | Aceptada | 2026-12-15 |
| [0010](0010-frontend-sin-frameworks.md) | Frontend en JavaScript sin frameworks ni paso de compilación | Aceptada | 2026-10-29 |
| [0011](0011-datos-incompletos.md) | Datos incompletos: se muestran sin lo que falta y el aviso va solo en el panel | Aceptada | 2026-11-18 |
| [0012](0012-informe-semanal-de-cambios.md) | Informe semanal de cambios, con el motivo de cada uno | Aceptada | 2026-12-15 |
| [0013](0013-textos-con-ia.md) | Textos redactados con IA: cada frase con su respaldo y dos filtros | Aceptada | 2026-12-16 |
| [0014](0014-busqueda-web-de-actividades.md) | Búsqueda web de actividades: cada dato tal cual en la página original | Aceptada | 2026-12-17 |
| [0015](0015-ubicacion-de-las-actividades.md) | Ubicación de las actividades en el mapa: solo nombres exactos y sin ambigüedad | Propuesta | 2027-01-01 |
| [0016](0016-cv-en-pdf.md) | CV en PDF: una página con los datos del sitio, impresa por el navegador | Propuesta | 2027-01-02 |
| [0017](0017-antecedentes-automaticos.md) | Proyectos, revisión por pares y páginas, obtenidos solos de las fuentes | Propuesta | 2027-01-02 |
