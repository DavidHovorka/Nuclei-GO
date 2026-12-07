# Kontrolní body pro kalibraci AR

GPS iPadu má chybu v metrech a kompas 10–20°. Přesné AR překrytí proto vyžaduje kalibraci LiDARem na alespoň dvou bodech se známými souřadnicemi u okraje plochy, případně na vzdálené věži pro směr. Krok `controlpoints` je automaticky najde ve veřejných zdrojích a připraví pro aplikaci. Postup: [rešerše bodů dostupných všude](research/notes/orientace-bez-vstupu/body-dostupne-vsude.md).

```bash
python -m hotspots --config config.yaml --steps controlpoints
```

Krok vyžaduje síť (`controlpoints.network: true`; bez sekce je vypnutý a nic nezapisuje). Oblast bere z hranic mřížky (`grid.bounds_projected` v `manifest.json`), vyžaduje `input.crs: EPSG:3045` a zapisuje do `output_dir`. Samostatně doplní odkazy do manifestu téže mřížky; `export` je přidá vždy, pokud krok proběhl ve stejném běhu.

Aplikace čte nejvyšší klíče `site` a `control_points` (`geojson`, `images` s výřezy ortofota); `documents` slouží jen pro přehled. Manifest odkazuje jen existující soubory, jinak aplikace odmítne celý import.

Výpadek jednoho zdroje se jen zaloguje, ostatní zdroje se použijí. Do logu se nevypisují URL se souřadnicemi.

**Zdroje v pořadí priority** (každou URL lze v `config.yaml` změnit, `null` zdroj vypne):

| Zdroj | Služba | Druh bodu | Přesnost (σ souřadnic) | Licence |
| --- | --- | --- | --- | --- |
| Bodová pole ČÚZK: zhušťovací body ZhB, trigonometrické body ZPBP, podrobné body PPBP | ArcGIS REST `ags.cuzk.gov.cz/arcgis/rest/services/BodovaPole/MapServer` (vrstvy 38, 18, 42) | `ground`, s odkazem na místopis (`description_url`) | ZhB a ZPBP 0,02 m; PPBP podle třídy přesnosti, prázdná třída = 3 (0,14 m) | CC BY 4.0 ČÚZK |
| Lomové body katastru (tabulka `SOBR` ve VFK) | seznam k. ú. z `RUIAN/MapServer/7`, VFK z `services.cuzk.gov.cz/vfk/stavy/<YYYYMM01>/<k.ú.>.zip` (zkouší poslední 4 měsíce) | `ground` (roh budovy, zdi, plotu) | KK 3 = 0,14 m, KK 4 = 0,26 m (`cadastre_quality_codes`); bod bez kódu kvality se vyřadí | CC BY 4.0 ČÚZK |
| Vzdálené cíle z OpenStreetMap: věže, komíny, stožáry, stožáry VVN | Overpass API (3 servery, každý zkusí dvakrát) | `distantTarget`, 0,5–5 km od středu plochy | 2 m (`osm_sigma_m`); slouží k určení směru, při 2 km je to asi 0,06° | ODbL 1.0, © přispěvatelé OpenStreetMap |
| Ortofoto ČÚZK pro výřezy | WMS `ags.cuzk.gov.cz/arcgis1/services/ORTOFOTO/MapServer/WMSServer`, EPSG:3045 | jen obrázek | – | CC BY 4.0 ČÚZK |

**Převod souřadnic:** body ČÚZK jsou v S-JTSK (EPSG:5514). `pyproj` je převádí do EPSG:3045 přesnou transformací ČÚZK S-JTSK → S-JTSK/05 (přesnost 0,035 m) s opravnou tabulkou z `cdn.proj.org`.

Bez tabulky se použije Helmertova transformace s přesností 1 m; zapíše se varování a chyba se přičte do `sigma_m` každého bodu ČÚZK. Použitá transformace je v `control_points.geojson` (`transformation`); `sigma_m` zahrnuje zdroj i transformaci.

**Výběr:** zemní body leží mimo plochu, 5–40 m od okraje (`band_m`) a nejméně 5 m (`hotspot_clearance_m`) od mřížkového bodu s dávkou nad 1 µSv/h (`hotspot_uSv_h`). Pokud v pásu nejsou dva body nebo více zastoupených stran, hledání se rozšíří do 100 m (`fallback_max_m`) a zapíše varování. Výběr nejprve pokrývá dosud nepokryté strany, pak upřednostní nižší σ a větší vzájemnou vzdálenost (nejvýše 6 bodů, `max_ground_points`).

Vzdálené cíle se řadí podle viditelnosti (výška, typ, jméno; vyřazují se osvětlovací stožáry, větrací věže a nízké komíny) a blízkosti 2 km. Vyberou se nejvýše dva s rozdílem azimutu alespoň 30°. `control_points.geojson` obsahuje všechny zemní kandidáty včetně nevybraných s důvodem (`reason`) a použitelné vzdálené cíle.

**Výsledek pro Letnou (5. 12. 2026):** bodová pole daly 3 PPBP a 1 ZPBP, ZhB v okolí nejsou. Katastrální území Holešovice (730122) má v okolí plochy 251 lomových bodů, všechny **bez kódu kvality**, takže se žádný nepoužil. Vybrané jsou 3 zemní body 58–63 m jižně od plochy (záložní pás, v pásu 5–40 m nic není): trigonometrický bod ZPBP 1425-149 (σ 0,04 m) a podrobné body PPBP 730122-638 a -639 (σ 0,14 m); vzájemně jsou až 160 m od sebe.

Vzdálené cíle: Petřínská rozhledna (2,0 km, azimut 225°) a Jindřišská věž (1,7 km, 141°). Převod proběhl s opravnou tabulkou ČÚZK. Body leží jen na jižní straně, log proto varuje před horší přesností natočení; vzdálené cíle to částečně vyrovnají.

**Použití v terénu:** před výjezdem zkontrolujte místopis (`description_url`) a výřez `results/control_points/<id>.png` pro každý bod (křížek na souřadnici, měřítko 10 m, sever nahoře). V aplikaci importujte **Site / calibration JSON** (`results/site.json`) a složku výsledků (viz [import do iPadu](../README.md#import-analytických-výsledků-do-ipadu)). Načtení ověřuje `SitePackage.load` v `swift test --package-path app/HotspotCore` (CI na macOS).

**Omezení:**

- Kód kvality lomových bodů chybí v mnoha k. ú. (např. u všech bodů kolem Letné); bez něj nelze určit σ, proto se body nepoužijí. Přesnost KK 3/4 platí jen pro stabilizované a nezměněné body.
- Body ČÚZK mohou být zničené nebo zakryté (PPBP jsou často hřeby v chodníku). Existence bodu v databázi neznamená, že je v terénu vidět; ověřte místopis a ortofoto.
- Ortofoto má pixel asi 0,1–0,2 m a stromy nebo stíny mohou bod zakrýt; výřez slouží k nalezení místa, ne k měření.
- Souřadnice OSM nejsou geodetické (chyba až metry) a výška stavby se nepoužívá; vzdálený cíl musí být z místa vidět a je nutné mířit na jeho osu. Výběr nezohledňuje zákryt budovami ani stromy.
- Výpadek služby (často přetížený Overpass nebo nedostupný ČÚZK) sníží počet bodů, ale nezastaví běh. Zkontrolujte log a počet v `site.json`; aplikace potřebuje alespoň dva zemní body.
- Při nastaveném `relocation` se krok přeskočí: body zůstávají na původní lokalitě a `site.json` s `relocation: null` by přesun vrstev zrušil. Pro přesunutou lokalitu připravte vlastní `site.json` (např. `scripts/make_field_test_site.py`). Krok používá obdélník podle hranic mřížky.
- Pokud krok nic nezapíše (přesun, vypnutá síť nebo jiný CRS), smaže své dřívější výstupy a manifestové odkazy, patří-li k jiné mřížce nebo je nastaven přesun. Ručně vytvořený `site.json` bez `control_points.geojson` se nikdy nemaže.
- Výřezy ortofota (`results/control_points/`) commitujte s manifestem (`control_points.images`), jinak import selže. Vytvoří je `python -m hotspots --steps controlpoints`. `python -m scripts.refresh_control_point_crops` obnoví výřezy vybraných bodů bez změny `site.json` a výběru a doplní `image` do `control_points.geojson` i odkazy do manifestu.

  Výřezy NTK obnoví `python -m scripts.refresh_control_point_crops --ntk` do `synthetic/ntk_crops/control_points/`. Neúspěšné stažení zachová původní výřez i odkaz; náhrada se zapíše atomicky.
- **Přenos na iPad:** commitnuté výřezy jsou v každé čisté kopii. `scripts/ipad_install.sh --with-results` je zkopíruje s `results/` zvoleného commitu; stejně funguje ruční import této složky. Balíček NTK (`scripts/make_ntk_package.py`) je bere offline ze `synthetic/ntk_crops/`. Karta bodu zobrazí výřez a místopis.
- **Licence výřezů:** Ortofoto ČR poskytuje ČÚZK od 1. 7. 2023 jako otevřená data pod licencí [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([podmínky ČÚZK](https://cuzk.gov.cz/Predpisy/Podminky-poskytovani-prostor-dat-a-sitovych-sluzeb/Podminky-poskytovani-prostorovych-dat-CUZK.aspx)). Výřez je upravené dílo: oříznutí na 30 × 30 m, převzorkování na 512 px, paleta 256 barev, křížek, popisek bodu a měřítko. Uvedení autora „© ČÚZK, CC BY 4.0“ je přímo v obrázku. Výřezy se stahují ze služby WMS `ORTOFOTO`; na fórech se objevily pochybnosti, zda pro WMS platí stejná licence jako pro datovou sadu, oficiální vyjádření ČÚZK v rozporu s CC BY 4.0 jsme ale nenašli.

**Konfigurace `controlpoints` v `config.yaml`:** `network`, URL služeb (`bodova_pole_url`, `cadastral_areas_url`, `vfk_url`, `overpass_urls`, `orthophoto_url`, `orthophoto_layer`), `band_m`, `fallback_max_m`, `target_range_m`, `hotspot_uSv_h`, `hotspot_clearance_m`, `cadastre_quality_codes`, `max_ground_points`, `max_targets`, `osm_sigma_m`, `crop_size_m`, `crop_pixels`, `timeout_s`. Neplatné hodnoty (např. URL bez HTTPS nebo `band_m` s obráceným pořadím) skončí chybou konfigurace s názvem klíče.

