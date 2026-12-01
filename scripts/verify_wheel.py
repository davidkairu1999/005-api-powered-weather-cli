"""Create a clean environment, install the built wheel, verify actual commands."""

import os
import subprocess
import venv
from pathlib import Path

root = Path(__file__).resolve().parents[1]
wheels = list((root / "dist").glob("*.whl"))
assert len(wheels) == 1, "Expected exactly one wheel"
environment = root / ".qa" / "wheel-env"
venv.EnvBuilder(with_pip=True, clear=True).create(environment)
python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
subprocess.run(
    [str(python), "-m", "pip", "install", "--no-deps", str(wheels[0])], check=True
)
subprocess.run([str(python), "-m", "pip", "check"], check=True)
subprocess.run(
    [
        str(python),
        "-I",
        "-c",
        "from importlib.metadata import requires; "
        'assert not requires("project100-weather-cli")',
    ],
    check=True,
    cwd=root / ".qa",
)
subprocess.run(
    [str(python), "-I", "-m", "weather_cli", "--help"], check=True, cwd=root / ".qa"
)
subprocess.run(
    [
        str(python),
        "-I",
        str(root / "scripts" / "demo.py"),
        "--cache-dir",
        str(root / ".qa" / "wheel-demo-cache"),
        "--output",
        str(root / ".qa" / "wheel-demo.txt"),
    ],
    check=True,
    cwd=root / ".qa",
)
print(
    "PASS: clean installed wheel, zero runtime dependencies, "
    "both entry points and synthetic offline reports"
)
