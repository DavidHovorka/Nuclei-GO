<a id="commercial--industrial-geolocated-outdoor-ar-gis-utilities-construction-placement-and-heading-accuracy"></a>
# Komerční a průmyslové geolokované AR v terénu (GIS, sítě, stavby): umístění a přesnost směru

Rozsah: rešerše z 4. 12. 2026, přibližně 17 hledání a načtení zdrojů. Převažují dokumenty výrobců. Některé zdroje (vlákna Esri Community, stránky Augview a PDF studie AAU SUE) nebylo možné přečíst celé (403, prázdná stránka nebo binární PDF bez extrakce textu); jsou uvedeny v části Mezery. Kontext hackathonu: iPad Pro Cellular s vestavěným GNSS a LiDARem, bez RTK; mapa 100 × 100 m v EPSG:3045, cíl přesnosti 0,5 m nebo lepší po kalibraci.

<a id="1-claimed-positional-and-heading-accuracy-phonetablet-gnss-alone-vs-rtk-receivers"></a>
## 1. Deklarovaná přesnost polohy a směru: samotné GNSS telefonu/tabletu versus RTK přijímače

<a id="takeaway"></a>
### Shrnutí

Každý výrobce, který uvádí přesnost v centimetrech, ji spojuje s externím přijímačem GNSS RTK: Trimble DA2/Catalyst uvádí „1–2 cm“ s VRS Now, Leica FLX100 „0–2 cm“, vGIS vyžaduje RTK s přesností 0,05 m nebo lepší a Pix4Dcatch v režimu RTK Fixed „několik cm“. Při použití vestavěné GPS výrobci i terénní testy uvádějí chybu několika metrů, nestabilní umístění a časté ruční opravy. Směr telefonu označují za slabé místo a žádný výrobce neuvádí jeho číselnou přesnost.

<a id="cited-findings"></a>
### Doložená zjištění

- FAQ Trimble SiteVision uvádí přesnost polohy a modelu „až 1–2 cm (0,4–0,8 in)“ při GNSS a dobrém pokrytí VRS Now. Přesnost GNSS závisí na přijímači (DA2 nebo HPS2) a zdroji korekcí. Přesnost umístění modelu závisí na metodě, počáteční kalibraci a uvnitř na driftu. [Trimble SiteVision FAQ](https://geospatial.trimble.com/en/products/trimble-sitevision/faqs)
- SiteVision Pro nabízí předplatné „Catalyst for SiteVision“ s centimetrovou přesností při použití přijímače DA2/HPS2. Bez připojení přechází na satelitní RTX nebo SBAS, které „mohou být méně přesné“. [Trimble SiteVision FAQ](https://geospatial.trimble.com/en/products/trimble-sitevision/faqs)
- Blog Trimble SiteVision uvádí, že nízká přesnost GPS a kompasu telefonu ztěžuje zarovnání objektů se skutečností. Řešením je určit směr z vektoru GNSS sestaveného z více bodů při pohybu. [Trimble SiteVision blog, „Part 2: ... Centimeter Accuracy“](https://sitevision.trimble.com/?p=2033) (výňatek z vyhledávání; URL nyní přesměrovává na stránku produktu)
- Ikona orientace IMU v SiteVision je zelená při odhadované přesnosti směru pod 2°. Nad 2° zežloutne a vyzve k nové inicializaci. [SiteVision user guide: Orientation Status](https://sitevision.trimble.com/user-guide-for-windows/OrientationStatus.html) (výňatek z vyhledávání)
- Terénní test Leica Zeno FLX100 s tabletem (AR typu vGIS, Esri Suisse, 2021, blog výrobce): odchylka 0–2 cm a virtuální hydrant téměř přesně překrýval skutečný; ruční opravy nebyly potřeba. Stejný tablet pouze s interní GPS měl odchylku „několik metrů“, poloha byla „obtížná a nestabilní“ a vyžadovala „časté ruční opravy polohy, výšky a směru“. **Zdroj je starší (2021).** [Hexagon blog](https://blog.hexagongeosystems.com/leica-zeno-flx100-augmented-reality-for-construction/)
- Průvodce nastavením GNSS ve vGIS požaduje RTK korekce s přesností 0,05 m (0,2 ft) nebo lepší. GGA má být nastaveno na 5 nebo 10 Hz (10 Hz pro Zeno Connect). Doporučeno je zapnout kompenzaci náklonu. [vGIS GNSS configuration guide (Adobe Express page)](https://new.express.adobe.com/webpage/8RZWEOPTbNGl2)
- Partnerská stránka Leica propaguje vGIS s „centimetrovou přesností polohy“ při spojení s GNSS Leica. Bad Elf uvádí, že vGIS míří na „geodetickou“ přesnost na spotřebitelských zařízeních, kalibrací „s externím hardwarem i bez něj“. Jde o marketing; naměřená hodnota pro samotný telefon uvedena není. [Leica vGIS partner page](https://leica-geosystems.com/products/gis-collectors/gis-partners/vgis); [Bad Elf vGIS page](https://www.bad-elf.com/pages/vgis)
- Indikátor kvality signálu Pix4Dcatch: RTK Fixed dává „několik centimetrů“, RTK Float přibližně 1 m (3 ft). Při použití GCP je absolutní přesnost přibližně taková jako chyba GCP. [Pix4D signal quality indicator](https://support.pix4d.com/hc/en-us/articles/5056167521949-How-to-interpret-the-Signal-quality-indicator-dialog-PIX4Dcatch); [Pix4Dcatch FAQ](https://support.pix4d.com/hc/en-us/articles/360043331092)
- Režim sledování „World“ v Esri ArcGIS Maps SDK: „přesnost sledování závisí na přesnosti signálu GPS“. Může být nutná ruční kalibrace směru a sklonu kamery. [Esri Kotlin toolkit WorldScaleTrackingMode](https://developers.arcgis.com/kotlin/toolkit-api-reference/arcgis-maps-kotlin-toolkit/com.arcgismaps.toolkit.ar/-world-scale-tracking-mode/index.html)
- Ukázky Esri upozorňují, že „kompasy v zařízeních mají omezení“, proto je kalibrace často nutná a i malá chyba směru může obsah viditelně posunout. [Esri Swift sample: Augment reality to navigate route](https://developers.arcgis.com/swift/sample-code/augment-reality-to-navigate-route)
- Starší materiál výrobce Augview tvrdí, že spotřebitelské tablety a telefony nemají GNSS schopný centimetrové přesnosti. Augview nabízí softwarový GNSS přijímač jako alternativu. [Utility Magazine: Centimetre accuracy with AR](https://utilitymagazine.com.au/centimetre-accuracy-with-augmented-reality/) (výňatek z vyhledávání; stránka vracela 403)
- Pravidla pro sítě: Francie vyžaduje při zaměření nových podzemních sítí přesnost 40 cm a Německo doporučuje 20 cm. souhrn vyhledávání odborných textů o AR pro sítě; primární zdroj nebyl ověřen, viz Mezery.

<a id="inferences"></a>
### Odvození

- S vestavěným GNSS iPadu, jehož chyba bývá několik metrů, nelze dosáhnout ≤ 0,5 m **pomocí samotného GNSS**. Je třeba lokální kalibrace podle známých bodů; GNSS poslouží jen k hrubému počátečnímu umístění. Odpovídá to postupům komerčních produktů bez RTK: SiteVision „Manual/Marker/Measured“, Esri „local mode“ a vGIS „walk calibration“.
- U překryvu 100 × 100 m dominuje chyba směru. Při 1° vznikne boční chyba asi 1,7 m ve vzdálenosti 100 m a 0,87 m v 50 m. Pro ≤ 0,5 m na celé mapě je potřeba směr přibližně 0,3–0,5°. Kompas s chybou několika stupňů to nezajistí. Kalibrace dvěma body vzdálenými asi 50–100 m může: základna 70 m a chyba bodu 0,3 m dávají chybu směru přibližně 0,25°.

<a id="gaps"></a>
### Mezery

- Žádný výrobce neuvádí přesnost směru/azimutu při použití pouze telefonu či tabletu. Jediným nalezeným číselným údajem je zelený práh IMU Trimble „<2°“, který platí pro hardware DA2/IMU, nikoli kompas telefonu.
- Nezávislé měření přesnosti kalibrace vGIS při použití interní GPS se nenašlo.
- Přímé specifikace přesnosti Emlid Reach a Bad Elf Flex nebyly prověřeny; jsou uvedeny pouze jako podporované přijímače vGIS.

<a id="2-how-they-solve-heading"></a>
## 2. Jak určují směr

<a id="takeaway-1"></a>
### Shrnutí

Používají čtyři postupy: (a) **vektor GNSS při pohybu** (inicializace IMU v Trimble SiteVision; „walk calibration“ vGIS podél linie AR), (b) **dva nebo více známých kontrolních bodů** pro polohu i směr (SiteVision Measured Placement; Trimble doporučuje kalibraci místa alespoň třemi body), (c) **ruční posuvník či joystick směru** nad kompasem nebo GPS (Esri CalibrationView), (d) **VPS** (Esri Geospatial přes Google ARCore Geospatial, potřebuje pokrytí Street View). Když není GNSS, SiteVision používá QR/tiskové značky.

<a id="cited-findings-1"></a>
### Doložená zjištění

- SiteVision Measured Placement: zaměřit dvě známé polohy (například kontrolní body) a přiřadit je ke stejným bodům modelu. Získá se poloha a orientace. Je vyžadováno vysoce přesné GNSS (zelený stav). Po potvrzení má uživatel „ujít 10 metrů (10 yardů)“, aby se model zarovnal podle linie mezi body. [SiteVision: Placing a model, Measured placement](https://sitevision.trimble.com/user-guide-for-windows/PlacingAModel_Measured.html); [SiteVision Pro help](https://help.fieldsystems.trimble.com/sitevision-pro/placing-a-model-measured.htm) (výňatky z vyhledávání)
- FAQ SiteVision uvádí metody umístění:
  - **Automatic:** vysoce přesné GNSS a definovaný CRS nebo soubor kalibrace místa.
  - **Measured:** kalibrace dvěma body, kterou lze uložit pro další relace.
  - **Manual:** gesta na obrazovce bez GNSS; „může vzniknout drift“ a nastavení platí jen pro relaci.
  - **Marker:** vytištěný QR kód svázaný s polohou modelu.
  - **Component:** QR kód nebo výběr tří odpovídajících bodů v modelu a terénu.

  Zdroj: [Trimble SiteVision FAQ](https://geospatial.trimble.com/en/products/trimble-sitevision/faqs)
- SiteVision získává směr z vektoru GNSS vytvořeného z několika bodů při pohybu (inicializace IMU) a zobrazuje jeho přesnost. Zarovnání kamery kompenzuje držák kamery, který není kolmý k upevnění na tyči. Trimble doporučuje postup opakovat každou relaci; závisí na správné inicializaci IMU. [SiteVision: Aligning the camera](https://sitevision.trimble.com/user-guide-for-windows/AlignCamera.html); [Orientation Status](https://sitevision.trimble.com/user-guide-for-windows/OrientationStatus.html) (výňatky z vyhledávání)
- Geodetická kalibrace místa SiteWorks/Access doporučuje pokud možno nejméně 3 body; 2 body se mají použít jen tehdy, když je k dispozici pouze základna mezi dvěma body. „Rozptýlené kontrolní body pokrývající celé místo jsou vhodné; body v úzkém koridoru jsou horší.“ Trimble Access doporučuje nejméně 4 body (maximum 200). [Trimble SiteWorks: Calibrating the site](https://help.fieldsystems.trimble.com/siteworks/en/measuring-gnss-calibrating-the-site.htm); [Trimble Access: Site calibration](https://help.fieldsystems.trimble.com/trimble-access/latest/en/site-calibration.htm) (výňatky z vyhledávání)
- Kalibrace vGIS s GNSS má tři kroky: čekat na zelený signál v bublině přesnosti, jít podél čáry AR zobrazené na zemi („walk calibration“) a držet anténu vůči zařízení ve stejné poloze po celou relaci. Směr řeší jen kalibrace chůzí, samostatná kalibrace kompasu není. [vGIS GNSS configuration guide](https://new.express.adobe.com/webpage/8RZWEOPTbNGl2)
- Esri WorldScaleSceneView CalibrationView má posuvníky směru a výšky. Posuvník směru funguje jako joystick; čím dál od středu, tím rychlejší otáčení. Rozhraní kalibrace má být dostupné i za chůze, protože chyby směru jsou při chůzi patrnější. Při kalibraci se zem zobrazuje s neprůhledností 0,6 (jinak 0), aby šla srovnat. [Esri Swift sample: navigate route](https://developers.arcgis.com/swift/sample-code/augment-reality-to-navigate-route)
- V ukázce Esri pro skrytou infrastrukturu lze v **roaming mode** upravovat pouze směr, protože poloha a výška se automaticky aktualizují ze zdroje polohy přibližně každou sekundu. V **local mode** uživatel dolaďuje polohu, výšku i směr. [Esri Swift sample: view hidden infrastructure in AR](https://developers.arcgis.com/ios/swift/sample-code/view-hidden-infrastructure-in-ar); [Esri Qt CalibrationView](https://developers.arcgis.com/qt/toolkit/api-reference/qml-calibrationview.html) (výňatky z vyhledávání)
- Režim sledování Esri „Geospatial“ využívá Google ARCore Geospatial API (VPS + GPS) pro polohu **i orientaci**. Vyžaduje venkovní prostředí s dostupným VPS. [Esri Kotlin WorldScaleTrackingMode](https://developers.arcgis.com/kotlin/toolkit-api-reference/arcgis-maps-kotlin-toolkit/com.arcgismaps.toolkit.ar/-world-scale-tracking-mode/index.html); [Esri Kotlin sample: collect data in AR](https://developers.arcgis.com/kotlin/sample-code/augment-reality-to-collect-data/)
- Patent ARUtility pro AR sítí: uživatel zarovná virtuální zaměřovací kříž s bodem, pak použije druhou polohu a úhel otočení k zarovnání kontejneru objektů se skutečnými souřadnicemi. Jde fakticky o kalibraci dvěma body nebo bodem a rotací. [US11640679B2](https://patents.google.com/patent/US11640679B2)

<a id="inferences-1"></a>
### Odvození

- Pro hackathon lze převzít SiteVision „Measured Placement“ bez RTK. Vytyčit 2 (lépe 3) známé body, na každém se v AR postavit nebo jej zaměřit (LiDAR raycast na zem) a vypočítat 2D podobnostní transformaci (rotace + posun, měřítko pevně 1) z EPSG:3045 do rámce ARKit. Body rozmístit co nejdál od sebe (rohy čtverce 100 m). Jako zálohu pro jemné doladění přidat ruční „joystick“ směru/posunu po vzoru Esri.
- Zarovnání světa ARKit `.gravityAndHeading` použít jen pro počáteční odhad, ne pro konečný azimut.

<a id="gaps-1"></a>
### Mezery

- Z dosažitelných zdrojů nelze určit přesné možnosti kalibrace vGIS pouze s telefonem (známý bod, dva body, značka).
- Metodu určování směru Augview kromě „vestavěných senzorů“ se nepodařilo zjistit.

<a id="3-handling-arkitarcore-drift-gps-jumps-tracking-loss-re-alignment"></a>
## 3. Drift ARKit/ARCore, skoky GPS, ztráta sledování a nové zarovnání

<a id="takeaway-2"></a>
### Shrnutí

Produkty s RTK průběžně aktualizují polohu z GNSS (vGIS 5–10 Hz) a Esri občas resetuje počátek. Bez RTK používají jednorázovou „místní“ kalibraci a pak spoléhají na VIO; drift přijímají a řeší novou kalibrací. Esri výslovně vyvažuje četnost aktualizací a „poskakování“. Ruční umístění a značky driftují s rostoucí vzdáleností od počátečního místa.

<a id="cited-findings-2"></a>
### Doložená zjištění

- Esri: zdroj polohy dodává polohu a směr a **resetuje počátek kamery, když se nahromaděný pohyb zařízení dostane přes práh**. Při navigaci pak uživatel nemůže smysluplně posouvat scénu či měnit výšku, protože zdroj počátek stále resetuje. [Esri Swift sample: navigate route](https://developers.arcgis.com/swift/sample-code/augment-reality-to-navigate-route)
- Esri Community (Swift Maps SDK): nižší časový a vzdálenostní práh world trackingu může zpřesnit polohu, ale grafika může více „poskakovat“. V místech bez rozpoznatelného obrazu ulic se doporučuje režim `worldTracking`. Další vlákno popisuje vykreslovací problémy po přepnutí na `.preferGeoTracking`/`.geoTracking`, bez uvedeného řešení. Uživatelé hlásí „symboly kloužou a trhají se v 3D AR scéně při chůzi“ a „grafika je menší než hranice skutečné parcely“. [Esri Community thread 1626334](https://community.esri.com/t5/swift-maps-sdk-questions/symbols-slide-and-glitch-in-3d-ar-scene-as-i-walk/td-p/1626334); [Esri Community thread 1699524](https://community.esri.com/t5/swift-maps-sdk-questions/worldscalesceneview-graphics-smaller-than-real/m-p/1699524) (obsah jen ze souhrnu vyhledávání; text stránek nešel načíst)
- Ruční a značkové umístění SiteVision „může driftovat“ při odchodu od počátečního bodu; ruční nastavení platí jen pro aktuální relaci. [Trimble SiteVision FAQ](https://geospatial.trimble.com/en/products/trimble-sitevision/faqs)
- vGIS vyžaduje nastavit posun antény vůči zařízení a během relace jej neměnit. Doporučuje kompenzaci náklonu. [vGIS GNSS configuration guide](https://new.express.adobe.com/webpage/8RZWEOPTbNGl2)
- V testu Hexagon (2021) vyžadovala interní GPS „časté ruční opravy polohy, výšky a směru“. [Hexagon blog](https://blog.hexagongeosystems.com/leica-zeno-flx100-augmented-reality-for-construction/)

<a id="inferences-2"></a>
### Odvození

- Při GNSS iPadu s metrovým šumem by průběžné posílání polohy do kotvy rozkmitalo překryv o metry, tedy mimo cíl 0,5 m. Lepší je GNSS po kalibraci **zmrazit**: transformaci EPSG:3045→ARKit vypočítat jednou z kontrolních bodů a dál ji nést pomocí VIO ARKitu (a LiDARu). Přidat tlačítko „překalibrovat“ a při stání na známém bodu zobrazit reziduum.
- Zarovnání uložit v ARWorldMap, nebo po ztrátě sledování znovu zaměřit body. Při 100m chůzi VIO obvykle nahromadí určitý drift; zdroje jeho velikost nečíslují, proto jej ověřit v terénu.

<a id="gaps-2"></a>
### Mezery

- Zdroje výrobců neuvádějí číselný drift VIO podle uražené vzdálenosti.
- Texty vláken Esri Community nebylo možné přečíst, odpovědi zaměstnanců tedy nejsou podrobně ověřené.
- Z dostupných zdrojů nelze zjistit, zda některý produkt slučuje GNSS Kalmanovým filtrem, místo aby resetoval polohu při překročení prahu.

<a id="4-elevation--terrain-ground-plane-dem-geoid-vs-ellipsoid"></a>
## 4. Výška a terén (rovina země, DEM, geoid versus elipsoid)

<a id="takeaway-3"></a>
### Shrnutí

Esri umisťuje obsah vůči terénu pomocí DEM/výškového povrchu Esri World Elevation a nabízí ruční posuvník výšky. vGIS má přepínač „Use GNSS Elevation“ pro přijímače RTK. Trimble převádí výstup GNSS v ITRF do geodetického data projektového CRS. Nenašel se zdroj popisující zpracování geoidu při použití pouze telefonu.

<a id="cited-findings-3"></a>
### Doložená zjištění

- Esri používá DEM pro umístění trasy vůči terénu. Trasu zahustí a každý bod zvedne 3 m nad zem kvůli viditelnosti. Základní povrch scény skryje (opacity 0), protože kontext poskytuje obraz kamery; poloprůhledný povrch pomáhá zarovnání. [Esri Swift sample: navigate route](https://developers.arcgis.com/swift/sample-code/augment-reality-to-navigate-route); [Esri Qt: display scenes in AR](https://developers.arcgis.com/qt/scenes-3d/display-scenes-in-augmented-reality)
- U skryté infrastruktury Esri lze výšku ručně měnit jen v local mode; v roaming mode ji dodává zdroj polohy. [Esri Swift sample: view hidden infrastructure in AR](https://developers.arcgis.com/ios/swift/sample-code/view-hidden-infrastructure-in-ar) (výňatek z vyhledávání)
- vGIS: pro přijímače RTK se zapíná Options > GNSS > „Use GNSS Elevation“. [vGIS GNSS configuration guide](https://new.express.adobe.com/webpage/8RZWEOPTbNGl2)
- Trimble vydává polohy GNSS v ITRF a převádí je do geodetického data CRS. Bez CRS zvolí SiteVision místní výchozí referenční rámec. FAQ geoid nepopisuje. [Trimble SiteVision FAQ](https://geospatial.trimble.com/en/products/trimble-sitevision/faqs)

<a id="inferences-3"></a>
### Odvození

- Pro přibližně rovné pole 100 × 100 m je nejjednodušší a nejspolehlivější ignorovat absolutní výšky. Mapu ukotvit k **rovině země detekované ARKitem / LiDAR raycastem** u každého kontrolního bodu (relativní výška 0 m nebo malý posun), podobně jako Esri skryje zemní plochu a zvedne obsah. Výška GNSS iPadu (elipsoidická či geoidální, v ČR geoidní undulace asi 45 m) je příliš zašuměná.
- Pokud se terén mění, promítnout buňky mapy na síť LiDARu nebo interpolovat výšku z bodů s měřenou výškou země.

<a id="gaps-3"></a>
### Mezery

- Nenašel se zdroj vysvětlující, jak tyto aplikace zpracovávají výšku z GNSS telefonu vůči elipsoidu a geoidu (CoreLocation hlásí výšku nad střední hladinou moře; existuje `ellipsoidalAltitude`, ale není v dosažených zdrojích).

<a id="5-user-facing-calibration-workflows-and-accuracy-indicators"></a>
## 5. Uživatelské postupy kalibrace a indikátory přesnosti

<a id="takeaway-4"></a>
### Shrnutí

Běžné prvky rozhraní: semafor přesnosti (bublina přesnosti vGIS se rozsvítí zeleně, stav GNSS/orientace SiteVision je zelený pod 2°, Pix4D rozlišuje RTK Fixed/Float), průvodce chůzí podél čáry AR na zemi, měření kontrolních bodů krok za krokem, posuvník směru/výšky a poloprůhledná zem při kalibraci.

<a id="cited-findings-4"></a>
### Doložená zjištění

- vGIS: zelená kontrolka a následná chůze podél čáry AR na zemi. [vGIS guide](https://new.express.adobe.com/webpage/8RZWEOPTbNGl2)
- SiteVision: ikona Orientation Status je zelená pod 2° přesnosti směru; nad 2° žlutá a doporučuje novou inicializaci. Measured Placement provede uživatele kroky: zaměřit první bod, druhý bod, potvrdit, ujít 10 m. [Orientation Status](https://sitevision.trimble.com/user-guide-for-windows/OrientationStatus.html); [Measured placement](https://sitevision.trimble.com/user-guide-for-windows/PlacingAModel_Measured.html)
- Pix4Dcatch má dialog kvality signálu a rozlišuje RTK Fixed (cm), Float (~1 m) a další stavy. [Pix4D support](https://support.pix4d.com/hc/en-us/articles/5056167521949-How-to-interpret-the-Signal-quality-indicator-dialog-PIX4Dcatch)
- Esri: CalibrationView s posuvníky směru a výšky podobnými joysticku. Zem je během kalibrace poloprůhledná. Ukázka režimu Geospatial zobrazuje dostupnost VPS. [Esri Swift sample](https://developers.arcgis.com/swift/sample-code/augment-reality-to-navigate-route); [Esri Kotlin sample](https://developers.arcgis.com/kotlin/sample-code/augment-reality-to-collect-data/)
- Field Maps umí zobrazit přesnost sběru dat při 95% spolehlivosti místo výchozí RMS; používá přepočítávací faktor. [Esri Field Maps: high accuracy data collection](https://doc.esri.com/en/arcgis-field-maps/latest/prepare-maps/high-accuracy-data-collection.html)

<a id="inferences-4"></a>
### Odvození

- Minimální rozhraní hackathonové aplikace může obsahovat:
  - stavový štítek vodorovné přesnosti GNSS (`CLLocation.horizontalAccuracy`) a stavu sledování ARKit;
  - průvodce „Kalibrace: stoupněte si na bod A a zaměřte ho, potom totéž u bodu B“;
  - vypočtené reziduum nebo chybu směru po kalibraci ve zeleném/žlutém/červeném štítku;
  - posuvník pro jemnou korekci směru a posunu;
  - poloprůhlednou mřížku nad zemí během kalibrace.

  Vychází to z rozhraní SiteVision, vGIS a Esri.

<a id="gaps-4"></a>
### Mezery

- Dokumentaci rozšířené reality v aplikaci Esri Field Maps se nepodařilo najít. Funkce AR může být omezená nebo neveřejná; prohlédnuty byly pouze ukázky SDK.

<a id="6-documented-failure-modes-complaints-lessons-learned"></a>
## 6. Zdokumentovaná selhání, stížnosti a poučení

<a id="takeaway-5"></a>
### Shrnutí

Opakující se závěry: samotný GNSS a kompas telefonu nestačí k zarovnání (Trimble, Esri, Hexagon). Chyba směru roste se vzdáleností a chůzí, proto musí být nové kalibrace snadno dostupné. Ruční a značkové umístění driftuje dál od bodu vložení. Častější aktualizace GNSS zvyšují poskakování. VPS/geotracking vyžaduje pokrytí a může přinést problémy s vykreslením. Geometrie hardwaru (posun antény, držák kamery) musí být pevná a kalibrovaná každou relaci. Kontrolní body mají pokrývat celé místo.

<a id="cited-findings-5"></a>
### Doložená zjištění

- Trimble: nízká přesnost GPS a kompasu telefonu ztěžuje zarovnání. [SiteVision blog](https://sitevision.trimble.com/?p=2033) (výňatek)
- Esri: drobné chyby směru jsou při chůzi viditelnější, proto má být nová kalibrace snadno dostupná. [Esri Swift sample](https://developers.arcgis.com/swift/sample-code/augment-reality-to-navigate-route)
- Esri Community: nižší prahy znamenají „poskakující“ obraz; geotracking způsobil problémy s vykreslením; uživatelé hlásí klouzající symboly při chůzi a grafiku menší než skutečné hranice. [Esri Community](https://community.esri.com/t5/swift-maps-sdk-questions/symbols-slide-and-glitch-in-3d-ar-scene-as-i-walk/td-p/1626334) (pouze souhrn)
- Test Hexagon/Esri Suisse (2021): interní GPS měla chybu několika metrů a byla nestabilní. [Hexagon blog](https://blog.hexagongeosystems.com/leica-zeno-flx100-augmented-reality-for-construction/)
- Trimble: ruční/značkové umístění driftuje; zarovnání kamery se má opakovat každou relaci; kontrola v úzkém koridoru je horší než pokrytí celého místa. [SiteVision FAQ](https://geospatial.trimble.com/en/products/trimble-sitevision/faqs); [SiteWorks calibration](https://help.fieldsystems.trimble.com/siteworks/en/measuring-gnss-calibrating-the-site.htm)
- Článek AHFE 2024 uvádí, že přístupy vGIS a Trimble potřebují pro GPS a/nebo RTK další přijímače. [AHFE 2024 paper](https://openaccess-api.cms-conferences.org/articles/download/978-1-964867-34-2_17) (souhrn z vyhledávání)

<a id="inferences-5"></a>
### Odvození

- Použitelný seznam pro aplikaci na iPadu:
  1. Nespoléhat na kompas ani GNSS pro konečnou polohu a orientaci.
  2. Použít dva nebo tři široce rozestoupené kontrolní body (ideálně rohy čtverce 100 m) se souřadnicemi EPSG:3045 z datasetu, katastru nebo ortofota ČÚZK.
  3. Po kalibraci zmrazit aktualizace GNSS.
  4. Nechat novou kalibraci a ruční korekci směru dostupnou jedním klepnutím.
  5. Ukázat reziduum na třetím kontrolním bodu jako poctivý ukazatel přesnosti.
  6. Znovu ověřit zarovnání po delší chůzi nebo ztrátě sledování.

<a id="gaps-5"></a>
### Mezery

- Nepodařilo se vytěžit celý text „Augmented Reality for Subsurface Utility Engineering Revisited“ (IEEE TVCG 2021, DOI 10.1109/TVCG.2021.3106479) z binárního PDF. Pravděpodobně obsahuje naměřené chyby registrace a další poučení.
- Novější článek ISPRS Annals 2026 o georeferencování AR/PIX4Dcatch ([odkaz](https://isprs-annals.copernicus.org/articles/XI-1-2026/455/2026/)) nebyl přečten.
- Dokumentace Augview a Unearth nebyla dostupná. Bentley SYNCHRO AR, Topcon a Arvizio nebyly v časovém rámci prozkoumány.
- Dostupnost Apple ARKit ARGeoTrackingConfiguration v Česku nebyla ověřena. Pravděpodobně není dostupná, je však třeba to prověřit.
