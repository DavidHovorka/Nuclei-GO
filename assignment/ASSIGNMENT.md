# HackFJFI 2026 – Úloha 4

**Ukažte mi hotspoty!**

**Vizualizace výsledků gama-spektrometrického průzkumu pomocí rozšířené reality**

## Stručně

Ionizující záření nevidíme, ale můžeme měřit a vizualizovat jeho účinky. Cílem této úlohy je vytvořit nástroj pro prezentaci dat z gama-spektrometrického průzkumu pomocí rozšířené reality (AR).

## Úvod

Náš příběh začíná na brownfieldu, u trosek kdysi slavné továrny, kde se prý hojně používaly radionuklidové zdroje, ale všechny podrobnosti se ztratily v čase. Vaši kolegové strávili dny podrobným průzkumem lokality a zmapovali plochu 100 × 100 m přenosným 2" spektrometrem NaI(Tl). V každém bodě mřížky s krokem 1 m se tři minuty zaznamenával příkon prostorového dávkového ekvivalentu (Ḣ*(10)) a energetické spektrum. Data jsou připravená a je jasné, že výsledky jsou poněkud neobvyklé.

Teď tam stojíte se zástupcem developera, mistrem stavební čety a bezpečnostním inspektorem a ti jednohlasně říkají: „Ukažte nám hotspoty! Ukažte nám, kde je bezpečné pracovat a kam se zatím nesmí!“

Vaším úkolem je převést surová data do vizualizace v rozšířené realitě, které porozumí každý. Kdokoli s telefonem nebo tabletem s GPS by měl mít možnost projít lokalitu a vidět, kde jsou naměřené hodnoty vysoké a který radionuklid je způsobuje. Vytvořte ji jako **open-source, znovupoužitelný** nástroj, který si další průzkumný tým může spustit na vlastních datech.

## Co dostanete

`Dataset.zip` obsahuje:

| Soubor                  | Obsah                                                                                     |
| :---------------------- | :---------------------------------------------------------------------------------------- |
| `Complete_dose_map.tif` | GeoTIFF, jedno pásmo: surový příkon H*(10) v bodech mřížky, v Sv/h                        |
| `Hackathon_data.csv`    | data ve formátu CSV                                                                       |
| `readme.txt`            | popis struktury souboru CSV                                                               |

### Podrobnosti o datech

- **Souřadnice:** `X` a `Y` jsou východní a severní souřadnice v metrech, **EPSG:3045** (ETRS89 / UTM zóna 33N).
  GeoTIFF používá stejný souřadnicový systém.
- **Jednotky:** `H10` a GeoTIFF jsou v **Sv/h** (1 µSv/h = 10⁻⁶ Sv/h). Spektra jsou počty impulzů na kanál.
- **Energetická kalibrace:** sloupec `ch_N` (N = 0 … 1023) pokrývá **3N až 3N + 3 keV**. První kanál
  je 0–3 keV, kalibrace udává dolní okraj a nemá žádný offset. Spektrum pokrývá 0–3072 keV.
- **Výška:** všechna měření byla provedena 1,05 m nad povrchem.
- **Mřížka:** body tvoří pravidelnou mřížku. Její krok vezměte z dat, nezadávejte ho napevno.
- **Detektor:** 2" × 2" NaI(Tl), energetické rozlišení ~7 % FWHM při 662 keV.

## Co vytvoříte

Open-source sadu nástrojů ze dvou částí, které spolu komunikují přes obyčejné soubory.

První část analyzuje vstupní soubory a zapisuje výstupy jako obyčejné soubory v dobře zdokumentovaných formátech (GeoJSON, GeoTIFF, KMZ). Velmi doporučujeme Jupyter notebook s kódem v Pythonu a komentářovými buňkami v Markdownu.

Druhá část zobrazuje data uživateli v prostředí AR na telefonu nebo tabletu s GPS přímo na místě.

Toto rozdělení umožňuje týmu pracovat paralelně: fyzici pracují na spektrech, zatímco programátoři staví
AR část. Na formátech souborů v `results/` se dohodněte včas (viz [Co odevzdat](#co-odevzdat)).

K zobrazení výsledků můžete použít volně dostupný software třetích stran (například
existující AR nebo GIS aplikaci, která umí zobrazit vrstvy GeoJSON nebo GeoTIFF). Upřednostňuje se řešení, které nepotřebuje **žádný další
software** kromě vašeho vlastního (například webová aplikace běžící v prohlížeči telefonu), a
porota to zohledňuje v úrovních 4 a 5.

## Úrovně

Řešte je postupně nebo paralelně. Každá úroveň má **milník**, který můžete ukázat, a
**výstup**, který můžeme zkontrolovat. Body dávají dohromady 100: **40 za analýzu, 30 za AR, 30 za open
source, dokumentaci a opakovatelnost spuštění**.

### Analýza (40 b.)

#### Úroveň 0 — Hrubý přehled *(5 b.)*

Načtěte data a vizuálně prohlédněte GeoTIFF na 2D webové mapě, v QGIS nebo v nástroji podle vlastní volby,
nad podkladovou mapou OpenStreetMap nebo leteckým snímkem.

- **Milník:** máte hrubou představu o datech, která budete zpracovávat.
- **Výstup:** `results/rough.png`, snímek obrazovky s rastrem H*(10) umístěným na mapě na správném místě.

#### Úroveň 1 — Vrstevnice *(10 b.)*

Sestrojte izolinie příkonu H*(10) („izodózy“) na úrovních **1, 10 a 100 µSv/h (nebo jiných, které uznáte za vhodné)** pro každou úroveň,
která se v datech vyskytuje, a uveďte, které úrovně dosaženy nejsou. Pokud to pomůže, interpolujte a vyhlazujte, ale
**svou volbu zdůvodněte**. Vyhlazení snižuje šum, ale zároveň snižuje maxima hotspotů, takže izolinie
přítomná v surových datech se po vyhlazení může zmenšit nebo zmizet.

- **Milník:** mapa s izoliniemi nad rastrem.
- **Výstup:** `results/isolines_total.geojson` (polygony, vlastnost `level_uSv_h`). Přijatelné jsou i KMZ nebo GeoTIFF.

#### Úroveň 2 — Co je tam, co by tam být nemělo? *(10 b.)*

Sečtěte všechna spektra do **sumárního spektra** pro celou plochu. Najděte fotopíky, definujte
**energetická okna** a rozhodněte, které radionuklidy jsou přítomny. [InterSpec](https://github.com/sandialabs/InterSpec)
(zdarma, open source) je zde dobrým pomocníkem.

Kandidáti (každý může, ale nemusí být v datech přítomen):

| Nuklid  | Hlavní gama linie (keV)           |
| :------ | :-------------------------------- |
| Co-57   | 122,1; 136,5                      |
| Co-60   | 1173,2; 1332,5                    |
| Cs-137  | 661,7                             |
| Ir-192  | 296,0; 308,5; 316,5; 468,1        |

Simulované pole zahrnuje přírodní pozadí, takže uvidíte i linie přírodních radionuklidů, jako je K-40, a rozpadových řad U-238 a Th-232. Ty není nutné uvádět ani vyhodnocovat.

- **Milník:** graf sumárního spektra s označenými identifikovanými píky.
- **Výstupy:** `results/summary_spectrum.png` a `results/nuclides.md` s vaším verdiktem o přítomnosti každého nuklidu a komentáři k použitému postupu vyhodnocení.

#### Úroveň 3 — Rozplétání pole *(15 b.)*

Pro každý identifikovaný radionuklid spočítejte v každém bodě mřížky **čistou četnost** v okně jeho fotopíku.
Nejlépe odstraňte kontinuum pod píkem (pomocí oken na obou stranách nebo vlastní metodou) a výsledek
zmapujte.

- **Milník:** jedna mapa pro každý nuklid.
- **Výstupy:** `results/maps/<nuclide>_cps.geojson`, KMZ nebo GeoTIFF, vizualizované s úrovněmi podle vaší volby.

### Rozšířená realita (30 b.)

#### Úroveň 4 — Stolní 3D demonstrace *(5 b.)*

Najděte způsob, jak zobrazit výsledky (soubory GeoTIFF, GeoJSON nebo KMZ) ve 3D nad terénem a ortofotem.

- **Milník:** laboratorní demonstrace.
- **Výstup:** `results/tabletop.mp4`, záznam stolní demonstrace.

#### Úroveň 5 — AR na skutečné lokalitě *(25 b.)*

Zajistěte zobrazení výsledků na místě pomocí AR, s umístěním a orientací svázanými s GPS a kompasem.
Uživatel by měl mít možnost procházet skutečnou lokalitu a prohlížet naměřená data: GeoTIFF, izolinie a izolinie nebo mapy pro jednotlivé radionuklidy.

Data můžete přesunout na vhodnější místo (viz [Demonstrace](#demonstrace)).

### Open source, dokumentace a opakovatelnost spuštění (30 b.)

Řešení by mělo být znovupoužitelné, nejlépe tak, abychom ho mohli otestovat **vlastním spuštěním na druhém, neznámém
datasetu**.

| Část | Body | Co chceme |
| --- | --- | --- |
| Open source | 5 | licence podle [Pravidel](#pravidla), čistý repozitář (žádné tajné údaje, žádné velké generované soubory v commitech, uvedení autorů převzatého kódu) |
| Dokumentace | 10 | Cizí člověk dokáže vše nainstalovat a spustit jen podle vašeho README; metody každé úrovně jsou vysvětleny, s obrázky |
| Opakovatelnost | 15 | Jeden příkaz spustí celou analýzu z konfiguračního souboru; skrytý dataset funguje bez úprav kódu; AR prohlížeč načte nové výsledky bez nového sestavení |

Identifikace nuklidů může zůstat ručním krokem (např. v InterSpecu). Na skrytém datasetu pak vaše
pipeline jednoduše zpracuje okna nuklidů uvedených v konfiguraci a my zkontrolujeme
výsledné mapy a izolinie. Automatická identifikace je volitelná.

## Co odevzdat

Veřejný Git repozitář obsahující:

```text
README.md          instalace, spuštění, použití; metody pro každou vyřešenou úroveň
LICENSE            MIT pro kód; CC BY-SA 4.0 pro dokumentaci a výsledky (viz Pravidla)
AI_USE.md          prohlášení o použití AI (viz Pravidla)
config.*           všechna nastavení specifická pro dataset (vstupní cesty, úrovně, transformace přesunu)
requirements.txt   nebo environment.yml / Dockerfile, s pevnými verzemi
results/           výstupy úrovní 0–4 pro poskytnutý dataset
demo/              odkaz na video z lokality pro úroveň 5 (viz Demonstrace)
```

`results/tabletop.mp4` udržujte krátké a malé; pokud je velké, nahrajte ho online a odkažte na něj z `demo/`.

**Výsledky musí být v původních souřadnicích**, i když jste lokalitu pro demonstraci
přesunuli. Hodnocení vůči skutečnosti je tak jednoduché.

## Jak hodnotíme

| Část | Body | Jak kontrolujeme |
| --- | --- | --- |
| Ú0 Hrubý přehled | 5 | rastr leží na mapě na správném místě |
| Ú1 Vrstevnice | 10 | překryv (IoU) vašich polygonů se skutečnými izoliniemi; zdůvodnění vyhlazení |
| Ú2 Co je tam, co by tam být nemělo? | 10 | verdikty přítomen/nepřítomen vůči skutečnosti (chybné „přítomen“ stojí stejně jako přehlédnutí); rozumná okna a postup |
| Ú3 Rozplétání pole | 15 | mapy jednotlivých nuklidů vůči skutečnosti (polohy hotspotů, tvar); odečet kontinua |
| **Analýza** | **40** | |
| Ú4 Stolní 3D demonstrace | 5 | výsledky zobrazené ve 3D nad terénem a ortofotem, na správném místě |
| Ú5 AR na skutečné lokalitě | 25 | umístění a orientace svázané s GPS a kompasem a stabilní při chůzi; zobrazitelné všechny vrstvy (GeoTIFF, izolinie, mapy nuklidů); použitelnost |
| **Rozšířená realita** | **30** | |
| Open source | 5 | licence, čistota repozitáře |
| Dokumentace | 10 | postupujeme jen podle vašeho README a ničeho jiného |
| Opakovatelnost | 15 | skrytý dataset: proběhne, dá správné výsledky, zobrazí se v AR prohlížeči |
| **Open source, dokumentace, opakovatelnost** | **30** | |
| **Celkem** | **100** | |

**Jak spustíme váš kód:** naklonujeme váš repozitář na čistý stroj, budeme postupovat jen
podle vašeho README, nasměrujeme vaši konfiguraci na druhý dataset a spustíme vaši pipeline. Poté nové
výsledky načteme do vašeho AR prohlížeče. Druhý dataset má stejný formát a stejný seznam kandidátů;
zdroje, jejich polohy a aktivity se mohou lišit. Každý krok, který vyžaduje úpravu kódu nebo
dotaz na váš tým, stojí body.

## Demonstrace

Simulovaná data můžete **přesunout** na libovolné vhodnější místo (pouze rigidní posun a rotace,
**bez změny měřítka** pro použití na místě). Transformaci uveďte v konfiguraci.

- **Úroveň 4, na stole:** ukažte výsledky živě v prezentační místnosti, ve 3D nad terénem a
  ortofotem. Vyhovuje jak miniatura lokality na stole v AR, tak 3D prohlížeč terénu. Nahrajte
  to jako `results/tabletop.mp4`.
- **Úroveň 5, na místě:** natočte video z procházky po lokalitě, buď na původním místě, nebo na
  přesunutém (podle vaší volby). Ukažte obrazovku telefonu a ideálně i druhou kameru, která ukazuje, kde
  stojíte. Na video odkažte z `demo/`.

## Tipy

**Fyzika**

- Přírodní pozadí v Česku je typicky ~0,05–0,2 µSv/h. Cokoli od 1 µSv/h výše je výrazně nad ním.
- Píky NaI(Tl) jsou široké (FWHM roste zhruba s √E). Okno o šířce zhruba ±1–1,5 FWHM kolem píku je dobrý začátek.
- Každá gama linie zanechává pod svým píkem comptonovské kontinuum. Počty v nízkoenergetickém okně proto
  zahrnují i příspěvky všech linií s vyšší energií a před mapováním je musíte odečíst („stripping“).
- Co-60 na 1332 keV a K-40 na 1461 keV jsou od sebe jen ~130 keV a píky NaI jsou v této oblasti široké.
- Přírodní linie leží blízko kandidátních linií: Tl-208 (583 keV) a Bi-214 (609 keV) vedle Cs-137
  (662 keV); Bi-214 (1120 a 1238 keV) po obou stranách Co-60 (1173 keV).
- Počty impulzů mají Poissonovo rozdělení: σ ≈ √N. Okna s malým počtem impulzů v jednotlivých bodech jsou zašuměná, což je důvod k vyhlazení nebo agregaci, ale promyslete, co to stojí.
- Slabý nuklid se může v součtu přes celou plochu ztratit. Porovnejte sečtené spektrum „horkých“ bodů se spektrem „studených“ bodů.
- Přesně vzato jsou čáry konstantního dávkového *příkonu* izolinie příkonu H*(10). Výraz „izodóza“ se zde používá volně.

**Geo**

- EPSG:3045 (ETRS89 / UTM zóna 33N) je metrický UTM systém. GPS a GeoJSON (RFC 7946) používají WGS 84 lon/lat (EPSG:4326). Použijte `pyproj` / `proj4js`.
- Pozor na pořadí os: EPSG:3045 oficiálně uvádí severní souřadnici před východní. V `pyproj` vytvářejte
  transformace s `always_xy=True`, abyste vždy předávali (východní, severní) a dostávali zpět (lon, lat).
- Užitečné nástroje: `numpy`, `pandas`, `rasterio`/GDAL, `scipy.ndimage`, `scikit-image`, `matplotlib` nebo `shapely`, Leaflet/OpenLayers, QGIS.

**Opakovatelnost**

- Zafixujte verze závislostí. Stačí `run.sh`, `Makefile` nebo `python -m yourtool --config config.yaml`.
- Před termínem odevzdání ať člen týmu, který kód nepsal, nainstaluje a spustí ho podle README
  na čistém stroji nebo v čistém kontejneru.
- Vytvořte si sami falešný „druhý dataset“ (např. přesuňte nebo odstraňte hotspot) a ověřte, že se nic nerozbije.

## Pravidla

- **Licence dat:** poskytnuté datasety jsou zveřejněny pod licencí **CC BY-SA 4.0**.
- **Vaše licence:** svůj **kód** zveřejněte pod licencí **MIT**. Vaše
  **výsledky a dokumentace** jsou odvozeny z dat, proto musí být zveřejněny pod licencí **CC BY-SA 4.0**.
- **Nástroje AI** jsou povoleny, ale v `AI_USE.md` musíte uvést, **přesně které nástroje jste použili, k čemu a jak**,
  v souladu s rámcovými pravidly Českého vysokého učení technického (ČVUT) pro používání
  umělé inteligence.

## Upozornění

Při přípravě datasetu nebylo ublíženo žádnému zvířeti. Data jsou simulovaná a události nepředstavují skutečnou lokalitu ani měření. Jakákoli podobnost je čistě náhodná.

## Poděkování

V rámci přípravy dat bylo použito nástrojů vyvinutých v rámci projektu POSTŘEH.
Projekt „Pozemní a letecké výcvikové středisko pro týmy radiační havarijní připravenosti“ (POSTŘEH) byl podpořen Ministerstvem vnitra z programu Otevřené výzvy v bezpečnostním výzkumu 2023–2029 (OPSEC).

## Prohlášení o použití nástrojů umělé inteligence

Nástroje AI (ChatGPT, Claude Code) byly použity jako pomoc s kódem a při úpravách textu.

## Kontakty a mentoři

| Mentor | E-mail |
| --- | --- |
| Václav Štěpán | <stepavac@cvut.cz> |
| Martin Kaschner | <kaschmar@cvut.cz> |
