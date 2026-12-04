# Simulace fúze polohy (GPS + ARKit + kompas)

Monte Carlo simulace k rešerši [`fuze-polohy-gps-arkit.md`](../fuze-polohy-gps-arkit.md). Porovnává metody, jak odhadnout transformaci mezi souřadnicemi ARKitu a mapou: jednorázové ukotvení, přeukotvení na každé měření GPS, dávkové nejmenší čtverce, EKF, EKF se zdmi z LiDARu a EKF s kontrolními body.

Modely chyb (GPS, kompas, drift ARKitu) jsou **předpoklady**, ne měření na našem iPadu. Parametry scénářů jsou na začátku `results/tables.md`.

## Spuštění

Potřebuje Python 3.11+, `numpy` a `matplotlib`. Semínka náhodných čísel jsou pevná, výsledky jsou opakovatelné.

```bash
python sim.py 100     # 2 scénáře × 100 běhů + citlivost na τ → results/tables.md, results/*.png (~3 min na 20 jádrech)
python exp_gcp.py     # jak rychle vyprchá přesnost po 2 kontrolních bodech → stdout (kopie v results/exp_gcp.txt)
python exp_walls.py   # přínos zdí z LiDARu podle dosahu a přesnosti půdorysů → stdout (kopie v results/exp_walls.txt)
python tune.py        # ladění šumu EKF a vyhlazení vykreslování (chyba vs. cukání)
```

## Soubory

| Soubor | Obsah |
|---|---|
| `sim.py` | Model skutečnosti, všechny odhadové metody, vyhlazení vykreslování a metriky. Třída `EKF` je referenční implementace pro přepis do Swiftu (6 stavů, 4 typy měření). |
| `exp_gcp.py`, `exp_walls.py`, `tune.py` | Doplňkové experimenty, importují `sim.py`. |
| `results/tables.md` | Tabulky chyb (medián / 90. percentil) pro oba scénáře a citlivost na τ. |
| `results/error_vs_time.png` | Medián chyby v čase u uživatele a 50 m před ním. |
| `results/exp_gcp.txt`, `results/exp_walls.txt` | Výstupy doplňkových experimentů. |
