# Stolní 3D prohlížeč (úroveň 4)

Prohlížeč funguje pro libovolný dataset ve formátu zadání. V konfiguraci nastavte `input.archive` na jeho ZIP archiv (a správné názvy členů `input.csv` a `input.geotiff`) a spusťte `python -m hotspots --config <config>`. Skutečný terén a ortofoto z výchozích služeb ČÚZK vyžadují při generování přístup k internetu a lokalitu v pokrytí České republiky. Při chybě nebo chybějícím pokrytí DEM vznikne rovina s viditelným upozorněním; nedostupné ortofoto nahradí barvy dávkového rastru s vlastním upozorněním. Pro samostatné vygenerování úrovně 4 použijte:

```bash
python -m hotspots --config config.yaml --steps view3d export
```

Vznikne jediný soubor `results/view3d/index.html`, který stačí otevřít v prohlížeči (Chrome, Firefox, Safari i na iPadu). Data, ortofoto (JPEG) a knihovna **Three.js 0.160.1 (MIT)** jsou vložené přímo v HTML, takže prohlížeč funguje i **bez internetu** a bez lokálního serveru (`view3d.library: inline`). Soubor lze přenést na jiný počítač bez CSV, TIFFu či adresáře `maps/`; pro poskytnutá data má asi 2 MB. Síť je potřeba jen při generování (DMR5G a ortofoto ČÚZK). V Gitu je jen malý `scene.json` a obrázek, ne velké HTML; po checkoutu je proto nutné výstup vygenerovat. `export` přidává dokumenty `view3d` a `view3d_scene` do `results/manifest.json`.

![3D model poskytnutého průzkumu: diorama s ortofotem, skleněná plocha dávky v logaritmické výšce, izolinie a hotspoty](img/tabletop-3d.png)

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
| `resolution`, `texture_size` | Počet vrcholů DEM v obou osách (8–512, výchozí 128) a pixelů ortofota na delší straně (8–2048, v konfiguraci 2048). Pro nečtvercový průzkum se zachovají skutečné poměry stran v metrech. |
| `timeout_s` | Timeout mapového požadavku, výchozí 10 s; odpověď je omezená na 32 MiB. |
| `library` | `inline` (výchozí) vloží Three.js z `hotspots/vendor/three/` do HTML, `cdn` ho načítá z jsDelivr (menší soubor, ale potřebuje internet). |
| `texture_format` | `jpeg` (výchozí, menší) nebo `png` (bezztrátové) ortofoto v HTML. |
| `max_grid_nodes` | Mřížky hodnot nad tento počet uzlů se před vložením zředí celočíselným krokem (dávka maximem, nuklidy průměrem); výchozí 65 536. |
| `max_peaks` | Nejvýše tolik hotspotů dávky se v prohlížeči popíše; výchozí 6. |

**Metoda a souřadnice:** `hotspots/view3d.py` odvodí bbox z mřížky včetně půl kroku po obvodu a přidá okraj. Načte georeferencovaný DEM a pomocí Rasterio/GDAL jej bilineárně převzorkuje do `input.crs`; vzdálené služby dostávají bbox převedený do EPSG:3857. Stejně reprojektuje ortofoto. Souřadnice se posunou do lokálního středu (východ = X, nahoru = Y, sever = −Z), takže WebGL nepočítá ve velkých UTM číslech. Scéna (`schema_version: 2`) obsahuje kromě terénu, textur a izolinií také **surové mřížky hodnot** dávky a každého nakonfigurovaného nuklidu (float32, řádky od severu; výšky terénu jsou naopak od jihu, obojí je v souboru výslovně uvedené), verdikty se skóre a prahem a předem spočtené hotspoty. Hotspoty jsou lokální maxima dávky po vyhlazení σ = 1 m, sloučená do 5 m; popisek ukazuje naměřené maximum do 2 m od vrcholu a nuklidy, jejichž čistá četnost tam má významnost z ≥ `detection_z`. Skleněná plocha je pro zobrazení vyhlazená σ = 1 m, popisky a legenda nesou naměřené hodnoty. Izolinie se počítají stejnou metodou jako v úrovni 1 a výška každého vrcholu se dopočítá na stejném trojúhelníku jako terén. Prohlížeč neobsahuje žádné názvy lokality, souřadnice, úrovně ani názvy nuklidů; vše čte z vložené scény. `relocation` pro AR nemění geografickou polohu této stolní vizualizace.

**Terén a 3D plocha:** přepínač Terén mění pouze reliéf podkladu včetně izolinií, bodů a ukotvení popisků. Volba 3D plocha nezávisle zapíná výšku datové plochy v logaritmické škále; plocha dávky vyrůstá od nejnižší izolinie, takže se na ní dotýká země. 3D stromy z ČÚZK DMP se zobrazují jen nad terénem, v rovině se skryjí. Zvýraznění reliéfu je v rozhraní výslovně uvedeno a nemění naměřené hodnoty ani skutečné nadmořské výšky. DMR5G je model zemského povrchu, nikoliv 3D model budov a stromů. Bez platného DEM jsou prostorové volby vypnuté a mapa zůstane rovná. Po změně konfigurace nebo kódu prohlížeče je nutné HTML znovu vygenerovat výše uvedeným příkazem. Verzi balíčku obsahují metadata HTML i `scene.json`.

**Offline chování a omezení:** když síť při generování selže, DEM nepokryje celý bbox či je neplatný, krok vypíše varování a vytvoří rovinu v 0 m; při výpadku ortofota použije barvy dávky. Ortofoto je odmítnuto také při více než 20 % pixelů s neúplnou neprůhledností nebo při jednolitě černé či bílé odpovědi bez dat. Oba náhradní režimy jsou uvedené ve viditelném upozornění i během komentované prohlídky a v `scene.json`; řádek `WARNING` v logu označí zdroj, který selhal, bez adresy požadavku či soukromých hodnot. Pro offline generování nastavte `dem_url: null`, `orthophoto_url: null` a případně `dem_path`; pro celou pipeline také `overview.basemap: null`. Testy žádné mapy nestahují. Služby závisí na dostupnosti, pokrytí a licencích poskytovatele; ČÚZK nepokrývá zahraniční průzkumy. Výšky lokálního DEM musí být v metrech. Prohlížeč potřebuje WebGL; ověřený je v Chromiu (i se softwarovým vykreslováním) v rozlišení stolního počítače a iPadu, na fyzickém iPadu se Safari zatím ověřen nebyl. Rozlišení terénu i textur je pro přehled omezené a není náhradou geodetického modelu ani bezpečnostního rozhodnutí.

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

