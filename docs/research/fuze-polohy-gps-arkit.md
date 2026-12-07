# Průběžné zpřesňování polohy: GPS, ARKit, kompas a kontrolní body

Dokument porovnává návrh a experimenty z větve `docs/gps-fusion-strategy` s implementací [`HotspotCore`](../../app/HotspotCore/README.md) a [Nuclei GO](../../app/HotspotAR/README.md). Doplňuje [rešerši kalibrace z okraje](README.md); API, znaménka a výchozí konstanty popisuje dokumentace jádra.

**Simulace není měřením iPadu.** Parametry GPS, kompasu, driftu a dostupnosti zdí jsou předpoklady. Skripty používají vlastní Python filtr odlišný od Swift implementace, takže jejich výsledky neověřují přesnost aplikace, pořadí metod na zařízení ani spolehlivost zobrazené rezervy. Původní tabulky odhadů přesnosti nejsou výsledky aktuální aplikace.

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

GPS dává hrubou absolutní polohu, kompas směr a ARKit relativní pohyb. Kontrolní bod propojí lokální svět s mapou; LiDAR globální souřadnice neurčí. Akcelerometr neintegrujeme samostatně, protože jeho data využívá vizuálně-inerciální odhad ARKitu.

Pomalá chyba GPS není nezávislý šum vzorků: souřadnice posunuté několik minut stejným směrem další měření sama neodhalí. Geometrie trasy může zpřesnit natočení, ale bez nezávislé reference nezaručí absolutní posun. Dlouhé stání ani průměrování nenahradí známé body.

Vzdálený cíl zpřesňuje azimut, ale výsledek závisí i na nejistotě stanoviště a zaměření. Oprava azimutu neodstraní chybu posunu; krátká základna může způsobit velkou chybu na vzdáleném okraji i při malých reziduích.

## Model filtru a skutečné vstupy

Swift `GeoAlignFilter` drží stav `[theta, cE, cN, bE, bN, beta]`:

- `theta`: rotace lokální AR soustavy vůči mřížce mapy;
- `cE`, `cN`: odhad polohy uživatele v mapě;
- `bE`, `bN`: pomalá chyba GPS;
- `beta`: systematická chyba převedeného úhlu kompasu.

Poloha je vztažená k uživateli, aby oprava natočení neposouvala mapu pod jeho nohama. Predikce otáčí relativní posun ARKitu do mapy; GPS měří `c+b` a kompas `theta+beta`. Bias GPS modeluje Gauss-Markovův proces s výchozími `sigB=4 m` a `tauB=300 s`, na našem hardwaru nezměřenými.

`horizontalAccuracy` není doložená směrodatná odchylka každé osy. Jádro ji používá jako efektivní odhad šumu, který je nutné ověřit venku. GPS i kompas mají inovační brány: odmítnou osm platných odlehlých měření, deváté projde bez brány. Dlouhá magnetická anomálie tak může ovlivnit kalibrovaný filtr; kompas se po kalibraci doslova nevypíná.

ARKit používá `.gravity`, ne průběžné přetáčení světa přes `.gravityAndHeading`. Souřadnice jádra jsou `q=(AR.x,-AR.z)` a sever mřížky UTM se liší od zeměpisného severu. Znaménka azimutu a konvergence vysvětluje [dokumentace os](../../app/HotspotCore/README.md#osy-úhly-a-kompas). Milimetrová shoda projekce s PROJ neznamená milimetrovou přesnost GPS. Aplikace neřeší rozdíl mezi realizacemi WGS84/ITRF a ETRS89.

`CLHeading` musí odpovídat stejnému fyzickému směru jako yaw kamery. Aktuální `LocationController` nastavuje `.portrait`. Ještě je třeba ověřit správnost v landscape, při otáčení displeje a při velkém náklonu. Při výrazném náklonu nemusí směr kamery odpovídat vodorovnému směru; záznam pak může obsahovat `arPose.yaw=null`.

## Čas, ztráta sledování a reset

`ARFrame.timestamp` používá sekundy od startu systému. GPS a heading přicházejí s `Date`; aplikace je převádí na stejnou časovou základnu. Při zpracování GPS požaduje blízkou AR pózu do 1 s, u kompasu do 0,5 s. Tolerance až 3 s při ukládání opožděných senzorových událostí neznamená, že se takto staré GPS automaticky použije ve filtru.

Rozlišujte tyto situace:

1. Při omezeném nebo ztraceném sledování se překryv skryje. Nejde o platné měření nulového pohybu.
2. Reset AR sezení zahodí staré AR kontrolní dvojice a otevře nejistotu směru. Jádro uchová odhad mapové polohy a biasů, ale čeká na nový směr. Starou a novou AR pozici nelze odečíst jako běžný posun.
3. `Live / restart` a nový záznam senzorů v aplikaci nejprve vytvoří nový filtr. V těchto případech se předchozí kalibrace neuchovává.

Oprava `SensorControllers` odmítá snímky starší než reset i ty doručené po pozastavení. Obnovení respektuje aktivitu aplikace a režim přehrávání. Jde o kontroly životního cyklu, ne důkaz fyzické přesnosti zarovnání. Po návratu ověřte nezávislý bod; jeden bod ani věž nemusí obnovit celou kalibraci.

## Nejistota v místě hranice a vyhlazení

Poloha uživatele a úhel mohou být korelované. Zjednodušený vzorec `sqrt(sigmaPos^2 + (d*sigmaTheta)^2)` tuto korelaci vynechává, proto jej nelze použít jako bezpečnostní mez aplikace.

`GeoAlignFilter.positionSigma(atMap:)` přenáší celý blok kovariance `[theta,cE,cN]` na konkrétní mapový bod. Pro rozdíl `dx,dy` vůči uživateli má linearizace tvar:

```text
J = [[-dy, 1, 0],
     [ dx, 0, 1]]
C = J * P_theta_c * transpose(J)
sigma = sqrt(largest_eigenvalue(C))
```

Aktuální `OverlayGeometry` používá největší hodnotu `2*sigma + lag` přes vrcholy hranic vrstev. `lag` je rozdíl vykresleného a odhadnutého umístění při vyhlazování. Pomocné API `SafetyMargin.radius` bez celé kovariance používá konzervativnější součet `k*(sigmaPos+d*sigmaTheta)`.

Žádná hodnota není zaručeným kvantilem chyby skutečné hranice. Nezahrnuje všechny chyby mapy, terénu, zaměření ani selhání trackingu. Zvýšení `k` neověřený model nekalibruje. Dozimetr a nezávislá kontrola v terénu zůstávají nutné.

Vyhlazení mění pouze obraz. Swift `RenderSmoother` používá časovou konstantu 1,5 s, mez opravy polohy 2,5 m/s a úhlu 1°/s. Při velké translační korekci aplikace překryv skryje, dokud se nedorovná. Nemá se tvrdit, že zdánlivě klidná mapa má malou skutečnou chybu.

## Reprodukovatelné experimenty

[Simulační nástroje](sim-fuze-polohy/README.md) porovnávají jednorázové ukotvení, průběžné přeukotvení na GPS, filtraci, vážený fit trasy, EKF, kontrolní body a hypotetická měření zdí. Samostatné experimenty zkoušejí drift po kalibraci, dosah zdí a kompromis mezi chybou a cukáním obrazu.

Používají umělé metrické souřadnice a pevná semínka; nečtou dataset v `assignment/`, záznamy zařízení ani síť. Obrázky a tabulky ukládejte do ignorovaného `synthetic/output/` či dočasné složky. Výstupní tabulka uvádí parametry i počet běhů. Jeden běh ověřuje spuštění, ne statistický závěr.

Měňte korelační čas a velikost biasu GPS, úhlový drift VIO, rozestup bodů i dostupnost zdí. Dosah zdí 25 m je hypotetický, ne vlastnost LiDARu iPadu. Výsledky porovnejte i se scénářem bez dosažitelných zdí.

## Ověření venku a ladění podle záznamu

Na bezpečném místě předem vyberte známé body, z nichž alespoň jeden vynecháte při kalibraci. Zaznamenejte jejich původ i nejistotu souřadnic; malý rozptyl opakovaného raycastu sám přesnost bodu nezaručuje.

1. **Stání přibližně 10 min:** sledovat pomalý posun GPS, azimut a stav trackingu. Nesnižovat odhad chyby automaticky jako `1/sqrt(N)`.
2. **Chůze přibližně 15 min:** kalibrovat dva prostorově oddělené body, kontrolovat vynechaný bod a vracet se na něj po delší trase. Opakovat s jiným směrem chůze.
3. **Magnetická anomálie přibližně 5 min:** v bezpečné vzdálenosti od kovového objektu sledovat vliv kompasu na již kalibrovaný odhad.
4. **Reset a životní cyklus:** ověřit přerušení kamery, návrat z pozadí, změnu orientace, `Live / restart` a spuštění záznamu. Po každém kroku znovu zkontrolovat vynechaný bod a viditelnost překryvu.
5. **Opakované běhy:** vyhodnotit medián, RMS, 95. percentil, maximum a podíl selhání na nezávislých bodech. Rezidua bodů použitých pro fit nevydávat za nezávislou přesnost.

Rozdíl GPS a zarovnané AR trajektorie může ukázat korelaci a odlehlé úseky, ARKit ale není nezávislá pravda a jeho drift se směšuje s chybou GPS. Z jediného fitu proto neurčujte přesný `sigB`, `tauB` ani kalibrované statistické pokrytí nejistoty.

Záznam se spouští výslovně tlačítkem `Record sensors`. Obsahuje přesnou GPS, kontrolní body a kontext mapy; i místní souřadnice a identifikátory mohou být citlivé. Ponechat ho lokálně, neposílat do telemetrie a nepřidávat do Gitu ani jako CI fixture. Pro automatické testy používat syntetické události. Export do sdílené nebo cloudové složky může data synchronizovat mimo zařízení.

## Co má smysl ověřit před další implementací

- Registraci paprsku, heading a orientace displeje v portrait i landscape.
- Obnovení směru a polohy po změně AR soustavy, bez zdánlivého potvrzení starou kalibrací.
- Vztah mezi zobrazenou nejistotou a chybou na vynechaných bodech během chůze.
- Teprve podle těchto výsledků parametry filtru a případný přínos dalších absolutních referencí.
- DMR, půdorysy budov, RTK nebo VPS hodnotit samostatně podle dostupnosti, licence, soukromí a skutečného přínosu na místě. Nejsou podmínkou spuštění nynější lokální aplikace.
