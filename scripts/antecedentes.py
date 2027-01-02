"""Antecedentes académicos que se obtienen solos de las fuentes públicas (decisión 0017): proyectos y fondos,
revisión por pares y volumen y páginas de cada publicación. Los usan la página de proyectos y el CV en PDF.

Cada parte es independiente: si una fuente falla, se conserva lo publicado de esa parte.
"""
import re
import unicodedata
import urllib.parse

OA = "https://api.openalex.org/"
MIN_OBRAS = 2       # un fondo que no dirige se muestra si lo reconocen al menos estas publicaciones suyas
LOTE = 40           # DOI por consulta a Crossref
CHILE = re.compile(r"fondecyt|conicyt|fondo nacional de desarrollo cient|comision nacional de investigacion cient|agencia nacional de investigacion y desarrollo")
PROGRAMAS = {"iniciacion": "Iniciación", "postdoctorado": "Postdoctorado", "regular": "Regular"}


def plano(s):
    return unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower().strip()


def corto(url):
    return str(url or "").rsplit("/", 1)[-1]


def titulo(s):
    """Los títulos que vienen enteros en mayúsculas pasan a mayúscula inicial."""
    s = " ".join(str(s or "").split())
    return s.capitalize() if s.isupper() else s


def familia(financista):
    """ANID, CONICYT y Fondecyt son el mismo organismo con distintos nombres."""
    n = plano(financista)
    return "anid" if CHILE.search(n) else n


def codigo(s):
    """«Iniciacion 11241020», «ID# 61733» -> el número. Sin un número de 5 cifras o más no se puede identificar."""
    n = re.findall(r"\d{5,}", str(s or ""))
    return n[0] if len(n) == 1 else None


def programa(s):
    """«FONDECYT - INICIACION» -> «Fondecyt Iniciación». Los de otros países quedan como vienen."""
    p = [x.strip() for x in str(s or "").split(" - ")]
    if plano(p[0]) != "fondecyt":
        return " ".join(p) or None
    return " ".join(["Fondecyt", *(PROGRAMAS.get(plano(x), x.capitalize()) for x in p[1:])])


def proyectos(pedir, oa_url, autor, obras, crossref, linea):
    """Los que dirige (OpenAlex lo identifica como responsable) y los que reconocen sus publicaciones."""
    def awards(filtro):
        r = pedir(oa_url(f"{OA}awards?per_page=100&filter=" + urllib.parse.quote(filtro, safe=":|,")))
        return (r or {}).get("results", [])

    def ficha(a, rol, n=0):
        t = titulo(a.get("display_name"))
        return {"t": t, "o": a["funder"]["display_name"], "prog": programa(a.get("funder_scheme")), "cod": [str(a["funder_award_id"])],
                "ini": a.get("start_year"), "fin": a.get("end_year"), "rol": rol, "n": n, "s": linea(t)}

    lista = []
    for a in awards("investigators.author.id:" + autor):
        if not a.get("display_name"):
            continue
        dirige = corto(((a.get("lead_investigator") or {}).get("author") or {}).get("id")) == autor
        f = ficha(a, "responsable" if dirige else "investigador")
        igual = next((x for x in lista if plano(x["t"]) == plano(f["t"]) and x["o"] == f["o"] and x["rol"] == f["rol"]), None)
        if not igual:
            lista.append(f)
            continue
        igual["cod"] += f["cod"]  # el mismo proyecto, adjudicado más de una vez
        igual["ini"] = min(filter(None, (igual["ini"], f["ini"])), default=None)
        igual["fin"] = max(filter(None, (igual["fin"], f["fin"])), default=None)
        igual["prog"] = igual["prog"] or f["prog"]

    suyas = {o["doi"].lower(): o["id"] for o in obras if o.get("doi")} | {o["oa"]: o["id"] for o in obras if o.get("oa")}
    usos = {}  # (familia, código) -> obras que lo reconocen
    r = pedir(oa_url(f"{OA}works?per_page=200&select=id,doi,awards&filter=author.id:{autor}"))
    for w in (r or {}).get("results", []):
        o = suyas.get(corto(w["id"])) or suyas.get(str(w.get("doi") or "").lower().replace("https://doi.org/", ""))
        for a in w.get("awards") or []:
            if o and codigo(a.get("funder_award_id")):
                usos.setdefault((familia(a.get("funder_display_name")), codigo(a["funder_award_id"])), set()).add(o)
    for doi, x in crossref.items():
        for f in x.get("funder") or []:
            for c in f.get("award") or []:
                if doi in suyas and codigo(c):
                    usos.setdefault((familia(f.get("name")), codigo(c)), set()).add(suyas[doi])
    propios = {c for p in lista for c in p["cod"]}
    faltan = {k: v for k, v in usos.items() if k[1] not in propios and len(v) >= MIN_OBRAS}
    if faltan:
        for a in awards("funder_award_id:" + "|".join(sorted({c for _, c in faltan}))):
            k = (familia(a["funder"]["display_name"]), str(a["funder_award_id"]))
            if k in faltan and a.get("display_name"):  # el código se repite entre financistas: tiene que ser el mismo
                lista.append(ficha(a, "financia", len(faltan.pop(k))))
    return sorted(lista, key=lambda p: (-(p["fin"] or p["ini"] or 0), -(p["ini"] or 0), p["t"]))


def revisiones(pedir, oa_url, orcid):
    """Revistas para las que revisó artículos, según ORCID (lo informan las editoriales)."""
    d = pedir(f"https://pub.orcid.org/v3.0/{orcid}/peer-reviews") or {}
    por_issn = {}
    for g in d.get("group", []):
        for pg in g.get("peer-review-group", []):
            for s in pg.get("peer-review-summary", []):
                m = re.fullmatch(r"issn:(\d{4}-\d{3}[\dXx])", s.get("review-group-id") or "")
                if m:
                    anio = ((s.get("completion-date") or {}).get("year") or {}).get("value")
                    por_issn.setdefault(m[1].upper(), []).append(int(anio) if anio else None)
    if not por_issn:
        return []
    r = pedir(oa_url(f"{OA}sources?per_page=100&select=display_name,issn&filter=issn:" + "|".join(sorted(por_issn))))
    nombres = {i: s["display_name"] for s in (r or {}).get("results", []) for i in s.get("issn") or []}
    juntas = {}  # una revista puede tener dos ISSN (impresa y digital)
    for i, anios in por_issn.items():
        if nombres.get(i):
            juntas.setdefault(nombres[i], []).extend(anios)
    filas = [{"revista": n, "n": len(a), "desde": min(filter(None, a), default=None), "hasta": max(filter(None, a), default=None)} for n, a in juntas.items()]
    return sorted(filas, key=lambda x: (-(x["hasta"] or 0), x["revista"]))


def consultar_crossref(pedir, obras):
    """{doi: volumen, número, páginas y fondos} de las obras inscritas en Crossref."""
    dois, out = sorted({o["doi"].lower() for o in obras if o.get("doi")}), {}
    for i in range(0, len(dois), LOTE):
        filtro = ",".join("doi:" + urllib.parse.quote(d, safe="/") for d in dois[i:i + LOTE])
        r = pedir(f"https://api.crossref.org/works?rows={LOTE}&select=DOI,volume,issue,page,article-number,funder&filter={filtro}")
        for x in (r or {}).get("message", {}).get("items", []):
            out[x["DOI"].lower()] = x
    return out


def biblio(obras, crossref):
    """{id de la obra: {"vol", "num", "pag"}}, solo lo que Crossref tiene."""
    out = {}
    for o in obras:
        x = crossref.get((o.get("doi") or "").lower()) or {}
        b = {"vol": x.get("volume"), "num": x.get("issue"), "pag": (x.get("page") or x.get("article-number") or "").replace("-", "–")}
        b = {k: v for k, v in b.items() if v}
        if b:
            out[o["id"]] = b
    return out


def recolectar(hoy, obras, previo, pedir, oa_url, autor, orcid, linea, log):
    """(antecedentes, resumen para el informe)."""
    out, fallas = {**(previo or {})}, []
    vis = [o for o in obras if not o.get("oculta") and any("veloz" in plano(a) for a in o.get("au") or [])]

    def parte(clave, hacer):
        try:
            out[clave] = hacer()
        except Exception as e:  # noqa: BLE001 - una fuente caída no detiene el resto
            fallas.append(clave)
            log(f"  ! antecedentes, {clave}: {type(e).__name__}: {str(e)[:200]}")
            out.setdefault(clave, {} if clave == "biblio" else [])

    try:
        cr = consultar_crossref(pedir, vis)
    except Exception as e:  # noqa: BLE001
        cr = None
        fallas.append("Crossref")
        log(f"  ! antecedentes, Crossref: {type(e).__name__}: {str(e)[:200]}")
        out.setdefault("biblio", {})
        out.setdefault("proyectos", [])
    if cr is not None:
        parte("biblio", lambda: biblio(vis, cr))
        parte("proyectos", lambda: proyectos(pedir, oa_url, autor, vis, cr, linea))
    parte("revisiones", lambda: revisiones(pedir, oa_url, orcid))
    if not fallas or not out.get("generado"):
        out["generado"] = hoy
    return out, (f"{len(out['proyectos'])} proyectos, {len(out['revisiones'])} revistas revisadas, {len(out['biblio'])} obras con volumen o páginas"
                 + (f" · falló: {', '.join(fallas)}" if fallas else ""))


def repetidos(autos, a_mano):
    """Posiciones de los proyectos que ya están cargados a mano: la página muestra esos."""
    mano = [plano(t[0] if isinstance(t, list) else t) for t in (m.get("t") for m in a_mano)]
    return {i for i, p in enumerate(autos) if any(len(m) > 8 and plano(p["t"]).startswith(m) for m in mano)}
