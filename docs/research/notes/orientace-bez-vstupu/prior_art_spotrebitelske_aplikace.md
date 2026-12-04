# Prior art: jak přesnou orientaci a polohu řeší existující aplikace na běžných telefonech a tabletech

Rešerše pro iPad aplikaci (Swift + ARKit + RealityKit), která má venku ve skutečném měřítku ukázat mapu nebezpečných zón 100 × 100 m. **Do plochy se nesmí vstoupit**, kalibrace se tedy musí udělat z okraje nebo zvenku.
Výchozí stav: kompas iPadu má chybu 10–20° a GPS 3–5 m. Cíl je azimut s chybou ≤ 0,5–1° a poloha s chybou ≤ 0,5–1 m. Lokalita je Praha.

> Proč je azimut důležitější než poloha: chyba azimutu 1° posune bod vzdálený 100 m o **1,75 m**, chyba 10° o **17 m**.
> Stejný vztah ukazuje i plakát o AR kompasových aplikacích: 1° na 2 km dělá zhruba 35 m ([core.ac.uk](https://core.ac.uk/download/224959387.pdf)).

---

## 1. Vizuální polohovací systémy (VPS) velkých firem

### Google Maps Live View a ARCore Geospatial API
- **Jak funguje:** obraz z kamery se porovná s indexem Street View (a s 3D modely). Výsledkem je poloha i orientace kamery. Google sám píše, že kompas se ve městě kvůli autům, trubkám, budovám a dokonce i elektronice uvnitř telefonu může splést **až o 180°**, a proto ho pro orientaci nahradil vizuální lokalizací ([Google Research blog 2019](https://research.google/blog/using-global-localization-to-improve-navigation/)).
- **Přesnost:**
  - Dokumentace pro Android XR uvádí při úspěšné VPS lokalizaci často **přesnost polohy pod 1 m a orientace pod 1°** ([developer.android.com](https://developer.android.com/develop/xr/jetpack-xr-sdk/arcore/geospatial)).
  - Konzervativní „typická“ hodnota v návodu ke spuštění Geospatial API je **≈ 5 m a 5°** ([developers.google.com – enable](https://developers.google.com/ar/develop/c/geospatial/enable)).
  - API vrací `yawAccuracy`, tj. poloměr intervalu, ve kterém je skutečný azimut s pravděpodobností 68 %. Ukázková aplikace začne kreslit AR obsah, až když je tato hodnota pod 15° ([quickstart](https://developers.google.com/ar/develop/java/geospatial/quickstart), [obtain-device-pose](https://developers.google.com/ar/develop/c/geospatial/obtain-device-pose)).
- **iOS:** ARCore Geospatial **funguje i na iOS** (CocoaPod `ARCore/Geospatial` nad ARKit session). Dostupnost VPS v konkrétním bodě vrací `GARSession checkVPSAvailabilityAtCoordinate:` ([iOS enable](https://developers.google.com/ar/develop/ios/geospatial/enable), [check VPS availability](https://developers.google.com/ar/develop/ios/geospatial/check-vps-availability)). Je potřeba API klíč nebo projekt v Google Cloud a datové připojení. iPad Cellular připojení má.
- **Problémy:** VPS potřebuje v záběru stálé struktury, tedy budovy a fasády, které jsou i ve Street View. Na otevřené louce, na poli nebo ve tmě lokalizace selže a API spadne zpět na GPS a kompas. Google sám uvádí jako slabiny noc, sníh a déšť.
- **Co převzít:** v Praze je Street View hustý. Pokud plocha sousedí s ulicí nebo budovami, je to **nejrychlejší cesta k azimutu kolem 1–2°**. Rozhodující je hodnota `yawAccuracy`: pokud bude na místě pod 1–2°, máme hotovo. Pokud ne, poslouží aspoň jako dobrý počáteční odhad, který dál zpřesníme ruční kalibrací (kapitola 3).

### Apple Maps AR chodecká navigace a ARKit `ARGeoTrackingConfiguration` (Location Anchors)
- **Jak funguje:** po zvednutí telefonu Mapy naskenují okolní budovy a porovnají body z obrazu s „localization imagery“ z Apple Map, které se stahují do zařízení. Pohyblivé objekty se odfiltrují ([Apple Newsroom 2021](https://www.apple.com/newsroom/2021/09/apple-maps-introduces-new-ways-to-explore-major-cities-in-3d/), [PhoneArena](https://www.phonearena.com/news/apple-needs-help-to-improve-apple-maps-ar-features_id153539), [maps.apple.com/vl](https://maps.apple.com/vl)). Vývojáři mají stejnou technologii k dispozici jako `ARGeoTrackingConfiguration` a `ARGeoAnchor` ([Apple docs](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration), [Tracking geographic locations in AR](https://developer.apple.com/documentation/arkit/tracking-geographic-locations-in-ar)).
- **Přesnost:** Apple oficiální čísla ve stupních nezveřejňuje. Vrací jen stav `ARGeoTrackingStatus.accuracy` (low, medium, high).
- **Dostupnost:** jen ve vybraných městech. Na začátku šlo jen o USA, později přibyla další, například Tokio ([MacRumors](https://www.macrumors.com/2022/05/25/apple-maps-ar-walking-directions-tokyo-japan/)). **Jestli je podporovaná Praha, jsem nepotvrdil.** Ověří se na zařízení voláním `ARGeoTrackingConfiguration.checkAvailability(at:)`. Vývojáři navíc na fórech hlásí, že se po delším pohybu „ujíždí“ azimut a že je pak potřeba relokalizace nebo ruční korekce ([forum 739065](https://developer.apple.com/forums/thread/739065)).
- **Co převzít:** jeden řádek kódu stačí na zjištění, jestli je služba v Praze dostupná. Když dostupná je, jde o nativní a nejjednodušší řešení. Když není, je náhradou ARCore Geospatial.

### Niantic (Pokémon Go, Lightship VPS, dnes Niantic Spatial)
- **Jak funguje:** VPS nad mapou, kterou nasbírali hráči a skenery (Scaniverse). V naskenovaných místech slibuje **centimetrovou** 6DoF lokalizaci ([Niantic Spatial – Lightship VPS](https://nianticspatial.com/docs/nsdk/features/lightship_vps/), [nianticspatial.com/locate](https://www.nianticspatial.com/locate)). „VPS 2.0“ má mimo naskenovaná místa nabízet jen hrubší 3DoF polohu a azimut ([blog VPS2](https://nianticspatial.com/blog/vps2)).
- **Problémy:** pokrytí je hlavně v místech s Pokéstopy a v anglosaských metropolích. Pro Prahu nemám potvrzené pokrytí a naše plocha (louka nebo areál) skoro jistě naskenovaná není. Uvedená čísla jsou z marketingu, nezávislé měření jsem nenašel.
- **Co převzít:** myšlenku, že **místo naskenuje jednou někdo předem** a další zařízení se pak k tomuto skenu lokalizují. U nás to odpovídá ARKit `ARWorldMap`: okraj plochy jednou naskenujeme, zarovnáme a mapu uložíme. Při dalším spuštění se iPad k uložené mapě relokalizuje a kalibraci není nutné opakovat.

### Snap Landmarkers a Custom Landmarkers
- **Jak funguje:** pro známé památky má Snap předem připravené 3D sítě (Eiffelovka, Buckinghamský palác). U Custom Landmarkers si tvůrce místo sám naskenuje telefonem a obsah se pak drží na skenované struktuře ([Snap newsroom](https://newsroom.snap.com/custom-landmarkers-launch-in-lens-studio), [Lens Studio guide](https://developers.snap.com/lens-studio/features/location-ar/guide)).
- **Přesnost:** Snap zveřejňuje jen kvalitativní tvrzení („GPS samo nestačí“), čísla neuvádí.
- **Co převzít:** objekt nebo fasádu na okraji naskenovat a ukotvit k ní obsah. Je to stejný princip jako `ARObjectAnchor` nebo `ARWorldMap` v ARKitu. Nepomůže to ale se **zeměpisným** azimutem, pokud nevíme, kde přesně ten objekt leží na mapě.

---

## 2. Horské aplikace: kalibrace azimutu podle horizontu

### PeakFinder
- Panorama se automaticky natáčí podle kompasu. Když nesedí, uživatel ho **ručně posune** posuvníkem nebo tažením prstu tak, aby výrazný vrchol (nebo Slunce) seděl na obrazu. Korekce se zobrazuje jako tečka kolem symbolu kompasu ([peakfinder.com/mobile](https://www.peakfinder.com/mobile)).
- Přesnost výrobce neuvádí. V praxi je omezená tím, jak přesně uživatel trefí vrchol, tedy na desetiny stupně, protože vrcholy jsou kilometry daleko.

### PeakVisor
- Uvádí, že magnetometr telefonu má chybu kolem 5°, na některých telefonech ±10°. Aplikace proto **automaticky** dopočítá odchylku kompasu z viditelných hor (porovná obrysy horizontu s 3D modelem terénu) a slibuje přesnost „několika pixelů, často výrazně lepší než 1°“ ([peakvisor.com – Most Precise Compass](https://peakvisor.com/en/news/most-precise-compass.html), [tutoriál](https://peakvisor.com/tutorial_en.html)). Jde o tvrzení výrobce, nezávislý test jsem nenašel.

### PeakLens a akademická metoda (Nagy 2020)
- Ze snímku se vytáhne obrys horizontu (skyline), z digitálního modelu terénu (DEM) se vypočítá panoramatický horizon a azimut se najde jako posun s maximální korelací obou křivek ([Nagy 2020, PFG](https://link.springer.com/article/10.1007/s41064-020-00093-1), [dizertace](https://core.ac.uk/download/370413287.pdf)). Článek PeakLens uvádí jako jednu z mála aplikací, které na to používají AI.

### Funguje to ve městě?
- **Hory ne. Princip ano**, jen místo DEM je potřeba **digitální model povrchu nebo 3D model budov**. Praha ho má (3D model a DMP od IPR Praha, DMR 5G a DMP 1G od ČÚZK). Implementace (extrakce horizontu, render, korelace) je ale **na jeden den příliš**. Navíc na Praze stojí blízké budovy jen desítky metrů daleko, takže chyba polohy GPS 4 m se do azimutu promítne mnohem víc než u hory 20 km daleko.
- **Co převzít:** **ruční variantu PeakFinderu**, tedy přetažení virtuální scény na jeden výrazný vzdálený objekt. To je technika „známý vzdálený bod“ z kapitoly 4.

---

## 3. Hvězdné aplikace: kalibrace podle Slunce a Měsíce

- **Star Walk 2:** při posunuté obloze doporučuje zkontrolovat přístup k poloze, kalibrovat pohybem do osmičky a pak použít ruční kalibraci ([starwalk.space – tutoriál](https://starwalk.space/en/tutorials/fix-sky-displacement-tutorial)).
- **Sky Guide:** stisknout a táhnout doleva nebo doprava, čímž se nastaví **ruční offset kompasu**, který platí po dobu relace ([Fifth Star Labs support](https://support.fifthstarlabs.com/article/4-objects-are-not-lining-up-with-their-true-positions-in-the-sky)).
- **SkyView:** Settings → View Calibration → Manual, kde se ikona táhne, dokud kompas nesedí ([SkyView manual](https://sites.google.com/view/skyviewliteusermanual/menu/troubleshoot)).
- **SkySafari (komunita):** uživatelé hlásí, že offset **není konstantní**, protože iOS do něj průběžně zanáší chybná data z magnetometru ([SimCurriculum forum](https://support.simulationcurriculum.com/hc/en-us/community/posts/115000872787/comments/115000981227)).
  → **Poučení pro nás:** po kalibraci **přestat používat magnetometr**. Azimut zafixovat jednou a dál věřit jen vizuálně-inerciální odometrii ARKitu. Jinak zvolíme `worldAlignment = .gravity` a vlastní rotaci kolem svislé osy.
- **Přesnost kompasu podle Slunce:** aplikace Sunpass, která z telefonu dělá solární kompas, uvádí typickou přesnost azimutu **0,5°**, omezenou vadami optiky a nesouosostí akcelerometru a kamery. Se speciální kalibrací a mechanickým přípravkem dosahuje až setin stupně ([Applied Optics / PubMed 35201021](https://www.pubmed.gov/35201021/)).
- **Praha v prosinci:** Slunce je nízko (v poledne kolem 17° nad obzorem), takže je **přímo v záběru kamery**. To je výhoda. Nevýhodou je zataženo, krátký den a přepálení obrazu. Do kamery nikdy přímo nemířit bez ztlumení. Lepší je ručně trefit kotouč přes ztmavený náhled nebo použít Měsíc.

---

## 4. Outdoorové, lovecké, golfové a „taktické“ kompasy

- **Theodolite (iOS):** má **compass correction mode**, kde se tažením prstu nastavuje offset kompasu. Jako reference slouží Slunce, Měsíc, Polárka, vrcholy hor **nebo libovolný orientační bod**. Zvlášť má kalibraci horizontu (ZERO) pro náklon ([Theodolite manual](https://hunter.pairsite.com/mobile/theodolite/help/latest.html)).
- **Commander Compass:** počítá polohu Slunce, Měsíce a hvězd „s obloukovou vteřinou“ a výslovně je nabízí jako **referenci pro kalibraci kompasu**. Umí i ruční zadání bodu a azimutu ([App Store](https://apps.apple.com/us/app/id340268949)).
- **onX a další lovecké aplikace, golfové „rangefindery“:** pracují s GPS polohou vůči mapovým bodům (vzdálenost na jamku) a azimut kamery skoro nepotřebují. Golfové aplikace řeší vzdálenost, ne směr. Převzít lze **UX zobrazení vzdálenosti k bodu na mapě**, ne kalibraci.
- **Obecný vzor:** všechny „vážné“ aplikace nakonec dělají totéž. **Zamíří se na objekt se známým azimutem** (Slunce nebo landmark), aplikace spočítá skutečný azimut z GPS polohy a souřadnic objektu, rozdíl uloží jako offset.
- **Odhad chyby:** chyba = chyba zamíření + atan(chyba polohy / vzdálenost objektu).
  - Kostelní věž 500 m daleko a GPS chyba 4 m: atan(4/500) ≈ **0,46°**.
  - Komín 1 km daleko: ≈ **0,23°**.
  - Slunce: chyba polohy se neprojeví vůbec.

---

## 5. Vojenské, záchranné, CBRN a UXO aplikace

- **ATAK / CivTAK:** pluginy DTRA (CBRN Effects, CBRN, Filter Times) zobrazují predikci zasaženého území a plánují **trasu mimo kontaminaci**. Fungují offline ([DVIDS](https://www.dvidshub.net/news/367459/atak-field-forging-tactical-edge)). Model rozptylu CT-Analyst od NRL běží v ATAK okamžitě a dává „okamžitý obraz, kam se nebezpečí může dostat, i při neúplných informacích“ ([NRL 2026](https://www.nrl.navy.mil/Media/News/Article/4480081/naval-research-labs-plume-modeling-tool-now-on-mobile-devices/)). Zóny se zobrazují **na 2D mapě**, ne v AR, a nejistota je řešená konzervativními obálkami a pásmy.
- **ADR plugin (DS2):** v ATAK zakresluje a reklasifikuje UXO na letištní ploše, opět ve 2D ([ds2.com](https://www.ds2.com/adr-radas-usaf/)).
- **UXO v AR:**
  - UXO-AID (2022) umí rozpoznat typ munice na vzdálenost 10–30 cm, nejde o zónování ([MDPI Computers](https://www.mdpi.com/2073-431X/11/8/124)).
  - Fraunhofer ARES zobrazuje podezřelé body z magnetometrického průzkumu přímo v AR ([Fraunhofer](https://publica.fraunhofer.de/handle/publica/488634)).
  - CMU NREC používá AR pro výcvik s detektorem ([nrec.ri.cmu.edu](https://nrec.ri.cmu.edu/solutions/defense/demining-augmented-reality)).
- **Zjištění:** **nenašel jsem žádnou nasazenou spotřebitelskou ani taktickou aplikaci, která by na telefonu v AR ve skutečném měřítku vymezovala zakázanou zónu s garantovanou přesností.** Profesionální praxe drží hranici na 2D mapě a k ní **bezpečnostní odstup**.
- **Co převzít:** v AR kreslit hranici **rozšířenou o nejistotu**: buffer = chyba polohy + vzdálenost · tan(chyba azimutu). Buffer barevně odlišit, aby uživatel viděl, že bezpečná hranice je posunutá ven. Paralelně ukazovat 2D mapu (pohled jako v ATAK) jako kontrolu.

---

## 6. Archeologie a památky v AR bez RTK

- **Sheffield Castlegate (EuroVR 2018):** rekonstrukce hradu v centru města na běžném Android telefonu. Registrace stojí na **znalosti místa předem, kroku zarovnání, který dělá sám uživatel, a fúzi senzorů**. GPS samo vedlo k posunu a třesení obrazu ([White Rose eprints](https://eprints.whiterose.ac.uk/134224/1/EuroVR_Castlegate__Camera_Ready_.pdf)).
- **Unger a Květina 2017 (pravěká krajina v ČR):** uživatel stojí na **známém stanovišti** (označený bod) a pohled se dorovná gyroskopem a kompasem ([Internet Archaeology 43](https://intarch.ac.uk/journal/issue43/13/13.html)). Jde o nejjednodušší řešení se **známým stanovištěm**, které je ale citlivé na kompas.
- **FBK Trento, Fiavè (ISPRS 2021):** markerless SLAM (OpenVSLAM) nad předem vytvořenou mapou místa. GNSS selhává v úzkých ulicích a v lese ([ISPRS archives](https://isprs-archives.copernicus.org/articles/XLVI-M-1-2021/761/2021/isprs-archives-XLVI-M-1-2021-761-2021.pdf)).
- **KIT (umísťování AR značek podle geodetických bodů):** chyba je daná hlavně kompasem a **roste se vzdáleností** od cíle ([KIT](https://publikationen.bibliothek.kit.edu/1000130630/106820860)).
- **Co převzít:** **zarovnání podle prvků, které známe z mapy nebo ortofota a které jsou vidět z okraje.** Rohy budov, sloupy, rohy plotu nebo obrubníky mají v ortofotu ČÚZK nebo v katastru (pixel 12,5–25 cm) souřadnice přesné na decimetry. Uživatel je na displeji ťukne (LiDAR raycast dá jejich 3D polohu v ARKitu) a ze dvou a více bodů se metodou nejmenších čtverců (2D Helmert nebo Procrustes) spočítá **posun i rotace najednou**. Tak se zpřesní i poloha, ne jen azimut.

---

## 7. Souhrnná tabulka technik

Přesnost 1 dne implementace v ARKit je odhad pro jednoho vývojáře.

| Technika | Kdo ji používá | Dosažitelná přesnost azimutu / polohy | Potřebuje vstup do plochy? | Náročnost za 1 den v ARKit |
|---|---|---|---|---|
| Magnetický kompas (`.gravityAndHeading`) | všechny AR aplikace jako základ | 5–20°, ve městě i horší (Google: až 180°) / GPS 3–5 m | ne | triviální, **ale nestačí** |
| Google VPS (ARCore Geospatial na iOS) | Google Maps Live View, Geospatial apps | ve dobrých podmínkách < 1–2° a < 1 m, typicky 5° a 5 m. API vrací `yawAccuracy` | ne (potřebuje budovy ze Street View v záběru) | střední: pod, API klíč, ~půl dne |
| Apple Location Anchors (`ARGeoTrackingConfiguration`) | Apple Maps AR navigace | Apple čísla neuvádí („high“). **Dostupnost v Praze neověřena** | ne | nízká, pokud je dostupná |
| Niantic, Snap VPS | Pokémon Go, Snapchat | cm až dm, ale jen v naskenovaných místech | ne, ale místo musí být naskenované | vysoká, pro nás nepoužitelné |
| Ruční offset podle **vzdáleného známého bodu** (věž, komín, roh budovy) | PeakFinder, Theodolite, Sky Guide, SkyView | ≈ 0,2–0,5° (věž 0,5–1 km, GPS 4 m) + chyba zamíření | **ne** | **nízká: pár hodin** |
| Offset podle **Slunce nebo Měsíce** (výpočet efemerid NOAA/SPA) | Commander Compass, Theodolite, Sunpass | ≈ 0,5° (Sunpass), nezávisí na GPS | **ne** | nízká: pár hodin, závisí na počasí |
| **Ťuknutí na 2+ body známé z ortofota nebo katastru** (Helmert fit) | AR archeologie (Castlegate), geodetická praxe | azimut < 0,5° a poloha ≈ 0,3–0,5 m, pokud jsou body ≥ 50 m od sebe a dobře identifikovatelné | **ne**, body stačí vidět z okraje, LiDAR ~5 m, dál raycast na rovinu nebo ruční odhad | střední: ~1 den včetně UI |
| GPS + VIO trajektorie podél okraje (azimut z posunu GPS vs. ARKit) | navigační fúze, náš plán „2bodová kalibrace“ | při 100 m chůzi a 4 m GPS ≈ 2–3°, průměrováním ~1° | ne, chodí se po obvodu | nízká až střední |
| Skyline/DSM matching (horizon budov proti 3D modelu Prahy) | PeakVisor, PeakLens, Nagy 2020 | < 1° v horách, ve městě nejisté | ne | **vysoká, na 1 den nereálné** |
| `ARWorldMap` jednou naskenovat a relokalizovat | Niantic a Snap (princip), ARKit | zachová kalibraci (cm–dm) | ne, sken z okraje | nízká, doplněk |

---

## 8. Doporučení pro náš případ (top 3)

1. **Hlavní metoda: zarovnání podle 2–3 bodů známých z mapy nebo ortofota, ťukaných z okraje plochy.**
   - Body: rohy budov, sloupy, rohy plotu, kanálové poklopy, ideálně na opačných stranách nebo daleko od sebe.
   - Výpočet: souřadnice bodů z ortofota ČÚZK nebo mapy (S-JTSK/WGS84 → lokální ENU), v ARKitu jejich poloha raycastem nebo LiDARem, z toho fit rotace kolem svislé osy a posunu.
   - Jediná metoda z přehledu, která zpřesní **zároveň azimut i polohu** pod 1 m a nikde nevyžaduje vstup do plochy.
   - Inspirace: AR archeologie a zarovnání, které dělá sám uživatel (Castlegate).
   - Kontrola kvality: reziduum fitu na 3. bodě ukázat uživateli jako „odhad chyby v metrech“.
2. **Doplňková a záložní metoda: ruční offset azimutu podle vzdáleného landmarku nebo Slunce** (styl PeakFinder, Theodolite, Commander Compass).
   - Uživatel zamíří křížem na kostelní věž nebo komín (souřadnice z mapy, ≥ 300 m daleko) nebo na Slunce (azimut z NOAA/SPA algoritmu podle data, času a GPS) a stiskne tlačítko.
   - Výsledek je azimut s chybou ≈ 0,3–0,5°, implementace zabere pár hodin.
   - Dá se použít jako **nezávislá kontrola** metody 1: když se obě liší o víc než 1°, aplikace varuje.
3. **Volitelně: Google ARCore Geospatial (VPS) na iOS jako automatický první odhad.**
   - Pokud na místě vrací `yawAccuracy` < 2°, stačí jako výchozí stav a ruční kalibrace jen dolaďuje.
   - Na místě ověřit dostupnost voláním `checkVPSAvailability`. Stejně tak ověřit Apple `ARGeoTrackingConfiguration.checkAvailability(at:)`, která je nativní a bez SDK.

**Společné zásady převzaté z prior art:**
- Po kalibraci **nedůvěřovat magnetometru** (zkušenost SkySafari a uživatelů ARKitu): použít `worldAlignment = .gravity` a vlastní rotaci, případně uložit `ARWorldMap`.
- Zóny kreslit s **bezpečnostním bufferem podle aktuálně odhadnuté nejistoty** (jako obálky v ATAK) a vedle AR mít 2D mapu.
- Kalibraci průběžně ověřovat: kontrolní bod nebo landmark musí dál „sedět“, jinak VIO ujelo a je potřeba rekalibrovat.

---

## Co se nepodařilo ověřit
- Jestli je Praha pokrytá Apple Location Anchors (ARGeoTracking) a Apple Maps AR navigací. Ověří se na zařízení.
- Nezávislé měření přesnosti ARCore Geospatial `yawAccuracy` ve městě. Našel jsem jen dokumentaci Google (rozpor mezi „sub-degree“ a „typicky 5°“).
- Čísla přesnosti PeakFinder, PeakLens a článku Nagy 2020 (plný text jsem nečetl).
- Pokrytí Niantic VPS v Praze.
