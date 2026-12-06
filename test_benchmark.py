import csv
import io
from pathlib import Path
import unittest

import benchmark

FIELDS = ['establishment_id', 'year_filing_for', 'naics_code', 'total_hours_worked',
          'total_dafw_cases', 'total_djtr_cases', 'total_other_cases', 'annual_average_employees']


def source(*rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(FIELDS)
    writer.writerows(row if len(row) == 8 else (*row, 50) for row in rows)
    buf.seek(0)
    return buf


class BenchmarkTests(unittest.TestCase):
    def test_sector_rates_pool_hours_and_ignore_ineligible_submissions(self):
        data = source((1, 2024, 311111, 1000, 1, 1, 1),
                      (2, 2024, 331111, 199000, 0, 2, 0),
                      (3, 2024, 326111, 0, 0, 0, 8),
                      (4, 2024, 621111, 5, 0, 0, 0),
                      (5, 2024, 231111, 1, '', 0, 0))
        rows, audit = benchmark.analyze(data)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0], dict(naics='31–33', sector='Manufacturing',
                                      establishments=2, hours_worked=200000,
                                      cases=5, dart_cases=4, tcr=5.0, dart_rate=4.0,
                                      raw_establishments=2, raw_hours_worked=200000,
                                      raw_cases=5, raw_dart_cases=4, raw_tcr=5.0, raw_dart_rate=4.0))
        self.assertEqual(audit, dict(source_rows=5, outside_sectors=1, invalid_values=1,
                                     zero_hours=1, zero_hours_cases=8, included=2,
                                     flagged_hours_rows=0))

    def test_impossible_employee_hours_are_flagged_and_baseline_retained(self):
        data = source((1, 2024, 311111, 8783, 1, 0, 0, 1),
                      (2, 2024, 331111, 8784, 10, 0, 0, 1),
                      (3, 2024, 331111, 1, 10, 0, 0, 0))
        rows, audit = benchmark.analyze(data)
        row = rows[0]
        self.assertEqual(audit['flagged_hours_rows'], 2)
        self.assertEqual(row['establishments'], 1)
        self.assertEqual(row['hours_worked'], 8783)
        self.assertEqual(row['raw_establishments'], 3)
        self.assertEqual(row['raw_hours_worked'], 17568)
        self.assertAlmostEqual(row['raw_dart_rate'], 200000 * 21 / 17568)

    def test_duplicate_establishments_fail_even_outside_scope(self):
        data = source((1, 2024, 621111, 1, 0, 0, 0), (1, 2024, 231111, 1, 0, 0, 0))
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            benchmark.analyze(data)

    def test_unexpected_year_fails(self):
        with self.assertRaisesRegex(ValueError, 'year'):
            benchmark.analyze(source((1, 2023, 231111, 1, 0, 0, 0)))

    def test_corrupt_cache_does_not_get_replaced(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            lock = benchmark.read_lock()
            path = Path(tmp) / lock['filename']
            path.write_bytes(b'not the source')
            with self.assertRaisesRegex(ValueError, 'Pinned archive mismatch'):
                benchmark.acquire(Path(tmp), lock)
            self.assertEqual(path.read_bytes(), b'not the source')
