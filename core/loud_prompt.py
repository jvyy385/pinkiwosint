import json
import sys

from colorama import Fore, Style

from pinkiwosint.core.helpers import _config_path, load_config

Y, G, C, R, X = Fore.YELLOW, Fore.GREEN, Fore.CYAN, Fore.RED, Style.RESET_ALL


def _remember(show_prompt: bool) -> None:
    cp = _config_path()
    content = load_config()
    content["auto_loud_single_module_prompt"] = show_prompt
    cp.write_text(json.dumps(content, indent=2), encoding="utf-8")


def check_loud_module_permission(site_name: str, target: str) -> bool:
    """True si le module « loud » peut s'exécuter."""
    if not load_config().get("auto_loud_single_module_prompt", True):
        print(f"{Y}[i] '{site_name}' autorisé par préférence enregistrée.{X}")
        return True

    if not sys.stdin.isatty():
        print(f"{Y}[i] '{site_name}' ignoré (session non interactive, utilise --allow-loud).{X}")
        return False

    print(f"\n{Y}[!] MODULE BRUYANT :{X}")
    print(f"    '{site_name}' prévient la cible (e-mail de réinitialisation, etc.).")
    print(f"    En continuant, '{C}{target}{Y}' peut recevoir un e-mail.{X}")

    while True:
        choice = input(f"\n{C}Continuer ? (o/n/j pour ne plus demander) : {X}").strip().lower()
        if choice in ("o", "y"):
            return True
        if choice in ("n",):
            print(f"{Y}[i] '{site_name}' ignoré.{X}")
            return False
        if choice in ("j", "d"):
            _remember(False)
            print(f"{G}[+] Préférence enregistrée.{X}")
            return True
        print(f"{R}[!] Réponds o, n ou j.{X}")