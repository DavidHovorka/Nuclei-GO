# Prohlášení o použití AI

Při vývoji projektu jsme používali nástroje umělé inteligence v souladu s rámcovými pravidly ČVUT pro používání umělé inteligence. AI nám pomáhala hlavně s implementací kódu a s rešeršemi. Za výsledný kód, výsledky i dokumentaci odpovídá tým: o zadání, návrhu a sloučení změn rozhodujeme my a výstupy AI kontrolujeme.

## Použité nástroje

- **Claude Code** (Anthropic): agentní nástroj pro práci s kódem v terminálu.
- **OpenAI Codex**: agentní nástroj pro práci s kódem.
- **Google Antigravity**: agentní vývojové prostředí.

Všechny nástroje pracovaly přímo nad repozitářem, některé úlohy řešilo souběžně více agentů.

Pro návrh uživatelského rozhraní používá Claude Code skill pro frontend design `fr-design`, který je přímo v repozitáři ([`.claude/skills/fr-design/SKILL.md`](.claude/skills/fr-design/SKILL.md), licence Apache 2.0). Skill dává agentovi zásady pro vizuální návrh, typografii a rozvržení, aby rozhraní nepůsobilo jako šablona.

## K čemu jsme AI používali

- **Implementace kódu.** AI psala a upravovala velkou část kódu podle našeho zadání: analytickou pipeline v Pythonu (`hotspots/`) včetně map, izolinií, detekce radionuklidů a exportů, výpočetní jádro `app/HotspotCore` a aplikaci pro iPad `app/HotspotAR`, import výsledků do iPadu, umístění lokality na aktuální pozici pro test v terénu mimo Letnou (`scripts/make_field_test_site.py`), 3D prohlížeč nad terénem, jednotkové a regresní testy a CI workflow.
- **Rešerše knihoven a technologií.** Hledání a porovnání vhodných knihoven a API a jejich správného použití, například `rasterio`, `pyproj`, `contourpy`, `scipy`, ARKit, RealityKit, CoreLocation a Three.js, včetně jejich licencí a omezení.
- **Rešerše fyziky a metodiky.** Gama spektrometrie a volba energetických oken ([`docs/windows.md`](docs/windows.md)), identifikace radionuklidů a fit píků ([`docs/nuclides.md`](docs/nuclides.md)), přepočty dávkového příkonu, souřadnicové systémy (S-JTSK, ETRS89), magnetická deklinace a přesnost GNSS, kompasu a ARKitu včetně kalibračních metod ([`docs/research/`](docs/research/README.md)). Klíčová čísla z rešerší jsme přepočítali pomocnými skripty a zdroje jsou v reportech odkázané.
- **Návrh uživatelského rozhraní.** Při návrhu vzhledu a rozvržení rozhraní AI používá skill pro frontend design (viz výše). Výsledné rozhraní kontrolujeme sami.
- **Revize kódu.** Nezávislí agenti procházeli změny před sloučením, hledali chyby a nalezené vady jsme ověřili proti kódu a opravili s regresními testy.
- **Dokumentace a překlad.** Přepis a překlad zadání do češtiny ([`TASKS.md`](TASKS.md)), překlad dokumentace repozitáře a psaní README a návodů, například [`docs/workflow.md`](docs/workflow.md).
- **Rozbor přesnosti kontrolních bodů (5. 12. 2026).** Dokument [`docs/research/control-points-accuracy.md`](docs/research/control-points-accuracy.md) vznikl jako samostatná jen čtecí rešerše bez změny kódu: rozbor kalibrace, diagnostik z iPadu a zdrojů bodů. Zadal ji koordinátor v T3 Code. Práci začal Codex (model gpt-6.2-sol), který skončil na limitu využití; dokončil ji Claude Code (model Claude Sonnet 5.5) v T3 Code a čísla z diagnostik přepočítal vlastními skripty. Tvrzení o zdrojích jsou rozlišena na ověřená, odhad a neověřeno; všechna je třeba před použitím v terénu potvrdit člověkem.

## Jak jsme výstupy AI ověřovali

- Každá změna prošla pull requestem a automatickými kontrolami: `pytest`, `ruff`, testy balíčků Swift a sestavení iOS v CI.
- Analytickou pipeline jsme ověřovali i na syntetických scénářích z generátoru `synthgen/`.
- Chování aplikace závislé na senzorech jsme testovali na fyzickém iPadu. Přesnost AR v terénu a vědeckou interpretaci výsledků musí vždy potvrdit člověk, testy ani AI ji nenahrazují.

Poznámka: u generátoru syntetických datasetů `synthgen/` a dokumentace [`docs/dataset.md`](docs/dataset.md) a [`docs/synthetic-dataset.md`](docs/synthetic-dataset.md) není v historii gitu doloženo použití nástrojů AI.
