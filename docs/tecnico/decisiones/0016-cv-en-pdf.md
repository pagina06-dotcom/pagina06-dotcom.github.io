# 0016 · CV en PDF: una página con los datos del sitio, impresa por el navegador

- **Estado:** propuesta
- **Fecha:** 2027-01-02. Tarea 5.6.

## Contexto

El alcance pide un CV descargable que coincida con los datos del sitio y se genere solo en cada actualización. El recolector usa solo la biblioteca estándar de Python ([0003](0003-recolector-python-sin-dependencias.md)), que no crea archivos PDF.

## Decisión

1. **`scripts/cv.py` arma una página A4** con el mismo paquete que lee el sitio y la convierte en PDF con un navegador sin ventana. GitHub Actions ya trae Chrome, así que no se agrega ninguna dependencia. En el computador usa Chrome o Edge. **El CV no busca datos en la web:** el recolector los guarda en los JSON de `datos/` y el CV solo lee lo guardado. Lo único que carga de internet es la tipografía; sin conexión usa Arial.
2. **Dos archivos:** `datos/cv-es.pdf` y `datos/cv-en.pdf`. Se generan cada vez que se arma `datos/sitio.js`, y solo si cambió el contenido.
3. **Si falla, queda el anterior.** La actualización semanal no se detiene y deja un aviso en la ejecución. El sitio muestra de qué fecha son los datos del CV.
4. **Solo publicaciones en las que Tomás figura como autor.** Las que trae ORCID sin autores registrados no van (12 al 28-dic-2026), porque en algunas no está claro que sea autor. Cuando él las confirma, se agregan a `incluir` en `contenido/cv.json`. Por eso el CV puede listar menos obras que el sitio.
5. **Sin notas sobre el sitio.** Es un currículum: no lleva la fuente de cada sección, la fecha de los datos ni la etiqueta de texto redactado con IA. Todo eso sigue en el sitio, que es donde se revisa ([0013](0013-textos-con-ia.md)). Solo queda «OpenAlex» junto a las citas y el índice h, porque esas cifras cambian según la fuente. Los años de formación que ORCID no tiene no se muestran, salvo el del doctorado, que sale de la tesis ([0017](0017-antecedentes-automaticos.md)).
6. **Un solo formato, el académico tradicional**, en este orden: perfil, cargos, afiliaciones, formación, publicaciones, proyectos, premios, charlas, servicio académico y ensayos. No se generan el del ERC ni el de ANID: el primero lo escribe cada persona para su propuesta y el segundo se llena en la plataforma de ANID.
7. **Funciona sin nada cargado a mano.** Las secciones sin datos no aparecen.
8. **Sin datos personales nuevos:** solo el correo que ya está en el sitio. No lleva fecha de nacimiento, teléfono ni estado civil.
