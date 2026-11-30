import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('bounded', Path(__file__).parent / 'evaluation/bounded.py')
bounded = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bounded)


class BoundedTests(unittest.TestCase):
    def test_cleanup_after_success_failure_and_timeout(self):
        for body, expected in [('pass', 0), ('raise SystemExit(7)', 7), ('import time; time.sleep(20)', 124)]:
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as folder:
                marker = Path(folder) / 'closed'
                cleanup = [sys.executable, '-c', 'from pathlib import Path; import sys; Path(sys.argv[1]).touch()', str(marker)]
                self.assertEqual(bounded.run_bounded([sys.executable, '-c', body], cleanup, .5), expected)
                self.assertTrue(marker.exists())

    def test_cleanup_failure_is_reported_as_failure(self):
        self.assertEqual(bounded.run_bounded([sys.executable, '-c', 'pass'],
            [sys.executable, '-c', 'raise SystemExit(2)'], 1), 125)
