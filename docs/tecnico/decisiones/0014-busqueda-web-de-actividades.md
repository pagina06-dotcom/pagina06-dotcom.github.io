# 0014 · Búsqueda web de actividades: cada dato tal cual en la página original

- **Estado:** aceptada
- **Fecha:** 2026-12-17. Implementa la parte de búsqueda web de la [0008](0008-ia-gemini-y-busqueda-web.md).

## Contexto

Las charlas, talleres, seminarios y estadías de Tomás no están en ORCID, OpenAlex ni ninguna base académica: hasta ahora se cargaban a mano en `contenido/eventos.json`. La [0008](0008-ia-gemini-y-busqueda-web.md) decidió buscarlas en la web con Tavily y Gemini, tomando los datos solo de la página original. Una prueba con 14 búsquedas encontró actividades reales en sitios de la VUB, la UTEM, universidades de Chile, Argentina, Filipinas, Alemania y Estados Unidos, pero también homónimos, perfiles, artículos y fechas de publicación confundidas con la fecha de la actividad.

## Decisión

`scripts/actividades_web.py` corre cada semana dentro del recolector:

1. **Búsqueda.** Unas 30 consultas a Tavily, que combinan el nombre con sus temas y con los sitios de sus instituciones (`contenido/busqueda_web.json`). Tavily solo entrega direcciones. Quedan fuera redes sociales, perfiles académicos, editoriales de artículos y repositorios (`dominios_excluidos`).
2. **Página original.** Se respeta su `robots.txt` y se pide una página por segundo a cada sitio. Si el sitio bloquea los robots, no se usa. Solo se leen páginas web, no archivos PDF.
3. **Que sea él.** La página tiene que nombrar a «Tomás Veloz» y contener al menos dos palabras de su contexto (VUB, CLEA, UTEM, DICTA, *quantum*, *chemical organization*…).
4. **Extracción con IA.** Gemini (modelo *lite*) recibe el texto de la página y copia, tal como están, el título, la fecha, el lugar y la frase que nombra a Tomás. El tipo y el rol se eligen de una lista fija.
5. **Comprobación sin IA.** La cita, el título, la fecha y el lugar tienen que estar en la página. La fecha la interpreta el código, no la IA: si no tiene año, solo se acepta cuando el día de la semana confirma el año de publicación de la página. Una fecha igual a la de publicación se rechaza, salvo que la frase que lo nombra diga lo mismo, porque suele ser la fecha de la noticia. Si esa frase trae su propia fecha, manda sobre la otra. El lugar que va pegado a su nombre es su afiliación, no el sitio de la actividad, y se quita. Lo rechazado por un dato mal copiado se pide una vez más, con el motivo.
6. **Confirmación con otro modelo.** Un modelo más capaz (el de los textos) lee el fragmento y responde si Tomás participó en esa actividad, con ese título y en esa fecha, y corrige el rol. Así se detectan, por ejemplo, títulos de la charla vecina en una lista de seminarios. Lo que no confirma no se publica.
7. **Sin duplicados.** Dos registros de la misma actividad (fechas compatibles y títulos casi iguales) quedan en uno, el más detallado. Las que ya están cargadas a mano se guardan, pero la página muestra la cargada a mano.
8. **Lo publicado se conserva.** Una actividad publicada no se vuelve a revisar. Si Tavily o Gemini fallan, quedan las de la semana anterior. Para ocultar una, se agrega su dirección o su id a `excluir` en `contenido/busqueda_web.json`.
9. **Memoria sin direcciones.** `datos/busqueda_web.json` guarda qué páginas ya se revisaron, solo con una huella de la dirección, porque el repositorio es público y muchas de esas páginas hablan de otras personas (Ley 21.719). Una página sin actividades se vuelve a mirar a los 90 días.
10. **Etiqueta visible.** Cada actividad dice «Encontrado en la web · datos extraídos con IA · fuente: dominio · fecha», con enlace a la página. Las nuevas aparecen en el informe semanal ([0012](0012-informe-semanal-de-cambios.md)).

En la página de Charlas y eventos van en una lista bajo las tarjetas cargadas a mano, sin tarjetas nuevas, y las más recientes entran a «Próximo y reciente» en la portada. El perfil lo elige la IA (el modelo de confirmar) entre los subtemas de `contenido/perfiles.json`: uno principal y, si de verdad toca otro perfil, uno más (`also`, el «También en» de las tarjetas), solo con códigos de esa lista. Se elige una vez por actividad (`perfil_ia`), incluidas las ya publicadas. Mientras Gemini no responda, vale la regla de líneas de las publicaciones (`contenido/lineas.json`) y se reintenta la semana siguiente. Clasificar no publica ningún dato nuevo: solo decide en qué filtro aparece la actividad. Los filtros por perfil cuentan también el perfil de «También en». Las coordenadas para el mapa están en la [0015](0015-ubicacion-de-las-actividades.md).
