# Simulace fúze polohy

Výzkumné nástroje převzaté a upravené z větve `docs/gps-fusion-strategy`, commit `369e86a`. Kontext, rozdíly proti aplikaci a postup měření na iPadu popisuje [fúze polohy](../fuze-polohy-gps-arkit.md).

**Nejde o test přesnosti HotspotAR.** Python EKF je samostatný model. Liší se od Swift jádra inicializací, procesním šumem, převodem `horizontalAccuracy`, obnovou po resetu, zpracováním bodů i výpočtem reportované nejistoty. Například Python standardně používá `tau_b=120 s` a šum GPS `clip(0.5*hacc,1,15)`, zatímco Swift standardně používá `tauB=300 s` a `max(0.05,horizontalAccuracy)`. Python `sigma_pos=sqrt(P_EE+P_NN)` také není Swift `sigmaPos`, který vychází z největšího vlastního čísla pozičního bloku. Python neověřuje jejich shodu.

Model vytváří 20minutovou trasu na ploše přibližně 100 × 100 m, GPS a kompas při 1 Hz a AR trajektorii při 10 Hz. Základní scénář porovnává běžný šum, těžší scénář přidává pomalou chybu GPS, magnetické anomálie a reset AR sezení. Všechna data jsou syntetická, semínka pevná. Žádný skript nečte skutečnou polohu, dataset z `assignments/` ani síť.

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

Závislosti `numpy` a `matplotlib` jsou připnuté v existujících requirements souborech. Počet procesů je ve výchozím stavu 1; lze ho zvýšit podle dostupných prostředků. Počet běhů musí být kladný. Jediný běh funguje i se zapnutým průzkumem korelačních časů.

`sim.py` zapisuje `tables.md`, `error_vs_time.png` a `trace_S2_one_run.png` do ignorovaného `synthetic/output/fusion-research/`. Volitelný `--out` vybírá jinou výstupní složku; používat jen dočasnou složku nebo ignorovaný výstup. Opakované spuštění přepíše soubory v této složce. Výsledky nepřidávat do Gitu. Import modulů sám žádné soubory nevytváří.

## Jak číst výsledky

- `A1`, `A2`, `A3`: jednorázové ukotvení, ukotvení na každou GPS a komplementární filtr.
- `B1`, `B2`: vážený rigidní fit GPS a AR trasy, přes celou relaci nebo 300s okno.
- `C`, `D`, `E`: Python EKF bez pomocných referencí, s hypotetickými zdmi nebo dvěma kontrolními body.
- `+S`: vyhlazené vykreslení. Menší cukání samo neznamená menší chybu.
- Chyba se hodnotí u uživatele i 50 m před ním. Tabulka kombinuje běhy a časové vzorky v uvedených intervalech; nejde o distribuci nezávislých terénních měření.
- Reportované pokrytí `error < 2*sigma` je kontrola konzistence konkrétního modelu, nikoli záruka 95% bezpečnosti. Výchozí model zdí s dosahem 25 m nepopisuje měřicí dosah LiDARu iPadu.

`exp_gcp.py` sleduje růst chyby po dvou bodech a citlivost na bias GPS. `exp_walls.py` mění hypotetický dosah zdí a chybu jejich mapy. `tune.py` porovnává chybu s pohybem obrazu při různých parametrech. Parametry před použitím vztáhnout ke konkrétní otázce a výsledky nepromítat do aplikace bez nezávislého ověření.

## Automatické ověření

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m pytest
```

Syntetické testy kontrolují reprodukovatelnost, bezchybnou trajektorii, výpadek/reset a numerickou kovarianci modelu. Neověřují Apple frameworky, Swift filtr ani fyzickou přesnost. Testy zapisují pouze do pytest dočasných složek.
