# HackFJFI 2026 – Úloha 2

**Letecká mikrodozimetrie**

## Teoretický úvod

V roce 1912 se v Ústí nad Labem uskutečnil let balonem, který dosáhl výšky něco přes 5 km. Během tohoto letu fyzik Victor Franz Hess prokázal existenci kosmického záření. Za tento objev později získal Nobelovu cenu.

Většinu kosmického záření pocházejícího z vesmíru odstíní magnetické pole Země a vrstva vzduchu v zemské atmosféře, takže na zemský povrch dopadá jen malá část. Přesto od výšek přibližně 1 km výše začíná významně přispívat k celkové radiační zátěži a představuje zvýšené riziko pro každého, kdo je mu vystaven delší dobu.

To představuje velkou překážku pro průzkum vesmíru, včetně misí bez lidské posádky. Bez silného stínění, které poskytují magnetická pole Země a do jisté míry i Slunce, trpí dlouhodobými účinky kosmického záření i elektronická zařízení. Radiační zátěž v typických cestovních výškách letadel nepředstavuje tak vysoké riziko. Přesto jsou profesionální posádky všech letadel, podobně jako radiační pracovníci, monitorovány z hlediska radiační zátěže. Jejich kumulativní dávka se sleduje po celou kariéru a v případě potřeby se přijímají opatření ke snížení zdravotních rizik spojených s touto nahromaděnou zátěží.

Intenzita a složení kosmického záření nejsou rovnoměrné a mění se v čase. Důležitým faktorem je zejména lokální intenzita magnetického pole Země. Například radiační zátěž je obecně nižší u rovníku než u pólů. Intenzitu kosmického záření dopadajícího na Zemi výrazně ovlivňuje i sluneční aktivita. Obecně platí, že vyšší sluneční aktivitě odpovídá nižší intenzita galaktického kosmického záření. Zemi však mohou občas zasáhnout různé sporadické události, které způsobí náhlé změny lokální radiační zátěže.

Ke sledování složitého radiačního pole, které kosmické záření v atmosféře vytváří, byla vyvinuta řada různých typů detektorů. Nejstarší typy detektorů (např. Geigerův–Müllerův počítač) registrovaly pouze počet ionizačních událostí. Pokročilejší dozimetrické detektory, například polovodičové detektory, zaznamenávají také energii předanou zářením na jednotku hmotnosti, tj. absorbovanou dávku:

$$D = \frac{E}{m}. \qquad (1)$$

Z hlediska radiační ochrany je však důležité nejen to, kolik energie se předá, ale také jakým způsobem se tato energie předává lidské tkáni.

Aby bylo možné kvantitativně zohlednit rozdílné biologické účinky různých druhů záření, byly zavedeny jakostní faktory záření $Q$. Ty ve zjednodušené podobě definují dávkový ekvivalent:

$$H = Q \cdot D, \qquad (2)$$

kde $Q$ je jakostní faktor záření, který závisí na druhu záření a jeho lineárním přenosu energie. V obecném radiačním poli lze tuto veličinu experimentálně měřit pomocí tzv. detektorů TEPC (tkáňově ekvivalentních proporcionálních počítačů).

Kromě absorbované dávky tyto detektory zaznamenávají také spektrum lineální energie, ze kterého lze usuzovat na povahu ionizačních procesů a určit jakostní faktor záření $Q$.

Spektrum lineální energie představuje statistické rozdělení počtu detekovaných částic podle hodnot jejich lineální energie.

Detektory TEPC jsou založeny na principu tzv. Fanova teorému, který zjednodušeně říká, že spektrum předané energie ve dvou materiálech se stejným prvkovým složením se liší pouze v závislosti na součinu střední délky dráhy záření a hustoty materiálu.

TEPC je tedy v podstatě dutina vyplněná plynem, jehož složení je stejné nebo velmi podobné složení lidské tkáně. Uvnitř dutiny detektoru se nachází anoda udržovaná na stabilním napětí. Každá změna tohoto napětí odpovídá sběru náboje vytvořeného ionizujícím zářením.

Protože signál z jedné ionizační události je obvykle příliš slabý, volí se napětí tak, aby elektrické pole v bezprostřední blízkosti anody bylo dostatečně silné ke spuštění lavinové ionizace, tj. exponenciálního zesílení původního signálu.

Navzdory tomuto poměrně jednoduchému principu konstrukce je správný technický návrh takového detektoru dosti složitý.

### Detektor Hawk TEPC

Na konci 20. století byl ve spolupráci s NASA vyvinut detektor Hawk TEPC. Jeho speciální konstrukce zajišťuje dlouhodobou provozní stabilitu, efektivní ukládání dat a radiační odolnost i v tak náročných podmínkách, jako je kosmický let.

Celý detektor má válcový tvar a rozměry 35 x 65 x 20 cm. Schematicky je znázorněn na obrázku 1. Detekční komora je tvořena vodivou plastovou koulí z materiálu A-150.

![Schematické znázornění detektoru Hawk TEPC](figure1.png)

*Obrázek 1: Schematické znázornění detektoru Hawk TEPC.*

Správná funkce detektoru vyžaduje splnění řady podmínek, které lze prakticky ověřit pouze kalibrací. Detektor je proto vybaven vestavěným alfa zdrojem <sup>244</sup>Cm v otevíratelné komoře, což umožňuje jeho kalibraci bez vnějšího zdroje záření. Při správném nastavení by pík alfa zdroje <sup>244</sup>Cm měl odpovídat lineální energii 129 keV/µm. Pro zjednodušení předpokládejte, že každý posun o 1 keV/µm vede k přibližně úměrné změně dávky o 15 %.

Hawk používá ke záznamu celého rozsahu hodnot lineální energie dva mnohokanálové analyzátory (MCA). Jeden poskytuje vyšší rozlišení při nízkých energiích, druhý hrubší rozlišení při vyšších energiích.

Při zpracování jejich výstupů je nutné obě spektra vhodně zkombinovat. Nestačí však jednoduše napojit konec jednoho spektra na začátek druhého, protože v místě napojení tak vznikne nežádoucí pík. Je to způsobeno tím, jak oba MCA rozdělují pulzy. Každý signál je započítán v obou spektrech bez ohledu na svou amplitudu.

Hawk TEPC se stal zlatým standardem v radiační ochraně nejen pro astronauty, ale i pro atmosférické lety včetně komerčního letectví.

Dlouhodobá radiační odolnost elektroniky detektoru Hawk je dána především robustní konstrukcí jeho mikroelektroniky. To však zároveň omezuje jeho výpočetní výkon. Složitější zpracování dat proto vyžaduje následné zpracování (post-processing).

Výrobce k původním verzím detektoru dodal dávkové zpracovávací soubory, které měly tento úkol zjednodušit. Ty však uživatelům neumožňují plně využít výkon moderní výpočetní techniky.

## Úkoly

Cílem projektu je vyvinout softwarové nástroje pro zpracování, korekci, vizualizaci a analýzu dat získaných detektorem Hawk TEPC.

1. Napište program, který dokáže načíst soubor `task1` a správně převést jeho data do prostého formátu `.dat` (viz `example.dat` jako referenci).

2. Napište program, který z dat v souboru `task1` vygeneruje grafické znázornění GPS souřadnic (mapu), dávkového příkonu a příkonu dávkového ekvivalentu v závislosti na čase.

3. Napište program, který identifikuje problematické úseky dat. Pro každý takový úsek navrhněte vhodnou korekci a pokud možno automatizujte její použití. K řešení tohoto úkolu můžete využít přiložená spektra (`spectra_XXX.dat`). Vytvořte grafické srovnání původních a opravených dat.

4. Napište program, který zpracuje soubor `E1906211.222` (kalibrační měření) a vygeneruje soubor `.dat` obsahující výslednou kumulativní dávku v čase a spektrum lineální energie. Ideálním výstupem by mělo být jedno spektrum lineální energie pokrývající celý měřitelný rozsah detektoru a vývoj kumulativní dávky v čase. K řešení tohoto úkolu je třeba použít výrobcovy dávkové zpracovávací nástroje `hwk2.exe` a `spect2.exe`.

5. Napište program, který zpracuje soubor `E0001011.200` bez použití výrobcových dávkových nástrojů. Program by měl vygenerovat dávkový příkon a příkon dávkového ekvivalentu v závislosti na čase, úplné spektrum lineální energie a vývoj kumulativní dávky, ke které přispívají pouze vysokoenergetické částice (> 25,6 keV/µm). **Bonusový úkol:** Proveďte stejnou analýzu pro `D2103241.243` a porovnejte výsledky.

## Poznámky k úkolům

Program může být napsán v libovolném open-source programovacím jazyce (například v Pythonu). Očekávaným výstupem je funkční program, jeho zdrojový kód a dokumentace popisující použité metody a algoritmy. Finální výsledky by měly obsahovat také zpracovaná data a grafické výstupy.

Úkoly jsou seřazeny podle rostoucí obtížnosti a pozdější úkoly se vám mohou zdát příliš náročné. Ostatní týmy se pravděpodobně potýkají s podobnými obtížemi. K úspěšnému výsledku není nutné splnit všechny úkoly. Máte-li k zadání jakékoli dotazy, neváhejte nás kontaktovat na Discordu.

Pokud byl úkol splněn, bude hodnocen podle následujících kritérií:

1. **Srozumitelnost** – kvalita a čitelnost kódu, jeho struktura a dokumentace.
2. **Praktičnost** – do jaké míry lze vyvinutý program použít v praxi.
3. **Kreativita** – originalita zvoleného řešení a přístupu k problému.

Čitelnost a dokumentace vyvinutého řešení jsou proto důležitější než samotné numerické výsledky.

Ke svému programu můžete připravit i doprovodnou dokumentaci se stručnými komentáři k tomu, jak funguje, jaké metody používá a jaké úvahy a hypotézy stojí za vaším přístupem.

Pokud použijete další specializovaný software (například EXPACS), pokuste se ho se svým programem integrovat co nejautomatičtěji.

Spektra `spcX.dat` jsou určena výhradně pro úkol 3.

Zprovoznit soubory `.exe` na moderních systémech je součástí výzvy :) Tyto soubory se ovládají příkazy v následujícím formátu (příklady):

```text
hwk2dat E0705220.846>AmBe2m.hw2
spect2 t 05may07 9:00 05may07 11:00 E0705220.846>AmBe2m.sp2
```

---

**Hodně štěstí s úkoly!**
