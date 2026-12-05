# HotspotAR – nativní iPad AR prohlížeč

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

**Vlastní `site.json` balíčku má vždy přednost.** Před importem složky aplikace zjistí, zda složka nese vlastní lokalitu (klíč `site` v manifestu, jinak sourozenecký `site.json`; `AnalysisResultsFolder.packageSite`). Rozhodnutí dělá `ResultsImportDecision.decide` v `HotspotCore` (testy `ResultsImportDecisionTests`): když se lokalita balíčku liší od načtené, nahradí ji a staré vrstvy zahodí (stav „Loaded the folder's site.json with N ground point(s)… The previous site and its layers were replaced.“); když je stejná (druhá složka téhož datasetu), vrstvy se přidají. Dřívější past, kdy zapamatovaná nebo vestavěná lokalita způsobila, že se body z balíčku nenačetly, tím zmizela; **Clear all layers** před importem už není nutné. Přímý import **Site / calibration JSON** lokalitu nahradí vždy. Zapamatovaný stav se ukládá až po importu, takže po restartu se obnoví právě naposledy importovaná lokalita.

Složka bez vlastního `site.json`: manifest při prvním importu po vymazání odvodí lokalitu ze středu mřížky a převede svůj `relocation` do jediné konfigurace `SitePackage.Relocation`. Při přidávání do neprázdné kolekce nebo po výslovném importu lokality zůstává dosavadní lokalita i přesun pro všechny vrstvy společný. Kladné stupně manifestu jsou po směru hodinových ručiček vůči skutečnému severu; kladné `rotationDeg` v `site.json` jsou proti směru hodinových ručiček v projektované rovině. Převod zahrnuje změnu znaménka a rozdíl konvergence poledníků. `SitePackage.placed` přesouvá obrysy i rastry stejným postupem. Pro jiný dataset použijte **Clear all layers**, vyberte druhou složku a znovu kalibrujte; aplikaci není nutné sestavovat znovu. Pro vlastní kontrolní body vložte `site.json` přímo do složky výsledků, nebo načtěte lokalitu samostatně a pak manifest.

Limity importu jsou 32 MiB pro jeden manifest se soubory a pro uložené PNG, 64 vrstev manifestu, 256 vykreslovaných položek, souhrnně 4000 vrcholů a 4096 × 4096 pixelů na PNG (kontroluje se jen z hlavičky PNG, bez dekódování). Do AR se rastry dekódují zmenšené podle společného rozpočtu, viz [Paměť a výkon v terénu](#paměť-a-výkon-v-terénu). Dosavadní viditelnost vrstev se při přidání zachová. Celý manifest je atomický; více vybraných GeoJSON se zpracovává jednotlivě. **Clear all layers** vymaže kolekci, nikoli původní soubory. Záznam senzorů analytické vrstvy zahrnuje, viz [Záznam senzorů a offline přehrávání](#záznam-senzorů-a-offline-přehrávání).

### Zapamatování dat mezi spuštěními

Po každém importu lokality, GeoJSON vrstvy nebo složky výsledků, po **Place site here** a po **Clear all layers** aplikace uloží aktuální stav do `Application Support/field-session.json` (mimo složku `Documents`, takže se v aplikaci Soubory nezobrazuje):

- lokalitu včetně kontrolních bodů a případného přesunu z **Place site here**,
- ručně importované GeoJSON vrstvy,
- složky výsledků (nebo vybraný `manifest.json`) jako security-scoped bookmark v pořadí importu, nejvýše 64.

Při spuštění se obnoví pouze lokalita s referenčními body. Staré GeoJSON vrstvy ani složky výsledků se automaticky nenačítají. Bez uloženého stavu se zkusí `site.json` z `Documents`, jinak syntetické demo. Vrstvy pro nový běh importujte znovu. **New run** ukončí případný záznam, vymaže vzorky, vyřazení bodů, kalibraci, přehrávání a načtené vrstvy a resetuje AR souřadnice i kotvy. Referenční body lokality zůstanou. Senzorové záznamy `sensors-*.jsonl` i původní datové soubory zůstanou na disku; nový běh je sám nenačte. Rozpracované zaměření z předchozího AR souřadnicového systému se odmítne podle identity sezení.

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

V sekci **Calibration** má každý zemní bod kartu s výřezem (pokud je dostupný), původem bodu, poznámkou, σ, zdrojem, odkazem **Point description** a přibližnou vzdáleností podle GPS. Rozdělení bodů do skupin popisuje [Ovládací panel v AR](#ovládací-panel-v-ar). **Sample** používá stejných sedm raycast vzorků jako dosavadní kalibrace. Po každém zaměření se přepočítají rezidua všech zaměřených bodů; po alespoň třech zahrnutých bodech se reziduum větší než 3σ označí **Suspicious**. Jde o reziduum vůči fitu, nikoli nezávislé měření přesnosti.

**Exclude and refit** vyřadí bod a znovu vypočte zarovnání pouze ze zbývajících vzorků. Musí zbýt alespoň dva prostorově odlišné body a sledování musí být `normal`; při neúspěchu se původní fit zachová. Vyřazený bod zůstává v kartě označený **Excluded** s odchylkou vůči novému fitu. **Sample again** jej novým zaměřením vrátí do výpočtu. Reset AR, **Reset calibration** nebo **New run** vymaže vzorky i vyřazení; **Undo sample** zapomene jeden bod. Vyřazování je během záznamu a offline přehrávání zablokované, protože dosavadní formát JSONL tuto akci neukládá. Obrázky a metadata se samostatně neukládají; znovu se načtou až při výslovném importu složky výsledků.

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

### Schéma GeoJSON vrstvy

- Standardní GeoJSON `FeatureCollection` v **RFC 7946** (pořadí souřadnic `[lon, lat]`, nikoli `[lat, lon]`), geometrie `Polygon` nebo `MultiPolygon`.
- Volitelná číselná nezáporná vlastnost `level_uSv_h` určuje barvu vrstvy (žlutá < 10, oranžová ≥ 10, červená ≥ 100 µSv/h; bez hodnoty fialová) a popisek v legendě.

## Ovládací panel v AR

Panel vpravo dole (`App/FieldView.swift`) ukazuje vždy jen to, co je potřeba pro aktuální krok: stav sledování a GPS, nejistotu zarovnání, kalibraci a nahrávání. Ostatní je v rozbalovacích sekcích (`DisclosureGroup`), které jsou při spuštění sbalené. Hlavička každé sekce i sbalená stručně říká, co obsahuje:

- **Layers**, např. „2 of 5 shown“: počítá skupiny vrstev stejně jako přepínače (`LayerListView.groups`), tedy jeden importovaný soubor nebo skupinu výsledků jako jednu položku. Sbalení sekce viditelnost vrstev v AR nemění.
- **Farther points** / **All unsampled points**: zemní body mimo okruh 50 m, případně všechny nezaměřené body, když GPS blízkost nepotvrdí. Body se zobrazují po 20, další přidá tlačítko **Show 20 more**, takže ani lokalita se stovkami bodů nevytváří stovky karet naráz.
- **Distant sight targets**: vzdálené cíle pro **Sight <název>**, oddělené od zemních bodů. Jejich vzdálenost přes 30 m je záměrná.
- **Data and setup**: **Import**, **New run** a **Place site here**.

V hlavičce sekce **Calibration** je vždy viditelné tlačítko **Reset calibration** s potvrzením. Vymaže všechny zaměřené i vyřazené body a znovu spustí filtr (`FieldModel.resetCalibration`: `resetFilter` a reset AR sezení), lokalita i vrstvy zůstanou. Během záznamu se provede jen reset AR sezení, který se do JSONL zapíše, takže přehrání dá stejný výsledek. Každá zaměřená nebo vyřazená karta má navíc **Undo sample** (`FieldAlignmentSession.removeControlPoint`): bod se zapomene a fit se přepočítá ze zbývajících vzorků; při méně než dvou zbylých bodech převezme natočení znovu GPS a kompas. Undo je během záznamu zablokované, protože formát JSONL tuto akci neukládá.

### Názvy bodů

Panel, mapa, potvrzovací dialogy, stavové zprávy i popisky značek v AR (`OverlayRenderer.Marker.label`) ukazují lidský název místo kódu jako `PPBP-729272-1055`. Názvy přiděluje `ControlPointNames` v `HotspotCore` (testy `ControlPointNamesTests`) podle druhu a pořadí bodů v `site.json`, takže se při chůzi nemění: body ČÚZK (PPBP, ZPBP, ZhB) a OSM `survey_point` jsou **Survey mark A, B, C…**, nezávislý kontrolní bod s předponou `CHECK-` je **Check point 1**, body z ortofota **Picked on map 1, 2…**, prvky OSM podle druhu (**Lamp post 1**, **Manhole cover 1**, **Hydrant 1**…), vzdálené cíle jménem z poznámky (např. „Petřínská rozhledna“) nebo **Landmark 1**, ostatní **Point 1** (u syntetického dema **Demo point 1**). Kandidáti z registru, kteří ještě nejsou v lokalitě, se jmenují „Survey mark (ČÚZK)“ nebo podle druhu prvku OSM. Kód bodu, poznámka a zdroj jsou v rozbalovacím řádku **Details** na kartě. Přidáním nebo smazáním bodu se písmena mohou posunout.

Stav rozbalení drží `@State` ve `FieldView`, ne `FieldModel`. Aktualizace senzorů 10× za sekundu ani otevření mapy ho proto nemění a sekce se samy neotevírají ani nezavírají. **Hide controls** dál skryje celý panel.

### Výběr kalibračních bodů

Seznam sestavuje `CalibrationSelection` v `HotspotCore` (testy `CalibrationSelectionTests`):

1. **Ground points within 50 m**: nezaměřené zemní body do `NearbySelection.displayRadius` (50 m, stejný okruh jako hledání veřejných bodů na mapě), seřazené od nejbližšího. Okruh se testuje na přesné vzdálenosti, zobrazená vzdálenost je zaokrouhlená na metry. U přesunuté lokality se měří k bodu po přesunu.
2. **Sampled and excluded points**: všechny zaměřené a vyřazené body bez ohledu na vzdálenost, aby jejich rezidua a **Exclude and refit** zůstala dostupná.
3. Ostatní body ve sbalené sekci s vysvětlením, proč se nenabízejí jako první.

GPS se hodnotí jako chybějící (žádná poloha), stará (15 s a víc), nepřesná (nahlášená nejistota nad 30 m, stejný limit jako hledání veřejných bodů) nebo použitelná. Jen použitelná GPS plní seznam do 50 m. Jinak panel oranžově uvede důvod a všechny nezaměřené body nabídne k ručnímu výběru. Kvalita GPS **Sample** neblokuje: kalibrace na bodech funguje i bez GPS a raycast do 15 m ověří povrch, ne totožnost bodu. Uživatel proto vždy musí najít fyzickou značku. Vzdálenost na kartě je při nespolehlivé GPS označená „GPS uncertain“. Jakmile je filtr inicializovaný a jeho nejistota polohy menší než nahlášená nejistota GPS, počítají se vzdálenosti z polohy filtru (po zaměření bodů tedy přesněji). Nezaměřený bod dál než 5 m má na kartě oranžový pokyn „Walk to the point: about 34 m away. Stand within ~5 m and aim the crosshair at the mark.“ (`GroundSampling.approachText`); tlačítko **Sample** zůstává aktivní.

Karta uvádí původ bodu (`ControlPointOrigin`): syntetický bod dema (oranžově, „not surveyed“), bod vybraný na mapě (přibližná poloha), bod registru ČÚZK s názvem vrstvy, bod OpenStreetMap, nebo importovaný bod se zdrojem z `control_points.geojson`. Původ se pozná z poznámky, kterou aplikace bodům přidaným na iPadu zapisuje.

### Plynulost panelu při živém AR

ARKit doručuje pózu zhruba 10× za sekundu. Aby se při každé póze nepřekresloval celý `ScrollView`:

- σ polohy, σ natočení a rezerva 2σ jsou v samostatném `FieldTelemetry`, který sleduje jen malý `FieldTelemetryView`. Hodnoty se zaokrouhlí **nahoru** na zobrazovaných 0,1 a publikují se jen při změně této hodnoty. Renderer dostává nezaokrouhlený poloměr.
- `FieldModel` přiřazuje `tracking`, `status`, `locationStatus` a varování kompasu jen při skutečné změně. Seznam kalibračních bodů se přepočítá nejvýš jednou za sekundu, po zaměření nebo vyřazení bodu a po resetu; publikuje se jen tehdy, když se změní zaokrouhlený výsledek.
- Rezerva se počítá ze čtyř rohů obdélníku kolem všech hranic vrstev (`BoundaryEnvelope` v `Support`), spočítaných jednou při importu, místo průchodu všemi vrcholy při každé póze. Rezerva (2σ polohy z kovariance plus zpoždění vyhlazení) je konvexní funkce polohy na mapě, takže její maximum přes obdélník leží v rohu a nikdy není menší než maximum přes skutečné vrcholy. Může být o něco větší. Ověřuje to `BoundaryEnvelopeTests` včetně 200 náhodných vrstev.

Na fyzickém iPadu to zatím nikdo neprofiloval (Instruments, SwiftUI). Postup ručního testu je v PR #23.

## Kalibrace v terénu

Před zaměřením bodů sledujte panel **GPS warm-up** nad posuvným ovládáním kamery. Postavte se pod otevřenou oblohu mimo budovy a zůstaňte 20 sekund na místě. Odpočet začne až po první čerstvé poloze se zapnutou volbou **Precise Location**. Panel zůstává vidět i po **Hide controls**. Pokud nemá aplikace oprávnění nebo přesnou polohu, nabídne příslušný pokyn a podle potřeby **Open Settings**. Při ztrátě čerstvého signálu odpočet začne znovu; po návratu z pozadí nebo po **New run** proběhne příprava znovu. V offline přehrávání se panel nezobrazuje.

**GPS warm-up complete** znamená pouze konec doporučeného čekání. Panel zvlášť ukazuje GPS hlášenou nejistotu a při hodnotě nad 10 m doporučuje lepší výhled na oblohu nebo zaměření známých bodů. Čekání může omezit kolísání, ale neodstraní trvalý posun GPS a nezaručuje přesnost. Kalibraci známými body lze provést i bez GPS; odpočet její tlačítka neblokuje. Po přípravě zaměřte dva prostorově oddělené známé body a ověřte výsledek na třetím nezávislém bodu. Funkce zatím nebyla ověřena na fyzickém iPadu.

Omezení fúze, přesný význam resetů a postup nezávislé kontroly při chůzi popisuje [fúze polohy a ověření v terénu](../../docs/research/fuze-polohy-gps-arkit.md). Výzkumné simulace nepředstavují měření této aplikace na iPadu.

1. Miřte kamerou na texturovanou zem, dokud sledování není `normal`.
2. Udržte křížek na prvním známém zemním bodu (`ground`), nejlépe z blízkého seznamu (viz [Výběr kalibračních bodů](#výběr-kalibračních-bodů)), a v sekci Calibration klepněte na tlačítko **Sample** na kartě daného bodu (každý bod má vlastní tlačítko a stav) (aplikace odebere 7 vzorků raycastu po 100 ms do 15 m a vyžaduje rozptyl < 25 cm, nad 8 m o 3 cm na každý další metr víc). Stůjte ideálně do 5 m od bodu. Vzorek z 8 až 15 m se přijme s varováním ve stavu a s větší nejistotou měření: k σ bodu se kvadraticky přičte 5 cm za každý metr nad 8 m (`GroundSampling.sigma`, 15 m → +0,35 m), takže takový bod váží ve fitu méně. Vzdálenost kamery od zásahu se ukládá do záznamu (`controlTap.range`, starší záznamy bez ní platí beze změny), takže přehrávání dá stejný výsledek. Když se zem nenajde, chyba uvede vzdálenost zásahu i bodu a konkrétní kroky: dojít blíž, mířit níž přímo na značku, pomalu přejet iPadem po zemi a hledat texturovaný povrch (`GroundSampling.noGroundText`). Konfigurace ARKit se nemění (`planeDetection` horizontal, bez meshe).
3. Přesuňte se nebo zamiřte na druhý prostorově oddělený zemní bod a postup zopakujte — dva odlišné body spustí dávkový rigidní fit.
4. Ověřte zarovnání na **třetím, nezávislém** kontrolním bodu.
3a. **Test mimo skutečnou lokalitu:** po importu `site.json` z `scripts/make_field_test_site.py` se postavte na první zemní bod, zamiřte kamerou na druhý a stiskněte **Place site here (stand on A, aim at B)**. Lokalita i vrstvy se přesunou tak, aby první bod ležel na poloze GPS a druhý ve směru kamery. Vyžaduje sledování `normal`, inicializovaný filtr s nejistotou natočení < 30° a čerstvou polohu GPS s přesností ≤ 25 m. Poté zaměřte oba body.
4a. Po zaměření každého bodu aplikace vypíše potvrzení a v sekci Calibration označí bod zeleně (reziduum v cm). Po dvou zaměřených bodech se v AR objeví značky všech známých zemních bodů: zelené u zaměřených, **oranžové tam, kde má ležet ještě nezaměřený bod**. Od dvou zaměřených bodů filtr přestane poslouchat kompas (jeho chyby uvnitř budov jsou systematické a pomalu by otáčely zkalibrovanou mapu); obnovení kompasu vyžaduje reset sezení nebo **New run**. Každý zaměřený bod přepne překryv na nový fit okamžitě (bez vyhlazování) a značky bodů se kreslí přímo podle filtru, aby po velké opravě natočení neležely metry vedle pásky.
5. Pro zpřesnění azimutu můžete zamířit vzdálený cíl (`distantTarget` ve vzdálenosti **> 30 m**) tlačítkem **Sight <id>** ve sbalené sekci **Distant sight targets**.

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

**Transformace a přesnost.** Body ČÚZK jsou v S-JTSK (EPSG:5514). Na iPadu není PROJ ani opravná tabulka S-JTSK/05, proto souřadnice převádí server ČÚZK Helmertovou transformací EPSG 1623 „S-JTSK to ETRS89 (1)“ s udávanou přesností 1 m; tu vyžadujeme výslovně parametrem `datumTransformation`. Ověřeno 5. 12. 2026 na bodu PPBP 727181-963: výstup serveru se shoduje s `pyproj` (stejná transformace) na < 1 cm a od přesné transformace s opravnou tabulkou (0,035 m) se liší o 0,11 m. Do σ bodu se přesto započítává celý 1 m, takže body ČÚZK z iPadu mají σ ≈ 1 m (na mapě šedé), zatímco body z Python kroku `controlpoints` s opravnou tabulkou mají centimetry. Zeměpisné souřadnice se pak převádějí do EPSG:3045 stejnou projekcí jako zbytek aplikace (`Projection.utm33`, test proti `pyproj` na 1 cm). OSM data jsou ve WGS 84; rozdíl proti ETRS89 (asi 0,9 m v roce 2026) je v σ 3 m zahrnutý. Body OSM jsou dobrovolnická data, karta na to výslovně upozorňuje a výpis řadí body ČÚZK vždy před OSM.

**Výběr 50 m.** `NearbySelection.within` počítá skutečnou vzdálenost po kouli od polohy GPS (ne obdélník): bod 45 m severně a 45 m východně (63,6 m) se nezobrazí. Okruh se měří od GPS polohy s chybou několika metrů, proto jsou body blízko hranice nejisté. Aplikace nezaručuje, že se v okruhu nějaký bod najde; prázdný stav to vysvětlí a nabídne alternativy (popojít, dlouhý stisk na ortofotu, vzdálený cíl).

**Postup v terénu.**

1. Otevřete **Map**. Mapa se otevře na vaší poloze (`MapInitialFocus`: poloha iPadu, jinak bod vybraný ke kalibraci, jinak celá lokalita). Přijde-li první poloha až po otevření, mapa se na ni přesune, pokud jste s ní mezitím sami nepohnuli. Modrý přerušovaný kruh ukazuje 50 m kolem vaší polohy, **Center on me** mapu vrátí na vaši polohu. Modré značky s trojúhelníkem jsou body ČÚZK, fialové s otazníkem body OSM. Dokud žádný bod nevyberete, vlevo dole je seznam nejbližších bodů se vzdáleností.
2. Klepnutím na bod se ukáže karta: lidský název, zdroj, σ, identifikátor v rozbalovacím řádku **Details**, navigace („12 m, 30° right“), poznámka a odkaz na **Description sheet** (místopis ČÚZK) nebo uzel OSM.
3. **Use for calibration** přidá bod do lokality jako zemní kontrolní bod (`SitePackage.registryPoint`): identifikátor shodný s Python krokem (`PPBP-<k.ú.>-<číslo>`, `ZPBP-<ZTLTL>-<číslo>`, `OSM-<id uzlu>`), σ včetně transformace a poznámka začínající „Added on iPad from …“. Bod, který už v lokalitě je, se znovu nepřidá. Jsou-li již nějaké body zaměřené, aplikace se nejdřív zeptá, protože úprava bodů restartuje kalibraci; síťové obnovení samo kalibraci ani záznam nikdy neresetuje. Během záznamu, kalibrace a přehrávání je přidání zablokované.
4. Dojděte k bodu podle karty a místopisu, na kartě bodu stiskněte **Sample <název> in AR**, v AR namiřte zaměřovač na značku a v sekci Calibration stiskněte **Sample**. Body přidané z registru jde na mapě smazat stejně jako body z ortofota.

**Lokalita a radiační data se nepřesouvají.** Přidání bodu nemění `origin` ani `relocation` (`hasSamePlacement` zůstává pravda) a vrstvy zůstávají, kde byly. Bod drží svou skutečnou polohu; u přesunuté lokality (**Place site here**) se uloží souřadnice před přesunem, takže se zobrazí na skutečném místě, a karta upozorní, že vrstvy jsou zobrazené v přesunuté poloze. Bod dál než 10 km od (případně přesunutého) počátku lokality aplikace odmítne s vysvětlením, že radiační vrstvy zůstávají na místě měření a kalibrace u vás by je nepřinesla.

**Omezení:** na fyzickém iPadu zatím neověřeno (ověřeny jsou živé dotazy na ČÚZK a Overpass z Macu stejným kódem, nativní build a unit testy). Body ČÚZK z iPadu mají kvůli Helmertově transformaci σ ≈ 1 m, tedy hůř než body z Python kroku; přesnější cesta je dál `python -m hotspots --steps controlpoints` s opravnou tabulkou. Lomové body katastru (VFK) se na iPadu nestahují (archiv celého k. ú. má desítky MB), rohy budov z OSM a automatické rozpoznání z ortofota se nepoužívají. Přítomnost bodu v databázi neznamená, že je v terénu vidět; ověřte místopis. Karty přidaných bodů ukazují zdroj a odkaz jen do restartu aplikace (poznámka se zdrojem zůstává uložena v lokalitě).

## Záznam senzorů a offline přehrávání

- **Record sensors** spustí záznam do souboru `sensors-<UUID>.jsonl` (JSON Lines) z čistého stavu filtru a resetovaného AR sezení. Export je možný přes **Export recording** (`ShareLink`).
- **Upozornění na soukromí:** záznam neobsahuje kamerové snímky, ale **obsahuje přesné souřadnice polohy (GPS)**. Sdílejte ho pouze vědomě.
- Maximální velikost záznamu je **32 MiB** (`32 * 1024 * 1024` bajtů). Opožděné dodání GPS/kompasu se ukládá s tolerancí zpoždění do **3,0 s** za posledním časovým razítkem bez přeuspořádávání a s volitelným `arPose.yaw` (`null` při velkém náklonu).
- **Import → Sensor recording JSONL** přehraje záznam **offline** (zastaví živou kameru i polohu); návrat do živého režimu je tlačítkem **New run**.
- **Vrstvy z manifestu:** nahrávat lze i s načtenými analytickými vrstvami. První řádek (`context`) má navíc volitelný klíč `layers`: polygony (dávkové izolinie i nuklidové obrysy) včetně metadat jsou uložené přímo, v rovině lokality před přesunem. PNG rastry se do záznamu nevkládají, uloží se jejich rohy, cesta v rámci složky výsledků, velikost a SHA-256 (`RecordedLayers.swift`, `ContentHash.swift`). Při přehrání aplikace hledá rastr v zapamatovaných složkách výsledků a použije ho jen při shodě otisku. Chybějící nebo změněný rastr vynechá a vypíše varování; polygony se přehrají vždy. Rastr bez známé cesty se při startu záznamu vynechá s upozorněním ve stavovém řádku.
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

- **ARKit zapíná jen to, co aplikace používá.** `ARSessionController.start` nastavuje world tracking, gravitaci a detekci vodorovných rovin. Rekonstrukce sítě (`sceneReconstruction = .mesh`) ani `sceneDepth` se už nezapínají: aplikace nečte mesh anchory ani hloubkové mapy a obojí drží každý snímek další buffery. Ťuknutí na zem používá raycast na roviny (`existingPlaneGeometry`, pak `estimatedPlane`). Na zařízení je potřeba ověřit, že se přesnost ťuknutí LiDARem bez rekonstrukce nezhoršila.
- **Rozpočet dekódovaných textur.** `RasterTextureBudget` (balíček `Support`) dovolí všem rastrům dohromady nejvýš 8 Mpx (asi 32 MiB jako RGBA8 před mipmapami) a jednomu rastru nejvýš 2048 px na delší straně. Při N rastrech je delší strana nejvýš √(8 Mpx / N), takže součet zůstane v rozpočtu bez ohledu na počet vrstev. Dřív se každé PNG dekódovalo v plné velikosti; jeden obraz 4096 × 4096 sám zabíral asi 64 MiB.
- **Dekódování mimo hlavní vlákno.** `RasterImageDecoder` je actor: PNG zmenší už při dekódování (`CGImageSourceCreateThumbnailAtIndex` s `kCGImageSourceThumbnailMaxPixelSize`), takže bitmapa v plné velikosti nikdy nevznikne, a dekóduje vždy jen jeden rastr najednou. `GroundTexture` pak vytvoří texturu asynchronním `TextureResource(image:options:)`. Import kontroluje rozměry PNG jen z hlavičky (`RasterImageDecoder.pixelSize`), bez dekódování.
- **Zrušení a uvolnění.** `OverlayRenderer` načítá textury v jedné úloze s číslem generace. Nový import, **Clear all layers** nebo přechod aplikace na pozadí (`FieldModel.deactivate` → `renderer.suspend()`) úlohu zruší a pozdní výsledek se zahodí. Po návratu (`activate` → `resume`) se dočtou jen chybějící rastry. Při novém načtení se zahodí všechny staré entity, takže se uvolní i jejich meshe, materiály a textury. Opakované načtení stejné kolekce nic nepřestavuje.
- **Výstražný pás bez generování nových zdrojů.** `WarningBand` (v `OverlayGeometry.swift`) si pro každou vrstvu jednou uloží body hranice a jednotkové odsazení. Při změně poloměru se jen přepočítají polohy vrcholů a zapíšou do existující mesh přes `MeshResource.replace(with:)`. Počet vrcholů ani entit se nemění (jedna entita na vrstvu). Test ověřuje, že výsledek je pro každý poloměr totožný s původním `boundaryBand`. Obrysy izolinií sdílejí jednu jednotkovou kvádrovou mesh (škálovanou pro každý úsek) a jeden materiál na vrstvu. Dřív měl každý úsek vlastní mesh. Průhlednost a viditelnost se nastavují jen při skutečné změně, ne každý snímek.
- **Ohraničené cache a síť.** `NearbyCache` drží nejvýš 16 oblastí a v každé nejvýš 512 kandidátů. Nový výsledek pro stejný střed nahradí starý, místo aby přibyl další záznam. `NearbyControlPointService.suspend()` při přechodu na pozadí zruší běžící dotaz a do návratu ignoruje polohy. Při uvolnění služby se zruší i její `URLSession`.

## Ověřené příkazy a známá omezení

Z kořene repozitáře na Macu s Xcode:

```sh
swift test --package-path app/HotspotCore
swift test --package-path app/HotspotAR/Support
xcodebuild -project app/HotspotAR/HotspotAR.xcodeproj -scheme HotspotAR -configuration Debug -destination 'generic/platform=iOS Simulator' -derivedDataPath .cache/HotspotAR-sim CODE_SIGNING_ALLOWED=NO build
xcodebuild -project app/HotspotAR/HotspotAR.xcodeproj -scheme HotspotAR -configuration Debug -destination 'generic/platform=iOS' -derivedDataPath .cache/HotspotAR-ios CODE_SIGNING_ALLOWED=NO build
```

Workflow `.github/workflows/ipad-checks.yml` spouští oba Swift balíčky a nepodepsaná sestavení pro iOS Simulator i zařízení na macOS. Kontroluje také shodu verze sestavené aplikace s `MARKETING_VERSION`. Aktuální verze je 0.1.9 (2); podepisovací tým si každý vývojář nastavuje lokálně v Xcode. CI neověřuje vzhled ani přesnost na fyzickém zařízení.

**Omezení aktuální verze:**
- Aplikace používá lokální aproximaci roviny země z ARKit raycastu; **neobsahuje** 3D model terénu (DMR) ani stolní (tabletop) náhled; ortofoto je jen v 2D mapě (**Map**), ne v AR. Dávkový a nuklidový rastr už načítá jako PNG, ne jako výškový terén. Volitelné výřezy ortofota jsou součástí karet kontrolních bodů.
- Analytický import podporuje jen schéma manifestu 1 a okolí UTM 33N (6–24° východně, 0–84° severně); rozsah vrstvy musí zůstat do 10 km od počátku. Nuklidové polygony mají fialovou barvu a textové úrovně; úplná RGBA legenda zatím není implementovaná. Mezi spuštěními se obnoví pouze lokalita s referenčními body. Vrstvy a karty ze složek výsledků je nutné znovu importovat; kalibrace se neukládá.
- Kód `HotspotCore` a `HotspotAR` nevychází z odstraněného `prototype/`.
- Dne 5. 12. kolem 00:14 Europe/Prague bylo ověřeno podepsané sestavení, instalace aktualizace bez odinstalování a úspěšné spuštění na fyzickém iPadu Pro 11″ (3. generace). Po instalaci zůstaly všechny tři senzorové záznamy zachovány. Kontrola vzhledu AR člověkem na zařízení, chůze s touto verzí a absolutní přesnost proti nezávislým bodům zatím ověřeny nejsou.
- Nový záznam z 00:03 obsahuje kompas s nahlášenou nejistotou přibližně 36°. Filtr podle stávajícího limitu 25° správně odmítne azimut a bez kontrolních bodů se neinicializuje; aplikace nyní tento důvod zobrazuje. Limit nebyl uvolněn kvůli demonstraci.
- Výstražný pás má konzervativní čtvercové spoje rohů a poloměr zaokrouhlený nahoru po 0,25 m. Výplně, pásy a obrysy jsou v oddělených výškových pásmech. Pás používá jednu mesh na vrstvu a při změně poloměru jen přepíše její vrcholy (viz [Paměť a výkon v terénu](#paměť-a-výkon-v-terénu)). Výkon RealityKit ani paměť na fyzickém zařízení zatím nebyly změřené.
- Plynulost scrollování panelu (#20) je zatím ošetřená jen podle statické analýzy aktualizačních cest; měření na zařízení chybí. Rezerva v telemetrii je počítaná nad obdélníkem kolem vrstev, takže u protáhlých nebo šikmých ploch může být větší než nad skutečnými hranicemi.

Izolinie na mapě zachovávají vnitřní otvory polygonů. Navigace nepoužívá polohu starší než 15 sekund; při chybě nebo odebrání oprávnění se poslední poloha a směr vymažou. Přípravu geometrie mapy ověřují testy `SurveyMapContentTests` v `HotspotCore`.


## Místní diagnostika terénního testu

Od verze 0.1.9 běží diagnostika automaticky, nezávisle na tlačítku **Record sensors**. Každé spuštění a reset AR založí soubor `Documents/Diagnostics/diag-<UTC čas>-<UUID>.jsonl`. Soubory mají nejvýše 2 MiB, uchovává se posledních 20 a nepřidávají se do zálohy iCloudu. Po dosažení limitu se zapíše `log_limit` a zápis pro tento běh skončí. Plný nebo nedostupný disk zápis vypne bez pádu aplikace. Fronta má nejvýše 256 čekajících událostí, při zahlcení další zahodí.

Každý řádek je objekt JSON s klíči `timestamp` (ISO 8601 UTC s milisekundami), `run_id` (UUID běhu), `event` (druh události) a `fields` (slovník textových hodnot, čísla v jednotkách uvedených v názvu klíče). Události zahrnují `app_launch` / `ar_reset` s verzí a obsahem `Documents/BUILD.txt`, je-li dostupný, `status`, `quality`, `user_error`, `capture_attempt`, `capture_raycast`, `capture_result`, `calibration_residual`, `calibration_result`, `alignment`, `overlay`, `gnss`, `heading`, `ar_tracking`, `world_mapping`, `gps_preparation`, `point_details`, `point_distance`, `map_center`, `thermal_state` a `memory_warning`. Raycast zdroje jsou `plane_existing`, `plane_infinite` a `plane_estimated`; mesh ani depth současná verze nepoužívá. Zarovnání a rezerva se ukládají nejvýše jednou za sekundu, změny stavu při změně.

**Soukromí:** diagnostika může obsahovat přesnou polohu, názvy a poznámky bodů. Aplikace ji nikam neodesílá a nevypisuje ji do veřejných systémových logů. Na iPadu ji najdete v **Soubory → Na mém iPadu → HotspotAR → Diagnostics**. Na spárovaném Macu ji lze vyzvednout z kontejneru aplikace přes Xcode (**Devices and Simulators → iPad → HotspotAR → Download Container**) nebo nástrojem `xcrun devicectl device copy from` ze složky `Documents/Diagnostics/`. Vedle ní stáhněte `Documents/BUILD.txt` a potřebné `sensors-*.jsonl`. Sdílejte je pouze vědomě s týmem, který test vyhodnocuje; do Gitu nepatří.
### Terénní ověření oprav běhu 0.1.8

Na fyzickém iPadu tyto opravy zatím nejsou ověřené:

1. Otevřete mapu s lokalitou vzdálenou od iPadu. Povolte přesnou polohu a bez posouvání počkejte na první GPS fix. Mapa má přejít k iPadu. Posuňte ji a ověřte návrat přes **Center on me**.
2. Pomalu prohlédněte texturovanou zem. Zaměřte stejnou viditelnou značku ze 3 až 5 m, potom z 10 až 12 m. Vzdálený stabilní zásah se má přijmout s vyšší nejistotou; bez zásahu nebo nad 15 m má přijít stručné „Přijděte blíž k bodu a namiřte na zem.“ Neodhadujte přesnost pouze z úspěšného zaměření: porovnejte nezávislý bod.
3. Importujte vrstvy, zaměřte dva body a spusťte záznam. Klepněte na **New run**. Vrstvy, značky zaměřených bodů a kalibrace musí zmizet, záznam se ukončí. V Souborech ověřte zachování předchozího JSONL.
4. Zopakujte **New run** během probíhajícího zaměření a po přehrání JSONL. Staré vzorky se nesmějí po chvíli vrátit. Ukončete a znovu spusťte aplikaci: obnoví se jen referenční body, ne staré vrstvy nebo kalibrace.

Zaměření používá vodorovné roviny ARKit: nejprve pozorovanou geometrii, potom prodloužení rozpoznané roviny a nakonec odhad roviny. Nepoužívá syrovou hloubku LiDAR ani rekonstrukční mesh. Limit 15 m nezaručuje detekci ani přesnost na této vzdálenosti. Pro spolehlivější zaměření zůstaňte do 5 m.
