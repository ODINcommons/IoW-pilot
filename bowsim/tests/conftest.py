import os
from pathlib import Path
import pytest

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture(scope="session")
def examples():
    return EXAMPLES
