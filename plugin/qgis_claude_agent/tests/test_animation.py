"""Pruebas de animation_core (sin QGIS). Ejecutar: python test_animation.py"""
import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import animation_core as core  # noqa: E402
import animation_layout as lay  # noqa: E402

D = dt.date


class TestDates(unittest.TestCase):
    def test_parse_when(self):
        self.assertEqual(core.parse_when(1990), (D(1990, 1, 1), "year"))
        self.assertEqual(core.parse_when("1990"), (D(1990, 1, 1), "year"))
        self.assertEqual(core.parse_when("1990-03"), (D(1990, 3, 1), "month"))
        self.assertEqual(core.parse_when("1990-03-15"), (D(1990, 3, 15), "day"))
        self.assertEqual(core.parse_when("1990-03-15T10:00:00"), (D(1990, 3, 15), "day"))
        self.assertEqual(core.parse_when(2020.0), (D(2020, 1, 1), "year"))
        for bad in ("hoy", "1990-13", "1990-02-30", True, 0):
            with self.assertRaises(core.AnimError):
                core.parse_when(bad)

    def test_add_units(self):
        self.assertEqual(core.add_units(D(2020, 1, 31), 1, "month"), D(2020, 2, 29))
        self.assertEqual(core.add_units(D(2020, 11, 1), 3, "month"), D(2021, 2, 1))
        self.assertEqual(core.add_units(D(2020, 2, 29), 1, "year"), D(2021, 2, 28))
        self.assertEqual(core.add_units(D(2020, 1, 1), -1, "month"), D(2019, 12, 1))

    def test_plan_frames(self):
        f = core.plan_frames(D(1975, 1, 1), D(2030, 1, 1), 5, "year")
        self.assertEqual([t.year for t in f], list(range(1975, 2031, 5)))
        f = core.plan_frames(D(1975, 1, 1), D(1982, 1, 1), 5, "year")
        self.assertEqual([t.year for t in f], [1975, 1980, 1982])  # incluye siempre el final
        f = core.plan_frames(D(2020, 1, 1), D(2020, 4, 1), 1, "month")
        self.assertEqual(len(f), 4)
        with self.assertRaises(core.AnimError):
            core.plan_frames(D(2000, 1, 1), D(1990, 1, 1), 1, "year")
        with self.assertRaises(core.AnimError):
            core.plan_frames(D(1800, 1, 1), D(2030, 1, 1), 1, "year")  # > MAX_FRAMES
        with self.assertRaises(core.AnimError):
            core.plan_frames(D(2000, 1, 1), D(2010, 1, 1), 0, "year")

    def test_labels(self):
        self.assertEqual(core.frame_label(D(1990, 1, 1), "year"), "1990")
        self.assertEqual(core.frame_label(D(1990, 3, 1), "month"), "1990-03")
        self.assertEqual(core.frame_label(D(1990, 3, 5), "day"), "1990-03-05")
        self.assertEqual(core.normalize_unit("anos"), "year")
        with self.assertRaises(core.AnimError):
            core.normalize_unit("siglo")


class TestFilters(unittest.TestCase):
    def test_numeric_cumulative(self):
        self.assertEqual(core.build_filter("numeric", "anio", D(1990, 1, 1), 5, "year", True), '"anio" <= 1990')

    def test_numeric_window(self):
        self.assertEqual(core.build_filter("numeric", "anio", D(1990, 1, 1), 5, "year", False), '"anio" > 1985 AND "anio" <= 1990')

    def test_numeric_needs_year(self):
        with self.assertRaises(core.AnimError):
            core.build_filter("numeric", "anio", D(1990, 1, 1), 1, "month", True)

    def test_date_cumulative_year(self):
        self.assertEqual(core.build_filter("date", "f", D(1990, 1, 1), 1, "year", True), "\"f\" < '1991-01-01'")

    def test_date_window_year(self):
        # paso 5: (1985, 1990] -> [1986-01-01, 1991-01-01)
        self.assertEqual(
            core.build_filter("date", "f", D(1990, 1, 1), 5, "year", False),
            "\"f\" >= '1986-01-01' AND \"f\" < '1991-01-01'",
        )

    def test_date_month_and_day(self):
        self.assertEqual(core.build_filter("date", "f", D(2020, 12, 1), 1, "month", True), "\"f\" < '2021-01-01'")
        self.assertEqual(core.build_filter("date", "f", D(2020, 2, 28), 1, "day", False), "\"f\" >= '2020-02-28' AND \"f\" < '2020-02-29'")

    def test_memory_literals(self):
        self.assertEqual(core.build_filter("date", "f", D(1990, 1, 1), 1, "year", True, memory=True), "\"f\" < to_date('1991-01-01')")
        self.assertEqual(core.build_filter("datetime", "f", D(1990, 1, 1), 1, "year", True, memory=True), "\"f\" < to_datetime('1991-01-01')")
        self.assertEqual(core.build_filter("string", "f", D(1990, 1, 1), 1, "year", True, memory=True), "\"f\" < '1991-01-01'")

    def test_field_quoting(self):
        self.assertIn('"a""b"', core.build_filter("numeric", 'a"b', D(2000, 1, 1), 1, "year", True))

    def test_combine(self):
        self.assertEqual(core.combine_subset("", "x"), "x")
        self.assertEqual(core.combine_subset("a = 1", "x"), "(a = 1) AND (x)")

    def test_semantics_against_sqlite(self):
        """El filtro debe seleccionar justo lo esperado en una base real."""
        import sqlite3

        con = sqlite3.connect(":memory:")
        con.execute("create table t (f text)")
        rows = ["1985-12-31", "1986-01-01", "1990-06-15", "1990-12-31", "1990-12-31T23:59:59", "1991-01-01", "1991-01-02"]
        con.executemany("insert into t values (?)", [(r,) for r in rows])
        cum = core.build_filter("date", "f", D(1990, 1, 1), 5, "year", True)
        got = [r[0] for r in con.execute(f"select f from t where {cum.replace(chr(34), '')} order by f")]
        self.assertEqual(got, rows[:5])
        win = core.build_filter("date", "f", D(1990, 1, 1), 5, "year", False)
        got = [r[0] for r in con.execute(f"select f from t where {win.replace(chr(34), '')} order by f")]
        self.assertEqual(got, rows[1:5])


class TestEpochs(unittest.TestCase):
    def test_ghsl_names(self):
        self.assertEqual(core.epoch_label("GHS_BUILT_S_E2020_GLOBE_R2023A_54009_100_V1_0_R7_C11"), "2020")
        self.assertEqual(core.epoch_label("GHS_BUILT_S_E1975_GLOBE_R2023A_4326_30ss_V1_0"), "1975")
        self.assertEqual(core.epoch_label("construido_1995"), "1995")
        self.assertEqual(core.epoch_label("construido 1995 vs 2000"), None)
        self.assertEqual(core.epoch_label("sin ano"), None)

    def test_sort(self):
        names = ["2020", "1975", "2005", "x"]
        self.assertEqual(sorted(names, key=core.sort_key), ["1975", "2005", "2020", "x"])


class TestSize(unittest.TestCase):
    def test_aspect(self):
        self.assertEqual(core.frame_size(2, 1, 1000, 10), (1000, 500))
        w, h = core.frame_size(1, 10, 1000, 10)
        self.assertLessEqual(h, core.MAX_HEIGHT)
        self.assertEqual(core.frame_size(1, 1, 50, 5)[0], core.MIN_WIDTH)
        with self.assertRaises(core.AnimError):
            core.frame_size(1, 1, 2400, 120)  # memoria
        with self.assertRaises(core.AnimError):
            core.frame_size(0, 1, 800, 5)


class TestAssemble(unittest.TestCase):
    def _frames(self, folder, n=5, size=(320, 200)):
        from PIL import Image, ImageDraw

        paths = []
        for i in range(n):
            im = Image.new("RGB", size, (255, 255, 255))
            d = ImageDraw.Draw(im)
            d.rectangle([10, 10, 10 + 40 * (i + 1), 120], fill=(200, 30 + 40 * i, 30))
            p = os.path.join(folder, f"frame_{i + 1:04d}.png")
            im.save(p)
            paths.append(p)
        return paths

    def test_gif(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            paths = self._frames(tmp)
            out = os.path.join(tmp, "a.gif")
            core.assemble_gif(paths, out, fps=2, loop=True, hold_last_s=2.0)
            with Image.open(out) as g:
                self.assertEqual(g.n_frames, 5)
                self.assertEqual(g.size, (320, 200))
                self.assertEqual(g.info.get("loop"), 0)
                durs = []
                for i in range(g.n_frames):
                    g.seek(i)
                    durs.append(g.info["duration"])
            self.assertEqual(durs[:-1], [500] * 4)
            self.assertEqual(durs[-1], 2000)

    def test_gif_no_loop_and_errors(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            paths = self._frames(tmp, 3)
            out = os.path.join(tmp, "b.gif")
            core.assemble_gif(paths, out, fps=4, loop=False, hold_last_s=0)
            with Image.open(out) as g:
                self.assertNotIn("loop", g.info)
            with self.assertRaises(core.AnimError):
                core.assemble_gif([], out)
            with self.assertRaises(core.AnimError):
                core.assemble_gif(paths, out, fps=0)

    def test_mp4(self):
        ff = core.find_ffmpeg()
        if not ff:
            self.skipTest("ffmpeg no disponible")
        with tempfile.TemporaryDirectory() as tmp:
            self._frames(tmp, 4, size=(321, 201))  # dimensiones impares: debe rellenarse a pares
            out = os.path.join(tmp, "a.mp4")
            core.encode_mp4(tmp, out, fps=2, hold_last_s=1, ffmpeg=ff)
            self.assertGreater(os.path.getsize(out), 1000)

    def test_unique_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "x.gif")
            self.assertEqual(core.unique_path(p), p)
            open(p, "w").close()
            self.assertEqual(core.unique_path(p), os.path.join(tmp, "x_2.gif"))


class TestSeries(unittest.TestCase):
    RECS = [(D(1986, 1, 1), 2.0), (D(1990, 6, 15), 4.0), (D(1990, 12, 31), 6.0), (D(1995, 3, 3), 8.0), (D(2000, 7, 1), 10.0)]
    TIMES = [D(1990, 1, 1), D(1995, 1, 1), D(2000, 1, 1)]

    def test_count_sum_mean_cumulative(self):
        self.assertEqual(core.compute_series(self.RECS, self.TIMES, 5, "year", True, "count"), [3.0, 4.0, 5.0])
        self.assertEqual(core.compute_series(self.RECS, self.TIMES, 5, "year", True, "sum"), [12.0, 20.0, 30.0])
        self.assertEqual(core.compute_series(self.RECS, self.TIMES, 5, "year", True, "mean"), [4.0, 5.0, 6.0])

    def test_window(self):
        # ventana de 5 anos: 1990 -> [1986, 1991) ; 1995 -> [1991, 1996) ; 2000 -> [1996, 2001)
        self.assertEqual(core.compute_series(self.RECS, self.TIMES, 5, "year", False, "count"), [3.0, 1.0, 1.0])
        self.assertEqual(core.compute_series(self.RECS, self.TIMES, 5, "year", False, "mean"), [4.0, 8.0, 10.0])

    def test_empty_mean_and_nulls(self):
        out = core.compute_series([(D(2000, 1, 1), 1.0), (None, 5.0), (D(2001, 1, 1), None)], [D(1990, 1, 1)], 1, "year", True, "mean")
        self.assertEqual(out, [None])

    def test_matches_filter_semantics(self):
        """compute_series y build_filter deben contar lo mismo (misma semantica)."""
        import sqlite3

        con = sqlite3.connect(":memory:")
        con.execute("create table t (f text)")
        recs = [(D(1980 + i, 1 + i % 12, 1 + i % 27), 1.0) for i in range(40)]
        con.executemany("insert into t values (?)", [(d.isoformat(),) for d, _ in recs])
        times = core.plan_frames(D(1980, 1, 1), D(2019, 1, 1), 3, "year")
        for cum in (True, False):
            series = core.compute_series(recs, times, 3, "year", cum, "count")
            for t, v in zip(times, series):
                flt = core.build_filter("date", "f", t, 3, "year", cum).replace('"', "")
                self.assertEqual(con.execute(f"select count(*) from t where {flt}").fetchone()[0], int(v), (t, cum))

    def test_agg_names(self):
        self.assertEqual(core.normalize_agg("area_km2"), "sum")
        with self.assertRaises(core.AnimError):
            core.normalize_agg("mediana")

    def test_scale(self):
        self.assertEqual(core.scale_series([1.0, None, 3.0], 2), [2.0, None, 6.0])


class TestExplicit(unittest.TestCase):
    def test_by_position(self):
        out = core.align_explicit({"series": [{"name": "a", "values": [1, 2, 3]}]}, ["1990", "1995", "2000"])
        self.assertEqual(out[0]["values"], [1.0, 2.0, 3.0])

    def test_by_labels_partial(self):
        data = {"labels": [1990, 2000], "series": [{"name": "a", "values": [5, 9]}]}
        out = core.align_explicit(data, ["1990", "1995", "2000"])
        self.assertEqual(out[0]["values"], [5.0, None, 9.0])

    def test_errors(self):
        with self.assertRaises(core.AnimError):
            core.align_explicit({"series": [{"name": "a", "values": [1, 2]}]}, ["1990", "1995", "2000"])
        with self.assertRaises(core.AnimError):
            core.align_explicit({"labels": ["x"], "series": [{"name": "a", "values": [1]}]}, ["1990"])
        with self.assertRaises(core.AnimError):
            core.align_explicit({}, ["1990"])
        with self.assertRaises(core.AnimError):
            core.align_explicit({"series": [{"name": "a", "values": ["x"]}]}, ["1990"])


class TestLayoutSizes(unittest.TestCase):
    def test_parse_aspect(self):
        self.assertAlmostEqual(core.parse_aspect("16:9"), 16 / 9)
        self.assertIsNone(core.parse_aspect("auto"))
        self.assertAlmostEqual(core.parse_aspect("1:1"), 1.0)
        with self.assertRaises(core.AnimError):
            core.parse_aspect("ancho")

    def test_map_layout(self):
        s = core.layout_sizes("map", 1000, 0.5, 10)
        self.assertEqual(s["map"], (1000, 500))
        self.assertEqual(s["total"], (1000, 500))
        self.assertIsNone(s["panel"])

    def test_right_with_aspect(self):
        s = core.layout_sizes("chart_right", 1280, 0.62, 12, aspect=16 / 9)
        self.assertEqual(s["total"], (1280, 720))
        px, py, pw, ph = s["panel"]
        self.assertEqual((py, ph), (0, 720))
        self.assertEqual(s["map"][0] + pw, 1280)

    def test_bottom_without_aspect(self):
        s = core.layout_sizes("chart_bottom", 1000, 0.5, 10)
        self.assertEqual(s["map"], (1000, 500))
        self.assertEqual(s["panel"][0:2], (0, 500))
        self.assertEqual(s["total"][1], 500 + s["panel"][3])

    def test_tall_extent_is_clamped(self):
        s = core.layout_sizes("chart_right", 2000, 5.0, 5)
        self.assertLessEqual(s["total"][1], core.MAX_HEIGHT)

    def test_errors(self):
        with self.assertRaises(core.AnimError):
            core.layout_sizes("cuadro", 1000, 0.5, 5)
        with self.assertRaises(core.AnimError):
            core.layout_sizes("chart_right", 1000, 0.5, 5, ratio=0.9)
        with self.assertRaises(core.AnimError):
            core.layout_sizes("chart_right", 2400, 0.5625, 120)  # memoria
        with self.assertRaises(core.AnimError):
            core.layout_sizes("chart_right", 200, 0.5, 5, aspect=16 / 9)  # panel/mapa diminutos


class TestLayoutModule(unittest.TestCase):
    def test_helpers(self):
        self.assertEqual(lay.nice_ticks(0, 400, 4), [0, 100, 200, 300, 400])
        self.assertEqual(lay.nice_ticks(0, 401, 4), [0, 200, 400, 600])
        t = lay.nice_ticks(0, 0.93, 4)
        self.assertGreaterEqual(t[-1], 0.93)
        self.assertEqual(lay.nice_scale_length(5300), 5000)
        self.assertEqual(lay.nice_scale_length(900), 500)
        self.assertEqual(lay.nice_scale_length(0), 0)
        self.assertEqual(lay.format_distance(500), "500 m")
        self.assertEqual(lay.format_distance(5000), "5 km")
        self.assertEqual(lay.format_value(1234.5, 1, "km2"), "1,234.5 km2")
        self.assertEqual(lay.format_value(None), "-")
        self.assertEqual(lay.auto_decimals([1, 2, 3]), 0)
        self.assertEqual(lay.auto_decimals([0.5, 3.25]), 2)
        self.assertEqual(lay.auto_decimals([12.5, 40.2]), 1)
        self.assertEqual(lay.auto_decimals([250.5, 400.2]), 0)
        self.assertEqual(lay.compact_number(12500), "12.5k")

    def _cfg(self, layout="chart_right", kind="line", theme="light", n_series=1, title="Titulo largo de prueba para envolver"):
        from PIL import Image

        labels = [str(y) for y in range(1975, 2031, 5)]
        series = [{"name": f"S{j}", "values": [float(10 * (i + 1) * (j + 1)) for i in range(len(labels))]} for j in range(n_series)]
        chart = lay.prepare_chart({"kind": kind, "series": series, "unit": "km2", "show_counter": n_series == 1}, labels, "2025")
        sz = core.layout_sizes(layout, 960, 0.6, len(labels), 16 / 9)
        cfg = dict(theme=theme, orientation="right" if layout == "chart_right" else "bottom", labels=labels, chart=chart,
                   projected_idx=chart["projected_idx"], title=title, subtitle="sub", source="Fuente: prueba",
                   map_size=sz["map"], total=sz["total"], panel=sz["panel"], legend_img=Image.new("RGBA", (80, 40), (255, 255, 255, 230)),
                   scale_bar={"m_per_px": 40.0}, north_arrow=True)
        return cfg, sz, labels

    def test_prepare_chart(self):
        c = lay.prepare_chart({"series": [{"name": "a", "values": [1.5, 2.5, None]}]}, ["a", "b", "c"], "b")
        self.assertEqual(c["projected_idx"], 1)
        self.assertEqual(c["decimals"], 2)
        self.assertIsNone(lay.prepare_chart(None, [], None))

    def test_compose_all_layouts(self):
        from PIL import Image, ImageChops

        for layout in ("chart_right", "chart_bottom"):
            for kind in ("line", "area", "bar"):
                for theme in ("light", "dark"):
                    cfg, sz, labels = self._cfg(layout, kind, theme)
                    comp = lay.Composer(cfg)
                    m = Image.new("RGB", sz["map"], (230, 235, 240))
                    a = comp.compose(m, 0)
                    b = comp.compose(m, len(labels) - 1)
                    self.assertEqual(a.size, sz["total"])
                    self.assertIsNotNone(ImageChops.difference(a, b).getbbox(), (layout, kind, theme))  # el panel cambia

    def test_multi_series_and_no_data(self):
        from PIL import Image

        cfg, sz, labels = self._cfg(n_series=3)
        comp = lay.Composer(cfg)
        comp.compose(Image.new("RGB", sz["map"]), 4)
        cfg["chart"]["series"] = [{"name": "x", "values": [None] * len(labels)}]
        lay.Composer(cfg).compose(Image.new("RGB", sz["map"]), 2)

    def test_map_only_overlays_and_wrong_size(self):
        from PIL import Image

        sz = core.layout_sizes("map", 600, 0.5, 5)
        cfg = dict(theme="light", map_size=sz["map"], total=sz["total"], panel=None, labels=["a"], scale_bar={"m_per_px": 10.0},
                   north_arrow=True, source_on_map="Fuente: prueba")
        comp = lay.Composer(cfg)
        out = comp.compose(Image.new("RGB", (300, 150), (200, 200, 200)), 0)  # se reescala al tamano del mapa
        self.assertEqual(out.size, sz["total"])

    def test_panel_requires_content(self):
        cfg, sz, labels = self._cfg()
        cfg["chart"] = None
        cfg["title"] = ""
        with self.assertRaises(lay.LayoutError):
            lay.Composer(cfg)


if __name__ == "__main__":
    unittest.main(verbosity=2)
