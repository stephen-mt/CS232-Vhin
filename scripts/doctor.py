"""Report development tool versions without reading secrets or changing state."""

import shutil
import subprocess


COMMANDS = {
    "git": ["--version"],
    "python3": ["--version"],
    "uv": ["--version"],
    "java": ["-version"],
    "node": ["--version"],
    "npm": ["--version"],
    "codex": ["--version"],
    "omnigent": ["--version"],
    "docker": ["--version"],
    "buf": ["--version"],
}

for name, arguments in COMMANDS.items():
    executable = shutil.which(name)
    if not executable:
        print(f"MISSING {name}")
        continue
    try:
        result = subprocess.run(
            [executable, *arguments], capture_output=True, text=True, timeout=15
        )
        lines = (result.stdout or result.stderr).strip().splitlines()
        detail = lines[0] if lines else "no version output"
        print(f"{'FOUND' if result.returncode == 0 else 'ERROR'} {name}: {detail}")
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"ERROR {name}: {type(error).__name__}")
print("Inventory only: versions are not compatibility pins or runtime health checks.")
