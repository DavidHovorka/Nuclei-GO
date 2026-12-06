# Orientace iPadu zaměřením vzdálených bodů a Slunce (bez vstupu do lokality)

*Výzkumná poznámka z 4. 12. 2026 pro Swift + ARKit + RealityKit a iPad Pro Cellular (GPS + LiDAR, bez RTK). Cíl je azimut ≤ ~0,5° a poloha ≤ 0,5 m. Do plochy 100 × 100 m se nesmí vstoupit, proto se kalibruje z okraje.*

---

## 0. TL;DR (doporučení)

1. **Vzdálené body umožní levně určit azimut.** Bod se známými souřadnicemi ve vzdálenosti 500–2000 m (věž kostela jako trigonometrický bod ČÚZK, komín či stožár) dává chybu azimutu ~0,1–0,35°, i když vlastní polohu známe jen z GPS (3–5 m). Vzdálenost snižuje vliv nejistoty polohy.
2. **Vzdálené body neurčí polohu.** Chyba GPS 3–5 m by posunula celou mapu o 3–5 m. Pro polohu s přesností 0,5 m jsou potřeba **blízké body (50–200 m)** se známými souřadnicemi, například rohy budov z katastru (DKM, kód kvality 3: střední chyba 0,14 m) nebo DTM Praha. Pak lze metodou nejmenších čtverců vyřešit **protínání zpět** (resection) s neznámými E₀, N₀ a θ (posun a natočení AR světa vůči mapě).
3. **Slunce jako kompas funguje** a v literatuře dosahuje 0,5 ° bez kalibrace a < 0,1 ° s kalibrací (Sunpass). Azimut Slunce z času a polohy je přesný na tisíciny stupně a 3 m chyba GPS na něj nemá vliv. Problém je **Praha v prosinci**: Slunce je max. ~17,7 ° nad obzorem, často je zataženo a skrývá se za budovami. Je to bonus nebo kontrola, ne hlavní metoda.
4. **Implementace v ARKitu:** Nastavit `worldAlignment = .gravity` (ne `.gravityAndHeading`, která používá kompas), zmrazit snímek a umožnit přiblížení i označení cíle. Z `camera.intrinsics` a `camera.transform` získat paprsek, určit jeho horizontální AR azimut a spočítat `θ = az_geo − az_AR` kruhovým průměrem nebo Gauss-Newtonem. Návrh kódu je v kap. 6.
5. **Kombinace pro demo:** 2–3 vzdálené věže pro θ, 3–4 blízké rohy budov pro polohu, GPS jen jako slabý předpoklad (prior) a Slunce jako nezávislá kontrola azimutu, když svítí.

---

## 1. Rozpočet chyb: jak přesný je azimut z jednoho zaměření

Chyba azimutu má dvě hlavní složky (dál se skládají kvadraticky):

**(a) Chyba vlastní polohy** (GPS) promítnutá do směru k cíli: `δ_pos ≈ atan(σ_poloha / D)`. Nejhorší případ nastává, když chyba GPS míří kolmo na směr k cíli.

| Vzdálenost cíle D | GPS 3 m | GPS 5 m | poloha 0,5 m |
|---|---|---|---|
| 100 m | 1,72 ° | 2,86 ° | 0,29 ° |
| 200 m | 0,86 ° | 1,43 ° | 0,14 ° |
| 300 m | 0,57 ° | 0,95 ° | 0,10 ° |
| 500 m | 0,34 ° | 0,57 ° | 0,06 ° |
| 1000 m | 0,17 ° | 0,29 ° | 0,03 ° |
| 2000 m | 0,09 ° | 0,14 ° | 0,01 ° |

(Spočítáno: `atan(chyba/D)`.)

**(b) Chyba zaměření v kameře.** Kamera ARKitu na iPadu dává 1920 × 1440 px (WWDC22 uvádí downscale na 1920 × 1440). Ohnisková vzdálenost fx je u širokoúhlé kamery v tomto rozlišení přibližně 1450–1600 px, takže:

- HFOV ≈ 2·atan(960/fx) ≈ **62–67 °**
- jeden pixel ≈ **0,036–0,040 °**
- ruční ťuknutí na zmrazený a zvětšený snímek ±2–4 px ≈ **0,08–0,15 °**
- iPad Pro podporuje i 4K formát ARKitu (3840 × 2880), tam je pixel ~0,018 ° a ťuknutí ~0,05 °.
- fx neodhadovat, ale číst z `ARCamera.intrinsics` v každém snímku. Intrinsics se mezi formáty liší a mohou se drobně měnit i mezi snímky ([Apple forum](https://developer.apple.com/forums/thread/827789)).

**(c) Další chyby:**

- **Souřadnice cíle:** Trigonometrický bod má centimetrovou přesnost, tedy zanedbatelnou chybu. Roh budovy z OSM může chybovat o 1–5 m, což na 500 m odpovídá až 0,6°. OSM proto používat jen u velmi vzdálených cílů, nebo vůbec.
- **Zkreslení objektivu:** ARKit používá pinhole model. Zaměřovat co nejblíže **středu obrazu (cx, cy)**, kde je zkreslení nejmenší.
- **Náklon iPadu:** Nevadí, protože se z paprsku používá jen vodorovná složka a svislici určuje gravitace z IMU.
- **Drift yaw ARKitu:** Naměřený údaj jsem nenašel. Podle fór je drift znatelný hlavně po rychlých otočkách ([Apple forum](https://developer.apple.com/forums/thread/739065)). Po kalibraci proto znovu zaměřit jeden cíl jako kontrolu a s iPadem neotáčet zbytečně rychle.

**Celková chyba pro jeden cíl** (GPS 3 m, ťuknutí 0,1 °):

- D = 300 m → √(0,57² + 0,1²) ≈ **0,58 °**
- D = 1000 m → ≈ **0,2 °**
- D = 2000 m → ≈ **0,13 °**

**Kolik bodů a jak průměrovat:**

- Chyba GPS je pro všechny cíle **korelovaná**, protože sdílejí stejnou chybu stanoviska. Průměrování více cílů v podobném směru ji proto téměř nesníží. Cíle v **přibližně opačných směrech** (například severní věž a jižní komín) se ale mohou vzájemně vyrušit: boční posun stanoviska změní jejich směry opačně. Nejlepší jsou 3–4 cíle rozložené po obzoru.
- Šum ťuknutí (náhodný) klesá s √N. Každý cíl zaměřit 3–5× (opakované ťuknutí, případně z mírně jiného místa) a výsledek průměrovat.
- Průměrovat **kruhově**: `θ = atan2(Σ wᵢ sin θᵢ, Σ wᵢ cos θᵢ)` s vahou `wᵢ = 1/σᵢ²`, kde σᵢ² = (σ_GPS/Dᵢ)² + σ_tap². Odlehlá zaměření (> 3σ od mediánu) zahodit, typicky jde o záměnu věže.
- Pokud řešíme i polohu (kap. 2), korelace zmizí, protože poloha stanoviska je mezi neznámými.

---

## 2. Poloha: protínání zpět (resection) a proč potřebujeme blízké body

Pokud neznáme natočení θ ani posun (E₀, N₀) AR světa vůči mapě, jde o klasické protínání zpět (Snellius–Pothenot, v geodézii „volné stanovisko“). Každé zaměření poskytne jednu rovnici:

```
atan2(E_i − E_cam,i , N_i − N_cam,i) = az_AR,i + θ
kde (E_cam,i, N_cam,i) = R(θ)·(x_i, f_i) + (E₀, N₀)    // poloha kamery v AR → mapa
```

- Tři neznámé → minimum 3 zaměření, ideálně 5–8 a nejmenší čtverce (Gauss–Newton, 3 × 3 normální matice).
- Výhoda ARKitu: zaměření **nemusí být z jednoho místa**. Můžeme jít podél okraje plochy (třeba 50 m) a ARKit přesně zná vzájemnou polohu stanovisek. Je to protínání zpět i vpřed zároveň, a tím se zlepší geometrie.
- **Přesnost polohy** ≈ D · σ_úhel / (geometrický faktor). Pro σ = 0,1–0,15 ° (1,7–2,6 mrad):

| Vzdálenost cílů | chyba polohy (dobrá geometrie) |
|---|---|
| 50 m | ~0,1 m |
| 100 m | ~0,2–0,3 m |
| 300 m | ~0,5–0,8 m |
| 1000 m | ~2–3 m (nepomůže, horší než GPS) |

→ **Pro polohu s přesností 0,5 m potřebujeme nejméně 3 cíle do ~150 m, rozmístěné v různých směrech** (úhly mezi nimi 40–140 °). Pozor na „nebezpečnou kružnici“: pokud stanovisko leží na kružnici procházející třemi cíli, úloha je singulární. Lze to odhalit kontrolou podmíněnosti normální matice.
- GPS (průměr přes 1–2 min, σ 3–5 m) přidat jako slabý prior, aby řešení nekonvergovalo do nesmyslu.
- Vzdálené věže pak hlavně „drží“ θ a blízké rohy polohu. V jednom vyrovnání se to sejde samo, stačí dobře zvolit váhy.

**Alternativa nebo doplněk: LiDAR do 5 m.** Roh budovy na okraji plochy, ke kterému dojdeme, se dá změřit raycastem na LiDAR mesh s přesností cm. To je bod se známou polohou v AR i na mapě a přímo dá posun. Dva takové body 30+ m od sebe dají i azimut: atan(0,05/30) ≈ 0,1 °.

---

## 3. Existující aplikace a práce

| Aplikace / práce | Co dělá | Přesnost / poznámky |
|---|---|---|
| **Theodolite / Theodolite HD** (Hunter Research & Technology) | AR „teodolit“ pro iOS. Jako referenci azimutu umí použít Slunce, Měsíc, Polárku, vrcholy hor nebo libovolný landmark. Má kalibraci nuly náklonu proti vodorovné referenci. | Výrobce číslo pro landmark referenci neuvádí. Bez reference je azimut tak dobrý jako kompas iOS (tj. špatný). Manuál varuje, že kalibrace náklonu vyžaduje referenci < 0,1 °. [Manuál](https://hunter.pairsite.com/mobile/theodolite/help/latest.html), [App Store HD](https://apps.apple.com/us/app/id425456242) |
| **PeakVisor** | Automaticky srovná panorama hor s terénním modelem a tím opraví bias kompasu (který podle nich ujíždí o ~10 °). | Uvádějí přesnost „několik pixelů“, často < 1 ° (tvrzení výrobce). [PeakVisor – Most Precise Compass](https://peakvisor.com/en/news/most-precise-compass.html) |
| **PeakFinder** | Ruční posunutí panoramatu na skutečné vrcholy, tedy stejný princip ručně. | Nezávislé číslo jsem nenašel. |
| **Sunpass** (Andreoli et al., *Appl. Opt.* 61(6), 2022) | Z chytrého telefonu dělá sluneční kompas: kamera zaměří Slunce, akcelerometr dá vertikálu a azimut Slunce se dopočítá z času a polohy. | **0,5 °** typicky (omezení: aberace kamery, nesouosost akcelerometru a čipu). S kalibrací a mechanickým přípravkem **< 0,06 °** na jedno měření a **0,03 °** při průměru z 8. [PubMed 35201021](https://www.pubmed.gov/35201021/), [Optica](https://opg.optica.org/ao/upcoming_pdf.cfm?id=450501) |
| **LocationScoutCam – solar compass** | iOS aplikace se slunečním kompasem. | [App Store](https://apps.apple.com/us/app/-/id6475185413) |
| Patent US 8694051 „Orientation sensor calibration“ | Kalibrace orientačních senzorů telefonu: z obrazu kamery změří azimut a elevaci Slunce, porovná je s almanachem a odfiltruje odlehlé hodnoty. | Přesně náš princip. [USPTO](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8694051) |
| **ARKit ARGeoTrackingConfiguration** | Apple vizuálně lokalizuje proti svým Look Around datům a dává polohu i azimut. | Funguje jen ve vybraných metropolích. Prahu jsem v seznamu nenašel, ověřit za běhu přes `ARGeoTrackingConfiguration.checkAvailability(at:)`. [Docs](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration) |

Společné poučení: přesné metody **obcházejí magnetometr** a odvozují azimut od vizuální reference se známou geometrií. Hlavními problémy jsou nesouosost kamery a IMU (ARKit ji řeší VIO, jehož kamera a IMU jsou z výroby kalibrované), zkreslení při okraji obrazu a správná identifikace cíle.

---

## 4. Slunce jako kompas

**Teoretické předpoklady:**

- Azimut Slunce z UTC času a polohy (NOAA / NREL SPA algoritmus) je přesný na ~0,0003 ° ([NREL SPA](https://midcdmz.nrel.gov/spa/)). Chyba polohy 3 m nehraje roli, protože Slunce je nekonečně daleko.
- Časová citlivost: azimut se mění ~0,2–0,25 °/min, takže časová značka snímku (`ARFrame.timestamp` → převod na UTC) na 1 s stačí.
- Refrakce mění jen výšku Slunce, azimut ne. V azimutu tedy nevadí ani nízké prosincové Slunce.
- Slunce má úhlový průměr 0,53 °, tj. ~14 px při 1920 px. Těžiště disku dává subpixelovou přesnost.

**Praktické použití kamery iPadu:**

- Při automatické expozici je Slunce **přeexponovaný kruh s bloomem a odlesky** (lens flare). Těžiště saturovaného blobu je obvykle symetrické, takže chyba bývá ~1–3 px ≈ 0,05–0,1 °. Odlesky ale bývají na protilehlé straně od středu obrazu, takže je potřeba filtrovat jen největší souvislý blob a Slunce mít **blízko středu obrazu**.
- **Snížení expozice:** ARKit dovolí přes `ARWorldTrackingConfiguration.configurableCaptureDeviceForPrimaryCamera` zamknout zařízení a nastavit expozici a ISO. Apple ale varuje, že to může zhoršit tracking ([Apple forum](https://developer.apple.com/forums/thread/766844)). Varianta: na ~1 s nastavit minimální expozici, vyfotit a vrátit auto. IMU krátký výpadek vizuálního trackingu přemostí.
- **ND filtr** (svářečské sklo č. 10+, sluneční fólie) před objektivem dá krásný ostrý disk, ale ARKit pak nevidí scénu a tracking se zastaví. Dá se jen na okamžik zaměření, a tím vzniká riziko skoku v yaw. Nedoporučuji.
- Bezpečnost: displej oči nechrání, ale díváme se na obrazovku, ne do Slunce. Senzor krátké expozice vydrží.
- **Praha v prosinci:** V poledne je výška Slunce ≈ 90 − 50,08 − 22,2 ≈ **17,7 °**; vychází kolem 7:45 a zapadá kolem 16:00. Budovy ho na brownfieldu často zakryjí a prosinec bývá v Praze zatažený (cca 40–50 h slunečního svitu za měsíc). Pro demo na něj nelze spoléhat.
- Alternativa v noci: **Měsíc** (efemeridy stejně přesné, paralaxa ~1 °, kterou je nutné započítat, tj. topocentrická poloha).

**Doporučení:** Pokud zbude čas, přidat Slunce jako doplňkový zdroj θ s automatickou detekcí blobu. Hlavním zdrojem mají být landmarky.

---

## 5. Kde vzít souřadnice orientačních bodů v Praze (zdarma)

| Zdroj | Co obsahuje | Přesnost | Formát / přístup |
|---|---|---|---|
| **ČÚZK – Databáze bodových polí** (trigonometrické body TB, zhušťovací body ZhB) | > 69 000 TB a ZhB + 29 000 přidružených bodů. Řada TB v Praze jsou **věže kostelů** (makovice, kříž, střed báně), tedy ideální vzdálené cíle. Geodetický údaj (PDF) říká, který bod přesně je zaměřen. 37 TB v Praze má navíc souřadnice ETRS89 (2009, CZEPOS). | cm v S-JTSK (relativní přesnost sousedních bodů ~1,5 cm podle literatury) | Geoportál ČÚZK → Data → Bodová pole. WMS (prohlížení) a **WFS (stahování)** zdarma, geodetické údaje jako PDF. S-JTSK (EPSG:5514), výšky Bpv. [Info o geodetických základech](https://cuzk.gov.cz/Uvod/Produkty-a-sluzby/Zememerictvi/Informace-o-geodetickych-zakladech.aspx), [ETRS89 v Praze](https://www.cuzk.gov.cz/Zememerictvi/Geodeticke-zaklady-na-uzemi-CR/GNSS/Zhusteni-bodu-se-souradnicemi-ETRS89.aspx) |
| **ČÚZK – katastrální mapa (DKM)** | Lomové body hranic a obvody budov. | Body s **kódem kvality 3: střední souřadnicová chyba 0,14 m** (vyhláška 357/2013 Sb.), horší kódy až 2,83 m. Kód je u každého bodu. | WFS / výměnný formát, S-JTSK. [Metodická pomůcka ČÚZK](https://cuzk.gov.cz/Zememerictvi/Zememericke-cinnosti/Metodicke-pomucky-v-oboru-zememerictvi-a-katastru/2407273922_Metodicka-pomucka_aplikace-KatV-k-SOBR.aspx) |
| **IPR Praha – Geoportál Praha** | 3D model > 200 000 budov a mostů (LoD 2–3), Digitální technická mapa Prahy (polohopis budov). | 3D model: oficiální tabulku přesnosti jsem nenašel. Střechy a věže z leteckého skenování (ČÚZK: ~10 cm výšková přesnost). DTM: cm až dm. | Open data (Geoportál Praha), S-JTSK. [3D data Prahy](https://geoportalpraha.cz/en/data-and-services/articles-and-projects/3D-model), [budovy a mosty](https://geoportalpraha.cz/en/data-and-services/articles-and-projects/3d-model/3d-model-budovy-mosty) |
| **ZABAGED** (ČÚZK) | Komíny, stožáry, věže jako bodové prvky. | Řádově 1 m ([technická zpráva 2019](https://geoportal.cuzk.gov.cz/Dokumenty/Technicka_zprava_Zhodnoceni_polohove_presnosti_ZABAGED_2019.pdf)) | WFS, S-JTSK |
| **OSM** | `man_made=tower/chimney/mast`, `building=church`. | 1–5 m, závisí na mapovateli. Použitelné jen pro cíle > 1 km, a i tam radši ověřit proti ČÚZK. | WGS84, Overpass API |

### Souřadnicové systémy – pozor na konvergenci!

- **S-JTSK / Křovák (EPSG:5514):** Osy mřížky **neukazují na sever**. V Praze je meridiánová konvergence **≈ 7,8 °** (vlastní výpočet Křovákových rovnic pro 50,08° N, 14,42° E). Směrník ze souřadnic S-JTSK se proto od zeměpisného azimutu liší asi o 8°. Rozdíl je třeba opravit, případně raději vše počítat v **lokální ENU rovině**.
- **UTM 33N (ETRS89 EPSG:3045 / WGS84 EPSG:32633):** konvergence v Praze ≈ **−0,44 °**, tj. (λ − 15°)·sin φ. I to je na náš cíl 0,5 ° moc, takže ji opravit nebo použít ENU.
- **Doporučení:** Převést všechny souřadnice (landmarky, stanovisko i data mapy záření) **stejnou transformací** do ETRS89/WGS84 a následně do lokálního ENU s počátkem v rohu plochy. Na 2 km je zakřivení Země zanedbatelné: výškový rozdíl je ~0,3 m, vodorovný žádný.
- Transformace S-JTSK → ETRS89: obecná 7-parametrová (EPSG) má chybu ~1 m, s **opravnou tabulkou ČÚZK** (grid, v PROJ jako `cz_cuzk_*` / NTv2) jde o cm. Pro azimut stačí, aby landmarky i mapa šly **stejnou** transformací, protože společný posun se v relativním azimutu odečte. Mapa záření je ale z GPS v WGS84, takže pro absolutní polohu na 0,5 m použít přesnou gridovou transformaci (`pyproj` s `network=True`). Data se dají předpočítat na počítači a do aplikace nahrát už v ENU.

---

## 6. Implementace v ARKit (hrubý návrh)

### Postup UX

1. Session: `ARWorldTrackingConfiguration`, `worldAlignment = .gravity` (Y nahoru, yaw libovolný, kompas se nepoužije), na iPadu Pro ideálně 4K video formát.
2. Uživatel stojí na okraji a vybere landmark ze seznamu. Aplikace podle GPS a kompasu ukáže přibližný směr (šipka ±20 °), aby se věže nezaměnily.
3. Tlačítko „Zaměřit“ **zmrazí** aktuální `ARFrame` (uloží `capturedImage`, `camera.intrinsics`, `camera.transform`, `timestamp`). Uživatel snímek zvětší pinchem (4–8×) a ťukne přesně na makovici / roh / Slunce.
4. Výpočet paprsku → AR azimut → θᵢ (případně vstup do resection). Zobrazit residua, odlehlá zaměření červeně.
5. Po 3+ zaměřeních vyrovnání → transformace `mapa(ENU) → AR svět`. Kontrola: overlay obrysu budov / landmarků se musí krýt se skutečností.

### Swift – paprsek z pixelu a azimut

```swift
import ARKit
import simd

/// Pixel (u,v) v souřadnicích capturedImage (landscape, bez ořezu displeje!)
/// → jednotkový směr ve světových souřadnicích ARKitu.
func worldRay(pixel: CGPoint, camera: ARCamera) -> simd_float3 {
    let K = camera.intrinsics            // fx = K[0][0], fy = K[1][1], cx = K[2][0], cy = K[2][1]
    let x =  (Float(pixel.x) - K[2][0]) / K[0][0]
    let y = -(Float(pixel.y) - K[2][1]) / K[1][1]   // obraz: y dolů; kamera ARKit: +Y nahoru
    let dirCam = simd_normalize(simd_float3(x, y, -1)) // kamera se dívá podél −Z
    let R = simd_float3x3(columns: (
        simd_make_float3(camera.transform.columns.0),
        simd_make_float3(camera.transform.columns.1),
        simd_make_float3(camera.transform.columns.2)))
    return simd_normalize(R * dirCam)
}

/// Horizontální „AR azimut“: úhel od −Z ve směru hodinových ručiček (při pohledu shora, Y nahoru).
/// Konvence je stejná jako u kompasu (sever → východ).
func arAzimuth(_ d: simd_float3) -> Double {
    atan2(Double(d.x), Double(-d.z))              // radiány
}

/// Zeměpisný azimut z ENU souřadnic stanoviska a cíle.
func geoAzimuth(from s: SIMD2<Double>, to t: SIMD2<Double>) -> Double {
    atan2(t.x - s.x, t.y - s.y)                    // (E, N) → azimut od severu
}
```

**Pozor na ťuknutí na obrazovce:** `ARView` ukazuje capturedImage **oříznutý a otočený** (aspect-fill + orientace UI). Bod z view je nutné převést do souřadnic obrazu přes `frame.displayTransform(for:viewportSize:).inverted()` (normalizované souřadnice) × rozměr obrazu. Druhá možnost je použít `arView.ray(through:)`, který vrací světový paprsek přímo (jednodušší, ale funguje jen nad živým pohledem, ne nad zmrazeným snímkem). Při vlastním zoomu na zmrazeném snímku je čistší kreslit přímo capturedImage a pracovat v jeho pixelech.

### Jen azimut (stanovisko z GPS): vážený kruhový průměr

```swift
struct Sighting { let camPosAR: simd_float3; let azAR: Double; let target: SIMD2<Double>; let sigma: Double }

/// stationENU = GPS poloha kamery v ENU (průměr z ~60 s). Vrací θ: geoAz = azAR + θ
func solveYaw(_ s: [Sighting], stationENU: SIMD2<Double>) -> Double {
    var sx = 0.0, cx = 0.0
    for o in s {
        let th = geoAzimuth(from: stationENU, to: o.target) - o.azAR
        let w = 1 / (o.sigma * o.sigma)
        sx += w * sin(th); cx += w * cos(th)
    }
    return atan2(sx, cx)
}
```

### Plná resection (θ, E₀, N₀) – Gauss–Newton

```swift
/// AR (x, z) → ENU: E = E0 + x cosθ + f sinθ,  N = N0 − x sinθ + f cosθ,  kde f = −z
func arToENU(_ p: simd_float3, _ th: Double, _ E0: Double, _ N0: Double) -> SIMD2<Double> {
    let x = Double(p.x), f = -Double(p.z)
    return SIMD2(E0 + x*cos(th) + f*sin(th), N0 - x*sin(th) + f*cos(th))
}

func wrap(_ a: Double) -> Double { atan2(sin(a), cos(a)) }

/// Neznámé q = (θ, E0, N0). Pozorování: azimut k cíli = azAR + θ.
/// gpsPrior: dvojice (AR poloha, GPS ENU, σ≈4 m) jako slabé pseudo-pozorování.
func resection(_ obs: [Sighting], prior q0: SIMD3<Double>,
               gps: [(ar: simd_float3, enu: SIMD2<Double>, sigma: Double)]) -> SIMD3<Double> {
    var q = q0
    for _ in 0..<10 {
        var H = simd_double3x3(0), g = SIMD3<Double>(0,0,0)
        func add(_ J: SIMD3<Double>, _ r: Double, _ w: Double) {
            H += w * simd_double3x3(rows: [J * J.x, J * J.y, J * J.z]); g += w * r * J
        }
        for o in obs {
            let c = arToENU(o.camPosAR, q.x, q.y, q.z)
            let dE = o.target.x - c.x, dN = o.target.y - c.y, d2 = dE*dE + dN*dN
            let r = wrap(atan2(dE, dN) - (o.azAR + q.x))            // residuum
            // derivace predikce (atan2 − θ) podle q – numericky je to jednodušší a dost přesné:
            let J = numericJacobian(o, q)                             // 3 složky
            add(J, r, 1 / (o.sigma * o.sigma)); _ = d2
        }
        for p in gps {                                                // prior na polohu
            let c = arToENU(p.ar, q.x, q.y, q.z)
            let w = 1 / (p.sigma * p.sigma)
            add(numericJacobianPos(p.ar, q, axis: 0), p.enu.x - c.x, w)
            add(numericJacobianPos(p.ar, q, axis: 1), p.enu.y - c.y, w)
        }
        let dq = H.inverse * g; q += dq
        if simd_length(dq) < 1e-6 { break }
    }
    return q   // kovariance ≈ H.inverse → zobrazit σθ, σE, σN uživateli
}
```

(`numericJacobian` = konečné diference ε = 1e-6 rad / 1e-3 m. Celé je to 3 × 3, takže výkon nehraje roli. Startovní θ vzít ze `solveYaw` a E₀, N₀ z GPS.)

### Aplikace výsledku v RealityKitu

```swift
// Mapu záření (v ENU, metry) dát pod jednu kotvu/entitu a té nastavit inverzní transformaci ENU → AR:
// AR = R(−θ)·(ENU − (E0,N0)), osy: ENU E → AR +x, ENU N → AR −z, výška U → AR +y
let anchor = AnchorEntity(world: .zero)
let rot = simd_quatf(angle: Float(q.x), axis: [0, 1, 0])   // znaménko ověřit na testovacím bodě!
mapEntity.orientation = rot
mapEntity.position = rot.act(SIMD3<Float>(Float(-q.y), 0, Float(q.z)))   // (−E0, 0, +N0) v AR osách
anchor.addChild(mapEntity)
```

(Znaménka a pořadí rotace a posunu je nutné ověřit jednotkovým testem. Nejlepší test: vložit 3D značku na souřadnice zaměřeného landmarku a zkontrolovat, že sedí na věž.)

---

## 7. Rizika a známé problémy

- **Záměna cíle** (jiná věž nebo roh) způsobí hrubou chybu. Pomůže náhledová šipka z GPS a kompasu a kontrola reziduí.
- **Viditelnost:** na brownfieldu musí být vidět aspoň 2 vzdálené cíle v rozumně různých směrech. Před demem projít a vybrat cíle (pomůže Geoportál ČÚZK s vrstvou TB).
- **Drift ARKitu po kalibraci:** Pravidelně nebo před každou ukázkou znovu zaměřit jeden cíl jako kontrolní směr. Při odchylce > 0,3° kalibraci zopakovat. Po chůzi delší než 100 m roste i polohový drift. Literatura uvádí řádově decimetry při návratu na místo; pro iPhone 11 naměřila 25 cm ([NSF PAR](https://par.nsf.gov/servlets/purl/10358173)).
- **GPS iPadu** může mít v zástavbě kvůli multipathu chybu i 10 m. Použít ho proto jen jako slabý prior a polohu určit hlavně z blízkých bodů.
- **Mapa záření** má vlastní chybu polohy GPS z průzkumu, pokud nebyl použit RTK. Přesnější orientace iPadu nezlepší přesnost těchto dat. U simulovaného brownfieldu to nevadí, protože data jsou rigidně posunutá, ale README má toto omezení uvést.
- **Vlastní měření:** Ověřit v terénu všechna čísla převodu pixelů na stupně. Zaměřit dvě známé věže a porovnat úhel mezi nimi s úhlem vypočteným ze souřadnic ČÚZK. Jde o nezávislý test bez GPS.

---

## Zdroje

- Theodolite – uživatelský manuál: https://hunter.pairsite.com/mobile/theodolite/help/latest.html ; App Store: https://apps.apple.com/app/id339393884 , Theodolite HD https://apps.apple.com/us/app/id425456242 ; recenze: https://www.macobserver.com/tmo/review/theodolite_app_for_ios_is_breathtaking
- PeakVisor – Most Precise Compass: https://peakvisor.com/en/news/most-precise-compass.html
- Andreoli et al., *Converting a smartphone into an accurate solar compass*, Appl. Opt. 61(6) 1398–1402 (2022): https://www.pubmed.gov/35201021/ , https://opg.optica.org/ao/upcoming_pdf.cfm?id=450501
- LocationScoutCam – solar compass: https://apps.apple.com/us/app/-/id6475185413
- US 8694051 Orientation sensor calibration: https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8694051
- NREL Solar Position Algorithm: https://midcdmz.nrel.gov/spa/
- Apple WWDC22 – ARKit 6 (1920×1440, 4K formát): https://developer.apple.com/videos/play/wwdc2022/10126
- ARCamera.intrinsics: https://developer.apple.com/documentation/arkit/arcamera/intrinsics ; změny intrinsics: https://developer.apple.com/forums/thread/827789
- ARKit nastavení kamery (expozice, varování k trackingu): https://developer.apple.com/forums/thread/766844 ; https://developer.apple.com/documentation/arkit/arconfiguration
- Drift heading v ARKitu: https://developer.apple.com/forums/thread/739065 ; https://developer.apple.com/forums/thread/827240
- ARGeoTrackingConfiguration: https://developer.apple.com/documentation/arkit/argeotrackingconfiguration
- Drift ARKit/ARCore (měření): https://par.nsf.gov/servlets/purl/10358173
- ČÚZK – Informace o geodetických základech (DB bodových polí, WMS/WFS): https://cuzk.gov.cz/Uvod/Produkty-a-sluzby/Zememerictvi/Informace-o-geodetickych-zakladech.aspx
- ČÚZK – Zhuštění bodů ETRS89 (Praha 2009): https://www.cuzk.gov.cz/Zememerictvi/Geodeticke-zaklady-na-uzemi-CR/GNSS/Zhusteni-bodu-se-souradnicemi-ETRS89.aspx
- ČÚZK – poskytnutí údajů o bodech bodových polí: https://portal.gov.cz/sluzby-vs/poskytnuti-udaju-o-bodech-bodovych-poli-S2447
- ČÚZK – kód kvality, 0,14 m: https://cuzk.gov.cz/Zememerictvi/Zememericke-cinnosti/Metodicke-pomucky-v-oboru-zememerictvi-a-katastru/2407273922_Metodicka-pomucka_aplikace-KatV-k-SOBR.aspx ; https://cuzk.gov.cz/getattachment/7de610c0-8550-47ad-b340-0c18cdf41599/Presnost-geometrickeho-a-polohoveho-urceni-pozemku.aspx
- ZABAGED přesnost (2019): https://geoportal.cuzk.gov.cz/Dokumenty/Technicka_zprava_Zhodnoceni_polohove_presnosti_ZABAGED_2019.pdf
- Geoportál Praha – 3D data: https://geoportalpraha.cz/en/data-and-services/articles-and-projects/3D-model ; budovy a mosty: https://geoportalpraha.cz/en/data-and-services/articles-and-projects/3d-model/3d-model-budovy-mosty
- Křovákovo zobrazení: https://en.wikipedia.org/wiki/K%C5%99ov%C3%A1k%27s_projection ; https://is.muni.cz/el/sci/jaro2024/Z8106/um/11_Krovakovo_zobrazeni.pdf

*Vlastní výpočty (tabulka chyb, HFOV / px, konvergence S-JTSK 7,8 ° a UTM −0,44 ° pro Prahu) jsou v tomto dokumentu. Konvergenci S-JTSK doporučuji ověřit v PROJ (`pyproj.Proj("EPSG:5514").get_factors(14.42, 50.08).meridian_convergence`), protože jsem ji počítal vlastní implementací Křovákových rovnic.*
