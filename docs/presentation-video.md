# Prezentační video Nuclei GO

Čtyřiatřicetisekundový sestřih pro prezentaci projektu Strážci měsíčního svitu
na HackFJFI 2026. Vznikl ze záznamu 3D prohlížeče a ze tří snímků z iPadu.
Průběžná značka používá název Nuclei GO verzálkami.

Video neobsahuje vodorovné radiační plochy: ani plošný rastr dávky,
ani výplně ležící na zemi. Zůstaly jen 3D hotspoty, izolinie a svislé stěny
radionuklidů. Scény s plošnými vrstvami Cs-137 a Co-60 byly vyřazeny.

## Přehrání a stažení

[Přehrávač v prohlížeči](https://davidhovorka.github.io/strazci-mesicniho-svitu/video/)
a [GitHub Release s médii](https://github.com/DavidHovorka/strazci-mesicniho-svitu/releases/tag/hotspot-ar-video-pr137)
jsou veřejné. Jde o prezentační média, nikoli vydání aplikace.

Přílohy release:

- `nuclei-go-presentation-1080p.mp4`: ověřené video;
- `nuclei-go-editable-bundle.zip`: upravitelný balíček (aktuální HTML,
  exportní skript, čisté scény, hudba a tři snímky z iPadu bez metadat);
- `hotspot-ar-presentation-1080p.mp4` a `hotspot-ar-editable-bundle.zip`:
  totožné kopie pod původními názvy pro zachování existujících odkazů;
- `field-control-point.jpg`, `field-walls-overview.jpg`, `field-wall-co57.jpg`:
  původní použité snímky z iPadu bez metadat.

```sh
gh release download hotspot-ar-video-pr137 \
  --repo DavidHovorka/strazci-mesicniho-svitu \
  --pattern nuclei-go-presentation-1080p.mp4 \
  --pattern nuclei-go-editable-bundle.zip
```

Přehrávač má vlastní MP4 na větvi `gh-pages`; změna příloh release ji
neaktualizuje. Po novém střihu nahraďte `video/hotspot-ar.mp4` ověřeným
exportem a podle potřeby obnovte plakát `video/poster.jpg` i jeho kopii
`docs/img/video-poster.jpg` v dokumentaci. Přehrávač je v `video/index.html`;
kořenový `index.html` na něj má přesměrovávat. Stávající adresy zůstávají platné.

## Obsah a styl

1. 0–16 s: 3D hotspoty, dávkový příkon a izolinie.
2. 16–28 s: zaměření kontrolního bodu, svislé stěny radionuklidů v AR a detail
   stěny s izolinií (snímky z iPadu, výslovně označené jako snímky).
3. 28–34 s: návrat k 3D přehledu a závěrečný titulek Nuclei GO.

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

Rozbalte `nuclei-go-editable-bundle.zip`. HTML slouží i jako náhled;
otevřete `index.html` v prohlížeči, vedle něj musí ležet složka `assets/`.
Velká média nejsou v Gitu. Při dalších úpravách v repozitáři nahraďte
`index.html` a `render_presentation.py` v rozbaleném balíčku jejich aktuálními
verzemi z repozitáře.

Export MP4 vyžaduje Python 3.12 nebo novější s balíčky z `requirements-dev.txt`
a FFmpeg s `ffprobe`. Z kořene repozitáře spusťte:

```sh
python scripts/render_presentation.py --html <rozbalená složka>/index.html --check
python scripts/render_presentation.py --html <rozbalená složka>/index.html \
  --output nuclei-go-edited.mp4
```

`--check` jen ověří konfiguraci a média. Skript odmítne přepsat existující
výstup. Při exportu se na pozadí vykreslí rám a titulky pomocí Pillow, scény se
spojí prolínačkami a hudba se ořízne na délku videa. Po exportu zkontrolujte
všechny scény včetně úvodní značky a závěrečného titulku, nejen HTML.

## Co video dokládá a co ne

Radiační vrstvy jsou trvale označené jako **simulovaná radiační data**.
Terénní záběry ukazují rozhraní a vizualizaci, nikoli nové měření radiace,
certifikaci nebo ověřenou přesnost ukotvení. AR nenahrazuje dozimetr.
Záběry neukazují čitelné osoby, čitelné SPZ, osobní cesty ani systémové
notifikace; na nočním přehledu jsou jen nezřetelné vzdálené siluety.
Ve videu zůstává uvedení mapových podkladů ČÚZK a OpenStreetMap.
Neproběhla nová instalace ani nový test na fyzickém iPadu.

## Formát současného exportu

Video má 34 s, 1 020 snímků, H.264 v 1920 × 1080 při 30 fps a poměr stran 16:9.
Zvuk je AAC, 48 kHz, stereo. Samostatná titulková stopa ani hlasový komentář
nejsou přidané. Parametry popisují současný soubor; po novém střihu ověřte
nový export.
