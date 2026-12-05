# Noční ladění HotspotAR, 4.–5. 12. 2026

## Zadání a hranice

Uživatel požádal o noční práci na aplikaci a ladění na připojeném iPadu, výhradně přes Codex, bez Claude. Pracovní okno je do **5. 12. 2026 08:00 Europe/Prague**. Nesmí se obcházet limity poskytovatele, automaticky mergovat, pushovat ani přepisovat uživatelská data. Změny zůstávají na stávající feature větvi `fix/sensor-reset-jump`; předchozí untracked `.github/workflows/ipad-checks.yml` není součástí těchto úprav.

## Obnova práce

- Vlákno má potvrzené nastavení `codex` / `gpt-6.1-sol`, reasoning `high`.
- Plán `scheduled-task:6f9c7836-80d6-4f51-9e0e-4e337c77d94d` spouští navázání po 30 minutách, první termín 5. 12. 00:30 Europe/Prague. Navázání čte tento soubor a stav pracovního stromu; nemá zdvojovat rozpracovanou práci.
- Jednorázový plán `scheduled-task:501c9370-e04e-40c3-9e82-718be7938db1` má v 08:00 noční opakování vypnout a připravit souhrn. I opakovaný plán musí po této hodině sám sebe vypnout.
- Funkčnost závisí na běžícím Macu/T3, připojení a dostupné kapacitě. Plánování nepotvrzuje, že se pozdější běh skutečně provedl, a nepřekonává limit účtu.
- Mac byl při kontrole napájen ze sítě. Do 08:10 běží časově omezený `caffeinate -i -s -t …`, který brání uspání při nečinnosti, ale neudržuje rozsvícený displej a nemění trvalé nastavení napájení. Výpadku proudu, restartu ani ručnímu uspání nezabrání.

## Bezpečně převzatá data

Na zařízení `00008103-001460421430801E` byl příkazem `xcrun devicectl` potvrzen fyzický iPad Pro 11″ (3. generace, `iPad13,6`) a nainstalovaný bundle `cz.hackfjfi.hotspotar` 0.1.0 (1). Celé `Documents` bylo úspěšně zkopírováno do ignorovaného adresáře `.cache/night-work-2026-12-05/ipad-documents-initial/`. Potvrzení přenosu je v `ipad-backup-receipt.json` ve stejné cache. Zdrojové soubory na zařízení se neměnily.

| Záznam | Řádky | AR vzorky | GPS | Kompas | Rozpětí AR času |
| --- | ---: | ---: | ---: | ---: | ---: |
| `sensors-285A1DA6-5277-42E1-89D6-5750DED97DD4.jsonl` | 1985 | 706 | 12 | 1265 | 70,509 s |
| `sensors-7D93FFD3-ACA0-4247-900D-65D57D46898E.jsonl` | 128 | 94 | 9 | 23 | 9,301 s |
| `sensors-ABF43DC4-30F4-4B46-98A6-5BAB318A3A8B.jsonl` | 1317 | 538 | 8 | 769 | 53,707 s |

Dlouhý původní záznam má 694 AR vzorků `normal` a 12 `limited`; krátký 85 `normal` a 9 `limited`. Nový má 523 `normal` a 15 `limited`. Nahlášená vodorovná nejistota GPS je u původních měření přibližně 9,9–13,1 m. Nejde o chybu ověřenou proti známé poloze ani o důkaz absolutní přesnosti AR. Žádné ze tří měření neobsahuje zaměření kontrolního bodu. Nový záznam a zbytek `Documents` byly zálohovány do `ipad-documents-0005/` ve stejné cache. Dokumentace nezveřejňuje jejich zeměpisné souřadnice.

## Průběžné ověření

- Výchozí Swift testy: **32 Core + 14 Support** úspěšně. Po úpravách **33 Core + 18 Support** úspěšně. Logy: `core-baseline.log`, `support-baseline.log`, `core-updated.log`, `support-updated.log` v lokální cache.
- Nezávislá read-only revize geometrie na Codexu skončila: potvrdila chybějící vnější rohy pásu, podhodnocení při růstu poloměru do 0,5 m, mizení validního polygonu se sousedními hodnotami `Double` a shodnou horní plochu pásu a obrysu. Připravený worktree byl zastaralý (`d5e0c6b`, bez `app/`), proto revizor četl aktuální hlavní pracovní strom; nic nezměnil.
- Starší tvrzení o chybě kompasu o 90° zatím **není potvrzená závada**: je nutné rozlišit azimut horní hrany zařízení, kterou měří kompas v orientaci portrait, a směr optické osy kamery. Bez důkazu se osa nemění.
- Soukromá pomůcka `.cache/night-work-2026-12-05/main.swift`, zkompilovaná přímo proti aktuálním zdrojům Core a Support, skutečně dekódovala všechny tři záznamy a bez časového čekání přehrála jejich GPS/kompas/AR/reset události podle podmínek aplikace. Nepokrývá `controlTap` a odmítne jej, místo aby jej potichu ignorovala; nenahrazuje kompletní aplikační testy. Log je v `recording-probe.log`.
- Nový záznam: osm přijatých GPS aktualizací, **0 přijatých / 763 odmítnutých způsobilých kompasových aktualizací**, filtr neinicializovaný. Všech 769 kompasových měření hlásí nejistotu 35,777–35,952°, tedy nad stávajícím limitem 25°. Zbylých šest vzorků nemělo způsobilou normální AR pózu. Jde o správné odmítnutí nekvalitního vstupu, nikoli o důvod snížit limit.
- Hlavní pracovní strom: **142 Python testů prošlo**, `ruff check .` úspěšně, `ruff format --check .` potvrdil 56 formátovaných souborů. `cmp AGENTS.md CLAUDE.md` a `git diff --check` jsou bez rozdílů/chyb.
- Samostatný worktree opraveného generátoru `c9b68c5`: **147 Python testů prošlo** za 25,34 s, včetně regresí propadu dávky těsně u zdroje. Log: `repaired-generator-tests.log`. Nejde o dalších 147 odlišných testů nad rámec hlavního stromu; sady se z větší části překrývají.

## Opravy a nasazení kolem 00:14

- `OverlayGeometry.warningRadius` zaokrouhluje rezervu nahoru po 0,25 m; renderer reaguje při změně tohoto konzervativního poloměru. Mezi hranami jsou čtvercové spoje, které obsahují celý kruh požadovaného poloměru; v diagonálách jsou úmyslně širší. Mesh pásu je jedna na vrstvu a její entita se při aktualizaci nemaže. Výplně, pásy a obrysy leží v oddělených výškových pásmech; výkon a obrazové artefakty na fyzickém zařízení ještě nebyly změřeny.
- Triangulace určuje aktivní hrany podle celého severního intervalu, ne zaokrouhleného středu. Přesný případ trojúhelníku s `1.0.nextUp`, opačné pořadí vrcholů, rohy, díry, krátké hrany a malé přírůstky poloměru pokrývají čtyři nové testy Support.
- `FieldModel` při spuštění načte validní dvojici souborů v `Documents`, jinak zachová fallback na vestavěné demo s chybovým hlášením. `SitePackage.synthetic` zachovává původ prázdných syntetických scénářů i přes záznam/replay; nový test Core ověřuje round-trip i starší soubory bez příznaku. UI nyní vysvětluje odmítnutí nepřesného kompasu.
- Nepodepsaný build pro iOS i následný **podepsaný build pro připojené zařízení uspěly**. Logy: `ios-build.log` a `ios-signed-build.log`.
- `xcrun devicectl device install app` a následné `device process launch --terminate-existing` uspěly. Potvrzení: `install-receipt.json`, `launch-receipt.json`. V 00:15 byl potvrzen běžící proces aplikace (PID 715) a všechny tři původní záznamy se stejnou velikostí. Neproběhlo odinstalování, reset zařízení ani změna oprávnění. Vizuální ověření člověkem a terénní přesnost nejsou potvrzené.

## Generátor radiace na výslovnou žádost uživatele

Generování proběhlo z existujícího worktree `<lokální worktree opraveného generátoru>`, HEAD `c9b68c5663302329030deb91999ce7643bd2731b`, tedy s již připravenou opravou propadu u Co-60. Oprava samotná zatím **není přenesena do hlavního pracovního stromu**. Pro nové generování nepoužívat omylem zdejší starý model.

```bash
<repo>/.venv/bin/python -m synthgen make synthetic/scenarios/*.json \
  --out <repo>/synthetic/output/night-20261205-0010/datasets
```

Příkaz se spouštěl z uvedeného opraveného worktree; model se znovu naučil z referenčních dat, nikoli ze starého uloženého modelu. Export použil existující rozpracované `synthgen/arexport.py` a `ar-export` v `<lokální worktree opraveného generátoru>` (tyto změny dosud nejsou commitnuté ani přenesené). Exportér byl spuštěn přes jeho `synthgen.cli.main` s `--relocate-lat` a `--relocate-lon` z posledního GPS vzorku nového soukromého záznamu; přesné souřadnice zůstávají jen v ignorovaných datech. Přemístění je **syntetické demo**, nikoli skutečný zdroj radiace ani zaměřené kontrolní body.

Výsledky jsou lokálně v `synthetic/output/night-20261205-0010/{datasets,ar}/`. Všech 10 scénářů a všechny jejich GeoJSON soubory prošly skutečným Swift loaderem, limitem 4000 vrcholů na import a kontrolou neprázdné triangulace každého polygonu. Prázdné pozadí je očekávaný výsledek, ne chyba.

Exporty byly nahrány do `Documents/scenarios-night-20261205-0010/`; `moved/site.json` a `moved/all-layers.geojson` navíc do aktivních `Documents/site.json` a `Documents/isolines.geojson`. Potvrzení přenosů: `scenarios-upload.json`, `site-upload.json`, `layer-upload.json`. Celá nová složka scénářů byla zpětně stažena do `deployed-scenarios-readback/` a `diff -qr` proti exportu skončil bez rozdílů. Původní složka `Documents/scenarios/` zůstala zachována.

## Další postup

1. Po dalším spuštění ověřit čerstvý stav Gitu, zařízení a nových záznamů; zdejší checkpoint je z přibližně 00:34 Europe/Prague. Tři záznamy jsou zálohované, 10 nových scénářů je v zařízení a aktualizovaná aplikace včetně validace topologie je nainstalovaná a spuštěná. Žádné zdejší změny nebyly commitnuty ani pushnuty.
2. Validace samoprotínání a děr je hotová, viz následující blok. Při dalším rozšiřování nepovolovat vadnou geometrii jen kvůli průchodu exportu; opravit příčinu v exportéru. Bez nezávislé terénní validace stále nejde o bezpečnostní mapu.
3. Zavést testovatelnou společnou logiku live/replay namísto spoléhání jen na soukromou diagnostickou pomůcku; zaměřit se na lifecycle, pozdní senzory po resetu a návrat z přehrávání.
4. Zvážit přenos již hotové opravy generátoru a exportéru z výše uvedených worktrees přes kontrolované patche a testy, bez commitování a bez přepisování cizí práce. Výstupy v iPadu už tuto opravu používají.
5. Změřit složitost geometry/renderer aktualizací; nepřidávat nové funkce jen pro vyplnění času. Vizuální test aktuální verze a nezávislá terénní validace vyžadují člověka. Při novém záznamu vždy nejprve záloha. Nic automaticky necommitovat, nepushovat a nemergovat.

## Validace topologie a druhé nasazení, 00:18–00:34

- Nový interní `PolygonValidation.swift` odmítá samoprotínání, nesousední dotyky hran, nulové plochy, zpětný chod po hraně, díry mimo obal nebo dotýkající se obalu a překryv/vnoření děr. Komponenty jedné `MultiPolygon` nesmějí mít společný úsek hranice ani překryv vnitřků; bodový dotyk a ostrov v díře jsou platné. Překryv odlišných features zůstává povolený pro vnořené dávkové hladiny. Kontrola probíhá v původním lon/lat i po projekci, normalizuje sousední duplicity pouze pro kontrolu, nikoli ve vrácených datech. Predikáty používají `Double`, nejde o obecný geometrický opravný nástroj ani exaktní aritmetiku.
- Import centrálně omezuje celou kolekci na `GeoJSONLoader.maximumVertices = 4000`, včetně uzavíracích a opakovaných bodů. Stejnou konstantu používá aplikace. Test pokrývá přesně povolený počet i součet přes více features.
- Původních devět nových regresí před opravou selhalo se 16 assertions (`polygon-before.log`). Další regresní test pro vepsaný kosočtverec se všemi vrcholy na hranici čtverce odhalil dvě selhání (`polygon-boundary-before.log`): samotné testování vrcholů nestačí. Nyní se kontrolují také otevřené intervaly hran rozdělené v kontaktech s druhou komponentou.
- `PolygonValidationTests.swift` obsahuje 13 nových testů. Starší fixture `SiteDataTests.multiPolygon` byla opravena z trojúhelníku na čtvercový obal: původní deklarovaná díra ve skutečnosti zasahovala do hranice trojúhelníku; žádné assertion nebylo oslabeno.
- Závěrečné výsledky: **46 Core + 18 Support + 142 Python testů prošlo**. Logy: `polygon-final.log`, `support-topology.log`, `python-topology.log`. `ruff check .`, `ruff format --check .` (56 souborů), `cmp AGENTS.md CLAUDE.md` a `git diff --check` jsou bez chyb. Příkazy: `swift test --package-path app/HotspotCore`, `swift test --package-path app/HotspotAR/Support`, `.venv/bin/python -m pytest`, `.venv/bin/ruff check .`, `.venv/bin/ruff format --check .`.
- Soukromá pomůcka byla znovu zkompilována proti aktuálním zdrojům Core/Support a ověřila **46 skutečně stažených GeoJSON souborů v deseti scénářích**, včetně triangulace každého polygonu. Znovu dekódovala a přehrála všechny tři záznamy; nový nadále správně odmítá kompas s nejistotou přibližně 35,8°. Log `polygon-deployed-final.log`. Žádný scénář nebylo nutné upravovat nebo oslabovat validaci.
- Diagnostický benchmark pravidelného polygonu na tomto Macu, neoptimalizovaná lokální knihovna: 100 vrcholů přibližně 0,006 s, 1000 přibližně 0,159 s, 4000 přibližně **2,284 s** (`polygon-benchmark.log`). Jde o jeden běh, nikoli benchmark iPadu. Import běží v aplikaci synchronně a při horním limitu může blokovat UI; přesun validace mimo hlavní actor nebo její měřená optimalizace je vhodný další krok. Tato čísla nedokazují výkon rendereru ani FPS zařízení.
- Podepsaný build z aktuálních zdrojů uspěl (`ios-topology-build.log`). Před instalací celé `Documents` znovu zálohovány do `ipad-documents-pre-topology/`; všechny tři záznamy byly porovnány s předchozí zálohou byte-for-byte. Instalace bez odinstalování a následné spuštění uspěly (`topology-install.json`, `topology-launch.json`). Běžící proces potvrzen jako PID 718 (`topology-processes.json`). Celé `Documents` po instalaci staženy do `ipad-documents-post-topology/`; `diff -qr` proti záloze před instalací je bez rozdílů, včetně aktivní mapy, všech scénářů a záznamů. Vizuální AR ověření neproběhlo.
- Dokumentace veřejného API doplněna o `SitePackage.synthetic`, `GeoAlignFilter.maximumCompassAccuracyDegrees` a `GeoJSONLoader.maximumVertices`; README vysvětlují podporovanou topologii. Další změněné soubory v tomto bloku: `SiteData.swift`, `FieldModel.swift` (sdílená konstanta), nové `PolygonValidation.swift` a `PolygonValidationTests.swift`, opravená fixture v `SiteDataTests.swift`, `README.md`, `app/HotspotCore/{README.md,API.md}`, `AI_USE.md` a tento checkpoint. Existující `.github/workflows/ipad-checks.yml` zůstává nedotčený.
- V 00:32 byla ověřena aktivní opakovaná úloha: příští termín **5. 12. 2026 01:00 Europe/Prague**, poslední stav plánovače `succeeded`. To samo o sobě nepotvrzuje samostatný dokončený pracovní blok. Nepřidávat další duplikované plány.

## Ukončení nočního okna, 07:57 Europe/Prague

- Spuštění v 07:56 CET zjistilo, že do konce autorizovaného okna (08:00) zbývají čtyři minuty. Nebyla zahájena žádná nová práce ani delegace a žádný kód nebyl změněn.
- Opakovaný plán `scheduled-task:6f9c7836-80d6-4f51-9e0e-4e337c77d94d` byl vypnut (`enabled=false`, bez příštího termínu). Jednorázovou úlohu `scheduled-task:501c9370-e04e-40c3-9e82-718be7938db1` (shrnutí v 08:00) jsem nechal beze změny.
- Stav Gitu: větev `fix/sensor-reset-jump`, změny jsou necommitnuté. Nic nebylo commitnuto, pushnuto ani mergnuto. Nesplněné body z „Další postup“ výše zůstávají: sdílená live/replay logika, přesun validace mimo hlavní actor, přenos opravy generátoru a exportéru, vizuální a terénní ověření.

## Domácí test zmenšené scény, 5. 12. ráno (vyhodnoceno ze záznamů)

- Na iPad byla nahrána zmenšená syntetická scéna (5 m a 10 m, `Documents/scenarios-home/`, aktivní 5 m). Zmenšení kolem středu přes UTM; kalibrační body SW/SE/NW 5 m od sebe, `sigma` 0,03 m. Vstupy a skript jsou v ignorované cache (`.cache/day-2026-12-05/`).
- Vyhodnoceny dva nové záznamy (`sensors-7572FA41…`, `sensors-239DDEF8…`, 53 s a 33 s, přehráno přes aktuální `GeoAlignFilter`). **V žádném nebyl zaměřen kontrolní bod**, takže se kalibrace netestovala.
- Sledování ARKit: žádné mezery, jen prvních ~1 s `limited` po startu; dráha cca 5 m. Kompas hlásil nejistotu ~20° (pod limitem 25°), proto se filtr inicializoval z GPS (hAcc 9–13 m) a kompasu, σ polohy 6–12 m. U scény velké 5 m je takové zarovnání bezvýznamné.
- Každá GPS aktualizace (~každých 6 s) posunula překryv o 0,4–0,7 m (max 0,72 m), natočení se měnilo plynule (max 1°/krok). To je pravděpodobně vnímané „poskakování“, ne blikání vykreslováním. Vizuální blikání (z-fighting, přestavba pásu) ze záznamu senzorů posoudit nelze.
- Závěr: test je nutné zopakovat s kalibrací na dvou zemních bodech před chůzí a s kontrolním bodem NW. Neověřeno: přesnost po kalibraci, vizuální stabilita, osa yaw u kompasu.
