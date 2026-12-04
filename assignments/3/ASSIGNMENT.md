# HackFJFI 2026 – Úloha 3

**Ověření kvality syntetického CT**

## Úvod

V radioterapii je **plánovací CT (pCT)** standardní snímek používaný k plánování léčby pacienta, protože jeho hodnoty v Hounsfieldových jednotkách (HU) jsou potřeba k výpočtu dávky záření. Novější metody AI dokážou vygenerovat **syntetické CT (sCT)** z jiných zobrazovacích metod, například z MRI, což by mohlo snížit potřebu dalšího CT vyšetření. Než lze sCT důvěřovat, musíme ověřit, jak dobře odpovídá skutečnému CT. **Vaším úkolem je vytvořit nástroj v Pythonu, který tuto kontrolu provede automaticky.**

## Cíl

Napište skript v Pythonu, který vezme dvojice snímků pCT a sCT, zaměří se na oblast, kde je změna viditelná (nezměněné oblasti ignorujte – ořízněte je), a vyhodnotí, jak jsou si podobné, a to **kvalitativně** (vizuálně) i **kvantitativně** (čísly).

## Vstup

Dostanete **5 pacientských případů (dvojic snímků)**. Každý případ obsahuje:

- jedno pCT (referenční snímek)
- jedno sCT (vygenerovaný snímek, který se má vyhodnotit)

Oba snímky z dvojice nemusí být dokonale zarovnané.

## Úkoly

### Rigidní registrace obrazu (RIR)

Zarovnejte sCT na pCT pomocí rigidní registrace (pouze posun a rotace, žádná deformace). Registraci proveďte jen pro oblast, kde je změna jasně viditelná, a zbytek ořízněte, protože chceme ošetřovat posunutou oblast a shoda je nejdůležitější právě tam (snímky sCT jsou už oříznuté, ale ořízněte je ještě víc, a totéž udělejte s pCT). Díky tomu budou všechny následně měřené rozdíly odrážet kvalitu obrazu, nikoli polohu pacienta.

Strategii registrace si můžete zvolit sami, například:

- **Založenou na intenzitě** (optimalizace metriky podobnosti, jako je vzájemná informace nebo střední kvadratická odchylka)
- **Založenou na středu obrazu** (zarovnání geometrických středů nebo těžišť snímků)
- **Založenou na konturách** (zarovnání obrysu těla nebo jiných struktur)

Zvolte přístup, který považujete za nejvhodnější, a buďte připraveni ho zdůvodnit. Strategie můžete i kombinovat (např. inicializace podle středu následovaná zpřesněním podle intenzity). Zvolený přístup je součástí hodnocení.

### Kvalitativní validace: mapa rozdílů HU

Po registraci snímky odečtěte voxel po voxelu a vytvořte **obraz rozdílů HU**:

> *HU_difference = sCT − pCT*

Tuto mapu zobrazte (například divergentní barevnou škálou se středem v nule) vedle pCT a sCT, aby bylo vidět, kde a o kolik se sCT odchyluje.

### Kvantitativní validace

Pro každého pacienta spočítejte:

- **Statistiky HU** obrazu rozdílů, například střední absolutní chybu (MAE), střední chybu (bias), směrodatnou odchylku a volitelně celé rozdělení (histogram).
- **PSNR** (Peak Signal-to-Noise Ratio, špičkový poměr signálu k šumu)
- **SSIM** (Structural Similarity Index, index strukturální podobnosti)

Pečlivě promyslete detaily: jaká oblast se má vyhodnocovat (celý snímek, nebo jen tělo pacienta bez okolního vzduchu?) a jaký rozsah intenzit použít pro PSNR a SSIM? Svá rozhodnutí ve zprávě zdůvodněte.

### Srozumitelné výpisy výsledků

Skript by měl pro každé sCT vypsat do terminálu srozumitelné shrnutí výsledků validace (například metriky pro každého pacienta a celkový verdikt, jak dobře sCT odpovídá pCT). Uživatel, který váš kód nezná, by ho měl umět spustit, přečíst výstup a okamžitě pochopit kvalitu každého sCT.

## Doporučené nástroje

K prozkoumání a vizualizaci dat doporučujeme open-source software **3D Slicer** ([https://www.slicer.org](https://www.slicer.org)). Hodí se k:

- prohlédnutí snímků a pochopení dat před psaním kódu,
- vizuální kontrole výsledků registrace,
- porovnání výstupů vašeho skriptu (např. mapy rozdílů) s tím, co vidíte ve Sliceru.

Užitečné knihovny Pythonu: NumPy, SimpleITK (nebo ITK-Elastix), scikit-image, Matplotlib, Pandas a nibabel nebo pydicom podle formátu snímků.

## Výstupy

1. **Dobře zdokumentovaný skript v Pythonu**, který jedním příkazem proběhne celý na všech dvojicích snímků.
2. **Kvalitativní výstup:** obrázky s pCT, registrovaným sCT a mapou rozdílů HU pro každého pacienta.
3. **Kvantitativní výstup:** souhrnná tabulka (CSV nebo podobná) se statistikami HU, PSNR a SSIM pro každého pacienta a průměrem přes všechny pacienty.
4. **Krátká zpráva (1–2 strany)** vysvětlující metodiku a rozhodnutí, interpretaci výsledků (Který pacient je nejlepší? Kde jsou největší chyby? Odpovídají metriky tomu, co vidíte vizuálně?) a diskusi omezení vašeho přístupu.

## Kritéria hodnocení

Vítězné řešení bude vybráno podle následujících kritérií:

| Kritérium | Na co se díváme |
| :-- | :-- |
| **Správnost** | Registrace, odečet a metriky jsou implementovány správně |
| **Optimalizace** | Skript je efektivní a dobře využívá prostředky (vektorizované operace, žádné zbytečné výpočty, rozumné využití paměti) |
| **Rychlost** | Skript má krátkou celkovou dobu běhu na všech dvojicích (doba běhu se měří na stejném stroji pro všechny týmy) |
| **Přístup k registraci** | Volba a implementace registrační metody (založené na intenzitě, na středu obrazu, na konturách nebo kombinace) a jak dobře je zdůvodněna |
| **Uživatelská přívětivost** | Skript se snadno spouští a jeho výpis jasně sděluje výsledky validace každého sCT |
| **Kvalita kódu** | Čitelný, dobře strukturovaný, okomentovaný, reprodukovatelný |
| **Vizualizace** | Jasné a informativní obrázky |
| **Interpretace a kritické myšlení** | Rozumná diskuse výsledků a jejich klinického významu, zdůvodněná rozhodnutí (maskování, rozsah intenzit) a povědomí o omezeních |

*Poznámka: rychlost a optimalizace by neměly jít na úkor správnosti. Rychlý skript se špatnou registrací nebo nesprávnými metrikami bude penalizován.*

## Bonusové nápady (volitelné)

- Přidejte k validaci další metriky nad rámec navržených.
- Porovnejte chyby HU napříč typy tkání (vzduch, měkká tkáň, kost).
- Vyhodnoťte, jak citlivé jsou metriky na kvalitu registrace.
- Automaticky vygenerujte souhrnnou zprávu (PDF nebo HTML).

## Závěrem

Neexistuje jediná „správná“ odpověď. Dobré řešení je technicky v pořádku, rychlé, snadno použitelné, jasně vysvětlené a ukazuje, že rozumíte, *proč* je každý krok důležitý pro klinické použití.

**Hodně štěstí a užijte si to!**
