import argparse
import json
import os
import sys
import tempfile
import time
from dataclasses import replace
from itertools import islice

from colorama import Fore, Style

from pinkiwosint.cli.banner import print_banner
from pinkiwosint.cli.tips import print_hudson_remediation_tip, print_loud_skip_tip, print_proxy_tip, print_web_app_tip
from pinkiwosint.core import formatter, limits
from pinkiwosint.core.email_orchestrator import (
    run_email_category_batch,
    run_email_full_batch,
    run_email_module_batch,
    set_email_concurrency,
)
from pinkiwosint.core.helpers import (
    EMAIL_DOMAIN_SCOPES,
    ScanConfig,
    find_category,
    find_module,
    get_proxy_count,
    get_site_name,
    is_loud,
    is_valid_email,
    load_categories,
    load_modules,
    parse_email_domain_scopes,
    set_global_timeout,
    set_proxy_manager,
)
from pinkiwosint.core.loud_prompt import check_loud_module_permission
from pinkiwosint.core.orchestrator import run_user_category, run_user_full, run_user_module, set_concurrency
from pinkiwosint.core.output_path import export_path_for_target
from pinkiwosint.core.patterns import count_patterns, expand_patterns_random
from pinkiwosint.core.result import Result, Status
from pinkiwosint.core.terminal import strip_terminal_controls
from pinkiwosint.core.version import load_local_version
from pinkiwosint.utils.update import update_self
from pinkiwosint.utils.updater_logic import check_for_updates

try:
    from pinkiwosint.core.cross_scan import (
        DEFAULT_DEPTH, DEFAULT_SWEEP, EMAIL_CHOICES, LINK_CHOICES,
        CrossScanConfig, run_cross_scan,
    )
    HAS_CROSS = True
except ImportError:
    HAS_CROSS = False

try:
    from pinkiwosint.core.hudson import run_hudson_scan
    HAS_HUDSON = True
except ImportError:
    HAS_HUDSON = False

R, G, C, Y, X = Fore.RED, Fore.GREEN, Fore.CYAN, Fore.YELLOW, Style.RESET_ALL
MAX_PERMUTATIONS = 100


def _typed(check):
    def convert(text):
        try:
            return check(text)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(str(exc)) from exc

    convert.__name__ = check.__name__.removeprefix("check_")
    return convert


def _names(value) -> tuple:
    if not value:
        return ()
    raw = ",".join(value) if isinstance(value, list) else value
    return tuple(n.strip() for n in raw.split(",") if n.strip())


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pinkiwosint", description="Scan de pseudonymes ou d'e-mails sur de nombreux sites.")
    g = p.add_mutually_exclusive_group()
    g.add_argument("-u", "--username", help="Pseudonyme à scanner")
    g.add_argument("-e", "--email", help="E-mail à scanner")
    g.add_argument("-uf", "--username-file", help="Fichier de pseudonymes (un par ligne)")
    g.add_argument("-ef", "--email-file", help="Fichier d'e-mails (un par ligne)")
    p.add_argument("-c", "--category", nargs="+", help="Catégories à scanner (virgules acceptées)")
    p.add_argument("-m", "--module", nargs="+", help="Modules précis à scanner (virgules acceptées)")
    p.add_argument("-lu", "--list-user", action="store_true", help="Lister les modules pseudonyme")
    p.add_argument("-le", "--list-email", action="store_true", help="Lister les modules e-mail")
    p.add_argument("--list-email-domains", action="store_true", help="Lister les scopes de domaines")
    p.add_argument("--email-domains", help="Générer des e-mails depuis un pseudonyme")
    p.add_argument("-v", "--verbose", action="store_true", help="Afficher les URLs")
    p.add_argument("--all", action="store_true", help="Afficher aussi les non trouvés")
    p.add_argument("-s", "--stop", type=_typed(limits.check_stop), default=MAX_PERMUTATIONS, help="Limite de permutations")
    p.add_argument("-t", "--timeout", type=_typed(limits.check_timeout), help="Timeout par requête (s)")
    p.add_argument("-C", "--concurrency", type=_typed(limits.check_concurrency), help="Requêtes simultanées")
    p.add_argument("-d", "--delay", type=_typed(limits.check_delay), default=0, help="Pause entre cibles (s)")
    p.add_argument("-f", "--format", choices=["csv", "json", "pdf"], help="Format d'export")
    p.add_argument("--no-pdf-media", action="store_true", help="Pas de photos dans le PDF")
    p.add_argument("-o", "--output", help="Fichier de sortie")
    p.add_argument("-P", "--proxy-file", help="Fichier de proxys (un par ligne)")
    p.add_argument("--validate-proxies", action="store_true", help="Tester les proxys avant scan")
    p.add_argument("--allow-loud", action="store_true", help="Autoriser les sites qui préviennent la cible")
    p.add_argument("--no-nsfw", action="store_true", help="Exclure les sites adultes")
    if HAS_CROSS:
        p.add_argument("--cross-scan", action="store_true", help="Pivoter sur les liens et e-mails trouvés")
        p.add_argument("--cross-links", choices=list(LINK_CHOICES), default="all")
        p.add_argument("--cross-emails", choices=list(EMAIL_CHOICES), default="verified")
        p.add_argument("--cross-depth", type=_typed(limits.check_cross_depth), default=DEFAULT_DEPTH)
        p.add_argument("--cross-sweep", type=_typed(limits.check_cross_sweep), default=DEFAULT_SWEEP)
    p.add_argument("-U", "--update", action="store_true", help="Mettre à jour l'outil")
    if HAS_HUDSON:
        p.add_argument("--hudson", "--hudson-scan", action="store_true", dest="hudson_scan",
                       help="Chercher une compromission via Hudson Rock")
    p.add_argument("--version", action="store_true", help="Afficher la version")
    return p


def list_modules(is_email: bool, no_nsfw: bool) -> None:
    label = "E-mail" if is_email else "Pseudonyme"
    total = 0
    for name, path in sorted(load_categories(is_email, no_nsfw).items()):
        modules = sorted(load_modules(path), key=lambda m: get_site_name(m).lower())
        total += len(modules)
        print(f"\n{Fore.MAGENTA}== {name.upper()} ({len(modules)}) =={Style.RESET_ALL}")
        for module in modules:
            site = get_site_name(module)
            mark = f" {R}(bruyant){X}" if is_loud(site, is_email) else ""
            print(f"  - {site}{mark}")
    print(f"\n{total} modules {label.lower()}")


def main() -> None:
    if "--only-found" in sys.argv:
        print(f"{Y}[!] --only-found est obsolète : c'est désormais le comportement par défaut.{X}")
        sys.exit(1)

    args = build_parser().parse_args()

    if args.timeout is not None:
        set_global_timeout(args.timeout)
    if args.concurrency is not None:
        set_concurrency(args.concurrency)
        set_email_concurrency(args.concurrency)

    if args.update:
        update_self()
        print(f"{G}[+] Mise à jour lancée. Redémarre l'outil.{X}")
        sys.exit(0)
    if args.version:
        version, _ = load_local_version()
        print(f"pinkiwosint {G}{version}{X}")
        sys.exit(0)
    if args.list_email_domains:
        print("\nScopes de domaines :")
        for scope, domains in sorted(EMAIL_DOMAIN_SCOPES.items()):
            print(f"  - {scope}: {', '.join(domains)}")
        return
    if args.list_user or args.list_email:
        list_modules(args.list_email, args.no_nsfw)
        return
    if not (args.username or args.email or args.username_file or args.email_file):
        build_parser().print_help()
        return
    if args.email_domains and (args.email or args.email_file):
        print(f"{R}[x] --email-domains n'accepte que des pseudonymes.{X}")
        sys.exit(1)

    domains: tuple = ()
    if args.email_domains:
        try:
            domains = parse_email_domain_scopes(args.email_domains)
        except ValueError as exc:
            print(f"{R}[x] {exc}{X}")
            sys.exit(1)

    if args.output and not args.format:
        suffix = os.path.splitext(args.output)[1].lower().lstrip(".")
        if suffix in ("json", "csv", "pdf"):
            args.format = suffix
        else:
            print(f"{R}[x] Indique -f (json, csv, pdf).{X}")
            sys.exit(1)

    if args.proxy_file:
        try:
            if args.validate_proxies:
                from pinkiwosint.core.helpers import ProxyManager, validate_proxies

                candidates = ProxyManager(args.proxy_file).proxies
                print(f"{C}[*] Test de {len(candidates)} proxys...{X}")
                working = validate_proxies(candidates)
                if not working:
                    print(f"{R}[x] Aucun proxy joignable.{X}")
                    sys.exit(1)
                set_proxy_manager(proxies=working)
                print(f"{G}[+] {get_proxy_count()} proxys retenus.{X}")
            else:
                set_proxy_manager(args.proxy_file)
                print(f"{G}[+] {get_proxy_count()} proxys chargés.{X}")
        except Exception as exc:
            print(f"{R}[x] Proxys : {exc}{X}")
            sys.exit(1)

    check_for_updates()
    print_banner()

    if args.email_file or args.username_file:
        path = args.email_file or args.username_file
        try:
            lines = [l.strip() for l in open(path, encoding="utf-8") if l.strip() and not l.startswith("#")]
        except OSError as exc:
            print(f"{R}[x] {exc}{X}")
            sys.exit(1)
        if args.email_file:
            targets_found = [e for e in lines if is_valid_email(e)]
            is_email = True
        else:
            targets_found = lines
            is_email = bool(domains)
        if not targets_found:
            print(f"{R}[x] Aucune cible exploitable.{X}")
            sys.exit(1)
        print(f"{C}[+] {len(targets_found)} cible(s) chargée(s).{X}")
    else:
        is_email = args.email is not None or bool(domains)
        if args.email and not is_valid_email(args.email):
            print(f"{R}[x] E-mail invalide.{X}")
            sys.exit(1)
        targets_found = [args.username or args.email]

    targets: list[str] = []
    for base in targets_found:
        variants = list(islice(expand_patterns_random(base), args.stop))
        targets.extend([f"{v}@{d}" for v in variants for d in domains] if domains else variants)
        if len(variants) > 1:
            print(f"{C}[+] {len(variants)} permutations sur {count_patterns(base)}{X}")

    if domains:
        targets = [t for t in targets if is_valid_email(t)]
        if not targets:
            print(f"{R}[x] Aucun e-mail généré valide.{X}")
            sys.exit(1)

    show_all = args.all or (args.module and len(_names(args.module)) <= 10)
    config = ScanConfig(allow_loud=args.allow_loud, show_all=bool(show_all),
                        no_nsfw=args.no_nsfw, verbose=args.verbose, timeout=args.timeout)

    modules, categories = [], []
    if args.hudson_scan:
        if args.module or args.category or args.cross_scan:
            print(f"{R}[x] --hudson s'utilise seul.{X}")
            sys.exit(1)
    elif args.module:
        for name in _names(args.module):
            found = find_module(name.replace(".", "_"), is_email, args.no_nsfw)
            if not found:
                print(f"{R}[x] Module '{name}' introuvable.{X}")
                sys.exit(1)
            modules.extend(found)
    elif args.category:
        table = load_categories(is_email, args.no_nsfw)
        for name in _names(args.category):
            if name not in table:
                print(f"{R}[x] Catégorie '{name}' introuvable.{X}")
                sys.exit(1)
            categories.append(table[name])

    results: list[Result] = []
    for index, target in enumerate(targets):
        if index and args.delay:
            time.sleep(args.delay)
        print(f"\n{Fore.CYAN}Vérification : {strip_terminal_controls(target)}{Style.RESET_ALL}")

        if args.hudson_scan:
            run_hudson_scan(target, is_email)
            continue

        batch: list[Result] = []
        if args.module:
            runner = run_email_module_batch if is_email else run_user_module
            to_run = []
            for module in modules:
                site = get_site_name(module)
                if not config.allow_loud and is_loud(site, is_email):
                    if check_loud_module_permission(site, target):
                        batch.extend(runner(module, target, replace(config, allow_loud=True)))
                    else:
                        batch.append(Result.skipped().update(
                            site_name=site, username=target,
                            category=find_category(module) or "Inconnu", is_email=is_email))
                else:
                    to_run.append(module)
            if to_run:
                batch.extend(runner(to_run, target, config))
        elif args.category:
            runner = run_email_category_batch if is_email else run_user_category
            for path in categories:
                batch.extend(runner(path, target, config))
        else:
            batch.extend((run_email_full_batch if is_email else run_user_full)(target, config))

        if args.cross_scan and HAS_CROSS:
            batch.extend(run_cross_scan(batch, config, CrossScanConfig(
                links=args.cross_links, emails=args.cross_emails,
                sweep=args.cross_sweep, depth=args.cross_depth,
                modules=_names(args.module), categories=_names(args.category))))

        for result in batch:
            result.seed_target = target
        results.extend(batch)

    if args.hudson_scan:
        sys.exit(0)

    export(results, args, is_email, targets_found)

    hits = sum(1 for r in results if r.is_found())
    skipped = sum(1 for r in results if r.status is Status.SKIPPED)
    if not config.show_all and not hits and not skipped:
        print(f"\n{R}[x] Aucun résultat.{X}")
    else:
        print(f"\n{C}[i] Terminé. Trouvés :{X} {hits}")
        print_loud_skip_tip(skipped)
    print_proxy_tip(results, bool(args.proxy_file))
    print_web_app_tip()


def export(results: list[Result], args, is_email: bool, targets_found: list[str]) -> None:
    if not (args.output or args.format):
        return
    ext = "pdf" if (args.format == "pdf" or (args.output or "").lower().endswith(".pdf")) else args.format

    per_target: dict[str, list[Result]] = {}
    for result in results:
        key = getattr(result, "seed_target", None) or (
            getattr(result, "email", None) if is_email else getattr(result, "username", None)
        ) or (targets_found[0] if targets_found else "target")
        per_target.setdefault(key, []).append(result)

    multiple = len(per_target) > 1
    for index, (target, rows) in enumerate(per_target.items(), start=1):
        try:
            out = export_path_for_target(requested=args.output, target=target, index=index,
                                         multiple=multiple, default_ext=ext or "pdf")
        except ValueError as exc:
            print(f"{R}[x] {exc}{X}")
            continue

        if ext == "pdf":
            version, _ = load_local_version()
            try:
                data = formatter.into_pdf(rows, target=target,
                                          scan_type="E-mail" if is_email else "Pseudonyme",
                                          total_modules=len(rows), include_media=not args.no_pdf_media,
                                          version=version)
                out.write_bytes(data)
                print(f"{G}[+] PDF : {out}{X}")
            except Exception as exc:
                print(f"{R}[x] PDF : {exc}{X}")
        elif ext == "json":
            existing = []
            if out.exists() and out.read_text(encoding="utf-8").strip():
                existing = json.loads(out.read_text(encoding="utf-8"))
            existing.extend(formatter.get_json_data(rows))
            out.parent.mkdir(parents=True, exist_ok=True)
            handle = tempfile.NamedTemporaryFile("w", dir=out.parent, delete=False, encoding="utf-8")
            with handle as fh:
                json.dump(existing, fh, indent=2, ensure_ascii=False)
            os.replace(handle.name, out)
            print(f"{G}[+] JSON : {out}{X}")
        else:
            had = out.exists() and out.read_text(encoding="utf-8").strip() != ""
            with open(out, "a", encoding="utf-8") as fh:
                if had:
                    fh.write("\n")
                fh.write(formatter.into_csv(rows, include_header=not had))
            print(f"{G}[+] CSV : {out}{X}")


if __name__ == "__main__":
    main()