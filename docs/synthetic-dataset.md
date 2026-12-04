# Syntetické datasety pro testování

Porota spustí naši analýzu na druhém, neznámém datasetu se stejným formátem a stejnými kandidátními radionuklidy, ale s jinými zdroji, polohami a aktivitami. Zadání proto doporučuje vyrobit si vlastní „druhý dataset“ a ověřit, že se pipeline nerozbije. Tento dokument popisuje, jak takové datasety vyrábět, jak věrně se dají přiblížit poskytnutým datům a kde jsou hranice.

> **Stav:** návrh ověřený prototypem. Generátor zatím není součástí repozitáře.

Vlastnosti poskytnutých dat, ze kterých návrh vychází, shrnuje kapitola [Jak data pravděpodobně vznikla](dataset.md#jak-data-pravděpodobně-vznikla).

## Proč vlastní data

- **Známá pravda:** u vlastního datasetu přesně víme, kde jsou zdroje, které radionuklidy jsou přítomny a jak vypadají skutečné izolinie. Můžeme tedy měřit chyby pipeline, ne jen kontrolovat, že doběhne.
- **Robustnost:** můžeme měnit velikost a krok mřížky, počátek souřadnic a pořadí řádků, tedy vše, co zadání zakazuje zadávat napevno.
- **Okrajové případy:** žádný zdroj, slabý zdroj u detekčního limitu, zdroj na okraji plochy, překrývající se zdroje.

## Možné přístupy

| Přístup | Věrnost poskytnutým datům | Co umí | Omezení |
| --- | --- | --- | --- |
| 1. Úpravy poskytnutých dat (ořez, zrcadlení, otočení, přečíslování mřížky) | stejná data | testy formátu a orientace | zdroje nelze nezávisle přesouvat ani odebírat, žádná nová pravda |
| 2. **Empirická jádra naučená z poskytnutých dat** (doporučeno) | velmi vysoká, ověřeno | přesun, odebrání, změna síly a počtu zdrojů Cs-137 a Co-60, jiná mřížka | jen radionuklidy přítomné v datech, tvar zdroje Cs-137 je pevně daný |
| 3. Analytický model odezvy detektoru | střední | libovolná linie, tedy i Co-57 a Ir-192 | přibližné kontinuum, nutné ověřit v InterSpecu |
| 4. Plná simulace Monte Carlo (např. Geant4) | fyzikálně nejlepší, ale nereprodukuje artefakty generátoru | cokoli | velká pracnost, pro hackathon nepřiměřené |

Doporučujeme kombinaci 2 a 3: empirická jádra pro radionuklidy, které v datech jsou, a analytické šablony pro Co-57 a Ir-192, které v poskytnutých datech chybějí, ale ve skrytém datasetu být mohou.

## Empirická jádra (ověřený prototyp)

### Princip

Spektrum v každém bodě se modeluje jako součet pozadí a příspěvků jednotlivých zdrojů. Příspěvek zdroje závisí jen na vodorovné vzdálenosti od něj:

```text
μ(bod, E) = pozadí(E) + Σ síla_k · K_typ(vzdálenost_k, E)
dávka(bod) = pozadí_dávky + Σ síla_k · D_typ(vzdálenost_k)
```

1. **Učení:** jádra `K` (střední spektrum) a `D` (dávka) pro Co-60 a Cs-137 a konstantní pozadí se odhadnou z poskytnutého datasetu jedinou lineární úlohou nejmenších čtverců. Do 20 m je jádro po částech lineární v uzlech 0, 0,5, 1, … 20 m. Dál klesá podle pevného fyzikálního průběhu `exp(−μr) / (r² + h²)` (μ = 0,009 m⁻¹, h = 2 m). Bez tohoto omezení se konstantní posun přelévá mezi pozadím a „ocasy“ jader a úloha je degenerovaná.
2. **Skládání scény:** zdroje se umístí na nové pozice s volitelnou silou (1 = síla zdroje v poskytnutých datech).
3. **Vzorkování šumu stejně jako u originálu:** `počty = 6 · Poisson(μ / 6)`, dávka s multiplikativním Gaussovým šumem. GeoTIFF dostane vlastní nezávislou realizaci šumu dávky.
4. **Zápis ve stejném formátu:** CSV se stejnou hlavičkou, čísla ve formátu `%.10g`, konce řádků LF, pořadí řádků „X vnější, Y vnitřní“. GeoTIFF se stejnými tagy, tedy uložený jihem nahoru, `PixelIsArea`, EPSG:3045. K tomu `truth.json` se zadáním scény.

Jádra se z dat naučí za méně než 1 s, vygenerování jednoho datasetu 101 × 101 trvá asi 1 s.

### Ověření

Jádra naučená na polovině bodů (šachovnice) a vyhodnocená na druhé polovině:

| Kontrola | Výsledek |
| --- | --- |
| χ²/stupeň volnosti spekter (30 až 1600 keV, rozptyl 6μ) | 1,14 (pásma 1,07 až 1,19) |
| z-skóre v okně Co-60 a K-40 | směrodatná odchylka 1,00 a 1,01 |
| z-skóre v okně Cs-137 | směrodatná odchylka 2,7, chyba modelu asi 5 % na okraji disku 3 až 8 m od středu |
| relativní reziduum dávky | 4,2 % (šum 3,9 % plus chyba modelu) |

Replika původní scény vygenerovaná z naučených jader v porovnání s poskytnutými daty:

| Vlastnost | Poskytnutá data | Replika |
| --- | ---: | ---: |
| H10 minimum / medián / maximum (µSv/h) | 0,128 / 0,263 / 49,59 | 0,130 / 0,261 / 49,88 |
| H10 99. percentil (µSv/h) | 7,54 | 7,38 |
| bodů ≥ 1 µSv/h / ≥ 10 µSv/h | 1311 / 22 | 1321 / 23 |
| medián celkového počtu impulzů | 74 592 | 74 478 |
| všechny počty násobkem 6 | ano | ano |
| kanálů nulových ve všech spektrech | 189 | 189 |
| podíl nul nad 1,6 MeV | 87,5 % | 87,5 % |
| korelace celkové četnosti a H10 | 0,641 | 0,643 |
| poloha píku Cs-137 / K-40 (keV) | 667,3 / 1459,8 | 667,3 / 1459,8 |
| GeoTIFF: EPSG, měřítko osy Y | 3045, +1 | 3045, +1 |
| relativní rozdíl GeoTIFF a CSV | 5,5 % | 6,0 % |
| velikost CSV | 27 430 585 B | 27 433 301 B |

Replika tedy prakticky reprodukuje statistiku, artefakty i formát originálu. Prototyp vyzkoušel i scénu s přesunutým Co-60 (dvojnásobná síla) a přesunutým zeslabeným Cs-137 (síla 0,3). Mapy dávky i četností v oknech vypadají podle očekávání.

### Známá omezení

- **Prstenec ve vzdálenosti 20 m:** u zesíleného Co-60 je v celkové četnosti vidět slabý prstenec v místě přechodu jádra na fyzikální ocas. Jádro Co-60 navíc v této vzdálenosti nese část rozptylu od zdrojů Cs-137, které jsou asi 22 m daleko. Opravit lze vyhlazením nebo monotónní regularizací jádra.
- **Šum dávky** je v prototypu 4,2 %, správněji 3,9 %. Rozdíl GeoTIFF a CSV proto vychází 6,0 % místo 5,5 %.
- **Jen Cs-137, Co-60 a pozadí.** Co-57 a Ir-192 v poskytnutých datech nejsou, takže jejich jádra se z dat naučit nedají (viz přístup 3).
- **Tvar zdroje je pevný:** každý nový zdroj Cs-137 je stejný disk o poloměru asi 5 m, jen jinak silný. Bodový zdroj Cs-137 nebo liniový zdroj tímto způsobem nevznikne.
- **Rozsah vzdáleností:** jádra jsou naučená do asi 95 m. Pro větší plochy se používá fyzikální ocas, který je jen přibližný.
- **Konstantní pozadí:** prostorové změny přírodního pozadí a lineární útvar kolem 375 keV se nemodelují.
- **Riziko „učení na test“:** syntetická data z našich jader věrně napodobují *tento* dataset. Skrytý dataset vznikl původním generátorem, který může obsahovat jevy, jež z poskytnutých dat nevidíme. Syntetická data proto ověřují robustnost a správnost implementace, ne fyzikální správnost metody.

## Libovolné místo a plocha m × m metrů

Generátor už podporuje libovolný počátek, počet bodů a krok mřížky. Pro zadání „střed v daném místě, čtverec m × m“ stačí tenká nadstavba:

- **Poloha:** střed zadaný ve WGS 84 se převede přes `pyproj` (`always_xy=True`) do EPSG:3045 a počátek mřížky je střed minus m/2. Ověřeno na scéně 200 × 200 m se středem v Brně.
- **Rozsah platnosti EPSG:3045** je 12° až 18° v. d. Formát datasetu tento systém předepisuje, proto ho zachováme. Pro místa mimo rozsah, například Ostravsko kolem 18,3° v. d., generátor má vypsat varování, protože zkreslení roste.
- **Fyzika na poloze nezávisí.** Formát neobsahuje terén (Z je výška nad zemí), takže poloha mění jen souřadnice. Úroveň přírodního pozadí může být volitelný parametr.
- **Rozmístění zdrojů:** zadané v metrech od počátku, ve WGS 84, nebo náhodně se zadaným semínkem. Původní rozložení lze přenést posunem. Při jiném m se dá rozložení přeškálovat, velikost samotných zdrojů (disk Cs-137 o poloměru asi 5 m) se ale nemění.

Velikost výstupu roste s počtem bodů `(m / krok + 1)²`, na jeden bod připadá asi 2,6 kB CSV:

| Plocha, krok 1 m | Bodů | CSV | Paměť prototypu | Poznámka |
| --- | ---: | ---: | ---: | --- |
| 100 × 100 m | 10 201 | 27 MB | | jako originál |
| 200 × 200 m | 40 401 | 105 MB | 1,35 GB | změřeno, 3,2 s |
| 500 × 500 m | 251 001 | asi 650 MB | asi 8 GB | odhad, nutné zpracování po částech |
| 1 × 1 km | 1 002 001 | asi 2,6 GB | asi 33 GB | odhad, nutné zpracování po částech nebo větší krok |

Prototyp drží v paměti celé pole středních hodnot, proto je nad zhruba 300 m potřeba generovat a zapisovat po blocích řádků. U velkých ploch je navíc vhodné zvážit větší krok (například 5 m), protože s takovým objemem musí pracovat i pipeline. Jádra jsou naučená do vzdálenosti asi 95 m od zdroje, dál se používá přibližný fyzikální ocas. Příspěvek zdroje tam je ale už blízko pozadí. Konstantní pozadí je na velkých plochách nerealistické, volitelně ho lze nahradit hladkým náhodným polem.

## Analytické šablony pro chybějící radionuklidy

Pro Co-57 (122,1 a 136,5 keV) a Ir-192 (296,0, 308,5, 316,5 a 468,1 keV, plus slabší linie 604 a 612 keV) navrhujeme přibližnou odezvu:

- **Fotopík:** Gaussova funkce se šířkou podle průběhu rozlišení změřeného na datech. FWHM je 6,7 % při 662 keV a 5,0 % při 1173 keV, což odpovídá závislosti zhruba √E. Polohu píku je potřeba posunout stejně jako u pozorovaných linií.
- **Kontinuum:** tvar comptonovského kontinua a píku zpětného rozptylu převzatý z jádra Cs-137, přeškálovaný na comptonovskou hranu dané linie.
- **Poměr pík / celkem a prostorový průběh:** převzaté z jádra nejbližší linie podle energie a zkorigované na útlum ve vzduchu.

Takové šablony budou méně věrné než empirická jádra. Jejich tvar je proto vhodné porovnat v InterSpecu s modelovou odezvou detektoru NaI 2" × 2".

## Doporučená sada testovacích scénářů

| Scénář | Co ověřuje |
| --- | --- |
| replika originálu | pipeline dává stejné výsledky jako na poskytnutých datech |
| přesunuté zdroje s jinou silou | nic není zadané napevno, mapy sledují zdroje |
| jen Cs-137, jen Co-60 | verdikt „nepřítomen“ u odebraného radionuklidu |
| jen pozadí | žádné falešné identifikace, úroveň 1 µSv/h není dosažena |
| slabý zdroj (síla 0,02 až 0,1) | detekční limit, porovnání horkých a studených míst |
| zdroj na okraji plochy | izolinie a okna na hraně mřížky |
| dva zdroje těsně u sebe | stripping a oddělení hotspotů |
| mřížka 80 × 120, krok 2 m, jiný počátek | odvození mřížky z dat |
| zamíchané pořadí řádků | nezávislost na pořadí v CSV |
| Co-57 nebo Ir-192 (po doplnění šablon) | identifikace a mapování radionuklidů, které v originálu nejsou |

## Licence a ukládání

Jádra jsou odvozená z poskytnutých dat pod licencí CC BY-SA 4.0, proto se stejná licence vztahuje i na syntetické datasety. Jeden dataset má asi 27 MB. Do repozitáře proto patří jen generátor, popisy scén a případně malé kontrolní výstupy. Samotné datasety se budou generovat na vyžádání do adresáře ignorovaného Gitem.

## Další kroky

1. Přesunout generátor do repozitáře jako nástroj se zafixovanými závislostmi a testy, výstupy generovat do ignorovaného adresáře.
2. Odstranit prstenec ve 20 m a nastavit šum dávky na 3,9 %.
3. Doplnit volby pro zamíchané pořadí řádků a nečtvercové mřížky.
4. Doplnit analytické šablony pro Co-57 a Ir-192 a ověřit je v InterSpecu.
5. Vygenerovat sadu scénářů výše a používat ji jako regresní testy pipeline.
