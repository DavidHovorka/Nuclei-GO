# Strážci měsíčního svitu

A planned radiation-survey analysis pipeline and native iPad viewer for HackFJFI 2026, Task 4: **Show Me the Hotspots!**

The goal is to turn simulated gamma-spectrometry measurements into geographic radiation maps, identify which candidate radionuclides are present, and display the results in 3D and outdoor augmented reality (AR).

## Current status

This repository currently contains the assignments, supplied datasets, and project documentation. The analysis pipeline and iPad app have **not been implemented**. The architecture and milestones below describe the intended implementation, not working features.

- [Full Task 4 assignment](assignments/4/ASSIGNMENT.md): authoritative requirements and scoring.
- [Dataset archive](assignments/4/Dataset.zip): supplied simulated measurements.
- [Event information](INFO.md): schedule and submission instructions.
- [Task summaries](TASKS.md): Czech summaries with clearly marked explanatory additions.

There are no installation or run commands yet. They will be documented and verified as the implementation becomes available.

## Scope and deliverables

The assignment separates analysis from visualization through documented files. A native iPad app is permitted; a browser app is one example of the preferred approach requiring no additional software beyond the team's own solution.

| Level | Required result | Deliverable | Points |
| --- | --- | --- | ---: |
| 0 | Inspect the supplied dose raster over a geographic basemap | `results/rough.png` | 5 |
| 1 | Generate dose-rate contour polygons, initially at 1, 10 and 100 µSv/h | `results/isolines_total.geojson`, with `level_uSv_h` properties | 10 |
| 2 | Sum the spectra, identify photopeaks, and give presence/absence verdicts for the candidate radionuclides | `results/summary_spectrum.png` and `results/nuclides.md` | 10 |
| 3 | Map net photopeak count rates for each identified radionuclide, preferably with continuum subtraction | `results/maps/<nuclide>_cps.geojson` | 15 |
| 4 | Show results over terrain and an orthophoto in 3D, including a miniature/tabletop demonstration if desired | `results/tabletop.mp4` | 5 |
| 5 | Show the dose raster, contours, and per-radionuclide layers outdoors in AR, with placement and orientation tied to GPS and compass | Walk-through video linked from `demo/` | 25 |

The remaining **30 points** cover open source (5), documentation (10), and reproducibility (15). Levels 1 and 3 also accept KMZ or GeoTIFF as described in the assignment. Document contour thresholds that the data do not reach and justify any alternative thresholds or smoothing.

The jury will run the analysis on a second, unseen dataset of the same format. Input paths, thresholds, radionuclide windows, and demonstration relocation settings must be configurable. The viewer must load the new results **without a rebuild**.

## Supplied data

The archive contains `Complete_dose_map.tif`, `Hackathon_data.csv`, and a `readme.txt` describing the dataset.

- The supplied grid covers 100 × 100 m with a 1 m step: 101 × 101 measurement points. Derive grid dimensions and spacing from each input dataset rather than hard-coding these values.
- Each CSV row contains `X`, `Y`, `Z`, `H10`, and `ch_0` through `ch_1023`.
- `X` and `Y` are easting and northing in metres in **EPSG:3045**.
- `Z = 1.05 m` is the detector height above ground, not terrain elevation.
- `H10` and the GeoTIFF contain ambient dose equivalent rate in **Sv/h**. Multiply by 1,000,000 to display µSv/h.
- Each spectrum represents **180 seconds** of measurement. Channel `k` spans `3k` to `3k + 3` keV, with centre `3k + 1.5` keV.
- Natural background is included. The data are simulated; no radiation detector or radioactive source is needed for the demonstration.

## Planned architecture

```text
Supplied dataset + configuration
              |
       Python analysis
              |
   Standard geographic result files
   + dataset manifest + figures/report
              |
      Import into native iPad app
              |
     3D overview / outdoor AR
```

### Analysis pipeline

Use Python with NumPy, pandas, SciPy, rasterio, pyproj, Shapely, and Matplotlib as needed. Pin the dependencies once selected. A notebook may explain the methods, but a single documented command must run the analysis without interactive edits.

The pipeline will validate inputs, reconstruct the spatial grid, generate dose contours, summarize spectra, calculate per-radionuclide net count rates, and export the required results. Configuration will hold all dataset-specific choices.

### Result files and import contract

Define the file contract before developing analysis and visualization independently:

- Standard GeoJSON/GeoTIFF outputs remain the scientific deliverables.
- A versioned manifest will describe layer paths, units, coordinate systems, geographic bounds, and the dataset origin. Include grid information, spectral windows, and processing settings needed to interpret the results.
- An exported folder or ZIP will contain the manifest and referenced assets. The app will import it at runtime rather than embed one dataset in its binary.
- Viewer-specific assets may accompany the standard outputs, but must be reproducibly generated from them.
- Keep analytical results in their **original coordinates**. Store any demo relocation separately in configuration and apply it only for presentation.

### Native iPad viewer

The proposed stack is **SwiftUI** for controls, **RealityKit** for rendering, **ARKit** for tracking and supported depth features, and **Core Location** for location and heading. Normal development requires a Mac with Xcode, device signing, and the demonstration iPad.

One app can provide a miniature geographic 3D view and a full-scale outdoor AR view. A separate custom web viewer is optional. QGIS or another existing viewer can support initial geographic inspection.

Core controls should include layer selection, opacity, legends with units, selected-location details, import controls, and positioning/tracking status. Keep total dose rate and radionuclide count-rate layers clearly distinguished.

## Analysis choices and pitfalls

Candidate radionuclides and their main gamma lines are supplied by the assignment:

| Radionuclide | Main lines (keV) |
| --- | --- |
| Co-57 | 122.1, 136.5 |
| Co-60 | 1173.2, 1332.5 |
| Cs-137 | 661.7 |
| Ir-192 | 296.0, 308.5, 316.5, 468.1 |

**Manual identification is allowed.** Inspect spectra with InterSpec, justify presence/absence decisions, and place the selected energy windows in configuration. Automatic identification is optional. A wrong positive identification is penalized as much as a missed radionuclide, so validate supporting lines and inspect hotspot spectra as well as the whole-area sum.

For each location, estimate net photopeak count rate as:

```text
net count rate [counts/s]
    = (peak-window counts - estimated continuum counts) / 180 s
```

Estimate continuum beneath each peak from suitable side windows or another justified method. Account for window widths, nearby peaks, and the broad response of the NaI detector. Simple side-window subtraction can be biased by overlapping lines, so validate the selected windows rather than treating it as complete spectral separation.

- Do not convert net counts/s into activity in Bq or dose rate without the additional detector response information such conversions require.
- Preserve negative background-subtracted estimates internally; explain any clipping used only for display.
- Counts are noisy. Justify aggregation or smoothing and retain raw values because smoothing can suppress hotspot maxima or remove contour regions.
- Reconstruct grid orientation from coordinates and verify the raster and CSV agree spatially.
- Export standard GeoJSON in WGS84 longitude/latitude. Use explicit transformations from EPSG:3045 and check axis order; for pyproj, use `always_xy=True` with easting/northing inputs.
- Use correctly labeled scales. The requested dose contours are visualization thresholds, not a complete assessment of whether a location is safe.

## iPad positioning and LiDAR

GPS establishes geographic position, the compass supplies heading, and ARKit tracks local motion. LiDAR can help with nearby surfaces, depth, and supported occlusion features. It does **not** provide survey-grade global positioning or a terrain model for the entire site.

Precise Location permission is not a guarantee of centimetre-level accuracy. Verify the exact iPad's positioning hardware, reported location/heading accuracy, and AR capabilities outdoors. Do not assume Apple geographic tracking is available at the demonstration location.

The proposed approach is to initialize a local coordinate frame from geographic position and heading, then use ARKit for smooth relative movement. Avoid applying every noisy GPS update directly to all rendered geometry. Define how subsequent corrections, tracking loss, and session restarts are handled.

Manual origin/heading calibration may supplement GPS and compass, but cannot replace the required geographic placement. Display positioning quality and make any calibration explicit. Validate camera height, ground placement, drift, and visibility while walking.

The assignment allows relocating the simulated site by **translation and rotation only**. Outdoor scale must remain 1:1. Miniature scaling is appropriate for the separate tabletop demonstration.

For Level 4, obtain suitable terrain and orthophoto assets with documented sources and licences. A nearby LiDAR mesh alone does not satisfy that geographic visualization requirement. Prefer local processing and assets; keep precise device location on the device and do not log it or send it to telemetry. Document any external imagery/terrain services and their network requirements.

## Implementation plan

All milestones below are planned and remain incomplete.

### 1. Prove the device workflow and AR placement

- Confirm access to a Mac, Xcode, device signing, and the exact iPad hardware.
- Run a minimal native app on the iPad with camera, location, and heading permissions.
- Place a correctly sized virtual square at a known outdoor location and walk around it.
- Record observed alignment, heading, drift, and tracking failures. Decide whether calibration and the available sensors make Level 5 practical.
- Establish an isolated development/test setup that uses copied or synthetic inputs and writes outputs to a separate directory, without modifying source datasets or real user data.

**Exit condition:** an outdoor device demonstration and a documented way to develop and verify the project safely.

### 2. Establish the shared file contract and one end-to-end slice

- Specify configuration, standard exports, the versioned manifest, and the import package.
- Load the supplied dataset, derive its grid, and verify coordinates and units in QGIS.
- Generate one real dose contour and import it into the iPad app.
- Check that the same geometry appears in the expected geographic position and at the expected size.

**Exit condition:** one reproducible result travels from raw data to the actual device without hard-coded geometry.

### 3. Complete the analysis deliverables

- Produce the geographic overview and all applicable dose contour levels.
- Plot the summary spectrum and inspect candidate radionuclides with InterSpec.
- Seek mentor feedback on peak identification and continuum subtraction early.
- Generate per-radionuclide net count-rate maps, figures, and presence/absence explanations.
- Provide a single configuration-driven command with pinned dependencies.

**Exit condition:** Levels 0 through 3 have documented, reproducible outputs, with justified scientific choices.

### 4. Complete the iPad visualization

- Import arbitrary valid output packages without rebuilding the app.
- Implement readable layers and legends for the dose raster, contours, and radionuclide maps.
- Add the terrain/orthophoto 3D overview and full-scale outdoor AR mode.
- Implement explicit demo relocation, positioning status, calibration, and tracking recovery.
- Verify the outdoor experience on the actual iPad, including all required layers.

**Exit condition:** both visualization demonstrations can be repeated from documented instructions.

### 5. Rehearse the hidden-dataset evaluation and submit

- Run the pipeline in a clean environment from the README alone.
- Use a modified or synthetic second dataset to check that paths, grid properties, thresholds, and spectral windows are configurable.
- Import the new results into the app without code edits or a rebuild.
- Verify coordinate conversions, contour geometry, spectral calculations, and source-to-viewer consistency with meaningful checks and independent reference tools.
- Document actual installation, run, import, and calibration steps, supported hardware, limitations, and data sources.
- Record the tabletop and outdoor demonstrations and provide every required deliverable.
- Complete the licensing and accurate AI-use declaration before submission.

**Exit condition:** another person can reproduce the analysis and load its results by following the README without asking the team for missing steps.

Work can proceed independently after the file contract is agreed: analysis, iPad visualization, AR positioning, and integration/documentation. AI-assisted work should have explicit inputs, outputs, and acceptance checks. Human review and mentor feedback should validate scientific interpretation; real device testing must validate AR behavior.

## Useful open-source projects

| Project | Intended use |
| --- | --- |
| [InterSpec](https://github.com/sandialabs/InterSpec) | Independent spectrum inspection and peak analysis; recommended by the assignment |
| [QGIS](https://github.com/qgis/QGIS) | Checking geographic alignment, rasters, contours, and exported files |
| [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) | Optional browser map/terrain viewer if it becomes useful |
| [CesiumJS](https://github.com/CesiumGS/cesium) | Alternative geographic 3D viewer; terrain and imagery sources must be selected separately |
| [LocAR.js](https://github.com/AR-js-org/locar.js) | Browser location-based AR alternative if the native approach is unsuitable |
| [AR.js](https://github.com/AR-js-org/AR.js) | Broader browser AR examples and alternative approaches |

These are reference tools and options, not installed dependencies or a requirement to integrate every project. Preserve applicable licences and notices when reusing code or assets.

## Submission and licensing

The assignment requires a public repository with a complete README, configuration, pinned dependencies or a reproducible environment, analysis results, and demonstration links. Large videos should be hosted separately and linked from the repository. Check [INFO.md](INFO.md) for deadlines and submission instructions.

- Project code is released under MIT; see [LICENSE](LICENSE).
- The supplied Task 4 data are CC BY-SA 4.0. This README and project documentation/results derived from the assignment and data are licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Credit the HackFJFI 2026 Task 4 authors and preserve the assignment acknowledgements.
- [AI_USE.md](AI_USE.md) is currently a template. Before submission, replace it with an accurate account of which AI tools were used, for what, and how, as required by the assignment.
- Keep secrets, device signing material, precise device-location logs, and large generated development artifacts out of version control. Retain the required submission results and preserve third-party notices.
