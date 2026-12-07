# HotspotCore – výpočetní jádro AR mapy

Samostatný Swift package pro iOS 17 a macOS 14 (Swift tools 6.0), bez závislostí. Importuje jen `Foundation`, bez ARKit či UIKit; geografii počítá v `Double`. Vznikl nezávisle na `prototype/`.

## Co umí

- GRS80 / UTM 33N: dopředná Krügerova řada do šestého řádu, numerická inverze a konvergence mřížky. `UTM33` pojmenovává souřadnice easting/northing, přestože autoritativní EPSG:3045 definuje pořadí os N/E. Pole JSON nikdy nejsou anonymní dvojicí N/E.
- Lokální metrický rámec lokality, rigidní vážené zarovnání bez změny měřítka nebo zrcadlení, rezidua a nejistoty.
- EKF se stavem `[theta, cE, cN, bE, bN, beta]`, GPS/VIO/kompas, body a vzdálené cíle, zachování polohy po restartu AR.
- Vyhlazení vykreslení a signál pro prolnutí, odhad bezpečnostní rezervy.
- GeoJSON `Polygon`/`MultiPolygon` v lon/lat, `site.json` a JSON Lines senzorových událostí bez snímků a bez síťových přenosů.

## Osy, úhly a kompas

```text
Pohled shora:

          N (grid) / q.y = -AR.z
          ^
          |      kladny theta: proti smeru hodin
          |     /
          +--------------> E (grid) / q.x = AR.x

map = R(theta) * q + t
R(theta) = [[cos(theta), -sin(theta)],
            [sin(theta),  cos(theta)]]
```

`EN` jsou metry od `SiteFrame.origin` vůči **severu a východu mřížky UTM**, nikoli zeměpisnému severu. `ARPlanar(arX:arZ:)` převádí `q=(x,-z)` z AR světa s `.gravity`. Úhly jsou radiány v `(-π, π]`, kromě kompasu, konvergence a výslovně pojmenované rotace balíčku ve stupních. Přímo měněný `Alignment.theta` normalizuje volající; operace jádra normalizují výsledky samy.

`deviceYawAR` je pravotočivý yaw kolem AR osy **+Y**, ne azimut paprsku v rovině EN. Pro dopředný kamerový paprsek `-Z` platí `q=(-sin(yaw),cos(yaw))`, takže jeho rovinný úhel je `π/2 + yaw`. `trueHeadingDeg` udává azimut od zeměpisného severu po směru hodinových ručiček. Při konvergenci `gamma` se znaménkem podle PROJ platí:

```text
map ray angle = pi/2 - trueHeading + gamma
theta = gamma - trueHeading - deviceYawAR
compass measurement = theta + beta
```

`beta` je bias **převedeného úhlu theta**, tedy opačné znaménko proti aditivní chybě azimutu kompasu. V Praze je `gamma ≈ -0,445°`, nikoli `+0,445°`; v přesném referenčním bodě 50,0966 N / 14,4153 E je `-0,448545668°`. Při nulovém AR yaw a azimutu 90° vychází `theta = -90,445°`: dopředný paprsek míří na východ a nepatrně na jih mřížky. To ověřuje samostatný test.

API filtru neobsahuje geografický počátek, proto **konvergenci musí dodat aplikace**. Výchozí `FilterConfig.gridConvergenceDeg = 0` je neutrální, nikoli pražská konstanta:

```swift
let coordinate = Projection.latLon(frame.origin)
let config = FilterConfig(gridConvergenceDeg:
    Projection.gridConvergenceDeg(lat: coordinate.lat, lon: coordinate.lon))
var filter = GeoAlignFilter(config: config)
```

Před předáním `CLHeading` sjednoťte orientaci displeje a referenčního paprsku: `heading` a `deviceYawAR` musejí popisovat stejný fyzický směr. Při náklonu nad 60° či špatném sledování potlačí kompas aplikace; API náklon nepřijímá. Jádro odmítá `accuracyDeg > 25`, zápornou přesnost, záporný či neplatný heading a nekonečná či NaN měření.

## Filtr a kalibrace

1. `predict` přijímá aktuální `userAR` a monotónní čas v sekundách. První volání stanoví referenční AR polohu; volejte je před prvním GPS měřením. Stejné či starší časy ignoruje, posun otáčí aktuálním `theta`. Stav se vztahuje k uživateli, ne počátku AR.
2. GPS měří `c+b`; první platné měření inicializuje polohu. `horizontalAccuracy` je efektivní směrodatná odchylka na osu, nikoli zaručený statistický význam údaje Core Location. Časy musejí růst. Opožděné GPS párujte s odpovídající AR polohou, ne aktuálním VIO snímkem. `Date` na čas od startu systému převádí aplikace.
3. GPS bias je Gauss–Markov: `b <- exp(-dt/tauB)*b`, `Qb = sigB²*(1-exp(-2dt/tauB))`; výchozí `sigB=4 m`, `tauB=300 s`.
4. Výchozí VIO drift je 1,5 % ušlé dráhy. Poziční variance na osu přibývá o `vioDrift² * (s_new²-s_old²)`; dráha se nuluje při kontrolním bodu či resetu. Bez známého natočení se posun zahazuje a variance roste s druhou mocninou celkového posunu od ztráty natočení nebo poslední přijaté opravy polohy, ne se součtem čtverců posunů snímků. Oba výpočty jsou nezávislé na snímkové frekvenci. Úhlový procesní šum je `0,1°/√m` a `0,02°/√s`, drift biasu kompasu `0,02°/√s`. Jde o pracovní model, ne měření hardwaru.
5. χ² brána GPS je **13,8 / 2 DoF**, kompasu **10,8 / 1 DoF**. Po osmi odmítnutých platných odlehlých měřeních deváté projde bez brány a vynuluje čítač. Neplatná měření se nepočítají. Dlouhá kovová anomálie tak může ovlivnit filtr, který nemá bezpečnostní certifikaci.
6. Jediný bod používá EKF model `c + R(theta)*(pointAR-userAR)`. Alespoň dva body téhož AR sezení umožní také dávkový vážený rigidní fit: přenastaví `theta,c`, zachová biasy a z geometrie přepočte korelovanou nejistotu polohy u uživatele. Opakované ťuknutí na stejné mapové souřadnice v témže sezení nahradí AR pozorování pro fit; v jednobodové EKF větvi znovu nesníží mapovou nejistotu bodu. Stačí dva odlišné body. Kolineární dvojice v rovině není degenerací, shodné body či nulová rotační informace ano.
7. `updateYaw` měří přímo úhel z dobře známého vzdáleného cíle. `YawSighting.theta` porovnává úhel uživatel→cíl s AR paprskem, `sigma` kombinuje `userPosSigma / distance` a chybu zamíření kvadraticky.
8. `BearingInitializer.solve` inicializuje natočení a polohu bez kompasu ze směrů na známé body (alespoň 2 dobře rozložené směry se slabým odhadem polohy z GPS nebo alespoň 3 směry bez GPS), odmítá malý úhel mezi směry či nebezpečnou geometrii a při jednoznačné shodě vyřadí odlehlý směr; `GeoAlignFilter.applyBearingInitialization` přenese výsledný stav a korelovanou 3×3 kovarianci do filtru bez zapnutí zámku zemního fitu.
9. `onSessionReset` zachová polohu uživatele a biasy, zruší staré AR kontrolní dvojice a nastaví `sigmaTheta=π`. Neznámý pohyb od poslední sledované polohy do resetu (např. při běhu na pozadí) zvětší poziční varianci každé osy o `(maximumUnobservedSpeed * dt)²`, kde `maximumUnobservedSpeed = 2 m/s`. Bez času poslední polohy i GPS se poloha zahodí do příštího GPS. `isInitialized` zůstane `false` do kompasu, zaměření yaw nebo dvojice bodů. Resetu předejte novou AR polohu a čas ve stejných hodinách jako `predict`; hned pokračujte predikcí. Starou a novou AR soustavu nelze odčítat.

Kovariance se aktualizuje Josephovým tvarem. `sigmaPos` je odmocnina největšího vlastního čísla pozičního bloku, tedy nejistota nejhoršího směru (m); `sigmaTheta` je 1σ v radiánech. `positionSigma(atMap:)` přenáší celý korelovaný blok `[theta, cE, cN]` kovariance na zadaný mapový bod. Samotné `isInitialized` znamená jen dostupný odhad polohy i natočení, **nikoli oprávnění vstoupit do nebezpečné oblasti**.

## Rezerva a vykreslení

`SafetyMargin.radius(distance:sigmaPos:sigmaTheta:k:)` vrací konzervativní `r = k * (sigmaPos + distance * sigmaTheta)`, standardně `k=2`, bez podhodnocení korelované chyby polohy a azimutu. Přesnou propagaci v bodě poskytuje `GeoAlignFilter.positionSigma(atMap:)`. Záporné či neplatné vstupy vracejí nekonečnou rezervu, nikdy nulu. Drift od kalibrace zahrnuje `sigmaPos`, znovu se nepřičítá. Vzorec není přesný kvantil 2D rozdělení ani garantovaná mez: nezahrnuje chybu radiační mapy, terénu, systémovou chybu zaměření ani selhání AR. Dozimetr a nezávislá kontrola v terénu jsou nezbytné.

`RenderSmoother` vyhlazuje polohu kolem aktuálního uživatele a úhel nejkratší cestou přes ±π, s časovou konstantou 1,5 s. Časový krok se pro opravy omezuje na 0,1 s (pauza nesmí vyvolat skok), rychlost opravy polohy na 2,5 m/s a úhlu na 1°/s. První platný cíl se zobrazí přímo, protože předchozí obraz ještě neexistuje. Neplatný cíl zachová předchozí obraz, neplatné `dt` obraz zmrazí. `needsCrossfade` je **úrovňový signál**, dokud rozdíl poloh u uživatele přesahuje 8 m; aplikace obstará prolnutí a nemá znovu spouštět animaci v každém snímku. Čistá rotace kolem uživatele tuto translační podmínku nespouští. Nastavení odezvy (`RenderSmoother.Response`) lze měnit bez ztráty zobrazeného stavu přes `setResponse`, takže změna nevyvolá skok: aplikace používá `calibrated` (0,35 s, 2,5 m/s, 30°/s) po kalibraci a pomalejší `approximate` (4 s, 0,5 m/s, 3°/s) pro opravy z GPS a kompasu bez kalibrace. Vykreslené vyhlazení není změnou odhadu filtru: bezpečnostní rozhodování musí zohlednit i rozdíl mezi vyhlazeným a odhadnutým umístěním.

## Soubory a API

[API.md](API.md) zachovává původní integrační kontrakt a doplňuje veřejné konstruktory datových typů, konfigurovatelné parametry filtru, `ARPlanar(x:y:)`, `CoreError` a `SitePackage.Relocation.apply(_:)`.

`GeoJSONLoader` očekává `FeatureCollection` s geometrií `Polygon` nebo `MultiPolygon`. Hierarchie je `polygons → rings → points`; první kruh je vnější a další jsou otvory. Pořadí kruhů se zachovává. Kruh má nejméně čtyři body, první zopakovaný na konci jej uzavírá. Souřadnice GeoJSON jsou v pořadí **lon,lat**, nikoli lat,lon; výšky se validují, ale ignorují. Parser nenahrazuje chybnou geometrii ani dávku vymyšlenými hodnotami. Volitelné `level_uSv_h` musí být nezáporné číslo, ne řetězec ani boolean. Vlastnosti se zachovávají jako řetězce, složené hodnoty jako kanonický JSON. ID se bere z `Feature.id`, pak z `properties.id`, jinak má tvar `feature-N`. Prázdná kolekce je platná.

Celý import má rozpočet `GeoJSONLoader.maximumVertices = 4000`, včetně uzavíracích a opakovaných bodů napříč všemi features. Topologie se kontroluje v lon/lat i po projekci: odmítají se nulové plochy, samoprotínání, dotyk nesousedních hran a zpětný chod po hraně. Díry musí ležet přísně uvnitř obalu, nesmějí se dotýkat jeho hranice, křížit se, překrývat ani vnořovat. Komponenty jedné `MultiPolygon` nesmějí sdílet úsek hrany ani mít překryv vnitřků; bodový dotyk a ostrov uvnitř díry jsou povolené. Různé features se mohou překrývat, například vnořené dávkové hladiny. Sousední duplicitní body se při kontrole normalizují, ale vrácená geometrie zůstává beze změny. Jde o konzervativní podporovanou podmnožinu polygonů, nikoli obecnou opravu libovolné topologie nebo přesnou aritmetiku geometrických predikátů.

`SitePackage.load` přijímá `schemaVersion=1`, konečný počátek, libovolný počet bodů včetně nuly, unikátní neprázdná ID a kladné konečné sigma. Přesun obsahuje pouze posun a rotaci kolem pivotu; měřítko je pevné 1:1. Načítání **neaplikuje přesun automaticky**. Aplikace musí stejným `relocation.apply` transformovat počátek, všechny kontrolní body i geometrii mapy. Při načtení je neznámý JSON klíč ignorován standardním `Codable`; nezavádí další parametr transformace.

Volitelný `SitePackage.synthetic: Bool?` zachovává označení syntetické lokality i v prázdné scéně a v senzorovém záznamu. Starší balíčky bez klíče se načtou s `nil`; nepřítomnost příznaku sama o sobě nedokazuje měřený původ dat. Limit kompasu zpřístupňuje `GeoAlignFilter.maximumCompassAccuracyDegrees = 25.0`, aby diagnostika aplikace odpovídala skutečnému odmítání měření filtrem.

```json
{
  "schemaVersion": 1,
  "origin": {"easting": 500000, "northing": 5500000},
  "controlPoints": [
    {"id": "synthetic", "utm": {"easting": 500010, "northing": 5500020}, "sigma": 0.2, "kind": "ground", "note": "Synthetic example"}
  ],
  "relocation": null
}
```

`SensorLog.encodeLine` přidává LF a `decode` čte všechny neprázdné řádky v původním pořadí; toleruje CRLF i poslední řádek bez LF, chybný řádek ukončí načítání chybou. Schéma používá standardní pojmenované varianty Swift `Codable`, například:

```json
{"heading":{"accDeg":5,"t":3,"trueDeg":90}}
```

`arPose.yaw` může být `null`: zařízení je příliš nakloněné pro spolehlivý vodorovný směr. Přehrávač nesmí chybějící směr nahradit nulovým úhlem.

Záznam je bez snímků, ale **obsahuje polohu**. Exportuje jej výslovným lokálním úkonem uživatel, balíček sám nic neukládá. Testy neobsahují terénní exporty ani záznamy zařízení.

## Testy a reference

Z kořene repozitáře na Macu s nainstalovaným Xcode / Swift:

```sh
swift test --package-path app/HotspotCore
cmp AGENTS.md CLAUDE.md
```

Testy pokrývají šest předem vypočtených bodů projekce v ČR (tolerance 1 mm na souřadnici), inverzi, znaménka konvergence/kompasu, rigidní fit se šumem a bez zrcadlení, degenerace, syntetickou trajektorii a kontrolní body, restart, brány a obnovu, NaN/overflow, drift, vyhlazení, GeoJSON, validaci balíčku a senzorový záznam. Čísla projekce byla vytvořena před implementací tímto výpočtem, nikoli odvozena z testované Swift implementace:

```sh
.venv/bin/python -I -c 'from pyproj import Transformer, Proj; transform = Transformer.from_crs(4326, 3045, always_xy=True); projection = Proj("EPSG:3045"); points = [(50.0966,14.4153),(49.2,16.6),(49.75,13.38),(50.77,15.06),(48.98,14.47),(49.83,18.28)]; [print(lat,lon,transform.transform(lon,lat),projection.get_factors(lon,lat).meridian_convergence) for lat,lon in points]'
```

Jde o matematické referenční souřadnice, nikoli polohy skutečného zařízení. Vzorce projekce: [Karney, Transverse Mercator](https://geographiclib.sourceforge.io/2009-03/transversemercator.html). Návrh filtru vychází z [rešerše fúze polohy](../../docs/research/fuze-polohy-gps-arkit.md). Přiložené [Python experimenty](../../docs/research/sim-fuze-polohy/README.md) jsou samostatný výzkumný model s odlišnými parametry a zpracováním měření, nikoli referenční implementace Swift jádra nebo ověření jeho přesnosti. Krügerova řada a milimetrová přesnost jsou určeny pro oblast ČR / zónu 33, nikoli pro celý svět nebo singularitu Transverse Mercator. Inverze vrací NaN mimo podporovaný severní rozsah souřadnic.

Převod lat/lon používá elipsoid GRS80 bez časově závislé realizace referenčního rámce. **Milimetrová shoda projekce s PROJ není milimetrovou přesností GPS**: rozdíl WGS84/ITRF proti ETRS89 není řešen a skutečnou orientaci, tracking, drift i bezpečnost musí člověk ověřit na iPadu.
