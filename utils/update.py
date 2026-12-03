import subprocess
import sys


def update_self() -> None:
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--upgrade", "pinkiwosint"], check=False
    )