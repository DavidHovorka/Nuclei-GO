# Prezentační lokality pro AR a stolní 3D

Seznam míst je v [`locations.yaml`](../locations.yaml). Generátor vytvoří syntetický průzkum, analýzu, kalibraci pro iPad a samostatný 3D prohlížeč jedním příkazem. **Radiace je vymyšlená a nevypovídá o skutečném záření na místě.** Kontrolní body mají skutečné souřadnice a s mřížkou se nepřesouvají.

## Připravená místa

Z kořene repozitáře, v prostředí s Pythonem 3.12+ a závislostmi z `requirements-dev.txt`:

```bash
.venv/bin/python -m scripts.make_location_package --name ntk-technicka
.venv/bin/python -m scripts.make_location_package --name letna
.venv/bin/python -m scripts.make_location_package --name karlovo-namesti
# Nebo všechna místa postupně:
.venv/bin/python -m scripts.make_location_package --all
```

- **NTK Technická:** střed `50.1035069,14.3900936`. Používá již zmražené body ČÚZK 1055 a 539 a nezávislou kontrolu 1054. Je to střed nového prezentačního balíčku; samostatný původní `make_ntk_package.py` si zachovává svůj původní výchozí střed i výstup.
- **Letná:** příkaz pouze vypíše cestu k existujícímu `results/` a nic nepřepočítává ani nepřepisuje. Na iPad přeneste tuto složku. `results/view3d/index.html` je ignorovaný soubor, proto v čistém klonu nemusí být. Vezměte ho od kolegy, který výsledky vytvořil, nebo samostatně spusťte `.venv/bin/python -m hotspots --config config.yaml --steps view3d`. Tento krok připraví pouze prohlížeč z dodaného datasetu, nikoli novou syntetickou Letnou.
- **Karlovo náměstí:** přibližný střed `50.0758,14.4190`, v seznamu `verified: false`. Vybráno jako otevřenější kandidát pro prezentaci, nikoli na základě ověřeného porovnání bodů. V tomto prostředí síťový proxy blokoval Nominatim, ČÚZK i Overpass; počet bodů, základna ani přístupnost plochy proto nejsou ověřené. Na Macu se sítí sestavte balíček, zkontrolujte body a střed na ortofotu a v terénu. Pokud střed neleží na volné zpevněné ploše parku mimo silnici, upravte ho a vytvořte nový výstup. `verified` je týmový záznam, generátor jej automaticky nepřepisuje.

Složka pro nově generované místo musí být neexistující nebo prázdná. Opakovaný běh ji nepřepíše; použijte nové `--out`, například `--out synthetic/output/karlovo-namesti-v2`. Při `--all --out synthetic/output/prezentace` vzniknou podsložky podle názvů. Zpracování se při chybě zastaví; již dokončené složky zůstanou zachované.

## Přidání nebo změna místa

Do `locations.yaml` přidejte položku s jednoznačným názvem a středem. Souřadnice lze zadat jako `lat,lon` ve WGS 84 nebo `E,N` v metrech EPSG:3045. Velikost je šířka mřížky v metrech, standardně 36. Obdélníkový vlastní scénář zachovává poměr stran.

```yaml
locations:
  - name: moje-lokalita
    center: "49.1951,16.6068"
    size: 36
    verified: false
```

Nebo vytvořte jednorázový balíček bez úpravy seznamu:

```bash
.venv/bin/python scripts/make_location_package.py \
  --name moje-lokalita --center 49.1951,16.6068 --size 36 \
  --out synthetic/output/moje-lokalita
```

`--scenario synthetic/scenarios/ntk_forecourt.json` umožní vlastní šablonu ve formátu `synthgen`. Generátor rovnoměrně změní velikost mřížky i relativní polohy zdrojů, zachová síly, seed a pozadí a přesune střed na zadané místo. Bez přepínače používá scénář NTK. Počet bodů odpovídá přibližně původnímu kroku mřížky; velikost musí být 1 až 500 m a rozměry musí umožňovat pravidelnou mřížku. Kontrola pokrytí odmítá zahraniční středy podle zmraženého kartografického obrysu Česka z Natural Earth (public domain), s malou tolerancí na hranici. Není to geodetická definice státní hranice.

Výstup je vždy pod ignorovaným `synthetic/output/`. Datasety, modely, stažené výřezy ani balíčky necommitujte.

```text
synthetic/output/moje-lokalita/
├── dataset/                              syntetický průzkum a známá pravda
├── control-points.json                    zmražené body včetně původu
├── ipad/MOJE-LOKALITA-SYNTHETIC-DATA/       složka pro import, manifest.json a site.json
│   ├── control_points.geojson             poznámky, původ, přesnost a místopis
│   ├── control_points/                    dostupné výřezy ortofota
│   ├── maps/                              vrstvy radionuklidů
│   ├── synthetic_truth/                   známá pravda a původní šablona
│   └── view3d/index.html                  samostatný stolní prohlížeč
├── ipad/MOJE-LOKALITA-SYNTHETIC-DATA.zip
└── package-build.json                     verze, původ a SHA-256 souborů
```

Pro opakované sestavení se stejnými body lze do položky seznamu přidat `control_points: synthetic/output/moje-lokalita/control-points.json` a výstup poslat jinam. Pro jiný střed body stáhněte znovu: předání `--center` vždy vypne zmražený snímek ze seznamu.

## Kontrolní body a síť

Nová lokalita vyžaduje internet pro geodetické body **ČÚZK BodovaPole**, při nedostatku bodů také RÚIAN a VFK. Přesná transformace potřebuje opravnou tabulku PROJ z `cdn.proj.org`; bez ní se do nejistoty bodů započítá přibližná transformace. Pokud se nenajde použitelná dvojice ČÚZK, zkusí se **OpenStreetMap / Overpass**. Body OSM jsou výslovně označené `OSM FALLBACK`, mají σ 3 m a slouží jen k hrubší orientaci. Původ a dostupnost služeb zůstávají ve zmraženém souboru. Prázdná nebo geometricky nepoužitelná kalibrace skončí chybou, nevznikne zdánlivě hotový prázdný balíček.

Generátor hledá do 150 m od středu. Upřednostní body ČÚZK a dvojici s dobrou základnou vzhledem k nejistotě, oddělenou alespoň 20 m. Další oddělený bod rezervuje jako `CHECK-…`, který **nezaměřujte**. Pokud kontrolní bod nenajde, vypíše varování. Skutečnou značku, přístupnost i rozložení bodů ověřte na místě; seznam není důkazem vhodnosti pro přesnou kalibraci.

ČÚZK ortofoto a DMR5G/DMP se stahují také pro výřezy a 3D podklad. Výpadek výřezů neblokuje export; chybějící terén nebo ortofoto prohlížeč výslovně nahradí rovinou nebo barevným podkladem. Samotný generátor nepoužívá Nominatim, střed zadává tým. Po sestavení jsou AR složka i vložený HTML prohlížeč použitelné offline.

## Přenos na iPad

Přes **Soubory** pošlete ZIP například AirDropem nebo přes iCloud Drive a na iPadu ho rozbalte. Zachovejte celou složku s `maps/`, `site.json` a manifestem pohromadě.

Na spárovaném Macu lze použít i `devicectl` (aplikace už musí být nainstalovaná):

```bash
xcrun devicectl list devices
xcrun devicectl device copy to \
  --device '<device-id>' \
  --domain-type appDataContainer \
  --domain-identifier cz.hackfjfi.hotspotar \
  --source synthetic/output/karlovo-namesti/ipad/KARLOVO-NAMESTI-SYNTHETIC-DATA \
  --destination Documents/KARLOVO-NAMESTI-SYNTHETIC-DATA
```

Používáte-li vlastní bundle identifier, nahraďte `cz.hackfjfi.hotspotar`. V Nuclei GO zvolte **Import → Analysis results folder / manifest** a vyberte celou složku. Zkontrolujte oranžové označení syntetických dat, vrstvy `SYNTHETIC - …`, body kalibrace a samostatný marker `TEST` ve středu. Marker TEST není kalibrační bod. Nepoužívejte **Place site here**, posunulo by i skutečné body mimo jejich polohy. Podrobný postup kalibrace je v [návodu NTK](ntk-test.md).

## Stolní 3D a ověření

Otevřete `ipad/<NÁZEV>-SYNTHETIC-DATA/view3d/index.html` přímo v prohlížeči. Data a Three.js jsou vložené v HTML, není potřeba server. Stejný soubor lze přenést na prezentační počítač. [Ovládání a omezení prohlížeče](prohlizec-3d.md) popisují terén, radiační plochu i náhradní podklady. Verze Python balíčku je v `package-build.json`, `view3d/scene.json` i metadatech HTML.

Automatické testy používají syntetická data v dočasných adresářích a nahrazené síťové služby. Ověřují parsování středu, odmítnutí zahraničí, změnu měřítka, výběr bodů, výpadky služeb, manifest, TEST marker, archiv a 3D výstup. **Import, senzory a zarovnání na fyzickém iPadu tím nejsou ověřené.** Před prezentací proveďte import a kalibraci na skutečném zařízení a každém místě.
