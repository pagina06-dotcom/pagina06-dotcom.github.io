"""Pruebas de scripts/ubicaciones.py: qué lugares se ubican en el mapa y cuáles no, sin red."""
import os
import sys
import unittest
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import ubicaciones as ub  # noqa: E402


def c(i, en, es, pais, pob, lat, lon, admin="", tipo="PPL"):
    return {"id": i, "en": en, "es": es, "country": pais, "population": pob, "latitude": lat, "longitude": lon, "admin1": admin, "feature_code": tipo}


CIUDADES = {
    "kioto": [c(1, "Kyoto", "Kioto", "Japan", 1463723, 35.0, 135.8), c(2, "Kioto", "Kioto", "United States", None, 31.2, -90.2)],
    "brussels": [c(3, "Brussels", "Bruselas", "Belgium", 1019022, 50.85, 4.35), c(4, "Brussels", "Brussels", "United States", 1110, 44.7, -87.6)],
    "santiago": [c(5, "Santiago", "Santiago", "Chile", 4837295, -33.5, -70.6), c(6, "Santiago", "Santiago", "Dominican Republic", 1200000, 19.5, -70.7)],
    "sapporo": [c(7, "Sapporo", "Sapporo", "Japan", 1973832, 43.1, 141.4, "Hokkaido"), c(8, "Sapporo-dake", "Sapporo-dake", "Japan", None, 42.9, 141.2, tipo="MT")],
    "villa chica": [c(9, "Villa Chica", "Villa Chica", "Chile", 900, -35.0, -71.0)],
}
OXFORD = {"display_name": "University of Oxford", "display_name_alternatives": ["Oxford University"],
          "geo": {"city": "Oxford", "country": "United Kingdom", "latitude": 51.75, "longitude": -1.26}}
BROOKES = {**OXFORD, "display_name": "Oxford Brookes University", "display_name_alternatives": []}


def pedir(url, cabeceras=None):
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
    if "openalex" in url:
        return {"results": [BROOKES, OXFORD] if "oxford" in q["search"].lower() else []}
    return {"results": [{**r, "name": r[q["language"]]} for r in CIUDADES.get(q["name"].lower(), [])]}


def buscar(lugar):
    return ub.buscar(lugar, pedir, lambda u: u)


class Ubicar(unittest.TestCase):
    def test_ciudad_en_cualquiera_de_los_dos_idiomas(self):
        self.assertEqual(buscar("Kioto"), {"c": ["Kyoto, Japan", "Kioto, Japan"], "ll": [35.0, 135.8], "de": "GeoNames"})
        self.assertEqual(buscar("Room 3B, Brussels")["ll"], [50.85, 4.35])
        self.assertEqual(buscar("Sapporo (Hokkaido, Japan)")["ll"], [43.1, 141.4])

    def test_institucion_con_nombre_exacto(self):
        self.assertEqual(buscar("University of Oxford")["c"], "Oxford, United Kingdom")
        self.assertEqual(buscar("Oxford University")["ll"], [51.75, -1.26])
        self.assertIsNone(buscar("Oxford University Press Institute"))

    def test_nombre_de_varios_lugares_solo_con_el_pais(self):
        self.assertIsNone(buscar("Santiago"))
        self.assertEqual(buscar("Santiago, Chile")["ll"], [-33.5, -70.6])

    def test_pueblo_solo_con_el_pais(self):
        self.assertIsNone(buscar("Villa Chica"))
        self.assertEqual(buscar("Villa Chica, Chile")["ll"], [-35.0, -71.0])

    def test_lo_que_no_es_seguro_queda_sin_punto(self):
        for lugar in ("Auditorio “Enrique González Villanueva” del ICB", "Kioto / Brussels", "Online", "Room 12", ""):
            with self.subTest(lugar):
                self.assertIsNone(buscar(lugar))


class Memoria(unittest.TestCase):
    def test_no_repite_y_reintenta_solo_si_fallo_el_servicio(self):
        acts = [{"place": "Kioto"}, {"place": "Online"}, {"place": ""}, {"place": "Brussels", "geo": None}]
        self.assertEqual(ub.ubicar(acts, pedir, lambda u: u, lambda *_: None), "1 de 4 actividades con punto en el mapa")
        self.assertEqual(["geo" in a for a in acts], [True, True, False, True])

        def caido(*_, **__):
            raise OSError
        acts = [{"place": "Kioto"}]
        ub.ubicar(acts, caido, lambda u: u, lambda *_: None)
        self.assertNotIn("geo", acts[0])


if __name__ == "__main__":
    unittest.main()
