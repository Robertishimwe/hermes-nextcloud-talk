"""Run every offline test module: HERMES_SOURCE=/path/to/hermes python tests/run.py [-k pattern]"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402  (sandbox before any test module)

if __name__ == "__main__":
    try:
        program = unittest.main(module=None, argv=[sys.argv[0], "discover", "-s", str(harness.ROOT / "tests"),
                                                   "-t", str(harness.ROOT / "tests"), "-v", *sys.argv[1:]],
                                exit=False)
    finally:
        from gateway.status import flush_runtime_status
        flush_runtime_status(timeout=5)
        harness.SANDBOX.cleanup()
    sys.exit(not program.result.wasSuccessful())
