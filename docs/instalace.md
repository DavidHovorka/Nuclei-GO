# Instalace a provoz

Příkazy spouštějte z kořene repozitáře. Python analýza funguje na macOS, Linuxu i Windows. Aplikaci pro iPad sestavíte na **Macu s Xcode 16+**, podporou iPadOS 18 a vlastním podpisovým týmem Apple. Terénní demonstrace cílí na **iPad Pro Cellular s GNSS a LiDARem** a iPadOS 18 nebo novější. Simulátor nemá senzory, takže na něm přesnost AR neověříte.

## Python pipeline

```bash
git clone https://github.com/DavidHovorka/strazci-mesicniho-svitu.git
cd strazci-mesicniho-svitu
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m hotspots --config config.yaml
```

Použijte Python **3.12 nebo novější**. Pokud `python3` ukazuje starší verzi, při vytváření prostředí zadejte například `python3.12`. `requirements-dev.txt` obsahuje připnuté analytické závislosti z `requirements.txt`, pytest a Ruff. K samotné analýze bez testů stačí `python -m pip install -r requirements.txt`.

Ve Windows vytvořte prostředí přes `py -3.12 -m venv .venv` a v PowerShellu používejte přímo `.venv\Scripts\python.exe` místo `python`; aktivace není nutná. Ruff lze obdobně spouštět přes `.venv\Scripts\ruff.exe`.

Archiv `assignment/Dataset.zip` pipeline čte přímo. Výsledky ukládá do `results/`; popisuje je [README](../README.md#co-předkládáme-porotě). Výchozí běh spouští `overview`, `isolines`, `spectra`, `maps`, `view3d`, `controlpoints` a `export`. **Podkladové mapy, terén a veřejné kontrolní body vyžadují síť** a dostupné služby třetích stran. Kontrolujte varování a `view3d/scene.json`, aby vám rovina po výpadku DEM nepřipadala jako skutečný terén.

### Offline běh a vlastní data

Nejprve nainstalujte závislosti. V kopii `config.yaml` nastavte `overview.basemap: null`, `controlpoints.network: false` a hodnoty `dem_url`, `dsm_url`, `orthophoto_url` a `geocode_url` v `view3d` na `null`. Bez lokálního `dem_path` vznikne rovina. Analýzu bez síťových kroků spusťte takto:

```bash
python -m hotspots --config config.yaml --steps isolines spectra maps export
```

Pro nový dataset zkopírujte konfiguraci a upravte `input`, dobu měření a energetickou kalibraci podle dat. Relativní cesty se vztahují ke konfiguračnímu souboru. **Použijte samostatný `output_dir`**, například v ignorovaném `build/`, a nepřepisujte odevzdané `results/`. U samostatných CSV a TIFF nastavte `input.archive: null`; u ZIPu zadejte do `csv` a `geotiff` názvy členů archivu. [Úplný postup pro druhý dataset](workflow.md#2-konfigurace-nového-datasetu) vysvětluje kontrolu jednotek a nastavení bez úprav kódu.

### Ověření a volitelné nástroje

```bash
ruff check .
ruff format --check .
python -m pytest
cmp AGENTS.md CLAUDE.md
```

Testy používají dočasné adresáře a nemění dodaná data. Ve Windows můžete poslední porovnání spustit příkazem `cmd /c fc /b AGENTS.md CLAUDE.md`.

```bash
python -m pip install -r requirements-notebook.txt
python -m jupyterlab notebooks/analysis_walkthrough.ipynb
```

Volitelné testy 3D prohlížeče vyžadují další připnuté závislosti a Chromium:

```bash
python -m pip install -r requirements-browser.txt
python -m playwright install chromium
python -m pytest tests/test_view3d_browser.py
```

Bez těchto závislostí se příslušné testy přeskočí. Další ověření popisují [syntetické datasety](synthetic-dataset.md) a [validace detekce](nuclides.md#ověření-na-datech-a-syntetických-scénářích).

## iPad aplikace: Xcode

1. Na Macu nainstalujte Xcode 16 nebo novější, otevřete ho a dokončete instalaci komponent. V **Xcode → Settings → Accounts** přidejte svůj Apple účet. Bezplatný Personal Team lze použít s omezeními podepisování Apple.
2. Otevřete `app/HotspotAR/HotspotAR.xcodeproj`, vyberte schéma **HotspotAR**. V targetu **Signing & Capabilities** zapněte **Automatically manage signing** a vyberte vlastní **Team**. Pokud je identifikátor `cz.hackfjfi.hotspotar` pro váš tým nedostupný, použijte vlastní unikátní bundle identifier.
3. Poprvé připojte iPad kabelem, odemkněte ho a potvrďte důvěru Macu. V **Nastavení → Soukromí a zabezpečení → Vývojářský režim** povolte Developer Mode a dokončete požadovaný restart.
4. V Xcode zvolte iPad jako cíl a spusťte **Run (⌘R)**. Je-li třeba, na iPadu povolte profil v **Nastavení → Obecné → Správa VPN a zařízení**.
5. Povolte kameru a polohu včetně **Přesné polohy**. Pro nové výsledky už další sestavení není nutné, importují se za běhu.

Pro síťové připojení nejprve spárujte iPad kabelem. Pokud to vaše verze Xcode nabízí, povolte připojení přes **Window → Devices and Simulators**. Mac i iPad musí být dostupné v místní síti; při potížích použijte kabel. Další podrobnosti uvádí [dokumentace aplikace](../app/HotspotAR/README.md).

### Instalace skriptem po kabelu nebo síti

Z kořene klonu na Macu vytvořte **ignorovaný** `.ipad-install.env` s vlastním Team ID z Apple účtu:

```bash
HOTSPOT_TEAM=YOUR_TEAM_ID
# HOTSPOT_DEVICE=YOUR_DEVICE_UDID
```

Hodnoty jsou zástupné. `HOTSPOT_DEVICE` je volitelné; bez něj skript vybírá první nalezený iPad, proto při více zařízeních nastavte správné. Soubor ani skutečné identifikátory necommitujte. Skript používá bundle identifier `cz.hackfjfi.hotspotar`; při jeho vlastní změně použijte instalaci z Xcode a pro diagnostiku nastavte odpovídající `HOTSPOT_BUNDLE_ID`.

```bash
scripts/ipad_install.sh
scripts/ipad_install.sh origin/main --with-results
# scripts/ipad_install.sh origin/feature-branch
```

Instalátor stáhne refs z originu, sestaví vybraný commit v čistém pracovním stromu pod `.cache/`, nainstaluje aplikaci přes `devicectl`, zapíše commit do `Documents/BUILD.txt` a aplikaci spustí. **Nezahrnuje necommitnuté změny.** Volba `--with-results` zkopíruje verzované `results/` z vybraného commitu do `Documents/results-<commit>`. Nově lokálně vytvořená data přeneste zvlášť. Vyhrazenou `.cache/ipad-build` nepoužívejte pro vlastní práci, instalátor ji při běhu obnovuje. iPad musí být dostupný a odemčený.

Před instalací po terénním testu zastavte záznam a [stáhněte diagnostiku](#stažení-diagnostiky). Instalace sama neprokazuje správnou funkci senzorů ani přesnost. Na Macu lze samostatně ověřit výpočetní části:

```bash
swift test --package-path app/HotspotCore
swift test --package-path app/HotspotAR/Support
```

### Import a kontrola v terénu

Přeneste celou výsledkovou složku do Souborů na iPadu. V aplikaci zvolte **Import → Analysis results folder / manifest** a vyberte složku, včetně `maps/` a případného `site.json`. Samotný manifest nemusí mít oprávnění číst sousední soubory. ZIP nejprve rozbalte. Podrobné kroky kalibrace a nezávislé kontroly jsou v [README](../README.md#import-analytických-výsledků-do-ipadu) a [návodu NTK](ntk-test.md).

## Automatická build fronta

[docs/ipad-build-queue.md](ipad-build-queue.md) vysvětluje workflow **iPad checks → iPad build queue**, štítky issues a watcher na Macu. Vyžaduje funkční ruční instalaci, spárovaný iPad, `.ipad-install.env` a přihlášené `gh` s oprávněním komentovat a zavírat issues. Spouštějte ho z vyhrazeného klonu na aktuálním `main`:

```bash
scripts/ipad_build_watch.sh --once
# scripts/ipad_build_watch.sh --interval 60
```

Úspěšná instalace uzavře požadavek, chyba přidá `ipad-build-failed`. Lokální logy z `.cache/ipad-build-logs/` nepatří na GitHub. Fronta není náhradou testu na zařízení.

## Stažení diagnostiky

Na Macu se spárovaným a dostupným iPadem zastavte aktivní senzorový záznam a spusťte:

```bash
scripts/ipad_pull_diagnostics.sh
```

Skript používá stejné `.ipad-install.env` a Apple tým k tomu není potřeba. `HOTSPOT_DEVICE` určuje zařízení; bez něj se použije první iPad. `HOTSPOT_BUNDLE_ID` může změnit výchozí bundle. `devicectl` přenáší data přes kabel i síť.

Skript vytvoří nový snímek v ignorované `.cache/ipad-diagnostics/<UTC timestamp>/` s diagnostikou JSONL, `sensors-*.jsonl`, `BUILD.txt`, souhrnem a údaji o zařízení. Přerušené kopie najdete v `incomplete/`; přenos zopakujte. **Soubory mohou obsahovat přesnou polohu, identifikátory zařízení a další citlivé údaje. Necommitujte je ani nepřikládejte k issues nebo PR.** Pro zveřejnění použijte jen zkontrolovaný číselný souhrn bez těchto údajů. Podrobnosti a offline přehrávání popisuje [dokumentace aplikace](../app/HotspotAR/README.md#záznam-senzorů-a-offline-přehrávání).

## Syntetický balíček NTK

Po instalaci Python závislostí vytvořte balíček pro offline použití:

```bash
python -m scripts.make_ntk_package --out synthetic/output/ntk-forecourt
```

Výstupní podadresář musí být nový nebo prázdný. Generátor používá připnutý scénář a skutečné kontrolní body ČÚZK, radiace je **zcela syntetická**. Výstup zůstává v ignorovaném `synthetic/output/`:

- `ipad/NTK-SYNTHETIC-DATA/`: složka pro import;
- `ipad/NTK-SYNTHETIC-DATA.zip`: totéž pro přenos a rozbalení v Souborech;
- `dataset/`: vygenerovaná měření a známá pravda;
- `package-build.json`: původ, posun a SHA-256 souborů.

Importujte složku a ověřte označení syntetických dat. Kalibrujte na bodech 1055 a 539; bod 1054 použijte pouze pro nezávislé **Ověřit**. **Place site here** není potřeba, protože body už mají skutečné souřadnice. [Úplný návod, schéma a měřená přesnost](ntk-test.md).

### Offline přehled médií z terénu

`python3 scripts/ipad_diagnostics.py report <stažená-složka-Diagnostics>` vytvoří `media-report.html` ve stažené složce a spáruje snímky a klipy z iPadu s diagnostickými událostmi.
