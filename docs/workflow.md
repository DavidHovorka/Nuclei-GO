# Společný postup: vstupní data → analýza → GIS → iPad AR

Návod propojuje pipeline a skutečně implementovaný import v HotspotAR. Příkazy jsou pro POSIX shell na macOS/Linuxu a spouštějí se z kořene repozitáře. Instalaci a tabulku všech výsledků obsahuje [README](../README.md#spuštění-analýzy); sestavení iPadu podrobně popisuje [dokumentace aplikace](../app/HotspotAR/README.md). Žádný krok nevyžaduje editaci Pythonu ani Swiftu.

## 1. Získání a kontrola dat

Naklonujte veřejný repozitář a nainstalujte prostředí podle README. Archiv `assignments/4/Dataset.zip` je verzovaný; pipeline jej otevře sama, bez rozbalování. Obsahuje `Hackathon_data.csv`, `Complete_dose_map.tif` a původní `readme.txt`. Data jsou simulovaná, ne měření bezpečnosti skutečné lokality; licenci a autory uvádí README.

Pro vlastní dataset připravte CSV se sloupci `X`, `Y` (easting/northing v metrech), `Z` (výška), `H10` (**Sv/h**, nikoli µSv/h), `ch_0` až `ch_N` (celočíselné počty impulzů). Body musí ležet na pravidelné pravoúhlé mřížce, pořadí řádků nerozhoduje a chybějící body jsou přípustné. Vstupní GeoTIFF je jednopásmový rastr rovněž v **Sv/h**, se stejným CRS a body mřížky, bez natočených os. Nesprávné jednotky dávku změní milionkrát; pipeline je z čísel nepozná. Podrobnosti jsou v [průzkumu datasetu](dataset.md).

## 2. Konfigurace nového datasetu

Pro bezpečnou zkoušku vytvořte kopii konfigurace v ignorované složce `build/`. Následující příkazy vytvoří funkční oddělený běh nad poskytnutými daty; potom v souboru změňte vstupy na nový dataset:

```bash
mkdir -p build
cp config.yaml build/config-new.yaml
.venv/bin/python -c "from pathlib import Path; import yaml; path = Path('build/config-new.yaml'); cfg = yaml.safe_load(path.read_text()); cfg['input']['archive'] = '../assignments/4/Dataset.zip'; cfg['output_dir'] = 'new-results'; cfg['overview']['basemap'] = None; path.write_text(yaml.safe_dump(cfg, sort_keys=False))"
```

Relativní cesty jsou vůči **adresáři konfigurace**, nikoli pracovnímu adresáři shellu. Pro samostatné soubory nastavte `input.archive: null`, `input.csv` a `input.geotiff` na jejich cesty; pokud GeoTIFF nemáte, nastavte `input.geotiff: null` a ponechte `dose.source: csv`. U ZIPu jsou `csv` a `geotiff` názvy členů archivu, nikoli cesty vedle ZIPu.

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

Tyto příkazy fungují s právě vytvořenou konfigurací; u nového datasetu nejprve upravte její vstupy:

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
5. **`view3d` (Ú4):** `view3d/index.html` je samostatný stolní 3D model s terénem DMR5G a ortofotem ČÚZK, na který jsou položené izolinie, rastr dávky a mapy radionuklidů; `view3d/scene.json` zaznamenává původ podkladů. Otevřete jej v prohlížeči (Three.js se načítá z CDN). Bez sítě nebo s `view3d.dem_url: null` vznikne rovná plocha. Podrobnosti v [README](../README.md#3d-stolní-prohlížeč-úroveň-4).
6. **`export`:** vznikají `dose_uSv_h.tif`, volitelné `dose_uSv_h.png`, `results.kmz` a `manifest.json`. Export podle potřeby sám spustí izolinie, spektra a mapy, **ne však přehled**, protože ten může stahovat podklad.

**Závěrečný konzistentní balíček vytvořte jedním společným během**, nikoli jen posledním příkazem `export`:

```bash
.venv/bin/python -m hotspots --config build/config-new.yaml
```

Manifest obsahuje jen dokumenty vytvořené v daném běhu, takže po samotném `export` úmyslně neodkazuje starý přehled. Přepínač `--steps` lze kombinovat; pořadí je vždy `overview`, `isolines`, `spectra`, `maps`, `view3d`, `export`. Starší soubory ve výstupní složce se automaticky nemažou. `--debug` může odhalit soukromé cesty nebo data; jeho log nesdílejte bez kontroly.

## 4. Kontrola v GIS a předání výsledků

V QGIS otevřete `overview_geotiff_uSv_h.tif`, `dose_uSv_h.tif` a `isolines_total.geojson`. Rastry mají projektovaný EPSG a sever nahoře; GeoJSON je RFC 7946 ve WGS 84 s pořadím `[lon, lat]`. Zkontrolujte shodu vrstev, jednotky a rozsah. Obrázky přehledu mají popisky, nejsou georeferencovanou dlaždicí k importu. V Google Earth otevřete `results.kmz`, který balí zvolený analytický zdroj dávky a mapy kandidátů. Samostatný vstupní GeoTIFF se do KMZ podruhé nepřidává.

Předejte celou výstupní složku, použitou konfiguraci a identifikaci vstupního datasetu; neměňte relativní cesty souborů odkazovaných manifestem. Původní archiv nepřepisujte. Verzované `results/` jsou výsledky výchozího datasetu; odlišná data a kalibrační body necommitujte omylem. Přehledy s podkladem závisí na dostupných dlaždicích a nejsou zárukou bitové reprodukovatelnosti.

## 5. Import do iPadu

**HotspotAR neimportuje `manifest.json`, KMZ, ZIP, GeoTIFF ani PNG.** Import je výběr jednoho JSON/GeoJSON přes Apple Files (`FieldView.fileImporter` → `FieldModel.importFile`). `site.json` negeneruje Python pipeline: připravte jej z ověřených souřadnic lokality a kontrolních bodů podle [schématu aplikace](../app/HotspotAR/README.md#schéma-sitejson).

1. Nainstalujte aplikaci na fyzický iPad přes Xcode podle její dokumentace. Povolte kameru a přesnou polohu. Vestavěné syntetické demo není vaše lokalita.
2. Připravte `site.json`: `schemaVersion: 1`, `origin` v EPSG:3045, seznam `controlPoints` s unikátními `id`, `utm.easting`, `utm.northing`, kladným `sigma` v metrech a `kind: ground` nebo `distantTarget`. Zajistěte alespoň **dva prostorově oddělené, fyzicky rozpoznatelné zemní body** a třetí nezávislý kontrolní bod. Souřadnice nesmí být odhadnuté z dávkové mapy. Příklady čísel ve schématu nejsou zaměřené body vaší lokality. Pro syntetická data zachovejte `synthetic: true`.
3. Aplikace má projekci pro **EPSG:3045**, i když Python umí další lokální CRS. Při jiném CRS převeďte `origin` a kontrolní body v GIS do EPSG:3045; GeoJSON z pipeline už je ve WGS 84. Pro jinou oblast než UTM 33N ověřte/rozšiřte projekční podporu aplikace, nepřejmenovávejte jen EPSG.
4. Přeneste `site.json` a `isolines_total.geojson` přes AirDrop nebo iCloud Drive do aplikace Soubory na iPadu. Zastavte nahrávání a kalibraci; import není povolen při jejich běhu ani jako výměna lokality uvnitř načteného replay. Z replay se nejprve vraťte přes **Live / restart**.
5. V **Import → Site / calibration JSON** vyberte `site.json`; tím se vymažou předchozí vrstvy. Potom v **Import → GeoJSON layer** vyberte `isolines_total.geojson`. Import **nahrazuje aktuální sadu vrstev**, nepřidává soubor k dřívějším. Resetuje kameru, kalibraci je nutné obnovit.
6. GeoJSON musí být `FeatureCollection` s `Polygon`/`MultiPolygon`, uzavřenými neprůsečnými prstenci a souřadnicemi `[lon, lat]`. Soubor smí mít nejvýše **32 MiB**; validátor navíc omezuje **celkový počet vrcholů na 4 000**, včetně uzavíracích bodů všech prstenců. Dávková vlastnost `level_uSv_h` určuje barvu a legendu. Nuklidové `level_cps` není dávkový práh: takový polygon lze zobrazit, ale bez `level_uSv_h` má obecnou fialovou barvu, nikoli automatickou cps legendu a škálu manifestu.
7. Při dalším spuštění aplikace zkusí dvojici přesně pojmenovaných `site.json` a `isolines.geojson` ve vlastním `Documents`, jinak vestavěné demo. Výběr přes **Import** tato data do `Documents` automaticky neukládá. Trvalé přednačtení vyžaduje samostatné vložení obou souborů do tohoto adresáře (GeoJSON přejmenujte na `isolines.geojson`), nikoli jen do libovolné složky v Souborech.

Pro skutečnou lokalitu ponechte `relocation: null`. U demonstračního přesunu vyplňte app-specifické `relocation.dE`, `dN`, `rotationDeg`, `pivot` podle schématu aplikace; nejsou totožné s klíči Python konfigurace (`anchor_source`, `anchor_target`, `rotation_deg`) a aplikace nečte jejich manifest. Stejná transformace v aplikaci platí pro mapu, počátek a kontrolní body. Přesun neaplikujte dvakrát.

## 6. Kalibrace a nezávislé ověření v terénu

Kalibrujte z dostupného okraje plochy; aplikace není oprávnění vstupovat do potenciálně nebezpečné oblasti. Postup odpovídá rozhraní s jednotlivými tlačítky bodů:

1. Miřte na texturovanou zem, dokud `Tracking` není `normal`. GPS a kompas poskytují počáteční odhad; s jediným bodem ještě není spolehlivě určeno natočení.
2. Podržte křížek na prvním známém bodu a v sekci **Calibration** stiskněte **Sample <id>** u správného bodu. Odběr má sedm pokusů po 100 ms, vyžaduje nejméně pět raycastů na horizontální povrch do 8 m a odchylku všech přijatých vzorků od mediánu pod 25 cm. Při odmítnutí zamiřte níže nebo zlepšete texturu/sledování.
3. Zaměřte druhý prostorově oddělený bod jeho vlastním tlačítkem. Dva odlišné body spustí rigidní fit posunu a natočení (bez změny měřítka). Opakované zaměření téhož bodu druhý bod nenahrazuje. Po určení natočení dvěma body **filtr kompas ignoruje**, aby magnetická chyba neotáčela už zkalibrovanou mapu.
4. Po každém bodu se překryv přepne na nový fit okamžitě, bez pomalého vyhlazování. Po dvou zaměřených bodech se zobrazí značky známých zemních bodů: **zelené** pro zaměřené a **oranžové** v očekávané poloze dosud nezaměřených. Malé reziduum u použitých bodů měří kvalitu fitu, **ne nezávislou přesnost**.
5. Nejdříve ověřte shodu na **třetím bodě, který dosud nebyl použit ve fitu**; zaznamenejte skutečnou odchylku v metrech. Až poté jej případně přidejte do kalibrace. Vzdálený známý cíl lze zaměřit přes **Sight distant target**, musí být dále než 30 m. To nenahrazuje nezávislou kontrolu.
6. Kontrolujte polohovou a úhlovou nejistotu i rezervu na vzdálené hranici, ne pouze zelenou barvu bodu. Po delší chůzi, ztrátě sledování, resetu nebo návratu do aplikace ověřte nezávislý bod; při neshodě kalibraci opakujte. Úplný restart / reset sezení obnoví použití kompasu, dokud natočení opět neurčí dva body.

## 7. Omezení a přejímka

- Běžná GPS (řádově metry) a kompas (stupně až desítky stupňů, zvlášť u kovů a v budovách) nestačí pro přesné překrytí. Kalibrace neopraví chybu souřadnic samotných radiačních dat nebo kontrolních bodů.
- AR používá **lokální horizontální rovinu země**, nikoli geodetický 3D model terénu. Sklon, schody, nerovnosti, špatná textura, proměnlivé světlo a drift ARKitu mohou způsobit chybu. Hodnoty `Z` z CSV se nepřevádějí na terénní mesh aplikace. 3D terénní prohlížeč a import rastrů nejsou dokončená funkce tohoto propojení.
- Čisté četnosti nelze bez účinnostní kalibrace převést na Bq ani dílčí µSv/h. Slabé radionuklidy mohou zakrýt Comptonovo kontinuum silného zdroje; nedosažený práh neprokazuje bezpečnost.
- Testy Pythonu ověřují výpočty a exporty, nikoli fyzickou přesnost iPadu. Před předvedením otestujte import, dvoubodovou kalibraci, nezávislou kontrolu, chůzi a obnovení sledování na zařízení; metodika je v [rešerši fúze](research/fuze-polohy-gps-arkit.md). Senzorové záznamy obsahují polohu; sdílejte je vědomě a neukládejte jako CI fixture.
- Kontrolní seznam: správný dataset a CRS → oddělené výsledky → legenda a poloha GeoTIFFu → dosažené izolinie → doložené spektrální verdikty → GIS kontrola → správná dvojice souborů v iPadu → alespoň dva známé body → nezávislá terénní kontrola. Dozimetr zůstává hlavní ochranou, AR není bezpečnostní systém.
