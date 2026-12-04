# Orientace iPadu bez vstupu do lokality

*Finální report mastera (kontrolora), 4. 12. 2026. Shrnuje a kontroluje pět poznámek ve složce [`notes/orientace-bez-vstupu/`](notes/orientace-bez-vstupu/) a starší report [`geolokovane-ar-presnost.md`](geolokovane-ar-presnost.md). Čísla v sekci „Ověření mastera“ jsou přepočítaná pomocným skriptem v Pythonu (pyproj, pygeomag), který zůstal mimo repozitář. Text vznikl s pomocí AI (Claude), viz [`AI_USE.md`](../../AI_USE.md). Srozumitelné shrnutí je v [`README.md`](README.md) v této složce.*

*Pozn. ke kopii v repozitáři: cesty k souborům byly upraveny na relativní odkazy v repozitáři.*

---

## 1. Shrnutí pro neodborníka

Kompas v iPadu se plete o 10–20°, a to je pro mapu 100 × 100 m katastrofa: roh mapy by ležel o 25–38 m jinde. GPS se plete o 3–5 m. Ani jedno proto nepoužijeme pro konečné umístění mapy. Kompas slouží jen k hrubému prvnímu náhledu. Přesnou polohu i natočení mapy aplikace spočítá z věcí, jejichž souřadnice známe z map ČÚZK: z několika bodů na okraji plochy (rohy plotů, poklopy, rohy budov) a ideálně i z jedné vzdálené věže nebo komínu. Body na okraji „ťukneme“ LiDARem z chodníku, na věž zamíříme křížkem. Do plochy přitom vůbec nevstoupíme. Přepočet ukazuje, že na 0,5 m v nejvzdálenějším rohu potřebujeme natočení přesné asi na **0,2°**, ne na 0,5°, jak se v zadání a části poznámek píše. Proto aplikace vždy ukáže **nejistotu** a o ni nafoukne nebezpečná místa (bezpečnostní rezerva). Do plochy se smí, až když je rezerva malá. Dozimetr v ruce zůstává hlavní ochranou, AR je navigační pomůcka.

---

## 2. Tabulka metod

Legenda posledního sloupce: **Z** = číslo ze zdroje, **V** = vlastní výpočet z geometrie (přepočítal master), **O** = odhad bez měření.

| Metoda | Azimut (1σ) | Poloha (1σ) | Vstup do plochy? | Co potřebuje | Náročnost za 1 den | Zdroj / stav |
|---|---|---|---|---|---|---|
| Kompas iPadu (`.gravityAndHeading`) | 10–20° | GPS 3–5 m | ne | nic | triviální | Z (Snap, ARKit-CoreLocation) |
| Azimut z chůze (VIO trajektorie vs. GPS), 100 m | 1–3° | 1–3 m | ne | jen GPS, chůze po okraji | nízká až střední | V/O |
| 2 body podle GPS (průměr), L = 100 m | 1,2° (σ 1,5 m) až 2,4° (σ 3 m) | 1–3 m | ne | jen GPS | nízká | V |
| Google ARCore Geospatial (VPS) | typicky ~5°, za dobrých podmínek < 1–2° | ~1–5 m | ne | Street View v záběru, API klíč, síť | střední (~půl dne) | Z (Google docs, rozporné) |
| Apple ARGeoTracking | neuvedeno (low/medium/high) | neuvedeno | ne | pokrytí Prahy **neověřeno** | nízká, pokud funguje | Z/neověřeno |
| **Body na okraji (2–4), LiDAR raycast, 2D Helmert** (KK3 σ 0,14 m nebo ortofoto σ ~0,3 m) | L = 50 m: 0,23–0,49°; L = 100 m: 0,11–0,24° + drift VIO | 0,1–0,3 m | **ne** | body se souřadnicemi, chodník podél okraje, ≤ 5 m k bodu | **střední (~půl dne)** | V (vzorec √2·σ/L) |
| **Vzdálený cíl (věž, komín) ze stanoviska s GPS** | 300 m: 0,57°; 500 m: 0,34°; 1000 m: 0,17° (+ zamíření ~0,1°) | nic nového (poloha jen z GPS) | **ne** | výhled na cíl se známými souřadnicemi | nízká (pár hodin) | V |
| Vzdálený cíl ze **známého** stanoviska (bod KK3/ortofoto) | 500 m: ~0,05° geometrie, reálně ~0,1–0,15° kvůli zamíření | dle stanoviska 0,1–0,3 m | ne | stanovisko + výhled | nízká | V/O |
| Kombinace: body na okraji (poloha) + vzdálený cíl (azimut) | **~0,1–0,2°** | **~0,2 m** | **ne** | obojí | střední | V/O |
| Ruční doladění (ghost overlay obrysů budov, posuvník) | 0,2–0,5° na vzdálené hrany, 0,5–1,5° na blízkou fasádu | ~0,3–0,5 m | ne | obrysy z KN / IPR 3D | nízká až střední | O |
| Slunce (sluneční kompas) | ~0,5° typicky (Sunpass), s kalibrací až 0,03–0,06° | – | ne | jasno, Slunce nad budovami (prosinec max. 17,6°) | střední | Z (Sunpass) |
| Plné protínání zpět (resection) z 3+ cílů do ~150 m | ~0,1–0,2° | ~0,1–0,3 m | ne | 3+ viditelné body v různých směrech | střední až vysoká | V/O |
| Skyline / automatické lícování na 3D model města | ~1,3° (hory) / neověřeno | – | ne | 3D model, výhled | vysoká, za 1 den nereálné | Z/O |
| ARWorldMap (uložená kalibrace) | dědí kalibraci | dědí | ne | stejné světlo | nízká, riziková | Z (fóra) |

---

## 3. Doporučený postup v terénu (krok za krokem)

**Rozhodnutí předem:** všechno počítáme v **jednom** rovinném systému, a to v systému mapy záření, tj. **EPSG:3045 (ETRS89 / UTM 33N)**, posunutém do lokálního počátku (např. SW roh mapy). Body z ČÚZK (S-JTSK) se do něj převedou předem v Pythonu. Azimuty k cílům se počítají jako **směrníky v této mřížce**, ne jako zeměpisné azimuty. Tím se meridiánová konvergence vyřeší sama. Pozor jen u Slunce a kompasu (viz bod 7).

1. **Doma (Python):** vybrat 3–5 kontrolních bodů **mimo plochu a mimo hotspoty**, aspoň 50 m od sebe, nejlépe na **dvou stranách** plochy (rohy plotu a obrubníky s kódem kvality 3 z KN, body bodového pole, body na zemi z ortofota). K tomu 2–3 vzdálené cíle (věže, komíny, 300–1500 m), u každého fotka a popis. Převést do lokálních souřadnic, uložit JSON.
2. **Fáze 0, hrubě (u plochy):** spustit aplikaci, mapa se ukáže podle GPS + kompasu. Rezerva je obrovská (desítky metrů), proto **jen prohlížení, žádná trasa dovnitř**. Slouží jen k tomu, abychom našli kontrolní body a cíle.
3. **Fáze 1, body na okraji:** dojít k bodu A (na chodníku), zaměřit ho křížkem z ≤ 3 m, LiDAR raycast, 5 ťuknutí → medián. Pomalu dojít k bodu B, C (kamera na fasády, ne na prázdnou silnici). Aplikace spočítá 2D Helmert (natočení + posun) a ukáže rezidua bodů a poměr délek AR/mapa.
4. **Fáze 2, vzdálený cíl:** z bodu se známou polohou zamířit na 1–3 vzdálené cíle. Každý cíl dá nezávislý azimut. Vyrovnat společně s body (váhy 1/σ²).
5. **Kontrola (bez ní se nevstupuje):**
   - reziduum **kontrolního bodu, který nebyl ve výpočtu**, ≤ 0,3 m,
   - azimut z bodů a azimut z cíle se liší ≤ 0,3°,
   - poměr délky A–B v AR a na mapě 1 ± 0,01,
   - kontrolní pohled: virtuální značka na vzdáleném cíli sedí na skutečné věži.
6. **Bezpečnostní rezerva a vstup:** aplikace nafoukne každý hotspot / nebezpečnou izolinii o

   **r = k · √( σ₀² + (d · σθ)² + (c · s)² )**, k = 2 (≈ 95 %),

   kde σ₀ je chyba počátku (m), σθ chyba azimutu (rad), d vzdálenost od těžiště kalibračních bodů (m), s ušlá vzdálenost od kalibrace (m) a c drift VIO (počítat 0,01–0,02, dokud ho nezměříme). Příklady (přepočteno):

   | Situace | d = 50 m | d = 100 m | d = 141 m | d = 141 m po 100 m chůze (c = 1 %) |
   |---|---|---|---|---|
   | kompas + GPS (σ₀ 5 m, 15°) | 28 m | 53 m | 75 m | 75 m |
   | azimut 0,5°, σ₀ 0,3 m | 1,1 m | 1,9 m | 2,5 m | 3,2 m |
   | body 50 m (0,25°), σ₀ 0,2 m | 0,6 m | 1,0 m | 1,3 m | 2,4 m |
   | body + vzdálený cíl (0,15°), σ₀ 0,2 m | 0,5 m | 0,7 m | 0,8 m | 2,2 m |

   Zelená trasa dovnitř až když r v cílovém místě < ~1 m. Po ~50 m chůze uvnitř (nebo při reziduu kontroly > 0,3 m) vyzvat k rekontrole: zamířit znovu na vzdálený cíl z místa, kde stojím (azimut lze zkontrolovat i zevnitř bez návratu).
7. **Slunce / kompas jen přes převod:** zeměpisný azimut → směrník UTM 33N: **+0,445°**; → S-JTSK (EPSG:5514): **+7,84°**; magnetický → zeměpisný: **+5,2°** (WMM2025, Praha, 12/2026).

---

## 4. Co postavit v aplikaci (pořadí priorit)

### MVP do deadline (so 5. 12. 23:59)

1. **Python příprava dat** (1–1,5 h, může dělat kolega z datového týmu):
   - Mapa záření je v EPSG:3045 (podle interní analýzy dat týmu, střed 50.09659 N, 14.41527 E). Odečíst lokální počátek v `float64`, poslat jen malé offsety.
   - Body z ČÚZK (S-JTSK) převést **přes EPSG:4258** s gridem ČÚZK a teprve pak do EPSG:3045: `pyproj.network.set_network_enabled(True)`, `Transformer.from_crs("EPSG:5514","EPSG:4258")` → zkontrolovat, že `description` obsahuje „ETRS89 to S-JTSK“ a `accuracy` ≈ 0,035. Přímá cesta 5514 → 3045 grid **nepoužije** (ověřeno, viz sekce 7).
   - Export `calibration_points.json`: id, E, N (lokálně), typ (zem/cíl), σ, popis, fotka.
2. **ARKit session:** `ARWorldTrackingConfiguration`, `worldAlignment = .gravity`, `sceneReconstruction = .mesh`. Všechna geo čísla v `Double`, do RealityKitu jen lokální offsety jako `Float`.
3. **Obrazovka Kalibrace:** seznam bodů, křížek ve středu obrazu, LiDAR raycast, medián z 5 ťuknutí, uložení AR polohy.
4. **2D Helmert (rotace + posun) metodou nejmenších čtverců** ze 2–N bodů, rezidua, poměr měřítka, odhad σθ a σ₀. Výsledek nastavit na kořenovou `AnchorEntity` mapy.
5. **Zaměření vzdáleného cíle křížkem** (živý obraz, bez zmrazení): směr paprsku kamery → AR azimut → θ. Zapojit do stejného vyrovnání.
6. **Bezpečnostní rezerva** podle vzorce výše: nafouknutí hotspotů / izolinií, semafor a text „nejistota ±X m“.
7. **Jednotkový test os a znamének:** virtuální značka na souřadnicích cíle / kontrolního bodu musí sedět na skutečnosti.
8. **Ruční doladění:** posuvník azimutu ±2° po 0,05° a posun E/N, zobrazit Δ. Jen pro doladění po automatice, ne místo ní.

### Bonus (jen pokud zbude čas)

- Zmrazený snímek se zoomem a ťuknutím na cíl (přesnější zamíření, pozor na `displayTransform`).
- Ghost overlay obrysů budov z KN / IPR 3D modelu.
- `ARGeoTrackingConfiguration.checkAvailability(at:)` a ARCore Geospatial jako lepší fáze 0.
- Slunce jako nezávislá kontrola azimutu (NOAA/SPA, detekce blobu).
- Azimut z chůze (VIO vs. GPS) jako hlídač hrubé chyby (> 2° = alarm).
- Plné protínání zpět s GPS priorem, uložení `ARWorldMap`.

---

## 5. Co otestovat venku jako první

Den je krátký: světlo v Praze 5. 12. zhruba 7:40–16:00. Bez světla nejde zamířit na cíle a VIO se zhoršuje. **Testy naplánovat na sobotní dopoledne.**

| # | Test | Jak | Kritérium úspěchu |
|---|---|---|---|
| T1 | Znaménka a osy | Značka na souřadnicích vzdáleného cíle po kalibraci | Značka leží na cíli (chyba < 0,5° úhlově) |
| T2 | Úhel mezi dvěma cíli (bez GPS) | Zamířit na 2 známé věže, porovnat úhel v AR s úhlem z ČÚZK souřadnic | Rozdíl ≤ 0,2° |
| T3 | Stabilita yaw na místě | Zamířit na cíl, 5 min držet/chodit 10 m, zamířit znovu | Změna ≤ 0,1° |
| T4 | Drift při chůzi | Smyčka 100–200 m podél okraje, návrat na bod A | Uzávěr ≤ 0,3 m, změna yaw ≤ 0,2° |
| T5 | Helmert + kontrolní bod | 3 body ve výpočtu, 4. jen jako kontrola | Reziduum kontroly ≤ 0,3 m, měřítko 1 ± 0,01 |
| T6 | Body vs. vzdálený cíl | Porovnat θ z bodů a θ z cíle | Rozdíl ≤ 0,3° |
| T7 | Převod souřadnic (doma) | Python: bod přes grid vs. Helmert, kontrola `accuracy` | Grid použit (acc ≈ 0,035 m) |
| T8 | Float (doma) | Unit test: lokální offsety < 1000 m | Chyba zaokrouhlení < 1 mm |

---

## 6. Rizika a otevřené otázky

- **Je mapa záření sama správně umístěná?** Data jsou v EPSG:3045 s 1 m mřížkou kolem Břehové (Josefov). Pokud jde o simulovaná data, jejich umístění je „dané definicí“ a přesnou kalibraci nemá smysl řešit pod úroveň, se kterou je mapa svázána. Pokud jde o skutečné GPS měření bez RTK, mapa sama nese chybu 1–5 m a žádná kalibrace iPadu ji neopraví. **Zeptat se týmu, odkud jsou souřadnice a jestli demo proběhne na stejném místě.** Pokud ne, přidat režim „mapu sem“: počátek a směr mapy definují dva kontrolní body (jako ve starším reportu).
- **Přístupnost okraje:** body na okraji nemusí být přístupné (plot, soukromý pozemek, provoz). Hotspot u okraje může zasahovat i za hranici plochy, takže kontrolní body se musí vybírat i podle dávky a stát se u nich má krátce. Dozimetr zapnutý i na okraji.
- **Výhled na cíle:** v Josefově je výhled omezený pětipatrovými domy, věže budou vidět jen v osách ulic. Cíle vybrat předem na mapě a ověřit na místě. Bez cíle zbývají jen body na okraji (0,2–0,5°).
- **Body z katastru:** kód kvality 3 nemusí v okolí být. Rohy budov mají zateplení (+10–20 cm). Body bodového pole mohou být zničené.
- **Drift ARKitu:** venku na iPadu Pro nikdo z nás nezměřil. Literatura dává 0,5–2 % trasy, ~2,8 m za 5 min. Do rezervy proto započítat ušlou vzdálenost. Ztráta trackingu = nová kalibrace.
- **Kde stojí „bod“:** iPad v ruce je 0,3–0,5 m od bodu, na kterém stojím. Proto bod ťukat LiDARem na zem, ne „stoupnout si a ťuknout“ (doporučení v [`akademicke_metody.md`](notes/orientace-bez-vstupu/akademicke_metody.md)).
- **Převod S-JTSK:** bez sítě PROJ tiše použije Helmerta. V Praze je varianta (1) 0,11 m od gridu, ale varianty (3) a (4) jsou 3,1 m a 1,5 m vedle.
- **Výška:** GPS výšku ignorovat, mapu položit na zem z ARKit/LiDAR.
- **Počasí a světlo:** zataženo = žádné Slunce, šero = horší VIO a cíle.
- **Otevřené:** pokrytí Apple GeoTracking a Google VPS na místě, `yawAccuracy` z ARCore, skutečná fx kamery v použitém video formátu (číst z `ARCamera.intrinsics`).

---

## 7. Ověření mastera

Pomocné skripty v Pythonu (pyproj 3.8.0 / PROJ 9.8.1, pygeomag s WMM2025): kontrola geometrie a převod s gridem ČÚZK. Skripty nejsou součástí repozitáře, čísla lze zopakovat podle vzorců v tabulce.

| Veličina | Přepočet mastera | Poznámky workerů | Verdikt |
|---|---|---|---|
| √2·σ/L, σ = 0,14 m | L 30/50/100: **0,38° / 0,23° / 0,11°** | 0,38 / 0,23 / 0,11 | ✔ |
| σ = 0,3 m | **0,81° / 0,49° / 0,24°** | 0,81 / 0,49 / 0,24 | ✔ |
| σ = 1,5 m | **4,05° / 2,43° / 1,22°** | 2,4 (L 50), 1,2 (L 100) | ✔ |
| σ = 3 m | 8,10° / 4,86° / 2,43° | akademické: 4,9 (L 50), 2,4 (L 100) | ✔, viz rozpor R1 |
| atan(3 m / d) | d 300/500/1000: **0,57° / 0,34° / 0,17°** | 0,57 / 0,34 / 0,17 | ✔ |
| atan(5 m / d) | 0,95° / 0,57° / 0,29° | stejné | ✔ |
| 2 body 0,3 m, D 500 m | 0,049° | 0,05° | ✔ |
| posun při 1° | **100 m: 1,75 m; 141 m: 2,47 m** | 1,75 / 2,46 | ✔ |
| posun při 0,5° | 0,87 m / 1,23 m | stejné | ✔ |
| posun při 15° | 26,8 m / 37,9 m | 26–27 / 37–38 | ✔ |
| azimut pro 0,5 m v rohu 141 m | **0,20°** (0,16°, pokud už σ₀ = 0,3 m) | 0,25–0,3° (zarovnání), 0,3° (starší report) | ✘ příliš benevolentní |
| azimut pro 0,5 m ze středu delší strany | **0,26°** (nejvzdálenější roh 111,8 m) | 0,4° | ✘ chyba |
| pixel kamery 1920 px, fx 1450–1600 | **0,036–0,040°/px**, HFOV 62–67°, 3 px ≈ 0,11–0,12° | 0,036–0,040° | ✔ (fx odhad, číst z intrinsics) |
| 4K (3840 px, fx ~3000) | ~0,019°/px | ~0,018° | ✔ |
| konvergence S-JTSK (EPSG:5514), Praha | **7,83°** (pyproj −7,834; numericky: zeměpisný sever má v mřížce směrník +7,84°) | 7,8° (vzdálené body), „~ −7°“ (kalibrace) | ✔ / ⚠ znaménko a zaokrouhlení |
| konvergence UTM 33N, Praha | **0,445°** (pyproj −0,4448; ≈ (λ − 15°)·sin φ) | −0,44° | ✔ |
| měřítko UTM v místě dat | k = 0,99962 → 3,8 cm na 100 m | ~4 cm | ✔ zanedbatelné |
| magnetická deklinace, Praha, 5. 12. 2026 | **+5,19° (východní)**, WMM2025 | „asi +5°, neověřeno“ | ✔ ověřeno |
| Float32 krok | 100 m: 7,6 µm; 1000 m: 61 µm; S-JTSK ~1,04·10⁶: 0,125 m; UTM N 5,55·10⁶: **0,5 m** | 0,5 m (starší report) | ✔ |
| S-JTSK → ETRS89 v Praze | grid ČÚZK (acc 0,035 m) vs. Helmert (1): **0,11 m**, (3): **3,07 m**, (4): **1,49 m** | „~1 m“ | ✔ upřesněno |
| grid při 5514 → 3045 přímo | grid **nepoužit** ani se sítí, pyproj zvolí Helmert (1) | „ověřit projinfo 5514 → 3045“ | ⚠ jít přes EPSG:4258 |
| výška Slunce v poledne | ~17,6° | 17,7° / ~17° | ✔ |
| rezerva fáze 0 (kompas) d = 100 | 53 m | ~55 m | ✔ |

---

## 8. Rozpory mezi workery a slabá místa

- **R1, GPS body 2,4° vs. 1,2°.** Obě čísla jsou spočítaná správně, liší se předpokladem σ (3 m vs. 1,5 m po průměrování). Průměrování 5–10 min spotřebitelské GPS u budov chybu nesníží na 1,5 m spolehlivě (multipath je korelovaný). Počítat s **~2,4° a horším**. Závěr se nemění: GPS body na 0,5° nestačí.
- **R2, potřebný azimut.** Zadání i poznámky uvádějí 0,3–0,5°. Na 0,5 m v rohu 141 m je potřeba **0,20°** a pro 95 % jistotu (k = 2) dokonce ~0,1°. Proto rezerva, ne slib „0,5 m všude“.
- **R3, „ze středu strany stačí 0,4°“** (zarovnání): chyba, správně 0,26°.
- **R4, konvergence S-JTSK:** +7,8° vs. „~ −7°“. Velikost je 7,83°. Znaménko záleží na konvenci, proto v aplikaci jen převodní vzorec s testem (sekce 3, bod 7). Pokud vše počítáme v jedné mřížce, konvergence se vůbec neuplatní.
- **R5, Apple GeoTracking v Praze:** „pravděpodobně pokryta“ vs. „podle všeho ne“ vs. „neověřeno“. Nikdo to neověřil, rozhodne `checkAvailability(at:)`. Na bezpečnost se na to nespoléhat v žádném případě.
- **R6, Google VPS:** „nejrychlejší cesta k 1–2°“ (prior art) vs. „typicky ~5 m a 5°“ (Google docs). Brát jen jako fázi 0.
- **R7, drift VIO:** 0,5–1 % / 0,5–2 % / 1–2 % / 2,8 m za 5 min. Nikdo neměřil náš iPad → test T4, do té doby c = 0,02.
- **R8, vzdálený cíl v akademické poznámce:** „1 km → 0,06–0,11°“ počítá jen chybu cíle a vynechává chybu stanoviska. Se stanoviskem z GPS (3 m) je to 0,17–0,2°.
- **R9, Slunce:** „1–3 px ≈ 0,05–0,1°“ vs. „desetiny stupně“ vs. Sunpass 0,5° typicky. Bez kalibrace počítat 0,5°, Slunce jen jako kontrola.
- **R10, „dva rohy plochy, stoupne na bod A“** (akademické): rohy plochy mohou být uvnitř nebo u hotspotu a „stát na bodě“ přidá 0,3–0,5 m. Body brát **vně plochy** a ťukat LiDARem.
- **R11, převod S-JTSK:** doporučení „5514 → 3045 s gridem“ v praxi grid nepoužije (ověřeno). Jít přes EPSG:4258.
- **Chybí ve všech poznámkách:** kontrola, odkud jsou souřadnice mapy záření a kde bude demo; dávka na samotných kalibračních bodech u okraje; denní světlo v den odevzdání; Float/Double a lokální počátek (jen starší report); test znamének os.
