# Nuclei GO – nativní iPad AR prohlížeč

Nativní aplikace pro iPadOS 18.0+, napsaná ve Swiftu 6.0. Projekt Xcode `app/HotspotAR/HotspotAR.xcodeproj` používá sdílené schéma `HotspotAR` a lokální balíčky [`app/HotspotCore`](../HotspotCore/README.md) (projekce EPSG:3045, EKF zarovnání, rigidní fit, bezpečnostní rezerva) a `app/HotspotAR/Support` (triangulace polygonů, záznam a přehrávání senzorů).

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

Při spuštění aplikace nejprve obnoví naposledy importovaná data (viz [Zapamatování dat mezi spuštěními](#zapamatování-dat-mezi-spuštěními)); jinak hledá v `Documents` dvojici `site.json` a `isolines.geojson`. Oba soubory musí existovat, projít validací a mít nejvýše 32 MiB. Jinak použije vestavěné syntetické demo a zobrazí chybu. `synthetic: true` v `site.json` označuje syntetický původ i u prázdné mapy pozadí, zachovává se v senzorových záznamech a stejné upozornění vyvolá vlastnost `synthetic` vrstvy GeoJSON.

Aplikace načítá data za běhu přes **Import**. V Apple Files vyberte soubory; kód ani aplikaci není třeba upravovat či znovu sestavovat:

1. Nejprve nahrajte **Site / calibration JSON** (`site.json`). Načtení nové lokality vymaže předchozí vrstvy.
2. Poté nahrajte **GeoJSON layer** (`*.geojson`); lze vybrat více souborů a úspěšné importy se přidávají místo nahrazování kolekce.

Alternativně zvolte **Clear all layers → Import → Analysis results folder / manifest** a celou výstupní složku `results/` včetně `maps/`. Manifest schématu 1 obsahuje dávkové izolinie (`level_uSv_h`, µSv/h), nuklidové obrysy (`level_cps`, counts/s), názvy nuklidů, úrovně a PNG rastry. Každá vrstva má vlastní přepínač, i prázdný obrys. Rastry se vykreslují jako poloprůhledná textura na zemi; rohy `quad_lonlat` jsou v pořadí JZ–JV–SV–SZ, sever je nahoře. Ponechte `outputs.png_overlays: true`; bez PNG aplikace GeoTIFF nevykreslí. Oprávnění Souborů mohou blokovat výběr samotného manifestu, proto vyberte celou složku. Import je lokální a odmítá absolutní cesty, `..` i symlinky mimo ni.

**Vlastní `site.json` balíčku má přednost.** Před importem složky aplikace hledá lokalitu v klíči `site` manifestu, jinak v sourozeneckém `site.json` (`AnalysisResultsFolder.packageSite`). Rozhoduje `ResultsImportDecision.decide` v `HotspotCore` (testy `ResultsImportDecisionTests`). Liší-li se od načtené lokality, nahradí ji, zahodí staré vrstvy a výsledek zapíše do místní diagnostiky; při shodě (například druhé složky téhož datasetu) vrstvy přidá. Tím se opravilo blokování importu bodů zapamatovanou či vestavěnou lokalitou. Před importem už není nutné **Clear all layers**. Přímý **Site / calibration JSON** lokalitu vždy nahradí. Stav se ukládá po importu a po restartu se obnoví poslední importovaná lokalita.

**Složka bez vlastního `site.json`:** při prvním importu po vymazání se lokalita odvodí ze středu mřížky a `relocation` manifestu převede do jediné konfigurace `SitePackage.Relocation`. Při přidání do neprázdné kolekce nebo po samostatném importu lokality zůstávají původní lokalita i přesun společné všem vrstvám. Kladné stupně manifestu znamenají rotaci po směru hodinových ručiček od skutečného severu; kladné `rotationDeg` v `site.json` proti směru v projektované rovině. Převod obrací znaménko a zohledňuje rozdíl konvergencí poledníků. `SitePackage.placed` stejným postupem přesune obrysy i rastry. Pro jiný dataset zvolte **Clear all layers**, importujte složku a znovu kalibrujte bez nového sestavení aplikace. Vlastní kontrolní body přidejte přes `site.json` ve složce výsledků, nebo nejprve samostatně importujte lokalitu.

Limity importu: 32 MiB na manifest včetně souborů i na uložené PNG, 64 vrstev v manifestu, 256 vykreslovaných položek, 4000 vrcholů celkem a PNG do 4096 × 4096 px. Rozměry PNG se ověřují z hlavičky bez dekódování; pro AR se rastry zmenší podle společného rozpočtu (viz [Paměť a výkon v terénu](#paměť-a-výkon-v-terénu)). Přidání zachová viditelnost stávajících vrstev. Manifest se importuje atomicky, více vybraných GeoJSON jednotlivě. **Clear all layers** vymaže kolekci, nikoli původní soubory. Analytické vrstvy obsahuje senzorový záznam (viz [Záznam senzorů a offline přehrávání](#záznam-senzorů-a-offline-přehrávání)).

### Zapamatování dat mezi spuštěními

Po importu lokality, GeoJSON vrstvy či složky výsledků, po **Place site here** i **Clear all layers** aplikace ukládá stav do `Application Support/field-session.json` (mimo `Documents`, skrytý v aplikaci Soubory):

- lokalitu včetně kontrolních bodů a případného přesunu z **Place site here**,
- ručně importované GeoJSON vrstvy,
- složky výsledků (nebo vybraný `manifest.json`) jako security-scoped bookmark v pořadí importu, nejvýše 64.

Při spuštění se obnoví jen lokalita s referenčními body, nikoli GeoJSON ani složky výsledků; vrstvy pro nový běh importujte znovu. Bez uloženého stavu aplikace hledá `site.json` v `Documents`, jinak použije syntetické demo. **Nový běh** ukončí záznam a vymaže vzorky i vyřazené body, kalibraci, přehrávání a vrstvy. Resetuje také AR souřadnice a kotvy, ale zachová referenční body. Soubory `sensors-*.jsonl` a původní data zůstávají na disku a nenačtou se. Zaměření z předchozí AR soustavy se odmítne podle identity sezení.

Formát, validaci a limity implementuje `app/HotspotAR/Support/Sources/HotspotSupport/FieldSession.swift`; napojení a bookmarky jsou v `FieldModel.swift` a `LayerImport.swift`.

Import je oddělený do `LayerImport.swift`, `LayerListView.swift` a `GroundTexture.swift`; do existujícího toku ho zapojují `FieldModel`, `FieldView` a `OverlayRenderer`. Výpočetní parser, společné umístění a limit kolekce jsou v `HotspotCore/AnalysisManifest.swift` a `LayerCollection.swift`.

### Karty kontrolních bodů a volitelné soubory

Import složky načte její `site.json`, pokud existuje, a nahradí lokalitu i vrstvy (viz [Import dat bez nového sestavení](#import-dat-bez-nového-sestavení)); bez něj ponechá výslovně načtenou lokalitu nebo lokalitu neprázdné kolekce. Manifest schématu 1 může obsahovat volitelné klíče:

```json
{
  "site": "site.json",
  "control_points": {
    "geojson": "control_points.geojson",
    "images": {"POINT-A": "control_points/POINT-A.png"}
  }
}
```

Jde o doplněk, ne úplný manifest. `site` odkazuje na lokalitu; bez něj se hledá sourozenecký `site.json`. `control_points.geojson` odkazuje na `FeatureCollection`, jejíž `properties.id` (nebo textové `feature.id`) odpovídá `controlPoints[].id`. Volitelné textové vlastnosti: `note`, `source`, `description_url` (HTTP nebo HTTPS); poznámka v `site.json` má přednost. Souřadnice a σ se přebírají jen z `site.json`, metadata je nemění. `images` mapuje ID bodů na PNG výřezy se bodem uprostřed; křížek přidává aplikace. Metadata a obrázky se načítají jen při výslovném odkazu v manifestu. Všechny klíče i odkazy jsou volitelné. Python krok `controlpoints` je zapisuje a odkazuje pouze na existující výřezy (viz [kořenové README](../../README.md#kontrolní-body-pro-kalibraci-ar-úroveň-5)).

Cesty jsou relativní ke složce. Lokalita, metadata a obrázky podléhají ochraně před cestami mimo ni a symlinky i společnému limitu 32 MiB. PNG smí mít nejvýše 4096 × 4096 px, metadata a seznam obrázků nejvýše 1000 položek. Chybějící či neplatný odkazovaný soubor odmítne celý import. Soubory se načtou do paměti během přístupu ke složce, takže karta už oprávnění nepotřebuje. Místopis se otevře až po klepnutí; import je lokální.

Karta zemního bodu v **Bodech** ukazuje název a případný výřez; **Zaměřit** pořídí sedm raycast vzorků. Zobrazuje stručný stav a případné pokyny **Přibliž se**, **Ukázkový bod** či **Ověř bod v terénu**. **Místopis** otevře popis fyzické značky. Identifikátory, poznámky, původ, zdroj, σ, vzdálenosti a číselná rezidua jsou jen v místní diagnostice, nikoli v AR.

Po zahrnutí tří bodů se reziduum nad 3σ označí **Ověř zaměření**; jde o reziduum fitu, ne nezávislou přesnost. Tlačítko minus bod vyřadí a přepočítá zarovnání; musí zůstat dva různé body. Neprojdou-li kontrolou, poslední platné zarovnání se zmrazí (viz [Zámek po kalibraci a vrácení bodu](#zámek-po-kalibraci-a-vrácení-bodu)). Šipka zpět zaměření zapomene. Reset AR, **Reset** a **Nový běh** smažou vzorky i vyřazené body. Vyřazování je během záznamu a offline přehrávání zakázané. Obrázky a metadata se po spuštění obnoví ze zapamatované složky výsledků.

### Ověření druhého datasetu

Malé fixture `tiny-survey` a `other-grid` vznikají pomocí `synthgen` a analytického exportu pro dva různé středy mřížky, ne ručním opisem manifestu. Jde o mřížky 12 × 8 m s krokem 2 m; druhá používá polohu scénáře `other_grid`. Obnovíte je příkazem `.venv/bin/python -m scripts.generate_ar_fixtures`. Fixture obsahují pouze manifest a soubory potřebné pro vrstvy, nikoli reporty ze sekce `documents`.

Plný scénář `synthetic/scenarios/other_grid.json` má 81 × 121 bodů, 2 zdroje a jinou polohu, krok i pořadí řádků. Byl vygenerován, analyzován a načten Swift parserem. Vygenerujete jej příkazem `.venv/bin/python -m synthgen make synthetic/scenarios/other_grid.json --out synthetic/output`. V kopii `config.yaml` nastavte vstup na vytvořenou složku bez `archive`, výstup na její `results/` a spusťte `export`. Balíček otestujete příkazem:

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

Nuklidové vrstvy (`nuclide`, jednotka `counts/s`) se importují z `manifest.json` spolu s dávkou. Obrysy nuklidu sdílejí přepínač pod **Radionuklidy** v sekci **Vrstvy**; rastr má samostatný volitelný přepínač. Po importu jsou zapnuté dávkové izolinie a stěny nalezených nuklidů, rastry a nuklidové obrysy vypnuté.

- **Barvy:** každý nuklid má barvoslepě bezpečný odstín palety Okabe-Ito: Cs-137 modrý, Co-60 růžovofialový, Co-57 modrozelený, Ir-192 světle modrý, ostatní šedé. Žádný není žlutý, oranžový ani červený jako dávkové izolinie. Úrovně obrysu přecházejí od světlého odstínu (nejnižší) po plnou barvu (nejvyšší).
- **Rastry:** PNG z pipeline obarvené podle `overlay.color_scale` přebarví aplikace podle binů na odstíny nuklidu; průhledné biny zůstanou průhledné, ostatní dostanou vzestupné odstíny úrovní obrysu. Rastr tak sdílí barvy s obrysy. Bez `color_scale` zůstane PNG v původních barvách.
- **Legenda:** řádek nuklidu ukazuje barvu, pruh odstínů úrovní a rozsah úrovní v counts/s (například „200–500 counts/s“).
- **Nenalezeno:** `present: false` či prázdné obrysy se v seznamu označí „nenalezeno“, nikoli jako chyba. Přepínač se zobrazí, lze-li kreslit obrys nebo rastr nuklidu, který analýza neoznačila jako nepřítomný. Rastr i obrysy sdílejí legendu také ve starších záznamech se skupinami po vrstvách manifestu.
- **Popisek v AR:** krátký název nuklidu v jeho barvě je 1,2 m nad největším polygonem jeho nejvyšší úrovně, v těžišti nebo na obrysu, leží-li těžiště mimo polygon či v díře. Sleduje přepínač nuklidu.
- **Diagnostika:** po importu se pro každý nuklid zapíše `nuclide_layer` (nalezen, počet polygonů obrysu, úrovní, rastrů a přebarvených rastrů, viditelnost) a souhrn `nuclide_layers` (počet nuklidů a popisků), bez souřadnic. Přepnutí zapisuje `nuclide_layer_visibility`.

Paleta, přebarvení, legenda a výběr popisků jsou v `HotspotCore/NuclideLayers.swift` (testy `NuclideLayersTests.swift`); přebarvení dekódovaného obrazu v `Support/.../RasterImageDecoder.swift` (test `RasterRecolorTests.swift`). Napojení: `OverlayRenderer.swift`, `GroundTexture.swift`, `LayerListView.swift`, `FieldModel.swift`. Fyzicky zatím neověřeno.

### Stěny v AR (kam nechodit)

Obrys každého nuklidu se v AR zvedá do **průhledné svislé stěny**, která ukazuje, kam nechodit.

- **Tvar:** stěna je 2 m vysoká, oboustranná, poloprůhledná a v barvě nuklidu. Horní hranu zvýrazňuje 8 cm pás stejné barvy. Kopíruje vnější okraj i díry polygonu, které tak zůstávají otevřené. Nad nejdelší stranou ve výšce 2,3 m nese krátký název nuklidu.
- **Úroveň:** stěna používá všechny oddělené plochy nejvyšší úrovně obrysu. Má-li nuklid více úrovní, nabídka **Stěna na úrovni** pod přepínačem umožní zvolit nižší (širší).
- **Přepínač Stěny:** je pod každým nuklidem a skupinou dávkových izolinií. Po importu je zapnutý u nalezených nuklidů, vypnutý u dávky a nuklidů s `present: false`. Nezávisí na viditelnosti vrstvy, takže stěna může svítit bez obrysu na zemi. Přidané vrstvy zachovají dosavadní stav, nové dostanou výchozí; po restartu se stav vrací na výchozí.
- **Pohyb:** stěny sdílejí uzel, vyhlazení zarovnání i průhlednost ostatních vrstev a skryjí se za stejných podmínek, např. bez normálního sledování nebo při rezervě nad 20 m.
- **Výkon:** Douglas–Peucker zjednodušuje hranici s tolerancí 15 cm. Nad 800 úseků se tolerance zdvojnásobuje až na 5 m; nestačí-li ani to (např. mnoho drobných ploch), ponechají se největší polygony, které se vejdou. U polygonu s mnoha dírami zůstane v síti jen vnější hranice, výstraha však počítá všechny plochy. Úsek má 8 vrcholů (stěna a horní pás), tedy max. asi 6 400 na stěnu. Materiály se sdílejí podle barvy. Stěny vznikají při importu či změně úrovně a s vrstvami se uvolní.
- **Výstraha uvnitř:** uvnitř obrysu se zapnutou stěnou se nahoře zobrazí červená hláška, např. „Jsi uvnitř oblasti Cs-137.“ Test používá nezjednodušený polygon a díry nejsou uvnitř. Hláška kvůli blikání zmizí až 0,5 m za hranicí a zobrazuje se jen při vykreslených stěnách.
- **Diagnostika (bez souřadnic):**
  - `nuclide_walls`: počet stěn, viditelných stěn, úseků a vrcholů;
  - `nuclide_wall_visibility`: přepnutí stěny;
  - `nuclide_wall_level`: změna úrovně;
  - `nuclide_wall_inside`: vstup do oblasti a odchod z ní, s názvy stěn.
  
  Paměť stěn se projeví v `memory_footprint` (`rk_entities`).

Logika výběru úrovně, zjednodušení, testu uvnitř s okrajem a sítě je v `HotspotCore/BoundaryWalls.swift`, testy v `BoundaryWallsTests.swift`. Napojení: `OverlayRenderer.swift` (stěny, popisky), `FieldModel.swift` (výstraha, přepínače), `LayerListView.swift`, `FieldView.swift`. Test na iPadu popisuje [`docs/ntk-test.md`](../../docs/ntk-test.md#10-stěny-radionuklidů-v-ar). Fyzicky zatím neověřeno.

## Ovládací panel v AR

Při spuštění je ovládání skryté. Kamera ukazuje názvy bodů a jejich značky, krátký pokyn, upozornění na prototyp a případně syntetická data. **Ovládání** otevře karty bodů a sbalené sekce **Vrstvy**, **Vzdálené cíle** a **Data a nastavení**. Podrobné stavy, tracking, GPS, přesnosti a rezerva 2σ se zapisují do souboru, v AR nejsou ani v rozbalovacím detailu. Červená ikona záznamu zůstává viditelná i při skrytém ovládání.

Tlačítko **Reset** v sekci **Body** vymaže všechny zaměřené i vyřazené body včetně polohy a nejistoty předchozího fitu a restartuje AR sezení; lokalita i vrstvy zůstanou. Platí to i během záznamu: do JSONL se uloží `reset.clearCalibration: true`, takže přehrání také čeká na nové GPS a kompas nebo kontrolní body. Starší záznamy bez tohoto příznaku zachovávají původní obnovu po přerušení AR.

### Výběr kalibračních bodů

`CalibrationSelection.visible` nabízí v jednom seznamu všechny zemní body, i vzdálené, zaměřené a vyřazené. Řadí ČÚZK, ostatní, OSM; v každé skupině upřednostní blízké nezaměřené. Při použitelné poloze doporučí nezaměřený bod ČÚZK hvězdou na kartě i mapě, i když je dál než blízká lampa. OSM označí **OSM: hrubý bod** a nedoporučuje ho, dokud lokalita obsahuje body ČÚZK (ani když jsou všechny zaměřené či vyřazené). Body lze vždy vybrat ručně. Bez bodů ČÚZK může doporučit OSM; bez použitelné GPS seznam zůstane otevřený bez doporučení.

Po kalibraci se vzdálenost bere z přesnější polohy filtru, je-li dostupná. Každá karta nabízí **Zaměřit** (raycast země) i **Zamiř směr**. U vzdáleného bodu směr jen doporučí textem, dovoluje-li to přesnost. Doporučení používá pouze čerstvý fix s přesností do 30 m nebo polohu kalibrovaného filtru; vzdálenost snižuje o hlášenou polohovou nejistotu (`PointCaptureMode.recommended` v `HotspotCore`). Bez GPS či při starém/slabém fixu nezobrazí doporučení, vzdálenost ani pokyn k chůzi. Limit 15 m platí jen pro raycast, nikoli viditelnost bodů či směrové zaměření. Seznam se obnovuje nejvýše 1×/s a karty vznikají při posouvání.

σ polohy, σ natočení a rezerva zůstávají ve `FieldTelemetry` a v rendereru, ale nesleduje je žádná textová telemetrie v UI. Výpočet rezervy z obálky hranic (`BoundaryEnvelope`) se nemění. Podrobnosti se zapisují nejvýše jednou za sekundu do `Diagnostics`.

## Jak aplikace funguje

Aplikace kreslí vrstvy radiace přes kameru, a proto potřebuje polohu iPadu v mapě a směr pohledu. **Kalibrace** z bodů se známými souřadnicemi spočítá posun a natočení AR vůči mapě. GPS a kompas dávají jen hrubý odhad (metry, desítky stupňů), který zaměřené body nahradí.

Každá karta vždy nabízí oba způsoby zaměření:

- **Zaměřit** (poloha): namiř křížek na značku na zemi do 5 m (nejvýš 15 m) a klepni. Aplikace změří, kde značka leží v AR. Je to přesné a dva takové body stačí ke kalibraci i bez GPS a kompasu. Karta pak ukáže **Zaměřeno (poloha)**.
- **Zamiř směr**: namiř křížek na vzdálenou značku a klepni. Uloží se jen směr k bodu, ne jeho poloha. Hodí se pro body, ke kterým nedojdeš (přes 15 m), a zpřesňuje hlavně natočení. Karta ukáže **Směr uložen**.

Kde je to možné, dojdi k bodu a použij **Zaměřit**; **Zamiř směr** je pro vzdálené body či body za překážkou. Hláška „Bod je daleko. Přibliž se, nebo zamiř směr.“ pouze doporučuje, obě tlačítka zůstávají funkční.

Jak opravit chybu:

- Neúspěšné **Zaměřit** (nenalezená zem, roztřesené vzorky) nic neuloží. Přibliž se, namiř níž a opakuj.
- Chybný směr odeber tlačítkem **Vrátit směr**; odhad se přepočítá z ostatních a bod lze zamířit znovu bez resetu kalibrace.
- **Zaměřit** na bodu, který už má směr, směr nahradí polohou, protože poloha je přesnější. Bod nikdy nemá obojí najednou.
- Chybné zaměření polohy vrať šipkou zpět, nebo bod vyřaď tlačítkem minus a přepočítej zbytek. **Reset** smaže všechna zaměření.

**Kontrolní bod** (id s prefixem `CHECK-`) nevstupuje do kalibrace a nabízí jen **Ověřit**; podrobnosti jsou v [Nezávislém ověření kontrolního bodu](#nezávislé-ověření-kontrolního-bodu).

## Kalibrace v terénu

Po zachycení alespoň dvou zemních bodů ukazuje **Body** stav **Geometrie dobrá / slabá / nedostatečná**. `CalibrationCheck` hodnotí úhlovou nejistotu geometrie, ne reziduum fitu: dobrá vyžaduje σ natočení ≤ 0,5° a modelovou vodorovnou chybu ≤ 1 m ve 50 m; slabá σ ≤ 2° a chybu ≤ 3 m; ostatní je nedostatečné. Chyba = `50 × σ_natočení_v_radiánech + největší_σ_vzorku`; σ vzorku zahrnuje případné zhoršení vzdáleným raycastem. Jde o orientační hodnocení rozložení a nejistoty bodů, nikoli změřenou přesnost nebo kovarianci filtru. Základna pod 4 m je vždy nedostatečná. Téměř kolineární body sníží hodnocení o stupeň (nejvýše na nedostatečné), protože ztěžují určení chybného bodu. Panel pak ukáže **Body jsou v řadě. Zaměř bod dál a mimo řadu.** Slabá či nedostatečná geometrie doporučí **Zaměř bod dál od ostatních.** Hodnocení nemění přijetí kalibrace ani váhy filtru.

Událost `calibration_check` v místním `Documents/Diagnostics` JSONL obsahuje `geometry_quality` (`good`, `weak`, `insufficient`), `geometry_working_distance_m`, `geometry_predicted_horizontal_error_m` a `maximum_point_sigma_m` vedle stávajících `baseline_m`, `geometry_heading_sigma_deg`, `fit_heading_sigma_deg` a `near_collinear`. Nedostupná čísla jsou `unavailable`. Po resetu nebo odebrání vzorku pod dva body ukazatel zmizí; samotná směrová zaměření jej nezobrazí.

Ukazatel zatím nebyl ověřen na fyzickém iPadu. V **Ovládání → Body** ověřte, že před druhým zemním vzorkem chybí, po něm se zobrazí a po vrácení vzorku pod dva či resetu zmizí. Porovnejte krátkou a dlouhou základnu s podobnými σ i tři body v řadě s trojúhelníkem; řada musí dostat horší třídu a vlastní nápovědu. V místním JSONL zkontrolujte třídu a odhad v 50 m, pak skutečnou odchylku ověřte nezávislým bodem. Přijatá kalibrace se σ natočení 8,2° musí být nedostatečná.

Omezení fúze, přesný význam resetů a postup nezávislé kontroly při chůzi popisuje [fúze polohy a ověření v terénu](../../docs/research/fuze-polohy-gps-arkit.md). Výzkumné simulace nepředstavují měření této aplikace na iPadu.

Je-li GPS dostupná, před zaměřením se doporučuje 20 sekund stát pod volnou oblohou. Informační GPS panel zabírá jeden krátký řádek a neblokuje ovládání. Zobrazuje:

- **GPS se ustaluje (N s). Body zaměříš hned.** během přípravy;
- **Čekám na GPS. Body zaměříš i bez ní.** bez fixu;
- **Povol polohu…** nebo **Zapni přesnou polohu…** s tlačítkem **Nastavení** při chybě oprávnění;
- **GPS je slabá. Zaměř dva známé body kamerou.** při slabém signálu.

Panel zmizí po přípravě nebo kalibraci dvěma body. Čekání neodstraní systematickou chybu GPS ani nezaručí přesnost. Přesnost GPS a fáze přípravy se ukládají do diagnostiky.

1. Miřte na texturovanou zem do normálního sledování (`normal`).
2. Držte křížek na prvním známém zemním bodu (`ground`), ideálně z blízkého seznamu (viz [Výběr kalibračních bodů](#výběr-kalibračních-bodů)), a v **Bodech** klepněte na jeho **Zaměřit**. Každý bod má vlastní tlačítko a stav. Aplikace pořídí 7 raycast vzorků po 100 ms do 15 m; vyžaduje rozptyl pod 25 cm, přičemž nad 8 m limit stoupá o 3 cm/m. Ideální vzdálenost je do 5 m. Vzorek z 8–15 m se přijme a uvede v diagnostice, ale jeho nejistota roste: ke σ bodu se kvadraticky přičítá 5 cm/m nad 8 m (`GroundSampling.sigma`; v 15 m je přírůstek +0,35 m), takže ve fitu váží méně. `controlTap.range` ukládá vzdálenost kamery od zásahu; starší záznamy bez pole zůstávají platné a přehrání stejné. Nenalezená zem či kolísání nic neuloží a karta dál nabízí **Zaměřit**. Přibližte se, zamiřte níž a opakujte, případně použijte **Zamiř směr**; neúspěch bod do směrového režimu nepřepne. Diagnostika zaznamená každý pokus. Nastavení ARKit se nemění (`planeDetection` horizontal, bez meshe).
3. Přejděte k druhému prostorově oddělenému zemnímu bodu nebo na něj zamiřte a opakujte postup. První bod se jen uloží, protože sám neurčí natočení. Dva různé body spustí dávkový rigidní fit, který se použije po přijetí kontrolou konzistence (`CalibrationCheck`) a uzamkne zarovnání vůči GPS i kompasu.
4. Zarovnání ověřte na **třetím, nezávislém** kontrolním bodu.
3a. **Test mimo skutečnou lokalitu:** po importu `site.json` z `scripts/make_field_test_site.py` stůjte na prvním zemním bodě, zamiřte na druhý a stiskněte **Place site here (stand on A, aim at B)**. Lokalita i vrstvy se přesunou tak, aby první bod odpovídal GPS poloze a druhý směru kamery. Vyžaduje `normal`, inicializovaný filtr s nejistotou natočení < 30° a čerstvou GPS s přesností ≤ 25 m. Pak zaměřte oba body.
4a. Po zaměření karta ukáže **Zaměřeno (poloha)** a diagnostika číselné reziduum. Jakmile jsou dostupné poloha, natočení a zem, AR zobrazí pojmenované zemní body. Před kalibrací jsou značky ztlumené a orientační, protože GPS/kompas se mohou mýlit o metry a 10–20°; miřte na skutečnou značku, ne její přibližný obraz v AR. Po kalibraci dvěma body jsou značky běžně jasné: zaměřené zelené, doporučený bod modrý, ostatní nezaměřené oranžové. Filtr pak kompas nepoužívá až do resetu sezení nebo **Nového běhu**. Rozhodnutí seznamu, doporučení a přibližného či kalibrovaného vykreslení se bez souřadnic zapisují do místního `Documents/Diagnostics` JSONL.
5. **Z jednoho stanoviště:** vyčkejte na GPS, kompas a sledování `normal`. Zaměřte křížkem skutečnou patku lampy nebo jinou známou značku, nikoli její přibližnou AR značku, a klepněte na **Zamiř směr** na kartě. Totéž opakujte pro další prostorově oddělené body bez chůze k nim. Karta směr jen doporučí krátkým textem („Bod je daleko. Přibliž se, nebo zamiř směr.“), když je bod podle použitelné polohy mimo dosah raycastu (nad 15 m, u dost přesného bodu už nad 8 m); obě tlačítka zůstávají a příliš nejistý směr aplikace odmítne. `distantTarget` používá stejná pravidla v sekci **Vzdálené cíle**.

Směrové zaměření vyžaduje `atan(σ_bodu / vzdálenost) ≤ 15°` a vzdálenost alespoň 1 m. Pro OSM lampu se σ 3 m je minimum asi **11,2 m**. K nejistotě bodu se kvadraticky přičte **1°** za míření; filtr použije výsledný rozptyl i vlastní kovarianci polohy, takže nejistotu GPS nezapočítá dvakrát. Ve 20 m má OSM lampa asi 8,6° nejistoty včetně míření, tedy jen **hrubý směr**, nikoli přesné vytyčení. Body ČÚZK se σ 0,144 m jsou přesnější. Dva různé směry zpřesní natočení při výchozí GPS poloze; alespoň tři dobře rozložené mohou společnou aktualizací polohy a natočení v EKF zpřesnit i polohu. Nejde o globální řešič resekce: záleží na výchozím odhadu a geometrii, téměř shodné směry nestačí. Ověřte nezávislou značkou.

Směrové zaměření není zemní vzorek. Pokud kalibrace neprojde, nejprve vraťte chybný zemní vzorek nebo resetujte; do té doby aplikace další směr nepřijme. Bod s uloženým zemním vzorkem, i vyřazeným, nelze současně zaměřit směrem. Stejný bod nelze do odhadu přidat směrem podruhé, protože opakované klepnutí by falešně snížilo nejistotu.

Po uložení karta ukáže **Směr uložen** a **Vrátit směr**. Vrácení bez resetu obnoví filtr do stavu před prvním směrem a znovu použije zbývající směry v původním pořadí, vždy z místa a času pořízení. Pak filtr posune na současnou polohu, takže pozdější chůze nezkreslí úhly. Odometr zachová délku cesty mezi směry i nejistotu z chůze, přestože se uživatel mohl vrátit na stejné místo.

GPS ani kompas z mezidobí se nepřehrávají; další fixy filtr opraví, ale po zemním fitu už zarovnání neovlivní. Opětovně odmítnutý směr se zahodí a uvede v `bearing_removed.dropped_bearings`, poté ho lze znovu zamířit. **Zaměřit** nahradí uložený směr zemním vzorkem. Nový zemní fit, vyřazení bodu či vrácení vzorku přepočítá odhad jen ze zemních vzorků a smaže směry, které lze znovu zaměřit. Vrácení se zapíše jako `removeBearing` do senzorového záznamu a přehraje ve stejném okamžiku; diagnostika bez souřadnic zaznamená `bearing_removed` a `bearing_replaced_by_ground`. Samotné směry nezamykají zemní fit, takže GPS a kompas zůstávají výchozí oporou. Po zemním zámku ho výslovně zaměřené směry mohou zpřesnit, ale GPS ani kompas zarovnání neposunou.

Každý pokus zapisuje `bearing_sighting` do místních `Documents/Diagnostics` JSONL: `point_id`, `distance_m`, `angular_sigma_rad`, `accepted`, `reason`. Nedostupné hodnoty jsou `unknown`; nové události neobsahují souřadnice. Zapnutý senzorový záznam navíc ukládá přijatý `bearing` (čas, id bodu, AR azimut) pro shodné přehrávání. Starší záznamy zůstávají čitelné, nové záznamy se směry vyžadují tuto verzi aplikace.

**Inicializace směru bez kompasu:** Pokud kompas hlásí nepoužitelnou nejistotu (> 25°), tlačítko **Zamiř směr** funguje i bez inicializovaného filtru, stačí normální sledování. Aplikace ukládá směry z jednoho stanoviště (`BearingInitializer` v `HotspotCore`). Při alespoň **2 dobře rozložených směrech s GPS** jako slabým odhadem polohy nebo **3 dobře rozložených směrech bez GPS** vyřeší natočení i polohu a inicializuje EKF včetně korelované kovariance.

Aplikace odmítne geometrii s úhlovým rozpětím pod 25°, výslednou nejistotou natočení nad 15° nebo polohy nad 50 m, případně s degenerací na nebezpečné kružnici. Pokud je jeden směr odlehlý a ostatní se dostatečně shodují, vyřadí ho a umožní zaměřit znovu. Jinak čeká na další směr nebo reset. V AR se stav ukazuje krátkým pokynem v řádku nápovědy, například *Kompas je nepřesný. Zamiř 2–3 vzdálené body.*, *Zamiř ještě 1 bod z jiného směru.*, *Malý úhel směrů. Zamiř bod bokem.* nebo *Směry nesedí. Zamiř další bod nebo resetuj.*

Každý pokus zapisuje do místní diagnostiky událost `bearing_initialization` bez souřadnic. Obsahuje stav, počty směrů, inliery/outliery, úhlové rozpětí, σ a χ². Inicializace ze směrů nezapíná zámek zemního fitu. Po ní lze přidat další směry nebo provést zemní kalibraci. Změna nebyla ověřena na fyzickém iPadu.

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

Slabá či chybějící GPS kalibraci neblokuje. Karty i **Zaměřit** a **Zamiř směr** jsou dostupné hned po importu lokality při `normal` (ne během jiného zaměření či přehrávání). Dva kamerou zaměřené zemní body spustí rigidní fit a zamknou zarovnání bez GPS i kompasu; pozdější fixy jím nepohnou. Bez obou hrubých odhadů se značky a vrstvy zobrazí až po kalibraci.

Dříve volba mezi **Zaměřit** a **Zamiř** používala i slabý či zastaralý fix, takže chyba GPS v desítkách metrů změnila všechny karty na **Zamiř**. Bez kompasu se směry pouze ukládaly do získání více různých směrů a opakované klepnutí na bod hlásilo, že směr už existuje; zemní zaměření nezávislé na GPS se nenabízelo. Issue #100 odstranil automatické přepínání: karta vždy nabízí **Zaměřit** i **Zamiř směr** a `PointCaptureMode.recommended` směr jen stručně doporučí z použitelné polohy. Neúspěšný raycast doporučení nemění.

**Přesunout lokalitu sem** (test mimo skutečnou lokalitu) GPS a kompas potřebuje dál a při jejich chybě to řekne; samotné kalibraci to nevadí.

**Diagnostika:** `capture_attempt` zaznamená fázi přípravy GPS (`gps_phase`), přesnost (`gps_accuracy_m`), kvalitu polohy pro výběr (`gps_selection_quality`), stav filtru a tracking, režim (`capture_mode`: vždy `ground`; směr používá `bearing_sighting`), doporučení (`suggested_mode`: `ground`/`bearing`), dříve uložený směr (`had_bearing`) a blokaci (`blocked_reason`: `busy`, `replaying`, `tracking_not_normal`, `point_not_selected`, `none`). Blokovaný pokus přidá `capture_result` s `outcome: blocked` a stejným důvodem. Směrové zaměření (`bearing_sighting`) a **Přesunout lokalitu sem** (`site_placement_attempt`) zapisují stejná pole GPS; události neobsahují souřadnice.


## Mapa s ortofotem a kontrolní body z leteckého snímku

**Map** v horní liště otevře celou obrazovku mapy (`App/MapView.swift`, `App/OrthophotoMapView.swift`, `App/MapContent.swift`). Kamera a AR dál běží na pozadí; **Close** vrací do AR.

- **Podklad:** ortofoto ČÚZK (Ortofoto ČR), služba `ORTOFOTO_WM` ve Web Mercatoru EPSG:3857, dlaždice `https://ags.cuzk.gov.cz/arcgis1/rest/services/ORTOFOTO_WM/MapServer/tile/{z}/{y}/{x}` přes `MKTileOverlay`. Licence CC BY 4.0, atribuce „© ČÚZK“ v rohu. **Orthophoto / Apple Maps** přepne na běžnou mapu Apple. Dlaždice končí na zoomu 20, což omezuje nejbližší přiblížení.
- **Vrstvy:** plocha průzkumu jako tyrkysový přerušovaný konvexní obal všech vrstev včetně rohů rastrů `quad_lonlat`; volitelné **Isolines** (barvy jako v AR); kontrolní body podle σ (≤ 0,15 m zelené, ≤ 0,3 m žluté, jinak šedé); zaměřené body s fajfkou (`FieldModel.sampledPoints`); vzdálené cíle se zaměřovačem; poloha uživatele; **Follow heading** pro sledování polohy i směru.
- **Přesun lokality:** při `relocation` v `site.json` (také po **Place site here**) mapa ukazuje body i vrstvy po přesunu (`SitePackage.Relocation.apply`).
- **Výběr bodu:** karta po klepnutí ukáže σ, stav zaměření, `note` a navigaci od uživatele, např. „22 m, 40° right“ (doprava), „left“ (doleva), „straight ahead“ (rovně) či „behind you“ (za vámi). Bez kompasu ukáže skutečný azimut. Výpočet vzdálenosti po kouli, azimutu, relativního směru, barvy σ a obrysu je v `HotspotCore/MapNavigation.swift` s testy.
- **Bez sítě:** dlaždice chybí (prázdné pozadí), ale body, obrys, izolinie, poloha i navigace fungují dál díky lokálním výpočtům.

### Výběr kontrolního bodu na leteckém snímku

Kde chybí katastrální či geodetické body, vyberte bod na ortofotu (roh chodníku, patka lampy, roh poklopu). Chyba ortofota je kolem 0,2 m; ruční výběr počítá σ = 0,3 m.

1. Na ostrém pozemním prvku ortofota dlouze podržte prst. Vznikne zemní bod `ORTHO-<n>` (`kind: ground`, `sigma: 0.3`, `note: "picked on orthophoto"`) v EPSG:3045. U přesunuté lokality se uloží souřadnice před přesunem, takže bod zůstane v místě výběru.
2. Jsou-li body zaměřené, aplikace upozorní, že úprava kontrolních bodů restartuje kalibraci a smaže vzorky. Vyberte proto všechny body před zaměřováním.
3. Na kartě bodu tlačítko **Sample <id> in AR** vybere bod a zavře mapu; v AR ho zaměřte tlačítkem **Sample <id>** v sekci Calibration stejně jako ostatní zemní body.
4. Body z ortofota smažete na kartě přes **Delete** (s potvrzením); původní body z `site.json` mapa nesmaže.
5. Úpravy se ukládají do `Documents/site-edited.json`, původní `site.json` zůstane. **Export site.json** nabídne aktuální lokalitu přes share sheet k přiložení k výsledkům; načtěte ji přes **Import → Site / calibration JSON**.

Úpravy jsou neměnné kopie: `SitePackage.adding`, `removing`, `pickedPoint` a `encodedJSON` v `HotspotCore/SiteEditing.swift` vracejí nový balíček a jsou pokryté testy (přidání, odebrání, jedinečné id, převod lat/lon → EPSG:3045 tam a zpět i s přesunem, shoda kódování se `SitePackage.load`). Do aplikace je přebírá jediná metoda `FieldModel.replaceSite`, která zachová načtené vrstvy. Během záznamu senzorů, kalibrace nebo přehrávání jsou úpravy zablokované.

### Veřejné kontrolní body do 50 m od iPadu (automaticky na zařízení)

iPad si sám podle aktuální GPS polohy hledá veřejně dohledatelné body v okolí, bez přípravy `site.json` na Macu (`App/NearbyControlPointService.swift`, výpočetní část `HotspotCore/NearbyControlPoints.swift`).

**Kdy a co se posílá.** Vyhledávání běží se zapnutým mapovým přepínačem **Look up public points within 50 m** (výchozí stav, ukládá se v `UserDefaults`) a polohou s přesností ≤ 30 m. Polohu poskytuje živé AR nebo mapa; přesná poloha se službám neposílá. Střed dotazu se zaokrouhlí na mřížku 0,0002° × 0,0003° (asi 22 × 21 m) a hledá se v poloměru 100 m. Toto zpracování je trvale uvedeno na mapě i v oprávnění polohy (`Info.plist`). Výsledky jsou jen v paměti; `URLSessionConfiguration.ephemeral` nemá diskovou cache a nic se nezapisuje do logů či souborů. Vypnutí přepínače zruší běžící dotaz.

**Opakované dotazy.** Výsledek pokrývá 50 m, dokud uživatel neujde asi 35 m od zaokrouhleného středu (`NearbyCache.queryRadius − 50 m − zaokrouhlení`) a výsledek není starší 30 minut. Automatické dotazy mají odstup nejméně 20 s, po selhání 60 s. **Refresh** obchází cache, nejvýše jednou za 5 s. Běží vždy nejvýše jeden dotaz; Overpass servery se zkoušejí postupně. Starší i neúplné výsledky zůstávají v paměti, zobrazují se offline a filtrují podle aktuální polohy. Mapa uvádí zdroj a důvod selhání (např. bez sítě, timeout, přetížený server).

**Zdroje skutečně dotazované z iPadu:**

| Zdroj | Dotaz | σ v aplikaci |
| --- | --- | --- |
| ČÚZK BodovaPole: PPBP (vrstva 42), ZPBP (18), ZhB (38) | ArcGIS REST `query` s `geometryType=esriGeometryPoint`, `inSR=4326`, `distance=100`, `outSR=4326`, `datumTransformation=1623`; pole podle vrstvy (`CISLO`, `CISLO_KU`/`ZTLTL`, `PRESNOST`, `GEODETICKE_UDAJE`, `NAZEV_KU`) | √(σ značky² + 1 m²): PPBP třída 3 → 1,01 m, ZPBP/ZhB → 1,00 m |
| OpenStreetMap přes Overpass API (`overpass-api.de`, záložně `overpass.private.coffee`, `maps.mail.ru`) | uzly `man_made=survey_point`, `manhole=*`, `emergency=fire_hydrant`, `highway=street_lamp`, `power=pole/tower`, `historic=boundary_stone/wayside_cross` v okruhu 100 m | 3 m (odhad, OSM uvádí přesnost jen výjimečně) |

**Transformace a přesnost.** Body ČÚZK používají S-JTSK (EPSG:5514). iPad nemá PROJ ani opravnou tabulku S-JTSK/05, proto souřadnice převádí server ČÚZK Helmertovou transformací EPSG 1623 „S-JTSK to ETRS89 (1)“. Její udávaná přesnost je 1 m; aplikace ji vyžaduje parametrem `datumTransformation`.

Ověřeno 5. 12. 2026 na bodu PPBP 727181-963: výstup serveru se shoduje s `pyproj` při stejné transformaci na < 1 cm. Od přesné transformace s opravnou tabulkou (0,035 m) se liší o 0,11 m. Do σ bodu se přesto započítává celý 1 m. Body ČÚZK získané přímo iPadem proto mají σ ≈ 1 m (na mapě šedé); body z Python kroku `controlpoints` s opravnou tabulkou mají přesnost v centimetrech.

Pak se zeměpisné souřadnice převádějí do EPSG:3045 jako jinde v aplikaci (`Projection.utm33`, test proti `pyproj` s přesností 1 cm). OSM používá WGS 84; rozdíl od ETRS89 (asi 0,9 m v roce 2026) zahrnuje σ 3 m. Data OSM přidávají dobrovolníci, karta na to upozorňuje a seznam vždy řadí ČÚZK před OSM.

**Výběr 50 m.** `NearbySelection.within` počítá vzdálenost po kouli od GPS, ne obdélníkem: bod 45 m na sever a 45 m na východ (63,6 m) skryje. GPS má chybu několika metrů, takže body u hranice jsou nejisté. Aplikace nezaručuje nalezení bodu; prázdný stav nabídne alternativy: popojít, dlouhý stisk na ortofotu či vzdálený cíl.

**Postup v terénu.**

1. Otevřete **Map**. `MapInitialFocus` zvolí polohu iPadu, jinak kalibrační bod, jinak celou lokalitu. Dorazí-li poloha později, mapa se na ni přesune, pokud jste ji mezitím neposunuli. Modrý přerušovaný kruh značí 50 m; **Center on me** vrací mapu k vám. Modré trojúhelníky označují ČÚZK, fialové otazníky OSM. Bez vybraného bodu je vlevo dole seznam nejbližších bodů se vzdálenostmi.
2. Klepnutí otevře kartu s názvem, zdrojem, σ, identifikátorem v rozbalovacím **Details**, navigací (např. „12 m, 30° right“), poznámkou a odkazem **Description sheet** (místopis ČÚZK) či na uzel OSM.
3. **Use for calibration** přidá zemní kontrolní bod (`SitePackage.registryPoint`) s identifikátorem jako Python krok (`PPBP-<k.ú.>-<číslo>`, `ZPBP-<ZTLTL>-<číslo>`, `OSM-<id uzlu>`), σ včetně transformace a poznámkou „Added on iPad from …“. Existující bod se nepřidá znovu. Jsou-li body zaměřené, aplikace se zeptá, protože úprava restartuje kalibraci. Obnovení sítě kalibraci ani záznam neresetuje; přidání je během záznamu, kalibrace i přehrávání blokované.
4. Dojděte k bodu podle karty a místopisu, klepněte na **Sample <název> in AR**, namiřte v AR na značku a v **Calibration** stiskněte **Sample**. Registrované body lze na mapě smazat jako body z ortofota.

**Lokalita a radiační data se nepřesouvají.** Přidání bodu nemění `origin` ani `relocation` (`hasSamePlacement` zůstává pravda); vrstvy zůstanou na místě. Bod si zachová skutečnou polohu. U přesunuté lokality (**Place site here**) se uloží souřadnice před přesunem, takže bod zůstane na skutečném místě a karta upozorní, že vrstvy jsou přesunuté. Body dál než 10 km od případně přesunutého počátku odmítne aplikace s vysvětlením, že vrstvy zůstávají v místě měření a kalibrace u vás by je nepřinesla.

**Omezení:** funkce zatím nebyla ověřena na fyzickém iPadu. Stejný kód ověřil živé dotazy na ČÚZK a Overpass z Macu, nativní build i unit testy. Body ČÚZK stažené na iPadu mají kvůli Helmertově transformaci σ ≈ 1 m, tedy horší než body z Python kroku. Přesnější možností zůstává `python -m hotspots --steps controlpoints` s opravnou tabulkou.

Lomové body katastru (VFK) se na iPadu nestahují, protože archiv celého k. ú. má desítky MB. Aplikace nepoužívá rohy budov z OSM ani automatické rozpoznání bodů z ortofota. Bod v databázi nemusí být v terénu viditelný; ověřte ho podle místopisu. Karty přidaných bodů zobrazují zdroj a odkaz pouze do restartu aplikace. Poznámka se zdrojem zůstane v lokalitě.

## Záznam senzorů a offline přehrávání

- **Záznam senzorů** vytvoří `sensors-<UUID>.jsonl` (JSON Lines) z čistého filtru a resetovaného AR sezení. Export: **Sdílet záznam** (`ShareLink`).
- **Upozornění na soukromí:** záznam neobsahuje kamerové snímky, ale **obsahuje přesné souřadnice polohy (GPS)**. Sdílejte ho pouze vědomě.
- Záznam má nejvýše **32 MiB** (`32 * 1024 * 1024` bajtů). Opožděné GPS/kompasové údaje lze uložit až **3,0 s** za poslední časové razítko bez změny pořadí; `arPose.yaw` je volitelné (`null` při velkém náklonu).
- **Import → Sensor recording JSONL** přehraje záznam **offline** a zastaví živou kameru i polohu; **Nový běh** vrátí živý režim.
- **Vrstvy z manifestu:** záznam lze pořizovat i s analytickými vrstvami. Jeho první řádek (`context`) může mít `layers`: polygony (dávkové izolinie i nuklidové obrysy) s metadaty se uloží přímo, v rovině lokality před přesunem. PNG rastry se nevkládají; uloží se jejich rohy, relativní cesta ve složce výsledků, velikost a SHA-256 (`RecordedLayers.swift`, `ContentHash.swift`). Při přehrání se rastr použije ze zapamatované složky jen při shodném otisku. Chybějící či změněný rastr se vynechá s varováním, polygony se přehrají vždy. Rastr bez známé cesty se vynechá už při zahájení záznamu a zapíše varování do diagnostiky.
- **Zpětná kompatibilita:** kontext zůstává verze 1. Bez analytických vrstev záznam zůstává jako dřív (bez `layers`); starší čtečky tento klíč ignorují a staré záznamy se přehrají beze změny. Ověřují to `oldFormatRecordingStillDecodes` a `olderReadersIgnoreRecordedManifestLayers` v `app/HotspotAR/Support`.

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

Po zpomalení v terénu ([issue #19](https://github.com/HackFJFI-2026/strazci-mesicniho-svitu/issues/19)) jsme staticky prošli životní cyklus AR sezení, textur, úloh a cache a omezili konkrétní spotřebu. **Únik paměti nebyl prokázán ani vyvrácen:** při úpravě nebyl dostupný iPad ani Instruments. Postup měření uvádí PR #24.

Testovatelná logika je v `Support/Sources/HotspotSupport/RasterTextureBudget.swift`, `RasterImageDecoder.swift` a `OverlayGeometry.swift` (testy `RasterTextureBudgetTests.swift`). Omezení cache je v `HotspotCore/NearbyControlPoints.swift` (testy `NearbyControlPointsTests.swift`). Aplikace je napojuje v `OverlayRenderer.swift`, `GroundTexture.swift`, `LayerImport.swift`, `NearbyControlPointService.swift`, `SensorControllers.swift` a ve dvou řádcích `FieldModel.activate/deactivate`.

- **ARKit zapíná jen potřebné funkce.** `ARSessionController.start` nastavuje world tracking, gravitaci a vodorovné roviny; síť (`sceneReconstruction = .mesh`) zůstává vypnutá. `sceneDepth` běžně neběží. **LiDAR při zaměření** ho na podporovaných zařízeních (výchozí stav zapnuto) aktivuje jen při zaměřování zemního bodu. Ostatní odhady země používají raycasty (`existingPlaneGeometry`, `existingPlaneInfinite`, `estimatedPlane`). Hloubkové mapy potřebují buffery; jejich dopad a uvolnění změřte na zařízení.
- **Rozpočet textur.** `RasterTextureBudget` (`Support`) omezuje rastry dohromady na 8 Mpx (asi 32 MiB v RGBA8 před mipmapami) a každý na delší stranu 2048 px. Při N rastru je limit strany √(8 Mpx / N), takže celkový rozpočet nezávisí na počtu vrstev. Dříve se PNG dekódovala v plné velikosti; obraz 4096 × 4096 zabral asi 64 MiB.
- **Dekódování mimo hlavní vlákno.** Actor `RasterImageDecoder` zmenšuje PNG už při dekódování (`CGImageSourceCreateThumbnailAtIndex`, `kCGImageSourceThumbnailMaxPixelSize`), takže nevznikne bitmapa plné velikosti; dekóduje vždy jeden rastr. `GroundTexture` asynchronně vytvoří texturu přes `TextureResource(image:options:)`. Import ověřuje rozměry pouze z PNG hlavičky (`RasterImageDecoder.pixelSize`).
- **Zrušení a uvolnění.** `OverlayRenderer` načítá textury v jediné úloze označené generací. Nový import, **Clear all layers** či přechod na pozadí (`FieldModel.deactivate` → `renderer.suspend()`) ji zruší a zahodí pozdní výsledek. Po návratu (`activate` → `resume`) načte jen chybějící rastry. Nové načtení zahodí entity včetně jejich meshí, materiálů a textur; opakovaný import stejné kolekce nic nepřestavuje.
- **Výstražný pás bez nových zdrojů.** `WarningBand` (`OverlayGeometry.swift`) jednou uloží body hranic a jednotkové odsazení vrstvy. Změna poloměru pouze přepočítá vrcholy a zapíše je do existující meshe přes `MeshResource.replace(with:)`; počet vrcholů ani entit (jedna na vrstvu) se nemění. Test porovnává výsledek pro každý poloměr s původním `boundaryBand`. Úseky izolinií sdílejí jednotkovou kvádrovou mesh (škálovanou pro úsek) a materiál na vrstvu; dříve měl každý úsek vlastní mesh. Průhlednost a viditelnost se mění jen při změně, ne každý snímek.
- **Ohraničené cache a síť.** `NearbyCache` drží max. 16 oblastí po 512 kandidátech; nový výsledek stejného středu nahradí starý. `NearbyControlPointService.suspend()` na pozadí zruší dotaz a ignoruje polohy do návratu. Uvolnění služby zruší i její `URLSession`.

## LiDAR při zaměření

Přepínač **LiDAR při zaměření (do 5 m)** je nad kartami v **Bodech**. Na iPadu podporujícím `sceneDepth` (`ARWorldTrackingConfiguration.supportsFrameSemantics(.sceneDepth)`) je ve výchozím stavu zapnutý; ve tmě je LiDAR jediným měřením nezávislým na světle. Výchozí hodnota se registruje přes `UserDefaults.register`, takže nepřepíše volbu uživatele. Logiku `CaptureDepthPreference` v HotspotSupport pokrývají testy.

Bez LiDARu (i v simulátoru) je přepínač zakázán s hláškou „Toto zařízení nemá LiDAR.“ Události `app_launch` a `ar_reset` zapisují `capture_depth_enabled` a `capture_depth_supported`; paměť při zaměření sleduje `memory_footprint`. iPad Pro s `sceneDepth` zapíná hloubku jen při zaměřování zemního bodu a vypne ji po dokončení, chybě, zrušení, přerušení kamery, přechodu na pozadí či novém běhu. Změna konfigurace neresetuje tracking ani anchory. Směrová zaměření a průběžný odhad podlahy se nemění; nepodporovaná zařízení a simulátor dál používají původní roviny.

V každém ze sedmi pokusů se zaměřovač přes inverzní transformaci aktuálního obrazu promítne do hloubkové mapy. Použije medián okolí 5 × 5 px při vysoké confidence alespoň 18 z 25 px. Hloubkový skok nad 8 cm nebo 3 % mediánu (platí vyšší mez, například na hraně sloupu) odmítne. Bod musí být pod kamerou, do 5 m a při `normal`; jinak vzorek získá raycastem vodorovné roviny. Celý pokus používá jediný zdroj (viz [Robustní zaměření kamerou](#robustní-zaměření-kamerou)). LiDAR může zachytit jiný povrch než zem: miřte na skutečnou značku a výsledek ověřte na nezávislém bodě.

V [terénním testu 5. 12. 2026](../../docs/ntk-test.md#naměřený-výsledek-na-fyzickém-ipadu) tým zaznamenal jediný LiDAR výsledek s nezávislou vodorovnou chybou 0,40 m. Neověřuje všechny fallbacky ani paměť a životní cyklus hloubky v aktuální implementaci; širší ověření uvádí seznam níže. LiDAR měří hloubku bez světla, ARKit však stále potřebuje vizuální tracking. Baterka pomáhá kameře vidět texturu, nikoli LiDARu. V úplné tmě tracking nemusí být `normal`, což blokuje zaměření. Funkce neslibuje geodetickou přesnost.

Ověření na iPadu a měření paměti:

1. Po čisté instalaci ověřte, že je přepínač v sekci **Body** zapnutý a v `app_launch` je `capture_depth_enabled: true`. Vypněte ho, restartujte aplikaci a ověřte, že zůstal vypnutý (volba uživatele se nepřepíše). S vypnutou volbou zaměřte stejnou značku ve dne i pod lampou a zkontrolujte chování rovin.
2. Ve vzdálenosti přibližně 1 až 5 m opakujte zaměření s baterkou i bez ní. V místních `Documents/Diagnostics` ověřte zdroje a důvody fallbacku. Zkuste okraj sloupu, nekvalitní hloubku a vzdálenost přes 5 m; očekávejte přechod na roviny, nikoli přijetí smíchané hloubky.
3. Během zaměření přepněte aplikaci do pozadí, přerušte kameru a spusťte nový běh. V debuggeru ověřte, že `ARSession.configuration.frameSemantics` po každé cestě neobsahuje `.sceneDepth`, tracking se při běžném zaměření neresetuje a staré anchory zůstávají. Na simulátoru ověřte bezpečný fallback bez LiDARu.
4. Připojte iPad k Xcode a Instruments (Allocations a VM Tracker), případně sledujte Memory v Debug Navigator. Se stejnými vrstvami zaznamenejte klidovou paměť s vypnutým přepínačem, maximum během zaměření a ustálenou hodnotu po něm. Pak se zapnutým přepínačem proveďte alespoň 20 zaměření a cykly přechodu do pozadí a návratu. Sledujte růst základní spotřeby, držené ARFrame/CVPixelBuffer a varování paměti. Vypnutí sémantiky nemusí kvůli cache ARKit ihned snížit rezidentní paměť. Rozhoduje stabilní trend bez hromadění. Skutečné hodnoty je třeba doplnit měřením; syntetické testy ani CI je nepotvrzují.

## Ověřené příkazy a známá omezení

Z kořene repozitáře na Macu s Xcode:

```sh
swift test --package-path app/HotspotCore
swift test --package-path app/HotspotAR/Support
xcodebuild -project app/HotspotAR/HotspotAR.xcodeproj -scheme HotspotAR -configuration Debug -destination 'generic/platform=iOS Simulator' -derivedDataPath .cache/HotspotAR-sim CODE_SIGNING_ALLOWED=NO build
xcodebuild -project app/HotspotAR/HotspotAR.xcodeproj -scheme HotspotAR -configuration Debug -destination 'generic/platform=iOS' -derivedDataPath .cache/HotspotAR-ios CODE_SIGNING_ALLOWED=NO build
```

Workflow `.github/workflows/ipad-checks.yml` spouští oba Swift balíčky a nepodepsaná sestavení pro iOS Simulator i zařízení na macOS. Kontroluje také shodu verze sestavené aplikace s `MARKETING_VERSION`. Verzi určuje `MARKETING_VERSION` a build `CURRENT_PROJECT_VERSION` v projektu Xcode; podepisovací tým si každý vývojář nastavuje lokálně v Xcode. CI neověřuje vzhled ani přesnost na fyzickém zařízení.

**Omezení aktuální verze:**
- Aplikace používá lokální aproximaci roviny země z ARKit raycastu; **neobsahuje** 3D model terénu (DMR) ani stolní (tabletop) náhled; ortofoto je jen v 2D mapě (**Map**), ne v AR. Dávkový a nuklidový rastr už načítá jako PNG, ne jako výškový terén. Volitelné výřezy ortofota jsou součástí karet kontrolních bodů.
- Analytický import podporuje jen schéma manifestu 1 a okolí UTM 33N (6–24° východně, 0–84° severně); rozsah vrstvy musí zůstat do 10 km od počátku. Mapa s ortofotem kreslí nuklidové obrysy zatím jednotně fialově; barvy podle nuklidu a legenda platí pro AR a seznam vrstev. Mezi spuštěními se obnoví pouze lokalita s referenčními body. Vrstvy a karty ze složek výsledků je nutné znovu importovat; kalibrace se neukládá.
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

Při zapnutém **Záznamu snímků a klipů** v **Data a nastavení** aplikace ukládá obraz živého AR do `Documents/Diagnostics/Media/`, takže terénní test lze vyhodnotit bez ručního záznamu obrazovky. Výchozí stav je vypnuto kvůli riziku zachycení kolemjdoucích; zapínejte vědomě jen pro test. Implementace: `App/FieldMediaCapture.swift` (ukládání), `HotspotSupport/FieldMediaPolicy.swift` (pravidla, testy `FieldMediaPolicyTests`). `DiagnosticsLog` předává události pozorovateli, takže snímky reagují na události z JSONL.

- **Snímky** `snap-<UTC čas>-<důvod>.jpg` pořizuje `ARView.snapshot`: kamera se značkami a vrstvami bez panelů SwiftUI. Delší strana má max. 1600 px, JPEG kvalitu 0,7; ukládají se po 20 s a při každém `capture_result`, `bearing_sighting`, `calibration_check`, `user_error`, `overlay_snap`, `ar_tracking` mimo `normal` či `alignment_update` s posunem od 0,5 m. Skoky nad 1 km se vynechají jako první GPS fix. Před uzamčením kalibrace (`control_point_locked` není `true`) se vynechají i posuny GPS (`trigger` začíná `gps`), protože překryv tehdy záměrně sleduje GPS. Test 5. 12. vytvořil 91 téměř stejných `jump_gps` snímků za 90 s; pravidelné snímky tento úsek pokrývají. Mezi snímky jsou nejméně 3 s.
- **Klipy** `clip-<UTC čas>-<důvod>.mp4` trvají 15 s, zachycují celou obrazovku včetně panelů bez zvuku. ReplayKit `startClipBuffering` / `exportClip` drží poslední sekundy v paměti a zapíše je až při exportu 5 s po události: klip tedy ukazuje asi 10 s před ní a 5 s po ní. Vzniká po odmítnutém zaměření či `Zamiř`, kalibraci odmítnuté kontrolou konzistence, `user_error` a posunu zarovnání > 1 m. První pravidelný klip vznikne po 60 s, další po 5 min; odstup je nejméně 45 s.
- **Svolení:** při startu živého AR se iPadOS zeptá, zda smí aplikace nahrávat obrazovku. Svolení platí jen omezenou dobu, proto se otázka může po návratu do aplikace opakovat. Při odmítnutí se zapíše `media_clip_unavailable` a snímky se ukládají dál.
- **Diagnostické události:** `media_snapshot` a `media_clip` obsahují `file` a `reason`; selhání je `media_clip_failed` s `code`. `file` spáruje médium s událostí v JSONL.
- **Limity:** `Media` má max. 600 MiB, nejstarší soubory se mažou první. Zápis zabírá stovky MiB/hodinu, tedy pojme zhruba několik hodin testu. Soubory se nezálohují do iCloudu a mají ochranu `completeUntilFirstUserAuthentication`.
- **Zapnutí a vypnutí:** přepínač **Záznam snímků a klipů** ukládá stav do `UserDefaults` pod klíčem `fieldMediaCapture` (výchozí `false`). Dokud je záznam zapnutý, ukazuje panel v kameře červený štítek **Ukládám snímky a klipy do iPadu**. Vypnutí za běhu hned zastaví bufferování klipů (`stopClipBuffering`) i pravidelné snímky. Každá změna se zapíše jako `media_capture_setting`.
- **Přehrávání a nový běh:** import záznamu senzorů média zastaví. **Nový běh** je obnoví, je-li přepínač zapnutý, i pokud se zapnul během přehrávání. Každý start/stop má nové číslo relace; čekající klip se po `stop()` zahodí a nepřenese do další relace. Další klip čeká na dokončení zápisu předchozího i po rychlém vypnutí a zapnutí.
- **Teplota:** když iPad hlásí `thermal_state` serious nebo critical, klipy se pozastaví (`media_clip_paused`) a po ochlazení se obnoví (`media_clip_resumed`). Snímky běží dál. Spotřebu paměti během dlouhého běhu ukazuje událost `memory_footprint` (viz níže).
- **Stažení:** `scripts/ipad_pull_diagnostics.sh` kopíruje celou složku `Diagnostics` včetně `Media` a v souhrnu vypíše počty snímků a klipů (`media_snapshots`, `media_clips` v `summary.json`).
- **Offline HTML report:** po stažení spusťte z kořene repozitáře následující příkazy a v `DIAG` nahraďte časovou značku skutečnou složkou snímku. Xcode ani iPad už k vytvoření reportu nejsou potřeba.
  ```sh
  DIAG=".cache/ipad-diagnostics/<UTC-timestamp>/Documents/Diagnostics"
  python3 scripts/ipad_diagnostics.py report "$DIAG"
  open "$DIAG/media-report.html"
  ```
  Příkaz `report` zapíše jediný soubor `media-report.html` přímo do zvolené složky `Diagnostics`. Statická stránka nepoužívá JavaScript, síť ani externí písma a média otevírá relativní cestou `Media/…`, takže složku lze prohlížet offline. Běhy jsou seskupené podle `run_id` i přes pokračovací `diag-*.jsonl` soubory. U každého snímku a klipu je jeho čas, `reason`, nejbližší předchozí relevantní událost nejvýše 10 s stará a její bezpečná pole (`outcome`, `decision`, `reason`, `delta` a další užitečné stavové údaje). Horní souhrn počítá média podle důvodu a vypíše události bez dostupného souboru i soubory bez události; prořezaná média proto nezabrání prohlédnutí zbytku. Běh bez médií je označený s poznámkou, že přepínač **Záznam snímků a klipů** byl pravděpodobně vypnutý. Nedokončené či nečitelné JSONL řádky report přeskočí a jejich počet uvede.

Textové podrobnosti procházejí povoleným seznamem: report nezobrazuje zeměpisnou šířku ani délku, souřadnice, názvy bodů, `point_id` či OSM identifikátory. Snímky a videa se neupravují a zachycují obrazovku iPadu.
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

Od verze 0.1.11 fit zamyká zarovnání vůči GPS a kompasu; podrobnosti přijetí bodů a zámku uvádí [Zámek po kalibraci a vrácení bodu](#zámek-po-kalibraci-a-vrácení-bodu). GPS dál slouží mapě a diagnostice, ale kalibrovaný obsah neposune ani neotočí. Nejistota VIO s chůzí roste a zarovnání může změnit nové zaměření, vyřazení bodu či ruční zamíření vzdáleného cíle. První fit se použije hned, další ruční změny plynule sdílejí značky i vrstvy; Replay používá stejné vyhlazování.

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

Terénní diagnostika verze 0.1.11 odhalila posun zarovnání GPS i po kalibraci, návrat či vyřazení bodu s posunem asi 200 m zpět na GPS a skoky překryvu po 12–15 s bez kalibrace. Zámek se dříve zapínal až po rigidním fitu nejméně dvou bodů. První bod, opakované zaměření téhož bodu i druhý bod odmítnutý kontrolou přitom už ovlivnily filtr jednobodovou korekcí, ale neaktivní zámek dovolil dalším GPS fixům posunout zarovnání. U lamp OSM se σ 3 m a krátkou základnou mohl druhý bod kvůli geometrii zůstat odmítnutý. Další příčinou byl reset filtru po vrácení bodu bez přijaté sady: znovu se inicializoval z GPS daleko od kalibrovaného rámce.

Nyní platí:

- **Zemní body se použijí jen jako přijatá sada.** Dokud `CalibrationCheck` nepřijme alespoň dva body, zaměření se uloží (karta ho ukáže jako zaměřené), ale zarovnání zůstává na GPS a kompasu se ztlumenými značkami. Po přijetí se filtr sestaví ze všech uložených bodů a zamkne zarovnání vůči GPS i kompasu. Zámek tedy trvá, kdykoli je fit zobrazený.
- **Slabá geometrie se přijme a zamkne zarovnání.** σ natočení nad 5° při základně alespoň 4 m kalibraci sama neodmítne; `geometryWeak` ji označí jako slabou. Mez přípustné geometrické nejistoty `CalibrationCheck.maximumHeadingSigmaDeg` je 20°. Kratší základna projde jen při σ natočení ≤ 5°: přesné body vzdálené 2 m se σ 0,03 m (asi 1,2°) projdou i s minimální σ záchytu 0,1 m (asi 4,1°), lampy OSM se σ 3 m nikoli. Chybějící rotace (např. splývající AR zásahy) se dál odmítá. Kolinearita sama o sobě odmítnutí nezpůsobí, protože body v řadě mohou určit rovinnou rotaci. Souhlasně zaměřené dvě OSM lampy se σ 3 m a základnou 14,7 m (asi 16,5°) projdou; projdou i tři body se základnami 14,7 / 15,0 / 29,7 m (asi 8,2°). Malé reziduum nepotvrzuje přesnost; ověřte ji nezávislým bodem.
- **Neshodná zaměření se odmítají**, překročí-li χ² limit a největší reziduum fitu či kontroly vynechaného bodu 1 m. Nejistota fitu sama o přijetí nerozhoduje a v diagnostice je omezena na 180°. Neurčí-li tři body jediného podezřelého, ale jedna dvojice má nejsilnější významný rozpor vzdáleností, nápověda ji pojmenuje (např. *Body A a C nesedí, zaměř je znovu.*).
- **Vrácení nebo vyřazení bodu:** zbývají-li alespoň dva kontrolou přijaté body, zarovnání se přepočítá z nich. Jinak poslední platné zarovnání zůstane **zmrazené** a uzamčené vůči GPS i kompasu; nápověda ukáže *Zarovnání je zmrazené, překalibruj body.* Odporují-li zbylé body kontrole, překryv se skryje a aplikace dál žádá vrácení bodu, ale zarovnání se nevrací na GPS. Bez předchozího fitu vrácení bodu zarovnání nezmění. Zmrazení ukončí nová přijatá sada, reset kalibrace, reset AR nebo nový běh.
- **Bez kalibrace se překryv neposouvá skokově.** GPS a kompas se vykreslují pomaleji (`RenderSmoother.Response.approximate`: konstanta 4 s, max. 0,5 m/s a 3°/s), takže několikametrové kroky působí pozvolna. Značky jsou do kalibrace ztlumené. Poté platí původní rychlé vyhlazení (`calibrated`: 0,35 s, 2,5 m/s, 30°/s). `hotspot-replay` používá stejné nastavení.
- **Diagnostika:** první GPS a kompasový fix v `alignment_update` mají spouštěče `gps_initialization` a `heading_initialization`, takže posun od nulového rámce (často kilometry) nezkreslí maxima korekcí `gps` a `heading`. Každá změna včetně `remove_point`, `exclude_point`, `calibration_reset` a `ar_reset` zaznamená spouštěč a posun u uživatele (`delta_position_at_user_m`, `delta_heading_deg`). `initialized` značí zobrazitelné zarovnání, `alignment_frozen` zmrazený fit.
- **Důvod kontroly:** `calibration_check.decision_reason` rozlišuje `accepted_weak_geometry`, `rejected_inconsistent`, `rejected_degenerate`, běžné `accepted` a `insufficient` (méně než dva vzorky). `geometry_weak` doplňuje geometrickou nejistotu; `suspect_pair_ids` obsahuje případnou dvojici. `suspect_id` uvádí její oba identifikátory spojené `or`, aniž určí viníka.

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
