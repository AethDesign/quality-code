"""Run the CLI in this process. Starting Python for every call dominated the suite's run time.

Tests that need the real entry point (the project wrapper, its local copy, the installer) still
start a process of their own.
"""
from __future__ import annotations

import contextlib
import io
import subprocess


def run(engine, args) -> subprocess.CompletedProcess:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = engine.main([str(arg) for arg in args])
        except SystemExit as exc:  # argparse rejects unknown options this way
            code = exc.code
    return subprocess.CompletedProcess(args, code, out.getvalue(), err.getvalue())
