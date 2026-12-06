<a id="apple-platform-technical-facts-for-outdoor-geolocated-ar-ipad-pro-cellular-swift--arkit--realitykit--core-location"></a>
# Technická fakta o venkovním geolokovaném AR na platformách Apple

Kontext: georeferencovaný překryv 100 × 100 m v měřítku 1:1, bez RTK, cílová přesnost ≤ 0,5 m po kalibraci dvěma body, termín přibližně jeden den. Zařízení: iPad Pro Cellular, Swift, ARKit, RealityKit a Core Location. Rešerše z 4. 12. 2026, přibližně 22 volání nástrojů. Některé otázky jsou zodpovězené jen částečně; viz Mezery.

<a id="1-argeotrackingconfiguration--argeoanchor-regions-prague-runtime-check-accuracy-device-requirements"></a>
## 1. ARGeoTrackingConfiguration / ARGeoAnchor: pokrytí, Praha, běhová kontrola, přesnost a požadavky

<a id="takeaway"></a>
### Shrnutí

Apple už nezveřejňuje seznam měst. Dokumentace uvádí lokalizační snímky ve „specifických oblastech ve více než 20 zemích“, včetně mnoha velkých měst v Evropě. Dostupnost se ověřuje za běhu přes `checkAvailability`. Apple Look Around je v Česku od roku 2023, takže geotracking může fungovat v pražských ulicích přístupných autům. Místo průzkumu je nejspíš pole, tedy nejhorší případ: snímky pocházejí jen z veřejných ulic a tras dostupných autem; Apple uvádí, že na otevřených polích a parkovištích lokalizace funguje hůře. ARGeoTracking proto berme jako volitelný bonus, ne jako základ.

<a id="cited-findings"></a>
### Doložené skutečnosti

- `isSupported` platí pro zařízení s iOS 14 a iPadOS 14, čipem A12 nebo novějším a mobilním připojením (GPS). **iPad Pro Cellular tedy vyhovuje, model pouze s Wi‑Fi ne.** [Apple: ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration.md)
- „Lokalizační snímky jsou dostupné ve specifických oblastech ve více než 20 zemích, včetně mnoha metropolitních oblastí v Austrálii, Evropě, Japonsku a Severní Americe.“ Pro konkrétní místo se má použít `checkAvailability(completionHandler:)`; seznam měst už Apple nezveřejňuje. [Apple: ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration.md)
- Metoda `ARGeoTrackingConfiguration.checkAvailability(completionHandler:)` ověřuje aktuální polohu; `checkAvailability(at: CLLocationCoordinate2D, completionHandler:)` ověří libovolné souřadnice. Místo průzkumu lze tedy otestovat odkudkoli. [Apple: ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration.md)
- Funkce vyžaduje venkovní prostředí, internet a oprávnění k poloze. [Apple: ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration.md); [WWDC20 10611](https://developer.apple.com/videos/play/wwdc2020/10611/)
- „Lokalizační snímky zachycují pohledy z veřejných ulic a tras přístupných autem, nezahrnují však uzavřené ani pouze pěší zóny.“; [Apple: ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration.md)
- WWDC20 uvádí, že geotracking stáhne data Apple Maps a lokalizuje zařízení obrazem přímo v zařízení, „bez zpracování v cloudu“. Zařízení má mířit na budovy a další nepohyblivé stavby viditelné z ulice. Parkoviště, otevřená pole a měnící se prostředí mají menší šanci na lokalizaci. Obsah se nemá umísťovat před stavem `.localized`, jinak může „skočit“. Stav se může vrátit do `localizing` nebo `initializing`. `ARGeoTrackingStatus.accuracy` existuje, ale Apple neuvádí číselnou přesnost, pouze že je lepší než GPS. Při zadání jen zeměpisné šířky a délky se nadmořská výška doplní z terénních dat Maps. Použít se má nejméně 6 desetinných míst. [WWDC20 10611 „Explore ARKit 4“](https://developer.apple.com/videos/play/wwdc2020/10611/)
- Historie pokrytí: při spuštění v roce 2020 šlo o 5 amerických metropolitních oblastí; na WWDC21 bylo uvedeno přes 25 měst v USA a Londýn. Tyto seznamy nahradilo současné obecné tvrzení o více než 20 zemích. [Apple Forums 654417](https://developer.apple.com/forums/thread/654417); [WWDC21 10073](https://developer.apple.com/videos/play/wwdc2021/10073/)
- Apple Maps Look Around je v Česku od dubna 2023. Vozidla Apple začala pořizovat snímky v červnu 2021. [Apple Newsroom CZ 2023-04](https://www.apple.com/cz/newsroom/2023/04/apple-brings-new-map-to-austria-croatia-czechia-hungary-poland-and-slovenia/); [MacRumors 2021](https://www.macrumors.com/2021/06/04/apple-maps-vehicles-czech-republic/)
- Vývojář uvedl, že zarovnání směru v ARGeoTrackingConfiguration se po několika otočeních „dramaticky rozjelo“; pomohl jen reset nebo nová lokalizace. Vlákno nemá odpověď. [Apple Forums 739065](https://developer.apple.com/forums/thread/739065)

<a id="inferences"></a>
### Odvození

- Pokrytí Look Around v Praze naznačuje, ale nedokazuje, že lokalizační snímky existují pro pražské ulice. Rozhodne `checkAvailability(at:)` se souřadnicemi místa průzkumu. Otestovat ještě dnes.
- Místo průzkumu mapy záření v měřítku 1:1 je pravděpodobně otevřené pole či louka bez fasád viditelných z auta, takže geotracking nejspíš zůstane ve stavu `.localizing`. Základ proto tvořme světovým sledováním a ruční kalibrací dvěma body.
- Protože Apple nezveřejňuje číselnou přesnost, nelze pomocí ARGeoTracking slibovat ≤ 0,5 m.

<a id="gaps"></a>
### Mezery

- Oficiální seznam zemí či měst pro roky 2025–2026 neexistuje. Nepodařilo se potvrdit, zda je Česko mezi „více než 20 zeměmi“.
- Oficiální číselná přesnost ARGeoAnchor není uvedena. Komunitní zprávy často uvádějí asi 1–3 m v dobrých oblastech, ale spolehlivý zdroj se nenašel.

<a id="2-arworldtrackingconfiguration-gravityandheading-vs-gravity-plus-manual-heading"></a>
## 2. ARWorldTrackingConfiguration: `.gravityAndHeading` versus `.gravity` a ruční směr

<a id="takeaway-1"></a>
### Shrnutí

`.gravityAndHeading` při spuštění relace jednou nastaví −Z k zeměpisnému severu podle kompasu. Přesnost omezuje magnetometr (obvykle několik až přes 10 stupňů; u kovu, aut a elektroniky může být horší). Chyba směru 1° znamená boční posun asi 1,75 m na 100 m, takže samotný kompas nemůže dosáhnout ≤ 0,5 m. Použijme `.gravity` (případně `.gravityAndHeading` jen pro hrubý začátek) a natočení yaw i posun dopočítejme ze **dvou známých bodů zaměřených v AR**. Chyba směru pak přibližně odpovídá chybě bodu dělené základnou: chyba 0,3 m na 50 m dává asi 0,35°.

<a id="cited-findings-1"></a>
### Doložené skutečnosti

- Při `.gravityAndHeading` je osa y rovnoběžná s gravitací, vektor (0,0,-1) míří k zeměpisnému severu, (-1,0,0) na západ; tedy +x je východ, +y nahoru a +z jih. Počátek je poloha zařízení při prvním spuštění relace. Vyžaduje oprávnění `NSLocationWhenInUseUsageDescription`. [Apple: WorldAlignment.gravityAndHeading](https://developer.apple.com/documentation/arkit/arconfiguration/worldalignment-swift.enum/gravityandheading.md)
- Ve fóru vývojář popsal spuštění relace až při `headingAccuracy <= 20°` a nejistotu ohledně orientace. Přijatá odpověď inženýra Apple upozorňuje, že matice jsou po sloupcích; použít lze `frame.camera.eulerAngles` (`y == 0` při pohledu na sever, π/2 na východ). Jde o častou chybu os a znamének, ne o důkaz chyby kompasu. [Apple Forums 789410](https://developer.apple.com/forums/thread/789410)
- Moderátor fóra Apple říká, že `trueHeading` „nelze považovat za dokonale přesný“. `headingAccuracy` udává maximální odchylku od skutečného geomagnetického směru; kvalita závisí na přesnosti GPS a pohybu zařízení. [Apple Forums 113165](https://developer.apple.com/forums/thread/113165); [Apple: CLHeading.headingAccuracy](https://developer.apple.com/documentation/corelocation/clheading/headingaccuracy.md); [Apple Forums 756943](https://developer.apple.com/forums/thread/756943)
- Spuštění `.gravityAndHeading` může skončit chybou „Required sensor failed“ (102). Doporučeným náhradním řešením je `.gravity`. [Apple Forums 94273](https://developer.apple.com/forums/thread/94273); [Apple Forums 796277](https://developer.apple.com/forums/thread/796277)

<a id="inferences-1"></a>
### Odvození

- Doporučené nastavení: `ARWorldTrackingConfiguration` s `worldAlignment = .gravity`. Rotaci yaw a posun ze světa AR do ENU vypočítat ze dvou známých bodů. Jako počáteční odhad lze použít `CLLocationManager` `trueHeading` (vyžaduje polohu kvůli výpočtu skutečného severu; `magneticHeading` se liší místní deklinací, v Česku asi +5° východně v roce 2026, neověřeno), pokud je `headingAccuracy` menší než přibližně 15°. Při hodnotě `headingAccuracy` < 0 nebo vysoké hodnotě lze zobrazit pokyn „pohybujte zařízením do osmičky“ (`headingFilter` a `locationManagerShouldDisplayHeadingCalibration`).
- ARKit v `.gravityAndHeading` směr průběžně nepřizpůsobuje. Yaw pak driftuje s VIO, proto během chůze umožnit novou kalibraci (znovu zaměřit referenční bod).
- 1° odpovídá přibližně 1,75 cm na metr; ve vzdálenosti 70 m (úhlopříčka čtverce 100 × 100 m od středu) jde asi o 1,2 m na jeden stupeň. Jde o čistou geometrii.

<a id="gaps-1"></a>
### Mezery

- Apple neuvádí přesnost magnetometru iPadu; srovnání kvality kompasu iPadu a iPhonu se nenašlo.

<a id="3-core-location-on-ipad-pro-cellular"></a>
## 3. Core Location na iPadu Pro Cellular

<a id="takeaway-2"></a>
### Shrnutí

GNSS mají jen modely iPad Pro Wi‑Fi + Cellular. Apple u žádného iPadu neuvádí dvoufrekvenční GPS (L1/L5). Na otevřeném nebi očekávejme `horizontalAccuracy` asi 2–5 m. To stačí pro hrubé první umístění, nikoli pro ≤ 0,5 m. Přesné umístění musí vycházet z kalibrace podle známých bodů, ne z GPS.

<a id="cited-findings-2"></a>
### Doložené skutečnosti

- Specifikace iPadu Pro (M5) uvádí GPS/GNSS a polohové funkce Cellular jen u modelů Wi‑Fi + Cellular. Digitální kompas mají všechny modely. L5 ani dvoufrekvenční GPS uvedeny nejsou. [Apple iPad Pro specs](https://apple.com/ipad-pro/specs)
- Odpověď v Apple Community (neoficiální): specifikace iPadu neuvádějí dvoufrekvenční GPS; ta je jen u některých modelů iPhonu a Apple Watch. [Apple Community thread 255805914](https://origin-discussions2-us-dr-prz.apple.com/thread/255805914)
- Terénní studie uvádějí chybu smartphonového GNSS na otevřeném prostranství asi 1–4 m (USDA) a průměrnou chybu 1,9–2,4 m na otevřené louce. Ve fóru byly hlášeny hodnoty iOS ±5 m vodorovně a 9,5 m svisle. [USDA Tested Horizontal Accuracies](https://www.fs.usda.gov/database/gps/mtdcrept/accuracy/documents/Tested%20Horizontal%20Accuracies.pdf); [PMC6638960 urban smartphone study](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6638960/); [Apple Forums 768043](https://developer.apple.com/forums/thread/768043)
- Od iOS 14 může být `CLLocationManager.accuracyAuthorization` `.fullAccuracy` nebo `.reducedAccuracy`. Při omezené přesnosti přicházejí běžné CLLocations s velkým `horizontalAccuracy` (řádově kilometry). `requestTemporaryFullAccuracyAuthorization(withPurposeKey:)` používá klíč z `NSLocationTemporaryUsageDescriptionDictionary` v Info.plist. [WWDC20 10660 „What's new in location“](https://developer.apple.com/videos/play/wwdc2020/10660/); [Apple: CLAccuracyAuthorization](https://developer.apple.com/documentation/corelocation/claccuracyauthorization.md); [mackuba notes](https://mackuba.eu/notes/wwdc20/whats-new-in-location)
- U `ellipsoidalAltitude` (iOS 15+) se ve fóru hlásí, že někdy vrací stále 0,0. `altitude` je výška nad střední hladinou moře (geoidem). [Apple Forums 764123](https://developer.apple.com/forums/thread/764123); [Apple Forums 125281](https://developer.apple.com/forums/thread/125281)

<a id="inferences-2"></a>
### Odvození

- Nastavit `desiredAccuracy = kCLLocationAccuracyBestForNavigation` (nebo `kCLLocationAccuracyBest`), `distanceFilter = kCLDistanceFilterNone` a `activityType = .otherNavigation`. Ověřit `accuracyAuthorization == .fullAccuracy` a při nesplnění požádat dočasně o plnou přesnost. Při stání průměrovat asi 10–30 s měření a vyřadit ta s `horizontalAccuracy` > 10 m. Jde o běžnou praxi, kterou citované zdroje netestovaly.
- GPS výšku pro překryv ignorovat. Překryv položit na zem přes LiDAR/rovinný raycast nebo výšku podlahy ARKitu pod uživatelem.
- Chvění GPS v metrech je mnohem větší než lokální přesnost ARKitu v centimetrech. Kotvy neposouvat při každé aktualizaci GPS: GPS použít jen k počátečnímu přiblížení a pak polohu zmrazit.

<a id="gaps-2"></a>
### Mezery

- Neznáme oficiální model čipu GNSS ani pásma iPadu Pro M4/M5. Nenašly se spolehlivé publikované statistiky `horizontalAccuracy` konkrétně pro iPad.

<a id="4-arkit-drift-outdoors-tracking-loss-relocalization-lidar"></a>
## 4. Drift ARKitu venku, ztráta sledování, relokalizace a LiDAR

<a id="takeaway-3"></a>
### Shrnutí

Apple neuvádí drift VIO při chůzi 100 m. Praktický odhad je od decimetrů přibližně po 1 % uražené vzdálenosti; jde o neověřené pravidlo z komunity. Koncem roku 2026 je zásadní **potvrzená regrese driftu na zařízeních s LiDARem v iOS 26.4–26.6, údajně opravená v 26.6.1**. Před ukázkou aktualizovat iPad na nejnovější iPadOS. Dosah LiDARu je asi 5 m, takže síť pomůže poblíž uživatele (raycast země, okluze), nikoli na celé ploše 100 m.

<a id="cited-findings-3"></a>
### Doložené skutečnosti

- Apple uvádí zhoršení sledování, když kamera nevidí detaily (prázdné plochy, tma) nebo při nadměrném pohybu (příliš daleko, rychle či roztřeseně). Pro zpětnou vazbu uživateli použít důvody `ARCamera.trackingState`. Odhady rovin se časem mění. [Apple: Understanding World Tracking](https://developer.apple.com/documentation/arkit/understanding-world-tracking.md)
- **Regrese od iOS 26.4:** statický obsah při chůzi viditelně driftoval na iPhonech s LiDARem (14 Pro, 16 Pro) a údajně i na iPadu Pro s LiDARem. iPhony bez LiDARu zasaženy nebyly. Změna `worldAlignment`, `sceneReconstruction` ani `planeDetection` nepomohla. Inženýr Apple potvrdil známou chybu bez náhradního řešení. Odpověď na hlášení FB23200349 uvádí opravu v **iOS 26.6.1**. Pozdější uživatelský test hlásí, že soustavný drift ustal, ale nesrovnalosti přetrvávají. [Apple Forums 827240](https://developer.apple.com/forums/thread/827240)
- Další hlášení driftu: [Apple Forums 788370 „Transform Drift“](https://developer.apple.com/forums/thread/788370); [Apple Forums 739577 „entire scene drifting“](https://developer.apple.com/forums/thread/739577); [Apple Forums 711728 „better positioning on long distance“](https://developer.apple.com/forums/thread/711728)
- Zpráva o Vision Pro/RealityKit popisuje reset polohy po vzdálení asi 80–100 m od počátku. Jde o visionOS, nikoli iPad, a o neformální hlášení. [Apple Forums 773033](https://developer.apple.com/forums/thread/773033)
- LiDAR „měří vzdálenost k okolním objektům až do 5 metrů a funguje uvnitř i venku“ (při uvedení iPadu Pro v roce 2020). [Apple Newsroom 2020-03](https://www.apple.com/newsroom/2020/03/apple-unveils-new-ipad-pro-with-lidar-scanner-and-trackpad-support-in-ipados)
- Geometrie scény (`sceneReconstruction = .mesh`) poskytuje síť pro okluzi a osvětlení. `frameSemantics = .sceneDepth` poskytuje hloubkovou mapu 60 Hz s nízkou, střední nebo vysokou úrovní jistoty. [WWDC20 10611](https://developer.apple.com/videos/play/wwdc2020/10611/)

<a id="inferences-3"></a>
### Odvození

- Tráva a louky mají málo výrazných detailů a opakující se texturu; ostré slunce s odlesky omezuje rozpoznatelné prvky. V záběru udržovat strukturované body (stromy, sloupy, budovy, geodetické kolíky) a chodit pomalu.
- Pro omezení driftu na ≤ 0,5 m umístit 2–4 fyzické značky se zaměřenými souřadnicemi a umožnit novou kalibraci u každé (znovu zaměřit a přepočítat transformaci). Volitelně použít `ARImageAnchor` na tištěných značkách se známými souřadnicemi pro automatické nové ukotvení. Uložení/obnovení ARWorldMap může pomoci po přerušení, ale venku na velkých plochách s málo detaily je nespolehlivé. Jde o odvození, nikoli o závěr konkrétní venkovní studie.
- Výšku překryvu u uživatele přichytit pomocí `raycast(from:allowing:.estimatedPlane, alignment:.horizontal)` nebo raycastu sítě. Za 5 m předpokládat rovný terén ve výšce podlahy určené ARKitem.

<a id="gaps-3"></a>
### Mezery

- Nenašla se kvantitativní, zdrojem doložená hodnota driftu iPadu Pro venku (cm na 100 m).
- Není ověřeno, zda se oprava z iOS 26.6.1 týká i iPadOS.

<a id="5-latlon--epsg3045--local-enu-meters-in-swift-float-precision"></a>
## 5. Převod lat/lon / EPSG:3045 na lokální metry ENU ve Swiftu; přesnost Float

<a id="takeaway-4"></a>
### Shrnutí

Veškerou geodézii počítat v `Double`. Zvolit místní počátek (střed lokality nebo první kalibrační bod) a převést souřadnice na relativní metry východ/sever. RealityKitu předávat jen malé offsety `Float` (≤ 100 m). Na lokalitě 100 m je rovina lokální tečny přesná na milimetry. EPSG:3045 (ETRS89 / UTM 33N, pořadí os northing-easting) je metrický systém: rozdíly E/N odpovídají místním metrům s výjimkou měřítkového faktoru UTM (asi 0,9996–1,0004, tedy nejvýše 4 cm na 100 m) a konvergence mřížky (úhel mezi severem mřížky a skutečným severem; v Praze u 14,4° v. d. asi −0,4° vůči střednímu poledníku 15° v. d.).

<a id="cited-findings-4"></a>
### Doložené skutečnosti

- Fórum Apple potvrzuje pokles přesnosti s velikostí hodnoty ve floating-pointu, ale neuvádí hranici. [Apple Forums 775651](https://developer.apple.com/forums/thread/775651)
- Herní enginy obecně doporučují posouvat počátek („floating origin“), aby se omezilo chvění daleko od něj. [Godot docs: Large world coordinates](https://docs.godotengine.org/en/4.6/tutorials/physics/large_world_coordinates.html); [Wikipedia: Floating origin](https://en.wikipedia.org/wiki/Floating_origin)

<a id="inferences-standard-geodesy-not-sourced-in-this-session"></a>
### Odvození (běžná geodézie, v této rešerši bez zdroje)

- Pro plochu 100 m stačí jednoduchá equirektangulární ENU: `dE = (lon − lon0)·cos(lat0)·R·π/180`, `dN = (lat − lat0)·R·π/180`, kde R ≈ 6 378 137 m. Pro přesnost lepší než 1 cm použít poloměry křivosti poledníku a prvního vertikálu WGS84. V ARKit s `.gravityAndHeading` se použije x = dE, y = up, z = −dN. S `.gravity` a kalibrací se aplikuje vypočtená rotace yaw a posun.
- Nejjednodušší datová cesta: tým exportuje hotspoty a izolinie v EPSG:3045 (nebo 32633). Aplikace odečte počátek E0/N0 v `Double` a teprve pak převede na `Float`. Kalibrace dvěma body automaticky pohltí konvergenci mřížky a měřítko, protože yaw se počítá přímo proti mřížce. Na iOS není potřeba PROJ (buildy PROJ existují přes CocoaPods/SPM, ale pro hackathon by byly nadbytečné).
- Float32 má 24bitovou mantisu: absolutní UTM souřadnice (asi 5,5 × 10⁶ m) by měly krok přibližně 0,5 m, což je nepoužitelné. Offsety ≤ 100 m mají krok asi 8 µm, což stačí. **Nikdy nevkládat surové UTM souřadnice do `SIMD3<Float>`.**

<a id="gaps-4"></a>
### Mezery

- Přesné hodnoty konvergence mřížky a deklinace pro lokalitu nebyly vyhledány. Je nutné je vypočítat ze souřadnic místa.

<a id="6-third-party-alternatives-arcore-geospatial-ios-niantic-lightshipnsdk-vps-immersal"></a>
## 6. Alternativy třetích stran: ARCore Geospatial (iOS), Niantic Lightship/NSDK VPS, Immersal

<a id="takeaway-5"></a>
### Shrnutí

ARCore Geospatial funguje v iOS (nad ARKit) a využívá VPS ze snímků Street View s pokrytím „téměř všech zemí“. Česko má rozsáhlé Street View, takže pražské ulice jsou pravděpodobně pokryté. Stejně jako u Applu potřebuje stavby viditelné z ulice a přesnost yaw se mění podle místa. Vyžaduje projekt Google Cloud s API klíčem nebo ověřování bez klíče. Niantic VPS 2.0 vyžaduje vlastní skeny místa pořízené přes Scaniverse. Pro jednodenní integraci a ověření na otevřeném poli není realistická žádná z těchto možností. Záložní volbou je ruční kalibrace dvěma body.

<a id="cited-findings-5"></a>
### Doložené skutečnosti

- Google Geospatial: VPS využívá snímky Street View pořizované déle než 15 let; lokalizační model pokrývá „téměř všechny země“. Je „mnohem přesnější než samotná GPS“. Přehledová stránka neuvádí číselné hodnoty. [Google ARCore Geospatial overview](https://developers.google.com/ar/develop/geospatial)
- Kontrola pokrytí za běhu: `checkVpsAvailability` vrací dostupnost, nedostupnost nebo chybu. Mimo VPS může systém přejít pouze na GPS. [Google: Check VPS availability (iOS)](https://developers.google.com/ar/develop/ios/geospatial/check-vps-availability)
- Orientace v iOS: `GARGeospatialTransform.orientationYawAccuracy` je směrodatná nejistota yaw na úrovni 1σ ve stupních. Google uvádí, že yaw se mění podle dostupnosti VPS a časových podmínek. [Google: Obtain device pose (iOS)](https://developers.google.com/ar/develop/ios/geospatial/obtain-device-pose)
- Kvóta: 1 000 relací za minutu nebo 100 000 požadavků za minutu na projekt (stránka aktualizována 2025-11). Překročení vrátí `GAREarthStateErrorResourceExhausted`. Cena uvedena není. [Google: Geospatial API usage quota (iOS)](https://developers.google.com/ar/develop/ios/geospatial/api-usage-quota)
- Lightship byl přejmenován na Niantic Spatial NSDK. NSDK 4.0 (obecná dostupnost od dubna 2026) podporuje Swift, Unity a Android. VPS 2.0 uvádí globální rozsah, ale „pro nové zážitky musíte vlastní lokality naskenovat pomocí Scaniverse“. Geospatial Browser byl ukončen. [Niantic Spatial docs (Swift)](https://nianticspatial.com/docs/api/swift/NSDK/); [vr.org 2026-04](https://vr.org/articles/niantic-spatial-3d-mapping-platform-vps); [Niantic news](https://nianticlabs.com/news/nianticspatial)

<a id="inferences-4"></a>
### Odvození

- V našem případě (pole, jednodenní ukázka) narážejí všechny VPS možnosti na stejný limit: otevřená plocha nemá obrazové podklady k porovnání. Vlastní sken přes Scaniverse/Immersal by mohl fungovat, ale jeho příprava včetně účtů zabere hodiny.
- Pokud průzkumná plocha sousedí s ulicí či budovami, stojí za desetiminutový test `ARGeoTrackingConfiguration.checkAvailability(at:)` (bez dalších závislostí), nikoli za integraci ARCore.

<a id="gaps-5"></a>
### Mezery

- Konkrétní pokrytí Google VPS v Praze ani na místě průzkumu není potvrzené. Aktuální cenu Geospatial API se nepodařilo zjistit.
- Stav Immersal (Hexagon) v letech 2025–2026 nebyl prozkoumán; hledání nic nenašlo.

<a id="7-wwdc-sessions--forum-threads-recommended-practice-summary"></a>
## 7. Doporučení z WWDC a fór

<a id="takeaway-6"></a>
### Shrnutí

Doporučení Applu: kontrolovat `isSupported` a `checkAvailability`, před umístěním geolokačního obsahu počkat na `.localized`, uživatele vést pomocí `ARCamera.trackingState` a `geoTrackingStatus.stateReason` a zaměřit zařízení na budovy. Pro světové sledování zajistit dobré světlo a texturované prostředí a pohybovat se pomalu. Známou chybou roku 2026 je drift zařízení s LiDARem v iOS 26.4–26.6.

<a id="cited-findings-6"></a>
### Doložené zdroje

- [WWDC20 10611 Explore ARKit 4](https://developer.apple.com/videos/play/wwdc2020/10611/): lokační kotvy, hloubkové API a geometrie scény.
- [WWDC21 10073 Explore ARKit 5](https://developer.apple.com/videos/play/wwdc2021/10073/): rozšíření měst s geotrackingem, záznam a přehrávání pro testování mimo pokrytí.
- [WWDC20 10660 What's new in location](https://developer.apple.com/videos/play/wwdc2020/10660/): přesná versus přibližná poloha.
- [Apple: Recording and replaying AR session data](https://developer.apple.com/documentation/arkit/recording-and-replaying-ar-session-data): jednou zaznamenat lokalitu v Reality Composer a přehrávat ji v Xcode, aby se iterovalo bez opakovaných cest ven. Tip je zmíněn v dokumentaci ARGeoTrackingConfiguration.
- Fóra: [827240 regrese driftu LiDARu](https://developer.apple.com/forums/thread/827240), [789410 osy gravityAndHeading](https://developer.apple.com/forums/thread/789410), [739065 drift geosměru](https://developer.apple.com/forums/thread/739065), [775651 přesnost Float](https://developer.apple.com/forums/thread/775651).

<a id="inferences-5"></a>
### Odvození

Záznam relace ARKit na místě a přehrávání v Xcode je užitečný hackathonový postup: jedna cesta do terénu, potom neomezené ladění u stolu.

<a id="gaps-6"></a>
### Mezery

Nenašla se konkrétní přednáška WWDC z let 2024–2025 o přesnosti venkovního rozsáhlého AR na iPadu.
