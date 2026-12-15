# 0012 · Informe semanal de cambios, con el motivo de cada uno

- **Estado:** aceptada
- **Fecha:** 2026-12-15

## Contexto

El sitio se actualiza solo cada lunes. La protección ante caídas ([0009](0009-proteccion-ante-caidas-bruscas.md)) avisa si el cambio es grande, pero los cambios chicos se publicaban sin que nadie se enterara: una obra que desaparece, unas citas que bajan, un preprint que sale en una revista. `datos/informe.json` ya listaba diferencias, pero es una herramienta de desarrollo y no decía por qué.

## Decisión

Cada actualización genera un **informe de cambios del contenido** (`scripts/informe_semanal.py`): cifras, publicaciones nuevas, eliminadas y corregidas, citas, trayectoria y sellos. No incluye nada del código ni de cómo corrió el recolector.

**Cada cambio lleva su motivo, y el motivo sale de un hecho comprobable.** Si no se puede saber, el informe lo dice; nunca lo supone ([0005](0005-no-inventar-datos.md)).

| Cambio | De dónde sale el motivo |
|---|---|
| Una obra desaparece | Se pregunta a OpenAlex por su registro: si responde otro identificador, se fusionó; si no responde, lo eliminó; si Tomás ya no figura vinculado, la desvinculó. Además: si ya no está en ORCID, si el recolector la unió como duplicado o si se quitó a mano en `contenido/` |
| Una obra aparece | En qué fuente apareció y si es reciente (este año o el anterior) o antigua |
| Una obra cambia | Qué dato cambió: DOI, título, año, revista, o si entró o salió de una fuente. Un preprint que se publica en una revista aparece aquí, no como obra nueva |
| Cambian las citas de una obra | Se compara quién la cita con la semana anterior (`datos/citantes.json`): se nombran las citas nuevas y las que ya no cuentan, con su motivo |
| Cambia el total de citas | Cuánto aportan las obras que suben, bajan, entran, salen o se vuelven a vincular al perfil |
| Cambia el índice h o i10 | Qué obras cruzaron el umbral |

### Dónde se ve

1. **«Mi panel» → Cambios:** la última actualización completa y las anteriores plegadas (hasta 26), en español e inglés. Lee `datos/cambios.js`, que el sitio público no carga.
2. **Por correo:** el flujo semanal agrega un comentario al *issue* permanente «Informe semanal de cambios» (etiqueta `informe-semanal`), asignado a la misma cuenta que recibe los avisos de la 0009. GitHub envía el comentario por correo. Una semana sin cambios también se informa.
3. **Si la actualización se retiene,** el aviso de la 0009 lleva este mismo detalle, para decidir si el cambio es real.

### Límites conocidos

- El total de citas lo calcula OpenAlex por su cuenta y no siempre coincide con la suma por obra, ni el número de una obra con la lista de quienes la citan. El informe lo indica.
- Como máximo se consultan 60 motivos por ejecución. El resto queda como «no se pudo comprobar».
- Los informes del 23-nov al 14-dic-2026 se reconstruyeron el 15-dic a partir de los datos publicados y están marcados así. No tienen el detalle de quién cita, porque entonces no se guardaba.
