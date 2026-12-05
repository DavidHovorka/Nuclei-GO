# Prezentační video Hotspot AR

Čtyřiatřicetisekundový sestřih pro prezentaci projektu Strážci měsíčního svitu
na HackFJFI 2026. Vznikl ze záznamu 3D prohlížeče a ze tří snímků z iPadu.
Zdrojové záznamy zůstaly beze změny. Tato změna neupravuje aplikaci.

Na žádost týmu (komentář @KotvicCodes v PR #137) video **neobsahuje žádné
vodorovné plochy**: ani plošný rastr dávky, ani výplně ležící na zemi.
Zůstaly jen 3D hotspoty, izolinie a svislé stěny radionuklidů. Proto byly
vyřazeny také scény s plošnými vrstvami Cs-137 a Co-60 z 3D prohlížeče.

## Stažení

MP4 je přílohou [pracovního konceptu vydání pro PR #137](https://github.com/DavidHovorka/strazci-mesicniho-svitu/releases/tag/untagged-60e04643b14343fcdcb0).
**Nejde o publikované vydání aplikace.** Koncept je dostupný přihlášeným
spolupracovníkům s právem zápisu do repozitáře, tedy i ověřenému příjemci
`@KotvicCodes`. Anonymní odkaz může vrátit 404. Video není součástí historie
Gitu a samotné sloučení dokumentace je nezveřejní. Případné veřejné vydání
vyžaduje samostatné rozhodnutí týmu.

Přílohy konceptu:

- `hotspot-ar-presentation-1080p.mp4`: hotové video;
- `hotspot-ar-editable-bundle.zip`: upravitelný balíček (HTML, čisté scény,
  hudba, tři snímky z iPadu bez metadat a exportní skript);
- `field-control-point.jpg`, `field-walls-overview.jpg`, `field-wall-co57.jpg`:
  použité snímky z iPadu bez metadat.

Stažení pod přihlášeným účtem s odpovídajícím oprávněním:

```sh
gh release download hotspot-ar-video-pr137 \
  --repo DavidHovorka/strazci-mesicniho-svitu \
  --pattern hotspot-ar-presentation-1080p.mp4
```

Souvislosti: [PR #137](https://github.com/DavidHovorka/strazci-mesicniho-svitu/pull/137)
a [koordinační issue #35](https://github.com/DavidHovorka/strazci-mesicniho-svitu/issues/35).

## Obsah a styl

1. 0–16 s: 3D hotspoty, dávkový příkon a izolinie.
2. 16–28 s: zaměření kontrolního bodu, svislé stěny radionuklidů v AR a detail
   stěny s izolinií (snímky z iPadu, výslovně označené jako snímky).
3. 28–34 s: návrat k 3D přehledu a závěrečný titulek.

Tmavý vizuál s limetkovými a fialovými akcenty, české titulky bez teček na
konci řádků, krátké prolínačky a původní syntetizovaná instrumentální hudba.
Zdrojový zvuk není použit. Obraz aplikace zachovává poměr stran; u desktopového
záznamu je odstraněna horní lišta mimo aplikaci.

## Jak video upravit a znovu vyrenderovat

Texty a časování jsou v souboru [`presentation-source/index.html`](presentation-source/index.html)
v bloku `<script id="film-config">` (JSON). Každá scéna má `source`, `kind`
(`video` nebo `image`), `duration` v sekundách (násobek 1/30 s), tři řádky
`title` a `description`, `label` a `detail`. Barvy jsou v `theme`, značky
a upozornění v `branding`. Scény lze přidat, odebrat nebo přeskládat; čísla
ve štítcích je při tom nutné upravit ručně.

HTML slouží i jako náhled. Otevřete ho v prohlížeči ve složce, kde vedle něj
leží složka `assets/`. Velká média (čisté scény, hudba, snímky z iPadu) nejsou
v Gitu. Najdete je v příloze `hotspot-ar-editable-bundle.zip`; rozbalte ji
a pracujte v rozbalené složce.

Export MP4 (vyžaduje Python 3.12 s balíčkem Pillow a FFmpeg s `ffprobe`):

```sh
python scripts/render_presentation.py --html <rozbalená složka>/index.html --check
python scripts/render_presentation.py --html <rozbalená složka>/index.html \
  --output hotspot-ar-edited.mp4
```

`--check` jen ověří konfiguraci a média. Skript odmítne přepsat existující
výstup. Při exportu se na pozadí vykreslí rám a titulky pomocí Pillow, scény se
spojí prolínačkami a hudba se ořízne na délku videa.

## Co video dokládá a co ne

Radiační vrstvy jsou trvale označené jako **simulovaná radiační data**.
Terénní záběry ukazují rozhraní a vizualizaci, nikoli nové měření radiace,
certifikaci nebo ověřenou přesnost ukotvení. AR nenahrazuje dozimetr.
Záběry neukazují čitelné osoby, čitelné SPZ, osobní cesty ani systémové
notifikace; na nočním přehledu jsou jen nezřetelné vzdálené siluety.
Ve videu zůstává uvedení mapových podkladů ČÚZK a OpenStreetMap.
Neproběhla nová instalace ani nový test na fyzickém iPadu.

Skill `fr-design` byl při přípravě první verze nedostupný. Objevil se až při
úpravách; tato změna jen vyřadila scény a přečíslovala štítky, vizuální
návrh se nezměnil. Soubor `AI_USE.md` se v této změně neupravuje.

## Ověření exportu

- Soubor: `hotspot-ar-presentation-1080p.mp4`, 10 472 064 bajtů.
- Délka videa i zvuku: 34,000 s; 1 020 videosnímků.
- Obraz: H.264, 1920 × 1080, 30 fps, poměr stran 16:9.
- Zvuk: AAC, 48 kHz, stereo; maximální úroveň −3,8 dBFS.
- Úplné dekódování obrazu a audia pomocí FFmpeg s `-xerror` skončilo
  kódem 0 a prázdným chybovým logem.
- Vizuálně zkontrolováno deset snímků včetně prvního a posledního.
  Na žádném není vodorovná plocha. Na konci obraz i hudba doznívají.

SHA-256 MP4:

```text
2b7527a85c083d4e2c7975f54acce3160e14ec3dc4f6d7d895a516bc44ab1728
```

Jde výhradně o média, skript a dokumentaci; nesouvisející Python a iOS testy
nebyly pro tuto změnu spouštěny. Před commitem a pushem je ověřena shoda
`AGENTS.md` a `CLAUDE.md` příkazem `cmp`.
