# Zarovnání AR scény podle okolních objektů (bez vstupu do plochy)

*Výzkum z 4. 12. 2026. Kontextem je mapa záření 100 × 100 m v Praze a iPad Pro Cellular s GPS a LiDARem, bez RTK, v aplikaci ARKit + RealityKit. Cíl je azimut ≤ ~0,5° a poloha ≤ 0,5 m. Do plochy se nesmí vstoupit ani v ní umístit značky.*

---

## 0. Shrnutí (TL;DR)

1. **Azimut vyžaduje dlouhou základnu.** Jeho chyba je přibližně √2 · σ_bodu / délka_základny. Ani nejlepší volně dostupný podklad (katastrální body s kódem kvality 3, σ = 0,14 m) nedá na krátké fasádě 0,5°: při délce 10 m vychází 1,1°, při 20 m 0,57°, při 30 m 0,38° a při 60 m 0,19°. **Rovná fasáda dlouhá 10–30 m tedy nestačí pro azimut ≤ 0,5°.** Podél bezpečného okraje potřebujeme **alespoň 2 body vzdálené ≥ 40–60 m**.
2. **Dopad chyby:** azimutová chyba 0,5° posune bod ve vzdálenosti 100 m o 0,87 m a roh plochy (141 m) o 1,23 m. Pro přesnost 0,5 m v celé ploše 100 × 100 m potřebujeme při kalibraci z rohu přibližně **0,25–0,3°**. Při kalibraci ze středu delší strany stačí asi 0,4°.
3. **Doporučení pro jeden den:** Seřídit **2–4 body 2D Helmertovou transformací** (rotace a posun) metodou nejmenších čtverců. Uživatel z okraje zaměří LiDARem nebo raycastem body se známými souřadnicemi: rohy budov z katastru (KK3), body bodového pole ČÚZK nebo rohy plotů ověřené na ortofotu. Vzdálenosti mezi nimi změří ARKit VIO s chybou zhruba 1 %. Přidat **ruční doladění** průhledného obrysu budov či plotu: posuvník azimutu ±2° po 0,05° a tažení pro posun. Tím se výsledek zkontroluje a zpřesní. Automatický ICP nebo model-based tracking nelze za jeden den spolehlivě postavit.
4. **Hotové služby cílovou přesnost nezajistí.** Apple ARGeoTracking podle dostupných informací Prahu nepodporuje (ověřit za běhu voláním `checkAvailability`). Google ARCore Geospatial / Streetscape funguje na iOS a Praha má Street View, ale přesnost je řádově v metrech a stupních, nikoli 0,5°. VisionLib / Vuforia jsou placené a georeferenci by bylo třeba stejně doplnit ručně.

---

## 1. Jakou přesnost potřebujeme? (geometrie chyb)

### 1.1 Azimutová chyba → poloha na vzdálenost d

Boční posun = d · tan(Δazimut):

| Δ azimut | 50 m | 100 m | 141 m (úhlopříčka) |
|---|---|---|---|
| 0,25° | 0,22 m | 0,44 m | 0,62 m |
| 0,5° | 0,44 m | 0,87 m | 1,23 m |
| 1° | 0,87 m | 1,75 m | 2,46 m |
| 2° | 1,75 m | 3,49 m | 4,92 m |

To potvrzuje i výzkum: chyba registrace AR je **citlivější na orientaci než na polohu**, hlavně u vzdálených objektů ([UCL – Outdoor AR tracking](https://discovery.ucl.ac.uk/id/eprint/10169593/1/DC_Outdoor_AR_Tracking_Ziwen.pdf)). Esri v dokumentaci píše totéž: „small errors in heading cause big problems with the placement of scene content“ ([ArcGIS Swift – Display scenes in AR](https://developers.arcgis.com/swift/scenes-3d/display-scenes-in-augmented-reality)).

### 1.2 Azimut z úsečky mezi dvěma body

Body jsou na koncích základny délky L a každý má polohovou chybu σ (na ose). Pak platí σ_azimut ≈ √2 · σ / L (v radiánech):

| σ bodu \ L | 10 m | 20 m | 30 m | 60 m | 100 m |
|---|---|---|---|---|---|
| 0,14 m (katastr KK3) | 1,13° | 0,57° | 0,38° | 0,19° | 0,11° |
| 0,30 m (ortofoto, dobrý bod) | 2,43° | 1,22° | 0,81° | 0,41° | 0,24° |
| 0,50 m (IPR 3D, OSM) | 4,05° | 2,03° | 1,35° | 0,68° | 0,41° |

(Výpočet: vlastní, z uvedeného vzorce.)

**Závěr:** Rovná fasáda dlouhá 10–30 m dává i v nejlepším případě (podklad KK3 a přesné měření) chybu 0,4–1,1°. Rozhoduje kvalita podkladu, nikoli LiDAR. Pro 0,25–0,5° potřebujeme **základnu ≥ 40–60 m** nebo **více bodů** (chyba klesá přibližně s 1/√n).

### 1.3 Chyba měření na straně iPadu

- **LiDAR a plocha zdi:** Ve statickém testu dosáhl iPad Pro vůči referenční rovině přesnosti až 1 mm (stativ, rovná zeď). V dynamickém použití jsou odchylky větší ([přehled studií, ISPRS 2022](https://isprs-archives.copernicus.org/articles/XLIII-B4-2022/303/2022/isprs-archives-XLIII-B4-2022-303-2022.pdf), [DOAJ – Applied System Innovation 2022](https://doaj.org/article/713bedcb1a8149668a92c4e4703c42d4)). Do 5 m je přesnost v řádu decimetrů a systematická chyba roste se vzdáleností. Normálu zdi ve skenu o ploše ~5 × 3 m odhaduji na 0,3–1°. Přesnost úhlu normály roviny ARKit jsem v literatuře nenašel, proto jde o **odhad vyžadující test**.
- **VIO drift ARKitu** při chůzi podél okraje je typicky zhruba 0,5–2 % uražené dráhy. Na 50 m je to tedy 0,25–1 m, ale hlavně jde o pomalé stáčení. Proto chceme body měřit v jedné souvislé session a krátce za sebou. Taky je dobré se vrátit na první bod a uzavřít smyčku (kontrola).
- **Závěr:** Dva body vzdálené 50 m umožní určit azimut přesněji než směr jedné krátké zdi. Každý bod lze změřit LiDAR raycastem zblízka (≤ 3–5 m), s chybou ~2–5 cm.

---

## 2. Ruční zarovnání (ghost overlay)

### Kdo to dělá
- **Esri ArcGIS Maps SDK (Swift Toolkit) – `WorldScaleSceneView`** má vestavěný **calibration view se slidery pro heading a elevation**. Esri doporučuje nechat kalibraci stále dostupnou, protože při chůzi se chyba azimutu projeví a bude potřeba kalibrovat znovu ([Swift – AR navigate route sample](https://developers.arcgis.com/swift/v200/sample-code/augment-reality-to-navigate-route/), [Kotlin CalibrationView](https://developers.arcgis.com/kotlin/toolkit-api-reference/arcgis-maps-kotlin-toolkit/com.arcgismaps.toolkit.ar/-world-scale-scene-view-scope/-calibration-view.html)). Qt verze umí ladit i polohu, výchozí krok slideru je 0,01 ([Qt CalibrationView](https://developers.arcgis.com/qt/toolkit/api-reference/qml-calibrationview.html)). Při kalibraci Esri ztlumí basemapu nebo ji zobrazí poloprůhledně, aby šlo kontrolovat shodu ([Android sample](https://developers.arcgis.com/android/java/sample-code/navigate-in-ar), [iOS docs](https://developers.arcgis.com/ios/scenes-3d/display-scenes-in-augmented-reality)). Esri neuvádí žádná čísla přesnosti.
- **vGIS** (AR pro inženýrské sítě) uvádí centimetrovou přesnost, ale s **RTK GNSS** (doporučeno ≤ 5 cm) a „walk calibration“: uživatel chodí po čáře v AR ([Bad Elf × vGIS](https://www.bad-elf.com/pages/vgis), [vGIS – Holographic GIS](https://prod-meemim-vgis-io-testing.azurewebsites.net/?p=342), [Leica – vGIS](https://leica-geosystems.com/products/gis-collectors/gis-partners/vgis)). Jsou to marketingová čísla a bez RTK pro nás nepoužitelná. Princip „projdi základnu a z ní urči azimut“ je ale stejný, jaký doporučuji.
- **Akademicky:** ruční (user-aided) registrace venku přes existující 3D modely ([BADW – DGK](https://publikationen.badw.de/de/048987277/048987277.pdf)), uživatelem řízené zarovnání překryvu hradu ([EuroVR 2018 Castlegate](https://eprints.whiterose.ac.uk/136412/1/EuroVR_Castlegate_SUBMITTED_02_07_2018.pdf)), měření chyby ruční registrace jako 2D vzdálenosti hran budovy a modelu na screenshotu ([BIMxAR](https://arxiv.org/pdf/2204.03207)), GeoAR kalibrace (TU Wien 2024, [PDF](https://repositum.tuwien.at/bitstream/20.500.12708/197990/1/Galvao%20Marcelo%20L%20-%202024%20-%20GeoAR%20a%20calibration%20method%20for%20geographic-aware...pdf)). Každý stupeň chyby trackingu měřitelně zvyšuje chybu uživatele a snižuje jeho důvěru v systém ([UCF ARTrust 2024](https://sreal.ucf.edu/wp-content/uploads/2024/08/C_G____ARTrust____Accuracy___Precision.pdf)). Konkrétní studii, která by v stupních uváděla přesnost ručního zarovnání obrysu budovy venku, jsem nenašel.

### Jak přesné to může být (vlastní odhad)
- **Rozlišení displeje není limit:** Zorné pole iPadu je ~60° na ~2000 px, tedy ~0,03°/px. Uživatel zarovná hranu s přesností ±3–5 px, tedy **~0,1–0,15°**.
- **Přesnost omezují podklad a paralaxa.** Katastr zobrazuje půdorys budovy u země, zatímco kamera snímá fasádu se zateplením, římsami a střechou. Odchylka 0,1–0,5 m na hraně vzdálené 20 m odpovídá 0,3–1,4°. Ruční zarovnání podle jedné blízké budovy proto dosáhne zhruba **0,5–1,5°**. U vzdálených, jasně definovaných hran (roh budovy 80 m za plochou) je odhad lepší: **0,2–0,5°**.
- **Výška:** obrys musí ležet na skutečném terénu. Použít plochu podlahy / země z ARKitu, ne GPS výšku.

### UX doporučení
- Překryv: obrysy budov a plotů jako **svislé průhledné stěny výšky 2–3 m** (ne jen čáry na zemi, ty se v perspektivě špatně srovnávají). K tomu volitelně ortofoto jako poloprůhledná deska na zemi.
- Ovládání: **dvouprstá rotace = azimut** (jemný režim 0,05°/krok + tlačítka ±0,1°), **tah = posun E/N**. Zobrazovat aktuální korekci (Δaz, ΔE, ΔN).
- Prvky, které je dobré zobrazit pro kontrolu: rohy budov na **opačné straně plochy** (dlouhá páka, nejcitlivější na azimut), sloupy plotu, obrubníky.
- **Postup ve dvou fázích:** Nejprve automaticky zarovnat body (kap. 3), teprve pak výsledek ručně doladit. Uživatel tak nezačne s chybou kompasu 15°.

---

## 3. LiDAR sken a lícování na známý půdorys

### 3.1 Varianty
| Varianta | Co dává | Přesnost azimutu (odhad) | Náročnost |
|---|---|---|---|
| **A. Body (2–4) LiDAR raycastem na rohy / body se známými souřadnicemi** | posun + azimut (Helmert 2D, LSQ) | 0,2–0,4° při základně 50–60 m a podkladu KK3 | **nízká, ~půl dne** |
| B. Jeden roh budovy (2 stěny) | poloha rohu + azimut z normál stěn | 0,5–1,5° (krátké stěny, zateplení) | střední |
| C. Rovná fasáda 10–30 m (fit přímky) | azimut + posun kolmo na fasádu (podél ne) | 0,4–1,1° (limit podkladu) | střední |
| D. 2D ICP: horizontální řez LiDAR mesh vs. polygony budov/plotů | plný 2D pose | ≈ jako C/A, podle délky a rozložení hran; riziko lokálního minima | vysoká |

- **ICP 2D** vyžaduje počáteční odhad (GPS ±5 m, kompas ±15°) a půdorysy s výraznými rohy. Podél jedné rovné zdi ICP neurčí posun. Možný postup: převést `ARMeshAnchor` na vrcholy ve výšce 0,5–2 m nad podlahou, z nich získat 2D body a spustit point-to-line ICP proti hranám katastrálních polygonů. Za jeden den je to riskantní kvůli ladění v terénu, vegetaci a autům.
- **Roh budovy** je dobrý na polohu (průsečík dvou rovin, ~5 cm). Azimut z krátkých stěn ovlivňují zateplení (ETICS +10–20 cm), parapety a soklíky, takže sám o sobě ≤ 0,5° spolehlivě nedá.

### 3.2 Doporučená metoda (A) – detailně
1. Před výjezdem: na mapě vybrat **2–4 dobře identifikovatelné body podél bezpečného okraje, ideálně ≥ 50 m od sebe**, se souřadnicemi v S-JTSK:
   - lomové body budov / plotů z **katastrální mapy** (pozor na kód kvality, kap. 5.2),
   - **body bodového pole ČÚZK**, tj. PPBP a zhušťovací body (hřeby a značky v chodnících, na budovách). Souřadnice a místopisy jsou zdarma v aplikaci Bodová pole na Geoportálu ČÚZK ([ČÚZK – Informace o geodetických základech](https://www.cuzk.gov.cz/Zememerictvi/Geodeticke-zaklady-na-uzemi-CR/Informace-o-geodetickych-zakladech,/Informace-o-geodetickych-zakladech.aspx), [portal.gov.cz – údaje o bodech](https://portal.gov.cz/sluzby-vs/poskytnuti-udaju-o-bodech-bodovych-poli-S2447)). Přesnost je centimetrová, ale body je nutné v terénu dohledat a mohou být zničené.
   - rohy plotů / obrubníků z ortofota (horší, ~0,3 m).
2. V terénu: jedna ARKit session (`ARWorldTrackingConfiguration`, `sceneReconstruction = .mesh`, `worldAlignment = .gravity`). U každého bodu uživatel zaměří zaměřovačem z ≤ 3 m. Raycast na LiDAR mesh dá bod v AR souřadnicích. Lepší je vzít medián z několika tapů.
3. Výpočet: 2D podobnostní transformace **bez měřítka** (rotace θ + posun t). Nejmenší čtverce (Kabsch/Umeyama ve 2D) mezi body v AR (x, z) a body v mapě (E, N). Reziduum každého bodu ukázat uživateli: **rezidua > 0,3 m = špatný bod nebo drift**.
4. Kontrola: vrátit se na první bod (uzavření smyčky) a podívat se na ghost overlay vzdálených budov. Případně ručně doladit.
5. Měřítko: ARKit je metrický, měřítko neodhadovat. Rozdíl v délce základny AR vs. mapa (> 1 %) slouží jako indikátor driftu nebo chyby v bodech.

---

## 4. Model-based tracking a hotové služby

| Řešení | iOS | Praha? | Přesnost | Cena / licence | Verdikt na 1 den |
|---|---|---|---|---|---|
| **Apple ARGeoTrackingConfiguration** (Location Anchors) | ano, A12+ s GPS | podle všeho **ne**. Podpora US měst, Londýna a dalších vybraných oblastí. Ověřit runtime voláním `ARGeoTrackingConfiguration.checkAvailability(at:)` ([Apple docs](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration), [Apple forum](https://developer.apple.com/forums/thread/670260)) | bez lokalizačních snímků i horší než world tracking ([forum](https://developer.apple.com/forums/thread/745033)) | zdarma | jen zkusit availability, nespoléhat |
| **Google ARCore Geospatial API (VPS) + Streetscape Geometry** | ano (ARCore SDK pro iOS) | VPS stojí na Street View, Praha má Street View, takže je to pravděpodobné. Ověřit `checkVPSAvailability` ([docs](https://developers.google.com/ar/develop/ios/geospatial/check-vps-availability)) | „typicky ~5 m a 5°“ ([iOS Streetscape](https://developers.google.com/ar/develop/ios/geospatial/streetscape-geometry)). S VPS „často sub-metr a sub-stupeň“ ([Jetpack XR](https://developer.android.com/develop/xr/jetpack-xr-sdk/arcore/geospatial)). Vrací `yawAccuracy` (68% interval) ([docs](https://developers.google.com/ar/develop/c/geospatial/obtain-device-pose)). | zdarma do kvót, Google Cloud API key | **zajímavá záloha / počáteční odhad.** Garantované 0,5° to nedá, ale může nahradit kompas (15° → ~1–2°). Integrace ~2–4 h. |
| **VisionLib** (model tracking) | ano, integrace s ARKit ([docs](https://docs.visionlib.com/v19.12.1/vl_general__tutorial__external_slam.html)) | na libovolný 3D model, ale určené pro objekty / stroje, ne celé budovy venku | sub-cm u objektů | komerční licence | ne |
| **Vuforia Model / Area Targets** | ano | Area Target se musí předem naskenovat (tj. chodit v ploše) | cm | komerční | ne |
| **Immersal** (VPS z vlastního skenu) | ano | mapu je potřeba naskenovat. Šlo by jen z okraje, pak georeferencovat | ~cm–dm relativně | free tier | ne (stejný problém s georeferencí) |

**Závěr:** Žádné hotové řešení neposkytne v Praze garantovaných 0,5° zdarma. ARCore Geospatial je nejlepší levný počáteční odhad a může nahradit kompas. Konečnou přesnost musí zajistit vlastní body.

---

## 5. Volně dostupné podklady v ČR (a jejich přesnost)

### 5.1 Ortofoto ČÚZK
- Pixel **12,5 cm** (od 2021 na části území, postupně celá ČR) ([metadata Ortofoto ČR](https://geoportal.gov.cz/php/micka/record/basic/CZ-CUZK-ORTOFOTO-R?dlang=eng), [výroční zpráva ČÚZK 2021](https://cuzk.gov.cz/getattachment/8364269b-962a-4abe-8305-f7cfbc31c1c5/Vyrocni-zprava-dle-zakona-c-106-1999-Sb.za-rok-2021.aspx)).
- Polohová přesnost: oficiální garantované číslo jsem nedohledal. Šíma (ČÚZK) uvádí pro Ortofoto ČR s pixelem 20 cm úplnou střední polohovou chybu **~0,27 m**, pro jinou ortofotomapu s pixelem 12,5 cm 0,38 m ([Šíma – Telč 2020](https://lfgm.fsv.cvut.cz/projekty/telc2020/texty/Jiri-Sima.pdf), [TZ Ortofoto ČR](https://geoportal.cuzk.gov.cz/Dokumenty/TZ_Ortofoto_CR.pdf)). **Počítat s ~0,25–0,4 m.**
- **Pozor:** není to true-ortho. Střechy a horní hrany budov jsou vykloněné (metry). Pro lícování brát **jen věci na zemi**: obrubníky, vodorovné značení, paty plotů, kanály.
- Přístup: WMS/WMTS ČÚZK (zdarma, otevřená data).

### 5.2 Katastrální mapa (KN), půdorysy budov
- Body s **kódem kvality 3**: základní střední souřadnicová chyba **mxy = 0,14 m**, mezní polohová chyba 0,39 m. Starší / digitalizované mapy mají až **mxy = 1,0 m** (mezní 2,83 m) ([ČÚZK – Přesnost určení pozemku](https://cuzk.gov.cz/getattachment/7de610c0-8550-47ad-b340-0c18cdf41599/Presnost-geometrickeho-a-polohoveho-urceni-pozemku.aspx), [Metodická pomůcka KatV](https://cuzk.gov.cz/Zememerictvi/Zememericke-cinnosti/Metodicke-pomucky-v-oboru-zememerictvi-a-katastru/2407273922_Metodicka-pomucka_aplikace-KatV-k-SOBR.aspx)). Kód kvality každého bodu je v datech (VFK / „Číselníky k mapě“ [ČÚZK](https://cuzk.gov.cz/Katastr-nemovitosti/Poskytovani-udaju-z-KN/Ciselniky-ISKN/Ciselniky-k-mape.aspx)). **Používat jen body s KK 3 (nebo 4 až 5 s ověřením).**
- Budova v KN = **průnik obvodových zdí s terénem**. Zateplení přidané po zaměření tam typicky není.
- Data: katastrální mapa je **zdarma jako otevřená data** (VFK / GML ke stažení, WMS) na Geoportálu ČÚZK. RÚIAN obsahuje u stavebních objektů hlavně definiční bod. Polygony budov ber z KN.
- **Nejlepší podklad pro rohy budov.**

### 5.3 ZABAGED
- Budovy zpřesněné na **střední polohovou chybu < 1 m** (cíl). Linie původně z mapy ZM10 měly ~8 m ([TZ přesnost ZABAGED 2019](https://geoportal.cuzk.gov.cz/Dokumenty/Technicka_zprava_Zhodnoceni_polohove_presnosti_ZABAGED_2019.pdf), [Zpřesnění ZABAGED s LLS](https://geoportal.cuzk.gov.cz/Dokumenty/ZAVERECNA_ZPRAVA_Zpresneni_ZABAGED_s_vyuzitim_LLS.pdf)). **Na náš účel nepoužitelné.**

### 5.4 IPR Praha – 3D model budov
- Model všech budov a mostů v Praze (LoD1/LoD2, střechy), **stereofotogrammetrie, přesnost „alespoň 0,5 m“** ([Geoportál Praha – Model budov a mostů](https://geoportalpraha.cz/en/data-and-services/articles-and-projects/3d-model/3d-model-budovy-mosty), [3D data of Prague](https://geoportalpraha.cz/en/data-and-services/articles-and-projects/3D-model)).
- Formáty: **multipatch, CityGML, polygonZ**. Licence **CC BY** („podklad © IPR Praha“) ([Open data IPR](https://www.geoportalpraha.cz/en/data-and-services/open-data)). Fotorealistický mesh jen na vyžádání ([3D mesh](https://geoportalpraha.cz/en/data-and-services/articles-and-projects/3D-model/3D-mesh)).
- Hrany jsou **okapové / střešní**, ne půdorys u země (přesahy střech). Pro azimut z obrysů je to horší než KN. **Výborné jako vizuální ghost overlay** (vysoké svislé hrany jsou v kameře dobře vidět, hlavně vzdálené budovy). Převod: CityGML → (Python, `citygml` / FME / Blender) → USDZ / OBJ pro RealityKit.

### 5.5 OpenStreetMap
- Budovy v ČR většinou obkreslené z ortofota, částečně importované z RÚIAN/KN. Přesnost je proměnlivá, **~0,5–2 m**, bez metadat. Hodí se jen na orientační překryv.

### 5.6 Převod S-JTSK (EPSG:5514) → ETRS89 / UTM 33N (EPSG:3045 / 25833)
- **Pozor na transformaci.** Výchozí 7prvková Helmertova transformace (EPSG „S-JTSK to ETRS89 (3/4)“) má chybu řádově **~1 m** ([epsg.io 5514](https://epsg.io/5514-4829)).
- Přesně: oficiální **převodní tabulka ČÚZK `table_yx_3_v1710`** dává **mxy = 0,028 m** ([ČÚZK – transformační programy](https://cuzk.gov.cz/Zememerictvi/Geodeticke-zaklady-na-uzemi-CR/GNSS/Programy-pouzitelne-pro-data-ziskana-pomoci-GN-(2).aspx)). V PROJ ≥ 9.7.1 je jako grid `cz_cuzk_table_-y-x_3_v1710.tif` (proj-data / CDN). Použije se **jen s projekcí EPSG:5514**, ne s geografickým EPSG:4156 ([PROJ mailing list 10/2025](https://lists.osgeo.org/pipermail/proj/2025-October/011921.html), [3/2026](https://lists.osgeo.org/pipermail/proj/2026-March/012018.html)). Ověřit: `projinfo -s EPSG:5514 -t EPSG:3045 --spatial-test intersects -o PROJ` a zkontrolovat, že pipeline obsahuje grid. Alternativa: transformační služba Geoportálu ČÚZK (ETJTZU) ([ČÚZK transformace](https://geoportal.cuzk.cz/(S(ryfaxxzt4zes3mro5hfruzar))/INC/TextMeta/html/EN/help/transformace/about.htm)).
- **Praktická rada:** transformaci dělat **offline v Pythonu (pyproj)** a do iPadu posílat už hotové souřadnice v jednom lokálním metrickém systému. Pro 100 × 100 m stačí lokální ENU nebo UTM. Na iPadu se pak transformace řešit nemusí.
- **Důležité:** pokud jsou data záření z GNSS (WGS84) a referenční body z katastru (S-JTSK), chyba transformace i **chyba GNSS polohy samotných měření** se přímo projeví v AR. Kalibrace AR z katastru je přesná jen do té míry, do jaké sedí mapa záření na katastr. Ověřit u týmu, jakou polohovou přesnost měla měření (RTK?).

---

## 6. Co postavit za ~1 den (doporučený plán)

**Cíl:** azimut ~0,2–0,4°, poloha ~0,2–0,4 m, vše z okraje.

| Čas | Úkol |
|---|---|
| 1 h | Příprava dat (Python): stáhnout KN (VFK / WFS) pro okolí plochy a vybrat 4–6 lomových bodů s KK 3 podél přístupného okraje (rozestup ≥ 50 m). Zkontrolovat body bodového pole v aplikaci Bodová pole. Převést vše + mapu záření do jednoho lokálního systému (UTM 33N přes pyproj s gridem ČÚZK). Export JSON. |
| 3 h | iPad: obrazovka „Kalibrace“. Seznam bodů s fotkou / popisem, zaměřovač, LiDAR raycast (`raycast(from:allowing: .estimatedPlane / mesh)`), medián z 5 tapů, uložení AR bodu. 2D Helmert (rotace + posun, LSQ, rezidua). Aplikace transformace na kořenovou `AnchorEntity` mapy záření. |
| 2 h | Ghost overlay: obrysy budov / plotů z KN jako průhledné svislé stěny 2,5 m + ruční doladění (rotace ±2° s krokem 0,05°, posun). Zobrazení korekcí a reziduí. |
| 1 h | (volitelně) ARCore Geospatial jako počáteční odhad místo kompasu, aby ghost overlay startoval blízko. |
| 1 h | Test venku: kontrolní bod, který nebyl použit v kalibraci (změřit jeho reziduum = skutečná přesnost). Uzavření smyčky. Zapsat čísla do README. |

**Neděláme za 1 den:** 2D/3D ICP na LiDAR mesh, model-based tracking na IPR 3D model, Vuforia / VisionLib / Immersal.

### Rizika
- Málo bodů s KK 3 kolem plochy (např. starší mapa digitalizací) → fallback na ortofoto (body na zemi), azimut ~0,4–0,8° při 50 m.
- Zateplené fasády: měřit rohy u **soklu / paty**, nebo raději body plotu a bodového pole.
- VIO drift při chůzi podél 50+ m: chodit pomalu, kamerou na texturované plochy, nezakrývat LiDAR. Uzavřít smyčku a měřit rezidua.
- ARKit relokalizace / reset ztratí kalibraci → uložit `ARWorldMap` nebo kalibraci zopakovat (trvá ~2 min).

---

## Zdroje (výběr)
- Esri: [Display scenes in AR (Swift)](https://developers.arcgis.com/swift/scenes-3d/display-scenes-in-augmented-reality), [AR navigate route sample](https://developers.arcgis.com/swift/v200/sample-code/augment-reality-to-navigate-route/), [Qt CalibrationView](https://developers.arcgis.com/qt/toolkit/api-reference/qml-calibrationview.html), [DevSummit 2021 AR](https://www.esri.com/content/dam/esrisites/en-us/events/conferences/2021/developer-summit/12343-arcgis-runtime-building-augmented-reality-experiences.pdf)
- vGIS: [Bad Elf](https://www.bad-elf.com/pages/vgis), [Leica partner](https://leica-geosystems.com/products/gis-collectors/gis-partners/vgis); heading s RTK + VIO ~0,1°: [Remote Sensing 15/3709](https://mdpi-res.com/d_attachment/remotesensing/remotesensing-15-03709/article_deploy/remotesensing-15-03709.pdf)
- Apple: [ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration), [Tracking geographic locations in AR](https://developer.apple.com/documentation/arkit/tracking-geographic-locations-in-ar)
- Google: [Streetscape Geometry iOS](https://developers.google.com/ar/develop/ios/geospatial/streetscape-geometry), [VPS availability](https://developers.google.com/ar/develop/ios/geospatial/check-vps-availability), [Geospatial pose / yaw accuracy](https://developers.google.com/ar/develop/c/geospatial/obtain-device-pose)
- ČÚZK: [Přesnost určení pozemku (KK3 = 0,14 m)](https://cuzk.gov.cz/getattachment/7de610c0-8550-47ad-b340-0c18cdf41599/Presnost-geometrickeho-a-polohoveho-urceni-pozemku.aspx), [TZ Ortofoto ČR](https://geoportal.cuzk.gov.cz/Dokumenty/TZ_Ortofoto_CR.pdf), [Šíma – přesnost ortofota](https://lfgm.fsv.cvut.cz/projekty/telc2020/texty/Jiri-Sima.pdf), [ZABAGED přesnost 2019](https://geoportal.cuzk.gov.cz/Dokumenty/Technicka_zprava_Zhodnoceni_polohove_presnosti_ZABAGED_2019.pdf), [Transformace ETRS89 ↔ S-JTSK](https://cuzk.gov.cz/Zememerictvi/Geodeticke-zaklady-na-uzemi-CR/GNSS/Programy-pouzitelne-pro-data-ziskana-pomoci-GN-(2).aspx), [Geodetické základy / Bodová pole](https://www.cuzk.gov.cz/Zememerictvi/Geodeticke-zaklady-na-uzemi-CR/Informace-o-geodetickych-zakladech,/Informace-o-geodetickych-zakladech.aspx)
- IPR Praha: [Model budov a mostů](https://geoportalpraha.cz/en/data-and-services/articles-and-projects/3d-model/3d-model-budovy-mosty), [Open data](https://www.geoportalpraha.cz/en/data-and-services/open-data), [GIS Ostrava 2025 – metodika modelů budov](https://gisak.vsb.cz/GIS_Ostrava/GIS_Ova_2025/sbornik/papers/gis202567a391e90dd8e.pdf)
- PROJ: [mailing list – cz_cuzk grid](https://lists.osgeo.org/pipermail/proj/2025-October/011921.html)
- Výzkum AR registrace: [UCL outdoor AR tracking](https://discovery.ucl.ac.uk/id/eprint/10169593/1/DC_Outdoor_AR_Tracking_Ziwen.pdf), [BADW manuální registrace](https://publikationen.badw.de/de/048987277/048987277.pdf), [BIMxAR](https://arxiv.org/pdf/2204.03207), [UCF ARTrust](https://sreal.ucf.edu/wp-content/uploads/2024/08/C_G____ARTrust____Accuracy___Precision.pdf), [iPad LiDAR přesnost – ISPRS 2022](https://isprs-archives.copernicus.org/articles/XLIII-B4-2022/303/2022/isprs-archives-XLIII-B4-2022-303-2022.pdf)

*Neověřeno / k doplnění testem:* přesnost úhlu normály ARKit roviny v terénu, skutečný VIO drift iPadu na 50 m, dostupnost Google VPS a Apple GeoTracking na konkrétní lokalitě (runtime check), kódy kvality KN bodů v okolí konkrétní plochy.
