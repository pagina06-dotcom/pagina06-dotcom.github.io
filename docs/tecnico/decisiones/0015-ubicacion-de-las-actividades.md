# 0015 · Ubicación de las actividades en el mapa: solo nombres exactos y sin ambigüedad

- **Estado:** propuesta
- **Fecha:** 2027-01-01. Tarea 5.2; completa la [0014](0014-busqueda-web-de-actividades.md).

## Contexto

El mapa de Trayectoria mostraba afiliaciones y lugares cargados a mano, pero no las actividades encontradas en la web. Su lugar es texto libre copiado de la página («Kioto», «University of Oxford», «Auditorio … del ICB»), sin coordenadas, y muchas veces no está.

Se probaron tres servicios gratuitos con los lugares reales. Nominatim (OpenStreetMap) acertó con las ciudades solas, pero puso «University of Oxford» en California y «Sapporo (Hokkaido, Japan)» en un consulado. OpenAlex acertó con las universidades y GeoNames con las ciudades.

## Decisión

`scripts/ubicaciones.py` corre después de la búsqueda web:

1. **Instituciones en OpenAlex**, que ya es fuente del sitio, solo si el nombre es exactamente el mismo.
2. **Ciudades en GeoNames**, a través de la API de Open-Meteo (sin clave, gratuita para uso no comercial), solo si el nombre es exactamente el mismo en inglés o español.
3. **Sin ambigüedad.** Si varios lugares se llaman igual, se usa el país o la región que diga el texto. Si no dice ninguno, solo se acepta una ciudad de al menos 100.000 habitantes y diez veces más poblada que la siguiente. Si dos partes del texto apuntan a ciudades distintas, no se ubica.
4. **Lo dudoso queda sin punto.** La actividad aparece igual en el panel del año y en la trayectoria completa. No se deduce la ciudad a partir del organizador ni del sitio web.
5. **Una sola vez.** El resultado se guarda en `geo`. Si el servicio falla, no se guarda nada y se reintenta la semana siguiente.

En el mapa hay un punto por ciudad, con un cuadro por tipo (afiliación, evento…). Las ciudades que al zoom actual quedan casi encima se juntan en un solo cuadrado con el total («2 afiliaciones · 2 actividades»); al acercar el mapa, o al hacer clic en él, se separan con una animación y aparecen los nombres. Cuando una ciudad tiene varias cosas, su etiqueta dice cuántas («Brussels · 2 afiliaciones») y se despliega para mostrar cuáles son. En el panel y en la lista, cada actividad lleva su enlace y su fuente.

Para un producto de pago habría que contratar Open-Meteo o usar la descarga de GeoNames (CC BY, permite uso comercial).
