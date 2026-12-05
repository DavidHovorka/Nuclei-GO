## Co PR dělá

<!-- Které issue řeší (Closes #…), co se změnilo a proč. -->

## Ověření

- [ ] `ruff check .`, `ruff format --check .`, `python -m pytest`, `cmp AGENTS.md CLAUDE.md`
- [ ] `swift test --package-path app/HotspotCore` a `swift test --package-path app/HotspotAR/Support` (pokud se mění `app/`)
- [ ] README (a další dotčená dokumentace) aktualizované, záznam v `AI_USE.md`, pokud pomáhala AI

## Test na iPadu (doplní ten, kdo má iPad)

<!-- Co přesně vyzkoušet na fyzickém iPadu. CI ani simulátor nemají kameru, GPS, kompas ani LiDAR. -->
- [ ] Nainstalováno přes `scripts/ipad_install.sh <větev>`
- [ ] …
