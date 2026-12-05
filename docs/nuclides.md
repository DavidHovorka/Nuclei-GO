# Automatická detekce radionuklidů (úroveň 2)

Automatický verdikt pro každého kandidáta (`present: auto` v [`config.yaml`](../config.yaml)) počítá modul [`hotspots/verdicts.py`](../hotspots/verdicts.py) s fitováním píků v [`hotspots/peakfit.py`](../hotspots/peakfit.py). Výstupy úrovně 2 (`summary_spectrum.png`, `hot_vs_cold_spectra.png`, `nuclide_fits.png`, `nuclides.json`, `nuclides.md`) generuje [`hotspots/nuclide_report.py`](../hotspots/nuclide_report.py) v kroku `spectra`.

## Metoda detekce (`map-and-spectrum-v1`)

Aby radionuklid dostal automatický verdikt **přítomen**, musí současně obstát ve dvou do značné míry nezávislých zkouškách ve stejném místě (každá aspoň `spectra.detection_z`, standardně `5 σ`):

1. **Prostorová významnost v mapě.** Mapa čisté četnosti z energetických oken (viz [`docs/windows.md`](windows.md)) po strippingu (viz níže) se vyhladí gaussovským jádrem `spectra.detection_smoothing_sigma_m` (2 m) a porovná se svým mediánem. Odečtení mediánu odstraňuje stálý posun oken na zakřiveném pozadí (např. −1,38 cps u Ir-192). Propagovaná směrodatná odchylka z počtů impulzů (včetně kvanta počtů `q = 6`) se upraví dvěma opravami:
   - **nadměrný rozptyl** (`overdispersion`): poměr empirického rozptylu rozdílů sousedních bodů k předpovědi ze statistiky počtů (minimálně 1),
   - **přeslech** (`CROSSTALK_FRACTION = 1e-4`): systematická složka úměrná kladnému přebytku ostatních radionuklidů ve stejném bodě (kvůli součtovým píkům a hromadění impulzů u extrémně silných zdrojů).
2. **Spektrální potvrzení tvaru píku.** V nejsilnějších lokálních maximech mapy (nejvýš 5) se sečtou spektra okolních bodů se stejnou gaussovskou vahou a odečte se škálovaný součet chladných bodů (nejnižších `spectra.cold_quantile` příkonu dávky mimo okolí kandidáta), čímž se vyruší přírodní pozadí i s jeho liniemi. V rozdílovém spektru se pro každou skupinu linií nuklidu (blízké linie jako jeden pík s poměry jejich jaderných intenzit: Ir-192 296/308/316 keV, Co-57 122/136 keV) fituje gaussovský model s rozlišením detektoru (FWHM 7 % při 662 keV, roste s √E) na polynomiálním kontinuu stupně 2 až 5 (vyšší stupeň se zvolí až po odhadu posunu kalibrace a jen při zlepšení χ² o víc než 25 na parametr). Polynom absorbuje zakřivené Comptonovo kontinuum jiných zdrojů, které v oknech vytváří falešné kroužky. Společný posun kalibrace se skenuje v rozsahu ±1 % energie; při χ²/dof > 1 se nejistota plochy píku zvětší o √(χ²/dof). U nuklidů s více skupinami linií (Co-60: 1173 a 1332 keV) je spektrální významnost omezena `√n ×` nejnižší významností skupiny, takže osamocený součtový pík (662 + 662 = 1324 keV) bez linie 1173 keV nestačí. K nejistotě plochy píku se přičítá 1 % fitovaného kontinua pod píkem (`CONTINUUM_SYSTEMATIC`): u velmi silného zdroje polynom vystihne tvar jeho Comptonova kontinua jen s touto přesností. Bez tohoto členu dával fit v poskytnutých datech i v syntetické replice falešný pík Ir-192 (7,4 σ a 5,1 σ) asi 9 m od hotspotu Cs-137; pík tam měl jen 2,8 až 3,7 % kontinua pod sebou, zatímco skutečný slabý zdroj Ir-192 8 m od hotspotu má 9,4 % a ve volném terénu je kontinuum pod píkem zanedbatelné.

Skóre kandidátního místa je `min(map_z, spectral_z)` a skóre nuklidu je maximum přes testovaná místa.

## Stripping (`hotspots/stripping.py`)

Okna odečítají přímkové kontinuum mezi postranními pásmy. Zakřivené Comptonovo kontinuum silného zdroje s vyšší energií po něm zanechá v nižším okně zbytek, který sleduje četnost toho zdroje (v poskytnutých datech okno Ir-192 asi −1 cps v celém poli Cs-137). Pipeline ho odečítá:

1. Nuklidy se zpracují od nejvyšší energie oken dolů. Zdrojem přeslechu (regresorem) je nuklid, jehož mapa po vlastním strippingu dosáhne `stripping.min_source_z` (10 σ).
2. Pro každé okno se na všech bodech robustně (Tukeyho biweight, váhy podle nejistoty) nafituje model `konstanta + Σ (k · s + q · s · |s| / max|s|)`, kde `s` je čistá četnost zdroje. Kvadratický člen je nutný, protože podíl rozptýleného záření ve spektru klesá směrem ke zdroji a samotný lineární člen u hotspotů přestripuje.
3. **Chráněné zdroje.** Před fitem se maxima nestripované mapy nuklidu s významností aspoň 5 σ otestují stejným spektrálním testem jako verdikt. Potvrzené maximum je skutečný zdroj a jeho okolí (body nad polovinou jeho významnosti a 4 m kolem) se do fitu nezahrne, i když leží přímo na silném zdroji se stejným prostorovým profilem, kde by ho žádná regrese od přeslechu neoddělila. Maximum způsobené přeslechem spektrálním testem neprojde a chráněné není. Když ochrana odebere nejsilnější body regresoru (zbylé body nedosáhnou poloviny jeho maxima), regresor se pro tento nuklid nepoužije vůbec: přeslech v mapě zůstane a falešnému nálezu zabrání spektrální potvrzení, místo aby fit odstranil skutečný zdroj.
4. Druhý fit vynechá okolí (4 m) míst, kde mapa po prvním strippingu ukazuje místní přebytek aspoň 5 σ, aby se skutečný zdroj daného nuklidu blízko silného pole nezapočítal do koeficientů (regresní test `ir_near_cs`).
5. Nuklid, jehož vlastní mapa dosáhne aspoň 10 % maxima regresoru, se nestripuje: jeho pole se s regresorem překrývá na velké ploše a fit by je neoddělil (u Cs-137 by odečetl 7× četnost Co-60).

Konstanta (stálý posun okna) v mapě zůstává a odstraní ji pozadí mapy. Koeficienty jsou v `results/nuclides.json` (`details.stripping`). V poskytnutých datech klesne posun okna Ir-192 10 až 25 m od hotspotů Cs-137 z −0,99 na −0,11 cps a okna Co-57 z −0,53 na −0,08 cps.

![Mapy oken Ir-192 a Co-57 v poskytnutých datech před strippingem a po něm](img/analysis-stripping.png)

Vlevo jsou mapy oken bez strippingu (široký záporný posun v celém poli Cs-137), vpravo po strippingu. Zbylé malé dipóly ve středu hotspotů Cs-137 jsou místa, kde se tvar spektra mění s geometrií disku; do obrysů se nedostanou díky spektrálnímu potvrzení ostrůvků. Obrázky vykresluje `python scripts/analysis_figures.py`.

## Spektrální potvrzení ostrůvků map (`maps.confirm_islands`)

Mapa okna nerozliší fotopík od zakřiveného kontinua. Každý ostrůvek obrysu proto musí v nejvýš pěti lokálních maximech (a jejich sousedních bodech) projít stejným spektrálním testem jako verdikt (`spectra.detection_z`). Ostrůvek, který neprojde, je přeslech jiného zdroje a do obrysů se nedostane. Bez potvrzení měly nepřítomné radionuklidy v zátěžových scénářích až 10 falešných polygonů, s potvrzením žádný.

## Nevysvětlené místní píky (`hotspots/anomalies.py`)

Krok `spectra` navíc hledá fotopíky, které nevysvětlí žádný silný zdroj ani pozadí:

1. Pásma široká 2 FWHM s krokem půl FWHM od 60 do 1600 keV (nad 1,6 MeV jsou spektra řídká).
2. V každém pásmu se četnost na bod robustně nafituje stejným modelem jako stripping (konstanta a členy silných zdrojů); zbytek se vyhladí (σ = 2 m) a vydělí nejistotou.
3. Lokální maxima s významností aspoň 8 σ (prohledává se mnoho pásem a bodů) mimo okolí silných zdrojů (kde jejich vyhlazená četnost přesahuje 5 % maxima) a mimo pásma jejich linií, comptonovských hran a píků zpětného rozptylu jsou kandidáty.
4. Kandidát se potvrdí fitem fotopíku (aspoň 5 σ, s 1% systematikou kontinua) ve spektru okolí minus jeho předpověď z mezikruží kolem něj; předpověď se počítá regresí každého kanálu na četnosti silných zdrojů, takže se vyruší gradient blízkého silného pole.
5. Blízké nálezy se sloučí; výsledek obsahuje energii, polohu, plochu, délku a šířku (protáhlý útvar je „lineární“) a nejbližší známou linii. Píky na liniích kandidátů, které jsou přítomny, se nehlásí.

V poskytnutých datech pipeline hlásí kompaktní pík **272 keV** (E 458150, N 5549521, 12 σ) a lineární útvar **384 keV** (kolem E 458150, N 5549558, 7 σ). V syntetických datech, která žádné takové útvary neobsahují, nehlásí nic (tabulka níže).

![Nevysvětlené místní píky v poskytnutých datech: mapy zbytkového přebytku v pásmu a rozdílová spektra](img/analysis-unexplained-peaks.png)

Nahoře je významnost zbytkového přebytku v energetickém pásmu nálezu (kříž je jeho nejsilnější bod; prstence kolem hotspotů Cs-137 leží v jejich vyloučeném okolí), dole spektrum okolí minus jeho předpověď z mezikruží s fotopíkem na energii nálezu.

## Ověření na datech a syntetických scénářích

Celé ověření je reprodukovatelné jedním příkazem, který scénáře vygeneruje generátorem `synthgen` do dočasné složky, vyhodnotí je se stejnou konfigurací jako poskytnutá data a porovná s pravdou:

```bash
python scripts/validate_detection.py              # pojmenované scénáře, asi 30 s
python scripts/validate_detection.py --random 50  # navíc 100 náhodných mřížek
python scripts/validate_detection.py --limits 8   # detekční meze
```

Generátor modeluje všechny čtyři kandidáty; Co-57 a Ir-192 mají analytická jádra (viz [`synthetic-dataset.md`](synthetic-dataset.md#analytická-jádra-pro-co-57-a-ir-192)).

### Poskytnutý dataset a scénáře `synthgen`

V buňkách je verdikt (**P** přítomen, − nepřítomen, ✗ chybný), skóre a v závorce `(významnost mapy / spektrální významnost)`, práh je `5,0 σ`. Sloupec „Odchylka píku mapy“ je vzdálenost maxima obrysů mapy od nejbližšího skutečného zdroje, „Polygony nepřítomných“ počet polygonů v mapách nuklidů, které ve scénáři nejsou, a „Nevysvětlené píky“ hlášení modulu `hotspots/anomalies.py`. Zátěžové varianty repliky: `cs3`, `cs10`, `cs30` (3×, 10×, 30× silnější Cs-137 bez Co-60), `cs10co` (10× Cs-137 a 0,1× Co-60) a `co10` (10× Co-60 bez Cs-137).

| Scénář | Pravda | Cs-137 | Co-60 | Co-57 | Ir-192 | Odchylka píku mapy (m) | Polygony nepřítomných | Nevysvětlené píky |
| --- | --- | --- | --- | --- | --- | --- | ---: | --- |
| `provided` | Cs-137, Co-60 | **P** 263,9 (1862,9 / 263,9) | **P** 60,5 (60,5 / 67,6) | − 3,1 (3,1 / 4,1) | − 3,3 (4,1 / 3,3) | Cs-137 0,5, Co-60 0,1 | 0 | 272 keV, 384 keV |
| `all_four` | Cs-137, Co-60, Co-57, Ir-192 | **P** 256,0 (947,7 / 256,0) | **P** 27,0 (27,0 / 27,2) | **P** 22,2 (23,2 / 22,2) | **P** 30,2 (30,2 / 31,0) | Cs-137 0, Co-60 0, Co-57 0, Ir-192 1 | 0 | 0 |
| `background_only` | nic | − 2,1 (3,0 / 2,1) | − 2,9 (3,4 / 2,9) | − 2,9 (2,9 / 2,9) | − 2,9 (2,9 / 2,9) | − | 0 | 0 |
| `close_pair` | Cs-137, Co-60 | **P** 275,4 (2025,8 / 275,4) | **P** 49,1 (51,4 / 49,1) | − 3,2 (3,3 / 3,2) | − 2,6 (3,5 / 2,6) | Cs-137 0, Co-60 0 | 0 | 0 |
| `co57_ir_only` | Co-57, Ir-192 | − 2,1 (3,4 / 2,1) | − 2,9 (3,0 / 2,9) | **P** 32,8 (32,8 / 41,4) | **P** 34,3 (34,3 / 35,2) | Co-57 1, Ir-192 1 | 0 | 0 |
| `co_only` | Co-60 | − 3,6 (3,8 / 3,6) | **P** 51,8 (80,2 / 51,8) | − 2,5 (3,0 / 2,5) | − 3,4 (3,7 / 3,4) | Co-60 0 | 0 | 0 |
| `cs_only` | Cs-137 | **P** 269,0 (1948,9 / 269,0) | − 3,0 (3,9 / 3,0) | − 2,8 (2,8 / 3,1) | − 2,2 (2,8 / 2,2) | Cs-137 0 | 0 | 0 |
| `edge_sources` | Cs-137, Co-60 | **P** 260,5 (1877,0 / 260,5) | **P** 29,5 (30,6 / 29,5) | − 3,5 (3,5 / 3,6) | − 3,1 (3,1 / 3,3) | Cs-137 1, Co-60 4 | 0 | 0 |
| `ir_near_cs` | Cs-137, Co-60, Ir-192 | **P** 264,8 (1940,6 / 264,8) | **P** 43,1 (57,9 / 43,1) | − 3,0 (3,0 / 4,8) | **P** 7,6 (20,7 / 7,6) | Cs-137 0,5, Co-60 0,9, Ir-192 0,8 | 0 | 0 |
| `moved` | Cs-137, Co-60 | **P** 278,8 (1117,5 / 278,8) | **P** 46,8 (95,9 / 46,8) | − 3,2 (3,2 / 3,5) | − 3,9 (3,9 / 4,0) | Cs-137 0, Co-60 0 | 0 | 0 |
| `other_grid` | Cs-137, Co-60 | **P** 267,5 (745,8 / 267,5) | **P** 31,6 (31,6 / 32,3) | − 3,2 (3,5 / 3,2) | − 3,2 (3,7 / 3,2) | Cs-137 0, Co-60 0 | 0 | 0 |
| `random_shuffled` | Cs-137, Co-60 | **P** 271,3 (1909,2 / 271,3) | **P** 29,3 (29,3 / 45,3) | − 2,3 (2,5 / 2,3) | − 2,9 (3,0 / 2,9) | Cs-137 0,2, Co-60 0,8 | 0 | 0 |
| `replica` | Cs-137, Co-60 | **P** 258,0 (1910,1 / 258,0) | **P** 41,4 (59,4 / 41,4) | − 2,8 (2,8 / 3,4) | − 3,0 (3,1 / 3,0) | Cs-137 0,4, Co-60 0,1 | 0 | 0 |
| `weak_sources` | Cs-137, Co-60 | **P** 225,6 (355,5 / 225,6) | **P** 8,4 (8,4 / 10,9) | − 2,3 (3,2 / 2,3) | − 2,8 (2,8 / 3,2) | Cs-137 0, Co-60 1 | 0 | 0 |
| `cs3` | Cs-137 | **P** 259,7 (3216,1 / 259,7) | − 2,3 (2,8 / 2,3) | − 3,2 (3,2 / 3,4) | − 3,4 (3,4 / 3,4) | Cs-137 0,4 | 0 | 0 |
| `cs10` | Cs-137 | **P** 271,3 (5624,8 / 271,3) | − 0,9 (3,0 / 0,9) | − 2,7 (4,1 / 2,7) | − 4,1 (4,3 / 4,1) | Cs-137 0,4 | 0 | 0 |
| `cs30` | Cs-137 | **P** 252,4 (9379,9 / 252,4) | − 2,7 (2,7 / 2,7) | − 3,0 (4,5 / 3,0) | − -0,2 (4,8 / -0,2) | Cs-137 0,4 | 0 | 0 |
| `cs10co` | Cs-137, Co-60 | **P** 271,5 (5760,0 / 271,5) | **P** 9,0 (9,0 / 12,8) | − 3,0 (3,2 / 3,0) | − 0,2 (4,7 / 0,2) | Cs-137 0,5, Co-60 1,1 | 0 | 0 |
| `co10` | Co-60 | − 2,9 (2,9 / 3,2) | **P** 52,7 (237,0 / 52,7) | − 2,7 (2,7 / 3,1) | − 3,3 (3,3 / 3,4) | Co-60 0,1 | 0 | 0 |

Ve všech 19 pojmenovaných scénářích (76 vyhodnocení) vyšly verdikty bez chyby, včetně slabého Ir-192 8 m od hotspotu Cs-137 (`ir_near_cs`) a scénáře se všemi čtyřmi kandidáty (`all_four`). Nepřítomné radionuklidy nemají v žádné mapě ani jeden polygon a v syntetických datech se nehlásí žádný nevysvětlený pík. V poskytnutých datech jsou hlášeny dva (272 a 384 keV), viz výše.

### Falešně pozitivní nálezy na 100 syntetických mřížkách

- **50 realizací čistého pozadí (`bgx0`–`bgx49`, 200 testů):** 0 falešně pozitivních verdiktů, 0 nevysvětlených píků; nejvyšší skóre bylo 3,59 pro Cs-137, 3,91 pro Co-60, 3,66 pro Co-57 a 4,02 pro Ir-192.
- **50 náhodných scénářů se třemi zdroji všech čtyř kandidátů (`rndx0`–`rndx49`, síla 0,3 až 1,5, 200 testů):** 0 falešně pozitivních a 0 přehlédnutých verdiktů, 0 nevysvětlených píků; nejvyšší skóre nepřítomného nuklidu bylo 3,26 (Cs-137), 3,38 (Co-60), 3,60 (Co-57) a 3,55 (Ir-192).

### Detekční meze Co-57 a Ir-192

Bodový zdroj Co-57 nebo Ir-192 z generátoru `synthgen` (8 realizací pro každou sílu) jednou na náhodném místě čistého pozadí a jednou 8 m od jihozápadního hotspotu Cs-137 repliky. Síla je uvedena i jako čistá četnost v oknech nuklidu přímo nad zdrojem (bez šumu):

| Nuklid | Místo | Síla | Čistá četnost nad zdrojem | Nalezeno |
| --- | --- | ---: | ---: | ---: |
| Ir-192 | volný terén | 0,03 | 0,7 cps | 2 / 8 |
| Ir-192 | volný terén | 0,05 | 1,1 cps | 6 / 8 |
| Ir-192 | volný terén | 0,07 | 1,6 cps | 8 / 8 |
| Ir-192 | volný terén | 0,1 | 2,3 cps | 8 / 8 |
| Ir-192 | volný terén | 0,2 | 4,5 cps | 8 / 8 |
| Ir-192 | volný terén | 0,3 | 6,8 cps | 8 / 8 |
| Ir-192 | volný terén | 0,5 | 11,3 cps | 8 / 8 |
| Ir-192 | 8 m od hotspotu Cs-137 | 0,03 | 0,7 cps | 0 / 8 |
| Ir-192 | 8 m od hotspotu Cs-137 | 0,05 | 1,1 cps | 0 / 8 |
| Ir-192 | 8 m od hotspotu Cs-137 | 0,07 | 1,6 cps | 0 / 8 |
| Ir-192 | 8 m od hotspotu Cs-137 | 0,1 | 2,3 cps | 0 / 8 |
| Ir-192 | 8 m od hotspotu Cs-137 | 0,2 | 4,5 cps | 3 / 8 |
| Ir-192 | 8 m od hotspotu Cs-137 | 0,3 | 6,8 cps | 6 / 8 |
| Ir-192 | 8 m od hotspotu Cs-137 | 0,5 | 11,3 cps | 8 / 8 |
| Co-57 | volný terén | 0,05 | 1,4 cps | 0 / 8 |
| Co-57 | volný terén | 0,08 | 2,2 cps | 7 / 8 |
| Co-57 | volný terén | 0,12 | 3,3 cps | 8 / 8 |
| Co-57 | volný terén | 0,15 | 4,1 cps | 8 / 8 |
| Co-57 | volný terén | 0,25 | 6,9 cps | 8 / 8 |
| Co-57 | volný terén | 0,5 | 13,8 cps | 8 / 8 |
| Co-57 | 8 m od hotspotu Cs-137 | 0,05 | 1,4 cps | 0 / 8 |
| Co-57 | 8 m od hotspotu Cs-137 | 0,08 | 2,2 cps | 0 / 8 |
| Co-57 | 8 m od hotspotu Cs-137 | 0,12 | 3,3 cps | 0 / 8 |
| Co-57 | 8 m od hotspotu Cs-137 | 0,15 | 4,1 cps | 0 / 8 |
| Co-57 | 8 m od hotspotu Cs-137 | 0,25 | 6,9 cps | 8 / 8 |
| Co-57 | 8 m od hotspotu Cs-137 | 0,5 | 13,8 cps | 8 / 8 |

Ve volném terénu je bodový zdroj spolehlivě nalezen od asi 1,6 cps (Ir-192, skupina 296–316 keV) a 3,3 cps (Co-57) čisté četnosti nad zdrojem. 8 m od hotspotu Cs-137 je mez asi 11 cps (Ir-192) a 7 cps (Co-57), protože tam převládá rozptýlené záření Cs-137 a nejistotu fitu zvětšuje systematika kontinua. Analytická jádra jsou přibližná (viz [`synthetic-dataset.md`](synthetic-dataset.md#analytická-jádra-pro-co-57-a-ir-192)), meze proto berte jako řádový odhad.
