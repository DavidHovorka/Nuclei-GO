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

## Podrobné reporty a poznámky

- [`fuze-polohy-gps-arkit.md`](fuze-polohy-gps-arkit.md): **průběžné zpřesňování polohy** filtrem (EKF), který spojí GPS, pohyb z ARKitu, kompas, kontrolní body a věž. Řeší hrubý start, drift mezi kalibracemi, restart ARKitu a nejistotu pro rezervu r. Obsahuje simulaci ([`sim-fuze-polohy/`](sim-fuze-polohy/README.md)) a co z dat pro polohu plyne.
- [`orientace-ipadu-bez-vstupu.md`](orientace-ipadu-bez-vstupu.md): **hlavní report** (ověřený kontrolním agentem): tabulka metod, postup, MVP aplikace, testy, ověřovací výpočty a rozpory mezi zdroji.
- [`geolokovane-ar-presnost.md`](geolokovane-ar-presnost.md): starší obecná rešerše geolokovaného AR (podobné projekty, chyby senzorů, kalibrace na kolících). Počítá ještě se vstupem do plochy, v tom ji nahrazuje hlavní report.
- [`notes/orientace-bez-vstupu/`](notes/orientace-bez-vstupu/): dílčí poznámky (akademické metody, kalibrace z okraje, spotřebitelské aplikace, vzdálené body a Slunce, zarovnání podle okolí).
- [`notes/geolokovane-ar/`](notes/geolokovane-ar/): dílčí poznámky ke starší rešerši (ARKit na iPadu, kalibrační metody, komerční GIS AR, radiační AR projekty). Tyto poznámky jsou v angličtině, ostatní dokumentace je česky.
