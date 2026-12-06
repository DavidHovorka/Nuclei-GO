# Terénní test před NTK se syntetickými daty

Návod a podklady k [issue #17](https://github.com/HackFJFI-2026/strazci-mesicniho-svitu/issues/17): test aplikace Nuclei GO před Národní technickou knihovnou (NTK, Technická 2710/6, Praha 6 – Dejvice) na generovaných datech.

> **Radiace v tomto testu je vymyšlená.** Dávkový příkon, izolinie a mapy nuklidů vytvořil generátor `synthgen`, nikdo je u NTK nenaměřil. Na místě nejsou žádné radioaktivní zdroje a hodnoty nic neříkají o skutečném záření u NTK. Skutečné jsou jen kontrolní body pro kalibraci: body bodového pole ČÚZK na svých skutečných souřadnicích.

## Jak aplikace funguje (stručně)

- **Kalibrace** spočítá z bodů se známými souřadnicemi, kde iPad v mapě je a kam se dívá. Bez ní kreslí aplikace jen hrubý odhad z GPS a kompasu.
- **Zaměřit** (poloha): křížek na značku na zemi do 5 m, klepnout. Přesné; dva takové body stačí. Karta: **Zaměřeno (poloha)**.
- **Zamiř směr**: křížek na vzdálenou značku, klepnout. Uloží jen směr k bodu, hodí se pro body, ke kterým nedojdete. Karta: **Směr uložen**.
- Text „Bod je daleko. Přibliž se, nebo zamiř směr.“ je jen doporučení, obě tlačítka fungují dál. Neúspěšné **Zaměřit** nic neuloží, zkuste znovu blíž.
- Oprava: **Vrátit směr** stáhne jeden směr bez resetu kalibrace. **Zaměřit** na bodu se směrem směr nahradí polohou. Šipka zpět vrátí zaměření polohy, **Reset** smaže vše.
- **Kontrolní bod** (zde `CHECK-PPBP-729272-1054`) do kalibrace nikdy nevstoupí. Po kalibraci dvěma body namiřte na jeho značku a klepněte na **Ověřit**. Aplikace uloží odchylku, například **Kontrolní bod: 0,42 m**, a zarovnání nezmění. Postup je v částech 6 a 9.

Podrobnosti jsou v [README aplikace](../app/HotspotAR/README.md#jak-aplikace-funguje).

## 1. Dvě kandidátní plochy

Obě plochy mají střed v místě, kam by se položila testovací mřížka 36 × 36 m. Obě leží 20–25 m od jednoho vchodu NTK. Hledá se v kruhu o **stejném poloměru 120 m**. Zvlášť počítáme body do **50 m**: tolik je poloměr, ve kterém aplikace sama hledá body kolem iPadu.

| Plocha | Popis | Střed (WGS 84) | Střed (EPSG:3045) |
| --- | --- | --- | --- |
| **Strana k parku** (`park`) | dlážděná pěší zóna Technická u vchodu **NTK 1** (OSM uzel 2904943991), jihozápadní fasáda; na jihozápad navazují trávníky směrem k parku Jaroslava Meda | 50.1035296 N, 14.3901000 E | 456 384,335; 5 550 319,806 |
| **Strana k univerzitám** (`universities`) | ulice Studentská u vchodu **NTK 4** (OSM uzel 9565724286), jihovýchodní fasáda naproti budově Fakulty strojní ČVUT | 50.1035000 N, 14.3911500 E | 456 459,393; 5 550 315,898 |

Předpoklad: „strana k parku“ a „strana k univerzitám“ z issue chápeme takto. Parky podle OSM leží jihozápadně (park Jaroslava Meda) a univerzitní budovy ČVUT jihovýchodně od NTK. Pokud autor issue myslel jiné strany, stačí změnit `CANDIDATES` ve skriptu a dotaz zopakovat. Středy jsou od sebe 75 m, takže se kruhy 120 m z velké části překrývají.

## 2. Jak se body hledaly

Skript [`scripts/compare_ntk_sites.py`](../scripts/compare_ntk_sites.py) používá stejné dotazy jako zbytek repozitáře:

- **Geodetické body ČÚZK** (BodovaPole PPBP, ZPBP, ZhB) a **katastrální body** (VFK katastrálního území, přijímané kódy kvality 3 a 4) stahuje funkcemi kroku `controlpoints` z [`hotspots/controlpoints.py`](../hotspots/controlpoints.py). Souřadnice převádí z S-JTSK opravnou tabulkou ČÚZK (přesnost 0,035 m). Bod PPBP s kódem přesnosti 3 má tedy σ = √(0,14² + 0,035²) = 0,144 m.
- **Orientační body OSM** hledá stejným filtrem, jaký používá hledání bodů v okolí přímo na iPadu (`NearbyRegistries.overpassQuery` v [`NearbyControlPoints.swift`](../app/HotspotCore/Sources/HotspotCore/NearbyControlPoints.swift)). Jde o drobné prvky u země: patky lamp, hydranty, poklopy, sloupy, hraniční kameny a body `survey_point`. Shodu filtru hlídá test. Pro bod OSM aplikace počítá σ 3 m.
- Selhání služby se zapíše jako `null` s chybou, nikdy jako prázdný seznam. Servery Overpass se zkoušejí ve třech kolech po 20 s.

Spuštění (potřebuje síť, výstup jde do ignorovaného `synthetic/output/`):

```bash
.venv/bin/python -m scripts.compare_ntk_sites --out synthetic/output/ntk-inventory.json
```

## 3. Výsledek dotazu 5. 12. 2026

Dotaz proběhl **5. 12. 2026 ve 13:44 UTC**. Snímek OSM byl z 13:42:50 UTC (park) a 13:43:51 UTC (univerzity).

| Plocha | Body ČÚZK do 120 m | z toho do 50 m | Nejbližší bod ČÚZK | Pokryté strany | Nejdelší základna | Katastr (KK 3–4) | OSM do 120 m | OSM do 50 m |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| **park** | 3 PPBP | **2** | 45,7 m | JV + SZ (proti sobě) | 104,8 m | 0 | 30 (29 lamp, 1 hydrant) | **11** (10 lamp, 1 hydrant) |
| univerzity | 4 PPBP | **0** | 62,8 m | SV + JZ | 168,1 m | 0 | 35 (33 lamp, 2 hydranty) | 5 (5 lamp) |

Body ČÚZK (všechny PPBP s kódem přesnosti 3, σ 0,144 m):

| Bod | E, N (EPSG:3045) | WGS 84 | Od středu park | Od středu univerzity |
| --- | --- | --- | ---: | ---: |
| PPBP-729272-1055 | 456 399,048; 5 550 276,523 | 50.1031415, 14.3903107 | 45,7 m | 72,1 m |
| PPBP-729272-539 | 456 337,099; 5 550 326,896 | 50.1035899, 14.3894387 | 47,8 m | – |
| PPBP-729272-1054 | 456 417,992; 5 550 260,300 | 50.1029970, 14.3905774 | 68,4 m | 69,3 m |
| PPBP-729272-702 | 456 503,498; 5 550 360,599 | – | – | 62,8 m |
| PPBP-729272-701 | 456 529,289; 5 550 382,877 | – | – | 96,8 m |

Body 1054 a 1055 jsou v obou kruzích. Trigonometrické ani zhušťovací body (ZPBP, ZhB) v okolí nejsou.

**Katastr:** v katastrálním území Dejvice (729272) skript nenašel žádný bod s přijatým kódem kvality. V obálce plochy u parku má všech 642 bodů kód kvality prázdný. U univerzit je prázdný u 777 bodů a 4 body mají kód 6. Podle [rešerše](research/notes/orientace-bez-vstupu/body-dostupne-vsude.md#21-katastrální-mapa-kn-lomové-body-hranic-rohy-budov-a-plotů) prázdný kód nelze automaticky brát jako kód 3. Rohy budov z katastru proto do balíčku nedáváme.

**Chyby služeb při dotazu:**

- `overpass-api.de` vrátil HTTP 502 (server přetížený).
- `overpass.private.coffee` vrátil místo JSON stránku HTML (`JSONDecodeError`).
- `maps.mail.ru` odpověděl pro park hned v prvním kole. Pro univerzity vrátil v prvním kole HTTP 504 a odpověděl až ve druhém.
- V prvním běhu o minutu dříve (13:44:00 UTC, ještě bez opakování) selhaly všechny tři servery Overpass pro obě plochy.
- Služby ČÚZK (BodovaPole, RÚIAN, VFK) a stažení opravné tabulky PROJ prošly bez chyby.

## 4. Volba: strana k parku (NTK 1)

Skript řadí plochy podle těchto kritérií:

1. počet geodetických a katastrálních bodů do 50 m,
2. jejich celkový počet do 120 m,
3. počet pokrytých stran plochy,
4. nejdelší základna,
5. počet bodů OSM.

Body ČÚZK (σ 0,14 m) mají vždy přednost před OSM (σ 3 m). **Vyhrála strana k parku:**

- **Dva přesné body leží 46 a 48 m od středu**, na protilehlých stranách mřížky (1055 na jihu, 539 na západě). Oba ukáže i hledání v okolí na iPadu. Jejich vzájemná vzdálenost 79,8 m dává při σ 0,144 m chybu natočení asi √2 · 0,144 / 79,8 rad ≈ **0,15°**.
- Třetí bod 1054 je 25 m od bodu 1055. Může tedy sloužit jako **nezávislý kontrolní bod**, který se do kalibrace nezapočítá.
- Strana k univerzitám má sice o jeden bod ČÚZK víc, ale žádný do 50 m. Nejbližší je 63 m daleko a dva ze čtyř bodů (1054, 1055) jsou stejné jako u parku. Pro kalibraci by se chodilo dál a přes silnici Studentská.
- Lamp z OSM je u parku do 50 m 11, u univerzit 5. U parku mají čísla `ref` 618124–618133 a lemují samotný předprostor. Pro přesnost 0,5 m to s σ 3 m nestačí, hodí se jen jako hrubá kontrola.

**Terénní ověření:** tým následně použil značky 1055 a 539 pro kalibraci a 1054 pro nezávislou kontrolu s chybou 0,40 m, viz následující souhrn. Před každým dalším testem značky znovu dohledejte podle místopisu. Záznam v databázi sám nezaručuje aktuální přístupnost ani správný výběr fyzické značky.

### Naměřený výsledek na fyzickém iPadu

Při terénním ověření 5. 12. 2026 tým naměřil na **CHECK-1054** (`CHECK-PPBP-729272-1054`) vodorovnou chybu **0,40 m**. Kalibrace použila značky ČÚZK **1055 a 539**, základnu **79,8 m**, a záchyt LiDARem. Bod 1054 do fitu nevstoupil. Jeho fyzická značka je **šroub ve zdi asi 0,5 m nad zemí**, nikoli bod na dlažbě. Chyba se počítá ve vodorovné rovině, výška se do ní nezahrnuje.

To je výsledek konkrétní kontroly, nikoli garance přesnosti během celé procházky. Po delší chůzi se projevil drift VIO, za soumraku byl kompas nepoužitelný a tma zhoršovala sledování. Lampy OSM se σ 3 m lze brát jen jako hrubé vodítko. Pro vyčíslení driftu opakujte ověření po chůzi bez nové kalibrace a uveďte obě chyby i délku chůze. Surové senzorové záznamy ani údaje o zařízení do veřejného repozitáře nepatří.

### Snímky z terénního testu

Následující dva snímky pocházejí z testu u NTK dne 5. 12. 2026. Radiační vrstvy jsou syntetické, kontrolní body jsou skutečné. [Přehled vybraných snímků](img/field/README.md) doplňuje denní AR ukázku v [hlavním README](../README.md#import-analytických-výsledků-do-ipadu). Záběr legendy nuklidů ani karty s číselným výsledkem ověření není k dispozici.

![Kontrolní značka CHECK-1054 ve zdi při večerním zaměření na iPadu](img/field/check-point-capture-latest.jpg)

*Šroub kontrolního bodu CHECK-1054 ve zdi nasvícený baterkou při zaměření, vlevo oranžová AR značka bodu podle kalibrace. Fotografie ukazuje fyzickou značku; číselná chyba 0,40 m na ní zobrazená není.*

![Mapa s ortofotem, izoliniemi, body ČÚZK a veřejnými body OSM](img/field/map-points-isolines.jpg)

*Mapa v aplikaci: ortofoto ČÚZK (© ČÚZK, CC BY 4.0), izolinie dávky, body ČÚZK a veřejné body OSM do 50 m. Lampy OSM se σ 3 m slouží jen k hrubé orientaci.*

### Denní ukázka zaměřování

![Detail iPadu se zelenou AR značkou nad poklopem a panelem zaměřování bodů](img/field/ipad-ground-point-daylight.jpg)

*Zelená AR značka nad poklopem a panel bodů s ovládáním Zaměřit / Zamiř směr. Fotografie ilustruje ovládání staršího sestavení aplikace; nedokládá přijetí kalibrace ani naměřenou chybu 0,40 m. Datum a místo této denní ukázky nejsou potvrzené.*

## 5. Balíček dat pro iPad

Skript [`scripts/make_ntk_package.py`](../scripts/make_ntk_package.py) běží offline a ze sítě nic nestahuje. Výstup je pro stejné vstupy bajtově stejný (ověřeno dvojím během, 42 souborů).

```bash
.venv/bin/python -m scripts.make_ntk_package --out synthetic/output/ntk-forecourt
```

Střed mřížky je ve výchozím stavu **testovací bod týmu** E 456 379,61; N 5 550 317,57 (EPSG:3045). Jiný střed zadá parametr `--center E,N`, například `--center 456379.61,5550317.57`. Střed smí ležet nejvýš 100 m od středu scénáře, protože scénář je nakreslený pro dlažbu před NTK.

Výstup musí být neexistující nebo prázdný podadresář ignorovaného `synthetic/output/`. Generovaná data se necommitují. Postup:

1. **Scénář** [`synthetic/scenarios/ntk_forecourt.json`](../synthetic/scenarios/ntk_forecourt.json) vygeneruje `synthgen` v měřítku 1:1 na skutečném místě. Mřížka 36 × 36 m má krok 1 m (37 × 37 bodů) a EPSG:3045. Ve scénáři má jihozápadní roh v bodě E 456 366,335, N 5 550 301,806, takže její střed je střed plochy u parku. Skript celou scénu jen posune (bez otočení a bez změny měřítka) tak, aby střed mřížky ležel přesně na `--center`. Pro výchozí testovací bod je to posun o 4,73 m na západ a 2,24 m na jih (celkem 5,2 m), jihozápadní roh je pak v bodě E 456 361,61, N 5 550 299,57. Zdroje se posunou s mřížkou a jejich poloha v mřížce zůstane stejná. Rastry i izolinie sedí na místo. Scéna obsahuje 4 syntetické zdroje, které leží na dlažbě:

   | Nuklid | Síla | Poloha v mřížce (x, y) |
   | --- | ---: | --- |
   | Cs-137 | 0,25 | 9 m, 24 m |
   | Co-60 | 0,25 | 27 m, 21 m |
   | Ir-192 | 0,5 | 20 m, 8 m |
   | Co-57 | 1,0 | 6 m, 9 m |

2. **`site.json`** se zapíše do složky pro iPad **ještě před analýzou**, aby ho export propojil v `manifest.json` (`"site": "site.json"`). Obsahuje:
   - počátek ve středu mřížky,
   - `relocation: null` a `synthetic: true`,
   - kontrolní body ze zmraženého souboru [`synthetic/ntk_control_points.json`](../synthetic/ntk_control_points.json) **na jejich skutečných souřadnicích**, nikdy přesunuté s mřížkou:
     - **kalibrační body** `PPBP-729272-1055` a `PPBP-729272-539`,
     - **nezávislý kontrolní bod** `CHECK-PPBP-729272-1054` s historickou poznámkou „do not sample“. Předpona `CHECK-` nyní v aplikaci vynucuje nezávislost: tlačítko **Ověřit** pouze změří chybu, bod se nikdy nepoužije ke kalibraci ani pro směr.
   - **značku `TEST`** ve zvláštním seznamu `markers` přesně ve středu mřížky (testovací bod). Není to kontrolní bod: aplikace ji jen ukazuje. V AR je to 3 m vysoký purpurový sloupek s velkým nápisem **TEST**, na mapě purpurový špendlík s vlaječkou. Nejde vybrat, nenabízí se k zaměření, nevstupuje do kalibrace ani do směrového zaměření. Kontrolní body se s mřížkou nikdy neposouvají.
   
   Vedle něj zapíše **`control_points.geojson`** se stejnými body, poznámkou, odkazem na místopis (`description_url`) a výřezem ortofota z commitnuté složky [`synthetic/ntk_crops/control_points/`](../synthetic/ntk_crops/control_points/), aby karty bodů v aplikaci ukázaly, kde značku hledat. Manifest na ně odkazuje klíčem `control_points` (`images`). Výřezy se do balíčku jen kopírují, stavba zůstává offline; obnoví je `python -m scripts.refresh_control_point_crops --ntk` (potřebuje síť).

   Skript odmítne soubor bodů, pokud:
   - má méně než dva kalibrační body,
   - se opakuje identifikátor nebo je kontrolní bod zároveň kalibrační,
   - jsou dva body blíž než 20 m,
   - je bod dál než 150 m od středu,
   - má bod neplatné σ.
3. **Analýza** (`overview`, `isolines`, `spectra`, `maps`, `export`) proběhne s výchozím `config.yaml`, jen bez podkladové mapy, bez 3D a bez síťového kroku `controlpoints`. Pipeline najde automaticky všechny čtyři nuklidy. Maximum dávkového příkonu je 15,7 µSv/h, izolinie 1, 2, 5 a 10 µSv/h jsou dosažené.
4. **Označení „syntetické“:**
   - každý polygon GeoJSON má `synthetic: true`, aplikace proto ukáže oranžový pruh,
   - `manifest.json` má `synthetic` a `synthetic_notice`,
   - názvy všech vrstev začínají `SYNTHETIC - `,
   - ve složce je `README-SYNTHETIC-DATA.txt`.
5. Známá pravda leží v `synthetic_truth/`. Soubor `truth.json` už obsahuje posunuté polohy zdrojů. Scénář je tam ve stavu, v jakém je v repozitáři, tedy bez posunu. `package-build.json` obsahuje otisky SHA-256 všech souborů, scénáře, bodů a modelu. Dále v něm je skutečný střed mřížky `grid_centre` a posun scénáře `scenario_shift_m` (`dE`, `dN` v metrech). Střed je uvedený také v `README-SYNTHETIC-DATA.txt`.

Výstup:

```
synthetic/output/ntk-forecourt/
├── dataset/                       vygenerovaný průzkum (CSV, GeoTIFF, truth/)
├── ipad/NTK-SYNTHETIC-DATA/       složka pro import do aplikace
├── ipad/NTK-SYNTHETIC-DATA.zip    totéž jako ZIP pro přenos přes Soubory / AirDrop
└── package-build.json             otisky a původ dat
```

Kontrola skutečným Swift parserem aplikace (načte manifest, 22 vrstev a `site.json`):

```bash
HOTSPOT_SYNTHETIC_RESULTS="$PWD/synthetic/output/ntk-forecourt/ipad/NTK-SYNTHETIC-DATA" swift test --package-path app/HotspotCore
```

## 6. Načtení do iPadu

1. Na Macu vytvořte balíček (kap. 5). `NTK-SYNTHETIC-DATA.zip` pošlete do iPadu (AirDrop nebo iCloud Drive) a v aplikaci **Soubory** ho rozbalte. Vznikne složka `NTK-SYNTHETIC-DATA` i s podsložkou `maps/`. Nechte ji pohromadě a po importu ji nepřesouvejte: aplikace si ji pamatuje přes záložku (bookmark).
2. Od verze 0.1.8 není nutné předem mazat vrstvy: složka obsahuje vlastní `site.json`, a ten při importu vždy nahradí dosavadní lokalitu (zapamatovanou z minula, Letnou, testovací trojúhelník i demo) a staré vrstvy zahodí. Aplikace to potvrdí stavem „Loaded the folder's site.json with 3 ground point(s)…“. Ve starších verzích (do 0.1.7) bylo nutné nejdřív klepnout na **Clear all layers**, jinak se body NTK nenačetly.
3. **Import → Analysis results folder / manifest** a vyberte celou složku `NTK-SYNTHETIC-DATA`, ne jen `manifest.json`. Samostatný **Site / calibration JSON** nenačítejte, balíček ho obsahuje.
4. Zkontrolujte:
   - **oranžový pruh „SYNTHETIC DEMO — not measured data“**,
   - názvy vrstev začínající `SYNTHETIC - `,
   - v **Calibration** tři body: **Survey mark A** (`PPBP-729272-1055`), **Survey mark B** (`PPBP-729272-539`) a **Check point 1** (`CHECK-PPBP-729272-1054`). Kódy jsou v řádku **Details** na kartě. Značka **TEST** v seznamu není a být nemá,
   - na mapě purpurový špendlík **TEST** uprostřed obrysu dat. Po kalibraci stojí v AR na stejném místě purpurový sloupek **TEST**. Pokud sloupek stojí jinde než značka na zemi, je kalibrace posunutá.

   Pokud něco chybí, import zopakujte. Bez pruhu data nepoužívejte.
5. Na místě:
   1. Nechte zahřát GPS.
   2. Dojděte k bodům 1055 a 539 (Survey mark A a B) a podle místopisu najděte značky. Karta ukazuje, kolik metrů zbývá; zaměřujte do ~5 m od značky (nejvýš 15 m) tlačítkem **Zaměřit**. Špatný vzorek vraťte šipkou na kartě, vše od začátku přes **Reset kalibrace**.
   3. Pak dojděte k bodu 1054 (Check point 1). Namiřte křížek na skutečnou značku zblízka a klepněte na **Ověřit**. Karta ukáže například **Kontrolní bod: 0,42 m**, délku chůze od posledního přijatého kalibračního vzorku a dostupnou základnu. Ověření nepřidává vzorek do kalibrace a nemění zarovnání. Bez přijaté kalibrace dvěma body je tlačítko blokované s řádkem **Nejdřív zkalibruj dvěma body.**
   4. Když hledání v okolí nabídne `PPBP-729272-1054`, nepřidávejte ho přes **Use for calibration** ze stejného důvodu.
   5. Nepoužívejte **Place site here**. Přesunul by lokalitu i s body ČÚZK pryč z jejich skutečných souřadnic.
6. **Po restartu** aplikace obnoví pouze lokalitu NTK s referenčními body. Složku s vrstvami importujte znovu a body znovu zaměřte. **New run** vymaže aktuální vzorky, kalibraci a vrstvy; předchozí soubory a senzorové záznamy zůstanou zachované.
7. **Návrat k jinému datasetu:** import jeho složky (např. `results/`); má-li vlastní `site.json`, nahradí lokalitu NTK sám, jinak nejdřív **Clear all layers**. Soubory NTK zůstanou v Soubory, lze je kdykoli načíst znovu stejným postupem.

## 7. Ověření a co chybí

**Ověřeno 5. 12. 2026 (bez iPadu):**

- offline testy [`tests/test_ntk_package.py`](../tests/test_ntk_package.py) se všemi síťovými voláními nahrazenými náhradou:
  - shoda filtru OSM s aplikací,
  - parsování,
  - hlášení výpadků jako `null`,
  - pořadí kritérií volby,
  - kontroly souboru bodů,
  - stavba balíčku na malé mřížce včetně označení, odkazu na `site.json`, souřadnic bodů a ZIPu,
  - odmítnutí výstupu mimo `synthetic/output/`;
- plný balíček načtený Swift parserem `AnalysisManifest`: 22 vrstev, `site.json` se 3 body a `synthetic: true`;
- bajtová opakovatelnost.

**Později ověřeno na fyzickém iPadu:** kalibrace 1055 + 539 a nezávislá kontrola 1054 s chybou 0,40 m, viz souhrn v kapitole 4.

**Dosud bez úplného ověření:** všechny kombinace vrstev, spolehlivost obnovení po restartu, dlouhodobý výkon a kvantifikace driftu během delší procházky. Novější směrové postupy popsané níže mají vlastní seznam zbývajících zkoušek.


## 8. Směrové zaměření z jednoho stanoviště (0.1.14)

Po zahřátí GPS a kompasu a při normálním sledování můžete zůstat na místě. Namiřte křížek na skutečnou patku známé lampy a na její kartě klepněte na **Zamiř směr**. Opakujte pro další dvě nebo více značek v různých směrech. Nepoužívejte přibližné AR značky jako cíl. U bodů nad 15 m (vhodných už nad 8 m) karta směr doporučí krátkým textem; po selhání blízkého raycastu zůstává **Zaměřit** pro nový pokus. Špatný směr vrátí **Vrátit směr** bez resetu kalibrace.

Lampy OSM mají σ 3 m. Směr přijímáme až od vzdálenosti asi 11,2 m (`atan(3 / vzdálenost) ≤ 15°`), s dalším 1° nejistoty míření. Při 20 m je celková úhlová nejistota asi 8,6°, tedy jen hrubá orientace. ČÚZK s σ 0,144 m dává mnohem přesnější směry. Tři dobře rozložené směry mohou vedle natočení zpřesnit i polohu v EKF, nejsou zárukou přesné resekce při špatné geometrii nebo chybném výchozím odhadu. Kontrolní bod 1054 měřte pouze přes **Ověřit** po zemní kalibraci; směrové zaměření ani inicializace z něj nejsou dovoleny.

Ve tmě může ARKit hůře detekovat roviny i sledovat polohu. **Zamiř směr** rovinu nepotřebuje, ale při omezeném sledování je blokováno stejně jako měření země. Aplikace ukáže hlášku podle důvodu, za tmy obvykle **Málo detailů. Posviť na zem a pomalu pohni iPadem.**, a skryje překryv. Pomalu prohlédněte osvětlenou texturovanou dlažbu.

Na fyzickém iPadu je třeba ověřit: tři různé směry z jednoho místa, odmítnutí příliš blízké OSM lampy, blízký raycast, nabídku směru po jeho selhání, blokování při ztrátě trackingu, shodu značek a vrstev po korekci a nezávislý kontrolní bod. Události `bearing_sighting` v `Documents/Diagnostics` obsahují id, vzdálenost, úhlovou σ a přijetí či důvod odmítnutí, bez souřadnic. Přijatý směr nelze opakovaně přidat do stejného odhadu. Reset nebo nový zemní fit uložené směry zruší. Při odmítnuté zemní kalibraci nejprve vraťte chybný vzorek nebo resetujte; bod s uloženým zemním vzorkem nelze zároveň přidat směrem. Toto chování dosud nebylo ověřeno na zařízení.

## 9. Nezávislá chyba pro porotu

1. Zapněte **Záznam senzorů**, zaměřte skutečné značky 1055 a 539 a vyčkejte na přijatou zemní kalibraci. GPS ani samotné směry k ověření nestačí. Při odmítnuté nebo zmrazené kalibraci nejprve opravte kalibrační body.
2. U skutečné značky `CHECK-PPBP-729272-1054` klepněte na **Ověřit**. Používá se stejný blízký zemní záchyt jako při kalibraci, včetně kontroly stability a LiDARu, je-li zapnutý. Po neúspěchu dojděte blíž a zkuste znovu; kontrolní bod nikdy nepřepne na směr.
3. Zapište první vodorovnou chybu v metrech a zobrazenou délku chůze. Jde o vzdálenost mezi zachycenou značkou převedenou aktuálním kalibrovaným zarovnáním a katalogovou polohou, nikoli o reziduum fitu nebo odhad σ. Výška se do ní nepočítá. Chůze je odometrie AR, nikoli geodeticky změřená délka.
4. Projděte předprostor a vraťte se ke stejné značce bez nového zaměření kalibračních bodů. Znovu klepněte na **Ověřit** a zapište chybu po chůzi včetně délky chůze. Pro porotu uveďte obě hodnoty, kalibrační body, základnu a podmínky sledování. Nový přijatý kalibrační vzorek začíná počítání chůze znovu; ověření samo ho nenuluje.
5. Karta uchová poslední tři výsledky daného bodu, běh nejvýše dvacet ověření. Reset AR, nový běh nebo změna lokality historii vymaže. Každé přijaté ověření se uloží lokálně do JSONL v `Documents/Diagnostics` jako `check_point_verification`: id bodu, `error_m`, `walked_since_calibration_m`, zdroj záchytu, σ záchytu, počet kalibračních bodů, verze aplikace a dostupná geometrie. Tato událost neobsahuje surové souřadnice. Senzorový záznam je samostatný, obsahuje polohy a sdílí se vědomě jako citlivý soubor.
6. Zastavte a sdílejte senzorový záznam. Na Macu spusťte `hotspot-replay zaznam.jsonl`: body s předponou `CHECK-` automaticky dostanou roli `check`, jejich `error_before_m` vstoupí do existujícího souhrnu **Independent error RMS**. Není potřeba `--check`. Souhrn může obsahovat také leave-one-out chyby kalibračních bodů, proto pro porotu přiložte konkrétní řádky `check` před chůzí a po ní. Nevydávejte `fit_residual_m` za nezávislou přesnost.

Nezávislost vyžaduje i správný výběr fyzické značky. Stejný bod 1054 nepřidávejte pod jiným identifikátorem z hledání v okolí a nepoužívejte ho jako kalibrační bod. Ochrana `CHECK-` se vztahuje na identifikátor v lokalitě i záznamu.

Tento postup ani senzorový záchyt zatím nebyl ověřen na fyzickém iPadu. CI ověřuje pouze sestavení a čistou logiku, nikoli přesnost v terénu.

## 10. Stěny radionuklidů v AR

Postup pro iPad (issue #102). Potřebujete importovaná data s obrysy aspoň jednoho nalezeného nuklidu, například výsledky pipeline s `manifest.json`, a kalibraci, při které se překryv zobrazuje.

1. **Výchozí stav po importu:** v sekci **Vrstvy** má každý nalezený nuklid pod svým přepínačem zapnutý přepínač **Stěny**. Dávkové skupiny ho mají vypnutý. Ověřte, že se stěny ukážou, i když je nuklidová vrstva na zemi vypnutá.
2. **Vzhled:** stěna stojí na hranici nejvyšší úrovně, je asi 2 m vysoká a průhledná v barvě nuklidu. Má zvýrazněnou horní hranu a nad ní krátký popisek s názvem nuklidu. Projděte kolem a podívejte se i zevnitř: stěna má být vidět z obou stran a díra v polygonu má zůstat otevřená.
3. **Zarovnání:** po zaměření bodů a při chůzi se stěny drží obrysu na zemi a posouvají se spolu s ním. Posuvník průhlednosti je ztlumí spolu s vrstvami.
4. **Úroveň:** u nuklidu s víc úrovněmi zvolte v nabídce **Stěna na úrovni** nižší úroveň. Stěna se přestaví na širší obrys.
5. **Výstraha:** vejděte do obrysu se zapnutou stěnou. Nahoře se objeví červené „Jsi uvnitř oblasti …“ a zmizí asi půl metru za hranicí. Po vypnutí stěny výstraha zmizí. Při ztrátě sledování se výstraha skryje spolu se stěnami.
6. **Dávka:** zapněte **Stěny** u dávkové skupiny. Stěna má barvu dávkové izolinie a popisek s úrovní, například „≥ 10 µSv/h“.
7. **Paměť a plynulost:** sledujte, zda obraz neztrácí plynulost. V `Documents/Diagnostics` porovnejte `memory_footprint` před importem a po něm. Zkontrolujte `nuclide_walls` (počty stěn, úseků a vrcholů), `nuclide_wall_visibility`, `nuclide_wall_level` a `nuclide_wall_inside`. Do issue ani PR nevkládejte polohy ani obsah logů, jen souhrn.

Výsledky doplňte do issue #102 nebo do PR.
