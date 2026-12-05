# Předání veškeré zbývající lokální práce Kotvičovi

Archiv z 5. 12. 2026 zachovává beze změn lokální práci ze všech Git worktrees a všechny zbývající nepushnuté commity. Není to hotová implementace ani doporučení vše mergovat. Starší varianty mohou duplikovat nebo přepisovat novější změny; Kotvič musí vybrat potřebné části.

## Rozpracované změny

Patche obsahují kompletní rozdíl proti uvedenému commitu, včetně nesledovaných souborů (audit, skripty, zdroje, testy a dokumentace). Ignorované buildy, prostředí, podpisové údaje a senzorové záznamy nejsou součástí zálohy. Existující změny AI_USE.md jsou pouze zachované uvnitř historických patchů, aktuální deklaraci tento PR nemění.

| Původní větev | Výchozí commit | Počet souborů | Patch |
|---|---|---:|---|
| `main-local-audit` | `dc285c8f7293` | 1 | [main-local-audit.patch](worktrees/main-local-audit.patch) |
| `finish-analysis-part` | `032b3e3dcd85` | 25 | [finish-analysis-part.patch](worktrees/finish-analysis-part.patch) |
| `feat/hotspot-ar-app` | `d5e0c6bac60d` | 3 | [feat--hotspot-ar-app.patch](worktrees/feat--hotspot-ar-app.patch) |
| `feat/hotspot-core` | `d5e0c6bac60d` | 12 | [feat--hotspot-core.patch](worktrees/feat--hotspot-core.patch) |
| `t3/ipad-synthetic-data-deploy` | `a14d30b0601f` | 4 | [t3--ipad-synthetic-data-deploy.patch](worktrees/t3--ipad-synthetic-data-deploy.patch) |
| `t3/multilayer-nuclide-import` | `a14d30b0601f` | 16 | [t3--multilayer-nuclide-import.patch](worktrees/t3--multilayer-nuclide-import.patch) |
| `t3/document-ipad-ar-app` | `fdce93e67aee` | 3 | [t3--document-ipad-ar-app.patch](worktrees/t3--document-ipad-ar-app.patch) |
| `t3/sensor-reset-jump-fixes` | `a14d30b0601f` | 6 | [t3--sensor-reset-jump-fixes.patch](worktrees/t3--sensor-reset-jump-fixes.patch) |

## Lokální commity

- `fdce93e67aee1d4757e4ecf69fdb08ff28d65414`: [fdce93e67aee1d4757e4ecf69fdb08ff28d65414.patch](commits/fdce93e67aee1d4757e4ecf69fdb08ff28d65414.patch). Větve: backup/pre-pull-7, feat/hotspot-ipad, t3/document-ipad-ar-app.
- `741c6848e7f87a61903a46bedaa75d1547cb5d6e`: [741c6848e7f87a61903a46bedaa75d1547cb5d6e.patch](commits/741c6848e7f87a61903a46bedaa75d1547cb5d6e.patch). Větve: backup/pre-pull-7.
- `c9b68c5663302329030deb91999ce7643bd2731b`: [c9b68c5663302329030deb91999ce7643bd2731b.patch](commits/c9b68c5663302329030deb91999ce7643bd2731b.patch). Větve: t3/fix-near-source-dose-dip.

## Obnova

1. Zkopírujte požadovaný patch mimo pracovní kopii nebo použijte absolutní cestu.
2. V čisté pracovní kopii přejděte na `base_commit` z manifestu a použijte `git apply --index /absolute/path/to/worktree.patch`.
3. Pokud je výchozí commit sám lokální, nejprve obnovte jeho commit patch pomocí `git am /absolute/path/to/commit.patch` nad rodičem z položky `parents` v manifestu. Tyto patche zachovávají původní autory a metadata.
4. Před převzetím do main vyřešte konflikty, proveďte review a spusťte odpovídající testy a build.

## Co je zvlášť

Opravy NTK jsou již pushnuté v PR #27 (`fix/field-ntk-feedback`, `d30bf5b`). Rozpracovaný Field link je již pushnutý v PR #28 (`feat/field-link`, `f046a31`). Tento archiv je neduplikuje.

## Ověření archivu

Všechny worktree patche byly aplikované do odděleného dočasného Git indexu a výsledné tree ID se přesně shodovalo se snapshotem původní práce. Manifest obsahuje SHA-256 souborů a kompletní seznam cest. Původní worktrees, pracovní soubory i indexy zůstaly nedotčené. Aplikační testy ani test na fyzickém iPadu se při archivaci nespouštěly.
