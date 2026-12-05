# Strážci měsíčního svitu

Analytická pipeline pro radiační průzkum (úrovně 0–3), funkční webový 3D přehled nad terénem a ortofotem (úroveň 4) a nativní AR prohlížeč výsledků pro iPad pro HackFJFI 2026, úloha 4: **Ukažte mi hotspoty!**

Cílem je převést simulovaná gama-spektrometrická měření na geografické mapy záření, určit, které z kandidátních radionuklidů jsou přítomny, a zobrazit výsledky ve 3D a v rozšířené realitě (AR) venku v terénu.

## Aktuální stav

**Nově: krok `view3d` vytváří přenositelný stolní 3D model**, s terénem DMR5G a ortofotem ČÚZK, izoliniemi, rastrem dávky a přepínatelnými mapami radionuklidů. Je ověřený na poskytnutých datech i na jiné syntetické lokalitě s nečtvercovou mřížkou. [Postup, metodu a omezení](#3d-stolní-prohlížeč-úroveň-4) popisuje samostatná kapitola níže. Pro odevzdání úrovně 4 **stále musí člověk natočit demonstrační video `results/tabletop.mp4`**; screenshot není video ani měření přesnosti AR.

Repozitář obsahuje zadání, poskytnuté datasety, projektovou dokumentaci, generátor syntetických testovacích datasetů, analytickou pipeline v Pythonu, výpočetní jádro [`app/HotspotCore`](app/HotspotCore/README.md) a nativní aplikaci pro iPad [`app/HotspotAR`](app/HotspotAR/README.md). Analytická pipeline v `hotspots/` je **hotová pro úrovně 0 až 3 včetně exportů** (`results.kmz`, GeoTIFF, GeoJSON, PNG překryvy a `manifest.json` pro prohlížeč) a ověřená na poskytnutých i syntetických datech. Aplikace načítá manifest, dávkové i nuklidové vrstvy a PNG rastry bez překompilování; nové importy mají seskupené přepínače a přidávají se ke kolekci. Chování nových vrstev na fyzickém iPadu v terénu ještě nebylo ověřeno. Architektura a milníky níže popisují celkový plán; spustitelnou část popisují kapitoly [Spuštění analýzy](#spuštění-analýzy), [Import analytických výsledků do iPadu](#import-analytických-výsledků-do-ipadu), [Syntetické testovací datasety](#syntetické-testovací-datasety) a [dokumentace aplikace](app/HotspotAR/README.md).

- [Úplné zadání úlohy 4](assignments/4/ASSIGNMENT.md): závazné požadavky a bodování.
- [Archiv s datasetem](assignments/4/Dataset.zip): poskytnutá simulovaná měření.
- [Společný postup od dat po AR](docs/workflow.md): úplný návod pro nový dataset, jednotlivé kroky, kontrolu výstupů, skutečný import do aplikace a kalibraci na známých bodech.
- [Průzkum datasetu](docs/dataset.md): struktura dat, ověřené vlastnosti a nalezené anomálie.
- [Syntetické datasety](docs/synthetic-dataset.md): generátor vlastních testovacích dat se známou pravdou.
- [Energetická okna radionuklidů](docs/windows.md): volba oken pro čisté četnosti a naměřené posuny, šum a přeslechy.
- [Automatická detekce radionuklidů](docs/nuclides.md): metoda vyhodnocení úrovně 2, ověření na syntetických scénářích a detekční meze.
- [Jak přispět](CONTRIBUTING.md): rychlý kontext pro nové přispěvatele, práce podle issues, sestavení do iPadu skriptem `scripts/ipad_install.sh`.
- [Informace o akci](INFO.md): harmonogram a pokyny k odevzdání.
- [Shrnutí úloh](TASKS.md): česká shrnutí s jasně označenými vysvětlujícími doplňky.
- [Rešerše orientace iPadu v terénu](docs/research/README.md): **hotová**. Jak přesně umístit mapu v AR bez vstupu do nebezpečné plochy, viz [Orientace iPadu v terénu](#orientace-ipadu-v-terénu).
- [Fúze GPS, ARKitu a kompasu](docs/research/fuze-polohy-gps-arkit.md): vztah výzkumného modelu ke skutečné aplikaci, reprodukovatelné syntetické experimenty a postup ověření v terénu.
- [Terénní test před NTK](docs/ntk-test.md): porovnání dvou ploch před Národní technickou knihovnou podle bodů ČÚZK a OSM (vybrána strana k parku u vchodu NTK 1) a opakovatelný **syntetický** balíček pro iPad se skutečnými body ČÚZK. Radiace v něm je vymyšlená, ne naměřená u NTK.
- [Kontrolní body pro kalibraci AR](#kontrolní-body-pro-kalibraci-ar-úroveň-5): krok `controlpoints` najde veřejné body ČÚZK a vzdálené cíle z OSM kolem plochy a zapíše `results/site.json` pro aplikaci.
- [Nativní iPad AR prohlížeč (`app/HotspotAR`)](app/HotspotAR/README.md) a [výpočetní jádro (`app/HotspotCore`)](app/HotspotCore/README.md): implementované. Postup importu, kalibrace a ověření je v dokumentaci aplikace; instalace sama nepotvrzuje přesnost AR.
- [Nástroj `hotspot-replay`](app/HotspotAR/README.md#přesnost-kalibrace-ze-záznamu-hotspot-replay): ze senzorového záznamu z iPadu spočítá na Macu přesnost kalibrace (časová řada θ, polohy a σ, chyby kontrolních bodů). Spuštění: `swift run --package-path app/HotspotAR/Support hotspot-replay <soubor>`.

Celá textová dokumentace repozitáře (README, `INFO.md`, `AI_USE.md`, `TASKS.md` a `assignments/*/ASSIGNMENT.md`) je v češtině. Původní anglické znění je v historii gitu. Binární podklady od organizátorů (`.pptx`, `.pdf`, `.docx`, `.zip`) a datové soubory zůstaly beze změny.

Postup spuštění a testování nativní iPad aplikace je v [`app/HotspotAR/README.md`](app/HotspotAR/README.md).

## Import analytických výsledků do iPadu

**Aktuální implementace:** HotspotAR načítá `manifest.json`, dávkové i nuklidové polygony a georeferencované PNG rastry. Nové vrstvy zatím nebyly vizuálně ani přesností ověřeny na fyzickém iPadu.

1. Spusťte `.venv/bin/python -m hotspots --config config.yaml --steps export` a ponechte `outputs.png_overlays: true`.
2. Přeneste celou složku `results/`, včetně `maps/`, do Souborů na iPadu. Použijte **Clear all layers → Import → Analysis results folder / manifest** a vyberte složku. Výběr samotného manifestu funguje pouze tam, kde poskytovatel Souborů povolí číst jeho sourozence.
3. Vrstvy mají vlastní přepínače, názvy, úrovně a jednotky: dávka `level_uSv_h` v µSv/h, nuklidy `level_cps` v counts/s. Prázdné nuklidové obrysy zůstávají v seznamu. **GeoJSON layer** umožňuje vybrat více souborů a přidává je místo nahrazování kolekce; dosavadní viditelnost se zachová.
4. Pro druhý dataset vymažte vrstvy a vyberte jeho výsledkovou složku. Počátek se odvodí z `grid.centre_lonlat`, nové sestavení aplikace není potřeba. Kalibraci proveďte znovu. Import nového `site.json` záměrně mění lokalitu a vrstvy vymaže.

Kontrolní body lze přibalit jako `results/site.json`. Volitelné odkazy `site` a `control_points` v manifestu přidají místopisná metadata z `control_points.geojson` a PNG výřezy. Karty v **Calibration** zobrazují původ bodu (syntetický, registr, mapa, import), poznámku, σ, zdroj, místopis, přibližnou vzdálenost podle GPS a **Sample**. Nahoře jsou nezaměřené body do 50 m seřazené podle vzdálenosti, pod nimi zaměřené a vyřazené body s rezidui bez ohledu na vzdálenost; vzdálenější body, ruční výběr při chybějící nebo staré GPS a vzdálené cíle jsou ve sbalených sekcích ([výběr kalibračních bodů](app/HotspotAR/README.md#výběr-kalibračních-bodů)). Vrstvy a nastavení jsou také ve sbalených sekcích se souhrnem v hlavičce a rychlá telemetrie je oddělená od zbytku panelu, aby se při živém AR neškubalo scrollování ([ovládací panel](app/HotspotAR/README.md#ovládací-panel-v-ar)). Po třech zaměřených bodech se odchylka nad 3σ označí **Suspicious**; **Exclude and refit** přepočte zarovnání bez vybraného bodu, pokud zůstanou dva odlišné body. [Přesný kontrakt a omezení](app/HotspotAR/README.md#karty-kontrolních-bodů-a-volitelné-soubory) popisuje dokumentace aplikace. Tyto změny nebyly ověřeny na fyzickém iPadu.

### Test v terénu mimo skutečnou lokalitu

Data z poskytnutého datasetu leží na Letné. Pro test jinde aplikace celou lokalitu (kontrolní body i všechny vrstvy) přesune tuhou transformací bez změny měřítka:

1. `python -m scripts.make_field_test_site --side 5 --out site-field-5m.json` vytvoří `site.json` s rovnostranným trojúhelníkem A, B, C o straně `--side` metrů. A leží 25 m jižně od středu mřížky (`--south`), mimo hlavní hotspot; B je východně od A a C severně od úsečky AB, směrem k hotspotu. Skript bere střed mřížky z `results/manifest.json` a vyžaduje EPSG:3045.
2. Na volné ploše vyznačte stejný trojúhelník páskou: AB = BC = CA = strana. C leží **vlevo** od směru A → B. Pro plný 100 × 100 m dataset je potřeba velká volná plocha; menší plocha stačí na test části mapy kolem bodů.
3. V aplikaci: **Import → Site / calibration JSON** (soubor z kroku 1), počkejte na GPS a kompas, postavte se na A, zamiřte kamerou podél pásky na B a stiskněte **Place site here**. `SitePackage.placed(anchor:toward:at:bearingDeg:)` nastaví `relocation` tak, aby A leželo na aktuální poloze GPS a směr A → B odpovídal směru kamery podle filtru. Pak **Import → Analysis results folder / manifest**; vrstvy převezmou stejný přesun. Při stisku po importu vrstev se přesunou i ony.
4. Zaměřte A a B tlačítky **Sample**. Tím se mapa přichytí k pásce a chyba GPS a kompasu z kroku 3 přestane hrát roli. Oranžová značka C ukáže nezávislou kontrolu přesnosti.

### Syntetický test před NTK

Pro terénní test v Praze-Dejvicích je připravený balíček se **syntetickými** (vymyšlenými) radiačními daty v měřítku 1:1 na předprostoru u vchodu NTK 1. Kontrolní body jsou skutečné body ČÚZK na skutečných souřadnicích. Radiace není naměřená u NTK, na místě žádné zdroje nejsou.

1. `.venv/bin/python -m scripts.compare_ntk_sites` porovná stranu k parku (NTK 1) a stranu k univerzitám (NTK 4) ve stejném okruhu 120 m. Dotaz z 5. 12. 2026 dal 3 body PPBP u parku, z toho 2 do 50 m na protilehlých stranách. U univerzit to byly 4 body PPBP, ale žádný do 50 m. Vybrána byla strana k parku. Výsledky, chyby služeb a kritéria jsou v [docs/ntk-test.md](docs/ntk-test.md). Existenci značek je třeba potvrdit v terénu.
2. `.venv/bin/python -m scripts.make_ntk_package --out synthetic/output/ntk-forecourt` offline vygeneruje scénář `synthetic/scenarios/ntk_forecourt.json` a spustí analýzu. Pak sestaví složku `ipad/NTK-SYNTHETIC-DATA` (+ ZIP) s manifestem, vrstvami a `site.json`. Ten obsahuje kalibrační body `PPBP-729272-1055` a `PPBP-729272-539` a oddělený nezávislý kontrolní bod `CHECK-PPBP-729272-1054` (souřadnice zmražené v `synthetic/ntk_control_points.json`). Vše je označené jako syntetické.
3. Na iPadu: **Import → Analysis results folder / manifest** a celá složka. Vlastní `site.json` balíčku od verze 0.1.8 vždy nahradí dříve zapamatovanou lokalitu i vrstvy, **Clear all layers** předem už není nutné. Musí se ukázat oranžový pruh SYNTHETIC DEMO. Kontrolní bod `CHECK-…` (v aplikaci „Check point 1“) se nezaměřuje. Celý postup včetně restartu a návratu k jinému datasetu je v [docs/ntk-test.md](docs/ntk-test.md#6-načtení-do-ipadu). Na fyzickém iPadu zatím neověřeno.

### Mapa s ortofotem a body z leteckého snímku

Tlačítko **Map** otevře mapu s ortofotem ČÚZK (CC BY 4.0, © ČÚZK), obrysem plochy, volitelnými izoliniemi, kontrolními body barevně podle σ, fajfkami u zaměřených bodů a polohou uživatele. Klepnutí na bod ukáže vzdálenost a směr („22 m, 40° right“) a poznámku. Dlouhý stisk přidá zemní kontrolní bod se σ 0,3 m v EPSG:3045, který jde hned zaměřit v AR, smazat a exportovat v `site.json`. Bez sítě chybí jen dlaždice. Podrobnosti v [dokumentaci aplikace](app/HotspotAR/README.md#mapa-s-ortofotem-a-kontrolní-body-z-leteckého-snímku).

GPS (jednotky metrů) a kompas (10–20°) určují jen hrubé první umístění; po zaměření dvou bodů filtr kompas ignoruje a GPS jen pomalu doplňuje polohu. Na fyzickém iPadu venku zatím nebylo ověřeno.

### Kontrolní body v okolí přímo z iPadu

Mapa v aplikaci sama podle GPS hledá veřejné body do 50 m od iPadu: geodetické body ČÚZK (PPBP, ZPBP, ZhB z `BodovaPole`) a vybrané bodové prvky OpenStreetMap (poklopy, hydranty, patky lamp a sloupů, hraniční kameny, body `survey_point`). Body ukáže na mapě s navigací a místopisem, po **Use for calibration** je přidá do lokality a lze je zaměřit v AR přes **Sample**. Službám se posílá poloha zaokrouhlená asi na 20 m, hledání jde vypnout a výsledky zůstávají jen v paměti. Body ČÚZK mají na iPadu σ ≈ 1 m (Helmertova transformace S-JTSK → ETRS89 na serveru ČÚZK), body OSM σ 3 m; přesnější body s opravnou tabulkou dál připravuje Python krok `controlpoints`. Podrobnosti a omezení v [dokumentaci aplikace](app/HotspotAR/README.md#veřejné-kontrolní-body-do-50-m-od-ipadu-automaticky-na-zařízení). Na fyzickém iPadu zatím neověřeno.

### Jak import funguje a kde je kód

- `app/HotspotCore/Sources/HotspotCore/AnalysisManifest.swift`: parser schématu 1 načítá `geojson.path` a `overlay.path`, kontroluje jednotky, úrovně, rohy a relativní odkazy. Manifest je atomický; neúspěšný import nesmaže předchozí kolekci. Více vybraných GeoJSON souborů se zpracovává jednotlivě a předchozí úspěšné importy zůstávají.
- `app/HotspotCore/Sources/HotspotCore/LayerCollection.swift`: přidání vrstev a souhrnné limity kolekce. `app/HotspotAR/App/LayerImport.swift` navíc odmítá symlinky ven ze zvolené složky a kontroluje PNG.
- `app/HotspotAR/App/LayerListView.swift`: seskupí úrovně každé vrstvy pod jeden přepínač a nabídne **Clear all layers**. `GroundTexture.swift` vytvoří texturovaný čtyřúhelník, který `OverlayRenderer` umístí stejným zarovnáním jako obrysy. PNG už exportuje Python, takže není potřeba druhý exporter ani samostatný soubor mezí: georeference je `quad_lonlat` v pořadí JZ–JV–SV–SZ a obraz je severem nahoru.
- `scripts/generate_ar_fixtures.py`: skutečným `synthgen` a analytickým exportem obnoví dvě malé syntetické fixture ve `app/HotspotCore/Tests/HotspotCoreTests/Fixtures/`. Mají 12 × 8 m, krok 2 m a různé středy mřížky; neobsahují měřená data. Swift ověřuje oba manifesty, PNG, dávkové a nuklidové úrovně, společný přesun, přidávání i chybové vstupy. Python kontroluje kompatibilitu fixture s exportním kontraktem.

**Jeden přesun:** všechny importy používají `SitePackage.Relocation` (`dE`, `dN`, `rotationDeg`, `pivot`, kladná rotace proti směru hodinových ručiček v projektované rovině) a společnou funkci `SitePackage.placed`. První manifest po vymazání odvodí přesun ze svého zdrojového a cílového bodu. Kladné stupně manifestu jsou po směru hodinových ručiček vůči skutečnému severu; převod zahrnuje změnu znaménka i rozdíl konvergence poledníků. Při přidávání do neprázdné kolekce nebo po výslovném importu lokality má dosavadní lokalita a přesun přednost, nevzniká druhá konfigurace. Pro vlastní kontrolní body nahrajte `site.json` a pak manifest. Změnu přesunu či datasetu začněte vymazáním vrstev.

### Ověření jiného datasetu a omezení

Obnova malých fixture: `.venv/bin/python -m scripts.generate_ar_fixtures`. Plný scénář `synthetic/scenarios/other_grid.json` byl také vygenerován, analyzován krokem `export` a jeho manifest načten Swift parserem: 81 × 121 bodů, 2 zdroje, jiná poloha, krok i pořadí řádků. Test: `HOTSPOT_SYNTHETIC_RESULTS="$PWD/synthetic/output/results" swift test --package-path app/HotspotCore`; bez této proměnné se pouze externí integrační test přeskočí. Obě drobné fixture se testují vždy. Postup opakování je v [dokumentaci aplikace](app/HotspotAR/README.md).

Po integraci aktuálních kalibračních markerů z `main` prošlo 613 Python testů, 58 testů Core včetně plného syntetického manifestu a 29 testů Support. Prošly také `cmp AGENTS.md CLAUDE.md`, `ruff check .`, `ruff format --check .` a nepodepsané sestavení iOS pro zařízení. Bez externího syntetického adresáře se jeden z 58 testů Core záměrně přeskočí. Žádné z těchto ověření nenahrazuje terénní měření.

- Podporováno je schéma manifestu 1, WGS 84 a okolí UTM 33N (6–24° východně, 0–84° severně). Limity jsou 32 MiB součtu souborů jednoho manifestu a uložených PNG, 64 položek manifestu, 256 vykreslovaných položek a celkem 4000 polygonových vrcholů. Vrcholy musejí být do 10 km od počátku. Neplatný nebo nadlimitní import se odmítne.
- PNG má nejvýše 4096 × 4096 pixelů (kontrola z hlavičky). Do AR se všechny rastry dekódují zmenšené mimo hlavní vlákno na společný rozpočet 8 Mpx, nejvýš 2048 px na stranu ([podrobnosti](app/HotspotAR/README.md#paměť-a-výkon-v-terénu)). Rastry mají vlastní průhlednost 0,6 a společný posuvník průhlednosti. Při `outputs.png_overlays: false` se načtou pouze polygony; GeoTIFF se přímo nedekóduje. Jde o rovinu země, ne 3D terén. Nuklidové rastry používají exportované barvy; nuklidové polygony zatím jednotnou fialovou a textové úrovně místo úplné RGBA legendy.
- Senzorový záznam (JSONL) nese i vrstvy z manifestu: polygony přímo v kontextu záznamu, PNG rastry jen odkazem (cesta ve složce výsledků a SHA-256). Při přehrání se rastr načte ze zapamatované složky výsledků, jen pokud se soubor nezměnil; jinak se vynechá s varováním. Staré záznamy bez vrstev se dál přehrají.
- Aplikace při spuštění obnoví pouze poslední lokalitu s referenčními body. Vrstvy je nutné importovat pro každý běh znovu. **New run** vyčistí kalibraci, vzorky, přehrávání a vrstvy; předchozí záznamy zůstanou na disku. Podrobnosti v [dokumentaci aplikace](app/HotspotAR/README.md#zapamatování-dat-mezi-spuštěními).

## Spuštění analýzy

Potřebujete Python 3.12 nebo novější. Všechny příkazy spouštějte z kořene repozitáře.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m hotspots --config config.yaml
```

Repozitář získáte příkazem `git clone https://github.com/HackFJFI-2026/strazci-mesicniho-svitu.git`, potom přejděte do `strazci-mesicniho-svitu`. Na Windows aktivujte prostředí příkazem `.venv\Scripts\activate` v `cmd.exe` a místo `.venv/bin/python` / `.venv/bin/pip` níže použijte `.venv\Scripts\python.exe` / `.venv\Scripts\pip.exe`. Pro plně offline vykreslení nastavte `overview.basemap: null`; balíčky je nejprve nutné nainstalovat.

Pipeline čte poskytnutý dataset přímo z archivu `assignments/4/Dataset.zip`, není potřeba ho rozbalovat. Výstupy zapíše do složky `results/`:

| Soubor | Úroveň | Obsah |
| --- | --- | --- |
| `results/rough.png` | 0 | rastr dávkového příkonu H*(10) nad leteckou podkladovou mapou (při nedostupné síti bez podkladu) |
| `results/overview_geotiff.png` | 0 | samostatně vykreslený poskytnutý GeoTIFF nad mapou, nezávislý na `dose.source`; legenda µSv/h, měřítko, sever a CRS |
| `results/overview_geotiff_uSv_h.tif` | 0 | hodnoty GeoTIFFu převedené ze Sv/h do µSv/h, sever nahoře, EPSG a středy pixelů na bodech mřížky; přímo pro QGIS |
| `results/isolines_total.geojson` | 1 | polygony oblastí, kde H*(10) dosahuje alespoň dané úrovně; vlastnost `level_uSv_h`, WGS 84 (RFC 7946) |
| `results/isolines_total_summary.json` | 1 | přehled úrovní: zda byla dosažena, plocha, počet polygonů; porovnání GeoTIFFu s CSV |
| `results/isolines_total.png` | 1 | rastr dávkového příkonu H*(10) s vyznačenými izoliniemi |
| `results/summary_spectrum.png` | 2 | sumární spektrum všech bodů (logaritmická osa) s identifikovanými píky a vyznačenými okny |
| `results/hot_vs_cold_spectra.png` | 2 | průměrné spektrum horkých a chladných bodů |
| `results/nuclide_fits.png` | 2 | rozdílová spektra a gaussovské fity píků v nejsilnějších kandidátních místech |
| `results/nuclides.md`, `results/nuclides.json` | 2 | verdikty přítomnosti všech kandidátních radionuklidů, popis metody, koeficienty strippingu, pozorování anomálie dávky a nevysvětlené místní píky |
| `results/maps/<nuclide>_cps.tif` | 3 | čistá četnost [cps] v oknech radionuklidu po strippingu (nevyhlazená, sever nahoře, `NaN` v chybějících bodech) |
| `results/maps/<nuclide>_cps.geojson` | 3 | vyplněné izolinie vyhlazené čisté četnosti nad pozadím mapy; vlastnost `level_cps`, WGS 84 |
| `results/maps/<nuclide>_cps.png` | 3 | RGBA překryv pro prohlížeč (1 pixel na bod mřížky, pod nejnižší úrovní průhledný) |
| `results/maps/nuclide_maps.png` | 3 | souhrnný obrázek map všech kandidátních radionuklidů s vyznačenými izoliniemi |
| `results/view3d/index.html`, `results/view3d/scene.json` | 4 | interaktivní 3D terén s vloženými texturami a vrstvami; malá metadata zdroje, rozsahu a fallbacků |
| `results/control_points.geojson` | 5 | všichni kandidáti na kontrolní body (ČÚZK bodová pole, lomové body katastru, vzdálené cíle z OSM) s `id`, `kind`, `source`, `sigma_m`, `quality`, `note`, `description_url`, souřadnicemi EPSG:3045 a důvodem (ne)výběru; WGS 84 |
| `results/site.json` | 5 | vybrané kontrolní body pro iPad ve [schématu aplikace](app/HotspotAR/README.md#schéma-sitejson) (EPSG:3045) |
| `results/control_points/<id>.png` | 5 | výřez ortofota ČÚZK 30 × 30 m s křížkem na vybraném zemním bodu (commituje se, PNG s paletou 256 barev, asi 120–150 kB) |
| `results/dose_uSv_h.tif`, `results/dose_uSv_h.png` | export | nevyhlazený rastr H*(10) v µSv/h (zdroj podle `dose.source`) a RGBA překryv s pevnou bezpečnostní barevnou škálou |
| `results/results.kmz` | export | balíček pro Google Earth se všemi překryvy a polygony |
| `results/manifest.json` | export | strojový kontrakt pro AR prohlížeč (vrstvy, barevné škály RGBA, rohy rastrů, `relocation`) |

Parametrem `--steps` lze spustit jen vybrané kroky (`overview`, `isolines`, `spectra`, `maps`, `view3d`, `controlpoints`, `export`), například `python -m hotspots --steps spectra maps`. Vybrané kroky se spustí vždy v uvedeném pořadí pipeline a každý jen jednou. Výchozí běh zahrnuje i `view3d` a `controlpoints`; samotný `export` je nespouští, aby implicitně nestahoval mapy. Manifest odkazuje na 3D výstupy pouze tehdy, když `view3d` proběhl ve stejném běhu.

### Notebook

Praktický průchod úrovněmi 0 až 3 nabízí [analytický notebook](notebooks/analysis_walkthrough.ipynb).
V aktivovaném prostředí s Pythonem 3.12 nebo novějším spusťte z kořene repozitáře:

```bash
pip install -r requirements-notebook.txt
python -m jupyterlab notebooks/analysis_walkthrough.ipynb
```

Zvolte **Run → Run All Cells**. Notebook používá balíček `hotspots`, čte `config.yaml`
a poskytnutý archiv, po instalaci běží offline bez mapových podkladů. Parametry
`CONFIG_PATH` a `OUTPUT_DIR` jsou nahoře; výchozí výstup je nová dočasná složka,
nikoli `results/` ani `assignments/`. Před uložením pro commit vymažte výstupy buněk
a počítadla spuštění přes **Kernel → Restart Kernel and Clear Outputs of All Cells**.

### 3D stolní prohlížeč (úroveň 4)

```bash
python -m hotspots --config config.yaml --steps view3d export
```

Vznikne jediný soubor `results/view3d/index.html`, který stačí otevřít v prohlížeči (Chrome, Firefox, Safari i na iPadu). Data, ortofoto (JPEG) a knihovna **Three.js 0.160.1 (MIT)** jsou vložené přímo v HTML, takže prohlížeč funguje i **bez internetu** a bez lokálního serveru (`view3d.library: inline`). Soubor lze přenést na jiný počítač bez CSV, TIFFu či adresáře `maps/`; pro poskytnutá data má asi 2 MB. Síť je potřeba jen při generování (DMR5G a ortofoto ČÚZK). V Gitu je jen malý `scene.json` a obrázek, ne velké HTML; po checkoutu je proto nutné výstup vygenerovat. `export` přidává dokumenty `view3d` a `view3d_scene` do `results/manifest.json`.

![3D model poskytnutého průzkumu: diorama s ortofotem, skleněná plocha dávky v logaritmické výšce, izolinie a hotspoty](docs/img/tabletop-3d.png)

Rozhraní prohlížeče je česky; všechny jeho texty jsou v `hotspots/text/view3d_cs.yaml`. Prohlížeč má dva režimy (přepínač nahoře):

- **Volné prohlížení** – terén s ortofotem jako vyříznutý blok na podstavci (přepínač Terén: Rovina, nebo Reliéf ve skutečném převýšení; boky bloku jsou dekorativní). Nad ním průsvitná „skleněná“ plocha zvolené veličiny: výška = hodnota v **logaritmickém měřítku** (osa v JZ rohu, legenda uvádí kolik metrů odpovídá desetinásobku), barvy = stupňovitá škála pipeline. Izolinie dávky jsou svítící linie na terénu, hotspoty mají popisek s naměřeným maximem a nuklidy, které jsou v místě významné. Přepínat lze dávku a každý nakonfigurovaný nuklid; nedetekovaný nuklid nemá plochu, jen šrafovanou desku „NEDETEKOVÁN“ se skóre a prahem. Klik na hotspot k němu přiblíží kameru.
- **Komentovaná prohlídka** – automatická prohlídka v pěti kapitolách (lokalita a měřicí síť → pole dávky → izolinie → verdikty a přiřazení nuklidů k hotspotům → přehled) s titulky generovanými z dat. Hodí se pro prezentaci i pro nahrání `results/tabletop.mp4`.

**Ovládání:** tažení otáčí, kolečko přibližuje, pravé tlačítko posouvá. Volné prohlížení: `1–9` volí veličinu, `T` zapíná pomalé otáčení (po interakci se samo pozastaví), `R` výchozí pohled, `P` pohled shora. Radionuklidy se prohlížejí jednotlivě ve volném prohlížení, se stejnou kamerou a vlastní legendou. Komentovaná prohlídka: mezerník spustí/pozastaví, šipky a `1–5` přepínají kapitoly, `E` přejde do volného prohlížení. `H` skryje panely (čistý obraz pro video).

**Parametry URL pro screenshoty a video:** `?mode=explore|story`, `?shot=hero|close|low|top` (pevná kamera, bez animací), `?q=<veličina>` (např. `Cs-137`), `?mode=story&t=<sekundy>` (přesně daný snímek prohlídky bez reálného času; `window.__viewerReady` je `true`, když je snímek vykreslený), `?terrain=0|1` pro rovinu nebo skutečný reliéf a `?lite=1` pro slabší zařízení. Staré odkazy `?mode=nuclides` otevřou volné prohlížení. Komentovaná prohlídka vždy používá skutečné převýšení a po návratu obnoví nastavení volného prohlížení. Prohlídku tak lze vyrenderovat snímek po snímku v headless prohlížeči a složit pomocí `ffmpeg`.

**Konfigurace `view3d` v `config.yaml`:**

| Klíč | Význam |
| --- | --- |
| `dem_path` | Volitelný lokální jednopásmový GeoTIFF s výškami v metrech a platným CRS; relativní vůči konfiguraci. Má přednost před URL. |
| `dem_url` | HTTPS ArcGIS ImageServer s `exportImage` a neobarvenými výškami `F32`; výchozí DMR5G ČÚZK, lze použít i službu `dmr4g`. `null` bez lokálního DEM znamená rovinu. |
| `orthophoto_url`, `orthophoto_layer` | HTTPS WMS 1.1.1, vrstva a PNG v EPSG:3857; výchozí ČÚZK `arcgis1/services/ORTOFOTO/MapServer/WMSServer`, vrstva `"0"`. `null` vypíná stahování. |
| `attribution` | Uvedení poskytovatelů a licencí pro zvolené zdroje, zobrazené v prohlížeči. Při změně poskytovatele upravte. |
| `margin_m` | Okraj za rozsahem rastru; výchozí 80 m. Okolí je pouze mapový kontext, měřená plocha zůstává označena přerušovanou čarou. Žádné souřadnice lokality nejsou v kódu prohlížeče. |
| `resolution`, `texture_size` | Počet vrcholů DEM v obou osách (8–512, výchozí 128) a pixelů ortofota na delší straně (8–2048, v konfiguraci 1536). Pro nečtvercový průzkum se zachovají skutečné poměry stran v metrech. |
| `timeout_s` | Timeout mapového požadavku, výchozí 10 s; odpověď je omezená na 32 MiB. |
| `library` | `inline` (výchozí) vloží Three.js z `hotspots/vendor/three/` do HTML, `cdn` ho načítá z jsDelivr (menší soubor, ale potřebuje internet). |
| `texture_format` | `jpeg` (výchozí, menší) nebo `png` (bezztrátové) ortofoto v HTML. |
| `max_grid_nodes` | Mřížky hodnot nad tento počet uzlů se před vložením zředí celočíselným krokem (dávka maximem, nuklidy průměrem); výchozí 65 536. |
| `max_peaks` | Nejvýše tolik hotspotů dávky se v prohlížeči popíše; výchozí 6. |

**Metoda a souřadnice:** `hotspots/view3d.py` odvodí bbox z mřížky včetně půl kroku po obvodu a přidá okraj. Načte georeferencovaný DEM a pomocí Rasterio/GDAL jej bilineárně převzorkuje do `input.crs`; vzdálené služby dostávají bbox převedený do EPSG:3857. Stejně reprojektuje ortofoto. Souřadnice se posunou do lokálního středu (východ = X, nahoru = Y, sever = −Z), takže WebGL nepočítá ve velkých UTM číslech. Scéna (`schema_version: 2`) obsahuje kromě terénu, textur a izolinií také **surové mřížky hodnot** dávky a každého nakonfigurovaného nuklidu (float32, řádky od severu; výšky terénu jsou naopak od jihu, obojí je v souboru výslovně uvedené), verdikty se skóre a prahem a předem spočtené hotspoty. Hotspoty jsou lokální maxima dávky po vyhlazení σ = 1 m, sloučená do 5 m; popisek ukazuje naměřené maximum do 2 m od vrcholu a nuklidy, jejichž čistá četnost tam má významnost z ≥ `detection_z`. Skleněná plocha je pro zobrazení vyhlazená σ = 1 m, popisky a legenda nesou naměřené hodnoty. Izolinie se počítají stejnou metodou jako v úrovni 1 a výška každého vrcholu se dopočítá na stejném trojúhelníku jako terén. Prohlížeč neobsahuje žádné názvy lokality, souřadnice, úrovně ani názvy nuklidů; vše čte z vložené scény. `relocation` pro AR nemění geografickou polohu této stolní vizualizace.

**Terén a 3D plocha:** přepínač Terén mění pouze reliéf podkladu včetně izolinií, bodů a ukotvení popisků. Volba 3D plocha nezávisle zapíná výšku datové plochy v logaritmické škále; plocha dávky vyrůstá od nejnižší izolinie, takže se na ní dotýká země. 3D stromy z ČÚZK DMP se zobrazují jen nad terénem, v rovině se skryjí. Zvýraznění reliéfu je v rozhraní výslovně uvedeno a nemění naměřené hodnoty ani skutečné nadmořské výšky. DMR5G je model zemského povrchu, nikoliv 3D model budov a stromů. Bez platného DEM jsou prostorové volby vypnuté a mapa zůstane rovná. Po změně konfigurace nebo kódu prohlížeče je nutné HTML znovu vygenerovat výše uvedeným příkazem. Verzi balíčku obsahují metadata HTML i `scene.json`.

**Offline chování a omezení:** když síť při generování selže, DEM nepokryje celý bbox či je neplatný, krok vypíše varování a vytvoří rovinu v 0 m; při výpadku ortofota použije barvy dávky. Oba fallbacky jsou uvedené i v prohlížeči a `scene.json`. Pro offline generování nastavte `dem_url: null`, `orthophoto_url: null` a případně `dem_path`; pro celou pipeline také `overview.basemap: null`. Testy žádné mapy nestahují. Služby závisí na dostupnosti, pokrytí a licencích poskytovatele; ČÚZK nepokrývá zahraniční průzkumy. Výšky lokálního DEM musí být v metrech. Prohlížeč potřebuje WebGL; ověřený je v Chromiu (i se softwarovým vykreslováním) v rozlišení stolního počítače a iPadu, na fyzickém iPadu se Safari zatím ověřen nebyl. Rozlišení terénu i textur je pro přehled omezené a není náhradou geodetického modelu ani bezpečnostního rozhodnutí.

**Volitelné testy v prohlížeči:** `pip install -r requirements-browser.txt`, potom `python -m playwright install chromium` a `python -m pytest tests/test_view3d_browser.py`. Testy otevřou vygenerované HTML přímo ze souboru bez serveru a bez síťových požadavků. Syntetický DEM ověřuje přepínání geometrie a neměnnost hodnot radiace, návrat z komentované prohlídky, chování bez DEM a dostupnost ovládání včetně rozlišení iPadu. Bez nainstalovaného Playwrightu nebo Chromia se tyto volitelné testy přeskočí.

**Ověření opakovatelnosti (5. 12. 2026):** poskytnutá data (101 × 101 bodů, model 141 × 141 m, DMR5G 226,79–228,61 m) i syntetický scénář `other_grid` (81 × 121 bodů, krok 2 m, jiná lokalita) proběhly bez změny kódu; screenshoty tehdejších tří režimů a několika kapitol prohlídky byly zkontrolované pro obě lokality. Testy v `tests/test_view3d.py` pokrývají mimo jiné schéma 2, kódování a orientaci mřížek, hotspoty, verdikty, absenci napevno zadaných názvů v šabloně, vložení knihovny bez síťových odkazů a velikostní limit.

Reprodukce druhé lokality (generované datasety zůstávají v ignorovaném `synthetic/output/`):

```bash
python -m synthgen make synthetic/scenarios/other_grid.json --out synthetic/output/view3d-other-grid
python - <<'PY'
from pathlib import Path
import yaml
folder = Path("synthetic/output/view3d-other-grid")
config = yaml.safe_load(Path("config.yaml").read_text())
config["input"] = {"csv": "Hackathon_data.csv", "geotiff": "Complete_dose_map.tif", "crs": "EPSG:3045"}
config["output_dir"] = "results"
(folder / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False))
PY
python -m hotspots --config synthetic/output/view3d-other-grid/config.yaml --steps view3d export
```

Výsledek je v `synthetic/output/view3d-other-grid/results/view3d/index.html`.

**Video `results/tabletop.mp4`:** zatím není nahrané. Nejjednodušší je otevřít komentovanou prohlídku, skrýt panely nebo je nechat (`H`) a nahrát obrazovku během prohlídky; alternativně vyrenderovat snímky přes `?mode=story&t=…`.

### Kontrolní body pro kalibraci AR (úroveň 5)

GPS iPadu má chybu metrů a kompas 10–20°, takže přesné umístění mapy v AR stojí na kalibraci: uživatel zaměří LiDARem alespoň dva body se známými souřadnicemi na okraji plochy (případně vzdálenou věž pro směr). Krok `controlpoints` takové body najde automaticky z veřejných zdrojů a připraví je pro aplikaci. Postup vychází z [rešerše bodů dostupných všude](docs/research/notes/orientace-bez-vstupu/body-dostupne-vsude.md).

```bash
python -m hotspots --config config.yaml --steps controlpoints
```

Krok potřebuje síť (`controlpoints.network: true` v `config.yaml`; bez sekce v konfiguraci je vypnutý a nic nezapisuje). Oblast průzkumu bere z mřížky (stejné hranice jako `grid.bounds_projected` v `manifest.json`), vyžaduje `input.crs: EPSG:3045` a výstupy zapíše do `output_dir`. Spuštěný samostatně doplní odkazy do existujícího `manifest.json` téže mřížky; `export` je přidá vždy, když krok ve stejném běhu proběhl. Aplikace čte klíče nejvyšší úrovně `site` a `control_points` (`geojson` a `images` s výřezy ortofota), `documents` slouží jen pro přehled. Odkazují se pouze soubory, které ve složce skutečně jsou, protože aplikace při chybějícím odkazovaném souboru odmítne celý import. Výpadek jednoho zdroje se jen zaloguje, ostatní zdroje se použijí. Do logu se nevypisují URL se souřadnicemi.

**Zdroje v pořadí priority** (každou URL lze v `config.yaml` změnit, `null` zdroj vypne):

| Zdroj | Služba | Druh bodu | Přesnost (σ souřadnic) | Licence |
| --- | --- | --- | --- | --- |
| Bodová pole ČÚZK: zhušťovací body ZhB, trigonometrické body ZPBP, podrobné body PPBP | ArcGIS REST `ags.cuzk.gov.cz/arcgis/rest/services/BodovaPole/MapServer` (vrstvy 38, 18, 42) | `ground`, s odkazem na místopis (`description_url`) | ZhB a ZPBP 0,02 m; PPBP podle třídy přesnosti, prázdná třída = 3 (0,14 m) | CC BY 4.0 ČÚZK |
| Lomové body katastru (tabulka `SOBR` ve VFK) | seznam k. ú. z `RUIAN/MapServer/7`, VFK z `services.cuzk.gov.cz/vfk/stavy/<YYYYMM01>/<k.ú.>.zip` (zkouší poslední 4 měsíce) | `ground` (roh budovy, zdi, plotu) | KK 3 = 0,14 m, KK 4 = 0,26 m (`cadastre_quality_codes`); bod bez kódu kvality se vyřadí | CC BY 4.0 ČÚZK |
| Vzdálené cíle z OpenStreetMap: věže, komíny, stožáry, stožáry VVN | Overpass API (3 servery, každý zkusí dvakrát) | `distantTarget`, 0,5–5 km od středu plochy | 2 m (`osm_sigma_m`); slouží k určení směru, při 2 km je to asi 0,06° | ODbL 1.0, © přispěvatelé OpenStreetMap |
| Ortofoto ČÚZK pro výřezy | WMS `ags.cuzk.gov.cz/arcgis1/services/ORTOFOTO/MapServer/WMSServer`, EPSG:3045 | jen obrázek | – | CC BY 4.0 ČÚZK |

**Převod souřadnic:** body ČÚZK jsou v S-JTSK (EPSG:5514). Převádějí se do EPSG:3045 přes `pyproj` přesnou transformací ČÚZK (S-JTSK → S-JTSK/05 s opravnou tabulkou, přesnost 0,035 m); tabulku stáhne PROJ z `cdn.proj.org`. Když není dostupná, použije se Helmertova transformace s přesností 1 m, zapíše se varování a tato chyba se přičte do `sigma_m` každého bodu ČÚZK. Použitá transformace je uložená v `control_points.geojson` (`transformation`). `sigma_m` je vždy celková chyba (zdroj ⊕ transformace).

**Výběr:** zemní body musí ležet mimo plochu v pásu 5–40 m od jejího okraje (`band_m`), aby k nim šlo dojít bez vstupu, a nejméně 5 m (`hotspot_clearance_m`) od nejbližšího bodu mřížky s dávkovým příkonem nad 1 µSv/h (`hotspot_uSv_h`). Pokud pás obsahuje méně než dva body nebo jen jednu stranu plochy, rozšíří se až na 100 m (`fallback_max_m`) a log na to upozorní. Vybírá se postupně: nejdřív body na dosud nepokryté straně plochy, pak nejmenší σ, pak největší vzdálenost od už vybraných bodů (nejvýše `max_ground_points` = 6). Vzdálené cíle se řadí podle viditelnosti (výška, typ, jméno; osvětlovací stožáry, větrací věže a nízké komíny se vyřadí) a blízkosti ke 2 km; vybírají se nejvýše 2 s rozdílem azimutu alespoň 30°. `control_points.geojson` obsahuje všechny zemní kandidáty (i nevybrané, s důvodem v `reason`) a použitelné vzdálené cíle.

**Výsledek pro Letnou (5. 12. 2026):** bodová pole daly 3 PPBP a 1 ZPBP, ZhB v okolí nejsou. Katastrální území Holešovice (730122) má v okolí plochy 251 lomových bodů, všechny **bez kódu kvality**, takže se žádný nepoužil. Vybrané jsou 3 zemní body 58–63 m jižně od plochy (záložní pás, v pásu 5–40 m nic není): trigonometrický bod ZPBP 1425-149 (σ 0,04 m) a podrobné body PPBP 730122-638 a -639 (σ 0,14 m); vzájemně jsou až 160 m od sebe. Vzdálené cíle: Petřínská rozhledna (2,0 km, azimut 225°) a Jindřišská věž (1,7 km, 141°). Převod proběhl s opravnou tabulkou ČÚZK. Body leží jen na jižní straně, log proto varuje před horší přesností natočení; vzdálené cíle to částečně vyrovnají.

**Použití v terénu:** před výjezdem otevřete pro každý vybraný bod jeho místopis (`description_url` v `control_points.geojson`) a výřez `results/control_points/<id>.png` (křížek je na souřadnici bodu, měřítko 10 m, sever nahoře). V aplikaci importujte **Site / calibration JSON** (`results/site.json`) a potom složku výsledků, viz [import do iPadu](#import-analytických-výsledků-do-ipadu). Načtení `site.json` ověřuje test `SitePackage.load` v `swift test --package-path app/HotspotCore` (běží v CI na macOS).

**Omezení:**

- Kód kvality lomových bodů chybí v mnoha k. ú. (např. na Letné u všech bodů v okolí); bez něj se σ nedá určit a body se nepoužijí. Přesnost KK 3/4 platí jen pro body, které jsou v terénu skutečně stabilizované a nezměněné.
- Body ČÚZK mohou být zničené nebo zakryté (PPBP jsou často hřeby v chodníku). Existence bodu v databázi neznamená, že je v terénu vidět; ověřte místopis a ortofoto.
- Ortofoto má pixel asi 0,1–0,2 m a stromy nebo stíny mohou bod zakrýt; výřez slouží k nalezení místa, ne k měření.
- Souřadnice OSM nejsou geodetické (chyba až metry) a výška stavby se nepoužívá; vzdálený cíl musí být z místa vidět a je nutné mířit na jeho osu. Výběr nezohledňuje zákryt budovami ani stromy.
- Selhání služby (častý přetížený Overpass, nedostupný ČÚZK) vede k menšímu počtu bodů, ne k chybě; zkontrolujte log a počet bodů v `site.json` (aplikace potřebuje alespoň dva zemní body).
- S nastaveným `relocation` se krok přeskočí: body zůstávají na skutečné lokalitě, mimo přesunuté vrstvy, a `site.json` s `relocation: null` vedle manifestu by v aplikaci přesun zrušil. Pro přesunutou lokalitu připravte vlastní `site.json` (například `scripts/make_field_test_site.py`). Krok počítá jen s obdélníkovou plochou podle hranic mřížky.
- Když krok nic nezapíše (přesun, vypnutá síť nebo jiný CRS), odstraní své dřívější výstupy (`site.json`, `control_points.geojson`, výřezy), pokud patří k jiné mřížce nebo je nastaven přesun, a odkazy na ně z manifestu. Ručně vytvořený `site.json` bez `control_points.geojson` nikdy nemaže.
- Výřezy ortofota (`results/control_points/`) se commitují spolu s manifestem, který na ně odkazuje (`control_points.images`); bez nich by import složky z gitu selhal. Vytvoří je `python -m hotspots --steps controlpoints`. Jen obnovit výřezy už vybraných bodů, beze změny `site.json` a výběru, umí `python -m scripts.refresh_control_point_crops` (doplní i `image` v `control_points.geojson` a `images` v manifestu). Výřezy NTK obnoví `python -m scripts.refresh_control_point_crops --ntk` do `synthetic/ntk_crops/control_points/`. Při neúspěšném stažení zůstane původní výřez i odkaz zachovaný; úspěšná náhrada se zapíše atomicky.
- **Jak se výřezy dostanou na iPad:** protože jsou commitnuté, má je každá čistá kopie repozitáře. `scripts/ipad_install.sh --with-results` kopíruje `results/` z čisté kopie zvoleného commitu, takže výřezy přenese spolu s manifestem; stejně tak ruční import složky `results/` stažené z gitu. Balíček NTK (`scripts/make_ntk_package.py`) je bere ze `synthetic/ntk_crops/` offline. Karta bodu v aplikaci pak ukáže výřez a odkaz na místopis.
- **Licence výřezů:** Ortofoto ČR poskytuje ČÚZK od 1. 7. 2023 jako otevřená data pod licencí [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([podmínky ČÚZK](https://cuzk.gov.cz/Predpisy/Podminky-poskytovani-prostor-dat-a-sitovych-sluzeb/Podminky-poskytovani-prostorovych-dat-CUZK.aspx)). Výřez je upravené dílo: oříznutí na 30 × 30 m, převzorkování na 512 px, paleta 256 barev, křížek, popisek bodu a měřítko. Uvedení autora „© ČÚZK, CC BY 4.0“ je přímo v obrázku. Výřezy se stahují ze služby WMS `ORTOFOTO`; na fórech se objevily pochybnosti, zda pro WMS platí stejná licence jako pro datovou sadu, oficiální vyjádření ČÚZK v rozporu s CC BY 4.0 jsme ale nenašli.

**Konfigurace `controlpoints` v `config.yaml`:** `network`, URL služeb (`bodova_pole_url`, `cadastral_areas_url`, `vfk_url`, `overpass_urls`, `orthophoto_url`, `orthophoto_layer`), `band_m`, `fallback_max_m`, `target_range_m`, `hotspot_uSv_h`, `hotspot_clearance_m`, `cadastre_quality_codes`, `max_ground_points`, `max_targets`, `osm_sigma_m`, `crop_size_m`, `crop_pixels`, `timeout_s`. Neplatné hodnoty (např. URL bez HTTPS nebo `band_m` s obráceným pořadím) skončí chybou konfigurace s názvem klíče.

### Jiný dataset

Zkopírujte `config.yaml` a upravte sekci `input`. Dataset může být archiv ZIP (`archive`) nebo samostatné soubory (bez `archive`); relativní cesty se berou vůči složce s konfigurací. Velikost mřížky, krok, počátek i pořadí řádků se odvozují ze souřadnic v CSV a GeoTIFF se k mřížce přiřadí podle své geotransformace, takže není potřeba nic měnit v kódu. Všichni kandidátní radionuklidi mají ve výchozí konfiguraci `present: auto` a automatický výběr úrovní map (`maps.levels_cps: auto`); mapy se navíc zapíší **pro každého nakonfigurovaného kandidáta** (s verdiktem v metadatech). Pokud data neodpovídají očekávanému formátu, pipeline skončí chybovou hláškou s názvem problematického klíče nebo sloupce. Hlášky záměrně neobsahují cesty k souborům ani hodnoty z dat; úplný výpis chyby zobrazí přepínač `--debug`. Pixely GeoTIFFu označené jako „no data“ se z porovnání s CSV vynechají; jako samostatný zdroj dávky (`dose.source: geotiff`) se pak GeoTIFF použít nedá a průměr (`dose.source: mean`) v nich použije hodnotu z CSV. Pokud GeoTIFF nejde přečíst nebo neleží na mřížce CSV a zdrojem dávky je `csv` nebo `mean`, pipeline jen vypíše varování, porovnání vynechá a dávku vezme z CSV. Dataset bez GeoTIFFu vyžaduje `dose.source: csv`. Chybějící body mřížky (řádky, které v CSV nejsou) jsou povolené: izolinie, vyhlazení i mapy pracují jen s naměřenými body a do mezer nic nedopočítávají. Počty impulzů ve spektrech musí být celá čísla, jinak pipeline skončí chybou. `input.crs` musí být projekční systém s kódem EPSG (exportované GeoTIFFy ukládají souřadnicový systém právě kódem), v metrech a s osami na východ a sever (pro S-JTSK tedy EPSG:5514, ne EPSG:5513), který v místě měření zkresluje vzdálenosti nejvýše o 2 % (lokální systémy jako UTM nebo S-JTSK ano, Web Mercator EPSG:3857 ne).

### Úroveň 0: přehled dávkového příkonu nad mapou

Krok `overview` vykreslí nevyhlazené hodnoty H*(10) (zdroj podle `dose.source`, viz úroveň 1) v původním projekčním systému (`input.crs`) nad podkladové dlaždice `contextily` (výchozí `Esri.WorldImagery`, protože dlaždice OSM blokují skriptované klienty a CartoDB vyžaduje API klíč). Barevná škála je pevná a navázaná na bezpečnostní prahy (0,2 / 1 / 2 / 5 / 10 / 100 µSv/h), takže stejná barva znamená stejný příkon v každém datasetu a nulová dávka nezpůsobí chybu logaritmické škály. Při `overview.basemap: null` nebo při selhání stahování (offline režim) se obrázek zapíše bez podkladové mapy a pipeline vypíše informaci o vypnutí podkladu nebo varování při chybě.

![Přehled dávkového příkonu nad podkladovou mapou](results/rough.png)

Při `overview.geotiff: true` (výchozí) a dostupném `input.geotiff` navíc vzniká **`overview_geotiff.png` přímo z hodnot `Complete_dose_map.tif` uvnitř poskytnutého ZIPu**, nikoli z CSV. `rough.png` nadále používá `dose.source` (v `config.yaml` výchozí `mean`, tj. průměr CSV a GeoTIFFu). GeoTIFF se validuje proti CRS a mřížce CSV, převede ze Sv/h do µSv/h a zobrazí se vlastní legendou, měřítkem v metrech, šipkou mřížkového severu a CRS a zdrojem v titulku. Oba přehledy mají stejnou pevnou barevnou škálu a podporují `overview.basemap: null`. `overview_geotiff_uSv_h.tif` je geografický export pro GIS (není původní soubor byte-for-byte; zachovává hodnoty v nových jednotkách a správně orientuje pixely). Chybějící pixely zůstávají průhledné / `NaN`. Při nepoužitelném GeoTIFFu a zdroji CSV se samostatný přehled vynechá s varováním; při zdroji GeoTIFF je chyba fatální. `overview.geotiff: false` doplňkový výstup vypne. Manifest odkazuje tyto dva soubory jen tehdy, když skutečně vznikly v aktuálním běhu, nikoli na zbytky předchozího běhu. KMZ nadále obsahuje analytický zdroj z `dose.source`, ne druhou kopii GeoTIFFu.

![Poskytnutý GeoTIFF nad podkladovou mapou](results/overview_geotiff.png)

### Úroveň 1: izolinie dávkového příkonu

- **Zdroj hodnot:** ve výchozím nastavení průměr sloupce `H10` z CSV a GeoTIFFu v každém bodě mřížky (`dose.source: mean`). Oba soubory obsahují stejné pole s nezávislou realizací šumu (asi 3,9 % v každém bodě, rozdíl bodů má směrodatnou odchylku 5,5 %), takže průměr sníží rozptyl šumu na polovinu, aniž by snížil maxima hotspotů jako prostorové vyhlazení. Izolinie spočítané zvlášť z CSV a zvlášť z GeoTIFFu se překrývají s IoU 0,976 / 0,964 / 0,959 / 0,955 (úrovně 1 / 2 / 5 / 10 µSv/h); izolinie z průměru se překrývají s každou z nich s IoU 0,974 až 0,988. Průměr je tedy blíž oběma realizacím i skutečnému poli bez šumu než kterákoli z nich samotná. Samotné CSV nebo GeoTIFF lze zvolit přes `dose.source: csv` nebo `geotiff`.
- **Polygony:** každá úroveň je jeden prvek typu MultiPolygon pokrývající oblast, kde H*(10) ≥ úroveň. Mezi body mřížky se hodnoty lineárně interpolují (algoritmus marching squares, knihovna `contourpy`). Oblasti zasahující k okraji plochy jsou uzavřené podél okraje měření. Prstence mají orientaci podle RFC 7946.
- **Vyhlazení:** ve výchozím nastavení žádné (`dose.smoothing_sigma_m: 0`). Gaussovo vyhlazení s σ = 1 m sníží maximum centrálního hotspotu ze 47,6 na 28,6 µSv/h a s σ = 2 m na 16,0 µSv/h. Plocha izolinie 1 µSv/h přitom vzroste o 1,3 % (σ = 1 m) a 5,3 % (σ = 2 m), plocha malé oblasti 10 µSv/h o 12,0 % a 4,9 %. Vyhlazení tedy výrazně snižuje maxima a u malých oblastí mění i jejich plochu, proto ponecháváme surové hodnoty.
- **Úrovně:** 1, 10 a 100 µSv/h podle zadání a navíc 2 a 5 µSv/h, na kterých se tři hotspoty oddělí. Úroveň **100 µSv/h není v poskytnutých datech dosažena** (maximum průměru je 47,6 µSv/h, v samotném CSV 49,6 µSv/h). Úroveň 10 µSv/h je citlivá na šum: oba jižní hotspoty mají v průměru maxima 9,83 a 9,36 µSv/h (v CSV 9,94 a 9,50 µSv/h), tedy těsně pod hranicí.

![Izolinie dávkového příkonu H*(10) nad rastrem dávky](results/isolines_total.png)

### Úroveň 2: identifikace radionuklidů

Krok `spectra` vyhodnocuje všechny kandidátní radionuklidy automaticky (`present: auto`, ruční přepsání `true`/`false` v `config.yaml` zůstává možné). Radionuklid je označen jako **přítomen**, jen když současně uspěje v mapě vyhlazené čisté četnosti i v gaussovském fitu píků na polynomiálním kontinuu v rozdílovém spektru (okolí kandidáta minus chladné body) alespoň na úrovni `5 σ`, přičemž všechny skupiny linií nuklidu musí být významné a nejistoty respektují zjištěné kvantum počtů (`6 × N`). Mapa používá čisté četnosti po strippingu (viz úroveň 3) a nejistota fitu píku obsahuje 1 % kontinua pod píkem, protože tvar Comptonova kontinua velmi silného zdroje polynom vystihne jen s touto přesností; bez tohoto členu by vedle hotspotů Cs-137 vznikal falešný pík Ir-192. Volbu energetických oken dokumentuje [`docs/windows.md`](docs/windows.md), postup a ověření na 119 syntetických scénářích se všemi čtyřmi kandidáty (žádný chybný verdikt, reprodukovatelné skriptem `scripts/validate_detection.py`) a detekční meze [`docs/nuclides.md`](docs/nuclides.md) a vygenerovaný report [`results/nuclides.md`](results/nuclides.md).

| Radionuklid | Verdikt (poskytnutá data) | Skóre | Mapa (σ) | Spektrum (σ) |
| --- | --- | ---: | ---: | ---: |
| Cs-137 | **přítomen** | 263,9 | 1863 | 263,9 |
| Co-60 | **přítomen** | 60,5 | 60,5 | 67,6 |
| Co-57 | nepřítomen | 3,1 | 3,1 | 4,1 |
| Ir-192 | nepřítomen | 3,3 | 4,1 | 3,3 |

**Pozorovaná anomálie v poskytnutých datech:** centrální maximum příkonu dávky (47,6 µSv/h v průměru CSV a GeoTIFFu, 49,6 µSv/h v samotném CSV, v bodě E = 458178, N = 5549534) je téměř bodové (ve 3 m klesá na 8,5 µSv/h), zatímco celková četnost impulzů spektrometru se v okolí téměř nemění (712 vs. 703 cps) a signál Co-60 je prostorově široký (11,2 cps ve středu vs. 8,4 cps ve 3 m). Podrobnosti jsou v [`results/nuclides.md`](results/nuclides.md).

**Nevysvětlené místní píky („co tam je, co by tam být nemělo“):** krok `spectra` navíc prohledává úzká energetická pásma (60 až 1600 keV) a hledá místní přebytek, který nevysvětlí silné zdroje ani pozadí, a každý potvrzuje fitem fotopíku v rozdílovém spektru proti okolí (modul `hotspots/anomalies.py`, výsledek v `nuclides.json` pod klíčem `unexplained_features`). V poskytnutých datech našel dva útvary, které neodpovídají žádnému kandidátovi ani linii přírodního pozadí: kompaktní pík **272 keV** v bodě E = 458150, N = 5549521 (asi 15 m západně od jihozápadního hotspotu Cs-137, 12 σ) a lineární útvar **384 keV** dlouhý desítky metrů v severozápadní části plochy kolem bodu E = 458150, N = 5549558 (7 σ). V syntetických datech, která takové útvary neobsahují, nehlásí nic. Obě místa doporučujeme ověřit ručním spektrometrem.

![Nevysvětlené místní píky v poskytnutých datech](docs/img/analysis-unexplained-peaks.png)

![Sumární spektrum všech měřicích bodů](results/summary_spectrum.png)

### Úroveň 3: mapy čistých četností radionuklidů

Krok `maps` vytváří pro každého kandidáta GeoTIFF čisté četnosti po strippingu (`maps/<nuclide>_cps.tif`, nevyhlazený), vyhlazený překryv PNG a GeoJSON s izoliniemi (`level_cps`).

- **Odečet kontinua:** v každém okně se odečte kontinuum lineárně interpolované mezi postranními pásmy (`docs/windows.md`). Zbytek zakřiveného Comptonova kontinua silných zdrojů s vyšší energií odstraní **stripping** (`stripping` v `config.yaml`, modul `hotspots/stripping.py`): pro každé okno se na celé ploše robustně nafituje přeslech jako lineární a kvadratický člen čisté četnosti každého silného zdroje s vyšší energií (od nejvyšší energie dolů) a odečte se. Robustní fit místní zdroj daného nuklidu ignoruje a místa, kde spektrální test potvrdí skutečný zdroj, z fitu předem vyřadí, takže ho neodečte ani tehdy, když leží přímo na silném zdroji. V poskytnutých datech tím zmizí posun okna Ir-192 o −1,0 cps a okna Co-57 o −0,5 cps v okolí hotspotů Cs-137 (na −0,1 cps). Pole, které je samo silné, se nestripuje (u Cs-137 by fit nedokázal oddělit jeho vlastní pole od překrývajícího se pole Co-60).

  ![Mapy oken Ir-192 a Co-57 před strippingem a po něm](docs/img/analysis-stripping.png)

- **Obrysy:** mapa se vyhladí gaussovským jádrem s oddělenou směrodatnou odchylkou pro každou osu (výchozí σ = 1 m), odečte se pozadí mapy odhadnuté metodou *half-sample mode* (odstraňuje stálý posun oken i při širokých zdrojích; u širokého pole Cs-137 obsahuje vzdálený okraj tohoto pole 9,21 cps) a zvolí se řada úrovní 1–2–5 od `5 ×` šumu vyhlazené mapy. Šumové ostrůvky menší než `maps.min_polygon_area_m2` (přepočteno na buňky mřížky) nebo pod lokální významností `5 σ` se odfiltrují.
- **Spektrální potvrzení ostrůvků** (`maps.confirm_islands`): každý zbývající ostrůvek musí v sečteném spektru svého okolí ukázat fotopíky nuklidu alespoň na `5 σ` (stejný test jako u verdiktu), jinak jde o přeslech jiného zdroje a do obrysů se nedostane. V zátěžových syntetických scénářích (až 30× silnější Cs-137, 10× silnější Co-60) tak nepřítomné radionuklidy nemají žádný falešný polygon, zatímco bez potvrzení jich měly až 10.
- Nepřítomné radionuklidy dostanou prázdnou sadu polygonů s uloženým verdiktem a prahem v metadatech.

![Mapy čistých četností kandidátních radionuklidů](results/maps/nuclide_maps.png)

### Exporty pro prohlížeč (`manifest.json` a `results.kmz`)

Krok `export` zapíše surový rastr dávky (`dose_uSv_h.tif` a `dose_uSv_h.png`), balíček `results.kmz` (s platnými relativními odkazy na vložené PNG překryvy a polygony pro Google Earth) a deterministický `results/manifest.json` (schéma verze 1, bez časových razítek). Manifest obsahuje explicitní RGBA intervaly barevných škál (iOS nemá barevné mapy z Matplotlibu), rohy rastrů ve WGS 84 (`quad_lonlat` v pořadí JZ–JV–SV–SZ), verdikty, všechny vrstvy a případný tuhý přesun `relocation` pro demonstraci mimo původní lokalitu. Samotné vědecké výstupy zůstávají v původních souřadnicích.

Pokud kroky `isolines`, `spectra` nebo `maps` nebyly vybrány, krok `export` je spustí sám, aby manifest, verdikty a `nuclides.json` vždy pocházely ze stejného běhu. Sekce `documents` v manifestu uvádí jen soubory zapsané v aktuálním běhu, takže starší výstupy jiného datasetu ve stejné složce se do ní nedostanou. Krok `overview` se automaticky nespouští (může stahovat podkladovou mapu), proto `rough.png` je v manifestu jen tehdy, když běžel i on.

### Diagnostika datasetu

```bash
.venv/bin/python -m zipfile -e assignments/4/Dataset.zip build/dataset
.venv/bin/python scripts/open_questions_report.py --csv build/dataset/Hackathon_data.csv --tif build/dataset/Complete_dose_map.tif
```

Příkaz vytvoří `build/open_questions.html`, přehled otevřených otázek k datasetu s grafy. Potřebuje rozbalený dataset.

## Syntetické testovací datasety

Rezervní pás nyní používá směrem nahoru zaokrouhlený poloměr po 0,25 m a konzervativní čtvercové spoje rohů; může být širší než kruhový buffer, nikdy ale záměrně užší. Pro vrstvu vzniká jediná mesh výstražného pásu místo samostatné entity pro každou hranu. Při změně poloměru se jen přepíšou vrcholy této mesh (`WarningBand`), nové zdroje se nevytvářejí. Výplně, pásy a obrysy mají oddělené výškové úrovně. Import odmítá samoprotínající se polygony, neplatné díry a překrývající se komponenty jedné `MultiPolygon`; limit 4000 vrcholů platí pro celou kolekci. Podporovanou podmnožinu topologie popisuje [dokumentace jádra](app/HotspotCore/README.md).

Generátor `synthgen` vyrábí datasety ve stejném formátu jako poskytnutý archiv, se zdroji Cs-137, Co-60, Co-57 a Ir-192 na libovolném místě (Co-57 a Ir-192 s analytickými jádry, viz [dokumentace](docs/synthetic-dataset.md#analytická-jádra-pro-co-57-a-ir-192)), s libovolnou velikostí plochy a se známou pravdou v adresáři `truth/`. Je určený k testování pipeline před hodnocením na skrytém datasetu. Potřeba je Python 3.12 nebo novější.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m synthgen make synthetic/scenarios/*.json --out synthetic/output
```

Formát scén, připravené scénáře, ověření věrnosti a omezení popisuje [dokumentace syntetických datasetů](docs/synthetic-dataset.md).

### Testy

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m pytest
```

Testy generují data jen do dočasných adresářů a poskytnutý dataset nemění. Stejné kontroly spouští GitHub Actions při každém push a pull requestu.

Ověření postupu 5. 12. 2026: na macOS s Pythonem 3.14.5 byla vytvořena čistá lokální kopie zdrojů a nové `.venv` pouze z uvedených requirements. Ověřeny byly všechny analytické příkazy z README včetně diagnostiky po rozbalení ZIPu, generování všech deseti syntetických scénářů a jednotlivé i společný běh z [návodu](docs/workflow.md). `cmp AGENTS.md CLAUDE.md`, obě kontroly Ruff a **619 testů pytest** prošly; sedm nových testovacích případů pokrývá zdroj GeoTIFFu, anotace mapy, no-data, validaci přepínače a vynechání starých odkazů v manifestu. Dotčené přehledy a manifest byly regenerovány výchozí konfigurací s leteckým podkladem. Nezávislé analytické výsledky se neměnily; platformně odlišná komprese jejich binárních souborů není součástí změny. Fyzický import a přesnost AR se musí ověřit zvlášť na iPadu.

## Struktura repozitáře

| Cesta | Obsah |
| --- | --- |
| `README.md` | Tato dokumentace projektu |
| `app/HotspotCore/` | Samostatný Swift balíček pro projekci EPSG:3045, EKF zarovnání, rigidní fit a parsování GeoJSON / `site.json` |
| `app/HotspotCore/Sources/HotspotCore/AnalysisManifest.swift`, `LayerCollection.swift` | Analytický manifest, společné umístění a limit celé kolekce |
| `app/HotspotAR/App/LayerImport.swift`, `LayerListView.swift`, `GroundTexture.swift` | Import složky a více souborů, přepínače vrstev a rastr na zemi |
| `app/HotspotAR/App/MapView.swift`, `OrthophotoMapView.swift`, `MapContent.swift`, `app/HotspotCore/Sources/HotspotCore/MapNavigation.swift`, `SiteEditing.swift` | Mapa s ortofotem, navigace k bodům a body vybrané na leteckém snímku |
| `app/HotspotAR/App/FieldView.swift`, `ControlPointCard.swift`, `app/HotspotCore/Sources/HotspotCore/CalibrationSelection.swift`, `app/HotspotAR/Support/Sources/HotspotSupport/BoundaryEnvelope.swift` | Ovládací panel v AR: sbalitelné sekce, výběr kalibračních bodů podle vzdálenosti a kvality GPS, původ bodu, oddělená telemetrie a levný výpočet rezervy, **Reset calibration** a **Undo sample** |
| `app/HotspotCore/Sources/HotspotCore/ControlPointNames.swift`, `FieldGuidance.swift` | Lidské názvy bodů („Survey mark A“, „Check point 1“, „Lamp post 1“) místo kódů registru; rozhodnutí, zda import složky nahradí lokalitu jejím `site.json` (`ResultsImportDecision`); vzdálenostní pokyny a nejistota vzorku podle vzdálenosti raycastu (`GroundSampling`, do 15 m, nad 8 m s varováním); kam se otevře mapa (`MapInitialFocus`) |
| `app/HotspotAR/App/NearbyControlPointService.swift`, `app/HotspotCore/Sources/HotspotCore/NearbyControlPoints.swift` | Hledání veřejných kontrolních bodů (ČÚZK BodovaPole, OSM Overpass) do 50 m od iPadu, cache a převod na kontrolní bod |
| `scripts/generate_ar_fixtures.py`, `app/HotspotCore/Tests/HotspotCoreTests/Fixtures/` | Výroba a malé syntetické fixture skutečné pipeline pro Swift testy importu |
| `app/HotspotAR/` | Nativní SwiftUI / ARKit / RealityKit aplikace pro iPad (`HotspotAR.xcodeproj`) a podpůrný balíček `Support` |
| `app/HotspotAR/Support/Sources/HotspotReplay/`, `hotspot-replay/` | Přehrání senzorového záznamu a metriky přesnosti kalibrace (knihovna a CLI `hotspot-replay`) |
| `config.yaml` | Výchozí konfigurace analytické pipeline pro poskytnutý dataset |
| `requirements.txt`, `requirements-dev.txt`, `pyproject.toml` | Zafixované běhové a vývojové závislosti a konfigurace Ruff / pytest |
| `hotspots/` | Analytická pipeline v Pythonu (úrovně 0–4, export KMZ a manifestu); `view3d.py` připravuje geometrii/textury, `view3d.html` obsahuje Three.js prohlížeč |
| `results/` | Verzované výsledky poskytnutého datasetu (CSV i GeoTIFF přehled, izolinie, spektra, mapy, KMZ, `manifest.json`, `view3d/scene.json`, `control_points.geojson`, `site.json`; `view3d/index.html` a `control_points/` se kvůli staženým podkladům necommitují); jiné datasety zapisujte mimo tuto složku |
| `synthgen/`, `synthetic/` | Generátor syntetických testovacích datasetů a scénáře |
| `tests/` | Automatické testy pipeline a generátoru (`pytest`) |
| `docs/` | Průzkum datasetu, dokumentace oken, detekce radionuklidů, generátoru a [rešerše orientace iPadu](docs/research/README.md) |
| `docs/workflow.md` | Úplný společný postup od vstupních dat přes analýzu po import a kalibraci v AR |
| `scripts/ipad_install.sh` | Sestaví zadaný commit (výchozí `origin/main`) v čisté kopii a nainstaluje ho do připojeného iPadu; podpis z ignorovaného `.ipad-install.env` |
| `scripts/ipad_build_watch.sh`, `.github/workflows/ipad-build-queue.yml` | Automatická instalace do iPadu: změny `app/` na `main` po úspěšném CI založí issue `ipad-build`, Mac s iPadem ho nainstaluje a issue zavře ([návod](docs/ipad-build-queue.md)) |
| `scripts/ipad_pull_diagnostics.sh` | Stáhne diagnostiku včetně automatických snímků a klipů obrazovky (`Diagnostics/Media`), senzorové záznamy, `BUILD.txt` a informace o iPadu do ignorované `.cache/ipad-diagnostics/`; obsahuje přesnou polohu, nikdy nepřikládat k issues ani PR ([návod](CONTRIBUTING.md#stažení-diagnostiky-po-testu-na-ipadu)) |
| `scripts/ipad_diagnostics.py report` | Offline vytvoří `media-report.html` ve stažené složce `Diagnostics`: `python3 scripts/ipad_diagnostics.py report <stažená-složka-Diagnostics>`. Snímky a klipy ukáže vedle události, která je spustila, doplní nejbližší předchozí relevantní událost do 10 s, souhrn důvodů a kontrolu chybějících souborů. Nepoužívá síť ani externí zdroje a textová pole s polohou, názvy či identifikátory bodů nezobrazuje ([návod](app/HotspotAR/README.md#automatické-snímky-a-krátké-klipy-obrazovky)) |
| `scripts/make_field_test_site.py` | `site.json` s páskovým trojúhelníkem A, B, C pro test mimo skutečnou lokalitu |
| `scripts/compare_ntk_sites.py` | Porovnání dvou kandidátních ploch před NTK podle bodů ČÚZK, katastru a OSM (stejný filtr OSM jako iPad), zápis do `synthetic/output/` |
| `scripts/make_ntk_package.py`, `synthetic/scenarios/ntk_forecourt.json`, `synthetic/ntk_control_points.json` | Opakovatelný syntetický balíček pro iPad před NTK: scénář 1:1, zmražené skutečné body ČÚZK, analýza a označení „synthetic“ ([návod](docs/ntk-test.md)) |
| `CONTRIBUTING.md`, `.github/pull_request_template.md` | Návod pro přispěvatele a šablona PR s kontrolním seznamem testu na iPadu |
| `scripts/open_questions_report.py` | Samostatný diagnostický HTML report poskytnutého datasetu |
| `.github/workflows/` | CI kontroly Pythonu, shody instrukcí a iPad projektu |
| `TASKS.md`, `INFO.md` | Shrnutí úloh a informace o akci |
| `assignments/` | Zadání úloh od organizátorů, u úlohy 4 i dataset (`assignments/4/Dataset.zip`) |
| `AI_USE.md` | Prohlášení o použití AI |
| `AGENTS.md`, `CLAUDE.md` | Pokyny pro AI agenty (oba soubory musí být shodné) |
| `.claude/skills/fr-design/` | Skill pro frontend design, přes který jde veškerý návrh rozhraní (licence Apache 2.0, [`LICENSE.txt`](.claude/skills/fr-design/LICENSE.txt)) |
| `LICENSE` | Licence MIT (kód); pro odvozené výsledky a dokumentaci platí CC BY-SA 4.0 ([`results/LICENSE`](results/LICENSE), [`docs/LICENSE`](docs/LICENSE)) |

## Rozsah a výstupy

Zadání odděluje analýzu od vizualizace pomocí zdokumentovaných souborů. Nativní aplikace pro iPad je povolena; webová aplikace je jedním z příkladů upřednostňovaného přístupu, který kromě vlastního řešení týmu nevyžaduje žádný další software.

| Úroveň | Požadovaný výsledek | Výstup | Body |
| --- | --- | --- | ---: |
| 0 | Prohlédnout poskytnutý rastr dávky nad geografickou podkladovou mapou | `results/rough.png` | 5 |
| 1 | Vygenerovat polygony izolinií dávkového příkonu, zpočátku na 1, 10 a 100 µSv/h | `results/isolines_total.geojson` s vlastností `level_uSv_h` | 10 |
| 2 | Sečíst spektra, identifikovat fotopíky a vydat verdikty přítomen/nepřítomen pro kandidátní radionuklidy | `results/summary_spectrum.png` a `results/nuclides.md` | 10 |
| 3 | Zmapovat čisté četnosti ve fotopících pro každý identifikovaný radionuklid, nejlépe s odečtem kontinua | `results/maps/<nuclide>_cps.geojson` | 15 |
| 4 | Ukázat výsledky ve 3D nad terénem a ortofotem, případně i jako miniaturu na stole | `results/view3d/index.html`; člověkem ještě nahrát `results/tabletop.mp4` | 5 |
| 5 | Ukázat rastr dávky, izolinie a vrstvy jednotlivých radionuklidů venku v AR, s umístěním a orientací svázanými s GPS a kompasem | Video z procházky, na které odkazuje `demo/` | 25 |

Zbývajících **30 bodů** je za open source (5), dokumentaci (10) a opakovatelnost spuštění (15). Úrovně 1 a 3 přijímají i KMZ nebo GeoTIFF podle zadání. Zdokumentujte úrovně izolinií, kterých data nedosahují, a zdůvodněte případné jiné úrovně nebo vyhlazení.

Porota spustí analýzu na druhém, neznámém datasetu stejného formátu. Vstupní cesty, úrovně, okna radionuklidů a nastavení přesunu pro demonstraci musí být konfigurovatelné. Prohlížeč musí načíst nové výsledky **bez nového sestavení**.

## Poskytnutá data

Archiv obsahuje `Complete_dose_map.tif`, `Hackathon_data.csv` a `readme.txt` s popisem datasetu.

- Poskytnutá mřížka pokrývá 100 × 100 m s krokem 1 m: 101 × 101 měřicích bodů. Rozměry a krok mřížky odvozujte z každého vstupního datasetu, nezadávejte je napevno.
- Každý řádek CSV obsahuje `X`, `Y`, `Z`, `H10` a `ch_0` až `ch_1023`.
- `X` a `Y` jsou východní a severní souřadnice v metrech v **EPSG:3045**.
- `Z = 1.05 m` je výška detektoru nad zemí, ne nadmořská výška terénu.
- `H10` a GeoTIFF obsahují příkon prostorového dávkového ekvivalentu v **Sv/h**. Pro zobrazení v µSv/h hodnotu vynásobte 1 000 000.
- Každé spektrum odpovídá **180 sekundám** měření. Kanál `k` pokrývá `3k` až `3k + 3` keV se středem `3k + 1.5` keV.
- Data zahrnují přírodní pozadí. Jsou simulovaná; k demonstraci není potřeba žádný detektor záření ani radioaktivní zdroj.

## Plánovaná architektura

```text
Poskytnutý dataset + konfigurace
              |
       Analýza v Pythonu
              |
   Standardní geografické výstupní soubory
   + manifest datasetu + obrázky/zpráva
              |
      Import do nativní aplikace pro iPad
              |
     3D přehled / AR venku
```

### Analytická pipeline

Analytická pipeline v Pythonu používá zafixované verze knihoven NumPy, pandas, SciPy, tifffile, contourpy, pyproj, Matplotlib, contextily, Pillow a PyYAML (`requirements.txt`). Metody může vysvětlovat notebook, ale celá analýza se spouští jedním zdokumentovaným příkazem bez interaktivních úprav.

Pipeline ověří vstupy, zrekonstruuje prostorovou mřížku, vygeneruje izolinie dávky, sečte spektra, spočítá čisté četnosti pro jednotlivé radionuklidy a exportuje požadované výsledky. Všechna rozhodnutí specifická pro dataset budou v konfiguraci.

### Výstupní soubory a kontrakt pro import

Kontrakt souborů je potřeba definovat dřív, než se analýza a vizualizace začnou vyvíjet nezávisle:

- Standardní výstupy GeoJSON/GeoTIFF zůstávají vědeckými výstupy.
- Verzovaný manifest (`results/manifest.json`) popisuje cesty k vrstvám a dokumentům, jednotky, souřadnicové systémy (CRS), geografický rozsah a rohy rastrů ve WGS 84, parametry mřížky, barevné škály RGBA, verdikty radionuklidů a případný přesun `relocation`. Energetická okna a podrobné výsledky detekce jsou uložené v `results/nuclides.json`.
- Exportovaná složka obsahuje manifest a odkazované soubory. iPad aplikace ji načte celou přes **Import → Analysis results folder / manifest** (dávka, vrstvy radionuklidů, PNG rastry). Další GeoJSON vrstvy se ke kolekci přidávají a `site.json` s kontrolními body se importuje zvlášť, viz [import do iPadu](#import-analytických-výsledků-do-ipadu) a [společný postup](docs/workflow.md#5-import-do-ipadu).
- Verzovaný `results/manifest.json` odkazuje jen na soubory, které jsou v repozitáři; hlídá to test `tests/test_committed_results.py`. Vygenerovaný 3D model `results/view3d/index.html` obsahuje stažené podklady, necommituje se a v uloženém manifestu proto není; vytvoří ho `python -m hotspots --steps view3d`.
- Ke standardním výstupům mohou být přiloženy soubory specifické pro prohlížeč, ale musí z nich jít reprodukovatelně vygenerovat.
- Analytické výsledky ponecháme v **původních souřadnicích**. Případný přesun pro demonstraci uložíme zvlášť v konfiguraci a použijeme ho jen při zobrazení.

### Nativní prohlížeč pro iPad

Navrhovaný stack je **SwiftUI** pro ovládací prvky, **RealityKit** pro vykreslování, **ARKit** pro sledování pohybu a podporované hloubkové funkce a **Core Location** pro polohu a azimut. Běžný vývoj vyžaduje Mac s Xcode, podepisování pro zařízení a iPad pro demonstraci.

Jedna aplikace může poskytovat zmenšený geografický 3D pohled i AR pohled venku ve skutečném měřítku. Samostatný vlastní webový prohlížeč je volitelný. Pro počáteční geografickou kontrolu lze použít QGIS nebo jiný existující prohlížeč.

Základní ovládání by mělo zahrnovat výběr vrstev, průhlednost, legendy s jednotkami, podrobnosti o vybraném místě, ovládání importu a stav určení polohy a sledování. Vrstvy celkového dávkového příkonu a četností radionuklidů musí být jasně odlišené.

## Analytická rozhodnutí a úskalí

Kandidátní radionuklidy a jejich hlavní gama linie jsou dány zadáním:

| Radionuklid | Hlavní linie (keV) |
| --- | --- |
| Co-57 | 122,1; 136,5 |
| Co-60 | 1173,2; 1332,5 |
| Cs-137 | 661,7 |
| Ir-192 | 296,0; 308,5; 316,5; 468,1 |

Pipeline používá **automatickou identifikaci** (`present: auto`), která kombinuje prostorovou významnost vyhlazené mapy čisté četnosti a gaussovský fit píků na polynomiálním kontinuu v rozdílovém spektru (viz [`docs/nuclides.md`](docs/nuclides.md)). Ruční přepsání verdiktu (`present: true`/`false`) a úprava energetických oken v `config.yaml` zůstávají podporované, stejně jako nezávislá kontrola spekter v InterSpecu. Chybná pozitivní identifikace je penalizována stejně jako přehlédnutý radionuklid, proto detektor vyžaduje významnost všech skupin linií nuklidu na úrovni alespoň `5 σ` a vyhodnocuje lokální spektra kandidátních míst oproti chladným bodům i sumární spektrum.

Pro každé místo počítáme čistou četnost ve fotopíku z energetických oken uložených v konfiguraci jako:

```text
čistá četnost [impulzy/s]
    = (počty v okně píku - odhadnuté počty kontinua) / 180 s
```

Kontinuum pod každým píkem odhadujeme lineární interpolací mezi postranními okny se zohledněním šířek oken, blízkých linií a rozlišení detektoru NaI(Tl) (viz [`docs/windows.md`](docs/windows.md)). Jednoduchý odečet podle postranních oken může být zkreslený zakřiveným Comptonovým kontinuem nebo překrývajícími se liniemi, proto ho nepovažujeme za úplné spektrální rozdělení; rozhodnutí o přítomnosti radionuklidu se opírá i o fit píků na polynomiálním kontinuu a u map se před tvorbou izolinií odečítá odhadnuté pozadí mapy.

- Čisté četnosti nepřevádíme na aktivitu v Bq ani na dávkový příkon bez kalibrace účinnosti a odezvy detektoru, kterou dataset neobsahuje.
- Záporné odhady čistých četností zachováváme v surových GeoTIFFech (`maps/<nuclide>_cps.tif`); v PNG překryvech a izoliniích se zobrazují až oblasti nad prahem významnosti.
- Počty impulzů jsou zašuměné (kvantum `6 × N`). Pro surové GeoTIFFy i izolinie dávky zachováváme nevyhlazené hodnoty (`dose.smoothing_sigma_m: 0`; šum dávky snižuje průměr CSV a GeoTIFFu), zatímco pro detekci a obrysy čistých četností používáme konfigurovatelné gaussovské vyhlazení (σ = 2 m pro detekci, σ = 1 m pro izolinie map).
- Orientaci mřížky, její krok i pořadí řádků rekonstruujeme ze souřadnic CSV a prostorovou shodu GeoTIFFu s CSV ověřujeme podle geotransformace.
- Standardní GeoJSON exportujeme ve WGS 84 (zeměpisná délka/šířka, RFC 7946). Používáme explicitní transformace ze vstupního CRS (výchozí EPSG:3045) a kontrolujeme pořadí os; v `pyproj` používáme `always_xy=True` se vstupy (východní, severní).
- Používáme pevně popsané škály s jednotkami. Požadované izolinie dávky jsou vizualizační prahy, ne úplné posouzení, zda je místo bezpečné.

## Určení polohy iPadu a LiDAR

Tým má **iPad Pro Wi‑Fi + Cellular**, tedy s vestavěnou GPS a LiDARem, bez externího RTK přijímače. GPS určuje hrubou geografickou polohu, kompas hrubý azimut a ARKit sleduje lokální pohyb. LiDAR měří vzdálenost k povrchům asi do 5 m: používáme ho k přesnému „ťuknutí“ na kontrolní body na okraji plochy a k položení mapy na zem. **Neposkytuje** globální polohu ani model terénu celé lokality.

Kompas (chyba 10–20°) ani GPS (chyba 3–5 m) na přesné umístění mapy nestačí. Rozhoduje natočení: aby roh mapy 141 m od středu seděl na 0,5 m, musí být azimut přesný asi na **0,2°**. Cílem je proto přesnost **~0,5 m** po kalibraci z okraje plochy, nikoli slib „0,5 m všude“. Aplikace vždy zobrazí aktuální nejistotu a podle ní zvětší nebezpečná místa (bezpečnostní rezerva). Postup je popsaný v sekci [Orientace iPadu v terénu](#orientace-ipadu-v-terénu).

ARKit běží s `worldAlignment = .gravity`; GPS, kompas a kalibrační body zpracovává EKF a vykreslení se vyhlazuje. Jakmile natočení určí aspoň dva zaměřené zemní body, filtr kompas ignoruje: test v budově ukázal, že systematická chyba kompasu jinak za 17 s pootočila zkalibrovanou mapu asi o 24°. Po každém zaměřeném bodu se zobrazení přepne na nový fit okamžitě, bez vyhlazení. Vyhlazení otáčí nejvýš o 1° za sekundu, takže po opravě natočení o 178° zůstávaly značky bodů 1–5 m vedle (ověřeno přehráním záznamu). Značky známých bodů navíc kreslíme přímo podle filtru, ne podle vyhlazeného překryvu. Při ztrátě sledování se překryv skryje; po resetu nebo návratu ověřit zarovnání na nezávislém bodu. Rozdíly mezi resetem AR a úplným restartem filtru, propagaci nejistoty i testovací postup popisuje [fúze polohy](docs/research/fuze-polohy-gps-arkit.md). Na geografické sledování od Applu (`ARGeoTrackingConfiguration`) ani na Google VPS se nespoléháme; jejich dostupnost na místě je neověřená.

Kalibrace na bodech se známými souřadnicemi z ČÚZK geografické umístění podle zadání nenahrazuje, ale zpřesňuje: mapa zůstává svázaná s geografickými souřadnicemi, GPS a kompas dávají výchozí odhad. Ruční posuvník azimutu a posunu slouží jen k doladění po automatické kalibraci. Kvalitu určení polohy zobrazíme a kalibraci uděláme explicitní. Při chůzi ověříme výšku kamery, umístění na zem, drift a viditelnost.

Zadání povoluje přesunout simulovanou lokalitu **pouze posunem a rotací**. Venku musí měřítko zůstat 1:1. Zmenšení je vhodné pro samostatnou stolní demonstraci.

Pro úroveň 4 obstaráme vhodná data terénu a ortofota se zdokumentovanými zdroji a licencemi. Samotná LiDAR síť nejbližšího okolí tento požadavek na geografickou vizualizaci nesplňuje. Upřednostňujeme lokální zpracování a lokální data; přesnou polohu zařízení držíme na zařízení a neukládáme ji do logů ani neposíláme do telemetrie. Případné externí služby se snímky nebo terénem a jejich síťové požadavky zdokumentujeme.

## Orientace iPadu v terénu

Do plochy nesmíme vstoupit, dokud aplikace neukáže bezpečná místa. Kalibraci proto děláme **zvenku, z okraje plochy**. Zvolený postup (podrobně v [rešerši](docs/research/README.md)):

1. **Příprava doma:** z katastru a ortofota ČÚZK vybrat 3–5 kontrolních bodů mimo plochu (rohy plotů, obrubníky, poklopy) a 1–3 vzdálené cíle (věž, komín). Převést je v Pythonu do EPSG:3045 přes EPSG:4258 s gridem ČÚZK, ne přímo z EPSG:5514.
2. **Hrubé umístění** podle GPS a kompasu slouží jen k nalezení bodů. Nejistota je desítky metrů, žádná trasa dovnitř.
3. **Kalibrace z okraje:** body na okraji zaměřit křížkem a LiDARem (medián z 5 ťuknutí), aplikace spočítá natočení a posun mapy (2D Helmert).
4. **Vzdálená věž:** zaměření vzdáleného cíle dá nezávislý přesný azimut (kombinace s body ≈ 0,1–0,2°, odhad).
5. **Kontrola na nezávislém bodě**, který nebyl ve výpočtu: chyba ≤ 0,3 m, jinak se nevstupuje.
6. **Bezpečnostní rezerva:** nebezpečná místa se zvětší o r = k · √(σ₀² + (d · σθ)² + (c · s)²), k = 2.
7. **Vstup** jen tam, kde je rezerva malá (< ~1 m). Po ~50 m chůze rekontrola na věž. Dozimetr zůstává hlavní ochranou.
8. **V aplikaci:** všechna geo čísla v `Double`, do RealityKitu jen malé lokální offsety jako `Float`. ARKit běží s `.gravity`; po zaměření dvou zemních bodů filtr kompas ignoruje (viz výše).

**Odkud vzít body** (podrobně v [rešerši, kapitola 9](docs/research/README.md#9-odkud-vzít-body)):

- Přesné body (katastr s kódem kvality 3, bodové pole ČÚZK, technická mapa) jsou hlavně ve městech. Katastr je přesný jen asi v polovině katastrálních území, na venkově je často překreslená mapa s chybou ~1 m. Ortofoto ČÚZK je všude (chyba ~0,2–0,3 m) a vzdálené cíle (kostely, stožáry VVN) skoro všude. Stromy jako body nepoužíváme (chyba až 5 m).
- Aplikace použije **záložní kaskádu**: přesné body na okraji → body z ortofota se vzdáleným cílem → jeden bod + vzdálený cíl + vlastní kolíky → Slunce → obejití plochy s GPS. Podle hrubého odhadu (ne měření) splní 0,5 m asi v 95 % lokalit, ve zbytku (hlavně les) ukáže velkou rezervu.
- Body vybere předem skript v Pythonu ze služeb ČÚZK a OSM a předá je aplikaci jako GeoJSON.

Čísla v rešerši jsou zčásti ověřená ze zdrojů a přepočtem, zčásti odhady. Drift ARKitu a přesnost zaměření musíme ověřit testem v terénu.

## Plán implementace

Milník 3 (analytické výstupy úrovní 0–3 a kontrakt souborů) je **hotový**; milníky spojené s nativní aplikací pro iPad a terénní demonstrací zatím zbývají.

### 1. Ověřit postup práce se zařízením a umístění v AR

- Potvrdit přístup k Macu, Xcode a podepisování pro zařízení (hardware je známý: iPad Pro Cellular s GPS a LiDARem).
- Spustit na iPadu minimální nativní aplikaci s oprávněními ke kameře, poloze a azimutu.
- Implementovat kalibraci z okraje plochy (body z ČÚZK + LiDAR, vzdálená věž, kontrolní bod) podle [rešerše](docs/research/README.md).
- Venku ověřit osy a znaménka, drift při chůzi a reziduum na kontrolním bodu (testy T1–T8 v [hlavním reportu](docs/research/orientace-ipadu-bez-vstupu.md)).
- Zaznamenat pozorované zarovnání, azimut, drift a selhání sledování. Rozhodnout, zda je úroveň 5 s kalibrací a dostupnými senzory proveditelná.
- Zavést izolované vývojové/testovací prostředí, které používá zkopírované nebo syntetické vstupy a zapisuje výstupy do samostatné složky, aniž by měnilo zdrojové datasety nebo skutečná uživatelská data.

**Podmínka splnění:** demonstrace na zařízení venku a zdokumentovaný způsob, jak projekt bezpečně vyvíjet a ověřovat.

### 2. Zavést společný kontrakt souborů a jeden průchod od začátku do konce

- Specifikovat konfiguraci, standardní exporty, verzovaný manifest a importní balíček.
- Načíst poskytnutý dataset, odvodit jeho mřížku a ověřit souřadnice a jednotky v QGIS.
- Vygenerovat jednu skutečnou izolinii dávky a importovat ji do aplikace pro iPad.
- Zkontrolovat, že se stejná geometrie objeví na očekávaném geografickém místě a v očekávané velikosti.

**Podmínka splnění:** jeden reprodukovatelný výsledek projde ze surových dat až do skutečného zařízení bez napevno zadané geometrie.

### 3. Dokončit analytické výstupy *(hotovo)*

- Vytvořen geografický přehled (`results/rough.png`), izolinie dávkového příkonu (`results/isolines_total.geojson`), identifikace radionuklidů (`results/summary_spectrum.png`, `results/nuclides.md`, `results/nuclides.json`), mapy čistých četností pro všechny kandidáty (`results/maps/`) a exporty (`results/results.kmz`, `results/manifest.json`).
- Jeden příkaz řízený konfigurací (`python -m hotspots --config config.yaml`) se zafixovanými verzemi závislostí (`requirements.txt`), ověřený jednotkovými testy i na syntetických scénářích `synthgen`.
- Zbývá jen doplnit případnou zpětnou vazbu mentorů a kontrolu vybraných spekter v InterSpecu / QGIS.

**Podmínka splnění:** úrovně 0 až 3 mají zdokumentované, reprodukovatelné výstupy se zdůvodněnými vědeckými rozhodnutími.

### 4. Dokončit vizualizaci na iPadu

- Importovat libovolné platné výstupní balíčky bez nového sestavení aplikace.
- Implementovat čitelné vrstvy a legendy pro rastr dávky, izolinie a mapy radionuklidů.
- Webový 3D přehled s terénem a ortofotem je implementovaný v kroku `view3d`; zbývá lidský videozáznam a dokončení návaznosti vrstev na AR venku ve skutečném měřítku.
- Implementovat explicitní přesun pro demonstraci, stav určení polohy, kalibraci a obnovení sledování.
- Ověřit práci venku na skutečném iPadu, včetně všech požadovaných vrstev.

**Podmínka splnění:** obě vizualizační demonstrace lze zopakovat podle zdokumentovaných pokynů.

### 5. Nacvičit hodnocení na skrytém datasetu a odevzdat

- Spustit pipeline v čistém prostředí jen podle README.
- Na upraveném nebo syntetickém druhém datasetu ověřit, že cesty, vlastnosti mřížky, úrovně a spektrální okna jsou konfigurovatelné.
- Importovat nové výsledky do aplikace bez úprav kódu a bez nového sestavení.
- Ověřit převody souřadnic, geometrii izolinií, spektrální výpočty a shodu mezi zdrojem a prohlížečem smysluplnými kontrolami a nezávislými referenčními nástroji.
- Zdokumentovat skutečné kroky instalace, spuštění, importu a kalibrace, podporovaný hardware, omezení a zdroje dat.
- Natočit stolní a venkovní demonstraci a dodat všechny požadované výstupy.
- Před odevzdáním zkontrolovat úplnost prohlášení o použití AI v `AI_USE.md` a licenčních poznámek.

**Podmínka splnění:** jiný člověk dokáže zreprodukovat analýzu a načíst její výsledky podle README, aniž by se musel ptát týmu na chybějící kroky.

Po dohodě na kontraktu souborů může práce běžet nezávisle: analýza, vizualizace na iPadu, určení polohy v AR a integrace/dokumentace. Práce s pomocí AI by měla mít explicitní vstupy, výstupy a akceptační kontroly. Vědeckou interpretaci by měla ověřit lidská kontrola a zpětná vazba mentorů; chování AR musí ověřit testování na skutečném zařízení.

## Omezení a známé problémy

### Analýza

- **Bez převodu na Bq a dílčí dávkový příkon:** čisté četnosti v oknech (`cps`) nelze bez kalibrace účinnosti a odezvy detektoru převést na aktivitu v Bq ani na příspěvek jednotlivých radionuklidů k dávkovému příkonu.
- **Vyšší detekční meze u silných hotspotů:** ve volném terénu je bodový zdroj nalezen od asi 1,6 cps (Ir-192) a 3,3 cps (Co-57) čisté četnosti nad zdrojem, 8 m od hotspotu Cs-137 až od asi 11 cps a 7 cps kvůli jeho silnému Comptonovu kontinuu a rozptýlenému záření (měřeno skriptem `scripts/validate_detection.py --limits 8`).
- **Analytická jádra Co-57 a Ir-192:** syntetická data s těmito radionuklidy vycházejí z přibližné fyzikální odezvy detektoru, ne z měření; ověřují postup analýzy, ne přesný tvar spektra.
- **Stripping na okraji rozsáhlého zdroje:** kde se tvar spektra mění s geometrií (okraj disku Cs-137), zůstávají v mapách Co-57 a Ir-192 tenké prstence; do obrysů se nedostanou díky spektrálnímu potvrzení ostrůvků.
- **Citlivost úrovně 10 µSv/h na šum:** oba jižní hotspoty mají v průměru CSV a GeoTIFFu maxima 9,83 a 9,36 µSv/h, tedy těsně pod hranicí 10 µSv/h; jiná realizace šumu může jejich polohu vůči této izolinii změnit.
- **Nevysvětlená bodová anomálie dávky (47,6 µSv/h v průměru, 49,6 µSv/h v CSV):** centrální maximum příkonu dávky v bodě (458178, 5549534) není vysvětleno žádným radionuklidem ve spektru a vyžaduje nezávislé ověření (viz [`results/nuclides.md`](results/nuclides.md)).
- **Nevysvětlené místní píky 272 a 384 keV:** neodpovídají žádnému kandidátovi ani přírodní linii; identifikaci by potvrdil jen ruční spektrometr nebo informace od organizátorů.
- **Energetická okna laděná na NaI(Tl):** výchozí okna a model rozlišení počítají s detektorem NaI(Tl) o 7 % FWHM při 662 keV; pro jiný detektor nebo energetickou kalibraci je třeba upravit `config.yaml`.

### AR a iPad

- **Přesnost AR nemůže být lepší než georeferencování samotné mapy záření.** Pokud byly souřadnice dat změřené GPS bez RTK, nese mapa sama chybu řádově metrů a žádná kalibrace iPadu ji neopraví.
- Kompas iPadu (10–20°) a GPS (3–5 m) samy na přesné umístění nestačí. Přesnost ~0,5 m závisí na kalibraci z okraje a na dostupnosti kontrolních bodů a výhledu na vzdálený cíl.
- Body nalezené přímo na iPadu v okolí 50 m mají kvůli Helmertově transformaci na serveru ČÚZK σ ≈ 1 m (OSM 3 m) a okruh se měří od GPS s chybou několika metrů; v mnoha místech se žádný bod nenajde.
- Syntetický balíček před NTK ([docs/ntk-test.md](docs/ntk-test.md)) má radiaci vymyšlenou. Značky ČÚZK 1055, 539 a 1054 vybrané z databáze zatím nikdo na místě nedohledal. Import, soulad mapy a AR a obnovení po restartu nebyly ověřeny na fyzickém iPadu.
- Kontrolní body z kroku `controlpoints` jsou jen kandidáti z databází; zda jsou v terénu dohledatelné a nepoškozené, zatím nikdo na místě neověřil. Na Letné leží všechny tři zemní body jižně od plochy (viz [kontrolní body](#kontrolní-body-pro-kalibraci-ar-úroveň-5)).
- Drift ARKitu venku na našem iPadu zatím nikdo nezměřil (literatura 0,5–2 % ušlé vzdálenosti). Do rezervy ho proto započítáváme a po delší chůzi je nutná rekontrola.
- Zpomalení aplikace při terénním testu ([issue #19](https://github.com/HackFJFI-2026/strazci-mesicniho-svitu/issues/19)) zatím nebylo změřeno, takže únik paměti není prokázán ani vyloučen. Preventivně jsme vypnuli nepoužívanou rekonstrukci sítě a `sceneDepth` ARKitu, omezili dekódované textury, přesunuli dekódování mimo hlavní vlákno, rušíme úlohy při přechodu na pozadí a omezili cache. Podrobnosti jsou v [README aplikace](app/HotspotAR/README.md#paměť-a-výkon-v-terénu). Měření v Instruments na iPadu zbývá udělat.
- Seznam blízkých kalibračních bodů řadí podle GPS. Při chybě GPS několik metrů může bod těsně za hranicí 50 m skončit ve sbalené sekci, nebo naopak. Totožnost bodu raycast neověří, uživatel musí najít fyzickou značku.
- Plynulost scrollování ovládacího panelu při živém AR je ošetřená podle analýzy kódu (oddělená telemetrie, publikování jen změn, rezerva z obdélníku kolem vrstev), ale na iPadu zatím nebyla změřená.
- AR je navigační pomůcka, ne bezpečnostní systém. Hlavní ochranou při vstupu do plochy zůstává dozimetr.

## Užitečné open-source projekty

| Projekt | Zamýšlené použití |
| --- | --- |
| [InterSpec](https://github.com/sandialabs/InterSpec) | Nezávislá kontrola spekter a analýza píků; doporučeno zadáním |
| [QGIS](https://github.com/qgis/QGIS) | Kontrola geografického zarovnání, rastrů, izolinií a exportovaných souborů |
| [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) | Volitelný mapový/terénní prohlížeč v prohlížeči, pokud se bude hodit |
| [CesiumJS](https://github.com/CesiumGS/cesium) | Alternativní geografický 3D prohlížeč; zdroje terénu a snímků je nutné vybrat zvlášť |
| [LocAR.js](https://github.com/AR-js-org/locar.js) | Alternativa AR založené na poloze v prohlížeči, pokud by se nativní přístup nehodil |
| [AR.js](https://github.com/AR-js-org/AR.js) | Širší příklady AR v prohlížeči a alternativní přístupy |

Jde o referenční nástroje a možnosti, ne o nainstalované závislosti ani požadavek integrovat každý z projektů. Při převzetí kódu nebo dat zachováme příslušné licence a upozornění.

## Odevzdání a licence

Zadání vyžaduje veřejný repozitář s úplným README, konfigurací, zafixovanými závislostmi nebo reprodukovatelným prostředím, výsledky analýzy a odkazy na demonstrace. Velká videa by měla být hostovaná jinde a odkázaná z repozitáře. Termíny a pokyny k odevzdání najdete v [INFO.md](INFO.md).

- Kód projektu je zveřejněn pod licencí MIT; viz [LICENSE](LICENSE).
- Kontrolní body a výřezy ortofota (`results/control_points.geojson`, `results/site.json`, `results/control_points/`) obsahují data ČÚZK pod licencí [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (zdroj: © ČÚZK) a data OpenStreetMap pod licencí [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) (© přispěvatelé OpenStreetMap); tyto licence mají u těchto dat přednost, viz [results/LICENSE](results/LICENSE).
- 3D prohlížeč obsahuje převzatou knihovnu [Three.js](https://threejs.org) 0.160.1 (© 2010–2023 Three.js Authors, licence MIT) v `hotspots/vendor/three/` včetně jejího [LICENSE](hotspots/vendor/three/LICENSE); doplňky `OrbitControls`, `CSS2DRenderer`, `RoundedBoxGeometry` a `RoomEnvironment` pocházejí ze stejného projektu.
- Poskytnutá data a zadání úlohy 4 HackFJFI 2026 (autoři: Václav Štěpán, Martin Kaschner, FJFI ČVUT) jsou zveřejněna pod licencí [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Toto README, odvozená projektová dokumentace ([docs/LICENSE](docs/LICENSE)) i vygenerované výsledky ([results/LICENSE](results/LICENSE)) jsou zveřejněny pod licencí [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
- [AI_USE.md](AI_USE.md) uvádí použité nástroje AI, k čemu jsme je používali (implementace kódu, rešerše knihoven, fyziky a metodiky, revize kódu, dokumentace a překlad) a jak jsme jejich výstupy ověřovali. Před odevzdáním ho ještě zkontrolujeme proti konečné podobě projektu.
- Tajné údaje, podpisové materiály pro zařízení, logy s přesnou polohou zařízení a velké generované vývojové soubory do správy verzí nepatří. Požadované výstupy k odevzdání ponecháme a zachováme upozornění třetích stran.

### Poděkování

V rámci přípravy dat bylo použito nástrojů vyvinutých v rámci projektu POSTŘEH.
Projekt „Pozemní a letecké výcvikové středisko pro týmy radiační havarijní připravenosti“ (POSTŘEH) byl podpořen Ministerstvem vnitra z programu Otevřené výzvy v bezpečnostním výzkumu 2023–2029 (OPSEC).
