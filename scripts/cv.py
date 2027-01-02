"""CV en PDF, en español e inglés, con los mismos datos que el sitio (decisión 0016).

Arma una página A4 con el paquete de datos/sitio.js y la convierte en PDF con un navegador ya instalado (Chrome en
GitHub Actions; Edge o Chrome en el computador). Solo se vuelve a generar cuando cambian los datos.
Si no hay navegador o falla, queda el PDF anterior: nunca detiene la actualización.
"""
import hashlib
import html
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

import antecedentes

IDIOMAS = ("en", "es")  # el orden de los textos [inglés, español] de contenido/ y datos/
ORCID_URL = "https://orcid.org/0000-0003-3014-8340"
SITIO_URL = "https://pagina06-dotcom.github.io/"
MAX_AUTORES = 8
REPOSITORIO = re.compile(r"repositor|figshare|vubir|escholarship|circle|zenodo|cornell university", re.I)  # igual que en app.js
MESES = (("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
         ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"))
T = {
    "titulo": ("Curriculum vitae", "Currículum vítae"), "perfil": ("Profile", "Perfil"), "cargos": ("Positions", "Cargos"),
    "formacion": ("Education", "Formación"), "lineas": ("Research lines", "Líneas de investigación"),
    "proyectos": ("Projects and grants", "Proyectos y fondos"), "premios": ("Awards and appointments", "Premios y nombramientos"),
    "actividades": ("Talks, conferences and research stays", "Charlas, congresos y estadías"), "escritos": ("Essays and outreach", "Ensayos y divulgación"),
    "publicaciones": ("Publications", "Publicaciones"), "citas": ("citations", "citas"), "cita": ("citation", "cita"),
    "h": ("h-index", "índice h"), "i10": ("i10-index", "índice i10"), "curso": ("ongoing", "en curso"),
    "afiliaciones": ("Affiliations in publications", "Afiliaciones en publicaciones"), "tesis": ("Thesis", "Tesis"),
    "servicio": ("Academic service", "Servicio académico"), "revision": ("Peer review", "Revisión por pares"), "codigo": ("No.", "N.º"),
    "responsable": ("Principal investigator", "Investigador responsable"), "investigador": ("Investigator", "Investigador"),
    "financia": ("Acknowledged in {} publications", "Reconocido en {} publicaciones"),
}
GRUPOS = (
    ("articulos", ("Journal articles", "Artículos en revistas")), ("libros", ("Books and proceedings", "Libros y actas")),
    ("capitulos", ("Book chapters", "Capítulos de libro")), ("ponencias", ("Conference papers", "Ponencias en congresos")),
    ("editoriales", ("Editorials and special issues", "Editoriales y números especiales")),
    ("preprints", ("Preprints and repositories", "Preprints y repositorios")), ("tesis", ("Thesis", "Tesis")), ("otras", ("Other", "Otras")),
)
TIPO_GRUPO = {"article": "articulos", "review": "articulos", "book": "libros", "book-chapter": "capitulos", "conference-paper": "ponencias",
              "editorial": "editoriales", "preprint": "preprints", "dissertation": "tesis"}


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def plano(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def es_tomas(autor):
    return "veloz" in plano(autor)


def fecha(s, i):
    """AAAA, AAAA-MM o AAAA-MM-DD, como en el sitio."""
    p = s.split("-")
    return " ".join([*([str(int(p[2]))] if len(p) > 2 else []), *([MESES[i][int(p[1]) - 1]] if len(p) > 1 else []), p[0]])


def rango(a, b, i):
    if not b or a == b:
        return fecha(a, i)
    if len(a) == len(b) == 10 and a[:7] == b[:7]:
        return f"{int(a[8:])}–{fecha(b, i)}"
    return f"{fecha(a, i)} – {fecha(b, i)}"


def ultimo(y):
    """El último año de «2020–2023»; lo que no tiene año va al final."""
    return max(map(int, re.findall(r"\d{4}", str(y))), default=0)


def enlace(url, texto):
    return f'<a href="{esc(url)}">{texto}</a>' if re.match(r"https?://", str(url or ""), re.I) else texto


def revista(w):
    cr = ((w.get("vf") or {}).get("crossref") or {}).get("venue")
    return cr if cr and (not w.get("v") or REPOSITORIO.search(w["v"])) else w.get("v")


def grupo(w):
    g = TIPO_GRUPO.get(w.get("ty"), "otras")
    v = revista(w) or ""
    return "preprints" if g == "articulos" and (REPOSITORIO.search(v) or plano(v).strip() == "arxiv") else g


def publicaciones(obras, incluir=()):
    """Las visibles en las que consta que Tomás es autor, más las que él confirmó (contenido/cv.json)."""
    return [w for w in obras if not w.get("oculta") and (any(map(es_tomas, w.get("au") or [])) or w["id"] in incluir)]


def autores(w):
    au = w.get("au") or []
    ver = au[:MAX_AUTORES]
    resto = len(au) > len(ver)
    if resto and not any(map(es_tomas, ver)):
        ver = ver[:-1] + ["…"] + [a for a in au if es_tomas(a)][:1]
    return ", ".join(f"<b>{esc(a)}</b>" if es_tomas(a) else esc(a) for a in ver) + (" et al" if resto else "")  # el punto lo pone quien la usa


def datos_revista(b):
    """«, 28(7), 754»: volumen, número y páginas, lo que haya."""
    vol = (b.get("vol") or "") + (f'({b["num"]})' if b.get("vol") and b.get("num") else "")
    return "".join(f", {esc(x)}" for x in (vol, b.get("pag")) if x)


def tesis_de(formacion, obras):
    """(posición del doctorado, tesis) si hay una sola tesis suya y se hizo en la universidad de ese doctorado."""
    tesis = [w for w in obras if w.get("ty") == "dissertation"]
    doctorados = [n for n, e in enumerate(formacion) if re.search(r"ph\.? ?d|doctor", plano(e["rol"]))]
    if len(tesis) != 1 or len(doctorados) != 1:
        return None, None
    lugar = re.findall(r"\w{5,}", plano(re.sub(r".*\((.+)\).*", r"\1", tesis[0].get("v") or "")))
    org = plano(formacion[doctorados[0]]["org"])
    return (doctorados[0], tesis[0]) if lugar and all(p in org for p in lugar) else (None, None)


def construir(paquete, idioma):
    """La página del CV en un idioma."""
    i = IDIOMAS.index(idioma)
    C, D = paquete["contenido"], paquete["datos"]
    P, textos, fijados = C["perfil"], D.get("textos") or {}, (C.get("ia") or {}).get("fijados", [])
    tx = lambda k: T[k][i]  # noqa: E731
    L = lambda v: v[i] if isinstance(v, list) else v  # noqa: E731
    ia = lambda k: None if k in fijados else textos.get(k)  # noqa: E731

    def seccion(titulo, cuerpo, clase=""):
        return f'<section class="{clase}"><h2>{esc(titulo)}</h2>{cuerpo}</section>' if cuerpo else ""

    def fila(cuando, titulo, detalle="", nota=""):
        return (f'<div class="fila"><div class="c">{esc(cuando)}</div><div><div class="t">{titulo}</div>'
                + (f'<div class="d">{esc(detalle)}</div>' if detalle else "") + (f'<div class="n">{esc(nota)}</div>' if nota else "") + "</div></div>")

    junta = lambda *xs: " · ".join(str(x) for x in xs if x)  # noqa: E731
    bio, st = ia("bio"), D["perfil"]["stats"]
    rol = L(ia("rol")["t"] if ia("rol") else P["rol"])
    cifras = "".join(f"<div><b>{esc(st[k])}</b> {esc(tx(n))}</div>" for k, n in (("cites", "citas"), ("h", "h"), ("i10", "i10")) if st.get(k) is not None)
    lineas = (C["perfiles"]["perfiles"].get("research") or {}).get("subs", [])
    pubs = publicaciones(D["publicaciones"]["obras"], (C.get("cv") or {}).get("incluir", []))
    pubs.sort(key=lambda w: (-(w.get("y") or 0), plano(w["t"])))
    ant = D.get("antecedentes") or {}

    partes = [seccion(tx("perfil"), f'<p>{esc(L(bio["t"] if bio else P["bio"]))}</p>'
                      + (f'<p class="lin"><b>{esc(tx("lineas"))}:</b> {esc(" · ".join(L(s["t"]) for s in lineas))}</p>' if lineas else "")
                      + f'<div class="cifras">{cifras}<small>OpenAlex</small></div>')]

    partes.append(seccion(tx("cargos"), "".join(fila("", esc(L(a["r"])), a["o"]) for a in P.get("afiliaciones", [])), "sin"))
    partes.append(seccion(tx("afiliaciones"), "".join(
        fila("", esc(a["n"]), junta(a.get("ciudad"), "–".join(dict.fromkeys(str(x) for x in (min(a["anios"]), max(a["anios"]))))))
        for a in D["perfil"].get("afiliaciones") or [] if a.get("anios")), "sin"))

    edu = [e for e in (D["perfil"].get("orcid") or {}).get("educations_detalle") or [] if e.get("org") and e.get("rol")]  # decisión 0011
    n_doc, tesis = tesis_de(edu, pubs)
    edu = [{**e, "hasta": e.get("hasta") or (tesis["y"] if n == n_doc else None), "tesis": tesis["t"] if n == n_doc else ""} for n, e in enumerate(edu)]
    edu.sort(key=lambda e: -int(e["hasta"] or e.get("desde") or 0))
    partes.append(seccion(tx("formacion"), "".join(
        fila("", esc(e["rol"]), junta(e["org"], e.get("ciudad"), "–".join(dict.fromkeys(str(e[k]) for k in ("desde", "hasta") if e.get(k)))).replace(" · ", "\u00a0· "),
             f'{tx("tesis")}: {antecedentes.titulo(e["tesis"])}' if e["tesis"] else "") for e in edu), "sin"))

    cuerpo = ""
    for g, nombre in GRUPOS:
        ws = [w for w in pubs if grupo(w) == g]
        if not ws:
            continue
        cuerpo += f"<h3>{esc(nombre[i])} ({len(ws)})</h3>"
        for w in ws:
            au, v, c = autores(w), revista(w), w.get("c") or 0
            b = datos_revista((ant.get("biblio") or {}).get(w["id"]) or {})
            doi = f' <a class="doi" href="https://doi.org/{esc(w["doi"])}">doi:{esc(w["doi"])}</a>' if w.get("doi") else ""
            cuerpo += (f'<div class="fila"><div class="c">{esc(w.get("y") or "")}</div><div>{au + ". " if au else ""}<span class="t">{esc(antecedentes.titulo(w["t"]).rstrip("."))}.</span>'
                       + (f" <i>{esc(v)}</i>{b}." if v else "") + doi + (f' <span class="n">[{c} {tx("cita" if c == 1 else "citas")}]</span>' if c else "") + "</div></div>")
    partes.append(seccion(f'{tx("publicaciones")} ({len(pubs)})', cuerpo, "pubs"))

    este_anio = int(D["publicaciones"]["generado"][:4])
    proy = [(ultimo(L(p["y"])), fila(L(p["y"]), esc(L(p["t"])), junta(L(p["o"]), L(p["k"]), tx("curso") if p.get("st") == "on" else ""), L(p.get("d"))))
            for p in C["proyectos"]["proyectos"]]
    for p in ant.get("proyectos") or []:
        if not p.get("a_mano"):
            proy.append((p["fin"] or p["ini"] or 0, fila(
                "–".join(dict.fromkeys(str(x) for x in (p["ini"], p["fin"]) if x)), esc(p["t"]),
                junta(p["o"], p.get("prog"), f'{tx("codigo")} {", ".join(p["cod"])}', tx("curso") if (p["fin"] or 0) >= este_anio else ""), tx(p["rol"]).format(p["n"]))))
    proy.sort(key=lambda x: -x[0])
    partes.append(seccion(tx("proyectos"), "".join(f for _, f in proy)))
    partes.append(seccion(tx("premios"), "".join(fila(p["y"], esc(L(p["t"])), L(p.get("o"))) for p in C["premios"]["premios"])))

    # (fecha, es de organización, fila): lo que organizó va en servicio académico
    acts = [(str(e["y"]), "organi" in plano(e["kind"][0]), fila(L(e["when"]), enlace(e.get("link"), esc(L(e["title"]))), junta(L(e["kind"]), L(e["place"]))))
            for e in C["eventos"]["eventos"]]
    for a in D.get("actividades") or []:
        if a.get("a_mano"):
            continue
        lugar = L(a["geo"]["c"]) if a.get("geo") else ""
        if a.get("place") and plano(a["place"]) not in plano(lugar) and plano(lugar).split(",")[0] not in plano(a["place"]):
            lugar = ", ".join(x for x in (a["place"], lugar) if x) if not a.get("geo") or a["geo"].get("de") == "OpenAlex" else lugar
        acts.append((a["ini"], "organi" in plano(a["rol"][0]),
                     fila(rango(a["ini"], a["fin"], i), enlace(a.get("url"), esc(a["title"])), junta(L(a["kind"]), L(a["rol"]), lugar or a.get("place")))))
    acts.sort(key=lambda x: x[0], reverse=True)
    partes.append(seccion(tx("actividades"), "".join(f for _, org, f in acts if not org)))
    rev = ant.get("revisiones") or []
    anios = [x for r in rev for x in (r["desde"], r["hasta"]) if x]
    revisa = fila("–".join(dict.fromkeys(str(f(anios)) for f in (min, max))) if anios else "", esc(tx("revision")), " · ".join(r["revista"] for r in rev)) if rev else ""
    partes.append(seccion(tx("servicio"), revisa + "".join(f for _, org, f in acts if org)))

    partes.append(seccion(tx("escritos"), "".join(
        fila(L(e["y"]), enlace(e.get("u"), esc(L(e["t"]))), L(e["k"]), L(e.get("d"))) for e in sorted(C["escritos"]["escritos"], key=lambda e: ultimo(L(e["y"])), reverse=True))))

    sitio = enlace(SITIO_URL, SITIO_URL.split("//")[1].strip("/"))
    return f"""<!doctype html><html lang="{idioma}"><head><meta charset="utf-8"><title>{esc(P["nombre"])} – {esc(tx("titulo"))}</title>
<meta name="author" content="{esc(P["nombre"])}"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Schibsted+Grotesk:ital,wght@0,400;0,600;0,700;1,400&display=block">
<style>{CSS}</style></head><body>
<header><div class="eb">{esc(tx("titulo"))}</div><h1>{esc(P["nombre"])}</h1><p class="rol">{esc(rol)}</p>
<div class="con"><a href="mailto:{esc(P["email"])}">{esc(P["email"])}</a><span>{sitio}</span><span>ORCID {enlace(ORCID_URL, ORCID_URL.rsplit("/", 1)[1])}</span><span>{esc(P["sedes"])}</span></div></header>
{"".join(partes)}</body></html>"""


CSS = """@page{size:A4;margin:15mm 17mm 15mm;@bottom-right{content:counter(page) " / " counter(pages);font:7.5pt 'Schibsted Grotesk',Arial,sans-serif;color:#4f555e}}
*{box-sizing:border-box;margin:0}html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font:9.3pt/1.42 'Schibsted Grotesk',Arial,sans-serif;color:#101317}a{color:inherit;text-decoration:none}
header{border-bottom:2.5pt solid #c03a1a;padding-bottom:10pt}.eb{font-size:8pt;font-weight:600;color:#c03a1a}
h1{font-size:26pt;line-height:1.1;letter-spacing:-.02em;margin:2pt 0 5pt}.rol{font-size:11pt;color:#4f555e}
.con{display:flex;flex-wrap:wrap;gap:2pt 14pt;margin-top:8pt;font-size:8.6pt}
section{margin-top:15pt}h2{font-size:12.5pt;border-bottom:.6pt solid #b9bec6;padding-bottom:3pt;margin-bottom:6pt;break-after:avoid}
h3{font-size:9.8pt;color:#c03a1a;margin:10pt 0 4pt;break-after:avoid}
.fila{display:grid;grid-template-columns:27mm 1fr;gap:4mm;padding:2.4pt 0;break-inside:avoid;overflow-wrap:anywhere}.sin{display:grid;grid-template-columns:1fr 1fr;column-gap:8mm}.sin h2{grid-column:1/-1}.sin .fila{grid-template-columns:1fr}.sin .c{display:none}
.pubs .fila{grid-template-columns:11mm 1fr;gap:3mm}.c{color:#4f555e;font-variant-numeric:tabular-nums}.t{font-weight:600}.pubs .t{font-weight:400}.pubs .n{white-space:nowrap}.d,.n,.doi{color:#4f555e}.n,.doi{font-size:8.3pt}
.lin{margin-top:5pt}.cifras{display:flex;gap:18pt;align-items:baseline;margin-top:7pt}.cifras b{font-size:13pt}.cifras small{font-size:7.3pt;color:#4f555e}"""


def navegador():
    """Chrome, Chromium o Edge; la variable NAVEGADOR permite indicar otro."""
    nombres = [os.environ.get("NAVEGADOR"), "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge"]
    rutas = [os.path.join(os.environ.get(v, ""), *r) for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
             for r in (("Google", "Chrome", "Application", "chrome.exe"), ("Microsoft", "Edge", "Application", "msedge.exe"))]
    rutas.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    return next((r for r in [*(shutil.which(n) for n in nombres if n), *rutas] if r and os.path.isfile(r)), None)


def a_pdf(pagina, destino, programa):
    """Convierte la página en PDF. Solo reemplaza el anterior si el nuevo está completo."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        origen, salida = Path(tmp, "cv.html"), Path(tmp, "cv.pdf")
        origen.write_text(pagina, encoding="utf-8")
        subprocess.run([programa, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={Path(tmp, 'perfil')}", "--no-pdf-header-footer",
                        "--virtual-time-budget=10000", f"--print-to-pdf={salida}", origen.as_uri()],
                       check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        datos = salida.read_bytes()
        if not datos.startswith(b"%PDF") or b"%%EOF" not in datos[-64:] or len(datos) < 10_000:
            raise RuntimeError("el navegador no entregó un PDF completo")
        nuevo = f"{destino}.nuevo"
        Path(nuevo).write_bytes(datos)
        os.replace(nuevo, destino)


def generar(paquete, carpeta, previo, log, convertir=a_pdf, buscar=navegador):
    """{"fecha", "huellas"} de los PDF publicados (carpeta/cv-es.pdf y cv-en.pdf), o lo anterior si no se pudo."""
    previo = previo or {}
    try:
        hecho = {"fecha": paquete["datos"]["publicaciones"]["generado"]}
        paginas = {x: construir(paquete, x) for x in IDIOMAS}
        huellas = {x: hashlib.sha256(p.encode()).hexdigest()[:16] for x, p in paginas.items()}
        rutas = {x: os.path.join(carpeta, f"cv-{x}.pdf") for x in IDIOMAS}
        if previo.get("huellas") == huellas and all(map(os.path.isfile, rutas.values())):
            return {**previo, **hecho}  # mismo contenido con datos más nuevos: el PDF sigue al día
        programa = buscar()
        if not programa:
            raise RuntimeError("no hay Chrome ni Edge instalado")
        for x in IDIOMAS:
            convertir(paginas[x], rutas[x], programa)
        log("CV en PDF listo (es, en)")
        return {**hecho, "huellas": huellas}
    except Exception as e:  # noqa: BLE001
        aviso = f"CV en PDF: queda el anterior ({type(e).__name__}: {str(e)[:200]})"
        log(f"::warning::{aviso}" if os.environ.get("GITHUB_ACTIONS") else f"  ! {aviso}")
        return previo
