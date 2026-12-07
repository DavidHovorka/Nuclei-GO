# Automatická instalace do iPadu přes GitHub

Změna aplikace na `main` založí issue, podle kterého Mac s iPadem změny nainstaluje.

## Jak to funguje

1. Každý push do `main` spustí **iPad checks** (Swift testy a build pro simulátor i zařízení).
2. Pokud kontroly projdou a od posledního požadavku se změnilo `app/`, workflow **iPad build queue** založí issue `iPad build: <commit>` se štítkem `ipad-build` a starší otevřené požadavky zavře jako nahrazené. Fronta tak obsahuje nejnovější ověřený commit.
   - **Čekající požadavek se nahradí i bez změn v `app/`.** Watcher přijímá commity z historie `origin/main`, nejen aktuální špičku. Pokud do `main` přibude novější commit, například jen s `results/` nebo dokumentací, workflow založí požadavek pro něj a starý zavře jako nahrazený. Instalace tak zahrne novější změny.
   - Bez otevřeného požadavku vznikne nový jen při změně `app/`, stejně jako dosud.
3. `scripts/ipad_build_watch.sh` na Macu najde nejnovější otevřený požadavek, přes `scripts/ipad_install.sh` nainstaluje jeho commit, zapíše výsledek do issue a zavře ho.
4. Neúspěšná instalace přidá issue štítek `ipad-build-failed` a komentář s kódem chyby. Log zůstává v `.cache/ipad-build-logs/` na Macu; na GitHub se nenahrává, protože může obsahovat cesty a název zařízení. Po opravě odeberte štítek a build se zopakuje.

**Ruční požadavek:** v GitHubu zvolte Actions > **iPad build queue** > *Run workflow*. Workflow načte aktuální `main` bez ohledu na vybranou větev a zařadí ho i bez změny `app/`; na CI nečeká. Opakované spuštění pro zařazený commit další issue nevytvoří.

CI může dokončit běhy mimo pořadí commitů, proto fronta při automatickém spuštění vybere nejnovější úspěšný push do `main`. Při neúplném seznamu souborů raději zařadí build navíc.

## Upozornění

V repozitáři nastavte `IPAD_BUILD_ASSIGNEE` (Settings > Secrets and variables > Actions > Variables) na GitHub účet kolegy s iPadem. GitHub přiřadí mu požadavky a pošle oznámení e-mailem nebo v GitHub Mobile. Bez proměnné sledujte repozitář nebo štítek `ipad-build`.

## Mac s iPadem

Jednorázově:

- Přihlaste `gh auth login` k účtu s oprávněním komentovat a zavírat issues.
- Ověřte, že funguje `scripts/ipad_install.sh`: potřebujete Xcode, spárovaný iPad a vlastní `HOTSPOT_TEAM` v ignorovaném `.ipad-install.env` (viz [CONTRIBUTING.md](../CONTRIBUTING.md)).
- Udržujte klon na aktuálním `main` (`git switch main && git pull --ff-only`).

Spuštění:

```bash
scripts/ipad_build_watch.sh            # kontroluje GitHub každé 2 minuty
scripts/ipad_build_watch.sh --once     # jedna kontrola, vhodné pro agenta
scripts/ipad_build_watch.sh --interval 60
```

Při instalaci musí být iPad odemčený a dostupný kabelem nebo sítí. Spouštějte jen jednu instanci watcheru; zámek `.cache/ipad-build-watch.lock` se při pádu uvolní, proto soubor nemažte. Po obnovení spojení s GitHubem se úspěšná instalace neopakuje, pouze se znovu odešle její výsledek.

## Pokyny pro agenta na Macu s iPadem

Agentovi zkopírujte tyto pokyny:

> Jsi správce iPadu pro tento repozitář. Udržuj klon na aktuálním `main` (`git switch main && git pull --ff-only`, lokální změny nepřepisuj). Spusť na pozadí `scripts/ipad_build_watch.sh` a nech ho běžet; pokud to neumíš, spouštěj každých pár minut `scripts/ipad_build_watch.sh --once`. Před každým spuštěním udělej `git pull --ff-only`, aby se použila aktuální verze skriptů. Po úspěšné instalaci mi napiš commit, který je v iPadu. Při selhání si přečti lokální log v `.cache/ipad-build-logs/issue-<číslo>.log`, opravu navrhni v novém draft PR, na GitHub ale nekopíruj obsah logu, UDID, název zařízení ani cesty. Když iPad není dostupný, napiš mi, ať ho připojím kabelem nebo odemknu, a po připojení odeber štítek `ipad-build-failed`. Nic nemerguj bez mého souhlasu.
