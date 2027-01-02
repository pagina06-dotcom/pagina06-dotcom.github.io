# 0017 · Proyectos, revisión por pares y páginas, obtenidos solos de las fuentes

- **Estado:** propuesta
- **Fecha:** 2027-01-02. Tareas 4.4 y 5.6.

## Contexto

El sitio y el CV tienen que armarse solos con lo que hay en fuentes públicas; lo que completa una persona es opcional. Los proyectos estaban cargados a mano porque la sección de financiamiento de ORCID está vacía, y al CV le faltaban datos habituales: volumen y páginas, revisión por pares, tesis y años en cada institución.

## Decisión

`scripts/antecedentes.py` consulta cada semana, sin claves nuevas:

1. **Proyectos que dirige o integra:** OpenAlex publica los fondos con su responsable, identificado con el mismo perfil de autor que usamos para las publicaciones. Para Chile, sus datos vienen del historial de proyectos adjudicados de ANID.
2. **Fondos que reconocen sus publicaciones:** Crossref y OpenAlex. Se muestran con «Reconocido en N publicaciones», sin atribuirle un rol. Hacen falta al menos 2 publicaciones y que OpenAlex tenga el título. El código se repite entre financistas, así que también tiene que coincidir el organismo (ANID, CONICYT y Fondecyt cuentan como uno).
3. **Revisión por pares:** ORCID, donde la informan las editoriales. OpenAlex da el nombre de cada revista a partir del ISSN.
4. **Volumen, número y páginas:** Crossref, por DOI.

Se guarda en `datos/antecedentes.json`. Si una fuente falla, se conserva lo anterior de esa parte. Los proyectos salen en la página Proyectos y en el CV. Si uno ya está cargado a mano se muestra ese, igual que con las actividades ([0014](0014-busqueda-web-de-actividades.md)).

Con datos que ya había, el CV suma los años de cada afiliación (los de las publicaciones firmadas con ella) y el año y título de la tesis, si hay una sola y es de la universidad del doctorado.

## Qué no se encontró

Docencia, dirección de tesis, sociedades e idiomas no están en estas fuentes. Esas secciones no aparecen: no se inventan ni se muestran vacías.

## Corrección de datos

OpenAlex interpreta «Brussels Free University» como la Université libre de Bruxelles. Las firmas revisadas son del Centre Leo Apostel, de la Vrije Universiteit Brussel, así que ambas se unen en `contenido/correcciones.json`.
