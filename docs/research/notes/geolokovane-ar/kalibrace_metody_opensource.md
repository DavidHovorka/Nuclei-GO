<a id="aligning-a-geolocated-ar-overlay-outdoors-calibration-methods-and-open-source-projects-focus-heading-error"></a>
# Kalibrace venkovního geolokovaného AR: metody a open-source projekty se zaměřením na chybu směru

Kontext: Swift, ARKit, RealityKit, iPad Pro Cellular (GNSS + LiDAR), bez RTK; překryv 100 × 100 m v měřítku 1:1; cíl po kalibraci ≤ 0,5 m / ≤ 1°; přibližně jeden den na vývoj. Tým může rozmístit kolíky či značky a data lze posunout a otočit jako celek.

<a id="1-two-point--multi-point-calibration-ground-control-points-kabschumeyama"></a>
## 1. Kalibrace dvěma či více body (pozemní kontrolní body, Kabsch/Umeyama)

<a id="takeaway"></a>
### Shrnutí

Jedinou rychlou metodou, která může věrohodně dosáhnout ≤ 1° / ≤ 0,5 m, je zaměřit v AR alespoň dva fyzické kolíky (LiDAR raycast) a vypočítat 2D rigidní transformaci Kabschovým/Umeyamovým algoritmem. Souřadnice kolíků v datovém rámci ale musí pocházet z **měření pásmem nebo vytyčené geometrie, nikoli z GPS iPadu**. Chyba GPS telefonu (~5–13 m) na lokalitě dlouhé 100 m způsobí chybu směru několik stupňů i více.

<a id="cited-findings"></a>
### Doložená zjištění

- Kabschův–Umeyamův algoritmus hledá rotaci minimalizující RMSD mezi dvěma odpovídajícími sadami bodů. Využívá SVD křížové kovarianční matice centrovaných množin. Rigidní pohyb φ(q)=Uq+t má det(U)=+1, takže nepřipouští zrcadlení. [Wikipedia: Kabsch algorithm](https://Www.wikipedia.org/wiki/Kabsch_algorithm); [Lawrence, Bernal, Witzgall (NIST) 2019, arXiv 1902.03138](https://arxiv.org/abs/1902.03138v4)
- Článek NIST podává čistě algebraické zdůvodnění a ukazuje, že úloha rigidního pohybu se redukuje na omezený ortogonální Prokrustův problém. [NIST J. Res. 124.028](https://nvlpubs.nist.gov/nistpubs/jres/124/jres.124.028.pdf)
- Přesnost GPS smartphonů: statická městská studie iPhonu 6 zjistila vodorovnou chybu v průměru 7–13 m. Jiná studie iPhonu 4 měla přibližně 59 % bodů do 5 m a 98 % do 10 m. U telefonů s vysokou citlivostí byla mediánová venkovní statická chyba 5,0–8,5 m. [Merry & Bettinger 2019, PLOS ONE (PMC6638960)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6638960/)
- Aktualizace CoreLocation přicházejí „každou 1–15 s“ s přesností od přibližně 150 m do 4 m. ARKit-CoreLocation uchovává nejlepší poslední opravu a posouvá ji podle pohybu sledovaného AR; dosahuje „asi 4 m“. [ARKit-CoreLocation README](https://github.com/AndrewHartAR/ARKit-CoreLocation)
- U dvou iPhonů na stejném místě byly hlášeny hodnoty přesnosti přibližně 30 m a 5 m. přes [kontext hledání PMC6638960 / Apple forum 671278](https://developer.apple.com/forums/thread/671278)
- Průměrování během měření v městské studii iPhonu téměř nesnížilo střední chybu, protože převládá bias, například multipath. [Merry & Bettinger 2019](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6638960/)

<a id="inferences-geometry-my-own-calculation"></a>
### Odvození (geometrie, vlastní výpočet)

- Chyba směru dvou bodů s chybou polohy e a základnou L: θ ≈ atan(e/L). Pokud mají oba konce nezávislou chybu σ, směrodatná chyba úhlu je přibližně √2·σ/L.
  - Chyba 1 m na základně 30 m dává ≈ 1,9°; 0,5 m na 30 m ≈ 0,95°; 0,25 m na 30 m ≈ 0,5°.
  - Vzdálený roh překryvu 100 m se při chybě směru 1° posune přibližně o 1,75 m (100 m · tan 1°), při 50 m od středu otáčení asi o 0,87 m. **Pro chybu ≤ 0,5 m ve vzdálenosti 100 m je tedy potřeba přibližně 0,3° nebo méně.** To vyžaduje kolíky zaměřené s přesností cm až dm a přesně označené v AR.
  - U kontrolních bodů z GPS (σ≈3–5 m, s biasem) by základna pro 1° musela mít stovky metrů, což se do 100 m nevejde. Průměrování GPS omezuje náhodný šum, ne bias multipath.
- **Doporučený postup:** Protože lze data rigidně přemístit, definovat souřadnicový rámec lokality samotnými kolíky.
  1. Umístit kolík A do počátku dat a B ve vzdálenosti 30–80 m podél osy x dat; vzdálenost změřit pásmem nebo laserem. Volitelně umístit C mimo osu jako kontrolu či pro fit nejmenších čtverců ze tří bodů.
  2. V ARKit použít zarovnání světa `.gravity`, nikoli `.gravityAndHeading`, aby kompas neměl vliv.
  3. Zaměřit každý kolík raycastem. Použít hloubku LiDARu nebo vodorovnou rovinu a pro přesnost křížek uprostřed obrazovky místo ťuknutí prstem.
  4. Vyřešit 2D Kabschův fit (yaw a posun v rovině x–z). Souřadnici y převzít z roviny země.
  5. Ukotvit kořen obsahu pomocí `ARAnchor`/`AnchorEntity` u kolíku A.
  6. Zobrazit reziduum u třetího kolíku jako ukazatel kvality.
  - GPS pak slouží jen k výběru místa, případně vůbec.
- Zaměřit co nejvzdálenější viditelný kolík. Když k němu uživatel dojde, šikmý úhel pohledu se zmenší a chyba raycastu klesne.
- Tři a více bodů dávají reziduum (RMS), které lze ukázat jako „kvalitu kalibrace“. Fit dvou bodů je přesný, a proto chybu neodhalí.

<a id="gaps"></a>
### Mezery

- Nepodařilo se najít publikovanou studii, která měří přesnost zaměření kolíku raycastem iPadu s LiDARem venku. Očekává se cm až dm, je však třeba to změřit na místě.
- Nenašel se zdroj, který určuje optimální počet bodů pro registraci AR GCP.

<a id="2-heading-from-magnetometer-vs-gnss-track-vs-sensor-fusion-avoiding-jumping-content"></a>
## 2. Směr z magnetometru, trasy GNSS a fúze senzorů; jak zabránit poskakování obsahu

<a id="takeaway-1"></a>
### Shrnutí

Magnetometr v reálném prostředí chybuje asi o 10–20°; autoři ARKit-CoreLocation uvádějí pro iPhone „v nejlepším případě chybu 15°“. Směr z trasy GNSS (posun VIO vůči posunu GNSS) je lepší, ale vyžaduje desítky metrů chůze a stále přebírá několikametrovou chybu GPS. Ani jedna cesta nedosáhne za den 1°. Aby obsah zůstal stabilní, transformaci po kalibraci **zmrazit** místo průběžné fúze GPS.

<a id="cited-findings-1"></a>
### Doložená zjištění

- **Magnetometr:**
  - ARKit-CoreLocation: kalibrace iPhonu na skutečný sever má „v nejlepším případě chybu 15°“. Knihovna nabízí ruční korekci (`moveSceneHeadingClockwise/AntiClockwise`, `useTrueNorth=false`) a doporučuje zarovnání podle orientačního bodu na severu. [ARKit-CoreLocation README](https://github.com/AndrewHartAR/ARKit-CoreLocation)
  - Inženýrský tým Snapu u Spectacles uvádí, že šum surového magnetometru působí „asi 10–20 stupňů chyby směru“. [Snap Eng: World-scale Outdoor AR Tracking with GNSS](https://eng.snap.com/specs_gnss)
  - Blum et al. (MobiQuitous 2012) naměřili při běžném použití AR průměrnou chybu kompasu asi 10–30° s velkou směrodatnou odchylkou. [Blum et al. 2012](https://srl.mcgill.ca/publications/2012-MOBIQUITOUS.pdf)
  - Prezentace ESA NavISP uvádí po kalibraci RMSE směru asi 1,2° (iPhone 8 Plus), 2,9° (iPhone SE) a 3,9–9,3° (Android) v testovacích podmínkách. Jedna hodnota v tabulce připadala souhrnu vyhledávání nepravděpodobná; považujme je za laboratorní nejlepší případy. [ESA NavISP](https://navisp.esa.int/uploads/files/documents/5de90e1a2adb3173604445.pdf?v=554051)
  - Jeden vývojář naměřil u kompasu iPhonu 7 Plus chybu 10–25°, nikdy méně než 10°. [Apple forum 113165](https://developer.apple.com/forums/thread/113165)
  - Magnety v obalu iPadu stáčejí směr, protože magnetometr je hlavním zdrojem absolutního směru i ve fúzi CoreMotion. [Apple forum 810730](https://developer.apple.com/forums/thread/810730)
  - Při geologickém terénním průzkumu byly u kompasu smartphonu hlášeny nejhorší chyby azimutu až 90°. [ISPRS Annals V-1-2020-181](https://isprs-annals.copernicus.org/articles/V-1-2020/181/2020/isprs-annals-V-1-2020-181-2020.pdf)
- **Drift ARKit `.gravityAndHeading`:** vývojář ohlásil, že se zarovnání směru po otáčení dokola „dramaticky“ rozcházelo. Pomohl reset relace a nová lokalizace nebo ruční kalibrace podle viditelných bodů zájmu. Vlákno nemá přijatou odpověď. [Apple forum 739065](https://developer.apple.com/forums/thread/739065)
- **Směr pohybu (GNSS + VIO):**
  - Snap v grafovém optimalizátoru slučuje relativní pohyb VIO, polohy GNSS a magnetometr. LLA převádí do lokální tečné roviny. Magnetometr používá jen do chvíle, kdy lze určit směr z pohybu, což vyžaduje „dostatečný posun nebo rychlost“ a „chvíli to trvá, zvlášť při chůzi“. Číselnou přesnost nezveřejňuje, protože nemá referenční měření skutečné polohy (ground truth). [Snap Eng](https://eng.snap.com/specs_gnss)
  - Open-source Instagram-World-Scale-AR (Unity) odvozuje odchylku AR vůči severu z úhlu mezi vektorem posunu AR a vektorem GPS, bez kompasu. „Synchronizační uzel“ přidá jen tehdy, když oba posuny přesáhnou `MinimumDeltaDistance`. `AverageHeadingAlignmentStrategy` počítá klouzavý průměr posledních `MaxSamples` směrů, odmítá odlehlé hodnoty mimo `IgnoreAngleThreshold` a plynule dorovnává kořen světa rychlostí `LerpSpeed`. Autor postup označuje za „tak trochu hack“. Uvádí drift ARKitu „už po několika metrech“, patrný asi po 50 m a v průměru 10 m kumulované chyby při GPS s přesností 5 m. Uživatel má jít při kalibraci rovně. [ufktvfk/Instagram-World-Scale-AR](https://github.com/ufktvfk/Instagram-World-Scale-AR)
  - WalkCompass (UIUC) dosáhl mediánové chyby odhadu směru chůze pod 8° v 15 prostředích, oproti chybě surového kompasu až 26°. [WalkCompass paper](https://sinrgwebpage.web.illinois.edu/papers/walkcompass.pdf)
- **Vyhlazování:**
  - AR.js pro geolokační AR používá exponenciální vyhlazení úhlů zařízení; v jejich testech vyšel nejlépe koeficient `smoothingFactor` k≈0,1. [AR.js location-based docs](https://ar-js-org.github.io/AR.js-Docs/location-based)
  - Unity AR+GPS Location `ARLocationOrientation` nabízí dolní propust pro směr (doporučená hodnota přibližně 100, 0 filtr vypíná), `UseRawUntilFirstAverage`, kompenzaci náklonu pro Android a posun skutečného severu. [ARLocationOrientation.cs](https://github.media.tuwien.ac.at/ywang/StreetForum/src/main/Assets/ARLocation/Scripts/Components/ARLocationOrientation.cs)
- **Akademická fúze:**
  - Článek MDPI Remote Sensing 15(15):3709 (2023) odhaduje skutečný sever pro registraci AR kombinací RTK-GPS a vizuálně-inerciální fúze na levném hardwaru. Vyžaduje RTK, který je mimo rozsah. Plný text nešel načíst (403). [MDPI 2072-4292/15/15/3709](https://www.mdpi.com/2072-4292/15/15/3709)
  - Těsně propojené GNSS/VIO: [Sensors 2022, PMC9102579](https://pmc.ncbi.nlm.nih.gov/articles/PMC9102579)

<a id="inferences"></a>
### Odvození

- **Obsah poskakuje,** pokud se transformace GPS→AR přepočítává při každé aktualizaci polohy. Zůstane stabilní, pokud se vypočítá jednou při kalibraci a zmrazí, zatímco dál pracuje pouze VIO. Zbývající chybou na ploše 100 m je drift VIO (viz oddíl 4). Přidat tlačítko „překalibrovat“ a znovu zaměřit kolíky místo průběžné fúze GPS. Při průběžné opravě omezit její rychlost, odmítat odlehlé hodnoty a plynule dorovnávat podle vzoru Instagram-World-Scale-AR.
- Směr z trasy GNSS: při chůzi L metrů s chybou GPS asi 3–5 m je chyba úhlu přibližně atan(5/L). I při L=100 m je kolem 3°. **Pro cíl ≤ 1° se nehodí**, ale může sloužit jako automatická záloha bez kolíků.
- Pokud se kompas vůbec používá, sundat magnetický obal iPadu Smart Folio.

<a id="gaps-1"></a>
### Mezery

Nebyla nalezena publikovaná vzdálenost chůze potřebná ke konvergenci směru z pohybu (Snap ji nevyčísluje).

<a id="3-visual-markers-arucoqrimage-anchors-and-vps"></a>
## 3. Vizuální značky (ArUco/QR/image anchors) a VPS

<a id="takeaway-2"></a>
### Shrnutí

Vytištěný `ARReferenceImage` na tabuli umístěné u kolíku poskytne přesnou polohu a yaw v daném bodě. Jedna značka má krátké rameno (velikost asi 0,3–1 m), takže se její chyba yaw přenese na celých 100 m. **Dvě vzdálené značky (nebo jedna značka a jeden zaměřený kolík) jsou lepší než jediná značka.** Apple a Google VPS pravděpodobně nepomohou na českém poli.

<a id="cited-findings-2"></a>
### Doložená zjištění

- Vývojáři uvádějí, že jediná obrazová kotva má na ploše velikosti kampusu malý přínos. Přesnost world trackingu klesá se vzdáleností od známých referencí, proto doporučují rozmístit několik kotev. Venku relokalizaci zhoršuje zeleň a světlo; uživatele je vhodnější navést ke značce než spoléhat na uložené mapy světa. [Apple forum 820424](https://origin-devforums.apple.com/forums/thread/820424)
- Ve vlákně o AR ve stavebnictví model při pohybu „klouže“. Doporučení zahrnují externí GNSS, Geospatial API či GIS frameworky a upozornění, že ARKit není nástroj geodetické třídy. [Unity discussions](https://discussions.unity.com/t/how-to-ar-tracking-for-construction/1537948)
- **ARKit `ARGeoTrackingConfiguration` / `ARGeoAnchor`:** porovnává obraz kamery se snímky Apple Look Around a vyžaduje síť. Je dostupný jen ve vybraných městech, dostupnost se kontroluje přes `checkAvailability`. Původní pokrytí zahrnovalo jen americká města. Potvrzení pokrytí Česka se nenašlo. [Apple: Tracking geographic locations in AR](https://developer.apple.com/documentation/arkit/tracking-geographic-locations-in-ar.md); [Apple forum 670260](https://developer.apple.com/forums/thread/670260)
- **ARCore Geospatial API (má také iOS SDK):** obvyklá přesnost VPS je přibližně 5 m polohy a 5° natočení. Ukázkové prahové hodnoty jsou 10 m a 15° směru. Přesnost pod metr a stupeň se uvádí jen tam, kde VPS úspěšně lokalizuje (dokumentace Jetpack XR). Pokrytí přibližně odpovídá Street View; bez VPS se použije GPS a kompas. [Google ARCore Geospatial docs](https://developers.google.com/ar/develop/c/geospatial/enable); [Android XR Geospatial](https://developer.android.com/develop/xr/jetpack-xr-sdk/arcore/geospatial)

<a id="inferences-1"></a>
### Odvození

- U obrazové značky na tabuli široké 0,5 m znamená chyba detekce rohu přibližně 1 cm chybu yaw atan(0,01/0,5) ≈ 1,1°, tedy asi 2 m ve vzdálenosti 100 m. Značky proto používat jako **polohové** reference u dvou vzdálených kolíků a yaw odvodit ze základny mezi nimi, jak je popsáno v oddílu 1.
- Venkovské pole nejspíš nemá geometrii Street View pro Google VPS. Očekávat kvalitu GPS a kompasu (asi 5 m / 5–15°). Náklady na integraci SDK se za den nevyplatí.

<a id="gaps-2"></a>
### Mezery

- Nebyla nalezena naměřená přesnost polohy a orientace obrazové kotvy v ARKit v ARKit venku.
- Není známo, zda Geospatial VPS funguje v místě ukázky. Rozhodl by test dostupnosti Google VPS.

<a id="4-terrainheight-handling-and-vio-drift-over-the-site"></a>
## 4. Terén/výška a drift VIO na lokalitě

<a id="takeaway-3"></a>
### Shrnutí

Použít zarovnání ARKit podle gravitace, výšku země u každého kolíku získat LiDAR raycastem nebo detekcí roviny a překryv položit na rozpoznaný terén či síť LiDARu. GPS výšku a geoid ignorovat: po definování rámce zaměřenými kolíky nejsou potřeba. Zbývající chybou je drift VIO, zhruba řádu 1 % uražené vzdálenosti.

<a id="cited-findings-3"></a>
### Doložená zjištění

- Studie čtyř proprietárních systémů VIO označila ARKit za nejstabilnější a nejpřesnější; relativní chyba pózy byla přibližně 0,02 m/s. [arXiv 2207.06780 / NSF PAR 10358173](https://par.nsf.gov/servlets/purl/10358173)
- Studie mobilního mapování uvádí, že nejmodernější AR frameworky pro smartphony dosahují zhruba 1 % uražené vzdálenosti. Ve výňatku není uveden konkrétní framework. [ISPRS Annals V-2-2020-741](https://isprs-annals.copernicus.org/articles/V-2-2020/741/2020/isprs-annals-V-2-2020-741-2020.pdf)
- Studie návratu po odchodu od hologramu naměřila průměrný posun 4,8 cm u ARCore a 25,1 cm u ARKit v malém vnitřním testu. [Here to Stay, arXiv 2109.14757](https://ar5iv.labs.arxiv.org/html/2109.14757)
- Fóra Apple (iOS 26.4+) popisují reprodukovatelnou regresi sledování světa na zařízeních s LiDARem, později údajně z větší části opravenou v novějších verzích iOS, přičemž nesrovnalosti zarovnání zůstaly. [Apple forum 827240](https://developer.apple.com/forums/thread/827240); [Apple forum 833040](https://developer.apple.com/forums/thread/833040)
- ARKit-CoreLocation upozorňuje, že ARKit se může při chůzi „občas splést“ a po krátké vzdálenosti chybně určit směr chůze. [ARKit-CoreLocation README](https://github.com/AndrewHartAR/ARKit-CoreLocation)

<a id="inferences-2"></a>
### Odvození

- Drift 1 % na 100 m chůze odpovídá asi 1 m, což překračuje 0,5 m. **Omezení driftu:**
  - Znovu zaměřit nejbližší kolík a posunout překryv. Při kolících po 30–50 m je to snadné.
  - Kalibrovat ze středu plochy.
  - Udržovat sledování iPadu: nezakrývat kameru a neotáčet se rychle.
  - Zkontrolovat verzi iOS kvůli regresi driftu na LiDARu.
- **Výška:** u každého kolíku a uzlu sítě provést raycast na `.estimatedPlane` / `existingPlaneGeometry` nebo síť LiDARu (`sceneReconstruction = .mesh`). Pro podlahovou mapu 1:1 promítnout texturu na zemní síť nebo rovinu. GPS výška (svislá chyba bývá větší než vodorovná) a rozdíl geoidu vůči elipsoidu (ve střední Evropě desítky metrů) jsou důležité jen při umístění podle absolutní výšky; tomu se vyhnout.

<a id="gaps-3"></a>
### Mezery

- Nenašel se zdroj driftu ARKitu vyjádřeného jako procento uražené vzdálenosti konkrétně pro iPad Pro LiDAR.
- Nenašly se zdroje AR pro DEM ani geoid; pro metodu s kolíky nejsou potřeba, proto se dál nehledaly.

<a id="5-open-source-projects-what-they-do-and-their-known-issues"></a>
## 5. Open-source projekty: jejich postupy a známé problémy

<a id="takeaway-4"></a>
### Shrnutí

Žádná open-source knihovna pro geolokační AR neřeší směr s přesností ≤ 1°. Všechny používají kompas nebo směr z GPS trasy, vyhlazování a ruční korekce či posun. Pro tento projekt bude malá vlastní implementace v Swiftu s kolíky, raycastem a Kabschovým algoritmem (asi 100–200 řádků) rychlejší a přesnější než integrace některé knihovny.

<a id="cited-findings-4"></a>
### Doložená zjištění

- **ARKit-CoreLocation (AndrewHartAR / Project Dent, Swift, iOS):**
  - Umísťuje uzly SceneKit podle lat/lon; projekt označuje sebe sama za experimentální.
  - Chyba směru ke skutečnému severu je „v nejlepším případě 15°“. Lze ručně dolaďovat směr; ukázka má vypnutou funkci úpravy ťuknutím.
  - Odhad polohy je nejlepší poslední GPS oprava posunutá podle pohybu AR, „asi 4 m“, „přesná přibližně do 100 m“.
  - Známý problém: ARKit se při chůzi může splést.
  - Používá SceneKit, nikoli RealityKit.
  - [GitHub](https://github.com/AndrewHartAR/ARKit-CoreLocation)
- **LocAR.js (nástupce AR.js location-based, three.js, web):**
  - Projekt je v rané fázi. Návod upozorňuje, že senzory mohou být u některých zařízení špatně kalibrované.
  - Kalibrační nástroj je plánovaný, ale nevydaný; autoři zvažují pevný korekční azimut pro každé zařízení.
  - Starší AR.js vyhlazoval otáčení exponenciálně (k≈0,1).
  - [locar.js GitHub](https://github.com/ar-js-org/locar.js); [LocAR tutorial part 2](https://ar-js-org.github.io/locar.js/tutorial/part2.html); [AR.js location-based docs](https://ar-js-org.github.io/AR.js-Docs/location-based)
- **Unity AR+GPS Location (asset; `ARLocationOrientation`):** dolní propust směru, volba `UseRawUntilFirstAverage`, kompenzace náklonu pro Android a posun skutečného severu. [Source mirror](https://github.media.tuwien.ac.at/ywang/StreetForum/src/main/Assets/ARLocation/Scripts/Components/ARLocationOrientation.cs)
- **Instagram-World-Scale-AR / větev Mapbox-ARKit-Unity (Unity):** směr z rozdílu GPS a AR, klouzavý průměr, odmítání odlehlých hodnot a plynulé dorovnání. Známé problémy: asi 10 m kumulovaného driftu, náchylnost ruční kalibrace k chybám, ignorování stavu sledování ARKit a potřeba nové relace po ztrátě sledování. [GitHub](https://github.com/ufktvfk/Instagram-World-Scale-AR); [mapbox-ar-unity mirror](https://gitee.com/GrayDonne/mapbox-ar-unity)
- **Niantic Lightship/NSDK:** experimentální omezení driftu včetně vyhlazování aktualizací kotev; vyžaduje Continuous Localization a lokality zmapované pomocí VPS. [Niantic location manager docs](https://nianticspatial.com/docs/nsdk/how-to/vps/location_manager/)
- **Google ARCore Geospatial (Android + iOS SDK):** typicky asi 5 m / 5°, závisí na VPS. [docs](https://developers.google.com/ar/develop/ios/geospatial/enable)
- **Ukázka Apple WWDC20 „Tracking Geographic Locations in AR“** (`ARGeoAnchor`), omezená na vybraná města. [mirror](https://github.com/artemnovichkov/wwdc20-samplecode/blob/master/TrackingGeographicLocationsInAR)

<a id="inferences-decision-matrix-for-a-1-day-build"></a>
### Odvození: rozhodovací tabulka pro jednodenní vývoj

| Metoda | Očekávaná přesnost ve 100 m | Náročnost | Hodnocení |
|---|---|---|---|
| Kompas (`.gravityAndHeading`) + GPS | 5–15 m, 10–20° | velmi nízká | Jen záloha/ukázka |
| Směr GPS trasy (chůze 50–100 m) + zmrazení | ~3–5 m, ~3–6° | nízká až střední | Automatická záloha |
| ARCore Geospatial / ARGeoTracking | ~5 m/5° (VPS na místě pravděpodobně nedostupné) | střední | Vynechat |
| Ruční posuvníky korekce (otáčení/posun, dokud kolíky nesedí) | ~0,5–1 m, ~0,5–1°, při dobrém provedení | velmi nízká | Dobrá záložní obrazovka |
| **2–3 zaměřené kolíky, LiDAR raycast, Kabsch 2D, zmrazená kotva, nové zaměření pro opravu driftu** | **~0,1–0,5 m, ~0,2–0,5° při základně 50–80 m** | nízká (~půl dne) | **Doporučeno** |
| Obrazové značky u 2 vzdálených kolíků (jen poloha) + yaw ze základny | podobná jako výše, spolehlivější zaměření | střední | Volitelné vylepšení |

Hodnoty přesnosti v tabulce jsou geometrické odhady z oddílů 1–4, nikoli naměřené výsledky.

<a id="gaps-4"></a>
### Mezery

- Nebyla otevřena jednotlivá vlákna problémů ARCore-Location (Android) ani experimentů Mapbox/MapLibre AR. Jejich problémy nejspíš souvisejí se stejnými omezeními kompasu a GPS, ale není to ověřeno.
- Nenašel se projekt Cesium + AR s doloženou venkovní přesností.
