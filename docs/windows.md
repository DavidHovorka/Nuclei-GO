# Energetická okna radionuklidů

Okna jsou v [`config.yaml`](../config.yaml) v sekci `nuclides`. Každé okno má rozsah píku `peak` a dvě postranní pásma `left` a `right` (vše v keV). Čistý počet impulzů je součet kanálů v píku minus kontinuum, které se lineárně interpoluje mezi středy postranních pásem a přepočte na počet kanálů píku. Použijí se jen kanály, které leží v rozsahu celé. Okna jednoho radionuklidu se sčítají. Výpočet je v [`hotspots/spectra.py`](../hotspots/spectra.py).

## Nejistota

Každý odhad je pevná lineární kombinace počtů v kanálech, `net = Σ w_c N_c`. Jeho rozptyl je `q · Σ w_c² N_c`, kde `q` je kvantum počtů. Všechny počty v poskytnutých datech jsou násobky 6, takže `q = 6` a rozptyl je asi šestinásobek Poissonova. Pásmo sdílené dvěma okny (údolí mezi liniemi Co-60) se započítá jednou se součtem vah, takže je v nejistotě zahrnutá i kovariance. Ověření:

- Monte Carlo v testech (`tests/test_spectra.py`): pro `q = 1` i `q = 6` souhlasí předpovězená a empirická směrodatná odchylka na 3 %. Kdyby se sdílené pásmo bralo jako dvě nezávislá, výsledek by nesouhlasil.
- Na poskytnutých datech ve vzdáleném poli (body dál než 30 m od všech hotspotů): pro okna Co-60 je předpověď 0,684 cps a skutečný rozptyl bodů 0,695 cps.

## Jak jsme okna vybírali

Kandidátní okna jsme porovnávali na poskytnutých datech a na syntetických datasetech z generátoru `synthgen` (scénáře `background_only`, `cs_only` a `co_only`, mřížka 101 × 101 bodů, 180 s na bod). Generátor používá spektra naučená z poskytnutých dat, takže má stejné pozadí i stejné tvary spekter Cs-137 a Co-60, ale známou pravdu. Sledovali jsme:

- **posun:** průměrná čistá četnost ve scénáři jen s přírodním pozadím (správně je 0),
- **šum:** směrodatná odchylka čisté četnosti jednoho bodu ve stejném scénáři,
- **signál:** čistá četnost do 2 m od zdroje (Co-60 se silou 1,5 ve scénáři `co_only`, Cs-137 ve scénáři `cs_only`) po odečtení posunu,
- **přeslech:** čistá četnost v okně jednoho radionuklidu u zdroje jiného radionuklidu (radionuklid tam není),
- **účinnost:** pro Co-57 a Ir-192, které generátor neumí, podíl impulzů vložené gaussovské linie (FWHM podle `spectrum.fwhm_662_rel`), který okno zachytí.

Postranní pásma jsme se snažili umístit mimo linie přírodního pozadí (Tl-208 583 keV, Bi-214 609, 1120 a 1238 keV, Pb-214 295 a 352 keV, K-40 1461 keV) a mimo Comptonovu hranu a kontinuum samotného radionuklidu. V simulovaném pozadí je výrazná jen linie K-40 (čistá četnost 1,5 cps na bod); linie Tl-208 583 keV a Bi-214 609 keV mají jen 0,12 a 0,24 cps a Pb-214 352 keV 0,34 cps. Na skutečné lokalitě s více thoriem nebo radonem mohou být silnější, proto se jim okna vyhýbají, i když to na těchto datech skoro nic nemění.

Všechny četnosti jsou v cps na jeden bod mřížky (180 s).

## Co-60

| Okna | posun | šum | signál u Co-60 | přeslech u Cs-137 | účinnost na reálném spektru |
| --- | ---: | ---: | ---: | ---: | ---: |
| jedno společné okno 1113–1398, pásma 990–1050 a 1560–1650 | −0,08 | 0,64 | 16,0 | +0,18 | 0,84 |
| dvě okna, pravé pásmo 1395–1425 (na úbočí K-40) | −0,36 | 0,63 | 17,7 | +0,28 | 0,93 |
| **dvě okna, pravé pásmo 1527–1587 (zvoleno)** | **−0,11** | **0,68** | **17,4** | **+0,22** | **0,93** |

Zvolená okna: 1173 keV s píkem 1110–1236 a pásmy 1059–1110 a 1239–1269, 1332 keV s píkem 1269–1395 a pásmy 1239–1269 a 1527–1587. Účinnost na reálném spektru je podíl čisté četnosti a plochy obou píků z gaussovského fitu rozdílového spektra (střed lokality minus vzdálené pole).

- Levé pásmo společného okna (990–1050 keV) leží na Comptonově kontinuu samotného Co-60 (pod Comptonovou hranou linie 1332 keV v 1118 keV). Okno pak bere část signálu jako pozadí a podhodnocuje čistou četnost: zachytí 84 % plochy píků, oddělená okna 93 %. Poměr signálu a šumu je u obou variant prakticky stejný (25,2 a 25,6), ale oddělená okna dávají správnější četnost a umožní kontrolovat obě linie zvlášť.
- Pravé pásmo těsně za linií 1332 keV (1395–1425) zasahuje do úbočí K-40 1461 keV a dá na čistém pozadí posun −0,36 cps, tedy víc než polovinu šumu jednoho bodu. Pásmo za K-40 (1527–1587) posun snižuje na −0,11 cps.
- Údolí 1239–1269 keV je sdílené oběma okny. Leží na slabé linii Bi-214 1238 keV, jiné místo mezi liniemi Co-60 ale není.
- U silných hotspotů Cs-137 dává okno Co-60 asi +0,2 cps, nejspíš součtovým píkem 662 + 662 = 1324 keV. U mnohem silnějšího Cs-137 v jiném datasetu to může vytvořit falešný slabý signál Co-60.

## Cs-137

| Okna | posun | šum | signál u Cs-137 | přeslech u Co-60 |
| --- | ---: | ---: | ---: | ---: |
| pík 615–711, pásma 564–600 a 723–759 | +0,02 | 0,61 | 4110 | −0,8 |
| **pík 615–711, pásma 510–546 a 729–765 (zvoleno)** | **+0,12** | **0,60** | **4084** | **−1,1** |

Pík Cs-137 je v datech posunutý na 667 keV (fit rozdílového spektra), proto je okno 615–711 keV (±1 FWHM) mírně asymetrické kolem 661,7 keV. Původní levé pásmo 564–600 keV leží přímo na Tl-208 583 keV a na náběhu Bi-214 609 keV. Zvolené pásmo 510–546 keV je nad rozmazanou Comptonovou hranou Cs-137 (477 keV) a pod oběma liniemi. Na těchto datech jsou obě varianty prakticky rovnocenné, protože linie pozadí jsou slabé. Pravé pásmo se linii Bi-212 727 keV a Bi-214 768 keV vyhnout nedá, 729–765 keV leží mezi nimi.

## Ir-192

| Okna | posun | šum | účinnost | přeslech u Cs-137 | v mezikruží 4–8 m kolem Cs-137 |
| --- | ---: | ---: | ---: | ---: | ---: |
| okna 285–333 a 450–486 dohromady | −1,28 | 0,96 | 0,74 | +28 | +12 |
| jen okno 450–486 (linie 468 keV) | −0,13 | 0,42 | 0,59 | +65 | +25 |
| **jen okno 285–333, pásma 255–282 a 336–363 (zvoleno)** | **−1,15** | **0,86** | **0,79** | **−37** | **−13** |

- Okno linie 468 keV leží na Comptonově hraně Cs-137 (477 keV). U hotspotu Cs-137 dává +65 cps bez jakéhokoli Ir-192, tedy stonásobek šumu. Kladný přeslech je nebezpečný, protože vypadá jako nález. Linie 468 keV proto zůstává v `lines_keV` jen kvůli popisu píků a okno nemá.
- Linie 296, 308 a 316 keV splývají (FWHM kolem 31 keV) do jednoho okna 285–333 keV. Pb-214 295 keV leží uvnitř a Pb-214 352 keV v pravém pásmu; posunout pravé pásmo za 352 keV (375–405) zhorší posun na −1,4 cps a přeslech na −71 cps.
- Přeslech Cs-137 je u zvoleného okna záporný (konvexní kontinuum Cs-137). Falešný nález Ir-192 tedy nevytvoří, ale může zakrýt slabý Ir-192 přímo v hotspotu Cs-137.
- Posun −1,15 cps na čistém pozadí je stálý (stejný v celé ploše), protože jde o zakřivení kontinua pozadí. Pro automatický verdikt je proto nutné porovnávat s typickou úrovní mapy, ne s nulou.

## Co-57

| Okna | posun | šum | účinnost | přeslech u Cs-137 | v mezikruží 4–8 m kolem Cs-137 |
| --- | ---: | ---: | ---: | ---: | ---: |
| pík 105–150, pásma 84–102 a 153–171 | +0,44 | 2,02 | 0,96 | +32 | +11 |
| **pík 108–147, pásma 93–105 a 159–177 (zvoleno)** | **+0,07** | **2,05** | **0,91** | **−0,1** | **−1,4** |

Rozptýlené záření Cs-137 tvoří pod 200 keV zakřivené kontinuum (zpětný rozptyl kolem 184 keV, rentgenové záření olova 75–87 keV). S původními pásmy dávalo okno Co-57 u hotspotu Cs-137 +32 cps, což by se dalo zaměnit za nález. Se zvolenými pásmy se zakřivení vyruší a přeslech je prakticky nulový, za cenu 7% ztráty poměru signálu a šumu (0,44 místo 0,47 na 1 cps linie). Levé pásmo končí nad rentgenovými liniemi olova a pravé před zpětným rozptylem.

## Omezení

- Okna jsou vyladěná na rozlišení 7 % při 662 keV a kalibraci 3 keV na kanál. Pro detektor s jiným rozlišením nebo kalibrací je potřeba je upravit.
- Přeslech je změřený na spektrech generátoru `synthgen`, která pocházejí z poskytnutých dat. Na skutečné lokalitě se tvar rozptýleného kontinua mění se stíněním a geometrií, takže přeslech nebude přesně nulový.
- Lineární kontinuum nevystihne zakřivení kontinua. Zbytkový posun (nejvíc −1,15 cps u Ir-192) je stejný v celé ploše a automatický verdikt s ním počítá tím, že porovnává s mediánem mapy.
- Okna samotná odstraní přeslech jen tam, kde je zakřivení kontinua podobné jako při jejich ladění. Zbytek odečítá **stripping** (`stripping` v `config.yaml`, modul `hotspots/stripping.py`): pro každé okno se na celé ploše robustně nafituje přeslech silných zdrojů s vyšší energií (lineární a kvadratický člen jejich čisté četnosti) a odečte se. V poskytnutých datech tím klesne posun okna Ir-192 v okolí hotspotů Cs-137 (10 až 25 m od středu) z −0,99 na −0,11 cps a okna Co-57 z −0,53 na −0,08 cps. Koeficienty jsou v `results/nuclides.json` (`details.stripping`). Zbylé tenké prstence na okraji disku Cs-137 se do obrysů nedostanou díky spektrálnímu potvrzení ostrůvků (`maps.confirm_islands`).
