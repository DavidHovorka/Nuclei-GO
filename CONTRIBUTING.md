# Jak přispět

Návod pro nové přispěvatele, lidi i AI agenty. Závazná pravidla práce s repozitářem jsou v totožných souborech [`CLAUDE.md`](CLAUDE.md) a [`AGENTS.md`](AGENTS.md).

## Za 5 minut

- **Úloha:** HackFJFI 2026, úloha 4 „Ukažte mi hotspoty!“ ([zadání](assignment/ASSIGNMENT.md), [shrnutí](TASKS.md)). Z gama-spektrometrického průzkumu udělat mapy dávky a radionuklidů a ukázat je ve 3D a v AR na iPadu.
- **Python pipeline** [`hotspots/`](hotspots/) vyrábí `results/` (izolinie, mapy nuklidů, 3D, `manifest.json`). Postup: [`docs/workflow.md`](docs/workflow.md).
- **iPad aplikace** [`app/HotspotAR`](app/HotspotAR/README.md) (SwiftUI + ARKit/RealityKit) načte `results/` a zobrazí je v AR. Výpočty bez UI jsou v [`app/HotspotCore`](app/HotspotCore/README.md) (EKF zarovnání GPS + kompas + kontrolní body, projekce UTM 33N / EPSG:3045, načítání dat) a [`app/HotspotAR/Support`](app/HotspotAR/Support) (záznam a přehrávání senzorů).
- **Přesnost AR** nedá GPS (metry) ani kompas (10–20°). Rozhoduje kalibrace na bodech se známými souřadnicemi: uživatel zamíří 2+ body na zemi (LiDAR raycast) a filtr spočítá posun a natočení. Rešerše zdrojů bodů a postupu: [`docs/research/`](docs/research/README.md), hlavně [body dostupné všude](docs/research/notes/orientace-bez-vstupu/body-dostupne-vsude.md).

## Jak vzít úkol

1. Vyber si otevřené [issue](https://github.com/HackFJFI-2026/strazci-mesicniho-svitu/issues). Každé obsahuje kontext, dotčené soubory a kritéria přijetí. Napiš do něj komentář, že na něm děláš.
2. Větev z aktuálního `origin/main`, hned draft PR (`gh pr create --draft`), do popisu `Closes #<číslo>`.
3. Kód a texty v kódu anglicky, dokumentace česky. Každá změna aktualizuje README (požadavek poroty).
4. Před pushem: `ruff check .`, `ruff format --check .`, `python -m pytest`, `cmp AGENTS.md CLAUDE.md`; u `app/` navíc `swift test --package-path app/HotspotCore` a `swift test --package-path app/HotspotAR/Support`. Swift testy a sestavení běží i v CI na macOS.

## Bez iPadu

Většinu práce zvládneš bez iPadu. Logiku dávej do `HotspotCore` / `Support`, kde ji lze testovat na Macu i v CI; v UI nech jen obsluhu rozhraní. Senzorové chování ověř přehráním záznamu (`FieldRecording`, testy v `app/HotspotAR/Support`). Do sekce PR **Test na iPadu** napiš přesný postup pro testera.

## Sestavení do iPadu (správce s iPadem)

```bash
scripts/ipad_install.sh                         # origin/main
scripts/ipad_install.sh origin/<větev>          # větev z PR
scripts/ipad_install.sh origin/main --with-results   # navíc nahraje results/ do Documents/results-<commit>
```

Skript sestaví zadaný commit v čisté kopii, nainstaluje ho, zapíše `Documents/BUILD.txt` s commitem a aplikaci spustí. Podpis vyžaduje vlastní Apple tým v ignorovaném souboru `.ipad-install.env` (`HOTSPOT_TEAM=…`, volitelně `HOTSPOT_DEVICE=<UDID>`). Výsledek testu na iPadu zapiš do PR.

Automaticky: změny `app/` na `main` se po úspěšném CI zařadí jako issue `ipad-build` a Mac s iPadem je nainstaluje přes `scripts/ipad_build_watch.sh`, viz [docs/ipad-build-queue.md](docs/ipad-build-queue.md).

Úkoly pro další AI agenty zadává koordinátor jako issues se štítkem `agent-task`, odděleně od instalací do iPadu, viz [docs/agent-task-queue.md](docs/agent-task-queue.md).

## Stažení diagnostiky po testu na iPadu

Na Macu se spárovaným iPadem a Xcode spusť z kořene repozitáře:

```bash
scripts/ipad_pull_diagnostics.sh
```

Skript načte stejné `.ipad-install.env` jako instalátor. Použije `HOTSPOT_DEVICE`, nebo vybere první dostupný iPad; Apple podpisový tým nepotřebuje. Výchozí bundle je `cz.hackfjfi.hotspotar`, jiný lze nastavit přes `HOTSPOT_BUNDLE_ID`. Přenos přes `devicectl` funguje po kabelu i místní síti, pokud je iPad spárovaný a dosažitelný. Při chybě připoj kabel, odemkni iPad a potvrď důvěru Macu.

Každé spuštění vytvoří úplný snímek v ignorované `.cache/ipad-diagnostics/<UTC timestamp>/`. Obsahuje:

- `Documents/Diagnostics/`: JSONL log pro každý běh;
- `Documents/sensors-*.jsonl`: senzorové záznamy;
- `Documents/BUILD.txt` a seznam souborů v `Documents`;
- informace o zařízení: model, systém a údaje o úložišti dostupné v dané verzi Xcode.

Chybějící diagnostická složka nebo `BUILD.txt` nebrání stažení ostatních dat. Přerušené přenosy zůstanou v `incomplete/`; skript skončí chybou a vyzve k opakování. Před kopírováním zastav záznam v aplikaci, jinak může být poslední JSONL řádek nedokončený.

Terminál vypíše počty běhů a záznamů, celkovou velikost a dostupnou verzi/commit z `BUILD.txt`. Starší instalátor zapisuje jen commit, takže verze může chybět. Soubor `summary.json` uvádí velikost každého souboru a nejnovější diagnostický soubor podle času změny. Při opakování se vše stáhne znovu, včetně záznamů, do kterých přibyly řádky.

**Stažená data obsahují přesnou polohu a identifikátory zařízení. Nikdy je necommituj ani nepřikládej k issues nebo PR. Sdílej je pouze na vlastních počítačích týmu.** Do terminálu se syrový výstup zařízení nevypisuje; zůstává v lokálním snímku s přístupem omezeným na uživatele.

Pro automatickou zálohu lze do `scripts/ipad_build_watch.sh` před každé volání instalátoru přidat `scripts/ipad_pull_diagnostics.sh`. Neúspěšné stažení je vhodné nejprve vyřešit a teprve potom instalovat. Tento návod samotný watcher nemění.

## Soukromí

Senzorové záznamy (`sensors-*.jsonl`) obsahují přesnou polohu. Necommituj je, nepřikládej k issue a nesdílej bez souhlasu. Do repozitáře nepatří osobní cesty, e-maily ani podpisový tým.
