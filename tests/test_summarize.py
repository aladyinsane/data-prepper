import csv
import json
import unittest
from unittest import mock

from helpers import Case, config, src
from data_prepper import summarize

# Seven rows with totals worked out by hand. Two rows have no county (a null group).
VISITS = (
    "id,county,kind,paid,n,day\n"
    "V1,N,a,10.5,2,2023-01-05\n"
    "V2,N,a,4.5,3,2023-02-01\n"
    "V3,N,b,,1,2023-01-01\n"
    "V4,S,a,7,,2023-03-01\n"
    "V5,,a,3,5,\n"
    "V6,,b,,,\n"
    "V7,S,a,1,2,2023-03-05\n"
)
VCOLS = {"id": {"type": "text"}, "county": {"type": "text"}, "kind": {"type": "text"},
         "paid": {"type": "number"}, "n": {"type": "integer"},
         "day": {"type": "date", "format": "%Y-%m-%d"}}

MEDIAN_SQL = (
    "-- median of paid in each county, with window functions\n"
    "with r as (select county, paid, row_number() over (partition by county order by paid) rn,\n"
    "                  count(*) over (partition by county) n\n"
    "           from visits where paid is not null)\n"
    "select county, avg(paid) as median_paid from r\n"
    "where rn in ((n + 1) / 2, (n + 2) / 2) group by county order by county;\n"
)


def by_county(**kw):
    e = {"table": "visits", "group_by": ["county"], "totals": ["paid", "n"]}
    e.update(kw)
    return e


class SummarizeCase(Case):
    def make(self, summarize_cfg, extra=None, visits=VISITS):
        self.write("visits.csv", visits)
        cfg = config({"visits": {"source": src("visits.csv"), "columns": VCOLS}}, summarize=summarize_cfg)
        cfg.update(extra or {})
        self.write_config(cfg)

    def report(self):
        return json.loads((self.latest_run() / "reports" / "05-summarize.json").read_text(encoding="utf-8"))

    def rows(self, name):
        with open(self.latest_run() / "out" / f"{name}.csv", encoding="utf-8", newline="") as f:
            return list(csv.reader(f))

    def ok(self):
        code, out, err = self.run_cli()
        self.assertEqual((code, err), (0, ""))


class BuiltIn(SummarizeCase):
    def test_counts_and_sums_with_a_null_group(self):
        self.make([by_county()])
        self.ok()
        self.assertEqual(self.rows("visits_by_county"), [
            ["county", "rows", "sum_paid", "sum_n"],
            ["", "2", "3.0", "5"],  # null group first, empty field
            ["N", "3", "15.0", "6"],
            ["S", "2", "8.0", "2"],
        ])
        s = self.report()["summaries"][0]
        self.assertEqual((s["name"], s["file"], s["table_read"], s["groups"], s["checked"]),
                         ("visits_by_county", "out/visits_by_county.csv", "model_visits", 3, True))
        self.assertEqual(s["grand_totals"], {"rows": 7, "sum_paid": 26.0, "sum_n": 13})
        self.assertEqual([c["status"] for c in s["checks"]], ["pass"] * 3)

    def test_two_group_columns_sorted_and_no_totals(self):
        self.make([{"table": "visits", "group_by": ["kind", "county"], "name": "kc"}])
        self.ok()
        self.assertEqual(self.rows("kc"), [["kind", "county", "rows"], ["a", "", "1"], ["a", "N", "2"],
                                           ["a", "S", "2"], ["b", "", "1"], ["b", "N", "1"]])

    def test_default_name(self):
        self.make([{"table": "visits", "group_by": ["county", "kind"]}])
        self.ok()
        self.assertEqual(self.report()["summaries"][0]["name"], "visits_by_county_kind")
        self.assertTrue((self.latest_run() / "out" / "visits_by_county_kind.csv").is_file())

    def test_each_aggregate_ignores_nulls(self):
        aggs = [{"column": "paid", "fn": "avg"}, {"column": "day", "fn": "min"}, {"column": "day", "fn": "max"},
                {"column": "paid", "fn": "count"}, {"column": "kind", "fn": "count_distinct"}]
        self.make([by_county(totals=[], aggregates=aggs, name="agg")])
        self.ok()
        self.assertEqual(self.rows("agg"), [
            ["county", "rows", "avg_paid", "min_day", "max_day", "count_paid", "count_distinct_kind"],
            ["", "2", "3.0", "", "", "1", "2"],  # V6 has no paid and no day
            ["N", "3", "7.5", "2023-01-01", "2023-02-01", "2", "2"],  # V3 has no paid
            ["S", "2", "4.0", "2023-03-01", "2023-03-05", "2", "1"],
        ])
        s = self.report()["summaries"][0]
        self.assertTrue(s["checked"])  # rows still checked; only totals and rows are

    def test_totals_come_before_aggregates_in_the_listed_order(self):
        aggs = [{"column": "n", "fn": "max"}, {"column": "n", "fn": "min"}]
        self.make([by_county(totals=["n"], aggregates=aggs, name="o")])
        self.ok()
        self.assertEqual(self.rows("o")[0], ["county", "rows", "sum_n", "max_n", "min_n"])

    def test_profile(self):
        self.make([by_county()])
        self.ok()
        p = self.report()["profiles"]["visits"]
        self.assertEqual((p["table_read"], p["rows"]), ("model_visits", 7))
        self.assertNotIn("_file", p["columns"])
        self.assertNotIn("_row", p["columns"])
        self.assertIn("seconds", p)
        cols = p["columns"]
        self.assertEqual(cols["kind"], {"count": 7, "nulls": 0, "distinct": 2, "min": "a", "max": "b"})
        self.assertEqual(cols["n"], {"count": 5, "nulls": 2, "distinct": 4, "min": 1, "max": 5})
        self.assertEqual(cols["paid"], {"count": 5, "nulls": 2, "distinct": 5, "min": 1.0, "max": 10.5})
        self.assertEqual(cols["day"], {"count": 5, "nulls": 2, "distinct": 5, "min": "2023-01-01", "max": "2023-03-05"})
        self.assertEqual(cols["county"]["nulls"], 2)

    def test_profile_level_full_is_the_default(self):
        self.make([by_county()])
        self.ok()
        self.assertEqual(self.report()["profile"], "full")

    def test_profile_basic_has_no_distinct_and_the_same_other_values(self):
        self.make([by_county()], {"profile": "full"})
        self.ok()
        full = self.report()["profiles"]["visits"]
        self.make([by_county()], {"profile": "basic"})
        self.ok()
        r = self.report()
        self.assertEqual(r["profile"], "basic")
        basic = r["profiles"]["visits"]
        self.assertEqual((basic["table_read"], basic["rows"]), ("model_visits", 7))
        self.assertEqual(list(basic["columns"]), list(full["columns"]))
        for c, v in full["columns"].items():
            with self.subTest(column=c):
                self.assertEqual(basic["columns"][c], {k: x for k, x in v.items() if k != "distinct"})
        self.assertEqual(list(basic["columns"]["n"]), ["count", "nulls", "min", "max"])

    def test_profile_off_writes_no_profile_and_the_same_summaries(self):
        self.make([by_county()])
        self.ok()
        before = self.report()["summaries"]
        self.make([by_county()], {"profile": "off"})
        self.ok()
        r = self.report()
        self.assertEqual((r["profile"], r["profiles"]), ("off", {}))
        self.assertEqual(self.strip_seconds(r["summaries"]), self.strip_seconds(before))
        self.assertEqual([c["status"] for c in r["summaries"][0]["checks"]], ["pass"] * 3)
        self.assertEqual(self.rows("visits_by_county")[1], ["", "2", "3.0", "5"])

    @staticmethod
    def strip_seconds(summaries):
        return [{k: v for k, v in s.items() if k != "seconds"} for s in summaries]

    def test_failed_check_writes_the_report_and_exits_1(self):
        self.make([by_county()])
        with mock.patch.object(summarize, "close_enough", return_value=False):
            code, out, err = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("FAILED (error)", out)
        s = self.report()["summaries"][0]
        self.assertEqual([c["status"] for c in s["checks"]], ["pass", "fail", "fail"])

    def test_no_summarize_section_still_writes_a_report(self):
        self.make([])
        self.ok()
        self.assertEqual(self.report()["summaries"], [])


class ExactSum(unittest.TestCase):
    def test_running_sum_equals_fsum(self):
        import math
        import random

        rng = random.Random(7)
        values = [rng.uniform(-1, 1) * 10 ** rng.randint(-8, 16) for _ in range(5000)] + [1e16, 1.0, -1e16]
        partials = []
        for v in values:
            summarize.add_exact(partials, v)
        self.assertEqual(math.fsum(partials), math.fsum(values))
        self.assertLess(len(partials), 40)  # bounded, not one entry per value


class SumsCheckScale(SummarizeCase):
    def test_net_zero_column_passes_the_sums_check(self):
        # 0.1 + 0.2 - 0.3 nets to 5.5e-17, not 0. The old check measured against that net total and failed.
        vals = [("a", 0.1), ("b", 0.2), ("c", -0.3), ("a", 1e6), ("b", -1e6)]
        text = "id,county,paid\n" + "".join(f"V{i},{c},{v}\n" for i, (c, v) in enumerate(vals))
        self.write("visits.csv", text)
        cols = {"id": {"type": "text"}, "county": {"type": "text"}, "paid": {"type": "number"}}
        self.write_config(config({"visits": {"source": src("visits.csv"), "columns": cols}},
                                 summarize=[{"table": "visits", "group_by": ["county"], "totals": ["paid"]}]))
        self.ok()
        self.assertEqual([c["status"] for c in self.report()["summaries"][0]["checks"]], ["pass", "pass"])

    def test_big_integers_do_not_overflow_the_check(self):
        # the sum is small but sum(abs()) would overflow int64; integer totals must not read it
        for vals in ([9 * 10 ** 18, -9 * 10 ** 18, 5], [-2 ** 63, 2 ** 63 - 1, 1]):
            text = "id,county,n\n" + "".join(f"V{i},a,{v}\n" for i, v in enumerate(vals))
            self.write("visits.csv", text)
            cols = {"id": {"type": "text"}, "county": {"type": "text"}, "n": {"type": "integer"}}
            self.write_config(config({"visits": {"source": src("visits.csv"), "columns": cols}},
                                     summarize=[{"table": "visits", "group_by": ["county"], "totals": ["n"]}]))
            self.ok()
            self.assertEqual([c["status"] for c in self.report()["summaries"][0]["checks"]], ["pass", "pass"])

    def _overflow_case(self, kind, values, cast=False):
        # values are (county, value); the run must finish and both checks pass.
        # cast=True stores the values as whole numbers; a string is the type to cast to.
        text = "id,county,paid\n" + "".join(f"V{i},{c},{v}\n" for i, (c, v) in enumerate(values))
        self.write("visits.csv", text)
        cols = {"id": {"type": "text"}, "county": {"type": "text"}, "paid": {"type": kind}}
        extra = {}
        if cast:
            to = cast if isinstance(cast, str) else "integer"
            self.write("rules/whole.sql", f"-- kind: transform\n-- store the values as {to}\n"
                       f"select id, county, cast(paid as {to}) as paid from visits;\n")
            extra["model"] = {"visits": ["rules/whole.sql"]}
        self.write_config(config({"visits": {"source": src("visits.csv"), "columns": cols}},
                                 summarize=[{"table": "visits", "group_by": ["county"], "totals": ["paid"]}], **extra))
        self.ok()
        s = self.report()["summaries"][0]
        self.assertEqual([c["status"] for c in s["checks"]], ["pass", "pass"])
        return s["grand_totals"]["sum_paid"], self.rows("visits_by_county")[1:]

    def test_number_column_of_whole_values_does_not_overflow_partway(self):
        big = 9 * 10 ** 18
        total, rows = self._overflow_case("number", [("a", big), ("a", big), ("a", -big)], cast=True)
        self.assertEqual(total, 9e18)
        self.assertEqual(rows, [["a", "3", "9e+18"]])

    def test_integer_column_does_not_overflow_partway(self):
        big = 9 * 10 ** 18
        total, rows = self._overflow_case("integer", [("a", big), ("a", big), ("a", -big)])
        self.assertEqual(total, big)
        self.assertEqual(rows, [["a", "3", str(big)]])

    def test_integer_total_past_int64_is_exact(self):
        big = 9 * 10 ** 18
        total, rows = self._overflow_case("integer", [("a", big), ("a", big), ("b", 1)])
        self.assertEqual(total, 2 * big + 1)
        self.assertEqual(rows, [["a", "2", str(2 * big)], ["b", "1", "1"]])

    def test_integer_groups_fit_but_the_whole_table_overflows_partway(self):
        # each group sum fits; only the check's sum over the whole table overflows partway
        big = 9 * 10 ** 18
        total, rows = self._overflow_case("integer", [("a", big), ("b", big), ("c", -big)])
        self.assertEqual(total, big)
        self.assertEqual(rows, [["a", "1", str(big)], ["b", "1", str(big)], ["c", "1", str(-big)]])

    def test_integer_values_stored_as_text_add_exactly(self):
        # sum() reads whole-number text as integers; the fallback must too (found by the 017 qa-peer)
        v = 9 * 10 ** 18 + 1
        total, rows = self._overflow_case("integer", [("a", v), ("a", v), ("b", 3), ("b", 1)], cast="text")
        self.assertEqual(total, 2 * v + 4)
        self.assertEqual(rows, [["a", "2", str(2 * v)], ["b", "2", "4"]])

    def test_exact_sum_reads_values_as_sum_does(self):
        # each list is one group; ExactSum must give what SQLite's sum() gives, value and type
        # (the odd text cases were found by the 017 qa-peer recheck)
        import sqlite3

        groups = [[" 7 ", "-2", "1.5", "abc", 2], ["abc"], ["abc", 1], ["", " "], [0.5, -0.5, 3], ["\t+4\n", "-1"],
                  ["\x1c5"], ["5\x1f"], ["12abc", "3 4", "1e", "2.5e1x"], ["inf", "nan", "Infinity", "1_000"],
                  ["\u0661\u0662", "12\xa0", "\xa012"], ["0x10", "- 5", "+-1"], [".5", "5."], [b"5"], [b"5", 1], [b"abc"],
                  [0.1] * 10, [1e100, 1.0, -1e100], [1e16, 1.0, 1.0], [2 ** 53 + 1, 0.5], ["1e999", 1],
                  ["9" * 5001], ["9" * 401, 0.5], ["9" * 4300, "9" * 4300], ["9" * 4300, 1], [1e308, 1e308], [1e308, 1e308, -1e308]]
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)  # an unclosed connection warns on stderr in a later test
        con.execute("create table t (g, v)")
        for i, vals in enumerate(groups):
            con.executemany("insert into t values (?, ?)", [(i, v) for v in vals])
        con.create_aggregate("dp_exact_sum", 1, summarize.ExactSum)
        for i, vals in enumerate(groups):
            with self.subTest(vals=vals):
                want, got = con.execute("select sum(v), dp_exact_sum(v) from t where g = ?", (i,)).fetchone()
                self.assertEqual((got, type(got)), (want, type(want)))

    def test_exact_sum_of_nothing_is_null(self):
        agg = summarize.ExactSum()
        agg.step(None)
        self.assertIsNone(agg.finalize())

    def _selftest_with_stages(self, replace):
        import contextlib
        import io
        from data_prepper import selftest

        def only_for_the_passing_merge_dataset(real, mine):
            def fn(run, con, config, data_root):
                if config.dataset != "selftest_merge_pass":
                    return real(run, con, config, data_root)
                return mine(real, run, con, config, data_root)
            return fn

        stages = [(n, name, only_for_the_passing_merge_dataset(fn, replace[n]) if n in replace else fn)
                  for n, name, fn in selftest.run_mod.STAGES]
        out = io.StringIO()
        with mock.patch.object(selftest.run_mod, "STAGES", stages), contextlib.redirect_stdout(out):
            code = selftest.main()
        return code, out.getvalue()

    def test_selftest_names_the_stage_that_raised(self):
        # The label comes from the stage, not the error text: any kind of error inside summarize is a summarize failure.
        import sqlite3

        def raiser(exc):
            def fn(real, *a):
                raise exc
            return fn

        for exc in (ValueError("amt_by_county: SQL error: made up"), OSError("no space left on device"),
                    sqlite3.OperationalError("database or disk is full"), KeyError("bug")):
            with self.subTest(exc=type(exc).__name__):
                code, text = self._selftest_with_stages({5: raiser(exc)})
                self.assertEqual(code, 1)
                self.assertIn("FAIL summarize: run stopped:", text)
                self.assertNotIn("FAIL merge", text)
        code, text = self._selftest_with_stages({4: raiser(OSError("made up"))})
        self.assertEqual(code, 1)
        self.assertIn("FAIL merge: run stopped:", text)
        self.assertNotIn("FAIL summarize", text)

        # the merge report itself fails partway (a value json cannot write): a half-written 04-merge.json is left
        def unwritable_merge_report(real, *a):
            body = real(*a)
            body["joins"][0]["unwritable"] = {1, 2}
            return body

        with self.subTest(case="partial merge report"):
            code, text = self._selftest_with_stages({4: unwritable_merge_report})
            self.assertEqual(code, 1)
            self.assertIn("FAIL merge: run stopped:", text)
            self.assertNotIn("FAIL summarize", text)

    def test_selftest_reports_a_run_that_ends_before_summarize(self):
        # the merge report looks right but the run exits 1 (one more failed error check), so summarize never runs:
        # there is no 05-summarize.json, and that is reported, not a crash
        def merge_with_a_failed_check(real, *a):
            body = real(*a)
            body["joins"][0]["checks"].append({"name": "made up", "severity": "error", "status": "fail", "count": 1})
            return body

        code, text = self._selftest_with_stages({4: merge_with_a_failed_check})
        self.assertEqual(code, 1)
        self.assertIn("FAIL merge", text)
        self.assertIn("the run stopped before summarize", text)
        self.assertIn("SKIP summarize", text)

    def test_number_column_of_big_whole_values_does_not_overflow_the_check(self):
        # a number total whose stored values are all whole integers (a model cast): sum(abs()) would overflow, total(abs()) does not
        text = "id,county,paid" + chr(10) + "".join(f"V{i},a,{v}" + chr(10) for i, v in enumerate([9 * 10 ** 18, -9 * 10 ** 18, 5]))
        self.write("visits.csv", text)
        cols = {"id": {"type": "text"}, "county": {"type": "text"}, "paid": {"type": "number"}}
        self.write("rules/whole.sql", "-- kind: transform" + chr(10) + "-- store the values as whole numbers" + chr(10)
                   + "select id, county, cast(paid as integer) as paid from visits;" + chr(10))
        self.write_config(config({"visits": {"source": src("visits.csv"), "columns": cols}},
                                 model={"visits": ["rules/whole.sql"]},
                                 summarize=[{"table": "visits", "group_by": ["county"], "totals": ["paid"]}]))
        self.ok()
        self.assertEqual([c["status"] for c in self.report()["summaries"][0]["checks"]], ["pass", "pass"])

    def test_a_double_quote_in_a_model_column_name(self):
        # a model rule can make any column name; the profile reads every column of the table
        self.write("visits.csv", "id,county,paid" + chr(10) + "V1,a,2" + chr(10) + "V2,a,3" + chr(10) + "V3,b,4" + chr(10))
        cols = {"id": {"type": "text"}, "county": {"type": "text"}, "paid": {"type": "number"}}
        self.write("rules/quote.sql", "-- kind: transform" + chr(10) + "-- a column with a double quote in its name" + chr(10)
                   + 'select id, county, paid, county as "it""s" from visits;' + chr(10))
        self.write_config(config({"visits": {"source": src("visits.csv"), "columns": cols}},
                                 model={"visits": ["rules/quote.sql"]},
                                 summarize=[{"table": "visits", "group_by": ["county"], "totals": ["paid"]}]))
        self.ok()
        self.assertEqual(self.report()["profiles"]["visits"]["columns"]['it"s']["distinct"], 2)

    def test_smallest_integer_in_a_number_column_does_not_overflow_the_check(self):
        # abs() of the smallest 64-bit integer overflows; the scale reads the value as a float first
        self.write("visits.csv", "id,county,paid" + chr(10) + "V1,a,-9223372036854775808" + chr(10) + "V2,a,3" + chr(10))
        cols = {"id": {"type": "text"}, "county": {"type": "text"}, "paid": {"type": "number"}}
        self.write("rules/whole.sql", "-- kind: transform" + chr(10) + "-- store the values as whole numbers" + chr(10)
                   + "select id, county, cast(paid as integer) as paid from visits;" + chr(10))
        self.write_config(config({"visits": {"source": src("visits.csv"), "columns": cols}},
                                 model={"visits": ["rules/whole.sql"]},
                                 summarize=[{"table": "visits", "group_by": ["county"], "totals": ["paid"]}]))
        self.ok()
        self.assertEqual([c["status"] for c in self.report()["summaries"][0]["checks"]], ["pass", "pass"])

    def test_close_enough_scale(self):
        ce = summarize.close_enough
        self.assertTrue(ce(5.5e-17, 0.0, "number", scale=1e6))  # rounding noise next to big values
        self.assertFalse(ce(1.0, 0.0, "number", scale=1e6))  # a real gap of 1 still fails
        self.assertFalse(ce(5, 6, "integer", scale=1e6))  # integers stay exact
        self.assertFalse(ce(1e-3, 0.0, "number"))  # no scale: falls back to the larger value


class SqlSummary(SummarizeCase):
    def test_median_with_window_functions(self):
        self.write("summaries/median.sql", MEDIAN_SQL)
        self.make([{"name": "median_paid", "sql": "summaries/median.sql"}])
        self.ok()
        self.assertEqual(self.rows("median_paid"), [["county", "median_paid"], ["", "3.0"], ["N", "7.5"], ["S", "4.0"]])
        s = self.report()["summaries"][0]
        self.assertEqual((s["checked"], s["checks"], s["groups"], s["kind"]), (False, [], 3, "sql"))

    def test_median_of_an_odd_group_is_not_the_mean(self):
        self.write("summaries/median.sql", MEDIAN_SQL)
        # X holds 1, 2, 100 (median 2, mean 34.3); Y holds 3 and 5 (median 4)
        rows = ["V1,X,a,1,,", "V2,X,a,2,,", "V3,X,a,100,,", "V4,Y,a,3,,", "V5,Y,a,5,,"]
        visits = chr(10).join(["id,county,kind,paid,n,day"] + rows) + chr(10)
        self.make([{"name": "median_paid", "sql": "summaries/median.sql"}], visits=visits)
        self.ok()
        self.assertEqual(self.rows("median_paid"), [["county", "median_paid"], ["X", "2.0"], ["Y", "4.0"]])

    def test_sql_keeps_the_query_order(self):
        self.write("s.sql", "select county, count(*) as c from visits where county is not null group by county order by county desc;")
        self.make([{"name": "d", "sql": "s.sql"}])
        self.ok()
        self.assertEqual(self.rows("d"), [["county", "c"], ["S", "2"], ["N", "3"]])

    def test_sql_error_is_exit_2_in_one_line(self):
        self.write("s.sql", "select nope from visits")
        self.make([{"name": "bad", "sql": "s.sql"}])
        code, out, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn("bad: SQL error", err)


CLINICS = "clinic,county\nC1,North\nC2,South\n"
V2 = "id,clinic\nV1,C1\nV2,C1\nV3,C2\nV4,C2\nV5,C2\n"


class WhichTable(Case):
    def make(self, with_merge, summarize_cfg):
        self.write("visits.csv", V2)
        self.write("clinics.csv", CLINICS)
        cfg = config({"visits": {"source": src("visits.csv"), "columns": {"id": {"type": "text"}, "clinic": {"type": "text"}}},
                      "clinics": {"source": src("clinics.csv"),
                                  "columns": {"clinic": {"type": "text"}, "county": {"type": "text"}}}},
                     summarize=summarize_cfg)
        if with_merge:
            cfg["merge"] = [{"left": "visits", "right": "clinics", "on": ["clinic"], "expect": "many_to_one",
                             "columns": ["county"]}]
        self.write_config(cfg)

    def summaries(self):
        p = self.latest_run() / "reports" / "05-summarize.json"
        return json.loads(p.read_text(encoding="utf-8"))["summaries"]

    def test_reads_merged_table_when_it_exists(self):
        self.write("s.sql", "select county, count(*) as n from visits group by county order by county;")
        self.make(True, [{"table": "visits", "group_by": ["county"]}, {"name": "viasql", "sql": "s.sql"}])
        code, out, err = self.run_cli()
        self.assertEqual((code, err), (0, ""))
        a, b = self.summaries()
        self.assertEqual(a["table_read"], "merged_visits")
        with open(self.latest_run() / "out" / "visits_by_county.csv", encoding="utf-8", newline="") as f:
            self.assertEqual(list(csv.reader(f)), [["county", "rows"], ["North", "2"], ["South", "3"]])
        with open(self.latest_run() / "out" / "viasql.csv", encoding="utf-8", newline="") as f:
            self.assertEqual(list(csv.reader(f)), [["county", "n"], ["North", "2"], ["South", "3"]])  # the plain name too

    def test_reads_model_table_when_there_is_no_merged_table(self):
        self.make(True, [{"table": "clinics", "group_by": ["county"]}])  # clinics is the right side: no merged_clinics
        code, out, err = self.run_cli()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.summaries()[0]["table_read"], "model_clinics")
        self.assertEqual(self.query("select count(*) from sqlite_master where name = 'merged_clinics'"), [(0,)])

    def test_reads_model_table_when_nothing_is_merged(self):
        self.make(False, [{"table": "visits", "group_by": ["clinic"]}])
        code, out, err = self.run_cli()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.summaries()[0]["table_read"], "model_visits")

    def test_group_by_a_brought_column_needs_the_merge_in_the_config(self):
        self.make(False, [{"table": "visits", "group_by": ["county"]}])
        code, out, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("'county' is not a column of 'visits'", err)


class ConfigErrors(SummarizeCase):
    def bad(self, entries, text):
        self.make(entries)
        code, out, err = self.run_cli()
        self.assertEqual(code, 2, err)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn(text, err)
        self.assertFalse(self.runs.exists())  # before anything runs

    def test_unknown_table(self):
        self.bad([by_county(table="nope")], "summarize[0].table")

    def test_unknown_group_column(self):
        self.bad([by_county(group_by=["nope"])], "'nope' is not a column of 'visits'")

    def test_unknown_total_column(self):
        self.bad([by_county(totals=["nope"])], "'nope' is not a column of 'visits'")

    def test_unknown_aggregate_column(self):
        self.bad([by_county(aggregates=[{"column": "nope", "fn": "min"}])], "'nope' is not a column")

    def test_text_total(self):
        self.bad([by_county(totals=["kind"])], "a total needs integer or number")

    def test_date_total(self):
        self.bad([by_county(totals=["day"])], "a total needs integer or number")

    def test_avg_of_text(self):
        self.bad([by_county(aggregates=[{"column": "kind", "fn": "avg"}])], "avg needs integer or number")

    def test_unknown_fn(self):
        self.bad([by_county(aggregates=[{"column": "paid", "fn": "median"}])], "unknown fn 'median'")

    def test_mixed_kinds(self):
        self.write("s.sql", "select 1")
        self.bad([{"name": "m", "table": "visits", "group_by": ["county"], "sql": "s.sql"}], "cannot also have table")

    def test_sql_file_missing(self):
        self.bad([{"name": "m", "sql": "nope.sql"}], "not found")

    def test_sql_file_outside_the_dataset_folder(self):
        (self.root / "outside.sql").write_text("select 1 as x;", encoding="utf-8")
        self.bad([{"name": "m", "sql": "../outside.sql"}], "outside the dataset folder")
        self.bad([{"name": "m", "sql": str(self.root / "outside.sql")}], "not an absolute path")

    def test_sql_file_is_not_one_select(self):
        self.write("a.sql", "select 1; select 2;")
        self.bad([{"name": "m", "sql": "a.sql"}], "2 statements found")
        self.write("b.sql", "delete from visits;")
        self.bad([{"name": "m", "sql": "b.sql"}], "must be a select")
        self.write("c.sql", "-- only a comment\n")
        self.bad([{"name": "m", "sql": "c.sql"}], "no statement found")

    def test_sql_needs_a_name(self):
        self.write("s.sql", "select 1")
        self.bad([{"sql": "s.sql"}], "summarize[0].name")

    def test_same_name_twice(self):
        self.bad([by_county(), by_county()], "used by another summary")
        self.bad([by_county(name="x"), by_county(name="X")], "used by another summary")

    def test_summary_named_a_windows_device_is_refused(self):
        self.bad([by_county(name="NUL")], "device name Windows reserves")
        self.write("s.sql", "select 1 as x")
        self.bad([{"name": "com1", "sql": "s.sql"}], "summarize[0].name")

    def test_two_output_columns_with_one_name(self):
        self.bad([by_county(totals=["n", "n"])], "two output columns")

    def test_missing_group_by_and_bad_shapes(self):
        self.bad([{"table": "visits"}], "summarize[0].group_by")
        self.bad([by_county(group_by=[])], "at least one")
        self.bad([by_county(extra=1)], "unknown key")
        self.bad([by_county(name="has space")], "not a valid name")


if __name__ == "__main__":
    unittest.main()
