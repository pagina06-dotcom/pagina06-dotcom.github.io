"""Pruebas del informe semanal de cambios (decisión 0012). No usan la red.

  python -m unittest discover pruebas
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import informe_semanal as s  # noqa: E402

TOMAS = "A1"


def obra(i, **k):
    return {"id": f"10.1/{i}", "doi": f"10.1/{i}", "oa": f"W{i}", "t": f"Obra número {i}", "y": 2020, "c": 5, "v": "Revista",
            "ty": "article", "fuentes": ["openalex", "orcid"], "oculta": False, "vf": {}, **k}


def registro(i, titulo="Otra", autor=TOMAS, **k):
    return {"id": f"https://openalex.org/W{i}", "title": titulo, "type": "article", "referenced_works": [],
            "authorships": [{"author": {"id": f"https://openalex.org/{autor}"}}], **k}


def perfil(**st):
    return {"generado": "2026-12-14", "stats": {"works": 3, "cites": 100, "h": 5, "i10": 2, **st}}


class Base(unittest.TestCase):
    def informe(self, previas, obras, openalex=None, pp=None, pn=None, corr=None, lineas=None, cp=None, cn=None):
        def buscar(oa):
            r = (openalex or {}).get(oa)
            if isinstance(r, Exception):
                raise r
            return r
        return s.construir("2026-12-21", previas, obras, pp or perfil(), pn or perfil(), corr or {}, lineas or {},
                           TOMAS, buscar, cp, cn)


class Eliminadas(Base):
    def motivo(self, o, openalex=None, quedan=(), **k):
        x = self.informe([o, *quedan], list(quedan), openalex, **k)
        self.assertEqual([e["t"] for e in x["eliminadas"]], [o["t"]])
        return x["eliminadas"][0]["porque"][1]

    def test_excluida_a_mano(self):
        self.assertIn("a mano", self.motivo(obra(1), corr={"obras_excluidas": ["10.1/1"]}))

    def test_oculta_a_mano(self):
        x = self.informe([obra(1)], [obra(1, oculta=True)], lineas={"ocultas": ["10.1/1"]})
        self.assertEqual(x["eliminadas"][0]["porque"][1], "Se ocultó a mano.")

    def test_openalex_unio_dos_versiones(self):
        m = self.motivo(obra(1), {"W1": registro(2)}, [obra(2, t="Versión final")])
        self.assertEqual(m, "OpenAlex unió dos versiones de la misma obra; sigue en la lista «Versión final».")

    def test_duplicado_que_unio_el_recolector(self):
        m = self.motivo(obra(1), None, [obra(2, t="Versión final", absorbe=["W1"])])
        self.assertIn("Era un duplicado: se unió con «Versión final»", m)

    def test_borrada_en_las_dos_fuentes(self):
        self.assertEqual(self.motivo(obra(1)), "OpenAlex eliminó su registro. Ya no está en ORCID.")

    def test_desvinculada_del_perfil(self):
        self.assertIn("ya no la vincula", self.motivo(obra(1, fuentes=["openalex"]), {"W1": registro(1, autor="A9")}))

    def test_solo_orcid(self):
        self.assertEqual(self.motivo(obra(1, oa=None, fuentes=["orcid"])), "Ya no está en ORCID.")

    def test_si_openalex_falla_no_se_inventa(self):
        self.assertIn("no se pudo consultar el motivo", self.motivo(obra(1), {"W1": OSError("sin red")}))


class NuevasYModificadas(Base):
    def test_nueva_reciente_y_antigua(self):
        x = self.informe([obra(1)], [obra(1), obra(2, y=2026), obra(3, y=2014, fuentes=["openalex"])])
        self.assertEqual([o["porque"][1] for o in x["nuevas"]],
                         ["Publicación reciente, nueva en OpenAlex y ORCID.",
                          "No es reciente (es de 2014): apareció ahora en OpenAlex."])

    def test_preprint_que_se_publica_no_es_nueva(self):
        x = self.informe([obra(1, v="arXiv")], [obra(9, oa="W1", t="Obra número 1")])
        self.assertEqual((x["nuevas"], x["eliminadas"]), ([], []))
        self.assertEqual([p[1] for p in x["modificadas"][0]["porque"]],
                         ["DOI: 10.1/1 → 10.1/9", "Publicada en: arXiv → Revista"])

    def test_sale_de_una_fuente_y_se_mantiene(self):
        x = self.informe([obra(1)], [obra(1, fuentes=["openalex"])])
        self.assertEqual(x["eliminadas"], [])
        self.assertIn("Ya no está en ORCID; se mantiene porque sigue en OpenAlex.", x["modificadas"][0]["porque"][0][1])

    def test_otro_nombre_de_la_misma_revista_no_es_cambio(self):
        x = self.informe([obra(1, v="arXiv (Cornell University)")], [obra(1, v="arXiv")])
        self.assertFalse(s.hay_cambios(x))


class Citas(Base):
    CP = {"obras": {"W1": ["W50", "W51"]}, "citantes": {"W50": ["Cita vieja", 2019], "W51": ["Cita que se va", 2018]}}

    def test_quien_la_cita_ahora_y_quien_dejo(self):
        cn = {"obras": {"W1": ["W50", "W60", "W61"]},
              "citantes": {"W50": ["Cita vieja", 2019], "W60": ["Cita nueva A", 2026], "W61": ["Cita nueva B", 2025]}}
        c = self.informe([obra(1, c=2)], [obra(1, c=3)], {"W51": registro(51)}, cp=self.CP, cn=cn)["citas"][0]
        self.assertEqual([x["t"] for x in c["nuevas"]], ["Cita nueva A", "Cita nueva B"])
        self.assertEqual([(x["t"], x["porque"][1]) for x in c["perdidas"]],
                         [("Cita que se va", "OpenAlex ya no encuentra esta obra en su bibliografía.")])

    def test_misma_cita_con_otro_registro_no_cuenta(self):
        cn = {"obras": {"W1": ["W50", "W70"]}, "citantes": {"W50": ["Cita vieja", 2019], "W70": ["Cita que se va", 2018]}}
        c = self.informe([obra(1, c=2)], [obra(1, c=3)], cp=self.CP, cn=cn)["citas"][0]
        self.assertEqual((c["nuevas"], c["perdidas"]), ([], []))
        self.assertIn("sin cambiar la lista", c["porque"][1])

    def test_cita_perdida_por_fusion(self):
        cn = {"obras": {"W1": ["W50"]}, "citantes": {"W50": ["Cita vieja", 2019]}}
        c = self.informe([obra(1, c=2)], [obra(1, c=1)], {"W51": registro(50, "Cita vieja")}, cp=self.CP, cn=cn)["citas"][0]
        self.assertEqual(c["perdidas"][0]["porque"][1], "OpenAlex unió ese registro con «Cita vieja».")

    def test_sin_registro_anterior_se_dice_una_vez(self):
        x = self.informe([obra(1, c=2)], [obra(1, c=3)])
        self.assertTrue(x["sin_citantes"])
        self.assertEqual(s.a_markdown(x).count("No se guardó quién citaba"), 1)


class Cifras(Base):
    def test_i10_dice_que_obras_cruzaron(self):
        x = self.informe([obra(1, c=10)], [obra(1, c=8)], pn=perfil(i10=1))
        self.assertIn("bajaron de 10 citas: «Obra número 1» (10 → 8)", x["cifras"]["i10"]["porque"][1])

    def test_openalex_vuelve_a_vincular_una_obra(self):
        x = self.informe([obra(1, c=30, recuperada="doi")], [obra(1, c=30)], pn=perfil(cites=130, i10=3))
        self.assertEqual(x["cifras"]["cites"]["porque"][1],
                         "En las obras de la lista: +30 por obras que OpenAlex volvió a vincular al perfil (1).")
        self.assertIn("(vuelve al perfil, 30)", x["cifras"]["i10"]["porque"][1])
        self.assertEqual(x["citas"], [])

    def test_avisa_si_la_suma_no_cuadra(self):
        x = self.informe([obra(1, c=5)], [obra(1, c=6)], pn=perfil(cites=120))
        self.assertIn("puede no coincidir", x["cifras"]["cites"]["porque"][1])


class Otros(Base):
    def test_trayectoria(self):
        def con(filas, afs):
            return {**perfil(), "orcid": {"educations_detalle": filas}, "afiliaciones": afs}
        e = {"org": "Universidad X", "rol": "Doctorado", "depto": None, "desde": None, "hasta": None}
        x = self.informe([obra(1)], [obra(1)], pp=con([e], [{"id": "I1", "n": "UTEM", "anios": [2025]}]),
                         pn=con([{**e, "desde": "2010", "hasta": "2015"}], [{"id": "I1", "n": "UTEM", "anios": [2025, 2026]}]))
        self.assertEqual([p[1] for p in x["trayectoria"]],
                         ["Formación, años en ORCID: Doctorado · Universidad X (—–— → 2010–2015)",
                          "Institución, años en OpenAlex: UTEM (+2026)"])

    def test_semana_sin_cambios(self):
        x = self.informe([obra(1)], [obra(1)])
        self.assertFalse(s.hay_cambios(x))
        self.assertIn("Sin cambios desde el 2026-12-14", s.a_markdown(x))

    def test_actividades_encontradas_en_la_web(self):
        x = self.informe([obra(1)], [obra(1)])
        x["actividades"] = [{"t": "Artificial Intuition", "y": 2023, "ini": "2023-10-16", "kind": ["Workshop", "Taller"],
                             "fuente": "clea.research.vub.be", "url": "https://clea.research.vub.be/x"}]
        self.assertTrue(s.hay_cambios(x))
        self.assertIn("- Artificial Intuition (2023-10-16, taller). Fuente: clea.research.vub.be", s.a_markdown(x))

    def test_primera_ejecucion(self):
        self.assertIsNone(s.construir("2026-12-21", [], [obra(1)], None, perfil(), {}, {}, TOMAS, None))

    def test_historial(self):
        x = self.informe([obra(1)], [obra(1)])
        h = s.agregar(s.agregar(None, x), x)  # repetir el mismo día sin cambios no agrega otro
        self.assertEqual(len(h["semanas"]), 1)
        for i in range(40):
            h = s.agregar(h, {**x, "fecha": f"2027-{i}"})
        self.assertEqual((len(h["semanas"]), h["semanas"][0]["fecha"]), (s.MAX_SEMANAS, "2027-39"))

    def test_los_titulos_no_meten_formato_ni_mencionan(self):
        md = s.a_markdown(self.informe([obra(1)], [obra(1), obra(2, t="Hola @alguien [x](http://y) <b>")]))
        self.assertNotIn("@", md)
        self.assertNotIn("](", md)


if __name__ == "__main__":
    unittest.main()
