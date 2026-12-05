# Jak přispět

Návod pro každého, kdo se k projektu připojí bez předchozího kontextu (člověk i AI agent). Pravidla práce s repozitářem jsou závazně v [`CLAUDE.md`](CLAUDE.md) (= [`AGENTS.md`](AGENTS.md)).

## Za 5 minut

- **Úloha:** HackFJFI 2026, úloha 4 „Ukažte mi hotspoty!“ ([zadání](assignments/4/ASSIGNMENT.md), [shrnutí](TASKS.md)). Z gama-spektrometrického průzkumu udělat mapy dávky a radionuklidů a ukázat je ve 3D a v AR na iPadu.
- **Python pipeline** [`hotspots/`](hotspots/) vyrábí `results/` (izolinie, mapy nuklidů, 3D, `manifest.json`). Postup: [`docs/workflow.md`](docs/workflow.md).
- **iPad aplikace** [`app/HotspotAR`](app/HotspotAR/README.md) (SwiftUI + ARKit/RealityKit) načte `results/` a zobrazí je v AR. Výpočty bez UI jsou v [`app/HotspotCore`](app/HotspotCore/README.md) (EKF zarovnání GPS + kompas + kontrolní body, projekce UTM 33N / EPSG:3045, načítání dat) a [`app/HotspotAR/Support`](app/HotspotAR/Support) (záznam a přehrávání senzorů).
- **Přesnost AR** nedá GPS (metry) ani kompas (10–20°). Rozhoduje kalibrace na bodech se známými souřadnicemi: uživatel zamíří 2+ body na zemi (LiDAR raycast) a filtr spočítá posun a natočení. Rešerše zdrojů bodů a postupu: [`docs/research/`](docs/research/README.md), hlavně [body dostupné všude](docs/research/notes/orientace-bez-vstupu/body-dostupne-vsude.md).

## Jak vzít úkol

1. Vyber si otevřené [issue](https://github.com/HackFJFI-2026/strazci-mesicniho-svitu/issues). Každé obsahuje kontext, dotčené soubory a kritéria přijetí. Napiš do něj komentář, že na něm děláš.
2. Větev z aktuálního `origin/main`, hned draft PR (`gh pr create --draft`), do popisu `Closes #<číslo>`.
3. Kód a texty v kódu anglicky, dokumentace česky. Každá změna aktualizuje README (požadavek poroty).
4. Před pushem: `ruff check .`, `ruff format --check .`, `python -m pytest`, `cmp AGENTS.md CLAUDE.md`; u `app/` navíc `swift test --package-path app/HotspotCore` a `swift test --package-path app/HotspotAR/Support`. Swift testy a sestavení běží i v CI na macOS.

## Bez iPadu

Většina práce jde bez iPadu: logiku dávej do `HotspotCore` / `Support` (testovatelné na Macu i v CI), UI drž tenké. Senzorové chování ověř přehráním záznamu (`FieldRecording`, testy v `app/HotspotAR/Support`). Do PR do sekce **Test na iPadu** napiš přesný postup, co vyzkoušet.

## Sestavení do iPadu (správce s iPadem)

```bash
scripts/ipad_install.sh                         # origin/main
scripts/ipad_install.sh origin/<větev>          # větev z PR
scripts/ipad_install.sh origin/main --with-results   # navíc nahraje results/ do Documents/results-<commit>
scripts/ipad_install.sh --check                # pouze ověří spojení a párování, bez buildu/podpisu
scripts/ipad_install.sh --check --network-only # ověří skutečně síťové spojení, kabel se nepoužije
```

Skript sestaví zadaný commit v čisté kopii, nainstaluje ho, zapíše `Documents/BUILD.txt` s commitem a aplikaci spustí. Podpis vyžaduje vlastní Apple tým v ignorovaném souboru `.ipad-install.env` (`HOTSPOT_TEAM=…`, volitelně `HOTSPOT_DEVICE=<UDID>`). Výsledek testu na iPadu zapiš do PR.

Před buildem se automaticky ověří fyzický iPad, párování, dostupnost a Developer Mode. Skript použije kabel nebo dostupné místní síťové spojení; simulátor nikdy nevybere. Při více stejně vhodných iPadech vyžaduje jednoznačné `HOTSPOT_DEVICE`. Pokud spojení nefunguje, build se nespustí a správce dostane pokyn vrátit iPad k Macu a připojit kabel. Běžící instalace je chráněná zámkem před souběžným buildem. Podrobnosti jsou v [návodu aplikace](app/HotspotAR/README.md#instalace-přes-místní-síť).

## Soukromí

Senzorové záznamy (`sensors-*.jsonl`) obsahují přesnou polohu. Necommituj je, nepřikládej k issue a nesdílej bez souhlasu. Do repozitáře nepatří osobní cesty, e-maily ani podpisový tým.
