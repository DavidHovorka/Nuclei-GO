# Vítejte na HackFJFI

**Kdy:** 4.–7. 12. 2026
**Kde:** Vector Space NTK

## Kde co najdete

Připojte se na oficiální [Discord server](https://discord.gg/9Neur4YZK), kde najdete aktuální informace a oznámení.

## Harmonogram

**Pá 4. 12.** (Vector Space)

- 15:00–16:00 Registrace, občerstvení
- 16:00–17:50 Zahájení, pravidla, úlohy
- 17:50–20:00 Výběr úlohy, konzultace
- 20:00+ Práce na místě nebo na dálku

**So 5. 12.** (Vector Space, NTK nebo vlastní prostory)

- Celý den: práce, podpora na Discordu, občerstvení
- **23:59 Termín odevzdání projektu**

**Ne 6. 12.** (online, NTK nebo vlastní prostory)

- 09:00–16:00 Technické hodnocení
- 16:00 Vyhlášení finalistů
- **23:59 Finalisté: termín odevzdání finální prezentace**

**Po 7. 12.** (Vector Space)

- 12:30 Příchod finalistů, technická zkouška
- 13:00 Zahájení finále (5 min prezentace + 5 min dotazy)
- 13:10–15:00 Prezentace 1
- 15:00–15:30 Přestávka na kávu
- 15:30–17:20 Prezentace 2
- 17:20–18:00 Porada poroty
- 18:00–19:00 Výsledky a ceny
- 19:00+ Afterparty

## Formát soutěže

1. **Vyberte si úlohu**: po představení úloh si každý tým jednu vybere. Úlohy můžete probrat s porotou a garanty úloh.
2. **Vytvořte řešení**: pracujte na místě nebo na dálku.
3. **Technické hodnocení**: porota zhodnotí řešení a pro každou úlohu vybere **čtyři finálové týmy**.
4. **Příprava na finále**: finalisté odevzdají svou prezentaci.
5. **Finále**: každý finálový tým představí svou práci.

## Jak odevzdat projekt

Před termínem odevzdání pushněte projekt do větve `main` v GitHub repozitáři svého týmu.

- **GitHub účet:** k práci na projektu ho potřebujete
- **Kapitáni týmů:** vyplňte formulář z našeho e-mailu. Dáme vám přístup k repozitáři. Spoluhráče přidáte v Settings > Collaborators and teams > Add people
- **Členové týmu:** kapitán vás přidá do repozitáře. Přijměte pozvánku, abyste získali přístup

- **Kód:** udržujte ho čitelný a přidávejte komentáře
- **README:** podrobně vysvětlete celý repozitář a kód
- **Licence:** váš projekt je zveřejněn pod [licencí MIT](<https://opensource.org/license/mit>)

## Finální prezentace

Čtyři finálové týmy z každé úlohy musí odevzdat prezentaci jako **PDF** přes [tento formulář](<https://forms.gle/zpjmAa4spetNVw5ZA>).

- **Vyhlášení finalistů:** neděle 6. 12. v 16:00
- **Finále:** pondělí 7. 12. od 13:00 ve Vector Space
- **Formát:** 5 minut prezentace + 5 minut dotazy

## Tipy ke Gitu

- Stažení repozitáře: `git clone <odkaz na repo>`
- Než začnete pracovat: `git pull`
- Udržujte lokální repozitář aktuální vůči vzdálenému
- Uložení a sdílení: zkontrolujte `git status`, pak spusťte `git add .`, `git commit -m "Co jste změnili"` a `git push`
- Commitujte po malých kouscích a často, s jasnými zprávami
- Pracujte ve větvi: `git switch -c my-feature`, první push přes `git push -u origin my-feature`, pak sloučení přes pull request
- Nikdy necommitujte hesla, API klíče ani soubory `.env`. Pokud jste nějaký pushnuli, okamžitě ho zneplatněte
- Nedělejte force push do `main`
- Nečekejte na poslední chvíli: vaše finální práce musí být pushnutá a sloučená do `main` před termínem odevzdání

## Návody ke Gitu

- [Git in 100 seconds](<https://www.youtube.com/watch?v=hwP7WQkmECE>) (Fireship)
- [Git and GitHub crash course](<https://www.youtube.com/watch?v=RGOj5yH7evk>) (freeCodeCamp)
- [Learn Git in 1 hour](<https://www.youtube.com/watch?v=8JJ101D3knE>) (Programming with Mosh)
- [Git branches tutorial](<https://www.youtube.com/watch?v=e2IbNHi4uCI>) (freeCodeCamp)
**Pro hlubší studium:** [MIT: version control](<https://missing.csail.mit.edu/2026/version-control/>)

## Jak psát dobrý kód

**Udržujte ho čitelný**

- Používejte jasné názvy: `total_price` je lepší než `tp`
- Funkce pište krátké, každou s jedním úkolem
- Kde to dává smysl, kód znovu používejte místo kopírování
- Komentáři vysvětlujte proč, ne to, co je zřejmé
- Mažte nepoužívaný a zakomentovaný kód

**Dokumentujte složité funkce**
Přidejte docstring (nebo jeho obdobu ve vašem jazyce), který vysvětlí, co funkce dělá, jaké má vstupy, jaký je výsledek a co je na ní překvapivého.

**Kde to pomůže, používejte typové anotace**
Usnadňují pochopení vstupů a výstupů.

## Lintery a formátovače

**Linter** hledá pravděpodobné chyby a špatné postupy. **Formátovač** udržuje jednotný styl kódu.

- **Python:** Ruff
- **JavaScript / TypeScript:** ESLint a Prettier
- **Ostatní jazyky:** použijte jejich běžné nástroje
Většina IDE pro tyto nástroje nabízí rozšíření nebo vestavěnou podporu.

## Osvědčené postupy

- **Začněte jednoduše:** nejdřív postavte funkční verzi, pak přidávejte funkce
- **Organizujte projekt:** související kód seskupte do jasně pojmenovaných souborů a složek
- **Ošetřujte chyby:** kontrolujte uživatelský vstup a externí data a chyby tiše neignorujte
- **Testujte průběžně:** ověřujte důležité funkce, neplatný vstup a okrajové případy
- **Chraňte tajné údaje:** API klíče a hesla nepatří do kódu ani do Gitu. Sdílejte `.env.example` bez skutečných hodnot
- **Uveďte závislosti:** použijte soubory jako `pyproject.toml`, `requirements.txt` nebo `package.json` a commitujte lock soubory, pokud je váš nástroj vytváří
- **Vyhněte se osobním cestám:** projekt by neměl záviset na souborech, které existují jen na vašem počítači
- **Rozumějte svému kódu:** kontrolujte vše zkopírované nebo vygenerované AI a dodržujte licence kódu, který znovu používáte
- **Zvažte použití [uv](<https://docs.astral.sh/uv/>)**: spravuje verzi Pythonu, virtuální prostředí i balíčky projektu.
- **Necommitujte:** `.venv/`
