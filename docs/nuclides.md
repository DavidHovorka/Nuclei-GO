# Automatická detekce radionuklidů (úroveň 2)

Automatický verdikt pro každého kandidáta (`present: auto` v [`config.yaml`](../config.yaml)) počítá modul [`hotspots/verdicts.py`](../hotspots/verdicts.py) s fitováním píků v [`hotspots/peakfit.py`](../hotspots/peakfit.py). Výstupy úrovně 2 (`summary_spectrum.png`, `hot_vs_cold_spectra.png`, `nuclide_fits.png`, `nuclides.json`, `nuclides.md`) generuje [`hotspots/nuclide_report.py`](../hotspots/nuclide_report.py) v kroku `spectra`.

## Metoda detekce (`map-and-spectrum-v1`)

Aby radionuklid dostal automatický verdikt **přítomen**, musí současně obstát ve dvou do značné míry nezávislých zkouškách ve stejném místě (každá aspoň `spectra.detection_z`, standardně `5 σ`):

1. **Prostorová významnost v mapě.** Mapa čisté četnosti z energetických oken (viz [`docs/windows.md`](windows.md)) se vyhladí gaussovským jádrem `spectra.detection_smoothing_sigma_m` (2 m) a porovná se svým mediánem. Odečtení mediánu odstraňuje stálý posun oken na zakřiveném pozadí (např. −1,38 cps u Ir-192). Propagovaná směrodatná odchylka z počtů impulzů (včetně kvanta počtů `q = 6`) se upraví dvěma opravami:
   - **nadměrný rozptyl** (`overdispersion`): poměr empirického rozptylu rozdílů sousedních bodů k předpovědi ze statistiky počtů (minimálně 1),
   - **přeslech** (`CROSSTALK_FRACTION = 1e-4`): systematická složka úměrná kladnému přebytku ostatních radionuklidů ve stejném bodě (kvůli součtovým píkům a hromadění impulzů u extrémně silných zdrojů).
2. **Spektrální potvrzení tvaru píku.** V nejsilnějších lokálních maximech mapy (nejvýš 5) se sečtou spektra okolních bodů se stejnou gaussovskou vahou a odečte se škálovaný součet chladných bodů (nejnižších `spectra.cold_quantile` příkonu dávky mimo okolí kandidáta), čímž se vyruší přírodní pozadí i s jeho liniemi. V rozdílovém spektru se pro každou skupinu linií nuklidu (blízké linie jako jeden pík s poměry jejich jaderných intenzit: Ir-192 296/308/316 keV, Co-57 122/136 keV) fituje gaussovský model s rozlišením detektoru (FWHM 7 % při 662 keV, roste s √E) na polynomiálním kontinuu stupně 2 až 5 (vyšší stupeň se zvolí až po odhadu posunu kalibrace a jen při zlepšení χ² o víc než 25 na parametr). Polynom absorbuje zakřivené Comptonovo kontinuum jiných zdrojů, které v oknech vytváří falešné kroužky. Společný posun kalibrace se skenuje v rozsahu ±1 % energie; při χ²/dof > 1 se nejistota plochy píku zvětší o √(χ²/dof). U nuklidů s více skupinami linií (Co-60: 1173 a 1332 keV) je spektrální významnost omezena `√n ×` nejnižší významností skupiny, takže osamocený součtový pík (662 + 662 = 1324 keV) bez linie 1173 keV nestačí.

Skóre kandidátního místa je `min(map_z, spectral_z)` a skóre nuklidu je maximum přes testovaná místa.

## Ověření na datech a syntetických scénářích

Detektor jsme ověřili na poskytnutém datasetu, na scénářích z generátoru `synthgen` (včetně zátěžových scénářů s až 30× silnějším Cs-137 a 10× silnějším Co-60) a na 100 náhodných realizacích mřížky 101 × 101 bodů.

### Poskytnutý dataset a scénáře `synthgen`

V závorkách je `(významnost mapy / spektrální významnost)`, práh je `5,0 σ`:

| Scénář | Pravda | Cs-137 | Co-60 | Co-57 | Ir-192 |
| --- | --- | --- | --- | --- | --- |
| `provided` (poskytnutá data) | Cs, Co | **P** 264,0 (1863 / 264) | **P** 60,5 (60,5 / 67,9) | − 3,4 (3,4 / 4,1) | − 3,0 (4,1 / 3,0) |
| `replica` | Cs, Co | **P** 258,1 (1300 / 258) | **P** 41,4 (59,4 / 41,4) | − 3,1 (3,1 / 3,5) | − 2,8 (4,3 / 2,8) |
| `background_only` | nic | − 1,9 (3,0 / 1,9) | − 2,8 (3,4 / 2,8) | − 2,9 (2,9 / 3,0) | − 2,8 (2,9 / 2,8) |
| `cs_only` | Cs | **P** 269,2 (1266 / 269) | − 2,9 (3,9 / 2,9) | − 2,5 (3,6 / 2,5) | − 2,5 (3,5 / 2,5) |
| `co_only` | Co | − 3,7 (4,0 / 3,7) | **P** 51,8 (79,3 / 51,8) | − 2,6 (2,6 / 3,6) | − 3,4 (3,7 / 3,4) |
| `moved` | Cs, Co | **P** 278,9 (1003 / 279) | **P** 47,0 (95,4 / 47,0) | − 3,5 (5,1 / 3,5) | − 4,0 (4,3 / 4,0) |
| `close_pair` | Cs, Co | **P** 275,5 (1553 / 275) | **P** 49,4 (51,4 / 49,4) | − 3,1 (3,1 / 3,8) | − 2,6 (3,5 / 2,6) |
| `other_grid` (krok 2 m) | Cs, Co | **P** 267,6 (689 / 268) | **P** 31,6 (31,6 / 32,4) | − 3,2 (3,6 / 3,2) | − 3,3 (3,8 / 3,3) |
| `random_shuffled` | Cs, Co | **P** 271,4 (1509 / 271) | **P** 29,3 (29,3 / 45,2) | − 2,3 (2,8 / 2,3) | − 3,0 (3,1 / 3,0) |
| `weak_sources` | Cs, Co | **P** 226,9 (345 / 227) | **P** 8,4 (8,4 / 11,0) | − 2,3 (3,2 / 2,3) | − 2,9 (2,9 / 3,1) |
| `edge_sources` | Cs, Co | **P** 260,6 (1650 / 261) | **P** 29,6 (30,6 / 29,6) | − 3,5 (3,6 / 3,5) | − 3,4 (3,5 / 3,4) |
| `cs3` (3× silnější Cs-137) | Cs | **P** 262,5 (2075 / 263) | − 3,7 (3,7 / 4,2) | − 2,9 (3,2 / 2,9) | − 4,0 (4,0 / 6,0) |
| `cs10` (10× silnější Cs-137) | Cs | **P** 256,9 (2432 / 257) | − 2,7 (3,2 / 2,7) | − 1,6 (4,6 / 1,6) | − 2,4 (5,8 / 2,4) |
| `cs30` (30× silnější Cs-137) | Cs | **P** 255,2 (2578 / 255) | − 3,0 (3,0 / 3,3) | − 2,8 (7,4 / 2,8) | − 0,5 (9,7 / 0,5) |
| `cs10co` (10× Cs + 0,1× Co) | Cs, Co | **P** 274,0 (3216 / 274) | **P** 10,0 (10,0 / 12,4) | − 3,7 (3,7 / 4,0) | − 3,3 (6,9 / 3,3) |
| `co10` (10× silnější Co-60) | Co | − 2,9 (4,6 / 2,9) | **P** 50,5 (227,7 / 50,5) | − 2,4 (3,3 / 2,4) | − 3,0 (3,2 / 3,0) |

Ve všech 16 scénářích (64 vyhodnocení) vyšly verdikty bez jediné chyby. U `cs30` sice rozptýlené kontinuum Cs-137 vyvolá v oknech Co-57 a Ir-192 přebytek v mapě (`7,4 σ` a `9,7 σ`), spektrální fit ho ale spolehlivě odmítne (`2,8 σ` a `0,5 σ`).

### Falešně pozitivní nálezy na 100 syntetických mřížkách

- **50 realizací čistého pozadí (`bgx0`–`bgx49`, 200 testů):** 0 falešně pozitivních verdiktů; nejvyšší dosažené skóre pro Cs-137 bylo 3,64, pro Co-60 3,87, pro Co-57 3,42 a pro Ir-192 3,95.
- **50 náhodných scénářů se zdroji Cs-137 a Co-60 (`rndx0`–`rndx49`, 200 testů):** 0 falešně pozitivních verdiktů u nepřítomných nuklidů; nejvyšší skóre nepřítomného nuklidu bylo 3,37 (Cs-137), 3,32 (Co-60), 4,24 (Co-57) a 4,39 (Ir-192).

### Detekční meze pro uměle vložené zdroje Co-57 a Ir-192

Protože `synthgen` modeluje jen Cs-137 a Co-60, testovali jsme Co-57 a Ir-192 vložením syntetických píků (gaussovské linie se šířkou detektoru, Comptonovo kontinuum a šum s kvantem 6) na náhodná místa mřížky pozadí (8 realizací pro každou sílu bodového zdroje):

| Nuklid | Čistá četnost v nejbližším bodě | Nalezeno |
| --- | ---: | ---: |
| Ir-192 (skupina 296–316 keV) | 3,0 cps | 3 / 8 |
| Ir-192 (skupina 296–316 keV) | 4,0 cps | 6 / 8 |
| Ir-192 (skupina 296–316 keV) | 5,0 cps | 7 / 8 |
| Co-57 (skupina 122–136 keV) | 6,0 cps | 1 / 8 |
| Co-57 (skupina 122–136 keV) | 8,0 cps | 6 / 8 |

Spolehlivá detekční mez ve volném terénu je zhruba 5 cps pro Ir-192 a 8–10 cps pro Co-57 (čistá četnost v nejbližším bodě mřížky). Přímo v blízkosti velmi silného hotspotu Cs-137 je detekční mez vyšší, protože v oblasti pod 400 keV dominuje jeho rozptýlené záření a záporný přeslech okna Ir-192.
