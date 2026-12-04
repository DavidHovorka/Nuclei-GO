# Commercial / industrial geolocated outdoor AR (GIS, utilities, construction): placement and heading accuracy

Scope note: research done 2026-12-04, about 17 search/fetch calls. Vendor docs dominate the sources. Several sources (Esri Community threads, Augview pages, the AAU SUE paper PDF) could not be read in full (403, empty page, or binary PDF without a text extractor). Those are listed under Gaps. Hackathon context throughout: iPad Pro Cellular with built-in GNSS and LiDAR, no RTK, a 100 x 100 m map in EPSG:3045, target of 0.5 m or better after calibration.

## 1. Claimed positional and heading accuracy: phone/tablet GNSS alone vs. RTK receivers

### Takeaway
Every vendor that publishes a cm-level number ties it to an external RTK GNSS receiver: Trimble DA2/Catalyst gives "1-2 cm" with VRS Now, Leica FLX100 gives "0-2 cm", vGIS requires RTK of 0.05 m or better, and Pix4Dcatch RTK Fixed gives "a few cm". With the device's built-in GPS, vendors and field tests report errors of "several metres", unstable placement and constant manual corrections. Phone-only heading is called the weak point, and no vendor publishes a number for it.

### Cited Findings
- Trimble SiteVision FAQ: with GNSS and good VRS Now coverage, positions and models can be "as accurate as 1-2 cm (0.4-0.8 in)". GNSS accuracy depends on the hardware (DA2 or HPS2) and the correction source. Model placement accuracy depends on the placement method, the initial calibration and, indoors, on drift. — [Trimble SiteVision FAQ](https://geospatial.trimble.com/en/products/trimble-sitevision/faqs)
- SiteVision Pro includes a "Catalyst for SiteVision" subscription that gives cm accuracy with the DA2/HPS2 receiver. Offline, it falls back to satellite RTX or SBAS, which "may be less accurate". — [Trimble SiteVision FAQ](https://geospatial.trimble.com/en/products/trimble-sitevision/faqs)
- Trimble's own SiteVision blog says the low accuracy of phone GNSS and compass makes it hard to make things line up in the real world. Trimble's fix is to derive heading from a GNSS vector built from several points while moving. — [Trimble SiteVision blog, "Part 2: ... Centimeter Accuracy"](https://sitevision.trimble.com/?p=2033) (search snippet; the URL now redirects to the product page)
- SiteVision IMU orientation status is green when the estimated Heading Accuracy is under 2°. Above 2° it turns yellow and asks you to re-initialize. — [SiteVision user guide: Orientation Status](https://sitevision.trimble.com/user-guide-for-windows/OrientationStatus.html) (search snippet)
- Leica Zeno FLX100 smart antenna with a tablet (vGIS-type AR, Esri Suisse field test, 2021, vendor blog): 0-2 cm deviation, a real hydrant aligned "nearly identically" with its digital twin, and no manual adjustments needed. The same tablet on internal GPS only showed a deviation of "several metres". Positioning was "difficult and unstable" and needed "frequent manual adjustments to position, altitude, and direction". **Older (2021)**. — [Hexagon blog](https://blog.hexagongeosystems.com/leica-zeno-flx100-augmented-reality-for-construction/)
- vGIS GNSS setup guide: RTK corrections must give 0.05 m (0.2 ft) or better. GGA must be set to 5 or 10 Hz (10 Hz for Zeno Connect). Tilt compensation ON is recommended. — [vGIS GNSS configuration guide (Adobe Express page)](https://new.express.adobe.com/webpage/8RZWEOPTbNGl2)
- Leica's partner page markets vGIS as offering "centimeter-level positioning accuracy" when paired with Leica GNSS. Bad Elf markets vGIS as aiming at "survey-grade" accuracy on consumer devices, with calibration methods "with or without external hardware". Both are marketing; no measured number is given for phone-only use. — [Leica vGIS partner page](https://leica-geosystems.com/products/gis-collectors/gis-partners/vgis); [Bad Elf vGIS page](https://www.bad-elf.com/pages/vgis)
- Pix4Dcatch signal indicator: RTK Fixed gives "a few centimeters" and RTK Float gives about 1 m (3 ft). With GCPs, absolute accuracy is about the GCP error. — [Pix4D signal quality indicator](https://support.pix4d.com/hc/en-us/articles/5056167521949-How-to-interpret-the-Signal-quality-indicator-dialog-PIX4Dcatch); [Pix4Dcatch FAQ](https://support.pix4d.com/hc/en-us/articles/360043331092)
- Esri ArcGIS Maps SDK, "World" tracking mode: "Tracking accuracy depends on the accuracy of the GPS signal". Manual calibration of camera heading and elevation "may be required". — [Esri Kotlin toolkit WorldScaleTrackingMode](https://developers.arcgis.com/kotlin/toolkit-api-reference/arcgis-maps-kotlin-toolkit/com.arcgismaps.toolkit.ar/-world-scale-tracking-mode/index.html)
- Esri samples: "on-device compasses have limitations", so calibration is often necessary, and small heading errors can noticeably misplace scene content. — [Esri Swift sample: Augment reality to navigate route](https://developers.arcgis.com/swift/sample-code/augment-reality-to-navigate-route)
- Augview (older vendor material) says consumer tablets and phones lack a GNSS sensor able to give cm accuracy. Augview offers a software-defined GNSS receiver as an alternative. — [Utility Magazine: Centimetre accuracy with AR](https://utilitymagazine.com.au/centimetre-accuracy-with-augmented-reality/) (search snippet; the page itself returned 403)
- Regulatory context for utilities: France requires 40 cm for surveying new underground networks, and Germany recommends 20 cm. — from a search summary of AR-for-utilities literature; primary source not verified (see Gaps)

### Inferences
- With the iPad's built-in GNSS (typically several metres of error), ≤0.5 m **cannot come from GNSS**. It must come from local calibration against known points, with GNSS used only as a coarse initial guess. This matches what every commercial product does when no RTK is available (SiteVision "Manual/Marker/Measured", Esri "local mode", vGIS "walk calibration").
- Heading error is the dominant term for a 100 x 100 m overlay. At 1°, the lateral error is about 1.7 m at 100 m and about 0.87 m at 50 m. To stay ≤0.5 m across the whole map, heading must be good to roughly 0.3-0.5°. A compass (typically several degrees) cannot do this. A two-point calibration with points ~50-100 m apart can: at a 70 m baseline, 0.3 m of point error gives about 0.25° of heading error.

### Gaps
- No vendor publishes a heading (azimuth) accuracy figure for phone/tablet-only operation. The only numeric heading spec found is Trimble's IMU "<2°" green threshold, which applies to the DA2/IMU hardware and not to a phone compass.
- No independent measured accuracy for vGIS walk calibration with internal GPS was found.
- Emlid Reach and Bad Elf Flex accuracy specs were not looked up directly. They are listed only as vGIS-supported receivers.

## 2. How they solve heading

### Takeaway
There are four patterns: (a) **GNSS vector while moving** (Trimble SiteVision IMU initialization; vGIS "walk calibration" along an AR line), (b) **two or more known control points**, giving both position and orientation (SiteVision Measured Placement; Trimble site calibration recommends ≥3 points), (c) **manual heading slider/joystick** on top of compass or GPS (Esri CalibrationView), (d) **VPS** (Esri Geospatial mode via Google ARCore Geospatial; needs Street View coverage). QR/printed markers (SiteVision Marker placement) are used when there is no GNSS.

### Cited Findings
- SiteVision Measured Placement: you measure two known positions (e.g. control points) and associate them with the same positions in the model. This gives position and orientation. It requires high-accuracy GNSS (green status). After confirming, "walk 10 meters (10 yards) to align the model to the line between the two points". — [SiteVision: Placing a model, Measured placement](https://sitevision.trimble.com/user-guide-for-windows/PlacingAModel_Measured.html); [SiteVision Pro help](https://help.fieldsystems.trimble.com/sitevision-pro/placing-a-model-measured.htm) (search snippets)
- SiteVision placement methods listed in the FAQ:
  - **Automatic**: high-accuracy GNSS plus a defined CRS or site calibration file.
  - **Measured**: a two-point calibration, saved for later sessions.
  - **Manual**: screen gestures, no GNSS, "drift can occur", lasts for the session only.
  - **Marker**: a printed QR code linked to a model location.
  - **Component**: a QR code, or picking 3 matching points in model and world.

  — [Trimble SiteVision FAQ](https://geospatial.trimble.com/en/products/trimble-sitevision/faqs)
- SiteVision heading comes from a GNSS vector built from multiple points while moving (IMU initialization), and the Heading Accuracy is shown. The camera alignment compensates for the camera bracket not being perpendicular to the pole mount. Trimble recommends doing it every session, and it depends on a good IMU init. — [SiteVision: Aligning the camera](https://sitevision.trimble.com/user-guide-for-windows/AlignCamera.html); [Orientation Status](https://sitevision.trimble.com/user-guide-for-windows/OrientationStatus.html) (search snippets)
- Trimble site calibration (SiteWorks/Access, survey practice): use a multi-point calibration of at least 3 points where possible. Use 2 points only when only a baseline of two is available. "Widespread control that covers the entire site is good; narrow-based control around a corridor is not as good". Trimble Access recommends at least 4 points (maximum 200). — [Trimble SiteWorks: Calibrating the site](https://help.fieldsystems.trimble.com/siteworks/en/measuring-gnss-calibrating-the-site.htm); [Trimble Access: Site calibration](https://help.fieldsystems.trimble.com/trimble-access/latest/en/site-calibration.htm) (search snippets)
- vGIS calibration with GNSS has 3 steps: wait for the green light in the accuracy bubble, walk along the AR line drawn on the ground (walk calibration), and keep the antenna fixed relative to the device for the whole session. Heading is only addressed through the walk calibration; there is no separate compass calibration. — [vGIS GNSS configuration guide](https://new.express.adobe.com/webpage/8RZWEOPTbNGl2)
- Esri WorldScaleSceneView CalibrationView: sliders for heading and elevation. The heading slider works like a joystick (the further from centre, the faster it rotates). The calibration UI should stay reachable while walking, because heading errors become more noticeable as you walk. While calibrating, the ground surface is shown at 0.6 opacity (0 otherwise) to help alignment. — [Esri Swift sample: navigate route](https://developers.arcgis.com/swift/sample-code/augment-reality-to-navigate-route)
- Esri hidden-infrastructure sample: in **roaming mode** only heading can be adjusted, because position and elevation update automatically from the location source (about every second). In **local mode** the user fine-tunes location, elevation and heading. — [Esri Swift sample: view hidden infrastructure in AR](https://developers.arcgis.com/ios/swift/sample-code/view-hidden-infrastructure-in-ar); [Esri Qt CalibrationView](https://developers.arcgis.com/qt/toolkit/api-reference/qml-calibrationview.html) (search snippets)
- Esri "Geospatial" tracking mode uses Google's ARCore Geospatial API (VPS + GPS) for position **and orientation**. It needs to be outdoors in an area with VPS availability. — [Esri Kotlin WorldScaleTrackingMode](https://developers.arcgis.com/kotlin/toolkit-api-reference/arcgis-maps-kotlin-toolkit/com.arcgismaps.toolkit.ar/-world-scale-tracking-mode/index.html); [Esri Kotlin sample: collect data in AR](https://developers.arcgis.com/kotlin/sample-code/augment-reality-to-collect-data/)
- ARUtility patent (utility AR): the user aligns virtual crosshairs with a point, then uses a second position plus a rotation angle to align the asset container to real-world coordinates. This is effectively a two-point/point-plus-rotation calibration. — [US11640679B2](https://patents.google.com/patent/US11640679B2)

### Inferences
- The transferable pattern for the hackathon is SiteVision "Measured Placement" without RTK. Mark 2 (better 3) known points on site, stand on or tap each in AR (LiDAR raycast to ground), and solve a 2D similarity transform (rotation + translation, scale fixed to 1) from EPSG:3045 to the ARKit world frame. Points should be as far apart as possible (corners of the 100 m square). Add a manual heading/offset "joystick" à la Esri as a fine-tune fallback.
- Use the ARKit `.gravityAndHeading` world alignment only for the initial guess. Do not rely on it for the final azimuth.

### Gaps
- vGIS's exact phone-only calibration options (known point, two-point, marker) are not documented in sources I could reach.
- Augview's heading method was not found beyond "onboard sensors".

## 3. Handling ARKit/ARCore drift, GPS jumps, tracking loss, re-alignment

### Takeaway
Products with RTK keep updating position from GNSS, at 5-10 Hz for vGIS and with periodic origin resets in Esri. Without RTK, they use one-time ("local") calibration and then trust VIO; drift is accepted and handled by recalibration. Esri explicitly trades update frequency for "jumpiness". Manual/marker placements drift as you move away from the placement point.

### Cited Findings
- Esri: the location data source supplies location and heading updates, which **reset the camera origin once device movement accumulates beyond a threshold**. In navigation scenarios, users cannot usefully pan or adjust altitude because the source keeps resetting the origin. — [Esri Swift sample: navigate route](https://developers.arcgis.com/swift/sample-code/augment-reality-to-navigate-route)
- Esri Community (Swift Maps SDK): setting a smaller time and distance threshold for world tracking may improve location accuracy, but graphics may appear more "jumpy". For areas without recognizable street imagery, specify `worldTracking` mode. Another thread reports rendering problems after switching to `.preferGeoTracking`/`.geoTracking`, with no stated resolution. User reports include "Symbols slide and glitch in 3D AR scene as I walk" and "Graphics smaller than real-world property boundary". — [Esri Community thread 1626334](https://community.esri.com/t5/swift-maps-sdk-questions/symbols-slide-and-glitch-in-3d-ar-scene-as-i-walk/td-p/1626334); [Esri Community thread 1699524](https://community.esri.com/t5/swift-maps-sdk-questions/worldscalesceneview-graphics-smaller-than-real/m-p/1699524) (content via search summary only; the page bodies could not be fetched)
- SiteVision: manual and marker placements "can drift" as you move away from the initial placement point, and manual placement lasts only for the session. — [Trimble SiteVision FAQ](https://geospatial.trimble.com/en/products/trimble-sitevision/faqs)
- vGIS: the antenna offset relative to the device must be set and must not change during the session. Tilt compensation is recommended. — [vGIS GNSS configuration guide](https://new.express.adobe.com/webpage/8RZWEOPTbNGl2)
- Hexagon test (2021): internal GPS needed "frequent manual adjustments to position, altitude, and direction". — [Hexagon blog](https://blog.hexagongeosystems.com/leica-zeno-flx100-augmented-reality-for-construction/)

### Inferences
- With an iPad-only GNSS (metre-level noise), feeding GNSS continuously into the anchor would make the 0.5 m overlay jump by metres. The better design is to **freeze** GNSS after calibration: compute the EPSG:3045→ARKit transform once from the control points, then let ARKit VIO (with LiDAR) carry it. Show a "recalibrate" button and a check: when standing on a known point, show the residual.
- Persist the alignment with ARWorldMap or re-tap the points after a tracking loss. A 100 m walk with VIO typically accumulates some drift; the sources give no numeric VIO drift figure, so verify in the field.

### Gaps
- None of the vendor sources gives numeric VIO drift per distance walked.
- I could not read the Esri Community thread bodies, so staff answers there are not verified in detail.
- Whether any product fuses GNSS with a Kalman filter rather than resetting at thresholds is not documented in the sources reached.

## 4. Elevation / terrain (ground plane, DEM, geoid vs ellipsoid)

### Takeaway
Esri uses a DEM/elevation surface (Esri World Elevation) to place content relative to terrain, plus a manual elevation slider. vGIS has a "Use GNSS Elevation" toggle for RTK receivers. Trimble transforms ITRF GNSS output to the project CRS datum. No source found documents geoid handling for phone-only use.

### Cited Findings
- Esri: a DEM positions the route relative to terrain. The route is densified and each point raised 3 m above ground for visibility. The scene's base surface is hidden (opacity 0) because the camera feed provides context; a semi-transparent surface helps alignment. — [Esri Swift sample: navigate route](https://developers.arcgis.com/swift/sample-code/augment-reality-to-navigate-route); [Esri Qt: display scenes in AR](https://developers.arcgis.com/qt/scenes-3d/display-scenes-in-augmented-reality)
- Esri hidden infrastructure: elevation can be adjusted manually only in local mode. In roaming mode it comes from the location source. — [Esri Swift sample: view hidden infrastructure in AR](https://developers.arcgis.com/ios/swift/sample-code/view-hidden-infrastructure-in-ar) (search snippet)
- vGIS: Options > GNSS > "Use GNSS Elevation" ON with RTK receivers. — [vGIS GNSS configuration guide](https://new.express.adobe.com/webpage/8RZWEOPTbNGl2)
- Trimble: GNSS positions are output in ITRF and transformed to the CRS datum. Without a CRS, SiteVision picks a local default reference frame. Geoid is not described in the FAQ. — [Trimble SiteVision FAQ](https://geospatial.trimble.com/en/products/trimble-sitevision/faqs)

### Inferences
- For a 100 x 100 m roughly flat field, the simplest robust approach is to ignore absolute heights. Anchor the map to the **ARKit-detected ground plane / LiDAR raycast** at each control point (relative height = 0 m or a small offset), exactly as Esri hides the ground and lifts content. The iPad's GNSS altitude (ellipsoidal vs. geoidal, ~45 m geoid undulation in CZ) is too noisy to be useful.
- If terrain varies, drape each map cell onto the LiDAR mesh, or interpolate heights from the control points' tapped ground heights.

### Gaps
- No source found on how these apps handle ellipsoid vs. geoid heights from phone GNSS (CoreLocation reports altitude above mean sea level; the `ellipsoidalAltitude` property exists, but this is not from the sources reached).

## 5. User-facing calibration workflows and accuracy indicators

### Takeaway
Common UI elements are a traffic-light accuracy indicator (vGIS "accuracy bubble" turns green, SiteVision GNSS/Orientation status green under 2°, Pix4D RTK Fixed/Float), a guided walk along an on-ground AR line, step-by-step control-point measurement, a heading/elevation slider, and a semi-transparent ground surface while calibrating.

### Cited Findings
- vGIS: green light, then a walk along the AR line on the ground. — [vGIS guide](https://new.express.adobe.com/webpage/8RZWEOPTbNGl2)
- SiteVision: the Orientation Status icon is green under 2° heading accuracy and yellow above 2° with a prompt to re-init. Measured Placement is step-by-step: measure point 1, measure point 2, confirm, walk 10 m. — [Orientation Status](https://sitevision.trimble.com/user-guide-for-windows/OrientationStatus.html); [Measured placement](https://sitevision.trimble.com/user-guide-for-windows/PlacingAModel_Measured.html)
- Pix4Dcatch: a signal quality dialog distinguishes RTK Fixed (cm), Float (~1 m) and others. — [Pix4D support](https://support.pix4d.com/hc/en-us/articles/5056167521949-How-to-interpret-the-Signal-quality-indicator-dialog-PIX4Dcatch)
- Esri: CalibrationView with joystick-like heading and elevation sliders. The ground is semi-transparent while calibrating. The Geospatial mode sample shows VPS availability. — [Esri Swift sample](https://developers.arcgis.com/swift/sample-code/augment-reality-to-navigate-route); [Esri Kotlin sample](https://developers.arcgis.com/kotlin/sample-code/augment-reality-to-collect-data/)
- Field Maps can report accuracy at 95% confidence instead of the default RMS (a conversion factor is applied). — [Esri Field Maps: high accuracy data collection](https://doc.esri.com/en/arcgis-field-maps/latest/prepare-maps/high-accuracy-data-collection.html)

### Inferences
- A minimal hackathon UI could include:
  - a status chip for GNSS horizontal accuracy (`CLLocation.horizontalAccuracy`) and the ARKit tracking state;
  - a "Calibrate: stand on point A, tap; stand on point B, tap" wizard;
  - the computed residual or heading error shown after calibration, as a green/yellow/red chip;
  - a fine-tune heading/offset slider;
  - a semi-transparent grid over the ground during calibration.

  This mirrors SiteVision, vGIS and Esri.

### Gaps
- The Esri Field Maps app's own AR UI documentation was not found. Field Maps AR may be limited or not public; only SDK samples were reviewed.

## 6. Documented failure modes, complaints, lessons learned

### Takeaway
The recurring lessons are: phone GNSS and compass alone are not good enough for alignment (Trimble, Esri, Hexagon). Heading errors grow with distance and walking, so recalibration must stay accessible. Manual/marker placements drift away from the placement point. More frequent GNSS updates mean more jumpiness. VPS/geo-tracking needs coverage and can cause rendering issues. Hardware geometry (antenna offset, camera bracket) must be fixed and calibrated each session. Control points should span the whole site.

### Cited Findings
- Trimble: low phone GNSS/compass accuracy makes alignment hard. — [SiteVision blog](https://sitevision.trimble.com/?p=2033) (snippet)
- Esri: small heading errors grow more noticeable as the user walks, so recalibration must stay accessible. — [Esri Swift sample](https://developers.arcgis.com/swift/sample-code/augment-reality-to-navigate-route)
- Esri Community: smaller thresholds give a more "jumpy" display; geo-tracking modes caused rendering problems; users report symbols sliding while walking and graphics appearing smaller than real boundaries. — [Esri Community](https://community.esri.com/t5/swift-maps-sdk-questions/symbols-slide-and-glitch-in-3d-ar-scene-as-i-walk/td-p/1626334) (summary only)
- Hexagon/Esri Suisse (2021): internal GPS gave several metres of error and was unstable. — [Hexagon blog](https://blog.hexagongeosystems.com/leica-zeno-flx100-augmented-reality-for-construction/)
- Trimble: drift in manual/marker placement; redo camera alignment every session; narrow-corridor control is worse than control covering the whole site. — [SiteVision FAQ](https://geospatial.trimble.com/en/products/trimble-sitevision/faqs); [SiteWorks calibration](https://help.fieldsystems.trimble.com/siteworks/en/measuring-gnss-calibrating-the-site.htm)
- A 2024 AHFE paper states that vGIS and Trimble approaches need additional receivers for GPS and/or RTK data. — [AHFE 2024 paper](https://openaccess-api.cms-conferences.org/articles/download/978-1-964867-34-2_17) (search summary)

### Inferences
- Transferable checklist for the iPad app:
  1. Do not trust the compass or GNSS for the final pose.
  2. Use two or three widely spaced control points (ideally the corners of the 100 m square) with coordinates in EPSG:3045 taken from the dataset, a cadastral map or ČÚZK ortophoto.
  3. Freeze GNSS updates after calibration.
  4. Keep recalibration and a manual heading nudge one tap away.
  5. Show the residual on a third check point as an honest accuracy indicator.
  6. Re-check alignment after walking far or after any tracking loss.

### Gaps
- The full text of "Augmented Reality for Subsurface Utility Engineering Revisited" (IEEE TVCG 2021, DOI 10.1109/TVCG.2021.3106479) could not be extracted (binary PDF). It likely contains measured registration errors and lessons.
- The newer ISPRS Annals 2026 paper on AR/PIX4Dcatch georeferencing ([link](https://isprs-annals.copernicus.org/articles/XI-1-2026/455/2026/)) was not read.
- The Augview and Unearth product docs were not reachable. Bentley SYNCHRO AR, Topcon and Arvizio were not covered within the budget.
- Apple ARKit ARGeoTrackingConfiguration (Apple's VPS) availability in the Czech Republic was not verified in this research. It is likely unavailable, but this needs checking.
