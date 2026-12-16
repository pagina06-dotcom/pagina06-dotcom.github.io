"""Pruebas de la protección ante caídas bruscas (decisión 0009). No usan la red.

  python -m unittest discover pruebas
"""
import copy
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
os.environ["GEMINI_API_KEY"] = ""  # las pruebas nunca llaman a Gemini, aunque haya una clave en .env
import actualizar as act  # noqa: E402


def obra(i, **k):
    return {"id": f"10.1/{i}", "t": f"Obra número {i}", "y": 2020, "c": 5, "ty": "article",
            "fuentes": ["openalex"], "oculta": False, "vf": {}, "temas": [], **k}


def perfil(cites=977, h=20, i10=30):
    return {"generado": "2026-11-23", "stats": {"works": 95, "cites": cites, "h": h, "i10": i10}}


class RevisarCambios(unittest.TestCase):
    def setUp(self):
        self.previas = [obra(i) for i in range(95)]

    def claves(self, obras=None, ahora=None, antes=None, corr=None, lineas=None):
        m = act.revisar_cambios(self.previas, self.previas if obras is None else obras, antes or perfil(),
                                ahora or perfil(), corr or {}, lineas or {})
        return [x["k"] for x in m]

    def test_semana_normal_se_publica(self):
        self.assertEqual(self.claves(self.previas + [obra(200)], perfil(cites=990, h=21, i10=31)), [])

    def test_primera_ejecucion_se_publica(self):
        self.assertEqual(act.revisar_cambios([], self.previas, None, perfil(), {}, {}), [])

    def test_citas_en_el_limite(self):
        self.assertEqual(self.claves(ahora=perfil(cites=957)), [])            # -20
        self.assertEqual(self.claves(ahora=perfil(cites=956)), ["cites"])     # -21

    def test_citas_por_porcentaje(self):
        self.assertEqual(self.claves(antes=perfil(cites=100), ahora=perfil(cites=97)), [])
        self.assertEqual(self.claves(antes=perfil(cites=100), ahora=perfil(cites=96)), ["cites"])

    def test_bajan_h_o_i10(self):
        self.assertEqual(self.claves(ahora=perfil(h=19)), ["h"])
        self.assertEqual(self.claves(ahora=perfil(i10=29)), ["i10"])

    def test_cifras_vacias_o_en_cero(self):
        self.assertEqual(self.claves(ahora=perfil(cites=None, h=0, i10=None)), ["cites", "h", "i10"])

    def test_desaparecen_obras(self):
        self.assertEqual(self.claves(self.previas[:93]), [])
        self.assertEqual(self.claves(self.previas[:92]), ["works"])
        self.assertEqual(self.claves([]), ["works"])

    def test_quitar_obras_a_mano_no_es_una_caida(self):
        ids = [o["id"] for o in self.previas[90:]]
        self.assertEqual(self.claves(self.previas[:90], corr={"obras_excluidas": ids}), [])
        ocultas = [dict(o, oculta=o["id"] in ids) for o in self.previas]
        self.assertEqual(self.claves(ocultas, lineas={"ocultas": ids}), [])

    def test_muchas_obras_nuevas(self):
        self.assertEqual(self.claves(self.previas + [obra(i) for i in range(200, 210)]), [])
        self.assertEqual(self.claves(self.previas + [obra(i) for i in range(200, 211)]), ["nuevas"])

    def test_cambiar_de_identificador_no_es_obra_nueva(self):
        self.assertEqual(self.claves([dict(o, id="oa:" + o["id"]) for o in self.previas]), [])


class Retener(unittest.TestCase):
    """main() completo, con las fuentes simuladas: qué archivos cambian y con qué código termina."""

    def correr(self, cites, *args):
        obras = [obra(i) for i in range(20)]
        with tempfile.TemporaryDirectory() as d:
            publicado = {"publicaciones.json": {"generado": "2026-11-23", "obras": obras}, "perfil.json": perfil(),
                         "fuentes.json": {"generado": "2026-11-23", "estado": {"orcid": {"estado": "ok"}}}}
            for f, x in publicado.items():
                act.escribir_json(os.path.join(d, f), x)
            aviso = os.path.join(d, "aviso.md")
            autor = {"cited_by_count": cites, "summary_stats": {"h_index": 20, "i10_index": 30}}
            nuevas = [dict(copy.deepcopy(o), coau=[]) for o in obras]
            with mock.patch.multiple(
                    act, DATOS=d, MEMORIA=os.path.join(d, "busquedas.json"), log=lambda *a: None,
                    orcid_obras=lambda: [], orcid_secciones=dict, openalex_autor=lambda: autor,
                    openalex_obras=lambda: [], unir=lambda *a: (nuevas, 0), recuperar_citas=lambda *a: ([], [], []),
                    verificar=lambda *a: None, revisar_sin_doi=lambda *a: 0), \
                    mock.patch.object(sys, "argv", ["actualizar.py", "--aviso", aviso, *args]):
                codigo = 0
                try:
                    act.main()
                except SystemExit as e:
                    codigo = e.code
            leido = {f: act.leer_json(os.path.join(d, f)) for f in publicado}
            texto = None
            if os.path.exists(aviso):
                with open(aviso, encoding="utf-8") as f:
                    texto = f.read()
            with open(os.path.join(d, "sitio.js"), encoding="utf-8") as f:
                paquete = json.loads(f.read().split("window.SITIO = ", 1)[1].rstrip().rstrip(";"))
        return codigo, publicado, leido, texto, paquete

    def test_caida_se_retiene(self):
        codigo, antes, despues, aviso, paquete = self.correr(941)
        self.assertEqual(codigo, 3)
        self.assertEqual(despues["publicaciones.json"], antes["publicaciones.json"])
        self.assertEqual(despues["perfil.json"], antes["perfil.json"])
        self.assertEqual(despues["fuentes.json"]["estado"], antes["fuentes.json"]["estado"])
        self.assertEqual(despues["fuentes.json"]["retenido"]["motivos"], [{"k": "cites", "antes": 977, "ahora": 941}])
        self.assertEqual(paquete["datos"]["perfil"]["stats"]["cites"], 977)
        self.assertIn("| Citas (OpenAlex) | 977 | 941 |", aviso)

    def test_aceptar_cambios_publica(self):
        codigo, _, despues, aviso, _ = self.correr(941, "--aceptar-cambios")
        self.assertEqual((codigo, despues["perfil.json"]["stats"]["cites"], aviso), (0, 941, None))
        self.assertNotIn("retenido", despues["fuentes.json"])

    def test_semana_normal_publica(self):
        codigo, _, despues, aviso, _ = self.correr(980)
        self.assertEqual((codigo, despues["perfil.json"]["stats"]["cites"], aviso), (0, 980, None))


if __name__ == "__main__":
    unittest.main()
