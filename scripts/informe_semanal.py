"""Informe semanal de cambios: qué cambió en el contenido del sitio y por qué (decisión 0012).

Compara lo publicado con lo recién recolectado: publicaciones, citas, índices y trayectoria. No habla del
código ni de cómo corrió el recolector (eso está en datos/informe.json).

Cada motivo sale de un hecho comprobable: lo que responde OpenAlex sobre ese registro, en qué fuentes está
la obra o lo que una persona quitó a mano en contenido/. Si no se puede saber, se dice; nunca se supone.
Todos los textos van como [inglés, español], igual que en contenido/.
"""
import re

MAX_CITANTES = 10     # obras que citan que se detallan por publicación
MAX_CONSULTAS = 60    # consultas a OpenAlex para averiguar motivos, por ejecución
MAX_SEMANAS = 26      # informes que se guardan en datos/cambios.json
FUENTE = {"orcid": "ORCID", "openalex": "OpenAlex"}
SELLO = {"crossref": "Crossref", "datacite": "DataCite", "s2": "Semantic Scholar", "zbmath": "zbMATH Open",
         "arxiv": "arXiv", "dblp": "DBLP"}


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _ficha(o):
    return {"t": o["t"], "y": o.get("y"), "doi": o.get("doi")}


def _c(o):
    """Citas de la obra que cuentan en el total del perfil. Las "recuperadas" no cuentan: OpenAlex las tiene,
    pero no vinculadas a Tomás (decisión 0006)."""
    return 0 if o.get("recuperada") else o.get("c") or 0


def _fuentes(fs):
    n = [FUENTE.get(f, f) for f in fs]
    return [" and ".join(n), " y ".join(n)]


def emparejar(previas, obras):
    """[(anterior, actual)] de las obras que son la misma aunque cambie su identificador, más las que sobran."""
    quedan_p, quedan_o, pares = list(previas), list(obras), []
    for clave in (lambda o: o["id"], lambda o: o.get("doi"), lambda o: o.get("oa"), lambda o: _norm(o["t"])):
        indice = {}
        for o in quedan_o:
            if clave(o):
                indice.setdefault(clave(o), o)
        resto = []
        for p in quedan_p:
            o = indice.pop(clave(p), None) if clave(p) else None
            if o is None:
                resto.append(p)
            else:
                pares.append((p, o))
        usados = {id(o) for _, o in pares}
        quedan_p, quedan_o = resto, [o for o in quedan_o if id(o) not in usados]
    return pares, quedan_p, quedan_o


class Motivos:
    """Averigua el motivo de cada cambio. buscar(id) devuelve la obra de OpenAlex, o None si ya no existe.

    OpenAlex redirige el identificador de un registro fusionado al que quedó: si el id que responde es otro,
    hubo una fusión.
    """

    def __init__(self, obras, excluidas, ocultas, tipos, autor_id, buscar):
        self.excluidas, self.ocultas, self.tipos = set(excluidas), set(ocultas), set(tipos)
        self.autor_id, self.buscar, self.consultas, self.cache = autor_id, buscar, 0, {}
        self.por_oa = {o["oa"]: o for o in obras if o.get("oa")}
        self.absorbidas = {k: o for o in obras for k in o.get("absorbe", []) if k}

    def registro(self, oa):
        """("ok", obra) | ("borrada", None) | ("error", None)"""
        if oa not in self.cache:
            if self.consultas >= MAX_CONSULTAS:
                return "error", None
            self.consultas += 1
            try:
                w = self.buscar(oa)
                self.cache[oa] = ("ok", w) if w else ("borrada", None)
            except Exception:  # noqa: BLE001 - sin respuesta no hay motivo, pero el informe sale igual
                self.cache[oa] = ("error", None)
        return self.cache[oa]

    def eliminada(self, o):
        if o["id"] in self.excluidas:
            return ["Removed by hand: it is on the site's list of excluded works.",
                    "Se quitó a mano: está en la lista de obras excluidas del sitio."]
        if o["id"] in self.ocultas:
            return ["Hidden by hand.", "Se ocultó a mano."]
        unida = next((self.absorbidas[k] for k in (o["id"], o.get("doi"), o.get("oa")) if k in self.absorbidas), None)
        if unida:
            return [f"It was a duplicate: it was merged with “{unida['t']}”, which is still listed.",
                    f"Era un duplicado: se unió con «{unida['t']}», que sigue en la lista."]
        en, es = [], []
        if o.get("oa") and "openalex" in o["fuentes"]:
            a, b, fusion = self._openalex(o)
            if fusion:  # la obra sigue en el sitio: lo demás no hace falta
                return [a, b]
            en.append(a)
            es.append(b)
        if "orcid" in o["fuentes"]:
            en.append("It is no longer in ORCID.")
            es.append("Ya no está en ORCID.")
        return [" ".join(en), " ".join(es)]

    def _openalex(self, o):
        st, w = self.registro(o["oa"])
        if st == "borrada":
            return "OpenAlex deleted its record.", "OpenAlex eliminó su registro.", False
        if st == "error":
            return ("It is no longer in the OpenAlex profile (the reason could not be checked).",
                    "Ya no está en el perfil de OpenAlex (no se pudo consultar el motivo).", False)
        wid, titulo = w["id"].rsplit("/", 1)[-1], w.get("title") or "—"
        if wid in self.por_oa:
            t = self.por_oa[wid]["t"]
            return (f"OpenAlex merged two versions of the same work; “{t}” is still listed.",
                    f"OpenAlex unió dos versiones de la misma obra; sigue en la lista «{t}».", True)
        if wid != o["oa"]:
            return (f"OpenAlex merged its record with “{titulo}”, which is not in the list.",
                    f"OpenAlex unió su registro con «{titulo}», que no está en la lista.", False)
        if not any((a["author"].get("id") or "").endswith(self.autor_id) for a in w.get("authorships", [])):
            return ("OpenAlex no longer links it to Tomás's profile.",
                    "OpenAlex ya no la vincula al perfil de Tomás.", False)
        if w.get("is_retracted"):
            return "OpenAlex marks it as retracted.", "OpenAlex la marca como retractada.", False
        if w.get("is_paratext") or w.get("type") in self.tipos:
            return (f"OpenAlex now classifies it as “{w.get('type')}”, a type the site does not show.",
                    f"OpenAlex ahora la clasifica como «{w.get('type')}», un tipo que el sitio no muestra.", False)
        return ("OpenAlex still has it, but did not return it among Tomás's works.",
                "OpenAlex aún la tiene, pero no la entregó entre las obras de Tomás.", False)

    def cita_perdida(self, citante, oa):
        st, w = self.registro(citante)
        if st == "borrada":
            return ["OpenAlex deleted the record that cited it.", "OpenAlex eliminó el registro que la citaba."]
        if st == "ok" and w["id"].rsplit("/", 1)[-1] != citante:
            return [f"OpenAlex merged that record with “{w.get('title') or '—'}”.",
                    f"OpenAlex unió ese registro con «{w.get('title') or '—'}»."]
        if st == "ok" and not any(r.endswith("/" + oa) for r in w.get("referenced_works") or []):
            return ["OpenAlex no longer finds this work in its reference list.",
                    "OpenAlex ya no encuentra esta obra en su bibliografía."]
        return ["The reason could not be checked.", "No se pudo comprobar el motivo."]


def _nueva(o, anio):
    en, es = _fuentes(o["fuentes"])
    if not o.get("y"):
        return [f"Added by {en}, without a year.", f"La agregó {es}, sin año."]
    if o["y"] >= anio - 1:
        return [f"Recent publication, new in {en}.", f"Publicación reciente, nueva en {es}."]
    return [f"It is not recent (from {o['y']}): it now appears in {en}.",
            f"No es reciente (es de {o['y']}): apareció ahora en {es}."]


def _modificada(p, o):
    out = []
    if p.get("doi") != o.get("doi") and o.get("doi"):
        out.append([f"DOI: {p['doi']} → {o['doi']}", f"DOI: {p['doi']} → {o['doi']}"] if p.get("doi") else
                   [f"It now has a DOI: {o['doi']}", f"Ahora tiene DOI: {o['doi']}"])
    if _norm(p["t"]) != _norm(o["t"]):
        out.append([f"Title; before: “{p['t']}”", f"Título; antes: «{p['t']}»"])
    if p.get("y") != o.get("y"):
        out.append([f"Year: {p.get('y') or '—'} → {o.get('y') or '—'}", f"Año: {p.get('y') or '—'} → {o.get('y') or '—'}"])
    va, vb = _norm(p.get("v")), _norm(o.get("v"))
    if va != vb and not (va and vb and (va in vb or vb in va)):  # "arXiv (Cornell University)" → "arXiv" no es un cambio
        out.append([f"Published in: {p.get('v') or '—'} → {o.get('v') or '—'}",
                    f"Publicada en: {p.get('v') or '—'} → {o.get('v') or '—'}"])
    if p.get("recuperada") and not o.get("recuperada") and "openalex" in o["fuentes"]:
        out.append(["OpenAlex linked it to Tomás's profile again: its citations count in the total again.",
                    "OpenAlex volvió a vincularla al perfil de Tomás: sus citas vuelven a contar en el total."])
    elif o.get("recuperada") and not p.get("recuperada") and "openalex" in p["fuentes"]:
        out.append(["OpenAlex unlinked it from Tomás's profile: its citations are kept here but do not count in the total.",
                    "OpenAlex la desvinculó del perfil de Tomás: sus citas se conservan aquí, pero no cuentan en el total."])
    entra, sale = ([f for f in FUENTE if f in a["fuentes"] and f not in b["fuentes"]] for a, b in ((o, p), (p, o)))
    if entra:
        en, es = _fuentes(entra)
        out.append([f"It is now also in {en}.", f"Ahora también está en {es}."])
    if sale:
        (en, es), (en2, es2) = _fuentes(sale), _fuentes(o["fuentes"])
        out.append([f"It is no longer in {en}; it is kept because it is still in {en2}.",
                    f"Ya no está en {es}; se mantiene porque sigue en {es2}."])
    return out


def _citas(p, o, citantes_prev, citantes, motivos):
    """Detalle de una obra cuyas citas cambiaron: quién la cita ahora y quién dejó de citarla."""
    x = {**_ficha(o), "antes": p.get("c"), "ahora": o.get("c"), "nuevas": [], "n_nuevas": 0, "perdidas": [],
         "n_perdidas": 0, "porque": None}
    if p.get("c") is None:
        x["porque"] = ["OpenAlex started reporting its citations.", "OpenAlex empezó a entregar sus citas."]
        return x
    if o.get("c") is None:
        x["porque"] = ["OpenAlex no longer reports its citations.", "OpenAlex dejó de entregar sus citas."]
        return x
    if not citantes_prev or not citantes:
        return x  # el informe lleva "sin_citantes" y lo dice una sola vez
    tit = {**citantes_prev["citantes"], **citantes["citantes"]}
    a, b = set(citantes_prev["obras"].get(p["oa"], [])), set(citantes["obras"].get(o["oa"], []))
    nuevas, perdidas = b - a, a - b
    # El mismo trabajo con otro registro no es una cita nueva ni una perdida.
    comunes = {_norm(tit[i][0]) for i in nuevas} & {_norm(tit[i][0]) for i in perdidas} - {""}
    nuevas, perdidas = ([i for i in xs if _norm(tit[i][0]) not in comunes] for xs in (nuevas, perdidas))

    def orden(i):
        return -(tit[i][1] or 0), tit[i][0] or "", i

    x["n_nuevas"], x["n_perdidas"] = len(nuevas), len(perdidas)
    x["nuevas"] = [{"t": tit[i][0], "y": tit[i][1]} for i in sorted(nuevas, key=orden)[:MAX_CITANTES]]
    x["perdidas"] = [{"t": tit[i][0], "y": tit[i][1], "porque": motivos.cita_perdida(i, o["oa"])}
                     for i in sorted(perdidas, key=orden)[:MAX_CITANTES]]
    if p.get("oa") != o.get("oa"):
        x["porque"] = ["OpenAlex now uses another record for this work.", "OpenAlex ahora usa otro registro de esta obra."]
    elif not nuevas and not perdidas:
        x["porque"] = ["OpenAlex changed the count without changing the list of works that cite it.",
                       "OpenAlex cambió el número sin cambiar la lista de obras que la citan."]
    return x


def _indice(umbral, pares, quitadas, nuevas, sube):
    """Obras que cruzaron el umbral de un índice (10 citas en i10; h citas en h) y explican su cambio."""
    filas = [(o["t"], _c(p), _c(o), bool(p.get("recuperada")) != bool(o.get("recuperada"))) for p, o in pares]
    filas += [(o["t"], _c(o), 0, False) for o in quitadas] + [(o["t"], 0, _c(o), False) for o in nuevas]
    cruzan = [f for f in filas if (f[1] < umbral <= f[2] if sube else f[2] < umbral <= f[1])]
    if not cruzan:
        return None
    mas = len(cruzan) - 6
    en = "; ".join(f"“{t}” (" + (f"{'back in' if sube else 'out of'} the profile, {max(a, b)}" if v else f"{a} → {b}") + ")"
                   for t, a, b, v in cruzan[:6])
    es = "; ".join(f"«{t}» (" + (f"{'vuelve al' if sube else 'sale del'} perfil, {max(a, b)}" if v else f"{a} → {b}") + ")"
                   for t, a, b, v in cruzan[:6])
    if mas > 0:
        en, es = f"{en}; and {mas} more", f"{es}; y {mas} más"
    return [f"Works that {'reached' if sube else 'fell below'} {umbral} citations: {en}.",
            f"Obras que {'llegaron a' if sube else 'bajaron de'} {umbral} citas: {es}."]


def _cifras(sp, sn, pares, quitadas, nuevas):
    out = {}

    def poner(k, porque):
        if sp.get(k) != sn.get(k):
            out[k] = {"antes": sp.get(k), "ahora": sn.get(k), "porque": porque}

    n, q = len(nuevas), len(quitadas)
    poner("works", [f"{n} added, {q} removed.", f"{n} agregada{'s' if n != 1 else ''}, {q} eliminada{'s' if q != 1 else ''}."])
    vuelven = [_c(o) for p, o in pares if p.get("recuperada") and not o.get("recuperada")]
    salen = [_c(p) for p, o in pares if o.get("recuperada") and not p.get("recuperada")]
    difs = [_c(o) - _c(p) for p, o in pares if bool(p.get("recuperada")) == bool(o.get("recuperada"))]
    suben, bajan = [d for d in difs if d > 0], [-d for d in difs if d < 0]
    cn, cq = sum(_c(o) for o in nuevas), sum(_c(o) for o in quitadas)
    en, es = [], []
    for signo, total, n_, a, b in (("+", sum(vuelven), len(vuelven), "from works that OpenAlex linked to the profile again ({})",
                                    "por obras que OpenAlex volvió a vincular al perfil ({})"),
                                   ("−", sum(salen), len(salen), "from works that OpenAlex unlinked from the profile ({})",
                                    "por obras que OpenAlex desvinculó del perfil ({})"),
                                   ("+", sum(suben), len(suben), "from works that gained citations ({})", "por obras que ganan citas ({})"),
                                   ("−", sum(bajan), len(bajan), "from works that lost citations ({})", "por obras que pierden citas ({})"),
                                   ("+", cn, n, "from added works ({})", "por obras agregadas ({})"),
                                   ("−", cq, q, "from removed works ({})", "por obras eliminadas ({})")):
        if total:
            en.append(f"{signo}{total} " + a.format(n_))
            es.append(f"{signo}{total} " + b.format(n_))
    porque = ["Within the list: " + ", ".join(en) + ".", "En las obras de la lista: " + ", ".join(es) + "."] if en else None
    if porque and (sn.get("cites") or 0) - (sp.get("cites") or 0) != sum(vuelven) - sum(salen) + sum(difs) + cn - cq:
        porque = [porque[0] + " The total is calculated separately by OpenAlex and may not match this sum.",
                  porque[1] + " El total lo calcula OpenAlex por su cuenta y puede no coincidir con esta suma."]
    poner("cites", porque)
    for k in ("h", "i10"):
        a, b = sp.get(k), sn.get(k)
        poner(k, _indice(10 if k == "i10" else max(a, b), pares, quitadas, nuevas, b > a) if a and b else None)
    return out


def _trayectoria(pp, pn):
    """Cambios en la formación y los cargos (ORCID) y en las instituciones (OpenAlex)."""
    out = []

    def anios(e):
        return f"{e.get('desde') or '—'}–{e.get('hasta') or '—'}"

    for sec, en, es in (("educations_detalle", "Education", "Formación"), ("employments_detalle", "Position", "Cargo")):
        a, b = ({(e.get("org"), e.get("rol"), e.get("depto")): e for e in (x.get("orcid") or {}).get(sec) or []} for x in (pp, pn))
        for k in [*b, *(k for k in a if k not in b)]:
            n = " · ".join(v for v in (k[1], k[0]) if v)
            if k not in a:
                out.append([f"{en} added in ORCID: {n}", f"{es} agregada en ORCID: {n}" if es == "Formación" else f"{es} agregado en ORCID: {n}"])
            elif k not in b:
                out.append([f"{en} no longer in ORCID: {n}", f"{es} que ya no está en ORCID: {n}"])
            elif anios(a[k]) != anios(b[k]):
                out.append([f"{en}, years in ORCID: {n} ({anios(a[k])} → {anios(b[k])})",
                            f"{es}, años en ORCID: {n} ({anios(a[k])} → {anios(b[k])})"])
    a, b = ({x["id"]: x for x in y.get("afiliaciones") or []} for y in (pp, pn))
    for i in [*b, *(i for i in a if i not in b)]:
        n = (b.get(i) or a[i])["n"]
        if i not in a:
            out.append([f"Institution added by OpenAlex: {n}", f"Institución que agregó OpenAlex: {n}"])
        elif i not in b:
            out.append([f"Institution no longer in OpenAlex: {n}", f"Institución que ya no está en OpenAlex: {n}"])
        elif set(a[i]["anios"]) != set(b[i]["anios"]):
            mas, menos = (sorted(set(x[i]["anios"]) - set(y[i]["anios"])) for x, y in ((b, a), (a, b)))
            d = ", ".join([f"+{x}" for x in mas] + [f"−{x}" for x in menos])
            out.append([f"Institution, years in OpenAlex: {n} ({d})", f"Institución, años en OpenAlex: {n} ({d})"])
    return out


def construir(fecha, previas, obras, perfil_prev, perfil, corr, lineas, autor_id, buscar, citantes_prev=None, citantes=None):
    """Informe de una actualización, o None si no hay una anterior con qué comparar."""
    if not previas or not perfil_prev:
        return None
    m = Motivos(obras, corr.get("obras_excluidas", []), lineas.get("ocultas", []), corr.get("tipos_excluidos", []),
                autor_id, buscar)
    pares, sobran, faltaban = emparejar(previas, obras)
    vis = [(p, o) for p, o in pares if not p.get("oculta") and not o.get("oculta")]
    quitadas = [p for p in sobran if not p.get("oculta")] + [p for p, o in pares if o.get("oculta") and not p.get("oculta")]
    vuelven = [o for p, o in pares if p.get("oculta") and not o.get("oculta")]
    nuevas = [o for o in faltaban if not o.get("oculta")]
    mod = [(o, _modificada(p, o)) for p, o in vis]
    citas = [_citas(p, o, citantes_prev, citantes, m) for p, o in
             sorted(vis, key=lambda x: (-abs((x[1].get("c") or 0) - (x[0].get("c") or 0)), x[1]["t"]))
             if (p.get("c") or 0) != (o.get("c") or 0)]
    sellos = {}
    for k in SELLO:
        a, b = (sum(1 for o in xs if k in o.get("vf", {})) for xs in (previas, obras))
        if a != b:
            sellos[k] = [a, b]
    return {
        "fecha": fecha, "desde": perfil_prev.get("generado"),
        "cifras": _cifras(perfil_prev.get("stats", {}), perfil.get("stats", {}), vis, quitadas, nuevas + vuelven),
        "nuevas": [{**_ficha(o), "porque": _nueva(o, int(fecha[:4]))} for o in nuevas] +
                  [{**_ficha(o), "porque": ["It is shown again (it was hidden by hand).", "Se vuelve a mostrar (estaba oculta a mano)."]}
                   for o in vuelven],
        "eliminadas": [{**_ficha(o), "porque": m.eliminada(o)} for o in quitadas],
        "modificadas": [{**_ficha(o), "porque": c} for o, c in mod if c],
        "citas": citas, "sin_citantes": bool(citas) and not (citantes_prev and citantes), "trayectoria": _trayectoria(perfil_prev, perfil), "sellos": sellos}


def hay_cambios(x):
    return any(x.get(k) for k in ("cifras", "nuevas", "eliminadas", "modificadas", "citas", "trayectoria", "sellos", "textos", "actividades"))


def agregar(historial, x):
    """Suma el informe al historial, el más reciente primero. Repetir el mismo día sin cambios no agrega otro."""
    semanas = (historial or {}).get("semanas", [])
    if x and (hay_cambios(x) or not semanas or semanas[0]["fecha"] != x["fecha"]):
        semanas = [x] + semanas
    return {"generado": x["fecha"] if x else (historial or {}).get("generado"), "semanas": semanas[:MAX_SEMANAS]}


# ---------------------------------------------------------------- texto para el aviso de GitHub (en español)
def limpio(t):
    """Los títulos vienen de las fuentes: que no mencionen a nadie ni metan formato en el aviso."""
    return re.sub(r"[@<>`|\[\]*#]", " ", " ".join(str(t).split()))


def a_markdown(x, encabezado=True):
    ls = []

    def anio(o):
        return f" ({o['y']})" if o.get("y") else ""

    def seccion(t, filas):
        if filas:
            ls.extend(["", f"**{t}**", "", *filas])

    if encabezado:
        ls.append(f"## Actualización del {x['fecha']}")
        ls.append(f"Cambios en el sitio desde el {x['desde']}." if hay_cambios(x) else
                  f"Sin cambios desde el {x['desde']}: las fuentes entregaron lo mismo.")
    nombres = {"works": "Publicaciones", "cites": "Citas", "h": "Índice h", "i10": "Índice i10"}
    seccion("Cifras", [f"- {nombres[k]}: {c['antes'] if c['antes'] is not None else '—'} → "
                       f"**{c['ahora'] if c['ahora'] is not None else '—'}**. " + (limpio(c["porque"][1]) if c["porque"] else "")
                       for k, c in x["cifras"].items()])
    seccion(f"Publicaciones nuevas ({len(x['nuevas'])})",
            [f"- {limpio(o['t'])}{anio(o)}. {limpio(o['porque'][1])}" for o in x["nuevas"]])
    seccion(f"Publicaciones que ya no están ({len(x['eliminadas'])})",
            [f"- {limpio(o['t'])}{anio(o)}. {limpio(o['porque'][1])}" for o in x["eliminadas"]])
    seccion(f"Publicaciones con datos corregidos ({len(x['modificadas'])})",
            [f"- {limpio(o['t'])}{anio(o)}. " + " · ".join(limpio(p[1]) for p in o["porque"]) for o in x["modificadas"]])
    filas = ["_No se guardó quién citaba cada obra, así que no hay detalle de las citas._", ""] if x.get("sin_citantes") else []
    for o in x["citas"]:
        filas.append(f"- {limpio(o['t'])}: {o['antes'] if o['antes'] is not None else '—'} → "
                     f"**{o['ahora'] if o['ahora'] is not None else '—'}**. " + (limpio(o["porque"][1]) if o["porque"] else ""))
        filas += [f"  - Nueva cita: {limpio(c['t'])}{anio(c)}" for c in o["nuevas"]]
        if o["n_nuevas"] > len(o["nuevas"]):
            filas.append(f"  - … y {o['n_nuevas'] - len(o['nuevas'])} citas nuevas más")
        filas += [f"  - Ya no cuenta: {limpio(c['t'])}{anio(c)}. {limpio(c['porque'][1])}" for c in o["perdidas"]]
        if o["n_perdidas"] > len(o["perdidas"]):
            filas.append(f"  - … y {o['n_perdidas'] - len(o['perdidas'])} citas perdidas más")
    seccion(f"Publicaciones que cambiaron sus citas ({len(x['citas'])})", filas)
    seccion("Trayectoria", [f"- {limpio(p[1])}" for p in x["trayectoria"]])
    seccion("Textos redactados con IA", [f"- {o['n'][1]}. {o['porque'][1]} Ahora dice: «{limpio(o['t'][1])}»"
                                         for o in x.get("textos") or []])
    seccion(f"Charlas, talleres y estadías encontradas en la web ({len(x.get('actividades') or [])})",
            [f"- {limpio(o['t'])} ({o['ini']}, {o['kind'][1].lower()}). Fuente: {o['fuente']}" for o in x.get("actividades") or []])
    seccion("Sellos de verificación", [f"- {SELLO[k]}: {a} → {b}" for k, (a, b) in x["sellos"].items()])
    s = "\n".join(ls).strip() + "\n"
    if len(s) > 55000:  # GitHub acepta hasta 65 536 caracteres
        s = s[:55000].rsplit("\n", 1)[0] + "\n\n… El detalle completo está en «Mi panel» → Cambios.\n"
    return s
