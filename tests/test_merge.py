import json
import sqlite3
import unittest

from helpers import Case, config, src

VISITS = "id,clinic,paid\nV1,C1,10\nV2,C1,5\nV3,C2,7\nV4,C9,1\nV5,,3\nV6,C9,2\n"
CLINICS = "clinic,county,size\nC1,North,big\nC2,South,small\nC3,East,small\n"
VCOLS = {"id": {"type": "text"}, "clinic": {"type": "text"}, "paid": {"type": "number"}}
CCOLS = {"clinic": {"type": "text"}, "county": {"type": "text"}, "size": {"type": "text"}}


def join(**kw):
    j = {"left": "visits", "right": "clinics", "on": ["clinic"], "expect": "many_to_one"}
    j.update(kw)
    return j


class MergeCase(Case):
    def make(self, merge, visits=VISITS, clinics=CLINICS, vcols=VCOLS, ccols=CCOLS, extra_tables=None):
        self.write("visits.csv", visits)
        self.write("clinics.csv", clinics)
        tables = {"visits": {"source": src("visits.csv"), "columns": vcols},
                  "clinics": {"source": src("clinics.csv"), "columns": ccols}}
        tables.update(extra_tables or {})
        self.write_config(config(tables, merge=merge))

    def merge_report(self):
        return json.loads((self.latest_run() / "reports" / "04-merge.json").read_text(encoding="utf-8"))

    def tables(self):
        return {r[0] for r in self.query("select name from sqlite_master where type='table'")}

    def check_status(self, entry):
        return {c["name"].split(": ", 1)[1]: c["status"] for c in entry["checks"]}


class GoodJoins(MergeCase):
    def test_clean_many_to_one(self):
        self.make([join(columns=["county"])])
        code, out, err = self.run_cli()
        self.assertEqual((code, err), (0, ""))
        rows = self.query("select id, clinic, paid, county from merged_visits order by _row")
        self.assertEqual(rows, [("V1", "C1", 10.0, "North"), ("V2", "C1", 5.0, "North"), ("V3", "C2", 7.0, "South"),
                                ("V4", "C9", 1.0, None), ("V5", None, 3.0, None), ("V6", "C9", 2.0, None)])
        e = self.merge_report()["joins"][0]
        self.assertEqual((e["rows_before"], e["rows_after"]), (6, 6))
        self.assertEqual((e["left_rows_matched"], e["left_rows_unmatched"], e["left_rows_null_key"]), (3, 2, 1))
        self.assertEqual(e["match_rate"], 0.5)
        self.assertEqual(e["right_rows_unused"], 1)  # C3
        self.assertEqual(e["unmatched_sample"], [{"key": {"clinic": "C9"}, "rows": 2}])
        self.assertEqual(e["on"], ["clinic"])
        self.assertTrue(all(c["status"] == "pass" for c in e["checks"]))
        self.assertIn("seconds", e)

    def test_only_left_tables_get_merged_table(self):
        self.make([join()])
        self.run_cli()
        t = self.tables()
        self.assertIn("merged_visits", t)
        self.assertNotIn("merged_clinics", t)

    def test_default_columns_skip_on_file_and_row(self):
        self.make([join()])
        self.run_cli()
        cols = [r[1] for r in self.query("pragma table_info(merged_visits)")]
        self.assertEqual(cols, ["_file", "_row", "id", "clinic", "paid", "county", "size"])

    def test_different_column_names(self):
        self.make([join(on={"clinic": "site"}, columns=["county"])],
                  clinics="site,county,size\nC1,North,big\nC2,South,small\n",
                  ccols={"site": {"type": "text"}, "county": {"type": "text"}, "size": {"type": "text"}})
        code, out, err = self.run_cli()
        self.assertEqual((code, err), (0, ""))
        cols = [r[1] for r in self.query("pragma table_info(merged_visits)")]
        self.assertNotIn("site", cols)  # the right side's join column is not brought over
        self.assertEqual(self.query("select county from merged_visits where id = 'V3'"), [("South",)])
        self.assertEqual(self.merge_report()["joins"][0]["on"], {"clinic": "site"})

    def test_two_column_key(self):
        self.make([join(on=["clinic", "yr"], columns=["county"])],
                  visits="id,clinic,yr\nV1,C1,1\nV2,C1,2\nV3,C1,\n",
                  clinics="clinic,yr,county\nC1,1,North\nC1,3,South\n",
                  vcols={"id": {"type": "text"}, "clinic": {"type": "text"}, "yr": {"type": "integer"}},
                  ccols={"clinic": {"type": "text"}, "yr": {"type": "integer"}, "county": {"type": "text"}})
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.query("select id, county from merged_visits order by id"),
                         [("V1", "North"), ("V2", None), ("V3", None)])
        e = self.merge_report()["joins"][0]
        self.assertEqual((e["left_rows_matched"], e["left_rows_unmatched"], e["left_rows_null_key"],
                          e["right_rows_unused"]), (1, 1, 1, 1))

    def test_null_key_on_right_never_matches(self):
        self.make([join(columns=["county"])], clinics="clinic,county,size\nC1,North,big\n,Nowhere,x\n")
        self.assertEqual(self.run_cli()[0], 0)
        e = self.merge_report()["joins"][0]
        self.assertEqual(e["left_rows_null_key"], 1)
        self.assertEqual(self.query("select county from merged_visits where id = 'V5'"), [(None,)])
        self.assertEqual(e["right_rows_unused"], 1)  # the null-key row

    def test_two_joins_on_one_left_table(self):
        self.make([join(columns=["county"]),
                   {"left": "visits", "right": "counties", "on": ["county"], "expect": "many_to_one",
                    "columns": ["region"]}],
                  extra_tables={"counties": {"source": src("counties.csv"),
                                             "columns": {"county": {"type": "text"}, "region": {"type": "text"}}}})
        self.write("counties.csv", "county,region\nNorth,N-region\nSouth,S-region\n")
        code, out, err = self.run_cli()
        self.assertEqual((code, err), (0, ""))
        # the second join reads the county column the first brought over
        self.assertEqual(self.query("select id, county, region from merged_visits order by _row"),
                         [("V1", "North", "N-region"), ("V2", "North", "N-region"), ("V3", "South", "S-region"),
                          ("V4", None, None), ("V5", None, None), ("V6", None, None)])
        j = self.merge_report()["joins"]
        self.assertEqual([x["rows_before"] for x in j], [6, 6])
        # the second join has 3 matched, and 3 left rows with a null county, which never match
        self.assertEqual((j[1]["left_rows_matched"], j[1]["left_rows_null_key"], j[1]["left_rows_unmatched"]), (3, 3, 0))
        self.assertEqual(j[1]["right_rows_unused"], 0)

    def test_one_to_one_passes(self):
        self.make([join(expect="one_to_one", columns=["county"])], visits="id,clinic,paid\nV1,C1,1\nV2,C2,2\n")
        self.assertEqual(self.run_cli()[0], 0)

    def test_match_rate_at_minimum_passes(self):
        self.make([join(min_match_rate=0.5, columns=["county"])])
        self.assertEqual(self.run_cli()[0], 0)

    def test_model_stage_output_is_the_input(self):
        self.write("rules/drop.sql", "-- kind: transform\nselect * from visits where id != 'V1';\n")
        self.make([join(columns=["county"])])
        cfg = json.loads((self.folder / "dataset.json").read_text())
        cfg["model"] = {"visits": ["rules/drop.sql"]}
        self.write_config(cfg)
        self.assertEqual(self.run_cli()[0], 0)
        e = self.merge_report()["joins"][0]
        self.assertEqual((e["rows_before"], e["rows_after"]), (5, 5))
        self.assertEqual(self.query("select count(*) from merged_visits")[0][0], 5)


class FailingJoins(MergeCase):
    def assert_stops(self, status_name, expect_status="fail"):
        code, out, err = self.run_cli()
        self.assertEqual((code, err), (1, ""))
        self.assertNotIn("merged_visits", self.tables())
        self.assertNotIn("_new_merged_visits", self.tables())
        e = self.merge_report()["joins"][0]
        self.assertEqual(self.check_status(e)[status_name], expect_status)
        self.assertIn("FAILED", out)
        return e

    def test_duplicate_on_right(self):
        self.make([join()], clinics="clinic,county,size\nC1,North,a\nC1,Other,b\nC2,South,c\n")
        e = self.assert_stops("right side is unique on clinic")
        self.assertEqual([c["count"] for c in e["checks"] if "right side" in c["name"]], [1])
        self.assertEqual(e["rows_after"], None)
        self.assertEqual(self.check_status(e)["rows after = rows before"], "skipped")

    def test_duplicate_on_left_one_to_one(self):
        self.make([join(expect="one_to_one")])  # V1 and V2 share C1
        self.assert_stops("left side is unique on clinic")

    def test_duplicate_on_left_is_fine_for_many_to_one(self):
        self.make([join()])
        self.assertEqual(self.run_cli()[0], 0)

    def test_null_duplicates_do_not_count(self):
        self.make([join(expect="one_to_one")], visits="id,clinic,paid\nV1,,1\nV2,,2\nV3,C1,3\n",
                  clinics="clinic,county,size\nC1,N,a\n,x,y\n,z,w\n")
        self.assertEqual(self.run_cli()[0], 0)

    def test_integer_key_against_text_key(self):
        self.make([join()], vcols={"id": {"type": "text"}, "clinic": {"type": "integer"}, "paid": {"type": "number"}},
                  visits="id,clinic,paid\nV1,1,1\nV2,2,2\n", clinics="clinic,county,size\n1,N,a\n2,S,b\n")
        e = self.assert_stops("join columns have the same stored type on both sides")
        self.assertEqual(e["type_mismatch"], ["clinic: number vs clinic: text"])

    def test_integer_and_real_count_as_the_same_type(self):
        self.make([join()], vcols={"id": {"type": "text"}, "clinic": {"type": "number"}, "paid": {"type": "number"}},
                  ccols={"clinic": {"type": "integer"}, "county": {"type": "text"}, "size": {"type": "text"}},
                  visits="id,clinic,paid\nV1,1.0,1\nV2,2,2\n", clinics="clinic,county,size\n1,N,a\n2,S,b\n")
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.query("select county from merged_visits order by _row"), [("N",), ("S",)])

    def test_match_rate_under_minimum(self):
        self.make([join(min_match_rate=0.9, columns=["county"])])
        e = self.assert_stops("match rate is at least 0.9")
        self.assertEqual((e["rows_after"], e["match_rate"]), (6, 0.5))  # the join ran, its table was dropped

    def test_rows_after_check_can_fail(self):
        # Right-side uniqueness is checked first, so this check is a backstop. Break the
        # join on purpose (a right side that the check cannot see) to prove it can fail.
        from data_prepper import merge

        real = merge.duplicate_keys
        merge.duplicate_keys = lambda con, table, cols: 0  # blind the guard
        try:
            self.make([join()], clinics="clinic,county,size\nC1,North,a\nC1,Other,b\nC2,South,c\n")
            self.assert_stops("rows after = rows before")
        finally:
            merge.duplicate_keys = real

    def test_failed_join_skips_later_joins_on_same_left_but_not_others(self):
        self.make([join(min_match_rate=0.9, columns=["county"]),
                   join(right="clinics", on=["clinic"], columns=["size"]),
                   {"left": "clinics", "right": "visits", "on": ["clinic"], "expect": "many_to_one",
                    "columns": ["paid"]}])
        code, out, err = self.run_cli()
        self.assertEqual(code, 1)
        j = self.merge_report()["joins"]
        self.assertEqual([x["status"] for x in j], ["failed", "skipped", "failed"])  # 3rd: visits not unique on clinic
        self.assertNotIn("merged_visits", self.tables())


class ConfigErrors(MergeCase):
    def assert_config_error(self, merge, text, **kw):
        self.make(merge, **kw)
        code, out, err = self.run_cli()
        self.assertEqual(code, 2, err)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn(text, err)
        self.assertFalse(self.runs.exists())  # before anything runs

    def test_unknown_left_table(self):
        self.assert_config_error([join(left="nope")], "merge[0].left")

    def test_unknown_right_table(self):
        self.assert_config_error([join(right="nope")], "merge[0].right")

    def test_unknown_left_column(self):
        self.assert_config_error([join(on={"nope": "clinic"})], "'nope' is not a column of 'visits'")

    def test_unknown_right_column(self):
        self.assert_config_error([join(on={"clinic": "nope"})], "'nope' is not a column of 'clinics'")

    def test_note_in_an_on_object_is_ignored(self):
        # chunk 006: a "note" string is ignored anywhere; it used to be read as a column name
        self.make([join(on={"note": "why this key", "clinic": "clinic"}, columns=["county"])])
        code, out, err = self.run_cli()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.merge_report()["joins"][0]["on"], ["clinic"])  # same name both sides

    def test_a_real_note_column_in_an_on_object_is_joined_on(self):
        # if the left table has a column named note, it is a key, not a comment (020 qa-peer blocker)
        visits = "id,clinic,note\nV1,C1,a\nV2,C1,b\n"
        clinics = "clinic,note,county\nC1,a,North\nC1,b,South\n"  # clinic alone repeats; the pair does not
        cols = {"id": {"type": "text"}, "clinic": {"type": "text"}, "note": {"type": "text"}}
        ccols = {"clinic": {"type": "text"}, "note": {"type": "text"}, "county": {"type": "text"}}
        for on in ({"note": "note", "clinic": "clinic"}, {"clinic": "clinic", "note": "note"}):
            with self.subTest(on=on):
                self.make([join(on=on, columns=["county"])], visits=visits, clinics=clinics, vcols=cols, ccols=ccols)
                code, out, err = self.run_cli()
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(sorted(self.merge_report()["joins"][0]["on"]), ["clinic", "note"])
                self.assertEqual(self.query("select id, county from merged_visits order by id"),
                                 [("V1", "North"), ("V2", "South")])

    def test_on_object_with_only_a_note(self):
        self.assert_config_error([join(on={"note": "no key yet"})], "merge[0].on")

    def test_on_object_with_a_value_that_is_not_a_name(self):
        self.assert_config_error([join(on={"clinic": 1})], "merge[0].on")

    def test_unknown_brought_column(self):
        self.assert_config_error([join(columns=["nope"])], "'nope' is not a column of 'clinics'")

    def test_bad_expect(self):
        self.assert_config_error([join(expect="many_to_many")], "merge[0].expect")

    def test_brought_column_already_on_left(self):
        self.assert_config_error([join(columns=["paid", "county"])], "'paid' already exists",
                                 clinics="clinic,paid\nC1,1\n",
                                 ccols={"clinic": {"type": "text"}, "paid": {"type": "number"},
                                        "county": {"type": "text"}})
        self.assert_config_error([join(columns=["clinic"])], "'clinic' already exists")

    def test_default_columns_clash(self):
        self.assert_config_error([join()], "'id' already exists",
                                 clinics="clinic,id\nC1,1\n", ccols={"clinic": {"type": "text"}, "id": {"type": "text"}})

    def test_second_join_clashes_with_first(self):
        self.assert_config_error([join(columns=["county"]), join(columns=["county"])], "'county' already exists")

    def test_bad_min_match_rate(self):
        self.assert_config_error([join(min_match_rate=1.5)], "min_match_rate")
        self.assert_config_error([join(min_match_rate="high")], "min_match_rate")

    def test_bad_shapes(self):
        self.assert_config_error([join(on=[])], "merge[0].on")
        self.assert_config_error([join(on="clinic")], "merge[0].on")
        self.assert_config_error([join(extra=1)], "unknown key")
        self.assert_config_error([{"left": "visits"}], "missing key")

    def test_stage_table_name_clash(self):
        self.assert_config_error([join()], "clashes", extra_tables={
            "merged_visits": {"source": src("visits.csv"), "columns": VCOLS}})


class ModelRuleChangedColumns(MergeCase):
    def test_column_dropped_by_a_rule_is_exit_2(self):
        self.write("rules/drop.sql", "-- kind: transform\nselect id, paid from visits;\n")
        self.make([join(columns=["county"])])
        cfg = json.loads((self.folder / "dataset.json").read_text())
        cfg["model"] = {"visits": ["rules/drop.sql"]}
        self.write_config(cfg)
        code, out, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("column 'clinic' is not in model_visits", err)


if __name__ == "__main__":
    unittest.main()
