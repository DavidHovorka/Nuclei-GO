# Syntetické datasety pro testování

Porota spustí naši analýzu na druhém, neznámém datasetu se stejným formátem a stejnými kandidátními radionuklidy, ale s jinými zdroji, polohami a aktivitami. Zadání proto doporučuje vyrobit si vlastní „druhý dataset“ a ověřit, že se pipeline nerozbije. K tomu slouží generátor `synthgen` v tomto repozitáři.

> **Stav:** generátor je implementovaný a otestovaný. Umí všechny čtyři kandidátní radionuklidy a přírodní pozadí: Cs-137 a Co-60 s jádry naučenými z poskytnutých dat, Co-57 a Ir-192 s analytickými jádry (viz [Analytická jádra pro Co-57 a Ir-192](#analytická-jádra-pro-co-57-a-ir-192)).

Vlastnosti poskytnutých dat, ze kterých generátor vychází, shrnuje kapitola [Jak data pravděpodobně vznikla](dataset.md#jak-data-pravděpodobně-vznikla).

## Proč vlastní data

- **Známá pravda:** u vlastního datasetu přesně víme, kde jsou zdroje, které radionuklidy jsou přítomny a jaké je skutečné pole bez šumu. Můžeme tedy měřit chyby pipeline, ne jen kontrolovat, že doběhne.
- **Robustnost:** můžeme měnit velikost a krok mřížky, polohu na mapě a pořadí řádků, tedy vše, co zadání zakazuje zadávat napevno.
- **Okrajové případy:** žádný zdroj, slabý zdroj u detekčního limitu, zdroj na okraji plochy, zdroje těsně u sebe.

## Rychlý start

Potřeba je Python 3.12 nebo novější (ověřeno na 3.12 a 3.14).

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Kontrola scén bez generování
.venv/bin/python -m synthgen validate synthetic/scenarios/*.json

# Naučení modelu z poskytnutého datasetu (asi 1 s), volitelné
.venv/bin/python -m synthgen learn --out synthetic/output/model.npz

# Vygenerování všech scénářů, každý do vlastního podadresáře
.venv/bin/python -m synthgen make synthetic/scenarios/*.json --model synthetic/output/model.npz --out synthetic/output
```

Bez `--model` se model naučí automaticky z poskytnutého datasetu podle [`synthetic/reference.json`](../synthetic/reference.json). Adresář `synthetic/output/` je ignorovaný Gitem. Další volby:

| Volba | Význam |
| --- | --- |
| `--zip` | zabalí dataset také do `Dataset.zip` jako u originálu |
| `--overwrite` | dovolí zapisovat do neprázdného adresáře; přepíše jen generované soubory a smaže starý `Dataset.zip`, pokud se nový nevytváří; jiné soubory nemaže |
| `--per-scene-dirs` | podadresář podle názvu scény i pro jedinou scénu |
| `--chunk-points` | počet bodů zpracovaných najednou (výchozí 5000), ovlivňuje jen paměť, ne výsledek |

## Výstup

Každý vygenerovaný dataset má stejné soubory a formát jako poskytnutý archiv a navíc adresář `truth/` se známou pravdou:

| Soubor | Obsah |
| --- | --- |
| `Hackathon_data.csv` | stejné sloupce, souřadnice `X`, `Y` ve formátu `%.15g`, ostatní čísla `%.10g`, konce řádků LF, počty jako celá čísla |
| `Complete_dose_map.tif` | GeoTIFF se stejnými tagy jako originál: EPSG:3045, uložený jihem nahoru, `PixelIsArea`, vlastní realizace šumu |
| `readme.txt` | popis formátu s výrazným označením, že jde o syntetická data |
| `truth/truth.json` | scéna, semínko, zdroje (EPSG:3045, WGS 84 i offset od počátku), přítomné a nepřítomné radionuklidy, parametry šumu |
| `truth/dose_Sv_h.tif` | dávkový příkon bez šumu |
| `truth/<nuclid>_cps.tif` | četnost impulzů bez šumu od zdrojů daného radionuklidu (všechny kanály) |
| `Dataset.zip` | jen s volbou `--zip`: CSV, GeoTIFF a `readme.txt` |

Výstup je pro stejnou scénu, semínko a model vždy bajtově stejný a nezávisí na `--chunk-points`.

## Formát scény

Scéna je soubor JSON. Příklad:

```json
{
  "description": "Cs-137 a Co-60 v Brně, nečtvercová mřížka s krokem 2 m",
  "seed": 9,
  "location": {"lat": 49.1951, "lon": 16.6068},
  "size_m": [160, 240],
  "step_m": 2,
  "row_order": "y_major",
  "sources": [
    {"nuclide": "Cs-137", "x_m": 40, "y_m": 180, "strength": 0.5},
    {"nuclide": "Co-60", "x_m": 120, "y_m": 60}
  ]
}
```

| Klíč | Povinný | Význam |
| --- | --- | --- |
| `seed` | ano | nezáporné celé číslo, určuje šum i náhodné zdroje |
| `origin` | jedno z `origin` a `location` | jihozápadní bod mřížky v EPSG:3045: `{"e": …, "n": …}` |
| `location` | jedno z `origin` a `location` | střed mřížky ve WGS 84: `{"lat": …, "lon": …}`; počátek se zaokrouhlí na milimetry |
| `size_m` | ano | strana čtverce v metrech, nebo `[šířka, výška]`; musí být celým násobkem kroku |
| `step_m` | ne | krok mřížky v metrech, výchozí 1, nejméně 0,01 |
| `row_order` | ne | `x_major` (výchozí, jako originál), `y_major` nebo `shuffled` |
| `background_scale` | ne | násobek přírodního pozadí (dávky i spektra), výchozí 1 |
| `sources` | ne | seznam zdrojů, viz níže |
| `random_sources` | ne | `{"count", "nuclides", "strength": [min, max], "margin_m"}` pro náhodně rozmístěné zdroje |
| `allow_large` | ne | nutné pro mřížky nad 5 milionů bodů |
| `description` | ne | volný popis |

Zdroj má `nuclide` (`Cs-137`, `Co-60`, `Co-57` nebo `Ir-192`; název musí mít tvar jako `Cs-137`), volitelně `strength` (1 = síla zdroje v poskytnutých datech, u Co-57 a Ir-192 stejný počet rozpadů jako u zdroje Co-60 v poskytnutých datech) a polohu právě jedním ze tří způsobů: `x_m`/`y_m` (offset od počátku mřížky v metrech), `e`/`n` (EPSG:3045) nebo `lat`/`lon` (WGS 84). Zdroj může ležet i mimo mřížku. Neznámé klíče, neplatné hodnoty, souřadnice mimo rozsah a nepodporované radionuklidy se odmítnou s chybou ještě před zápisem jakéhokoli souboru. Odmítne se i mřížka, jejíž souřadnice by formát `%.15g` v CSV nedokázal zachovat s přesností na milimetr (to nastane až u souřadnic řádově od 10^12 m). Pro místa mimo rozsah platnosti EPSG:3045 (12° až 18° v. d.) se vypíše varování.

Chybová hlášení nikdy neobsahují zadané hodnoty, souřadnice, názvy ani obsah souborů. Místo názvu souboru uvádějí jeho pořadí, například `scene file 2 of 10`. Při generování více scén se před zápisem ověří, že se výstupní adresáře nepřekrývají a že jsou prázdné (pokud není zadáno `--overwrite`).

## Sada scénářů

V [`synthetic/scenarios/`](../synthetic/scenarios/) je připravených čtrnáct scénářů:

| Scénář | Co ověřuje |
| --- | --- |
| `replica` | původní rozložení; pipeline má dát stejné výsledky jako na poskytnutých datech |
| `moved` | přesunuté zdroje, silnější Co-60, slabší Cs-137 |
| `cs_only` | jen Cs-137, Co-60 musí vyjít jako nepřítomný |
| `co_only` | jen Co-60, Cs-137 musí vyjít jako nepřítomný |
| `background_only` | jen pozadí: žádná identifikace a úroveň 1 µSv/h není dosažena |
| `weak_sources` | slabé zdroje u detekčního limitu |
| `edge_sources` | Cs-137 na západním okraji, Co-60 těsně za východním okrajem |
| `close_pair` | Cs-137 a Co-60 šest metrů od sebe: stripping a oddělení hotspotů |
| `other_grid` | jiné místo (Brno), mřížka 160 × 240 m, krok 2 m, pořadí řádků `y_major` |
| `random_shuffled` | náhodné zdroje a zamíchané pořadí řádků CSV |
| `ir_near_cs` | původní rozložení a slabý zdroj Ir-192 8 m od hotspotu Cs-137: stripping a detekce vedle silného zdroje |
| `co57_ir_only` | jen Co-57 a Ir-192 blízko detekční meze; Cs-137 a Co-60 musí vyjít jako nepřítomné |
| `all_four` | všechny čtyři kandidáty na různých místech, Co-57 mezi dvěma hotspoty Cs-137, mřížka s krokem 2 m |
| `ntk_forecourt` | terénní test AR před NTK v Praze-Dejvicích: mřížka 36 × 36 m, krok 1 m, všechny čtyři kandidáty v měřítku 1:1 na skutečném místě; balíček pro iPad staví `scripts/make_ntk_package.py`, viz [ntk-test.md](ntk-test.md) |

## Jak generátor funguje

Spektrum v každém bodě se modeluje jako součet pozadí a příspěvků zdrojů, které závisí jen na vodorovné vzdálenosti od zdroje:

```text
μ(bod, E) = pozadí(E) + Σ síla_k · K_nuklid(vzdálenost_k, E)
dávka(bod) = pozadí_dávky + Σ síla_k · D_nuklid(vzdálenost_k)
```

1. **Učení:** jádra `K` (střední spektrum) a `D` (dávka) pro Co-60 a Cs-137 a konstantní pozadí se odhadnou z poskytnutého datasetu lineární metodou nejmenších čtverců. Polohy referenčních zdrojů jsou v `synthetic/reference.json`; byly zpřesněny minimalizací χ² fitu. Do 20 m je jádro po částech lineární v uzlech 0, 0,5, 1, … 20 m. Dál klesá podle pevného průběhu `exp(−μr) / (r² + h²)` (μ = 0,009 m⁻¹, h = 2 m), bez něhož by se konstantní posun přeléval mezi pozadím a jádry.
2. **Uzly bez dat:** spektrální uzel, na který připadá méně než zhruba dvě spektra (typicky do 1 m od středu zdroje), se ve fitu sváže s nejbližším dobře podloženým uzlem, takže oba sdílí jeden koeficient a jeho měření se ve fitu dál uplatní. Dávka je hladká, proto se odhaduje ve všech uzlech.
3. **Monotonie a nezápornost:** od 1 m dál nesmí jádro se vzdáleností růst. Vynucuje se zvlášť v pásmech po 48 keV izotonickou regresí (pool adjacent violators), která šum průměruje, místo aby ho ořezávala. Záporné kanály způsobené šumem se vynulují a součet pásma se rozdělí mezi kladné kanály, takže výsledné spektrum se nikdy neořezává a pravda v `truth/` přesně odpovídá vzorkovaným středním hodnotám. Po úpravě každého jádra se pozadí a ostatní jádra jednou přepočítají, aby převzala, co upravené jádro dřív vysvětlovalo. Bez tohoto kroku vznikaly kolem přesunutých zdrojů falešné prstence ve vzdálenosti asi 20 m.
4. **Šum jako u originálu:** `počty = 6 · Poisson(μ / 6)` a dávka s multiplikativním Gaussovým šumem. Faktor 6 i úroveň šumu dávky (3,92 %) se měří z dat, ne zadávají napevno. GeoTIFF dostane vlastní nezávislou realizaci šumu dávky.

## Ověření

**Kontrolní body:** jádra naučená na polovině bodů (šachovnice) a vyhodnocená na druhé polovině:

| Kontrola | Výsledek |
| --- | --- |
| χ²/stupeň volnosti spekter (30 až 1600 keV, rozptyl 6μ) | 1,030 |
| z-skóre v okně Co-60 (1110 až 1400 keV), průměr / směrodatná odchylka | −0,03 / 1,00 |
| z-skóre v okně K-40 (1400 až 1520 keV) | −0,02 / 1,00 |
| z-skóre v okně Cs-137 (635 až 695 keV) | −0,17 / 1,92, chyba modelu na okraji disku |
| relativní reziduum dávky | 4,1 % (šum 3,9 % plus chyba modelu) |

**Replika** původní scény (`replica.json`) v porovnání s poskytnutými daty:

| Vlastnost | Poskytnutá data | Replika |
| --- | ---: | ---: |
| H10 medián / 99. percentil / maximum (µSv/h) | 0,2625 / 7,54 / 49,59 | 0,2623 / 7,49 / 52,49 |
| bodů ≥ 1 µSv/h / ≥ 10 µSv/h | 1311 / 22 | 1310 / 22 |
| medián celkového počtu impulzů | 74 592 | 73 818 |
| všechny počty násobkem 6 | ano | ano |
| kanálů nulových ve všech spektrech | 189 | 189 |
| korelace celkové četnosti a H10 | 0,641 | 0,637 |
| poloha píku Cs-137 / K-40 (keV) | 667,3 / 1459,8 | 667,3 / 1459,8 |
| relativní rozdíl GeoTIFF a CSV | 5,55 % | 5,58 % |
| velikost CSV | 27 430 585 B | 27 426 535 B |

**Nezávislá kontrola GeoTIFFu přes GDAL 3.12** (rasterio): syntetické rastry mají stejný souřadnicový systém, stejnou orientaci jihem nahoru, stejné hranice a nejteplejší pixel na stejném místě jako originál.

**Automatické testy:** 207 testů (`pytest`) pokrývá jádra, monotonii a nezápornost, fit se svázanými uzly, validaci scén, formát souborů, determinismus a nezávislost na velikosti bloků, GeoTIFF, `truth.json`, CLI, poškozené vstupy, chybová hlášení a diagnostiku bez zadaných hodnot, věrnost vůči poskytnutým datům a vykreslení obrázků. Kód prošel třemi koly nezávislých revizí (původní kód, opravy a opravy oprav spolu s obrázky) a každá nalezená chyba má regresní test, který na původním kódu selže. Testy a `ruff` běží v GitHub Actions ([`.github/workflows/tests.yml`](../.github/workflows/tests.yml)) a lokálně prošly na Pythonu 3.12 i 3.14, včetně čisté instalace z archivu repozitáře.

## Porovnání s poskytnutými daty v obrázcích

Obrázky vykresluje `python -m synthgen.figures` (vyžaduje `requirements-dev.txt`) do `docs/img/`. Syntetická data v nich pocházejí ze scénáře `replica.json` a dalších připravených scénářů. Ve spektrech a radiálních profilech značí modrá barva poskytnutá data a oranžová syntetická. V mapách modrá škála vyjadřuje velikost hodnoty a původ dat určuje řádek nebo nadpis.

**Mapy:** dávkový příkon, celková četnost a četnost v oknech Cs-137 a Co-60. Horní řádek jsou poskytnutá data, dolní syntetická replika, se stejnou barevnou škálou ve sloupci.

![Mapy poskytnutých dat a syntetické repliky](img/synthetic-maps.png)

**Spektra:** součet všech spekter a průměrná spektra do 2 m od zdrojů Cs-137 a Co-60. Původní spektrum je vykreslené širší čarou pod syntetickým, takže tam, kde se shodují, je vidět modrý okraj.

![Spektra poskytnutých dat a syntetické repliky](img/synthetic-spectra.png)

**Radiální profily:** hodnoty v bodech mřížky podle vzdálenosti od zdroje a jejich průměry v pásmech. Hrb kolem 20 až 30 m v prvních dvou grafech způsobují ostatní zdroje.

![Radiální profily poskytnutých dat a syntetické repliky](img/synthetic-profiles.png)

**Scénáře:** dávkový příkon v poskytnutých datech a v pěti dalších syntetických scénářích se společnou barevnou škálou.

![Dávkový příkon v poskytnutých datech a v syntetických scénářích](img/synthetic-scenarios.png)

## Libovolné místo a velikost plochy

Velikost výstupu roste s počtem bodů `(šířka / krok + 1) · (výška / krok + 1)`, na jeden bod připadá asi 2,6 kB CSV. Generuje se po blocích, takže paměť na velikosti plochy nezávisí:

| Plocha, krok 1 m | Bodů | CSV | Čas | Paměť |
| --- | ---: | ---: | ---: | ---: |
| 100 × 100 m | 10 201 | 27 MB | 0,7 s | |
| 500 × 500 m | 251 001 | 647 MB | 17 s | 350 MB (změřeno) |
| 1 × 1 km | 1 002 001 | asi 2,6 GB | asi 70 s | asi 350 MB (odhad) |

U velkých ploch je vhodné zvážit větší krok, protože s takovým objemem musí pracovat i pipeline.

## Známá omezení

- **Co-57 a Ir-192 jen analyticky.** V poskytnutých datech nejsou, takže jejich jádra se z dat naučit nedají a jsou sestavená z naučených jader a přibližných vlastností detektoru (viz níže). Ověřují postup analýzy, ne přesný tvar skutečné odezvy.
- **Nejjemnější krok mřížky je 1 cm.** Čtení dat (`hotspots` i `synthgen`) kontroluje pravidelnost mřížky s tolerancí 1 mm, takže jemnější krok by se od zaokrouhlovacích odchylek spolehlivě neodlišil.
- **Pevný tvar zdroje:** každý zdroj Cs-137 je stejný disk o poloměru asi 5 m, jen jinak silný. Bodový nebo liniový zdroj Cs-137 tímto způsobem nevznikne.
- **Okraj disku Cs-137:** v okně Cs-137 zůstává chyba modelu asi 5 % ve vzdálenosti 3 až 8 m od středu (směrodatná odchylka z-skóre 1,9 místo 1).
- **Vzdálenost nad 20 m:** pevný fyzikální ocas mezi 20 a 50 m mírně podhodnocuje nízkoenergetickou četnost (o 0,5 až 0,7 %) a nad 50 m ji nadhodnocuje asi o 1,5 až 2 % (dávku asi o 1 %). Medián celkového počtu impulzů repliky proto vychází asi o 1 % nižší než v originálu. Do 20 m souhlasí model s daty na ±0,5 %.
- **Konstantní pozadí:** prostorové změny přírodního pozadí a lineární útvar kolem 375 keV se nemodelují.
- **Nekonzistence originálu se přenáší:** Co-60 má stejně jako v poskytnutých datech velmi nízkou četnost vzhledem k dávce (viz [anomálie 1](dataset.md#1-centrální-hotspot-vysoká-dávka-téměř-žádné-impulzy)).
- **Riziko „učení na test“:** syntetická data věrně napodobují *tento* dataset. Skrytý dataset vznikl původním generátorem, který může obsahovat jevy, jež z poskytnutých dat nevidíme. Syntetická data proto ověřují robustnost a správnost implementace, ne fyzikální správnost metody.

## Analytická jádra pro Co-57 a Ir-192

Jádra Co-57 a Ir-192 sestavuje modul [`synthgen/templates.py`](../synthgen/templates.py) z naučených jader Cs-137 a Co-60 hned po naučení modelu (`synthgen learn` i automatické učení při `synthgen make`). Seznam takto doplněných radionuklidů je v diagnostice modelu (`template_nuclides`).

- **Linie:** Co-57 122,1 a 136,5 keV; Ir-192 296,0, 308,5, 316,5, 468,1, 484,6, 588,6, 604,4 a 612,5 keV, každá s pravděpodobností emise na rozpad (linie nad 1 %).
- **Fotopík:** Gaussova funkce integrovaná přes každý kanál, FWHM 6,7 % při 662 keV, úměrná √E (změřeno na poskytnutých datech), na nominální energii linie.
- **Amplituda a prostorový průběh:** Co-60 je v poskytnutých datech jediný bodový zdroj, proto je vzorem jeho fotopík 1332 keV v každém uzlu jádra. Linie s pravděpodobností emise `y` dostane `y · ε(E) / ε(1332 keV)` násobek jeho četnosti, kde `ε` je přibližná vnitřní účinnost úplného pohlcení krystalu NaI(Tl) 2" × 2", a je navíc zeslabená větším útlumem ve vzduchu, než má linie 1332 keV, na šikmé vzdálenosti k detektoru. Síla `1` tak znamená stejný počet rozpadů jako u zdroje Co-60 v poskytnutých datech; v okně Ir-192 (285 až 333 keV) to dává asi 26 cps a v okně Co-57 (108 až 147 keV) asi 29 cps přímo nad zdrojem.
- **Kontinuum:** comptonovské kontinuum, pík zpětného rozptylu a rozptýlené záření z jádra Cs-137 (fotopík nahrazený přímkou). Energetická osa se po částech lineárně přemapuje tak, aby comptonovská hrana a fotopík Cs-137 padly na hranu a fotopík dané linie, a hustota se násobí sklonem přemapování. Plochu kontinua určuje poměr pík / celkem změřený v jádru Cs-137, přepočtený podle energetické závislosti vnitřního poměru pík / celkem krystalu 2" × 2".
- **Dávka:** jádro dávky Co-60 násobené poměrem dávkových konstant (Ir-192 0,37, Co-57 0,07).

![Analytická jádra Co-57 a Ir-192 vedle naučeného jádra Cs-137: spektrum nad zdrojem a radiální průběh](img/analysis-templates.png)

Tabulky účinnosti, poměru pík / celkem a útlumu ve vzduchu jsou přibližné literární hodnoty. Analytická jádra proto věrně odpovídají polohám, šířkám a poměrům píků, ale tvar kontinua je jen přibližný. Pro ověření postupu analýzy (okna, odečet kontinua, fit píků, detekční meze) to stačí; skutečný tvar odezvy je vhodné porovnat v InterSpecu.

## Licence a ukládání

Jádra jsou odvozená z poskytnutých dat pod licencí CC BY-SA 4.0, proto se stejná licence vztahuje i na syntetické datasety. Jeden dataset 100 × 100 m má asi 27 MB. Do repozitáře proto patří jen generátor, popisy scén a testy. Samotné datasety se generují na vyžádání do `synthetic/output/`, který Git ignoruje.

## Další kroky

1. Porovnat analytická jádra Co-57 a Ir-192 v InterSpecu s modelovou odezvou detektoru NaI 2" × 2".
2. Naučit tvar ocasu jader z dat místo pevného průběhu a zmenšit chybu nad 50 m.
3. Volitelně přidat prostorově proměnné pozadí.
4. Používat sadu scénářů jako regresní testy analytické pipeline, jakmile bude hotová.
