# 0009 · Protección ante caídas bruscas en las fuentes

- **Estado:** aceptada
- **Fecha:** 2026-12-15 (evaluada el 2026-11-17, tarea 2.3)

## Contexto

El sitio publica solo, cada lunes, lo que traen las fuentes. Si una fuente cambia bruscamente, el cambio queda publicado sin que nadie lo revise. Ya pasó: el 4-nov-2026 OpenAlex desvinculó 5 obras de Tomás y su perfil bajó de 900 a 792 citas y de h 20 a 18. Si la actualización semanal hubiera corrido ese día, el sitio habría mostrado la caída como si fuera real.

La tarea 2.2 ([0006](0006-recuperar-citas-sin-sumarlas-al-perfil.md)) resuelve **ese** caso para las obras, pero no protege las cifras del perfil ni otros cambios.

Volvió a pasar el 30-nov-2026, ya con el sitio publicado: las citas bajaron de 977 a 941 y el i10 de 30 a 27, y esas cifras estuvieron a la vista una semana. El 7-dic OpenAlex volvió a vincular las obras y el perfil subió a 1119.

### Qué puede pasar

| Caso | Ejemplo | ¿Estaba cubierto antes de esta decisión? |
|---|---|---|
| A. Una fuente no responde | Semantic Scholar devuelve 429 | **Sí:** se conservan sus datos anteriores ([0005](0005-no-inventar-datos.md)) |
| B. ORCID u OpenAlex no responden | Caída del servicio | **Sí:** el script se detiene y no sobrescribe nada |
| C. Obras que quedan solo en ORCID | OpenAlex desvincula obras (4-nov) | **Sí, para las obras:** se recuperan por DOI o título (2.2) |
| D. Bajan las cifras del perfil | Citas, h o i10 de OpenAlex bajan de golpe | **No** |
| E. Bajan muchas obras de la lista | Una obra se vuelve privada en ORCID, o OpenAlex fusiona registros | **No** |
| F. Suben de golpe las obras | OpenAlex vincula obras de un homónimo al perfil | **No** |
| G. La respuesta cambia de forma | La API cambia un campo y llegan vacíos | **En parte:** algunos errores detienen el script; otros dejan campos vacíos |

## Opciones evaluadas

| Opción | Cómo funciona | A favor | En contra | Esfuerzo |
|---|---|---|---|---|
| 1. No hacer nada más | Se queda lo de 2.2 | Sin trabajo | D, E, F y G se publican solos | 0 h |
| **2. Retener y avisar** | Se compara con la semana anterior. Si un cambio supera un umbral, **no se publica**: se mantienen los datos anteriores, se abre un *issue* en GitHub con el detalle y la ejecución termina en error (GitHub envía un correo). Una persona revisa y, si el cambio es real, lo aprueba ejecutando el workflow con la opción «aceptar cambios» | El sitio nunca muestra una caída sin revisar. La regla de [0005](0005-no-inventar-datos.md) se mantiene | Si nadie revisa, el sitio queda con los datos de la semana anterior hasta que alguien apruebe | 3–4 h |
| 3. Publicar y marcar | Se publica igual, con un aviso visible «cifra en revisión» y un *issue* | El sitio siempre está al día | El visitante ve la caída; el aviso confunde | 2–3 h |
| 4. Suavizar | Mostrar el máximo de las últimas semanas | Sin intervención | **Inventa cifras**: contradice [0005](0005-no-inventar-datos.md). Descartada | — |

## Decisión

**Opción 2: retener y avisar.** Antes de escribir, el recolector compara lo recolectado con lo publicado:

| Qué se compara con lo publicado | Se retiene si… | Constante en `scripts/actualizar.py` |
|---|---|---|
| Citas del perfil (`stats.cites`) | bajan más de 20 citas o más de 3 % | `MAX_BAJA_CITAS`, `MAX_BAJA_CITAS_PCT` |
| Índice h o i10 | bajan | — |
| Obras visibles | hay 3 o más menos | `MIN_BAJA_OBRAS` |
| Obras nuevas | son más de 10 (posible homónimo) | `MAX_OBRAS_NUEVAS` |
| Citas, h o i10 | llegan vacíos o en cero | — |

Con estos umbrales, de las actualizaciones del 18-nov al 14-dic-2026 solo se habría retenido la del 30-nov. Se ajustan con el uso.

### Qué no se retiene

- Las subidas normales: citas nuevas, hasta 10 obras nuevas.
- Las obras que se quitan a mano en `contenido/` (`obras_excluidas`, `ocultas`): ya las decidió una persona.
- Una obra que solo cambia de identificador, por ejemplo porque ahora tiene DOI: se reconoce por el título.

### Qué pasa cuando se retiene

1. `actualizar.py` no toca los datos publicados. Solo anota en `datos/fuentes.json` la clave `retenido` (fecha y motivos) y termina con el código 3.
2. El flujo semanal abre un *issue* con la etiqueta `datos-retenidos`, con las cifras y el detalle de qué cambiaría y por qué ([0012](0012-informe-semanal-de-cambios.md)). Si ya hay uno abierto, le agrega un comentario. La ejecución queda en rojo.
3. El *issue* se asigna a la cuenta dueña del repositorio, o a la que indique la variable `AVISAR_A`.
4. La página de Fuentes dice que la última consulta está en revisión y de qué fecha son los datos que se ven. «Mi panel» muestra además los motivos y el enlace al aviso.

### Cómo se resuelve

- **El cambio es real:** Actions → «Actualizar datos» → Run workflow, marcando «Publicar aunque haya cambios bruscos». Es lo mismo que `python scripts/actualizar.py --aceptar-cambios`.
- **Es un error de la fuente:** no hay que hacer nada. Cada lunes se vuelve a consultar y, cuando las cifras se recuperan, se publica sola.
- En ambos casos el aviso se cierra solo al publicar.

Un cambio del propio recolector también puede activar la protección, por ejemplo si une más duplicados. En ese caso se publica con `--aceptar-cambios`.
