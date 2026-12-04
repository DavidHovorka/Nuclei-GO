# Strážci měsíčního svitu

Plánovaná analytická pipeline pro radiační průzkum a nativní prohlížeč pro iPad pro HackFJFI 2026, úloha 4: **Ukažte mi hotspoty!**

Cílem je převést simulovaná gama-spektrometrická měření na geografické mapy záření, určit, které z kandidátních radionuklidů jsou přítomny, a zobrazit výsledky ve 3D a v rozšířené realitě (AR) venku v terénu.

## Aktuální stav

Repozitář zatím obsahuje zadání, poskytnuté datasety a projektovou dokumentaci. Analytická pipeline je **rozpracovaná**: hotové je načtení dat a úroveň 1 (izolinie). Aplikace pro iPad **zatím není implementována**. Architektura a milníky níže popisují zamýšlenou implementaci; funkční je jen to, co popisuje kapitola [Spuštění analýzy](#spuštění-analýzy).

- [Úplné zadání úlohy 4](assignments/4/ASSIGNMENT.md): závazné požadavky a bodování.
- [Archiv s datasetem](assignments/4/Dataset.zip): poskytnutá simulovaná měření.
- [Informace o akci](INFO.md): harmonogram a pokyny k odevzdání.
- [Shrnutí úloh](TASKS.md): česká shrnutí s jasně označenými vysvětlujícími doplňky.

Celá textová dokumentace repozitáře (README, `INFO.md`, `AI_USE.md`, `TASKS.md` a `assignments/*/ASSIGNMENT.md`) je v češtině. Původní anglické znění je v historii gitu. Binární podklady od organizátorů (`.pptx`, `.pdf`, `.docx`, `.zip`) a datové soubory zůstaly beze změny.

## Spuštění analýzy

Potřebujete Python 3.12 nebo novější. Všechny příkazy spouštějte z kořene repozitáře.

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m hotspots --config config.yaml
```

Pipeline čte poskytnutý dataset přímo z archivu `assignments/4/Dataset.zip`, není potřeba ho rozbalovat. Výstupy zapíše do složky `results/`:

| Soubor | Obsah |
| --- | --- |
| `results/isolines_total.geojson` | polygony oblastí, kde H*(10) dosahuje alespoň dané úrovně; vlastnost `level_uSv_h`, souřadnice WGS 84 |
| `results/isolines_total_summary.json` | přehled úrovní: zda byla dosažena, plocha, počet polygonů; porovnání GeoTIFFu s CSV |

Parametrem `--steps` lze spustit jen vybrané kroky, například `python -m hotspots --steps isolines`.

### Jiný dataset

Zkopírujte `config.yaml` a upravte sekci `input`. Dataset může být archiv ZIP (`archive`) nebo samostatné soubory (bez `archive`); relativní cesty se berou vůči složce s konfigurací. Velikost mřížky, krok, počátek i pořadí řádků se odvozují ze souřadnic v CSV a GeoTIFF se k mřížce přiřadí podle své geotransformace, takže není potřeba nic měnit v kódu. Pokud data neodpovídají očekávanému formátu, pipeline skončí chybovou hláškou s názvem problematického klíče nebo sloupce. Hlášky záměrně neobsahují cesty k souborům ani hodnoty z dat; úplný výpis chyby zobrazí přepínač `--debug`. Pixely GeoTIFFu označené jako „no data“ se z porovnání s CSV vynechají; jako zdroj dávky (`dose.source: geotiff`) se pak GeoTIFF použít nedá.

### Úroveň 1: izolinie dávkového příkonu

- **Zdroj hodnot:** ve výchozím nastavení sloupec `H10` z CSV (`dose.source: csv`). Jde o hodnoty přímo v měřicích bodech se známými souřadnicemi. GeoTIFF obsahuje stejné pole s jinou realizací šumu (rozdíl bodů má směrodatnou odchylku 5,5 %) a lze ho zvolit přes `dose.source: geotiff`.
- **Polygony:** každá úroveň je jeden prvek typu MultiPolygon pokrývající oblast, kde H*(10) ≥ úroveň. Mezi body mřížky se hodnoty lineárně interpolují (algoritmus marching squares, knihovna `contourpy`). Oblasti zasahující k okraji plochy jsou uzavřené podél okraje měření. Prstence mají orientaci podle RFC 7946.
- **Vyhlazení:** ve výchozím nastavení žádné (`dose.smoothing_sigma_m: 0`). Gaussovo vyhlazení s σ = 1 m sníží maximum centrálního hotspotu ze 49,6 na 28,8 µSv/h a s σ = 2 m na 16,0 µSv/h, Plocha izolinie 1 µSv/h přitom vzroste o 1,4 % (σ = 1 m) a 5,3 % (σ = 2 m), plocha malé oblasti 10 µSv/h o 10,9 % a 4,2 %. Vyhlazení tedy výrazně snižuje maxima a u malých oblastí mění i jejich plochu, proto ponecháváme surové hodnoty.
- **Úrovně:** 1, 10 a 100 µSv/h podle zadání a navíc 2 a 5 µSv/h, na kterých se tři hotspoty oddělí. Úroveň **100 µSv/h není v poskytnutých datech dosažena** (maximum je 49,6 µSv/h). Úroveň 10 µSv/h je citlivá na šum: oba jižní hotspoty mají maxima 9,94 a 9,50 µSv/h, tedy těsně pod hranicí.

### Testy a diagnostika

```bash
pip install -r requirements-dev.txt
pytest
python scripts/open_questions_report.py --csv <Hackathon_data.csv> --tif <Complete_dose_map.tif>
```

Poslední příkaz vytvoří `build/open_questions.html`, přehled otevřených otázek k datasetu s grafy. Potřebuje rozbalený dataset.

## Rozsah a výstupy

Zadání odděluje analýzu od vizualizace pomocí zdokumentovaných souborů. Nativní aplikace pro iPad je povolena; webová aplikace je jedním z příkladů upřednostňovaného přístupu, který kromě vlastního řešení týmu nevyžaduje žádný další software.

| Úroveň | Požadovaný výsledek | Výstup | Body |
| --- | --- | --- | ---: |
| 0 | Prohlédnout poskytnutý rastr dávky nad geografickou podkladovou mapou | `results/rough.png` | 5 |
| 1 | Vygenerovat polygony izolinií dávkového příkonu, zpočátku na 1, 10 a 100 µSv/h | `results/isolines_total.geojson` s vlastností `level_uSv_h` | 10 |
| 2 | Sečíst spektra, identifikovat fotopíky a vydat verdikty přítomen/nepřítomen pro kandidátní radionuklidy | `results/summary_spectrum.png` a `results/nuclides.md` | 10 |
| 3 | Zmapovat čisté četnosti ve fotopících pro každý identifikovaný radionuklid, nejlépe s odečtem kontinua | `results/maps/<nuclide>_cps.geojson` | 15 |
| 4 | Ukázat výsledky ve 3D nad terénem a ortofotem, případně i jako miniaturu na stole | `results/tabletop.mp4` | 5 |
| 5 | Ukázat rastr dávky, izolinie a vrstvy jednotlivých radionuklidů venku v AR, s umístěním a orientací svázanými s GPS a kompasem | Video z procházky, na které odkazuje `demo/` | 25 |

Zbývajících **30 bodů** je za open source (5), dokumentaci (10) a opakovatelnost spuštění (15). Úrovně 1 a 3 přijímají i KMZ nebo GeoTIFF podle zadání. Zdokumentujte úrovně izolinií, kterých data nedosahují, a zdůvodněte případné jiné úrovně nebo vyhlazení.

Porota spustí analýzu na druhém, neznámém datasetu stejného formátu. Vstupní cesty, úrovně, okna radionuklidů a nastavení přesunu pro demonstraci musí být konfigurovatelné. Prohlížeč musí načíst nové výsledky **bez nového sestavení**.

## Poskytnutá data

Archiv obsahuje `Complete_dose_map.tif`, `Hackathon_data.csv` a `readme.txt` s popisem datasetu.

- Poskytnutá mřížka pokrývá 100 × 100 m s krokem 1 m: 101 × 101 měřicích bodů. Rozměry a krok mřížky odvozujte z každého vstupního datasetu, nezadávejte je napevno.
- Každý řádek CSV obsahuje `X`, `Y`, `Z`, `H10` a `ch_0` až `ch_1023`.
- `X` a `Y` jsou východní a severní souřadnice v metrech v **EPSG:3045**.
- `Z = 1.05 m` je výška detektoru nad zemí, ne nadmořská výška terénu.
- `H10` a GeoTIFF obsahují příkon prostorového dávkového ekvivalentu v **Sv/h**. Pro zobrazení v µSv/h hodnotu vynásobte 1 000 000.
- Každé spektrum odpovídá **180 sekundám** měření. Kanál `k` pokrývá `3k` až `3k + 3` keV se středem `3k + 1.5` keV.
- Data zahrnují přírodní pozadí. Jsou simulovaná; k demonstraci není potřeba žádný detektor záření ani radioaktivní zdroj.

## Plánovaná architektura

```text
Poskytnutý dataset + konfigurace
              |
       Analýza v Pythonu
              |
   Standardní geografické výstupní soubory
   + manifest datasetu + obrázky/zpráva
              |
      Import do nativní aplikace pro iPad
              |
     3D přehled / AR venku
```

### Analytická pipeline

Podle potřeby použijeme Python s NumPy, pandas, SciPy, rasterio, pyproj, Shapely a Matplotlib. Po výběru závislostí zafixujeme jejich verze. Metody může vysvětlovat notebook, ale analýza se musí dát spustit jedním zdokumentovaným příkazem bez interaktivních úprav.

Pipeline ověří vstupy, zrekonstruuje prostorovou mřížku, vygeneruje izolinie dávky, sečte spektra, spočítá čisté četnosti pro jednotlivé radionuklidy a exportuje požadované výsledky. Všechna rozhodnutí specifická pro dataset budou v konfiguraci.

### Výstupní soubory a kontrakt pro import

Kontrakt souborů je potřeba definovat dřív, než se analýza a vizualizace začnou vyvíjet nezávisle:

- Standardní výstupy GeoJSON/GeoTIFF zůstávají vědeckými výstupy.
- Verzovaný manifest popíše cesty k vrstvám, jednotky, souřadnicové systémy, geografický rozsah a původ datasetu. Obsahuje i informace o mřížce, spektrální okna a nastavení zpracování potřebná k interpretaci výsledků.
- Exportovaná složka nebo ZIP bude obsahovat manifest a odkazované soubory. Aplikace je načte za běhu, místo aby měla jeden dataset zabudovaný ve své binárce.
- Ke standardním výstupům mohou být přiloženy soubory specifické pro prohlížeč, ale musí z nich jít reprodukovatelně vygenerovat.
- Analytické výsledky ponecháme v **původních souřadnicích**. Případný přesun pro demonstraci uložíme zvlášť v konfiguraci a použijeme ho jen při zobrazení.

### Nativní prohlížeč pro iPad

Navrhovaný stack je **SwiftUI** pro ovládací prvky, **RealityKit** pro vykreslování, **ARKit** pro sledování pohybu a podporované hloubkové funkce a **Core Location** pro polohu a azimut. Běžný vývoj vyžaduje Mac s Xcode, podepisování pro zařízení a iPad pro demonstraci.

Jedna aplikace může poskytovat zmenšený geografický 3D pohled i AR pohled venku ve skutečném měřítku. Samostatný vlastní webový prohlížeč je volitelný. Pro počáteční geografickou kontrolu lze použít QGIS nebo jiný existující prohlížeč.

Základní ovládání by mělo zahrnovat výběr vrstev, průhlednost, legendy s jednotkami, podrobnosti o vybraném místě, ovládání importu a stav určení polohy a sledování. Vrstvy celkového dávkového příkonu a četností radionuklidů musí být jasně odlišené.

## Analytická rozhodnutí a úskalí

Kandidátní radionuklidy a jejich hlavní gama linie jsou dány zadáním:

| Radionuklid | Hlavní linie (keV) |
| --- | --- |
| Co-57 | 122,1; 136,5 |
| Co-60 | 1173,2; 1332,5 |
| Cs-137 | 661,7 |
| Ir-192 | 296,0; 308,5; 316,5; 468,1 |

**Ruční identifikace je povolena.** Spektra prohlédneme v InterSpecu, zdůvodníme rozhodnutí o přítomnosti/nepřítomnosti a zvolená energetická okna uložíme do konfigurace. Automatická identifikace je volitelná. Chybná pozitivní identifikace je penalizována stejně jako přehlédnutý radionuklid, proto ověřujeme podpůrné linie a prohlížíme spektra hotspotů i součet přes celou plochu.

Pro každé místo odhadneme čistou četnost ve fotopíku jako:

```text
čistá četnost [impulzy/s]
    = (počty v okně píku - odhadnuté počty kontinua) / 180 s
```

Kontinuum pod každým píkem odhadneme z vhodných postranních oken nebo jinou zdůvodněnou metodou. Je třeba zohlednit šířky oken, blízké píky a širokou odezvu detektoru NaI. Jednoduchý odečet podle postranních oken může být zkreslený překrývajícími se liniemi, proto zvolená okna ověříme a nebudeme ho považovat za úplné spektrální rozdělení.

- Čisté četnosti nepřevádíme na aktivitu v Bq ani na dávkový příkon bez dalších informací o odezvě detektoru, které takové převody vyžadují.
- Záporné odhady po odečtu pozadí interně zachováváme; jakékoli ořezání použité jen pro zobrazení vysvětlíme.
- Počty impulzů jsou zašuměné. Agregaci nebo vyhlazení zdůvodníme a surové hodnoty zachováme, protože vyhlazení může potlačit maxima hotspotů nebo odstranit oblasti izolinií.
- Orientaci mřížky zrekonstruujeme ze souřadnic a ověříme, že rastr a CSV si prostorově odpovídají.
- Standardní GeoJSON exportujeme ve WGS84 (zeměpisná délka/šířka). Používáme explicitní transformace z EPSG:3045 a kontrolujeme pořadí os; v pyproj používáme `always_xy=True` se vstupy (východní, severní).
- Používáme správně popsané škály. Požadované izolinie dávky jsou vizualizační prahy, ne úplné posouzení, zda je místo bezpečné.

## Určení polohy iPadu a LiDAR

GPS určuje geografickou polohu, kompas dodává azimut a ARKit sleduje lokální pohyb. LiDAR může pomoct s blízkými povrchy, hloubkou a podporovanými funkcemi zakrývání (occlusion). **Neposkytuje** globální polohu v geodetické přesnosti ani model terénu celé lokality.

Oprávnění k přesné poloze nezaručuje centimetrovou přesnost. Polohovací hardware konkrétního iPadu, hlášenou přesnost polohy a azimutu i možnosti AR je třeba ověřit venku. Nepředpokládáme, že je v místě demonstrace k dispozici geografické sledování od Applu.

Navrhovaný postup je inicializovat lokální souřadnicový systém z geografické polohy a azimutu a pak používat ARKit pro plynulý relativní pohyb. Nebudeme každou zašuměnou aktualizaci GPS aplikovat přímo na veškerou vykreslovanou geometrii. Je potřeba definovat, jak se zpracují následné korekce, ztráta sledování a restart relace.

Ruční kalibrace počátku/azimutu může GPS a kompas doplnit, ale nemůže nahradit požadované geografické umístění. Kvalitu určení polohy zobrazíme a případnou kalibraci uděláme explicitní. Při chůzi ověříme výšku kamery, umístění na zem, drift a viditelnost.

Zadání povoluje přesunout simulovanou lokalitu **pouze posunem a rotací**. Venku musí měřítko zůstat 1:1. Zmenšení je vhodné pro samostatnou stolní demonstraci.

Pro úroveň 4 obstaráme vhodná data terénu a ortofota se zdokumentovanými zdroji a licencemi. Samotná LiDAR síť nejbližšího okolí tento požadavek na geografickou vizualizaci nesplňuje. Upřednostňujeme lokální zpracování a lokální data; přesnou polohu zařízení držíme na zařízení a neukládáme ji do logů ani neposíláme do telemetrie. Případné externí služby se snímky nebo terénem a jejich síťové požadavky zdokumentujeme.

## Plán implementace

Všechny milníky níže jsou naplánované a zatím nesplněné.

### 1. Ověřit postup práce se zařízením a umístění v AR

- Potvrdit přístup k Macu, Xcode, podepisování pro zařízení a ke konkrétnímu hardwaru iPadu.
- Spustit na iPadu minimální nativní aplikaci s oprávněními ke kameře, poloze a azimutu.
- Umístit virtuální čtverec správné velikosti na známé místo venku a obejít ho.
- Zaznamenat pozorované zarovnání, azimut, drift a selhání sledování. Rozhodnout, zda je úroveň 5 s kalibrací a dostupnými senzory proveditelná.
- Zavést izolované vývojové/testovací prostředí, které používá zkopírované nebo syntetické vstupy a zapisuje výstupy do samostatné složky, aniž by měnilo zdrojové datasety nebo skutečná uživatelská data.

**Podmínka splnění:** demonstrace na zařízení venku a zdokumentovaný způsob, jak projekt bezpečně vyvíjet a ověřovat.

### 2. Zavést společný kontrakt souborů a jeden průchod od začátku do konce

- Specifikovat konfiguraci, standardní exporty, verzovaný manifest a importní balíček.
- Načíst poskytnutý dataset, odvodit jeho mřížku a ověřit souřadnice a jednotky v QGIS.
- Vygenerovat jednu skutečnou izolinii dávky a importovat ji do aplikace pro iPad.
- Zkontrolovat, že se stejná geometrie objeví na očekávaném geografickém místě a v očekávané velikosti.

**Podmínka splnění:** jeden reprodukovatelný výsledek projde ze surových dat až do skutečného zařízení bez napevno zadané geometrie.

### 3. Dokončit analytické výstupy

- Vytvořit geografický přehled a všechny použitelné úrovně izolinií dávky.
- Vykreslit sumární spektrum a prohlédnout kandidátní radionuklidy v InterSpecu.
- Včas získat zpětnou vazbu mentorů k identifikaci píků a odečtu kontinua.
- Vygenerovat mapy čistých četností pro jednotlivé radionuklidy, obrázky a vysvětlení přítomnosti/nepřítomnosti.
- Poskytnout jeden příkaz řízený konfigurací se zafixovanými verzemi závislostí.

**Podmínka splnění:** úrovně 0 až 3 mají zdokumentované, reprodukovatelné výstupy se zdůvodněnými vědeckými rozhodnutími.

### 4. Dokončit vizualizaci na iPadu

- Importovat libovolné platné výstupní balíčky bez nového sestavení aplikace.
- Implementovat čitelné vrstvy a legendy pro rastr dávky, izolinie a mapy radionuklidů.
- Přidat 3D přehled s terénem a ortofotem a režim AR venku ve skutečném měřítku.
- Implementovat explicitní přesun pro demonstraci, stav určení polohy, kalibraci a obnovení sledování.
- Ověřit práci venku na skutečném iPadu, včetně všech požadovaných vrstev.

**Podmínka splnění:** obě vizualizační demonstrace lze zopakovat podle zdokumentovaných pokynů.

### 5. Nacvičit hodnocení na skrytém datasetu a odevzdat

- Spustit pipeline v čistém prostředí jen podle README.
- Na upraveném nebo syntetickém druhém datasetu ověřit, že cesty, vlastnosti mřížky, úrovně a spektrální okna jsou konfigurovatelné.
- Importovat nové výsledky do aplikace bez úprav kódu a bez nového sestavení.
- Ověřit převody souřadnic, geometrii izolinií, spektrální výpočty a shodu mezi zdrojem a prohlížečem smysluplnými kontrolami a nezávislými referenčními nástroji.
- Zdokumentovat skutečné kroky instalace, spuštění, importu a kalibrace, podporovaný hardware, omezení a zdroje dat.
- Natočit stolní a venkovní demonstraci a dodat všechny požadované výstupy.
- Před odevzdáním doplnit licence a přesné prohlášení o použití AI.

**Podmínka splnění:** jiný člověk dokáže zreprodukovat analýzu a načíst její výsledky podle README, aniž by se musel ptát týmu na chybějící kroky.

Po dohodě na kontraktu souborů může práce běžet nezávisle: analýza, vizualizace na iPadu, určení polohy v AR a integrace/dokumentace. Práce s pomocí AI by měla mít explicitní vstupy, výstupy a akceptační kontroly. Vědeckou interpretaci by měla ověřit lidská kontrola a zpětná vazba mentorů; chování AR musí ověřit testování na skutečném zařízení.

## Užitečné open-source projekty

| Projekt | Zamýšlené použití |
| --- | --- |
| [InterSpec](https://github.com/sandialabs/InterSpec) | Nezávislá kontrola spekter a analýza píků; doporučeno zadáním |
| [QGIS](https://github.com/qgis/QGIS) | Kontrola geografického zarovnání, rastrů, izolinií a exportovaných souborů |
| [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) | Volitelný mapový/terénní prohlížeč v prohlížeči, pokud se bude hodit |
| [CesiumJS](https://github.com/CesiumGS/cesium) | Alternativní geografický 3D prohlížeč; zdroje terénu a snímků je nutné vybrat zvlášť |
| [LocAR.js](https://github.com/AR-js-org/locar.js) | Alternativa AR založené na poloze v prohlížeči, pokud by se nativní přístup nehodil |
| [AR.js](https://github.com/AR-js-org/AR.js) | Širší příklady AR v prohlížeči a alternativní přístupy |

Jde o referenční nástroje a možnosti, ne o nainstalované závislosti ani požadavek integrovat každý z projektů. Při převzetí kódu nebo dat zachováme příslušné licence a upozornění.

## Odevzdání a licence

Zadání vyžaduje veřejný repozitář s úplným README, konfigurací, zafixovanými závislostmi nebo reprodukovatelným prostředím, výsledky analýzy a odkazy na demonstrace. Velká videa by měla být hostovaná jinde a odkázaná z repozitáře. Termíny a pokyny k odevzdání najdete v [INFO.md](INFO.md).

- Kód projektu je zveřejněn pod licencí MIT; viz [LICENSE](LICENSE).
- Poskytnutá data k úloze 4 jsou pod licencí CC BY-SA 4.0. Toto README a projektová dokumentace a výsledky odvozené ze zadání a dat jsou zveřejněny pod licencí [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Uveďte autory úlohy 4 HackFJFI 2026 a zachovejte poděkování ze zadání.
- [AI_USE.md](AI_USE.md) je zatím šablona s prvním záznamem (AI překlad dokumentace do češtiny). Před odevzdáním ho nahradíme přesným popisem, které nástroje AI byly použity, k čemu a jak, jak zadání vyžaduje.
- Tajné údaje, podpisové materiály pro zařízení, logy s přesnou polohou zařízení a velké generované vývojové soubory do správy verzí nepatří. Požadované výstupy k odevzdání ponecháme a zachováme upozornění třetích stran.
