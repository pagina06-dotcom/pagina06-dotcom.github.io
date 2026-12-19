"""Pruebas de scripts/actividades_web.py: lo que decide, sin IA ni red, qué actividades se publican."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import actividades_web as aw  # noqa: E402

PAGINA = """CLEA SEMINAR. From absolute theories to creative experiences
By Tomás Veloz, Centre Leo Apostel, Vrije Universiteit Brussel
Friday 17 June 2022, 14:00
Room 3B, Brussels"""
IA = {"tipo": "seminar", "rol": "speaker", "titulo": "From absolute theories to creative experiences", "fecha": "Friday 17 June 2022, 14:00",
      "lugar": "Room 3B, Brussels", "cita": "By Tomás Veloz, Centre Leo Apostel"}
HOY = "2026-12-17"


class Fechas(unittest.TestCase):
    def test_se_entienden(self):
        for texto, espera in {
            "17 June 2022": ("2022-06-17", "2022-06-17"), "June 17th, 2022": ("2022-06-17", "2022-06-17"),
            "June 2-4, 2017": ("2017-06-02", "2017-06-04"), "2 al 4 de junio de 2017": ("2017-06-02", "2017-06-04"),
            "30 June – 2 July 2021": ("2021-06-30", "2021-07-02"), "June 30 to July 2, 2021": ("2021-06-30", "2021-07-02"),
            "December 28, 2021 - January 3, 2022": ("2021-12-28", "2022-01-03"),
            "November 2022": ("2022-11", "2022-11"), "Sept 2025 – June 2026": ("2025-09", "2026-06"), "2024": ("2024", "2024"),
            "2024-2025": ("2024", "2025"), "2022-06-17": ("2022-06-17", "2022-06-17"), "18/01/2024": ("2024-01-18", "2024-01-18"),
            "Friday 17 June 2022 from 14:00 to 16h00": ("2022-06-17", "2022-06-17"),
            "Friday November 25, 2022 from 14:00 until 16:00h": ("2022-11-25", "2022-11-25"), "Mon, Nov 20 2023, 3:10PM": ("2023-11-20", "2023-11-20"), "Miércoles 5 de octubre, 2022, 12 hrs": ("2022-10-05", "2022-10-05"),
        }.items():
            with self.subTest(texto):
                self.assertEqual(aw.leer_fecha(texto), espera)

    def test_las_dudosas_no(self):
        for texto in ("June 17", "Monday June 23", "Monday 17 June 2022", "2025-2019", "next Friday", "", "17 June 2022 sala 4"):
            with self.subTest(texto):
                self.assertIsNone(aw.leer_fecha(texto))

    def test_dia_y_mes_ambiguos(self):
        self.assertEqual(aw.leer_fecha("03/04/2024"), ("2024", "2024"))
        self.assertEqual(aw.leer_fecha("Wednesday 03/04/2024"), ("2024-04-03", "2024-04-03"))

        self.assertEqual(aw.leer_fecha("03/04/2024", dia_primero=True), ("2024-04-03", "2024-04-03"))
        self.assertEqual(aw.leer_fecha("09.11.15, 14:00", dia_primero=True), ("2015-11-09", "2015-11-09"))
        self.assertTrue(aw.dia_va_primero("https://clea.research.vub.be/x"))
        self.assertFalse(aw.dia_va_primero("https://amcs-community.org/x"))

    def test_sin_anio_solo_si_el_dia_de_la_semana_lo_confirma(self):
        self.assertEqual(aw.leer_fecha("viernes 2 de junio", 2017), ("2017-06-02", "2017-06-02"))
        self.assertIsNone(aw.leer_fecha("viernes 2 de junio", 2018))
        self.assertIsNone(aw.leer_fecha("2 de junio", 2017))
        self.assertEqual(aw.publicada("— Nota publicada el 06 de junio de 2017 —"), "2017-06-06")


class Datos(unittest.TestCase):
    def motivo(self, **cambio):
        return aw.revisar({**IA, **cambio}, PAGINA, HOY)[1]

    def test_todo_en_la_pagina(self):
        a, motivo = aw.revisar(IA, PAGINA, HOY)
        self.assertIsNone(motivo)
        self.assertEqual((a["ini"], a["y"], a["place"], a["kind"][1]), ("2022-06-17", 2022, "Room 3B, Brussels", "Seminario"))

    def test_lo_que_no_esta_se_descarta(self):
        self.assertIn("título", self.motivo(titulo="Quantum theories of everything"))
        self.assertIn("cita", self.motivo(cita="Tomás Veloz gave a wonderful talk"))
        self.assertIn("no nombra", self.motivo(cita="Friday 17 June 2022, 14:00"))
        self.assertIn("fecha", self.motivo(fecha="17 June 2023"))
        self.assertIn("tipo", self.motivo(tipo="prize"))
        self.assertIn("título", self.motivo(titulo="Veloz"))

    def test_la_cita_puede_decir_solo_tomas(self):
        p = PAGINA + "\nTomas talked about creative experiences in Brussels."
        self.assertIsNone(aw.revisar({**IA, "cita": "Tomas talked about creative experiences"}, p, HOY)[1])
        self.assertIn("no nombra", aw.revisar({**IA, "cita": "Tomas talked about creative experiences"}, p + "\nTomas Pérez", HOY)[1])

    def test_su_afiliacion_no_es_el_lugar(self):
        p = PAGINA + "\n09 November 2015, Tomas Veloz, University of British Columbia\nHamburg"
        ia = {**IA, "fecha": "09 November 2015", "lugar": "University of British Columbia", "cita": "09 November 2015, Tomas Veloz, University of British Columbia"}
        self.assertEqual(aw.revisar(ia, p, HOY)[0]["place"], "")
        self.assertEqual(aw.revisar({**ia, "lugar": "Hamburg"}, p, HOY)[0]["place"], "Hamburg")

    def test_un_lugar_inventado_queda_vacio(self):
        self.assertEqual(aw.revisar({**IA, "lugar": "Oxford"}, PAGINA, HOY)[0]["place"], "")

    def test_la_fecha_de_la_frase_manda_sobre_la_de_la_noticia(self):
        p = "Review of lectures\nThursday 18/01/2024\nIn January 2024, Tomas Veloz spoke about Quantum and living systems in Oxford."
        ia = {"tipo": "talk", "rol": "speaker", "titulo": "Quantum and living systems", "lugar": "Oxford", "fecha": "Thursday 18/01/2024",
              "cita": "In January 2024, Tomas Veloz spoke about Quantum and living systems"}
        self.assertEqual(aw.revisar(ia, p, HOY)[0]["ini"], "2024-01")
        self.assertIn("otra fecha", aw.revisar({**ia, "cita": ia["cita"].replace("January", "March")}, p.replace("In January", "In March"), HOY)[1])

    def test_la_fecha_de_publicacion_no_sirve(self):
        p = PAGINA + "\n" + aw.PUBLICADA + "2022-06-17"
        self.assertIn("publicación", aw.revisar(IA, p, HOY)[1])
        nota = "Nota publicada el 06 de junio de 2017\nModelos cuánticos fue el tema que dio Tomas Veloz el viernes 2 de junio en la UNAJ"
        ia = {"tipo": "talk", "rol": "speaker", "titulo": "Modelos cuánticos", "lugar": "UNAJ", "fecha": "06 de junio de 2017", "cita": nota.split("\n")[1]}
        self.assertEqual(aw.revisar(ia, nota, HOY)[0]["ini"], "2017-06-02")

    def test_titulos(self):
        self.assertEqual(aw.titulo_limpio("CLEA SEMINAR. From absolute theories"), "From absolute theories")
        self.assertEqual(aw.titulo_limpio("CONSTITUTIONAL AI: THE EVIDENCE FOR SELF-CORRECTING SYSTEMS"), "Constitutional AI: The Evidence for Self-Correcting Systems")
        self.assertEqual(aw.titulo_limpio("Workshop: Harmony"), "Workshop: Harmony")

    def test_titulo_que_es_una_frase_sobre_el(self):
        p = PAGINA + "\nTomas Veloz explained how goals emerge in networks"
        self.assertIn("frase", aw.revisar({**IA, "titulo": "Tomas Veloz explained how goals emerge"}, p, HOY)[1])
        p2 = PAGINA.replace("creative experiences", "creative experiences - by Tomas Veloz")
        self.assertIsNone(aw.revisar({**IA, "titulo": "From absolute theories to creative experiences - by Tomas Veloz"}, p2, HOY)[1])

    def test_anio_del_pie_de_pagina(self):
        p = PAGINA + "\nWorkshops on quantum\n© 2025 DICTA"
        ia = {**IA, "titulo": "Workshops on quantum", "fecha": "2025"}
        self.assertIn("pie de página", aw.revisar(ia, p, HOY)[1])
        self.assertIsNone(aw.revisar(ia, p + "\nWorkshop 2025", HOY)[1])

    def test_titulo_generico(self):
        self.assertIn("título", aw.revisar({**IA, "titulo": "Introduction"}, PAGINA + "\nIntroduction", HOY)[1])

    def test_fecha_fuera_de_rango(self):
        self.assertIn("rango", aw.revisar({**IA, "fecha": "1998"}, PAGINA + "\n1998", HOY)[1])


class Identidad(unittest.TestCase):
    CTX = ["vub", "clea", "leo apostel", "quantum"]

    def test_homonimos(self):
        self.assertTrue(aw.es_el(aw._plano(PAGINA), self.CTX))
        self.assertTrue(aw.es_el("veloz, tomas. clea, vub", self.CTX))
        self.assertFalse(aw.es_el("tomas veloz, abogado, buenos aires", self.CTX))
        self.assertFalse(aw.es_el("tomas veloz juega al futbol. quantum", self.CTX))
        self.assertFalse(aw.es_el("tomas perez y ana veloz, clea, vub", self.CTX))


class Paginas(unittest.TestCase):
    def test_direcciones(self):
        self.assertEqual(aw.huella("https://www.a.org/x/?utm_source=k#b"), aw.huella("http://a.org/x"))
        self.assertNotEqual(aw.huella("https://a.org/x?id=1"), aw.huella("https://a.org/x?id=2"))
        for url, ok in {"https://clea.research.vub.be/x": True, "https://es.linkedin.com/in/x": False, "ftp://a.org/x": False,
                        "http://127.0.0.1/x": False, "http://localhost/x": False, "https://a.org/b.pdf": False, "https://netflix.com/a": True}.items():
            with self.subTest(url):
                self.assertEqual(aw.url_permitida(url, ["linkedin.com", "x.com"]), ok)

    def test_texto(self):
        t = aw.a_texto("<title>T</title><script>no()</script><h1>Hola&nbsp;a</h1><p>to<b>dos</b></p>")
        self.assertEqual(t.split("\n"), ["T", "Hola a", "todos"])


def act(t, ini, fin=None, **k):
    return {"id": aw.huella("https://a.org/" + t), "url": "https://a.org/" + t, "title": t, "ini": ini, "fin": fin or ini, "place": "", **k}


class Duplicados(unittest.TestCase):
    def test_misma_actividad(self):
        a = act("From absolute theories to creative experiences", "2022-06-17")
        self.assertTrue(aw.misma(a, act("From Absolute Theories to Creative Experiences: the many faces", "2022-06")))
        self.assertFalse(aw.misma(a, act("From absolute theories to creative experiences", "2022-11-25")))
        self.assertFalse(aw.misma(a, act("Quantum cognition", "2022-06-17")))

    def test_lo_cargado_a_mano_manda(self):
        mano = [{"title": "Goal-Directedness Workshop", "when": "2024", "y": 2024}]
        mano.append({"title": "UM6P Institute", "when": "Jul 2025 – 2026", "kind": ["Research residency", "Residencia de investigación"]})
        a, b = act("Workshop on goal-directedness in living systems", "2024-05-02"), act("Otra charla distinta", "2024-05-02")
        c = act("Instituto de Estudios Avanzados", "2025", kind=aw.TIPOS["residency"])
        self.assertEqual(aw.repetidas([a, b, c], mano), {a["id"], c["id"]})

    def test_queda_el_mas_detallado_y_no_se_repite(self):
        final, nuevas = aw.unir([], [act("Artificial Intuition", "2024"), act("Artificial Intuition", "2024-03-01")])
        self.assertEqual([a["ini"] for a in final], ["2024-03-01"])
        self.assertEqual(aw.unir(final, [act("Artificial Intuition", "2024-03")])[1], [])

    def test_excluir(self):
        a, b = act("A", "2020"), act("B", "2021")
        self.assertEqual(aw.visibles([a, b], {"excluir": ["https://a.org/A"]}), [b])
        self.assertEqual(aw.visibles([a, b], {"excluir": [b["id"]]}), [a])


class Memoria(unittest.TestCase):
    def test_cuando_se_vuelve_a_mirar(self):
        vistas = []
        antes = aw.bajar
        aw.bajar = lambda u, *a: vistas.append(u)
        try:
            mem = {aw.huella("https://a.org/" + k): {"fecha": f, "r": r} for k, f, r in
                   (("1", "2026-12-01", "sin actividades"), ("2", "2026-11-10", "sin actividades"),
                    ("3", "2026-11-10", "no es sobre él"), ("4", "2026-06-01", "no es sobre él"))}
            aw.actualizar(HOY, {"contexto": []}, None, mem, [], ([], []), ("", ""), "ua", lambda *a: None,
                          [f"https://a.org/{k}" for k in "12345"])
        finally:
            aw.bajar = antes
        self.assertEqual(vistas, ["https://a.org/2", "https://a.org/4", "https://a.org/5"])


class SinServicio(unittest.TestCase):
    CFG = {"nombres": [], "temas": [], "contexto": ["clea", "vub", "leo apostel", "vrije"]}

    def correr(self, pedir):
        previo = {"actividades": [act("Anterior", "2020")]}
        antes = aw.bajar, aw.pedir_gemini
        aw.bajar, aw.pedir_gemini = (lambda *a: PAGINA), pedir
        try:
            return aw.actualizar(HOY, self.CFG, previo, {}, [], (["m"], ["m"]), ("", ""), "ua", lambda *a: None, ["https://a.org/p"])
        finally:
            aw.bajar, aw.pedir_gemini = antes

    def test_sin_gemini_quedan_las_publicadas_y_se_reintenta(self):
        def falla(*a):
            raise aw.SinIA("x")
        final, memoria, nuevas, _ = self.correr(falla)
        self.assertEqual(([a["title"] for a in final], nuevas, memoria), (["Anterior"], [], {}))

    def test_solo_se_publica_lo_confirmado(self):
        for ok, n in ((True, 2), (False, 1)):
            final, memoria, _, _ = self.correr(
                lambda m, texto, esquema, *a, ok=ok: ([{"pagina": 1, **IA}] if esquema is aw.ESQUEMA else [{"n": 1, "ok": ok, "motivo": "", "rol": "organizer", "lugar_ok": True}], "m"))
            self.assertEqual(len(final), n)
            self.assertEqual(len(memoria), 1)
            if ok:
                self.assertEqual(final[0]["rol"], aw.ROLES["organizer"])  # vale el rol que ve el segundo modelo


class Perfil(unittest.TestCase):
    PERFILES = {"research": {"t": ["R", "Investigador"], "subs": [{"id": "cot", "t": ["C", "Teoría de Organizaciones Químicas"], "d": ["", "redes"]}]},
                "inter": {"t": ["I", "Interdisciplinariedad"], "subs": [{"id": "art", "t": ["A", "Arte"], "d": ["", "arte"]}]},
                "free": {"free": True, "t": ["F", "Libre"], "subs": []}}

    def clasificar(self, respuesta, acts):
        antes = aw.pedir_gemini
        aw.pedir_gemini = respuesta
        try:
            return aw.clasificar(acts, self.PERFILES, ["m"], "", lambda *a: None)
        finally:
            aw.pedir_gemini = antes

    def test_solo_codigos_de_la_lista_y_hasta_dos(self):
        r = self.clasificar(lambda *a: ([{"n": 1, "perfiles": ["inter.art", "inventado.x", "research.cot", "inter.art"]},
                                         {"n": 2, "perfiles": ["nada.que.ver"]}], "m"),
                            [act("Música y redes", "2021"), act("Otra", "2020")])
        self.assertEqual((r[0]["s"], r[0]["also"], r[0]["perfil_ia"]), ("inter.art", ["research.cot"], True))
        self.assertEqual((r[1]["s"], r[1]["also"]), (None, []))  # ningún código válido: sin perfil

    def test_el_segundo_es_de_otro_perfil(self):
        perfiles = {**self.PERFILES, "research": {**self.PERFILES["research"], "subs": self.PERFILES["research"]["subs"] + [{"id": "qc", "t": ["Q", "Cognición"], "d": ["", "q"]}]}}
        antes = aw.pedir_gemini
        aw.pedir_gemini = lambda *a: ([{"n": 1, "perfiles": ["research.cot", "research.qc", "inter.art"]}], "m")
        try:
            r = aw.clasificar([act("Redes", "2020")], perfiles, ["m"], "", lambda *a: None)
        finally:
            aw.pedir_gemini = antes
        self.assertEqual((r[0]["s"], r[0]["also"]), ("research.cot", ["inter.art"]))

    def test_lo_ya_clasificado_no_se_vuelve_a_pedir(self):
        pedidos = []
        r = self.clasificar(lambda m, texto, *a: (pedidos.append(texto), ([{"n": 1, "perfiles": ["research.cot"]}], "m"))[1],
                            [{**act("Ya", "2020"), "s": "inter.art", "perfil_ia": True}, act("Nueva", "2021")])
        self.assertEqual(len(pedidos), 1)
        self.assertNotIn("Título: Ya", pedidos[0])
        self.assertEqual((r[0]["s"], r[1]["s"]), ("inter.art", "research.cot"))

    def test_sin_gemini_queda_la_regla_y_se_reintenta(self):
        def falla(*a):
            raise aw.SinIA("x")
        r = self.clasificar(falla, [{**act("Redes", "2020"), "s": "research.cot"}])
        self.assertEqual(r[0]["s"], "research.cot")
        self.assertNotIn("perfil_ia", r[0])

    def test_el_perfil_libre_no_se_ofrece(self):
        self.assertEqual(set(aw.temas_perfiles(self.PERFILES)), {"research.cot", "inter.art"})


if __name__ == "__main__":
    unittest.main()
