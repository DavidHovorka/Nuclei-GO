# Průběžné zpřesňování polohy: GPS, ARKit, kompas a kontrolní body

Dokument navazuje na návrh a experimenty z větve `docs/gps-fusion-strategy` a porovnává je s implementací [`HotspotCore`](../../app/HotspotCore/README.md) a [Nuclei GO](../../app/HotspotAR/README.md). Doplňuje [rešerši kalibrace z okraje](README.md); přesná API, znaménka a výchozí konstanty jsou v dokumentaci jádra.

**Simulace není měřením iPadu.** Parametry GPS, kompasu, driftu a dostupnosti zdí jsou předpoklady. Skripty používají vlastní Python filtr, který se liší od implementace ve Swiftu. Výsledky proto neověřují přesnost aplikace, pořadí metod na skutečném zařízení ani spolehlivost zobrazené rezervy. Původní tabulky s odhady přesnosti nejsou výsledky aktuální aplikace.

## Co je implementované a co je návrh

| Oblast | Stav v aplikaci |
|---|---|
| GPS, relativní pohyb z ARKitu, pravý azimut | Implementované vstupy filtru; konvergence UTM se počítá pro aktuální lokalitu |
| Známé zemní body a vzdálené cíle | Implementovaná kalibrace; dva různé body umožní vážený rigidní fit v měřítku 1:1 |
| Odhad nejistoty a vyhlazení obrazu | Implementované; nezávislá fyzická přesnost z nich neplyne |
| Záznam a offline přehrávání | Implementované; záznam obsahuje polohu a kontext lokality |
| Zem pod uživatelem | Lokální horizontální raycast; nejde o DMR celé lokality |
| Zdi vůči půdorysům, DMR 5G, ortofoto | Návrhy dalšího vývoje; Python experiment se zdmi není funkcí aplikace |
| Ruční posun/otočení, RTK, VPS, uložená `ARWorldMap` | Možná rozšíření; aktuální aplikace je neposkytuje |
| Přesnost na fyzickém iPadu | Dosud neověřená |

## Proč fúze pomáhá a kde má mez

GPS poskytuje hrubou absolutní polohu, kompas hrubý směr a ARKit relativní pohyb v lokálním světě. Kontrolní bod propojuje lokální svět s mapou. LiDAR sám globální souřadnice neurčí. Akcelerometr samostatně neintegrujeme, protože jeho data už využívá vizuálně-inerciální odhad ARKitu.

Pomalá chyba GPS není nezávislý šum jednotlivých vzorků. Pokud zařízení několik minut hlásí souřadnice posunuté stejným směrem, další měření tuto chybu sama neodhalí. Geometrie trasy může zpřesnit natočení, ale bez nezávislé reference nezaručí přesný absolutní posun. Dlouhé stání ani průměrování proto nenahrazují známé body.

Vzdálený cíl zpřesňuje hlavně azimut, ale výsledek závisí také na nejistotě stanoviště a zaměření. Oprava azimutu sama neodstraní chybu posunu. I při malých reziduích může krátká základna mezi kalibračními body způsobit velkou chybu na vzdáleném okraji mapy.

## Model filtru a skutečné vstupy

Swift `GeoAlignFilter` drží stav `[theta, cE, cN, bE, bN, beta]`:

- `theta`: rotace lokální AR soustavy vůči mřížce mapy;
- `cE`, `cN`: odhad polohy uživatele v mapě;
- `bE`, `bN`: pomalá chyba GPS;
- `beta`: systematická chyba převedeného úhlu kompasu.

Poloha je parametrizovaná vzhledem k uživateli, aby oprava natočení zbytečně neposouvala mapu pod jeho nohama. Predikce otáčí relativní posun ARKitu do mapy. GPS měří `c+b`; kompas měří `theta+beta`. Bias GPS modeluje Gauss-Markovův proces s výchozími hodnotami `sigB=4 m` a `tauB=300 s`. Na našem hardwaru změřené nejsou.

`horizontalAccuracy` není doložená směrodatná odchylka pro každou osu. Jádro ji používá jako efektivní odhad šumu, který je třeba ověřit venku. GPS i kompas mají inovační brány: osm platných odlehlých měření se odmítne, deváté projde bez inovační brány. Dlouhá magnetická anomálie tak může ovlivnit i kalibrovaný filtr. Kompas se po kalibraci doslova nevypíná.

ARKit používá `.gravity`, ne průběžné přetáčení světa přes `.gravityAndHeading`. Souřadnice jádra jsou `q=(AR.x,-AR.z)` a sever mřížky UTM se liší od zeměpisného severu. Znaménka azimutu a konvergence vysvětluje [dokumentace os](../../app/HotspotCore/README.md#osy-úhly-a-kompas). Milimetrová shoda projekce s PROJ neznamená milimetrovou přesnost GPS. Aplikace neřeší rozdíl mezi realizacemi WGS84/ITRF a ETRS89.

`CLHeading` musí odpovídat stejnému fyzickému směru jako yaw kamery. Aktuální `LocationController` nastavuje `.portrait`. Ještě je třeba ověřit správnost v landscape, při otáčení displeje a při velkém náklonu. Při výrazném náklonu nemusí směr kamery odpovídat vodorovnému směru; záznam pak může obsahovat `arPose.yaw=null`.

## Čas, ztráta sledování a reset

`ARFrame.timestamp` používá sekundy od startu systému. GPS a heading přicházejí s `Date`; aplikace je převádí na stejnou časovou základnu. Při zpracování GPS požaduje blízkou AR pózu do 1 s, u kompasu do 0,5 s. Tolerance až 3 s při ukládání opožděných senzorových událostí neznamená, že se takto staré GPS automaticky použije ve filtru.

Je potřeba rozlišovat následující situace:

1. Při omezeném nebo ztraceném sledování se překryv skryje. Nejde o platné měření nulového pohybu.
2. Reset AR sezení zahodí staré AR kontrolní dvojice a otevře nejistotu směru. Jádro uchová odhad mapové polohy a biasů, ale čeká na nový směr. Starou a novou AR pozici nelze odečíst jako běžný posun.
3. `Live / restart` a nový záznam senzorů v aplikaci nejprve vytvoří nový filtr. V těchto případech se předchozí kalibrace neuchovává.

Oprava `SensorControllers` odmítá snímky starší než okamžik resetu a snímky doručené po pozastavení. Obnovení po přerušení respektuje aktivitu aplikace a režim přehrávání. To jsou kontroly životního cyklu, nikoli důkaz fyzické přesnosti obnoveného zarovnání. Po návratu vždy ověřit nezávislý bod; nespoléhat na tvrzení, že jeden bod nebo věž vždy obnoví celou kalibraci.

## Nejistota v místě hranice a vyhlazení

Poloha uživatele a úhel mohou být korelované. Původní zjednodušený vzorec `sqrt(sigmaPos^2 + (d*sigmaTheta)^2)` tyto členy vynechává a nemá se přenášet jako bezpečnostní mez aplikace.

`GeoAlignFilter.positionSigma(atMap:)` přenáší celý blok kovariance `[theta,cE,cN]` na konkrétní mapový bod. Pro rozdíl `dx,dy` vůči uživateli má linearizace tvar:

```text
J = [[-dy, 1, 0],
     [ dx, 0, 1]]
C = J * P_theta_c * transpose(J)
sigma = sqrt(largest_eigenvalue(C))
```

Aktuální `OverlayGeometry` používá největší hodnotu `2*sigma + lag` přes vrcholy hranic vrstev. `lag` je rozdíl vykresleného a odhadnutého umístění při vyhlazování. Pomocné API `SafetyMargin.radius` bez celé kovariance používá konzervativnější součet `k*(sigmaPos+d*sigmaTheta)`.

Ani jedna hodnota není zaručený kvantil chyby skutečné hranice. Nezahrnuje všechny chyby podkladové mapy, terénu, zaměření ani selhání trackingu. Samotné zvýšení `k` neověřený model nekalibruje. Dozimetr a nezávislá kontrola v terénu zůstávají nutné.

Vyhlazení mění pouze obraz. Swift `RenderSmoother` používá časovou konstantu 1,5 s, mez opravy polohy 2,5 m/s a úhlu 1°/s. Při velké translační korekci aplikace překryv skryje, dokud se nedorovná. Nemá se tvrdit, že zdánlivě klidná mapa má malou skutečnou chybu.

## Reprodukovatelné experimenty

[Simulační nástroje](sim-fuze-polohy/README.md) porovnávají jednorázové ukotvení, průběžné přeukotvení na GPS, filtraci, vážený fit trasy, EKF, kontrolní body a hypotetická měření zdí. Samostatné experimenty zkoušejí drift po kalibraci, dosah zdí a kompromis mezi chybou a cukáním obrazu.

Používají pouze umělé metrické souřadnice a pevná semínka. Nečtou dataset v `assignment/`, záznamy zařízení ani síťové služby. Generované obrázky a tabulky patří do ignorovaného `synthetic/output/` nebo do dočasné složky. Parametry a počet běhů jsou součástí výstupní tabulky. Jeden běh je pouze ověření spuštění, ne statistický závěr.

Zvlášť měnit korelační čas a velikost biasu GPS, úhlový drift VIO, rozestup kontrolních bodů a dostupnost zdí. Výchozí dosah zdí 25 m je hypotetický scénář, nikoli vlastnost LiDARu iPadu. Výsledky musí být porovnány i se scénářem bez zdí v dosahu.

## Ověření venku a ladění podle záznamu

Na bezpečném testovacím místě předem vybrat několik bodů se známou polohou. Alespoň jeden nepoužít pro kalibraci. U bodů zaznamenat původ a nejistotu mapových souřadnic; malý rozptyl opakovaného raycastu sám nezaručuje přesnost bodu.

1. **Stání přibližně 10 min:** sledovat pomalý posun GPS, azimut a stav trackingu. Nesnižovat odhad chyby automaticky jako `1/sqrt(N)`.
2. **Chůze přibližně 15 min:** kalibrovat dva prostorově oddělené body, kontrolovat vynechaný bod a vracet se na něj po delší trase. Opakovat s jiným směrem chůze.
3. **Magnetická anomálie přibližně 5 min:** v bezpečné vzdálenosti od kovového objektu sledovat vliv kompasu na již kalibrovaný odhad.
4. **Reset a životní cyklus:** ověřit přerušení kamery, návrat z pozadí, změnu orientace, `Live / restart` a spuštění záznamu. Po každém kroku znovu zkontrolovat vynechaný bod a viditelnost překryvu.
5. **Opakované běhy:** vyhodnotit medián, RMS, 95. percentil, maximum a podíl selhání na nezávislých bodech. Rezidua bodů použitých pro fit nevydávat za nezávislou přesnost.

Z rozdílu GPS vůči zarovnané AR trajektorii lze odhadovat korelaci a hledat odlehlé úseky, ale ARKit není nezávislá pravda. Jeho drift se s chybou GPS směšuje. Z jediného fitu proto nevydávat přesný odhad `sigB`, `tauB` ani kalibrované statistické pokrytí nejistoty.

Záznam se spouští výslovně tlačítkem `Record sensors`. Obsahuje přesnou GPS, kontrolní body a kontext mapy; i místní souřadnice a identifikátory mohou být citlivé. Ponechat ho lokálně, neposílat do telemetrie a nepřidávat do Gitu ani jako CI fixture. Pro automatické testy používat syntetické události. Export do sdílené nebo cloudové složky může data synchronizovat mimo zařízení.

## Co má smysl ověřit před další implementací

- Registraci paprsku, heading a orientace displeje v portrait i landscape.
- Obnovení směru a polohy po změně AR soustavy, bez zdánlivého potvrzení starou kalibrací.
- Vztah mezi zobrazenou nejistotou a chybou na vynechaných bodech během chůze.
- Teprve podle těchto výsledků parametry filtru a případný přínos dalších absolutních referencí.
- DMR, půdorysy budov, RTK nebo VPS hodnotit samostatně podle dostupnosti, licence, soukromí a skutečného přínosu na místě. Nejsou podmínkou spuštění nynější lokální aplikace.
