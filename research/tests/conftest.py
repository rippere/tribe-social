"""Shared test setup.

hook_test_analysis.py pins OpenBLAS to one thread before it imports numpy, because thousands of
small 68 x 68 eigenproblems run about 20x slower multithreaded. A test module that imports numpy
first (test_hook_test_analysis.py does) loads OpenBLAS with its default thread pool and the pin
never takes effect. conftest.py is imported before any test module, so the pin goes here.
"""
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
