"""Run assignment1-harness's own compaction tests with the changed copy in place of its compact_messages. In memory only."""
import importlib.util, os, sys
from pathlib import Path
import pytest

HARNESS = Path.home() / "assignment1-harness"
spec = importlib.util.spec_from_file_location("split", Path(__file__).resolve().parent / "copies/split.py")
split = importlib.util.module_from_spec(spec)
spec.loader.exec_module(split)
sys.path.insert(0, str(HARNESS))
os.chdir(HARNESS)
from cs329z_hw1 import adapters
adapters.compact_messages = split.compact_messages
sys.exit(pytest.main(["-p", "no:cacheprovider", "-q", "-m", "not live", "tests/test_compaction.py"]))
