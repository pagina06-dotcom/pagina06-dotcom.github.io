"""Pruebas de scripts/cv.py: qué va en el CV y qué pasa si no se puede generar, sin navegador."""
import copy
import json
import os
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))
import cv  # noqa: E402

OBRA = {"id": "a", "t": "Obra propia", "y": 2020, "c": 1, "v": "Systems", "ty": "article", "doi": "10.1/x", "au": ["Ana Pérez", "Tomás Veloz"], "oculta": False, "vf": {}}
PAQUETE = {
    "contenido": {
        "perfil": {"nombre": "Tomás Veloz", "rol": ["Role", "Rol"], "bio": ["Manual bio", "Bio a mano"], "email": "x@y.z", "sedes": "VUB",
                   "afiliaciones": [{"o": "UTEM", "r": ["Professor", "Profesor"]}]},
        "ia": {"fijados": []}, "cv": {"incluir": []}, "perfiles": {"perfiles": {"research": {"subs": [{"id": "cot", "t": ["COT en", "COT es"]}]}}},
        "proyectos": {"proyectos": [{"k": ["Grant", "Fondo"], "t": "Proyecto viejo", "o": "X", "y": "2019", "st": "done", "d": ["d", "d"]},
                                    {"k": ["Grant", "Fondo"], "t": "Proyecto nuevo", "o": "X", "y": "2020–2023", "st": "on", "d": ["d", "d"]}]},
        "premios": {"premios": []}, "eventos": {"eventos": []}, "escritos": {"escritos": []}},
    "datos": {
        "publicaciones": {"generado": "2026-12-28", "obras": [
            OBRA, {**OBRA, "id": "b", "t": "Sin autores", "au": []}, {**OBRA, "id": "c", "t": "Oculta", "oculta": True}, {**OBRA, "id": "d", "t": "En <arXiv>", "v": "ArXiv", "c": 2}]},
        "perfil": {"stats": {"cites": 9, "h": 2, "i10": 1}, "orcid": {"educations_detalle": [
            {"org": "U. de Chile", "ciudad": "Santiago", "rol": "B.Sc.", "desde": None, "hasta": None}, {"org": "Sin título", "rol": None}]}},
        "textos": {"bio": {"t": ["AI bio", "Bio con IA"], "fecha": "2026-12-17", "a_mano": False}},
        "actividades": [{"title": "Charla web", "ini": "2024-01", "fin": "2024-01", "kind": ["Talk", "Charla"], "rol": ["Speaker", "Expositor"], "place": "Kioto",
                         "url": "javascript:alert(1)", "a_mano": False, "geo": {"c": ["Kyoto, Japan", "Kioto, Japón"], "de": "GeoNames"}},
                        {"title": "Ya cargada a mano", "ini": "2024", "fin": "2024", "kind": ["Talk", "Charla"], "rol": ["S", "E"], "place": "", "a_mano": True}]}}


class Contenido(unittest.TestCase):
    def setUp(self):
        self.p = copy.deepcopy(PAQUETE)

    def test_solo_obras_en_que_figura_o_confirmadas(self):
        h = cv.construir(self.p, "es")
        self.assertIn("Publicaciones (2)", h)
        self.assertNotIn("Sin autores", h)
        self.assertNotIn("Oculta", h)
        self.p["contenido"]["cv"]["incluir"] = ["b"]
        self.assertIn("Sin autores", cv.construir(self.p, "es"))

    def test_grupos_y_citas(self):
        h = cv.construir(self.p, "es")
        self.assertIn("Artículos en revistas (1)", h)
        self.assertIn("Preprints y repositorios (1)", h)
        self.assertIn("[1 cita]", h)
        self.assertIn("[2 citas]", h)

    def test_idioma_y_texto_fijado(self):
        es, en = cv.construir(self.p, "es"), cv.construir(self.p, "en")
        self.assertIn("Bio con IA", es)
        self.assertIn("AI bio", en)
        self.assertIn("Kyoto, Japan", en)
        self.p["contenido"]["ia"]["fijados"] = ["bio"]
        es = cv.construir(self.p, "es")
        self.assertIn("Bio a mano", es)
        self.assertNotIn("Bio con IA", es)

    def test_sin_notas_sobre_el_sitio(self):
        """Es un currículum: no explica de dónde salen los datos ni cómo se generó."""
        for idioma in cv.IDIOMAS:
            h = cv.construir(self.p, idioma)
            for nota in ("<footer", "<h2><small", "Redactado con IA", "Written with AI", "Información del sitio", "Site information",
                         "Generado autom", "Generated autom", "Datos al", "Data as of"):
                self.assertNotIn(nota, h)

    def test_datos_incompletos_y_repetidos(self):
        h = cv.construir(self.p, "es")
        self.assertNotIn("Sin título", h)
        self.assertNotIn("Ya cargada a mano", h)
        self.assertNotIn("Premios", h)
        self.assertNotIn("None", h)
        self.assertLess(h.index("Proyecto nuevo"), h.index("Proyecto viejo"))

    def test_nada_de_las_fuentes_se_ejecuta(self):
        h = cv.construir(self.p, "es")
        self.assertIn("En &lt;arXiv&gt;", h)
        self.assertNotIn("javascript:", h)

    def test_autores_largos_siempre_lo_muestran(self):
        t = cv.autores({"au": [f"Autor {n}" for n in range(12)] + ["Tomás Veloz"]})
        self.assertTrue(t.endswith("<b>Tomás Veloz</b> et al"))
        self.p["datos"]["publicaciones"]["obras"][0]["au"] = [f"Autor {n}" for n in range(12)] + ["Tomás Veloz"]
        h = cv.construir(self.p, "es")
        self.assertIn("et al. ", h)
        self.assertNotIn("et al..", h)

    def test_sin_nada_cargado_a_mano(self):
        """El CV se arma solo con lo que traen las fuentes; lo que completa una persona es opcional."""
        c, d = self.p["contenido"], self.p["datos"]
        c["perfil"]["afiliaciones"] = []
        for k in ("proyectos", "premios", "eventos", "escritos"):
            c[k][k] = []
        d["perfil"]["afiliaciones"] = [{"n": "VUB", "ciudad": "Brussels", "anios": [2013, 2026]}, {"n": "UDP", "ciudad": "Santiago", "anios": [2017]}]
        d["actividades"] = [{**d["actividades"][0], "title": "Taller organizado", "rol": ["Organizer", "Organizador"]}, d["actividades"][0]]
        d["publicaciones"]["obras"].append({**OBRA, "id": "t", "t": "QUANTUM THEORY", "y": 2015, "ty": "dissertation", "v": "cIRcle (University of British Columbia)"})
        d["perfil"]["orcid"]["educations_detalle"].append({"org": "The University of British Columbia Okanagan", "ciudad": "Kelowna", "rol": "PhD in X"})
        d["antecedentes"] = {"biblio": {"a": {"vol": "28", "num": "7", "pag": "754"}}, "revisiones": [{"revista": "Biosystems", "n": 2, "desde": 2024, "hasta": 2026}],
                             "proyectos": [{"t": "Fondo propio", "o": "ANID", "prog": "Fondecyt Iniciación", "cod": ["11241020"], "ini": 2024, "fin": 2027, "rol": "responsable", "n": 0, "a_mano": False},
                                           {"t": "Ya a mano", "o": "X", "prog": None, "cod": ["1"], "ini": None, "fin": None, "rol": "financia", "n": 2, "a_mano": True}]}
        h = cv.construir(self.p, "es")
        for texto in ("Brussels · 2013–2026", "Santiago · 2017", "<i>Systems</i>, 28(7), 754.", "Tesis: Quantum theory", "Kelowna\u00a0· 2015", "Quantum theory.</span>",
                      "2024–2027", "ANID · Fondecyt Iniciación · N.º 11241020 · en curso", "Investigador responsable", "Revisión por pares", "Biosystems"):
            self.assertIn(texto, h)
        self.assertNotIn("Ya a mano", h)
        self.assertNotIn("<h2>Cargos", h)
        orden = [h.index(f"<h2>{x}") for x in ("Perfil", "Afiliaciones", "Formación", "Publicaciones", "Proyectos", "Charlas", "Servicio")]
        self.assertEqual(orden, sorted(orden))
        self.assertGreater(h.index("Taller organizado"), h.index("<h2>Servicio"))

    def test_con_los_datos_reales(self):
        with open(os.path.join(RAIZ, "datos", "sitio.js"), encoding="utf-8") as f:
            p = json.loads(f.read().split("window.SITIO = ", 1)[1].rstrip().rstrip(";"))
        for idioma in cv.IDIOMAS:
            h = cv.construir(p, idioma)
            self.assertNotIn("None", h)
            self.assertEqual(h.count('class="fila"') > 50, True)


class Generar(unittest.TestCase):
    def generar(self, carpeta, previo, convertir, buscar=lambda: "navegador"):
        return cv.generar(PAQUETE, carpeta, previo, lambda *_: None, convertir, buscar)

    def test_no_se_repite_si_nada_cambio(self):
        hechos = []

        def convertir(pagina, destino, _):
            hechos.append(destino)
            open(destino, "w").close()
        with tempfile.TemporaryDirectory() as d:
            r = self.generar(d, None, convertir)
            self.assertEqual((len(hechos), r["fecha"]), (2, "2026-12-28"))
            self.assertEqual(self.generar(d, r, convertir), r)
            self.assertEqual(len(hechos), 2)
            nuevo = copy.deepcopy(PAQUETE)
            nuevo["datos"]["publicaciones"]["generado"] = "2027-01-04"
            self.assertEqual(cv.generar(nuevo, d, r, lambda *_: None, convertir, lambda: "x")["fecha"], "2027-01-04")
            self.assertEqual(len(hechos), 2)
            os.remove(os.path.join(d, "cv-en.pdf"))
            self.generar(d, r, convertir)
            self.assertEqual(len(hechos), 4)

    def test_si_falla_queda_el_anterior(self):
        def roto(*_):
            raise RuntimeError
        previo = {"fecha": "2026-12-21", "huellas": {}}
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.generar(d, previo, roto), previo)
            self.assertEqual(self.generar(d, previo, roto, lambda: None), previo)
            self.assertEqual(self.generar(d, None, roto), {})


if __name__ == "__main__":
    unittest.main()
