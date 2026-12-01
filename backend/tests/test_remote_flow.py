"""
AutoVision AI - Remote & Integration Flow Test Runner
Wrapper around test_integration_flow.py.
Configurable via AUTOVISION_TEST_URL environment variable.
Defaults to localhost, but can test staging/production endpoints when provided.
"""
import os
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.live_server

CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from test_integration_flow import test_full_integration_flow

if __name__ == "__main__":
    target = os.environ.get("AUTOVISION_TEST_URL", "http://127.0.0.1:8000")
    print(f"Targeting AutoVision instance at: {target}")
    success = test_full_integration_flow(target)
    sys.exit(0 if success else 1)
