import os

# Establish test mode before importing any application or test modules under pytest
os.environ["TESTING"] = "1"

import pytest

@pytest.fixture(scope="session")
def base_dir(tmp_path_factory):
    """
    Répertoire temporaire pour simuler les datasets
    """
    base = tmp_path_factory.mktemp("data")
    return str(base)
