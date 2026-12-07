# Prezentační video Nuclei GO

Prezentační sestřih projektu Strážci měsíčního svitu pro HackFJFI 2026 spojuje
3D prohlížeč s ukázkou AR na iPadu. Průběžná značka Nuclei GO je verzálkami.

Nový střih k připomínkám nahrazuje noční snímky dvěma denními záběry a dvěma
fotografiemi. Veřejný přehrávač i release zatím obsahují původní verzi;
nová média se publikují až po schválení.

Video ukazuje 3D hotspoty, izolinie a svislé stěny radionuklidů. Neobsahuje
vodorovný rastr dávky ani výplně na zemi; plošné scény Cs-137 a Co-60 byly vyřazené.

## Přehrání a stažení

[Přehrávač v prohlížeči](https://davidhovorka.github.io/strazci-mesicniho-svitu/video/)
a [GitHub Release s médii](https://github.com/DavidHovorka/strazci-mesicniho-svitu/releases/tag/hotspot-ar-video-pr137)
jsou veřejné. Jde o prezentační média, nikoli vydání aplikace.

Přílohy dosavadního release:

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

Po střihu aktualizujte přílohy release i samostatné `video/hotspot-ar.mp4`
na větvi `gh-pages`; změna release přehrávač neaktualizuje. Podle potřeby
obnovte plakát `video/poster.jpg` a dokumentační kopii `docs/img/video-poster.jpg`.
Přehrávač je v `video/index.html`, kořenový `index.html` na něj má přesměrovat.
Stávající adresy zachovejte.

## Obsah a styl

1. 0–16 s: 3D hotspoty, dávkový příkon a izolinie.
2. 16–28 s: denní záběr volby bodu na zemi, fotografie značky nad poklopem,
   záběr AR stěn a jejich fotografie. Pohyb a statické snímky mají vlastní štítky.
3. 28–34 s: návrat k 3D přehledu a závěrečný titulek Nuclei GO.

Tmavý vizuál s limetkovými a fialovými akcenty, české titulky bez teček na
konci řádků, krátké prolínačky a původní syntetizovaná instrumentální hudba.
Zdrojový zvuk není použit. Obraz aplikace zachovává poměr stran; u desktopového
záznamu je odstraněna horní lišta mimo aplikaci.

## Jak video upravit a znovu vyrenderovat

Texty a časování jsou v souboru [`presentation-source/index.html`](presentation-source/index.html)
v bloku `<script id="film-config">` (JSON). Každá scéna má `source`, `kind`
(`video` nebo `image`), `duration` v sekundách (násobek 1/30 s), jeden až tři řádky
`title` a `description`, `label` a `detail`. Barvy jsou v `theme`, značky
a upozornění v `branding`. Scény lze přidat, odebrat nebo přeskládat; čísla
ve štítcích je při tom nutné upravit ručně.

Rozbalte `nuclei-go-editable-bundle.zip`; náhled otevřete jako `index.html`
v prohlížeči se sousední složkou `assets/`. Velká média nejsou v Gitu.
Aktuální HTML vyžaduje nový pracovní balíček: kromě původních čtyř 3D klipů
a hudby obsahuje `field-point-capture-daylight.mp4`, `field-ar-walls-daylight.mp4`
a denní fotografie `ipad-ground-point-daylight.jpg` a `ipad-ar-walls-daylight.jpg`.
Starý release tyto soubory ještě neobsahuje. HTML a exportní skript musí
odpovídat použitému balíčku.

Export MP4 vyžaduje Python 3.12 nebo novější s balíčky z `requirements-dev.txt`
a FFmpeg s `ffprobe`. Z kořene repozitáře spusťte:

```sh
python scripts/render_presentation.py --html <rozbalená složka>/index.html --check
python scripts/render_presentation.py --html <rozbalená složka>/index.html \
  --output nuclei-go-edited.mp4
```

`--check` ověří jen konfiguraci a média; existující výstup skript nepřepíše.
Pillow na pozadí vykreslí rám a titulky; scény se spojí prolínačkami a hudba se
ořízne na délku videa. Ověřte celý export včetně úvodní značky a závěrečného
titulku, nejen HTML.

## Co video dokládá a co ne

Radiační vrstvy jsou trvale označené jako **simulovaná radiační data**.
Terénní záběry ukazují rozhraní a vizualizaci, nikoli nové měření radiace,
certifikaci nebo ověřenou přesnost ukotvení. AR nenahrazuje dozimetr.
Metadata pracovních médií a exportu jsou odstraněná; technické údaje nutné
k přehrávání zůstávají. Historický název Hotspot AR přímo na displeji se neretušuje.
Ve videu zůstává uvedení mapových podkladů ČÚZK a OpenStreetMap.
Neproběhla nová instalace ani nový test na fyzickém iPadu.

## Formát současného exportu

Video má 34 s, 1 020 snímků, H.264 v 1920 × 1080 při 30 fps a poměr stran 16:9.
Zvuk je AAC, 48 kHz, stereo. Samostatná titulková stopa ani hlasový komentář
nejsou přidané. Parametry popisují současný soubor; po novém střihu ověřte
nový export.
