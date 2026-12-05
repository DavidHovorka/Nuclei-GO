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

Při spuštění aplikace nejprve zkusí dvojici `site.json` a `isolines.geojson` v jejím `Documents`. Oba soubory musejí existovat, každý se vejít do 32 MiB a projít validací; jinak použije vestavěné syntetické demo a zobrazí chybu. Volitelné `synthetic: true` v `site.json` se zachovává i v senzorových záznamech a označuje syntetický původ také u prázdné mapy pozadí. Stejné upozornění vyvolá vlastnost `synthetic` v GeoJSON vrstvách.

Aplikace umí načítat nová data přímo za běhu přes **Import** (výběr souborů přes Apple Files, bez úpravy kódu a bez překompilování):

1. Nejprve nahrajte **Site / calibration JSON** (`site.json`). Načtení nové lokality vymaže předchozí vrstvy.
2. Poté nahrajte **GeoJSON layer** (`*.geojson`).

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
4a. Po zaměření každého bodu aplikace vypíše potvrzení a v sekci Calibration označí bod zeleně (reziduum v cm). Po dvou zaměřených bodech se v AR objeví značky všech známých zemních bodů: zelené u zaměřených, **oranžové tam, kde má ležet ještě nezaměřený bod**. Od dvou zaměřených bodů filtr přestane poslouchat kompas (jeho chyby uvnitř budov jsou systematické a pomalu by otáčely zkalibrovanou mapu); obnovení kompasu vyžaduje reset sezení nebo **Live / restart**. Každý zaměřený bod přepne překryv na nový fit okamžitě (bez vyhlazování) a značky bodů se kreslí přímo podle filtru, aby po velké opravě natočení neležely metry vedle pásky.
5. Pro zpřesnění azimutu můžete zamířit vzdálený cíl (`distantTarget` ve vzdálenosti **> 30 m**) tlačítkem **Sight distant target**.

## Záznam senzorů a offline přehrávání

- **Record sensors** spustí záznam do souboru `sensors-<UUID>.jsonl` (JSON Lines) z čistého stavu filtru a resetovaného AR sezení. Export je možný přes **Export recording** (`ShareLink`).
- **Upozornění na soukromí:** záznam neobsahuje kamerové snímky, ale **obsahuje přesné souřadnice polohy (GPS)**. Sdílejte ho pouze vědomě.
- Maximální velikost záznamu je **32 MiB** (`32 * 1024 * 1024` bajtů). Opožděné dodání GPS/kompasu se ukládá s tolerancí zpoždění do **3,0 s** za posledním časovým razítkem bez přeuspořádávání a s volitelným `arPose.yaw` (`null` při velkém náklonu).
- **Import → Sensor recording JSONL** přehraje záznam **offline** (zastaví živou kameru i polohu); návrat do živého režimu je tlačítkem **Live / restart**.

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
- Aplikace používá lokální aproximaci roviny země z ARKit raycastu; **neobsahuje** 3D model terénu (DMR), ortofoto, rastr dávky ani stolní (tabletop) náhled.
- Aplikace zatím nenačítá výstupy analytické pipeline (`hotspots/`): `manifest.json`, rastry ani vrstvy čistých četností radionuklidů s `level_cps`. Importuje `site.json` a jednu kolekci GeoJSON s `level_uSv_h`.
- Kód `HotspotCore` a `HotspotAR` nevychází z odstraněného `prototype/`.
- Dne 5. 12. kolem 00:14 Europe/Prague bylo ověřeno podepsané sestavení, instalace aktualizace bez odinstalování a úspěšné spuštění na fyzickém iPadu Pro 11″ (3. generace). Po instalaci zůstaly všechny tři senzorové záznamy zachovány. Kontrola vzhledu AR člověkem na zařízení, chůze s touto verzí a absolutní přesnost proti nezávislým bodům zatím ověřeny nejsou.
- Nový záznam z 00:03 obsahuje kompas s nahlášenou nejistotou přibližně 36°. Filtr podle stávajícího limitu 25° správně odmítne azimut a bez kontrolních bodů se neinicializuje; aplikace nyní tento důvod zobrazuje. Limit nebyl uvolněn kvůli demonstraci.
- Výstražný pás má konzervativní čtvercové spoje rohů a poloměr zaokrouhlený nahoru po 0,25 m. Výplně, pásy a obrysy jsou v oddělených výškových pásmech. Pás používá jednu mesh na vrstvu, nikoli novou entitu pro každou hranu při změně poloměru; výkon RealityKit na fyzickém zařízení ale zatím nebyl změřen.
