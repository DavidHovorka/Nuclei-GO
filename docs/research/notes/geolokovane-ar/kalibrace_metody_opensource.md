# Aligning a geolocated AR overlay outdoors: calibration methods and open-source projects (focus: heading error)

Context: Swift + ARKit + RealityKit, iPad Pro Cellular (GNSS + LiDAR), no RTK, 100 × 100 m overlay at 1:1, target ≤0.5 m / ≤1° after calibration, ~1 day to build, team can place stakes/markers, and the data may be moved by a rigid shift+rotation.

## 1. Two-point / multi-point calibration (ground control points, Kabsch/Umeyama)

### Takeaway
Tapping 2+ physical stakes in AR (LiDAR raycast) and solving a 2D rigid transform (Kabsch/Umeyama) is the only quick method that can plausibly reach ≤1° / ≤0.5 m. It only works if the stake positions in the data frame come from **tape-measured / laid-out geometry, not from iPad GPS**. Phone GPS error (~5–13 m) over a 100 m site gives heading errors of several degrees or more.

### Cited findings
- The Kabsch–Umeyama algorithm finds the rotation that minimises RMSD between two paired point sets. It works through an SVD of the cross-covariance matrix of the centred point sets. A rigid motion is φ(q)=Uq+t with det(U)=+1, which excludes reflection. — [Wikipedia: Kabsch algorithm](https://Www.wikipedia.org/wiki/Kabsch_algorithm); [Lawrence, Bernal, Witzgall (NIST) 2019, arXiv 1902.03138](https://arxiv.org/abs/1902.03138v4)
- The NIST paper gives a purely algebraic justification and shows the rigid-motion problem reduces to the constrained orthogonal Procrustes problem. — [NIST J. Res. 124.028](https://nvlpubs.nist.gov/nistpubs/jres/124/jres.124.028.pdf)
- Smartphone GPS accuracy: the iPhone 6 averaged 7–13 m horizontal error in an urban static study. Another study of the iPhone 4 found ~59% of points within 5 m and ~98% within 10 m. High-sensitivity phones showed a median static outdoor error of 5.0–8.5 m. — [Merry & Bettinger 2019, PLOS ONE (PMC6638960)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6638960/)
- CoreLocation updates arrive "every 1-15 seconds" with accuracy anywhere from ~150 m to 4 m. ARKit-CoreLocation carries the best recent fix forward using AR-tracked motion and gets "about 4m of accuracy". — [ARKit-CoreLocation README](https://github.com/AndrewHartAR/ARKit-CoreLocation)
- Two iPhones at the same spot have reported accuracies of ~30 m and ~5 m. — via [PMC6638960 search context / Apple forum 671278](https://developer.apple.com/forums/thread/671278)
- Averaging over collection periods did little to the mean error in the urban iPhone study, because bias such as multipath dominates. — [Merry & Bettinger 2019](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6638960/)

### Inferences (geometry, my own calculation)
- Heading error from two points with position error e at baseline L: θ ≈ atan(e/L). If both endpoints have independent error σ, the angular σ is about √2·σ/L.
  - 1 m error over a 30 m baseline gives ≈1.9°. 0.5 m over 30 m gives ≈0.95°. 0.25 m over 30 m gives ≈0.5°.
  - At the far corner of a 100 m overlay, 1° of heading error moves content by ≈1.75 m (100 m · tan 1°). At 50 m from the pivot it is ≈0.87 m. **Meeting ≤0.5 m at 100 m therefore needs ≈0.3° or better.** That is achievable only with stakes measured to cm–dm and tapped precisely.
  - With GPS-derived control points (σ≈3–5 m, biased), the baseline would need to be hundreds of metres for 1°, which is impossible within 100 m. Averaging GPS readings reduces random noise but not the multipath bias.
- **Recommended recipe:** Since the data may be rigidly relocated, define the site frame by the stakes themselves.
  1. Put stake A at the data origin and stake B 30–80 m away along the data's x-axis, measured with tape or a laser. Optionally add stake C off-axis for a check or a 3-point least-squares fit.
  2. In ARKit, use `.gravity` world alignment (not `.gravityAndHeading`) so the compass plays no part.
  3. Raycast-tap each stake. Use LiDAR scene depth or a horizontal plane, and use a crosshair at screen centre rather than a finger tap for precision.
  4. Solve the 2D Kabsch fit (yaw plus translation in the x–z plane). Keep y from the ground plane.
  5. Anchor the content root with an `ARAnchor`/`AnchorEntity` at stake A.
  6. Show the residual at the third stake as a quality metric.
  - GPS is then needed only to choose the site, or not at all.
- Tap at the farthest stake you can see. Walking to each stake before tapping reduces raycast error from oblique viewing.
- 3+ points give a residual (RMS) you can show the user as "calibration quality". With 2 points the fit is exact and cannot detect a mistake.

### Gaps
- I found no published study that measures tap-on-stake raycast precision with iPad LiDAR outdoors. Expect cm–dm, but measure it on site.
- I found no source specifically about the optimal number of points for AR GCP registration.

## 2. Heading from magnetometer vs GNSS track vs sensor fusion; avoiding jumping content

### Takeaway
The magnetometer gives roughly 10–20° of real-world error and up to 15° "at best" on iPhone per AR library authors. GNSS-track heading (VIO displacement vs GNSS displacement) is better but needs tens of metres of walking and still inherits several metres of GPS error. Neither reaches 1° in a day's work. For stable content, calibrate once and **freeze** the transform rather than continuously re-fusing GPS.

### Cited findings
- **Magnetometer:**
  - ARKit-CoreLocation: the iPhone True North calibration "has an accuracy of 15º at best". The library offers manual nudging (`moveSceneHeadingClockwise/AntiClockwise`, `useTrueNorth=false`) and suggests aligning to a landmark due north. — [ARKit-CoreLocation README](https://github.com/AndrewHartAR/ARKit-CoreLocation)
  - Snap Spectacles engineering: raw magnetometer noise gives "about 10-20 degrees heading error". — [Snap Eng: World-scale Outdoor AR Tracking with GNSS](https://eng.snap.com/specs_gnss)
  - Blum et al. (MobiQuitous 2012): mean compass errors of roughly 10–30° in real-world AR use, with large standard deviations. — [Blum et al. 2012](https://srl.mcgill.ca/publications/2012-MOBIQUITOUS.pdf)
  - ESA NavISP slides: calibrated device heading RMSE of ~1.2° (iPhone 8 Plus), ~2.9° (iPhone SE) and 3.9–9.3° (Android) under test conditions. One table entry looked implausible to the search summariser, so treat these as lab-ish best cases. — [ESA NavISP](https://navisp.esa.int/uploads/files/documents/5de90e1a2adb3173604445.pdf?v=554051)
  - One developer measured iPhone 7 Plus compass error of 10–25°, never below 10°. — [Apple forum 113165](https://developer.apple.com/forums/thread/113165)
  - Magnets in an iPad cover skew the heading, because the magnetometer is the primary absolute-heading source even in fused CoreMotion. — [Apple forum 810730](https://developer.apple.com/forums/thread/810730)
  - Geological fieldwork reported smartphone compass azimuth errors of up to 90° in worst cases. — [ISPRS Annals V-1-2020-181](https://isprs-annals.copernicus.org/articles/V-1-2020/181/2020/isprs-annals-V-1-2020-181-2020.pdf)
- **ARKit `.gravityAndHeading` drift:** A developer reported the heading alignment drifting "drastically" after turning through full circles. The only fixes were resetting the session and re-localising, or manual recalibration against visual reference POIs. The thread has no accepted answer. — [Apple forum 739065](https://developer.apple.com/forums/thread/739065)
- **Heading from motion (GNSS + VIO):**
  - Snap fuses VIO relative motion with GNSS positions in a graph-based optimiser, together with the magnetometer. They convert LLA to a local tangent plane. The magnetometer is used only until heading-from-motion is informative, which needs "sufficient displacement or velocity" and takes "a bit of time, especially for pedestrian use-cases". They publish no quantitative accuracy because they have no ground truth. — [Snap Eng](https://eng.snap.com/specs_gnss)
  - Instagram-World-Scale-AR (Unity, open source): the angle between the AR displacement vector and the GPS displacement vector gives the AR-to-true-north offset, and the compass is avoided. A "synchronization node" is added only when both deltas exceed `MinimumDeltaDistance`. `AverageHeadingAlignmentStrategy` keeps a moving average of the last `MaxSamples` headings, rejects outliers beyond `IgnoreAngleThreshold`, and lerps the world root at `LerpSpeed`. The author calls it "a bit of a hack". Reported: ARKit drifts "after just a few meters", noticeably after ~50 m, with ~10 m average accumulated drift at 5 m GPS accuracy. Users are told to walk in a straight line for calibration. — [ufktvfk/Instagram-World-Scale-AR](https://github.com/ufktvfk/Instagram-World-Scale-AR)
  - WalkCompass (UIUC): walking-direction estimation reached a median error under 8° across 15 environments, versus up to 26° for the raw compass. — [WalkCompass paper](https://sinrgwebpage.web.illinois.edu/papers/walkcompass.pdf)
- **Smoothing approaches:**
  - AR.js location-based uses exponential smoothing of device rotation angles, with `smoothingFactor` k≈0.1 best in their tests. — [AR.js location-based docs](https://ar-js-org.github.io/AR.js-Docs/location-based)
  - Unity AR+GPS Location `ARLocationOrientation` has a low-pass heading filter (≈100 suggested, 0 disables it) and a manual true-north offset. — [ARLocationOrientation.cs](https://github.media.tuwien.ac.at/ywang/StreetForum/src/main/Assets/ARLocation/Scripts/Components/ARLocationOrientation.cs)
- **Academic fusion work:**
  - The MDPI Remote Sensing 15(15):3709 (2023) paper estimates true-north heading for AR geo-registration with RTK-GPS plus visual-inertial fusion on low-cost hardware. It relies on RTK, which is out of scope. The full text was not retrievable (403). — [MDPI 2072-4292/15/15/3709](https://www.mdpi.com/2072-4292/15/15/3709)
  - Tightly coupled GNSS/VIO: [Sensors 2022, PMC9102579](https://pmc.ncbi.nlm.nih.gov/articles/PMC9102579)

### Inferences
- **Content jumps when** the GPS→AR transform is re-estimated on every location update. Content stays stable when the transform is computed once at calibration and then frozen, relying on VIO alone. Over a 100 m site, VIO drift (see section 4) is the remaining error. Add a "re-calibrate" button (re-tap stakes) instead of continuous GPS fusion. If continuous correction is used, rate-limit it, reject outliers and lerp, following the Instagram-World-Scale-AR pattern.
- GNSS-track heading: walking L metres with ~3–5 m GPS error gives an angle error of roughly atan(5/L). Even at L=100 m that is ~3°. **Not suitable for the ≤1° target**, but fine as an automatic fallback when no stakes are available.
- Remove the iPad Smart Folio/magnetic cover if the compass is used at all.

### Gaps
- I found no published number for the walking distance needed for heading-from-motion convergence (Snap does not quantify it).

## 3. Visual markers (ArUco/QR/image anchors) and VPS

### Takeaway
An `ARReferenceImage` printed on a board and placed at a stake gives a precise position and yaw at that one point. A single marker has a short lever arm (marker size ≈0.3–1 m), so its yaw error propagates over 100 m. **Two markers far apart (or one marker plus one tapped stake) beat one marker.** Apple and Google VPS are unlikely to help at a Czech field site.

### Cited findings
- Developers report that a single image anchor gives little gain over campus-size areas. World tracking accuracy degrades with distance from known references, so the advice is to distribute several anchors to re-anchor. Outdoors, foliage and lighting hurt relocalisation, and guiding the user to a reference image is recommended over saved world maps. — [Apple forum 820424](https://origin-devforums.apple.com/forums/thread/820424)
- Construction-AR thread: the model "slides" as the user moves. Suggestions include an external GNSS receiver, Geospatial API or GIS frameworks, and an acknowledgement that ARKit does not match survey-grade tools. — [Unity discussions](https://discussions.unity.com/t/how-to-ar-tracking-for-construction/1537948)
- **ARKit `ARGeoTrackingConfiguration` / `ARGeoAnchor`:** matches the camera image against Apple Look Around imagery and needs a network connection. It is available only in listed cities, so check with `checkAvailability`. Early coverage was US metro areas only. I found no confirmation of Czech coverage. — [Apple: Tracking geographic locations in AR](https://developer.apple.com/documentation/arkit/tracking-geographic-locations-in-ar.md); [Apple forum 670260](https://developer.apple.com/forums/thread/670260)
- **ARCore Geospatial API (also has an iOS SDK):** typical VPS accuracy is ≈5 m position and ≈5° rotation. Sample thresholds are 10 m and 15° heading. Sub-metre and sub-degree accuracy is quoted only where VPS localises well (Jetpack XR docs). Coverage roughly follows Street View, and without VPS it falls back to GPS and compass. — [Google ARCore Geospatial docs](https://developers.google.com/ar/develop/c/geospatial/enable); [Android XR Geospatial](https://developer.android.com/develop/xr/jetpack-xr-sdk/arcore/geospatial)

### Inferences
- Marker yaw from ARKit image tracking on a 0.5 m board: if corner detection is off by ~1 cm, yaw is off by about atan(0.01/0.5) ≈ 1.1°, which gives ~2 m at 100 m. So use markers as **position** references at two distant stakes and derive yaw from the baseline between them, as in section 1.
- VPS (Google) at a rural or field site probably has no Street View geometry. Expect GPS+compass quality (~5 m / ~5–15°). It is not worth the SDK integration cost in one day.

### Gaps
- I found no measured accuracy for ARKit image-anchor pose outdoors.
- Whether Geospatial VPS works at the demo site is unknown. Google's VPS availability check would answer it.

## 4. Terrain/height handling and VIO drift over the site

### Takeaway
Use ARKit gravity alignment, take the ground height from LiDAR raycasts or plane detection at each stake, and drape the overlay onto the detected ground or LiDAR mesh. Ignore GPS altitude and the geoid: they are irrelevant once the frame is defined by tapped stakes. The residual error is VIO drift, roughly on the order of 1% of distance travelled.

### Cited findings
- A study comparing four proprietary VIO systems found ARKit the most stable and accurate, with relative pose error ≈0.02 m/s. — [arXiv 2207.06780 / NSF PAR 10358173](https://par.nsf.gov/servlets/purl/10358173)
- A mobile-mapping study states that state-of-the-art smartphone AR frameworks reach roughly 1% of the distance travelled. The framework is not named in the snippet. — [ISPRS Annals V-2-2020-741](https://isprs-annals.copernicus.org/articles/V-2-2020/741/2020/isprs-annals-V-2-2020-741-2020.pdf)
- Hologram drift after walking away and returning: mean 4.8 cm on ARCore and 25.1 cm on ARKit, in a small indoor setup. — [Here to Stay, arXiv 2109.14757](https://ar5iv.labs.arxiv.org/html/2109.14757)
- Apple forums (iOS 26.4+): reproducible world-tracking drift regression on LiDAR devices, later reported as largely resolved on newer iOS versions, though alignment inconsistencies remain. — [Apple forum 827240](https://developer.apple.com/forums/thread/827240); [Apple forum 833040](https://developer.apple.com/forums/thread/833040)
- ARKit-CoreLocation notes that ARKit "occasionally gets confused as the user is walking" and can misjudge walking direction after a short distance. — [ARKit-CoreLocation README](https://github.com/AndrewHartAR/ARKit-CoreLocation)

### Inferences
- 1% drift over 100 m of walking is about 1 m, which exceeds 0.5 m. **Mitigations:**
  - Re-tap the nearest stake to re-translate the overlay. This is cheap with stakes on a grid, e.g. every 30–50 m.
  - Calibrate from the middle of the site.
  - Keep the iPad tracking: avoid covering the camera and avoid fast spins.
  - Check the iOS version for the LiDAR drift regression.
- **Height:** raycast against `.estimatedPlane` / `existingPlaneGeometry`, or the LiDAR scene mesh (`sceneReconstruction = .mesh`), at each stake and grid node. For a 1:1 heatmap on the ground, project the texture onto the ground mesh or a plane. GPS altitude (vertical error usually larger than horizontal) and geoid/ellipsoid offsets (tens of metres in Central Europe) matter only if you place content by absolute altitude, so avoid that.

### Gaps
- I found no source with ARKit outdoor drift expressed as a percentage of distance specifically for iPad Pro LiDAR.
- I found no DEM/geoid-specific AR sources (not searched further, because it is not needed for the stake-based approach).

## 5. Open-source projects: what they do and their known issues

### Takeaway
None of the open-source geo-AR libraries solves heading to ≤1°. They all rely on compass or GPS-track heading with smoothing and offer manual nudge or offset controls. For this project, a small custom stake-tap + Kabsch implementation in Swift (~100–200 lines) is faster and more accurate than integrating any of them.

### Cited findings
- **ARKit-CoreLocation (AndrewHartAR / Project Dent, Swift, iOS):**
  - Places SceneKit nodes at lat/lon and is labelled experimental.
  - True-north accuracy is "15º at best". Manual heading nudging is available, and tap-to-adjust is in the demo but disabled.
  - Location estimate is the best recent GPS fix propagated by AR motion, "about 4m", "accurate up to about 100m".
  - Known issue: ARKit confusion while walking.
  - Uses SceneKit, not RealityKit.
  - [GitHub](https://github.com/AndrewHartAR/ARKit-CoreLocation)
- **LocAR.js (successor to AR.js location-based, three.js, web):**
  - Early stage. The tutorial says sensors can be miscalibrated on some devices.
  - A calibration tool is planned but not released, and the authors are considering a per-device fixed bearing offset.
  - The older AR.js had exponential rotation smoothing (k≈0.1).
  - [locar.js GitHub](https://github.com/ar-js-org/locar.js); [LocAR tutorial part 2](https://ar-js-org.github.io/locar.js/tutorial/part2.html); [AR.js location-based docs](https://ar-js-org.github.io/AR.js-Docs/location-based)
- **Unity AR+GPS Location (asset; `ARLocationOrientation`):**
  - Heading low-pass filter, a `UseRawUntilFirstAverage` option, Android tilt compensation, and a true-north offset.
  - [Source mirror](https://github.media.tuwien.ac.at/ywang/StreetForum/src/main/Assets/ARLocation/Scripts/Components/ARLocationOrientation.cs)
- **Instagram-World-Scale-AR / Mapbox-ARKit-Unity lineage (Unity):**
  - GPS-vs-AR displacement heading, moving average plus outlier rejection plus lerp.
  - Known issues: ~10 m accumulated drift, manual calibration is error-prone, it ignores ARKit tracking state, and it needs a new session after tracking loss.
  - [GitHub](https://github.com/ufktvfk/Instagram-World-Scale-AR); [mapbox-ar-unity mirror](https://gitee.com/GrayDonne/mapbox-ar-unity)
- **Niantic Lightship/NSDK:** experimental drift mitigation, including anchor update smoothing, which needs Continuous Localization and VPS-mapped locations. — [Niantic location manager docs](https://nianticspatial.com/docs/nsdk/how-to/vps/location_manager/)
- **Google ARCore Geospatial (Android + iOS SDK):** ~5 m / ~5° typical, VPS-dependent. — [docs](https://developers.google.com/ar/develop/ios/geospatial/enable)
- **Apple WWDC20 sample "Tracking Geographic Locations in AR"** (`ARGeoAnchor`, city-limited). — [mirror](https://github.com/artemnovichkov/wwdc20-samplecode/blob/master/TrackingGeographicLocationsInAR)

### Inferences: decision matrix for a 1-day build

| Method | Expected accuracy at 100 m | Effort | Verdict |
|---|---|---|---|
| Compass (`.gravityAndHeading`) + GPS | 5–15 m, 10–20° | very low | Fallback/demo only |
| GPS-track heading (walk 50–100 m) + freeze | ~3–5 m, ~3–6° | low–medium | Automatic fallback |
| ARCore Geospatial / ARGeoTracking | ~5 m/5° (VPS probably unavailable at the site) | medium | Skip |
| Manual nudge sliders (rotate/shift until stakes line up) | ~0.5–1 m, ~0.5–1° if well done | very low | Good backup UI |
| **2–3 measured stakes, LiDAR raycast taps, 2D Kabsch, frozen anchor, re-tap to correct drift** | **~0.1–0.5 m, ~0.2–0.5° with a 50–80 m baseline** | low (~half a day) | **Recommended** |
| Image markers at 2 distant stakes (position only) + baseline yaw | similar to above, more robust tapping | medium | Optional upgrade |

The accuracy figures in this table are my geometric estimates from sections 1–4, not measured values.

### Gaps
- I did not fetch individual GitHub issue threads from ARCore-Location (Android) or Mapbox/MapLibre AR experiments. Their known problems are likely the same compass/GPS issues, but that is unverified.
- I found no Cesium + AR project with documented outdoor accuracy.
