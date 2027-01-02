"""Ciudad y coordenadas de las actividades encontradas en la web, para el mapa de Trayectoria (decisión 0015).

El lugar viene copiado tal cual de la página («Kioto», «University of Oxford», «Auditorio … del ICB»). Aquí se busca:
  - si es una institución, en OpenAlex, con su nombre exacto;
  - si es una ciudad, en GeoNames (a través de Open-Meteo), con su nombre exacto en inglés o español.
Un nombre que puede ser de varios lugares no se ubica, salvo que el texto diga el país o que uno sea mucho más poblado.
Sin ubicación segura la actividad aparece igual en Trayectoria, pero sin punto en el mapa: nunca se adivina.
"""
import re
import urllib.parse

from textos_ia import _plano

GEONAMES = "https://geocoding-api.open-meteo.com/v1/search"
CABECERAS = {"User-Agent": "sitio-academico/1.0"}
MIN_POBLACION = 100_000   # sin el país en el texto, solo se aceptan ciudades de al menos este tamaño…
VECES_MAYOR = 10          # …y tantas veces más pobladas que la siguiente con el mismo nombre
CERCA = 0.5               # grados: dos partes del texto que dan puntos más lejanos que esto se contradicen
INSTITUCION = re.compile(r"\b(universi|institut|college|hochschule|academ|centre|center|centro|school|escuela|fundacion|foundation)")


def normal(s):
    return " ".join(re.findall(r"[a-z0-9]+", _plano(s or "")))


def partes(lugar):
    """«Sapporo (Hokkaido, Japan)» -> ["Sapporo", "Hokkaido", "Japan"]. Las que llevan números (salas, calles) no sirven."""
    trozos = [x.strip(" .:\"'“”«»") for x in re.split(r"[,;()/|–—]|\s-\s", lugar or "")]
    return [x for x in dict.fromkeys(trozos) if len(x) >= 3 and not re.search(r"\d", x)]


def institucion(nombre, pedir, oa_url):
    if not INSTITUCION.search(normal(nombre)):
        return None
    d = pedir(oa_url("https://api.openalex.org/institutions?" + urllib.parse.urlencode(
        {"search": nombre, "per-page": 10, "select": "id,display_name,display_name_alternatives,geo"}))) or {}
    iguales = [r for r in d.get("results", []) if normal(nombre) in
               {normal(x) for x in [r["display_name"], *(r.get("display_name_alternatives") or [])]}]
    g = (iguales[0].get("geo") or {}) if len(iguales) == 1 else {}
    if g.get("latitude") is None or not g.get("city"):
        return None
    return {"c": ", ".join(x for x in (g["city"], g.get("country")) if x), "ll": [g["latitude"], g["longitude"]], "de": "OpenAlex"}


def ciudad(nombre, otras, pedir):
    """otras: las demás partes del texto, donde puede estar el país o la región."""
    fichas = {}
    for i, idioma in enumerate(("en", "es")):
        d = pedir(GEONAMES + "?" + urllib.parse.urlencode({"name": nombre, "count": 20, "language": idioma}), cabeceras=CABECERAS) or {}
        for r in d.get("results") or []:
            if str(r.get("feature_code", "")).startswith("PPL"):
                f = fichas.setdefault(r["id"], {"n": [None, None], "pob": r.get("population") or 0, "ll": [r["latitude"], r["longitude"]], "zona": set()})
                f["n"][i] = ", ".join(x for x in (r["name"], r.get("country")) if x)
                f["zona"] |= {normal(r.get(k)) for k in ("country", "admin1")} - {""}
                f["igual"] = f.get("igual") or normal(r["name"]) == normal(nombre)
    iguales = sorted((f for f in fichas.values() if f["igual"]), key=lambda f: -f["pob"])
    zona = [f for f in iguales if f["zona"] & {normal(o) for o in otras}]
    if zona:
        elegida = zona[0]
    elif iguales and iguales[0]["pob"] >= MIN_POBLACION and (len(iguales) == 1 or iguales[0]["pob"] >= VECES_MAYOR * iguales[1]["pob"]):
        elegida = iguales[0]
    else:
        return None
    en, es = elegida["n"]
    return {"c": [en or es, es or en], "ll": elegida["ll"], "de": "GeoNames"}


def buscar(lugar, pedir, oa_url):
    """{"c": ciudad y país, "ll": [lat, lon], "de": fuente}, o None si no hay una ubicación segura."""
    trozos = partes(lugar)
    for x in dict.fromkeys([lugar, *trozos]):
        r = institucion(x, pedir, oa_url)
        if r:
            return r
    halladas = [r for x in trozos if (r := ciudad(x, [o for o in trozos if o != x], pedir))]
    if not halladas or any(abs(a - b) > CERCA for r in halladas for a, b in zip(r["ll"], halladas[0]["ll"])):
        return None
    return halladas[0]


def ubicar(actividades, pedir, oa_url, log):
    """Agrega "geo" a las actividades con lugar que aún no lo tienen; None = se buscó y no es seguro. Devuelve el resumen.
    Si el servicio falla no se anota nada y se vuelve a intentar la próxima semana."""
    vistos = {}
    for a in actividades:
        if not a.get("place") or "geo" in a:
            continue
        try:
            if a["place"] not in vistos:
                vistos[a["place"]] = buscar(a["place"], pedir, oa_url)
        except Exception as e:  # noqa: BLE001
            log(f"  ! ubicación de «{a['place'][:60]}»: {type(e).__name__}")
            continue
        a["geo"] = vistos[a["place"]]
        log(f"  {a['place'][:60]} -> {a['geo']['c'] if a['geo'] else 'sin ubicación segura'}")
    return f"{sum(1 for a in actividades if a.get('geo'))} de {len(actividades)} actividades con punto en el mapa"
