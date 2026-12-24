import io
import unittest
import urllib.error
from unittest.mock import patch

from scripts import build_yield_curve_site as site


class TreasuryFetchTests(unittest.TestCase):
    def test_xml_success_does_not_use_csv(self):
        xml = b"""<feed xmlns="http://www.w3.org/2005/Atom"
            xmlns:m="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata"
            xmlns:d="http://schemas.microsoft.com/ado/2007/08/dataservices">
            <entry><content><m:properties><d:NEW_DATE>2026-11-30T00:00:00</d:NEW_DATE>
            <d:BC_1MONTH>4.28</d:BC_1MONTH></m:properties></content></entry></feed>"""
        with patch.object(site.urllib.request, "urlopen", return_value=io.BytesIO(xml)) as urlopen:
            rows = site.fetch_year(2026)
        self.assertEqual(rows[0]["date"], "2026-11-30")
        self.assertEqual(rows[0]["rates"], [4.28] + [None] * 12)
        self.assertEqual(urlopen.call_count, 1)

    def test_404_uses_csv_and_maps_columns_by_name(self):
        csv = (
            b"Date,30 Yr,20 Yr,10 Yr,7 Yr,5 Yr,3 Yr,2 Yr,1 Yr,6 Mo,4 Mo,"
            b"3 Mo,2 Mo,1 Mo,1.5 Month\n"
            b"11/30/2026,5.31,5.35,4.93,4.83,4.76,4.74,4.74,4.64,4.50,"
            b"4.40,4.32,N/A,4.28,4.29\n"
        )
        error = urllib.error.HTTPError("url", 404, "Not Found", {}, None)
        with patch.object(site.urllib.request, "urlopen", side_effect=[error, io.BytesIO(csv)]) as urlopen:
            rows = site.fetch_year(2026)
        self.assertEqual(rows, [{
            "date": "2026-11-30",
            "rates": [4.28, None, 4.32, 4.40, 4.50, 4.64, 4.74, 4.74,
                      4.76, 4.83, 4.93, 5.35, 5.31],
        }])
        self.assertEqual(urlopen.call_args_list[1].args[0].full_url, site.CSV_DATA_URL.format(year=2026))

    def test_non_404_errors_are_not_hidden(self):
        error = urllib.error.HTTPError("url", 500, "Server Error", {}, None)
        with patch.object(site.urllib.request, "urlopen", side_effect=error) as urlopen:
            with self.assertRaises(urllib.error.HTTPError):
                site.fetch_year(2026)
        self.assertEqual(urlopen.call_count, 1)

    def test_csv_rejects_unexpected_header_and_year(self):
        columns = ["Date"] + [
            f"{label[:-1]} {'Mo' if label.endswith('M') else 'Yr'}"
            for label, _ in site.MATURITIES
        ]
        for payload in [
            b"<html>not a CSV feed</html>",
            (",".join(columns) + "\n12/31/2025," + ",".join(["1"] * 13)).encode(),
        ]:
            with self.subTest(payload=payload):
                with patch.object(site.urllib.request, "urlopen", return_value=io.BytesIO(payload)):
                    with self.assertRaises(ValueError):
                        site.fetch_year_csv(2026)


if __name__ == "__main__":
    unittest.main()
