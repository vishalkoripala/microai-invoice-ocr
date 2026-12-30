"""Pytest configuration that isolates tests in a temporary storage directory."""
import atexit
import os
import shutil
import tempfile

_TEST_STORAGE_DIR = tempfile.mkdtemp(prefix="microai_pytest_")
os.environ["MICROAI_STORAGE_DIR"] = _TEST_STORAGE_DIR


def _cleanup_test_storage():
    shutil.rmtree(_TEST_STORAGE_DIR, ignore_errors=True)


atexit.register(_cleanup_test_storage)
