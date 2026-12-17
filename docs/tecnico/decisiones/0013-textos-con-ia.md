# 0013 · Textos redactados con IA: cada frase con su respaldo y dos filtros

- **Estado:** aceptada
- **Fecha:** 2026-12-16. Implementa la parte de redacción de la [0008](0008-ia-gemini-y-busqueda-web.md).

## Contexto

La frase bajo el nombre, la biografía y los textos de áreas y líneas se cargaban a mano. La [0008](0008-ia-gemini-y-busqueda-web.md) decidió redactarlos con Gemini, solo a partir de datos recolectados y con verificación antes de publicar. Faltaba definir cómo se verifica un texto escrito por una IA.

## Decisión

`scripts/textos_ia.py` escribe ocho textos en inglés y español: frase de la portada, biografía, dos áreas (Cooperación internacional e Interdisciplinariedad) y cuatro líneas de investigación.

1. **La IA recibe datos numerados**, no páginas ni resúmenes: formación y vínculos de ORCID; afiliaciones, títulos de obras y temas de OpenAlex; y, solo para la biografía, los cargos cargados a mano. Cada texto puede usar solo los que le corresponden.
2. **Cada frase indica en qué datos se apoya.** Ese respaldo se guarda en `datos/textos.json`, así que de cualquier frase publicada se puede saber de dónde salió.
3. **Filtro sin IA.** Se rechaza la frase si cita un dato inexistente, si trae un año, cifra, nombre propio o cargo que no está en los datos que cita, o si contiene elogios.
4. **Segundo filtro, con otro modelo.** Responde si la frase se desprende de esos datos.
5. **Una frase rechazada se devuelve con el motivo**, hasta tres intentos. Si el texto no se logra, queda el anterior; si nunca hubo uno, el cargado a mano.
6. **Se reescribe solo si cambian sus datos.** Cada texto guarda una huella de ellos. Los textos no mencionan cantidades de obras ni de citas, que cambian cada semana. También se puede pedir que los reescriba todos, desde Actions o con `--reescribir-textos`.
7. **Los dos idiomas se redactan desde los datos**, no traduciendo uno del otro, y se publican juntos.
8. **Etiqueta visible** en cada texto: «Texto generado con IA a partir de datos de ORCID y OpenAlex» y la fecha. Los textos reescritos aparecen en el informe semanal ([0012](0012-informe-semanal-de-cambios.md)).

`contenido/ia.json` define los modelos y permite **fijar** un texto: los de `fijados` no se generan y muestran lo cargado a mano.

### Lo que los datos no dicen

ORCID y OpenAlex no tienen los cargos de Tomás (profesor en UTEM, director del grupo SYMP, fundador de DICTA). Para no perderlos, la biografía recibe además los de `contenido/perfil.json`, cargados a mano, y su etiqueta lo dice. Se desactiva con `usar_datos_declarados` en `contenido/ia.json`. Los demás textos no los reciben.

Las descripciones de las subáreas (por ejemplo, Sostenibilidad o Educación) y «Trabaja conmigo» siguen a mano, porque ninguna fuente las respalda.
