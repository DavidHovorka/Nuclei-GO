<a id="existing-ar-projects-visualizing-radiation-and-other-invisible-hazard-fields"></a>
# Existující projekty AR pro zobrazení záření a dalších neviditelných polí nebezpečí

Kontext: tým HackFJFI 2026 vytváří aplikaci ve Swiftu, ARKit a RealityKit pro iPad Pro (GNSS + LiDAR). Má zobrazovat simulovaný venkovní gama průzkum 100 × 100 m (GeoTIFF příkonu dávky, izolinie, mapy jednotlivých nuklidů) v měřítku 1:1 a ukotvit jej podle GPS + kompasu. Rešerše z 4. 12. 2026, přibližně 20 hledání a načtení zdrojů.

<a id="1-which-projects-exist-institution-year-device-data-indoor-vs-outdoor"></a>
## 1. Jaké projekty existují (instituce, rok, zařízení, data, uvnitř/venku)?

<a id="takeaway"></a>
### Shrnutí

Téměř všechny publikované projekty radiační AR probíhají **uvnitř a na náhlavní soupravě (HoloLens / HoloLens 2)**. Využívají prostorovou síť náhlavní soupravy nebo vnitřní sledování, nikoli GPS. **Nenašel jsem recenzovaný publikovaný projekt, který by venku zobrazoval mapu gama průzkumu v telefonu či tabletu v měřítku 1:1 pomocí GNSS + kompasu.** Venkovní radiační mapování (JAEA ve Fukušimě, LBNL/Gamma Reality, drony) se zobrazuje v **3D modelech nebo VR, nikoli jako AR přímo na místě**. Jedinou výjimkou je komerční funkce Gamma Reality LAMP-Mapper „AR overlay on camera feed“. Náš případ tedy zůstává málo prozkoumaný.

<a id="cited-findings"></a>
### Doložená zjištění

**AR řízená detektorem (skutečně naměřená data)**

- **University of Michigan, DNNG, Pakari et al., Scientific Reports 2023:** „Real-time mixed reality display of dual particle radiation detector data“. Ruční dvoučásticový zobrazovač (H2DPI: 12 scintilačních tyčí z organického skla a 8 CeBr3, čtení SiPM) je propojen s aplikací Unity pro **HoloLens 2** gama a rychlé neutrony se zobrazují přes skutečnou scénu. Vnitřní laboratoř. [PMC9825402](https://pmc.ncbi.nlm.nih.gov/articles/PMC9825402/); [Nature PDF](https://www.nature.com/articles/s41598-023-27632-1.pdf)
- **Navazující práce stejné skupiny:**
  - Abstrakt INMM 2024 „Dual-Particle Visualization with HoloLens 2 in an Inspection Scenario“. [INMM](https://resources.inmm.org/node/73746)
  - Prezentace MTV 2024 uvádí, že neutronový režim lokalizoval zdroj Cf-252 v sudu a gama režim Cs-137. Číselná chyba uvedena není. [Lopez MTV 2024](https://mtv.engin.umich.edu/wp-content/uploads/sites/431/2024/03/03-27-24_1450_Lopez.pdf)
- **Gamma Reality Inc. (spin-off LBNL), LAMP / LAMP-Mapper:** komerční systém pro 3D mapování gama a neutronů v reálném čase, na dronu či v ruce.
  - Tržní přehled DHS uvádí „augmented reality radiation data view overlay on camera feed“, data se značkou GPS odesílaná na mapový server a GPS z integrovaného tabletu nebo smartphonu. Cena přibližně 98 000 USD včetně detektorů na vozidle. [DHS Mobile Radiation Detection Systems MSR 2023](https://www.dhs.gov/sites/default/files/2023-08/23_0816_st_mobile_radiation_detection_systems_msr.pdf)
  - Článek LBNL z roku 2019 uvádí, že 3D mapa vzniká přímo v zařízení a v reálném čase se streamuje na **tablet**. Popisuje 3D mapový pohled, nikoli AR. [ADS 2019arXiv190105038P](https://ui.adsabs.harvard.edu/abs/2019arXiv190105038P/abstract); [MTEC company page](https://mtec-sc.org/life-sciences/gamma-reality-inc)
- **University of Ottawa + Canadian Nuclear Laboratories, Namvar, Ivan, McDonald, CSME 2025 (Montréal):** „AR-Based Radiation Visualization for Nuclear-Facility Decommissioning“.
  - **Zařízení:** HoloLens 2 s MRTK 3.
  - **Postup:** LiDARové mračno bodů zařízení, následně CAD model, předpočítané radiační pole zpřesněné novými měřeními a poté AR.
  - **Backend:** vzdálený server Python používá VTK pro vykreslování záření a Open3D pro zarovnání mračen bodů vytvořených AR s předpočítaným modelem.
  - **Vnitřní prostředí**, jaderné zařízení. [ETS espace2 PDF](https://espace2.etsmtl.ca/31972/1/497%20-%20Augmented%20reality-based%20radiation%20.pdf) (text extrahován z PDF)
- **UT Austin Nuclear & Applied Robotics Group, „Digital Twin Augmented Reality“ (platforma AugRE), poster 2026:** zobrazuje **simulované** záření alfa, beta a gama jako částicové efekty a síť, která mění vzhled podle intenzity. Umístění využívá „spatial mapping“. Integrace skutečných senzorů (Comptonova kamera, alfa „svítilna“) pokračuje. Související projekt AugRE propojuje aplikaci HoloLens 2 s dronem s pevnými křídly přes QGroundControl. [UT NRG page](https://sites.utexas.edu/nrg/digital-twin-ar-radiation/); [AugRE category](https://sites.utexas.edu/nrg/category/research/augre/)

**Výcvik a CBRN (simulované zdroje, nejbližší našemu simulovanému průzkumu)**

- **Luxembourg Institute of Science and Technology (LIST), ERCIM News 116, leden 2019:** výcvikový systém HoloLens pro radiologické události, testovaný v Bratislavě.
  - Dvoučlenné týmy hledají, identifikují, klasifikují a izolují virtuální zdroje; každý má izotop a aktivitu v Bq.
  - Kontaminaci zobrazuje částicový systém Unity.
  - Účastníci nesou repliku Identifinderu vytištěnou na 3D tiskárně (displej Raspberry Pi + značka Pozyx UWB). Vnitřní prostředí. [ERCIM News](https://ercim-news.ercim.eu/en116/r-i/using-augmented-reality-for-radiological-incident-training)
- **LIST, McGee, McCall, Baixauli, CHI 2024:** porovnání vizualizací simulovaného záření na HoloLens 2 (25 účastníků, vnitřní místnost 4,5 × 8,5 m, 3 virtuální zdroje). [arXiv 2403.05403](https://arxiv.org/html/2403.05403v1)
- **LLNL „TARANTULA“:** platforma AR pro výcvik NEST. Kamery sledují simulovaný detektor. Funguje na telefonech, tabletech a AR/VR soupravách; simuluje neutrony i gama záření. [LLNL S&TR 2022-07](https://str.llnl.gov/content/pages/2022-07/pdf/2022.07.5.pdf)
- **MRIGlobal + ForgeFX:** víceuživatelský výcvikový systém CBRN na HoloLens 2 pro ruční zařízení. [NDIA CBRN 2022 poster](https://ndia.dtic.mil/wp-content/uploads/2022/cbrn/Poster_Augmented_Reality.pdf)
- **NNSS:** systém VIRTUS simuluje zdroje gama a oblasti spadu; připravuje se řešení AR/VR pro zasahující týmy CBRN. [NNSS](https://nnss.gov/?p=14213); [NNSS](https://nnss.gov/?p=6332)
- **Noblis:** prototyp výcviku XR CBRN v Unity, síťový, s dynamickým simulovaným radiačním polem a modelem kontaminace. [Noblis poster 2024](https://noblis.org/wp-content/uploads/2025/05/CBRNTraining-Poster_DTRACBD-Dec2024.pdf)
- **US Army Research Lab, ARES:** simulace oblaku CBRN na Augmented REality Sandtable (stolní zařízení, nikoli práce přímo na místě). [DTIC AD1062185](https://apps.dtic.mil/sti/pdfs/AD1062185.pdf)
- World Nuclear News informuje o využití AR při výcviku radiační ochrany. [WNN](https://wnn.world-nuclear.org/articles/augmented-reality-enhances-radiation-protection-tr)

**Lékařství (vnitřní povědomí o dávce, přenositelné podněty pro UX)**

- **Aplikace HoloLens pro katetrizační laboratoř (2017):** dávka každého pracovníka se zobrazuje avatarem s barvou a velikostí; mapa dávky je na pacientovi. [ACM 3102163.3102248](https://dl.acm.org/doi/pdf/10.1145/3102163.3102248)
- **Vizualizace dávky ve smíšené realitě pro intervenční radiologii:** HoloLens a Monte Carlo běžící na externím PC (náhlavní souprava nemá dost výkonu). Dávka na kůži se odhaduje asi za 3 s a zobrazuje se se zpožděním asi 4 s. [ResearchGate 349378232](https://www.researchgate.net/publication/349378232_Mixed_Reality_Visualization_of_Radiation_Dose_for_Health_Professionals_and_Patients_in_Interventional_Radiology); [Interventional News](https://interventionalnews.com/mixed-reality-dose-visualisation-radiation-exposure/)

**Venkovní práce v jaderném průmyslu (výsledky ve 3D či VR, ne jako AR přímo na místě)**

- **JAEA (Fukušima), Y. Sato et al.:**
  - Lehká Comptonova kamera (asi 680 g).
  - **iRIS** spojuje Comptonovu kameru, průzkumový radiometr a mapovací SLAM systém (Kaarta Stencil 2). Mapuje prostor u výfukového komína bloků 1/2 za méně než 5 minut; hotspoty zobrazuje barevně na 3D modelu SLAM.
  - Software **COMRIS** (2023) slučuje Comptonovy události s 3D modelem a pózami SLAM.
  - Výsledky se prohlížejí v **brýlích VR** pro předběžný výcvik pracovníků.
  - Dron s Comptonovou kamerou a 3D LiDARem mapuje venkovní prostory.
  - Zdroje: [JAEA topics 082e](https://fukushima.jaea.go.jp/en/pamphlet/topics/pdf/topics-fukushima082e.pdf); [JAEA press 2019](https://www.jaea.go.jp/english/news/press/2019/050901/); [Kaarta](https://www.kaarta.com/jaea-contaminated-3d-map/); [ScienceDirect VR + SLAM 2020](https://www.sciencedirect.com/science/article/abs/pii/S0168900220306823); [EBSCO COMRIS](https://www.ebsco.com/articles/science/d067e56a-3a78-5b92-934a-606f09202482/visualization-software-for-radioactive-contamination-based-on-compton-camera-comris); [CLADS remote imaging](https://clads.jaea.go.jp/en/rd/radi_01.html)
- **Starší práce související s JAEA (2018):** „3D radiation image display on a simple VR system created using a game development platform“. Výňatek z vyhledávání uvádí smartphone v kartonových brýlích pro zobrazení venkovního prostředí se zdroji 137Cs. Plný text jsem nečetl. [ResearchGate 327273900](https://www.researchgate.net/publication/327273900_A_3D_radiation_image_display_on_a_simple_virtual_reality_system_created_using_a_game_development_platform)
- **Berkeley / LBNL, Dayani et al., IEEE NSS/MIC 2020 (arXiv 2021):** imerzivní rozhraní **VR** pro částečně autonomní dron. Záření se v reálném čase rekonstruuje na 3D plochách, takže jeden operátor může dron řídit i sledovat. [arXiv 2103.10057](https://arxiv.org/abs/2103.10057v1)
- **LBNL „rad maps with robot dogs“ (2023):** 3D mapování záření na čtyřnohém robotu. [LBNL news](https://newscenter.lbl.gov/2023/10/11/making-rad-maps-with-robot-dogs/)
- **Vizuálně-haptické rozhraní AR pro dálkové řízení UAV při hledání jaderných zdrojů (2017):** AR se používá v dálkovém pohledu operátora, nikoli přímo na místě. [PMC5677116](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5677116/)
- **Sellafield / UK:**
  - Nenašel jsem nástroj AR pro hotspoty používaný přímo v Sellafieldu.
  - Existuje imerzivní 360° model zařízení (AtkinsRéalis + Sellafield + Igloo Vision v RAICo1).
  - Babcock, Cavendish a OC Robotics plánují VR s mapami záření pro programování řezání roboty.
  - Vládní Technology Radar uvádí vizualizaci AR jen jako budoucí případ použití.
  - Zdroje: [WNN](https://www.world-nuclear-news.org/articles/immersive-environment-to-accelerate-uk-nuclear-decommissioning); [IMechE](https://www.imeche.org/news/news-article/robotics-and-vr-combine-to-tackle-one-of-the-world's-most-hazardous-nuclear-sites); [Tech Radar PDF](https://assets.publishing.service.gov.uk/media/6a6c9488bf4a7aca8f897798/Technology_Radar_-_Technology_Integration.pdf)
- **Patenty:**
  - US 9,947,138, „System and method for AR display of dynamic environment information“. Patent ARRView uvádí jako zobrazovací zařízení tablet, smartphone či head-up displej pro rozsah, intenzitu a pohyb záření.
  - US 11,123,031, „AR for radiation dose monitoring“.
  - US 12,354,501 B2 (2025), „Using AR for interacting with radiation data“.
  - Zdroje: [USPTO 9947138](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9947138); [USPTO 11123031](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11123031); [USPTO 12354501](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12354501)
- **Výuka venkovního gama průzkumu (bez AR):**
  - Studenti používali aplikaci GammaTOUCH, která zaznamenává každý bod spolu s GPS, pokryvem země a ID; plánované body byly načteny do Google Maps. [arXiv 1901.10796](https://arxiv.org/pdf/1901.10796)
  - Samostatně existuje koncept výuky radioaktivity na školních pokusech s AR. [PMC10208746](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10208746/)

<a id="inferences"></a>
### Odvození

- Nenašel jsem přímý precedent pro „venkovní průzkumnou mapu GeoTIFF/izolinií položenou v měřítku 1:1 na terén přes GNSS + kompas tabletu“. Nejbližší analogie jsou výcvikové projekty se simulovanými zdroji a **AR pro podzemní sítě** (také neviditelná data s georeferencí zobrazená na terénu; viz oddíl 2).
- Projekty s náhlavní soupravou barví prostorovou síť, protože pracují uvnitř a v měřítku místnosti. Na venkovním poli dlouhém 100 m tomu odpovídá rekonstrukce scény či detekce roviny ARKitu poblíž uživatele a georeferencovaná rovina dál od něj.

<a id="gaps"></a>
### Mezery

- Nenašel jsem projekt CEA, EDF, Fraunhofer ani CTBTO/IAEA zaměřený konkrétně na radiační AR přímo v terénu. Hledání našlo jen VR, 3D mapování a výcvik. Takové projekty mohou existovat v jiném jazyce nebo za paywallem.
- Funkce překryvu obrazu kamery Gamma Reality je doložena pouze jednou položkou v tržním přehledu DHS. Způsob registrace není popsán.

<a id="2-how-did-they-localize-or-orient-the-overlay-and-what-accuracy-did-they-report"></a>
## 2. Jak projekty lokalizovaly či orientovaly překryv a jakou přesnost uváděly?

<a id="takeaway-1"></a>
### Shrnutí

Vnitřní projekty radiační AR registrovaly data pomocí **SLAM/prostorové sítě náhlavní soupravy a fiducial značky (QR)**, **vnitřního určování polohy UWB (Pozyx)** nebo **zarovnání mračna bodů (typ ICP, Open3D) k dřívějšímu LiDAR skenu**. Žádný z prostudovaných článků o radiační AR neuváděl **číselnou chybu registrace**. Venkovní georeferencované AR (literatura o sítích) uvádí, že běžná GPS smartphonu nestačí a používá externí GNSS RTK spolu s fúzí IMU.

<a id="cited-findings-1"></a>
### Doložená zjištění

- **UMich H2DPI + HoloLens 2:**
  - Registrace využívá prostorovou síť HoloLensu a **QR kód na detektoru se známým posunem vůči jeho středu**. Skenování poskytne referenční pózu.
  - Shader promítá každý pixel sítě do kulových souřadnic detektoru a vzorkuje obraz záření.
  - **Chyba registrace není uvedena.**
  - Zpracování trvá méně než 1 s a dávky dat přicházejí asi každé 2 s. [PMC9825402](https://pmc.ncbi.nlm.nih.gov/articles/PMC9825402/)
- **LIST CHI 2024:** virtuální zdroje jsou ukotvené v souřadnicích místnosti a vizualizace se počítá na prostorové síti HoloLens 2, která se „zaregistruje automaticky“. Intenzita klesá podle 1/r². Protože síť nemá UV souřadnice, používá se tri-planární mapování textury. [arXiv 2403.05403](https://arxiv.org/html/2403.05403v1)
- **Výcvik LIST 2019:** systém Pozyx UWB sleduje polohu účastníků i objektů. Virtuální kolizní objemy rozpoznají kontakt s kontaminovanými předměty. [ERCIM](https://ercim-news.ercim.eu/en116/r-i/using-augmented-reality-for-radiological-incident-training)
- **uOttawa/CNL 2025:** Open3D na vzdáleném serveru zarovnává mračno bodů vytvořené AR s předpočítaným modelem (LiDAR + CAD). [ETS PDF](https://espace2.etsmtl.ca/31972/1/497%20-%20Augmented%20reality-based%20radiation%20.pdf)
- **LLNL TARANTULA:** kamery sledují simulovaný detektor. [LLNL S&TR](https://str.llnl.gov/content/pages/2022-07/pdf/2022.07.5.pdf)
- **JAEA iRIS:** polohy vycházejí z mapovacího SLAM zařízení Kaarta Stencil 2. Výstupem je 3D model, nikoli živé AR. [Kaarta](https://www.kaarta.com/jaea-contaminated-3d-map/)
- **Venkovní georeferencované AR (podzemní sítě, nejbližší analogie):**
  - Hansen et al. (Aalborg, IEEE TVCG 2021) označují venkovní lokalizaci za „jeden z nejkritičtějších problémů venkovního AR“. Vytvořili vlastní lehkou hardwarovou platformu pro přesnou polohu a orientaci. [AAU manuscript](https://vbn.aau.dk/ws/files/465322216/Augmented_Reality_for_Subsurface_Utility_Engineering_Revisited_manuscript.pdf); [AAU record](https://vbn.aau.dk/en/publications/augmented-reality-for-subsurface-utility-engineering-revisited)
  - Projekt LARA (Stylianidis et al.) uvádí, že soupravy RTK-GNSS pro AR jsou objemné a mají omezenou fúzi senzorů; navrhuje spojit RTK s IMU. [DFKI 2020](https://www.dfki.de/fileadmin/user_upload/import/10864_Stylianidis2020.pdf); [DFKI 2016](https://www.dfki.de/fileadmin/user_upload/import/9173_Stylianidis2016_VSMM.pdf)
  - Jiná studie AR pro podzemní sítě použila **externí GPS, protože přesnost smartphonů byla nedostatečná**. [Assessing the Accuracy of an Outdoor AR Solution](https://bvbvf1.bib-bvb.de/vufind/PrimoRecord/cdi_proquest_journals_2407765435)
  - Oborový průvodce uvádí chybu 2–5 cm s geodetickým GNSS v závislosti na kvalitě GIS dat a kalibraci na místě. Tento údaj **není ověřený** ani recenzovaný. [The Constructor](https://theconstructor.org/practical-guide/visualize-underground-utilities-ar-mapping/578672)
  - Přehled (Muthalif et al.) označuje za opakující se problémy ztrátu GNSS v městských kaňonech a zastaralá GIS data. [Unimelb](https://minerva-access.unimelb.edu.au/server/api/core/bitstreams/40db48fc-fbf3-4fc9-953c-5fbc128840d5/content)

<a id="inferences-1"></a>
### Odvození

- **Pro nás:** samotné GNSS iPadu (chyba v metrech) a směr magnetometru (chyba několika stupňů) nedosáhnou submetrové registrace, což odpovídá literatuře o sítích. Přenositelné jsou dvě myšlenky:
  - **Fiducial od UMich:** fyzická reference se známým posunem. U nás by šlo o vytištěnou značku nebo dva zaměřené kolíky se známými geodetickými souřadnicemi a kalibraci dvěma body.
  - **Zarovnání mračna/roviny od uOttawa:** u nás může rovinu země určit detekce roviny ARKitu.
- Po kalibraci drží překryv world tracking ARKitu (VIO). Drift během 100 m chůze znovu ověřovat podle referenčních bodů.

<a id="gaps-1"></a>
### Mezery

- Žádný článek o radiační AR neuvádí číselnou chybu registrace ani driftu.
- Číselnou přesnost studie Hansen TVCG 2021 se z binárního PDF nepodařilo vytěžit. V článku s DOI 10.1109/TVCG.2021.3106479 je třeba dohledat přesnost polohy a orientace.

<a id="3-which-visualization-choices-worked-for-non-experts"></a>
## 3. Které vizualizace vyhovovaly laikům?

<a id="takeaway-2"></a>
### Shrnutí

Nejlepší důkazy přináší uživatelská studie LIST CHI 2024. **Objemové vykreslení a izoplochy odmítla jako nepřehledné** a barvila skutečné povrchy, mezi šesti variantami barvení však **nezjistila statisticky významný rozdíl**. Uživatelé nejlépe hodnotili **pásmové (diskrétní) barvy a směrové šipky**. Mezi běžnými prvky dalších projektů jsou percepčně rovnoměrné barevné mapy (viridis/cividis), diskrétní zóny (červená kritická, žlutá nebezpečná), alarmy prahových hodnot, ukazatel kumulativní dávky a přepínání vrstev či řezů.

<a id="cited-findings-2"></a>
### Doložená zjištění

- **LIST CHI 2024 (HoloLens 2, n=25):**
  - Porovnáno šest návrhů:
    - souvislá viridis na površích;
    - **viridis v 8 pásmech**;
    - průhlednost 33 %;
    - kruhová maska;
    - šestiúhelníková maska;
    - šipka (směřující od zdroje).
  - **Vyřazeny:** objemové zobrazení a 3D izokontury, protože „zahlcují scénu“. Billboardová rovina pro vzdálené zdroje nebo zdroje u země byla implementována, ale nehodnotila se.
  - **Výsledky:**
    - mezi návrhy nebyly statisticky významné rozdíly;
    - **šipka** měla nejnižší průměrnou dávku (2,97 µSv) a čas (12,84 s);
    - **šipka a pásmová varianta** měly shodně nejvyšší pořadí podle hodnocení;
    - v 71 z 576 pokusů si účastníci přesto zvolili cestu s vyšší dávkou;
    - výkon souvisel se sebehodnocenou schopností vizuálně-prostorové představivosti.
  - **Poučení:** více zakódovaných informací samo o sobě výkon nezlepší; může pomoci nastavení velikosti šipky a průhlednosti; zahrnout výchozí test bez vizualizace.
  - Zdroje: [arXiv 2403.05403](https://arxiv.org/html/2403.05403v1)
- **UMich:** uživatel vybírá percepčně rovnoměrné mapy Matplotlib (viridis, inferno, magma, plasma, **cividis pro poruchy barvocitu**). Paprsky vedou od detektoru k oblastem sítě nad prahem. Žlutá šipka označuje azimut předpovězený neuronovou sítí. Menu na zápěstí přepíná vrstvy a režimy gama/neutronů. [PMC9825402](https://pmc.ncbi.nlm.nih.gov/articles/PMC9825402/)
- **Výcvik LIST 2019:** dvě diskrétní zóny: **červené částice = kritická zóna, žluté = vnější nebezpečná zóna**, velikost odpovídá dávce. Kontaminace je průhledná zelená koule se zvukem při dotyku. **Ukazatel kumulativní dávky zčervená** při nebezpečné úrovni. Při dekontaminaci se zóny mění na zelené. Instruktor může vodítka zapínat a vypínat. [ERCIM](https://ercim-news.ercim.eu/en116/r-i/using-augmented-reality-for-radiological-incident-training)
- **uOttawa/CNL 2025:** radiační pole zobrazuje **průhledná 3D barevná mapa intenzity („heat map“) na površích zařízení**. Uživatel mění **prahové hodnoty intenzity** pro filtrování kritických oblastí. **Rovinu řezu** lze použít k odhalení skrytých hotspotů. **Izoplochy** znázorňují stejnou intenzitu a pomáhají určit zdroje. [ETS PDF](https://espace2.etsmtl.ca/31972/1/497%20-%20Augmented%20reality-based%20radiation%20.pdf)
- **Výcvikový systém pro radiology:** vizuální a zvukový alarm při překročení prahu příkonu dávky; při pohybu se zobrazuje příkon i kumulativní dávka. [arXiv 2001.04839](https://arxiv.org/pdf/2001.04839)
- **AR v katetrizační laboratoři:** dávka jednotlivých osob se kóduje barvou a velikostí avataru. [ACM](https://dl.acm.org/doi/pdf/10.1145/3102163.3102248)
- **AR pro sítě:** obvyklé vizualizace ukazují základní polohu, ale neodpovídají zavedeným značkovacím schématům ani nepůsobí realisticky. Zásadním problémem podzemního AR je **vnímání hloubky**. [AAU](https://vbn.aau.dk/en/publications/augmented-reality-for-subsurface-utility-engineering-revisited); [Unimelb review](https://minerva-access.unimelb.edu.au/server/api/core/bitstreams/40db48fc-fbf3-4fc9-953c-5fbc128840d5/content)

<a id="inferences-transferable-to-our-ipad-app"></a>
### Odvození (přenos do naší aplikace pro iPad)

- Výchozí volbou má být **poloprůhledná pásmová barevná mapa položená na zem** s diskrétní škálou podobnou viridis nebo semaforu; hranice pásem definují naše izolinie.
- **Venku se vyhnout plovoucím objemům a izoplochám.** Izolinie lze zobrazit jako tenké barevné čáry na zemi, analogicky k pásmové vizualizaci.
- Přidat legendu, živý údaj „příkon dávky v místě“ (vzorkovaný z GeoTIFF na poloze zařízení) a volitelnou šipku k nejbližšímu hotspotu. Šipka a pásmová varianta byly hodnoceny nejlépe.
- Umožnit přepínat vrstvy (celková dávka a jednotlivé nuklidy) a měnit neprůhlednost, aby se omezilo zakrývání skutečné země.

<a id="gaps-2"></a>
### Mezery

- Nenašla se uživatelská studie venkovní radiační AR na velké ploše (asi 100 m) ani srovnání překryvu položeného na zemi a plovoucího překryvu venku.

<a id="4-reported-problems-and-lessons-learned"></a>
## 4. Hlášené problémy a poučení

<a id="takeaway-3"></a>
### Shrnutí

Mezi hlášenými problémy jsou **zakrývání skutečné scény, přeplněné zobrazení a nejasné hranice, omezený kontrast průhledového displeje, malé zorné pole, výpočetní limity zařízení (výpočty se přesouvají na PC či server), pomalé ustalování dat a zkreslení hodnocení novostí**. U venkovního georeferencovaného AR je hlavním problémem **přesnost lokalizace (GNSS/směr)**.

<a id="cited-findings-3"></a>
### Doložená zjištění

- **LIST CHI 2024:**
  - Souvislý překryv **zakrýval** objekty úlohy.
  - „Kruh“ získal nejvíc negativních komentářů.
  - O „šipce“ účastníci řekli, že jde o „příliš mnoho informací“ a „obtížně se hledá hranice“.
  - Kontrast optického průhledového displeje je omezený (černou nelze vykreslit).
  - **Zorné pole 52°** umožňovalo vidět kolem překryvu.
  - Krátké pokusy měly malé velikosti efektu. [arXiv 2403.05403](https://arxiv.org/html/2403.05403v1)
- **UMich:**
  - U slabých zdrojů nastávají dvojité rozptylové události zřídka, proto se obraz ustaluje desítky sekund až minuty; při konvergenci pod 1 m to trvá přes hodinu.
  - Neuronová síť byla trénována pouze na simulovaných datech, nemá odhad nejistoty a pokrývá jen azimut.
  - Uživatelé při čtení 2D obrazů podhodnocovali úhlovou nejistotu.
  - Kladná zpětná vazba může být důsledkem novosti. [PMC9825402](https://pmc.ncbi.nlm.nih.gov/articles/PMC9825402/)
- **Přesunutí výpočtů:**
  - Systém pro dávky v intervenční radiologii počítá Monte Carlo na externím PC, protože HoloLens nemá dost výkonu; zpoždění je asi 4 s. [ResearchGate](https://www.researchgate.net/publication/349378232_Mixed_Reality_Visualization_of_Radiation_Dose_for_Health_Professionals_and_Patients_in_Interventional_Radiology)
  - uOttawa/CNL používá dvouvrstvou architekturu klient/server. [ETS PDF](https://espace2.etsmtl.ca/31972/1/497%20-%20Augmented%20reality-based%20radiation%20.pdf)
- **Venkovní lokalizace:**
  - Je „jedním z nejkritičtějších problémů venkovního AR“. [AAU](https://vbn.aau.dk/ws/files/465322216/Augmented_Reality_for_Subsurface_Utility_Engineering_Revisited_manuscript.pdf)
  - GPS smartphonu nestačila, proto se použila externí GPS. [bib-bvb](https://bvbvf1.bib-bvb.de/vufind/PrimoRecord/cdi_proquest_journals_2407765435)
  - Ztráta GNSS v městských kaňonech a zastaralá GIS data. [Unimelb](https://minerva-access.unimelb.edu.au/server/api/core/bitstreams/40db48fc-fbf3-4fc9-953c-5fbc128840d5/content)
- **Výhoda simulovaných zdrojů při výcviku:** bez rizika ozáření lze trénovat v reálném prostředí. [ERCIM](https://ercim-news.ercim.eu/en116/r-i/using-augmented-reality-for-radiological-incident-training); [arXiv 2403.05403](https://arxiv.org/html/2403.05403v1)
- **Aplikace z kamery smartphonu jako dozimetru** (např. GammaPixel) byly při brookhavenských testech obecně nepřesné ve srovnání se skutečným polem příkonu dávky. Je to relevantní, pokud někdo navrhne měřit přímo iPadem. [OSTI 1633327](https://www.osti.gov/servlets/purl/1633327)

<a id="inferences-2"></a>
### Odvození

- iPad používá displej s průhledem přes video, a vyhýbá se tak problému kontrastu a nemožnosti vykreslit černou, který má HoloLens. **Venku jeho obdobou budou odlesky slunce na displeji.** Zdrojem to ověřeno není, ale je to pravděpodobné.
- Předpočítaná data (GeoTIFF) odstraňují problémy s konvergencí dat a latencí. Zbývá hlavně **registrace**: GNSS a kompas, následně drift VIO. Poctivé zobrazení stavu kalibrace a odhadované chyby může podpořit důvěru uživatele.

<a id="gaps-3"></a>
### Mezery

Žádný zdroj o radiační AR neřeší čitelnost venku na slunci, drift na desítkách metrů ani důvěru uživatele v georeferencovaný překryv.

<a id="5-open-source-code-and-datasets"></a>
## 5. Open-source kód a datasety

<a id="takeaway-4"></a>
### Shrnutí

Jedinou jasně otevřenou kódovou základnou pro radiační AR, kterou jsem našel, je **vizualizace HoloLens 2 Unity od UMich DNNG** (GitLab). Ostatní projekty jsou uzavřené, patentované nebo jejich stav není uveden.

<a id="cited-findings-4"></a>
### Doložená zjištění

- Veřejný GitLab UMich DNNG pro vizualizaci HoloLens 2; Unity a příjem dat v Pythonu/Rustu. Data jsou dostupná na vyžádání. [GitLab](https://gitlab.eecs.umich.edu/umich-dnng/dnng-hololens-visualization); [PMC9825402](https://pmc.ncbi.nlm.nih.gov/articles/PMC9825402/)
- UT Austin NRG má veřejnou organizaci GitHub (UTNuclearRoboticsPublic), ale není uvedeno, že digitální dvojče AR záření je otevřené. [UT NRG](https://sites.utexas.edu/nrg/digital-twin-ar-radiation/)
- Kód uOttawa/CNL není uveden jako dostupný. Projekt používá otevřené knihovny MRTK 3, VTK a Open3D. [ETS PDF](https://espace2.etsmtl.ca/31972/1/497%20-%20Augmented%20reality-based%20radiation%20.pdf)

<a id="inferences-3"></a>
### Odvození

Přístup shaderu UMich (vzorkovat obraz záření pro každý fragment sítě) lze přenést na vlastní materiál RealityKit nebo ShaderGraph. Analogicky lze vzorkovat texturu GeoTIFF podle světových souřadnic XZ sítě ARKitu nebo roviny terénu.

<a id="gaps-4"></a>
### Mezery

Nenašel jsem veřejný projekt radiační AR pro ARKit/Swift ani veřejný venkovní dataset radiační AR. Letecké a 3D mapy JAEA existují, ale dostupnost souborů ke stažení jsem neověřoval.
