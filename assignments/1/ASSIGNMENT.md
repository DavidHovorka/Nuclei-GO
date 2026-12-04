# HackFJFI 2026 – Úloha 1

**Analýza dat ze skenovací rentgenfluorescenční analýzy**

## Úloha ve zkratce
Neznámý vzorek byl změřen skenovacím rentgenfluorescenčním přístrojem. Získejte z naměřených dat o tomto objektu co nejvíce informací.

## Úvod: rentgenfluorescenční analýza (XRF)

### Co to je
XRF je analytická metoda založená na spektrometrii charakteristického rentgenového záření vybuzeného ve zkoumaném vzorku (J.C. Lindon: *Encyclopedia of Spectroscopy and Spectrometry*, 2000).

Dopadající ionizující záření (fotony) ionizuje a excituje atomy. Při následné deexcitaci může být vyzářen charakteristický foton s energií rovnou rozdílu energií zúčastněných atomových hladin.

- Přechody se řídí výběrovými pravidly Δn ≠ 0, Δl = ±1, Δj = 0, 1.
- Energie charakteristických fotonů leží v rozsahu stovek eV až desítek keV.
- Vztah mezi energií charakteristického záření a prvkem udává **Moseleyho zákon**.

### Výhody a nevýhody
(Zdroj obrázků: Applied Radiation and Isotopes 68 (2010) 879–883; prezentace ukazuje naměřené spektrum keramiky a uspořádání měření.)

| Výhody | Nevýhody |
| :--- | :--- |
| víceprvková analýza | obtížná identifikace lehkých prvků (Z < 13) |
| krátká doba měření | neidentifikuje chemické sloučeniny |
| nedestruktivní | omezena na povrch materiálů |
| lze provádět přímo na objektu bez odběru vzorku | obtížná kvantitativní analýza |

### Kvalitativní vs. kvantitativní analýza
- **Kvalitativní analýza** – určení přítomných prvků podle polohy píků ve spektru (pro zkušeného uživatele poměrně jednoduché).
- **Kvantitativní analýza** – převod intenzity charakteristického záření na množství prvku ve vzorku (koncentrace, tloušťka tenké vrstvy apod.). Ve zjednodušeném případě lze předpokládat lineární vztah.

### Laboratorní XRF pro skenování povrchu
Objekt je umístěn na pohyblivém stolku a jeho povrch je automaticky skenován bod po bodu.

**Příklad: analýza obrazu.** Prezentace ukazuje fotografii obrazu vedle mapy rozložení titanu v něm (škála od min. do max.). Titan je zde přítomen jako titanová běloba.

## Zadání
Neznámý vzorek byl změřen skenovacím rentgenfluorescenčním přístrojem.
Získejte z naměřených dat o tomto objektu co nejvíce informací, zejména:

- jaké chemické prvky jsou přítomny,
- jak jsou jednotlivé prvky rozloženy po ploše.

Můžete se také pokusit výsledky interpretovat, odhadnout, o jaký objekt jde, apod.

## Co dostanete

| Soubor | Obsah |
| :--- | :--- |
| `scan.zip` | 5 300 spekter neznámého vzorku, naměřených na ploše 53 řádků a 100 sloupců |
| `NIST1412_60s` | jedno spektrum referenčního materiálu známého složení, měřené 60 sekund |
| `SRM NIST 1412_glass.pdf` | certifikát referenčního materiálu |

### Podrobnosti o datech

#### Sken (`scan.zip`)
- **Počet spekter:** 5 300, číslovaných od 1 do 5300.
- **Měřená plocha:** 53 řádků × 100 sloupců.
- **Pořadí spekter:** po řádcích. Spektra 1–100 tvoří první řádek, 101–200 druhý řádek atd. až po poslední řádek se spektry 5201–5300.
- **Plocha na jedno spektrum:** každé spektrum popisuje složení materiálu v malé ploše 0,03 mm × 0,03 mm.
- **Doba měření:** 3 sekundy na spektrum.
- **Formát spektra:** spektrum je sloupec čísel, kde každá hodnota je počet detekovaných fotonů dané energie.
  - Hodnota v prvním řádku odpovídá nejnižší energii fotonů (blízko nuly).
  - Každý další řádek odpovídá energii vyšší o konstantní přírůstek.
  - Celé spektrum obvykle pokrývá energetický rozsah přibližně od 0 keV do 20–40 keV.

#### Referenční materiál (`NIST1412_60s`)
- Jedno spektrum referenčního materiálu známého složení.
- Doba měření byla 60 sekund.
- Certifikát tohoto referenčního materiálu je v souboru `SRM NIST 1412_glass.pdf`.
