# HotspotAR

**Od gama spekter k mapě hotspotů a jejich zobrazení v terénu na iPadu — pro přehlednou a bezpečnější orientaci v radiačně zatíženém prostředí.**

Open-source řešení úlohy 4 (*„Ukažte mi hotspoty!“*) pro **HackFJFI 2026**.

Repozitář obsahuje:
* **Analytickou pipeline v Pythonu** — konfigurovatelné zpracování dat z měření - výpočet izolinií a identifikace radionuklidů.
* **Stolní 3D prohlížeč** — samostatná webová vizualizace dávkového pole a terénu (DMR5G + ortofoto ČÚZK).
* **Nativní aplikaci HotspotAR** — rozšířená realita pro iPad Pro Cellular s LiDARem (iPadOS 18+) určená k prostorové vizualizaci hotspotů přímo v terénu.

## Co předkládáme porotě

| Úroveň | Řešení a ověřitelný výstup |
| --- | --- |
| 0: hrubý přehled | Georeferencovaný dávkový rastr nad mapou: [rough.png](results/rough.png). |
| 1: izolinie | [GeoJSON](results/isolines_total.geojson), [obrázek](results/isolines_total.png) a [číselný souhrn](results/isolines_total_summary.json). Úrovně 1 a 10 µSv/h jsou dosažené, 100 µSv/h není. |
| 2: radionuklidy | [Sumární spektrum](results/summary_spectrum.png), automatické verdikty a zdůvodnění v [nuclides.md](results/nuclides.md). |
| 3: rozložení nuklidů | [Mapy čistých četností](results/maps/nuclide_maps.png), GeoTIFF, GeoJSON a PNG pro každého kandidáta v [results/maps/](results/maps/). |
| 4: stolní 3D | Vlastní prohlížeč s terénem DMR5G, ortofotem ČÚZK a přepínáním dávky a nuklidů. [Postup vytvoření a ovládání](docs/prohlizec-3d.md). Stolní 3D model ukazuje úvod [prezentačního videa](https://github.com/DavidHovorka/strazci-mesicniho-svitu/releases/download/hotspot-ar-video-pr137/hotspot-ar-presentation-1080p.mp4) (34 s). |
| 5: AR v terénu | HotspotAR načítá nové výsledky bez sestavení, kalibruje polohu na známých bodech a zobrazuje rastry, izolinie a nuklidové stěny. Nezávislá kontrola před NTK dosáhla chyby **0,40 m**, podmínky a omezení níže. Kalibrace, kontrolní bod a svislé stěny radionuklidů v AR jsou v [prezentačním videu](https://github.com/DavidHovorka/strazci-mesicniho-svitu/releases/download/hotspot-ar-video-pr137/hotspot-ar-presentation-1080p.mp4) (34 s, MP4 ve [vydání](https://github.com/DavidHovorka/strazci-mesicniho-svitu/releases/tag/hotspot-ar-video-pr137)). |

![Aktuální hotspoty: dávkový příkon s izoliniemi a čisté četnosti detekovaných Cs-137 a Co-60](docs/img/hotspots.png)

*Přehled ze současné konfigurace. Co-57 ani Ir-192 nejsou detekovány. Reprodukce bez sítě: `python scripts/readme_hotspots.py`. [Samostatná dávková mapa s izoliniemi](results/isolines_total.png).*

## Výsledky a metoda analýzy

* **Vstupní data:** Mřížka **101 × 101 bodů** (10 201 měření, krok 1 m, 180 s na spektrum, ~510 hodin měření) v souřadnicích `EPSG:3045`.
* **Výpočet dávky:** Průměr CSV a GeoTIFFu pro snížení šumu **bez prostorového vyhlazování**, aby zůstala zachována ostrá maxima.
* **Výsledné hodnoty:** Maximum **47,63 µSv/h**; plocha nad 1 µSv/h je **1 313,9 m²** a nad 10 µSv/h **23,6 m²** (dva jižní hotspoty leží těsně pod hranicí 10 µSv/h).

| Kandidát | Verdikt | Detekční skóre, práh 5 σ |
| --- | --- | ---: |
| Cs-137 | **přítomen** | 264 |
| Co-60 | **přítomen** | 60,5 |
| Co-57 | **nepřítomen** | 3,1 |
| Ir-192 | **nepřítomen** | 3,3 |

* **Princip detekce:** Přítomnost nuklidu se potvrzuje kombinací prostorového přebytku v mapě a analýzy píku ve spektru (po odečtení pozadí a vlivu ostatních zdrojů), což brání falešným obrysům. Parametry jsou v [config.yaml](config.yaml), postup v [metodách analýzy](docs/metody-analyzy.md), [energetických oknech](docs/windows.md) a [detekci nuklidů](docs/nuclides.md).
* **Validace:** Ověřeno bez chybného verdiktu na **19 testovacích scénářích a 100 syntetických mřížkách** (včetně slabých zdrojů a překryvů). Podrobnosti a detekční meze jsou v [dokumentaci ověření](docs/nuclides.md#ověření-na-datech-a-syntetických-scénářích).

![Sumární spektrum poskytnutých dat](results/summary_spectrum.png)

![Mapy čistých četností kandidátních nuklidů](results/maps/nuclide_maps.png)

## Spuštění analýzy

Potřebujete Python **3.12+**. Z kořene klonu:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m hotspots --config config.yaml
```

Jeden příkaz provede analýzu a exporty včetně 3D a přípravy kontrolních bodů. Archiv se nemusí rozbalovat. Výchozí konfigurace stahuje mapové podklady a veřejné kontrolní body, samotná analýza umí běžet offline. Pro vlastní data upravte **konfiguraci, nikoli kód**, a zvolte jiný `output_dir`, aby zůstaly odevzdané výsledky zachované. [Instalace, offline režim a iPad](docs/instalace.md), [postup pro druhý dataset](docs/workflow.md) a [notebook s analýzou](notebooks/analysis_walkthrough.ipynb) obsahují podrobnosti.

```bash
ruff check .
ruff format --check .
python -m pytest
cmp AGENTS.md CLAUDE.md
```

Závislosti jsou připnuté. Volitelné notebookové a prohlížečové testy mají samostatné soubory požadavků, viz [instalace](docs/instalace.md).

## 3D stolní prohlížeč (úroveň 4)

Pro libovolný dataset ve formátu zadání nastavte `input.archive` v konfiguraci a spusťte `python -m hotspots --config <config>`. Skutečný terén a ortofoto vyžadují při generování internetové připojení ke službám ČÚZK a lokalitu v pokrytí České republiky. Bez dostupného DEM vznikne rovina s viditelným upozorněním; nedostupné ortofoto nahradí barvy dávky s vlastním upozorněním.

```bash
python -m hotspots --config config.yaml --steps view3d export
```

Vygenerované `results/view3d/index.html` otevřete přímo v prohlížeči. Obsahuje data, ortofoto i Three.js, po vytvoření tedy funguje offline a bez serveru. HTML není verzované, v klonu jsou [metadata scény](results/view3d/scene.json) a tento náhled. Prohlížeč ukazuje skutečný reliéf, izolinie, logaritmickou plochu hodnot a komentovanou prohlídku. Výška radiační plochy vyjadřuje hodnotu, nikoli skutečnou výšku radiace. [Ovládání, zdroje a omezení](docs/prohlizec-3d.md).

![Stolní 3D model průzkumu: reliéf s ortofotem, dávkové pole na terénu, izolinie a hotspoty se svislými popisky; vodorovná 3D plocha je vypnutá](docs/img/tabletop-3d.png)

Snímek vznikl z aktuálního `results/view3d/index.html` (`?shot=hero`, 1600×1000 px, bez volitelné 3D plochy hodnot).

## Import analytických výsledků do iPadu

1. [Sestavte a nainstalujte HotspotAR](docs/instalace.md#ipad-aplikace-xcode) na iPad Pro Cellular s LiDARem.
2. Přeneste **celou složku `results/`**, včetně `manifest.json`, `maps/`, `site.json` a výřezů bodů, do aplikace Soubory. V HotspotAR zvolte **Import → Analysis results folder / manifest** a vyberte složku. GeoTIFF se zobrazuje přes exportované PNG, proto ponechte `outputs.png_overlays: true`.
3. Balíček s vlastním `site.json` nastaví lokalitu a body. Pro jiný dataset bez vlastní lokality nejprve vymažte vrstvy. Dávka a jednotlivé nuklidy mají samostatné přepínače, legendy a jednotky; obrysy lze zobrazit jako svislé stěny.
4. Najděte fyzické značky podle místopisu ČÚZK. Na alespoň dvou vzdálených bodech namiřte křížek na značku a použijte **Zaměřit**. LiDAR pomáhá zachytit její blízký povrch. GPS a kompas dávají hrubý výchozí odhad, zemní kalibrace určí posun a natočení.
5. Třetí bod s předponou `CHECK-` použijte jen přes **Ověřit**. Nezapočítá se do fitu. Kontrolu opakujte po chůzi. Při driftu znovu zaměřte kalibrační body, při omezeném sledování se řiďte výzvami aplikace a nehodnoťte překryv jako přesný.

Terénní ukázky se syntetickými daty a postup najdete v [popisu terénního testu](docs/ntk-test.md#snímky-z-terénního-testu).

Po novém běhu či restartu vrstvy znovu importujte a kalibrujte. [Podrobný návod aplikace](app/HotspotAR/README.md) popisuje import, mapu, stěny, práci s driftem a lokální záznamy. [Instalace](docs/instalace.md) zahrnuje také build frontu a stažení diagnostiky.

## Kontrolní body pro kalibraci AR (úroveň 5)

Python krok `controlpoints` vybírá body ČÚZK a vzdálené orientační cíle OSM mimo plochu. Přesný převod ČÚZK používá opravnou tabulku; při nedostupnosti se nejistota zvýší. Výstup obsahuje [site.json](results/site.json), [GeoJSON s místopisy](results/control_points.geojson) a výřezy ortofota. Body v databázi vždy ověřte v terénu. [Metoda, výběr a licence](docs/kontrolni-body.md), [rešerše kalibrace](docs/research/README.md).

### Terénní ověření před NTK

Při terénním testu tým naměřil na nezávislém bodu **CHECK-1054** (`CHECK-PPBP-729272-1054`) vodorovnou chybu **0,40 m** po kalibraci na značkách ČÚZK **1055 a 539**, vzdálených přibližně **80 m**. Záchyt použil LiDAR. Kontrolní značka je **šroub ve zdi přibližně 0,5 m nad zemí**, ne bod na dlažbě. Vyhodnocuje se vodorovná poloha, výška do této chyby nevstupuje.

Jde o výsledek konkrétního ověření na fyzickém zařízení, nikoli o zaručenou přesnost celé plochy nebo dlouhé procházky. Kontrolní bod nebyl součástí fitu, takže údaj není reziduem kalibrace. Syntetický balíček používá skutečné souřadnice ČÚZK a vymyšlené radiační vrstvy. [Balíček a postup nezávislé kontroly](docs/ntk-test.md).

![AR značka nezávislého kontrolního bodu vedle fyzické značky ve zdi](docs/img/field/check-point-marker.jpg)

*Oranžová značka „Check point 1“ je vykreslena podle kalibrace vedle skutečné značky ve zdi. Nejlepší ověření mělo chybu 0,40 m; snímek ukazuje umístění bodu, číselná chyba na něm zobrazena není.*

### Test v terénu mimo skutečnou lokalitu

Pro opakovatelnou demonstraci použijte [balíček NTK](docs/ntk-test.md) vytvořený skriptem `scripts/make_ntk_package.py`. Pro vlastní páskový trojúhelník je dostupný `scripts/make_field_test_site.py`; postup a omezení přesunu jsou v [pracovním postupu](docs/workflow.md#5-import-do-ipadu). Výsledky původního datasetu zůstávají v původních souřadnicích, případný rigidní přesun pro AR je v konfiguraci.

## Známá omezení a zbývající ověření

- **VIO driftuje při delší chůzi.** Přesné zaměření dvou bodů neopraví pozdější deformaci trajektorie ARKitu. Jedna kontrola 0,40 m není měřením dlouhodobého driftu; po chůzi je nutná další nezávislá kontrola a případná nová kalibrace.
- **Body kalibrace nesmí ležet v přímce.** Při testu u NTK leží kalibrační body 539 a 1055 i kontrolní 1054 v jedné přímce (odchylka 0,64 m na 105 m), takže kontrola 0,4 až 1,0 m neodhalí chybu natočení u hotspotů dál od této přímky. Aplikace slabou geometrii přijme se štítkem „Geometrie slabá“, kolinearitu ale hlídá jen u tří a více kalibračních bodů. Rozbor dat z iPadu, zdroje přesnějších bodů a postup do terénu: [přesnost kontrolních bodů](docs/research/control-points-accuracy.md).
- **Tma zhoršuje sledování i záchyt povrchu.** Za soumraku byl kompas při terénním testu nepoužitelný. GPS má chybu několika metrů a nemůže sama zajistit přesný překryv. Lampy OSM se σ **3 m** poskytují pouze hrubou orientaci.
- Přesnost podkladu omezuje přesnost celé AR mapy. LiDAR měří lokální povrch, neposkytuje globální polohu ani geodetický model celé lokality. AR vrstvy leží na rovině země; stolní 3D má samostatný model terénu.
- Nové směrové postupy, všechny kombinace vrstev, obnovení po restartu a dlouhodobý výkon nemají úplné ověření na fyzickém iPadu. CI a simulátor prokazují sestavení a logiku, nikoli chování kamer, GNSS nebo LiDARu. [Podrobnosti aplikace](app/HotspotAR/README.md).
- Čisté četnosti nejsou aktivita v Bq ani dílčí dávkový příkon. Centrální dávkové maximum a místní píky **272 a 384 keV** zůstávají nevysvětlené; neoznačujeme je za další identifikované nuklidy. [Analytická omezení a anomálie](results/nuclides.md).
- Senzorové záznamy a diagnostické snímky obsahují citlivé údaje a zůstávají lokálně. Import výsledků je offline; stahování map a veřejných bodů využívá síťové služby. [Soukromí při diagnostice](docs/instalace.md#stažení-diagnostiky).

## Podrobná dokumentace a licence

- [Instalace a provoz](docs/instalace.md), [data → analýza → iPad](docs/workflow.md), [průzkum dat](docs/dataset.md).
- [Metody analýzy](docs/metody-analyzy.md), [energetická okna](docs/windows.md), [detekce a validace](docs/nuclides.md), [syntetické datasety](docs/synthetic-dataset.md).
- [HotspotAR](app/HotspotAR/README.md), [HotspotCore](app/HotspotCore/README.md), [rešerše orientace](docs/research/README.md), [model fúze GPS a ARKitu](docs/research/fuze-polohy-gps-arkit.md).
- [Jak přispět](CONTRIBUTING.md), [pokyny akce a odevzdání](INFO.md), [prohlášení o použití AI](AI_USE.md).

Kód má licenci [MIT](LICENSE). Zadání, poskytnutá data a odvozená dokumentace a výsledky mají [CC BY-SA 4.0](docs/LICENSE), viz také [licence výsledků](results/LICENSE). Geodetické body a ortofoto: **© ČÚZK, CC BY 4.0**; data OSM: **© přispěvatelé OpenStreetMap, ODbL 1.0**. Three.js 0.160.1 je přiložený pod [MIT](hotspots/vendor/three/LICENSE). Autoři dat úlohy 4: Václav Štěpán a Martin Kaschner, FJFI ČVUT.

Při přípravě dat byly použity nástroje projektu POSTŘEH, podpořeného Ministerstvem vnitra v programu Otevřené výzvy v bezpečnostním výzkumu 2023–2029 (OPSEC).
