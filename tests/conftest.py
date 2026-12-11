"""Load the integration's HA-free modules without running its __init__ (needs Home Assistant)."""
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "custom_components" / "cheapest_fuel"
sys.path.insert(0, str(ROOT / "tools"))

pkg = types.ModuleType("cf")
pkg.__path__ = [str(PKG)]
sys.modules["cf"] = pkg
