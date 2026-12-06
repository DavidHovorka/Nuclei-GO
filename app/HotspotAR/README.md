# Nuclei GO – nativní iPad AR prohlížeč

Nativní aplikace pro iPad (minimálně iPadOS 18.0, Swift 6.0) v projektu Xcode `app/HotspotAR/HotspotAR.xcodeproj` se sdíleným schématem `HotspotAR`. Využívá lokální balíčky [`app/HotspotCore`](../HotspotCore/README.md) (projekce EPSG:3045, EKF zarovnání, rigidní fit, bezpečnostní rezerva) a `app/HotspotAR/Support` (triangulace polygonů, záznam a přehrávání senzorových dat).

> [!WARNING]
> Vestavěná ukázková data (`Resources/site.json`, `Resources/isolines.geojson`) jsou **syntetická demonstrační data**, nikoli naměřená radiační mapa. Aplikaci ani zobrazenou bezpečnostní rezervu nikdy nepoužívejte jako rozhodnutí, kam je bezpečné vstoupit; hlavní ochranou v terénu zůstává dozimetr.

## Požadavky a spuštění na fyzickém iPadu

1. Na Macu otevřete `app/HotspotAR/HotspotAR.xcodeproj` v Xcode.
2. V **Xcode → Settings → Accounts** přidejte svůj Apple účet (Apple ID / Apple Developer nebo bezplatný Personal Team).
3. Vyberte target **HotspotAR → Signing & Capabilities**:
   - zapněte **Automatically manage signing**,
   - vyberte svůj **Team**,
   - pokud je výchozí `PRODUCT_BUNDLE_IDENTIFIER` (`cz.hackfjfi.hotspotar`) obsazený vaším jiným profilem nebo účtem, změňte ho na vlastní unikátní identifikátor.
4. Připojte iPad kabelem k Macu, odemkněte ho a na iPadu potvrďte **Důvěřovat tomuto počítači** (párování s Macem).
5. Na iPadu zapněte **Nastavení → Soukromí a zabezpečení → Vývojářský režim (Developer Mode)** a po restartu jej potvrďte.
6. V Xcode vyberte jako cíl svůj iPad a spusťte **Run (`⌘R`)**. Při prvním spuštění s bezplatným účtem případně povolte vývojářský profil v **Nastavení → Obecné → Správa VPN a zařízení**.
7. Po spuštění povolte přístup ke kameře a poloze včetně **Přesné polohy (Precise Location)**.

## Import dat bez nového sestavení

Při spuštění aplikace nejprve obnoví naposledy importovaná data (viz [Zapamatování dat mezi spuštěními](#zapamatování-dat-mezi-spuštěními)). Pokud žádná nejsou, zkusí dvojici `site.json` a `isolines.geojson` v jejím `Documents`. Oba soubory musejí existovat, každý se vejít do 32 MiB a projít validací; jinak použije vestavěné syntetické demo a zobrazí chybu. Volitelné `synthetic: true` v `site.json` se zachovává i v senzorových záznamech a označuje syntetický původ také u prázdné mapy pozadí. Stejné upozornění vyvolá vlastnost `synthetic` v GeoJSON vrstvách.

Aplikace umí načítat nová data přímo za běhu přes **Import** (výběr souborů přes Apple Files, bez úpravy kódu a bez překompilování):

1. Nejprve nahrajte **Site / calibration JSON** (`site.json`). Načtení nové lokality vymaže předchozí vrstvy.
2. Poté nahrajte **GeoJSON layer** (`*.geojson`); lze vybrat více souborů a úspěšné importy se přidávají místo nahrazování kolekce.

Alternativně použijte **Clear all layers → Import → Analysis results folder / manifest** a vyberte celou výstupní složku `results/` s podsložkou `maps/`. Manifest schématu 1 se načte včetně dávkových izolinií (`level_uSv_h`, µSv/h), nuklidových obrysů (`level_cps`, counts/s), názvů nuklidů, úrovní a PNG rastrů. V seznamu jsou samostatné přepínače všech vrstev včetně prázdných obrysů. Rastry mají poloprůhlednou texturu na rovině země s rohy `quad_lonlat` v pořadí JZ–JV–SV–SZ a severem nahoře. Ponechte `outputs.png_overlays: true`; GeoTIFF bez PNG aplikace nevykreslí. Výběr samotného manifestu může být omezen oprávněními poskytovatele Souborů, proto je preferovaná složka. Import nic nestahuje ze sítě a odmítá absolutní cesty, `..` i symlinky ven ze zvolené složky.

**Vlastní `site.json` balíčku má vždy přednost.** Před importem složky aplikace zjistí, zda složka nese vlastní lokalitu (klíč `site` v manifestu, jinak sourozenecký `site.json`; `AnalysisResultsFolder.packageSite`). Rozhodnutí dělá `ResultsImportDecision.decide` v `HotspotCore` (testy `ResultsImportDecisionTests`): když se lokalita balíčku liší od načtené, nahradí ji a staré vrstvy zahodí (podrobný výsledek se zapisuje do místní diagnostiky); když je stejná (druhá složka téhož datasetu), vrstvy se přidají. Dřívější past, kdy zapamatovaná nebo vestavěná lokalita způsobila, že se body z balíčku nenačetly, tím zmizela; **Clear all layers** před importem už není nutné. Přímý import **Site / calibration JSON** lokalitu nahradí vždy. Zapamatovaný stav se ukládá až po importu, takže po restartu se obnoví právě naposledy importovaná lokalita.

Složka bez vlastního `site.json`: manifest při prvním importu po vymazání odvodí lokalitu ze středu mřížky a převede svůj `relocation` do jediné konfigurace `SitePackage.Relocation`. Při přidávání do neprázdné kolekce nebo po výslovném importu lokality zůstává dosavadní lokalita i přesun pro všechny vrstvy společný. Kladné stupně manifestu jsou po směru hodinových ručiček vůči skutečnému severu; kladné `rotationDeg` v `site.json` jsou proti směru hodinových ručiček v projektované rovině. Převod zahrnuje změnu znaménka a rozdíl konvergence poledníků. `SitePackage.placed` přesouvá obrysy i rastry stejným postupem. Pro jiný dataset použijte **Clear all layers**, vyberte druhou složku a znovu kalibrujte; aplikaci není nutné sestavovat znovu. Pro vlastní kontrolní body vložte `site.json` přímo do složky výsledků, nebo načtěte lokalitu samostatně a pak manifest.

Limity importu jsou 32 MiB pro jeden manifest se soubory a pro uložené PNG, 64 vrstev manifestu, 256 vykreslovaných položek, souhrnně 4000 vrcholů a 4096 × 4096 pixelů na PNG (kontroluje se jen z hlavičky PNG, bez dekódování). Do AR se rastry dekódují zmenšené podle společného rozpočtu, viz [Paměť a výkon v terénu](#paměť-a-výkon-v-terénu). Dosavadní viditelnost vrstev se při přidání zachová. Celý manifest je atomický; více vybraných GeoJSON se zpracovává jednotlivě. **Clear all layers** vymaže kolekci, nikoli původní soubory. Záznam senzorů analytické vrstvy zahrnuje, viz [Záznam senzorů a offline přehrávání](#záznam-senzorů-a-offline-přehrávání).

### Zapamatování dat mezi spuštěními

Po každém importu lokality, GeoJSON vrstvy nebo složky výsledků, po **Place site here** a po **Clear all layers** aplikace uloží aktuální stav do `Application Support/field-session.json` (mimo složku `Documents`, takže se v aplikaci Soubory nezobrazuje):

- lokalitu včetně kontrolních bodů a případného přesunu z **Place site here**,
- ručně importované GeoJSON vrstvy,
- složky výsledků (nebo vybraný `manifest.json`) jako security-scoped bookmark v pořadí importu, nejvýše 64.

Při spuštění se obnoví pouze lokalita s referenčními body. Staré GeoJSON vrstvy ani složky výsledků se automaticky nenačítají. Bez uloženého stavu se zkusí `site.json` z `Documents`, jinak syntetické demo. Vrstvy pro nový běh importujte znovu. **Nový běh** ukončí případný záznam, vymaže vzorky, vyřazení bodů, kalibraci, přehrávání a načtené vrstvy a resetuje AR souřadnice i kotvy. Referenční body lokality zůstanou. Senzorové záznamy `sensors-*.jsonl` i původní datové soubory zůstanou na disku; nový běh je sám nenačte. Rozpracované zaměření z předchozího AR souřadnicového systému se odmítne podle identity sezení.

Logika (formát, validace, limity) je v `app/HotspotAR/Support/Sources/HotspotSupport/FieldSession.swift`, napojení a bookmarky v `FieldModel.swift` a `LayerImport.swift`.

Implementace je oddělená v `LayerImport.swift`, `LayerListView.swift` a `GroundTexture.swift`; `FieldModel`, `FieldView` a `OverlayRenderer` obsahují napojení do existujícího toku. Výpočetní parser, společné umístění a limit kolekce jsou v `HotspotCore/AnalysisManifest.swift` a `LayerCollection.swift`.

### Karty kontrolních bodů a volitelné soubory

Při importu složky se automaticky načte její `site.json`, pokud existuje, a nahradí dosavadní lokalitu i vrstvy (viz [Import dat bez nového sestavení](#import-dat-bez-nového-sestavení)). Složka bez `site.json` ponechá výslovně načtenou lokalitu nebo lokalitu neprázdné kolekce. Manifest schématu 1 může obsahovat následující volitelné klíče:

```json
{
  "site": "site.json",
  "control_points": {
    "geojson": "control_points.geojson",
    "images": {"POINT-A": "control_points/POINT-A.png"}
  }
}
```

Jde o doplněk existujícího manifestu, nikoli úplný manifest. `site` odkazuje na lokalitu; bez tohoto klíče se hledá sourozenecký `site.json`. `control_points.geojson` odkazuje na `FeatureCollection`, kde `properties.id` (případně textové `feature.id`) odpovídá `controlPoints[].id` v lokalitě. Volitelné textové vlastnosti jsou `note`, `source` a `description_url` (odkaz HTTP nebo HTTPS). Poznámka v `site.json` má přednost. Souřadnice a σ aplikace přebírá výhradně z `site.json`; metadata je nepřepisují. `images` přiřazuje identifikátory bodů k PNG výřezům, v jejichž středu leží bod. Křížek doplní aplikace. Metadata a obrázky se načtou pouze při výslovném odkazu v manifestu; všechny klíče i jednotlivé odkazy jsou volitelné. Python krok `controlpoints` tyto klíče zapisuje a odkazuje jen výřezy, které ve složce existují (viz [kořenové README](../../README.md#kontrolní-body-pro-kalibraci-ar-úroveň-5)).

Cesty jsou relativní vůči zvolené složce. Stejné kontroly proti průchodu mimo složku, symlinkům a souhrnnému limitu 32 MiB platí pro lokalitu, metadata i obrázky. PNG má nejvýše 4096 × 4096 pixelů, metadata i seznam obrázků nejvýše 1000 položek. Neplatný nebo chybějící výslovně odkazovaný soubor odmítne celý import. Aplikace načte soubory do paměti ještě při aktivním přístupu k vybrané složce, takže karta nezávisí na pozdějším oprávnění. Odkaz na místopis se otevře až po klepnutí; samotný import je lokální.

V sekci **Body** má každý zemní bod kartu s názvem a výřezem, pokud je dostupný. Tlačítko **Zaměřit** používá sedm raycast vzorků. Karta ukazuje jen stručný stav a případně **Přibliž se**, **Ukázkový bod** nebo **Ověř bod v terénu**. **Místopis** dál otevře popis fyzické značky. Technické identifikátory, poznámky, původ, zdroj, σ, vzdálenosti a číselná rezidua jsou v místní diagnostice, v AR se nevypisují.

Po třech zahrnutých bodech se reziduum větší než 3σ označí **Ověř zaměření**. Jde o reziduum vůči fitu, nikoli nezávislou přesnost. Tlačítko se symbolem minus vyřadí bod a přepočítá zarovnání; musí zbýt dva různé body. Pokud zbylé body neprojdou kontrolou konzistence, zůstane zobrazené poslední platné zarovnání zmrazené (viz [Zámek po kalibraci a vrácení bodu](#zámek-po-kalibraci-a-vrácení-bodu)). Šipka zpět zapomene zaměření. Reset AR, **Reset** nebo **Nový běh** vymaže vzorky i vyřazení. Vyřazování je během záznamu a offline přehrávání zablokované. Obrázky a metadata se po spuštění obnovují ze zapamatované složky výsledků.

### Ověření druhého datasetu

Drobná dvojice fixture `tiny-survey` a `other-grid` vzniká skutečným `synthgen` a analytickým exportem pro dva různé středy mřížky, nikoli ručním opisem manifestu. Jde o mřížky 12 × 8 m s krokem 2 m; druhá používá polohu scénáře `other_grid`. Obnova: `.venv/bin/python -m scripts.generate_ar_fixtures`. Ve fixture jsou pouze manifest a soubory potřebné pro vrstvy, nikoli reporty ze sekce `documents`.

Plný scénář `synthetic/scenarios/other_grid.json` (81 × 121 bodů, 2 zdroje, jiná poloha, krok i pořadí řádků) byl rovněž vygenerován, analyzován a načten Swift parserem. Generování: `.venv/bin/python -m synthgen make synthetic/scenarios/other_grid.json --out synthetic/output`. V kopii `config.yaml` změňte vstup na vytvořenou složku bez `archive`, výstup na její `results/` a spusťte krok `export`. Pro test právě vytvořeného balíčku spusťte:

```sh
HOTSPOT_SYNTHETIC_RESULTS="$PWD/synthetic/output/results" swift test --package-path app/HotspotCore
```

Bez proměnné prostředí se pouze tento volitelný integrační test přeskočí, obě malé fixture se testují vždy. Testy ověřují polohu a orientaci rohů, dávkové i nuklidové jednotky, změnu počátku, přidání bez ztráty vrstev, společný přesun, rotaci manifestu a odmítnutí neplatných odkazů, úrovní a schématu. Kontrola přesnosti, vzhledu a orientace textur na fyzickém iPadu zůstává terénním úkolem.

### Schéma `site.json`

```json
{
  "schemaVersion": 1,
  "origin": {"easting": 500000, "northing": 5540000},
  "controlPoints": [
    {"id": "POINT-A", "utm": {"easting": 500000, "northing": 5540000}, "sigma": 0.2, "kind": "ground", "note": "Well-separated ground control point"},
    {"id": "POINT-B", "utm": {"easting": 500020, "northing": 5540000}, "sigma": 0.2, "kind": "ground", "note": "Second ground control point"},
    {"id": "TOWER", "utm": {"easting": 500000, "northing": 5540300}, "sigma": 1.0, "kind": "distantTarget", "note": "Distant visual target (> 30 m)"}
  ],
  "relocation": {
    "dE": 0,
    "dN": 0,
    "rotationDeg": 0,
    "pivot": {"easting": 500000, "northing": 5540000}
  }
}
```

- `origin` a všechny body v `controlPoints` i `relocation.pivot` jsou v souřadnicích **UTM 33N / EPSG:3045** (`easting`, `northing` v metrech).
- `relocation` může být `null`; pokud je vyplněné, aplikace stejnou transformací posune a otočí (měřítko 1:1) `origin`, kontrolní body i importované izolinie.
- `kind` je `"ground"` (zemní kontrolní bod) nebo `"distantTarget"` (vzdálený cíl).
- Volitelné pole `markers` obsahuje značky, které se jen zobrazují, například `{"id": "TEST", "name": "TEST", "utm": {"easting": 456379.61, "northing": 5550317.57}, "note": "..."}` ze syntetického balíčku NTK. V AR je značka 3 m vysoký purpurový sloupek s nápisem `name`, na mapě purpurový špendlík. Značka nepatří do `controlPoints`: nejde zaměřit, nevstupuje do kalibrace ani do seznamu bodů a s lokalitou se posouvá stejně jako body (`relocation`). Starší `site.json` bez `markers` se načte beze změny. `id` a `name` nesmějí být prázdné, `id` musí být jedinečné a souřadnice konečné.

### Schéma GeoJSON vrstvy

- Standardní GeoJSON `FeatureCollection` v **RFC 7946** (pořadí souřadnic `[lon, lat]`, nikoli `[lat, lon]`), geometrie `Polygon` nebo `MultiPolygon`.
- Volitelná číselná nezáporná vlastnost `level_uSv_h` určuje barvu vrstvy (žlutá < 10, oranžová ≥ 10, červená ≥ 100 µSv/h; bez hodnoty fialová) a popisek v legendě.

### Vrstvy radionuklidů

Z `manifest.json` se nuklidové vrstvy (`nuclide`, jednotka `counts/s`) importují spolu s dávkou. Obrysy jednoho nuklidu mají v sekci **Vrstvy** společný přepínač pod nadpisem **Radionuklidy**, rastr má samostatný volitelný přepínač. Po importu jsou dávkové izolinie zapnuté, rastry a nuklidové obrysy vypnuté; stěny nalezených nuklidů zůstávají zapnuté.

- **Barvy:** každý nuklid má vlastní odstín z palety Okabe-Ito, bezpečné pro běžné poruchy barvocitu. Cs-137 je modrý, Co-60 růžovofialový, Co-57 modrozelený, Ir-192 světle modrý a ostatní nuklidy šedé. Žádný z nich není žlutý, oranžový ani červený, takže se neplete s dávkovými izoliniemi. Úrovně obrysu jsou odstíny téže barvy, od světlého (nejnižší úroveň) po plnou barvu (nejvyšší).
- **Rastry:** PNG z pipeline je obarvené podle `overlay.color_scale` v manifestu. Aplikace podle těchto binů přebarví každý pixel na odstín nuklidu (průhledné biny zůstanou průhledné, ostatní dostanou odstíny vzestupně jako úrovně obrysu), takže rastr a obrysy mají stejné barvy. Bez `color_scale` se PNG zobrazí v původních barvách.
- **Legenda:** řádek nuklidu ukazuje barvu, pruh odstínů úrovní a rozsah úrovní v counts/s (například „200–500 counts/s“).
- **Nenalezeno:** nuklid s `present: false` nebo s prázdnými obrysy je v seznamu označený „nenalezeno“, ne jako chyba. Přepínač má, když má co kreslit: obrys, nebo rastr nuklidu, který analýza neoznačila jako nepřítomný. Rastr a obrysy jednoho nuklidu se zobrazí pod stejnou legendou i ve starších záznamech, které měly skupinu po vrstvách manifestu.
- **Popisek v AR:** nad největším polygonem nejvyšší úrovně každého nuklidu (v jeho těžišti, nebo na jeho obrysu, když těžiště leží mimo polygon či v díře) je ve výšce 1,2 m krátký popisek s názvem nuklidu v jeho barvě. Zapíná a vypíná se s nuklidem.
- **Diagnostika:** po importu se pro každý nuklid zapíše `nuclide_layer` (nalezen, počet polygonů obrysu, úrovní, rastrů a přebarvených rastrů, viditelnost) a souhrn `nuclide_layers` (počet nuklidů a popisků), bez souřadnic. Přepnutí zapisuje `nuclide_layer_visibility`.

Logika je v `HotspotCore/NuclideLayers.swift` (paleta, přebarvení, legenda, výběr popisků; testy `NuclideLayersTests.swift`) a v `Support/.../RasterImageDecoder.swift` (přebarvení dekódovaného obrazu; test `RasterRecolorTests.swift`). Aplikace ji napojuje v `OverlayRenderer.swift`, `GroundTexture.swift`, `LayerListView.swift` a `FieldModel.swift`. Na fyzickém iPadu zatím neověřeno.

### Stěny v AR (kam nechodit)

Obrys každého nuklidu se v AR zvedá do **průhledné svislé stěny**. Na první pohled tak ukazuje, kam nechodit.

- **Tvar:** stěna je 2 m vysoká, oboustranná a poloprůhledná v barvě nuklidu. Horní hrana je zvýrazněná 8 cm pásem téže barvy. Vede po vnější hranici polygonu i kolem jeho děr, takže díra zůstane otevřená. Nad nejdelší stranou stěny je ve výšce 2,3 m krátký popisek s názvem nuklidu.
- **Úroveň:** stěna se staví z nejvyšší úrovně obrysu, ze všech jejích oddělených ploch. Když má nuklid víc úrovní, je pod přepínačem nabídka **Stěna na úrovni**, kde jde zvolit nižší (širší) úroveň.
- **Přepínač Stěny:** je pod každým nuklidem i pod každou skupinou dávkových izolinií. U nalezených nuklidů je po importu zapnutý, u dávky a u nuklidů s `present: false` vypnutý. Funguje nezávisle na přepínači vrstvy, takže stěny můžou svítit i bez obrysu na zemi. Při přidání dalších vrstev si dosavadní stěny ponechají stav, nové dostanou výchozí. Po restartu aplikace se stav vrací na výchozí.
- **Pohyb:** stěny jsou ve stejném uzlu jako ostatní vrstvy. Posouvají se se stejným vyhlazeným zarovnáním, mají stejnou průhlednost a skryjí se ve stejných situacích, například bez normálního sledování nebo při rezervě nad 20 m.
- **Výkon:** hranice se zjednoduší algoritmem Douglas–Peucker s tolerancí 15 cm. Pokud má stěna víc než 800 úseků, tolerance se zdvojnásobuje, nejvýš na 5 m. Když ani 5 m nestačí (například mnoho drobných ploch), zůstanou ve stěně největší polygony, které se do limitu vejdou. U polygonu s mnoha dírami zůstane jen jeho vnější hranice. Výstraha dál počítá se všemi plochami. Každý úsek má 8 vrcholů (stěna a horní pás), takže jedna stěna má nejvýš asi 6 400 vrcholů. Materiály jsou sdílené pro každou barvu. Stěny se vytvářejí jen při importu nebo změně úrovně a uvolní se spolu s vrstvami.
- **Výstraha uvnitř:** když stojíš uvnitř obrysu se zapnutou stěnou, objeví se nahoře červená hláška, například „Jsi uvnitř oblasti Cs-137.“ Test uvnitř a venku počítá s nezjednodušeným polygonem a díry nepočítá jako uvnitř. Hláška zmizí až 0,5 m za hranicí, aby neblikala. Ukazuje se jen tehdy, když jsou stěny vykreslené.
- **Diagnostika (bez souřadnic):**
  - `nuclide_walls`: počet stěn, viditelných stěn, úseků a vrcholů;
  - `nuclide_wall_visibility`: přepnutí stěny;
  - `nuclide_wall_level`: změna úrovně;
  - `nuclide_wall_inside`: vstup do oblasti a odchod z ní, s názvy stěn.
  
  Paměť stěn se projeví v `memory_footprint` (`rk_entities`).

Logika je v `HotspotCore/BoundaryWalls.swift`: výběr úrovně, zjednodušení hranice, test uvnitř a venku s okrajem a síť stěny. Testy jsou v `BoundaryWallsTests.swift`. Aplikace ji napojuje v `OverlayRenderer.swift` (stěny a popisky), `FieldModel.swift` (výstraha a přepínače), `LayerListView.swift` a `FieldView.swift`. Postup testu na iPadu je v [`docs/ntk-test.md`](../../docs/ntk-test.md#10-stěny-radionuklidů-v-ar). Na fyzickém iPadu zatím neověřeno.

## Ovládací panel v AR

Při spuštění je ovládání skryté. Kamera ukazuje názvy bodů a jejich značky, krátký pokyn, upozornění na prototyp a případně syntetická data. **Ovládání** otevře karty bodů a sbalené sekce **Vrstvy**, **Vzdálené cíle** a **Data a nastavení**. Podrobné stavy, tracking, GPS, přesnosti a rezerva 2σ se zapisují do souboru, v AR nejsou ani v rozbalovacím detailu. Červená ikona záznamu zůstává viditelná i při skrytém ovládání.

Tlačítko **Reset** v sekci **Body** vymaže všechny zaměřené i vyřazené body včetně polohy a nejistoty předchozího fitu a restartuje AR sezení; lokalita i vrstvy zůstanou. Platí to i během záznamu: do JSONL se uloží `reset.clearCalibration: true`, takže přehrání také čeká na nové GPS a kompas nebo kontrolní body. Starší záznamy bez tohoto příznaku zachovávají původní obnovu po přerušení AR.

### Výběr kalibračních bodů

`CalibrationSelection.visible` nabízí všechny zemní body v jediném otevřeném seznamu, včetně vzdálených, zaměřených a vyřazených bodů. Seznam řadí nejdřív body ČÚZK, potom ostatní body a nakonec OSM; uvnitř skupiny mají přednost blízké nezaměřené body. Při použitelné poloze doporučí nezaměřený bod ČÚZK hvězdou na kartě a v mapě, i když je dál než blízká lampa. OSM má popisek **OSM: hrubý bod** a nedostane doporučení, dokud jsou v lokalitě body ČÚZK, ani když jsou už zaměřené či vyřazené. Všechny body zůstávají dostupné ručně. Bez bodů ČÚZK může být doporučen i bod OSM. Bez použitelné GPS zůstává celý seznam otevřený, bez doporučení. Vzdálenosti po kalibraci využívají přesnější polohu filtru, je-li dostupná. Každá karta má **Zaměřit** (zemní vzorek raycastem) i **Zamiř směr**. U vzdálenějšího bodu, pokud to dovolí jeho přesnost, karta směr jen doporučí krátkým textem. Vzdálenost pro toto doporučení se bere jen z použitelné polohy (čerstvý fix s přesností do 30 m nebo poloha filtru po kalibraci) a zmenšuje se o hlášenou nejistotu polohy (`PointCaptureMode.recommended` v `HotspotCore`). Bez GPS, se zastaralým nebo slabým fixem karta nic nedoporučuje a neukazuje vzdálenost ani pokyn k chůzi. Limit 15 m omezuje pouze raycast, nikoli viditelnost bodů ani směrové zaměření. Seznam se aktualizuje nejvýše jednou za sekundu a karty se vytvářejí postupně při posouvání.

σ polohy, σ natočení a rezerva zůstávají ve `FieldTelemetry` a v rendereru, ale nesleduje je žádná textová telemetrie v UI. Výpočet rezervy z obálky hranic (`BoundaryEnvelope`) se nemění. Podrobnosti se zapisují nejvýše jednou za sekundu do `Diagnostics`.

## Jak aplikace funguje

Aplikace kreslí vrstvy radiace přes kameru. Aby seděly, musí vědět, kde iPad v mapě je a kam se dívá. To určí **kalibrace**: z bodů se známými souřadnicemi spočítá posun a natočení AR proti mapě. GPS a kompas dávají jen hrubý odhad (metry, desítky stupňů), zaměřené body ho nahradí.

Každý bod jde zaměřit dvěma způsoby, oba jsou na kartě bodu vždy k dispozici:

- **Zaměřit** (poloha): namiř křížek na značku na zemi do 5 m (nejvýš 15 m) a klepni. Aplikace změří, kde značka leží v AR. Je to přesné a dva takové body stačí ke kalibraci i bez GPS a kompasu. Karta pak ukáže **Zaměřeno (poloha)**.
- **Zamiř směr**: namiř křížek na vzdálenou značku a klepni. Uloží se jen směr k bodu, ne jeho poloha. Hodí se pro body, ke kterým nedojdeš (přes 15 m), a zpřesňuje hlavně natočení. Karta ukáže **Směr uložen**.

Kdy co použít: kde to jde, dojdi k bodu a **Zaměřit**. **Zamiř směr** použij pro body daleko nebo za překážkou. Když karta napíše „Bod je daleko. Přibliž se, nebo zamiř směr.“, je to jen doporučení, obě tlačítka fungují dál.

Jak opravit chybu:

- Neúspěšné **Zaměřit** (zem nenalezena, roztřesené vzorky) nic neuloží. Přibliž se, namiř níž a zkus znovu.
- Špatný směr vrátí **Vrátit směr** na kartě. Odhad se přepočítá z ostatních směrů a bod jde zamířit znovu. Celou kalibraci resetovat nemusíš.
- **Zaměřit** na bodu, který už má směr, směr nahradí polohou, protože poloha je přesnější. Bod nikdy nemá obojí najednou.
- Špatné zaměření polohy vrátí šipka zpět, tlačítko s minusem bod vyřadí a přepočítá zbytek. **Reset** smaže všechna zaměření.

**Kontrolní bod** (id začíná `CHECK-`) do kalibrace nikdy nevstoupí. Jeho karta má místo obou tlačítek jen **Ověřit**. Po kalibraci aspoň dvěma body namiř křížek na jeho značku a klepni na **Ověřit**. Aplikace změří a uloží odchylku od katalogové polohy, například **Kontrolní bod: 0,42 m**, i s délkou chůze od kalibrace. Zarovnání se tím nemění, takže jde o nezávislou kontrolu přesnosti. Směr na kontrolní bod zamířit nejde.

## Kalibrace v terénu

Po zachycení alespoň dvou zemních bodů ukazuje panel **Body** krátký stav **Geometrie dobrá / slabá / nedostatečná**. Hodnocení používá úhlovou nejistotu geometrie z existujícího `CalibrationCheck`, nikoli reziduum fitu. Dobrá geometrie vyžaduje σ natočení ≤ 0,5° a modelovou vodorovnou chybu v 50 m ≤ 1 m; slabá vyžaduje ≤ 2° a ≤ 3 m, jinak je nedostatečná. Modelová chyba je `50 × σ_natočení_v_radiánech + největší_σ_vzorku`; σ vzorku už zahrnuje případné zhoršení vzdáleným raycastem. Jde o orientační ukazatel rozložení a nejistoty bodů, ne o změřenou přesnost ani kovarianci filtru. Základna pod 4 m je vždy nedostatečná. Téměř kolineární body sníží hodnocení o jeden stupeň, nejvýše na nedostatečné, protože znesnadňují určení chybného bodu. Panel pak radí **Body jsou v řadě. Zaměř bod dál a mimo řadu.**, jinak při slabé či nedostatečné geometrii **Zaměř bod dál od ostatních.** Výsledek nemění přijetí kalibrace ani váhy filtru.

Událost `calibration_check` v místním `Documents/Diagnostics` JSONL obsahuje `geometry_quality` (`good`, `weak`, `insufficient`), `geometry_working_distance_m`, `geometry_predicted_horizontal_error_m` a `maximum_point_sigma_m` vedle stávajících `baseline_m`, `geometry_heading_sigma_deg`, `fit_heading_sigma_deg` a `near_collinear`. Nedostupná čísla jsou `unavailable`. Po resetu nebo odebrání vzorku pod dva body ukazatel zmizí; samotná směrová zaměření jej nezobrazí.

Ukazatel zatím nebyl ověřen na fyzickém iPadu. Při ověření otevřete **Ovládání → Body**: před druhým zemním vzorkem musí chybět, po druhém se objevit, po vrácení vzorku pod dva nebo resetu zmizet. Porovnejte krátkou a dlouhou základnu s podobnými σ a tři body v řadě proti trojúhelníku; body v řadě musí dostat horší třídu a vlastní nápovědu. V místním JSONL zkontrolujte třídu a odhad v 50 m, potom ověřte skutečnou odchylku na nezávislém bodu. Přijatá kalibrace s σ natočení 8,2° musí být označena jako nedostatečná.

Omezení fúze, přesný význam resetů a postup nezávislé kontroly při chůzi popisuje [fúze polohy a ověření v terénu](../../docs/research/fuze-polohy-gps-arkit.md). Výzkumné simulace nepředstavují měření této aplikace na iPadu.

Pokud je GPS k dispozici, vyplatí se před zaměřením pod volnou oblohou na 20 sekund zastavit. GPS panel je jen informační, má jeden krátký řádek a nikdy neblokuje ovládání: ukazuje **GPS se ustaluje (N s). Body zaměříš hned.**, bez fixu **Čekám na GPS. Body zaměříš i bez ní.**, při chybě oprávnění **Povol polohu…** nebo **Zapni přesnou polohu…** s tlačítkem **Nastavení** a při slabém signálu **GPS je slabá. Zaměř dva známé body kamerou.** Po dokončení přípravy nebo po kalibraci dvěma body zmizí. Čekání neodstraní systematickou chybu GPS a nezaručuje přesnost. Přesnost GPS a fáze přípravy se ukládají do diagnostiky.

1. Miřte kamerou na texturovanou zem, dokud sledování není `normal`.
2. Udržte křížek na prvním známém zemním bodu (`ground`), nejlépe z blízkého seznamu (viz [Výběr kalibračních bodů](#výběr-kalibračních-bodů)), a v sekci **Body** klepněte na tlačítko **Zaměřit** na kartě daného bodu (každý bod má vlastní tlačítko a stav) (aplikace odebere 7 vzorků raycastu po 100 ms do 15 m a vyžaduje rozptyl < 25 cm, nad 8 m o 3 cm na každý další metr víc). Stůjte ideálně do 5 m od bodu. Vzorek z 8 až 15 m se přijme s podrobnostmi v diagnostice a s větší nejistotou měření: k σ bodu se kvadraticky přičte 5 cm za každý metr nad 8 m (`GroundSampling.sigma`, 15 m → +0,35 m), takže takový bod váží ve fitu méně. Vzdálenost kamery od zásahu se ukládá do záznamu (`controlTap.range`, starší záznamy bez ní platí beze změny), takže přehrávání dá stejný výsledek. Když se zem nenajde nebo vzorky skáčou, nic se neuloží a karta dál nabízí **Zaměřit**: přibližte se, namiřte níž a zkuste znovu, případně použijte **Zamiř směr**. Neúspěšný pokus bod do režimu směru nezamkne. Podrobnosti každého pokusu jsou v diagnostice. Konfigurace ARKit se nemění (`planeDetection` horizontal, bez meshe).
3. Přesuňte se nebo zamiřte na druhý prostorově oddělený zemní bod a postup zopakujte — dva odlišné body spustí dávkový rigidní fit. Samotný první bod se jen uloží a zarovnání nemění, protože jeden bod neurčí natočení. Fit se použije, až ho přijme kontrola konzistence (`CalibrationCheck`), a v tu chvíli se zarovnání zamkne vůči GPS i kompasu.
4. Ověřte zarovnání na **třetím, nezávislém** kontrolním bodu.
3a. **Test mimo skutečnou lokalitu:** po importu `site.json` z `scripts/make_field_test_site.py` se postavte na první zemní bod, zamiřte kamerou na druhý a stiskněte **Place site here (stand on A, aim at B)**. Lokalita i vrstvy se přesunou tak, aby první bod ležel na poloze GPS a druhý ve směru kamery. Vyžaduje sledování `normal`, inicializovaný filtr s nejistotou natočení < 30° a čerstvou polohu GPS s přesností ≤ 25 m. Poté zaměřte oba body.
4a. Po zaměření každého bodu karta ukáže **Zaměřeno (poloha)**, číselné reziduum uloží do diagnostiky. Jakmile jsou dostupné poloha, natočení a zem, AR ukáže všechny zemní body s názvy. Před kalibrací jsou značky ztlumené a pouze orientační: GPS a kompas se mohou mýlit o několik metrů a 10 až 20 stupňů. Zaměřujte skutečnou značku v terénu, nikoli její přibližný AR obraz. Po kalibraci dvěma body získají značky běžnou intenzitu: zelené u zaměřených, modrá u doporučeného a oranžové u ostatních nezaměřených bodů. Od dvou zaměřených bodů filtr přestane poslouchat kompas; obnovení kompasu vyžaduje reset sezení nebo **Nový běh**. Rozhodnutí o seznamu, doporučení a přibližném nebo kalibrovaném vykreslení se zapisují do místních `Documents/Diagnostics` JSONL bez přidávání souřadnic.
5. **Z jednoho stanoviště:** vyčkejte na GPS, kompas a sledování `normal`. Zaměřte křížkem skutečnou patku lampy nebo jinou známou značku, nikoli její přibližnou AR značku, a klepněte na **Zamiř směr** na kartě. Totéž opakujte pro další prostorově oddělené body bez chůze k nim. Karta směr jen doporučí krátkým textem („Bod je daleko. Přibliž se, nebo zamiř směr.“), když je bod podle použitelné polohy mimo dosah raycastu (nad 15 m, u dost přesného bodu už nad 8 m); obě tlačítka zůstávají a příliš nejistý směr aplikace odmítne. `distantTarget` používá stejná pravidla v sekci **Vzdálené cíle**.

Směrové zaměření vyžaduje `atan(σ_bodu / vzdálenost) ≤ 15°` a alespoň 1 m. Pro lampu OSM s σ 3 m je minimum asi **11,2 m**. K úhlové nejistotě bodu se kvadraticky přičítá **1°** míření; filtr použije výsledný rozptyl a vlastní kovarianci polohy, takže se nejistota GPS nezapočítává dvakrát. Při 20 m dává OSM lampa asi 8,6° nejistoty včetně míření, proto poskytuje pouze **hrubý směr**, nikoli přesné vytyčení. Body ČÚZK s σ 0,144 m jsou podstatně lepší. Dva různé směry zpřesňují natočení při výchozí poloze z GPS. Tři a více dobře rozložených směrů mohou zpřesnit i polohu pomocí společné aktualizace polohy a natočení v EKF. Nejde o samostatný globální řešič resekce: záleží na výchozím odhadu a geometrii, téměř shodné směry nestačí. Ověřte výsledek na nezávislé značce.

Směrové zaměření není zemní vzorek. Při odmítnuté kalibraci nejprve vraťte chybný zemní vzorek nebo resetujte; další směr se do té doby nepřijme. Bod s uloženým zemním vzorkem, včetně vyřazeného, nelze zároveň přidat směrem. Jednou přijatý směr stejného bodu nelze do stejného odhadu přidat podruhé: opakované klepání by falešně snižovalo nejistotu. Karta ukáže **Směr uložen** a tlačítko **Vrátit směr**. To směr stáhne bez resetu kalibrace: filtr se obnoví ze stavu před prvním uloženým směrem a zbylé směry se na něj znovu použijí v původním pořadí, každý z místa a v čase, kdy byl zaměřen. Teprve potom se filtr posune na současnou polohu, takže chůze mezi zaměřením a vrácením úhly nezkreslí. Každý takový krok nese délku cesty ušlé mezi směry (z odometru filtru), takže nejistota z chůze zůstane, i když se uživatel vrátil na stejné místo. GPS a kompas z mezidobí se znovu nepřehrávají; další fixy filtr opraví a po zemním fitu ho stejně neovlivňují. Směr, který by filtr při opakovaném použití odmítl, se zahodí a diagnostika ho uvede v `bearing_removed.dropped_bearings`. Poté lze bod zamířit znovu. **Zaměřit** na bodu se směrem směr stejným způsobem nahradí zemním vzorkem. Nový zemní fit, vyřazení nebo vrácení zemního vzorku přepočítá odhad pouze ze zemních vzorků a uložené směry zruší; poté je lze znovu zaměřit. Vrácení směru se ukládá do senzorového záznamu (`removeBearing`), takže přehrávání vrátí směr ve stejném okamžiku; diagnostika zapisuje `bearing_removed` a `bearing_replaced_by_ground` (bez souřadnic). Samotné směry nezapínají zámek zemního fitu, GPS a kompas tedy nadále tvoří výchozí oporu. Pokud už zámek vznikl zemním fitem, explicitní směry jej mohou zpřesnit, ale GPS a kompas jej dál nemohou měnit.

Každý pokus zapisuje `bearing_sighting` do místních `Documents/Diagnostics` JSONL: `point_id`, `distance_m`, `angular_sigma_rad`, `accepted`, `reason`. Nedostupné hodnoty jsou `unknown`; nové události neobsahují souřadnice. Zapnutý senzorový záznam navíc ukládá přijatý `bearing` (čas, id bodu, AR azimut) pro shodné přehrávání. Starší záznamy zůstávají čitelné, nové záznamy se směry vyžadují tuto verzi aplikace.

**Inicializace směru ze směrů bez kompasu:** pokud kompas hlásí nepoužitelnou nejistotu (> 25°), tlačítko **Zamiř směr** funguje i bez inicializovaného filtru (stačí normální sledování). Aplikace ukládá směry z jednoho stanoviště (`BearingInitializer` v `HotspotCore`) a jakmile má alespoň **2 dobře rozložené směry s GPS** jako slabým odhadem polohy (nebo alespoň **3 dobře rozložené směry bez GPS**), vyřeší natočení i polohu a inicializuje EKF včetně korelované kovariance. Špatnou geometrii (úhlové rozpětí směrů pod 25°, výsledná nejistota natočení nad 15° nebo polohy nad 50 m, případně degenerace na nebezpečné kružnici) odmítne bez inicializace; při odlehlém směru a dostatečné shodě ostatních směrů odlehlý bod vyřadí (lze jej pak znovu zaměřit), jinak čeká na další směr nebo reset. V AR se stav zobrazuje jen krátkým pokynem v řádku nápovědy (např. *Kompas je nepřesný. Zamiř 2–3 vzdálené body.*, *Zamiř ještě 1 bod z jiného směru.*, *Malý úhel směrů. Zamiř bod bokem.* nebo *Směry nesedí. Zamiř další bod nebo resetuj.*). Každý pokus zapisuje událost `bearing_initialization` do místní diagnostiky bez souřadnic (stav, počty směrů, inliery/outliery, úhlové rozpětí, σ, χ²). Samotná inicializace ze směrů nezapíná zámek zemního fitu; po inicializaci lze přidat další směry nebo provést zemní kalibraci. Změna nebyla ověřena na fyzickém iPadu.

**Šero:** méně obrazových detailů může zhoršit detekci vodorovných rovin i vizuální tracking ARKit. Směrové zaměření nepotřebuje nalezenou rovinu, ale vyžaduje normální tracking. Při omezeném sledování aplikace blokuje zaměření, skryje překryv a ukáže krátkou hlášku podle důvodu z ARKit (viz **Hlášky při omezeném sledování** níže); pro obnovu pomalu prohlédněte osvětlenou texturovanou zem. Důvod omezení zapisuje `ar_tracking`. Změna nebyla ověřena na fyzickém iPadu za šera.

### Hlášky při omezeném sledování

Když AR sledování není normální, zaměření zůstává zakázané a aplikace řekne proč a co udělat. Hláška je v horním panelu i při skrytém ovládání (s oranžovým trojúhelníkem) a v sekci **Body** nad kartami místo běžného pokynu, takže zakázaná tlačítka mají viditelný důvod. Výběr hlášky je v `Support/Sources/HotspotSupport/TrackingGuidance.swift` (testy `TrackingGuidanceTests.swift`):

| Stav ARKit | Hláška |
| --- | --- |
| omezeno, málo detailů (`insufficientFeatures`, typicky tma) | Málo detailů. Posviť na zem a pomalu pohni iPadem. |
| omezeno, rychlý pohyb (`excessiveMotion`) | Moc rychlý pohyb. Pohybuj iPadem pomaleji. |
| omezeno, inicializace (`initializing`) | AR se spouští. Pomalu pohni iPadem nad zemí. |
| omezeno, relokalizace (`relocalizing`) | AR hledá polohu. Namiř na místo před přerušením. |
| omezeno, jiný nebo neznámý důvod (i v přehrávaném záznamu) | Sledování je omezené. Pomalu pohni iPadem nad zemí. |
| nedostupné | AR zatím nesleduje. Namiř na zem a chvíli počkej. |

Událost `ar_tracking` má navíc `reason_code` (kód z tabulky) a `shown_text` (zobrazená hláška).

**Vzdálená lokalita:** varování „Načtená lokalita je daleko od vaší polohy.“ je v horním panelu i při skrytém ovládání a nezávisí na stavu sledování. Lokalita je daleko, když je od čerstvého fixu GPS (do 3 s, přesnost do 50 m) dál než 2 km její počátek **nebo nejbližší zemní kontrolní bod**. Dřív se porovnával jen počátek, takže lokalita s počátkem pod 2 km, ale se všemi body dál, varování nedostala. Fix, který rozhodnout nemůže (starší než 3 s mezi aktualizacemi GPS nebo nepřesný), nechá poslední verdikt, takže varování mezi fixy nebliká.

Omezení fúze, přesný význam resetů a postup nezávislé kontroly při chůzi popisuje [fúze polohy a ověření v terénu](../../docs/research/fuze-polohy-gps-arkit.md). Výzkumné simulace nepředstavují měření této aplikace na iPadu.

### Kalibrace bez GPS

Slabá ani chybějící GPS kalibraci neblokuje. Karty bodů, **Zaměřit** a **Zamiř směr** jdou použít hned po importu lokality, stačí sledování `normal` (aplikace neměří, dokud běží jiné zaměření nebo přehrávání). Dva zemní body zaměřené kamerou spustí rigidní fit a zamknou zarovnání i bez jediného vzorku GPS nebo kompasu; pozdější GPS ani kompas zarovnání nepohnou. Značky a vrstvy se v AR objeví až po této kalibraci, protože bez GPS a kompasu není z čeho vykreslit přibližný odhad.

Dříve to v terénu nešlo: volba mezi **Zaměřit** a **Zamiř** brala vzdálenost k bodu i ze slabého nebo zastaralého fixu. Fix s chybou desítek metrů tak udělal ze všech karet **Zamiř**. Bez kompasu se směry jen ukládají, dokud jich není víc z různých směrů, a druhé klepnutí na stejný bod hlásilo, že směr už je uložen. Zemní zaměření, které GPS nepotřebuje, tak nebylo vůbec nabídnuto. Automatické přepínání je pryč (issue #100): karta má vždy **Zaměřit** i **Zamiř směr** a `PointCaptureMode.recommended` jen doporučí směr krátkým textem, a to pouze z použitelné polohy. Neúspěšný raycast doporučení nemění.

**Přesunout lokalitu sem** (test mimo skutečnou lokalitu) GPS a kompas potřebuje dál a při jejich chybě to řekne; samotné kalibraci to nevadí.

Diagnostika: každý pokus o zaměření zapisuje `capture_attempt` s fází přípravy GPS (`gps_phase`), hlášenou přesností (`gps_accuracy_m`), kvalitou polohy pro výběr bodů (`gps_selection_quality`), stavem filtru, sledováním, způsobem (`capture_mode`: vždy `ground`, směr zapisuje `bearing_sighting`), doporučením (`suggested_mode`: `ground` nebo `bearing`), tím, zda bod měl uložený směr (`had_bearing`), a důvodem blokace (`blocked_reason`: `busy`, `replaying`, `tracking_not_normal`, `point_not_selected` nebo `none`). Blokovaný pokus zapíše i `capture_result` s `outcome: blocked` a stejným důvodem. Směrové zaměření (`bearing_sighting`) a **Přesunout lokalitu sem** (`site_placement_attempt`) zapisují stejná pole GPS. Souřadnice se do těchto událostí nezapisují.


## Mapa s ortofotem a kontrolní body z leteckého snímku

Tlačítko **Map** v horní liště otevře mapu přes celou obrazovku (`App/MapView.swift`, `App/OrthophotoMapView.swift`, `App/MapContent.swift`). Kamera a AR sezení běží dál na pozadí; **Close** vrací do AR.

- **Podklad:** ortofoto ČÚZK (Ortofoto ČR, služba `ORTOFOTO_WM` ve Web Mercatoru EPSG:3857, dlaždice `https://ags.cuzk.gov.cz/arcgis1/rest/services/ORTOFOTO_WM/MapServer/tile/{z}/{y}/{x}`) přes `MKTileOverlay`, licence CC BY 4.0 s atribucí „© ČÚZK“ v rohu mapy. Přepínač **Orthophoto / Apple Maps** vrací běžnou mapu Apple. Dlaždice končí na úrovni přiblížení 20, proto je nejbližší přiblížení omezené.
- **Vrstvy:** obrys plochy průzkumu (konvexní obal všech načtených vrstev včetně rohů rastrů `quad_lonlat`, tyrkysová přerušovaná čára), volitelně izolinie (**Isolines**, barvy jako v AR), kontrolní body barevně podle σ (≤ 0,15 m zelená, ≤ 0,3 m žlutá, jinak šedá), zaměřené body s fajfkou (`FieldModel.sampledPoints`), vzdálené cíle se symbolem zaměřovače, poloha uživatele a tlačítko **Follow heading** pro sledování polohy se směrem.
- **Přesun lokality:** pokud `site.json` obsahuje `relocation` (také po **Place site here**), mapa ukazuje body i vrstvy po přesunu (`SitePackage.Relocation.apply`).
- **Výběr bodu:** klepnutí na bod zobrazí kartu se σ, stavem zaměření, poznámkou `note` a navigací od uživatele, např. „22 m, 40° right“ (doprava), „left“ (doleva), „straight ahead“ (rovně) nebo „behind you“ (za vámi). Bez kompasu karta uvádí skutečný azimut. Výpočet (vzdálenost po kouli, azimut, relativní směr, barva podle σ, obrys plochy) je v `HotspotCore/MapNavigation.swift` s testy.
- **Bez sítě:** dlaždice se nenačtou (prázdné pozadí), ale body, obrys, izolinie, poloha i navigace fungují dál, protože se počítají lokálně.

### Výběr kontrolního bodu na leteckém snímku

Kde nejsou katastrální ani geodetické body, lze bod vybrat přímo na ortofotu (roh chodníku, patka lampy, roh poklopu). Ortofoto má polohovou chybu kolem 0,2 m, s ručním výběrem se počítá σ = 0,3 m.

1. Na mapě s ortofotem dlouze podržte prst na ostrém prvku na zemi. Vznikne nový zemní bod `ORTHO-<n>` (`kind: ground`, `sigma: 0.3`, `note: "picked on orthophoto"`) se souřadnicemi v EPSG:3045. Při přesunuté lokalitě se uloží souřadnice před přesunem, takže se bod zobrazí přesně tam, kde byl vybrán.
2. Pokud už jsou nějaké body zaměřené, aplikace se nejdřív zeptá: úprava kontrolních bodů restartuje kalibraci a zaměřené vzorky se smažou. Doporučený postup je proto vybrat všechny body na mapě a teprve potom zaměřovat.
3. Na kartě bodu tlačítko **Sample <id> in AR** vybere bod a zavře mapu; v AR ho zaměřte tlačítkem **Sample <id>** v sekci Calibration stejně jako ostatní zemní body.
4. Body vybrané na ortofotu jde na kartě smazat tlačítkem **Delete** (s potvrzením). Body z původního `site.json` mapa nemaže.
5. Každá úprava se uloží do `Documents/site-edited.json` (původní `site.json` se nepřepisuje). Tlačítko **Export site.json** nabídne aktuální lokalitu přes share sheet, aby šla přiložit k výsledkům. Znovu ji načtete přes **Import → Site / calibration JSON**.

Úpravy jsou neměnné kopie: `SitePackage.adding`, `removing`, `pickedPoint` a `encodedJSON` v `HotspotCore/SiteEditing.swift` vracejí nový balíček a jsou pokryté testy (přidání, odebrání, jedinečné id, převod lat/lon → EPSG:3045 tam a zpět i s přesunem, shoda kódování se `SitePackage.load`). Do aplikace je přebírá jediná metoda `FieldModel.replaceSite`, která zachová načtené vrstvy. Během záznamu senzorů, kalibrace nebo přehrávání jsou úpravy zablokované.

### Veřejné kontrolní body do 50 m od iPadu (automaticky na zařízení)

iPad si sám podle aktuální GPS polohy hledá veřejně dohledatelné body v okolí, bez přípravy `site.json` na Macu (`App/NearbyControlPointService.swift`, výpočetní část `HotspotCore/NearbyControlPoints.swift`).

**Kdy a co se posílá.** Hledání běží, když je zapnutý přepínač **Look up public points within 50 m** na mapě (výchozí stav zapnuto, volba se pamatuje v `UserDefaults`) a aplikace má polohu s přesností 30 m nebo lepší. Polohu dodává živé AR sezení i otevřená mapa. Službám se neposílá přesná poloha: střed dotazu se zaokrouhlí na mřížku 0,0002° × 0,0003° (asi 22 × 21 m) a dotaz má poloměr 100 m. Aplikace to na mapě trvale uvádí a v textu oprávnění k poloze (`Info.plist`). Výsledky drží jen v paměti, používá `URLSessionConfiguration.ephemeral` bez diskové cache a nic nezapisuje do logu ani souboru. Vypnutím přepínače se rozběhnutý dotaz zruší.

**Kdy se dotazuje znovu.** Výsledek dotazu pokrývá 50m okruh, dokud se uživatel od zaokrouhleného středu nevzdálí asi o 35 m (`NearbyCache.queryRadius − 50 m − zaokrouhlení`) a dokud není starší 30 minut. Mezi dvěma automatickými dotazy je nejméně 20 s, po selhání 60 s; tlačítko **Refresh** obejde cache, ale ne častěji než po 5 s. Najednou běží nejvýš jeden dotaz; Overpass servery se zkoušejí postupně, ne paralelně. Starší a neúplné výsledky zůstávají v paměti a bez sítě se dál zobrazují (filtrované na aktuální polohu); stav na mapě uvádí, který zdroj selhal a proč (bez sítě, timeout, přetížený server…).

**Zdroje skutečně dotazované z iPadu:**

| Zdroj | Dotaz | σ v aplikaci |
| --- | --- | --- |
| ČÚZK BodovaPole: PPBP (vrstva 42), ZPBP (18), ZhB (38) | ArcGIS REST `query` s `geometryType=esriGeometryPoint`, `inSR=4326`, `distance=100`, `outSR=4326`, `datumTransformation=1623`; pole podle vrstvy (`CISLO`, `CISLO_KU`/`ZTLTL`, `PRESNOST`, `GEODETICKE_UDAJE`, `NAZEV_KU`) | √(σ značky² + 1 m²): PPBP třída 3 → 1,01 m, ZPBP/ZhB → 1,00 m |
| OpenStreetMap přes Overpass API (`overpass-api.de`, záložně `overpass.private.coffee`, `maps.mail.ru`) | uzly `man_made=survey_point`, `manhole=*`, `emergency=fire_hydrant`, `highway=street_lamp`, `power=pole/tower`, `historic=boundary_stone/wayside_cross` v okruhu 100 m | 3 m (odhad, OSM uvádí přesnost jen výjimečně) |
| ČÚZK katastr: lomové body (tabulka `SOBR` výměnného formátu VFK) | kód katastrálního území z RUIAN (vrstva 7), pak stažení `services.cuzk.gov.cz/vfk/stavy/<RRRRMM01>/<kód>.zip` (asi 5 MB), rozbalení po částech a výběr bodů do 100 m; stejný zdroj a stejná id (`KN-<k. ú.>-<číslo>`) jako Python krok | σ podle kódu kvality 3 / 4 / 5 = 0,14 / 0,26 / 0,50 m, k tomu 1 m za převod S-JTSK → ETRS89 (celkem 1,01 / 1,03 / 1,12 m); body s horším nebo prázdným kódem se nenabízejí |

**Transformace a přesnost.** Body ČÚZK jsou v S-JTSK (EPSG:5514). Na iPadu není PROJ ani opravná tabulka S-JTSK/05, proto souřadnice převádí server ČÚZK Helmertovou transformací EPSG 1623 „S-JTSK to ETRS89 (1)“ s udávanou přesností 1 m; tu vyžadujeme výslovně parametrem `datumTransformation`. Ověřeno 5. 12. 2026 na bodu PPBP 727181-963: výstup serveru se shoduje s `pyproj` (stejná transformace) na < 1 cm a od přesné transformace s opravnou tabulkou (0,035 m) se liší o 0,11 m. Do σ bodu se přesto započítává celý 1 m, takže body ČÚZK z iPadu mají σ ≈ 1 m (na mapě šedé), zatímco body z Python kroku `controlpoints` s opravnou tabulkou mají centimetry. Zeměpisné souřadnice se pak převádějí do EPSG:3045 stejnou projekcí jako zbytek aplikace (`Projection.utm33`, test proti `pyproj` na 1 cm). OSM data jsou ve WGS 84; rozdíl proti ETRS89 (asi 0,9 m v roce 2026) je v σ 3 m zahrnutý. Body OSM jsou dobrovolnická data, karta na to výslovně upozorňuje a výpis řadí body ČÚZK vždy před OSM.

**Výběr 50 m.** `NearbySelection.within` počítá skutečnou vzdálenost po kouli od polohy GPS (ne obdélník): bod 45 m severně a 45 m východně (63,6 m) se nezobrazí. Okruh se měří od GPS polohy s chybou několika metrů, proto jsou body blízko hranice nejisté. Aplikace nezaručuje, že se v okruhu nějaký bod najde; prázdný stav to vysvětlí a nabídne alternativy (popojít, dlouhý stisk na ortofotu, vzdálený cíl).

**Postup v terénu.**

1. Otevřete **Map**. Mapa se otevře na vaší poloze (`MapInitialFocus`: poloha iPadu, jinak bod vybraný ke kalibraci, jinak celá lokalita). Přijde-li první poloha až po otevření, mapa se na ni přesune, pokud jste s ní mezitím sami nepohnuli. Modrý přerušovaný kruh ukazuje 50 m kolem vaší polohy, **Center on me** mapu vrátí na vaši polohu. Modré značky s trojúhelníkem jsou body ČÚZK, fialové s otazníkem body OSM. Dokud žádný bod nevyberete, vlevo dole je seznam nejbližších bodů se vzdáleností.
2. Klepnutím na bod se ukáže karta: lidský název, zdroj, σ, identifikátor v rozbalovacím řádku **Details**, navigace („12 m, 30° right“), poznámka a odkaz na **Description sheet** (místopis ČÚZK) nebo uzel OSM.
3. **Use for calibration** přidá bod do lokality jako zemní kontrolní bod (`SitePackage.registryPoint`): identifikátor shodný s Python krokem (`PPBP-<k.ú.>-<číslo>`, `ZPBP-<ZTLTL>-<číslo>`, `OSM-<id uzlu>`), σ včetně transformace a poznámka začínající „Added on iPad from …“. Bod, který už v lokalitě je, se znovu nepřidá. Jsou-li již nějaké body zaměřené, aplikace se nejdřív zeptá, protože úprava bodů restartuje kalibraci; síťové obnovení samo kalibraci ani záznam nikdy neresetuje. Během záznamu, kalibrace a přehrávání je přidání zablokované.
4. Dojděte k bodu podle karty a místopisu, na kartě bodu stiskněte **Sample <název> in AR**, v AR namiřte zaměřovač na značku a v sekci Calibration stiskněte **Sample**. Body přidané z registru jde na mapě smazat stejně jako body z ortofota.

**Lokalita a radiační data se nepřesouvají.** Přidání bodu nemění `origin` ani `relocation` (`hasSamePlacement` zůstává pravda) a vrstvy zůstávají, kde byly. Bod drží svou skutečnou polohu; u přesunuté lokality (**Place site here**) se uloží souřadnice před přesunem, takže se zobrazí na skutečném místě, a karta upozorní, že vrstvy jsou zobrazené v přesunuté poloze. Bod dál než 10 km od (případně přesunutého) počátku lokality aplikace odmítne s vysvětlením, že radiační vrstvy zůstávají na místě měření a kalibrace u vás by je nepřinesla.

**Omezení:** na fyzickém iPadu zatím neověřeno (ověřeny jsou živé dotazy na ČÚZK a Overpass z Macu stejným kódem, nativní build a unit testy). Body ČÚZK z iPadu mají kvůli Helmertově transformaci σ ≈ 1 m, tedy hůř než body z Python kroku; přesnější cesta je dál `python -m hotspots --steps controlpoints` s opravnou tabulkou. Lomové body katastru (VFK) se stahují jako celý soubor k. ú. (asi 5 MB, rozbalený 40 MB, zpracuje se po částech a nic se neukládá); při výpadku služby zbývající zdroje fungují dál. Katastr nerozlišuje roh budovy od plotu nebo zdi, v seznamu je proto „Katastr – roh budovy / lomový bod (kód kvality X)“ a zaměřuje se pata zdi na zemi, ne okraj střechy. Rohy budov z OSM a automatické rozpoznání z ortofota se nepoužívají. Přítomnost bodu v databázi neznamená, že je v terénu vidět; ověřte místopis. Karty přidaných bodů ukazují zdroj a odkaz jen do restartu aplikace (poznámka se zdrojem zůstává uložena v lokalitě).

## Záznam senzorů a offline přehrávání

- **Záznam senzorů** spustí záznam do souboru `sensors-<UUID>.jsonl` (JSON Lines) z čistého stavu filtru a resetovaného AR sezení. Export je možný přes **Sdílet záznam** (`ShareLink`).
- **Upozornění na soukromí:** záznam neobsahuje kamerové snímky, ale **obsahuje přesné souřadnice polohy (GPS)**. Sdílejte ho pouze vědomě.
- Maximální velikost záznamu je **32 MiB** (`32 * 1024 * 1024` bajtů). Opožděné dodání GPS/kompasu se ukládá s tolerancí zpoždění do **3,0 s** za posledním časovým razítkem bez přeuspořádávání a s volitelným `arPose.yaw` (`null` při velkém náklonu).
- **Import → Sensor recording JSONL** přehraje záznam **offline** (zastaví živou kameru i polohu); návrat do živého režimu je tlačítkem **Nový běh**.
- **Vrstvy z manifestu:** nahrávat lze i s načtenými analytickými vrstvami. První řádek (`context`) má navíc volitelný klíč `layers`: polygony (dávkové izolinie i nuklidové obrysy) včetně metadat jsou uložené přímo, v rovině lokality před přesunem. PNG rastry se do záznamu nevkládají, uloží se jejich rohy, cesta v rámci složky výsledků, velikost a SHA-256 (`RecordedLayers.swift`, `ContentHash.swift`). Při přehrání aplikace hledá rastr v zapamatovaných složkách výsledků a použije ho jen při shodě otisku. Chybějící nebo změněný rastr vynechá a zaznamená varování; polygony se přehrají vždy. Rastr bez známé cesty se při startu záznamu vynechá s upozorněním v diagnostice.
- **Zpětná kompatibilita:** verze kontextu zůstává 1. Záznam bez analytických vrstev je stejný jako dříve (klíč `layers` chybí) a starší čtečky klíč `layers` ignorují. Staré záznamy se přehrají beze změny; pokrývají to testy `oldFormatRecordingStillDecodes` a `olderReadersIgnoreRecordedManifestLayers` v `app/HotspotAR/Support`.

### Přesnost kalibrace ze záznamu: `hotspot-replay`

Nástroj pro Mac (bez iPadu a bez Xcode UI) přehraje záznam `sensors-*.jsonl` stejným kódem jako aplikace (`FieldAlignmentSession`, `GeoAlignFilter`, `RenderSmoother`) a spočítá, jak přesně seděla kalibrace. Z kořene repozitáře:

```sh
swift run --package-path app/HotspotAR/Support hotspot-replay sensors-XXXX.jsonl
swift run --package-path app/HotspotAR/Support hotspot-replay sensors-XXXX.jsonl --check C --csv replay-out --json replay-out/report.json
```

- Bez přepínačů vypíše souhrn (počet záznamů, resety AR sezení, výsledné natočení θ, σ polohy a natočení, největší zpoždění vyhlazení) a **tabulku kontrolních bodů**.
- `--check <id>` (lze opakovat) zaměření daného zemního bodu **nepředá filtru** a použije ho jako nezávislý kontrolní bod. Tak lze i dodatečně zjistit, jak přesně by vyšel třetí bod, který byl při kalibraci použit.
- `--csv <složka>` zapíše `timeseries.csv` (čas, θ, poloha uživatele v mapě, σ, zobrazené vyhlazené zarovnání a jeho odstup od filtru) a `control-points.csv`. `--json <soubor>` zapíše celý report (`-` = standardní výstup). `--interval <s>` zředí řádky časové řady z AR poloh.
- Souřadnice `east_m`, `north_m` jsou metry od počátku lokality (po případném přesunu `relocation`). Každý reset AR sezení začíná nový segment; AR souřadnice z různých segmentů se nesrovnávají.

Sloupce tabulky kontrolních bodů (metry):

| Sloupec | Význam |
| --- | --- |
| `error_before` | Chyba zarovnání v místě zaměření těsně **před** tímto zaměřením. U kontrolního bodu (`--check`) je to nezávislá chyba. |
| `sigma_before` | Nejistota polohy (1σ), kterou filtr v tom místě tehdy udával. Srovnejte s `error_before`. |
| `fit_residual` | Reziduum fitu hned po zaměření, stejné jako v aplikaci. **Není** to nezávislá přesnost. |
| `marker_error` | Vzdálenost mezi zaměřeným místem a značkou bodu podle výsledného filtru na konci segmentu. |
| `shown_error` | Totéž pro vyhlazený překryv na konci segmentu. |
| `leave_one_out` | Chyba v bodě podle rigidního fitu ostatních bodů segmentu (aspoň dvou), tedy nezávislý odhad i bez `--check`. |

Knihovna je v `Support/Sources/HotspotReplay` (dekódování, přehrání, výstupy), spustitelný cíl `Support/Sources/hotspot-replay` je jen tenké CLI. Záznam se čte tolerantně: neznámá pole se ignorují a neznámé druhy řádků se přeskočí a spočítají, takže nástroj zvládne i záznamy z novější verze aplikace. Testy (`Support/Tests/HotspotReplayTests`) generují syntetické záznamy se známou pravdou; **skutečné záznamy obsahují přesnou polohu a do repozitáře nepatří**.

## Paměť a výkon v terénu

Po hlášení zpomalení v terénu ([issue #19](https://github.com/HackFJFI-2026/strazci-mesicniho-svitu/issues/19)) jsme staticky prošli životní cyklus AR sezení, textur, úloh a cache a omezili konkrétní zdroje spotřeby. **Únik paměti nebyl prokázán ani vyvrácen:** fyzický iPad ani Instruments při úpravě nebyly k dispozici. Přesný postup měření je v popisu PR #24.

Testovatelná logika je v `Support/Sources/HotspotSupport/RasterTextureBudget.swift`, `RasterImageDecoder.swift` a `OverlayGeometry.swift` (testy `RasterTextureBudgetTests.swift`). Omezení cache je v `HotspotCore/NearbyControlPoints.swift` (testy `NearbyControlPointsTests.swift`). Aplikace je napojuje v `OverlayRenderer.swift`, `GroundTexture.swift`, `LayerImport.swift`, `NearbyControlPointService.swift`, `SensorControllers.swift` a ve dvou řádcích `FieldModel.activate/deactivate`.

- **ARKit zapíná jen to, co aplikace používá.** `ARSessionController.start` nastavuje world tracking, gravitaci a detekci vodorovných rovin. Rekonstrukce sítě (`sceneReconstruction = .mesh`) zůstává vypnutá. `sceneDepth` běžně neběží; volba **LiDAR při zaměření** (na podporovaném zařízení ve výchozím stavu zapnutá) jej zapíná pouze na dobu zaměření zemního bodu. Ostatní odhady země dál používají raycast na roviny (`existingPlaneGeometry`, `existingPlaneInfinite`, `estimatedPlane`). Hloubkové mapy přidávají paměťové buffery; jejich skutečný dopad a uvolnění po zaměření je nutné změřit na zařízení.
- **Rozpočet dekódovaných textur.** `RasterTextureBudget` (balíček `Support`) dovolí všem rastrům dohromady nejvýš 8 Mpx (asi 32 MiB jako RGBA8 před mipmapami) a jednomu rastru nejvýš 2048 px na delší straně. Při N rastrech je delší strana nejvýš √(8 Mpx / N), takže součet zůstane v rozpočtu bez ohledu na počet vrstev. Dřív se každé PNG dekódovalo v plné velikosti; jeden obraz 4096 × 4096 sám zabíral asi 64 MiB.
- **Dekódování mimo hlavní vlákno.** `RasterImageDecoder` je actor: PNG zmenší už při dekódování (`CGImageSourceCreateThumbnailAtIndex` s `kCGImageSourceThumbnailMaxPixelSize`), takže bitmapa v plné velikosti nikdy nevznikne, a dekóduje vždy jen jeden rastr najednou. `GroundTexture` pak vytvoří texturu asynchronním `TextureResource(image:options:)`. Import kontroluje rozměry PNG jen z hlavičky (`RasterImageDecoder.pixelSize`), bez dekódování.
- **Zrušení a uvolnění.** `OverlayRenderer` načítá textury v jedné úloze s číslem generace. Nový import, **Clear all layers** nebo přechod aplikace na pozadí (`FieldModel.deactivate` → `renderer.suspend()`) úlohu zruší a pozdní výsledek se zahodí. Po návratu (`activate` → `resume`) se dočtou jen chybějící rastry. Při novém načtení se zahodí všechny staré entity, takže se uvolní i jejich meshe, materiály a textury. Opakované načtení stejné kolekce nic nepřestavuje.
- **Výstražný pás bez generování nových zdrojů.** `WarningBand` (v `OverlayGeometry.swift`) si pro každou vrstvu jednou uloží body hranice a jednotkové odsazení. Při změně poloměru se jen přepočítají polohy vrcholů a zapíšou do existující mesh přes `MeshResource.replace(with:)`. Počet vrcholů ani entit se nemění (jedna entita na vrstvu). Test ověřuje, že výsledek je pro každý poloměr totožný s původním `boundaryBand`. Obrysy izolinií sdílejí jednu jednotkovou kvádrovou mesh (škálovanou pro každý úsek) a jeden materiál na vrstvu. Dřív měl každý úsek vlastní mesh. Průhlednost a viditelnost se nastavují jen při skutečné změně, ne každý snímek.
- **Ohraničené cache a síť.** `NearbyCache` drží nejvýš 16 oblastí a v každé nejvýš 512 kandidátů. Nový výsledek pro stejný střed nahradí starý, místo aby přibyl další záznam. `NearbyControlPointService.suspend()` při přechodu na pozadí zruší běžící dotaz a do návratu ignoruje polohy. Při uvolnění služby se zruší i její `URLSession`.

## LiDAR při zaměření

V sekci **Body**, hned nad kartami bodů, je přepínač **LiDAR při zaměření (do 5 m)**. Na iPadu s podporou `sceneDepth` (`ARWorldTrackingConfiguration.supportsFrameSemantics(.sceneDepth)`) je ve výchozím stavu **zapnutý**, protože ve tmě je LiDAR jediný zdroj, který měří bez světla. Výchozí hodnota se jen registruje (`UserDefaults.register`), takže volba, kterou uživatel jednou změnil, se pamatuje a nepřepíše; logika je v `CaptureDepthPreference` (HotspotSupport) a má testy. Na zařízení bez LiDARu (a v simulátoru) je přepínač zakázaný s větou „Toto zařízení nemá LiDAR.“ Úvodní událost běhu (`app_launch`, `ar_reset`) zapisuje `capture_depth_enabled` a `capture_depth_supported`. Paměť během zaměření sleduje událost `memory_footprint`. Na iPadu Pro s podporou `sceneDepth` dočasně zapne hloubku pouze při zaměření zemního bodu; při dokončení, chybě, zrušení, přerušení kamery, odchodu do pozadí i novém běhu ji vypne. Přepnutí konfigurace neresetuje tracking ani anchory. Směrová zaměření a průběžný odhad podlahy se nemění. Na nepodporovaném zařízení a v simulátoru se použijí původní roviny.

Každý ze sedmi pokusů mapuje zaměřovač přes inverzní transformaci zobrazení aktuálního snímku do hloubkové mapy. Použije medián z okolí 5 × 5 pixelů, pouze s vysokou confidence (alespoň 18 z 25 pixelů). Odmítne hloubkový skok větší než 8 cm nebo 3 % mediánu, podle toho, co je větší, například na hraně sloupu. Bod musí být pod kamerou, do vzdálenosti 5 m a tracking musí být `normal`. Jinak se vzorek vezme z raycastu na vodorovné roviny. Celý pokus ale používá jen jeden zdroj, viz [Robustní zaměření kamerou](#robustní-zaměření-kamerou). LiDAR může zachytit i jiný povrch než zem, proto vždy miřte na skutečnou značku a výsledek ověřte nezávislým bodem.

**Experiment zatím nebyl otestován na fyzickém iPadu.** Aktivní LiDAR nepotřebuje světlo pro měření hloubky, ale ARKit stále potřebuje vizuální tracking. Baterka pomáhá kameře sledovat texturu země, nikoli samotnému LiDARu. V úplné tmě nemusí být tracking `normal` a zaměření pak není dostupné. Funkce neslibuje geodetickou přesnost.

Ověření na iPadu a měření paměti:

1. Po čisté instalaci ověřte, že je přepínač v sekci **Body** zapnutý a v `app_launch` je `capture_depth_enabled: true`. Vypněte ho, restartujte aplikaci a ověřte, že zůstal vypnutý (volba uživatele se nepřepíše). S vypnutou volbou zaměřte stejnou značku ve dne i pod lampou a zkontrolujte chování rovin.
2. Ve vzdálenosti přibližně 1 až 5 m opakujte zaměření s baterkou i bez ní. V místních `Documents/Diagnostics` ověřte zdroje a důvody fallbacku. Zkuste okraj sloupu, nekvalitní hloubku a vzdálenost přes 5 m; očekávejte přechod na roviny, nikoli přijetí smíchané hloubky.
3. Během zaměření přepněte aplikaci do pozadí, přerušte kameru a spusťte nový běh. V debuggeru ověřte, že `ARSession.configuration.frameSemantics` po každé cestě neobsahuje `.sceneDepth`, tracking se při běžném zaměření neresetuje a staré anchory zůstávají. Na simulátoru ověřte bezpečný fallback bez LiDARu.
4. Připojte iPad k Xcode a Instruments (Allocations a VM Tracker), případně sledujte Memory v Debug Navigator. Se stejnými vrstvami zaznamenejte klidovou paměť s vypnutou volbou, maximum během zaměření a ustálenou hodnotu po něm. Opakujte alespoň 20 zaměření se zapnutou volbou a cykly pozadí/návrat. Sledujte rostoucí základní spotřebu, držené ARFrame/CVPixelBuffer a varování paměti. Samotné vypnutí sémantiky nemusí okamžitě snížit rezidentní paměť kvůli cache ARKit; rozhoduje stabilní trend a absence hromadění. Skutečné hodnoty teprve doplňte z měření, syntetické testy ani CI je nepotvrzují.

## Ověřené příkazy a známá omezení

Z kořene repozitáře na Macu s Xcode:

```sh
swift test --package-path app/HotspotCore
swift test --package-path app/HotspotAR/Support
xcodebuild -project app/HotspotAR/HotspotAR.xcodeproj -scheme HotspotAR -configuration Debug -destination 'generic/platform=iOS Simulator' -derivedDataPath .cache/HotspotAR-sim CODE_SIGNING_ALLOWED=NO build
xcodebuild -project app/HotspotAR/HotspotAR.xcodeproj -scheme HotspotAR -configuration Debug -destination 'generic/platform=iOS' -derivedDataPath .cache/HotspotAR-ios CODE_SIGNING_ALLOWED=NO build
```

Workflow `.github/workflows/ipad-checks.yml` spouští oba Swift balíčky a nepodepsaná sestavení pro iOS Simulator i zařízení na macOS. Kontroluje také shodu verze sestavené aplikace s `MARKETING_VERSION`. Aktuální verze je 0.1.32 (2); podepisovací tým si každý vývojář nastavuje lokálně v Xcode. CI neověřuje vzhled ani přesnost na fyzickém zařízení.

**Omezení aktuální verze:**
- Aplikace používá lokální aproximaci roviny země z ARKit raycastu; **neobsahuje** 3D model terénu (DMR) ani stolní (tabletop) náhled; ortofoto je jen v 2D mapě (**Map**), ne v AR. Dávkový a nuklidový rastr už načítá jako PNG, ne jako výškový terén. Volitelné výřezy ortofota jsou součástí karet kontrolních bodů.
- Analytický import podporuje jen schéma manifestu 1 a okolí UTM 33N (6–24° východně, 0–84° severně); rozsah vrstvy musí zůstat do 10 km od počátku. Mapa s ortofotem kreslí nuklidové obrysy zatím jednotně fialově; barvy podle nuklidu a legenda platí pro AR a seznam vrstev. Mezi spuštěními se obnoví pouze lokalita s referenčními body. Vrstvy a karty ze složek výsledků je nutné znovu importovat; kalibrace se neukládá.
- Kód `HotspotCore` a `HotspotAR` nevychází z odstraněného `prototype/`.
- Dne 5. 12. kolem 00:14 Europe/Prague bylo ověřeno podepsané sestavení, instalace aktualizace bez odinstalování a úspěšné spuštění na fyzickém iPadu Pro 11″ (3. generace). Po instalaci zůstaly všechny tři senzorové záznamy zachovány. Kontrola vzhledu AR člověkem na zařízení, chůze s touto verzí a absolutní přesnost proti nezávislým bodům zatím ověřeny nejsou.
- Nový záznam z 00:03 obsahuje kompas s nahlášenou nejistotou přibližně 36°. Filtr podle stávajícího limitu 25° správně odmítne azimut a bez kontrolních bodů se neinicializuje; aplikace nyní tento důvod zobrazuje. Limit nebyl uvolněn kvůli demonstraci.
- Výstražný pás má konzervativní čtvercové spoje rohů a poloměr zaokrouhlený nahoru po 0,25 m. Výplně, pásy a obrysy jsou v oddělených výškových pásmech. Pás používá jednu mesh na vrstvu a při změně poloměru jen přepíše její vrcholy (viz [Paměť a výkon v terénu](#paměť-a-výkon-v-terénu)). Výkon RealityKit ani paměť na fyzickém zařízení zatím nebyly změřené.
- Plynulost scrollování panelu (#20) je zatím ošetřená jen podle statické analýzy aktualizačních cest; měření na zařízení chybí. Rezerva v telemetrii je počítaná nad obdélníkem kolem vrstev, takže u protáhlých nebo šikmých ploch může být větší než nad skutečnými hranicemi.

Izolinie na mapě zachovávají vnitřní otvory polygonů. Navigace nepoužívá polohu starší než 15 sekund; při chybě nebo odebrání oprávnění se poslední poloha a směr vymažou. Přípravu geometrie mapy ověřují testy `SurveyMapContentTests` v `HotspotCore`.


## Místní diagnostika terénního testu

Od verze 0.1.9 běží diagnostika automaticky, nezávisle na tlačítku **Záznam senzorů**. Každé spuštění a reset AR založí soubor `Documents/Diagnostics/diag-<UTC čas>-<UUID>-<část>.jsonl`. Soubory mají nejvýše 2 MiB, uchovává se posledních 20 a nepřidávají se do zálohy iCloudu. Po dosažení limitu se zapíše `log_limit` a zápis pokračuje v další části s událostí `log_continued`, stejným `run_id` a metadaty běhu. Vazby mezi spouštěcí událostí a uloženým médiem tak zůstávají dostupné i při dlouhém běhu; stále platí limit 20 souborů. Plný nebo nedostupný disk zápis vypne bez pádu aplikace. Fronta má nejvýše 256 čekajících událostí, při zahlcení další zahodí.

Každý řádek je objekt JSON s klíči `timestamp` (ISO 8601 UTC s milisekundami), `run_id` (UUID běhu), `event` (druh události) a `fields` (slovník textových hodnot, čísla v jednotkách uvedených v názvu klíče). Události zahrnují `app_launch` / `ar_reset` s verzí a obsahem `Documents/BUILD.txt`, je-li dostupný, `status`, `quality`, `user_error`, `capture_attempt`, `capture_raycast`, `capture_result`, `calibration_residual`, `calibration_result`, `alignment`, `overlay`, `gnss`, `heading`, `ar_tracking`, `world_mapping`, `gps_preparation`, `point_details`, `point_metadata`, `point_distance`, `map_center`, `thermal_state` a `memory_warning`. Zdroje zaměření jsou `depth`, `plane_existing`, `plane_infinite` a `plane_estimated`; rekonstrukce sítě se nepoužívá. Experimentální LiDAR přidává `capture_depth_sample` pro jednotlivé pokusy a `capture_depth_result` pro celé zaměření, spojené přes `capture_id`. Obsahují zdroj (`depth` či `plane`, při nulovém počtu pokusů `none`), podíl platných pixelů, průměrnou úroveň confidence (0 až 2), axiální hloubku `depth_distance_m` a důvod přechodu na roviny. Souhrn uvádí průměry přes pokusy a dostupné hloubky; nezapisují se do něj souřadnice ani obsah hloubkových map. Zarovnání a rezerva se ukládají nejvýše jednou za sekundu, změny stavu při změně.

**Soukromí:** diagnostika může obsahovat přesnou polohu, názvy a poznámky bodů. Aplikace ji nikam neodesílá a nevypisuje ji do veřejných systémových logů. Na iPadu ji najdete v **Soubory → Na mém iPadu → Nuclei GO → Diagnostics**. Na spárovaném Macu ji lze vyzvednout z kontejneru aplikace přes Xcode (**Devices and Simulators → iPad → Nuclei GO → Download Container**) nebo nástrojem `xcrun devicectl device copy from` ze složky `Documents/Diagnostics/`. Vedle ní stáhněte `Documents/BUILD.txt` a potřebné `sensors-*.jsonl`. Sdílejte je pouze vědomě s týmem, který test vyhodnocuje; do Gitu nepatří.

### Automatické snímky a krátké klipy obrazovky

Pokud v sekci **Data a nastavení** zapnete přepínač **Záznam snímků a klipů**, ukládá aplikace během živého AR sama obrazový záznam do `Documents/Diagnostics/Media/`. Terénní test pak jde vyhodnotit i bez ručního nahrávání obrazovky. **Výchozí stav je vypnuto**, protože kamera může zachytit kolemjdoucí; zapínejte ho vědomě jen pro terénní test. Implementace: `App/FieldMediaCapture.swift` (ukládání) a `HotspotSupport/FieldMediaPolicy.swift` (kdy ukládat, testy `FieldMediaPolicyTests`). `DiagnosticsLog` předává každou zapsanou událost pozorovateli, takže snímky reagují přesně na tytéž události, které jsou v JSONL.

- **Snímky** `snap-<UTC čas>-<důvod>.jpg` vznikají přes `ARView.snapshot`, tedy kamera se značkami a vrstvami, ale bez panelů SwiftUI. Delší strana má nejvýše 1600 px a JPEG kvalitu 0,7. Pravidelně se ukládají každých 20 s. Navíc se uloží po každém `capture_result`, `bearing_sighting`, `calibration_check`, `user_error`, `overlay_snap` a po `ar_tracking` jiném než `normal`. Ukládají se i po `alignment_update` s posunem od 0,5 m. Posuny nad 1 km se přeskakují, protože jde o první GPS fix, nikoli o viditelný skok. Posuny z GPS (`trigger` začíná `gps`) před zamčením kalibrace (`control_point_locked` není `true`) se také přeskakují: překryv tehdy GPS sleduje záměrně a hýbe se každých pár sekund. V terénním testu 5. 12. tak vzniklo 91 téměř stejných snímků `jump_gps` za 90 s. Tyto úseky pokrývají pravidelné snímky. Mezi dvěma snímky jsou nejméně 3 s.
- **Klipy** `clip-<UTC čas>-<důvod>.mp4` dlouhé 15 s zachycují celou obrazovku aplikace včetně panelů a bez zvuku. Používá se ReplayKit `startClipBuffering` / `exportClip`: posledních několik sekund se drží jen v paměti a na disk se zapíší až při exportu. Export proběhne 5 s po události, takže klip ukazuje asi 10 s před ní a 5 s po ní. Klip vznikne po odmítnutém zaměření, odmítnutém `Zamiř`, kalibraci odmítnuté kontrolou konzistence, `user_error` a posunu zarovnání od 1 m. Pravidelně vzniká první klip 60 s po startu a další každých 5 min. Mezi dvěma klipy je nejméně 45 s.
- **Svolení:** při startu živého AR se iPadOS zeptá, zda smí aplikace nahrávat obrazovku. Svolení platí jen omezenou dobu, proto se otázka může po návratu do aplikace opakovat. Při odmítnutí se zapíše `media_clip_unavailable` a snímky se ukládají dál.
- **Diagnostické události:** `media_snapshot` a `media_clip` obsahují `file` a `reason`. Selhání se zapisuje jako `media_clip_failed` a obsahuje `code`. Podle `file` se snímek spáruje s událostí ve stejném JSONL.
- **Limity:** složka `Media` má nejvýše 600 MiB a nejstarší soubory se mažou jako první. Orientačně to jsou stovky MiB za hodinu, takže se vejde zhruba několik hodin testu. Soubory se nezálohují do iCloudu a mají ochranu `completeUntilFirstUserAuthentication`.
- **Zapnutí a vypnutí:** přepínač **Záznam snímků a klipů** ukládá stav do `UserDefaults` pod klíčem `fieldMediaCapture` (výchozí `false`). Dokud je záznam zapnutý, ukazuje panel v kameře červený štítek **Ukládám snímky a klipy do iPadu**. Vypnutí za běhu hned zastaví bufferování klipů (`stopClipBuffering`) i pravidelné snímky. Každá změna se zapíše jako `media_capture_setting`.
- **Přehrávání a nový běh:** načtení záznamu senzorů k přehrání záznam médií zastaví. **Nový běh** ho znovu spustí, pokud je přepínač zapnutý, i když se zapnul až během přehrávání. Každé spuštění a zastavení dostane nové číslo relace; klip čekající na export se po `stop()` zahodí a nikdy se neuloží do další relace. Další klip se nespustí, dokud ReplayKit nedokončí zápis předchozího, ani po rychlém vypnutí a zapnutí záznamu.
- **Teplota:** když iPad hlásí `thermal_state` serious nebo critical, klipy se pozastaví (`media_clip_paused`) a po ochlazení se obnoví (`media_clip_resumed`). Snímky běží dál. Spotřebu paměti během dlouhého běhu ukazuje událost `memory_footprint` (viz níže).
- **Stažení:** `scripts/ipad_pull_diagnostics.sh` kopíruje celou složku `Diagnostics` včetně `Media` a v souhrnu vypíše počty snímků a klipů (`media_snapshots`, `media_clips` v `summary.json`).
- **Offline HTML report:** po stažení spusťte z kořene repozitáře následující příkazy a v `DIAG` nahraďte časovou značku skutečnou složkou snímku. Xcode ani iPad už k vytvoření reportu nejsou potřeba.
  ```sh
  DIAG=".cache/ipad-diagnostics/<UTC-timestamp>/Documents/Diagnostics"
  python3 scripts/ipad_diagnostics.py report "$DIAG"
  open "$DIAG/media-report.html"
  ```
  Příkaz `report` zapíše jediný soubor `media-report.html` přímo do zvolené složky `Diagnostics`. Statická stránka nepoužívá JavaScript, síť ani externí písma a média otevírá relativní cestou `Media/…`, takže složku lze prohlížet offline. Běhy jsou seskupené podle `run_id` i přes pokračovací `diag-*.jsonl` soubory. U každého snímku a klipu je jeho čas, `reason`, nejbližší předchozí relevantní událost nejvýše 10 s stará a její bezpečná pole (`outcome`, `decision`, `reason`, `delta` a další užitečné stavové údaje). Horní souhrn počítá média podle důvodu a vypíše události bez dostupného souboru i soubory bez události; prořezaná média proto nezabrání prohlédnutí zbytku. Běh bez médií je označený s poznámkou, že přepínač **Záznam snímků a klipů** byl pravděpodobně vypnutý. Nedokončené či nečitelné JSONL řádky report přeskočí a jejich počet uvede.

  Textové podrobnosti událostí procházejí povoleným seznamem: report nezobrazuje zeměpisnou šířku a délku, souřadnice, názvy bodů, `point_id` ani OSM identifikátory. Samotné snímky a videa se neupravují, takže stále ukazují to, co bylo na obrazovce iPadu.
- **Soukromí:** snímky a klipy ukazují okolí, polohu bodů a případně lidi v záběru. Nikam se neodesílají; sdílejte je jen vědomě s týmem a nedávejte je do Gitu, issues ani PR.
- **Omezení:** neověřeno na fyzickém iPadu. Zatím se neví, jak ReplayKit bufferování zatíží výkon a teplotu během dlouhého testu a zda se kamera ARKitu v klipu vždy zobrazí. V simulátoru ReplayKit ani kamera nefungují.

### Měření paměti v diagnostice (`memory_footprint`)

Pro vyhodnocení spotřeby paměti v terénu (issue #19) zapisuje aplikace do `Documents/Diagnostics` událost `memory_footprint` při aktivaci běhu, po resetu AR, přibližně každých **30 s** během aktivního používání (včetně otevřené mapy a přehrávání) a okamžitě při každém systémovém `memory_warning`. Při přechodu aplikace na pozadí se časovač zastaví. Událost neobsahuje polohu ani osobní údaje. Pole události:

- `trigger`: `periodic` (pravidelný 30s vzorek nebo počáteční stav běhu) nebo `memory_warning` (reakce na varování systému).
- `phys_footprint_bytes` a `phys_footprint_mib`: fyzická paměťová stopa procesu z `task_vm_info.phys_footprint` (odpovídá účtování iOS Jetsam a ukazateli v Xcode; `unavailable`, pokud dotaz selže).
- `resident_bytes`: rezidentní velikost procesu z `task_vm_info.resident_size` (nebo `unavailable`).
- `thermal_state`: aktuální `ProcessInfo.ThermalState.rawValue` (0 = nominal, 1 = fair, 2 = serious, 3 = critical) pro odlišení teplotního omezení od růstu paměti.
- `layers`, `rasters`, `raster_png_bytes`: počet načtených vrstev, rastrů a celková velikost držených komprimovaných PNG dat v bajtech.
- `rk_entities`, `rk_textures`, `rk_warning_meshes`, `rk_markers`: levně počítané počty entit v RealityKit scéně, připojených textur rastrů, aktivních meshí výstražného pásu a 3D značek kontrolních bodů.
- `count_*`: velikosti kolekcí, které by mohly během běhu růst, aby šel růst paměti přiřadit: `count_ar_anchors` a `count_ar_plane_anchors` (kotvy ARKit, z toho vodorovné roviny), `count_rk_scene_anchors`, `count_nearby_cache_entries`, `count_nearby_cache_candidates` a `count_nearby_matches` (cache veřejných bodů), `count_control_point_details` a `count_control_point_png_bytes` (karty bodů s výřezy), `count_site_points`, `count_alignment_samples` (všechny uložené vzorky zaměření včetně vyřazených, které zůstávají kvůli vrácení), `count_pending_bearings`, `count_diagnostics_pending` (řádky čekající na zápis) a `count_recording_bytes`.

**Rozbor běhu 0.1.21 (14 min za tmy, 119 → 401 MiB, bez zaměření):** v kódu aplikace jsme nenašli kolekci, která by bez zaměření rostla. Diagnostický log i jeho fronta jsou omezené (2 MiB na soubor, nejvýš 256 čekajících řádků), záznam senzorů se zapisuje jen při nahrávání a do souboru, cache veřejných bodů má pevný počet oblastí i kandidátů, vzorky zaměření a směry vznikají jen při zaměření a textury rastrů mají pevný rozpočet. Hlavním podezřelým je proto vnitřní stav ARKit a RealityKit (sledování, mapa světa, roviny) při dlouhém neúspěšném sledování za tmy. Nová pole `count_*` to při dalším běhu potvrdí nebo vyvrátí.

Jeden řádek `memory_footprint` i s poli `count_*` zabere zhruba 0,9 kB, tedy přibližně **105 KiB za hodinu** (120 vzorků/h, asi 5 % z limitu 2 MiB na soubor; test hlídá strop 128 KiB za hodinu). Při zavření 2D mapy (`OrthophotoMapView.dismantleUIView`) se uvolní překryvy, anotace i sledování polohy v `MKMapView`.

### Terénní ověření oprav běhu 0.1.8

Na fyzickém iPadu tyto opravy zatím nejsou ověřené:

1. Otevřete mapu s lokalitou vzdálenou od iPadu. Povolte přesnou polohu a bez posouvání počkejte na první GPS fix. Mapa má přejít k iPadu. Posuňte ji a ověřte návrat přes **Center on me**.
2. Pomalu prohlédněte texturovanou zem. Zaměřte stejnou viditelnou značku ze 3 až 5 m, potom z 10 až 12 m. Vzdálený stabilní zásah se má přijmout s vyšší nejistotou; bez zásahu se nic neuloží a **Zaměřit** zůstane pro nový pokus; nad 15 m použijte **Zamiř směr** Neodhadujte přesnost pouze z úspěšného zaměření: porovnejte nezávislý bod.
3. Importujte vrstvy, zaměřte dva body a spusťte záznam. Klepněte na **Nový běh**. Vrstvy, značky zaměřených bodů a kalibrace musí zmizet, záznam se ukončí. V Souborech ověřte zachování předchozího JSONL.
4. Zopakujte **Nový běh** během probíhajícího zaměření a po přehrání JSONL. Staré vzorky se nesmějí po chvíli vrátit. Ukončete a znovu spusťte aplikaci: obnoví se jen referenční body, ne staré vrstvy nebo kalibrace.

Zaměření používá vodorovné roviny ARKit: nejprve pozorovanou geometrii, potom prodloužení rozpoznané roviny a nakonec odhad roviny; se zapnutou volbou **LiDAR při zaměření** má přednost hloubka LiDAR. Nepoužívá rekonstrukční mesh. Limit 15 m nezaručuje detekci ani přesnost na této vzdálenosti. Pro spolehlivější měření země zůstaňte do 5 m. Pro vzdálenější známý bod použijte **Zamiř směr** podle pravidel výše.

## Robustní zaměření kamerou

Terénní test ve tmě ukázal dvě slabiny: zásahy prodloužené roviny (`plane_infinite`) pod malým úhlem kolísaly o metry a v jednom pokusu se střídaly zdroje `plane_existing` a `plane_infinite`, takže vzorky nesouhlasily. Zaměření proto od této verze:

- **Používá v jednom pokusu jen jeden zdroj.** Každý ze sedmi vzorků zkusí všechny zdroje; pokus pak vezme nejlepší zdroj, který má aspoň pět vzorků, v pořadí: hloubka LiDAR (`depth`, jen se zapnutou volbou), pozorovaná geometrie roviny (`plane_existing`), prodloužená rovina (`plane_infinite`), odhad roviny (`plane_estimated`). Vzorky jiného zdroje se do mediánu nemíchají.
- **Odmítá ploché a vzdálené zásahy prodloužené nebo odhadnuté roviny:** úhel mezi paprskem a zemí musí být aspoň 20° a vzdálenost nejvýš 6 m (`CaptureGeometry`). Když kvůli tomu pokus nemá dost vzorků, karta ukáže „Přibliž se a namiř víc dolů.“ Pozorovaná geometrie a LiDAR mají dál obecný limit 15 m.
- **Skládá nejistotu měření** (`CaptureSigma`): katalogová σ bodu zůstává (nejméně 10 cm) a kombinuje se se složkou zaměření, kterou tvoří chyba zdroje (LiDAR 3 cm, pozorovaná rovina 5 cm, prodloužená rovina 5 cm + 3 % vzdálenosti, odhad roviny 10 cm + 3 % vzdálenosti), dosavadní přirážka za vzdálenost nad 8 m a pozorovaný rozptyl vzorků (RMS odchylek od mediánu). Sedm vzorků z jednoho stanoviště je silně korelovaných, proto se rozptyl **nedělí** √7. Složka zaměření se ukládá do záznamu (`captureSigma` u `controlTap`) a fit i přehrávání ji používají; starší záznamy bez ní mají původní σ.
- **Zamiř směr:** když směr nejde použít, protože zarovnání ještě není inicializované a směry samy nestačí, karta ukáže „Nejdřív zaměř jeden bod kamerou.“ Každé **Zamiř směr** na kartě zapíše `capture_attempt` s `capture_mode: bearing` a vlastní `capture_result` se zdrojem `bearing`. **Zaměřit** se na směr nikdy nepřepne.

Diagnostika `capture_result` nově obsahuje `source` (zvolený zdroj), `sources_seen`, `incidence_deg` (medián úhlu dopadu zvoleného zdroje), `capture_sigma_m`, `catalog_sigma_m` a `sigma_m` (nejistota použitá ve fitu). `capture_raycast` zapisuje zdroje každého vzorku a `grazing_rejected`.

**Netestováno na fyzickém iPadu.** Postup ověření:

1. Za šera nebo pod lampou zaměřte značku z 3 až 4 m s telefonem asi ve výšce pasu: pokus se má přijmout a `capture_result` má mít jediný `source`.
2. Zaměřte stejnou značku z 8 až 10 m bez pozorované roviny pod ní: má se objevit „Přibliž se a namiř víc dolů.“, nikoli zásah s metrovou chybou.
3. Zapněte **LiDAR při zaměření** a zaměřte znovu z 3 m: `source` má být `depth`.
4. U bodu OSM (σ 3 m) zkontrolujte v logu, že `sigma_m` je o něco větší než `catalog_sigma_m`.
5. Jako první akci po spuštění klepněte na **Zamiř směr**: buď se uloží směr pro inicializaci, nebo karta ukáže krátkou větu; v logu nesmí chybět `capture_result`.

### Opakované zaměření bodu po chůzi (oprava driftu)

Vizuálně-inerciální odometrie ARKit se při chůzi posouvá. Dosavadní model počítal s 1 až 2 % ušlé vzdálenosti; terénní kolo gamma za tmy ukázalo i podstatně větší nesoulad po dlouhé chůzi. Zaměření pořízená před delší chůzí proto už nesedí na AR souřadnice kolem uživatele. Aplikace to řeší takto:

- Nové zaměření již zaměřeného bodu **nahradí** jeho předchozí vzorek, nepřidá další. Počet bodů ve fitu se nemění.
- Každý zemní vzorek si pamatuje, kolik metrů sledované chůze (součet vodorovných AR posunů mezi polohami se stavem `normal` v jednom AR světě) uplynulo od jeho pořízení. K jeho nejistotě se kvadraticky přičte **2 cm za každý ušlý metr** (`ControlSampleAging`, 50 m → +1 m). Starší vzorky tak ve fitu váží méně a čerstvě zaměřené blízké body určují zarovnání kolem uživatele.
- Kontrola konzistence (`CalibrationCheck`) počítá rezidua se zvětšenou nejistotou starých vzorků, takže drift od jejich pořízení neoznačí nový správný vzorek za chybný. Hrubě chybný vzorek se dál odmítne. Rozložení bodů (geometrie a nejistota natočení) se posuzuje s nejistotou z doby pořízení, takže dlouhá chůze sama nezpůsobí odmítnutí kvůli špatné geometrii.
- Vrácení vzorku, vyřazení bodu i přepočet po odmítnutém vzorku sestaví filtr znovu se stejným stárnutím vzorků. Reset AR nebo kalibrace stárnutí vynuluje.
- Doporučený postup po delší chůzi: znovu zaměřte **dva blízké, prostorově oddělené body**. Zarovnání u vás se pak opírá hlavně o ně. Výsledek ověřte na nezávislém bodě.

Událost `alignment_update` po zaměření obsahuje `replaced_sample` (`true`, pokud zaměření nahradilo starší vzorek stejného bodu), `replaced_point_id`, `replaced_shift_m` (vodorovný posun mezi starým a novým zaměřením v AR, tj. lokálně opravený drift), `replaced_walked_m` (chůze od pořízení nahrazeného vzorku) a `oldest_sample_walked_m` (chůze od nejstaršího vzorku, který zarovnání skutečně používá; odmítnuté nové zaměření ho nemění, protože filtr dál používá starší vzorek, a bez kontrolního fitu je hodnota `unavailable`). Hodnota `unavailable` znamená, že údaj nebyl k dispozici.

Ověření na fyzickém iPadu: zaměřte tři body blízko sebe, ujděte asi 50 m a vraťte se. Pokud se značky posunuly, znovu zaměřte dva z bodů a zkontrolujte, že se značky u vás vrátily na skutečné značky a že třetí, starý bod není v kartě označen jako podezřelý jen kvůli driftu. V diagnostice ověřte `replaced_sample` = `true` a rozumné `replaced_shift_m`. Změna nebyla ověřena na fyzickém iPadu.

## Stabilita kalibrace při testu NTK

Od verze 0.1.11 úspěšný fit alespoň dvou nedegenerovaných pozemních bodů zamkne zarovnání vůči GPS i kompasu. Zemní body se do zarovnání dostanou jen jako sada přijatá kontrolou konzistence, takže zámek platí vždy, když je fit zobrazený (podrobnosti v oddílu [Zámek po kalibraci a vrácení bodu](#zámek-po-kalibraci-a-vrácení-bodu)). Další GPS fixy zůstávají dostupné pro mapu a diagnostiku, ale neposunou ani neotočí kalibrovaný obsah. Nejistota VIO dál roste s chůzí. Nové zaměření, vyřazení bodu nebo ruční zaměření vzdáleného cíle zarovnání stále může změnit. První fit se použije okamžitě; následné ruční změny plynule sdílejí značky i vrstvy. Replay používá stejné nastavení vyhlazování.

Výška rovného terénu se při prvním úspěšném fitu převezme ze zaměřeného bodu a drží do zrušení kalibrace nebo resetu AR. Nově nalezená rovina pod kamerou už nemění výšku celého obsahu. To odpovídá dosavadnímu modelu jediné vodorovné plochy, nikoli modelu svažitého terénu. Reset opět povolí hrubé senzory a průběžné hledání země. Vrácení nebo vyřazení bodu pod hranici platného fitu je nepovolí: poslední fit zůstane zmrazený.

Ověření na fyzickém iPadu před použitím v terénu:

1. Ověřte verzi 0.1.11 v sestavení a v úvodní události diagnostiky, spusťte nový běh a načtěte balíček NTK. Zapněte záznam senzorů, pokud chcete také replay. Diagnostika běží automaticky.
2. Zaměřte skutečné značky 1055 a 539 zblízka, ideálně do 5 m od značky. Nezaměřujte kontrolní bod 1054. Po druhém bodu ověřte zelené značky a stabilní výšku nad dlažbou.
3. Zůstaňte 60 sekund stát, otáčejte pomalu iPadem a sledujte značku vůči skutečné značce. Poté projděte trasu mezi body, vraťte se stejnou cestou a zkontrolujte také nezávislý bod 1054. Porovnávejte odchylku po zastavení, nikoli pohyb perspektivy při chůzi. Natočení 1° způsobí ve vzdálenosti 50 m odchylku asi 0,87 m.
4. Při chůzi namiřte spodní část záběru postupně na dlažbu, obrubník a vzdálenější plochu. Celý obsah nesmí při novém raycastu poskočit svisle. Nevydávejte to za ověření svahů, aplikace stále používá jedinou vodorovnou plochu.
5. Opakujte zaměření jednoho již změřeného bodu. Následná malá korekce se má během několika sekund ustálit, značky a vrstvy mají postupovat společně. Zrušte kalibraci a ověřte, že je nutné znovu zaměřit dva body. Stejně ověřte nový běh a návrat po přerušení kamery.
6. Stáhněte příslušný soubor z `Documents/Diagnostics`. Událost `alignment_update` obsahuje `trigger`, `delta_position_at_user_m`, `delta_heading_deg`, `old_residual_rms_m`, `new_residual_rms_m`, `control_point_locked`, `initialized` a `alignment_frozen`, u zaměření také údaje o nahrazení vzorku (viz [Opakované zaměření bodu po chůzi](#opakované-zaměření-bodu-po-chůzi-oprava-driftu)). Rezidua jsou RMS právě zahrnutých bodů, po přidání či odebrání bodu nejsou přímo porovnatelná jako nezávislá přesnost. Po úspěšném fitu musí být zámek `true` a mezi ručními kroky nesmí přibývat změny se spouštěčem `gps` nebo `heading`, i když události `gnss` a `heading` dál přicházejí. Pravidelná událost `alignment` obsahuje také `ground_height_m`, který zůstává při zamčené kalibraci stejný.
7. Pokud body stále ujíždějí při stabilním transformu a výšce, porovnejte události `ar_tracking` a `world_mapping`. To ukazuje na zbývající problém ARKit/VIO nebo relokalizace, nikoli na další korekce GPS. Zaznamenejte stav osvětlení, délku trasy a odchylku na nezávislém bodu. Samotný malý fit residual nepotvrzuje přesnost vůči terénu.

Tato změna nebyla ověřena na fyzickém iPadu. Vypnutí mesh a scene depth z PR #24 se nevrací bez měření na zařízení; world tracking, gravitace a vodorovné roviny zůstávají zapnuté.


### Zámek po kalibraci a vrácení bodu

Terénní diagnostika verze 0.1.11 ukázala tři problémy: GPS posouvalo zarovnání i po kalibračních zaměřeních, vrácení nebo vyřazení bodu posunulo zarovnání asi o 200 m zpět na GPS a kompas a bez kalibrace se překryv posouval skokově po 12 až 15 s. Příčina prvního problému: zámek vznikal jen rigidním fitem nejméně dvou bodů uvnitř filtru. První zaměřený bod (a opakované zaměření téhož bodu nebo druhý bod odmítnutý kontrolou) se ale do filtru dostal jako jednobodová korekce. Zobrazené zarovnání tak už záviselo na zaměření, zámek však zapnutý nebyl a každý další GPS fix jím pohnul. U lamp OSM (σ 3 m) s krátkou základnou kontrola druhý bod odmítla pro špatnou geometrii, takže tento stav trval až do dalšího bodu. Druhý problém způsobilo přestavění filtru od nuly, když po vrácení bodu nezbyla přijatá sada: nový filtr se znovu inicializoval z GPS daleko od kalibrovaného rámce.

Nyní platí:

- **Zemní body se použijí jen jako přijatá sada.** Dokud kontrola konzistence (`CalibrationCheck`) nepřijme aspoň dva body, zaměření se jen uloží (karta je ukáže jako zaměřené) a zarovnání zůstává na GPS a kompasu se ztlumenými, orientačními značkami. Jakmile kontrola sadu přijme, filtr se sestaví ze všech uložených bodů a zarovnání se zamkne vůči GPS i kompasu. Zámek tedy platí přesně tehdy, když je fit zobrazený.
- **Slabá geometrie se přijme a zamkne zarovnání.** Hodnota σ natočení nad 5° u základen alespoň 4 m sama kalibraci neodmítá; `geometryWeak` ji označí jako slabou pro ukazatel geometrie. `CalibrationCheck.maximumHeadingSigmaDeg` je mez přípustnosti 20° pro geometrickou nejistotu. Kratší základna se přijme pouze při geometrické σ natočení nejvýše 5°. Přesně změřené body vzdálené 2 m se σ 0,03 m tak projdou (asi 1,2°), a to i s minimální σ zemního záchytu 0,1 m (asi 4,1°). Lampy OSM se σ 3 m na 2 m neprojdou. Chybějící informace o rotaci, například při splývajících AR zásazích, se dál odmítá. Body v řadě mohou rovinnou rotaci určit a samotná kolinearita odmítnutí nezpůsobí. Dvě lampy OSM se σ 3 m a základnou 14,7 m (asi 16,5°) i tři body se základnami 14,7 / 15,0 / 29,7 m (asi 8,2°) při souhlasných zaměřeních projdou. Malé reziduum nepotvrzuje přesnost; výsledek ověřte nezávislým bodem.
- **Neshodná zaměření se dál odmítají**, pokud χ² překročí limit a největší reziduum fitu nebo kontroly vynechaného bodu překročí 1 m. Nejistota fitu sama nerozhoduje o přijetí a v diagnostice je omezená na 180°. Pokud tři body neurčí jediný podezřelý bod, ale jedna dvojice vykazuje nejsilnější významný rozpor vzdáleností, nápověda ji pojmenuje: například *Body A a C nesedí, zaměř je znovu.*
- **Vrácení nebo vyřazení bodu:** když zbývají aspoň dva body, které kontrola přijme, zarovnání se přepočítá jen z nich. Jinak zůstane poslední platné zarovnání **zmrazené** (zámek trvá, GPS ani kompas jím nepohnou) a řádek nápovědy ukáže *Zarovnání je zmrazené, překalibruj body.* Pokud zbylé body kontrole odporují, platí jako dosud pokyn k vrácení bodu a překryv se skryje, ale zarovnání se ani tehdy nevrací na GPS. Bez předchozího fitu vrácení bodu zarovnání z GPS a kompasu nezmění. Zmrazení skončí novou přijatou sadou, resetem kalibrace, resetem AR nebo novým během.
- **Bez kalibrace se překryv neposouvá skokově.** Opravy z GPS a kompasu se vykreslují pomaleji (`RenderSmoother.Response.approximate`: časová konstanta 4 s, nejvýše 0,5 m/s a 3°/s), takže pravidelné kroky GPS o několik metrů se projeví jako pozvolný posun. Značky zůstávají do kalibrace ztlumené. Po kalibraci platí původní rychlé vyhlazení (`calibrated`: 0,35 s, 2,5 m/s, 30°/s). Přehrávání `hotspot-replay` používá stejné nastavení.
- **Diagnostika:** první GPS fix filtru se v `alignment_update` zapisuje se spouštěčem `gps_initialization` a první kompas s `heading_initialization`, takže posun z nulového rámce (často kilometry) nekazí maxima běžných korekcí `gps` a `heading`. Každá změna zarovnání zapisuje spouštěč a velikost posunu u uživatele (`delta_position_at_user_m`, `delta_heading_deg`), i u `remove_point`, `exclude_point`, `calibration_reset` a `ar_reset`. Pole `initialized` říká, zda bylo zarovnání vůbec zobrazitelné, a `alignment_frozen`, zda jde o zmrazený fit.
- **Důvod kontroly:** `calibration_check.decision_reason` rozlišuje `accepted_weak_geometry`, `rejected_inconsistent` a `rejected_degenerate`; běžné přijetí je `accepted`, méně než dva vzorky `insufficient`. Pole `geometry_weak` doplňuje geometrickou nejistotu, `suspect_pair_ids` obsahuje případnou podezřelou dvojici. `suspect_id` u dvojice uvádí oba identifikátory spojené `or`, aniž by označil jediného viníka.

Ověření na fyzickém iPadu (zatím neprovedeno):

1. Bez zaměření počkejte na GPS a kompas a 2 minuty sledujte překryv. Má se posouvat jen pozvolna, značky jsou ztlumené. V diagnostice je první `alignment_update` se spouštěčem `gps_initialization`.
2. Zaměřte jeden bod. Zarovnání se nesmí změnit a nápověda dál žádá dvě značky. Zaměřte druhý vzdálený bod. Po přijetí musí být `control_point_locked` = `true` a mezi ručními kroky se nesmí objevit `alignment_update` se spouštěčem `gps` ani `heading`.
3. Zkuste dvě souhlasně zaměřené lampy OSM (σ 3 m, asi 15 m od sebe), potom přidejte třetí s celkovou základnou asi 30 m. Kalibrace se má přijmout jako slabá a zamknout vůči GPS i kompasu; v diagnostice ověřte `accepted_weak_geometry`. Dvojice jen 10 m od sebe se stejnou σ má zůstat odmítnutá jako `rejected_degenerate`. Neshodné tapy s velkými rezidui mají uvést `rejected_inconsistent`, nikoli odmítnutí kvůli vysoké nejistotě fitu. Tato oprava zatím nebyla ověřena na fyzickém iPadu.
4. Se třemi zaměřenými body vraťte jeden. Zarovnání se přepočítá ze dvou zbylých a posun v `alignment_update` (`remove_point`) má být malý. Vraťte další bod. Zarovnání se nesmí pohnout, nápověda ukáže *Zarovnání je zmrazené, překalibruj body.* a `alignment_frozen` = `true`. Zaměřte znovu dva body a ověřte, že zmrazení zmizí.
5. Totéž zopakujte s vyřazením bodu (symbol minus). Posun o desítky či stovky metrů se nesmí objevit u žádného spouštěče kromě `gps_initialization`, `calibration_reset` a `ar_reset`.

### Průběžná kontrola driftu v terénu

Po kalibraci se v existujícím řádku nápovědy objeví „Zaměř znovu blízký bod.“, když modelovaná polohová nejistota u iPadu dosáhne 0,5 m, od posledního přijatého zaměření zemního bodu ujdete 30 m nebo se obnoví omezené či ztracené sledování. Výzva nic neblokuje a přijaté zaměření vynuluje vzdálenost od kontroly i příznak obnovení sledování. Vzdálenost se počítá z vodorovných AR posunů v rámci jednoho světa, bez přemosťování výpadků. Mezera mezi polohami delší než 1 s nebo posun rychlejší než 5 m/s se nezapočítá ani při stavu `normal` a vyvolá připomínku kontroly. Jde o modelový odhad, skutečnou přesnost ověřte nezávislým bodem.

Směrová zaměření s kombinovanou úhlovou směrodatnou odchylkou nad 2° jsou v kartě označena „Uložen hrubý směr“. Váhy filtru zůstávají stejné. Místní diagnostika ukládá třídu směru, samostatné důvody odmítnutí, u zachycení počet vzorků a největší 3D odchylku od souřadnicového mediánu. Událost `control_checkpoint` zaznamená před přepočtem chybu vůči známému bodu, pokud už existuje kalibrace, a pozorovanou celkovou vzdálenost i vzdálenost od poslední kontroly. Tyto nové metriky neobsahují souřadnice. Výpadky sledování znamenají nepozorovanou vzdálenost, která se do součtu nezapočítá.

### Zachování kalibrace po přerušení kamery

Dočasné přerušení kamery a návrat do aplikace nyní zachovají AR svět, vzorky, zámek kalibrace i výšku země. ARKit se pokusí o relokalizaci. Dokud není sledování normální, překryv je skrytý a zemní zaměření nejsou povolená. Vraťte kameru ke známému osvětlenému okolí a po obnovení ověřte nezávislý kontrolní bod. Pokud se sledování neobnoví, použijte ruční reset AR a znovu kalibrujte. Ruční reset, nový běh a restart po skutečném selhání kamery mohou dál založit nový svět.

Před opravou se po každém přerušení nebo návratu do aplikace vynucoval reset sledování, který zrušil kalibrační vzorky a zámek. To je konkrétní zdroj skoků. Agregáty kola gamma v [#35](https://github.com/DavidHovorka/strazci-mesicniho-svitu/issues/35) nejvíce podporují drift VIO při chůzi mezi kalibračními body: nesoulad až 8,4 m se objevoval na druhém bodu po přibližně 80 m chůze, sledování bylo 63krát omezené a opakované zaměření snížilo reziduum na 0,13 m. Nezávislý kontrolní bod potom vyšel 0,40 m. Agregáty neurčují přesný podíl jednotlivých výpadků. Zachování světa samo neodstraní chybu VIO za chůze. GPS, kompas, průběžné hledání země ani vyhlazování po ustáleném fitu neposkytují nezávislou opravu skutečného driftu.

Nová místní událost `ar_session_lifecycle` obsahuje jen akci (`run`, `pause`, `interrupted`, `relocalization`, `failed`) a dostupné příznaky `reset_tracking`, `preserved_world`, `attempt`, bez souřadnic a textu systémové chyby. `calibration_check` přidává `short_baseline` a použitý `heading_sigma_limit_deg` (5° pod 4 m, jinak 20°).

Ověření na iPadu: zkalibrujte dva body, ověřte nezávislý bod, přepněte krátce do jiné aplikace a zpět a obnovte stejný pohled. Po normálním sledování musí zůstat zaměření i `world_id`, nesmí přibýt `ar_reset` ani GPS nebo kompasová korekce. Zopakujte ověření po okruhu 30 až 50 m a zaznamenejte chybu i délku chůze. Poté ověřte ruční reset, který musí vzorky vymazat. Doma vyzkoušejte přesné body vzdálené 2 až 2,2 m. Tato změna dosud nebyla ověřena na fyzickém iPadu.


## Nezávislé ověření kontrolního bodu

Body s id začínajícím `CHECK-` mají na kartě tlačítko **Ověřit**. Nikdy nevstupují do kalibračního fitu, kontroly konzistence ani směrového zaměření, včetně přehrávání starších záznamů. Nejprve zaměřte alespoň dva dobře rozložené kalibrační body. Bez přijaté a uzamčené kalibrace karta ukáže **Nejdřív zkalibruj dvěma body.**

Namiřte křížek na skutečnou značku kontrolního bodu a klepněte na **Ověřit**. Použije se běžný stabilní zemní záchyt s aktuálním nastavením LiDARu. Výsledek například **Kontrolní bod: 0,42 m** je vodorovná odchylka od katalogové polohy pod aktuálním zarovnáním. Karta přidá délku chůze od posledního přijatého kalibračního vzorku a dostupnou základnu. Ověření zarovnání neopravuje a nevynuluje délku chůze. Po neúspěšném záchytu dojděte blíž a opakujte ověření.

Pro porotu uložte první ověření po kalibraci a druhé po chůzi a návratu ke stejné značce, bez mezilehlé kalibrace. Uveďte obě chyby a délky chůze, ne pouze reziduum kalibračního fitu. Karta ukazuje poslední tři výsledky bodu, běh uchovává nejvýše dvacet. Reset AR, nový běh nebo změna lokality historii vymaže.

Každé přijaté ověření zapíše `check_point_verification` do lokálního `Documents/Diagnostics` JSONL: id, chybu, délku chůze, zdroj, celkovou σ měření (`sigma_m`) a případnou samostatnou σ záchytu (`capture_sigma_m`), počet kalibračních bodů, verzi aplikace a dostupnou geometrii, bez surových souřadnic. Zapnutý **Záznam senzorů** ukládá zemní zachycení pro opakovatelný výpočet; tento samostatný soubor obsahuje citlivé polohy. `hotspot-replay` automaticky rozpozná `CHECK-` a zahrne jeho chyby do stávajícího souhrnu **Independent error RMS**, společně s případnými leave-one-out hodnotami. Konkrétní řádky role `check` odliší měření před chůzí a po ní.

Podrobný postup pro NTK je v [návodu k terénnímu testu](../../docs/ntk-test.md#9-nezávislá-chyba-pro-porotu). Měření na fyzickém iPadu je nutné; tato změna zatím na zařízení ověřena nebyla.

### Druhý bod po dlouhé chůzi a viditelné opakované zaměření

Před prvním přijatým fitem se starý vzorek, přes který přešel výpadek sledování, mezera mezi polohami nebo nereálný skok, posuzuje konzervativněji: model σ driftu je 5 cm/m místo běžných 2 cm/m. Pro samotné stárnutí se použije nejméně největší dosažená vzdálenost uživatele od starého zásahu po odečtení 5 m pro odstup při zaměření. Tato hodnota se při návratu nezmenšuje a nepřičítá se k vykazované ušlé vzdálenosti. Čerstvý vzorek má původní σ. Stejné váhy použije kontrola konzistence i výsledný fit. Bez výpadku zůstává původní model; po přijetí fitu se další staré vzorky tímto širším počátečním modelem nově neoznačují. Hrubě chybná zaměření se dál odmítají.

Po přijetí takové sady nápověda doporučí návrat a nové zaměření dřívějšího bodu. Nejde o potvrzení přesnosti; po přezaměření ověřte nezávislý bod. Na každé kartě se zachovaným zemním vzorkem je hlavní tlačítko **Zaměřit znovu**, včetně vynechaných nebo odmítnutých vzorků. Spouští stejný zemní záchyt jako první zaměření a vzorek nahradí. Po úspěšné náhradě karta na 4 s ukáže například **Posun 0,6 m**. Posun je rozdíl starého a nového zásahu v AR, nikoli nezávisle změřená přesnost. Běžná výzva k driftu jmenuje nejbližší zachovaný, nevynechaný bod.

Místní `capture_result` zemního záchytu obsahuje `replaced`, `shift_m` a `walked_since_replaced_m`; při odmítnutí nebo zrušení je `replaced=false`. `alignment_update` přidává `tracking_degraded_sample_count` a `degraded_aging_distance_m`, bez souřadnic. Druhá hodnota je vzdálenost použitá pro nejistotu po počátečním výpadku, nikoli změřená chůze.

Ověření na iPadu: zaměřte první bod, pomalu přejděte k druhému a zaměřte jej. Po výpadku za chůze musí správný druhý bod projít bez opakovaného klepání a nápověda nabídnout návrat k prvnímu. Vraťte se, použijte **Zaměřit znovu** a zkontrolujte krátký údaj o posunu i nezměněný počet vzorků. Ověřte nezávislý bod, potom ověřte odmítnutí záměrně hrubě chybného zásahu. Tato změna dosud nebyla ověřena na fyzickém iPadu.

## Přesné zamíření

1. Zůstaň na jednom místě a vyber dobře rozpoznatelný vzdálený bod. Ověř jeho totožnost podle místopisu. Přesně známý bod je vhodnější než nepřesná souřadnice blízké lampy.
2. Namiř kameru přibližně na bod a stiskni **Zamiř směr**. Aplikace zastaví právě viditelný snímek. V šeru počkej před stiskem na ostrý obraz a normální sledování AR.
3. Dvěma prsty snímek zvětši a tažením posuň. Klepni přesně na stejný fyzický detail bodu, který má známou souřadnici. Žlutý kroužek označuje vybrané místo. Po změně zvětšení klepni znovu.
4. Stiskni **Uložit směr**. **Nový snímek** pořídí nový záběr, **Zrušit** nic nezmění. Použije se poloha a orientace kamery z okamžiku pořízení snímku, nikoli z okamžiku uložení.
5. Pro opravu směrového driftu ze stejného stanoviště opakuj **Zamiř znovu** u dvou až tří vzdálených bodů rozložených do různých směrů. Nové zamíření nahradí předchozí směr daného bodu. **Vrátit směr** odstraní jeho uložený směr a přepočítá ostatní, neobnovuje starší snímek.
6. Výsledek ověř na nezávislém bodu. Zamíření směru nenahrazuje přesné zaměření polohy na zemi ani bezpečnostní kontrolu dozimetrem.

Nejistota klepnutí odpovídá třem bodům displeje přepočteným podle zvětšení na pixely snímku a následně na úhel, nejméně 0,1°. Přičítá se také nejistota souřadnice cíle. Zvětšení nevytvoří detail v rozmazaném snímku. Opakování stejného cíle se neprůměruje a nesnižuje nejistotu počtem pokusů. Starší záznamy se živým křížkem nadále používají 1°. Diagnostika obsahuje režim zamíření, zvětšení, pixelovou a úhlovou nejistotu a informaci o nahrazení, nikoli souřadnici klepnutí. Zastavený snímek zůstává pouze v paměti po dobu výběru, samostatně se neukládá.

Geometrii a nahrazování ověřují automatické testy. Ostrost v šeru, orientaci obrazu, gesta a opravu driftu je nutné ověřit na fyzickém iPadu; simulátor nemá kameru ani pohybové senzory.

### Čistší AR po kole delta (#125)

V AR se izolinie a nuklidové obrysy kreslí pouze čarami. Výplně polygonů a plošné pásy nejistoty se nekreslí. Celoplošný rastr dávky i obrysy ploch bez číselné úrovně jsou po importu vypnuté. Rastr lze ručně zapnout v sekci **Vrstvy**; zapnutí obrysů nuklidu jeho rastr nezapne. Značky, stěny a jejich výstrahy zůstávají. Čáry a stěny používají stejnou kalibrovanou výšku země jako dosud, nezavádějí další odhad výšky. Mapa dál ukazuje obrys lokality a izolinie nezávisle na přepínačích AR; PNG rastr zatím mapa samostatně nevykresluje.

Diagnostika `ar_layer_visibility` zaznamenává indexy viditelných vrstev a jejich druh (`contour`, `raster`, `area`), počty a vypnuté výplně i pásy. `ar_overlay_visibility` rozlišuje zapnutý obsah od skrytí kvůli sledování, zemi nebo nejistotě. Nová pole neobsahují názvy souborů, souřadnice ani identifikátory bodů. `point_selection` přidává pravidlo řazení a informaci o přítomnosti bodů ČÚZK.

Postup ověření na iPadu (na fyzickém zařízení zatím neověřeno):

1. Importujte výsledky s dávkovým rastrem, izoliniemi a nalezeným nuklidem. Zkalibrujte dvěma body ČÚZK. V AR mají být čáry, značky a nuklidové stěny, bez barevné plovoucí plochy.
2. V sekci **Vrstvy** zapněte rastr, ověřte zobrazení a znovu ho vypněte. Zapněte obrysy nuklidu: mají se objevit čáry a popisek, rastr má zůstat vypnutý. Stěny přepínejte samostatně.
3. Přidejte další výsledky a ověřte, že nové rastry začínají vypnuté a dosavadní ruční volby zůstaly zachované. Na mapě zkontrolujte obrys a izolinie.
4. U blízké lampy OSM a vzdálenějšího bodu ČÚZK ověřte pořadí, hvězdu u ČÚZK a popisek **hrubý bod** u lampy. Po zaměření všech bodů ČÚZK nesmí hvězdu získat OSM. Bez použitelné GPS nesmí být doporučen žádný bod.
5. Při chůzi a změně raycastu ověřte, že čáry a stěny drží kalibrovanou výšku. V místní diagnostice zkontrolujte viditelnost vrstev a důvod případného skrytí celého obsahu.
