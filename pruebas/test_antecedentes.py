"""Pruebas de scripts/antecedentes.py: proyectos, revisión por pares, volumen y páginas, sin conexión."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import antecedentes as A  # noqa: E402

YO = "A1"
OBRAS = [{"id": d, "doi": d, "oa": f"W{n}", "au": ["Tomás Veloz"], "oculta": False} for n, d in enumerate(("10.1/a", "10.1/b", "10.1/c"))]


def award(t, cod, financista, ini=2017, fin=2020, autor=None, prog=None):
    return {"display_name": t, "funder_award_id": cod, "funder": {"display_name": financista}, "start_year": ini, "end_year": fin,
            "funder_scheme": prog, "lead_investigator": {"author": {"id": f"https://openalex.org/{autor}"} if autor else None}}


ANID = "Agencia Nacional de Investigación y Desarrollo"
RESPUESTAS = {
    "awards?per_page=100&filter=investigators": {"results": [
        award("CHEMICAL ORGANIZATION THEORY", "3170122", ANID, 2017, 2020, YO, "FONDECYT - POSTDOCTORADO"),
        award("CHEMICAL ORGANIZATION THEORY", "3160783", ANID, 2016, 2018, YO, "FONDECYT - POSTDOCTORADO"),
        award("De otra persona", "999999", ANID, 2019, 2020, "A2")]},
    "awards?per_page=100&filter=funder_award_id": {"results": [
        award("Relojería", "61733", "Otro consejo"), award("Goal-Directedness: a Formal Scenario", "61733", "John Templeton Foundation", None, None),
        award("Evolutionary forces", "1150229", ANID, 2015, 2019, "A3", "FONDECYT - REGULAR")]},
    "api.openalex.org/works": {"results": [
        {"id": "https://openalex.org/W0", "doi": None, "awards": [{"funder_award_id": "ID61733", "funder_display_name": "John Templeton Foundation"}]},
        {"id": "https://openalex.org/W1", "doi": None, "awards": [{"funder_award_id": "61733", "funder_display_name": "John Templeton Foundation"},
                                                                  {"funder_award_id": "55555", "funder_display_name": "Una sola vez"}]},
        {"id": "https://openalex.org/W99", "doi": None, "awards": [{"funder_award_id": "55555", "funder_display_name": "Una sola vez"}]}]},
    "api.crossref.org": {"message": {"items": [
        {"DOI": "10.1/A", "volume": "28", "issue": "7", "page": "1-9", "funder": [{"name": "FONDECYT", "award": ["1150229", "3170122"]}]},
        {"DOI": "10.1/b", "article-number": "754", "funder": [{"name": "Comisión Nacional de Investigación Científica y Tecnológica", "award": ["FONDECYT 1150229"]}, {"award": None}]}]}},
    "peer-reviews": {"group": [{"peer-review-group": [{"peer-review-summary": [
        {"review-group-id": "issn:0303-2647", "completion-date": {"year": {"value": "2024"}}},
        {"review-group-id": "issn:1872-8324", "completion-date": {"year": {"value": "2026"}}},
        {"review-group-id": "issn:0000-0000", "completion-date": None}, {"review-group-id": "ringgold:1"}]}]}]},
    "sources?": {"results": [{"display_name": "Biosystems", "issn": ["0303-2647", "1872-8324"]}]},
}


def pedir(url, **_):
    return next(v for k, v in RESPUESTAS.items() if k in url)


def juntar(previo=None, pedir=pedir, hoy="2027-01-02"):
    return A.recolectar(hoy, OBRAS, previo, pedir, lambda u: u, YO, "0000", lambda t: None, lambda *_: None)


class Recolectar(unittest.TestCase):
    def test_proyectos(self):
        p = {x["cod"][0]: x for x in juntar()[0]["proyectos"]}
        self.assertEqual(set(p), {"3170122", "999999", "1150229", "61733"})
        mio = p["3170122"]
        self.assertEqual((mio["rol"], mio["cod"], mio["ini"], mio["fin"]), ("responsable", ["3170122", "3160783"], 2016, 2020))
        self.assertEqual((mio["t"], mio["prog"]), ("Chemical organization theory", "Fondecyt Postdoctorado"))
        self.assertEqual(p["999999"]["rol"], "investigador")
        self.assertEqual((p["1150229"]["rol"], p["1150229"]["n"]), ("financia", 2))  # Fondecyt, CONICYT y ANID son el mismo

    def test_el_codigo_solo_no_basta(self):
        p = [x for x in juntar()[0]["proyectos"] if x["cod"] == ["61733"]]
        self.assertEqual([(x["o"], x["n"]) for x in p], [("John Templeton Foundation", 2)])

    def test_revisiones_y_paginas(self):
        d = juntar()[0]
        self.assertEqual(d["revisiones"], [{"revista": "Biosystems", "n": 2, "desde": 2024, "hasta": 2026}])
        self.assertEqual(d["biblio"], {"10.1/a": {"vol": "28", "num": "7", "pag": "1–9"}, "10.1/b": {"pag": "754"}})

    def test_si_una_fuente_falla_se_conserva_lo_anterior(self):
        previo = juntar()[0]

        def sin(parte):
            def f(url, **_):
                if parte in url:
                    raise OSError("caída")
                return pedir(url)
            return f
        for parte in ("crossref", "orcid", "openalex"):
            d, resumen = juntar(previo, sin(parte), "2027-01-09")
            self.assertEqual(d, previo)  # incluida la fecha: no se presenta como actualizado
            self.assertIn("falló", resumen)
        d, _ = juntar(None, sin("http"))
        self.assertEqual((d["proyectos"], d["revisiones"], d["biblio"]), ([], [], {}))

    def test_repetidos_con_lo_cargado_a_mano(self):
        autos = [{"t": "The Origins of Goal-Directedness: a Formal Scenario"}, {"t": "Otro"}]
        self.assertEqual(A.repetidos(autos, [{"t": "The origins of goal-directedness"}, {"t": ["Otra cosa", "x"]}, {}]), {0})

    def test_programa_y_codigo(self):
        self.assertEqual(A.programa("FONDECYT - INICIACION"), "Fondecyt Iniciación")
        self.assertEqual(A.programa("H2020 MSCA-ITN-ETN"), "H2020 MSCA-ITN-ETN")
        self.assertIsNone(A.programa(None))
        self.assertEqual(A.codigo("ID# 61733"), "61733")
        self.assertIsNone(A.codigo("P09-022"))


if __name__ == "__main__":
    unittest.main()
