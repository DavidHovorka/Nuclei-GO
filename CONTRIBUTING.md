# Jak přispět

Návod pro nové přispěvatele i AI agenty. Závazná pravidla repozitáře jsou v totožných souborech [`CLAUDE.md`](CLAUDE.md) a [`AGENTS.md`](AGENTS.md).

## Za 5 minut

- **Úloha:** HackFJFI 2026, úloha 4 „Ukažte mi hotspoty!“ ([zadání](assignment/ASSIGNMENT.md)): z gama-spektrometrického průzkumu vytvořit mapy dávky a radionuklidů a zobrazit je ve 3D a AR na iPadu.
- **Python pipeline** [`hotspots/`](hotspots/) vyrábí `results/` (izolinie, mapy nuklidů, 3D, `manifest.json`). Postup: [`docs/workflow.md`](docs/workflow.md).
- **iPad aplikace** [`app/HotspotAR`](app/HotspotAR/README.md) (SwiftUI + ARKit/RealityKit) načte `results/` a zobrazí je v AR. Výpočty bez UI jsou v [`app/HotspotCore`](app/HotspotCore/README.md) (EKF zarovnání GPS + kompas + kontrolní body, projekce UTM 33N / EPSG:3045, načítání dat) a [`app/HotspotAR/Support`](app/HotspotAR/Support) (záznam a přehrávání senzorů).
- **Přesnost AR** nezajistí GPS (metry) ani kompas (10–20°). Vyžaduje kalibraci na bodech se známými souřadnicemi: uživatel zaměří alespoň dva zemní body LiDARem a filtr vypočítá posun a natočení. Rešerše zdrojů a postupu: [`docs/research/`](docs/research/README.md), hlavně [body dostupné všude](docs/research/notes/orientace-bez-vstupu/body-dostupne-vsude.md).

## Jak vzít úkol

1. Vyber otevřené [issue](https://github.com/HackFJFI-2026/strazci-mesicniho-svitu/issues) s kontextem, dotčenými soubory a kritérii přijetí a komentářem oznam, že na něm pracuješ.
2. Větev z aktuálního `origin/main`, hned draft PR (`gh pr create --draft`), do popisu `Closes #<číslo>`.
3. Kód a texty v kódu anglicky, dokumentace česky. Každá změna aktualizuje README (požadavek poroty).
4. Před pushem spusť `ruff check .`, `ruff format --check .`, `python -m pytest` a `cmp AGENTS.md CLAUDE.md`. Pro změny v `app/` navíc spusť `swift test --package-path app/HotspotCore` a `swift test --package-path app/HotspotAR/Support`. Swift testy a build běží také v CI na macOS.

## Bez iPadu

Většinu práce zvládneš bez iPadu. Logiku umísti do `HotspotCore` / `Support`, kde ji lze testovat na Macu i v CI; UI ponech obsluhu rozhraní. Senzorové chování ověř přehráním záznamu (`FieldRecording`, testy v `app/HotspotAR/Support`). Do sekce PR **Test na iPadu** napiš přesný postup.

## Sestavení do iPadu (správce s iPadem)

```bash
scripts/ipad_install.sh                         # origin/main
scripts/ipad_install.sh origin/<větev>          # větev z PR
scripts/ipad_install.sh origin/main --with-results   # navíc nahraje results/ do Documents/results-<commit>
```

Skript sestaví commit v čisté kopii, nainstaluje ho, zapíše commit do `Documents/BUILD.txt` a spustí aplikaci. Podepisování vyžaduje vlastní Apple tým v ignorovaném `.ipad-install.env` (`HOTSPOT_TEAM=…`, volitelně `HOTSPOT_DEVICE=<UDID>`). Výsledek testu zapiš do PR.

Po úspěšném CI se změny `app/` na `main` zařadí jako issue `ipad-build`; Mac s iPadem je nainstaluje přes `scripts/ipad_build_watch.sh` (viz [docs/ipad-build-queue.md](docs/ipad-build-queue.md)).

Koordinátor zadává úkoly AI agentům jako issues se štítkem `agent-task`, odděleně od instalací do iPadu (viz [docs/agent-task-queue.md](docs/agent-task-queue.md)).

## Stažení diagnostiky po testu na iPadu

Na Macu se spárovaným iPadem a Xcode spusť z kořene repozitáře:

```bash
scripts/ipad_pull_diagnostics.sh
```

Skript načte stejné `.ipad-install.env` jako instalátor a použije `HOTSPOT_DEVICE`, nebo první dostupný iPad. Podpisový tým nepotřebuje. Výchozí bundle `cz.hackfjfi.hotspotar` lze změnit přes `HOTSPOT_BUNDLE_ID`. `devicectl` přenáší data kabelem i místní sítí ke spárovanému, dosažitelnému iPadu; při chybě připoj kabel, odemkni iPad a potvrď důvěru Macu.

Každé spuštění vytvoří úplný snímek v ignorované `.cache/ipad-diagnostics/<UTC timestamp>/`:

- `Documents/Diagnostics/`: JSONL log pro každý běh;
- `Documents/sensors-*.jsonl`: senzorové záznamy;
- `Documents/BUILD.txt` a seznam souborů v `Documents`;
- informace o zařízení: model, systém a údaje o úložišti dostupné v dané verzi Xcode.

Chybějící diagnostická složka ani `BUILD.txt` nebrání stažení ostatních dat. Přerušené přenosy zůstanou v `incomplete/`; skript skončí chybou a vyzve k opakování. Před kopírováním zastav záznam, jinak může být poslední JSONL řádek nedokončený.

Terminál vypíše počty běhů a záznamů, celkovou velikost a dostupnou verzi/commit z `BUILD.txt`. Starší instalátor zapisuje jen commit. `summary.json` uvádí velikosti souborů a nejnovější diagnostický soubor podle času změny. Opakovaný běh stáhne vše znovu, včetně záznamů s novými řádky.

**Stažená data obsahují přesnou polohu a identifikátory zařízení. Nikdy je necommituj ani nepřikládej k issues nebo PR. Sdílej je pouze na vlastních počítačích týmu.** Do terminálu se syrový výstup zařízení nevypisuje; zůstává v lokálním snímku s přístupem omezeným na uživatele.

Automatickou zálohu přes `scripts/ipad_pull_diagnostics.sh` lze přidat do `scripts/ipad_build_watch.sh` před každé volání instalátoru. Neúspěšné stažení nejprve vyřeš; tento návod watcher nemění.

## Soukromí

Senzorové záznamy (`sensors-*.jsonl`) obsahují přesnou polohu. Necommituj je, nepřikládej k issue ani nesdílej bez souhlasu. Do repozitáře nepatří osobní cesty, e-maily ani podpisový tým.
