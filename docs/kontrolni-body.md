# Kontrolní body pro kalibraci AR

GPS iPadu má chybu metrů a kompas 10–20°. Pro přesné umístění mapy v AR je proto nutná kalibrace: LiDARem zaměřit alespoň dva body se známými souřadnicemi na okraji plochy, případně vzdálenou věž pro směr. Krok `controlpoints` takové body najde automaticky z veřejných zdrojů a připraví je pro aplikaci. Postup vychází z [rešerše bodů dostupných všude](research/notes/orientace-bez-vstupu/body-dostupne-vsude.md).

```bash
python -m hotspots --config config.yaml --steps controlpoints
```

Krok potřebuje síť (`controlpoints.network: true` v `config.yaml`; bez sekce v konfiguraci je vypnutý a nic nezapisuje). Oblast průzkumu bere z mřížky (stejné hranice jako `grid.bounds_projected` v `manifest.json`), vyžaduje `input.crs: EPSG:3045` a výstupy zapíše do `output_dir`. Spuštěný samostatně doplní odkazy do existujícího `manifest.json` téže mřížky; `export` je přidá vždy, když krok ve stejném běhu proběhl.

Aplikace čte klíče nejvyšší úrovně `site` a `control_points` (`geojson` a `images` s výřezy ortofota), `documents` slouží jen pro přehled. Odkazují se pouze soubory, které ve složce skutečně jsou, protože aplikace při chybějícím odkazovaném souboru odmítne celý import.

Výpadek jednoho zdroje se jen zaloguje, ostatní zdroje se použijí. Do logu se nevypisují URL se souřadnicemi.

**Zdroje v pořadí priority** (každou URL lze v `config.yaml` změnit, `null` zdroj vypne):

| Zdroj | Služba | Druh bodu | Přesnost (σ souřadnic) | Licence |
| --- | --- | --- | --- | --- |
| Bodová pole ČÚZK: zhušťovací body ZhB, trigonometrické body ZPBP, podrobné body PPBP | ArcGIS REST `ags.cuzk.gov.cz/arcgis/rest/services/BodovaPole/MapServer` (vrstvy 38, 18, 42) | `ground`, s odkazem na místopis (`description_url`) | ZhB a ZPBP 0,02 m; PPBP podle třídy přesnosti, prázdná třída = 3 (0,14 m) | CC BY 4.0 ČÚZK |
| Lomové body katastru (tabulka `SOBR` ve VFK) | seznam k. ú. z `RUIAN/MapServer/7`, VFK z `services.cuzk.gov.cz/vfk/stavy/<YYYYMM01>/<k.ú.>.zip` (zkouší poslední 4 měsíce) | `ground` (roh budovy, zdi, plotu) | KK 3 = 0,14 m, KK 4 = 0,26 m (`cadastre_quality_codes`); bod bez kódu kvality se vyřadí | CC BY 4.0 ČÚZK |
| Vzdálené cíle z OpenStreetMap: věže, komíny, stožáry, stožáry VVN | Overpass API (3 servery, každý zkusí dvakrát) | `distantTarget`, 0,5–5 km od středu plochy | 2 m (`osm_sigma_m`); slouží k určení směru, při 2 km je to asi 0,06° | ODbL 1.0, © přispěvatelé OpenStreetMap |
| Ortofoto ČÚZK pro výřezy | WMS `ags.cuzk.gov.cz/arcgis1/services/ORTOFOTO/MapServer/WMSServer`, EPSG:3045 | jen obrázek | – | CC BY 4.0 ČÚZK |

**Převod souřadnic:** body ČÚZK jsou v S-JTSK (EPSG:5514). Převádějí se do EPSG:3045 přes `pyproj` přesnou transformací ČÚZK (S-JTSK → S-JTSK/05 s opravnou tabulkou, přesnost 0,035 m); tabulku stáhne PROJ z `cdn.proj.org`.

Když není dostupná, použije se Helmertova transformace s přesností 1 m, zapíše se varování a tato chyba se přičte do `sigma_m` každého bodu ČÚZK. Použitá transformace je uložená v `control_points.geojson` (`transformation`). `sigma_m` je vždy celková chyba (zdroj ⊕ transformace).

**Výběr:** zemní body musí ležet mimo plochu v pásu 5–40 m od jejího okraje (`band_m`), aby k nim šlo dojít bez vstupu, a nejméně 5 m (`hotspot_clearance_m`) od nejbližšího bodu mřížky s dávkovým příkonem nad 1 µSv/h (`hotspot_uSv_h`). Pokud pás obsahuje méně než dva body nebo jen jednu stranu plochy, rozšíří se až na 100 m (`fallback_max_m`) a log na to upozorní. Vybírá se postupně: nejdřív body na dosud nepokryté straně plochy, pak nejmenší σ, pak největší vzdálenost od už vybraných bodů (nejvýše `max_ground_points` = 6).

Vzdálené cíle se řadí podle viditelnosti (výška, typ, jméno; osvětlovací stožáry, větrací věže a nízké komíny se vyřadí) a blízkosti ke 2 km; vybírají se nejvýše 2 s rozdílem azimutu alespoň 30°. `control_points.geojson` obsahuje všechny zemní kandidáty (i nevybrané, s důvodem v `reason`) a použitelné vzdálené cíle.

**Výsledek pro Letnou (5. 12. 2026):** bodová pole daly 3 PPBP a 1 ZPBP, ZhB v okolí nejsou. Katastrální území Holešovice (730122) má v okolí plochy 251 lomových bodů, všechny **bez kódu kvality**, takže se žádný nepoužil. Vybrané jsou 3 zemní body 58–63 m jižně od plochy (záložní pás, v pásu 5–40 m nic není): trigonometrický bod ZPBP 1425-149 (σ 0,04 m) a podrobné body PPBP 730122-638 a -639 (σ 0,14 m); vzájemně jsou až 160 m od sebe.

Vzdálené cíle: Petřínská rozhledna (2,0 km, azimut 225°) a Jindřišská věž (1,7 km, 141°). Převod proběhl s opravnou tabulkou ČÚZK. Body leží jen na jižní straně, log proto varuje před horší přesností natočení; vzdálené cíle to částečně vyrovnají.

**Použití v terénu:** před výjezdem otevřete pro každý vybraný bod jeho místopis (`description_url` v `control_points.geojson`) a výřez `results/control_points/<id>.png` (křížek je na souřadnici bodu, měřítko 10 m, sever nahoře). V aplikaci importujte **Site / calibration JSON** (`results/site.json`) a potom složku výsledků, viz [import do iPadu](../README.md#import-analytických-výsledků-do-ipadu). Načtení `site.json` ověřuje test `SitePackage.load` v `swift test --package-path app/HotspotCore` (běží v CI na macOS).

**Omezení:**

- Kód kvality lomových bodů chybí v mnoha k. ú. (např. na Letné u všech bodů v okolí); bez něj se σ nedá určit a body se nepoužijí. Přesnost KK 3/4 platí jen pro body, které jsou v terénu skutečně stabilizované a nezměněné.
- Body ČÚZK mohou být zničené nebo zakryté (PPBP jsou často hřeby v chodníku). Existence bodu v databázi neznamená, že je v terénu vidět; ověřte místopis a ortofoto.
- Ortofoto má pixel asi 0,1–0,2 m a stromy nebo stíny mohou bod zakrýt; výřez slouží k nalezení místa, ne k měření.
- Souřadnice OSM nejsou geodetické (chyba až metry) a výška stavby se nepoužívá; vzdálený cíl musí být z místa vidět a je nutné mířit na jeho osu. Výběr nezohledňuje zákryt budovami ani stromy.
- Selhání služby (častý přetížený Overpass, nedostupný ČÚZK) vede k menšímu počtu bodů, ne k chybě; zkontrolujte log a počet bodů v `site.json` (aplikace potřebuje alespoň dva zemní body).
- S nastaveným `relocation` se krok přeskočí: body zůstávají na skutečné lokalitě, mimo přesunuté vrstvy, a `site.json` s `relocation: null` vedle manifestu by v aplikaci přesun zrušil. Pro přesunutou lokalitu připravte vlastní `site.json` (například `scripts/make_field_test_site.py`). Krok počítá jen s obdélníkovou plochou podle hranic mřížky.
- Když krok nic nezapíše (přesun, vypnutá síť nebo jiný CRS), odstraní své dřívější výstupy (`site.json`, `control_points.geojson`, výřezy), pokud patří k jiné mřížce nebo je nastaven přesun, a odkazy na ně z manifestu. Ručně vytvořený `site.json` bez `control_points.geojson` nikdy nemaže.
- Výřezy ortofota (`results/control_points/`) se commitují spolu s manifestem, který na ně odkazuje (`control_points.images`); bez nich by import složky z gitu selhal. Vytvoří je `python -m hotspots --steps controlpoints`. Jen obnovit výřezy už vybraných bodů, beze změny `site.json` a výběru, umí `python -m scripts.refresh_control_point_crops` (doplní i `image` v `control_points.geojson` a `images` v manifestu).

  Výřezy NTK obnoví `python -m scripts.refresh_control_point_crops --ntk` do `synthetic/ntk_crops/control_points/`. Při neúspěšném stažení zůstane původní výřez i odkaz zachovaný; úspěšná náhrada se zapíše atomicky.
- **Jak se výřezy dostanou na iPad:** protože jsou commitnuté, má je každá čistá kopie repozitáře. `scripts/ipad_install.sh --with-results` kopíruje `results/` z čisté kopie zvoleného commitu, takže výřezy přenese spolu s manifestem; stejně tak ruční import složky `results/` stažené z gitu. Balíček NTK (`scripts/make_ntk_package.py`) je bere ze `synthetic/ntk_crops/` offline. Karta bodu v aplikaci pak ukáže výřez a odkaz na místopis.
- **Licence výřezů:** Ortofoto ČR poskytuje ČÚZK od 1. 7. 2023 jako otevřená data pod licencí [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([podmínky ČÚZK](https://cuzk.gov.cz/Predpisy/Podminky-poskytovani-prostor-dat-a-sitovych-sluzeb/Podminky-poskytovani-prostorovych-dat-CUZK.aspx)). Výřez je upravené dílo: oříznutí na 30 × 30 m, převzorkování na 512 px, paleta 256 barev, křížek, popisek bodu a měřítko. Uvedení autora „© ČÚZK, CC BY 4.0“ je přímo v obrázku. Výřezy se stahují ze služby WMS `ORTOFOTO`; na fórech se objevily pochybnosti, zda pro WMS platí stejná licence jako pro datovou sadu, oficiální vyjádření ČÚZK v rozporu s CC BY 4.0 jsme ale nenašli.

**Konfigurace `controlpoints` v `config.yaml`:** `network`, URL služeb (`bodova_pole_url`, `cadastral_areas_url`, `vfk_url`, `overpass_urls`, `orthophoto_url`, `orthophoto_layer`), `band_m`, `fallback_max_m`, `target_range_m`, `hotspot_uSv_h`, `hotspot_clearance_m`, `cadastre_quality_codes`, `max_ground_points`, `max_targets`, `osm_sigma_m`, `crop_size_m`, `crop_pixels`, `timeout_s`. Neplatné hodnoty (např. URL bez HTTPS nebo `band_m` s obráceným pořadím) skončí chybou konfigurace s názvem klíče.

