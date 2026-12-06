# Dvě videa pro porotu: scénář a seznam záběrů

Scénář k [issue #7](https://github.com/DavidHovorka/strazci-mesicniho-svitu/issues/7) určuje, co natočit. Samotný návod není důkaz terénního ověření; tím budou až skutečné záznamy. Podle [zadání úlohy 4](../assignment/ASSIGNMENT.md#jak-hodnotíme) je úroveň 4 za **5 bodů** a úroveň 5 za **25 bodů**.

První video má prokázat 3D výsledky nad terénem a ortofotem na správném místě. Druhé má ukázat umístění a orientaci v terénu, stabilitu při chůzi, dostupnost vrstev a použitelnost.

Natočte dvě samostatná videa na šířku, ideálně 1080p při 30 fps: **stolní model asi 2 minuty**, **AR v terénu asi 5 minut**. Uvedené časy jsou délky záběrů; přesuny se do nich nepočítají. Každý výsledek nechte několik sekund čitelný. Záznam kalibrace, nezávislé kontroly a úseku chůze ponechte souvislý; střih mezi stanovišti označte.

Druhá kamera může přidat detail fyzické značky a celkový pohled na operátora, ale hlavním důkazem je čitelná obrazovka iPadu.

## Rozdělení zbývajících 90 minut

| Čas od začátku | Práce |
| --- | --- |
| 0 až 15 min | Jeden člověk připraví a zkusí 3D soubor, druhý nabije a připraví iPad, třetí najde skutečné značky a projde trasu. |
| 15 až 30 min | Natočte stolní video a zkontrolujte jeho přehrání. U NTK dokončete zkoušku importu, světla a zaměření. |
| 30 až 65 min | Natočte terénní video podle záběrů A1 až A12. Nejdřív zajistěte import, dva body, nezávislou kontrolu a chůzi. |
| 65 až 80 min | Opakujte jen nečitelné či chybějící záběry, vystřihněte osobní údaje a přidejte krátké titulky. |
| 80 až 90 min | Exportujte, nahrajte, ověřte přístup k odkazům bez přihlášení a doplňte odkazy do README a `demo/`. |

## Kontrola před záznamem: přesně 10 bodů

1. **Nabitý iPad:** iPad Pro Cellular s LiDARem, iPadOS 18+, alespoň 80 % baterie, volné místo pro video, powerbanka a kabel po ruce.
2. **Baterka:** v šeru osvětlete texturovanou dlažbu a skutečnou značku. LiDAR měří hloubku bez světla, ale sledování kamerou potřebuje viditelné detaily. Očistěte kameru i LiDAR.
3. **Správné sestavení:** lokálně ověřte verzi a build v události `app_launch` v `Documents/Diagnostics` a commit v `Documents/BUILD.txt`. Aktuální dokumentace aplikace uvádí 0.1.28 (2); rozhoduje skutečně nainstalovaná verze a přítomnost požadovaných tlačítek. Do videa připravte pouze oříznutý údaj verze, buildu a commitu, ne celý diagnostický soubor.
4. **LiDAR zapnutý:** v **Ovládání → Body** zkontrolujte **LiDAR při zaměření (do 5 m)**. Volba je zapamatovaná, nespoléhejte na výchozí nastavení. V simulátoru LiDAR ani terénní test nenahradíte.
5. **Lokalita importovaná:** předem zkušebně načtěte celou správnou složku, ověřte vrstvy, PNG a body 1055, 539, CHECK-1054. Pro NTK musí zůstat viditelné označení syntetických dat. Ostrý import zopakujte v záběru A2.
6. **Poloha a kamera povolené:** povolte kameru a přesnou polohu, na volném nebi nechte doběhnout přibližně 20 s přípravy GPS. Pomalu prohlédněte dlažbu a vyčkejte na normální sledování. GPS a kompas samy nezaručují přesné zarovnání.
7. **Nahrávání obrazovky zapnuté:** proveďte a přehrajte desetisekundovou zkoušku obrazu i komentáře, zapněte mikrofon nebo použijte samostatný zvuk. **Záznam senzorů** v aplikaci není video obrazovky; je jen volitelný soukromý podklad pro vyhodnocení.
8. **Žádní kolemjdoucí ani obličeje:** vyberte klidnou trasu na veřejném předprostoru. Kameru držte na dlažbě a značkách, osoby bez souhlasu vynechte nebo rozmažte i v zastaveném snímku pro míření.
9. **Žádná osobní data na obrazovce:** zapněte režim Soustředění, zavřete soukromé karty a náhledy souborů, skryjte Apple účet, oznámení, domácí polohu i identifikátory zařízení. Syrové diagnostiky a senzorové soubory neukazujte ani nezveřejňujte.
10. **Trasa a záloha připravené:** ověřte fyzickou totožnost všech tří značek podle místopisu, dostupnost bezpečné pěší trasy, připravený offline HTML soubor a rozbalený balíček v Souborech. Určete operátora, komentátora a člověka sledujícího okolí.

## Video 1: stolní 3D model, úroveň 4

### Příprava a otevření

Použijte připravené prostředí podle [README](../README.md#spuštění-analýzy). Z kořene repozitáře vytvořte výstup:

```bash
.venv/bin/python -m hotspots --config config.yaml --steps view3d export
```

Generování potřebuje síť pro podklady ČÚZK. Zkontrolujte, že nevznikl fallback bez DEM nebo ortofota. Otevřete **vygenerovaný `results/view3d/index.html`** přes nabídku prohlížeče Otevřít soubor, případně na Macu:

```bash
open results/view3d/index.html
```

Neotvírejte zdrojovou šablonu `hotspots/view3d.html`. Výstup sestavují `hotspots/view3d.py`, `hotspots/view3d.js` a šablona; při `view3d.library: inline` má HTML data i Three.js uvnitř a nepotřebuje server ani internet při přehrávání. Po změně vstupů jej vygenerujte znovu. [Podrobný návod](../README.md#3d-stolní-prohlížeč-úroveň-4) vysvětluje i omezení.


#### S1, 10 s: otevření

Otevřete připravené HTML. Celá lokalita, ortofoto, měřicí plocha, názvy vrstev a uvedení zdrojů.

> „Toto je stolní 3D model výsledků poskytnutého simulovaného průzkumu na Letné. Otevíráme jeden přenositelný HTML soubor.“

**Při potížích:** Když soubor chybí, vygenerujte jej před natáčením. Při chybě WebGL použijte aktuální desktopový prohlížeč s hardwarovou akcelerací. Screenshot nenahrazuje video.


#### S2, 15 s: terén a poloha

Ve **Volném prohlížení** zapněte **Ortofoto**, **Terén → Reliéf**, tažením pomalu otočte model do šikmého pohledu a krátce shora (`P`). Zachovejte čitelný rozsah lokality.

> „Výsledky leží ve svých původních souřadnicích nad ortofotem a modelem terénu ČÚZK. Terén je podklad, výška radiační plochy vyjadřuje jinou veličinu.“

**Při potížích:** Při trhání zkuste `?mode=explore&lite=1`, zavřete jiné aplikace. Bez skutečného DEM či ortofota přiznejte chybějící podklad a před finálním záznamem jej opravte; rovina sama nesplní ukázku nad terénem a ortofotem.


#### S3, 20 s: dávka a izolinie

Zvolte **Dávkový příkon**, zapněte **3D plocha**, **Izolinie**, **Hotspoty**. Ukažte legendu v µSv/h a kliknutím přibližte jeden hotspot.

> „Barevná plocha ukazuje dávkový příkon, její výška je v logaritmickém měřítku. Izolinie na zemi vymezují dosažené úrovně; hodnoty čteme z legendy a popisků.“

**Při potížích:** Při zakrytém popisku oddalte kameru nebo vraťte pohled `R`. Když některá úroveň chybí, ukažte skutečný stav, nevymýšlejte dosažení 100 µSv/h.


#### S4, 25 s: zásobník nuklidových vrstev

Ve stejném pohledu postupně přepněte vrstvy jednotlivých nuklidů. U každé ponechte čitelný název, stav detekce a legendu v imp/s. Případný **NEDETEKOVÁN** ukažte také.

> „Ze stejného zásobníku dat přepínáme jednotlivé radionuklidy a porovnáváme polohy hotspotů. Tady jsou čisté četnosti, nikoli dávkový příkon. Nedetekovaný nuklid je výsledek analýzy, ne porucha.“

**Při potížích:** Prohlížeč ukazuje veličiny jednotlivě, nevytvářejte slib současně naskládaných ploch. Pokud jsou panely skryté, vraťte je `H`; vrstvy lze zvolit i klávesami `1–9`.


#### S5, 20 s: přepnutí terénu

Při stejné veličině přepněte **Terén → Rovina → Reliéf**. Samostatně vypněte a zapněte **3D plocha**. Legenda musí zůstat v záběru.

> „Přepnutí terénu mění podklad, nikoli naměřené hodnoty. Přepínač 3D plochy zvlášť mění výškové zobrazení dat. Případné zvýraznění reliéfu je jen způsob zobrazení.“

**Při potížích:** Je-li Reliéf zakázaný, chybí platný DEM. Použijte předem ověřené HTML s DEM; nevydávejte radiační špičky za převýšení terénu.


#### S6, 30 s: komentovaná prohlídka

Přepněte **Komentovaná prohlídka**. Ukažte postupně kapitoly Lokalita, Dávka, Izolinie, Nuklidy, Shrnutí, šipkou nebo `1–5` lze přejít dál. Ponechte viditelné titulky.

> „Automatická prohlídka shrnuje lokalitu, dávku, izolinie a přiřazení nuklidů k hotspotům. Stejný prohlížeč čte nová exportovaná data bez změny svého kódu.“

**Při potížích:** Mezerník pozastaví prohlídku. Při problému použijte `?mode=story` bez parametru `t`; `t` zafixuje okamžik a není běžné přehrávání. Případný střih kapitol označte.


Celkem **120 sekund**. Panely skrývejte pomocí `H` jen pro krátký čistý pohled, nikoli při dokazování legendy a přepínačů. Stolní prohlížeč je samostatná webová ukázka, nikoli tabletop režim iPad aplikace.

## Video 2: Nuclei GO v terénu, úroveň 5

### Volba dat a místa

**Nejrychlejší trasa u NTK:** použijte `NTK-SYNTHETIC-DATA` na předprostoru u vchodu NTK 1, strana k parku. Celý offline balíček připravíte podle [návodu NTK](ntk-test.md#5-balíček-dat-pro-ipad); příkaz z kořene repozitáře je:

```bash
.venv/bin/python -m scripts.make_ntk_package --out synthetic/output/ntk-forecourt
```

Výstupní adresář musí být nový nebo prázdný. Přeneste `synthetic/output/ntk-forecourt/ipad/NTK-SYNTHETIC-DATA` celý, případně ZIP rozbalte v Souborech. Potřebujete `manifest.json`, `site.json`, `maps/` i ostatní odkazované soubory. **Radiace je vymyšlená, skutečné jsou souřadnice a fyzické značky ČÚZK.** Značka `TEST` je jen zobrazovací pomůcka, není kalibrační bod.

**Poskytnutá Letná:** na původním místě importujte celou složku `results/` podle [README aplikace](../app/HotspotAR/README.md#import-dat-bez-nového-sestavení). Ukažte také dávkový PNG rastr vytvořený z GeoTIFFu: aplikace samotný GeoTIFF přímo nevykresluje. Letnou lze v krátkém samostatném záběru importovat jako důkaz čtení dodaných výsledků, potom přejít k NTK a znovu kalibrovat. Import Letné u NTK sám o sobě nedokazuje správné umístění v terénu.

Chcete-li předvést poskytnutá data jinde, použijte [zdokumentovaný rigidní přesun](../README.md#test-v-terénu-mimo-skutečnou-lokalitu) bez změny měřítka a transformaci uveďte v konfiguraci. Nezaměňujte tento test s přímým importem NTK. **U balíčku NTK nepoužívejte Přesunout lokalitu sem** (ve starších návodech Place site here), posunul by i skutečné body. Dále uvedené body 1055, 539 a 1054 patří k trase NTK.

### Seznam záběrů


#### A1, 10 s: místo a verze

Široký pohled na prázdný předprostor, krátký bezpečný údaj verze/build/commit ověřený v diagnostice, pak živá kamera aplikace.

> „Jsme před NTK a používáme Nuclei GO na iPadu Pro s LiDARem. Záření je syntetické; body ČÚZK jsou skutečné. Toto je sestavení použité v testu.“

**Při potížích:** Celou diagnostiku neotvírejte ve videu. Použijte titulek obsahující pouze ověřenou verzi, build a commit. Chybí-li nové funkce, nejdřív ověřte instalaci.


#### A2, 20 s: import

**Ovládání → Data a nastavení → Import → Analysis results folder / manifest**; vyberte celou složku `NTK-SYNTHETIC-DATA`. Ukažte syntetické označení, seznam vrstev a karty Survey mark A, Survey mark B, Check point 1.

> „Načítáme výsledky jako obyčejné soubory bez překompilování aplikace. Balíček obsahuje lokalitu, dávkovou mapu, izolinie a radionuklidy.“

**Při potížích:** Při problému s oprávněním vyberte složku místo samotného manifestu. Rozbalte ZIP a ověřte PNG i `maps/`. Změna lokality vyžaduje novou kalibraci; nechte ji až po importu.


#### A3, 15 s: GPS, kompas a LiDAR

**Mapa** ukáže veřejnou lokalitu a polohu iPadu, **Close** vrátí kameru. V **Body** ukažte zapnuté **LiDAR při zaměření (do 5 m)** a normální živý obraz.

> „GPS a kompas dávají počáteční orientaci. Pro přesné umístění použijeme známé body a kamerové zaměření s LiDARem zblízka.“

**Při potížích:** Při slabé GPS ukažte pokyn aplikace a pokračujte známými body. Při omezeném sledování posviťte na dlažbu a pomalu ji prohlédněte. Zapnutý přepínač sám nedokazuje, že každý pokus použil hloubku; zdroj ověřte lokálně v diagnostice.


#### A4, 25 s: první bod 1055

Podle místopisu identifikujte `PPBP-729272-1055` (Survey mark A). Ze vzdálenosti ideálně 1 až 5 m namiřte křížek na fyzickou značku, stiskněte **Zaměřit**, vyčkejte na **Zaměřeno (poloha)**.

> „První bod je ČÚZK 1055. Míříme na skutečnou značku, nikoli na její přibližný obraz v AR. Aplikace přijme stabilní sadu vzorků.“

**Při potížích:** Při odmítnutí přistupte blíž, miřte více dolů, osvětlete okolí značky a opakujte. LiDAR může přejít na roviny; přiznejte zdroj podle diagnostiky. Chybnou značku vraťte šipkou, neskrývejte neúspěch falešným titulkem.


#### A5, 25 s: druhý bod 539 a geometrie

Přesun označte střihem. Stejně zaměřte `PPBP-729272-539` (Survey mark B), ukažte oba přijaté body, jejich značky a údaj **Geometrie dobrá/slabá/nedostatečná** v sekci **Body**.

> „Druhý oddělený bod 539 určí natočení a základnu. Ukazatel geometrie hodnotí rozložení bodů; samotné malé reziduum ještě není přesnost vůči terénu.“

**Při potížích:** Slabou geometrii ukažte pravdivě a opravte zaměření či zvolte další vhodný kalibrační bod mimo řadu. Bod CHECK-1054 pro zlepšení fitu nikdy nepoužijte, ani přes hledání bodů v okolí.


#### A6, 30 s: nezávislá kontrola 1054

U `CHECK-PPBP-729272-1054` (Check point 1) zblízka namiřte na skutečnou značku a stiskněte **Ověřit**. Čitelně zachyťte **Kontrolní bod: … m**, délku chůze a základnu, současně fyzickou a AR značku, je-li to možné.

> „Bod 1054 jsme do kalibrace nezahrnuli. Ověřit pouze změří nezávislou vodorovnou odchylku a zarovnání nezmění.“ K doloženému záběru s 0,40 m: „Nezávislá odchylka v tomto měření je čtyřicet centimetrů.“ Jinak přečtěte skutečné číslo.

**Při potížích:** Bez dvoubodové kalibrace se vraťte k A4 a A5. Při neúspěšném záchytu dojděte blíž a opakujte. Týmem hlášený terénní výsledek **0,40 m** lze uvést jako výsledek konkrétního dřívějšího měření s jeho záznamem; nevkládejte jej místo jiné právě naměřené hodnoty.


#### A7, 30 s: chůze a dávkové vrstvy

Skryjte ovládání a souvisle pomalu jděte podél pevné hrany dlažby. Pak otevřete **Vrstvy**, ukažte zvlášť dávkový rastr a izolinie, jejich přepínače a úrovně v µSv/h.

> „Při chůzi zůstávají data svázaná s lokalitou. Přepínáme dávkový rastr a izolinie. Geografický GeoTIFF analýza převedla na georeferencovaný PNG překryv pro iPad.“

**Při potížích:** Když překryv zmizí kvůli sledování nebo nejistotě, zastavte a ukažte důvod i obnovu. Nezaměňujte neviditelnou vypnutou vrstvu za poruchu. Rastry jsou na rovině země, neslibujte model svahů.


#### A8, 30 s: nuklidy, legenda a stěny

V **Radionuklidy** přepněte alespoň dva přítomné nuklidy; ukažte barevný pruh a rozsah counts/s. U jednoho ukažte **Stěny**, případně **Stěna na úrovni**, a pak jejich obrys z pohledu chodce.

> „Nuklidy mají vlastní barvy a legendu čistých četností. Cs-137 je modrý, Co-60 růžovofialový. Průhledné stěny zvýrazňují hranici vybrané úrovně.“

**Při potížích:** Není-li nuklid detekovaný, ukažte označení nenalezeno a zvolte detekovaný. Stěny mají samostatný přepínač a mohou být vidět i při vypnuté vrstvě na zemi. Bez načtených obrysů je nelze předvést; opravte balíček.


#### A9, 15 s: výstraha uvnitř

Jen na bezpečné ploše se syntetickými daty přejděte přes zvolenou virtuální stěnu, ukažte červené **Jsi uvnitř oblasti …**, potom vyjděte alespoň 0,5 m za hranici.

> „Při vstupu do synteticky vymezené oblasti aplikace varuje. Není to skutečné měření záření ani náhrada dozimetru.“

**Při potížích:** Nechoďte do skutečně rizikového či nepřístupného místa kvůli záběru. Pokud hláška chybí, ověřte zapnutou stěnu, skutečnou polohu vůči polygonu a normální tracking; při neúspěchu zapište omezení.


#### A10, 35 s: návrat, drift a nové zaměření

Vraťte se k CHECK-1054 bez mezilehlé korekce a zopakujte **Ověřit**. Ukažte hodnoty před chůzí i po ní. Teprve potom přejděte ke kalibračnímu bodu 1055 nebo 539 a použijte znovu **Zaměřit**.

> „Po chůzi měříme stejný nezávislý bod znovu. Rozdíl ukazuje stabilitu v této trase. Pro korekci driftu zaměřujeme znovu blízký kalibrační bod, kontrolní bod zůstává nezávislý.“

**Při potížích:** Výzva se jmenuje **Zaměř znovu blízký bod.**, tlačítko na kartě zůstává **Zaměřit**; nehledejte jiné tlačítko Zaměřit znovu. Pokud výzva nepřišla, ukažte opakované zaměření ručně a nevydávejte to za automatický poplach. Kontrolní měření proveďte před korekcí.


#### A11, 30 s: přesné Zamiř směr

Ze stálého stanoviště vyberte jiný, přesně známý vzdálený bod podle místopisu. **Zamiř směr** otevře zastavený snímek; dvěma prsty přibližte, posuňte, klepněte na přesný detail, ukažte žlutý kroužek a **Uložit směr**.

> „Ke vzdálenému bodu nemusíme dojít. Ve zmrazeném snímku jej zvětšíme a přesně označíme. Ukládáme směr z okamžiku pořízení obrazu, ne novou polohu bodu na zemi.“

**Při potížích:** CHECK-1054 k tomu nepoužívejte a nerušte zaměření 1055 či 539 jen kvůli ukázce. Není-li další ověřený cíl, natočte oddělenou ukázku na vhodném kalibračním bodu v novém běhu a označte ji. Rozmazaný obraz opakujte přes **Nový snímek**, po zoomu klepněte znovu. **Zrušit** nic nezmění; špatný uložený směr odstraní **Vrátit směr**.


#### A12, 35 s: přerušení a obnova

Ve stoje krátce zakryjte kameru, odkryjte ji a ukažte reakci i návrat sledování. Pokud zakrytí jen omezí tracking, pro skutečné přerušení přepněte aplikaci krátce do pozadí. Po návratu pomalu prohlédněte stejnou dlažbu a doložte nové zarovnání kontrolou.

> „Při ztrátě sledování překryvu nedůvěřujeme. Po návratu obnovíme sledování a ověříme kontrolní bod; při resetu znovu kalibrujeme.“

**Při potížích:** Zakrytí nemusí vyvolat reset. Když se rámec resetuje, zaměřte opět dva body a použijte **Ověřit**. **Reset** v Body vymaže kalibraci a nechá vrstvy; **Nový běh** nebo restart vyžaduje i nový import vrstev. Obnovu po střihu označte a neslibujte uchování kalibrace.


Celkem **300 sekund**. Volitelný import Letné přidá přibližně 15 sekund před A2. Pokud A11 vyžaduje nový běh, natočte ho až po A12 a ve střihu jej označte jako samostatnou ukázku. Zachovejte hlavní souvislou posloupnost: kalibrace → Ověřit → chůze → Ověřit → korekce.

### Co lze říct o přesnosti

Týmem hlášených **0,40 m** je jednotlivý terénní výsledek na nezávislém bodu, nikoli garantovaná přesnost aplikace ani hodnota odvozená z CI. Pokud jej používáte, spojte jej s původním záběrem nebo ověřeným záznamem konkrétního běhu; chybí-li takový podklad, uvádějte pouze nové doložené měření. V titulku nebo popisu videa uveďte verzi, kalibrační body, kontrolní bod, základnu, chybu před chůzí, chybu po chůzi, délku trasy podle karty a světelné podmínky. Čísla neopisujte z příkladů v dokumentaci.

Při zemním zaměření může aplikace dočasně použít hloubku z LiDARu nebo rovinu. Dostupný LiDAR tedy sám nezaručuje přijetí vzorku. Zdroj zjistíte v místní diagnostice `capture_result` a `check_point_verification`.

Ukazatel geometrie je modelový odhad, reziduum vyjadřuje souhlas bodů použitých ve fitu a **Ověřit** na CHECK-1054 měří nezávislou vodorovnou chybu. Tyto údaje nezaměňujte.

Prostorový terén a ortofoto patří do webového videa; nativní AR používá lokální rovinu země, ortofoto ukazuje v **Mapa**.

## Publikování a předání

1. Před exportem přehrajte obě videa celé. Zkontrolujte čitelnost výsledků, zvuk, označení syntetických dat, obličeje, oznámení a soukromé údaje. Do titulku napište, které části byly skutečně ověřeny na fyzickém zařízení; neúspěšné funkce nezaměňujte za ověřené.
2. Exportujte stolní záznam jako `tabletop.mp4` a terénní jako `field-ar.mp4`, ideálně H.264 s běžně přehratelným zvukem AAC. Zadání nazývá první soubor `results/tabletop.mp4`; lokálně jej tak můžete připravit, ale **velká videa do Gitu necommitujte**. Uložte je mimo sledované soubory, například do ignorované `.cache/jury-videos/`.
3. Nahrajte soubory na dostupné videoúložiště nebo veřejně čitelný odkaz. U obou ověřte přehrání v anonymním okně bez přihlášení a bez žádosti o přístup. Přidejte název týmu, označení simulovaných dat, zdroje ČÚZK a licenci výsledků **CC BY-SA 4.0** podle zadání.
4. Správce odevzdání vloží do README samostatnou sekci **Videa pro porotu**: odkaz na stolní video pro úroveň 4, na terénní video pro úroveň 5 a na [tento scénář](demo.md). K AR videu připojí skutečné hodnoty nezávislé kontroly a podmínky měření. Tento dokument README sám nemění.
5. Pro požadovaný adresář `demo/` přidejte při publikaci malý `demo/README.md` s oběma skutečnými odkazy a stručným popisem, že velké `results/tabletop.mp4` je dostupné online. Z kořenového README vede odkaz na scénář jako `docs/demo.md`, z `demo/README.md` jako `../docs/demo.md`. Nepublikujte zástupné odkazy jako hotové odevzdání.
6. Teprve po zveřejnění funkčních odkazů doplňte issue #7 skutečnými videi. Senzorové JSONL, plné diagnostiky, instalační kontejner ani osobní cesty nepatří k veřejnému videu či do repozitáře. Dokud videa nejsou nahraná, zůstává issue #7 nedokončené.

Ovládání a omezení ověřujte proti [README aplikace](../app/HotspotAR/README.md), [návodu NTK](ntk-test.md) a [README projektu](../README.md). Senzorové chování, přesné míření v šeru a stabilitu vrstev musí prokázat skutečný záznam z iPadu, automatické sestavení je nepotvrzuje.
