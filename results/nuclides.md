# Radionuklidy v datech (úroveň 2)

Verdikt o přítomnosti každého kandidátního radionuklidu z konfigurace. Soubor generuje příkaz `python -m hotspots --config <config>` (krok `spectra`); strojově čitelná podoba je v `nuclides.json`, sumární spektrum v `summary_spectrum.png`, průměrná spektra horkých a chladných bodů v `hot_vs_cold_spectra.png` a fity píků, o které se verdikty opírají, v `nuclide_fits.png`.

Data: 10201 měřicích bodů × 180 s, celkem 510 h měření; mřížka 101 × 101 bodů s krokem 1 m. Počty v kanálech jsou násobky 6, nejistoty proto počítáme s rozptylem 6 × N.

| Radionuklid | Verdikt | Rozhodnutí | Skóre | Mapa (σ) | Spektrum (σ) | Místo nejvýznamnějšího signálu (E, N) | Čistá četnost |
| --- | --- | --- | ---: | ---: | ---: | --- | ---: |
| Cs-137 | **přítomen** | automaticky | 264 | 1863 | 264 | 458164, 5549515 | 3601 cps |
| Co-60 | **přítomen** | automaticky | 60,5 | 60,5 | 67,9 | 458178, 5549534 | 9,24 cps |
| Co-57 | nepřítomen | automaticky | 3,4 | 3,4 | 4,0 | 458227, 5549485 | 1,49 cps |
| Ir-192 | nepřítomen | automaticky | 3,0 | 4,1 | 3,0 | 458164, 5549584 | 0,72 cps |

## Postup vyhodnocení

1. **Sumární spektrum.** Sečetli jsme spektra všech bodů. Píky jsme identifikovali fitem gaussovských
   píků s rozlišením detektoru (FWHM 7 % při 662 keV, roste s √E) na polynomiálním kontinuu.
   Kromě kandidátů jsou v něm linie přírodního pozadí (K-40, řady U-238 a Th-232), které nevyhodnocujeme.
2. **Energetická okna.** Každý kandidát má v konfiguraci okna píku a postranní pásma (výběr oken je zdůvodněný
   v `docs/windows.md`). Čistá četnost v okně je počet impulzů v píku minus kontinuum interpolované lineárně
   mezi postranními pásmy, přepočtený na impulzy za sekundu.
3. **Mapa.** Mapu čisté četnosti v každém bodě jsme vyhladili gaussovským jádrem σ = 2 m a porovnali
   s jejím mediánem (okna mají na čistém pozadí stálý posun, např. Ir-192 asi −1 cps). Významnost je
   přebytek dělený nejistotou vyhlazené hodnoty, která vychází z počtů impulzů. K nejistotě přičítáme
   systematický člen 1 × 10⁻⁴ × přebytek ostatních nuklidů ve stejném bodě (součtové píky a nahromadění
   impulzů velmi silného zdroje).
4. **Spektrum.** V nejsilnějších lokálních maximech mapy (nejvýš 5) jsme sečetli spektra okolních
   bodů se stejnou gaussovskou vahou a odečetli průměrné spektrum chladných bodů (nejnižších
   30 % příkonu dávky). Tím zmizí přírodní pozadí včetně jeho linií. V tomto rozdílovém spektru
   fitujeme každou skupinu linií kandidáta (blízké linie jako jeden pík, např. Ir-192 296/308/316 keV,
   Co-57 122/136 keV) gaussovskými píky s rozlišením detektoru na polynomiálním kontinuu (stupeň 2 až 5
   podle kvality fitu). Polynom pohltí zakřivené Comptonovo kontinuum ostatních zdrojů, které v oknech
   vytváří falešné kroužky a přeslechy. Poloha píku smí být posunutá nejvýš o 1 % energie (kalibrace).
   Když fit nesedí na statistiku (χ²/stupeň volnosti > 1), nejistotu plochy píku zvětšíme √(χ²/dof).
   Nuklid s více skupinami linií (Co-60 1173 a 1332 keV) musí mít významné všechny.
5. **Verdikt.** Skóre je menší z obou významností (mapa, spektrum) v nejlepším kandidátním místě.
   Nuklid je přítomen, když skóre dosáhne 5 σ (`spectra.detection_z`). Nastavení `present: true`
   nebo `false` v konfiguraci verdikt přepíše; automatický výsledek se i tak spočítá a uvede.

Prahy jsme ověřili na syntetických datech z generátoru `synthgen` (scénáře s Cs-137 a Co-60 i bez nich, velmi silné zdroje Cs-137) a na uměle vložených zdrojích Co-57 a Ir-192. Šum samotný dává skóre nejvýš kolem 4. Bodový zdroj ve volném terénu je spolehlivě nalezen od asi 5 cps (Ir-192, skupina 296–316 keV) a 10 cps (Co-57) čisté četnosti v nejbližším bodě. Přímo u silného hotspotu Cs-137 nebo Co-60 je detekční mez mnohem vyšší, protože tam převládá jejich rozptýlené záření. Podrobnosti jsou v `docs/nuclides.md`.

## Verdikty

### Cs-137

Linie 662 keV; okna píku 615–711 keV.

Přítomen. Nejsilnější signál je v bodě E = 458164, N = 5549515 (souřadnice v EPSG:3045): přebytek 3601 cps nad pozadím mapy, významnost mapy 1863 σ, ve spektru 264 σ.

- skupina 662 keV: fitovaná poloha 667 keV, čistá četnost 3829 cps, 264 σ, χ²/dof 54,82

### Co-60

Linie 1173; 1332 keV; okna píku 1110–1236; 1269–1395 keV.

Přítomen. Nejsilnější signál je v bodě E = 458178, N = 5549534 (souřadnice v EPSG:3045): přebytek 9,24 cps nad pozadím mapy, významnost mapy 60,5 σ, ve spektru 67,9 σ.

- skupina 1173 keV: fitovaná poloha 1171 keV, čistá četnost 5,22 cps, 48,0 σ, χ²/dof 1,11
- skupina 1332 keV: fitovaná poloha 1327 keV, čistá četnost 5,00 cps, 55,9 σ, χ²/dof 1,06

### Co-57

Linie 122; 136 keV; okna píku 108–147 keV.

Nepřítomen. Mapa ani spektrum nemají významný signál: nejlepší místo (E = 458227, N = 5549485) má v mapě 3,4 σ a ve spektru 4,0 σ (práh 5 σ), což odpovídá šumu.

- skupina 122; 136 keV: fitovaná poloha 122 keV, čistá četnost 1,45 cps, 4,0 σ, χ²/dof 0,90

### Ir-192

Linie 296; 308; 316; 468 keV; okna píku 285–333 keV.

Nepřítomen. Mapa ani spektrum nemají významný signál: nejlepší místo (E = 458164, N = 5549584) má v mapě 4,1 σ a ve spektru 3,0 σ (práh 5 σ), což odpovídá šumu.

- skupina 296; 308; 316 keV: fitovaná poloha 310 keV, čistá četnost 0,65 cps, 3,0 σ, χ²/dof 1,04

## Píky identifikované v sumárním spektru

Linie přírodního pozadí hledáme ve spektru chladných bodů (v součtu všech bodů je překrývá Comptonovo kontinuum silných zdrojů), kandidáty v součtu všech bodů. Uvedeny jsou píky s významností aspoň 5 σ a všechny přítomné kandidáty (lokální zdroj může mít v součtu celé plochy významnost menší):

- Tl-208/Bi-214: 583; 609 keV (fit 601 keV, 7 σ ve spektru chladných bodů) – přírodní pozadí
- Cs-137: 662 keV (fit 667 keV, 142 σ) – kandidát, **přítomen**
- Co-60: 1173 keV (fit 1164 keV, 2,2 σ) – kandidát, **přítomen**
- Co-60: 1332 keV (fit 1327 keV, 2,0 σ) – kandidát, **přítomen**
- K-40: 1461 keV (fit 1458 keV, 12 σ ve spektru chladných bodů) – přírodní pozadí

## Pozorování: anomálie příkonu dávky

Maximum příkonu dávky 49,6 µSv/h je v bodě E = 458178, N = 5549534. Ve vzdálenosti 3 m je příkon jen 8,6 µSv/h (6× méně), maximum je tedy téměř bodové. Celková četnost impulzů spektrometru se přitom mezi maximem a okolím mění jen o 1 % (712 cps proti 703 cps). Ze spektrálních signálů je v tomto místě nejsilnější Co-60 s čistou četností 11,2 cps (nevyhlazený lokální průměr v okolí maxima), ale ten je prostorově široký (ve 3 m ještě 8,4 cps). Žádný radionuklid ve spektru tedy bodové maximum příkonu dávky nevysvětluje. Možná vysvětlení: záření, které spektrometr nezaznamená (energie nad rozsahem spektra, beta nebo neutronové záření), silně stíněný nebo kolimovaný zdroj, nebo chyba měření příkonu. Místo doporučujeme před zahájením prací ověřit samostatným měřením.
