# Kalibrace orientace iPadu z okraje plochy (bez vstupu do lokality)

*Výzkumná poznámka, 4. 12. 2026. Úloha 4 „Ukažte mi hotspoty!“, iPad AR (ARKit + RealityKit, iPad Pro Cellular, GPS + LiDAR, bez RTK). Cíl: azimut ≤ ~0,5°, poloha ≤ 0,5 m. Do plochy 100 × 100 m nesmíme vstoupit, dokud aplikace neukáže bezpečnou trasu. Lokalita je v Praze, plocha může sousedit s ulicí.*

> Pozn.: Text vznikl s pomocí AI (výzkumný subagent Claude). Výpočty chyb jsou vlastní odhady z jednoduché geometrie a čísla jsou vždy uvedena s předpoklady. Co se nepodařilo ověřit ze zdroje, je výslovně označeno.

---

## 0. TL;DR

| Metoda | Co je potřeba | Odhad chyby azimutu | Splní 0,5°? |
|---|---|---|---|
| Kompas iPadu | nic | 10–20° | ne |
| **Zaměření na vzdálený známý bod** (věž, komín, roh budovy 300–1000 m daleko) ze známého stanoviště | 1 bod na chodníku se souřadnicí z ortofota/katastru + 1 vzdálený cíl se souřadnicí | **~0,05–0,1°** (geometrie). Reálně limituje ruční zamíření a drift ARKitu, takže **~0,1–0,3°** | **ano, nejlepší poměr cena/výkon** |
| **2 kontrolní body na okraji**, souřadnice z katastru (kód kvality 3) nebo ortofota, základna 100 m | ortofoto/katastr + chůze 100 m po chodníku | 0,1–0,25° (body) + drift VIO na 100 m (~0,3–0,6°) | **ano, ale jen hraničně**. Lepší s kontrolou návratem nebo s body na dvou stranách |
| 2 body s GPS průměrováním (bez mapy) | jen GPS | 1–2,5° | ne |
| Azimut z chůze (fit trajektorie VIO ↔ GPS), 100 m rovně | jen GPS + chůze | ~0,6–2° | ne |
| Totéž, 300–400 m (obejít plochu) | chůze kolem plochy | ~0,3–1° | jen někdy, lze použít jako kontrolu |
| ARCore Geospatial (VPS ze Street View), iOS SDK | Google Cloud API klíč, síť, ulice s budovami | hlásí `yawAccuracy` (68 %). Typicky jednotky stupňů, ověřené číslo nemáme | asi ne jako finální krok, dobrý jako 2. hrubý krok |
| Apple ARGeoTracking (Look Around) | Praha pravděpodobně pokryta, ověřit `checkAvailability(at:)` | Apple nepublikuje čísla, jen `low/medium/high` | neznámé, vyzkoušet |

**Doporučení:** Postupovat iterativně: hrubě → přesně z okraje → kontrola. Finální přesnost nedají GPS ani VPS, ale **geodetické body z map ČÚZK** (roh plotu, sloup, poklop, roh budovy) a **zaměření na vzdálený orientační bod**. Do plochy se kvůli kalibraci vstupovat nemusí vůbec.

---

## 1. Kalibrační body mimo plochu

### 1.1 Odkud vzít souřadnice bodů

- **Katastrální mapa (ČÚZK), body s kódem kvality 3:** střední souřadnicová chyba **0,14 m**, mezní chyba 0,39 m ([ČÚZK – Přesnost geometrického a polohového určení pozemku](https://cuzk.gov.cz/getattachment/7de610c0-8550-47ad-b340-0c18cdf41599/Presnost-geometrickeho-a-polohoveho-urceni-pozemku.aspx)). Starší body mají kódy 4–8, kód 8 má chybu až 1,0 m (střední) a 2,83 m (mezní) ([ČÚZK – Tolerance hraničních bodů](https://cuzk.gov.cz/getattachment/df8a3618-7d3f-46b6-94c3-5d10702b77a0/Tolerance-hranicnich-bodu-a-vymery-parcely-po-slouceni.aspx)). **U každého bodu je nutné zkontrolovat kód kvality.** Lomové body plotů a hranic parcel podél ulice bývají v Praze zaměřené přímo v terénu.
- **Ortofoto ČR:** od roku 2021 má rozlišení **12,5 cm/pixel** ([ČÚZK výroční zpráva 2021](https://cuzk.gov.cz/getattachment/8364269b-962a-4abe-8305-f7cfbc31c1c5/Vyrocni-zprava-dle-zakona-c-106-1999-Sb.za-rok-2021.aspx)). Starší údaj ČÚZK uvádí RMSE 0,25 m vodorovně ([prezentace Šíma](https://cuzk.gov.cz/O-resortu/Nemoforum/Akce-Nemofora/Seminare/Digitalni-mapa-verejne-s/12-Sima.aspx)). Aktuální čísla jsou v [technické zprávě Ortofoto ČR](https://geoportal.cuzk.gov.cz/Dokumenty/TZ_Ortofoto_CR.pdf) (str. 16, přílohy); nepodařilo se je vytáhnout. Pracovní odhad včetně chyby identifikace bodu na snímku je **σ ≈ 0,3 m**. Body brát **na zemi** (poklop, roh obrubníku, patka sloupu). Střechy a vršky sloupů jsou na ortofotu posunuté.
- **Pozor na souřadnicové systémy:** ČÚZK publikuje data v S-JTSK (EPSG:5514), iPad a GPS pracují ve WGS84. Převod na úrovni desítek cm je potřeba dělat správně (např. pyproj s gridem, nebo vše počítat lokálně v S-JTSK či UTM 33N). Chyba převodu může sama způsobit ~1 m.
- **GPS průměrování:** 5–10 min na bodě dá u spotřebitelského GPS typicky jen ~1–2 m. Multipath u budov je korelovaný a průměrováním nezmizí. Na azimut to nestačí (viz tabulka níže).

### 1.2 Přesnost azimutu ze základny dvou bodů

Pro základnu délky L a nezávislou chybu σ každého bodu (kolmo k základně) platí

  σ_θ ≈ √2 · σ / L  [rad]

| σ bodu | L = 50 m | L = 100 m |
|---|---|---|
| 0,14 m (katastr KK3) | 0,23° | **0,11°** |
| 0,3 m (ortofoto) | 0,49° | **0,24°** |
| 1,5 m (GPS průměr) | 2,4° | 1,2° |

**Navíc** se přičítá chyba ARKitu mezi oběma body. Uživatel přejde 100 m a VIO (visual-inertial odometrie) mezitím driftuje. Pro ARKit outdoor nemáme spolehlivé % na vzdálenost. Benchmark iPhone 12 Pro uvádí relativní chybu ~0,02 m/s a ARKit byl nejstabilnější z testovaných systémů ([Sensors 2022, PMC9785098](https://pmc.ncbi.nlm.nih.gov/articles/PMC9785098); [arXiv 2207.06780](https://arxiv.org/pdf/2207.06780)). Běžný praktický odhad je 0,5–1 % ujeté vzdálenosti. **1 % na 100 m = 1 m bočně ≈ 0,57°**, což je stejný řád jako cílová přesnost. Jak to zmírnit:
- Vrátit se k bodu 1 a změřit, kam ho ARKit „posunul“ (uzávěr smyčky). Je-li uzávěr > 0,3 m, kalibraci zopakovat nebo chybu rozdělit lineárně.
- Chodit pomalu, kamerou mířit na texturované okolí (fasády, ne prázdnou silnici), nezakrývat LiDAR.
- Pozn.: na fóru Apple se objevily hlášky o regresi driftu na LiDAR zařízeních v iOS 26.4+, údajně později opravené ([Apple Dev Forums 827240](https://developer.apple.com/forums/thread/827240)). Je potřeba otestovat na naší verzi iOS.

### 1.3 Extrapolace do vzdáleného rohu

Bod ve vzdálenosti d od kalibračního počátku má boční chybu d·σ_θ:

| σ_θ | d = 50 m | d = 100 m | d = 141 m (protější roh) |
|---|---|---|---|
| 0,11° | 0,10 m | 0,19 m | 0,27 m |
| 0,24° | 0,21 m | 0,42 m | 0,59 m |
| 0,5° | 0,44 m | 0,87 m | 1,23 m |
| 1° | 0,87 m | 1,75 m | 2,46 m |
| 15° (kompas) | 13 m | 26 m | 37 m |

Celková chyba ≈ √(σ_počátku² + (d·σ_θ)² + drift(d)²).

- **Body na jedné straně (podél ulice):** u protějšího rohu jde o *extrapolaci* a chyba roste s d. S ortofotem (0,24°) vychází v rohu ~0,6 m + σ počátku → **~0,7 m**. Pro cíl 0,5 m je to hraniční.
- **Body na dvou stranách (obejít plochu zvenku), ideálně po úhlopříčce:** základna ~141 m a plocha leží *mezi* body, takže jde o *interpolaci*. Nejvzdálenější místo je od nejbližšího bodu ~70 m a chyba se zhruba **půlí**. Navíc je základna delší.
- **3–4 body (rohy plochy zvenku):** vyrovnání metodou nejmenších čtverců (2D rigidní transformace: posun x, y, rotace, případně měřítko). Vyrovnání dává **reziduum**, tedy kontrolu chyby. Hrubá chyba (špatně identifikovaný bod, špatný převod souřadnic) se bez nadbytečného bodu nepozná. **Minimálně 3 body, i kdyby jen na dvou stranách.**

### 1.4 Nejsilnější varianta: zaměření na vzdálený bod („orientace na cíl“)

Klasický geodetický postup: stojím na známém bodě S a zaměřím známý vzdálený cíl T. Azimut je pak atan2(T−S) a chyba se dělí *velkou* vzdáleností D:

  σ_θ ≈ √(σ_S² + σ_T²) / D

- σ = 0,3 m na obou bodech a D = 500 m → **0,05°**.
- Cíl je potřeba ostrý a svislý: hrana budovy, kostelní věž, komín, stožár. V Praze z většiny míst vidíme např. Žižkovský vysílač, věže kostelů nebo komíny. Souřadnice vezmeme z ortofota (pata objektu) nebo ze ZABAGED.
- Zamíření kamerou iPadu: zhruba 1920 px na ~60–70° zorného pole ≈ 0,03–0,04°/px. Při zoomu v UI (výřez s nitkovým křížem) je chyba zamíření pod 0,1°.
- **Nevyžaduje chůzi**, takže odpadá drift VIO na 100 m. ARKit drží yaw stabilně řádově minuty.
- Implementace: v AR režimu zobrazit kříž ve středu obrazu → uživatel namíří na cíl → uložit směr paprsku kamery v souřadnicích ARKitu (yaw) a porovnat ho s geografickým azimutem S→T → rotační offset. Zopakovat na 2–3 cíle v různých směrech a výsledky zprůměrovat. Rozptyl mezi cíli je současně kontrolou kvality.
- Je potřeba počítat s **meridiánovou konvergencí** S-JTSK (v Praze ~ −7° vůči zeměpisnému severu) a s tím, že ARKit (`.gravityAndHeading`) pracuje se zeměpisným severem. Nejbezpečnější je počítat vše v jednom systému: azimut S→T rovnou v S-JTSK, nebo převést oba body do WGS84 a počítat geodetický azimut.

---

## 2. Azimut z chůze (VIO trajektorie vs. GPS trajektorie)

### Princip
Během chůze se ukládají páry (pozice VIO z ARKitu, pozice GPS z CoreLocation). Fituje se 2D transformace (posun + rotace, Kabschův/Umeyamův algoritmus) a rotace je hledaný offset azimutu. Takto pracují komerční systémy: Snap Spectacles fúzují GNSS + VIO + magnetometr grafovou optimalizací a heading počítají jako „heading-from-motion“. Kompas slouží jen ke startu a má chybu „about 10–20 degrees“ ([Snap Engineering – World-scale Outdoor AR Tracking with GNSS](https://eng.snap.com/specs_gnss)). **Snap výslovně nepublikuje přesnost**: „Without a reliable, high-precision reference, we cannot provide definitive numerical accuracy metrics.“ Uvádí jen, že chůze vyžaduje „sufficient displacement… takes a bit of time“.

### Vyruší se bias GPS?
- **Konstantní posun (stejný bias na celé trase):** ano. Pohltí ho parametr posunu a na rotaci nemá vliv.
- **Bias, který se mění podél trasy:** typický případ v ulici, kde se mění multipath, zákryt satelitů nebo strana ulice. Lineární změna bočního biasu Δ mezi začátkem a koncem trasy délky L se promítne přímo do rotace: **σ_θ ≈ Δ / L**. Pravidlo: **1° ≙ 1,75 m boční odchylky na 100 m.**
- **Bílý šum** (GPS 1 Hz, ale korelace ~10–60 s, takže efektivně N ≈ 5–15 nezávislých vzorků na 100 m): σ_θ ≈ σ·√(12/N)/L. Pro σ = 3 m, L = 100 m, N = 10 vychází ~1,9°.

### Odhad
| Trasa | Odhad σ_θ |
|---|---|
| 100 m rovně podél ulice | ~0,6–2° |
| 300–400 m (celý obvod 100×100) | ~0,3–1° |

Obejít celý obvod pomáhá, protože každá strana má jiné multipath chyby a ty se částečně zprůměrují. Stále to ale není spolehlivě 0,5°. Akademické práce dosahují ~0,1° jen s **RTK** GNSS ([Remote Sensing 2023, 15(15):3709](https://www.mdpi.com/2072-4292/15/15/3709)). Bez RTK v ulici („urban canyon“) GNSS degraduje a zarovnání trajektorií je nespolehlivé ([arXiv 2303.01291](https://arxiv.org/pdf/2303.01291)). Smartphonová GNSS dává typicky 3–5 m ([GPS World](https://www.gpsworld.com/?p=112780)).

**Kalmanův filtr / průměrování:** smysl má jako *průběžná kontrola* (běží na pozadí celou dobu a hlásí, pokud se odhad z chůze rozchází s kalibrací z bodů o > 2°). Jako primární zdroj přesnosti nestačí. Prakticky stačí jednoduché vyrovnání metodou nejmenších čtverců nad posledními N metry s váhou podle `horizontalAccuracy`. Plný EKF není pro hackathon nutný.

---

## 3. Apple ARGeoTracking a Google ARCore Geospatial (VPS)

### Apple ARGeoTrackingConfiguration (Location Anchors)
- Používá „localization imagery“ z Look Around: „captures the view mostly from public streets and routes accessible by car… doesn’t support areas … gated or accessible only to pedestrians“ ([Apple – Tracking geographic locations in AR](https://developer.apple.com/documentation/arkit/tracking-geographic-locations-in-ar)). Pokrytí: „specific areas in over 20 countries, including many metropolitan areas in … Europe“. Konkrétní seznam měst v dokumentaci už není a dostupnost se ověřuje přes `ARGeoTrackingConfiguration.checkAvailability(at:)` ([Apple – ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration)).
- **Praha:** Look Around je v Česku od dubna 2023 ([Apple Newsroom CZ, 4/2023](https://www.apple.com/cz/newsroom/2023/04/apple-brings-new-map-to-austria-croatia-czechia-hungary-poland-and-slovenia/)) a v létě 2026 proběhl v Praze další sběr dat, včetně pěšího ([Letem světem Applem, 7/2026](https://www.letemsvetemapplem.eu/en/2026/07/13/po-praze-a-bratislave-chodi-lide-se-specialnimi-batohy-pro-sber-dat-do-apple-maps-jednoho-potkal-i-znamy-influencer/)). Pokrytí geotrackingem z toho **nelze přímo odvodit**. Je potřeba ho ověřit voláním `checkAvailability(at:)` na souřadnicích naší ulice (stačí 5 řádků kódu).
- **Přesnost:** Apple neuvádí metry ani stupně, jen `ARGeoTrackingStatus.Accuracy` = low/medium/high. Vývojáři hlásí „really good“ tam, kde jsou data, a jinak srovnatelné nebo horší než world tracking ([Apple Dev Forums 745033](https://developer.apple.com/forums/thread/745033)).
- **Přechod do plochy:** když uživatel odejde z oblasti s daty, objeví se `stateReason = .notAvailableAtLocation`. Session ale běží dál na world trackingu (VIO) a lokalizace z ulice zůstává zachovaná ([Apple – Tracking geographic locations in AR](https://developer.apple.com/documentation/arkit/tracking-geographic-locations-in-ar)). Konfigurace **se nesmí přepnout** (nový `run` s jinou konfigurací = nový souřadnicový svět). Celou aplikaci by tedy bylo nutné provozovat v `ARGeoTrackingConfiguration`. **Neověřeno:** zda geo konfigurace podporuje `sceneReconstruction`/LiDAR mesh, který možná chceme na occlusion. Je to potřeba zkontrolovat v dokumentaci a na zařízení.

### Google ARCore Geospatial API (funguje i na iOS přes ARCore SDK for iOS)
- VPS je postavený na Street View: „remotely attach content to any area covered by Google Street View“ a model „spans nearly all countries“ ([Google – Geospatial API](https://developers.google.com/ar/develop/geospatial)). Praha je Street View pokrytá velmi dobře. Dostupnost se ověřuje přes `checkVpsAvailability` ([Google – Check VPS availability (iOS)](https://developers.google.com/ar/develop/ios/geospatial/check-vps-availability)).
- **Výhoda oproti Apple:** API vrací **číselnou nejistotu** `orientationYawAccuracy` ve stupních (poloměr 68% intervalu) a `horizontalAccuracy` v metrech ([Google – Obtain device pose](https://developers.google.com/ar/develop/ios/geospatial/obtain-device-pose); [ArGeospatialPose ref.](https://developers.google.com/ar/reference/c/group/ar-geospatial-pose)). Google uvádí, že yaw „can vary depending on VPS data availability and temporal conditions at the location“.
- **Kolik stupňů:** oficiální typické číslo jsme nenašli. Quickstart používá jako práh „lokalizováno“ **15°** ([Google – Geospatial quickstart](https://developers.google.com/ar/develop/java/geospatial/quickstart)). Studie srovnávající senzorový heading s VPS uvádí průměrný rozdíl 7,6° ([GPS World](https://www.gpsworld.com/?p=112780)), což ale měří spíš chybu senzorů. Z praxe v dobře pokrytých ulicích se uvádějí jednotky stupňů, ale **ani to není ověřené číslo**. Pro cíl 0,5° na to nelze spoléhat. Hodnotu je potřeba změřit na místě (vypisovat `yawAccuracy`).
- Nevýhody: nutný Google Cloud projekt a API klíč, síť, další SDK, ARCore session obaluje ARKit (komplikace s RealityKit `ARView`).

**Závěr k VPS:** užitečné jako **2. hrubý krok** (z 15° na ~několik °, poloha ~1–3 m) bez jakékoli přípravy map. Finální 0,5° má dát kalibrace na body (sekce 1). Pokud by Apple geotracking v ulici hlásil `high`, je to zadarmo, ale zarovnání na kontrolní body by mělo zůstat jako kontrola.

---

## 4. Bezpečný „první vstup“: iterativní zpřesňování

### Existuje to v praxi?
- **Radiační havárie (IAEA):** vnitřní kordon se nejdřív stanoví *velkoryse* podle situace (30 m nestíněný zdroj, 100 m velký rozliv, 300 m požár, ≥ 400 m podezření na RDD) a teprve potom se **upravuje podle měření** dávkového příkonu (hranice 100 µSv/h) ([IAEA – Suggested radius of inner cordoned area](https://www-pub.iaea.org/MTCD/publications/PDF/EPR-First_Res-PDA/html/ti1-inner-cordoned-area.htm)). Princip „nejdřív hrubě s velkou rezervou, pak zpřesnit“ je tedy standard.
- **UXO (nevybuchlá munice):** bezpečnostní odstup se navrhuje tak, aby pokryl chybu polohy průzkumu i navigace. Kvalita dat se hodnotí i podle toho, „whether the accuracy of the position of the data is sufficient“ ([Offshore UXO Detection & Data QC Guideline, GEOMAR](https://oceanrep.geomar.de/id/eprint/56911/7/Offshore_Unexploded_Ordnance_Detection_and_Data_Quality_ControlA_Guideline.pdf); [Hydro International](https://www.hydro-international.com/content/article/managing-uxo-risk-in-offshore-and-renewables-projects)).
- **Geofencing dronů:** kolem zakázané zóny se generují vrstvy „warning“ a „override“, jejichž šířka vychází z nejistoty a dynamiky ([NSF PAR – UAS geofencing](https://par.nsf.gov/servlets/purl/10165605)).
- **Letecká navigace:** analogický koncept je *protection level* (garantovaná hranice chyby polohy, jinak se navigace nesmí použít). Pro nás: zobrazovat hotspot zvětšený o aktuální nejistotu. (Obecně známý koncept, konkrétní zdroj jsme nedohledávali.)

Přímý zdroj „geofence + rozpočet nejistoty polohy + radiační zóna“ v jednom jsme nenašli. Níže je proto vlastní návrh postaveného na výše uvedených principech.

### Návrh pro aplikaci
Bezpečnostní rezerva kolem každého hotspotu:

  r_bezp(d) = r_hotspot + k · √(σ_pos² + (d · σ_θ)² + (drift · s)²),  k = 2 (≈ 95 %)

d = vzdálenost hotspotu od kalibračního počátku, s = ušlá vzdálenost od kalibrace.

| Fáze | Zdroj orientace | σ_θ | σ_pos | Přidaná rezerva v d = 100 m (k = 2) | Co aplikace dovolí |
|---|---|---|---|---|---|
| 0 | GPS + kompas | 15° | 5 m | **~55 m** | jen prohlížení mapy, žádná trasa dovnitř |
| 1 | VPS (Google/Apple) z ulice | ~3° (odhad) | ~2 m | ~11 m | hrubý náhled, plánování místa kalibrace |
| 2 | 3+ body z katastru/ortofota + zaměření na vzdálený cíl, **vše z chodníku** | 0,1–0,25° | 0,2–0,3 m | **~0,6–1 m** | zobrazit bezpečnou trasu, povolit vstup |
| 3 | uvnitř: průběžná kontrola | drift roste | | rezerva roste s ušlou vzdáleností | po ~50–100 m nebo při uzávěru > 0,3 m vyzvat k rekalibraci (vrátit se k bodu / zamířit na cíl) |

Fáze 0 ukazuje, že s kompasem na 100 m vychází rezerva desítky metrů. Na ploše 100×100 by tak „bezpečná trasa“ prakticky neexistovala. **Iterace „hrubě → vstoupit → zpřesnit“ proto nedává smysl. Smysl má iterace „hrubě → zpřesnit z okraje → vstoupit“**, a k tomu fáze 2 vstup do plochy nepotřebuje.

Další doporučení:
- Aplikace má vždy zobrazit **aktuální nejistotu** (např. „±0,6 m“ a šířku halo kolem hotspotů) a vstup do plochy povolit (zelená trasa) až pod prahem, např. rezerva < 1 m.
- **Dozimetr v ruce zůstává primární ochranou.** AR mapa je navigační pomůcka, ne bezpečnostní systém. Podobně postupuje IAEA: hranice zóny se řídí *měřením*, ne mapou.
- Kontrolní bod uvnitř: pokud datová sada průzkumu obsahuje fyzicky viditelné značky (kolíky, mřížku), zobrazit je v AR a vizuálně porovnat jako sanity check.

---

## 5. Konkrétní doporučený postup (pro implementaci)

1. **Příprava (v kanceláři):** v Nahlížení do KN nebo na Geoportálu ČÚZK vybrat 3–4 body *mimo plochu* (lomy plotu s KK3, rohy obrubníků, poklopy) a 2–3 vzdálené ostré cíle (věž, komín, hrana budovy 300–1000 m). Souřadnice převést do jednoho systému (lokálně ENU, nebo vše v S-JTSK/UTM) a uložit do JSONu aplikace.
2. **Na místě, fáze 0:** spustit ARKit `.gravityAndHeading` (hrubý sever z kompasu) a ukázat mapu s velkou rezervou.
3. **Fáze 2a, stanovisko:** postavit iPad (ideálně na stativ/tyč) na kontrolní bod A a ťuknout „Jsem na bodě A“. Uloží se pozice ARKitu.
4. **Fáze 2b, orientace:** zamířit nitkovým křížem na cíl T1, T2, T3 → offset yaw = průměr. Rozptyl > 0,3° = varování.
5. **Fáze 2c, kontrola:** dojít k bodu B (a C) a ťuknout. Aplikace spočítá reziduum (předpověď vs. skutečnost). Reziduum < 0,3–0,5 m = OK. Volitelně vyrovnat A, B, C + cíle dohromady (Umeyama/LSQ).
6. **Na pozadí:** VIO ↔ GPS fit z chůze jako hlídač hrubé chyby (> 2° = alarm).
7. **Fáze 3:** vstup s rezervou, rekalibrace při návratu k okraji.

Volitelné: na začátku zkusit `ARGeoTrackingConfiguration.checkAvailability(at:)` a ARCore `checkVpsAvailability`. Pokud je k dispozici, použít jako fázi 1 (rychlejší hrubá orientace, lepší vizualizace pro porotu). Na finální přesnost na ně nespoléhat.

---

## 6. Otevřené otázky / co ověřit testem

- Skutečný drift ARKitu na iPadu Pro venku na 100–200 m (test: smyčka kolem bloku s návratem na označený bod).
- Hodnota `yawAccuracy` z ARCore Geospatial v konkrétní pražské ulici.
- Dostupnost Apple geotrackingu v dané ulici a zda geo konfigurace umožňuje LiDAR mesh.
- Přesnost Ortofota ČR 2021+ (číslo z technické zprávy ČÚZK, str. 16).
- Přesný převod S-JTSK ↔ WGS84 (pyproj / ČÚZK transformační služba) a ověření na bodě se známými souřadnicemi v obou systémech.

## Zdroje
- Apple: [ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration), [Tracking geographic locations in AR](https://developer.apple.com/documentation/arkit/tracking-geographic-locations-in-ar), [Dev Forums 745033](https://developer.apple.com/forums/thread/745033), [Dev Forums 827240](https://developer.apple.com/forums/thread/827240), [Newsroom CZ 2023](https://www.apple.com/cz/newsroom/2023/04/apple-brings-new-map-to-austria-croatia-czechia-hungary-poland-and-slovenia/)
- Google: [Geospatial API](https://developers.google.com/ar/develop/geospatial), [Obtain device pose (iOS)](https://developers.google.com/ar/develop/ios/geospatial/obtain-device-pose), [ArGeospatialPose](https://developers.google.com/ar/reference/c/group/ar-geospatial-pose), [Check VPS availability](https://developers.google.com/ar/develop/ios/geospatial/check-vps-availability), [Quickstart](https://developers.google.com/ar/develop/java/geospatial/quickstart), [ARCore 1.35 release](https://www.github.com/google-ar/arcore-android-sdk/releases/tag/v1.35.0)
- Snap: [World-scale Outdoor AR Tracking with GNSS](https://eng.snap.com/specs_gnss)
- Akademické: [Remote Sensing 15(15):3709 – RTK + VI fúze](https://www.mdpi.com/2072-4292/15/15/3709), [arXiv 2303.01291 – GNSS carrier-phase + VI](https://arxiv.org/pdf/2303.01291), [Sensors 2022 VIO benchmark](https://pmc.ncbi.nlm.nih.gov/articles/PMC9785098), [arXiv 2207.06780](https://arxiv.org/pdf/2207.06780), [GPS World – VPS vs. senzory](https://www.gpsworld.com/?p=112780)
- ČÚZK: [Přesnost určení pozemku (KK3 = 0,14 m)](https://cuzk.gov.cz/getattachment/7de610c0-8550-47ad-b340-0c18cdf41599/Presnost-geometrickeho-a-polohoveho-urceni-pozemku.aspx), [Tolerance hraničních bodů](https://cuzk.gov.cz/getattachment/df8a3618-7d3f-46b6-94c3-5d10702b77a0/Tolerance-hranicnich-bodu-a-vymery-parcely-po-slouceni.aspx), [TZ Ortofoto ČR](https://geoportal.cuzk.gov.cz/Dokumenty/TZ_Ortofoto_CR.pdf), [Výroční zpráva 2021](https://cuzk.gov.cz/getattachment/8364269b-962a-4abe-8305-f7cfbc31c1c5/Vyrocni-zprava-dle-zakona-c-106-1999-Sb.za-rok-2021.aspx)
- Bezpečnost: [IAEA – inner cordoned area](https://www-pub.iaea.org/MTCD/publications/PDF/EPR-First_Res-PDA/html/ti1-inner-cordoned-area.htm), [GEOMAR – Offshore UXO QC guideline](https://oceanrep.geomar.de/id/eprint/56911/7/Offshore_Unexploded_Ordnance_Detection_and_Data_Quality_ControlA_Guideline.pdf), [Hydro International – UXO risk](https://www.hydro-international.com/content/article/managing-uxo-risk-in-offshore-and-renewables-projects), [NSF PAR – UAS geofencing buffers](https://par.nsf.gov/servlets/purl/10165605)
