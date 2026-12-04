# Body se známými souřadnicemi, které jsou v ČR dostupné (téměř) všude

*Výzkumná poznámka (sub-agent, 4. 12. 2026). Navazuje na hlavní report [`orientace-ipadu-bez-vstupu.md`](../../orientace-ipadu-bez-vstupu.md) a na poznámky [`kalibrace_z_okraje.md`](kalibrace_z_okraje.md), [`vzdalene_body_slunce.md`](vzdalene_body_slunce.md) a [`zarovnani_podle_okoli.md`](zarovnani_podle_okoli.md) ve stejné složce. Shrnutí je v [`docs/research/README.md`](../../README.md#9-odkud-vzít-body).*

> Pozn.: Text vznikl s pomocí AI (výzkumný sub-agent Claude), viz [`AI_USE.md`](../../../../AI_USE.md). Kontrolní (master) agent 4. 12. 2026 znovu ověřil klíčová čísla a URL (přepočet číselníku SC_STAV_DIG_KU, technická zpráva Ortofota ČR, dotazy na služby ČÚZK a Overpass, přepočet azimutů a rezerv) a opravil nalezené chyby. Opravy jsou v textu označené „*(opraveno při kontrole)*“. **Procenta pokrytí v kaskádě (kap. 3) jsou odhad, ne statistika.**

**Značení:** **Z** = číslo ze zdroje (odkaz), **M** = vlastní měření v živých službách ČÚZK/OSM 4. 12. 2026 (jednorázové skripty mimo repozitář, výsledky přepsané sem), **V** = výpočet, **O** = odhad bez měření.

---

## 0. Shrnutí pro neodborníka

- **Body „všude“ v ČR nejsou.** Ve městě je přesných bodů na okraji plochy dost: rohy budov a plotů z katastru, body bodového pole, v Praze i poklopy a sloupy. Na vesnici je jich málo a v poli nebo v lese skoro žádné. Změřili jsme to (M): bodů podrobného bodového pole je v centru Prahy ~120 na km², v Kladně ~50 na km², na vesnici a v poli 2–7 na km² a v lese ~0,5 na km².
- **Katastr je přesný jen v polovině republiky.** Podle oficiálního číselníku ČÚZK (M, 13 074 katastrálních území) je **49,5 % území v DKM** (body převážně změřené geodeticky, kód kvality 3, chyba 0,14 m) a **50,3 % v KMD** (překreslené staré mapy, kód kvality 8, **chyba ~1 m**). KMD převládá právě na venkově. **Rohy plotů z KMD se pro azimut 0,2° nehodí** (na základně 100 m dají ~0,8°).
- **Ortofoto ČÚZK je všude a zdarma**, je obnovované každé 2 roky a jeho ověřená polohová chyba je **0,18–0,20 m** (Z). Pro dobře viditelné věci **na úrovni terénu** (rohy betonových ploch, vodorovné značení, rohy šachet, patky sloupů, mezníky) je to nejlepší „univerzální“ zdroj. Odhadem dá σ ≈ 0,25–0,35 m na bod, včetně chyby, s jakou člověk bod v obrázku označí.
- **Na azimut jsou nejlepší vzdálené cíle, a ty jsou i na venkově:** stožáry VVN/VN vedení, kostelní věže, komíny, vysílače, větrné elektrárny. Na 1–3 km stačí i souřadnice s chybou 1–2 m (OSM/ZABAGED/ortofoto) a azimut vyjde na **~0,02–0,11°** (V: σ/D, např. 2 m na 1 km = 0,11°, 1 m na 3 km = 0,02°).
- **Doporučená kaskáda (stupně 1–5):** (1) přesné body na okraji → (2) body z ortofota → (3) 1 známý bod + vzdálený cíl + vlastní kolíky → (4) Slunce + GPS průměr → (5) chůze GPS+VIO s velkou rezervou. Stupně 1–3 by podle hrubého odhadu (O) pokryly ~93 % lokalit, se Sluncem ~95 % *(opraveno při kontrole: původně 95 % / 98 %, což nesedělo s vlastní tabulkou v kap. 3)*. Zbytek (hlavně les za zatažené oblohy) **nesplní 0,5 m** a aplikace to musí poctivě ukázat zvětšenou rezervou.

---

## 1. Přehledová tabulka zdrojů

σ = střední souřadnicová chyba jednoho bodu (1 sigma). „Azimut z L = 100 m“ = √2·σ/L (V), tedy dva body 100 m od sebe, bez vlivu VIO.

| Zdroj / typ bodu | σ bodu | Azimut z L = 100 m | Město | Vesnice | Pole | Les | Zdarma / formát | Ťuknutí LiDARem (≤ 5 m) | Zaměření křížem |
|---|---|---|---|---|---|---|---|---|---|
| **KN – lomové body, kód kvality 3** (DKM) | 0,14 m (Z) | 0,11° | ano | jen DKM k.ú. | hranice podél cest, často KK3 v k.ú. po pozemkových úpravách | výjimečně | ano, VFK/SHP po k.ú., S-JTSK | **dobře** (roh plotu, roh budovy, obrubník) | ne |
| KN – kód kvality 4 / 5 | 0,26 / 0,50 m (Z) | 0,21° / 0,41° | | | | | | dobře | ne |
| **KN – KMD, kód kvality 8** | 1,0 m (Z) | 0,81° | ~50 % k.ú. (M) | převládá | převládá | převládá | ano | technicky ano, **ale nepoužitelné pro 0,2°** | ne |
| **Bodové pole PPBP** (podrobné) | 0,14 m (KK3, Z/M) | 0,11° | 50–120 / km² (M) | 2–7 / km² | 5–7 / km² | ~0,5 / km² | ano, WFS/REST, S-JTSK + místopis | **velmi dobře** (hřeb, mezník, značka). **Ale** část bodů je zničená, nutno hledat | ne |
| Bodové pole ZPBP / ZhB (trig. a zhušťovací) | cm (Z) | ~0,01° | ~0,5–3 / km² (M) | ~0,25–0,5 / km² (M) | ~0,25–0,5 / km² (M) | ~0 (M) | ano, WFS | ano (kámen se skruží), často na kopci / poli | **ano**, signál / věž často jako cíl |
| **DTM ČR – ZPS** (poklopy, sloupy, obrubníky) | 3. třída přesnosti, tj. 0,14 m u nově pořízených (Z) | 0,11° | Praha plně, jiná města částečně (M) | **převážně jen převzatý KN** (M) | skoro nic (M) | nic (M) | WMS/WMTS veřejně (WMS umí GetFeatureInfo); vektor (JVF DTM / DGN / SHP / GPKG) jen po registraci, výdej „v definovaném území“ max. 200 ha | **velmi dobře** | ne |
| **DTM / Technická mapa Prahy (IPR)** | „polohopis 100 %“ (Z), přesnost ~KK3 (O) | ~0,11° | Praha | – | – | – | open data CC BY, SHP/DXF, S-JTSK | velmi dobře | ne |
| **Ortofoto ČR 12,5 cm** – bod na zemi | mp 0,18–0,20 m na signalizovaných bodech, ~0,30 m na dobře identifikovatelných podrobných bodech (Z) + označení člověkem → σ ≈ 0,25–0,35 m (O) | 0,20–0,28° *(opraveno, původně 0,25–0,35°)* | ano | ano | ano (rohy cest, propustky, mezníky, patky stožárů) | jen průseky, cesty | **ano**, WMS (EPSG:5514, 3045 …) / WMTS (jen EPSG:3857), CC BY 4.0 | dobře, pokud bod leží na zemi | ne |
| ZABAGED (budovy, stožáry, mosty) | budovy po zpřesnění < 1 m (Z), stožáry ? | ~0,6–1° | ano | ano | stožáry VVN | málo | ano, WFS / SHP | nevhodné | **ano** (na 1–3 km stačí) |
| **OSM `power=tower`** (VVN/VVVN stožáry) | ~1–3 m (O, trasováno z ortofota) | – | – | ano | **ano** (7 / km² v Polabí, M) | průseky | ano, Overpass, WGS84 | ne | **ano, výborné na 1–3 km** |
| OSM věže, komíny, kostely, vysílače, VTE | ~1–5 m (Z: OSM Brno 2–4 m průměr) | – | ano | kostel skoro všude | v dohledu | nad lesem málokdy | ano | ne | **ano** |
| OSM / pasport stromů (`natural=tree`) | ~1–5 m (Z: „obvykle do 5 m“) | > 1° | park, aleje | málo | aleje | nemá smysl | ano | **ne** (kmen = válec, uzel spíš střed koruny) | ne |
| OSM obecně (budovy, cesty) | 2–4 m (Z, Brno) | > 2° | | | | | | ne | jen vzdálené cíle |
| DMR 5G (skyline) | výška 0,18 m / 0,30 m les (Z) | dle vzdálenosti hřebene | – | – | kopcovitý terén | ne (stromy zakrývají horizont) | ano, CC BY | – | automaticky (budoucí práce) |

---

## 2. Jednotlivé zdroje podrobně

### 2.1 Katastrální mapa (KN): lomové body hranic, rohy budov a plotů

**Přesnost podle kódu kvality (vyhláška 357/2013 Sb., příloha, body 13.9 a 15.6):**

| KK | σxy | původ |
|---|---|---|
| 3 | 0,14 m | geodetické měření (nové mapování, GP, pozemkové úpravy) |
| 4 | 0,26 m | geodetické měření (starší, THM) |
| 5 | 0,50 m | ostatní geodetické / grafické určení |
| 6 | 0,21 m | digitalizace map 1:1000 |
| 7 | 0,50 m | digitalizace map 1:2000 |
| 8 | 1,00 m | digitalizace sáhových map 1:2880 (KMD) |

Zdroje: [zakonyprolidi.cz – vyhl. 357/2013 Sb.](https://www.zakonyprolidi.cz/cs/2013-357), [ČÚZK – Přesnost geometrického a polohového určení pozemku](https://cuzk.gov.cz/getattachment/7de610c0-8550-47ad-b340-0c18cdf41599/Presnost-geometrickeho-a-polohoveho-urceni-pozemku.aspx), [ČÚZK – Tolerance hraničních bodů](https://cuzk.gov.cz/getattachment/df8a3618-7d3f-46b6-94c3-5d10702b77a0/Tolerance-hranicnich-bodu-a-vymery-parcely-po-slouceni.aspx). Technická zpráva Ortofota ČR to potvrzuje: DKM má „střední souřadnicovou chybu 0,14 m nebo 0,26 m“, KMD „kolem 1 m i více“ ([TZ Ortofoto ČR, kap. 5.2](https://geoportal.cuzk.gov.cz/Dokumenty/TZ_Ortofoto_CR.pdf)).

**Kolik území má přesnou mapu (M).** Stáhli jsme číselník [SC_STAV_DIG_KU](https://cuzk.gov.cz/Katastr-nemovitosti/Poskytovani-udaju-z-KN/Ciselniky-ISKN/Ciselniky-k-mape/Detailni-stav-digitalizace-k-u.aspx) (`https://services.cuzk.cz/sestavy/cis/SC_STAV_DIG_KU.zip`, stav k 4. 12. 2026). Z 13 074 k.ú., vážených podílem druhu mapy v každém k.ú., je **DKM 49,5 %, KMD 50,3 %** a ostatní (S-SK, KM-D, ZMVM, THM) 0,2 %. Celé k.ú. v DKM: 5 343, celé v KMD: 5 499, smíšené: 2 230 *(opraveno při kontrole přepočtem stejného souboru; podíly 49,47 % DKM a 50,25 % KMD se potvrdily)*. Digitalizace je tedy hotová, ale **v polovině k.ú. je mapa jen překreslená** se σ ~1 m. Vážení je podle počtu k.ú., ne podle plochy (O: venkovská k.ú. jsou větší, takže podle plochy bude KMD spíš přes 50 %).

- **Město:** většinou DKM. Příklady (M): Praha-Nové Město, Kladno a Libušín mají DKM 100 %.
- **Vesnice:** často KMD. Příklad (M): Kounice mají KMD 100 % a ve VFK je 53 % bodů s KK 8. **I v KMD k.ú. ale bývají ulice a novější parcely zaměřené geometrickými plány s KK 3.** Mapa je pak „mozaika“, a proto se musí kontrolovat **každý bod**, ne celé k.ú.
- **Pole:** k.ú. po komplexní pozemkové úpravě (KPÚ) mají DKM s KK 3. Hranice pak vedou podél polních cest, ale **lomové body na poli nejsou v terénu vidět** (mezníky jsou zarostlé nebo zničené).
- **Průmysl/brownfield:** areály mají často staré budovy z THM (KK 4–5) a nově zaměřené ploty (KK 3). Opět je třeba kontrolovat bod po bodu (O).

**Jak data získat (M, ověřeno):**
- **SHP po k.ú.** (týdně, bez kódu kvality): `https://services.cuzk.gov.cz/shp/ku/epsg-5514/{KU_KOD}.zip`, vrstvy `BUDOVY_*`, `HRANICE_PARCEL_L`, `PARCELY_KN_*`, `DALSI_PRVKY_MAPY_*`, `BODOVE_POLE_*`, EPSG:5514.
- **VFK po k.ú.** (měsíčně, má tabulku `SOBR` se souřadnicemi bodů a sloupcem `KODCHB_KOD`): `https://services.cuzk.gov.cz/vfk/stavy/{YYYYMM01}/{KU_KOD}.zip`, kódování cp1250, souřadnice S-JTSK (Y, X kladné). **Pozor (M):** v otevřeném VFK je u velké části bodů `KODCHB_KOD` **prázdný** (Kladno 98 %, Praha-Nové Město 60 %). Ve vzorku Košťany měl bod s prázdným kódem ve WMS `podrobne_body_barevne` zelenou barvu, tedy KK 3. Ověřili jsme to ale jen na jednom místě. **Prázdný kód proto nebrat automaticky jako KK 3.** Ověřit podle barvy ve WMS nebo bod brát jako nejistý.
- **WMS KN** `https://services.cuzk.gov.cz/wms/wms.asp`, vrstva `podrobne_body_barevne`: zelená = KK 3, červená = KK ≥ 4 (Z, M). Vrstva **není dotazovatelná** přes GetFeatureInfo (M). Dá se jen vizuálně zkontrolovat, případně automaticky přečíst barvu pixelu.
- Licence: otevřená data ČÚZK, CC BY 4.0 ([Sady otevřených dat ČÚZK](https://cuzk.gov.cz/Uvod/Produkty-a-sluzby/Otevrena-data/Sady-otevrenych-dat.aspx)).

**V terénu:** roh plotu nebo zdi u země, roh budovy (pozor, KN eviduje obvod budovy **v úrovni terénu**, ne okap ani zateplení), lom obrubníku na hranici parcely. **Ťuknutí LiDARem:** výborné, roh je ostrý a vertikální hranu LiDAR najde. **Pozor:** zateplení fasády (+10–20 cm), soklová římsa a plot, který ve skutečnosti nestojí na hranici (σ plotu vůči hranici je 0,1–0,5 m, O).

### 2.2 Bodová pole ČÚZK

**Služby (M, ověřeno živě):**
- WFS 2.0: `https://ags.cuzk.gov.cz/arcgis/services/BodovaPole/MapServer/WFSServer?service=wfs&request=getcapabilities`, vrstvy `bp:Bod_PPBP`, `bp:Bod_ZPBP`, `bp:ZhB`, `bp:Bod_ZVBP` ad.
- ArcGIS REST: `https://ags.cuzk.gov.cz/arcgis/rest/services/BodovaPole/MapServer/{42=PPBP, 18=ZPBP, 38=ZhB}/query`. Atributy u PPBP: `Y`, `X` (S-JTSK), `VYSKA`, `PRESNOST` (kód kvality) a `GEODETICKE_UDAJE`, tj. odkaz na **místopis** (popis stabilizace, náčrt a často i fotka).
- Prohlížení: [bodovapole.cuzk.cz](https://bodovapole.cuzk.cz), Geoportál → Data → Bodová pole ([ČÚZK – Informace o geodetických základech](https://www.cuzk.gov.cz/Zememerictvi/Geodeticke-zaklady-na-uzemi-CR/Informace-o-geodetickych-zakladech,.aspx)).

**Hustota (M), čtverec 2 × 2 km, počet bodů:**

| Lokalita | ZPBP (trig.) | ZhB | PPBP | PPBP / km² |
|---|---|---|---|---|
| Praha, Nové Město | 4 | 9 | 477 | ~120 |
| Kladno, město | 1 | 1 | 194 | ~50 |
| Kladno, brownfield Poldi | 3 | 1 | 243 | ~60 |
| Vesnice Kounice | 0 | 1 | 8 | 2 |
| Pole, Polabí (Pňov) | 1 | 0 | 29 | 7 |
| Pole, Haná | 1 | 1 | 22 | 5,5 |
| Vysočina (Rohozná) | 2 | 0 | 1 | 0,25 |
| Les, Brdy | 0 | 0 | 2 | 0,5 |
| Les, Šumava | 0 | 0 | 2 | 0,5 |

**Upozornění:** v Praze měl ve vzorku vyplněný `PRESNOST` jen 13 z 555 bodů PPBP (vždy 3). U ostatních je pole prázdné (M). Velká část bodů PPBP je stabilizovaná hřebem v chodníku nebo značkou na budově. **Část bodů je zničená** (rekonstrukce chodníků), a místopis proto může být starý. Podíl zničených bodů jsme nenašli (O: ve městě 20–40 %).

**V terénu:** podle místopisu je to hřeb s podložkou v asfaltu, žulový mezník s křížkem, nástřelná značka na soklu nebo trig. bod s ochrannou skruží. **Ťuknutí LiDARem:** hřeb v asfaltu je rovinný bod, takže se ťuká na obraz bodu (raycast na rovinu), ne na hranu. Jde to dobře do ~3 m. **Trig. body (ZPBP)** jsou přesné na cm, ale bývají na kopcích a polích, mimo chodník. Mají ale signál nebo ochrannou skruž, takže **slouží i jako vzdálený cíl**.

### 2.3 Digitální technická mapa ČR (DTM krajů, IS DMVS) a DTM Prahy

**Stav (Z):** DTM krajů běží od 2023/2024 v IS DMVS. Nově pořizované údaje o poloze se vedou „alespoň ve třídě přesnosti 3“ ([vyhl. 393/2020 Sb.](https://www.epravo.cz/top/zakony/sbirka-zakonu/sb/2020/393), třída 3 odpovídá σ 0,14 m). Starší převzaté údaje se mohou vést „zjednodušeně“ s horší přesností. Data jsou veřejná kromě kritické infrastruktury.

**Přístup (Z, [ČÚZK – Poskytování dat DMVS](https://cuzk.gov.cz/DMVS/Poskytovani-dat.aspx)):**
- Mapový portál: https://dmvs.cuzk.gov.cz/mapovy-portal
- WMS/WMTS bez registrace: `https://dmvs.cuzk.gov.cz/api/wms/dtm_zps_linie_body` (vrstvy `def_bod`, `dop_konstr`, `prisl_st`, `bud`, `teren_hrana` …), `dtm_di_ver`, `dtm_ti_ver`. CRS EPSG:5514/4326/3857 (M). Při GetMap je povinný parametr `STYLES` (M).
- **Vektor:** předpřipravené datové sady i „Data v definovaném území“ jsou dostupné **jen po registraci** do registru žadatelů na Portálu DMVS *(opraveno při kontrole: stránka ČÚZK o výdeji bez přihlášení nemluví)*. Data v definovaném území jsou v JVF DTM, DGN, SHP nebo GPKG, **max. 200 ha** na jeden výdej, asynchronně (Z, ověřeno na stránce ČÚZK 4. 12. 2026). **WFS s objekty DTM neexistuje** (WFS má jen hranice území správců). WMS ale podporuje GetFeatureInfo, takže atributy jednotlivých prvků jdou zjistit i bez registrace.

**Pokrytí (M, výřezy 400 × 450 m z WMS ZPS):**
- **Praha:** hustá kresba (budovy, chodníky, obrubníky, drobné objekty).
- **Kladno:** hustá kresba.
- **Vesnice Kounice a obec v Polabí:** jen obrysy budov a hranice parcel, **vzhledově převzaté z KN**. Poklopy ani sloupy ve výřezu nejsou.
- **Les Brdy, Vysočina mimo obec:** prázdné.

Odpovídá to i [kritice NKÚ](https://ekonomickydenik.cz/hleda-se-spravce/), podle které je DTM „neúplná a nespolehlivá“. **Závěr:** DTM ČR je dnes užitečná ve velkých městech. Na venkově zatím nepřidává body nad rámec KN (O, stav 12/2026). IS DMVS ale umožňuje „Oblast kompletní ZPS“, takže se to bude zlepšovat.

**DTM Prahy (IPR):** podle IPR je polohopis DTM v Praze naplněný „stoprocentně“ ([Forbes](https://forbes.cz/vime-o-meste-temer-vse-tvrdi-praha-dostala-oceneni-za-to-jak-pri-planovani-spoleha-na-data/)). Je k dispozici jako open data CC BY, SHP/DXF/CSV, S-JTSK nebo WGS84 ([Geoportál Praha – open data](https://geoportalpraha.cz/en/data-and-services/open-data), [DTM Praha](https://geoportalpraha.cz/en/data-and-services/articles-and-projects/dtm)). Konkrétní číslo přesnosti v metadatech jsme nenašli (O: zaměřené objekty ~KK 3).

**V terénu:** **poklop** (střed poklopu na vozovce/chodníku, ~0,6 m) je výborný LiDAR/raycast cíl a dá se jednoznačně identifikovat. Bacha na záměnu sousedních poklopů. **Sloup VO** se eviduje středem paty, takže ťuknout na plášť a připočítat poloměr (~0,1 m), nebo ťuknout 2–3× kolem dokola a vzít střed. **Hydrant** a **obrubník** (lom) jsou také dobré.

### 2.4 Ortofoto ČR (ČÚZK) a ortofoto IPR Praha

- **Ověřená přesnost (Z, [TZ Ortofoto ČR, tab. 5](https://geoportal.cuzk.gov.cz/Dokumenty/TZ_Ortofoto_CR.pdf)):** polohová chyba mp na ~1 000–1 300 signalizovaných trig. bodech ročně je **0,191 m (2021), 0,202 (2022), 0,184 (2023), 0,189 (2024), 0,194 (2025)**. Pod ~0,20 m se už přesnost s menším pixelem nezlepšuje. mp je polohová chyba, takže na souřadnici připadá σ ≈ mp/√2 ≈ 0,13–0,14 m. Pozor, jde o **ideálně viditelné body** (bílá skruž).
- **Podrobné body (Z, TZ Ortofoto ČR, kap. 2):** na dobře identifikovatelných podrobných bodech (např. průsečík čar vodorovného značení typu X nebo T) se standardně dosahuje **mp ≈ 0,30 m**, tj. σ na souřadnici ≈ 0,21 m *(doplněno při kontrole)*.
- **Identifikace člověkem:** starší prezentace ČÚZK udává chybu operátorů ~0,35 m u dobře identifikovatelných objektů (Z, [Šíma – Nemoforum](https://cuzk.gov.cz/O-resortu/Nemoforum/Akce-Nemofora/Seminare/Digitalni-mapa-verejne-spravy/12-Sima.aspx), přes souhrn). Pro ostrý roh na pixelu 12,5 cm odhadujeme **σ ≈ 0,25–0,35 m celkem** (O).
- **Co lze spolehlivě identifikovat (O):** rohy vodorovného dopravního značení (konce plných čar, rohy přechodů, šipky), rohy betonových a asfaltových ploch, rohy chodníků a obrubníků, poklopy (kruh ~0,6 m = 5 pixelů), patky stožárů VN/VVN, rohy plotů **u země**, mezníky v nízké trávě, rohy rampy, kolejnice. **Nehodí se:** okap a střecha budovy (ortofoto není true-ortho, takže vyvýšené věci jsou radiálně posunuté o metry), vrchol sloupu, koruny stromů a vše ve stínu.
- **Stárnutí:** obnova každé 2 roky, polovina ČR ročně (pásma Východ/Západ, Z). Snímkuje se v létě (ne před 15. 5., Slunce > 30°, Z). Značení a plochy se mohou změnit, takže vždy kontrolovat proti kameře v AR.
- **Přístup:** otevřená data **od 1. 7. 2023, CC BY 4.0** (Z, TZ, ověřeno). Služby ověřené 4. 12. 2026 (M) *(opraveno při kontrole)*:
  - WMS v S-JTSK i UTM: `https://ags.cuzk.gov.cz/arcgis1/services/ORTOFOTO/MapServer/WMSServer?service=WMS&request=GetCapabilities` (mimo jiné EPSG:5514, 3045, 4258, 4326).
  - WMTS dlaždice jen ve **Web Mercatoru (EPSG:3857)**: `https://ags.cuzk.gov.cz/arcgis1/rest/services/ORTOFOTO_WM/MapServer/WMTS/1.0.0/WMTSCapabilities.xml`. Hodí se pro podkladovou mapu v aplikaci, ne pro odečítání souřadnic v S-JTSK. Archivní ortofota jsou od roku 1998 (užitečné pro kontrolu změn).
- **IPR Praha** má vlastní ortofoto (častěji, i mimovegetační). Přesnost je podobná nebo lepší (O).

**Ťuknutí LiDARem:** body na zemi jsou rovinné, takže se ťuká do obrazu (raycast na zem) přesně na roh čáry nebo plochy. Chyba ťuknutí na 3–5 m je ~1–3 cm (O), tedy zanedbatelná vůči 0,3 m z ortofota.

### 2.5 Stromy

- OSM `natural=tree` má být podle wiki v kmeni, ale mapovatelé přiznávají, že z leteckých snímků **kmen pod korunou nevidí** a chyba je „obvykle do 5 m“ ([OSM wiki](https://wiki.openstreetmap.org/wiki/Tag:natural=tree), [OSM komunita](https://community.openstreetmap.org/t/how-to-map-trees-in-open-street-map/79806)).
- Pasport zeleně Praha je open data ([Geoportál Praha – zeleň](https://geoportalpraha.cz/en/city-districts/jednotna-zelen)), metadata přesnosti polohy jsme nenašli. Část pasportů přebírá polohy ze starších inventarizací (Z, diplomová práce).
- Kmen je válec o průměru 0,3–1 m, který se navíc neměří vždy ve stejné výšce.
- **Závěr: odhad týmu platí, stromy jako kalibrační body nepoužívat.** Výjimkou je geodeticky zaměřený strom v DTM Praha (pak ťuknout 3× po obvodu a vzít střed) a to jen pro kontrolu.

### 2.6 Sloupy, stožáry, trakce, mosty

- **Stožáry VVN/VVVN (`power=tower`):** v OSM jsou dobře pokryté. Na 1 km² v Polabí jsme jich spočítali 7, na Hané 2 (M). Do ZABAGED je přebírají ČEPS a distributoři (Z). Polohu odhadujeme na 1–3 m (O). **Pro azimut jsou výborné:** jsou vysoké (30–60 m), mají ostrou siluetu a stojí v polích, kde nic jiného není. Na 1 km dá chyba 2 m azimut 0,11°, na 2 km 0,06° (V). **Mířit na osu stožáru** (střed příhradové konstrukce), ne na konzolu.
- **Sloupy VN/NN (`power=pole`):** jsou na venkově hojné, ale v OSM nekompletní. Poloha z ortofota je 0,3–0,5 m (stín ukazuje patu). Jako blízký LiDAR bod je to OK až střední volba (O).
- **Sloupy VO (`highway=street_lamp`):** v Praze 61/km² v OSM (M), na venkově skoro 0. Přesnou polohu mají v DTM.
- **Trakční stožáry** (`railway=catenary_mast`): ve vzorku 0 (M). Jsou podél tratí, a pokud tam vede trať, lze je identifikovat na ortofotu.
- **Mosty:** rohy opěr a zábradlí jsou v DTM DI, polohu dá i ortofoto (pozor na převýšení).
- **Věže, komíny, kostely, vysílače, VTE:** OSM a ZABAGED, poloha 1–5 m. Kostel je skoro v každé obci, takže to je **nejuniverzálnější vzdálený cíl** (O). Střed věže z KN budovy (obvod, KK 3–8) má σ ~0,2–1 m.

### 2.7 OSM obecně

Měřená přesnost amenit v Brně je průměrně 2,6–4,0 m, medián 1,8–3,1 m ([SotM 2025](https://pretalx.com/sotm2025-osm-science/talk/EH3ZWQ)). V ČR se budovy z velké části importovaly z RÚIAN/KN, takže mají přesnost KN (Z, [OSM wiki – RÚIAN](https://wiki.openstreetmap.org/wiki/Cs:R%C3%9AIAN/Mapov%C3%A1n%C3%AD_budov_a_adresn%C3%ADch_m%C3%ADst)), ale to je lepší vzít rovnou z KN. **Závěr: OSM jen pro vzdálené cíle ≥ 1 km a pro „seznam kandidátů“, nikdy jako blízký kalibrační bod.** Poznámka k API: veřejný Overpass (`overpass-api.de`) byl při testu přetížený (502/504). Pro přípravu je proto lepší stáhnout regionální extrakt (Geofabrik `czech-republic-latest.osm.pbf`) nebo mít záložní server.

### 2.8 ZABAGED a DMR 5G

- **ZABAGED:** budovy byly zpřesněny pomocí ISKN, ortofota a DMR 5G se záměrem mp < 1 m (Z, [Závěrečná zpráva – zpřesnění ZABAGED](https://geoportal.cuzk.gov.cz/Dokumenty/ZAVERECNA_ZPRAVA_Zpresneni_ZABAGED_s_vyuzitim_LLS.pdf), [TZ polohová přesnost ZABAGED 2019](https://geoportal.cuzk.gov.cz/Dokumenty/Technicka_zprava_Zhodnoceni_polohove_presnosti_ZABAGED_2019.pdf)). Pro blízké body je hrubá, ale **pro vzdálené cíle** (stožáry, vysílače, věže, větrníky) stačí. Je zdarma (WFS / SHP, otevřená data ČÚZK).
- **DMR 5G:** úplná střední výšková chyba **0,18 m v odkrytém terénu a 0,30 m v lese** (Z, [TZ DMR 4G a 5G](https://geoportal.cuzk.gov.cz/Dokumenty/TECHNICKA_ZPRAVA_DMR_4G_a_5G.pdf)). Pro skyline je důležitější **DMP 1G** (povrch včetně lesa a budov), protože horizont v ČR tvoří hlavně okraj lesa, ne holý terén. Skyline matching dává v horách ~1° (Z, viz `akademicke_metody.md`). V nížině často horizont chybí. **Jen budoucí práce.**

---

## 3. Záložní kaskáda

Princip: aplikace zkusí stupně odshora a **u každého řešení spočítá σ_azimut a σ_poloha**. Bezpečnostní rezerva kolem hotspotů se počítá stejně jako v hlavním reportu: r = 2·√(σ_poloha² + (d·σ_azimut[rad])²), bez driftu chůze, kde d je vzdálenost od kalibrovaného bodu (pro roh 100 × 100 m z okraje d ≈ 140 m). *(Opraveno při kontrole: původní verze chyby sčítala lineárně, 2·(σ_poloha + d·σ_azimut), a vycházela tak o 20–30 % větší rezerva.)* „Splní 0,5 m“ znamená 1σ ≤ 0,5 m v protějším rohu. Hodnoty v tabulce jsou výpočet (V) z uvedeného σ, procenta jsou **ODHAD (O)**.

| Stupeň | Co | Typická σ azimut | σ poloha | 1σ / rezerva 2σ v protějším rohu (d ≈ 140 m) | Splní 0,5 m? |
|---|---|---|---|---|---|
| **1** | 2–4 přesné body (KN KK 3, PPBP, DTM) na **dvou stranách** plochy, L ≥ 80–100 m, LiDAR | 0,1–0,15° | 0,1–0,15 m | 0,26–0,40 m / 0,53–0,79 m | ano |
| **1+** | totéž + vzdálený cíl ≥ 1 km (kostel, stožár VVN, komín) | 0,05–0,1° | 0,1–0,15 m | 0,16–0,29 m / 0,32–0,57 m | **ano** |
| **2** | 3–4 body z ortofota (roh značení, poklop, patka) na 2 stranách, L ≥ 100 m | 0,2–0,3° | 0,2–0,3 m | 0,53–0,79 m / 1,1–1,6 m | samo **ne**; **se vzdáleným cílem (2+) ano**: 0,05–0,1° a 0,2–0,3 m → 1σ 0,23–0,39 m, 2σ 0,47–0,77 m |
| **3** | **1 známý bod** (KK 3/PPBP/ortofoto) + **vzdálený cíl** (azimut) + vlastní kolíky na okraji vytyčené z toho | 0,05–0,15° (dle cíle) | 0,15–0,3 m (+ VIO drift 0,5–1 % na kolíky) | 0,19–0,47 m / 0,39–0,95 m (bez driftu) | ano, pokud je cíl v dohledu a ≥ 1 km |
| **4** | **Slunce** (azimut ze snímku Slunce kamerou, efemeridy) + GPS průměr 5–10 min na 2–3 místech | 0,1–0,5° (dle výšky Slunce a kalibrace kamery) | 1–2 m (GPS průměr, O) | 1,0–2,3 m / 2,1–4,7 m | **ne**, poloha je slabá. Jako doplněk ke stupni 3 ale výborné (nahradí vzdálený cíl) |
| **5** | obejití plochy zvenku, GPS + VIO (azimut z trajektorie) | 1–3° | 1–3 m | 2,6–7,9 m / 5,3–16 m | ne. Jen orientační, rezervu ukázat |
| 6 (budoucí) | skyline vs DMP 1G / DMR 5G | ~0,5–1° (hory), nížina nejde | – | – | ne |

**Vlastní kolíky (stupeň 3) prakticky:** stojím na **jednom** známém bodě P (např. PPBP hřeb u silnice nebo roh mostu z ortofota) a ťuknu na něj. Zamířím křížem na vzdálený cíl T (kostel 2 km), čímž mám azimut. Pak jdu podél okraje a v AR „zatluču“ 2–3 virtuální kotvy (nebo skutečné kolíky či značky sprejem) 50–100 m od P. Ty mají souřadnice z P + azimut + VIO vzdálenost. Kolíky slouží **ke kontrole driftu** při práci (ťuknout znovu, porovnat) a k **opakovatelnosti** (druhý tým nebo druhý den). Fyzický kolík lze zkontrolovat i pásmem: vzdálenost P–kolík změřená pásmem má chybu ~1 cm a ověří měřítko VIO.

**Slunce:** výška Slunce v prosinci v poledne je jen ~17° (Z, viz report). V lese je skryté. Funguje tedy jen za jasna a na volném okraji. Proto stupeň 4 slouží spíš jako **zdroj azimutu ke stupni 3** v poli bez vzdáleného cíle (O).

**Odhad, který stupeň v ČR stačí (O, hrubý odhad z hustoty bodů výše, ne statistika):**

Předpokládané rozložení lokalit hotspotů (O): město a průmysl/brownfield ~55 %, vesnice a okraj obce ~20 %, pole a louka ~17 %, les ~8 %.

| Lokalita | Stupeň 1/1+ stačí | +2 (ortofoto, + cíl) | +3 (1 bod + cíl) | +4 (Slunce) | zbývá jen 5 |
|---|---|---|---|---|---|
| Město / brownfield | ~90 % | ~98 % | ~99 % | ~99,5 % | < 1 % |
| Vesnice | ~50 % (mozaika KK3 v ulicích) | ~85 % | ~97 % | ~98 % | ~2 % |
| Pole | ~20 % (KPÚ, PPBP u cest) | ~60 % (cesty, propustky, patky stožárů) | ~92 % (stožár VVN / kostel v dohledu) | ~96 % | ~4 % |
| Les | ~5 % | ~25 % (průseky, cesty) | ~45 % (cíl obvykle nevidět) | ~60 % (Slunce v průseku) | **~40 %** |
| **Vážený celek ČR** | **~63 %** | **~83 %** | **~93 %** | **~95 %** | **~5 %** |

*(Vážený celek přepočítán při kontrole z řádků tabulky; původně 64 / 85 / 94 / 96 / 4 %.)*

**Co to znamená pro „99 %“:** se stupni 1–4 dosáhneme **σ ≤ 0,5 m zhruba v 95 % lokalit** (O, hrubý odhad z předpokládaného rozložení lokalit, ne statistika). Na 99 % se nedostaneme jen s iPadem. Zbylé případy (hlavně les, zataženo, KMD bez bodů) potřebují: (a) **bezpečnostní rezervu** podle σ ze stupně 5 (5–15 m), (b) **dozimetr jako primární ochranu**, (c) volitelně levný externí přijímač GNSS RTK (CZEPOS, σ 2–3 cm), což by problém vyřešilo všude. Ten ale není v zadání („nic jiného než iPad“). Doporučujeme to uvést v README jako omezení a budoucí práci.

---

## 4. Automatický výběr kandidátních bodů (Python příprava + aplikace)

### 4.1 Python (doma, před výjezdem)

Vstup: polygon plochy (nebo střed + 100 × 100 m) v EPSG:3045 (systém mapy záření). Pracovní buffer: **okraj plochy + 5–40 m** (pro LiDAR body) a **0,5–5 km** (pro vzdálené cíle).

1. **Zjistit k.ú.:** RÚIAN (nebo WFS INSPIRE CP) → `KU_KOD`. Z `SC_STAV_DIG_KU` hned vědět DKM vs. KMD (předběžné očekávání kvality).
2. **Stáhnout:**
   - VFK `services.cuzk.gov.cz/vfk/stavy/{stav}/{KU}.zip` → `SOBR` (body se souřadnicemi + KK) a `SBP` (vazba bodů na hranice a budovy), aby šlo poznat, co bod je (roh budovy, lom hranice).
   - SHP `services.cuzk.gov.cz/shp/ku/epsg-5514/{KU}.zip` → `BUDOVY_DEF`, `HRANICE_PARCEL_L` (geometrie pro zobrazení v AR, „ghost overlay“).
   - REST bodová pole: PPBP, ZPBP a ZhB v bufferu včetně odkazu na místopis.
   - V Praze IPR DTM (SHP), jinde DMVS „data v definovaném území“ ZPS/DI (po registraci, ≤ 200 ha, GPKG), pokud jsou k dispozici.
   - OSM extrakt (Geofabrik) nebo Overpass: `power=tower`, `man_made=tower|chimney|mast`, `amenity=place_of_worship` + `building=church`, `power=generator` (VTE) v okruhu 5 km.
   - Ortofoto: výřez přes WMS v EPSG:5514/3045 (pro ruční výběr bodů typu 2) a WMTS dlaždice EPSG:3857 (pro podkladovou mapu v aplikaci).
3. **Převod:** EPSG:5514 → EPSG:3045 přes `pyproj` (S-JTSK → ETRS89 transformace s gridem, ať je to přesné na cm). Azimuty ke vzdáleným cílům počítat jako **směrníky v mřížce 3045**.
4. **Ohodnotit každý bod (skóre):**
   - σ bodu: KK 3 = 0,14 m, PPBP s PRESNOST 3 = 0,14 m, KK 4 = 0,26 m, ortofoto = 0,3 m, KK 5/7 = 0,5 m, **KK 8 a prázdný KK bez ověření z WMS → vyřadit** nebo jen jako kontrolní bod.
   - typ a „ťuknutelnost“: roh budovy nebo zdi > hřeb PPBP > poklop > lom hranice bez fyzického prvku (vyřadit, v terénu není nic vidět).
   - **dosažitelnost bez vstupu:** vzdálenost od plochy ≥ bezpečná vzdálenost (mimo hotspoty z mapy záření a nad práh dávkového příkonu) a zároveň ≤ 40 m od veřejné cesty (OSM `highway`), ať se k bodu dá dojít na ≤ 5 m.
   - pro vzdálené cíle: vzdálenost (1–5 km ideál), σ polohy / vzdálenost → σ_azimut a **viditelnost** (line-of-sight přes DMP 1G; jednoduše ji jde vyřešit tak, že uživatel cíl potvrdí v kameře).
5. **Vybrat kombinaci** (greedy nebo brute force přes 2–4 body + 0–2 cíle): minimalizovat předpověď σ v nejvzdálenějším rohu plochy. Kovarianci 2D Helmertu lze spočítat předem z geometrie (rozptyl bodů po obvodu, rozdílné strany). Preferovat body na **≥ 2 stranách** plochy a základnu ≥ 80 m. Výstup: pořadí stupňů 1 → 5 s předpovězenou σ a rezervou.
6. **Export do aplikace:** GeoJSON (EPSG:4326 pro mapu + lokální XY v 3045) s poli `id, typ, zdroj, sigma_m, KK, popis, foto_mistopis_url, poradi, predpoved_sigma`.

### 4.2 Aplikace (v terénu)

1. **Mapa (MapKit + ortofoto overlay):** kandidátní body barevně podle σ (zelená ≤ 0,15 m, žlutá ≤ 0,3 m, šedá jen kontrola), plocha a hotspoty s rezervou a trasa „kam jít“.
2. **Navigace k bodu:** GPS + kompas stačí na „jdi 20 m na sever“. U bodu se ukáže **fotka/náčrt z místopisu** nebo **výřez ortofota** s křížkem a text („roh plotu u brány, ťukni na hranu u země“).
3. **AR:** po prvních 2 bodech se ostatní kandidáti zobrazí jako **AR značky** (předpověď, kde mají být). Uživatel vidí, jestli značka sedí na poklopu nebo rohu. Je to i **kontrola hrubé chyby** (záměna poklopu, posunutý plot).
4. **Ťuknutí:** raycast LiDAR (scene depth), 3–5 opakování, medián. Pro sloupy „ťukni 3× po obvodu“, z toho střed kružnice.
5. **Vzdálený cíl:** křížek a zoom kamery, uživatel zamíří na osu věže nebo stožáru. Aplikace porovná s předpovědí (ukáže, kde má cíl být) a nabídne „přichytit“.
6. **Výpočet:** 2D Helmert (rotace + posun, měřítko pevné 1) metodou nejmenších čtverců. **Rezidua** se ukážou u každého bodu. Bod s reziduem > 3σ se automaticky vyřadí jako hrubá chyba a uživatel dostane hlášku („tenhle roh plotu nesedí o 0,8 m, asi se plot posunul“).
7. **Výsledek:** σ_azimut, σ_poloha → rezerva kolem hotspotů v AR. Barva stavu: zelená (σ ≤ 0,5 m v celé ploše), žlutá (≤ 1 m), červená (stupeň 5, jen orientačně).
8. **Kontrola driftu:** při pohybu se znovu ťukne na jeden z bodů nebo kolíků a při rozdílu > 0,2 m se vyzve k rekalibraci.

---

## 5. Otevřené otázky / co ověřit

- **Prázdný `KODCHB_KOD` v otevřeném VFK** (60–98 % bodů ve vzorcích): proč tam je a zda znamená KK 3. Ověřit u ČÚZK (cuzk.kndata@cuzk.cz) nebo hromadným porovnáním s barvou WMS `podrobne_body_barevne`.
- Podíl zničených bodů PPBP.
- Reálný přínos DTM krajů mimo velká města (stav se mění rychle, vyhláška 193/2026 Sb. platí od 18. 11. 2026).
- Procenta v kaskádě jsou **odhad**. Šlo by je zpřesnit skriptem: náhodné body v ČR → počet kandidátů KK 3/PPBP v bufferu + viditelnost stožáru nebo kostela.

## Zdroje

- ČÚZK – číselník [Detailní stav digitalizace k.ú.](https://cuzk.gov.cz/Katastr-nemovitosti/Poskytovani-udaju-z-KN/Ciselniky-ISKN/Ciselniky-k-mape/Detailni-stav-digitalizace-k-u.aspx) (data `services.cuzk.cz/sestavy/cis/SC_STAV_DIG_KU.zip`)
- ČÚZK – [Digitalizace katastrálních map](https://cuzk.gov.cz/Katastr-nemovitosti/Digitalizace-a-vedeni-katastralnich-map/Digitalizace-katastralnich-map/Digitalizace-katastralnich-map.aspx)
- ČÚZK – [Sady otevřených dat](https://cuzk.gov.cz/Uvod/Produkty-a-sluzby/Otevrena-data/Sady-otevrenych-dat.aspx), [Výstupy ISKN ve výměnných formátech](https://www.cuzk.gov.cz/Katastr-nemovitosti/Poskytovani-udaju-z-KN/Vymenny-format-KN/Vystupy-dat-ISKN-ve-vymennych-formatech.aspx), [WMS KN](https://cuzk.gov.cz/Katastr-nemovitosti/Poskytovani-udaju-z-KN/Webove-mapove-sluzby-pro-katastralni-mapy-(WMS-KN).aspx)
- [Vyhláška 357/2013 Sb.](https://www.zakonyprolidi.cz/cs/2013-357), [Metodická pomůcka KatV k SOBR](https://cuzk.gov.cz/Zememerictvi/Zememericke-cinnosti/Metodicke-pomucky-v-oboru-zememerictvi-a-katastru/2407273922_Metodicka-pomucka_aplikace-KatV-k-SOBR.aspx)
- ČÚZK – [Bodová pole WFS metadata](https://geoportal.gov.cz/php/micka/record/basic/CZ-CUZK-WFS-BODOVAPOLE-P?dlang=eng), [REST BodovaPole](https://ags.cuzk.gov.cz/arcgis/rest/services/BodovaPole/MapServer), [Informace o geodetických základech](https://www.cuzk.gov.cz/Zememerictvi/Geodeticke-zaklady-na-uzemi-CR/Informace-o-geodetickych-zakladech,.aspx)
- ČÚZK DMVS – [Poskytování dat](https://cuzk.gov.cz/DMVS/Poskytovani-dat.aspx), [Novinky](https://cuzk.gov.cz/DMVS/Novinky.aspx), [Vyhláška 393/2020 Sb.](https://www.epravo.cz/top/zakony/sbirka-zakonu/sb/2020/393), [JVF DTM – WFS (průvodní zpráva)](https://cuzk.gov.cz/DMVS/JVF-DTM/01-TA-CR-TITBMV021-Q2-WFS-sluzby-pruvodni-zprava-2.aspx)
- IPR Praha – [DTM](https://geoportalpraha.cz/en/data-and-services/articles-and-projects/dtm), [Open data](https://geoportalpraha.cz/en/data-and-services/open-data), [Sdílená data o zeleni](https://geoportalpraha.cz/en/city-districts/jednotna-zelen); [Forbes – Praha data](https://forbes.cz/vime-o-meste-temer-vse-tvrdi-praha-dostala-oceneni-za-to-jak-pri-planovani-spoleha-na-data/); [Ekonomický deník – NKÚ k DTM](https://ekonomickydenik.cz/hleda-se-spravce/)
- ČÚZK – [Technická zpráva Ortofoto ČR (rev. 30. 4. 2026)](https://geoportal.cuzk.gov.cz/Dokumenty/TZ_Ortofoto_CR.pdf), [Šíma – Nemoforum](https://cuzk.gov.cz/O-resortu/Nemoforum/Akce-Nemofora/Seminare/Digitalni-mapa-verejne-spravy/12-Sima.aspx)
- ČÚZK – [ZABAGED zpřesnění s LLS](https://geoportal.cuzk.gov.cz/Dokumenty/ZAVERECNA_ZPRAVA_Zpresneni_ZABAGED_s_vyuzitim_LLS.pdf), [Zhodnocení polohové přesnosti ZABAGED 2019](https://geoportal.cuzk.gov.cz/Dokumenty/Technicka_zprava_Zhodnoceni_polohove_presnosti_ZABAGED_2019.pdf), [TZ DMR 4G a 5G](https://geoportal.cuzk.gov.cz/Dokumenty/TECHNICKA_ZPRAVA_DMR_4G_a_5G.pdf)
- OSM – [natural=tree](https://wiki.openstreetmap.org/wiki/Tag:natural=tree), [diskuse k přesnosti stromů](https://community.openstreetmap.org/t/how-to-map-trees-in-open-street-map/79806), [SotM 2025 – přesnost OSM v Brně](https://pretalx.com/sotm2025-osm-science/talk/EH3ZWQ), [RÚIAN import budov](https://wiki.openstreetmap.org/wiki/Cs:R%C3%9AIAN/Mapov%C3%A1n%C3%AD_budov_a_adresn%C3%ADch_m%C3%ADst)
- Kontrola (master agent, 4. 12. 2026): přepočet `SC_STAV_DIG_KU.csv`, text TZ Ortofoto ČR (tab. 5, kap. 2), GetCapabilities WMS KN / ORTOFOTO / DMVS, REST BodovaPole (vrstvy 18, 38, 42 a jejich atributy), HEAD na SHP a VFK pro k.ú. 727181, Overpass (`overpass-api.de` opět vrátil 502 „at capacity“).
- Měření (M): ArcGIS REST BodovaPole (`returnCountOnly`, čtverce 2 × 2 km), Overpass (mirror maps.mail.ru, čtverce 1 × 1 km), WMS DMVS `dtm_zps_linie_body` (výřezy), VFK 11/2026 pro k.ú. 727181, 665061, 722782, 671142, 683582, 670961.
