import subprocess
import sys


def test_debug_log_rotation(tmp_path):
    script = """
import logging
import sys
from pathlib import Path
from main import configure_logging

configure_logging(Path(sys.argv[1]))
logger = logging.getLogger("core.models")
logger.debug("Before rotation")
logging.getLogger().handlers[0].doRollover()
logger.debug("After rotation")
"""
    directory = tmp_path / "logs"
    subprocess.run([sys.executable, "-c", script, str(directory)], check=True)
    current = (directory / "mySparkles.log").read_text(encoding="utf-8")
    previous = (directory / "mySparkles.log.1").read_text(encoding="utf-8")
    assert "DEBUG" in current and "core.models" in current
    assert "After rotation" in current
    assert "Before rotation" in previous
