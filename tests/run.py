"""Run the tests and print to standard output (PowerShell 5 takes anything a
program writes to standard error for a failure).

usage: run.py [test name]...     e.g.  run.py tests.test_media
"""
import sys
import unittest

if __name__ == "__main__":
    loader = unittest.TestLoader()
    names = sys.argv[1:]
    suite = loader.loadTestsFromNames(names) if names else loader.discover("tests", top_level_dir=".")
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=1).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
