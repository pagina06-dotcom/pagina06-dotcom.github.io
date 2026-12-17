"""Textos con IA: los filtros que deciden si una frase se publica y qué pasa cuando Gemini falla. Sin red."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import textos_ia as ia  # noqa: E402

PERFIL = {"orcid": {"educations_detalle": [{"rol": "B.Sc. in Physics", "org": "Universidad de Chile", "ciudad": "Santiago", "pais": "CL"}],
                    "employments_detalle": [{"org": "Vrije Universiteit Brussel", "ciudad": "Brussels", "pais": "BE"},
                                            {"org": "Universidad tecnologica metropolitana", "ciudad": "Santiago", "pais": "CL",
                                             "depto": "Matematicas"}]},
          "afiliaciones": [{"n": "Universidad Tecnológica Metropolitana", "ciudad": "Santiago", "pais": "Chile", "anios": [2023, 2026]}]}
OBRAS = [{"t": "Reaction networks and resilience", "y": 2022, "c": 9, "linea": "cot", "temas": ["Origins of Life"]},
         {"t": "Obra oculta", "y": 2020, "c": 99, "linea": "cot", "oculta": True}]
LINEAS = [{"id": "cot", "t": ["Chemical Organization Theory", "Teoría de Organizaciones Químicas"]}]
PERFILES = {"perfiles": {"research": {"subs": LINEAS}}}
CONFIG = {"modelos": {"redactar": ["a"], "verificar": ["b"]}}
DS = ia.datos(PERFIL, OBRAS, LINEAS, [], 1)


def revisar(frase, *citados):
    return ia.revisar_frase(frase, list(citados), DS, "es")


class Datos(unittest.TestCase):
    def test_nombres_en_el_idioma_del_texto_y_bien_escritos(self):
        d = dict(DS)
        self.assertIn("Bruselas, Bélgica", d["C1"])
        self.assertIn("Universidad Tecnológica Metropolitana", d["C2"])
        self.assertIn("Matemáticas", d["C2"])
        self.assertIn("Brussels, Belgium", dict(ia.datos(PERFIL, OBRAS, LINEAS, [], 0))["C1"])

    def test_las_obras_ocultas_no_se_usan(self):
        self.assertNotIn("Obra oculta", str(DS))

    def test_la_huella_cambia_solo_con_los_datos_del_texto(self):
        otro = {**PERFIL, "orcid": {**PERFIL["orcid"], "educations_detalle": []}}
        ds2 = ia.datos(otro, OBRAS, LINEAS, [], 1)
        self.assertEqual(ia.huella("linea.cot", DS), ia.huella("linea.cot", ds2))
        self.assertNotEqual(ia.huella("bio", DS), ia.huella("bio", ds2))

    def test_los_cargos_cargados_a_mano_llegan_solo_a_la_biografia(self):
        ds = ia.datos(PERFIL, OBRAS, LINEAS, [{"o": "UTEM", "r": ["Professor", "Profesor"]}], 1)
        self.assertIn(("D1", "Cargo actual: Profesor, UTEM"), ia.datos_de("bio", ds))
        for t in ia.TEXTOS:
            if t != "bio":
                self.assertEqual(ia.huella(t, ds), ia.huella(t, DS))


class Filtro(unittest.TestCase):
    def test_acepta_lo_que_esta_en_los_datos(self):
        self.assertIsNone(revisar("Tomás Veloz es licenciado en física por la Universidad de Chile.", "E1"))
        self.assertIsNone(revisar("Está vinculado a la Vrije Universiteit Brussel, en Bruselas.", "C1"))

    def test_rechaza_cargos_que_los_datos_no_dicen(self):
        for f in ("Es profesor en la Universidad Tecnológica Metropolitana.", "Dirige un grupo en la Universidad Tecnológica Metropolitana."):
            self.assertIn("cargo", revisar(f, "C2"))

    def test_acepta_el_cargo_si_el_dato_lo_dice(self):
        ds = [("C1", "Vínculo actual en ORCID: UTEM. Cargo: Profesor")]
        self.assertIsNone(ia.revisar_frase("Es profesor en la UTEM.", ["C1"], ds, "es"))

    def test_rechaza_anios_cifras_y_nombres_ajenos(self):
        self.assertIn("2021", revisar("Publica con esa afiliación desde 2021.", "A1"))
        self.assertIn("Harvard", revisar("Estudió física en Harvard.", "E1"))
        self.assertIn("Vrije", revisar("Está vinculado a la Vrije Universiteit Brussel.", "E1"))  # existe, pero citó otro dato

    def test_rechaza_elogios_y_citas_falsas(self):
        self.assertIn("elogio", revisar("Es un destacado físico de la Universidad de Chile.", "E1"))
        self.assertIn("no existen", revisar("Estudió física.", "E7"))
        self.assertIn("ningún dato", revisar("Estudió física."))


class Actualizar(unittest.TestCase):
    """Gemini se reemplaza por una función: «a» redacta y «b» verifica."""

    def correr(self, frase, previos=None, veredicto=True, config=CONFIG, todos=False):
        self.pedidos = []

        def falso(modelos, texto, esquema, clave, log, temperatura=0.3):
            self.pedidos.append(modelos[0])
            if modelos == ["b"]:
                n = texto.count("\nFRASE ")
                return [{"n": i, "ok": veredicto, "motivo": "no se desprende"} for i in range(n)], "b"
            return [{"id": t, "frases": [{"f": frase, "datos": ["L:cot"]}]} for t in ia.TEXTOS], "a"

        with mock.patch.object(ia, "pedir_gemini", falso), \
                mock.patch.object(ia, "TEXTOS", {"linea.cot": ia.TEXTOS["linea.cot"]}):
            return ia.actualizar("2026-12-15", PERFIL, OBRAS, PERFILES, {}, config, previos, "clave", lambda *a: None, todos)

    def test_publica_con_respaldo_y_no_repite_si_los_datos_son_los_mismos(self):
        d, cambian, _ = self.correr("Estudio de sistemas químicos.")
        self.assertEqual(d["textos"]["linea.cot"]["t"], ["Estudio de sistemas químicos."] * 2)
        self.assertTrue(d["textos"]["linea.cot"]["respaldo"]["es"][0]["datos"][0].startswith("Línea de investigación"))
        self.assertEqual(len(cambian), 1)
        d2, cambian, _ = self.correr("Otra cosa.", d)
        self.assertEqual((d2["textos"], cambian, self.pedidos), (d["textos"], [], []))

    def test_se_puede_pedir_que_reescriba_todo(self):
        d, _, _ = self.correr("Estudio de sistemas químicos.")
        d2, cambian, _ = self.correr("Otra descripción.", d, todos=True)
        self.assertEqual(d2["textos"]["linea.cot"]["t"], ["Otra descripción."] * 2)
        self.assertIn("Se pidió", cambian[0]["porque"][1])

    def test_si_no_pasa_los_filtros_queda_el_anterior(self):
        previo = {"textos": {"linea.cot": {"t": ["old", "anterior"], "huella": {"en": "x", "es": "x"}}}}
        for frase, veredicto in (("Estudio fundado en Harvard.", True), ("Estudio de sistemas.", False)):
            d, cambian, resumen = self.correr(frase, previo, veredicto)
            self.assertEqual(d["textos"]["linea.cot"]["t"], ["old", "anterior"])
            self.assertEqual(cambian, [])
            self.assertIn("no pasaron", resumen)

    def test_un_texto_fijado_no_se_genera(self):
        d, _, _ = self.correr("Estudio.", None, True, {**CONFIG, "fijados": ["linea.cot"]})
        self.assertEqual((d["textos"], self.pedidos), ({}, []))


if __name__ == "__main__":
    unittest.main()
