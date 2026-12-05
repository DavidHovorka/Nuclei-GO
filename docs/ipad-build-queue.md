# Automatická instalace do iPadu přes GitHub

Když se do `main` dostanou změny aplikace, GitHub o tom založí issue a Mac s iPadem je sám nainstaluje.

## Jak to funguje

1. Po každém pushi do `main` proběhne workflow **iPad checks** (Swift testy, build pro simulátor i zařízení).
2. Pokud prošel a od posledního požadavku se změnilo něco v `app/`, workflow **iPad build queue** založí issue `iPad build: <commit>` se štítkem `ipad-build`. Starší otevřené požadavky zavře jako nahrazené, aby fronta nabízela nejnovější ověřený commit.
   - **Otevřený požadavek se nahrazuje i bez změn v `app/`.** Watcher přijímá commit z historie `origin/main`, tedy i jeho staršího předka. Když je poslední požadavek ještě otevřený (nenainstalovaný) a do `main` přibude novější commit, například jen se změnami v `results/` nebo v dokumentaci, workflow založí požadavek pro nejnovější commit a starý zavře jako nahrazený. Čekající instalace tak zahrne i novější změny; nejde o omezení watcheru na aktuální špičku `main`.
   - Když otevřený požadavek není (poslední je nainstalovaný nebo zavřený), nový vznikne jen při změnách v `app/`, jako dosud.
3. Na Macu s iPadem běží `scripts/ipad_build_watch.sh`. Najde nejnovější otevřený požadavek, nainstaluje commit přes `scripts/ipad_install.sh`, do issue napíše výsledek a issue zavře.
4. Když instalace selže, issue dostane štítek `ipad-build-failed` a komentář s kódem chyby. Log zůstává jen na Macu v `.cache/ipad-build-logs/`, na GitHub se nenahrává (může obsahovat cesty a název zařízení). Po opravě odeberte štítek a build se zopakuje.

Ruční požadavek: GitHub > Actions > **iPad build queue** > *Run workflow* (vždy načte aktuální `main`, bez ohledu na vybranou větev, a zařadí ho i bez změn v `app/`; ruční spuštění nečeká na CI). Opakované spuštění pro již zařazený commit nevytvoří další issue.

Dokončení CI může přijít v jiném pořadí než commity. Fronta proto při automatickém spuštění vybírá nejnovější úspěšný push na `main`. Při neúplném seznamu změněných souborů raději zařadí build navíc.

## Upozornění

V repozitáři nastavte proměnnou `IPAD_BUILD_ASSIGNEE` (Settings > Secrets and variables > Actions > Variables) na GitHub účet kolegy s iPadem. Každý požadavek mu pak bude přiřazen a GitHub mu pošle notifikaci (e-mail, aplikace GitHub Mobile). Bez proměnné stačí sledovat repozitář nebo štítek `ipad-build`.

## Mac s iPadem

Jednorázově:

- `gh auth login` s účtem, který smí komentovat a zavírat issues v repozitáři.
- Funkční `scripts/ipad_install.sh` (Xcode, spárovaný iPad, vlastní `HOTSPOT_TEAM` v ignorovaném `.ipad-install.env`, viz [CONTRIBUTING.md](../CONTRIBUTING.md)).
- Klon repozitáře na aktuálním `main` (`git switch main && git pull --ff-only`).

Spuštění:

```bash
scripts/ipad_build_watch.sh            # kontroluje GitHub každé 2 minuty
scripts/ipad_build_watch.sh --once     # jedna kontrola, vhodné pro agenta
scripts/ipad_build_watch.sh --interval 60
```

Během instalace musí být iPad dostupný (kabel nebo síť) a odemčený. Současně smí běžet jen jedna instance; zámek je `.cache/ipad-build-watch.lock`. Po pádu procesu se zámek automaticky uvolní; soubor nemažte. Po obnovení spojení s GitHubem se úspěšná instalace neopakuje, pouze se znovu odešle výsledek.

## Pokyny pro agenta na Macu s iPadem

Zkopírujte agentovi:

> Jsi správce iPadu pro tento repozitář. Udržuj klon na aktuálním `main` (`git switch main && git pull --ff-only`, lokální změny nepřepisuj). Spusť na pozadí `scripts/ipad_build_watch.sh` a nech ho běžet; pokud to neumíš, spouštěj každých pár minut `scripts/ipad_build_watch.sh --once`. Před každým spuštěním udělej `git pull --ff-only`, aby se použila aktuální verze skriptů. Po úspěšné instalaci mi napiš commit, který je v iPadu. Při selhání si přečti lokální log v `.cache/ipad-build-logs/issue-<číslo>.log`, opravu navrhni v novém draft PR, na GitHub ale nekopíruj obsah logu, UDID, název zařízení ani cesty. Když iPad není dostupný, napiš mi, ať ho připojím kabelem nebo odemknu, a po připojení odeber štítek `ipad-build-failed`. Nic nemerguj bez mého souhlasu.
