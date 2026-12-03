from colorama import Fore, Style, init

from pinkiwosint.core.version import load_local_version

init(autoreset=True)
C = Fore.MAGENTA + Style.BRIGHT
version, _ = load_local_version()

BANNER = rf"""{C}
██████╗ ██╗███╗   ██╗██╗  ██╗██╗██╗    ██╗ ██████╗ ███████╗██╗███╗   ██╗████████╗
██╔══██╗██║████╗  ██║██║ ██╔╝██║██║    ██║██╔═══██╗██╔════╝██║████╗  ██║╚══██╔══╝
██████╔╝██║██╔██╗ ██║█████╔╝ ██║██║ █╗ ██║██║   ██║███████╗██║██╔██╗ ██║   ██║
██╔═══╝ ██║██║╚██╗██║██╔═██╗ ██║██║███╗██║██║   ██║╚════██║██║██║╚██╗██║   ██║
██║     ██║██║ ╚████║██║  ██╗██║╚███╔███╔╝╚██████╔╝███████║██║██║ ╚████║   ██║
╚═╝     ╚═╝╚═╝  ╚═══╝╚═╝  ╚═╝╚═╝ ╚══╝╚══╝  ╚═════╝ ╚══════╝╚═╝╚═╝  ╚═══╝   ╚═╝
{Style.RESET_ALL}""".strip()


def print_banner() -> None:
    print(BANNER)
    print(f"      {C}OSINT email & username{Style.RESET_ALL} — v{version}\n")