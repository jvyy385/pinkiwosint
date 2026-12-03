# pinkiwosint

Suite OSINT en ligne de commande : reconnaissance de pseudonymes et d'e-mails
sur un large corpus de sites, métadonnées de profil, pivots croisés, exports
JSON / CSV / PDF, rotation de proxys et serveur MCP.

## Installation

    git clone https://github.com/jvyy385/pinkiwosint.git
    cd pinkiwosint
    python -m venv .venv && source .venv/bin/activate
    pip install -e ".[pdf,mcp]"

    # importe les validateurs de sites (une seule fois)
    python tools/port_upstream.py

## Utilisation

    pinkiwosint -u monpseudo                # scan pseudonyme complet
    pinkiwosint -e moi@exemple.com          # scan e-mail
    pinkiwosint -u monpseudo -c social,dev  # catégories ciblées
    pinkiwosint -u monpseudo -m github,reddit -v
    pinkiwosint -u monpseudo -f pdf -o rapport.pdf
    pinkiwosint -lu                         # lister les modules
    pinkiwosint -u monpseudo --cross-scan   # pivoter sur les liens trouvés

`--allow-loud` autorise les sites qui notifient la cible (reset de mot de passe).
`--no-nsfw` exclut la catégorie adulte. `-P proxys.txt` active la rotation.

## API

    import asyncio
    from pinkiwosint.core.engine import check_all
    from pinkiwosint.core.helpers import ScanConfig

    results = asyncio.run(check_all("monpseudo", is_email=False, configs=ScanConfig(show_all=True)))

## Crédits

Le moteur, le modèle de résultat et la CLI sont écrits pour ce projet.
Les validateurs de sites et quelques modules de cœur sont dérivés de
[user-scanner](https://github.com/kaifcodec/user-scanner) de Kaif, sous licence MIT.