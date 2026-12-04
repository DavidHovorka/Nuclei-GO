# HackFJFI 2026 – Zadání úloh

Český překlad slajdů z úvodní prezentace úloh (pá 4. 12. 2026), přepsaných z fotek promítacího plátna.

### Jak číst tento dokument

| Značka | Význam |
|---|---|
| běžný text | **Překlad původního slajdu.** Odpovídá tomu, co bylo promítnuto. |
| *[dopl.: …]* | Slovo, které bylo na fotce zakryté nebo useknuté. Doplněno podle kontextu. |
| > 💡 **Vysvětlivka (není v zadání)** | **Náš doplněk.** Vysvětlení pojmů, tipy a možné postupy. Nejsou to požadavky zadání, ověřte si je u garanta. |

**Přehled úloh**

1. [Analýza dat ze skenovací rentgenfluorescenční analýzy](#1-analýza-dat-ze-skenovací-rentgenfluorescenční-analýzy)
2. [Letecká mikrodozimetrie](#2-letecká-mikrodozimetrie)
3. [Ověření kvality syntetického CT](#3-ověření-kvality-syntetického-ct)
4. [Ukažte mi hotspoty!](#4-ukažte-mi-hotspoty)

---

## 1. Analýza dat ze skenovací rentgenfluorescenční analýzy

*Originál: Analysis of Data from Scanning X-ray Fluorescence Analysis*
**Garant:** prof. Ing. Tomáš Trojek, Ph.D.

### Zadání

Neznámý vzorek byl změřen skenovacím rentgenfluorescenčním přístrojem *[dopl.: „přístrojem“]*. Získejte z naměřených dat *[dopl.: „dat“]* o tomto objektu co nejvíce informací, zejména:

1. které chemické prvky jsou přítomny,
2. jak jsou jednotlivé prvky rozloženy po ploše.

### Ukázka ze slajdu: Laboratorní XRF pro skenování povrchu

*Příklad: analýza malby*

| Vlevo | Vpravo |
|---|---|
| **Fotografie:** malba se dvěma rybami, bublinami a červenými korály. | **Rozložení titanu v malbě:** titan je zde přítomen jako titanová běloba. Teplotní mapa s barevnou škálou od Min. (modrá) po Max. (červená). Nejvíc Ti je v bublinách a ve světlé vodě nahoře. |

> 💡 **Vysvětlivka (není v zadání)**
>
> **Co je XRF.** Vzorek se ozáří rentgenovým zářením. Atomy v něm pak vyzáří vlastní (fluorescenční) rentgenové fotony o energiích typických pro každý prvek (čáry Kα, Kβ, Lα …). Podle energie píku poznáme prvek, podle jeho výšky přibližně jeho množství.
>
> **Skenovací XRF** měří celé spektrum v každém bodě mřížky. Data jsou tedy „kostka“ *x × y × energie*.
>
> **Možný postup:**
> 1. Sečíst spektra ze všech bodů do jednoho součtového spektra, najít v něm píky a přiřadit je prvkům (tabulky energií čar, např. knihovna `xraylib`).
> 2. Pro každý prvek sečíst signál v okně kolem jeho píku (lépe s odečtením pozadí nebo fitováním píků) v každém pixelu. Vznikne mapa rozložení prvku.
> 3. Bonus: korelace mezi mapami prvků, PCA nebo shlukování. Pomůže to najít oblasti se stejným pigmentem.
>
> **Na co si dát pozor:**
> - Překryvy čar, např. Pb Lα (10,55 keV) a As Kα (10,54 keV). Rozhodují další čáry téhož prvku.
> - Artefakty: únikové píky (escape peaks), součtové píky a rozptýlené záření z anody rentgenky (Rayleigh, Compton). Ty nepatří vzorku.
> - Lehké prvky (zhruba pod Na a Mg) na vzduchu XRF prakticky nevidí.
>
> **Prvek → typický pigment** (pokud jde opět o malbu): Ti → titanová běloba, Pb → olovnatá běloba, Zn → zinková běloba, Hg → rumělka, Fe → okry, Cu → azurit nebo malachit, Co → kobaltová modř, Cr → chromová zeleň nebo žluť.

---

## 2. Letecká mikrodozimetrie

*Originál: Aviation Microdosimetry*
**Garant:** Ing. David John

### Zadání

Vyvinout software pro zpracování a analýzu dat z detektoru **Hawk TEPC** pro monitorování kosmického záření a radiační zátěže v letectví, zejména:

1. zpracování a korekce surových dat,
2. vizualizace GPS a radiačních dat,
3. výpočet dávkového příkonu a dávkového ekvivalentu,
4. vyhodnocení spektra lineální energie,
5. automatizace vyhodnocování dat.

### Výstup

Funkční software, zdrojový kód, dokumentace a grafické výsledky.

> 💡 **Vysvětlivka (není v zadání)**
>
> **TEPC** (Tissue Equivalent Proportional Counter, tkáňově ekvivalentní proporcionální počítač) je plynem plněná dutina. Stěny i plyn napodobují lidskou tkáň a nízký tlak plynu simuluje objem tkáně o velikosti mikrometrů. Detektor měří energii, kterou do této dutiny uloží každá jednotlivá částice.
>
> **Lineální energie** *y* = ε / l̄ je energie uložená v jedné události dělená střední délkou tětivy objemu (u koule l̄ = ⅔·d). Jednotka je keV/µm. Spektrum se obvykle kreslí jako *y·d(y)* proti *log y*.
>
> **Dávka a dávkový ekvivalent:**
> - Absorbovaná dávka *D* = součet uložených energií / hmotnost citlivého objemu [Gy]. Dávkový příkon = dávka za čas, typicky µGy/h.
> - Dávkový ekvivalent *H* = ∫ Q(y)·d(y) dy · D [Sv]. Faktor kvality Q bere v úvahu, že hustě ionizující částice (neutrony, těžké ionty) jsou biologicky účinnější. Běžná aproximace L ≈ y a Q(L) podle ICRP 60: Q = 1 pro L < 10 keV/µm, 0,32·L − 2,2 pro 10–100 keV/µm a 300/√L nad 100 keV/µm.
>
> **Typické korekce surových dat:** kalibrace energetické škály (např. pomocí tzv. proton edge ve spektru), odstranění šumu pod prahem, mrtvá doba detektoru, drift zesílení a vadné nebo chybějící záznamy.
>
> **Fyzikální kontext pro vizualizaci:** dávkový příkon na palubě roste s výškou a s geomagnetickou šířkou (u pólů je vyšší než u rovníku) a závisí i na sluneční aktivitě. Hodí se mapa trasy letu obarvená podle dávkového příkonu a graf výšky a příkonu v čase.
>
> **Automatizace:** jeden příkaz nebo skript zpracuje let od surových dat až po report s grafy a souhrnnými čísly (celková dávka za let, maximum příkonu …).

---

## 3. Ověření kvality syntetického CT

*Originál: Validating Synthetic CT Quality*
**Garanti:** Alafogiannis Panagiotis, MSc.; Ing. Daniel Adamčík

### Zadání

V radioterapii je plánovací CT (pCT) standardní snímek, podle kterého se plánuje léčba pacienta. Jeho hodnoty v Hounsfieldových jednotkách (HU) jsou potřeba pro výpočet dávky záření. Nové metody umělé inteligence umí vytvořit syntetické CT (sCT) z jiného zobrazení, například z MRI. To by mohlo ušetřit pacientovi další CT vyšetření. Než se sCT dá věřit, musíme ověřit, jak přesně odpovídá skutečnému CT. **Vaším úkolem je vytvořit nástroj v Pythonu, který tuto kontrolu provede automaticky.**

1. Rigidní registrace obrazu (RIR)
2. Kvalitativní validace
3. Kvantitativní validace
4. Přehledné reportování výsledků

*Obrázek na slajdu:* axiální řez hlavou, `pCT − sCT = rozdílová mapa`.

> 💡 **Vysvětlivka (není v zadání)**
>
> **Hounsfieldovy jednotky:** vzduch ≈ −1000 HU, voda = 0 HU, měkké tkáně zhruba 20–80 HU, kost od několika set po více než 1000 HU.
>
> **1. Rigidní registrace:** zarovnání sCT na pCT pouze posunem a rotací (6 stupňů volnosti), bez deformace. Hodí se `SimpleITK`. Protože jde o stejnou modalitu (CT na CT), stačí jako metrika střední kvadratická chyba nebo vzájemná informace (mutual information).
>
> **2. Kvalitativní validace** (vizuální kontrola): překryv obou snímků, šachovnicové zobrazení (checkerboard), rozdílová mapa jako na slajdu a porovnání histogramů HU.
>
> **3. Kvantitativní validace** (čísla, ideálně jen uvnitř masky těla):
> - **MAE** (střední absolutní chyba v HU): hlavní metrika v literatuře.
> - **ME** (střední chyba, systematický posun), **RMSE**, **PSNR**, **SSIM**.
> - Chyby zvlášť pro jednotlivé tkáně (vzduch, měkká tkáň, kost).
> - **Dice koeficient** pro kost segmentovanou prahem, např. > 250 HU.
>
> **4. Report:** automaticky vygenerovaný HTML nebo PDF report s tabulkou metrik, obrázky a jasným závěrem (např. projde nebo neprojde podle zvolených prahů).
>
> **Formát dat:** snímky budou pravděpodobně v DICOM nebo NIfTI (`pydicom`, `SimpleITK`, `nibabel`). Ověřte si to u garantů.
>
> **Možné rozšíření:** dozimetrická validace, tedy porovnání dávkového plánu spočítaného na pCT a na sCT (gamma analýza). Zadání to výslovně nežádá.

---

## 4. Ukažte mi hotspoty!

*Originál: Show Me the Hotspots!*
**Garanti:** Ing. Václav Štěpán, Ph.D.; Ing. Martin Kaschner

### Zadání

Převeďte surová data z gama-spektrometrického průzkumu na vizualizaci v rozšířené realitě (AR). Vytvořte ji jako open-source nástroj, který bude moct další průzkumný tým znovu použít na svá vlastní data:

1. vizuálně prohlédněte GeoTIFF a vytvořte izolinie příkonu H\*(10) pro 1, 10 a 100 µSv/h,
2. sečtěte všechna spektra do souhrnného spektra, najděte fotopíky a určete, které radionuklidy jsou přítomny,
3. spočítejte čistou četnost v okně každého fotopíku v každém bodě mřížky (s *[dopl.: „s“]* odečtením kontinua) a výsledek zobrazte v mapě,
4. zobrazte výsledky ve 3D, položené na terénu a ortofotu,
5. zobrazte výsledky přímo na místě pomocí AR, s umístěním a orientací ukotvenými *[dopl.: „ukotvenými“]* podle GPS a kompasu.

> 💡 **Vysvětlivka (není v zadání)**
>
> **H\*(10)** je příkon ambientního dávkového ekvivalentu, tedy veličina, kterou měří běžné dozimetry v terénu [µSv/h]. Pro představu: přírodní pozadí bývá kolem 0,1 µSv/h, takže 1, 10 a 100 µSv/h jsou výrazně zvýšené hodnoty.
>
> **GeoTIFF** je rastrový obrázek se souřadnicemi. Načtete ho přes `rasterio` nebo GDAL. Izolinie vytvoří `matplotlib.contour`, `skimage.measure.find_contours` nebo `gdal_contour`.
>
> **Fotopík** je pík ve spektru, kde gama foton předal detektoru celou svou energii. Energie píku určuje radionuklid. Časté nuklidy:
>
> | Energie [keV] | Nuklid | Poznámka |
> |---|---|---|
> | 59,5 | Am-241 | |
> | 364 | I-131 | |
> | 609, 1120, 1764 | Bi-214 | rozpadová řada uranu |
> | 662 | Cs-137 | typická umělá kontaminace |
> | 911 | Ac-228 | rozpadová řada thoria |
> | 1173, 1332 | Co-60 | |
> | 1461 | K-40 | přírodní, téměř všude |
> | 2614 | Tl-208 | rozpadová řada thoria |
>
> **Čistá četnost s odečtením kontinua:** v okně kolem píku je kromě píku i pozadí (hlavně Comptonův rozptyl fotonů s vyššími energiemi). Pozadí se odhadne např. lineární interpolací z oken vlevo a vpravo od píku (lichoběžník) nebo algoritmem SNIP a odečte se. Zbytek je čistý signál nuklidu.
>
> **3D zobrazení:** digitální model terénu (DEM) a ortofoto jako textura, např. v CesiumJS, three.js nebo QGIS 3D.
>
> **AR na místě:** mobil s WebXR, Unity AR Foundation nebo AR.js (location-based). Počítejte s tím, že GPS v mobilu má přesnost v řádu metrů a kompas může ujíždět. Je dobré to v řešení zmínit nebo kompenzovat.
>
> **Důraz zadání:** nástroj má být **znovupoužitelný**. Hodí se jasná konfigurace vstupů, návod v README a žádné natvrdo zadané cesty ani souřadnice.
