# Apple-platform technical facts for outdoor geolocated AR (iPad Pro Cellular, Swift + ARKit + RealityKit + Core Location)

Context: 100 × 100 m georeferenced overlay at 1:1 scale, no RTK, target ≤0.5 m after a two-point calibration, deadline about 1 day. Research date 2026-12-04. About 22 tool calls; some questions are only partly answered (see Gaps).

## 1. ARGeoTrackingConfiguration / ARGeoAnchor: regions, Prague, runtime check, accuracy, device requirements

### Takeaway
Apple no longer publishes a city list. The docs now say localization imagery covers "specific areas in over 20 countries, including many metropolitan areas in ... Europe", and you check availability at runtime with `checkAvailability`. Czechia/Prague has had Apple Look Around street imagery since 2023, so geotracking *may* work on drivable streets in Prague. Our survey site is probably a field, which is the worst case: imagery comes only from public car-accessible streets, and Apple says open fields and parking lots localize poorly. Treat ARGeoTracking as an optional bonus, not the core.

### Cited Findings
- `isSupported` is true on "iOS 14 & iPadOS 14 devices that have an A12 chip or later and cellular (GPS) capability". So a **Cellular iPad Pro qualifies; a Wi‑Fi-only iPad does not.** — [Apple: ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration.md)
- "Localization imagery is available for specific areas in over 20 countries, including many metropolitan areas in Australia, Europe, Japan, and North America. To check availability in a particular location, see the `checkAvailability(completionHandler:)` function." No per-city list is published any more. — [Apple: ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration.md)
- Runtime APIs: `ARGeoTrackingConfiguration.checkAvailability(completionHandler:)` checks the current location, and `checkAvailability(at: CLLocationCoordinate2D, completionHandler:)` checks an arbitrary coordinate, so you can test the survey site's coordinates from anywhere. — [Apple: ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration.md)
- Requirements: outdoor only, internet connection required, location permission required. — [Apple: ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration.md); [WWDC20 10611](https://developer.apple.com/videos/play/wwdc2020/10611/)
- "Localization imagery captures views from public streets and routes accessible by car, but doesn't include images of gated or pedestrian-only areas." — [Apple: ARGeoTrackingConfiguration](https://developer.apple.com/documentation/arkit/argeotrackingconfiguration.md)
- WWDC20: geotracking downloads Apple Maps data around you and localizes visually on device ("no processing in the cloud"). Point the device "at buildings and other stationary structures visible from the street". "Parking lots, open fields, and other environments that dynamically change have a lower chance of localizing." Do not place content before the `.localized` state, or objects "could jump". State can regress to localizing or initializing. `ARGeoTrackingStatus.accuracy` exists, but **Apple gives no numeric accuracy** (only "more accurately than ... GPS"). If you give only lat/lon, altitude is filled from Maps ground data. Use at least 6 decimal digits. — [WWDC20 10611 "Explore ARKit 4"](https://developer.apple.com/videos/play/wwdc2020/10611/)
- History: launched in 5 US metros (2020), more than 25 US cities plus London (WWDC21). These lists are now superseded by the generic "over 20 countries" text. — [Apple Forums 654417](https://developer.apple.com/forums/thread/654417); [WWDC21 10073](https://developer.apple.com/videos/play/wwdc2021/10073/)
- Apple Maps Look Around became available in Czechia in April 2023. Apple survey vehicles started collecting there in June 2021. — [Apple Newsroom CZ 2023-04](https://www.apple.com/cz/newsroom/2023/04/apple-brings-new-map-to-austria-croatia-czechia-hungary-poland-and-slovenia/); [MacRumors 2021](https://www.macrumors.com/2021/06/04/apple-maps-vehicles-czech-republic/)
- Developer report: with ARGeoTrackingConfiguration, heading alignment "drifted drastically after several circles"; only a reset or relocalization fixed it (unanswered thread). — [Apple Forums 739065](https://developer.apple.com/forums/thread/739065)

### Inferences
- Look Around coverage in Prague suggests (but does not prove) that geotracking imagery exists for Prague streets. The decisive test is `checkAvailability(at:)` with the survey coordinates. Run it today.
- The 1:1 hotspot survey site is likely an open field or meadow away from car-visible façades, so geotracking will likely stay in `.localizing`. Plan the core on world tracking plus manual 2-point calibration.
- Geotracking has no published accuracy figure, so you cannot promise ≤0.5 m from it.

### Gaps
- No official 2025–2026 country or city list exists. I could not confirm that Czechia is one of the "over 20 countries".
- No official numeric accuracy for ARGeoAnchor (community reports often say roughly 1–3 m in good areas, but I found no reliable source for this).

## 2. ARWorldTrackingConfiguration `.gravityAndHeading` vs `.gravity` plus manual heading

### Takeaway
`.gravityAndHeading` sets −Z to true north once, at session start, from the compass. Its accuracy is bounded by the magnetometer (typically several degrees to more than 10°, and worse near metal, cars or electronics). At 100 m, 1° of heading error ≈ 1.75 m of lateral error, so the compass alone cannot reach ≤0.5 m. Use `.gravity` (or `.gravityAndHeading` for a rough start) and solve yaw plus translation from a **two-point calibration** (two known surveyed points tapped in AR). Heading error then becomes roughly (point error)/(baseline). For example, 0.3 m error over a 50 m baseline gives about 0.35°.

### Cited Findings
- `.gravityAndHeading`: y is parallel to gravity; "the vector (0,0,-1) points to true north ... (-1,0,0) points west", so +x is east, +y is up, +z is south. The origin is the device position when the session is first run. It needs location permission (NSLocationWhenInUseUsageDescription). — [Apple: WorldAlignment.gravityAndHeading](https://developer.apple.com/documentation/arkit/arconfiguration/worldalignment-swift.enum/gravityandheading.md)
- Forum: a developer gated session start on `headingAccuracy <= 20°` and was confused about orientation. The accepted Apple engineer answer: matrices are column-major, so use `frame.camera.eulerAngles` (`y == 0` facing north, π/2 facing east). This is a common sign/axis pitfall, not proof of compass error. — [Apple Forums 789410](https://developer.apple.com/forums/thread/789410)
- Forum moderator: trueHeading "should not be treated as perfectly accurate". `headingAccuracy` is the maximum deviation from true geomagnetic heading. Heading quality depends on GPS accuracy and device motion. — [Apple Forums 113165](https://developer.apple.com/forums/thread/113165); [Apple: CLHeading.headingAccuracy](https://developer.apple.com/documentation/corelocation/clheading/headingaccuracy.md); [Apple Forums 756943](https://developer.apple.com/forums/thread/756943)
- Starting `.gravityAndHeading` can fail with "Required sensor failed" (error 102). Workaround: fall back to `.gravity`. — [Apple Forums 94273](https://developer.apple.com/forums/thread/94273); [Apple Forums 796277](https://developer.apple.com/forums/thread/796277)

### Inferences
- Recommended: `ARWorldTrackingConfiguration` with `worldAlignment = .gravity`. Compute the world-to-ENU rotation (yaw only) and offset yourself from two known points. Optionally seed the yaw from `CLLocationManager` `trueHeading` (needs location so true north can be computed; `magneticHeading` differs by the local declination, about +5° E in Czechia in 2026, unverified) when `headingAccuracy` is under about 15°. Show a "move in a figure-8" hint (`headingFilter`, and `locationManagerShouldDisplayHeadingCalibration`) if `headingAccuracy` < 0 or is large.
- ARKit does not re-align heading continuously in `.gravityAndHeading`. Yaw then drifts with VIO, so allow re-calibration (re-tap a reference point) during the walk.
- 1° ≈ 1.75 cm per metre: at 70 m (the 100 × 100 m diagonal from the center) that is about 1.2 m per degree. This is pure geometry.

### Gaps
- No Apple figure for iPad magnetometer accuracy, and no comparison of iPad vs iPhone compass quality.

## 3. Core Location on iPad Pro Cellular

### Takeaway
GNSS exists only on Wi‑Fi + Cellular iPad Pro models. Apple does not document dual-frequency (L1/L5) for any iPad. Expect about 2–5 m `horizontalAccuracy` under open sky. That is fine for a rough first placement, but not for ≤0.5 m. Precise placement must come from calibration against known points, not GPS.

### Cited Findings
- iPad Pro (M5) spec: "GPS/GNSS" and "Cellular" location features are listed only for Wi‑Fi + Cellular models. A digital compass is on all models. No L5/dual-frequency mention. — [Apple iPad Pro specs](https://apple.com/ipad-pro/specs)
- Apple Community reply (not official): iPad specs do not list dual-frequency GPS; dual frequency is only on some iPhone/Apple Watch models. — [Apple Community thread 255805914](https://origin-discussions2-us-dr-prz.apple.com/thread/255805914)
- Field studies: smartphone GNSS error in open areas is about 1–4 m (USDA), and 1.9–2.4 m mean in an open meadow. Forum reports show iOS reporting ±5 m horizontal and 9.5 m vertical accuracy. — [USDA Tested Horizontal Accuracies](https://www.fs.usda.gov/database/gps/mtdcrept/accuracy/documents/Tested%20Horizontal%20Accuracies.pdf); [PMC6638960 urban smartphone study](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6638960/); [Apple Forums 768043](https://developer.apple.com/forums/thread/768043)
- Reduced vs. full accuracy (iOS 14+): `CLLocationManager.accuracyAuthorization` is `.fullAccuracy` or `.reducedAccuracy`. Reduced fixes arrive as normal CLLocations with a large horizontalAccuracy (km-level). `requestTemporaryFullAccuracyAuthorization(withPurposeKey:)` uses an `NSLocationTemporaryUsageDescriptionDictionary` key in Info.plist. — [WWDC20 10660 "What's new in location"](https://developer.apple.com/videos/play/wwdc2020/10660/); [Apple: CLAccuracyAuthorization](https://developer.apple.com/documentation/corelocation/claccuracyauthorization.md); [mackuba notes](https://mackuba.eu/notes/wwdc20/whats-new-in-location)
- `ellipsoidalAltitude` (iOS 15+) has forum reports of always returning 0.0 in some cases. `altitude` is above mean sea level (geoid). — [Apple Forums 764123](https://developer.apple.com/forums/thread/764123); [Apple Forums 125281](https://developer.apple.com/forums/thread/125281)

### Inferences
- Settings: `desiredAccuracy = kCLLocationAccuracyBestForNavigation` (or `kCLLocationAccuracyBest`), `distanceFilter = kCLDistanceFilterNone`, `activityType = .otherNavigation`. Check `accuracyAuthorization == .fullAccuracy` and request temporary full accuracy if not. Average about 10–30 s of fixes while standing still and discard fixes with `horizontalAccuracy` > 10 m. This is standard practice, not something these sources tested.
- Ignore GPS altitude for the overlay. Put the overlay on the ground via a LiDAR/plane raycast or the ARKit floor height under the user.
- GPS jitter (meters) is much larger than ARKit's local precision (centimeters). Do not move anchors with every GPS update: use GPS only for the initial placement, then freeze it.

### Gaps
- No official GNSS chipset or band info for iPad Pro M4/M5. No reliable published `horizontalAccuracy` statistics for iPad specifically.

## 4. ARKit drift outdoors, tracking loss, relocalization, LiDAR

### Takeaway
VIO drift over a 100 m walk is not documented by Apple. Practical expectation is decimetre to around 1 % of distance walked; this is a community rule of thumb, not sourced. Key risk in late 2026: **a confirmed drift regression on LiDAR devices in iOS 26.4–26.6, reportedly fixed in 26.6.1.** Update the iPad to the latest iPadOS before the demo. LiDAR range is about 5 m, so the mesh only helps near the user (ground raycast, occlusion), not for the 100 m extent.

### Cited Findings
- Apple: tracking quality drops when the camera "can't see details" (blank surfaces, darkness) and with "excessive motion — too far, too fast, or shaking too vigorously". Use `ARCamera.trackingState` reasons for user feedback. Plane estimates keep changing over time. — [Apple: Understanding World Tracking](https://developer.apple.com/documentation/arkit/understanding-world-tracking.md)
- **iOS 26.4+ regression:** static content visibly drifts while walking on LiDAR iPhones (14 Pro, 16 Pro) and reportedly iPad Pro with LiDAR. Non-LiDAR iPhones are unaffected. Changing `worldAlignment`, `sceneReconstruction` or `planeDetection` did not help. An Apple engineer confirmed a known issue with no workaround. A Feedback reply (FB23200349) says it was fixed in **iOS 26.6.1**. A later user test says continuous drift is gone but some inconsistencies remain. — [Apple Forums 827240](https://developer.apple.com/forums/thread/827240)
- Other drift reports: [Apple Forums 788370 "Transform Drift"](https://developer.apple.com/forums/thread/788370); [Apple Forums 739577 "entire scene drifting"](https://developer.apple.com/forums/thread/739577); [Apple Forums 711728 "better positioning on long distance"](https://developer.apple.com/forums/thread/711728)
- Vision Pro / RealityKit report: position reset when the user walked about 80–100 m from the start (visionOS, not iPad; anecdotal). — [Apple Forums 773033](https://developer.apple.com/forums/thread/773033)
- LiDAR: "measures the distance to surrounding objects up to 5 meters away, works both indoors and outdoors" (iPad Pro 2020 launch). — [Apple Newsroom 2020-03](https://www.apple.com/newsroom/2020/03/apple-unveils-new-ipad-pro-with-lidar-scanner-and-trackpad-support-in-ipados)
- Scene geometry (`sceneReconstruction = .mesh`) gives a mesh for occlusion and lighting. `frameSemantics = .sceneDepth` gives a 60 Hz depth map with low, medium or high confidence. — [WWDC20 10611](https://developer.apple.com/videos/play/wwdc2020/10611/)

### Inferences
- Grass and meadows have low, repetitive texture, and bright sun with glare reduces features. Keep some structured features (trees, poles, buildings, survey stakes) in view, and walk slowly.
- Drift mitigation for ≤0.5 m: put physical markers (stakes) at 2–4 surveyed points, and allow re-calibration at any marker (re-tap → recompute the transform). Optionally use `ARImageAnchor` on printed markers at known coordinates for automatic re-anchoring. ARWorldMap save/restore helps after interruptions but is unreliable outdoors on large, low-texture areas. This is my inference; I found no outdoor-specific source.
- Use `raycast(from:allowing:.estimatedPlane, alignment:.horizontal)` or mesh raycast to snap the overlay height to the ground near the user. Beyond 5 m, assume flat ground at the floor height from ARKit.

### Gaps
- No quantitative, sourced drift figure (cm per 100 m) for iPad Pro outdoors.
- Not verified whether iPadOS 26.6.1 (vs iOS) carries the drift fix.

## 5. lat/lon / EPSG:3045 → local ENU meters in Swift; Float precision

### Takeaway
Do all geodesy in `Double`. Pick a local origin (the site center or the first calibration point) and convert to east/north meters relative to it. Pass only small (≤100 m) `Float` offsets to RealityKit. Over a 100 m site, a flat local tangent plane is accurate to millimetres. EPSG:3045 (ETRS89 / UTM 33N, northing-easting axis order) is already metric: E/N differences *are* local meters, apart from the UTM scale factor (about 0.9996–1.0004, so ≤4 cm over 100 m) and grid convergence (the angle between grid north and true north; for Prague near 14.4°E, about −0.4° relative to the 15°E central meridian).

### Cited Findings
- Floating-point precision drops with magnitude in RealityKit (forum confirmation, no threshold given). — [Apple Forums 775651](https://developer.apple.com/forums/thread/775651)
- Engines generally recommend origin-shifting ("floating origin") to avoid jitter far from the origin. — [Godot docs: Large world coordinates](https://docs.godotengine.org/en/4.6/tutorials/physics/large_world_coordinates.html); [Wikipedia: Floating origin](https://en.wikipedia.org/wiki/Floating_origin)

### Inferences (standard geodesy, not sourced in this session)
- Simple equirectangular ENU (enough for 100 m): `dE = (lon − lon0)·cos(lat0)·R·π/180`, `dN = (lat − lat0)·R·π/180` with R ≈ 6 378 137 m (or use the WGS84 meridian and prime-vertical radii for better than 1 cm). Then ARKit with `.gravityAndHeading` maps to x = dE, y = up, z = −dN. With `.gravity` plus calibration, apply the solved yaw rotation and translation.
- Easiest pipeline: the data team exports hotspots and isolines in EPSG:3045 (or 32633). The app subtracts the origin E0/N0 in Double, then casts to Float. Two-point calibration in grid coordinates absorbs the grid convergence and scale automatically, because the yaw is solved directly against the grid. No PROJ is needed on iOS. (PROJ builds exist via CocoaPods/SPM, but that is overkill for a hackathon.)
- Float32 has a 24-bit mantissa: absolute UTM values (about 5.5 × 10⁶ m) would have about 0.5 m resolution, which is unusable. Offsets ≤100 m give about 8 µm, which is fine. **Never put raw UTM coordinates into SIMD3<Float>.**

### Gaps
- Exact grid convergence and declination values for the site were not looked up. Compute them from the site coordinates.

## 6. Third-party alternatives: ARCore Geospatial (iOS), Niantic Lightship/NSDK VPS, Immersal

### Takeaway
ARCore Geospatial works on iOS (on top of ARKit) and uses Street View-based VPS with "nearly all countries" coverage. Czechia has extensive Street View, so Prague streets are likely covered. Like Apple, it needs street-visible structures and has a yaw accuracy that varies by place. It needs a Google Cloud project with an API key or keyless auth. Niantic's VPS 2.0 needs your own Scaniverse scans. None of these is realistic to integrate and validate in one day for an open-field site. Fallback recommendation: manual 2-point calibration.

### Cited Findings
- Google Geospatial: VPS is built on Street View imagery from more than 15 years; the localization model "spans nearly all countries". It is "much more accurate than ... GPS alone". The overview page gives no numeric figures. — [Google ARCore Geospatial overview](https://developers.google.com/ar/develop/geospatial)
- Runtime coverage check: `checkVpsAvailability` returns available, unavailable or error states. Outside VPS it can fall back to GPS-only. — [Google: Check VPS availability (iOS)](https://developers.google.com/ar/develop/ios/geospatial/check-vps-availability)
- iOS pose: `GARGeospatialTransform.orientationYawAccuracy` is the 1σ yaw uncertainty in degrees, and "yaw ... can vary depending on VPS data availability and temporal conditions". — [Google: Obtain device pose (iOS)](https://developers.google.com/ar/develop/ios/geospatial/obtain-device-pose)
- Quota: 1,000 sessions per minute or 100,000 requests per minute per project (page updated 2025-11). Exceeding it gives `GAREarthStateErrorResourceExhausted`. No pricing is stated. — [Google: Geospatial API usage quota (iOS)](https://developers.google.com/ar/develop/ios/geospatial/api-usage-quota)
- Niantic: Lightship was rebranded as Niantic Spatial NSDK. NSDK 4.0 (GA April 2026) supports Swift, Unity and Android. VPS 2.0 claims global scale but "for new experiences you must scan your own locations using Scaniverse". The Geospatial Browser has been retired. — [Niantic Spatial docs (Swift)](https://nianticspatial.com/docs/api/swift/NSDK/); [vr.org 2026-04](https://vr.org/articles/niantic-spatial-3d-mapping-platform-vps); [Niantic news](https://nianticlabs.com/news/nianticspatial)

### Inferences
- For our use case (field, demo in 1 day), every VPS option fails on the same physics: there is no imagery of the open area to match. A Scaniverse/Immersal self-scan could work, but it costs hours of setup and accounts.
- If the survey site is next to a street or buildings, it may be worth a 10-minute test of `ARGeoTrackingConfiguration.checkAvailability(at:)` (zero extra dependencies), not ARCore.

### Gaps
- No explicit confirmation of Google VPS coverage at the specific Prague or survey site. No current pricing found for Geospatial API.
- Immersal (Hexagon) status in 2025–2026 not researched; the searches returned nothing.

## 7. WWDC sessions / forum threads: recommended practice (summary)

### Takeaway
Apple's guidance: check `isSupported` and `checkAvailability`, wait for `.localized` before placing geo content, guide the user using `ARCamera.trackingState` and `geoTrackingStatus.stateReason`, and point at buildings. For world tracking, use good light, textured scenes and slow motion. Known 2026 bug: LiDAR-device drift in iOS 26.4–26.6.

### Cited Findings
- [WWDC20 10611 Explore ARKit 4](https://developer.apple.com/videos/play/wwdc2020/10611/): location anchors, depth API, scene geometry.
- [WWDC21 10073 Explore ARKit 5](https://developer.apple.com/videos/play/wwdc2021/10073/): geotracking city expansion, record and replay for testing outside coverage.
- [WWDC20 10660 What's new in location](https://developer.apple.com/videos/play/wwdc2020/10660/): precise vs approximate location.
- [Apple: Recording and replaying AR session data](https://developer.apple.com/documentation/arkit/recording-and-replaying-ar-session-data): record the site once with Reality Composer and replay it in Xcode to iterate without going outside. Mentioned in the ARGeoTrackingConfiguration doc tip.
- Forums: [827240 LiDAR drift regression](https://developer.apple.com/forums/thread/827240), [789410 gravityAndHeading axes](https://developer.apple.com/forums/thread/789410), [739065 geo heading drift](https://developer.apple.com/forums/thread/739065), [775651 Float precision](https://developer.apple.com/forums/thread/775651).

### Inferences
- Recording an ARKit session at the site and replaying it in Xcode is a high-value hackathon trick: one outdoor trip, then unlimited debugging at the desk.

### Gaps
- No WWDC 2024–2025 session found specifically about outdoor large-scale accuracy for iPad.
