# Přesnost kontrolních bodů: co máme, co chybí a co dělat v terénu

Stav ke dni 5. 12. 2026 (večer, build `5750526` z iPadu, kód z `origin/main` `159e154`). Dokument odpovídá na otázku, proč kontrolní bod ukazuje 0,4 až 1,0 m, proč nám při kalibraci vadí, že všechny tři body leží v přímce, a co s tím dělat ještě dnes.

> **Jak číst značky:** **OVĚŘENO** = vidíme to v kódu, v naměřených datech z iPadu nebo v oficiálním zdroji (s odkazem). **ODHAD** = náš výpočet nebo úsudek. **NEOVĚŘENO** = nepodařilo se potvrdit, napsali jsme to schválně.
> Žádný kód se tímto dokumentem nemění. Ze soukromých diagnostik jsou tu jen souhrnná čísla, žádné surové záznamy.

## 0. Shrnutí na jednu obrazovku

1. **Body 539, 1055 i kontrolní 1054 leží v jedné přímce** (OVĚŘENO, spočteno ze souřadnic ČÚZK): všechny tři se vejdou do pásu širokého 0,64 m na délce 105 m. Kontrolní bod je navíc jen 25 m za bodem 1055, takže ověřuje hlavně okolí bodu 1055. Chybu kolmo na přímku a natočení u vzdálenějších míst tím příliš nepoznáme.
2. **Naměřené chyby kontrolního bodu 0,40; 0,73 a 1,01 m** jsou OVĚŘENO z diagnostik. U dvou běhů, které jde rozložit ze senzorového záznamu, převažuje složka **kolmo na přímku**, tedy chyba natočení (0,39 z 0,40 m a 0,66 z 0,84 m, kap. 3.1).
3. **Hlavní zdroj chyby není přesnost bodů ČÚZK (σ ≈ 0,14 m), ale ARKit mezi klepnutími** (OVĚŘENO): když se body zaměří čerstvě, délka základny v AR sedí na 0,13 m z 79,8 m. Když je jeden vzorek starý několik minut a pár desítek metrů chůze, rozdíl je 3,7 až 8,4 m. Kód pak váhou „dá za pravdu“ čerstvějšímu bodu a rozdíl schová do reziduálu starého bodu.
4. **Aplikace slabou geometrii toleruje, ale ne tiše** (OVĚŘENO v kódu): ukáže štítek „Geometrie dobrá / slabá / nedostatečná“ a zapíše `accepted_weak_geometry`. Kolinearitu ale hlídá jen u tří a více **kalibračních** bodů. U dvou kalibračních bodů ani u polohy kontrolního bodu žádné varování není (kap. 2.3).
5. **Nejlepší dnešní krok:** přidat třetí kalibrační bod mimo přímku (ČÚZK **702**, 126 m od středu, nebo pásmem změřený pomocný bod) a kontrolu dělat na bodech, které leží mimo přímky kalibrace. Postup je v kap. 6.

## 1. Jaké body teď máme a jak jsou rozmístěné

### 1.1 Body ČÚZK u NTK

Zdroj souřadnic: veřejná databáze bodových polí ČÚZK, vrstva PPBP (podrobné polohové bodové pole), souřadnice EPSG:3045. Seznam a vzdálenosti jsou v [ntk-test.md](../ntk-test.md#3-výsledek-dotazu-5-12-2026). V datech aplikace mají všechny σ = 0,144 m (kód přesnosti 3), v balíčku je jako kontrolní označen `CHECK-PPBP-729272-1054` (OVĚŘENO v `ntk-test.md` a v kontextu záznamu).

| Bod | E, N (EPSG:3045) | Role dnes | Od středu plochy |
| --- | --- | --- | ---: |
| PPBP-729272-**539** | 456 337,099; 5 550 326,896 | kalibrace | 47,8 m |
| PPBP-729272-**1055** | 456 399,048; 5 550 276,523 | kalibrace | 45,7 m |
| CHECK-PPBP-729272-**1054** | 456 417,992; 5 550 260,300 | kontrola (šroub ve zdi asi 0,5 m nad zemí) | 68,4 m |
| PPBP-729272-**702** | 456 503,498; 5 550 360,599 | zatím nepoužit | 126,0 m |
| PPBP-729272-**701** | 456 529,289; 5 550 382,877 | zatím nepoužit | 158,1 m |

### 1.2 Geometrie (náš výpočet ze souřadnic, **OVĚŘENO** aritmeticky)

| Veličina | Hodnota |
| --- | --- |
| 539 → 1055 | 79,8 m, azimut 129,1° |
| 1055 → 1054 | 24,9 m, azimut 130,6° |
| 539 → 1054 | 104,8 m, azimut 129,5° |
| Úhel u bodu 1055 mezi 539 a 1054 | **178,5°** (rovná čára je 180°) |
| Odchylka bodu 1054 od přímky 539–1055 | **0,64 m** na 104,8 m |
| Poměr os rozptylu (menší / větší) | **0,005**; aplikace bere „téměř kolineární“ až pod 0,1 |
| Poloha 1054 | 104,8 m od 539 a 25 m **za** 1055, na prodloužení přímky |

Jednoduše: všechny tři body leží jako korálky na jedné šňůře. Takový kontrolní bod **dobře změří chybu podél šňůry a jen v těsné blízkosti bodu 1055**. Kdyby byl celý AR svět otočený o 1° kolem bodu 1055, na 1054 uvidíme jen 25 m · 1° = 0,44 m. Hotspot 60 m od 1055 by ale byl vedle o 1,0 m.

### 1.3 Přesnost zdrojů souřadnic těchto bodů

- σ 0,144 m je **předpoklad** v naší databázi (kód přesnosti 3). Oficiální stránky ČÚZK, které jsme četli, třídu přesnosti pro PPBP číselně neuvádějí (**NEOVĚŘENO**, viz kap. 4).
- Fyzická značka 1054 je šroub ve zdi, ne bod na zemi. Svislá odchylka 0,5 m vodorovnou chybu nemění, ale může změnit, kam LiDAR raycast „padne“ (**ODHAD**).

## 2. Co aplikace počítá

### 2.1 Model zarovnání (OVĚŘENO v kódu)

| Otázka | Odpověď | Kde |
| --- | --- | --- |
| Kolik stupňů volnosti? | **3**: posun východ/sever a natočení (yaw). **Žádné měřítko.** Výška se neřeší v modelu zarovnání, bere se z roviny země (`groundHeight`). | `RigidFit.solve` v [Geometry.swift:139](../../app/HotspotCore/Sources/HotspotCore/Geometry.swift) |
| Jak se váží body? | Vážený nejmenší čtverec, váha 1/σ². σ vzorku = √(σ bodu² + σ záchytu² + příplatek za vzdálený záchyt). Starý vzorek se „zhorší“: σ_aged = √(σ² + (0,02 · ušlé metry)²), po ztrátě sledování 0,05 místo 0,02. | [FieldAlignmentSession.swift:387](../../app/HotspotAR/Support/Sources/HotspotSupport/FieldAlignmentSession.swift), [ControlSampleAging.swift](../../app/HotspotCore/Sources/HotspotCore/ControlSampleAging.swift), [FieldGuidance.swift:38](../../app/HotspotCore/Sources/HotspotCore/FieldGuidance.swift) |
| Kdy se přijme? | Po každém klepnutí se z uložených vzorků spočítá `CalibrationCheck`. Při `accepted` se EKF filtr postaví znovu jen z těchto vzorků. Teprve pak se zamkne proti GPS a kompasu. | `controlTap` na řádcích 555–623 ve [FieldAlignmentSession.swift](../../app/HotspotAR/Support/Sources/HotspotSupport/FieldAlignmentSession.swift); `updateControlPoint` v [GeoAlignFilter.swift:234](../../app/HotspotCore/Sources/HotspotCore/GeoAlignFilter.swift) |
| Jak se používá kompas? | Jen **před** zamčením kalibrace, a jen když udává přesnost ≤ 25° (`maximumCompassAccuracyDegrees`, [GeoAlignFilter.swift:22](../../app/HotspotCore/Sources/HotspotCore/GeoAlignFilter.swift)). Po přijaté kalibraci ho filtr ignoruje. Deklinaci řeší CoreLocation (`trueHeading`) plus konvergence mřížky v `FilterConfig`. | `updateCompass`, řádek 198 |
| Jak se použije GPS? | Jako hrubý předběžný odhad polohy. Po přijaté kalibraci ho filtr ignoruje. | totéž |
| Jak se vyhodnotí kontrolní bod? | **Bez refitu:** klepnutí se přepočte současným zarovnáním a změří se vodorovná vzdálenost od katalogové polohy. Uloží se i ušlá vzdálenost od kalibrace. | `CheckPointVerification.measure` v [CheckPointVerification.swift:18](../../app/HotspotAR/Support/Sources/HotspotSupport/CheckPointVerification.swift) |
| Co je „kontrolní“ bod? | Cokoli s id začínajícím `CHECK-`. Nikdy nevstoupí do fitu. | [SiteData.swift:104](../../app/HotspotCore/Sources/HotspotCore/SiteData.swift) |

**Co z toho plyne.** Se dvěma kalibračními body má fit 4 čísla na vstupu a 3 neznámé, tedy **jedinou nadbytečnou informaci: vzdálenost mezi body v AR proti vzdálenosti na mapě**. Natočení kolmo na přímku nemá žádnou kontrolu. Aplikace pak rozdíl vzdáleností (v našem případě až metry) nepřipíše „škále“, protože ji model nemá, ale schová do reziduálu méně důvěryhodného (staršího) bodu.

### 2.2 Co se kdy změnilo: „accept weak geometry“ (#101) a další

- **`fix/accept-weak-geometry` (#101; commity `5e2d4f3`, `350d28a`, merge `de3eff0`)** OVĚŘENO: hranice „špatná geometrie“ se posunula z **5° na 20°** (`maximumHeadingSigmaDeg = 20`, [CalibrationConsistency.swift:72](../../app/HotspotCore/Sources/HotspotCore/CalibrationConsistency.swift)). Od 5° do 20° se kalibrace **přijme**, příznak `geometryWeak` zůstane `true` a diagnostika zapíše `decision_reason = accepted_weak_geometry`. Odmítnutí kvůli nesouladu bodů (`rejected_inconsistent`) zůstalo. Přibyla i nápověda „Body A a B nesedí, zaměř je znovu“ (dvojice podezřelých bodů).
- **`913b8db` přesné krátké základny:** základna pod 4 m se přijme, jen když σ geometrie ≤ 5° ([CalibrationConsistency.swift:131](../../app/HotspotCore/Sources/HotspotCore/CalibrationConsistency.swift)).
- **`768b4d6`, `13d9963` stárnutí vzorků:** menší váha starým klepnutím, po ztrátě sledování před prvním fitem větší (5 % na metr místo 2 %), shodné váhy pro kontrolu i fit.
- **`cc6738e`:** po přerušení sledování se kalibrace nemaže, ARKit se obnoví relokalizací.
- „Released calibration fix“ v názvech merge commitů (`4165030`, `1c01910`) jsou jen sloučení těchto oprav do vydané větve.

**Odpověď na otázku „jen tolerují bez varování?“:** **ne úplně bez varování, ale varování je slabé.** Po #101 se zobrazí štítek geometrie ([FieldView.swift:177](../../app/HotspotAR/App/FieldView.swift), [CalibrationGeometryQuality.swift](../../app/HotspotCore/Sources/HotspotCore/CalibrationGeometryQuality.swift)), a diagnostika nese `geometry_quality`, `geometry_weak`, `near_collinear`. Nikde se ale neblokuje postup a štítek nezohledňuje, kde leží kontrolní bod.

### 2.3 Co kód detekuje a co ne (OVĚŘENO)

| Situace | Detekuje to kód? |
| --- | --- |
| Příliš malá základna | Ano: pod 4 m je `poorGeometry`, pokud σ natočení > 5° (řádek 131). |
| σ natočení z rozptylu bodů > 20° | Ano: `poorGeometry` (odmítnuto). |
| σ natočení mezi 5° a 20° | Ano, **jen advisory** (`geometryWeak`, přijato). |
| Tři a více **kalibračních** bodů v přímce | Ano: `nearCollinear` (poměr os < 0,1, řádek 243) snižuje štítek o stupeň, **nic neblokuje**. |
| **Dva** kalibrační body | **Ne:** `collinear()` vrací `false` pro méně než tři body. Štítek „dobrá“ vychází z délky základny. U nás 79,8 m → σ 0,2° → „dobrá“, předpověď 0,39 m. |
| Kontrolní bod leží na prodloužení kalibrační přímky | **Ne.** Pole `near_collinear` v `check_point_verification` se bere z **kalibračních** bodů, kontrolní bod se do něj nezapočítá. |
| Kontrolní bod je daleko od těžiště kalibrace / blízko jednomu bodu | **Ne.** |
| Bod daleko od hotspotů (pracovní vzdálenost) | Jen konstanta 50 m ve štítku, bez ohledu na skutečné hotspoty. |
| Leave-one-out | Počítá se pro tři a více bodů (`leaveOneOut`), jde jen do diagnostiky. |
| Sdílený posun AR světa (skok relokalizace) | Ne, pozná se jen nepřímo nesouladem bodů. |

Testy, které tato místa pokrývají: `CalibrationConsistencyTests` (`nearCollinearPointsAreFlaggedAndCannotNameSuspect`, `lampSetWithWeakGeometryIsAccepted`, `collinearMapWithNoARRotationInformationIsRejected`), `CalibrationGeometryQualityTests` (`collinearityDowngradesGoodAndWeakGeometry`), `CalibrationReplayTests` (`replayRecoversKnownAlignmentAndCheckPointError`, `calibratingWithDisplacedTapShowsInLeaveOneOut`). Tyto testy jsme jen přečetli podle jmen, jejich těla jsme nezkoumali.

## 3. Skutečná data z iPadu (5. 12. 2026)

Zdroj: soukromé diagnostiky z iPadu, souhrnná čísla, nic se nekopírovalo. Buildy `4b68866` (20:12 UTC) až `5750526` (21:32 UTC). Klepnutí na body NTK obsahují tři senzorové záznamy; k diagnostickým během jsme je přiřadili podle počtu klepnutí (63, 7 a 3 klepnutí odpovídají 64, 7 a 3 záznamům `capture_result` v během 2160, 60BC a 37C7). „OVĚŘENO přepočtem“ značí naši rekonstrukci z těchto záznamů.

### 3.1 Chyba kontrolního bodu 1054

| Čas (UTC) | Běh | Chyba | Ušel od kalibrace | Z toho podél přímky | Z toho kolmo na přímku |
| --- | --- | ---: | ---: | ---: | ---: |
| 20:27 | 553B | **1,01 m** (3 klepnutí, 1,010 až 1,011) | 26 až 28 m | neznáme* | neznáme* |
| 20:38 | 60BC | **0,40 m** (2 klepnutí) | 26 m | −0,07 m | **−0,39 m** |
| 21:37 | 37C7 | **0,73 m** v aplikaci (0,84 m naše rekonstrukce) | 27 m | −0,53 m | **−0,66 m** |

\*U běhu 553B nemáme senzorový záznam s klepnutími, jen diagnostiku.

Rozklad na „podél“ a „kolmo“ je naše rekonstrukce vážené kalibrace ze senzorového záznamu (OVĚŘENO přepočtem). U běhu 60BC dává 0,40 m, shodně s aplikací (0,399). U běhu 37C7 vychází 0,84 m proti 0,73 m v aplikaci (rozdíl jde na vrub odlišnému výpočtu ušlé vzdálenosti, kterou záznam nedovolí zopakovat přesně). **Kolmá složka převažuje**, v běhu 60BC je to 95 % chyby.

Proč kolmá složka: kontrolní bod leží 25 m za pivotem, kterým je čerstvý bod 1055. Natočení o δ dá kolmou chybu 25 m · δ. Naměřených 0,39 m odpovídá δ ≈ 0,9°, 0,66 m odpovídá δ ≈ 1,5° (**ODHAD**). To je přesně chyba, kterou s dvěma body a kontrolou v přímce nelze zachytit dřív, než ji kontrolní bod změří, a i potom ji vidíme jen v 25 m.

### 3.2 Reziduály a „co se stalo s vzdáleností mezi body“

| Čas | Běh | Rozdíl vzdálenosti AR − mapa (539↔1055) | Reziduál 539 / 1055 | Poznámka |
| --- | --- | ---: | ---: | --- |
| 20:26 | 553B | ≈ 4,6 m | 4,58 / 0,04 m | přijato (σ 539 zhoršena chůzí) |
| 20:31–20:34 | 2160 | 8,0 až 9,4 m | 8,1 až 9,4 / 0,06 až 0,13 m | **odmítnuto 62krát**, uživatel klepal pořád znovu na 1055 |
| 20:37 | 60BC | 2,5 → 0,27 → 0,13 m | 2,52 → 0,13 / 0,00 | po čerstvém klepnutí na 539 sedí |
| 21:37 | 37C7 | 3,66 m (4,6 % z 79,8 m) | 3,66 / 0,00 | přijato; AR základna 76,2 m proti 79,8 m |

**Důležité:** v běhu 2160 bylo oprávněně „nesedí“, ale vinen byl **starý vzorek bodu 539**, ne ten, na který uživatel pořád klepal (OVĚŘENO přepočtem). V běhu 60BC pomohlo čerstvé klepnutí na 539: základna v AR 79,72 m proti 79,84 m, tedy rozdíl **0,13 m (0,16 %)**.

### 3.3 Drift ARKitu a opakovatelnost klepnutí

- **Opakovatelnost bez chůze** (OVĚŘENO, 59 překlepnutí téhož bodu, ušlo se ≤ 1 m): posun mediánem **0,12 m**, 90. percentil **0,74 m**, maximum **0,96 m**. Střední odchylka klepnutí v jedné dávce byla 0,2 až 0,3 m. Tedy zacílení na malou značku je řádově horší než hlášené `capture_sigma` (medián 0,055 m).
- **Skok AR světa bez ztráty sledování** (OVĚŘENO přepočtem ze záznamu 2160): tatáž značka 1055 se po ~215 s přesunula v AR souřadnicích o **3,4 m**, přitom stav sledování zůstal `normal`. Buď ARKit potichu relokalizoval, nebo uživatel klepl o 3,4 m vedle původního místa (**NEOVĚŘENO**, rozlišit to nejde).
- **„Chyba kontrolního bodu před refitem“** (`checkpoint_error_before_refit_m`, 4 záznamy): 4,83 m po 95 m chůze od poslední kontroly, 3,45 m po 8,9 m, pak 0,06 a 0,47 m po 0,04 m a 0,02 m. Tedy po chůzi desítky metrů je chyba **metry**, po čerstvém klepnutí **desítky cm**.
- **Poměr posunu k ušlé vzdálenosti** u překlepnutí s chůzí > 1 m (6 případů): 0,10 až 1,14 m na metr. Tři nejhorší (0,39; 0,77 a 1,14) jsou skoky o 3,5 až 13 m, ne plynulý drift (13 m skok v 20:23 byl nejspíš klep na jiné místo, rozlišit to nejde). Kód počítá 0,02 m na metr (2 %). Za plynulý drift se dá brát jen 0,10 až 0,14 m/m z krátkých úseků po 1 až 2 m chůze, což je spíš hluk klepnutí. ODHAD: málo dat, z toho nevyvozovat jedno číslo.

### 3.4 Kompas, GPS a ztráta sledování

- **Kompas** (OVĚŘENO, 16 125 měření): hlášená nejistota medián **29,2°**, minimum 22,3°, jen **3 %** vzorků ≤ 25° (hranice filtru). 0 % ≤ 10°. Pro kalibraci je prakticky nepoužitelný.
- **GPS** (OVĚŘENO, 1 851 fixů): hlášená přesnost medián **8,4 m**, 10. percentil 3,7 m, minimum 2,7 m, maximum 129 m. Jako opora pro 0,5 m nestačí a průměrování tohoto zkreslení nezbaví.
- **Sledování ARKitu** (118 událostí `limited`): `excessive_motion` 26×, `insufficient_features` 24×, `initializing` 17×, nespecifikováno 51×. Večer je to znát.
- **Zdroj záchytu**: LiDAR (`depth`) 23×, rovina (`plane_*`) 59×, `capture_sigma` u LiDARu 0,03 až 0,05 m, u roviny 0,11 až 0,17 m. Vzdálenost od bodu při klepnutí byla medián 2,7 m, nejvíc 4,3 m (v doporučení do 5 m).
- Událost `bearing_replaced_by_ground` se ve snímcích **nevyskytla** (0 ze dvou snímků), směrová zaměření se tedy na NTK prakticky nepoužila.

## 4. Kde brát přesnější kontrolní body

Dnešní datum 5. 12. 2026, uzávěrka 23:59. Sloupec „Dnes?“ říká, jestli se to dá reálně stihnout.

| Zdroj | Realistická σ (m) | Dnes? | Ověřeno? | Jak do `site.json` |
| --- | --- | --- | --- | --- |
| **Další body ČÚZK PPBP (702, 701)** | 0,14 (předpoklad kódu 3), v terénu + zacílení ≈ 0,2 až 0,3 | **Ano**, stačí dojít. 702 je 126 m od středu, tedy mimo kruh 50 m, který aplikace sama nabídne, ale body jdou vybrat ručně (viz `CalibrationSelection`). | Souřadnice OVĚŘENO (`ntk-test.md`). Přesnost třídy PPBP **NEOVĚŘENO** (viz níž). | Doplnit do `site.json` / balíčku NTK jako `kind: ground`, `sigma: 0.144` |
| **ČÚZK ZPBP / ZhB** (trigonometrické, zhušťovací) | cm (zdroje o relativní přesnosti: ZPBP 0,015 m, ZhB 1. třídy 0,02 m) | Kolem NTK žádné (`ntk-test.md`). | **NEOVĚŘENO** na oficiálním zdroji (viz poznámka) | – |
| **Katastr (lomové body, KK 3)** | 0,14; **mezní 0,39** | **Ne tady**: v k. ú. Dejvice mají body kód kvality prázdný, použitelné nejsou (`ntk-test.md`). | OVĚŘENO pro KK 3 a KK 8, viz [tabulka kódů](https://cuzk.gov.cz/getattachment/df8a3618-7d3f-46b6-94c3-5d10702b77a0/Tolerance-hranicnich-bodu-a-vymery-parcely-po-slouceni.aspx): kód 3 = 0,14 m (mezní 0,39 m), kód 8 = 1,0 m (mezní 2,83 m), kódy 4 až 7 leží mezi nimi. Hodnotu 0,26 m pro KK 4 uvádí ČÚZK u digitální katastrální mapy (DKM „0,14 nebo 0,26 m“ v [TZ Ortofoto](https://geoportal.cuzk.gov.cz/Dokumenty/TZ_Ortofoto_CR.pdf)); přiřazení přesně ke kódu 4 jsme z oficiálního zdroje nepotvrdili. | Krok `controlpoints` (`config.yaml`) |
| **Ortofoto ČR 12,5 cm** (rohy budov, patky sloupů) | 0,19 až 0,39 m na lokalitu pro 12,5 cm (2021), kolem 0,30 m na dobře identifikovatelných bodech + zacílení → **0,3 až 0,5** | Ano, ale **horší** než ČÚZK body | **OVĚŘENO**: technická zpráva ([TZ Ortofoto](https://geoportal.cuzk.gov.cz/Dokumenty/TZ_Ortofoto_CR.pdf), tabulka 1 přílohy 3, střední polohová chyba `mp`; kontrolní body měřeny RTK s mxy < 0,06 m) | Klik v ortofotu na mapě (`mapPicked`), nebo skript |
| **Poklopy, šachty, roh dlažby změřené od značek ČÚZK pásmem / laserem** | 0,03 až 0,10 (plus chyba značek ČÚZK 0,14) | **Ano**, 15 minut práce | **ODHAD** (pásmo / laserový dálkoměr na 20 až 30 m) | Spočítat průsečík kružnic, zapsat do `site.json` (viz kap. 6.3) |
| **GNSS RTK (CZEPOS, vlastní přijímač)** | cm | **Ne dnes.** Přístup jen po registraci (papír / e-mail / datová schránka), placený podle tarifu, bez bezplatné varianty, potřebuje dvoufrekvenční přijímač, iPad ho nemá. | **OVĚŘENO**: [CZEPOS služby](https://czepos.cuzk.cz/_servicesProducts_g.aspx), [registrace](https://czepos.cuzk.cz/_registraceInfo_g.aspx), [RTCM / NTRIP](https://czepos.cuzk.cz/_korekceRTCM_g.aspx). Číselnou přesnost „cm“ uvádí oficiální stránka jen jako „cm*, závisí na vzdálenosti od stanice“. Rychlost schválení neuvedena. | Mimo dnešek |
| **Průměrování GPS iPadu** | metry (hlášené 2,7 až 129, medián 8,4) | Ano, ale k ničemu pro 0,5 m | OVĚŘENO z našich dat | Nedoporučeno |
| **LiDAR iPadu** | Měří lokálně vůči iPadu, **neposkytuje globální souřadnice** | Jako nástroj ano, jako zdroj bodů ne | OVĚŘENO (`AGENTS.md`, README) | Slouží k přesnému záchytu značky, ne k určení její polohy |
| **OSM (lampy, stožáry)** | 2 až 5 m | Ano | Repo (`ntk-test.md`), nepřesné | Jen jako hrubé vodítko |
| **ARKit geotracking** (`ARGeoTrackingConfiguration`) | Apple přesnost nespecifikuje | **Nevíme**, zda je v Praze | **NEOVĚŘENO**: stránku Applu se nepodařilo načíst (dynamický obsah). Podle našeho dřívějšího rešeršního souboru Apple vyžaduje A12+, GPS a internet a seznam měst už nezveřejňuje. Rozhodne `checkAvailability(at:)` na místě. | Vyžaduje změnu konfigurace ARKitu, ne dnes |

**Poznámka k přesnosti bodů ČÚZK.** Oficiální stránky o geodetických základech, které jsme četli ([Informace o geodetických základech](https://www.cuzk.gov.cz/Zememerictvi/Geodeticke-zaklady-na-uzemi-CR/Informace-o-geodetickych-zakladech,/Informace-o-geodetickych-zakladech.aspx)), číselnou přesnost PPBP, ZhB ani ZPBP neuvádějí. Čísla ZPBP 0,015 m a ZhB 0,02 m pocházejí z vyhledávání ve studentských pracích a **nepovažujeme je za ověřená**. Pro PPBP zůstává naše σ = 0,144 m předpokladem.

## 5. Co by šlo přidat do aplikace (seřazeno podle přínosu pro přesnost / pracnosti)

„Přínos“ je odhad, nic jsme nezměřili na iPadu.

| # | Co | Pomůže přesnosti? | O kolik (**ODHAD**) | Pracnost | Realisticky dnes? |
| ---: | --- | --- | --- | --- | --- |
| 1 | **Třetí kalibrační bod mimo přímku + kontrola mimo přímku** (jen organizace v terénu, žádný kód) | Ano, odstraní neviditelnou chybu kolmo na přímku | Kontrolní chyba v hotspotech z ~0,4 až 1 m k ~0,2 až 0,5 m; hlavně ji **uvidíme** | 20 až 30 min v terénu | **Ano** |
| 2 | **Protokol „čerstvě a rychle“**: všechny kalibrační body do 3 až 5 min, chůze < 150 m, na konci překlepnout první bod a ověřit posun | Ano, odstraňuje 4 až 10 % „starou“ základnu | Z metrů na ~0,1 až 0,3 m rozdílu vzdáleností (data: 0,13 m čerstvě) | 0 (postup) | **Ano** |
| 3 | **Varování a blokace kolineárních bodů**: dva kalibrační body + kontrolní na přímce → žlutá karta; 3+ kolineární → nepřijmout bez potvrzení | Nepřímo (zabrání falešnému „dobré“) | Přesnost sama se nezlepší | 1 až 3 h + testy (`CalibrationGeometryQuality`, `FieldModel`) | Ano, pokud zbude čas |
| 4 | **Leave-one-out v panelu** (už se počítá, jde jen do diagnostiky) | Ano (odhalí špatné klepnutí) | Zachytí chyby > ~0,5 m u 3 bodů | 1 až 2 h | Ano |
| 5 | **Průměrování více klepnutí na bod** (dnes nové klepnutí starý vzorek nahradí) | Ano, zacílení 0,1 až 0,7 m | Chyba klepnutí ÷ √N, N = 3 až 4: 0,3 → ~0,15 m | 3 až 4 h + testy | Pravděpodobně ne dnes |
| 6 | **Elipsa chyby v AR** z kovariance filtru (`positionSigma(atMap:)` už existuje) | Neřeší chybu, ukáže ji | – | ~1 den | Ne |
| 7 | **Detekce skoku AR světa** a výzva k překlepnutí po relokalizaci | Ano | Odstraní metrové skoky | ~1 den | Ne |
| 8 | **ARKit geotracking** | Neznámé (Praha neověřena) | – | 1 až 2 dny | Ne |
| 9 | **Magnetická deklinace** | Kompas je beztak nepoužitelný (medián 29°) | zanedbatelné | – | Už řešeno přes `trueHeading` |
| 10 | **LiDAR raycast místo roviny** | Už v aplikaci (`capture_depth_enabled`); data: σ záchytu 0,03 až 0,05 m místo 0,11 až 0,17 m | Zapnout vždy | – | Jen zkontrolovat přepínač |

## 6. Doporučení pro terén

### 6.1 Rozmístění bodů

Cíl: kalibrační body kolem hotspotů, ne v řadě. Plocha NTK (střed 456 384,3; 5 550 319,8) leží **uvnitř trojúhelníku 539 – 1055 – 702** (OVĚŘENO výpočtem).

| Role | Bod | Proč |
| --- | --- | --- |
| Kalibrace 1 | **539** (západ) | existuje |
| Kalibrace 2 | **1055** (jih) | existuje |
| Kalibrace 3 | **702** (východ, 134 m od 1055, úhel u 1055 = **102°**, u 539 50,6°, u 702 27,4°) | tvoří trojúhelník, plocha je uvnitř, `leaveOneOut` bude mít smysl |
| Kontrola A | **1054** (na prodloužení 539–1055) | testuje chybu kolmo na tuto přímku, už je v balíčku |
| Kontrola B | **701** (34 m za 702 na přímce 1055–702, 158 m od středu) | testuje druhý směr, přímka 1055–702 je od přímky 539–1055 odkloněna o 78° |

**Co by bylo třeba upravit v balíčku (OVĚŘENO v `scripts/make_ntk_package.py` a `synthetic/ntk_control_points.json`):** generátor dnes bere přesně jeden kontrolní bod a dva a více kalibračních, kontroluje jen vzdálenost od sebe ≥ 20 m a od středu ≤ 150 m (`MIN_SEPARATION_M`, `MAX_DISTANCE_M`), **kolinearitu nekontroluje**. 702 (126 m) projde, 701 (158 m) ne. Do balíčku se 702 přidá do pole `calibration` v `synthetic/ntk_control_points.json`; druhý kontrolní bod (701, id `CHECK-PPBP-729272-701`, σ 0,144) lze zatím jen doplnit ručně do `site.json` po sestavení. Zda aplikace unese bod bez výřezu ortofota a místopisu, jsme nezkoušeli (**NEOVĚŘENO**).

Pozor na cenu třetího bodu: 702 je 126 m od středu (mimo okruh, ve kterém aplikace body nabízí jako „nablízku“; ostatní body ale zůstávají dostupné), cesta tam a zpět je dlouhá (**ODHAD** přes 250 m). Aplikace starší vzorky odlehčuje: σ_aged = √(σ² + (0,02 · ušlé m)²), takže vzorek starý 130 m chůze má σ 2,6 m a skoro nic neváží. Z dat přitom vidíme obojí: v běhu 60BC sedělo 539↔1055 na 0,13 m po 92 m chůze, v jiných během se rozešlo o 4 až 9 m. **Třetí bod tedy pomůže jen tehdy, když se celý okruh obejde plynule, za světla a s dobrým sledováním** (bez `limited`). Pokud po třetím klepnutí reziduály nebo `leaveOneOut` přesáhnou ~0,5 m, okruh zopakujte, místo abyste je „schovali“ chůzí.

### 6.2 Kolik a v jakém pořadí

1. Reset kalibrace, počkat na normální sledování (viz `ar_tracking`: žádné `limited`).
2. Klepnout 539, 1055, 702 (každý bod LiDARem z ≤ 3 až 5 m, krok pomalu).
3. Pokud po třetím klepnutí karta ukáže „nesedí“, **překlepnout nejstarší bod**, ne ten poslední (data 2160: pořád se klepalo na čerstvý 1055, vinen byl starý 539).
4. Po přijetí překlepnout nejstarší bod (první): pokud se jeho poloha v AR posunula o víc než ~0,3 m, kalibraci dělejte znovu (posun se loguje jako `replaced_shift_m`).
5. Kontrolu A (1054) a B (701) změřit hned potom, **bez další chůze**.

### 6.3 Pomocný bod změřený pásmem (volitelně, kdyby 702 nešlo)

Pásmem 25 m (nebo laserovým dálkoměrem) vyměřte rovnostranný trojúhelník se stranou 24,9 m, jehož dvě strany tvoří 1055 a 1054. Třetí vrchol P leží asi 21,6 m od přímky (dvě možné polohy: v ODHADU asi 52 m nebo 69 m od středu plochy). Souřadnice P spočtěte průsečíkem kružnic. Pozor: P už není nezávislý na 1054 (odvozuje se z jeho katalogové polohy), takže ho nepoužívejte spolu s 1054 jako kontrolní dvojici. Skript `scripts/make_field_test_site.py` počítá obdobný rovnostranný trojúhelník (viz [pracovní postup](../workflow.md#5-import-do-ipadu)). Čekaná přesnost P je dobré řádově 5 až 10 cm plus chyba ČÚZK bodů (**ODHAD**).

### 6.4 Jak ověřit výsledek

- **Dvě kontroly mimo přímku kalibrace** (A, B) a **všechny po sobě bez chůze**. Za úspěch považujte oba pod 0,5 m, ne jen lepší z nich.
- U každé kontroly zapište i ušlou vzdálenost od kalibrace. Po 25 m chůze to bylo 0,4 až 1,0 m, ověřujte i na konci chůze po ploše.
- Do protokolu vždy uveďte: počet a rozmístění kalibračních bodů, základnu, `near_collinear`, `geometry_quality`, chybu A a B. Samotné „0,4 m“ bez geometrie nic nedokazuje.

## 7. Co zůstává neověřené

- Přesnost třídy PPBP z oficiálního zdroje (σ 0,144 m je předpoklad).
- Přiřazení σ 0,26 m ke kódu kvality 4 (oficiálně potvrzeno jen kód 3 = 0,14 m, kód 8 = 1,0 m, kódy 4 až 7 mezi nimi).
- Dostupnost Apple geotrackingu v Praze (rozhodne `checkAvailability(at:)` na zařízení).
- Rychlost registrace u CZEPOS a cena.
- Příčina skoku AR světa o 3,4 m (relokalizace, nebo klepnutí vedle).
- Rozklad chyby „podél / kolmo“ je naše rekonstrukce vážené kalibrace ze senzorového záznamu, shodla se na 0,40 m, u druhého běhu je rozdíl 0,1 m.
- Jakékoli tvrzení o přesnosti AR na iPadu nad rámec diagnostik z 5. 12. 2026: nic z tohoto dokumentu jsme nezkoušeli na zařízení.
- Testy: kód se nezměnil. Přesto jsme na Macu spustili `swift test --package-path app/HotspotCore` (63 testů, prošly) a `swift test --package-path app/HotspotAR/Support` (141 a 20 testů, prošly). Tím je ověřeno jen sestavení a logika, ne chování na iPadu.

## Související dokumenty

- [Terénní test před NTK](../ntk-test.md): body, souřadnice, naměřená chyba 0,40 m.
- [Body dostupné všude](notes/orientace-bez-vstupu/body-dostupne-vsude.md): přehled zdrojů bodů pro celou ČR.
- [Geolokované AR a přesnost](geolokovane-ar-presnost.md), [orientace iPadu bez vstupu](orientace-ipadu-bez-vstupu.md), [fúze GPS a ARKitu](fuze-polohy-gps-arkit.md).
- [README aplikace HotspotAR](../../app/HotspotAR/README.md): popis kalibrace, kontroly a diagnostiky.
