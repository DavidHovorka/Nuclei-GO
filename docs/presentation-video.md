# Prezentační video Hotspot AR

Padesátisekundový sestřih pro prezentaci projektu Strážci měsíčního svitu
na HackFJFI 2026. Vznikl z existujícího záznamu 3D prohlížeče, klipů aplikace
na iPadu a dvou již připravených terénních snímků ze složky `docs/img/field/`.
Zdrojové záznamy zůstaly beze změny. Tato změna neupravuje aplikaci.

## Stažení

MP4 je přílohou [pracovního konceptu vydání pro PR #137](https://github.com/DavidHovorka/strazci-mesicniho-svitu/releases/tag/untagged-60e04643b14343fcdcb0).
**Nejde o publikované vydání aplikace.** Koncept je dostupný přihlášeným
spolupracovníkům s právem zápisu do repozitáře, tedy i ověřenému příjemci
`@KotvicCodes`. Anonymní odkaz může vrátit 404. Video není součástí historie
Gitu a samotné sloučení dokumentace je nezveřejní. Případné veřejné vydání
vyžaduje samostatné rozhodnutí týmu.

Alternativou je stažení pod přihlášeným účtem s odpovídajícím oprávněním:

```sh
gh release download hotspot-ar-video-pr137 \
  --repo DavidHovorka/strazci-mesicniho-svitu \
  --pattern hotspot-ar-presentation-1080p.mp4
```

Souvislosti: [PR #137](https://github.com/DavidHovorka/strazci-mesicniho-svitu/pull/137)
a [koordinační issue #35](https://github.com/DavidHovorka/strazci-mesicniho-svitu/issues/35).

## Obsah a styl

- 0–16 s: 3D hotspoty, dávkový příkon a izolinie.
- 16–27 s: samostatné vrstvy Cs-137 a Co-60.
- 27–36 s: mapa na iPadu a ukázka zaměření kontrolního bodu.
- 36–44 s: dva terénní snímky AR, výslovně označené jako snímky.
- 44–50 s: návrat k 3D přehledu a závěrečný titulek.

Tmavý vizuál s limetkovými a fialovými akcenty, české titulky,
krátké prolínačky a původní syntetizovaná instrumentální hudba. Zdrojový
zvuk není použit. Obraz aplikace zachovává poměr stran; u desktopového
záznamu je odstraněna horní lišta mimo aplikaci.

## Co video dokládá a co ne

Radiační vrstvy jsou trvale označené jako **simulovaná radiační data**.
Terénní záběry ukazují rozhraní a vizualizaci, nikoli nové měření radiace,
certifikaci nebo ověřenou přesnost ukotvení. AR nenahrazuje dozimetr.
Záběry neukazují osoby, čitelné SPZ, osobní cesty ani systémové notifikace.
Ve videu zůstává uvedení mapových podkladů ČÚZK a OpenStreetMap.
Neproběhla nová instalace ani nový test na fyzickém iPadu.

Skill `fr-design` nebyl v prostředí dostupný; titulky a kompozice byly
připravené přímo. Soubor `AI_USE.md` se nemění.

## Ověření exportu

- Soubor: `hotspot-ar-presentation-1080p.mp4`, 19 234 589 bajtů.
- Délka videa i zvuku: 50,000 s; 1 500 videosnímků.
- Obraz: H.264, 1920 × 1080, 30 fps, poměr stran 16:9.
- Zvuk: AAC, 48 kHz, stereo; maximální úroveň přibližně −3,74 dBFS.
- Úplné dekódování obrazu a audia pomocí FFmpeg s `-xerror` skončilo
  kódem 0 a prázdným chybovým logem.
- Vizuálně zkontrolovány reprezentativní finální snímky všech deseti scén,
  detail zaměření i první a poslední snímek. Na konci obraz i hudba doznívají.

SHA-256 MP4:

```text
275118f97314b5abe0af9ce64da2ab9009e5416da4c901068e476b605c48248e
```

Jde výhradně o média a dokumentaci; nesouvisející Python a iOS testy
nebyly pro tuto změnu spouštěny. Před commitem a pushem je ověřena
shoda `AGENTS.md` a `CLAUDE.md` příkazem `cmp`.
