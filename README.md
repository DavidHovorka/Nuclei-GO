# Strážci měsíčního svitu

Plánovaná analytická pipeline pro radiační průzkum a nativní prohlížeč pro iPad pro HackFJFI 2026, úloha 4: **Ukažte mi hotspoty!**

Cílem je převést simulovaná gama-spektrometrická měření na geografické mapy záření, určit, které z kandidátních radionuklidů jsou přítomny, a zobrazit výsledky ve 3D a v rozšířené realitě (AR) venku v terénu.

## Aktuální stav

Repozitář obsahuje zadání, poskytnuté datasety, projektovou dokumentaci, generátor syntetických testovacích datasetů, výpočetní jádro [`app/HotspotCore`](app/HotspotCore/README.md) a nativní aplikaci pro iPad [`app/HotspotAR`](app/HotspotAR/README.md). Analytická pipeline v Pythonu **zatím není implementována** a chování na fyzickém iPadu v terénu ještě nebylo ověřeno na zařízení.

- [Úplné zadání úlohy 4](assignments/4/ASSIGNMENT.md): závazné požadavky a bodování.
- [Archiv s datasetem](assignments/4/Dataset.zip): poskytnutá simulovaná měření.
- [Průzkum datasetu](docs/dataset.md): struktura dat, ověřené vlastnosti a nalezené anomálie.
- [Syntetické datasety](docs/synthetic-dataset.md): generátor vlastních testovacích dat se známou pravdou.
- [Informace o akci](INFO.md): harmonogram a pokyny k odevzdání.
- [Shrnutí úloh](TASKS.md): česká shrnutí s jasně označenými vysvětlujícími doplňky.
- [Rešerše orientace iPadu v terénu](docs/research/README.md): **hotová**. Jak přesně umístit mapu v AR bez vstupu do nebezpečné plochy, viz [Orientace iPadu v terénu](#orientace-ipadu-v-terénu).
- [Fúze GPS, ARKitu a kompasu](docs/research/fuze-polohy-gps-arkit.md): vztah výzkumného modelu ke skutečné aplikaci, reprodukovatelné syntetické experimenty a postup ověření v terénu.
- [Nativní iPad AR prohlížeč (`app/HotspotAR`)](app/HotspotAR/README.md) a [výpočetní jádro (`app/HotspotCore`)](app/HotspotCore/README.md): implementované. V noci 4.–5. 12. 2026 byl připojen fyzický iPad Pro 11″ (3. generace) s nainstalovanou aplikací a byly zálohovány tři jeho senzorové záznamy. Samotná instalace ani záznamy bez nezávislých kontrolních bodů nepotvrzují přesnost AR. Aktuální ověření a další postup eviduje [noční pracovní záznam](docs/night-work-2026-12-05.md); soukromé souřadnice a data zařízení zůstávají mimo Git.

Celá textová dokumentace repozitáře (README, `INFO.md`, `AI_USE.md`, `TASKS.md` a `assignments/*/ASSIGNMENT.md`) je v češtině. Původní anglické znění je v historii gitu. Binární podklady od organizátorů (`.pptx`, `.pdf`, `.docx`, `.zip`) a datové soubory zůstaly beze změny.

Postup spuštění a testování nativní iPad aplikace je v [`app/HotspotAR/README.md`](app/HotspotAR/README.md); příkazy pro analytickou pipeline doplníme po její implementaci.

## Syntetické testovací datasety

Pro noční test iPadu byly z opraveného generátoru (`c9b68c5`, oprava propadu dávky těsně u Co-60) znovu vytvořeny všechny připravené scénáře: celkem **10 scénářů**, nikoli fyzické měření radiace. Jejich AR exporty jsou v zařízení v `Documents/scenarios-night-20261205-0010/`; aktivní je `moved`, přemístěný k poslední GPS poloze pouze pro demonstraci. Python generátor běží na Macu, nikoli uvnitř iPad aplikace. Podrobnosti, použitý exportní worktree a přesné ověření jsou v [nočním záznamu](docs/night-work-2026-12-05.md).

Rezervní pás nyní používá směrem nahoru zaokrouhlený poloměr po 0,25 m a konzervativní čtvercové spoje rohů; může být širší než kruhový buffer, nikdy ale záměrně užší. Pro vrstvu vzniká jediná mesh výstražného pásu místo samostatné entity pro každou hranu. Výplně, pásy a obrysy mají oddělené výškové úrovně. Import odmítá samoprotínající se polygony, neplatné díry a překrývající se komponenty jedné `MultiPolygon`; limit 4000 vrcholů platí pro celou kolekci. Podporovanou podmnožinu topologie popisuje [dokumentace jádra](app/HotspotCore/README.md).

Generátor `synthgen` vyrábí datasety ve stejném formátu jako poskytnutý archiv, se zdroji Cs-137 a Co-60 na libovolném místě, s libovolnou velikostí plochy a se známou pravdou v adresáři `truth/`. Je určený k testování pipeline před hodnocením na skrytém datasetu. Potřeba je Python 3.12 nebo novější.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m synthgen make synthetic/scenarios/*.json --out synthetic/output
```

Formát scén, připravené scénáře, ověření věrnosti a omezení popisuje [dokumentace syntetických datasetů](docs/synthetic-dataset.md).

### Testy

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m pytest
```

Testy generují data jen do dočasných adresářů a poskytnutý dataset nemění. Stejné kontroly spouští GitHub Actions při každém push a pull requestu.

## Struktura repozitáře

| Cesta | Obsah |
| --- | --- |
| `README.md` | Tato dokumentace projektu |
| `app/HotspotCore/` | Samostatný Swift balíček pro projekci EPSG:3045, EKF zarovnání, rigidní fit a parsování GeoJSON / `site.json` |
| `app/HotspotAR/` | Nativní SwiftUI / ARKit / RealityKit aplikace pro iPad (`HotspotAR.xcodeproj`) a podpůrný balíček `Support` |
| `TASKS.md`, `INFO.md` | Shrnutí úloh a informace o akci |
| `assignments/` | Zadání úloh od organizátorů, u úlohy 4 i dataset (`assignments/4/Dataset.zip`) |
| `docs/research/` | Rešerše orientace iPadu v terénu: [shrnutí](docs/research/README.md), hlavní report `orientace-ipadu-bez-vstupu.md`, starší report `geolokovane-ar-presnost.md` a dílčí poznámky v `notes/` |
| `AI_USE.md` | Prohlášení o použití AI |
| `AGENTS.md`, `CLAUDE.md` | Pokyny pro AI agenty (oba soubory musí být shodné) |
| `LICENSE` | Licence MIT |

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

Tým má **iPad Pro Wi‑Fi + Cellular**, tedy s vestavěnou GPS a LiDARem, bez externího RTK přijímače. GPS určuje hrubou geografickou polohu, kompas hrubý azimut a ARKit sleduje lokální pohyb. LiDAR měří vzdálenost k povrchům asi do 5 m: používáme ho k přesnému „ťuknutí“ na kontrolní body na okraji plochy a k položení mapy na zem. **Neposkytuje** globální polohu ani model terénu celé lokality.

Kompas (chyba 10–20°) ani GPS (chyba 3–5 m) na přesné umístění mapy nestačí. Rozhoduje natočení: aby roh mapy 141 m od středu seděl na 0,5 m, musí být azimut přesný asi na **0,2°**. Cílem je proto přesnost **~0,5 m** po kalibraci z okraje plochy, nikoli slib „0,5 m všude“. Aplikace vždy zobrazí aktuální nejistotu a podle ní zvětší nebezpečná místa (bezpečnostní rezerva). Postup je popsaný v sekci [Orientace iPadu v terénu](#orientace-ipadu-v-terénu).

ARKit běží s `worldAlignment = .gravity`; GPS, kompas a kalibrační body zpracovává EKF a vykreslení se vyhlazuje. Kompas zůstává vstupem filtru i po kalibraci, takže dlouhá magnetická anomálie může odhad ovlivnit. Při ztrátě sledování se překryv skryje; po resetu nebo návratu ověřit zarovnání na nezávislém bodu. Rozdíly mezi resetem AR a úplným restartem filtru, propagaci nejistoty i testovací postup popisuje [fúze polohy](docs/research/fuze-polohy-gps-arkit.md). Na geografické sledování od Applu (`ARGeoTrackingConfiguration`) ani na Google VPS se nespoléháme; jejich dostupnost na místě je neověřená.

Kalibrace na bodech se známými souřadnicemi z ČÚZK geografické umístění podle zadání nenahrazuje, ale zpřesňuje: mapa zůstává svázaná s geografickými souřadnicemi, GPS a kompas dávají výchozí odhad. Ruční posuvník azimutu a posunu slouží jen k doladění po automatické kalibraci. Kvalitu určení polohy zobrazíme a kalibraci uděláme explicitní. Při chůzi ověříme výšku kamery, umístění na zem, drift a viditelnost.

Zadání povoluje přesunout simulovanou lokalitu **pouze posunem a rotací**. Venku musí měřítko zůstat 1:1. Zmenšení je vhodné pro samostatnou stolní demonstraci.

Pro úroveň 4 obstaráme vhodná data terénu a ortofota se zdokumentovanými zdroji a licencemi. Samotná LiDAR síť nejbližšího okolí tento požadavek na geografickou vizualizaci nesplňuje. Upřednostňujeme lokální zpracování a lokální data; přesnou polohu zařízení držíme na zařízení a neukládáme ji do logů ani neposíláme do telemetrie. Případné externí služby se snímky nebo terénem a jejich síťové požadavky zdokumentujeme.

## Orientace iPadu v terénu

Do plochy nesmíme vstoupit, dokud aplikace neukáže bezpečná místa. Kalibraci proto děláme **zvenku, z okraje plochy**. Zvolený postup (podrobně v [rešerši](docs/research/README.md)):

1. **Příprava doma:** z katastru a ortofota ČÚZK vybrat 3–5 kontrolních bodů mimo plochu (rohy plotů, obrubníky, poklopy) a 1–3 vzdálené cíle (věž, komín). Převést je v Pythonu do EPSG:3045 přes EPSG:4258 s gridem ČÚZK, ne přímo z EPSG:5514.
2. **Hrubé umístění** podle GPS a kompasu slouží jen k nalezení bodů. Nejistota je desítky metrů, žádná trasa dovnitř.
3. **Kalibrace z okraje:** body na okraji zaměřit křížkem a LiDARem (medián z 5 ťuknutí), aplikace spočítá natočení a posun mapy (2D Helmert).
4. **Vzdálená věž:** zaměření vzdáleného cíle dá nezávislý přesný azimut (kombinace s body ≈ 0,1–0,2°, odhad).
5. **Kontrola na nezávislém bodě**, který nebyl ve výpočtu: chyba ≤ 0,3 m, jinak se nevstupuje.
6. **Bezpečnostní rezerva:** nebezpečná místa se zvětší o r = k · √(σ₀² + (d · σθ)² + (c · s)²), k = 2.
7. **Vstup** jen tam, kde je rezerva malá (< ~1 m). Po ~50 m chůze rekontrola na věž. Dozimetr zůstává hlavní ochranou.
8. **V aplikaci:** všechna geo čísla v `Double`, do RealityKitu jen malé lokální offsety jako `Float`. Kompas po kalibraci vypnutý (`.gravity`).

**Odkud vzít body** (podrobně v [rešerši, kapitola 9](docs/research/README.md#9-odkud-vzít-body)):

- Přesné body (katastr s kódem kvality 3, bodové pole ČÚZK, technická mapa) jsou hlavně ve městech. Katastr je přesný jen asi v polovině katastrálních území, na venkově je často překreslená mapa s chybou ~1 m. Ortofoto ČÚZK je všude (chyba ~0,2–0,3 m) a vzdálené cíle (kostely, stožáry VVN) skoro všude. Stromy jako body nepoužíváme (chyba až 5 m).
- Aplikace použije **záložní kaskádu**: přesné body na okraji → body z ortofota se vzdáleným cílem → jeden bod + vzdálený cíl + vlastní kolíky → Slunce → obejití plochy s GPS. Podle hrubého odhadu (ne měření) splní 0,5 m asi v 95 % lokalit, ve zbytku (hlavně les) ukáže velkou rezervu.
- Body vybere předem skript v Pythonu ze služeb ČÚZK a OSM a předá je aplikaci jako GeoJSON.

Čísla v rešerši jsou zčásti ověřená ze zdrojů a přepočtem, zčásti odhady. Drift ARKitu a přesnost zaměření musíme ověřit testem v terénu.

## Plán implementace

Všechny milníky níže jsou naplánované a zatím nesplněné.

### 1. Ověřit postup práce se zařízením a umístění v AR

- Potvrdit přístup k Macu, Xcode a podepisování pro zařízení (hardware je známý: iPad Pro Cellular s GPS a LiDARem).
- Spustit na iPadu minimální nativní aplikaci s oprávněními ke kameře, poloze a azimutu.
- Implementovat kalibraci z okraje plochy (body z ČÚZK + LiDAR, vzdálená věž, kontrolní bod) podle [rešerše](docs/research/README.md).
- Venku ověřit osy a znaménka, drift při chůzi a reziduum na kontrolním bodu (testy T1–T8 v [hlavním reportu](docs/research/orientace-ipadu-bez-vstupu.md)).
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

## Omezení a známé problémy

- **Přesnost AR nemůže být lepší než georeferencování samotné mapy záření.** Pokud byly souřadnice dat změřené GPS bez RTK, nese mapa sama chybu řádově metrů a žádná kalibrace iPadu ji neopraví.
- Kompas iPadu (10–20°) a GPS (3–5 m) samy na přesné umístění nestačí. Přesnost ~0,5 m závisí na kalibraci z okraje a na dostupnosti kontrolních bodů a výhledu na vzdálený cíl.
- Drift ARKitu venku na našem iPadu zatím nikdo nezměřil (literatura 0,5–2 % ušlé vzdálenosti). Do rezervy ho proto započítáváme a po delší chůzi je nutná rekontrola.
- AR je navigační pomůcka, ne bezpečnostní systém. Hlavní ochranou při vstupu do plochy zůstává dozimetr.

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
