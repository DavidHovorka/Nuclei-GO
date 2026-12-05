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

Manifest při prvním importu po vymazání odvodí lokalitu ze středu mřížky a převede svůj `relocation` do jediné konfigurace `SitePackage.Relocation`. Při přidávání do neprázdné kolekce nebo po výslovném importu lokality zůstává dosavadní lokalita i přesun pro všechny vrstvy společný. Kladné stupně manifestu jsou po směru hodinových ručiček vůči skutečnému severu; kladné `rotationDeg` v `site.json` jsou proti směru hodinových ručiček v projektované rovině. Převod zahrnuje změnu znaménka a rozdíl konvergence poledníků. `SitePackage.placed` přesouvá obrysy i rastry stejným postupem. Pro jiný dataset použijte **Clear all layers**, vyberte druhou složku a znovu kalibrujte; aplikaci není nutné sestavovat znovu. Pro vlastní kontrolní body načtěte lokalitu a pak manifest.

Limity importu jsou 32 MiB pro jeden manifest se soubory a pro uložené PNG, 64 vrstev manifestu, 256 vykreslovaných položek, souhrnně 4000 vrcholů a 4096 × 4096 pixelů na PNG. Dosavadní viditelnost vrstev se při přidání zachová. Celý manifest je atomický; více vybraných GeoJSON se zpracovává jednotlivě. **Clear all layers** vymaže kolekci, nikoli původní soubory. Záznam senzorů analytické vrstvy zahrnuje, viz [Záznam senzorů a offline přehrávání](#záznam-senzorů-a-offline-přehrávání).

### Zapamatování dat mezi spuštěními

Po každém importu lokality, GeoJSON vrstvy nebo složky výsledků, po **Place site here** a po **Clear all layers** aplikace uloží aktuální stav do `Application Support/field-session.json` (mimo složku `Documents`, takže se v aplikaci Soubory nezobrazuje):

- lokalitu včetně kontrolních bodů a případného přesunu z **Place site here**,
- ručně importované GeoJSON vrstvy,
- složky výsledků (nebo vybraný `manifest.json`) jako security-scoped bookmark v pořadí importu, nejvýše 64.

Při spuštění se stav načte jako první: lokalita, GeoJSON a pak znovu všechny složky výsledků ze zapamatovaných bookmarků (manifest se čte znovu, takže se projeví i jeho aktualizace ve stejné složce). Složku, kterou už nelze otevřít (smazaná, přesunutá, odebraný poskytovatel Souborů), aplikace z paměti vyřadí a nahlásí; stačí ji importovat znovu. Bez uloženého stavu platí původní pořadí: dvojice `site.json` + `isolines.geojson` z `Documents`, jinak syntetické demo. Kalibrace se neukládá, po spuštění je vždy nutné zaměřit body znovu. **Live / restart** po přehrání záznamu vrátí zapamatovaná data místo vrstev ze záznamu.

Logika (formát, validace, limity) je v `app/HotspotAR/Support/Sources/HotspotSupport/FieldSession.swift`, napojení a bookmarky v `FieldModel.swift` a `LayerImport.swift`.

Implementace je oddělená v `LayerImport.swift`, `LayerListView.swift` a `GroundTexture.swift`; `FieldModel`, `FieldView` a `OverlayRenderer` obsahují napojení do existujícího toku. Výpočetní parser, společné umístění a limit kolekce jsou v `HotspotCore/AnalysisManifest.swift` a `LayerCollection.swift`.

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

## Kalibrace v terénu

Omezení fúze, přesný význam resetů a postup nezávislé kontroly při chůzi popisuje [fúze polohy a ověření v terénu](../../docs/research/fuze-polohy-gps-arkit.md). Výzkumné simulace nepředstavují měření této aplikace na iPadu.

1. Miřte kamerou na texturovanou zem, dokud sledování není `normal`.
2. Udržte křížek na prvním známém zemním bodu (`ground`) a v sekci Calibration klepněte na tlačítko **Sample <id>** u daného bodu (každý bod má vlastní tlačítko a stav) (aplikace odebere 7 vzorků raycastu po 100 ms do 8 m a vyžaduje rozptyl < 25 cm).
3. Přesuňte se nebo zamiřte na druhý prostorově oddělený zemní bod a postup zopakujte — dva odlišné body spustí dávkový rigidní fit.
4. Ověřte zarovnání na **třetím, nezávislém** kontrolním bodu.
3a. **Test mimo skutečnou lokalitu:** po importu `site.json` z `scripts/make_field_test_site.py` se postavte na první zemní bod, zamiřte kamerou na druhý a stiskněte **Place site here (stand on A, aim at B)**. Lokalita i vrstvy se přesunou tak, aby první bod ležel na poloze GPS a druhý ve směru kamery. Vyžaduje sledování `normal`, inicializovaný filtr s nejistotou natočení < 30° a čerstvou polohu GPS s přesností ≤ 25 m. Poté zaměřte oba body.
4a. Po zaměření každého bodu aplikace vypíše potvrzení a v sekci Calibration označí bod zeleně (reziduum v cm). Po dvou zaměřených bodech se v AR objeví značky všech známých zemních bodů: zelené u zaměřených, **oranžové tam, kde má ležet ještě nezaměřený bod**. Od dvou zaměřených bodů filtr přestane poslouchat kompas (jeho chyby uvnitř budov jsou systematické a pomalu by otáčely zkalibrovanou mapu); obnovení kompasu vyžaduje reset sezení nebo **Live / restart**. Každý zaměřený bod přepne překryv na nový fit okamžitě (bez vyhlazování) a značky bodů se kreslí přímo podle filtru, aby po velké opravě natočení neležely metry vedle pásky.
5. Pro zpřesnění azimutu můžete zamířit vzdálený cíl (`distantTarget` ve vzdálenosti **> 30 m**) tlačítkem **Sight distant target**.

## Záznam senzorů a offline přehrávání

- **Record sensors** spustí záznam do souboru `sensors-<UUID>.jsonl` (JSON Lines) z čistého stavu filtru a resetovaného AR sezení. Export je možný přes **Export recording** (`ShareLink`).
- **Upozornění na soukromí:** záznam neobsahuje kamerové snímky, ale **obsahuje přesné souřadnice polohy (GPS)**. Sdílejte ho pouze vědomě.
- Maximální velikost záznamu je **32 MiB** (`32 * 1024 * 1024` bajtů). Opožděné dodání GPS/kompasu se ukládá s tolerancí zpoždění do **3,0 s** za posledním časovým razítkem bez přeuspořádávání a s volitelným `arPose.yaw` (`null` při velkém náklonu).
- **Import → Sensor recording JSONL** přehraje záznam **offline** (zastaví živou kameru i polohu); návrat do živého režimu je tlačítkem **Live / restart**.
- **Vrstvy z manifestu:** nahrávat lze i s načtenými analytickými vrstvami. První řádek (`context`) má navíc volitelný klíč `layers`: polygony (dávkové izolinie i nuklidové obrysy) včetně metadat jsou uložené přímo, v rovině lokality před přesunem. PNG rastry se do záznamu nevkládají, uloží se jejich rohy, cesta v rámci složky výsledků, velikost a SHA-256 (`RecordedLayers.swift`, `ContentHash.swift`). Při přehrání aplikace hledá rastr v zapamatovaných složkách výsledků a použije ho jen při shodě otisku. Chybějící nebo změněný rastr vynechá a vypíše varování; polygony se přehrají vždy. Rastr bez známé cesty se při startu záznamu vynechá s upozorněním ve stavovém řádku.
- **Zpětná kompatibilita:** verze kontextu zůstává 1. Záznam bez analytických vrstev je stejný jako dříve (klíč `layers` chybí) a starší čtečky klíč `layers` ignorují. Staré záznamy se přehrají beze změny; pokrývají to testy `oldFormatRecordingStillDecodes` a `olderReadersIgnoreRecordedManifestLayers` v `app/HotspotAR/Support`.

## Ověřené příkazy a známá omezení

Z kořene repozitáře na Macu s Xcode:

```sh
swift test --package-path app/HotspotCore
swift test --package-path app/HotspotAR/Support
xcodebuild -project app/HotspotAR/HotspotAR.xcodeproj -scheme HotspotAR -configuration Debug -destination 'generic/platform=iOS Simulator' -derivedDataPath .cache/HotspotAR-sim CODE_SIGNING_ALLOWED=NO build
xcodebuild -project app/HotspotAR/HotspotAR.xcodeproj -scheme HotspotAR -configuration Debug -destination 'generic/platform=iOS' -derivedDataPath .cache/HotspotAR-ios CODE_SIGNING_ALLOWED=NO build
```

Workflow `.github/workflows/ipad-checks.yml` spouští oba Swift balíčky a nepodepsaná sestavení pro iOS Simulator i zařízení na macOS. Kontroluje také shodu verze sestavené aplikace s `MARKETING_VERSION`. Aktuální verze je 0.1.1 (2); podepisovací tým si každý vývojář nastavuje lokálně v Xcode. CI neověřuje vzhled ani přesnost na fyzickém zařízení.

**Omezení aktuální verze:**
- Aplikace používá lokální aproximaci roviny země z ARKit raycastu; **neobsahuje** 3D model terénu (DMR), ortofoto ani stolní (tabletop) náhled. Dávkový a nuklidový rastr už načítá jako PNG, ne jako výškový terén.
- Analytický import podporuje jen schéma manifestu 1 a okolí UTM 33N (6–24° východně, 0–84° severně); rozsah vrstvy musí zůstat do 10 km od počátku. Nuklidové polygony mají fialovou barvu a textové úrovně; úplná RGBA legenda zatím není implementovaná. Importovaná data se mezi spuštěními obnovují ze zapamatovaných bookmarků; kalibrace ne.
- Kód `HotspotCore` a `HotspotAR` nevychází z odstraněného `prototype/`.
- Dne 5. 12. kolem 00:14 Europe/Prague bylo ověřeno podepsané sestavení, instalace aktualizace bez odinstalování a úspěšné spuštění na fyzickém iPadu Pro 11″ (3. generace). Po instalaci zůstaly všechny tři senzorové záznamy zachovány. Kontrola vzhledu AR člověkem na zařízení, chůze s touto verzí a absolutní přesnost proti nezávislým bodům zatím ověřeny nejsou.
- Nový záznam z 00:03 obsahuje kompas s nahlášenou nejistotou přibližně 36°. Filtr podle stávajícího limitu 25° správně odmítne azimut a bez kontrolních bodů se neinicializuje; aplikace nyní tento důvod zobrazuje. Limit nebyl uvolněn kvůli demonstraci.
- Výstražný pás má konzervativní čtvercové spoje rohů a poloměr zaokrouhlený nahoru po 0,25 m. Výplně, pásy a obrysy jsou v oddělených výškových pásmech. Pás používá jednu mesh na vrstvu, nikoli novou entitu pro každou hranu při změně poloměru; výkon RealityKit na fyzickém zařízení ale zatím nebyl změřen.
