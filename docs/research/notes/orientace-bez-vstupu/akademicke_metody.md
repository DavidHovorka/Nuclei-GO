# Akademické a open-source metody pro outdoor AR registraci (bez vstupu do lokality)

*Rešerše pro HackFJFI 2026, úloha 4. Výchozí stav je jeden iPad Pro Cellular (GPS, kompas, LiDAR, kamera) a žádné RTK. Do plochy 100 × 100 m se nesmí, dokud aplikace neukáže bezpečná místa.*
*Cíl: azimut ≤ 0,5–1°, poloha ≤ 0,5–1 m. Výchozí chyby senzorů: kompas 10–20°, GPS 3–5 m.*

> **Poznámka k ověření:** u několika prací se nepodařilo stáhnout plný text (Springer vyžaduje přihlášení, MDPI vrátilo 403). Čísla označená „(abstrakt)“ pocházejí jen z abstraktu. Kde číslo chybí, píšu to výslovně a nic nedomýšlím.

---

## 0. Proč na tom tolik záleží (jednoduchá geometrie)

Chyba azimutu Δψ posune bod ve vzdálenosti d bokem o `d · tan(Δψ)`:

| Δψ | posun na 50 m | posun na 100 m | posun na 140 m (úhlopříčka plochy) |
|---|---|---|---|
| 0,5° | 0,44 m | 0,87 m | 1,2 m |
| 1° | 0,87 m | 1,75 m | 2,4 m |
| 5° | 4,4 m | 8,7 m | 12 m |
| 15° (kompas) | 13 m | 27 m | 38 m |

Pro mapu 100 × 100 m je tedy azimut důležitější než poloha. Kompas (10–20°) je zcela nepoužitelný. I s 1° je roh plochy posunutý o ~2 m.

Pro odhad azimutu ze dvou bodů vzdálených L s polohovou chybou σ platí přibližně `Δψ ≈ atan(√2 · σ / L)`:

| Zdroj bodů | σ | L = 50 m | L = 100 m | L = 300 m |
|---|---|---|---|---|
| GPS iPadu (bez RTK) | 3 m | 4,9° | 2,4° | 0,8° |
| Bod identifikovaný na ortofotu (fyzicky na něm stojím) | 0,2–0,3 m | 0,3–0,5° | 0,15–0,25° | < 0,1° |
| Vzdálený orientační bod (věž, komín) z ortofota / 3D modelu | 1–2 m | – | – | 1 km → 0,06–0,11° |

Závěr: **přesný azimut nedá GPS, ale geometrie, tedy dlouhá základna nebo vzdálený cíl se známými souřadnicemi.** Na tom stojí doporučení na konci.

---

## 1. Porovnání skyline / horizontu s DEM nebo 3D modelem

**Princip:** z přibližné GPS polohy se vyrenderuje panoramatický obrys horizontu z digitálního modelu terénu (DEM/DMP) nebo z 3D modelu města. Z fotky se vytáhne čára obloha/terén. Posun, který obě křivky nejlépe zarovná, dává azimut (a také roll a pitch).

| Práce | Co dělá | Přesnost (ze zdroje) |
|---|---|---|
| Baatz, Saurer, Köser, Pollefeys: *Large Scale Visual Geo-Localization of Images in Mountainous Terrain*, ECCV 2012 ([Springer](https://link.springer.com/chapter/10.1007/978-3-642-33709-3_37)) | Hledá *polohu* podle obrysu hor v databázi celého Švýcarska (40 000 km², > 200 testovacích fotek) | Cílí na geolokalizaci, ne na přesný azimut. Nezávislá reimplementace dosáhla úspěšnosti ≤ 17 % na hrubém ASTER DEM ([Stanford](https://purl.stanford.edu/cz696hm0983)). |
| Saurer, Baatz, Köser a kol.: *Image Based Geo-localization in the Alps*, IJCV 2016 ([odkaz](https://doi.pangaea.de/10.1007/s11263-015-0830-0)) | Rozšíření předchozí práce | Čísla azimutu jsem neověřil |
| Produit, Tuia, Lepetit, Golay (EPFL): *Pose Estimation of Web-Shared Landscape Pictures*, ISPRS Annals 2014 ([PDF](https://isprs-annals.copernicus.org/articles/II-3/127/2014/isprsannals-II-3-127-2014.pdf)) | Porovnání horizontu s DEM pomocí DTW a následné zpřesnění pózy | Podle autorů dost přesné na mapování pixelů do ortofota (Zermatt). Číslo ve stupních jsem z textu nevytáhl. |
| Nagy: *A New Method of Improving the Azimuth in Mountainous Terrain by Skyline Matching*, PFG 88 (2020) ([Springer](https://link.springer.com/article/10.1007/s41064-020-00093-1)) | Přímo AR na mobilu: skyline z DEM, extrakce z fotky, matching v reálném čase | Kompas měl v jejich testech chybu **10–30°**. Srovnávací práce Naval et al. uvádí chybu **1,32°**. Tabulku výsledků Nagyho jsem neměl k dispozici (paywall). |
| Behringer 1999, SPIE ([ADS](https://ui.adsabs.harvard.edu/abs/1999SPIE.3691..231B/abstract)) | Historicky první AR registrace podle horizontu z DEM | – |
| Baboud a kol.: *Automatic Photo-to-Terrain Alignment* (MPI) ([PDF](https://resources.mpi-inf.mpg.de/photo-to-terrain/photo-to-terrain.pdf)) | Anotace horských fotek | – |

**Podmínky:** metoda potřebuje výrazný a vzdálený horizont (hory, nebo silueta města s věžemi). Na rovině se stromy a blízkými budovami selhává. Blízké objekty mají velkou paralaxu a GPS chyba 3–5 m pak zkresluje jejich předpokládanou siluetu. Pro vzdálený horizont (> 1–2 km) je vliv GPS chyby na azimut zanedbatelný.

**Praha:** DMR 5G / DMP 1G od ČÚZK a 3D model IPR existují. Plocha 100 × 100 m v Praze má ale horizont tvořený hlavně blízkými budovami a stromy, takže čistá metoda „skyline vs. DEM“ se hodí jen na vyvýšených místech s výhledem.

**Náročnost v ARKit za 1 den: vysoká.** Je potřeba renderovat panorama z DEM/3D modelu (offline v Pythonu jde), segmentovat oblohu na iPadu (Core ML / Vision, prahování jasu) a udělat 1D korelaci. Prototyp je reálný za 2–4 dny, ne za jeden.

**Kód:** hotová open-source implementace pro iOS nebyla nalezena. Užitečné stavební kameny: `pvlib`/rendering DEM v Pythonu, `gdal`, PeakFinder (komerční, princip stejný).

---

## 2. Registrace podle 3D modelu města (hrany budov, siluety, LoD2)

**Princip:** z GPS a kompasu se vezme hrubá póza. Do kamery se promítnou hrany nebo siluety budov z 3D modelu a póza se iterativně doladí tak, aby seděly na hrany v obraze.

| Práce | Přesnost / poznámka |
|---|---|
| Haala & Böhm: *A multi-sensor system for positioning in urban environments*, ISPRS J. 2003 ([PDF](https://ifpwww.ifp.uni-stuttgart.de/publications/2003/haala_isprs_journal_2003.pdf)) | Hrubá póza z levného GPS a kompasu, pak automatické hledání siluety budovy z 3D modelu v obraze. Klasický „coarse-to-fine“ přístup. |
| Arth, Pirchheim, Ventura, Schmalstieg, Lepetit: *Instant Outdoor Localization and SLAM Initialization from 2.5D Maps*, ISMAR 2015 / TVCG; Arth a kol.: *Global 6DOF Pose Estimation from Untextured 2D City Models* ([arXiv 1503.02675](https://arxiv.org/abs/1503.02675)) | Z půdorysů budov (OSM-like) a výšek odhadne 6DOF pózu mobilu. Autoři uvádějí „accurate, absolute camera pose“. Konkrétní stupně se mi z PDF nepodařilo extrahovat. |
| Reitmayr & Drummond: *Going out: robust model-based tracking for outdoor AR*, ISMAR 2006 | Hranový model-based tracking s texturovaným 3D modelem na handheldu, přesné překryvy v reálném čase |
| Kim, DiVerdi, … Höllerer: VRST 2007 ([PDF](https://sites.cs.ucsb.edu/~holl/pubs/Kim-2007-VRST.pdf)) | Hrany a stěny budov pro sledování |
| SRI: *Global Heading Estimation for Wide Area AR Using Road Semantics* (ISMAR-W 2021) ([odkaz](https://www.sri.com/publication/computer-vision-pubs/2d-3d-reasoning-and-augmented-reality-pubs/global-heading-estimation-for-wide-area-augmented-reality-using-road-semantics-for-geo-referencing/)) | Heading z porovnání silniční sítě v kameře se satelitním snímkem. Zajímavý princip, používá ale vlastní hardware. |

**Pražská data:** Geoportál Praha (IPR) nabízí 3D model budov a mostů jako open data (CC BY, „© IPR Praha“) ve formátech multipatch, CityGML a polygonZ s volitelným souřadnicovým systémem ([Model budov a mostů](https://geoportalpraha.cz/en/data-and-services/articles-and-projects/3d-model/3d-model-budovy-mosty), [open data](https://www.geoportalpraha.cz/en/data-and-services/open-data)). Fotorealistický mesh je zatím jen na vyžádání ([odkaz](https://geoportalpraha.cz/en/data-and-services/articles-and-projects/3D-model/3D-mesh)). **Přesnou úroveň detailu (LoD1/LoD2) a geometrickou přesnost je nutné ověřit přímo na geoportálu.**

**Pozor:** přesnost metody je omezená přesností modelu. Chyba hrany 0,5 m na budově vzdálené 50 m odpovídá ~0,6° azimutu. Vzdálenější budovy jsou proto lepší.

**Náročnost v ARKit za 1 den: vysoká** (automatický edge matching). **Poloautomatická varianta je nízká až střední:** model budov z IPR se zobrazí v AR jako drátěný model a uživatel ho ručně „dotočí“ posuvníkem nebo gestem, dokud hrany nesedí na skutečné budovy. Je to vlastně ruční verze Haala & Böhm. U vzdálených budov (> 100 m) se vizuálně dá dosáhnout zhruba ±0,5° (odhad z geometrie, ne z publikace).

**Kód:** hotový iOS kód pro automatický matching nebyl nalezen. Pro poloautomatickou variantu stačí RealityKit `ModelEntity` z převedeného CityGML (CityGML → OBJ/USDZ přes FME, `citygml-tools` nebo Blender).

---

## 3. Azimut podle Slunce (a polarizace oblohy)

**Princip:** z GPS polohy a času se spočte azimut a výška Slunce (NOAA/SPA, přesnost lepší než 0,01°). Kamera najde Slunce v obraze a z vnitřních parametrů kamery (ARKit `ARCamera.intrinsics`) a gravitace se dopočte azimut kamery.

| Zdroj | Přesnost |
|---|---|
| *Sunpass* (Applied Optics / Optica) ([odkaz](https://opg.optica.org/ao/upcoming_pdf.cfm?id=450501), [PubMed 35201021](https://www.pubmed.gov/35201021/)) | typicky **0,5°** azimutu s kamerou smartphonu. Omezuje ji zkreslení objektivu a nesouosost akcelerometru vůči senzoru. S kalibrací a mechanickým přípravkem až **0,06°** pro jedno měření a **0,03°** pro průměr z 8 měření (to je nejlepší případ). |
| Patent Google *Determining compass orientation of imagery* ([US10032087](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/10032087)) | Kombinace magnetického a slunečního headingu; Slunce slouží jako záloha a kontrola |
| Aplikace LocationScoutCam-solar compass ([App Store](https://apps.apple.com/app/id6475185413)) | Komerční „sluneční kompas“ na iOS, ukazuje, že princip na iPhonu funguje |

**Podmínky a omezení:**
- Slunce musí být vidět. V Praze na začátku prosince je v poledne jen ~17° nad obzorem a den trvá ~8 h, takže snadno zapadne za budovy nebo do mraků.
- Kamera ho přeexponuje, což se řeší zamčenou expozicí, ND filtrem nebo tmavým sklem. Úhlový průměr Slunce je 0,53° a těžiště přesyceného blobu je proto nejisté v řádu desetin stupně.
- Nikdy nemířit kamerou dlouho přímo do Slunce, hrozí poškození senzoru.
- **Polarizace oblohy** (navigace podle vzoru polarizace, jako u hmyzu) potřebuje polarizační filtr před kamerou a funguje i při zatažené obloze. Na samotném iPadu bez filtru prakticky nefunguje, proto ji řadím do budoucí práce.

**Náročnost v ARKit za 1 den: střední.** Výpočet Slunce je cca 50 řádků (algoritmus NOAA). Detekce nejjasnějšího blobu v `CVPixelBuffer` je jednoduchá. Převod pixel → paprsek přes `intrinsics` a `camera.transform` je přímočarý. Nejtěžší je spolehlivost (mraky, odlesky).

**Kód:** SPA/NOAA implementace existují ve Swiftu i Pythonu (např. `pvlib.solarposition`). Hotový open-source iOS „sun heading“ jsem nenašel.

---

## 4. Fúze GNSS + VIO (azimut z chůze)

**Princip:** ARKit (VIO) zná trajektorii přesně relativně (tvar dráhy), ale bez absolutního natočení. GPS zná trajektorii absolutně, ale je zašuměná. Úhel, který nejlépe natočí ARKit dráhu na GPS dráhu (2D Procrustes / Umeyama, nejmenší čtverce), je hledaný azimut.

| Zdroj | Přesnost |
|---|---|
| Huang, Wang, Shi: *Accurate and Robust Rotation-Invariant Estimation for High-Precision Outdoor AR Geo-Registration*, Remote Sensing 15(15):3709, 2023 ([MDPI](https://www.mdpi.com/2072-4292/15/15/3709)) | **0,1°** geo-registrace (abstrakt), asi 2× lepší než tradiční metody. **Potřebuje ale RTK-GPS**, což nemáme. |
| Patenty *Position-window extension for GNSS and VIO fusion* ([US10859713](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/10859713)) | Princip fúze GNSS a VIO, bez otevřeného kódu |
| *Iterative Path Reconstruction for Large-Scale Inertial Navigation on Smartphones* ([arXiv 1906.00360](https://arxiv.org/abs/1906.00360)) | Srovnává GNSS a inerciální data s ARKit trajektoriemi. Heading neřeší. |
| Drift ARKit odometrie venku: translace průměrně **~2,8 m po 5 min** ([arXiv 2608.21008](https://arxiv.org/pdf/2608.21008)) | Ukazuje, že VIO má i driftovat a dlouhá chůze není zadarmo |

**Kolik chodit (náš odhad z geometrie, viz tabulka v kap. 0):** s nekorigovanou GPS (σ ≈ 3 m) a základnou 100 m vychází ~2°, s 300 m ~0,8°. Chyby GPS jsou navíc časově korelované (multipath u budov), takže průměrování mnoha vzorků pomáhá méně, než by se čekalo. Obejít plochu kolem dokola (~400 m) může dát ~1° za cenu VIO driftu. **Cíle 0,5° touto cestou bez RTK spolehlivě nedosáhneme.**

**Výhoda:** chodí se jen po okraji nebo zvenku, což vyhovuje bezpečnostní podmínce.

**Náročnost v ARKit za 1 den: nízká až střední.** Stačí sbírat páry (`CLLocation`, `ARFrame.camera.transform`), převádět GPS do lokálních ENU souřadnic, spočítat 2D Umeyama (2×2 SVD) a nastavit rotaci kořenové entity.

**Kód:** [ARKit-CoreLocation](https://github.com/skhillon/ARKit-CoreLocation) (kombinuje ARKit a GPS, zmiňuje kalibraci na True North), [LocAR.js](https://github.com/ar-js-org/locar.js) (web). Hotový open-source „Umeyama heading z chůze“ pro iOS jsem nenašel, ale jde jen o pár desítek řádků.

---

## 5. Hotové VPS služby (vizuální lokalizace proti cizí mapě)

Do zadání nebyly, ale prakticky jsou nejbližší „hotovému řešení“, a proto je uvádím.

| Služba | Přesnost | Praha? |
|---|---|---|
| **Apple ARKit Geotracking / `ARGeoAnchor`** ([docs](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration)) | Apple čísla neuvádí. Pokrytí: „specific areas in over 20 countries … Europe“. | Seznam měst v dokumentaci jsem nevyčetl. **Ověřit na zařízení přes `ARGeoTrackingConfiguration.checkAvailability(at:)`** (je to jeden řádek kódu). |
| **Google ARCore Geospatial API** (má **iOS SDK**) ([docs](https://developers.google.com/ar/develop/geospatial)) | Docs AR Foundation: „za typických podmínek přibližně **5 m** a **5°**“. Za dobrých podmínek u Street View bývá výrazně lepší a API vrací `yawAccuracy` a `horizontalAccuracy` (68% interval). Vzorová aplikace vyžaduje před umístěním ≤ 10 m a ≤ 15°. | VPS stojí na Street View, které v Praze existuje. Ověřit přes `checkVPSAvailability`. Vyžaduje API klíč Google Cloud a síť. |
| Google AI blog 2019 ([odkaz](https://ai.googleblog.com/2019/02/using-global-localization-to-improve.html)) | Uvádí, že magnetické senzory mohou mít chybu headingu **až 180°** | – |

**Náročnost za 1 den:** Apple Geotracking je **nízká** (pokud Praha je podporovaná). Google Geospatial je **nízká až střední** (SPM balíček, API klíč, a protože jde o samostatnou `GARSession` vedle ARKitu, část integrace s RealityKit). Výhoda: aplikace vidí odhad `yawAccuracy` a může ho přímo použít pro bezpečnostní rezervu (kap. 7).

---

## 6. Předběžné naskenování okolí zvenku a relokalizace (ARWorldMap, fotogrammetrie)

**Princip:** při první návštěvě se z okraje naskenuje okolí (plot, budovy, sloupy) do `ARWorldMap`. Do mapy se vloží anchory na známých bodech, čímž se mapa georeferencuje. Při dalším spuštění se načte `initialWorldMap`, ARKit se relokalizuje a celá mapa zón okamžitě sedí.

**Georeferencování mapy:** stačí 2 a více bodů na okraji se známými souřadnicemi, např. rohy plotu, patky sloupů nebo poklopy identifikované na ortofotu (IPR / ČÚZK, rozlišení v řádu desítek cm/pixel, **ověřit**). Na každý bod se fyzicky položí iPad nebo se na něj ťukne přes LiDAR raycast (LiDAR dosah ~5 m). Pak 2D Helmertova (podobnostní) transformace ze 2 a více bodů. Přesnost azimutu odpovídá kap. 0: dva body 100 m od sebe s chybou 0,25 m dávají ~0,2°.

**Spolehlivost relokalizace venku:** podle vývojářů ARWorldMap stojí na feature points a **je citlivá na změnu osvětlení**. Relokalizace selhala například po deštivém dni ([Apple Forums 679047](https://developer.apple.com/forums/thread/679047), [727342](https://developer.apple.com/forums/thread/727342)). Mapa se navíc relokalizuje jen tam, kde při skenování byla ([679735](https://developer.apple.com/forums/thread/679735)). Kvantitativní čísla Apple nezveřejnil.

**Object Capture / fotogrammetrie:** vytvoří přesný 3D model okraje (zdi, plot), který se dá použít jako referenční objekt pro ruční nebo hranové zarovnání (kap. 2). Na jeden den je to spíš nadbytečné.

**Náročnost za 1 den:** ARWorldMap uložení a načtení je **nízká** (Apple sample *Saving and Loading World Data*). Georeferencování přes 2 body na okraji je **nízké**. Robustnost venku je **riziková**, takže je potřeba mít záložní ruční kalibraci.

---

## 7. Bezpečnostní rezerva a zobrazení nejistoty

**Literatura:** AR vizualizace podzemních sítí řeší stejný problém (polohová nejistota → riziko):
- *Uncertainty-aware visualization and proximity monitoring in urban excavation: a geospatial augmented reality approach* (Visualization in Engineering, 2013) ([Springer](https://link.springer.com/article/10.1186/2213-7459-1-2)): modeluje polohovou nejistotu z původu dat a zobrazuje ji jako „buffer“ kolem objektu, plus upozornění na blízkost.
- *Spying the underground: visualizing subsurface utilities' location uncertainties with fuzzy 3D* ([záznam](https://libmast.utm.my/Record/doaj.art-f2368cb0e55b4280a8265a3439f1b517)): rozmazané nebo průhledné okraje podle míry nejistoty.
- TU Delft: *3D approach for representing uncertainties of underground utility data* ([repozitář](https://repository.tudelft.nl/record/uuid:3d9c1a1d-149b-496b-bf77-2de73d919f48)): prototyp v handheld AR.
- MR metody pro podzemní sítě, PFG 2024 ([Springer](https://link.springer.com/article/10.1007/s41064-024-00295-x)): upozorňují, že paralaxa vypadá jako „drift“ objektů.

**Doporučený model rezervy (náš návrh, vychází z geometrie v kap. 0):**

```
r_bezp(d) = k · sqrt( σ_pos² + (d · tan σ_ψ)² + (c_drift · s)² )
```

- σ_pos je chyba počátku, tedy kalibračního bodu (0,2–0,5 m při bodu z ortofota, 3–5 m při samotné GPS).
- σ_ψ je chyba azimutu podle zvolené metody.
- d je vzdálenost bodu od kalibračního počátku.
- s je ušlá vzdálenost od kalibrace a c_drift je drift VIO, odhadem ~1–2 % (ověřit měřením).
- k = 2 odpovídá ~95 %.

**Vizualizace:**
- Nebezpečné zóny se o `r_bezp` „nafouknou“ (buffer polygonu) a vnější lem se vykreslí poloprůhledně nebo šrafovaně.
- Bezpečná místa se ukazují **zmenšená** o `r_bezp`. Pokud po zmenšení nic nezbude, místo se neukáže.
- Ve stavovém řádku je vidět aktuální σ_ψ a σ_pos (např. z `yawAccuracy` Geospatial API, ze zbytků 2D Helmerta nebo podle zvolené metody), barva semaforu a výzva k překalibrování po X metrech chůze.
- „Uncertainty-aware geofencing“ znamená, že vstup do bufferu spustí varování dřív, než uživatel dojde k nominální hranici.

**Náročnost: nízká** (buffer polygonu se spočte offline v Pythonu/Shapely, nebo ve Swiftu jako offset obrysu, případně jednoduše větší a rozmazané kruhy kolem hotspotů).

---

## 8. Shrnutí metod

| Metoda | Azimut (zdroj) | Poloha | Podmínky | Náročnost 1 den | Kód |
|---|---|---|---|---|---|
| Kompas (`.gravityAndHeading`) | 10–30° (Nagy 2020), až 180° (Google) | GPS 3–5 m | – | žádná | ARKit |
| **2 body na okraji z ortofota + ARKit** | ~0,2–0,5° (geometrie, L = 50–100 m) | 0,2–0,5 m | body musí být identifikovatelné a dostupné | **nízká** | vlastní (2D Helmert) |
| **Zaměření vzdáleného orientačního bodu** (věž, komín, roh budovy z 3D modelu IPR) | ~0,1° na 1 km (geometrie) | závisí na bodu stání | viditelný orientační bod se známými souřadnicemi | **nízká** | vlastní (zaměřovací kříž) |
| Ruční dotočení 3D modelu budov IPR | ~0,5° (odhad) | – | budovy v dohledu, model ověřit | nízká až střední | RealityKit + konverze CityGML |
| Slunce | 0,5° typicky, 0,03–0,06° nejlépe (Sunpass) | – | jasno, Slunce nad budovami | střední | NOAA/SPA |
| GNSS + VIO chůze (bez RTK) | ~1–2° na 100–300 m (geometrie) | 1–3 m | otevřená obloha, dlouhá trasa | nízká až střední | vlastní (Umeyama) |
| GNSS-RTK + VIO (Huang 2023) | 0,1° (abstrakt) | cm | **RTK přijímač** | – | – |
| Google Geospatial API (VPS) | ~5° typicky (docs), API vrací `yawAccuracy` | ~5 m typicky | pokrytí Street View, síť | nízká až střední | ARCore iOS SDK |
| Apple Geotracking | neuvedeno | neuvedeno | **Praha neověřena** | nízká | ARKit |
| Skyline vs. DEM/3D model | ~1,3° (Naval et al. dle Nagy) | – | vzdálený a výrazný horizont | vysoká | – |
| Automatický edge matching na model města | neověřeno | – | dobrý model a budovy v dohledu | vysoká | – |
| ARWorldMap relokalizace | dědí kalibraci | dědí | stejné světlo, stejné místo | nízká (ale riziková) | Apple sample |
| Polarizace oblohy | – | – | polarizační filtr | vysoká | – |

---

## 9. Doporučení

### Postavitelné hned (za ~1 den)

1. **Hlavní metoda: kalibrace ze 2 známých bodů na okraji.** Body se vyberou předem na ortofotu (IPR / ČÚZK) nebo se vezmou z mapy zadání. Ideálně dva rohy plochy co nejdál od sebe (100 m nebo úhlopříčka). Uživatel stoupne na bod A a ťukne, dojde po okraji nebo zvenku na bod B a ťukne. Z ARKit souřadnic obou bodů a jejich mapových souřadnic se spočte 2D Helmert (posun, rotace, kontrola měřítka ≈ 1). **Očekávaná přesnost je ~0,2–0,5° a ~0,3 m**, a do plochy se nevstupuje. Zbytková chyba měřítka (vzdálenost A–B podle ARKit vs. podle mapy) slouží jako zdarma získaná kontrola kvality.
2. **Kontrola a záloha: zaměření vzdáleného orientačního bodu.** Uživatel stojí na známém bodě, zamíří zaměřovacím křížem na kostelní věž nebo komín se známými souřadnicemi (z 3D modelu IPR nebo ortofota) a ťukne. Tím vznikne nezávislý azimut s přesností ~0,1–0,2°. Stačí jeden bod stání, takže pomůže i tam, kde druhý roh není přístupný.
3. **Bezpečnostní rezerva** podle vzorce v kap. 7. Bezpečná místa se zmenší a nebezpečné zóny zvětší. Na obrazovce je vidět σ_ψ a σ_pos a po určité ušlé vzdálenosti aplikace vyzve k překalibrování nebo kontrole na bodu.
4. **Rychlé ověření pokrytí:** jeden řádek `ARGeoTrackingConfiguration.checkAvailability(at:)` pro souřadnice lokality. Pokud Apple Praha podporuje, je to bonus. Jako jediný zdroj bezpečnosti to ale nestačí, protože Apple neuvádí přesnost.
5. *(Volitelné)* GNSS+VIO Umeyama z chůze po okraji jako **hrubá automatická předkalibrace** (~1–2°), aby měl uživatel mapu zhruba správně ještě před ťukáním na body.

### Budoucí práce (do README jako „future work“)

- Automatický edge/silhouette matching na 3D model budov IPR (Haala & Böhm, Arth et al. 2015).
- Skyline matching proti DMR 5G / DMP 1G (Nagy 2020, Produit 2014). Smysl dává jen s výhledem na vzdálený horizont.
- Sluneční kompas (Sunpass ~0,5°) jako automatická kontrola azimutu za jasna.
- Google ARCore Geospatial API (VPS ze Street View) s průběžným `yawAccuracy`.
- ARWorldMap a georeferencované anchory pro opakované návštěvy (pozor na změnu osvětlení).
- GNSS-RTK nebo levný RTK modul (Huang 2023: 0,1°), pokud bude hardware.
- Polarizace oblohy (potřebuje filtr).

---

## Zdroje

- Baatz a kol., ECCV 2012: https://link.springer.com/chapter/10.1007/978-3-642-33709-3_37
- Reimplementace Baatz (Stanford): https://purl.stanford.edu/cz696hm0983
- Saurer a kol., IJCV 2016: https://doi.pangaea.de/10.1007/s11263-015-0830-0
- Produit a kol., ISPRS Annals 2014: https://isprs-annals.copernicus.org/articles/II-3/127/2014/isprsannals-II-3-127-2014.pdf
- Nagy, PFG 2020: https://link.springer.com/article/10.1007/s41064-020-00093-1
- Behringer, SPIE 1999: https://ui.adsabs.harvard.edu/abs/1999SPIE.3691..231B/abstract
- Baboud a kol. (MPI): https://resources.mpi-inf.mpg.de/photo-to-terrain/photo-to-terrain.pdf
- Haala & Böhm 2003: https://ifpwww.ifp.uni-stuttgart.de/publications/2003/haala_isprs_journal_2003.pdf
- Arth a kol., Global 6DOF from untextured 2D city models: https://arxiv.org/abs/1503.02675
- Kim a kol., VRST 2007: https://sites.cs.ucsb.edu/~holl/pubs/Kim-2007-VRST.pdf
- SRI road semantics heading: https://www.sri.com/publication/computer-vision-pubs/2d-3d-reasoning-and-augmented-reality-pubs/global-heading-estimation-for-wide-area-augmented-reality-using-road-semantics-for-geo-referencing/
- Sunpass (Optica): https://opg.optica.org/ao/upcoming_pdf.cfm?id=450501 ; https://www.pubmed.gov/35201021/
- Patent Google, sluneční heading: https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/10032087
- Huang, Wang, Shi, Remote Sensing 2023: https://www.mdpi.com/2072-4292/15/15/3709
- Patent GNSS+VIO fusion: https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/10859713
- Iterative Path Reconstruction (arXiv 1906.00360): https://arxiv.org/abs/1906.00360
- Drift ARKit (arXiv 2608.21008): https://arxiv.org/pdf/2608.21008
- ARKit-CoreLocation: https://github.com/skhillon/ARKit-CoreLocation
- LocAR.js: https://github.com/ar-js-org/locar.js
- Apple ARGeoTrackingConfiguration: https://developer.apple.com/documentation/arkit/argeotrackingconfiguration
- Google ARCore Geospatial: https://developers.google.com/ar/develop/geospatial ; přesnost VPS: https://developers.google.com/ar/develop/unity-arf/geospatial/check-vps-availability ; GeospatialPose: https://developers.google.com/ar/reference/java/com/google/ar/core/GeospatialPose
- Google AI blog 2019: https://ai.googleblog.com/2019/02/using-global-localization-to-improve.html
- Apple Developer Forums, ARWorldMap venku: https://developer.apple.com/forums/thread/679047 , https://developer.apple.com/forums/thread/727342 , https://developer.apple.com/forums/thread/679735
- IPR Praha 3D model budov a mostů: https://geoportalpraha.cz/en/data-and-services/articles-and-projects/3d-model/3d-model-budovy-mosty ; open data: https://www.geoportalpraha.cz/en/data-and-services/open-data
- Uncertainty-aware AR (2013): https://link.springer.com/article/10.1186/2213-7459-1-2
- Fuzzy 3D nejistota: https://libmast.utm.my/Record/doaj.art-f2368cb0e55b4280a8265a3439f1b517
- TU Delft, nejistota podzemních sítí: https://repository.tudelft.nl/record/uuid:3d9c1a1d-149b-496b-bf77-2de73d919f48
- MR podzemní sítě, PFG 2024: https://link.springer.com/article/10.1007/s41064-024-00295-x
