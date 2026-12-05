# Rešerše: jak přesně zorientovat iPad v terénu bez vstupu do nebezpečné plochy

*Shrnutí pro neodborníky, 4. 12. 2026. Podrobnosti, zdroje a výpočty jsou v [odkazovaných reportech](#podrobné-reporty-a-poznámky). Rešerše vznikla s pomocí AI, viz [`AI_USE.md`](../../AI_USE.md).*

**Značení:** ✔ = **ověřený fakt** (zdroj nebo náš přepočet v Pythonu), ≈ = **odhad** (geometrie nebo úsudek, nikdo z nás to zatím venku nezměřil).

## 1. Problém

Aplikace má venku v AR ukázat mapu záření 100 × 100 m ve skutečném měřítku a hlavně ukázat, **kam se smí**. Tím vzniká kruh: abychom mapu přesně umístili, potřebujeme v terénu body se známou polohou. Kolíky v ploše ale zatlouct nesmíme, protože nevíme, kde jsou hotspoty. To nám řekne až ta aplikace. Kalibrace se proto musí udělat **zvenku, z okraje plochy**.

## 2. Proč kompas a GPS nestačí

- ✔ Kompas iPadu se plete o **10–20°** (Snap, ARKit-CoreLocation), v praxi i víc. Magnety v obalu iPadu ho stáčejí.
- ✔ GPS v tabletu se plete o **3–5 m** a ve městě i víc. Delší průměrování skoro nepomáhá, protože chybu způsobují hlavně odrazy od budov.
- ✔ Rozhoduje **natočení**, ne poloha: chyba 15° posune roh mapy vzdálený 141 m o **38 m**, chyba 1° o 2,5 m.
- ✔ Aby roh mapy (141 m od středu) seděl na **0,5 m**, musí být natočení přesné asi na **0,2°**. Zadání i část poznámek uváděly 0,3–0,5°, to je příliš benevolentní.

## 3. Co dělají jiní

- **Komerční GIS AR** (Trimble SiteVision, Esri, Leica, vGIS) dosahuje centimetrů jen s **externím RTK přijímačem** za tisíce eur. Bez něj „několik metrů“ a ruční opravy. Bez RTK používají **kalibraci na 2+ známých bodech**, což je i náš postup.
- **Spotřebitelské aplikace** (Google Live View, Apple Maps AR) se orientují podle snímků ulic (VPS). Typicky asi 5° a 5 m, ve Street View ulicích lepší. Pro 0,2° to nestačí, hodí se nanejvýš na hrubý start.
- **Radiační AR** běží skoro vždy **uvnitř na brýlích HoloLens** a chybu umístění neuvádí. Venkovní mapu záření na tabletu 1:1 s měřenou přesností jsme nenašli. **Nikdo nedělá přesně tohle.**

## 4. Zvolený postup krok za krokem

1. **Doma (Python):** z katastru a ortofota ČÚZK vybrat 3–5 kontrolních bodů **mimo plochu** (rohy plotů, obrubníky, poklopy), aspoň 50 m od sebe, nejlépe na dvou stranách. K tomu 1–3 vzdálené cíle (věž, komín, 300–1500 m). Převést je do souřadnic mapy záření (EPSG:3045) s lokálním počátkem.
2. **Hrubě (GPS + kompas):** mapa se ukáže přibližně. Nejistota je desítky metrů, takže jen pro nalezení bodů, **žádná trasa dovnitř**.
3. **Kalibrace z okraje:** z chodníku zamířit křížkem na body na okraji, **LiDAR** změří jejich polohu (5 ťuknutí, medián). Aplikace spočítá natočení a posun (2D Helmert) a ukáže chyby jednotlivých bodů.
4. **Vzdálená věž:** zamířit na věž nebo komín. Dlouhé rameno dá přesný azimut nezávisle na bodech.
5. **Kontrola na nezávislém bodě**, který nebyl ve výpočtu: chyba ≤ 0,3 m, azimut z bodů a z věže se liší ≤ 0,3°, poměr délek 1 ± 0,01. Bez kontroly se nevstupuje.
6. **Bezpečnostní rezerva:** každé nebezpečné místo se zvětší o
   **r = k · √( σ₀² + (d · σθ)² + (c · s)² )**, k = 2 (asi 95 %).
   σ₀ je chyba polohy (m), σθ chyba azimutu (rad), d vzdálenost od kalibračních bodů, s ušlá vzdálenost, c drift ARKitu (zatím 0,01–0,02).
7. **Vstup** jen tam, kde je rezerva malá (r < ~1 m). Po ~50 m chůze znovu zamířit na věž (jde i zevnitř). **Dozimetr v ruce zůstává hlavní ochranou**, AR je navigační pomůcka.

## 5. Klíčová čísla

| Metoda | Azimut (1σ) | Poloha (1σ) | Nutný vstup do plochy | Náročnost | Stav |
|---|---|---|---|---|---|
| Kompas + GPS | 10–20° | 3–5 m | ne | žádná | ✔ zdroje |
| 2 body podle GPS, 100 m od sebe | 1,2–2,4° | 1–3 m | ne | nízká | ✔ přepočet |
| Google VPS (ARCore Geospatial) | typicky ~5°, dobře < 1–2° | 1–5 m | ne | střední | ✔ zdroj, rozporné |
| **Body z katastru na okraji + LiDAR** | 0,11–0,49° (podle vzdálenosti bodů) | 0,1–0,3 m | **ne** | střední (~půl dne) | ✔ vzorec, ≈ v praxi |
| **Vzdálená věž** (stanoviště z GPS) | 300 m: 0,57°; 1 km: 0,17° | – | **ne** | nízká | ✔ vzorec |
| **Kombinace bodů a věže** | **~0,1–0,2°** | **~0,2 m** | **ne** | střední | ≈ |
| Ruční doladění posuvníkem | 0,2–1,5° | 0,3–0,5 m | ne | nízká | ≈ |
| Slunce | ~0,5° | – | ne | střední | ✔ zdroj (jen kontrola) |

Rezerva r v rohu mapy (d = 141 m): kompas + GPS **75 m**, body na okraji **1,3 m**, body + věž **0,8 m** (po 100 m chůze 2,2 m). ✔ přepočet vzorce, vstupní chyby ≈.

## 6. Pasti, na které je potřeba myslet

- **Převod souřadnic S-JTSK → ETRS89:** body z ČÚZK jsou v S-JTSK (EPSG:5514). Převádět **přes EPSG:4258 s gridem (tabulkou) ČÚZK** a se zapnutou sítí PROJ. Přímý převod 5514 → 3045 grid nepoužije. ✔ Ověřeno: jiné varianty převodu jsou v Praze 0,1 až 3,1 m vedle.
- **Float vs. Double:** absolutní UTM souřadnice (~5,5 milionu m) mají ve `Float` krok **0,5 m**. ✔ Všechno počítat v `Double` a do RealityKitu posílat jen malé offsety od lokálního počátku.
- **Kompas po kalibraci vypnout:** ARKit spouštět s `worldAlignment = .gravity`. Kompas (`.gravityAndHeading`) jen pro hrubý start, jinak může mapu stáčet.
- **Převody směrů:** zeměpisný sever → mřížka UTM 33N +0,445°, magnetický → zeměpisný +5,2° (✔ WMM2025, Praha). Když vše počítáme v jedné mřížce, konvergence se neuplatní.
- **Výška:** GPS výšku ignorovat, zem vzít z ARKitu/LiDARu.

## 7. Co otestovat venku jako první

Světlo 5. 12. je zhruba 7:40–16:00, testy naplánovat na sobotní dopoledne.

1. Osy a znaménka: značka na souřadnicích věže leží na skutečné věži.
2. Úhel mezi dvěma věžemi v AR vs. z map ČÚZK (rozdíl ≤ 0,2°).
3. Stabilita azimutu po 5 min na místě (≤ 0,1°).
4. Drift: smyčka 100–200 m podél okraje a návrat (≤ 0,3 m).
5. Helmert + kontrolní bod (reziduum ≤ 0,3 m).
6. Doma: převod přes grid (přesnost ≈ 0,035 m) a test `Float` offsetů.

## 8. Rizika a otevřené otázky

- **Přesnost AR nemůže být lepší než georeferencování samotné mapy záření.** Pokud byla data měřena GPS bez RTK, nese mapa sama chybu 1–5 m a žádná kalibrace iPadu ji neopraví. Je potřeba ověřit, odkud souřadnice mapy jsou a jestli demo proběhne na stejném místě. Pokud ne, režim „mapu sem“: počátek a směr mapy určí dva body.
- Body na okraji nemusí být přístupné a hotspot může zasahovat i za okraj. Dozimetr zapnutý i na okraji.
- V Josefově je výhled na věže omezený budovami. Bez věže zbývají jen body na okraji (0,2–0,5°).
- V katastru nemusí být body nejlepší kvality. Rohy budov mají zateplení (+10–20 cm).
- ≈ Drift ARKitu venku na našem iPadu nikdo nezměřil (literatura 0,5–2 % trasy).
- Neověřeno: pokrytí Apple GeoTracking a Google VPS na místě.

## 9. Odkud vzít body

Postup v kapitole 4 potřebuje body se známými souřadnicemi **mimo plochu**. Kde je v ČR najít, jak jsou přesné a co dělat, když žádné nejsou. Podrobně, se zdroji a měřeními: [`body-dostupne-vsude.md`](notes/orientace-bez-vstupu/body-dostupne-vsude.md).

**Hlavní zjištění:** přesné body nejsou všude. Ve městě jich je dost, na vesnici málo a v poli a v lese skoro žádné. ✔ Katastr je přesný (DKM) jen asi v **polovině** katastrálních území (49,5 %). Ve druhé polovině (50,3 %, hlavně venkov) je překreslená stará mapa (KMD) s chybou kolem 1 m a na přesný azimut se nehodí.

### Zdroje bodů

σ = chyba jednoho bodu (1 sigma). Azimut = chyba natočení ze dvou bodů 100 m od sebe (√2·σ/100 m).

| Zdroj | Přesnost bodu | Azimut (2 body, 100 m) | Kde je | Jak stáhnout | Použití |
|---|---|---|---|---|---|
| Katastr, body s kódem kvality 3 (DKM) | ✔ 0,14 m | 0,11° | města, část vesnic, pole po pozemkových úpravách | SHP a VFK po katastrálních územích, CC BY 4.0: `services.cuzk.gov.cz/shp/ku/epsg-5514/{kód k.ú.}.zip`, `services.cuzk.gov.cz/vfk/stavy/{YYYYMM01}/{kód k.ú.}.zip`; kontrola kvality ve WMS KN, vrstva `podrobne_body_barevne` | ťuknout LiDARem (roh plotu, roh budovy u země, obrubník) |
| Katastr, kód kvality 8 (KMD) | ✔ ~1 m | 0,81° | ~polovina k.ú., převažuje na venkově | stejně | **nepoužívat** na azimut, jen pro kontrolu |
| Bodové pole ČÚZK (hřeby, mezníky, trig. body) | ✔ 0,14 m, trig. body cm | 0,11° | město 50–120 bodů/km², vesnice a pole 2–7/km², les ~0,5/km² (měřeno) | WFS `ags.cuzk.gov.cz/arcgis/services/BodovaPole/MapServer/WFSServer`, REST `…/BodovaPole/MapServer/42/query` (PPBP), včetně odkazu na místopis s fotkou | ťuknout LiDARem; trig. body i zaměřit na dálku. Část bodů může být zničená |
| Digitální technická mapa ČR (poklopy, sloupy, obrubníky) | ✔ nová data třída přesnosti 3 (0,14 m) | 0,11° | velká města; na venkově zatím jen převzatý katastr | prohlížení WMS `dmvs.cuzk.gov.cz/api/wms/dtm_zps_linie_body` bez registrace; vektor jen po registraci, max. 200 ha | ťuknout LiDARem |
| Technická mapa Prahy (IPR) | ≈ jako katastr KK 3 | ≈ 0,11° | Praha | open data CC BY na [geoportalpraha.cz](https://geoportalpraha.cz/en/data-and-services/open-data) (SHP/DXF) | ťuknout LiDARem |
| Ortofoto ČÚZK (body na zemi: rohy značení, poklopy, patky stožárů) | ✔ 0,18–0,20 m na ideálních bodech, ✔ ~0,30 m na běžných; s ručním označením ≈ 0,25–0,35 m | 0,20–0,28° | **všude** | CC BY 4.0, WMS v EPSG:5514/3045 `ags.cuzk.gov.cz/arcgis1/services/ORTOFOTO/MapServer/WMSServer`, WMTS jen EPSG:3857 `…/ORTOFOTO_WM/MapServer/WMTS` | ťuknout LiDARem, jen věci **na úrovni země** |
| Vzdálené cíle z OSM/ZABAGED (stožáry VVN, kostelní věže, komíny, vysílače) | ≈ 1–5 m | na 1–3 km jen 0,02–0,11° | kostel skoro v každé obci, stožáry v polích | OSM přes Overpass API (veřejný server bývá přetížený, lépe extrakt Geofabrik), ZABAGED přes WFS/SHP | **zaměřit na dálku** křížkem, ne ťukat |

### Proč ne stromy

✔ Poloha stromu v OSM i v pasportech zeleně je obvykle nejistá až o **5 m** (z leteckého snímku není kmen pod korunou vidět). Kmen je navíc válec o průměru 0,3–1 m. Pro azimut 0,2° je to o řád horší, než potřebujeme. Strom slouží nanejvýš jako kontrola, a to jen když je geodeticky zaměřený (DTM Prahy).

### Záložní kaskáda

Aplikace zkusí stupně odshora. U každého spočítá přesnost a podle ní zvětší rezervu kolem hotspotů (vzorec z kapitoly 4, d ≈ 140 m). Přesnost je výpočet ✔, **procenta pokrytí jsou hrubý odhad ≈** z hustoty bodů a předpokládaného rozložení lokalit (město 55 %, vesnice 20 %, pole 17 %, les 8 %), ne statistika.

| Stupeň | Postup | Přesnost v protějším rohu (1σ) | Pokrytí lokalit ČR (≈, kumulativně) |
|---|---|---|---|
| 1 / 1+ | 2–4 přesné body (katastr KK 3, bodové pole, DTM) na dvou stranách plochy; 1+ navíc vzdálený cíl ≥ 1 km | 0,26–0,40 m; s cílem 0,16–0,29 m | ≈ 63 % |
| 2 | 3–4 body z ortofota; splní 0,5 m jen se vzdáleným cílem | bez cíle 0,53–0,79 m; s cílem 0,23–0,39 m | ≈ 83 % |
| 3 | 1 známý bod + vzdálený cíl (azimut) + vlastní kolíky na okraji pro kontrolu driftu | 0,19–0,47 m (bez driftu) | ≈ 93 % |
| 4 | Slunce jako zdroj azimutu (jen za jasna) + průměrovaná GPS | samo 1–2 m; s jedním známým bodem jako stupeň 3 | ≈ 95 % |
| 5 | obejít plochu zvenku, GPS + ARKit | 2,6–7,9 m | zbytek ≈ 5 % (hlavně les), **0,5 m nesplní** |

Na 99 % se s iPadem bez dalšího přijímače nedostaneme. Ve zbylých případech aplikace ukáže velkou rezervu a hlavní ochranou je dozimetr. Řešením by byl externí přijímač GNSS RTK (CZEPOS, chyba 2–3 cm), ten ale zadání nepovoluje.

### Automatický výběr bodů

1. **Python stáhne** pro okolí plochy (okraj + 5–40 m, vzdálené cíle do 5 km): katastr (VFK, SHP), bodové pole (REST), v Praze DTM IPR, OSM cíle (stožáry, věže, komíny, kostely) a výřez ortofota.
2. **Převede** souřadnice z S-JTSK do EPSG:3045 přes grid ČÚZK (viz kapitola 6).
3. **Ohodnotí** každý bod: přesnost (KK 3 a bodové pole nejlépe; KK 8 a body bez známého kódu kvality vyřadit), jestli je v terénu na co ťuknout (roh, hřeb, poklop), jestli se k němu dá dojít **bez vstupu** do nebezpečné plochy, a u vzdálených cílů vzdálenost a viditelnost.
4. **Vybere** kombinaci 2–4 bodů a 0–2 cílů s nejmenší předpovězenou chybou v nejvzdálenějším rohu plochy (body na dvou stranách, rozestup ≥ 80 m).
5. **Uloží GeoJSON** pro aplikaci: poloha, typ, zdroj, přesnost, popis a odkaz na místopis nebo výřez ortofota, pořadí stupňů kaskády a předpovězená přesnost. Aplikace body ukáže na mapě a v AR, po zaměření spočítá Helmert, ukáže odchylky a bod s hrubou chybou vyřadí.

### Co zatím není ověřené

- ≈ **Procenta pokrytí** v kaskádě (odhad, ne měření na náhodném vzorku lokalit).
- ≈ U velké části bodů v otevřeném VFK **chybí kód kvality** (ve vzorcích 60–98 %). Proč, nevíme. Takový bod nebrat automaticky jako přesný, ověřit barvu ve WMS `podrobne_body_barevne`.
- ≈ Kolik bodů bodového pole je v terénu zničených (odhad 20–40 % ve městě).
- ≈ Přesnost ručního označení bodu na ortofotu a polohy stožárů a věží v OSM.
- DTM krajů se rychle doplňuje (vyhláška 193/2026 Sb. platí od 18. 11. 2026), stav na venkově se může změnit.

## Podrobné reporty a poznámky

- [`fuze-polohy-gps-arkit.md`](fuze-polohy-gps-arkit.md): průběžné zpřesňování GPS/ARKit/kompasem, rozdíly výzkumného modelu proti aktuální aplikaci, nejistota a postup měření v terénu; součástí jsou [reprodukovatelné syntetické experimenty](sim-fuze-polohy/README.md).
- [`orientace-ipadu-bez-vstupu.md`](orientace-ipadu-bez-vstupu.md): **hlavní report** (ověřený kontrolním agentem): tabulka metod, postup, MVP aplikace, testy, ověřovací výpočty a rozpory mezi zdroji.
- [`control-points-accuracy.md`](control-points-accuracy.md): přesnost kontrolních bodů při kalibraci: kolineární body u NTK, naměřené chyby z iPadu, zdroje přesnějších bodů, co přidat do aplikace a postup do terénu.
- [`geolokovane-ar-presnost.md`](geolokovane-ar-presnost.md): starší obecná rešerše geolokovaného AR (podobné projekty, chyby senzorů, kalibrace na kolících). Počítá ještě se vstupem do plochy, v tom ji nahrazuje hlavní report.
- [`notes/orientace-bez-vstupu/`](notes/orientace-bez-vstupu/): dílčí poznámky (akademické metody, kalibrace z okraje, spotřebitelské aplikace, vzdálené body a Slunce, zarovnání podle okolí, [zdroje bodů dostupné v ČR](notes/orientace-bez-vstupu/body-dostupne-vsude.md)).
- [`notes/geolokovane-ar/`](notes/geolokovane-ar/): dílčí poznámky ke starší rešerši (ARKit na iPadu, kalibrační metody, komerční GIS AR, radiační AR projekty). Tyto poznámky jsou v angličtině, ostatní dokumentace je česky.
