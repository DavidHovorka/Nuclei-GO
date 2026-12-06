# Metody analýzy (úrovně 0 až 3)

Krok `overview` vykreslí nevyhlazené hodnoty H*(10) (zdroj podle `dose.source`, viz úroveň 1) v původním projekčním systému (`input.crs`) nad podkladové dlaždice `contextily`. Výchozí podklad `CUZK.Ortofoto` je Ortofoto ČR ze služby ČÚZK `ORTOFOTO_WM`, otevřená data pod licencí CC BY 4.0; atribuce je přímo v obrázku. Jiný podklad lze zadat názvem poskytovatele `contextily`/`xyzservices`. Barevná škála je pevná a navázaná na bezpečnostní prahy (0,2 / 1 / 2 / 5 / 10 / 100 µSv/h), takže stejná barva znamená stejný příkon v každém datasetu a nulová dávka nezpůsobí chybu logaritmické škály. Při `overview.basemap: null` nebo při selhání stahování (offline režim) se obrázek zapíše bez podkladové mapy a pipeline vypíše informaci o vypnutí podkladu nebo varování při chybě.

![Přehled dávkového příkonu nad podkladovou mapou](../results/rough.png)

Při `overview.geotiff: true` (výchozí) a dostupném `input.geotiff` navíc vzniká **`overview_geotiff.png` přímo z hodnot `Complete_dose_map.tif` uvnitř poskytnutého ZIPu**, nikoli z CSV. `rough.png` nadále používá `dose.source` (v `config.yaml` výchozí `mean`, tj. průměr CSV a GeoTIFFu). GeoTIFF se validuje proti CRS a mřížce CSV, převede ze Sv/h do µSv/h a zobrazí se vlastní legendou, měřítkem v metrech, šipkou mřížkového severu a CRS a zdrojem v titulku. Oba přehledy mají stejnou pevnou barevnou škálu a podporují `overview.basemap: null`. `overview_geotiff_uSv_h.tif` je geografický export pro GIS (není původní soubor byte-for-byte; zachovává hodnoty v nových jednotkách a správně orientuje pixely). Chybějící pixely zůstávají průhledné / `NaN`. Při nepoužitelném GeoTIFFu a zdroji CSV se samostatný přehled vynechá s varováním; při zdroji GeoTIFF je chyba fatální. `overview.geotiff: false` doplňkový výstup vypne. Manifest odkazuje tyto dva soubory jen tehdy, když skutečně vznikly v aktuálním běhu, nikoli na zbytky předchozího běhu. KMZ nadále obsahuje analytický zdroj z `dose.source`, ne druhou kopii GeoTIFFu.

![Poskytnutý GeoTIFF nad podkladovou mapou](../results/overview_geotiff.png)

### Úroveň 1: izolinie dávkového příkonu

- **Zdroj hodnot:** ve výchozím nastavení průměr sloupce `H10` z CSV a GeoTIFFu v každém bodě mřížky (`dose.source: mean`). Oba soubory obsahují stejné pole s nezávislou realizací šumu (asi 3,9 % v každém bodě, rozdíl bodů má směrodatnou odchylku 5,5 %), takže průměr sníží rozptyl šumu na polovinu, aniž by snížil maxima hotspotů jako prostorové vyhlazení. Izolinie spočítané zvlášť z CSV a zvlášť z GeoTIFFu se překrývají s IoU 0,976 / 0,964 / 0,959 / 0,955 (úrovně 1 / 2 / 5 / 10 µSv/h); izolinie z průměru se překrývají s každou z nich s IoU 0,974 až 0,988. Průměr je tedy blíž oběma realizacím i skutečnému poli bez šumu než kterákoli z nich samotná. Samotné CSV nebo GeoTIFF lze zvolit přes `dose.source: csv` nebo `geotiff`.
- **Polygony:** každá úroveň je jeden prvek typu MultiPolygon pokrývající oblast, kde H*(10) ≥ úroveň. Mezi body mřížky se hodnoty lineárně interpolují (algoritmus marching squares, knihovna `contourpy`). Oblasti zasahující k okraji plochy jsou uzavřené podél okraje měření. Prstence mají orientaci podle RFC 7946.
- **Vyhlazení:** ve výchozím nastavení žádné (`dose.smoothing_sigma_m: 0`). Gaussovo vyhlazení s σ = 1 m sníží maximum centrálního hotspotu ze 47,6 na 28,6 µSv/h a s σ = 2 m na 16,0 µSv/h. Plocha izolinie 1 µSv/h přitom vzroste o 1,3 % (σ = 1 m) a 5,3 % (σ = 2 m), plocha malé oblasti 10 µSv/h o 12,0 % a 4,9 %. Vyhlazení tedy výrazně snižuje maxima a u malých oblastí mění i jejich plochu, proto ponecháváme surové hodnoty.
- **Úrovně:** 1, 10 a 100 µSv/h podle zadání a navíc 2 a 5 µSv/h, na kterých se tři hotspoty oddělí. Úroveň **100 µSv/h není v poskytnutých datech dosažena** (maximum průměru je 47,6 µSv/h, v samotném CSV 49,6 µSv/h). Úroveň 10 µSv/h je citlivá na šum: oba jižní hotspoty mají v průměru maxima 9,83 a 9,36 µSv/h (v CSV 9,94 a 9,50 µSv/h), tedy těsně pod hranicí.

![Izolinie dávkového příkonu H*(10) nad rastrem dávky](../results/isolines_total.png)

### Úroveň 2: identifikace radionuklidů

Krok `spectra` vyhodnocuje všechny kandidátní radionuklidy automaticky (`present: auto`, ruční přepsání `true`/`false` v `config.yaml` zůstává možné). Radionuklid je označen jako **přítomen**, jen když současně uspěje v mapě vyhlazené čisté četnosti i v gaussovském fitu píků na polynomiálním kontinuu v rozdílovém spektru (okolí kandidáta minus chladné body) alespoň na úrovni `5 σ`, přičemž všechny skupiny linií nuklidu musí být významné a nejistoty respektují zjištěné kvantum počtů (`6 × N`). Mapa používá čisté četnosti po strippingu (viz úroveň 3) a nejistota fitu píku obsahuje 1 % kontinua pod píkem, protože tvar Comptonova kontinua velmi silného zdroje polynom vystihne jen s touto přesností; bez tohoto členu by vedle hotspotů Cs-137 vznikal falešný pík Ir-192. Volbu energetických oken dokumentuje [`docs/windows.md`](windows.md), postup a ověření na 119 syntetických scénářích se všemi čtyřmi kandidáty (žádný chybný verdikt, reprodukovatelné skriptem `scripts/validate_detection.py`) a detekční meze [`docs/nuclides.md`](nuclides.md) a vygenerovaný report [`results/nuclides.md`](../results/nuclides.md).

| Radionuklid | Verdikt (poskytnutá data) | Skóre | Mapa (σ) | Spektrum (σ) |
| --- | --- | ---: | ---: | ---: |
| Cs-137 | **přítomen** | 263,9 | 1863 | 263,9 |
| Co-60 | **přítomen** | 60,5 | 60,5 | 67,6 |
| Co-57 | nepřítomen | 3,1 | 3,1 | 4,1 |
| Ir-192 | nepřítomen | 3,3 | 4,1 | 3,3 |

**Pozorovaná anomálie v poskytnutých datech:** centrální maximum příkonu dávky (47,6 µSv/h v průměru CSV a GeoTIFFu, 49,6 µSv/h v samotném CSV, v bodě E = 458178, N = 5549534) je téměř bodové (ve 3 m klesá na 8,5 µSv/h), zatímco celková četnost impulzů spektrometru se v okolí téměř nemění (712 vs. 703 cps) a signál Co-60 je prostorově široký (11,2 cps ve středu vs. 8,4 cps ve 3 m). Podrobnosti jsou v [`results/nuclides.md`](../results/nuclides.md).

**Nevysvětlené místní píky („co tam je, co by tam být nemělo“):** krok `spectra` navíc prohledává úzká energetická pásma (60 až 1600 keV) a hledá místní přebytek, který nevysvětlí silné zdroje ani pozadí, a každý potvrzuje fitem fotopíku v rozdílovém spektru proti okolí (modul `hotspots/anomalies.py`, výsledek v `nuclides.json` pod klíčem `unexplained_features`). V poskytnutých datech našel dva útvary, které neodpovídají žádnému kandidátovi ani linii přírodního pozadí: kompaktní pík **272 keV** v bodě E = 458150, N = 5549521 (asi 15 m západně od jihozápadního hotspotu Cs-137, 12 σ) a lineární útvar **384 keV** dlouhý desítky metrů v severozápadní části plochy kolem bodu E = 458150, N = 5549558 (7 σ). V syntetických datech, která takové útvary neobsahují, nehlásí nic. Obě místa doporučujeme ověřit ručním spektrometrem.

![Nevysvětlené místní píky v poskytnutých datech](img/analysis-unexplained-peaks.png)

![Sumární spektrum všech měřicích bodů](../results/summary_spectrum.png)

### Úroveň 3: mapy čistých četností radionuklidů

Krok `maps` vytváří pro každého kandidáta GeoTIFF čisté četnosti po strippingu (`maps/<nuclide>_cps.tif`, nevyhlazený), vyhlazený překryv PNG a GeoJSON s izoliniemi (`level_cps`).

- **Odečet kontinua:** v každém okně se odečte kontinuum lineárně interpolované mezi postranními pásmy (`docs/windows.md`). Zbytek zakřiveného Comptonova kontinua silných zdrojů s vyšší energií odstraní **stripping** (`stripping` v `config.yaml`, modul `hotspots/stripping.py`): pro každé okno se na celé ploše robustně nafituje přeslech jako lineární a kvadratický člen čisté četnosti každého silného zdroje s vyšší energií (od nejvyšší energie dolů) a odečte se. Robustní fit místní zdroj daného nuklidu ignoruje a místa, kde spektrální test potvrdí skutečný zdroj, z fitu předem vyřadí, takže ho neodečte ani tehdy, když leží přímo na silném zdroji. V poskytnutých datech tím zmizí posun okna Ir-192 o −1,0 cps a okna Co-57 o −0,5 cps v okolí hotspotů Cs-137 (na −0,1 cps). Pole, které je samo silné, se nestripuje (u Cs-137 by fit nedokázal oddělit jeho vlastní pole od překrývajícího se pole Co-60).

  ![Mapy oken Ir-192 a Co-57 před strippingem a po něm](img/analysis-stripping.png)

- **Obrysy:** mapa se vyhladí gaussovským jádrem s oddělenou směrodatnou odchylkou pro každou osu (výchozí σ = 1 m), odečte se pozadí mapy odhadnuté metodou *half-sample mode* (odstraňuje stálý posun oken i při širokých zdrojích; u širokého pole Cs-137 obsahuje vzdálený okraj tohoto pole 9,21 cps) a zvolí se řada úrovní 1–2–5 od `5 ×` šumu vyhlazené mapy. Šumové ostrůvky menší než `maps.min_polygon_area_m2` (přepočteno na buňky mřížky) nebo pod lokální významností `5 σ` se odfiltrují.
- **Spektrální potvrzení ostrůvků** (`maps.confirm_islands`): každý zbývající ostrůvek musí v sečteném spektru svého okolí ukázat fotopíky nuklidu alespoň na `5 σ` (stejný test jako u verdiktu), jinak jde o přeslech jiného zdroje a do obrysů se nedostane. V zátěžových syntetických scénářích (až 30× silnější Cs-137, 10× silnější Co-60) tak nepřítomné radionuklidy nemají žádný falešný polygon, zatímco bez potvrzení jich měly až 10.
- Nepřítomné radionuklidy dostanou prázdnou sadu polygonů s uloženým verdiktem a prahem v metadatech.

![Mapy čistých četností kandidátních radionuklidů](../results/maps/nuclide_maps.png)

### Exporty pro prohlížeč (`manifest.json` a `results.kmz`)

Krok `export` zapíše surový rastr dávky (`dose_uSv_h.tif` a `dose_uSv_h.png`), balíček `results.kmz` (s platnými relativními odkazy na vložené PNG překryvy a polygony pro Google Earth) a deterministický `results/manifest.json` (schéma verze 1, bez časových razítek). Manifest obsahuje explicitní RGBA intervaly barevných škál (iOS nemá barevné mapy z Matplotlibu), rohy rastrů ve WGS 84 (`quad_lonlat` v pořadí JZ–JV–SV–SZ), verdikty, všechny vrstvy a případný tuhý přesun `relocation` pro demonstraci mimo původní lokalitu. Samotné vědecké výstupy zůstávají v původních souřadnicích.

Pokud kroky `isolines`, `spectra` nebo `maps` nebyly vybrány, krok `export` je spustí sám, aby manifest, verdikty a `nuclides.json` vždy pocházely ze stejného běhu. Sekce `documents` v manifestu uvádí jen soubory zapsané v aktuálním běhu, takže starší výstupy jiného datasetu ve stejné složce se do ní nedostanou. Krok `overview` se automaticky nespouští (může stahovat podkladovou mapu), proto `rough.png` je v manifestu jen tehdy, když běžel i on.

