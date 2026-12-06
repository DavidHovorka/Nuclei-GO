# Automatická instalace do iPadu přes GitHub

Když se v `main` změní aplikace, GitHub založí issue a Mac s iPadem změny automaticky nainstaluje.

## Jak to funguje

1. Po každém pushi do `main` se spustí workflow **iPad checks** (Swift testy a build pro simulátor i zařízení).
2. Pokud kontroly projdou a od posledního požadavku se změnilo něco v `app/`, workflow **iPad build queue** založí issue `iPad build: <commit>` se štítkem `ipad-build`. Starší otevřené požadavky zavře jako nahrazené. Fronta tak nabízí nejnovější ověřený commit.
   - **Otevřený požadavek se nahradí i bez změn v `app/`.** Watcher přijímá commity z historie `origin/main`, tedy i starší předky aktuální špičky. Pokud poslední požadavek ještě čeká na instalaci a do `main` přibude novější commit, třeba jen se změnami v `results/` nebo dokumentaci, workflow založí požadavek pro nejnovější commit a starý zavře jako nahrazený. Čekající instalace tak zahrne i novější změny. Watcher tedy není omezený na aktuální špičku `main`.
   - Pokud už otevřený požadavek není, protože poslední commit byl nainstalován nebo issue zavřeno, nový požadavek vznikne jen při změnách v `app/`, jako dosud.
3. Na Macu s iPadem běží `scripts/ipad_build_watch.sh`. Najde nejnovější otevřený požadavek, přes `scripts/ipad_install.sh` nainstaluje jeho commit, zapíše výsledek do issue a issue zavře.
4. Při neúspěšné instalaci dostane issue štítek `ipad-build-failed` a komentář s kódem chyby. Log zůstává na Macu v `.cache/ipad-build-logs/` a na GitHub se nenahrává, protože může obsahovat cesty a název zařízení. Po opravě odeberte štítek; build se pak zopakuje.

**Ruční požadavek:** v GitHubu zvolte Actions > **iPad build queue** > *Run workflow*. Workflow vždy načte aktuální `main` bez ohledu na vybranou větev a zařadí ho i bez změn v `app/`. Ruční spuštění nečeká na CI. Opakované spuštění pro už zařazený commit nevytvoří další issue.

CI může dokončit běhy v jiném pořadí, než byly commity. Při automatickém spuštění proto fronta vybere nejnovější úspěšný push do `main`. Pokud je seznam změněných souborů neúplný, zařadí raději build navíc.

## Upozornění

V repozitáři nastavte `IPAD_BUILD_ASSIGNEE` (Settings > Secrets and variables > Actions > Variables) na GitHub účet kolegy s iPadem. GitHub mu přiřadí každý požadavek a pošle oznámení e-mailem nebo v aplikaci GitHub Mobile. Bez proměnné stačí sledovat repozitář nebo štítek `ipad-build`.

## Mac s iPadem

Jednorázově:

- Přihlaste se příkazem `gh auth login` k účtu, který smí v repozitáři komentovat a zavírat issues.
- Ověřte, že funguje `scripts/ipad_install.sh`: potřebujete Xcode, spárovaný iPad a vlastní `HOTSPOT_TEAM` v ignorovaném `.ipad-install.env` (viz [CONTRIBUTING.md](../CONTRIBUTING.md)).
- Udržujte klon repozitáře na aktuálním `main` (`git switch main && git pull --ff-only`).

Spuštění:

```bash
scripts/ipad_build_watch.sh            # kontroluje GitHub každé 2 minuty
scripts/ipad_build_watch.sh --once     # jedna kontrola, vhodné pro agenta
scripts/ipad_build_watch.sh --interval 60
```

Během instalace musí být iPad odemčený a dostupný kabelem nebo přes síť. Spouštějte jen jednu instanci watcheru; používá zámek `.cache/ipad-build-watch.lock`. Při pádu procesu se zámek automaticky uvolní, proto soubor nemažte. Po obnovení spojení s GitHubem se úspěšná instalace neopakuje, pouze se znovu odešle její výsledek.

## Pokyny pro agenta na Macu s iPadem

Agentovi zkopírujte tyto pokyny:

> Jsi správce iPadu pro tento repozitář. Udržuj klon na aktuálním `main` (`git switch main && git pull --ff-only`, lokální změny nepřepisuj). Spusť na pozadí `scripts/ipad_build_watch.sh` a nech ho běžet; pokud to neumíš, spouštěj každých pár minut `scripts/ipad_build_watch.sh --once`. Před každým spuštěním udělej `git pull --ff-only`, aby se použila aktuální verze skriptů. Po úspěšné instalaci mi napiš commit, který je v iPadu. Při selhání si přečti lokální log v `.cache/ipad-build-logs/issue-<číslo>.log`, opravu navrhni v novém draft PR, na GitHub ale nekopíruj obsah logu, UDID, název zařízení ani cesty. Když iPad není dostupný, napiš mi, ať ho připojím kabelem nebo odemknu, a po připojení odeber štítek `ipad-build-failed`. Nic nemerguj bez mého souhlasu.
