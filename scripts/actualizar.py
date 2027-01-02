"""Recolector semanal del sitio de Tomás Veloz.

Consulta las fuentes académicas, une los duplicados y escribe:
  datos/publicaciones.json   lista unificada con línea sugerida y sellos de verificación
  datos/perfil.json          cifras, publicaciones por año, coautores, afiliaciones con ubicación
  datos/fuentes.json         estado y fecha de cada sincronización
  datos/busquedas.json       memoria de las búsquedas en arXiv y zbMATH (no va a la página)
  datos/cambios.json         informe semanal: qué cambió en el contenido y por qué (historial; ver informe_semanal.py)
  datos/cambios.js           lo mismo, para Mi panel
  datos/citantes.json        quién cita cada obra, para explicar los cambios de citas (no va a la página)
  datos/actividades.json     charlas, talleres y estadías encontradas en la web (actividades_web.py)
  datos/busqueda_web.json    memoria de las páginas ya revisadas, solo con una huella de su dirección (no va a la página)
  datos/informe.json         cómo fue esta ejecución: etapas, tiempos, consultas y qué cambió (Mi panel)
  datos/antecedentes.json    proyectos y fondos, revisión por pares, volumen y páginas (antecedentes.py)
  datos/cv-es.pdf, cv-en.pdf  CV con los mismos datos del sitio (cv.py); datos/cv.json dice de cuándo es
  datos/sitio.js             publicaciones, perfil, fuentes e informe + contenido/*.json, listo para la página

Uso:
  python scripts/actualizar.py            recolecta todo (unos 4 minutos; ~15 si datos/busquedas.json no existe)
  python scripts/actualizar.py --rapido   sin la búsqueda de arXiv por título
  python scripts/actualizar.py --sin-red  solo vuelve a armar datos/sitio.js (tras editar contenido/)
  python scripts/actualizar.py --solo-s2  solo reintenta Semantic Scholar (lo usa el flujo si pidió esperar)
  python scripts/actualizar.py --solo-web  solo busca charlas, talleres y estadías en la web
  python scripts/actualizar.py --solo-mapa  solo ubica en el mapa las actividades de la web que falten
  python scripts/actualizar.py --solo-antecedentes  solo busca proyectos, revisión por pares, volumen y páginas
  python scripts/actualizar.py --aceptar-cambios  publica aunque haya cambios bruscos (tras revisarlos)

Reglas: no se inventa nada. Si una fuente falla se conservan sus datos de la semana anterior;
si fallan ORCID u OpenAlex (la base de la lista) no se sobrescribe nada.
Si una cifra cambia de golpe respecto de lo publicado, no se publica: se mantienen los datos anteriores y el
script termina con el código 3 para que el flujo semanal avise (decisión 0009).
Las obras que solo trae ORCID se buscan en OpenAlex por DOI o título para recuperar sus citas.
Variables de entorno opcionales: OPENALEX_API_KEY (recomendada), GEMINI_API_KEY, TAVILY_API_KEY y CONTACTO_API.
Solo usa la biblioteca estándar de Python 3.10+.
"""
import argparse
import datetime as dt
import difflib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import actividades_web
import antecedentes
import cv
import informe_semanal as semanal
import textos_ia
import ubicaciones

ORCID = "0000-0003-3014-8340"
OPENALEX_AUTHOR = "A5026723884"

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTENIDO = os.path.join(RAIZ, "contenido")
DATOS = os.path.join(RAIZ, "datos")


def cargar_env():
    """Claves para probar en el computador: lee .env (que no se sube). En GitHub vienen de los secretos."""
    try:
        with open(os.path.join(RAIZ, ".env"), encoding="utf-8-sig") as f:
            for linea in f:
                k, igual, v = linea.strip().partition("=")
                if igual and not k.startswith("#") and v.strip():
                    os.environ.setdefault(k.strip(), v.strip().strip("\"'"))
    except FileNotFoundError:
        pass


cargar_env()
# Correo de contacto opcional para el "polite pool" de OpenAlex y Crossref (variable de entorno).
CONTACTO = os.environ.get("CONTACTO_API", "").strip()
UA = "tveloz-sitio/1.0 (sitio académico; GitHub Actions)" + (f" mailto:{CONTACTO}" if CONTACTO else "")
# Clave de OpenAlex (secreto de GitHub). Sin clave, OpenAlex da un presupuesto diario pequeño
# compartido por todos los que salen por la misma IP, y en GitHub Actions las IP son compartidas.
OPENALEX_KEY = os.environ.get("OPENALEX_API_KEY", "").strip()
# Clave de Gemini (secreto de GitHub) para los textos redactados con IA. Sin clave se mantienen los publicados.
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
# Clave de Tavily (secreto de GitHub) para la búsqueda web de actividades. Sin clave se mantienen las publicadas.
TAVILY_KEY = os.environ.get("TAVILY_API_KEY", "").strip()
HOY = dt.date.today().isoformat()

# Memoria de las búsquedas lentas (datos/busquedas.json): zbMATH tarda unos 7 s por DOI y arXiv pide
# 3 s entre consultas, así que cada semana solo se buscan las obras nuevas y unas pocas ya revisadas, por turno.
MEMORIA = os.path.join(DATOS, "busquedas.json")
MEMORIA_FUENTES = ("arxiv", "zbmath")

# Informe de la ejecución (datos/informe.json): qué se consultó, cuánto tardó cada etapa y qué cambió.
CONSULTAS = {}   # servidor -> [n.º de consultas, segundos esperando la respuesta]
ETAPAS = []      # [{"n": etapa, "s": segundos, "r": resultado}] en el orden en que corren
MEMORIA_USO = {}  # fuente -> {"consultadas", "de_memoria"}


NOMBRES = {"orcid": "ORCID", "openalex": "OpenAlex", "crossref": "Crossref", "datacite": "DataCite",
           "s2": "Semantic Scholar", "dblp": "DBLP", "zbmath": "zbMATH Open", "arxiv": "arXiv", "gemini": "Gemini", "tavily": "Tavily"}
SERVIDORES = {"pub.orcid.org": "ORCID", "api.openalex.org": "OpenAlex", "api.crossref.org": "Crossref",
              "api.datacite.org": "DataCite", "api.semanticscholar.org": "Semantic Scholar",
              "api.zbmath.org": "zbMATH Open", "export.arxiv.org": "arXiv",
              "generativelanguage.googleapis.com": "Gemini", "api.tavily.com": "Tavily",
              "geocoding-api.open-meteo.com": "GeoNames"}
SELLOS = ("crossref", "datacite", "s2", "zbmath", "arxiv", "dblp")


def etapa(nombre, t0, resultado):
    ETAPAS.append({"n": nombre, "s": round(time.time() - t0, 1), "r": resultado})
REVISAR_POR_SEMANA = 8   # obras ya revisadas que se vuelven a buscar cada semana, por fuente (las más antiguas primero)
REVISAR_DIAS = 28        # y solo si su última búsqueda tiene al menos estos días

# Protección ante caídas bruscas (decisión 0009): umbrales respecto de lo publicado. Ver revisar_cambios.
MAX_BAJA_CITAS = 20      # se retiene si las citas del perfil bajan más que esto…
MAX_BAJA_CITAS_PCT = 3   # …o más que este porcentaje
MIN_BAJA_OBRAS = 3       # se retiene si hay al menos estas obras visibles menos
MAX_OBRAS_NUEVAS = 10    # se retiene si aparecen más obras nuevas que esto (posible homónimo)
SALIDA_RETENIDO = 3      # código de salida cuando no se publica por un cambio brusco


# ---------------------------------------------------------------- utilidades
def log(*a):
    print(*a, flush=True)


def pedir(url, datos=None, cabeceras=None, intentos=4, json_=True):
    """GET/POST con reintentos ante 429 y errores 5xx. Devuelve None si el recurso no existe (404)."""
    cab = {"User-Agent": UA, "Accept": "application/json"}
    cab.update(cabeceras or {})
    cuerpo = None
    if datos is not None:
        cuerpo = json.dumps(datos).encode()
        cab["Content-Type"] = "application/json"
    servidor = urllib.parse.urlparse(url).netloc
    c = CONSULTAS.setdefault(servidor, [0, 0.0])
    c[0] += 1
    t0 = time.time()
    try:
        return _pedir(url, cuerpo, cab, intentos, json_)
    finally:
        c[1] += time.time() - t0


def _pedir(url, cuerpo, cab, intentos, json_):
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, data=cuerpo, headers=cab)
            with urllib.request.urlopen(req, timeout=40) as r:
                txt = r.read().decode("utf-8")
                return json.loads(txt) if json_ else txt
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code in (429, 500, 502, 503, 504) and i < intentos - 1:
                time.sleep(3 * (i + 1) ** 2)
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if i < intentos - 1:
                time.sleep(3 * (i + 1))
                continue
            raise


def leer_json(ruta, defecto=None):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return defecto


def escribir_json(ruta, obj):
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def doi_limpio(d):
    if not d:
        return None
    d = d.strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    return d or None


def sin_tildes(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def oa_url(url):
    """Agrega la clave de OpenAlex a la consulta, si hay una configurada."""
    if OPENALEX_KEY:
        url += ("&" if "?" in url else "?") + "api_key=" + urllib.parse.quote(OPENALEX_KEY)
    return url


# ---------------------------------------------------------------- fuentes base
def orcid_obras():
    d = pedir(f"https://pub.orcid.org/v3.0/{ORCID}/works")
    obras = []
    for g in d.get("group", []):
        s = g["work-summary"][0]  # ORCID elige el resumen preferido primero
        doi = None
        for e in (s.get("external-ids") or {}).get("external-id", []):
            if e.get("external-id-type") == "doi":
                doi = doi_limpio(e.get("external-id-value"))
                break
        parte = {e.get("external-id-type"): e.get("external-id-value")
                 for e in (s.get("external-ids") or {}).get("external-id", [])
                 if e.get("external-id-relationship") == "part-of"}
        fecha = s.get("publication-date") or {}
        anio = (fecha.get("year") or {}).get("value")
        obras.append({
            "t": ((s.get("title") or {}).get("title") or {}).get("value"),
            "y": int(anio) if anio else None,
            "doi": doi,
            "ty": (s.get("type") or "").replace("journal-article", "article").replace("conference-paper", "conference-paper"),
            "v": (s.get("journal-title") or {}).get("value") if s.get("journal-title") else None,
            "put": s.get("put-code"),
            "issn": parte.get("issn"),  # de la revista o el libro que contiene la obra, si ORCID lo trae
            "isbn": parte.get("isbn"),
        })
    return obras


def orcid_secciones():
    """Cuenta lo que hay en cada sección de ORCID (para Fuentes) y trae empleos y formación."""
    out = {}
    for sec in ("employments", "educations", "fundings", "distinctions", "invited-positions", "peer-reviews"):
        d = pedir(f"https://pub.orcid.org/v3.0/{ORCID}/{sec}") or {}
        grupos = d.get("affiliation-group", d.get("group", []))
        out[sec] = len(grupos)
        if sec in ("employments", "educations"):
            filas = []
            for g in grupos:
                for s in g.get("summaries", []):
                    e = next(iter(s.values()))
                    o = e.get("organization") or {}
                    ini = ((e.get("start-date") or {}).get("year") or {}).get("value")
                    fin = ((e.get("end-date") or {}).get("year") or {}).get("value")
                    filas.append({"org": o.get("name"), "ciudad": (o.get("address") or {}).get("city"),
                                  "pais": (o.get("address") or {}).get("country"),
                                  "rol": e.get("role-title"), "depto": e.get("department-name"),
                                  "desde": ini, "hasta": fin})
            out[sec + "_detalle"] = filas
    return out


def openalex_autor():
    return pedir(oa_url(f"https://api.openalex.org/authors/{OPENALEX_AUTHOR}"))


def openalex_obras():
    obras, cursor = [], "*"
    while cursor:
        url = ("https://api.openalex.org/works?filter=author.id:" + OPENALEX_AUTHOR +
               "&per_page=200&cursor=" + urllib.parse.quote(cursor))
        d = pedir(oa_url(url))
        obras += d["results"]
        cursor = d["meta"].get("next_cursor")
        if not d["results"]:
            break
    return obras


def openalex_buscar(oa):
    """Un registro de OpenAlex por su id. Si se fusionó con otro, OpenAlex redirige y responde el que quedó."""
    return pedir(oa_url(f"https://api.openalex.org/works/{oa}?select=id,title,type,is_paratext,is_retracted,"
                        "authorships,referenced_works"))


def openalex_citantes(obras):
    """Qué obras citan a cada una: {"obras": {id: [citantes]}, "citantes": {id: [título, año]}}."""
    ids = sorted({o["oa"] for o in obras if o.get("oa") and o.get("c")})
    por_obra, citantes = {i: [] for i in ids}, {}
    for i in range(0, len(ids), 50):
        vistos, pagina = set(), 1
        while True:  # con page= y no con cursor=: sin clave, OpenAlex solo permite page= después de la primera página
            d = pedir(oa_url("https://api.openalex.org/works?filter=cites:" + "|".join(ids[i:i + 50]) +
                             "&select=id,title,publication_year,referenced_works&sort=publication_date:desc"
                             f"&per_page=200&page={pagina}"))
            for w in d["results"]:
                wid = w["id"].rsplit("/", 1)[-1]
                vistos.add(wid)
                citantes[wid] = [w.get("title"), w.get("publication_year")]
                for ref in w.get("referenced_works") or []:
                    ref = ref.rsplit("/", 1)[-1]
                    if ref in por_obra and wid not in por_obra[ref]:
                        por_obra[ref].append(wid)
            if not d["results"] or len(vistos) >= d["meta"]["count"]:
                break
            pagina += 1
        if len(vistos) != d["meta"]["count"]:  # una lista incompleta se vería como citas perdidas
            raise RuntimeError(f"OpenAlex entregó {len(vistos)} de {d['meta']['count']} obras que citan")
    return {"obras": {k: sorted(v) for k, v in por_obra.items()}, "citantes": dict(sorted(citantes.items()))}


def openalex_instituciones(ids):
    out = {}
    ids = list(ids)
    for i in range(0, len(ids), 50):
        lote = "|".join(ids[i:i + 50])
        d = pedir(oa_url(f"https://api.openalex.org/institutions?filter=openalex_id:{lote}&per_page=50"))
        for r in d["results"]:
            g = r.get("geo") or {}
            out[r["id"].rsplit("/", 1)[-1]] = {
                "nombre": r["display_name"], "ciudad": g.get("city"), "pais": g.get("country"),
                "ll": [g.get("latitude"), g.get("longitude")] if g.get("latitude") is not None else None,
                "ror": r.get("ror")}
    return out


# ---------------------------------------------------------------- unificación
def es_tomas(autoria, autor_id):
    """¿Esta autoría de OpenAlex es Tomás? Por su ID o, si OpenAlex no la vinculó, por el nombre escrito."""
    if (autoria["author"].get("id") or "").endswith(autor_id):
        return True
    for nombre in (autoria.get("raw_author_name"), autoria["author"].get("display_name")):
        partes = re.findall(r"[a-z]+", sin_tildes(nombre))
        if "veloz" in partes and ("tomas" in partes or "t" in partes):
            return True
    return False


def ficha_openalex(w, autor_id):
    """Convierte una obra de OpenAlex al formato de datos/publicaciones.json."""
    doi = doi_limpio(w.get("doi"))
    src = (w.get("primary_location") or {}).get("source") or {}
    autorias = w.get("authorships", [])
    arxiv = None
    for loc in w.get("locations", []):
        u = (loc.get("landing_page_url") or "") + " " + (loc.get("pdf_url") or "")
        m = re.search(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5}|[a-z\-]+/[0-9]{7})", u)
        if m:
            arxiv = m.group(1)
            break
    if not arxiv and doi and doi.startswith("10.48550/arxiv."):
        arxiv = doi.split("arxiv.", 1)[1]
    return {
        "id": doi or "oa:" + w["id"].rsplit("/", 1)[-1],
        "t": w["title"], "y": w.get("publication_year"), "c": w.get("cited_by_count", 0),
        "v": src.get("display_name"), "vtipo": src.get("type"), "ty": w.get("type"),
        "doi": doi, "au": [a["author"]["display_name"] for a in autorias],
        "coau": [a["author"]["display_name"] for a in autorias if not es_tomas(a, autor_id)],
        "n": len(autorias),
        "temas": [t["display_name"] for t in (w.get("topics") or [])[:3]],
        "oa": w["id"].rsplit("/", 1)[-1], "arxiv_oa": arxiv,
        "fuentes": ["openalex"],
    }


def unir(oa, orc, corr, autor_id):
    """Une OpenAlex y ORCID por DOI o por título+año. Cada obra conserva sus fuentes."""
    excluir_tipos = set(corr.get("tipos_excluidos", []))
    excluidas = set(corr.get("obras_excluidas", []))
    obras, por_doi, por_tit = [], {}, {}

    def clave_titulo(t, y):
        return norm(t)[:120] + "|" + str(y or "")

    for w in oa:
        if w.get("is_paratext") or w.get("is_retracted") or w.get("type") in excluir_tipos:
            continue
        if not w.get("title"):
            continue
        o = ficha_openalex(w, autor_id)
        doi = o["doi"]
        k = clave_titulo(o["t"], o["y"])
        previa = (por_doi.get(doi) if doi else None) or por_tit.get(k)
        if previa:  # duplicado dentro de OpenAlex: se queda la versión con DOI de editorial y más citas
            previa["c"] = max(previa["c"], o["c"])
            if not previa["doi"] and o["doi"]:
                previa.update(id=o["id"], doi=o["doi"], v=o["v"], vtipo=o["vtipo"])
            previa["arxiv_oa"] = previa["arxiv_oa"] or o["arxiv_oa"]
            previa.setdefault("absorbe", []).extend([o["oa"], o["id"]])
            continue
        obras.append(o)
        if doi:
            por_doi[doi] = o
        por_tit[k] = o

    titulos_excl = re.compile(corr.get("titulos_excluidos") or r"(?!)", re.I)

    def mismo_titulo(t, y):
        """Misma obra con o sin subtítulo (p. ej. "X" y "X: a conceptual analysis"), año ±1."""
        a = norm(t)
        for o in obras:
            b = norm(o["t"])
            if o["y"] and y and abs(o["y"] - y) <= 1 and min(len(a), len(b)) >= 30 and (a.startswith(b) or b.startswith(a)):
                return o
        return None

    solo_orcid = 0
    for w in orc:
        if not w["t"] or titulos_excl.search(w["t"]):
            continue
        previa = (por_doi.get(w["doi"]) if w["doi"] else None) or por_tit.get(clave_titulo(w["t"], w["y"]))
        if not previa and w["y"]:  # el año a veces difiere en 1 entre fuentes
            previa = por_tit.get(clave_titulo(w["t"], w["y"] - 1)) or por_tit.get(clave_titulo(w["t"], w["y"] + 1))
        if not previa:
            previa = mismo_titulo(w["t"], w["y"])
        if previa:
            if "orcid" not in previa["fuentes"]:
                previa["fuentes"].append("orcid")
            previa.setdefault("absorbe", []).extend([w["doi"], f"orcid:{w['put']}"])
            continue
        if w["ty"] in excluir_tipos or w["ty"] in ("other", "data-set", "lecture-speech"):
            continue
        o = {"id": w["doi"] or f"orcid:{w['put']}", "t": w["t"], "y": w["y"], "c": None, "v": w["v"], "vtipo": None,
             "ty": w["ty"] or "other", "doi": w["doi"], "au": [], "coau": [], "n": None, "temas": [],
             "oa": None, "arxiv_oa": None, "fuentes": ["orcid"]}
        obras.append(o)
        if w["doi"]:
            por_doi[w["doi"]] = o
        por_tit[clave_titulo(w["t"], w["y"])] = o
        solo_orcid += 1

    obras = [o for o in obras if o["id"] not in excluidas]
    obras.sort(key=lambda o: (-(o["y"] or 0), -(o["c"] or 0)))
    return obras, solo_orcid


# ---------------------------------------------------------------- recuperación de citas
CAMPOS_OA = "id,doi,title,publication_year,cited_by_count,type,authorships,primary_location,locations,topics"


def titulo_coincide(t, y, w):
    """Mismo título que la obra de ORCID. Si es idéntico y largo, vale aunque el año difiera
    (ORCID a veces trae el año en que se importó la obra); si uno es prefijo del otro, año ±1."""
    a, b, yy = norm(t), norm(w.get("title")), w.get("publication_year")
    if not a or not b:
        return False
    if a == b:
        return len(a) >= 30 or not (y and yy) or abs(y - yy) <= 1
    return bool(y and yy and abs(y - yy) <= 1 and min(len(a), len(b)) >= 30 and (a.startswith(b) or b.startswith(a)))


def buscar_en_openalex(o):
    """Candidatos de OpenAlex para una obra de ORCID: por DOI y, si no tiene o no aparece, por título."""
    if o["doi"]:
        w = pedir(oa_url(f"https://api.openalex.org/works/doi:{urllib.parse.quote(o['doi'])}?select={CAMPOS_OA}"))
        if w:
            return [w], "doi"
    titulo = " ".join(re.sub(r"[^\w\s]", " ", o["t"]).split())[:200]
    r = pedir(oa_url("https://api.openalex.org/works?per_page=5&select=" + CAMPOS_OA +
                     "&filter=title.search:" + urllib.parse.quote(titulo)))
    return (r or {}).get("results", []), "titulo"


def recuperar_citas(obras, previas, autor_id, estado):
    """Busca en OpenAlex las obras que solo trajo ORCID (tarea 2.2).

    OpenAlex a veces fusiona registros y la versión que sobrevive queda con "Tomas Veloz" escrito
    pero sin vincular a su perfil: la obra existe, con sus citas, pero no sale en author.id.
    Solo se acepta una obra si el título (o el DOI) coincide Y Tomás figura entre los autores.
    - Si la obra encontrada ya está en la lista, la de ORCID era un duplicado: se unen.
    - Si no, se completa con citas, autores y temas de OpenAlex y se marca "recuperada".
    Si OpenAlex falla, se conservan las citas recuperadas la semana anterior.
    """
    solo = [o for o in obras if o["fuentes"] == ["orcid"]]
    en_lista = {o["oa"]: o for o in obras if o.get("oa")}
    prev = {o["id"]: o for o in previas}
    recuperadas, duplicadas, sin_autoria, pendientes = [], [], [], list(solo)
    try:
        for o in solo:
            candidatos, via = buscar_en_openalex(o)
            time.sleep(0.2)
            pendientes.remove(o)
            coinciden = [w for w in candidatos if via == "doi" or titulo_coincide(o["t"], o["y"], w)]
            w = next((w for w in coinciden if any(es_tomas(a, autor_id) for a in w.get("authorships", []))), None)
            if not w:
                if coinciden:  # la obra existe en OpenAlex, pero Tomás no figura entre sus autores
                    sin_autoria.append(o["id"])
                continue
            wid = w["id"].rsplit("/", 1)[-1]
            if wid in en_lista:
                destino = en_lista[wid]
                if "orcid" not in destino["fuentes"]:
                    destino["fuentes"].append("orcid")
                destino.setdefault("absorbe", []).append(o["id"])
                duplicadas.append(o)
                continue
            f = ficha_openalex(w, autor_id)
            for k in ("c", "au", "coau", "n", "temas", "oa", "arxiv_oa", "vtipo"):
                o[k] = f[k]
            o["v"] = o["v"] or f["v"]
            o["doi"] = o["doi"] or f["doi"]
            o["fuentes"].append("openalex")
            o["recuperada"] = via
            en_lista[wid] = o
            recuperadas.append(o)
        estado["recuperacion"] = {"estado": "ok", "fecha": HOY, "resultado": len(recuperadas),
                                  "citas": sum(o["c"] or 0 for o in recuperadas),
                                  "duplicadas": len(duplicadas), "sin_autoria": sin_autoria}
    except Exception as e:  # noqa: BLE001 - si falla, se conserva lo de la semana anterior
        log(f"  ! recuperación de citas: {e}")
        estado["recuperacion"] = {"estado": "error", "fecha": HOY, "resultado": str(e)[:160]}
        for o in pendientes:
            p = prev.get(o["id"])
            if p and p.get("recuperada"):
                for k in ("c", "n", "oa", "v", "vtipo", "doi", "recuperada"):
                    o[k] = p.get(k)
                o["au"], o["temas"], o["fuentes"] = list(p["au"]), list(p["temas"]), list(p["fuentes"])
                recuperadas.append(o)
    quitar = {id(o) for o in duplicadas}
    obras[:] = [o for o in obras if id(o) not in quitar]
    return recuperadas, duplicadas, sin_autoria


def asignar_lineas(obras, lineas):
    reglas = [(k, re.compile(src, re.I if "i" in fl else 0)) for k, src, fl in lineas["reglas"]]
    conf = lineas.get("confirmadas", {})
    ocultas = set(lineas.get("ocultas", []))
    for o in obras:
        if o["id"] in conf:
            o["linea"], o["linea_estado"] = conf[o["id"]], "confirmada"
        else:
            texto = o["t"]
            k = next((k for k, r in reglas if r.search(texto)), None)
            if not k:  # segunda pasada con los temas de OpenAlex
                k = next((k for k, r in reglas if r.search(" ".join(o["temas"]))), None)
            o["linea"], o["linea_estado"] = k, "sugerida"
        o["oculta"] = o["id"] in ocultas


# ---------------------------------------------------------------- verificación
def estado_falla(e, reintento=False):
    """Estado de una fuente que falló. Un 429 ("demasiadas consultas") no es una falla de la fuente:
    queda como "espera", y "reintento" dice si el flujo semanal la vuelve a consultar en unos minutos."""
    if isinstance(e, urllib.error.HTTPError) and e.code == 429:
        return {"estado": "espera", "fecha": HOY, "resultado": "HTTP 429: demasiadas consultas", "reintento": reintento}
    return {"estado": "error", "fecha": HOY, "resultado": str(e)[:160]}


def sellos_s2(obras, intentos=4):
    """Sellos de Semantic Scholar (y los ID de arXiv y DBLP que trae).

    La consulta por DOI va en lote y, si falla, lanza la excepción. La búsqueda por título es una
    consulta por obra y es la que más choca con el límite de Semantic Scholar sin clave (429): si una
    pide esperar, solo esa obra queda sin revisar. Devuelve (sellos, obras sin revisar), y quien llama
    les devuelve el sello de la semana anterior.
    """
    n, sin_revisar = 0, []
    campos = "title,venue,citationCount,externalIds"
    con_doi = [o for o in obras if o["doi"]]
    for i in range(0, len(con_doi), 100):
        lote = con_doi[i:i + 100]
        r = pedir("https://api.semanticscholar.org/graph/v1/paper/batch?fields=" + campos,
                  datos={"ids": ["DOI:" + o["doi"] for o in lote]}, intentos=intentos)
        for o, p in zip(lote, r or []):
            if p:
                o["s2"] = p
        time.sleep(1.2)
    for o in obras:
        if o["doi"]:
            continue
        try:
            r = pedir("https://api.semanticscholar.org/graph/v1/paper/search/match?fields=" + campos +
                      "&query=" + urllib.parse.quote(o["t"][:300]), intentos=max(2, intentos - 2))
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            sin_revisar.append(o)
            time.sleep(5)
            continue
        time.sleep(3)  # sin clave, Semantic Scholar comparte un cupo pequeño entre todos
        p = (r or {}).get("data", [None])[0] if r else None
        if p and norm(p.get("title"))[:60] == norm(o["t"])[:60]:
            o["s2"] = p
    for o in obras:
        p = o.pop("s2", None)
        if not p:
            continue
        n += 1
        o["vf"]["s2"] = {"venue": p.get("venue") or "", "cites": p.get("citationCount")}
        ex = p.get("externalIds") or {}
        if ex.get("ArXiv"):
            o["vf"].setdefault("arxiv", {"id": ex["ArXiv"]})
        if ex.get("DBLP"):
            o["vf"]["dblp"] = {"id": ex["DBLP"]}
    return n, sin_revisar


def estado_s2(estado, obras, sin_revisar):
    """Marca Semantic Scholar y DBLP como activas, contando las obras que quedaron sin revisar."""
    for k in ("s2", "dblp"):
        estado[k] = {"estado": "ok", "fecha": HOY, "resultado": sum(1 for o in obras if k in o["vf"])}
        if sin_revisar:
            estado[k]["sin_revisar"] = len(sin_revisar)


def solo_s2():
    """Reintento de Semantic Scholar (y DBLP, que viene con él) sobre los datos ya publicados.

    El flujo semanal lo corre 10 minutos después si Semantic Scholar pidió esperar (429).
    Reintenta con más paciencia; si vuelve a fallar, se conservan los sellos anteriores y el
    panel avisa que se intentará de nuevo en la próxima actualización semanal.
    """
    ruta_p, ruta_f = os.path.join(DATOS, "publicaciones.json"), os.path.join(DATOS, "fuentes.json")
    pub, fu = leer_json(ruta_p), leer_json(ruta_f)
    obras, estado = pub["obras"], fu["estado"]
    t0 = time.time()
    antes = {id(o): {k: o["vf"][k] for k in ("s2", "dblp") if k in o["vf"]} for o in obras}
    for o in obras:
        o["vf"].pop("s2", None)
        o["vf"].pop("dblp", None)
    try:
        _, sin_revisar = sellos_s2(obras, intentos=6)
        for o in sin_revisar:
            o["vf"].update(antes[id(o)])
        estado_s2(estado, obras, sin_revisar)
        log(f"Semantic Scholar: {estado['s2']['resultado']} sellos, {len(sin_revisar)} obras sin revisar")
    except Exception as e:  # noqa: BLE001
        log(f"  ! s2 (reintento): {e}")
        for o in obras:
            o.pop("s2", None)
            o["vf"].update(antes[id(o)])
        estado["s2"] = estado_falla(e)
        estado["dblp"] = estado_falla(e)
    escribir_json(ruta_p, pub)
    escribir_json(ruta_f, fu)
    ruta_i = os.path.join(DATOS, "informe.json")
    informe = leer_json(ruta_i)
    if informe:
        e = estado["s2"]
        informe["reintento_s2"] = {"fecha": HOY, "s": round(time.time() - t0), "estado": e["estado"],
                                   "sellos": e["resultado"] if e["estado"] == "ok" else None}
        escribir_json(ruta_i, informe)
    armar_paquete()


def a_buscar(pendientes, memoria):
    """Qué obras se buscan hoy en una fuente lenta: todas las que nunca se buscaron y, de las ya
    buscadas, las REVISAR_POR_SEMANA más antiguas cuya última búsqueda tiene al menos REVISAR_DIAS días."""
    hoy = dt.date.fromisoformat(HOY)
    nuevas = [o for o in pendientes if o["id"] not in memoria]
    vencidas = sorted((o for o in pendientes if o["id"] in memoria and
                       (hoy - dt.date.fromisoformat(memoria[o["id"]]["fecha"])).days >= REVISAR_DIAS),
                      key=lambda o: memoria[o["id"]]["fecha"])
    return nuevas + vencidas[:REVISAR_POR_SEMANA]


def verificar(obras, previas, rapido, estado, memoria):
    """Agrega los sellos: Crossref, DataCite, Semantic Scholar, zbMATH, arXiv, DBLP.

    memoria ({"arxiv"|"zbmath": {id de obra: {"fecha", "id"}}}) se actualiza con las búsquedas de hoy."""
    prev = {o["id"]: o.get("vf", {}) for o in previas}
    for o in obras:
        o["vf"] = {}

    def ok(fuente, n):
        estado[fuente] = {"estado": "ok", "fecha": HOY, "resultado": n}

    def falla(fuente, e, reintento=False):
        log(f"  ! {fuente}: {e}")
        estado[fuente] = estado_falla(e, reintento)
        for o in obras:  # se conservan los sellos de la semana anterior
            if fuente in prev.get(o["id"], {}):
                o["vf"][fuente] = prev[o["id"]][fuente]

    con_doi = [o for o in obras if o["doi"]]

    def resumen(*fuentes):  # resultado de la etapa para el informe
        return " · ".join(f"{estado[f]['resultado']} sellos de {NOMBRES[f]}" if estado[f]["estado"] == "ok"
                          else f"{NOMBRES[f]}: {estado[f]['estado']}" for f in fuentes)

    # Crossref y DataCite (por DOI)
    t0 = time.time()
    try:
        n_cr = n_dc = 0
        for o in con_doi:
            r = pedir("https://api.crossref.org/works/" + urllib.parse.quote(o["doi"]))
            if r:
                m = r["message"]
                o["vf"]["crossref"] = {"venue": (m.get("container-title") or [None])[0]}
                n_cr += 1
                continue
            r = pedir("https://api.datacite.org/dois/" + urllib.parse.quote(o["doi"]))
            if r:
                a = r["data"]["attributes"]
                o["vf"]["datacite"] = {"pub": a.get("publisher") if isinstance(a.get("publisher"), str)
                                       else (a.get("publisher") or {}).get("name")}
                n_dc += 1
            time.sleep(0.05)
        ok("crossref", n_cr)
        ok("datacite", n_dc)
    except Exception as e:  # noqa: BLE001 - una fuente caída no detiene el resto
        falla("crossref", e)
        falla("datacite", e)
    etapa("Sellos: Crossref y DataCite", t0, resumen("crossref", "datacite"))

    # Semantic Scholar (por DOI en lote; por título si no hay DOI). Trae también los ID de arXiv y DBLP.
    t0 = time.time()
    try:
        _, sin_revisar = sellos_s2(obras)
        for o in sin_revisar:  # conservan el sello de la semana anterior
            for k in ("s2", "dblp"):
                if k in prev.get(o["id"], {}):
                    o["vf"][k] = prev[o["id"]][k]
        estado_s2(estado, obras, sin_revisar)
    except Exception as e:  # noqa: BLE001
        for o in obras:  # respuestas a medio procesar: no deben quedar en los datos publicados
            o.pop("s2", None)
        falla("s2", e, reintento=True)  # si pidió esperar, el flujo semanal lo reintenta (--solo-s2)
        falla("dblp", e, reintento=True)
    etapa("Sellos: Semantic Scholar y DBLP", t0, resumen("s2", "dblp"))

    # zbMATH Open (por DOI), recordado en datos/busquedas.json porque cada consulta tarda varios segundos
    t0 = time.time()
    try:
        mem = memoria["zbmath"]
        hoy_buscar = a_buscar(con_doi, mem)
        ids_hoy = {o["id"] for o in hoy_buscar}
        for o in con_doi:  # las que no se buscan hoy usan lo encontrado la última vez
            m = mem.get(o["id"])
            if o["id"] not in ids_hoy and m and m["id"]:
                o["vf"]["zbmath"] = {"id": m["id"]}
        for o in hoy_buscar:
            r = pedir("https://api.zbmath.org/v1/document/_structured_search?page=0&results_per_page=1&DOI=" +
                      urllib.parse.quote(o["doi"]))
            res = (r or {}).get("result") or []
            hallado = (res[0].get("identifier") or str(res[0].get("id"))) if res else None
            mem[o["id"]] = {"fecha": HOY, "id": hallado}
            if hallado:
                o["vf"]["zbmath"] = {"id": hallado}
            time.sleep(0.2)
        MEMORIA_USO["zbmath"] = {"consultadas": len(hoy_buscar), "de_memoria": len(con_doi) - len(hoy_buscar)}
        log(f"  zbMATH: {len(hoy_buscar)} obras consultadas, {len(con_doi) - len(hoy_buscar)} con la consulta anterior")
        ok("zbmath", sum(1 for o in obras if "zbmath" in o["vf"]))
    except Exception as e:  # noqa: BLE001
        falla("zbmath", e)
    etapa("Sellos: zbMATH Open", t0, resumen("zbmath"))

    # arXiv: primero lo que ya informaron OpenAlex y Semantic Scholar; luego búsqueda por título,
    # que se recuerda en datos/busquedas.json para no repetirla cada semana
    t0 = time.time()
    try:
        for o in obras:
            if "arxiv" not in o["vf"] and o.get("arxiv_oa"):
                o["vf"]["arxiv"] = {"id": o["arxiv_oa"]}
        pendientes = [o for o in obras if "arxiv" not in o["vf"]]
        mem = memoria["arxiv"]
        hoy_buscar = [] if rapido else a_buscar(pendientes, mem)
        ids_hoy = {o["id"] for o in hoy_buscar}
        for o in pendientes:  # las que no se buscan hoy usan lo encontrado la última vez
            if o["id"] in ids_hoy:
                continue
            m = mem.get(o["id"])
            if m:
                if m["id"]:
                    o["vf"]["arxiv"] = {"id": m["id"]}
            elif "arxiv" in prev.get(o["id"], {}):  # modo rápido, obra aún sin memoria
                o["vf"]["arxiv"] = prev[o["id"]]["arxiv"]
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for o in hoy_buscar:
            titulo = re.sub(r"[^\w\s]", " ", o["t"])[:200]
            q = urllib.parse.quote(f'ti:"{titulo}"')
            xml = pedir(f"https://export.arxiv.org/api/query?search_query={q}&max_results=3", json_=False,
                        cabeceras={"Accept": "application/atom+xml"})
            time.sleep(3.1)  # límite pedido por arXiv
            hallado = None
            for e in ET.fromstring(xml).findall("a:entry", ns):
                t = e.findtext("a:title", "", ns)
                if norm(t) == norm(o["t"]):
                    hallado = e.findtext("a:id", "", ns).rsplit("/abs/", 1)[-1]
                    break
            mem[o["id"]] = {"fecha": HOY, "id": hallado}
            if hallado:
                o["vf"]["arxiv"] = {"id": hallado}
        MEMORIA_USO["arxiv"] = {"consultadas": len(hoy_buscar), "de_memoria": len(pendientes) - len(hoy_buscar)}
        log(f"  arXiv: {len(hoy_buscar)} obras buscadas por título, "
            f"{len(pendientes) - len(hoy_buscar)} con la búsqueda anterior")
        ok("arxiv", sum(1 for o in obras if "arxiv" in o["vf"]))
    except Exception as e:  # noqa: BLE001
        falla("arxiv", e)
    etapa("Sellos: arXiv", t0, resumen("arxiv"))

    for o in obras:
        o.pop("arxiv_oa", None)


# ---------------------------------------------------------------- obras sin DOI
CROSSREF = "https://api.crossref.org/"


def parecido(a, b):
    return difflib.SequenceMatcher(None, norm(sin_tildes(a)), norm(sin_tildes(b))).ratio()


def resumen_revista(j):
    """Lo que responde Crossref sobre una revista, en pocas palabras, para mostrarlo junto a «Comprobar»."""
    anios = [a for a, n in (j.get("breakdowns") or {}).get("dois-by-issued-year") or [] if n]
    return {"t": j.get("title"), "ed": j.get("publisher"), "issn": j.get("ISSN") or [],
            "dois": (j.get("counts") or {}).get("total-dois"), "desde": min(anios) if anios else None}


def revisar_una_sin_doi(o, w):
    """Busca en Crossref si la obra tiene DOI o si su revista o libro usa DOI. Ver revisar_sin_doi."""
    # 1. La obra misma: título casi igual (tolera ligaduras perdidas como "Identi cation"),
    #    año ±1 y Tomás entre los autores.
    titulo = " ".join(re.sub(r"[^\w\s]", " ", o["t"]).split())[:300]
    r = pedir(CROSSREF + "works?rows=5&select=DOI,title,container-title,issued,author&query.bibliographic=" +
              urllib.parse.quote(titulo))
    for it in ((r or {}).get("message") or {}).get("items", []):
        y = (((it.get("issued") or {}).get("date-parts") or [[None]])[0] or [None])[0]
        autores = {sin_tildes(a.get("family")) for a in it.get("author") or []}
        if (parecido(o["t"], (it.get("title") or [""])[0]) >= 0.93 and "veloz" in autores
                and (not o["y"] or not y or abs(o["y"] - y) <= 1)):
            return {"estado": "crossref_tiene", "doi": doi_limpio(it["DOI"]),
                    "en": (it.get("container-title") or [None])[0], "fecha": HOY,
                    "comprobar": "https://doi.org/" + it["DOI"],
                    "cr": {"t": (it.get("title") or [None])[0], "en": (it.get("container-title") or [None])[0], "y": y}}
    # 2. El libro (por ISBN) o la revista (por ISSN o, si ORCID no lo trae, por nombre exacto).
    if w.get("isbn"):
        url = CROSSREF + "works?rows=1&select=container-title,publisher&filter=isbn:" + urllib.parse.quote(w["isbn"])
        m = (pedir(url) or {}).get("message") or {}
        n, it = m.get("total-results", 0), (m.get("items") or [{}])[0]
        return {"estado": "fuente_con_doi" if n else "fuente_sin_doi", "tipo": "libro",
                "id": "ISBN " + w["isbn"], "fecha": HOY, "comprobar": url,
                "cr": {"t": (it.get("container-title") or [None])[0], "ed": it.get("publisher"), "dois": n} if n else None}
    if o["ty"] == "article" and o["v"] and not re.search(r"arxiv", o["v"], re.I):
        if w.get("issn"):
            issn = re.sub(r"[^0-9Xx]", "", w["issn"]).upper()
            issn = issn[:4] + "-" + issn[4:]
            url = CROSSREF + "journals/" + issn
            j = ((pedir(url) or {}).get("message")) or None
            ident = "ISSN " + issn
        else:
            nombre = re.sub(r"\s+[-–]\s+[A-Z]{2,10}$", "", o["v"]).strip()  # quita siglas finales: "… - MMSB"
            url = CROSSREF + "journals?rows=20&query=" + urllib.parse.quote(nombre)
            items = ((pedir(url) or {}).get("message") or {}).get("items", [])
            j = next((i for i in items if norm(sin_tildes(i.get("title"))) == norm(sin_tildes(nombre))), None)
            ident = None
        return {"estado": "fuente_con_doi" if j else "fuente_sin_doi", "tipo": "revista",
                "id": ident, "fecha": HOY, "comprobar": url, "cr": resumen_revista(j) if j else None}
    return {"estado": "sin_resultado", "fecha": HOY}


def revisar_sin_doi(obras, orc, previas):
    """Revisa en Crossref las obras que solo trae ORCID y no tienen DOI (ADR 0011).

    Crossref es donde las revistas y editoriales inscriben los DOI de lo que publican. Deja en
    o["sin_doi"] lo encontrado, con la fecha, la consulta exacta ("comprobar") y un resumen de la
    respuesta ("cr": título, editorial, ISSN, cuántos DOI) para que Mi panel la muestre y cualquiera
    pueda repetirla. No cambia ningún dato que se muestre en el sitio.
      crossref_tiene  Crossref tiene la obra con DOI: falta agregarlo en ORCID (sigue pendiente)
      fuente_sin_doi  la revista o el libro no está en Crossref: la obra no tiene DOI (no es pendiente)
      fuente_con_doi  la revista o el libro sí está en Crossref, pero esta obra no apareció (pendiente)
      sin_resultado   preprints y otros tipos: no se pudo decidir (pendiente)
    Si Crossref falla con una obra, se conserva lo revisado la semana anterior.
    """
    por_id = {f"orcid:{w['put']}": w for w in orc}
    prev = {o["id"]: o.get("sin_doi") for o in previas}
    n = 0
    for o in obras:
        if o["fuentes"] != ["orcid"] or o["doi"]:
            continue
        try:
            o["sin_doi"] = revisar_una_sin_doi(o, por_id.get(o["id"], {}))
            n += 1
        except Exception as e:  # noqa: BLE001
            log(f"  ! Crossref, obra sin DOI {o['id']}: {e}")
            if prev.get(o["id"]):
                o["sin_doi"] = prev[o["id"]]
        time.sleep(0.1)
    return n


# ---------------------------------------------------------------- perfil
def armar_perfil(autor, obras, corr, orcid_info):
    unir_ = corr.get("afiliaciones_unir", {})
    excl = set(corr.get("afiliaciones_excluir", []))
    nombres = corr.get("afiliaciones_nombres", {})
    afs = {}
    for a in autor.get("affiliations", []):
        iid = a["institution"]["id"].rsplit("/", 1)[-1]
        iid = unir_.get(iid, iid)
        if iid in excl:
            continue
        afs.setdefault(iid, set()).update(a.get("years", []))
    geo = openalex_instituciones(afs.keys()) if afs else {}
    afiliaciones = []
    for iid, anios in afs.items():
        g = geo.get(iid, {})
        afiliaciones.append({
            "id": iid, "n": nombres.get(iid, g.get("nombre", iid)), "ciudad": g.get("ciudad"), "pais": g.get("pais"),
            "ll": g.get("ll"), "ror": g.get("ror"), "anios": sorted(anios), "k": "aff"})
    afiliaciones.sort(key=lambda a: -max(a["anios"]))

    visibles = [o for o in obras if not o["oculta"]]
    por_anio = {}
    for o in visibles:
        if o["y"]:
            por_anio[o["y"]] = por_anio.get(o["y"], 0) + 1
    coaut = {}
    for o in visibles:
        for n in o["coau"]:
            coaut[n] = coaut.get(n, 0) + 1
    st = autor.get("summary_stats", {})
    return {
        "generado": HOY,
        # cites, h e i10 son las del perfil de OpenAlex, sin tocar. cites_recuperadas son las de obras que
        # OpenAlex tiene pero no vinculó al perfil (ver recuperar_citas); no se suman para no inventar cifras.
        "stats": {"works": len(visibles), "cites": autor.get("cited_by_count"),
                  "h": st.get("h_index"), "i10": st.get("i10_index"),
                  "works_openalex": autor.get("works_count"),
                  "cites_recuperadas": sum(o["c"] or 0 for o in visibles if o.get("recuperada"))},
        "por_anio": sorted(([y, n] for y, n in por_anio.items())),
        "coautores": sorted(coaut.items(), key=lambda x: -x[1])[:10],
        "afiliaciones": afiliaciones,
        "orcid": orcid_info,
    }


# ---------------------------------------------------------------- informe de la ejecución
def comparar(previas, obras, perfil_prev, perfil):
    """Qué cambió respecto de la ejecución anterior: cifras del perfil, obras, citas por obra y sellos.
    Va en el informe de la ejecución; el informe semanal, con los motivos, está en informe_semanal.py."""
    if not previas or not perfil_prev:
        return None
    sp, sn = perfil_prev.get("stats", {}), perfil.get("stats", {})
    cifras = {k: [sp.get(k), sn.get(k)] for k in ("works", "cites", "h", "i10", "cites_recuperadas")
              if sp.get(k) != sn.get(k)}
    antes, ahora = {o["id"]: o for o in previas}, {o["id"]: o for o in obras}

    def ficha(o):
        return {"t": o["t"], "y": o.get("y")}

    citas = sorted(({"t": o["t"], "antes": antes[i].get("c"), "ahora": o.get("c")} for i, o in ahora.items()
                    if i in antes and antes[i].get("c") != o.get("c")),
                   key=lambda x: -abs((x["ahora"] or 0) - (x["antes"] or 0)))
    sellos = {}
    for k in SELLOS:
        a, b = (sum(1 for o in xs if k in o.get("vf", {})) for xs in (previas, obras))
        if a != b:
            sellos[k] = [a, b]
    return {"desde": perfil_prev.get("generado"), "cifras": cifras,
            "obras_nuevas": [ficha(o) for i, o in ahora.items() if i not in antes],
            "obras_quitadas": [ficha(o) for i, o in antes.items() if i not in ahora],
            "citas": citas[:15], "obras_con_citas_nuevas": len(citas), "sellos": sellos}


def armar_informe(inicio, t0, modo, cambios):
    manual = {}
    for f in sorted(os.listdir(CONTENIDO)):
        d = leer_json(os.path.join(CONTENIDO, f), {}) if f.endswith(".json") else {}
        if isinstance(d, dict) and d.get("actualizado"):
            manual[f[:-5]] = d["actualizado"]
    return {
        "generado": HOY, "inicio": inicio, "duracion_s": round(time.time() - t0),
        "donde": "GitHub Actions" if os.environ.get("GITHUB_ACTIONS") else "local", "modo": modo,
        "etapas": ETAPAS,
        "consultas": [{"fuente": SERVIDORES.get(h, h), "n": n, "s": round(sg, 1)}
                      for h, (n, sg) in sorted(CONSULTAS.items(), key=lambda x: -x[1][1])],
        "memoria": MEMORIA_USO, "cambios": cambios, "manual": manual,
    }


def imprimir_informe(inf):
    """Resumen en la terminal: lo mismo que muestra Mi panel > Actualización."""
    log("")
    log(f"=== Informe · {inf['generado']} · {inf['donde']} · {inf['modo']} · {inf['duracion_s']} s ===")
    for e in inf["etapas"]:
        log(f"  {e['s']:6.1f} s  {e['n']}: {e['r']}")
    for f, m in inf["memoria"].items():
        log(f"  memoria {NOMBRES[f]}: {m['consultadas']} consultadas, {m['de_memoria']} de la memoria")
    c = inf["cambios"]
    if not c:
        log("  cambios: no hay ejecución anterior con qué comparar")
        return
    log(f"  cambios desde el {c['desde']}:")
    for k, (a, b) in c["cifras"].items():
        log(f"    {k}: {a} -> {b}")
    for o in c["obras_nuevas"]:
        log(f"    + obra nueva: {o['t']} ({o['y']})")
    for o in c["obras_quitadas"]:
        log(f"    - obra quitada: {o['t']} ({o['y']})")
    if c["obras_con_citas_nuevas"]:
        log(f"    {c['obras_con_citas_nuevas']} obras cambiaron sus citas")
    for k, (a, b) in c["sellos"].items():
        log(f"    sellos de {NOMBRES[k]}: {a} -> {b}")
    if not (c["cifras"] or c["obras_nuevas"] or c["obras_quitadas"] or c["obras_con_citas_nuevas"] or c["sellos"]):
        log("    sin cambios")


# ---------------------------------------------------------------- protección ante caídas bruscas
def revisar_cambios(previas, obras, perfil_prev, perfil, corr, lineas):
    """Compara lo recolectado con lo publicado y devuelve los cambios que superan un umbral (decisión 0009).

    Lista vacía: se puede publicar. Cada motivo es {"k": qué cambió, "antes": …, "ahora": …}.
    Las subidas normales no se retienen. Las obras que se quitan a mano en contenido/ (excluidas u
    ocultas) tampoco cuentan como caída: ya las decidió una persona.
    """
    if not previas or not perfil_prev:
        return []  # primera ejecución: no hay con qué comparar
    sp, sn = perfil_prev.get("stats", {}), perfil.get("stats", {})
    motivos = []

    def retener(k, antes, ahora):
        motivos.append({"k": k, "antes": antes, "ahora": ahora})

    for k in ("cites", "h", "i10"):
        antes, ahora = sp.get(k), sn.get(k)
        if not antes:
            continue
        baja = antes - (ahora or 0)
        if not ahora or (k != "cites" and baja > 0) or (
                k == "cites" and (baja > MAX_BAJA_CITAS or baja > antes * MAX_BAJA_CITAS_PCT / 100)):
            retener(k, antes, ahora)

    quitadas = set(corr.get("obras_excluidas", [])) | set(lineas.get("ocultas", []))
    tipos = set(corr.get("tipos_excluidos", []))
    titulos = re.compile(corr.get("titulos_excluidos") or r"(?!)", re.I)
    antes = sum(1 for o in previas if not o.get("oculta") and o["id"] not in quitadas and o.get("ty") not in tipos
                and not (o["fuentes"] == ["orcid"] and titulos.search(o["t"])))
    ahora = sum(1 for o in obras if not o.get("oculta"))
    if antes - ahora >= MIN_BAJA_OBRAS or (antes and not ahora):
        retener("works", antes, ahora)

    # Una obra que solo cambió de identificador (p. ej. ahora tiene DOI) conserva su título: no es nueva.
    ids, tits = {o["id"] for o in previas}, {norm(o["t"]) for o in previas}
    nuevas = sum(1 for o in obras if o["id"] not in ids and norm(o["t"]) not in tits)
    if nuevas > MAX_OBRAS_NUEVAS:
        retener("nuevas", 0, nuevas)
    return motivos


def texto_aviso(motivos, semana):
    """Detalle de una actualización retenida, en Markdown: es el texto del issue que abre el flujo semanal."""
    nombres = {"cites": "Citas (OpenAlex)", "h": "Índice h", "i10": "Índice i10", "works": "Obras visibles",
               "nuevas": "Obras nuevas en la semana"}
    ls = [f"La actualización del {HOY} trajo cambios bruscos y **no se publicó**. "
          f"El sitio sigue mostrando los datos del {semana['desde']}.", "",
          "| Por qué se retuvo | Publicado | Recolectado |", "|---|---|---|"]
    ls += [f"| {nombres[m['k']]} | {m['antes']} | {'vacío' if m['ahora'] is None else m['ahora']} |" for m in motivos]
    ls += ["", "**Qué hacer**", "",
           "- Si el cambio es **real**: Actions → «Actualizar datos» → Run workflow, con «Publicar aunque haya "
           "cambios bruscos» marcado.",
           "- Si es un **error de la fuente**: no hay que hacer nada. El próximo lunes se vuelve a consultar y, "
           "si se corrigió, se publica sola y este aviso se cierra.",
           "- Si aparecen obras que **no son suyas**: agregarlas a `obras_excluidas` en "
           "`contenido/correcciones.json`.", "", "## Qué cambiaría en el sitio", ""]
    return "\n".join(ls) + "\n" + semanal.a_markdown(semana, encabezado=False)


def retener_publicacion(motivos):
    """Deja los datos publicados como están y solo anota en fuentes.json que hay una actualización en revisión.
    La anotación desaparece sola con la siguiente publicación, que vuelve a escribir el archivo."""
    ruta = os.path.join(DATOS, "fuentes.json")
    fu = leer_json(ruta)
    fu["retenido"] = {"fecha": HOY, "motivos": motivos}
    repo = os.environ.get("GITHUB_REPOSITORY")
    if repo:
        fu["retenido"]["aviso"] = f"https://github.com/{repo}/issues?q=is%3Aopen+label%3Adatos-retenidos"
    escribir_json(ruta, fu)
    armar_paquete()


# ---------------------------------------------------------------- paquete para la página
def escribir_textos(perfil, obras, estado, todos=False):
    """Textos con IA (textos_ia.py): reescribe los que cambiaron de datos y devuelve cuáles, para el informe semanal.
    Si algo falla se mantienen los publicados: nunca detiene la actualización."""
    log("Textos con IA…")
    t0, ruta, cambian = time.time(), os.path.join(DATOS, "textos.json"), []
    config = leer_json(os.path.join(CONTENIDO, "ia.json"), {})
    previos = leer_json(ruta)
    if not GEMINI_KEY:
        resumen = "sin clave de Gemini: se mantienen los publicados"
    else:
        try:
            nuevos, cambian, resumen = textos_ia.actualizar(
                HOY, perfil, obras, leer_json(os.path.join(CONTENIDO, "perfiles.json")),
                leer_json(os.path.join(CONTENIDO, "perfil.json")), config, previos, GEMINI_KEY, log, todos)
            if nuevos["textos"] != (previos or {}).get("textos"):
                escribir_json(ruta, nuevos)
            estado["gemini"] = {"estado": "ok", "fecha": HOY, "resultado": len(nuevos["textos"])}
        except Exception as e:  # noqa: BLE001
            resumen = f"se mantienen los publicados ({type(e).__name__}: {e})"
            estado["gemini"] = {"estado": "error", "fecha": HOY, "resultado": "sin respuesta"}
        if textos_ia.consultas[0]:
            CONSULTAS["generativelanguage.googleapis.com"] = textos_ia.consultas
    etapa("Textos con IA", t0, resumen)
    log(f"  {resumen}")
    return cambian


def buscar_actividades(estado):
    """Búsqueda web de actividades (actividades_web.py). Devuelve las nuevas, para el informe semanal.
    Si algo falla se mantienen las publicadas: nunca detiene la actualización."""
    log("Búsqueda web de charlas, talleres y estadías…")
    t0, nuevas = time.time(), []
    ruta, ruta_mem = os.path.join(DATOS, "actividades.json"), os.path.join(DATOS, "busqueda_web.json")
    if not (TAVILY_KEY and GEMINI_KEY):
        resumen = "sin clave de Tavily o de Gemini: se mantienen las publicadas"
    else:
        try:
            modelos = leer_json(os.path.join(CONTENIDO, "ia.json"), {}).get("modelos", {})
            previo, mem = leer_json(ruta), (leer_json(ruta_mem) or {}).get("paginas", {})
            hallazgos, mem, nuevas, resumen = actividades_web.actualizar(
                HOY, leer_json(os.path.join(CONTENIDO, "busqueda_web.json")), previo, mem,
                leer_json(os.path.join(CONTENIDO, "lineas.json"), {"reglas": []})["reglas"],
                (modelos.get("web_extraer") or [], modelos.get("web_confirmar") or []), (TAVILY_KEY, GEMINI_KEY), UA, log,
                perfiles=leer_json(os.path.join(CONTENIDO, "perfiles.json"), {}).get("perfiles"))
            if hallazgos != (previo or {}).get("actividades"):
                escribir_json(ruta, {"generado": HOY, "actividades": hallazgos})
            antiguo = (dt.date.today() - dt.timedelta(days=365)).isoformat()  # se olvida lo revisado hace más de un año
            escribir_json(ruta_mem, {
                "_nota": "Páginas que ya revisó la búsqueda web: huella de la dirección -> fecha y resultado. Solo la huella, "
                         "porque muchas hablan de otras personas. La usa scripts/actividades_web.py; la página no la lee.",
                "generado": HOY, "paginas": {k: v for k, v in sorted(mem.items()) if v["fecha"] >= antiguo}})
            estado["tavily"] = {"estado": "ok", "fecha": HOY, "resultado": len(hallazgos)}
        except Exception as e:  # noqa: BLE001
            resumen = f"se mantienen las publicadas ({type(e).__name__}: {e})"
            estado["tavily"] = {"estado": "error", "fecha": HOY, "resultado": "sin respuesta"}
        for k, v in actividades_web.consultas.items():
            CONSULTAS[k] = v
        if textos_ia.consultas[0]:
            CONSULTAS["generativelanguage.googleapis.com"] = textos_ia.consultas
    etapa("Búsqueda web de actividades", t0, resumen)
    log(f"  {resumen}")
    return [{"t": a["title"], "y": a["y"], "ini": a["ini"], "kind": a["kind"], "fuente": a["fuente"], "url": a["url"]} for a in nuevas]


def ubicar_actividades():
    """Ciudad y coordenadas de las actividades de la web, para el mapa (ubicaciones.py). Solo busca las que faltan."""
    t0, ruta = time.time(), os.path.join(DATOS, "actividades.json")
    acts = leer_json(ruta)
    if not acts:
        return
    antes = json.dumps(acts)
    resumen = ubicaciones.ubicar(acts["actividades"], pedir, oa_url, log)
    if json.dumps(acts) != antes:
        escribir_json(ruta, acts)
    etapa("Ubicación de las actividades en el mapa", t0, resumen)
    log(f"  {resumen}")


def buscar_antecedentes(obras):
    """Proyectos y fondos, revisión por pares, volumen y páginas (antecedentes.py)."""
    t0, ruta = time.time(), os.path.join(DATOS, "antecedentes.json")
    lineas = leer_json(os.path.join(CONTENIDO, "lineas.json"), {"reglas": []})

    def linea(texto):  # la misma regla que las publicaciones
        o = {"id": None, "t": texto, "temas": []}
        asignar_lineas([o], {"reglas": lineas["reglas"]})
        return "research." + o["linea"] if o["linea"] else None
    datos, resumen = antecedentes.recolectar(HOY, obras, leer_json(ruta), pedir, oa_url, OPENALEX_AUTHOR, ORCID, linea, log)
    escribir_json(ruta, datos)
    etapa("Proyectos, revisión por pares y datos de cada publicación", t0, resumen)
    log(f"  {resumen}")


def solo_web():
    """--solo-web: busca actividades en la web sin consultar las demás fuentes."""
    ruta = os.path.join(DATOS, "fuentes.json")
    fuentes = leer_json(ruta)
    buscar_actividades(fuentes["estado"])
    ubicar_actividades()
    escribir_json(ruta, fuentes)
    armar_paquete()


def solo_textos(todos=False):
    """--solo-textos: reescribe los textos con los datos ya publicados, sin consultar las demás fuentes."""
    ruta = os.path.join(DATOS, "fuentes.json")
    fuentes = leer_json(ruta)
    escribir_textos(leer_json(os.path.join(DATOS, "perfil.json")),
                    leer_json(os.path.join(DATOS, "publicaciones.json"))["obras"], fuentes["estado"], todos)
    escribir_json(ruta, fuentes)
    armar_paquete()


def armar_paquete():
    contenido = {}
    for f in sorted(os.listdir(CONTENIDO)):
        if f.endswith(".json"):
            contenido[f[:-5]] = leer_json(os.path.join(CONTENIDO, f))
    datos = {k: leer_json(os.path.join(DATOS, k + ".json")) for k in ("publicaciones", "perfil", "fuentes")}
    if not all(datos.values()):
        sys.exit("Faltan archivos en datos/. Ejecuta primero sin --sin-red.")
    informe = leer_json(os.path.join(DATOS, "informe.json"))
    if informe:
        datos["informe"] = informe
    textos = leer_json(os.path.join(DATOS, "textos.json"))
    if textos:  # la página solo necesita el texto y su fecha; el respaldo de cada frase queda en datos/textos.json
        datos["textos"] = {k: {"t": v["t"], "fecha": v["fecha"], "a_mano": bool(v.get("a_mano"))} for k, v in textos["textos"].items()}
    acts = leer_json(os.path.join(DATOS, "actividades.json"))
    if acts:  # sin las ocultadas a mano y marcando las que ya están cargadas a mano; el respaldo queda en datos/
        vis = actividades_web.visibles(acts["actividades"], contenido.get("busqueda_web"))
        rep = actividades_web.repetidas(vis, (contenido.get("eventos") or {}).get("eventos", []))
        datos["actividades"] = [{**{k: v for k, v in a.items() if k != "respaldo"}, "a_mano": a["id"] in rep} for a in vis]
    ant = leer_json(os.path.join(DATOS, "antecedentes.json"))
    if ant:  # igual que las actividades: se marca lo que ya está cargado a mano
        rep = antecedentes.repetidos(ant["proyectos"], (contenido.get("proyectos") or {}).get("proyectos", []))
        datos["antecedentes"] = {**ant, "proyectos": [{**p, "a_mano": i in rep} for i, p in enumerate(ant["proyectos"])]}
    paquete = {"contenido": contenido, "datos": datos}
    ruta_cv = os.path.join(DATOS, "cv.json")
    previo = leer_json(ruta_cv)
    hecho = cv.generar(paquete, DATOS, previo, log)
    if hecho:
        if hecho != previo:
            escribir_json(ruta_cv, hecho)
        datos["cv"] = {"fecha": hecho["fecha"]}
    with open(os.path.join(DATOS, "sitio.js"), "w", encoding="utf-8") as f:
        f.write("// Generado por scripts/actualizar.py. No editar a mano.\n")
        f.write("window.SITIO = ")
        json.dump(paquete, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    historial = leer_json(os.path.join(DATOS, "cambios.json"))
    if historial:  # aparte de sitio.js: solo lo carga Mi panel
        with open(os.path.join(DATOS, "cambios.js"), "w", encoding="utf-8") as f:
            f.write("// Generado por scripts/actualizar.py. No editar a mano.\nwindow.CAMBIOS = ")
            json.dump(historial, f, ensure_ascii=False, separators=(",", ":"))
            f.write(";\n")
    log("datos/sitio.js listo")


# ---------------------------------------------------------------- principal
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rapido", action="store_true", help="omite la búsqueda de arXiv por título")
    ap.add_argument("--sin-red", action="store_true", help="solo vuelve a armar datos/sitio.js")
    ap.add_argument("--solo-s2", action="store_true", help="solo reintenta Semantic Scholar sobre los datos publicados")
    ap.add_argument("--solo-textos", action="store_true", help="solo reescribe los textos con IA que lo necesiten")
    ap.add_argument("--reescribir-textos", action="store_true", help="reescribe todos los textos con IA, aunque sus datos no cambiaran")
    ap.add_argument("--solo-web", action="store_true", help="solo busca charlas, talleres y estadías en la web")
    ap.add_argument("--solo-mapa", action="store_true", help="solo ubica en el mapa las actividades de la web que falten")
    ap.add_argument("--solo-antecedentes", action="store_true", help="solo busca proyectos, revisión por pares, volumen y páginas")
    ap.add_argument("--aceptar-cambios", action="store_true", help="publica aunque haya cambios bruscos")
    ap.add_argument("--aviso", metavar="RUTA", help="archivo donde dejar el detalle si la actualización se retiene")
    ap.add_argument("--informe", metavar="RUTA", help="archivo donde dejar el informe semanal de cambios (Markdown)")
    a = ap.parse_args()
    os.makedirs(DATOS, exist_ok=True)
    if a.sin_red:
        armar_paquete()
        return
    if a.solo_s2:
        solo_s2()
        return
    if a.solo_textos:
        solo_textos(a.reescribir_textos)
        return
    if a.solo_web:
        solo_web()
        return
    if a.solo_antecedentes:
        buscar_antecedentes(leer_json(os.path.join(DATOS, "publicaciones.json"))["obras"])
        armar_paquete()
        return
    if a.solo_mapa:
        ubicar_actividades()
        armar_paquete()
        return

    t_inicio = time.time()
    inicio = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    corr = leer_json(os.path.join(CONTENIDO, "correcciones.json"), {})
    lineas = leer_json(os.path.join(CONTENIDO, "lineas.json"), {"reglas": []})
    previas = (leer_json(os.path.join(DATOS, "publicaciones.json"), {}) or {}).get("obras", [])
    estado = (leer_json(os.path.join(DATOS, "fuentes.json"), {}) or {}).get("estado", {})

    log("ORCID…")
    t0 = time.time()
    orc = orcid_obras()
    orcid_info = orcid_secciones()
    estado["orcid"] = {"estado": "ok", "fecha": HOY, "resultado": len(orc)}
    etapa("ORCID: obras, formación y cargos", t0, f"{len(orc)} obras")
    log(f"  {len(orc)} obras; secciones: " +
        ", ".join(f"{k}={v}" for k, v in orcid_info.items() if not k.endswith("_detalle")))

    log("OpenAlex…")
    t0 = time.time()
    autor = openalex_autor()
    oa = openalex_obras()
    etapa("OpenAlex: perfil y obras", t0, f"{len(oa)} obras, {autor.get('cited_by_count')} citas")
    estado["openalex"] = {"estado": "ok", "fecha": HOY, "resultado": len(oa),
                          "cites": autor.get("cited_by_count"), "h": autor["summary_stats"].get("h_index")}
    log(f"  {len(oa)} obras, {autor.get('cited_by_count')} citas")

    t0 = time.time()
    obras, solo_orcid = unir(oa, orc, corr, OPENALEX_AUTHOR)
    log(f"Unificadas: {len(obras)} ({solo_orcid} solo en ORCID)")
    etapa("Unión de ORCID y OpenAlex", t0, f"{len(obras)} obras ({solo_orcid} solo en ORCID)")

    log("Recuperación de citas de obras que solo están en ORCID…")
    t0 = time.time()
    rec, dup, sin_aut = recuperar_citas(obras, previas, OPENALEX_AUTHOR, estado)
    etapa("Recuperación de citas (obras solo en ORCID)", t0,
          f"{len(rec)} recuperadas ({sum(o['c'] or 0 for o in rec)} citas), {len(dup)} duplicadas unidas")
    log(f"  {len(rec)} recuperadas ({sum(o['c'] or 0 for o in rec)} citas), {len(dup)} duplicadas unidas")
    for i in sin_aut:
        log(f"  ? {i}: está en OpenAlex pero Tomás no figura como autor. Revisar y, si no es suya, "
            "agregarla a obras_excluidas en contenido/correcciones.json")
    asignar_lineas(obras, lineas)

    log("Verificación (Crossref, DataCite, Semantic Scholar, zbMATH, arXiv)…")
    previa = leer_json(MEMORIA, {}) or {}
    memoria = {f: previa.get(f, {}) for f in MEMORIA_FUENTES}
    verificar(obras, previas, a.rapido, estado, memoria)

    log("Obras solo en ORCID sin DOI: revisión en Crossref…")
    t0 = time.time()
    n_sd = revisar_sin_doi(obras, orc, previas)
    log(f"  {n_sd} revisadas")
    etapa("Obras sin DOI: revisión en Crossref", t0, f"{n_sd} revisadas")

    t0 = time.time()
    perfil = armar_perfil(autor, obras, corr, orcid_info)
    etapa("Perfil: cifras, coautores y afiliaciones", t0, f"{len(perfil['afiliaciones'])} afiliaciones")
    perfil_prev = leer_json(os.path.join(DATOS, "perfil.json"))
    for o in obras:
        o.pop("coau", None)

    cambios = comparar(previas, obras, perfil_prev, perfil)

    log("Informe semanal: qué cambió y por qué…")
    t0 = time.time()
    ruta_cit = os.path.join(DATOS, "citantes.json")
    citantes_prev, citantes = leer_json(ruta_cit), None
    try:
        citantes = openalex_citantes(obras)
    except Exception as e:  # noqa: BLE001 - el informe sale igual, sin el detalle de quién cita
        log(f"  ! quién cita cada obra: {e}")
    semana = semanal.construir(HOY, previas, obras, perfil_prev, perfil, corr, lineas, OPENALEX_AUTHOR,
                               openalex_buscar, citantes_prev, citantes)
    for o in obras:
        o.pop("absorbe", None)
    etapa("Informe semanal: quién cita cada obra y motivos de los cambios", t0,
          f"{len(citantes['citantes'])} obras que citan" if citantes else "sin detalle de citas")

    motivos = revisar_cambios(previas, obras, perfil_prev, perfil, corr, lineas)
    if motivos:
        log("")
        log("Cambios bruscos respecto de lo publicado: " +
            ", ".join(f"{m['k']} {m['antes']} -> {m['ahora']}" for m in motivos))
        if a.aceptar_cambios:
            log("  se publican igual (--aceptar-cambios)")
        else:
            imprimir_informe(armar_informe(inicio, t_inicio, "rapido" if a.rapido else "completo", cambios))
            if a.aviso:
                with open(a.aviso, "w", encoding="utf-8") as f:
                    f.write(texto_aviso(motivos, semana))
            retener_publicacion(motivos)
            log(f"RETENIDO: no se publicó nada; se mantienen los datos del {cambios['desde']}. "
                "Si el cambio es real, repetir con --aceptar-cambios.")
            sys.exit(SALIDA_RETENIDO)

    textos_nuevos = escribir_textos(perfil, obras, estado, a.reescribir_textos)
    actividades_nuevas = buscar_actividades(estado)
    ubicar_actividades()
    buscar_antecedentes(obras)
    if semana:
        semana["textos"] = textos_nuevos
        semana["actividades"] = actividades_nuevas
    escribir_json(os.path.join(DATOS, "publicaciones.json"), {"generado": HOY, "obras": obras})
    escribir_json(os.path.join(DATOS, "perfil.json"), perfil)
    escribir_json(os.path.join(DATOS, "fuentes.json"), {"generado": HOY, "estado": estado})
    ids = {o["id"] for o in obras}  # se olvidan las obras que ya no están en la lista
    escribir_json(MEMORIA, {
        "_nota": "Última búsqueda de cada obra en las fuentes lentas (id: el encontrado, o null). "
                 "La usa scripts/actualizar.py para no repetirlas cada semana; la página no la lee.",
        "generado": HOY,
        **{f: {k: v for k, v in sorted(memoria[f].items()) if k in ids} for f in MEMORIA_FUENTES}})
    cobertura = {k: sum(1 for o in obras if k in o["vf"]) for k in SELLOS}
    log("Sellos: " + ", ".join(f"{k} {v}" for k, v in cobertura.items()))
    informe = armar_informe(inicio, t_inicio, "rapido" if a.rapido else "completo", cambios)
    escribir_json(os.path.join(DATOS, "informe.json"), informe)
    if citantes:
        escribir_json(ruta_cit, {"_nota": "Qué obras citan a cada una según OpenAlex (id de la obra -> ids que la "
                                          "citan; id que cita -> título y año). La usa el informe semanal para "
                                          "explicar los cambios de citas; la página no la lee.",
                                 "generado": HOY, **citantes})
    if semana:
        ruta_cam = os.path.join(DATOS, "cambios.json")
        escribir_json(ruta_cam, semanal.agregar(leer_json(ruta_cam), semana))
        if a.informe:
            with open(a.informe, "w", encoding="utf-8") as f:
                f.write(semanal.a_markdown(semana))
    armar_paquete()
    imprimir_informe(informe)


if __name__ == "__main__":
    main()
