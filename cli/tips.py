"""Astuces CLI et recommandations opérationnelles."""

from typing import Sequence

from colorama import Fore, Style

from pinkiwosint.core.result import Result, Status

_BLOCKED = ("403", "429", "waf", "cloudflare", "timed out", "timeout",
            "curl: (28)", "connection closed", "rate limit")


def print_web_app_tip() -> None:
    print(f"\n{Fore.CYAN}{Style.BRIGHT}Astuce :{Style.RESET_ALL} "
          f"exporte en PDF avec -f pdf pour un rapport partageable.\n")


def print_proxy_tip(results: Sequence[Result], has_proxy: bool = False) -> None:
    if has_proxy:
        return
    blocked = sum(
        1 for r in results
        if r.status is Status.ERROR and any(k in str(r.reason or "").lower() for k in _BLOCKED)
    )
    if blocked:
        print(f"\n{Fore.YELLOW}[!] {blocked} site(s) injoignable(s) (403/limite de débit).{Style.RESET_ALL}")
        print(f"    {Fore.CYAN}Relance avec -P/--proxy-file pour obtenir un verdict sur ces sites.{Style.RESET_ALL}")


def print_hudson_remediation_tip() -> None:
    print(f"\n{Fore.YELLOW}[!] Identifiants exposés : change-les.{Style.RESET_ALL}")
    print("    Outils : https://www.hudsonrock.com/free-tools")


def print_loud_skip_tip(skipped: int) -> None:
    if skipped <= 0:
        return
    print(f"  {Fore.CYAN}Ignorés :{Style.RESET_ALL} {skipped}")
    print(f"  {Fore.YELLOW}Ces modules peuvent prévenir la cible ; ajoute --allow-loud pour les inclure.{Style.RESET_ALL}")