# HackFJFI 2026 – Zadání úloh

Přepis slajdů z úvodní prezentace úloh (pá 4. 12. 2026). Text je přepsán z fotek promítacího plátna; místa, která byla na fotce zakrytá nebo useknutá, jsou doplněna podle kontextu a označena *[doplněno]*.

**Přehled**

1. [Analysis of Data from Scanning X-ray Fluorescence Analysis](#1-analysis-of-data-from-scanning-x-ray-fluorescence-analysis)
2. [Aviation Microdosimetry](#2-aviation-microdosimetry)
3. [Validating Synthetic CT Quality](#3-validating-synthetic-ct-quality)
4. [Show Me the Hotspots!](#4-show-me-the-hotspots)

---

## 1. Analysis of Data from Scanning X-ray Fluorescence Analysis

**Garant:** prof. Ing. Tomáš Trojek, Ph.D.

### Assignment

An unknown sample was measured with a scanning X-ray fluorescence instrument *[doplněno: „instrument“]*. Get as much information about this object as possible from the measured data *[doplněno: „data“]*, in particular:

1. which chemical elements are present
2. how the individual elements are distributed across the area

### Ukázka ze slajdu: Laboratory XRF for surface scanning

*Example: Analysis of a painting*

| Vlevo | Vpravo |
|---|---|
| **Photograph** – fotografie malby (dvě ryby, bubliny, červené korály) | **Distribution of titanium in the painting** – titanium is present here as titanium white. Heatmapa (barevná škála Min. → Max., modrá → červená); nejvíc Ti je v bublinách a světlé vodě nahoře. |

---

## 2. Aviation Microdosimetry

**Garant:** Ing. David John

### Assignment

Develop software for processing and analysing data from the **Hawk TEPC detector** to monitor cosmic radiation and aviation radiation exposure, in particular:

1. raw data processing and correction
2. GPS and radiation data visualisation
3. dose rate and dose equivalent calculation
4. lineal energy spectrum evaluation
5. automation of data evaluation

### Output

Working software, source code, documentation and graphical results.

---

## 3. Validating Synthetic CT Quality

**Garanti:** Alafogiannis Panagiotis, MSc.; Ing. Daniel Adamčík

### Assignment

In radiotherapy, a planning CT (pCT) is the standard image used to plan a patient's treatment, since its Hounsfield Unit (HU) values are needed to calculate radiation dose. Recent AI methods can generate a synthetic CT (sCT) from other imaging, such as MRI, which could reduce the need for an extra CT scan. Before an sCT can be trusted, we have to check how closely it matches the real CT. **Your challenge is to build a Python tool that does this check automatically.**

1. Rigid Image Registration (RIR)
2. Qualitative Validation
3. Quantitative Validation
4. Clear Result Reporting

*Obrázek na slajdu:* axiální řez hlavou – `pCT − sCT = rozdílová mapa` (difference image).

---

## 4. Show Me the Hotspots!

**Garanti:** Ing. Václav Štěpán, Ph.D.; Ing. Martin Kaschner

### Assignment

Turn raw data from a gamma-spectrometric survey into an augmented reality visualization. Build it as an open-source, reusable tool that the next survey team can run on their own data:

1. visually inspect the GeoTIFF and build isolines of the H\*(10) rate at 1, 10 and 100 µSv/h
2. sum all spectra into a summary spectrum, find photopeaks and decide which radionuclides are present
3. compute the net count rate in each photopeak window at every grid point (with continuum removal) *[doplněno: „with“]* and map the result
4. show the results overlaid on terrain and an orthophoto in 3D
5. show the results on site using AR, with placement and orientation locked to *[doplněno: „locked to“]* GPS and compass

> H\*(10) = ambientní dávkový ekvivalent (ambient dose equivalent).
