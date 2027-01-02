# Sitio de Tomás Veloz — prototipo

Plantillas del sitio según el diseño aprobado (dirección «Grilla»), con datos reales obtenidos de las APIs.

| Archivo | Qué es |
|---|---|
| `index.html` | Sitio público (vista visitante): 9 pantallas, ES/EN, claro/oscuro, escritorio y móvil |
| `admin.html` | Plantillas **estáticas** de administración: edición sobre el sitio y «Mi panel». Muestran qué se puede editar; los botones no guardan nada |
| `scripts/actualizar.py` | Recolector de datos (solo biblioteca estándar de Python) |
| `scripts/informe_semanal.py` | Informe semanal: qué cambió en el contenido y por qué |
| `scripts/textos_ia.py` | Textos redactados con IA (Gemini) y los filtros que los comprueban |
| `scripts/actividades_web.py` | Búsqueda web de charlas, talleres y estadías (Tavily + Gemini) y sus comprobaciones |
| `scripts/ubicaciones.py` | Ciudad y coordenadas de esas actividades, para el mapa (GeoNames y OpenAlex) |
| `scripts/antecedentes.py` | Proyectos y fondos, revisión por pares, volumen y páginas de cada publicación |
| `scripts/cv.py` | CV en PDF, en español e inglés, con los mismos datos del sitio |
| `contenido/*.json` | Lo que se carga por formulario: textos, perfiles, charlas, proyectos, escritos, correcciones |
| `datos/*.json` | Lo que genera el recolector. No se edita a mano |
| `datos/sitio.js` | Paquete que lee la página (contenido + datos) |
| `.github/workflows/actualizar.yml` | Ejecución semanal en GitHub Actions |
| `pruebas/` | Pruebas automáticas del recolector |

## Abrir

Doble clic en `index.html` (funciona sin servidor). Para la vista de Tomás, `admin.html`, o el enlace «Vista Tomás (plantilla)» en el pie.

Rutas útiles: `#home/line-cot`, `#area-cooperation/sust`, `#area-free`, `#publications`, `#journey`, `#sources`; en `admin.html` también `#panel`, `#panel/pubs`, `#panel/profiles`, `#panel/content`, `#panel/sources`, `#panel/changes` y, solo en local, `#panel/build`.

### Solo automático (herramienta local)

Al abrir el sitio desde este computador (doble clic en `index.html`, o `localhost`) aparece abajo a la derecha una barra **LOCAL** con la casilla **Solo automático**. El sitio publicado nunca la muestra.

Oculta todo lo cargado a mano en `contenido/` (fotos, cargos, subáreas, charlas, proyectos, escritos, «Trabaja conmigo», residencias y premios) y muestra cómo se ve el sitio solo con lo que trae el recolector. Se recuerda en el navegador hasta desactivarla. A medida que una sección pase a generarse sola (IA, búsqueda web…), deja de ocultarse.

### Cómo se construyó el sitio

Cada ejecución del recolector escribe `datos/informe.json` y lo imprime en la terminal: los pasos en orden con su tiempo y resultado, cuántas consultas se hicieron a cada fuente, cuánto se tomó de la memoria de búsquedas, **qué cambió respecto de la ejecución anterior** (cifras, obras nuevas o quitadas, citas por obra, sellos) y la fecha del contenido manual. En el sitio se ve en `admin.html#panel/build` (Mi panel → Actualización), **solo en local**: es una herramienta de desarrollo y el sitio publicado no muestra esa pestaña.

## Actualizar datos

```
python scripts/actualizar.py            # todo (unos 4 min; arXiv pide 3 s entre consultas)
python scripts/actualizar.py --rapido   # sin buscar arXiv por título
python scripts/actualizar.py --sin-red  # solo rearma datos/sitio.js después de editar contenido/
python scripts/actualizar.py --solo-textos  # solo reescribe los textos con IA que lo necesiten
python scripts/actualizar.py --solo-web     # solo busca charlas, talleres y estadías en la web
python scripts/actualizar.py --solo-mapa    # solo ubica en el mapa las actividades que falten
python scripts/actualizar.py --aceptar-cambios  # publica aunque haya cambios bruscos, después de revisarlos
python -m unittest discover pruebas     # pruebas automáticas (sin red)
```

Fuentes que consulta: ORCID y OpenAlex (base de la lista), Crossref, DataCite, Semantic Scholar, zbMATH Open y arXiv (sellos de verificación). DBLP se lee desde Semantic Scholar. Las ubicaciones del mapa vienen de las instituciones de OpenAlex.

**Búsquedas lentas.** zbMATH tarda unos 7 s por DOI y arXiv pide 3 s entre consultas por título. `datos/busquedas.json` recuerda la última búsqueda de cada obra en esas dos fuentes, así que cada semana solo se buscan las obras nuevas y, por turno, las 8 revisadas hace más tiempo (al menos 4 semanas). Si se borra ese archivo, la siguiente ejecución vuelve a buscarlas todas (unos 15 minutos).

Si una fuente falla, se conservan sus sellos anteriores y la página de Fuentes lo indica. Si ORCID u OpenAlex fallan, no se sobrescribe nada.

**Cambios bruscos.** Si las cifras bajan de golpe o aparecen muchas obras nuevas, la actualización **no se publica**: el sitio mantiene los datos anteriores y se abre un *issue* con la etiqueta `datos-retenidos`. Si el cambio es real, se publica desde Actions → «Actualizar datos» → Run workflow, marcando «Publicar aunque haya cambios bruscos». Si es un error de la fuente, no hay que hacer nada: cuando se corrige, se publica sola. Umbrales y detalle en la [decisión 0009](docs/tecnico/decisiones/0009-proteccion-ante-caidas-bruscas.md).

**Informe semanal.** Cada actualización explica qué cambió en el sitio y por qué: publicaciones nuevas, eliminadas o corregidas, y qué citas ganó o perdió cada obra. Se ve en «Mi panel» → Cambios y llega como comentario al *issue* «Informe semanal de cambios». Detalle en la [decisión 0012](docs/tecnico/decisiones/0012-informe-semanal-de-cambios.md).

**Textos con IA.** La frase de la portada, la biografía y los textos de áreas y líneas los redacta Gemini a partir de los datos de ORCID y OpenAlex. Cada frase se comprueba con esos datos antes de publicarse, y un texto se reescribe solo cuando cambian los suyos; si Gemini no responde, quedan los anteriores. La clave se lee de `GEMINI_API_KEY`: en GitHub es un secreto del repositorio y en el computador va en `.env`. Para pedir que los reescriba todos: Actions → «Actualizar datos» → Run workflow, marcando «Reescribir los textos con IA» (o `--reescribir-textos` en el computador). Para que un texto no se genere y muestre lo cargado a mano, se agrega su identificador a `fijados` en `contenido/ia.json`. Detalle en la [decisión 0013](docs/tecnico/decisiones/0013-textos-con-ia.md).

**Charlas y eventos desde la web.** Cada semana se buscan en la web (Tavily) páginas que mencionen charlas, talleres, seminarios y estadías de Tomás. De cada página, Gemini copia el título, la fecha y el lugar; el recolector comprueba que estén tal cual en la página, y otro modelo confirma la actividad. Lo dudoso no se publica, y lo publicado se conserva si un servicio falla. La clave se lee de `TAVILY_API_KEY` (secreto del repositorio en GitHub, `.env` en el computador). Para ocultar una actividad equivocada, se agrega su dirección a `excluir` en `contenido/busqueda_web.json`. Detalle en la [decisión 0014](docs/tecnico/decisiones/0014-busqueda-web-de-actividades.md).

**CV en PDF.** Cada vez que se arma `datos/sitio.js` se generan también `datos/cv-es.pdf` y `datos/cv-en.pdf`, solo si los datos cambiaron. Hace falta Chrome o Edge (GitHub Actions ya trae Chrome); si no hay, quedan los anteriores. Solo van las publicaciones en las que Tomás figura como autor: para agregar una sin autores registrados que él confirmó, se pone su `id` en `incluir` de `contenido/cv.json`. Detalle en la [decisión 0016](docs/tecnico/decisiones/0016-cv-en-pdf.md).

**Clave de OpenAlex.** Desde noviembre de 2026 OpenAlex cobra cada consulta contra un presupuesto diario. Sin clave, ese presupuesto es pequeño (US$ 0,10) y lo comparten todos los que salen por la misma IP, como pasa en GitHub Actions. Con una clave gratuita (https://openalex.org/settings/api) el presupuesto es de US$ 1 al día, de sobra para una ejecución semanal. La clave se lee de la variable de entorno `OPENALEX_API_KEY`; en GitHub va como secreto del repositorio con ese mismo nombre.

**Obras que solo están en ORCID.** A veces OpenAlex fusiona registros duplicados y la versión que queda trae «Tomas Veloz» escrito pero sin vincular a su perfil, así que la obra deja de salir entre las suyas. Por eso el recolector busca en OpenAlex, por DOI o por título, cada obra que solo trajo ORCID, y la acepta solo si Tomás figura entre los autores. Si ya estaba en la lista, une el duplicado; si no, le agrega las citas y la marca como `"recuperada"`. Las citas del perfil (`stats.cites`, h, i10) siguen siendo las de OpenAlex, sin sumar nada; las recuperadas se informan aparte en `stats.cites_recuperadas`. Si el recolector avisa que una obra de ORCID está en OpenAlex pero Tomás no figura como autor, hay que revisarla y, si no es suya, agregarla a `obras_excluidas`.

## Corregir sin inventar

`contenido/correcciones.json` permite excluir obras o tipos, unir instituciones duplicadas (p. ej. UTEM aparece dos veces en OpenAlex) y renombrarlas. `contenido/lineas.json` guarda las reglas de línea, las líneas confirmadas por Tomás y las obras ocultas.

## Cómo contribuir

El proyecto usa **GitHub Flow**. El detalle y el porqué están en [docs/tecnico/decisiones/0001-flujo-de-trabajo-git.md](docs/tecnico/decisiones/0001-flujo-de-trabajo-git.md).

- `main` siempre funciona: GitHub Pages la publica. No se trabaja directamente sobre ella.
- Una rama corta por tarea de la carta Gantt, con su número: `feat/2.2-recuperar-citas`, `docs/6.1-documento-tecnico`, `fix/...`.
- Al terminar: probar en local → pull request a `main` → merge → borrar la rama. Antes, `git pull`, porque el proceso semanal también escribe en `main`.
- Mensajes con *Conventional Commits* en español: `feat:`, `fix:`, `docs:`, `refactor:`, `chore:`, y `datos:` para los datos regenerados (siempre en un commit aparte).
- Nunca subir claves ni archivos `.env`.
- Cada hito se marca con una etiqueta: `v0.1-H1`, `v0.2-H2` y `v1.0-H3`.
