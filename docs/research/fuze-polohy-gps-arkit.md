# Průběžné zpřesňování polohy: fúze GPS, ARKitu, kompasu a LiDARu

*Rešerše a simulace, 4. 12. 2026. Vznikla s pomocí AI, viz [`AI_USE.md`](../../AI_USE.md). Doplňuje [zvolený postup kalibrace z okraje plochy](README.md), nenahrazuje ho.*

**Značení** (stejné jako v [shrnutí rešerše](README.md)): ✔ = **ověřený fakt** (zdroj, data nebo náš přepočet v Pythonu), ≈ = **odhad**. Čísla ze simulace jsou vždy ≈. Modely chyb GPS, kompasu a driftu ARKitu v simulaci jsou rozumné předpoklady z literatury, **ne měření na našem iPadu**. Pořadí metod považujeme za spolehlivé, absolutní metry za orientační (±50 %).

## 1. Jak to zapadá do zvoleného postupu

Kalibrace z okraje (body z ČÚZK, LiDAR a vzdálená věž) dává **přesnou absolutní referenci v jednom okamžiku**. Pořád ale zbývá vyřešit:

- **před kalibrací:** hrubé umístění, aby se daly najít kontrolní body;
- **mezi kalibracemi:** drift ARKitu při chůzi (≈ 1–2 % ušlé vzdálenosti);
- **po ztrátě sledování nebo restartu relace ARKitu;**
- **jedno číslo nejistoty** (σ₀, σθ) pro bezpečnostní rezervu r.

Tohle řeší jeden malý filtr (**EKF, rozšířený Kalmanův filtr**). Spojí všechny zdroje polohy do jednoho odhadu „kde je mapa vůči ARKitu“ a ví, jak moc si jím je jistý. Kalibrační body a věž jsou pro něj jen další, velmi přesná měření.

```text
GPS + kompas ──► EKF ◄── pohyb z ARKitu (kamera + akcelerometr + gyroskop)
                  ▲
      body z okraje (LiDAR), věž, ruční doladění, (zdi, RTK, VPS)
                  │
                  ▼
   transformace ARKit → mapa  +  nejistota σ  ──►  vyhlazené vykreslení, rezerva r
```

## 2. Co pro určení polohy dávají data

Ověřeno na dodaném datasetu. Platí i pro reálná data ve stejném formátu.

| Informace | Co z ní plyne | Stav |
|---|---|---|
| `X`, `Y` v EPSG:3045 (ETRS89 / UTM 33N) | Kde je území, a tedy pro jaký výřez stáhnout DMR 5G, ortofoto a kontrolní body z ČÚZK. **Jiná informace o poloze v datech není** (žádné časové značky, přesnost GPS, výška terénu ani orientace). Hodnoty záření iPad měřit neumí, takže k určení polohy nepomohou. | ✔ |
| `Z` = 1,05 m | Výška detektoru **nad zemí**, ne nadmořská výška. Vrstvy kreslíme na zem změřenou LiDARem, ne 1,05 m nad ni. | ✔ |
| ETRS89 vs. WGS84 / ITRF | Data a ČÚZK jsou v ETRS89 (svázáno s Eurasijskou deskou), GPS iPadu je v ITRF. V Praze se v roce 2026 liší o **~0,96 m směrem SV** (posun desky ~2,5 cm/rok × 38 let). Převod EPSG:3045 → EPSG:4326 v pyproj tento posun **ignoruje**. Pro GPS (chyba metry) je to zanedbatelné, filtr to pohltí jako chybu GPS. Kontrolní body z ČÚZK jsou ve stejném systému jako data, takže posun se neuplatní. | ✔ přepočet, ≈ jaký systém přesně hlásí iOS |
| Konvergence UTM | Mřížka dat míří na sever UTM, ne na zeměpisný sever: v Praze −0,45° (0,8 m na 100 m). | ✔ |
| Magnetická deklinace | +5,2° (WMM2025, Praha). Používat jen `trueHeading` nebo `.xTrueNorthZVertical`. | ✔ |
| Dodaný `Complete_dose_map.tif` | Uzly mřížky leží v **rozích** pixelů (`AREA_OR_POINT=Area`), soubor je uložený jižním okrajem nahoru. Kdo by ho zobrazil přímo, posune vrstvu o 0,5 m na S a 0,5 m na V. V aplikaci používáme jen výstupy pipeline. | ✔ |
| Reálná data | Body naměřené ruční GPS nebudou dokonalá mřížka (centimetrové odchylky, natočené řádky, chybějící body). Aplikace ani pipeline nesmí předpokládat pravidelný krok ani mřížku rovnoběžnou se severem. | ≈ |

## 3. Vstupy filtru

| Zdroj | API | Co filtr dostane | Přesnost |
|---|---|---|---|
| **Pohyb z ARKitu (VIO)**: kamera + akcelerometr + gyroskop | `ARFrame.camera.transform`, `worldAlignment = .gravity` | O kolik a kterým směrem se iPad posunul od minulého kroku (v souřadnicích ARKitu) | cm na krátké vzdálenosti, drift ≈ 1–2 % trasy |
| **GPS** | `CLLocation` + `horizontalAccuracy`, 1 Hz, `kCLLocationAccuracyBestForNavigation` | Absolutní poloha | ✔ 3–5 m, ve městě víc. Chyba se mění **pomalu**. |
| **Kompas** | `CMDeviceMotion` (`.xTrueNorthZVertical`) nebo `CLHeading.trueHeading` | Absolutní azimut | ✔ 10–20°, u kovu víc |
| **Kontrolní bod** | ťuknutí → `ARView.raycast` (LiDAR) + souřadnice bodu z ČÚZK | „Tento bod v ARKitu je tento bod v mapě“ | ≈ 0,1–0,3 m |
| **Vzdálená věž** | zaměření křížkem, stanoviště z filtru | Azimut | ≈ 0,17° (1 km) – 0,57° (300 m) |
| **Ruční doladění** | tažení / otočení vrstvy | Oprava, kterou GPS nepřepíše | ≈ 0,5 m |
| *volitelně* zdi z LiDARu | svislé roviny vs. půdorysy budov | Azimut + vzdálenost od zdi | ≈ 0,3 m, jen se zdí do ~10 m |
| *volitelně* RTK GPS, Google/Apple VPS | jako GPS, jen s menší nejistotou | Absolutní poloha (VPS i azimut) | RTK cm; VPS ≈ 1–5 m, rozporné |

Akcelerometr filtru přímo nedáváme. Dvojitá integrace by ulétla o metry během sekund. ARKit ho už zpracovává spolu s kamerou a výsledkem je ten přesný relativní pohyb.

## 4. Filtr: co odhaduje a jak

**Stav (6 čísel):** `[θ, c_E, c_N, b_E, b_N, β]`

- **θ**: natočení souřadnic ARKitu vůči severu. Hlavní neznámá.
- **c**: poloha uživatele v metrech na východ a sever od lokálního počátku mapy.
- **b**: aktuální pomalá chyba GPS, modelovaná jako proces Gauss–Markov (τ ≈ 60–300 s). Díky ní filtr nebere 600 měření, která jsou všechna 4 m vedle, jako 600 nezávislých důkazů.
- **β**: systematická chyba kompasu.

**Kroky:**

1. **Predikce:** `c += R(θ) · Δq`, kde Δq je posun z ARKitu. Nejistota roste s ušlou vzdáleností (drift ARKitu).
2. **GPS:** měří `c + b`. Odlehlá měření odmítá χ² test (2 stupně volnosti, práh 13,8); po 8 odmítnutích za sebou měření přijme, aby se filtr nezasekl.
3. **Kompas:** měří `θ + β`. Neměří se při náklonu > 60° ani při `headingAccuracy` > 25°. **Po kalibraci z okraje kompas filtr prakticky ignoruje** (σθ z bodů je o řád menší), což odpovídá pravidlu „kompas po kalibraci vypnout“.
4. **Kontrolní bod:** měří `c + R(θ) · (q_bod − q_uživatel)` s σ ≈ 0,25 m. Body nemusí být vidět současně, pohyb mezi nimi zná ARKit. Dva body dají totéž co 2D Helmert, jen průběžně a s nejistotou.
5. **Věž:** měří přímo θ s malou σ.
6. **Ztráta sledování / restart ARKitu:** poloha c, chyby b a β zůstávají, znovu se hledá jen θ (z kompasu, s velkou nejistotou). Po restartu tedy stačí znovu zaměřit věž nebo jeden bod. Celá kalibrace se nemusí opakovat.

**Proč to pomáhá:**

- **Průměrování GPS:** ARKit ví přesně, jak se uživatel mezi měřeními posunul. Všechna měření GPS se tak dají vztáhnout k jednomu bodu a náhodný šum se zprůměruje.
- **Azimut z tvaru trasy:** ARKit zná tvar prošlé cesty přesně, GPS ví zhruba, kde na mapě leží. Úhel mezi oběma trasami je θ, a to bez kompasu. Proto aplikace na začátku vyzve: „ujdi 20–30 m“.
- **Kalibrace kompasu za chůze:** ze známého θ se dopočítá β, takže kompas pak drží směr i ve stoje.

**Parametrizace kolem uživatele:** stav drží polohu uživatele c, ne počátek ARKitu. Opravy natočení se pak otáčejí kolem uživatele a mapa pod nohama se při nich nehýbe.

Kostra pro Swift (referenční implementace je třída `EKF` v [`sim-fuze-polohy/sim.py`](sim-fuze-polohy/sim.py)):

```swift
struct GeoAlignFilter {                      // state x = [theta, cE, cN, bE, bN, beta]
    var x = SIMD6<Double>()                  // all geo math in Double; RealityKit gets small Float offsets
    var P = matrix6x6(diagonal: [...])
    let sigB = 4.0, tauB = 300.0             // GPS Gauss-Markov bias

    mutating func predict(dq: SIMD2<Double>?, dt: Double)                  // dq = VIO displacement
    mutating func updateGPS(enu z: SIMD2<Double>, hAcc: Double) -> Bool    // H = [0 I I 0], chi2 gate 13.8
    mutating func updateCompass(theta: Double) -> Bool                     // H = [1 0 0 0 0 1], gate 10.8
    mutating func updateControlPoint(qPointW: SIMD2<Double>, qUserW: SIMD2<Double>,
                                     enu: SIMD2<Double>, sigma: Double)    // LiDAR tap on a known point
    mutating func updateYaw(theta: Double, sigma: Double)                  // distant tower sighting
    mutating func onSessionReset(thetaCompass: Double, outage: TimeInterval)
}
```

**Časy:** `ARFrame.timestamp` a `CMDeviceMotion.timestamp` mají stejné hodiny (doba od startu systému). `CLLocation.timestamp` je `Date`, převádí se přes `bootDate = Date() − ProcessInfo.processInfo.systemUptime`.

## 5. Vyhlazení vykreslování

Filtr se mění s každým měřením GPS (1 Hz). Kdyby se mapa posouvala pokaždé, cukala by. Mezi filtr a vykreslení proto patří vyhlazovací vrstva: korekce se přibližují plynule (časová konstanta), malé rozdíly se ignorují, rychlost změny je omezená a ve stoje se korekce zpomalí. Při rozdílu nad ~8 m (např. po restartu) mapa krátce prolne do nové polohy.

≈ Simulace: průměrný pohyb mapy klesl z 16 na 5,7 cm/s a největší skok za 1 s ve vzdálenosti 50 m z 1,4 na 0,5 m, bez ztráty přesnosti.

## 6. Výsledky simulace

Uživatel chodí 20 minut po ploše 100 × 100 m, 100 opakování na scénář ([kód a postup](sim-fuze-polohy/README.md)).

- **S1 (běžný):** chyba GPS σ 4 m s korelací τ 60 s, kompas s chybou 5° + šum, drift ARKitu 0,5°/√min.
- **S2 (těžký):** τ 300 s, odrazy GPS, 3 kovové anomálie kompasu, drift 1°/√min a restart ARKitu v 600. s.

**Chyba umístění mapy u uživatele, medián (90. percentil) v metrech, ≈:**

| Metoda | S1, 5–10 min | S1, 15–20 min | S2, 15–20 min | ve 50 m, S1, 15–20 min |
|---|---|---|---|---|
| Ukotvit jednou podle GPS + kompasu (`.gravityAndHeading`) | 7,1 (13,8) | 8,9 (16,9) | 10,3 (21,9) | 9,1 |
| Přeukotvit při každém měření GPS | 5,0 (9,2) | 5,0 (9,3) | 6,6 (12,1) | 7,0 |
| Dávkové nejmenší čtverce přes celou trasu | 2,6 (4,9) | 2,0 (3,9) | 5,2 (10,2) | 2,4 |
| **EKF (GPS + kompas + ARKit)** | **2,5 (4,6)** | **2,1 (3,8)** | **4,3 (7,9)** | **2,3** |
| EKF + zdi z LiDARu (budovy do ~12 m) | 2,5 (4,6) | 1,4 (3,1) | 3,4 (6,9) | 1,6 |

Přeukotvení při každém měření GPS navíc skáče: až o 17 m ve 50 m.

![Chyba umístění v čase](sim-fuze-polohy/results/error_vs_time.png)

**Dva kontrolní body (ťuknutí LiDARem, σ 0,25 m), chyba u uživatele po druhém bodu, ≈:**

| Scénář | 1–10 s | 50–70 s | 150–200 s |
|---|---|---|---|
| S1 | 0,33 m | 0,73 m | 1,72 m |
| S1, ARKit s poloviční chybou | 0,34 m | 0,47 m | 1,07 m |
| S2 | 0,30 m | 1,33 m | 2,81 m |

Přesnost po kalibraci tedy **vyprchává hlavně driftem ARKitu**. To potvrzuje pravidlo „po ~50 m chůze rekontrola na věž“. Aplikace má k rekontrole vyzvat sama, jakmile σ ve vzdálenosti d překročí práh.

**Zdi z LiDARu:** pomáhají jen se zdí do dosahu LiDARu nebo detekce rovin. S dosahem 8 m (bez zdí v dosahu) zlepšení **0**. Uvnitř demo plochy budovy nejsou, takže je to až poslední možnost.

## 7. Mez: GPS samo pod ~2–4 m nejde

Chyba GPS v telefonu se mění pomalu (odrazy, atmosféra). Když GPS 5 minut ukazuje o 4 m vedle, ARKit i GPS spolu dokonale souhlasí a filtr na chybu nemá jak přijít. Shoduje se to s poznatkem v [shrnutí](README.md), že delší průměrování skoro nepomáhá.

**Chyba EKF u uživatele (medián, 10–20 min) podle toho, jak dlouho chyba GPS přetrvává, ≈:**

| τ chyby GPS | 10 s | 60 s | 300 s | 30 min |
|---|---|---|---|---|
| EKF | 1,4 m | 2,1 m | 3,4 m | 4,4 m |

Pod 1 m se dá dostat jen **absolutní referencí**: kontrolní body, věž, RTK nebo VPS. Bez nich je fúze GPS jen dobrý hrubý start a záchrana při výpadku. S nimi drží kalibraci při chůzi a hlídá, kdy přestala platit.

## 8. Výška

GPS výšku nepoužíváme (✔ chyba ±10 m; navíc rozdíl elipsoid–geoid ~45 m). Zem pod uživatelem měří LiDAR nebo detekce vodorovné roviny v ARKitu, výškové rozdíly v ploše bereme z **DMR 5G** (ČÚZK, krok 2 m, ✔ ±0,18 m):

`výška bodu v ARKitu = zem pod uživatelem (LiDAR) + DMR(bod) − DMR(uživatel)`

Tím se ruší geoid, výškový systém i chyba výšky GPS.

## 9. Nejistota pro bezpečnostní rezervu

Filtr počítá kovarianční matici P, takže rezervu r jde počítat přímo z ní:

- σ₀ = nejistota polohy uživatele (z bloků c a b),
- σθ = nejistota natočení (z θ),
- drift ARKitu je už v P (roste s ušlou vzdáleností).

`r(d) = 2 · √(σ₀² + (d · σθ)²)` pro každé nebezpečné místo ve vzdálenosti d od uživatele.

≈ V simulaci pokrylo 2σ skutečnou chybu v **99 %** případů (S1), ale jen v **84–88 %** (S2), protože pomalou chybu GPS filtr podceňuje. Dokud nejsou změřeny skutečné parametry GPS (oddíl 11), je bezpečnější použít k = 3 nebo τ_b ≥ 300 s.

Ukazatel kvality pro uživatele: zelená σ₅₀ < 1 m, oranžová 1–3 m, červená > 3 m nebo bez sledování ARKitu, s textem co dělat („ujdi 20 m“, „zaměř věž“, „namiř na texturovanou zem“).

## 10. Priority pro implementaci

| # | Krok | Přínos (≈) | Práce |
|---|---|---|---|
| 1 | EKF + vyhlazení vykreslování | 8–10 m → 2–4 m bez kalibrace, bez skoků | ~1 den |
| 2 | Výška z LiDARu + DMR 5G | svisle < 0,2 m | 2–4 h |
| 3 | Kontrolní body a věž jako měření do EKF (místo samostatného Helmerta) | 0,3 m po kalibraci, sledování nejistoty | 4–6 h |
| 4 | Ukazatel kvality + r z kovariance | bezpečná rezerva | 1 h |
| 5 | Záznam senzorů + přehrání offline | ladění bez chození ven | 3 h |
| 6 | Uložení `ARWorldMap` po kalibraci | po restartu aplikace stejné souřadnice | 3 h, venku riskantní |
| 7 | Test dostupnosti Google Geospatial / Apple GeoTracking na místě | hrubý start bez kompasu | 1 h |
| 8 | Zdi z LiDARu | jen u budov | 1 den, nakonec |

**Externí RTK** (např. u-blox ZED-F9P, Emlid Reach) s korekcemi **CZEPOS** by dal centimetry. ✔ Korekce CZEPOS jsou v ETRS89, tedy ve stejném systému jako data, takže posun ~0,96 m odpadá. Tým RTK přijímač nemá, filtr by ho bral jako GPS s malou nejistotou.

## 11. Co změřit venku (asi 30 minut)

Aplikace v ladicím režimu zaznamená: pózy ARKitu (10 Hz) se stavem sledování, `CLLocation` s `horizontalAccuracy`, azimut z `CMDeviceMotion` a `CLHeading` s přesností, ťuknutí na body. Trasa: 10 min stání, 15 min chůze s návratem na start a 5 min u kovového objektu. Z dat se v Pythonu spočítá:

1. **drift ARKitu**: rozdíl při návratu na start,
2. **σ a τ chyby GPS**: autokorelace (GPS − poloha z ARKitu po nejlepším tuhém sesazení). **Nejdůležitější číslo**: určí, kolik může průměrování GPS dát,
3. **chyba a anomálie kompasu**: rozdíl proti azimutu z trasy,
4. podle toho nastavit `sigB`, `tauB` a nejistoty kompasu v EKF.

Záznam pak slouží i jako testovací data pro přehrávání filtru bez chození ven. Přesná poloha zařízení se v záznamu nesmí dostat do gitu ani do telemetrie.

## 12. Otevřené otázky

- ≈ Všechna čísla ze simulace jsou odhady, dokud neproběhne měření z oddílu 11.
- Pro novější iPadOS se hlásí zhoršení driftu ARKitu na zařízeních s LiDARem. Testovat na konkrétním iPadu a verzi systému.
- Pokrytí Google Geospatial (podle Street View) a Apple GeoTracking v místě dema je neověřené.
- Jaký přesně systém (WGS84 realizace) hlásí iOS, nevíme. Pro GPS na úrovni metrů je to jedno, pro RTK ne.
