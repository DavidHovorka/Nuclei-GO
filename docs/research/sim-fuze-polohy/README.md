# Simulace fúze polohy

Výzkumné nástroje převzaté a upravené z větve `docs/gps-fusion-strategy` (commit `369e86a`). Kontext, rozdíly oproti aplikaci a měření na iPadu popisuje [fúze polohy](../fuze-polohy-gps-arkit.md).

**Simulace netestuje přesnost Nuclei GO.** Python EKF je samostatný model a od Swift jádra se liší inicializací, procesním šumem, převodem `horizontalAccuracy`, obnovou po resetu, zpracováním bodů i výpočtem reportované nejistoty. Python například standardně používá `tau_b=120 s` a šum GPS `clip(0.5*hacc,1,15)`. Swift používá `tauB=300 s` a `max(0.05,horizontalAccuracy)`. Také Python `sigma_pos=sqrt(P_EE+P_NN)` se liší od Swift `sigmaPos`, která vychází z největšího vlastního čísla pozičního bloku. Shodu těchto veličin Python neověřuje.

Model simuluje 20minutovou trasu na ploše přibližně 100 × 100 m. GPS a kompas se vzorkují při 1 Hz, AR trajektorie při 10 Hz. Základní scénář používá běžný šum; náročnější přidává pomalou chybu GPS, magnetické anomálie a reset AR sezení. Data jsou syntetická a semínka pevná. Skripty nečtou skutečnou polohu, dataset z `assignment/` ani síť.

## Spuštění

Z kořene repozitáře s Pythonem 3.12 nebo novějším a existujícím izolovaným prostředím:

```bash
.venv/bin/pip install -r requirements-dev.txt

# Ověření spuštění včetně vykreslení, bez statistické průkaznosti.
.venv/bin/python docs/research/sim-fuze-polohy/sim.py --runs 1 --workers 1 --no-sensitivity

# Více běhů a citlivost na korelační čas GPS. Může trvat výrazně déle.
.venv/bin/python docs/research/sim-fuze-polohy/sim.py --runs 60 --workers 4

# Doplňkové experimenty; výsledky vypisují pouze na standardní výstup.
.venv/bin/python docs/research/sim-fuze-polohy/exp_gcp.py --runs 60 --workers 4
.venv/bin/python docs/research/sim-fuze-polohy/exp_walls.py --runs 60 --workers 4
.venv/bin/python docs/research/sim-fuze-polohy/tune.py --runs 20 --workers 4
```

Verze `numpy` a `matplotlib` jsou připnuté v existujících requirements souborech. Výchozí počet procesů je 1, lze ho zvýšit podle dostupných prostředků. Počet běhů musí být kladný. I jeden běh funguje se zapnutým zkoumáním korelačních časů.

`sim.py` zapisuje `tables.md`, `error_vs_time.png` a `trace_S2_one_run.png` do ignorované složky `synthetic/output/fusion-research/`. Volitelným `--out` lze vybrat jinou složku; použijte dočasný nebo ignorovaný výstup. Další spuštění její soubory přepíše. Výsledky necommitujte. Samotný import modulů žádné soubory nevytváří.

## Jak číst výsledky

- `A1`, `A2`, `A3`: jednorázové ukotvení, ukotvení na každou GPS a komplementární filtr.
- `B1`, `B2`: vážený rigidní fit GPS a AR trasy, přes celou relaci nebo 300s okno.
- `C`, `D`, `E`: Python EKF bez pomocných referencí, s hypotetickými zdmi nebo dvěma kontrolními body.
- `+S`: vyhlazené vykreslení. Menší cukání samo neznamená menší chybu.
- Chyba se vyhodnocuje u uživatele i 50 m před ním. Tabulka slučuje běhy a časové vzorky v uvedených intervalech, nejde tedy o rozdělení nezávislých terénních měření.
- Pokrytí `error < 2*sigma` ověřuje konzistenci tohoto modelu, ale nezaručuje 95% bezpečnost. Výchozí model zdí s dosahem 25 m neodpovídá měřicímu dosahu LiDARu iPadu.

`exp_gcp.py` sleduje růst chyby po dvou bodech a citlivost na bias GPS. `exp_walls.py` mění hypotetický dosah zdí a chybu mapy. `tune.py` porovnává chybu s pohybem obrazu při různých parametrech. Před použitím vztáhněte parametry ke konkrétní otázce a nezavádějte výsledky do aplikace bez nezávislého ověření.

## Automatické ověření

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m pytest
```

Syntetické testy ověřují reprodukovatelnost, bezchybnou trajektorii, výpadek či reset a numerickou kovarianci modelu. Netestují Apple frameworky, Swift filtr ani fyzickou přesnost. Zapisují pouze do dočasných složek pytestu.
