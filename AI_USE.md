# Prohlášení o použití AI

Sem uveďte své prohlášení o použití AI. Můžete například uvést, že používáte nástroje AI jako pomoc při generování kódu, psaní dokumentace nebo jiných relevantních úkolech. Buďte transparentní ohledně rozsahu, v jakém se AI na projektu podílela.

## Dosavadní použití AI

- **Claude Code (Claude Opus 5.5):** překlad dokumentace repozitáře z angličtiny do češtiny (`README.md`, `INFO.md`, `AI_USE.md`, `assignments/*/ASSIGNMENT.md`). Vzorce, kód, názvy souborů a odkazy zůstaly beze změny. Překlad je potřeba zkontrolovat člověkem.
- **Claude Code (Claude Opus 5.5), 4. 12. 2026: rešerše orientace iPadu v terénu** ([`docs/research/`](docs/research/README.md)). Několik sub-agentů s webovým vyhledáváním zpracovalo dílčí témata (přesnost kompasu a GPS, komerční GIS AR, radiační AR projekty, ARKit na iPadu, kalibrace z okraje plochy, vzdálené cíle a Slunce, zarovnání podle okolí, akademické metody). Kontrolní (master) agent jejich závěry porovnal, opravil rozpory a klíčová čísla (chyby azimutu, potřebný azimut 0,2°, převod S-JTSK → ETRS89, magnetickou deklinaci, přesnost `Float`) přepočítal vlastními skripty v Pythonu (pyproj, pygeomag). AI napsala i shrnutí a úpravy README. Zdroje jsou v reportech odkázané, ale závěry jsou zčásti odhady: přesnost postupu, drift ARKitu a zaměřování musí tým ověřit testem v terénu na skutečném iPadu.
