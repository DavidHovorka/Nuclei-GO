# Společný postup: vstupní data → analýza → GIS → iPad AR

Návod propojuje pipeline s implementovaným importem v Nuclei GO. Příkazy pro POSIX shell spouštějte z kořene repozitáře na macOS nebo Linuxu. Instalaci popisuje [instalační návod](instalace.md), výsledky shrnuje [README](../README.md#co-předkládáme-porotě) a sestavení iPadu vysvětluje [dokumentace aplikace](../app/HotspotAR/README.md). K žádnému kroku není třeba upravovat Python ani Swift.

## 1. Získání a kontrola dat

Naklonujte veřejný repozitář a nastavte prostředí podle README. Pipeline otevře verzovaný archiv `assignment/Dataset.zip` bez rozbalování. Archiv obsahuje `Hackathon_data.csv`, `Complete_dose_map.tif` a původní `readme.txt`. Jde o simulovaná data, nikoli o měření bezpečnosti skutečné lokality. Licence a autoři jsou uvedeni v README.

Pro vlastní dataset připravte CSV se sloupci `X`, `Y` (easting/northing v metrech), `Z` (výška), `H10` (**Sv/h**, nikoli µSv/h), `ch_0` až `ch_N` (celočíselné počty impulzů). Body musí ležet na pravidelné pravoúhlé mřížce, pořadí řádků nerozhoduje a chybějící body jsou přípustné. Vstupní GeoTIFF je jednopásmový rastr rovněž v **Sv/h**, se stejným CRS a body mřížky, bez natočených os. Nesprávné jednotky dávku změní milionkrát; pipeline je z čísel nepozná. Podrobnosti jsou v [průzkumu datasetu](dataset.md).

## 2. Konfigurace nového datasetu

Zkoušejte v kopii konfigurace v ignorované složce `build/`. Následující příkazy připraví samostatný běh nad dodanými daty. Potom upravte vstupy v souboru pro nový dataset:

```bash
mkdir -p build
cp config.yaml build/config-new.yaml
.venv/bin/python -c "from pathlib import Path; import yaml; path = Path('build/config-new.yaml'); cfg = yaml.safe_load(path.read_text()); cfg['input']['archive'] = '../assignment/Dataset.zip'; cfg['output_dir'] = 'new-results'; cfg['overview']['basemap'] = None; path.write_text(yaml.safe_dump(cfg, sort_keys=False))"
```

Relativní cesty se vztahují k **adresáři konfigurace**, ne k pracovnímu adresáři shellu. U samostatných souborů nastavte `input.archive: null` a do `input.csv` a `input.geotiff` zadejte jejich cesty. Bez GeoTIFFu nastavte `input.geotiff: null` a ponechte `dose.source: csv`. U ZIPu jsou `csv` a `geotiff` názvy členů archivu, ne cesty k souborům vedle ZIPu.

| Nastavení | Co ověřit před spuštěním |
| --- | --- |
| `input.crs` | Skutečný projekční EPSG dat s osami východ/sever v metrech a lokálním zkreslením do 2 %; pro poskytnutá data EPSG:3045. Změna klíče není reprojekce dat. |
| `output_dir` | Nový adresář, např. `new-results` vedle konfigurace; nesměšujte datasety. |
| `spectrum.live_time_s` | Živá doba měření každého spektra, výchozí 180 s. Jediná hodnota platí pro celý dataset. |
| `spectrum.channel_width_kev`, `offset_kev` | Lineární energetická kalibrace; kanál k pokrývá interval offset + k × šířka až offset + (k+1) × šířka. |
| `spectrum.fwhm_662_rel` | Rozlišení detektoru (výchozí NaI(Tl), 0,07 při 662 keV); model škáluje FWHM s odmocninou energie. |
| `dose.source`, `smoothing_sigma_m` | Zdroj CSV/GeoTIFF a vyhlazení izolinií v metrech; pro ostré hotspoty začněte bez vyhlazení. GeoTIFF s no-data nelze použít jako analytický zdroj. |
| `overview.basemap`, `geotiff` | `null` vypne síťové dlaždice, `geotiff: true` přidá samostatný GeoTIFF přehled i při analytickém zdroji CSV. |
| `isolines.levels_uSv_h` | Kladné rostoucí prahy; zachovejte požadované 1, 10, 100 µSv/h. Nedosažené prahy nevytvoří neexistující hotspot. |
| `nuclides` | Kandidáti, linie v keV, okna píku a dvě boční pásma kontinua. Okna musí odpovídat kalibraci a detektoru. `present: auto` je výchozí; `true/false` vědomě přepisuje verdikt. |
| `spectra` | Kvantily horkých/chladných bodů, `detection_z` a vyhlazení pro detekci. |
| `maps` | Vyhlazení v metrech, úrovně cps (`auto` nebo seznam), mez významnosti a minimální plocha polygonu v m². |
| `outputs` | Zapnutí KMZ a PNG překryvů; surové GeoTIFFy a GeoJSON zůstávají hlavními geografickými výstupy. |
| `relocation` | Pro skutečnou lokalitu `null`. Přesun pro demonstraci je metadata zobrazení, ne změna analytických souřadnic. Není automaticky převzat do `site.json`. |

## 3. Jednotlivé kroky analýzy

Následující příkazy používají vytvořenou konfiguraci. U nového datasetu nejprve upravte její vstupy:

```bash
.venv/bin/python -m hotspots --config build/config-new.yaml --steps overview
.venv/bin/python -m hotspots --config build/config-new.yaml --steps isolines
.venv/bin/python -m hotspots --config build/config-new.yaml --steps spectra
.venv/bin/python -m hotspots --config build/config-new.yaml --steps maps
.venv/bin/python -m hotspots --config build/config-new.yaml --steps export
```

1. **`overview` (Ú0):** `rough.png` zobrazí zvolený zdroj dávky. `overview_geotiff.png` zobrazí vstupní GeoTIFF s jednotkami µSv/h, CRS, měřítkem a severem; `overview_geotiff_uSv_h.tif` umožní stejná data otevřít v GIS. Zkontrolujte orientaci a polohu vůči podkladu; offline je podklad šedý.
2. **`isolines` (Ú1):** `isolines_total.geojson` obsahuje oblasti nad prahy `level_uSv_h`, obrázek `isolines_total.png` umožní kontrolu a `isolines_total_summary.json` uvádí dosažené prahy, plochy, počty polygonů a porovnání CSV/GeoTIFF. Na původních datech není dosaženo 100 µSv/h.
3. **`spectra` (Ú2):** `summary_spectrum.png` je sumární spektrum, `hot_vs_cold_spectra.png` porovnává horké/chladné body, `nuclide_fits.png` ukazuje fit píků. `nuclides.md` vysvětluje verdikty a anomálie, `nuclides.json` je jejich strojový protějšek. Identifikace kombinuje prostorovou významnost čisté četnosti a fit píků nad kontinuem, nikoli pouhý výskyt maxima.
4. **`maps` (Ú3):** pro každého kandidáta vzniká `maps/<nuclide>_cps.tif` (surová čistá četnost), `.geojson` (oblasti nad `level_cps`) a případně `.png` (průhledný překryv). `maps/nuclide_maps.png` je souhrnný obrázek. Čistá četnost není aktivita Bq ani příspěvek k dávce.
5. **`view3d` (Ú4):** `view3d/index.html` je samostatný stolní 3D model s terénem DMR5G a ortofotem ČÚZK, na který jsou položené izolinie, rastr dávky a mapy radionuklidů; `view3d/scene.json` zaznamenává původ podkladů. Otevřete jej v prohlížeči (Three.js je ve výchozím režimu vložený přímo v HTML). Bez sítě nebo s `view3d.dem_url: null` vznikne rovná plocha. Podrobnosti v [návodu 3D prohlížeče](prohlizec-3d.md).
6. **`export`:** vznikají `dose_uSv_h.tif`, volitelné `dose_uSv_h.png`, `results.kmz` a `manifest.json`. Export podle potřeby sám spustí izolinie, spektra a mapy, **ne však přehled**, protože ten může stahovat podklad.

**Závěrečný konzistentní balíček vytvořte jedním společným během.** Samotný poslední příkaz `export` nestačí:

```bash
.venv/bin/python -m hotspots --config build/config-new.yaml
```

Manifest uvádí jen dokumenty vytvořené v daném běhu. Po samotném `export` proto záměrně neodkazuje na starý přehled. Přepínač `--steps` lze kombinovat; pořadí kroků je vždy `overview`, `isolines`, `spectra`, `maps`, `view3d`, `export`. Starší soubory ve výstupní složce se nemažou. `--debug` může odhalit soukromé cesty nebo data, proto jeho log před sdílením zkontrolujte.

## 4. Kontrola v GIS a předání výsledků

V QGIS otevřete `overview_geotiff_uSv_h.tif`, `dose_uSv_h.tif` a `isolines_total.geojson`. Rastry používají projektovaný EPSG a mají sever nahoře. GeoJSON odpovídá RFC 7946, používá WGS 84 a pořadí `[lon, lat]`. Zkontrolujte shodu vrstev, jednotky a rozsah. Obrázky přehledu mají popisky, ale nejsou georeferencované dlaždice k importu. V Google Earth otevřete `results.kmz`; obsahuje zvolený analytický zdroj dávky a mapy kandidátů. Vstupní GeoTIFF se do KMZ nepřidává podruhé.

Předejte celou výstupní složku, použitou konfiguraci a identifikaci vstupního datasetu. Neměňte relativní cesty souborů, na které odkazuje manifest, ani nepřepisujte původní archiv. Verzované `results/` obsahují výsledky výchozího datasetu. Dávejte pozor, abyste omylem necommitnuli jiné datasety ani kalibrační body. Přehledy s podkladem závisí na dostupných dlaždicích, a proto nejsou zaručeně bitově reprodukovatelné.

## 5. Import do iPadu

Nuclei GO načítá přes `manifest.json` celou výstupní složku pipeline. Podporuje izolinie dávky (`level_uSv_h`, µSv/h), obrysy čistých četností radionuklidů (`level_cps`, counts/s) a georeferencované PNG rastry položené na rovinu země. Aplikace nečte KMZ, ZIP ani GeoTIFF. Kód a limity importu popisuje [README](../README.md#import-analytických-výsledků-do-ipadu).

1. Nainstalujte aplikaci na fyzický iPad přes Xcode podle [její dokumentace](../app/HotspotAR/README.md). Povolte kameru a přesnou polohu. Vestavěné syntetické demo není vaše lokalita.
2. Spusťte krok `export` s `outputs.png_overlays: true` (bez PNG se načtou jen polygony).
3. Přeneste **celou** výstupní složku včetně `maps/` přes AirDrop nebo iCloud Drive do aplikace Soubory. Relativní cesty v manifestu neměňte.
4. Pro vlastní kontrolní body připravte `site.json` (`schemaVersion: 1`, `origin` v EPSG:3045, `controlPoints` s unikátními `id`, `utm.easting`, `utm.northing`, kladným `sigma` v metrech a `kind: ground` nebo `distantTarget`) podle [schématu aplikace](../app/HotspotAR/README.md#schéma-sitejson). Zajistěte alespoň **dva prostorově oddělené, fyzicky rozpoznatelné zemní body** a třetí nezávislý kontrolní bod. Souřadnice nesmí být odhadnuté z dávkové mapy. Krok `controlpoints` (`python -m hotspots --steps controlpoints`, potřebuje síť) vytvoří `results/site.json` automaticky z bodových polí a katastru ČÚZK a z OSM, viz [návodu kontrolních bodů](kontrolni-body.md); jeho výběr před výjezdem zkontrolujte podle místopisů a výřezů ortofota. Aplikace počítá v **EPSG:3045 / UTM 33N**; při jiném CRS převeďte body v GIS.
5. Zastavte nahrávání a kalibraci a z offline přehrávání se vraťte přes **Live / restart**. Pak **Import → Site / calibration JSON** (`site.json`, vymaže vrstvy) a **Import → Analysis results folder / manifest** (vyberte složku). Bez `site.json` odvodí aplikace počátek ze středu mřížky v manifestu, ale nemá kontrolní body pro kalibraci.
6. Další soubory **GeoJSON layer** (lze vybrat víc najednou) se ke kolekci přidávají. Každá vrstva má v seznamu vlastní přepínač, úrovně a jednotku. Celkový limit je 4000 polygonových vrcholů; výchozí dataset má zhruba 3300.
7. Jiný dataset: **Clear all layers**, importujte jeho složku a znovu kalibrujte. Nové sestavení aplikace není potřeba.
8. Senzorový záznam se s vrstvami z manifestu nespustí (vrstvy se do JSONL neukládají). Pro záznam vrstvy vymažte a načtěte GeoJSON.

**Test mimo skutečnou lokalitu:** příkaz `python -m scripts.make_field_test_site --side 5 --out site-field-5m.json` vytvoří lokalitu s páskovým trojúhelníkem A, B, C. Na místě importujte `site.json`, stůjte na A, miřte na B a stiskněte **Place site here**. Pak importujte výsledky a zaměřte A a B. Podrobnosti uvádí [README](../README.md#test-v-terénu-mimo-skutečnou-lokalitu).

**Přesun (`relocation`):** všechny importy sdílejí jednu konfiguraci `SitePackage.Relocation`. Při prvním importu po vymazání se do ní převede přesun z manifestu. Po importu `site.json` platí přesun lokality pro všechny vrstvy. Pro skutečnou lokalitu ponechte `relocation: null` a přesun neaplikujte dvakrát.

## 6. Kalibrace a nezávislé ověření v terénu

Kalibrujte z dostupného okraje plochy. Aplikace není důvodem vstoupit do potenciálně nebezpečné oblasti. Postup odpovídá rozhraní, kde má každý bod vlastní tlačítko:

1. Miřte na texturovanou zem, dokud `Tracking` není `normal`. GPS a kompas poskytují počáteční odhad; s jediným bodem ještě není spolehlivě určeno natočení.
2. Podržte křížek na prvním známém bodu a v sekci **Calibration** stiskněte **Sample <id>** u správného bodu. Odběr má sedm pokusů po 100 ms, vyžaduje nejméně pět raycastů na horizontální povrch do 8 m a odchylku všech přijatých vzorků od mediánu pod 25 cm. Při odmítnutí zamiřte níže nebo zlepšete texturu/sledování.
3. Zaměřte druhý prostorově oddělený bod jeho vlastním tlačítkem. Dva odlišné body spustí rigidní fit posunu a natočení (bez změny měřítka). Opakované zaměření téhož bodu druhý bod nenahrazuje. Po určení natočení dvěma body **filtr kompas ignoruje**, aby magnetická chyba neotáčela už zkalibrovanou mapu.
4. Po každém bodu se překryv přepne na nový fit okamžitě, bez pomalého vyhlazování. Po dvou zaměřených bodech se zobrazí značky známých zemních bodů: **zelené** pro zaměřené a **oranžové** v očekávané poloze dosud nezaměřených. Malé reziduum u použitých bodů měří kvalitu fitu, **ne nezávislou přesnost**.
5. Nejdříve ověřte shodu na **třetím bodě, který dosud nebyl použit ve fitu**; zaznamenejte skutečnou odchylku v metrech. Až poté jej případně přidejte do kalibrace. Vzdálený známý cíl lze zaměřit přes **Sight distant target**, musí být dále než 30 m. To nenahrazuje nezávislou kontrolu.
6. Kontrolujte polohovou a úhlovou nejistotu i rezervu na vzdálené hranici, ne pouze zelenou barvu bodu. Po delší chůzi, ztrátě sledování, resetu nebo návratu do aplikace ověřte nezávislý bod; při neshodě kalibraci opakujte. Úplný restart / reset sezení obnoví použití kompasu, dokud natočení opět neurčí dva body.

## 7. Omezení a přejímka

- Běžná GPS (řádově metry) a kompas (stupně až desítky stupňů, zvlášť u kovů a v budovách) nestačí pro přesné překrytí. Kalibrace neopraví chybu souřadnic samotných radiačních dat nebo kontrolních bodů.
- AR používá **lokální horizontální rovinu země**, nikoli geodetický 3D model terénu. Sklon, schody, nerovnosti, špatná textura, proměnlivé světlo a drift ARKitu mohou způsobit chybu. Hodnoty `Z` z CSV se nepřevádějí na terénní mesh aplikace a PNG rastry leží na rovině země, ne na terénu.
- Čisté četnosti nelze bez účinnostní kalibrace převést na Bq ani dílčí µSv/h. Slabé radionuklidy mohou zakrýt Comptonovo kontinuum silného zdroje; nedosažený práh neprokazuje bezpečnost.
- Testy Pythonu ověřují výpočty a exporty, nikoli fyzickou přesnost iPadu. Před předvedením otestujte import, dvoubodovou kalibraci, nezávislou kontrolu, chůzi a obnovení sledování na zařízení; metodika je v [rešerši fúze](research/fuze-polohy-gps-arkit.md). Senzorové záznamy obsahují polohu; sdílejte je vědomě a neukládejte jako CI fixture.
- Kontrolní seznam: správný dataset a CRS → oddělené výsledky → legenda a poloha GeoTIFFu → dosažené izolinie → doložené spektrální verdikty → GIS kontrola → správná dvojice souborů v iPadu → alespoň dva známé body → nezávislá terénní kontrola. Dozimetr zůstává hlavní ochranou, AR není bezpečnostní systém.
