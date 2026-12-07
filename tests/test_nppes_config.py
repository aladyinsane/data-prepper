"""The NPPES config's zip patterns, on made-up names. No real data is read."""

import tempfile
import unittest
import zipfile
from pathlib import Path

from data_prepper.config import load_config
from data_prepper.load import find_files

NPPES = Path(__file__).resolve().parent.parent / "datasets" / "nppes"
TABLES = ("npidata", "othername")


def members(stamp):
    names = []
    for t in ("npidata", "othername", "pl", "endpoint"):
        names += [f"{t}_pfile_{stamp}.csv", f"{t}_pfile_{stamp}_fileheader.csv"]
    return names + ["NPPES_Data_Dissemination_Readme_v.2.pdf"]


class NppesPatterns(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = load_config(NPPES)

    def zip(self, name, stamp):
        with zipfile.ZipFile(self.root / name, "w") as z:
            for m in members(stamp):
                z.writestr(m, "x\n")

    def found(self, table):
        return [(p.name, m) for p, m in find_files(self.config.tables[table], self.root)]

    def test_both_tables_read_the_monthly_zip(self):
        for t in TABLES:
            s = self.config.tables[t].source
            self.assertTrue(s.path.endswith("_V2.zip"), s.path)
            self.assertTrue(s.member, t)

    def test_december_names_match_one_member_each(self):
        z = "NPPES_Data_Dissemination_December_2026_V2.zip"
        self.zip(z, "20050523-20261207")
        for t in TABLES:
            with self.subTest(table=t):
                self.assertEqual(self.found(t), [(z, f"{t}_pfile_20050523-20261207.csv")])

    def test_weekly_zip_and_other_files_are_not_read(self):
        z = "NPPES_Data_Dissemination_November_2026_V2.zip"
        self.zip(z, "20050523-20261102")
        self.zip("NPPES_Data_Dissemination_120126_120726_Weekly_V2.zip", "20261201-20261207")
        self.zip("NPPES_Deactivated_NPI_Report_20261110_V2.zip", "20261110")
        (self.root / "npidata_pfile_20050523-20261102.csv").write_text("x\n")
        for t in TABLES:
            with self.subTest(table=t):
                self.assertEqual(self.found(t), [(z, f"{t}_pfile_20050523-20261102.csv")])


if __name__ == "__main__":
    unittest.main()
