# Prezentační lokality pro AR a stolní 3D

Seznam míst: [`locations.yaml`](../locations.yaml). Jedním příkazem generátor vytvoří syntetický průzkum, analýzu, kalibraci pro iPad a 3D prohlížeč. **Radiace je vymyšlená a nevypovídá o skutečném záření.** Kontrolní body mají skutečné souřadnice a s mřížkou se neposouvají.

## Připravená místa

Z kořene repozitáře v Pythonu 3.12+ s `requirements-dev.txt`:

```bash
.venv/bin/python -m scripts.make_location_package --name ntk-technicka
.venv/bin/python -m scripts.make_location_package --name letna
.venv/bin/python -m scripts.make_location_package --name karlovo-namesti
# Nebo všechna místa postupně:
.venv/bin/python -m scripts.make_location_package --all
```

- **NTK Technická:** střed `50.1035069,14.3900936`, zmražené body ČÚZK 1055 a 539 a nezávislá kontrola 1054. Jde o střed nového prezentačního balíčku; původní `make_ntk_package.py` zachovává výchozí střed i výstup.
- **Letná:** příkaz vypíše cestu k existujícímu `results/`, nic nepřepočítává ani nepřepisuje. Tuto složku přeneste na iPad. Ignorovaný `results/view3d/index.html` může v čistém klonu chybět; získejte ho od autora výsledků nebo spusťte `.venv/bin/python -m hotspots --config config.yaml --steps view3d`. Tím se vytvoří jen prohlížeč dodaného datasetu, ne nová syntetická Letná.
- **Karlovo náměstí:** přibližný střed `50.0758,14.4190`, `verified: false`. Kandidát pro prezentaci byl vybrán bez ověřeného porovnání bodů. Síťový proxy blokoval Nominatim, ČÚZK i Overpass, proto nejsou ověřeny body, základna ani přístupnost. Na Macu se sítí sestavte balíček a ověřte body i střed na ortofotu a v terénu. Pokud střed není na volné zpevněné ploše mimo silnici, změňte ho a vytvořte nový výstup. Generátor `verified` nepřepisuje.

Výstupní složka musí být nová nebo prázdná; opakovaný běh ji nepřepíše. Zvolte jiné `--out`, např. `--out synthetic/output/karlovo-namesti-v2`. `--all --out synthetic/output/prezentace` vytvoří podsložky podle názvů. Při chybě se běh zastaví a dokončené složky zůstanou.

## Přidání nebo změna místa

Do `locations.yaml` přidejte jednoznačný název a střed. Souřadnice mohou být `lat,lon` ve WGS 84 nebo `E,N` v metrech EPSG:3045. `size` je šířka mřížky v metrech (výchozí 36); obdélníkový scénář zachová poměr stran.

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

`--scenario synthetic/scenarios/ntk_forecourt.json` vybere vlastní šablonu `synthgen`. Generátor rovnoměrně změní velikost mřížky i relativní polohy zdrojů, zachová síly, seed a pozadí a přesune střed. Výchozí scénář je NTK. Počet bodů přibližně odpovídá původnímu kroku; velikost musí být 1–500 m a rozměry umožnit pravidelnou mřížku.

Kontrola odmítá zahraniční středy podle zmraženého obrysu Česka z Natural Earth (public domain) s malou tolerancí u hranice; nejde o její geodetickou definici.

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

Nová lokalita vyžaduje internet pro geodetické body **ČÚZK BodovaPole**, při jejich nedostatku také RÚIAN a VFK. Přesná transformace stahuje opravnou tabulku PROJ z `cdn.proj.org`; bez ní se nejistota zvýší o chybu přibližné transformace.

Bez použitelné dvojice ČÚZK se zkusí **OpenStreetMap / Overpass**. Body OSM označené `OSM FALLBACK` mají σ 3 m a slouží jen k hrubé orientaci. Zmražený soubor zaznamená původ a dostupnost služeb. Prázdná nebo geometricky nepoužitelná kalibrace skončí chybou.

Generátor hledá do 150 m od středu a upřednostní body ČÚZK i dvojici se základnou alespoň 20 m, vhodnou vzhledem k nejistotě. Další oddělený bod rezervuje jako `CHECK-…`; **nezaměřujte ho**. Chybějící kontrolní bod vyvolá varování. Skutečné značky, přístupnost i jejich rozložení ověřte na místě; seznam nezaručuje přesnou kalibraci.

ČÚZK ortofoto a DMR5G/DMP se stahují pro výřezy a 3D podklad. Výpadek výřezů neblokuje export; chybějící terén či ortofoto prohlížeč nahradí rovinou či barevným podkladem. Generátor nepoužívá Nominatim, střed zadává tým. AR složka i HTML prohlížeč s vloženými daty fungují offline.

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

Používáte-li vlastní bundle identifier, nahraďte `cz.hackfjfi.hotspotar`.

V Nuclei GO zvolte **Import → Analysis results folder / manifest** a vyberte celou složku. Zkontrolujte oranžové označení syntetických dat, vrstvy `SYNTHETIC - …`, body kalibrace a samostatný marker `TEST` ve středu. Marker TEST není kalibrační bod. Nepoužívejte **Place site here**, posunulo by i skutečné body mimo jejich polohy. Podrobný postup kalibrace je v [návodu NTK](ntk-test.md).

## Stolní 3D a ověření

Otevřete `ipad/<NÁZEV>-SYNTHETIC-DATA/view3d/index.html` přímo v prohlížeči. Data a Three.js jsou vložené v HTML, není potřeba server. Stejný soubor lze přenést na prezentační počítač. [Ovládání a omezení prohlížeče](prohlizec-3d.md) popisují terén, radiační plochu i náhradní podklady. Verze Python balíčku je v `package-build.json`, `view3d/scene.json` i metadatech HTML.

Automatické testy používají syntetická data v dočasných adresářích a nahrazené síťové služby. Ověřují parsování středu, odmítnutí zahraničí, změnu měřítka, výběr bodů, výpadky služeb, manifest, TEST marker, archiv a 3D výstup. **Import, senzory a zarovnání na fyzickém iPadu tím nejsou ověřené.** Před prezentací proveďte import a kalibraci na skutečném zařízení a každém místě.
