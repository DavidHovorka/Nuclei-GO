# Existing AR projects visualizing radiation and other invisible hazard fields

Context: HackFJFI 2026 team building a Swift + ARKit + RealityKit app on iPad Pro (GNSS + LiDAR) to show a simulated 100 x 100 m outdoor gamma survey (dose-rate GeoTIFF, isolines, per-nuclide maps) at 1:1 scale, locked to GPS + compass. Research done 2026-12-04, about 20 search and fetch calls.

## 1. Which projects exist (institution, year, device, data, indoor vs outdoor)?

### Takeaway
Almost all published radiation-AR work is **indoor and headset-based (HoloLens / HoloLens 2)**. It relies on the headset's spatial mesh or indoor tracking rather than GPS. I found **no published, peer-reviewed project that shows an outdoor gamma survey map on a phone or tablet at 1:1 scale using GNSS + compass**. Outdoor radiation mapping (JAEA at Fukushima, LBNL/Gamma Reality, drones) is shown in **3D models or VR, not on-site AR**. The one exception is a commercial "AR overlay on camera feed" feature in the Gamma Reality LAMP-Mapper. Our use case is therefore genuinely underexplored.

### Cited Findings

**Detector-driven AR (real measured data)**
- **University of Michigan, DNNG, Pakari et al., Scientific Reports 2023:** "Real-time mixed reality display of dual particle radiation detector data". It pairs a handheld dual-particle imager (H2DPI: 12 organic glass scintillator bars + 8 CeBr3, SiPM readout) with a **HoloLens 2** Unity app and shows gamma and fast-neutron images as an overlay on the real scene. Indoor lab. — [PMC9825402](https://pmc.ncbi.nlm.nih.gov/articles/PMC9825402/); [Nature PDF](https://www.nature.com/articles/s41598-023-27632-1.pdf)
- **Follow-up work by the same group:**
  - INMM 2024 abstract "Dual-Particle Visualization with HoloLens 2 in an Inspection Scenario". — [INMM](https://resources.inmm.org/node/73746)
  - MTV 2024 talk reporting that neutron mode localized a Cf-252 source in a barrel and gamma mode localized Cs-137. No numeric error is given. — [Lopez MTV 2024](https://mtv.engin.umich.edu/wp-content/uploads/sites/431/2024/03/03-27-24_1450_Lopez.pdf)
- **Gamma Reality Inc. (LBNL spin-off), LAMP / LAMP-Mapper:** a commercial real-time 3D gamma and neutron mapping system, on a UAV or handheld.
  - A DHS market survey lists an "augmented reality radiation data view overlay on camera feed", GPS-tagged data pushed to a map server, and GPS from an integrated tablet or smartphone. Listed at about $98,000 with vehicle-borne detectors. — [DHS Mobile Radiation Detection Systems MSR 2023](https://www.dhs.gov/sites/default/files/2023-08/23_0816_st_mobile_radiation_detection_systems_msr.pdf)
  - In the 2019 LBNL paper the 3D map is computed onboard and streamed to a **tablet** in real time. It is a 3D map view, not described as AR. — [ADS 2019arXiv190105038P](https://ui.adsabs.harvard.edu/abs/2019arXiv190105038P/abstract); [MTEC company page](https://mtec-sc.org/life-sciences/gamma-reality-inc)
- **University of Ottawa + Canadian Nuclear Laboratories, Namvar, Ivan, McDonald, CSME 2025 (Montréal):** "AR-Based Radiation Visualization for Nuclear-Facility Decommissioning".
  - **Device:** HoloLens 2 with MRTK 3.
  - **Pipeline:** LiDAR point cloud of the facility, then a CAD model, then precomputed radiation field refined by new measurements, then AR.
  - **Back end:** a remote Python server using VTK for the radiation rendering and Open3D to align AR-generated point clouds with the precomputed model.
  - **Indoor** (a facility). — [ETS espace2 PDF](https://espace2.etsmtl.ca/31972/1/497%20-%20Augmented%20reality-based%20radiation%20.pdf) (text extracted from the PDF)
- **UT Austin Nuclear & Applied Robotics Group, "Digital Twin Augmented Reality" (AugRE platform), 2026 poster:**
  - Shows **simulated** alpha, beta and gamma radiation as particle effects plus a mesh that changes with intensity.
  - Placement uses "spatial mapping". Integration of real sensors (Compton camera, alpha "flashlight") is ongoing.
  - A related AugRE project ties a HoloLens 2 app to a fixed-wing drone via QGroundControl. — [UT NRG page](https://sites.utexas.edu/nrg/digital-twin-ar-radiation/); [AugRE category](https://sites.utexas.edu/nrg/category/research/augre/)

**Training and CBRN (simulated sources, which is closest to our "simulated survey" setting)**
- **Luxembourg Institute of Science and Technology (LIST), ERCIM News 116, January 2019:** a HoloLens radiological-incident trainer, trialled in Bratislava.
  - Two-person teams detect, find, classify and isolate virtual sources, each with an isotope and an activity in Bq.
  - Contamination is a Unity particle system.
  - Trainees carry a 3D-printed Identifinder replica (Raspberry Pi screen + Pozyx UWB tag). Indoor. — [ERCIM News](https://ercim-news.ercim.eu/en116/r-i/using-augmented-reality-for-radiological-incident-training)
- **LIST, McGee, McCall, Baixauli, CHI 2024:** compared AR visualizations of simulated radiation on HoloLens 2 (25 participants, indoor room 4.5 x 8.5 m, 3 virtual sources). — [arXiv 2403.05403](https://arxiv.org/html/2403.05403v1)
- **LLNL "TARANTULA":** an AR platform for NEST training. Cameras track a simulated detector. Runs on smartphones, tablets and AR/VR headsets, and simulates neutrons as well as gamma. — [LLNL S&TR 2022-07](https://str.llnl.gov/content/pages/2022-07/pdf/2022.07.5.pdf)
- **MRIGlobal + ForgeFX:** a multi-user HoloLens 2 trainer for CBRN handheld devices. — [NDIA CBRN 2022 poster](https://ndia.dtic.mil/wp-content/uploads/2022/cbrn/Poster_Augmented_Reality.pdf)
- **NNSS:** the VIRTUS system simulates gamma sources and fallout zones, and an AR/VR CBRN responder solution is in development. — [NNSS](https://nnss.gov/?p=14213); [NNSS](https://nnss.gov/?p=6332)
- **Noblis:** an XR CBRN training prototype (Unity, networked, dynamic simulated radiation fields, contamination model). — [Noblis poster 2024](https://noblis.org/wp-content/uploads/2025/05/CBRNTraining-Poster_DTRACBD-Dec2024.pdf)
- **US Army Research Lab, ARES:** CBRN plume simulation on the Augmented REality Sandtable (a tabletop, not on-site). — [DTIC AD1062185](https://apps.dtic.mil/sti/pdfs/AD1062185.pdf)
- A World Nuclear News item reports AR used for radiation protection training. — [WNN](https://wnn.world-nuclear.org/articles/augmented-reality-enhances-radiation-protection-tr)

**Medical (indoor dose awareness, transferable UX ideas)**
- **HoloLens app for the catheterization lab (2017):** shows each staff member's dose as a colour- and size-coded avatar, plus a dose map on the patient. — [ACM 3102163.3102248](https://dl.acm.org/doi/pdf/10.1145/3102163.3102248)
- **Mixed-reality dose visualisation for interventional radiology:** HoloLens + Monte Carlo running on an external PC (the headset is too weak). Skin dose is estimated in about 3 s and shown with about 4 s latency. — [ResearchGate 349378232](https://www.researchgate.net/publication/349378232_Mixed_Reality_Visualization_of_Radiation_Dose_for_Health_Professionals_and_Patients_in_Interventional_Radiology); [Interventional News](https://interventionalnews.com/mixed-reality-dose-visualisation-radiation-exposure/)

**Outdoor and nuclear-industry work (visualized in 3D or VR, not on-site AR)**
- **JAEA (Fukushima), Y. Sato et al.:**
  - Lightweight Compton camera (about 680 g).
  - **iRIS** combines a Compton camera, a survey meter and a SLAM mapper (Kaarta Stencil 2). It maps the area near the Unit 1/2 exhaust stack in under 5 minutes, and hot spots are shown in colour on the SLAM 3D model.
  - **COMRIS** software (2023) fuses Compton events with the 3D model and SLAM poses.
  - The results are viewed in **VR goggles** for worker pre-training.
  - A drone Compton camera with 3D LiDAR maps outdoor areas.
  - — [JAEA topics 082e](https://fukushima.jaea.go.jp/en/pamphlet/topics/pdf/topics-fukushima082e.pdf); [JAEA press 2019](https://www.jaea.go.jp/english/news/press/2019/050901/); [Kaarta](https://www.kaarta.com/jaea-contaminated-3d-map/); [ScienceDirect VR + SLAM 2020](https://www.sciencedirect.com/science/article/abs/pii/S0168900220306823); [EBSCO COMRIS](https://www.ebsco.com/articles/science/d067e56a-3a78-5b92-934a-606f09202482/visualization-software-for-radioactive-contamination-based-on-compton-camera-comris); [CLADS remote imaging](https://clads.jaea.go.jp/en/rd/radi_01.html)
- **Older (2018) JAEA-related work:** a "3D radiation image display on a simple VR system created using a game development platform". The search snippet says it used a smartphone in a cardboard goggle to view outdoor environments with 137Cs sources. I did not read the full text. — [ResearchGate 327273900](https://www.researchgate.net/publication/327273900_A_3D_radiation_image_display_on_a_simple_virtual_reality_system_created_using_a_game_development_platform)
- **Berkeley / LBNL, Dayani et al., IEEE NSS/MIC 2020 (arXiv 2021):** immersive **VR** interface for a semi-autonomous drone. Radiation is reconstructed on 3D surfaces in real time, so one operator can both fly and monitor. — [arXiv 2103.10057](https://arxiv.org/abs/2103.10057v1)
- **LBNL "rad maps with robot dogs" (2023):** 3D radiation mapping on a quadruped. — [LBNL news](https://newscenter.lbl.gov/2023/10/11/making-rad-maps-with-robot-dogs/)
- **Visuo-haptic AR interface for UAV teleoperation to detect nuclear sources (2017).** This is AR for the operator's remote view, not on-site. — [PMC5677116](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5677116/)
- **Sellafield / UK:**
  - I found no Sellafield on-site AR hotspot tool.
  - What exists is an immersive 360° facility (AtkinsRéalis + Sellafield + Igloo Vision at RAICo1).
  - Babcock, Cavendish and OC Robotics plan VR with radiation maps to program robot cutting sequences.
  - A UK government Technology Radar lists AR visualisation only as a future use case.
  - — [WNN](https://www.world-nuclear-news.org/articles/immersive-environment-to-accelerate-uk-nuclear-decommissioning); [IMechE](https://www.imeche.org/news/news-article/robotics-and-vr-combine-to-tackle-one-of-the-world's-most-hazardous-nuclear-sites); [Tech Radar PDF](https://assets.publishing.service.gov.uk/media/6a6c9488bf4a7aca8f897798/Technology_Radar_-_Technology_Integration.pdf)
- **Patents:**
  - US 9,947,138, "System and method for AR display of dynamic environment information". The ARRView patent names a tablet, smartphone or heads-up display as viewers for the extent, intensity and movement of radiation.
  - US 11,123,031, "AR for radiation dose monitoring".
  - US 12,354,501 B2 (2025), "Using AR for interacting with radiation data".
  - — [USPTO 9947138](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9947138); [USPTO 11123031](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11123031); [USPTO 12354501](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12354501)
- **Educational outdoor gamma surveys (no AR):**
  - Students used the GammaTOUCH app, recording each point with GPS, ground cover and an ID, with planned points loaded into Google Maps. — [arXiv 1901.10796](https://arxiv.org/pdf/1901.10796)
  - Separately, an AR teaching concept for school radioactivity experiments. — [PMC10208746](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10208746/)

### Inferences
- No direct precedent exists for "outdoor survey GeoTIFF/isolines draped 1:1 on terrain via tablet GNSS + compass". Our nearest analogues are the training projects that use simulated sources, and **subsurface-utility AR** (also invisible, georeferenced data on terrain; see section 2).
- Headset projects use spatial-mesh colouring because they work indoors at room scale. On a 100 m outdoor field the equivalent is ARKit scene-reconstruction or plane detection near the user, plus a georeferenced ground plane further away.

### Gaps
- I did not find any CEA, EDF, Fraunhofer or CTBTO/IAEA project specifically doing on-site AR of radiation. Searches returned VR, 3D mapping or training items only. These may exist in non-English or paywalled sources.
- The Gamma Reality AR camera-overlay feature is documented only as a line in a DHS market survey. I found no technical detail on how it registers.

## 2. How did they localize or orient the overlay, and what accuracy did they report?

### Takeaway
Indoor radiation-AR projects registered data using **headset SLAM / spatial mesh plus a fiducial (QR code)**, **UWB indoor positioning (Pozyx)**, or **point-cloud alignment (ICP-style, Open3D) to a prior LiDAR scan**. None of the radiation papers I read reported a **numeric registration error**. Outdoor georeferenced AR (the utilities literature) says plain smartphone GPS is insufficient and uses external RTK GNSS + IMU fusion.

### Cited Findings
- **UMich H2DPI + HoloLens 2:**
  - Registration uses the HoloLens spatial mesh plus a **QR code on the detector at a known offset** from its centre. Scanning it gives a reference pose.
  - A shader maps each mesh pixel into detector spherical coordinates and samples the radiation image.
  - **No registration error is reported.**
  - Processing takes under 1 s and data batches arrive about every 2 s. — [PMC9825402](https://pmc.ncbi.nlm.nih.gov/articles/PMC9825402/)
- **LIST CHI 2024:**
  - Virtual sources are anchored in room coordinates, and the visualization is computed on the HoloLens 2 spatial mesh, which is "registered automatically".
  - Intensity follows a 1/r² falloff.
  - Tri-planar texture mapping is used because the mesh has no UVs. — [arXiv 2403.05403](https://arxiv.org/html/2403.05403v1)
- **LIST 2019 trainer:** uses the **Pozyx UWB** indoor localisation system to track trainees and objects. Virtual colliders detect contact with contaminated objects. — [ERCIM](https://ercim-news.ercim.eu/en116/r-i/using-augmented-reality-for-radiological-incident-training)
- **uOttawa/CNL 2025:** uses **Open3D to align the AR-generated point cloud with the precomputed (LiDAR + CAD) model**, on a remote server. — [ETS PDF](https://espace2.etsmtl.ca/31972/1/497%20-%20Augmented%20reality-based%20radiation%20.pdf)
- **LLNL TARANTULA:** cameras track a simulated detector. — [LLNL S&TR](https://str.llnl.gov/content/pages/2022-07/pdf/2022.07.5.pdf)
- **JAEA iRIS:** positions come from the SLAM mapping device (Kaarta Stencil 2). The output is a 3D model, not live AR. — [Kaarta](https://www.kaarta.com/jaea-contaminated-3d-map/)
- **Outdoor georeferenced AR (subsurface utilities, the closest analogue):**
  - Hansen et al. (Aalborg, IEEE TVCG 2021) call outdoor localization "one of the most critical issues in outdoor AR". They built a dedicated lightweight hardware platform for high-accuracy position and orientation. — [AAU manuscript](https://vbn.aau.dk/ws/files/465322216/Augmented_Reality_for_Subsurface_Utility_Engineering_Revisited_manuscript.pdf); [AAU record](https://vbn.aau.dk/en/publications/augmented-reality-for-subsurface-utility-engineering-revisited)
  - The LARA project (Stylianidis et al.) notes that RTK-GNSS AR rigs are bulky with limited sensor fusion, and proposes RTK + IMU fusion. — [DFKI 2020](https://www.dfki.de/fileadmin/user_upload/import/10864_Stylianidis2020.pdf); [DFKI 2016](https://www.dfki.de/fileadmin/user_upload/import/9173_Stylianidis2016_VSMM.pdf)
  - Another underground-utility AR study used **external GPS because of the limited accuracy of smartphones**. — [Assessing the Accuracy of an Outdoor AR Solution](https://bvbvf1.bib-bvb.de/vufind/PrimoRecord/cdi_proquest_journals_2407765435)
  - A trade guide claims 2–5 cm with survey-grade GNSS, dependent on GIS data quality and on-site calibration. This is **unverified** and not peer-reviewed. — [The Constructor](https://theconstructor.org/practical-guide/visualize-underground-utilities-ar-mapping/578672)
  - A review (Muthalif et al.) names GNSS loss in urban canyons and outdated GIS data as recurring problems. — [Unimelb](https://minerva-access.unimelb.edu.au/server/api/core/bitstreams/40db48fc-fbf3-4fc9-953c-5fbc128840d5/content)

### Inferences
- **For us:** iPad GNSS alone (metre-level) and magnetometer heading (several degrees of error) will not reach sub-metre registration, which is consistent with the utilities literature. Two approaches are transferable:
  - **The fiducial idea from UMich:** a known physical reference with a known offset. For us that means placing a printed marker or two surveyed stakes at known survey coordinates and doing a 2-point calibration.
  - **The point-cloud or plane alignment idea from uOttawa:** for us, ARKit plane detection to fix the ground height.
- After calibration, ARKit world tracking (VIO) holds the overlay. Drift over 100 m walks should be re-checked against the reference points.

### Gaps
- None of the radiation-AR papers report numeric registration or drift errors.
- I could not extract the numeric accuracy from the Hansen TVCG 2021 PDF (binary stream). Read DOI 10.1109/TVCG.2021.3106479 directly for its position and orientation numbers.

## 3. Which visualization choices worked for non-experts?

### Takeaway
The best evidence is the LIST CHI 2024 user study. It **rejected volumetric and isosurface rendering as clutter** and coloured the real surfaces instead, but found **no statistically significant differences** between six colouring variants. **Banded (discrete) colour and directional arrows ranked best by preference.** Common practice across projects: perceptually uniform colormaps (viridis/cividis), discrete zones (red critical / yellow danger), threshold alarms, a cumulative dose bar, and toggleable layers or slicing.

### Cited Findings
- **LIST CHI 2024 (HoloLens 2, n=25):**
  - **Six designs compared:**
    - continuous viridis on surfaces
    - **banded viridis (8 bands)**
    - 33% transparent
    - circle stencil
    - hex stencil
    - arrow (pointing away from sources)
  - **Rejected:** volumetric and 3D isocontours "because they clutter the scene". A billboarded plane for distant or ground-level sources was implemented but not evaluated.
  - **Results:**
    - No significant differences between designs.
    - **Arrow** had the lowest mean dose (2.97 µSv) and time (12.84 s).
    - **Arrow and Banded** tied for the highest ranking.
    - Users still took the higher-dose path in 71 of 576 trials.
    - Performance correlated with self-rated visual spatial imagery ability.
  - **Lessons:**
    - More encoded information does not equal better performance.
    - Customization (arrow size, transparency) may help.
    - Include a no-visualization baseline.
  - — [arXiv 2403.05403](https://arxiv.org/html/2403.05403v1)
- **UMich:**
  - Selectable Matplotlib perceptually uniform maps (viridis, inferno, magma, plasma, **cividis for colour-vision deficiency**).
  - Rays drawn from the detector to mesh regions above a threshold.
  - A yellow arrow for the NN-predicted azimuth.
  - A wrist menu to switch gamma/neutron layers and modes. — [PMC9825402](https://pmc.ncbi.nlm.nih.gov/articles/PMC9825402/)
- **LIST 2019 trainer:**
  - Two discrete zones: **red particles = critical zone, yellow = outer danger zone**, with size scaled by dose.
  - Contamination shown as a transparent green sphere with a contact sound.
  - **Cumulative dose bar turns red** at a dangerous level.
  - Decontamination shown as zones turning green.
  - The instructor can toggle cues. — [ERCIM](https://ercim-news.ercim.eu/en116/r-i/using-augmented-reality-for-radiological-incident-training)
- **uOttawa/CNL 2025:**
  - Radiation field shown as a **transparent 3D "heat map" overlaid on facility surfaces**.
  - User-adjustable **intensity thresholds** to filter critical zones.
  - A **slicing plane** to reveal hidden hot spots.
  - **Isosurfaces** of constant intensity to locate sources. — [ETS PDF](https://espace2.etsmtl.ca/31972/1/497%20-%20Augmented%20reality-based%20radiation%20.pdf)
- **Training system for radiologists:** a visual + audible alarm when dose rate exceeds a threshold, plus dose rate and cumulative dose shown while moving. — [arXiv 2001.04839](https://arxiv.org/pdf/2001.04839)
- **Cath-lab AR:** per-person dose encoded by avatar colour + size. — [ACM](https://dl.acm.org/doi/pdf/10.1145/3102163.3102248)
- **Utilities AR:**
  - The usual visualizations convey basic location but fail to match established marking schemes or look plausibly realistic.
  - **Depth perception** is a central issue for subsurface AR. — [AAU](https://vbn.aau.dk/en/publications/augmented-reality-for-subsurface-utility-engineering-revisited); [Unimelb review](https://minerva-access.unimelb.edu.au/server/api/core/bitstreams/40db48fc-fbf3-4fc9-953c-5fbc128840d5/content)

### Inferences (transferable to our iPad app)
- **Default to a ground-draped, semi-transparent, banded colour map** with a discrete viridis-like or traffic-light scale, using our isoline levels as band edges.
- **Avoid floating volumes and isosurfaces outdoors.** Offer isolines as thin coloured lines on the ground, since they are the "banded" analogue.
- Add a legend, a live readout of the "dose rate at my position" (sampled from the GeoTIFF at the device's position), and an optional arrow toward the nearest hotspot. Arrow and banded were the preferred designs.
- Let the user toggle layers (total dose vs per nuclide) and adjust opacity, to reduce occlusion of the real ground.

### Gaps
- I found no user study of outdoor, large-area (about 100 m) radiation AR, and no study comparing ground-draped vs floating overlays outdoors.

## 4. Reported problems and lessons learned

### Takeaway
Reported problems are **occlusion of the real scene, clutter and unclear boundaries, see-through display contrast limits, small field of view, compute limits on the device (offloading to a PC or server), slow data convergence, and novelty bias in user feedback**. For outdoor georeferenced AR, **localization accuracy (GNSS/heading)** is the dominant problem.

### Cited Findings
- **LIST CHI 2024:**
  - The continuous overlay **occluded** the task objects.
  - "Circle" got the most negative comments.
  - "Arrow" was called "too much information", with "difficult to find the boundary".
  - Optical see-through **contrast** limits (it cannot render black).
  - The **52° FOV** let users see around the overlay.
  - Short trials gave small effect sizes. — [arXiv 2403.05403](https://arxiv.org/html/2403.05403v1)
- **UMich:**
  - Weak sources mean rare double-scatter events, so slow image convergence: tens of seconds to minutes, and over an hour for sub-1 m convergence.
  - The NN was trained only on simulated data, has no uncertainty estimate, and covers azimuth only.
  - Users underestimated angular uncertainty when reading 2D images.
  - Positive feedback may reflect novelty. — [PMC9825402](https://pmc.ncbi.nlm.nih.gov/articles/PMC9825402/)
- **Compute offloading:**
  - The IR dose system ran Monte Carlo on an external PC because the HoloLens lacks the power, with about 4 s latency. — [ResearchGate](https://www.researchgate.net/publication/349378232_Mixed_Reality_Visualization_of_Radiation_Dose_for_Health_Professionals_and_Patients_in_Interventional_Radiology)
  - uOttawa/CNL uses a two-tier client/server design. — [ETS PDF](https://espace2.etsmtl.ca/31972/1/497%20-%20Augmented%20reality-based%20radiation%20.pdf)
- **Outdoor localization:**
  - It is "one of the most critical issues in outdoor AR". — [AAU](https://vbn.aau.dk/ws/files/465322216/Augmented_Reality_for_Subsurface_Utility_Engineering_Revisited_manuscript.pdf)
  - Smartphone GPS was insufficient, so external GPS was used. — [bib-bvb](https://bvbvf1.bib-bvb.de/vufind/PrimoRecord/cdi_proquest_journals_2407765435)
  - Urban-canyon GNSS loss and stale GIS data. — [Unimelb](https://minerva-access.unimelb.edu.au/server/api/core/bitstreams/40db48fc-fbf3-4fc9-953c-5fbc128840d5/content)
- **Benefit of simulated sources for training:** no exposure risk, while trainees still act in the real environment. — [ERCIM](https://ercim-news.ercim.eu/en116/r-i/using-augmented-reality-for-radiological-incident-training); [arXiv 2403.05403](https://arxiv.org/html/2403.05403v1)
- **Smartphone camera-as-dosimeter apps** (e.g. GammaPixel) were generally inaccurate against the true dose-rate field in Brookhaven tests. This is relevant if anyone suggests measuring with the iPad itself. — [OSTI 1633327](https://www.osti.gov/servlets/purl/1633327)

### Inferences
- The iPad is a video see-through display, so it avoids the HoloLens contrast and black-rendering problem. **Sunlight glare on the screen** is the outdoor equivalent. I found no source on this, but expect it.
- Because our data is precomputed (GeoTIFF), we avoid the convergence and latency problems. The remaining risk is almost entirely **registration**: GNSS and compass, then VIO drift. Showing the calibration state, and the estimated error, honestly in the UI addresses the "user trust" issue.

### Gaps
- No radiation-AR source discusses outdoor sunlight readability, drift over tens of metres, or user trust in georegistered overlays specifically.

## 5. Open-source code and datasets

### Takeaway
The only clearly open radiation-AR codebase I found is **UMich DNNG's HoloLens 2 Unity visualization** (GitLab). The others are closed, patented or not stated.

### Cited Findings
- UMich DNNG HoloLens visualization, public GitLab (Unity + Python/Rust acquisition). Data available on request. — [GitLab](https://gitlab.eecs.umich.edu/umich-dnng/dnng-hololens-visualization); [PMC9825402](https://pmc.ncbi.nlm.nih.gov/articles/PMC9825402/)
- UT Austin NRG has a public GitHub org (UTNuclearRoboticsPublic), but the AR radiation digital twin is not stated as open. — [UT NRG](https://sites.utexas.edu/nrg/digital-twin-ar-radiation/)
- uOttawa/CNL code: availability not stated. It uses open libraries (MRTK 3, VTK, Open3D). — [ETS PDF](https://espace2.etsmtl.ca/31972/1/497%20-%20Augmented%20reality-based%20radiation%20.pdf)

### Inferences
- The UMich shader approach (sampling a radiation image per mesh fragment) maps directly onto a RealityKit custom material or ShaderGraph. Sampling our GeoTIFF texture by the world XZ coordinate of the ARKit mesh or ground plane is the analogue.

### Gaps
- I found no public ARKit/Swift radiation-AR project and no public outdoor AR radiation dataset. JAEA airborne/3D maps exist, but I did not verify whether downloadable formats are available.
