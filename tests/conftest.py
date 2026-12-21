import pytest

from core.instances.model import Model
from core.models import Models


@pytest.fixture
def model(tmp_path):
    weights = tmp_path / "model part.gguf"
    weights.touch()
    return Model("First model", [weights], tmp_path / "server.exe", {"--port": 8081})


@pytest.fixture
def manager(model):
    return Models([model])
