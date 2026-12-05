# Průzkum datasetu úlohy 4

Pracovní poznámky z první prohlídky poskytnutého archivu [`assignments/4/Dataset.zip`](../assignments/4/Dataset.zip). Popisují strukturu dat, ověřené vlastnosti a nalezené anomálie, které ovlivní návrh analytické pipeline.

> **Stav:** uzavřený průzkum z první prohlídky dat, ze kterého vychází analytická pipeline. Finální verdikty radionuklidů počítá pipeline automaticky (krok `spectra`, [`results/nuclides.md`](../results/nuclides.md), metoda a ověření v [`nuclides.md`](nuclides.md)). Pozorování níže jsou původní ruční rozbory; kde je pipeline mezitím zpřesnila, je to u nich uvedeno. Kontrola v InterSpecu ani odpověď mentorů na otevřené otázky zatím neproběhly.

## Obsah archivu

| Soubor | Velikost | Obsah |
| --- | ---: | --- |
| `Hackathon_data.csv` | 27,4 MB | 10 201 měřicích bodů: poloha, H*(10) a spektrum o 1024 kanálech |
| `Complete_dose_map.tif` | 41,6 kB | GeoTIFF 101 × 101, jedno pásmo `float32`, H*(10) v Sv/h |
| `readme.txt` | 942 B | Stručný popis sloupců, spektra a mřížky |

## Struktura CSV

- Hlavička a 10 201 datových řádků, 1028 sloupců: `X`, `Y`, `Z`, `H10` (desetinná čísla) a `ch_0` až `ch_1023` (celá čísla).
- Žádné chybějící hodnoty, žádné duplicitní body, žádné záporné počty impulzů.
- Mřížka je úplná a pravidelná: 101 × 101 bodů, krok přesně 1 m v obou směrech.
  - `X` (východní): `458128.0275` až `458228.0275`
  - `Y` (severní): `5549483.632` až `5549583.632`
  - `Z` je ve všech řádcích `1.05`.
- Pořadí řádků: vnější smyčka je `X`, vnitřní `Y` (řádek `i` má index sloupce `i // 101` a index řádku `i % 101`). Pipeline by se na pořadí neměla spoléhat a mřížku má sestavit ze souřadnic, protože skrytý dataset může být seřazený jinak.
- Poloha: střed plochy leží v Praze, přibližně 50,09659° s. š. a 14,41527° v. d. (WGS 84, převod z EPSG:3045 přes `pyproj` s `always_xy=True`).

## GeoTIFF `Complete_dose_map.tif`

- 101 × 101 pixelů, `float32`, bez komprese, bez hodnoty NoData.
- Souřadnicový systém je zapsán v GeoKeys jako EPSG:3045. Umístění je dané tagem `ModelTransformationTag`, ne obvyklou dvojicí `ModelPixelScale` a `ModelTiepoint`.
- **Rastr je uložený „jihem nahoru“.** Měřítko v ose Y je kladné (+1 m), takže řádek 0 je nejjižnější. Ověřeno proti CSV: `tif[řádek, sloupec]` odpovídá bodu `(X0 + sloupec, Y0 + řádek)` s korelací 0,998, zatímco svisle převrácený rastr má korelaci jen 0,56. Nástroje, které ignorují geotransformaci (například `matplotlib.imshow` s výchozím `origin="upper"` nebo některé webové knihovny), ho zobrazí vzhůru nohama. Vždy je nutné používat transformaci ze souboru.
- `GTRasterTypeGeoKey` je `PixelIsArea` a počátek transformace je přesně v souřadnicích prvního bodu CSV. Při striktním výkladu specifikace GeoTIFF jsou tedy středy pixelů posunuté o +0,5 m na východ i na sever oproti bodům CSV. Je potřeba rozhodnout, zda jde o záměr, nebo o půlpixelový posun při exportu, a postup zdokumentovat.
- Citace `ETRS89 / UTM zone 33N (N-E)` odkazuje na oficiální pořadí os EPSG:3045. Samotná transformace pracuje v pořadí (východní, severní).
- **Hodnoty nejsou totožné se sloupcem `H10`.** Medián poměru TIF/CSV je 1,0002, směrodatná odchylka relativního rozdílu je 5,5 % (rozsah −20 % až +31 %). Maximum je 45,67 µSv/h v TIF oproti 49,59 µSv/h v CSV. Jde o stejné pole se zjevně jinou realizací šumu, ani jedna verze není vyhlazená. Pro izolinie je nutné zvolit zdroj a volbu zdůvodnit.

## Příkon dávkového ekvivalentu H*(10)

Hodnoty z CSV převedené na µSv/h:

| Statistika | µSv/h |
| --- | ---: |
| minimum | 0,128 |
| 5. percentil | 0,160 |
| medián | 0,263 |
| průměr | 0,648 |
| 95. percentil | 2,12 |
| 99. percentil | 7,54 |
| maximum | 49,59 |

- Pozadí je zhruba 0,13 až 0,23 µSv/h, což odpovídá typickým hodnotám v Česku. Jižní okraj plochy je vyšší (průměr 0,23 µSv/h) než severní (0,16 µSv/h), protože oba zdroje Cs-137 leží v jižní polovině.
- Celkový dávkový příkon a celková četnost impulzů spolu korelují jen slabě (r = 0,64). Důvod popisuje [anomálie centrálního hotspotu](#1-centrální-hotspot-vysoká-dávka-téměř-žádné-impulzy).

### Hotspoty

V datech jsou tři zřetelné hotspoty (lokální maxima H10, souřadnice EPSG:3045):

| Hotspot | Sloupec, řádek mřížky | Východní | Severní | Max. H10 (µSv/h) | Spektrálně dominantní |
| --- | --- | ---: | ---: | ---: | --- |
| centrální | 50, 50 | 458178.03 | 5549533.63 | 49,59 | Co-60 |
| jihozápadní | 36, 29 | 458164.03 | 5549512.63 | 9,94 | Cs-137 |
| jihovýchodní | 61, 27 | 458189.03 | 5549510.63 | 9,50 | Cs-137 |

Maxima dávky a maxima četnosti v okně Cs-137 se u obou jižních hotspotů shodují do 1 m. U centrálního hotspotu je maximum jen v okně Co-60 (1110 až 1400 keV), celková četnost tam žádné maximum nemá.

### Úrovně izolinií

| Úroveň | Bodů v CSV | Souvislých oblastí | Poznámka |
| --- | ---: | ---: | --- |
| 0,5 µSv/h | 2 423 | 1 (+ 4 osamocené body) | |
| 1 µSv/h | 1 311 | 1 | jedna oblast spojující všechny tři hotspoty |
| 2 µSv/h | 539 | 3 | hotspoty se oddělí |
| 5 µSv/h | 214 | 3 | |
| 10 µSv/h | 22 | 1 | jen centrální hotspot |
| 100 µSv/h | 0 | 0 | **úroveň není dosažena** |

- Úroveň 10 µSv/h je citlivá na šum: jižní hotspoty mají maxima 9,94 a 9,50 µSv/h, tedy těsně pod hranicí. V GeoTIFFu jsou to 9,94 a 9,63 µSv/h.
- V GeoTIFFu má úroveň 1 µSv/h dvě oblasti: hlavní oblast a jeden osamocený pixel.
- Vliv Gaussova vyhlazení na CSV: se σ = 1 m klesne maximum na 28,8 µSv/h, se σ = 2 m na 16,0 µSv/h. Plocha nad 10 µSv/h se téměř nezmění (22 → 24 bodů), plocha nad 1 µSv/h mírně vzroste (1311 → 1376 bodů při σ = 2 m). Vyhlazení tedy hlavně snižuje vrchol centrálního hotspotu.

## Spektra

- Celkový počet impulzů na spektrum je 51 840 až 3 167 754 (medián 74 592, tedy asi 414 impulzů/s).
- **Všechny počty impulzů jsou násobky 6.** Spektra tedy nejsou přímé Poissonovské počty za 180 s, ale zřejmě přeškálovaná data (například 30 s simulace vynásobená šesti). Skutečná statistická nejistota je proto přibližně √(6N), ne √N. Potvrzuje to i rozptyl: v okně K-40 je u bodů s podobnou dávkou poměr rozptylu ke střední hodnotě asi 6,2. Pipeline by měla faktor odhadovat z dat (největší společný dělitel počtů), ne ho zadávat napevno.
- **Nad zhruba 1,6 MeV jsou spektra řídká:** 87 % hodnot je nulových a 189 kanálů je nulových ve všech spektrech (první z nich je 1666,5 keV). Jde o artefakt simulace s omezenou statistikou. Píky v této oblasti (Bi-214 1764 keV, Tl-208 2614 keV) i sumární spektrum tam vypadají „zubatě“ a nejsou spolehlivé.
- Nízkoenergetický hrb kolem 85 až 95 keV je běžná odezva rozptýleného záření v detektoru NaI, ne fotopík.

### Kontrola energetické kalibrace

Polohy píků určené fitem Gaussovy funkce s lineárním pozadím:

| Linie | Nominální (keV) | Pozorovaná (keV) | FWHM (keV) | FWHM (%) |
| --- | ---: | ---: | ---: | ---: |
| Cs-137 | 661,7 | 667,3 | 44,9 | 6,7 |
| Co-60 | 1173,2 | 1171,7 | 58,0 | 5,0 |
| Co-60 | 1332,5 | 1327,7 | 66,1 | 5,0 |
| K-40 | 1460,8 | 1459,8 | 64,7 | 4,4 |
| Tl-208 | 2614,5 | 2609,6 | 110,2 | 4,2 |

Pík Cs-137 je posunutý asi o +5,6 keV (zhruba 2 kanály), ostatní linie jsou mírně pod nominální hodnotou. Posun tedy není jednoduchý konstantní offset. Rozlišení u Cs-137 (6,7 %) odpovídá údaji ze zadání (~7 %). Energetická okna by se měla ověřit proti pozorovaným polohám píků, ne nastavit jen podle nominálních energií.

## Předběžná pozorování radionuklidů

Finální verdikty (Cs-137 a Co-60 přítomny, Co-57 a Ir-192 nepřítomny) jsou v [`results/nuclides.md`](../results/nuclides.md). Ruční rozbor z první prohlídky:

Rozdíl spekter hotspotů (průměr 5 × 5 bodů) a pozadí (průměr 20 % nejméně ozářených bodů):

- **Cs-137:** jasně v obou jižních hotspotech. Je vidět fotopík 662 keV, comptonovská hrana kolem 477 keV a pík zpětného rozptylu kolem 190 keV. Čistá četnost v okně píku dosahuje přibližně 3300 impulzů/s.
- **Co-60:** v centrálním hotspotu jsou vidět obě linie, 1173 i 1332 keV. Čistá četnost v okně každé linie je ale jen asi 6 impulzů/s, viz anomálie níže.
- **Co-57 a Ir-192:** zatím žádný doklad o samostatném zdroji. Okna 122 keV a 468 keV po jednoduchém odečtu postranních oken „svítí“ přesně v místech zdrojů Cs-137. Jde o artefakt kontinua Cs-137: 468 keV leží těsně pod comptonovskou hranou 477 keV a nízkoenergetická oblast obsahuje zpětný rozptyl. Okno 316 keV vychází v těchto místech naopak záporně. Před mapováním je tedy nutný stripping. Pipeline ho dělá (`hotspots/stripping.py`, viz [`windows.md`](windows.md)) a verdikty navíc potvrzuje fitem píků v rozdílovém spektru horkého místa proti chladným bodům; ověření v InterSpecu zatím neproběhlo.
- **Přírodní pozadí:** viditelný je K-40 (1461 keV), linie řad U-238 a Th-232 jsou slabé.

## Anomálie a otevřené otázky

### 1. Centrální hotspot: vysoká dávka, téměř žádné impulzy

Na většině plochy, včetně obou hotspotů Cs-137, připadá na 1 µSv/h zhruba 1700 až 2100 impulzů/s. V centru je to jen **14 impulzů/s na µSv/h**: při 49,6 µSv/h detektor registruje 712 impulzů/s, zatímco pozadí má kolem 330 impulzů/s.

| Vzdálenost od centra | H10 (µSv/h) | Celkem impulzů/s |
| --- | ---: | ---: |
| 0 m | 49,59 | 712 |
| 2 m východně | 14,15 | 707 |
| 4 m východně | 5,42 | 688 |
| 8 m východně | 1,64 | 645 |

Dávka s rostoucí vzdáleností strmě klesá, četnost je téměř konstantní. Mrtvá doba detektoru to nejspíš není, protože by se kolem zdroje objevil prstenec maximální četnosti, a ten v datech není.

**Důsledek:** mapa dávky a spektrální mapy popisují centrum velmi odlišně. Mapa čisté četnosti Co-60 bude slabá a zašuměná, přestože jde o nejsilnější hotspot v dávce. **Otázka pro mentory:** je to záměr (například silně stíněný zdroj nebo simulované nasycení detektoru), nebo artefakt simulace?

### 2. Lineární útvar kolem 375 keV v severozápadním rohu

Diagonální pás dlouhý asi 30 až 40 m vede přibližně z bodu (E 458130, N 5549580) do bodu (E 458155, N 5549555) v EPSG:3045 (body mřížky se součtem indexů sloupce a řádku 97 až 99). Oproti okolí má přebytek asi 6 % v pásmu 340 až 440 keV (zhruba 9σ při nejistotě √(6N)). Fit dává jednu linii s těžištěm 375 keV a FWHM 39 keV. V oknech Ir-192 (280 až 340 keV a 468 keV) ani Co-57 žádný přebytek není a na H10 se útvar měřitelně neprojevuje. Neodpovídá žádné kandidátní linii. **Zatím nevysvětleno.** Pipeline útvar nachází automaticky (modul `hotspots/anomalies.py`): lineární útvar s fotopíkem kolem 384 keV, 7 σ, kolem bodu E 458150, N 5549558. Ve stejném běhu našla ještě kompaktní pík kolem 272 keV v bodě E 458150, N 5549521 (asi 15 m západně od jihozápadního hotspotu Cs-137, 12 σ), který ruční prohlídka přehlédla. Oba jsou v [`results/nuclides.md`](../results/nuclides.md); identifikaci by potvrdil jen ruční spektrometr nebo odpověď organizátorů.

### 3. Který zdroj dávky je referenční

CSV a GeoTIFF obsahují stejné pole s jiným šumem (viz [GeoTIFF](#geotiff-complete_dose_maptif)). Hodnocení úrovně 1 porovnává izolinie se „skutečnými“ izoliniemi pomocí IoU. Je vhodné zjistit, vůči které verzi, případně zda vůči nezašuměné pravdě.

### 4. Půlpixelový posun GeoTIFFu

Viz `PixelIsArea` výše. Posun 0,5 m je malý, ale u izolinií hodnocených pomocí IoU a u AR se může projevit.

## Jak data pravděpodobně vznikla

Zadání uvádí, že data jsou simulovaná a že při jejich přípravě byly použity nástroje projektu POSTŘEH (výcvikové středisko pro týmy radiační havarijní připravenosti). Konkrétní postup organizátoři nepopisují. Z dat samotných lze odvodit následující. Jde o **odhady**, ne o potvrzená fakta:

- **Spektra jsou složená z předpočítaných šablon odezvy detektoru.** Stejných 189 kanálů nad 1,6 MeV je nulových ve všech spektrech a sumární spektrum je tam „zubaté“. To odpovídá šablonám z Monte Carlo simulace s omezenou statistikou, které se pro každý bod škálují podle geometrie.
- **Šum počtů byl přidán zvlášť.** Počty jsou násobky 6 a rozptyl odpovídá 6násobku střední hodnoty, tedy Poissonovu vzorkování za kratší dobu (asi 30 s) a vynásobení šesti. Model `6 · Poisson(μ / 6)` sedí na nezávislých kontrolních bodech v oknech Co-60 i K-40 se směrodatnou odchylkou z-skóre 1,00.
- **Geometrie je idealizovaná:** dokonalá mřížka, konstantní výška, žádný rozptyl polohy jako u skutečné pochůzky.
- **Dávka se počítá odděleně od spekter.** Šum dávky je multiplikativní, zhruba 3,9 % na jednu realizaci. CSV a GeoTIFF mají každý vlastní realizaci šumu, jejich rozdíl má proto směrodatnou odchylku 5,5 % (≈ √2 · 3,9 %).
- **Zdroje mají společnou „sílu“.** Při fitu modelem `A / (r² + h²)` vychází amplituda dávky A pro všechny tři zdroje téměř stejná (83,5 až 83,9 µSv/h · m²), liší se jen efektivní vzdálenost h.
- **Zdroje Cs-137 se chovají jako kontaminované kruhové plochy, ne jako body.** Jejich radiální profil je plochý zhruba do 3 m a mezi 4 a 6 m prudce klesá, což odpovídá disku o poloměru asi 5 m. Dávka Co-60 naopak přesně odpovídá bodovému zdroji v efektivní vzdálenosti asi 1,4 m od detektoru.
- **Četnost impulzů od Co-60 klesá se vzdáleností mnohem pomaleji než dávka** (viz anomálie 1). Fyzikálně to není konzistentní a podporuje to hypotézu, že dávka a spektra pocházejí z odlišných modelů.

Jak tato zjištění využít k výrobě vlastních testovacích dat, popisuje [návrh syntetických datasetů](synthetic-dataset.md).

## Důsledky pro pipeline

- Mřížku, její krok i orientaci odvozovat ze souřadnic, ne z pořadí řádků ani z napevno zadaných rozměrů.
- GeoTIFF číst vždy přes geotransformaci, protože je uložený jihem nahoru, a explicitně řešit konvenci středů pixelů.
- Faktor škálování počtů (zde 6) odhadovat z dat a nejistoty počítat jako √(faktor · N).
- Okna píků ověřovat proti pozorovaným polohám a do konfigurace ukládat skutečně použitá okna.
- Kontinuum Cs-137 odečítat strippingem, ne jen podle postranních oken, jinak vzniknou falešné „hotspoty“ Co-57 a Ir-192 (hotovo: `hotspots/stripping.py` a spektrální potvrzení ostrůvků map).
- Oblast nad 1,6 MeV nepoužívat pro identifikaci bez dalšího ověření.
- U izolinií uvést, že 100 µSv/h není dosaženo, a zvážit doplňkové úrovně 2 a 5 µSv/h, na kterých se hotspoty oddělí.

## Jak byla zjištění získána

Data byla rozbalena mimo repozitář a zpracována jednorázovými skripty v Pythonu 3.14 (NumPy 2.5.5, pandas 3.1.2, SciPy 1.18.1, tifffile 2026.11.26, pyproj 3.8.0, Matplotlib 3.11.2) v dočasném prostředí. Opakovatelné části jsou dnes součástí analytické pipeline (mřížka, kvantum počtů, porovnání CSV a GeoTIFFu, izolinie, okna, stripping, anomálie dávky a nevysvětlené místní píky) a diagnostického skriptu [`scripts/open_questions_report.py`](../scripts/open_questions_report.py).
