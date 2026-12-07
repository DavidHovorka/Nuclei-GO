# Prezentační video Nuclei GO

Prezentační sestřih projektu Strážci měsíčního svitu pro HackFJFI 2026 spojuje
3D prohlížeč s ukázkou AR na iPadu.

Nový střih začíná animací srážky jader a názvem projektu; následují
3D prohlížeč a denní záběry.
Fotografie neobsahuje. Na přání uživatele nyní záběry vyplňují obraz s tenkým
rámem, bez postranního panelu a nadpisů. Vybraná
[hudba C](presentation-source/music-sources.md) má upravené frázování, závěr
a hlasitost sníženou o dalších 25 %. Nový náhled čeká na připomínky.
Veřejný přehrávač i release zatím obsahují původní verzi;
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

1. 0–3,6 s: animace jader, název Nuclei GO, tým a HackFJFI 2026.
2. 3,2–19 s: průběžný 3D pohled na hotspoty, dávkový příkon a izolinie.
3. 18,6–32 s: zaměření bodu, delší pohled na AR stěny a živý detail značky.
   Úseky se překrývají při prolínačce 0,4 s; závěr zůstává v terénu.

Záběry mají zachovaný poměr stran, tenký tmavý rám a malou atribuci map
v jeho spodním okraji mimo záběr; samotné úvodní logo ji nemá. Spodní upozornění je odstraněné.
První dva 3D klipy
navazují po odstranění 42 překrývajících se snímků; pohyb kamery se nevrací.
Další spoj zachovává 12 pohybově interpolovaných mezisnímků.
Živé pohledy spojuje obrazová prolínačka 0,4 s.
Uvnitř sestřihu nejsou černé přechody; obraz zhasíná až na konci.
Zdrojový zvuk není použit. Obraz aplikace zachovává poměr stran; u desktopového
záznamu je odstraněna horní lišta mimo aplikaci.

## Jak video upravit a znovu vyrenderovat

Časování a texty jsou v souboru [`presentation-source/index.html`](presentation-source/index.html)
v bloku `<script id="film-config">` (JSON). Každá scéna má `source`, `kind`
(`video` nebo `image`), `duration` v sekundách (násobek 1/30 s), jeden až tři řádky
`title` a `description`, `label` a `detail`. Tyto popisy slouží pro orientaci
v editoru; úvodní animace z nich přebírá název a dva podtitulky. Barvy jsou v `theme`, upozornění
a atribuce v `branding`. Scény lze přidat, odebrat nebo přeskládat.
Volitelné `transition` u scény
určuje přechod z předchozí: `cut` bez překryvu, `fade` prolínačku (výchozí)
a `fadeblack` zeslabení přes černou. Délku překryvu určuje `transition`
na úrovni filmu; volitelné `transitionDuration` ji přepíše pro danou scénu.
`disclosures: false` vypíná atribuci map v úvodní animaci.

Rozbalte `nuclei-go-editable-bundle.zip`; náhled otevřete jako `index.html`
v prohlížeči se sousední složkou `assets/`. Velká média nejsou v Gitu.
Aktuální HTML vyžaduje nový pracovní balíček se soubory `3d-continuous.mp4`,
`field-continuous-daylight.mp4`, `nuclei-intro.mp4` a hudbou `score-c-intro-quieter.m4a`. Původní závěrečný 3D klip
`scene-10.mp4` už nepoužívá.
Starý release tyto soubory ještě neobsahuje. HTML a exportní skript musí
odpovídat použitému balíčku.

Export MP4 vyžaduje Python 3.12 nebo novější s balíčky z `requirements-dev.txt`
a FFmpeg s `ffprobe`. Z kořene repozitáře spusťte:

```sh
python scripts/render_intro.py --html <rozbalená složka>/index.html \
  --font <rozbalená složka>/fonts/LiberationSans-Regular.ttf \
  --bold-font <rozbalená složka>/fonts/LiberationSans-Bold.ttf \
  --output <rozbalená složka>/assets/nuclei-intro.mp4
python scripts/render_presentation.py --html <rozbalená složka>/index.html --check
python scripts/render_presentation.py --html <rozbalená složka>/index.html \
  --output nuclei-go-edited.mp4
```

První příkaz použijte jen při obnově úvodního klipu; existující soubor nepřepíše.
`--check` ověří jen konfiguraci a média.
Pillow na pozadí vykreslí rám a atribuci map; scény se spojí prolínačkami a hudba se
ořízne na délku videa. `audioFadeOut: 0` zachovává hotový hudební závěr;
bez této volby export zeslabí poslední dvě sekundy. Ověřte celý export,
nejen HTML.

## Co video dokládá a co ne

Radiační vrstvy používají **simulovaná radiační data**.
Terénní záběry ukazují rozhraní a vizualizaci, nikoli nové měření radiace,
certifikaci nebo ověřenou přesnost ukotvení. AR nenahrazuje dozimetr.
Metadata pracovních médií a exportu jsou odstraněná; technické údaje nutné
k přehrávání zůstávají. Historický název Hotspot AR přímo na displeji se neretušuje.
Mapové podklady ČÚZK a OpenStreetMap jsou uvedené v rámu pod záběry
a v [licencích repozitáře](../README.md#podrobná-dokumentace-a-licence).
Neproběhla nová instalace ani nový test na fyzickém iPadu.

## Formát pracovního exportu

Video má 32 s, 960 snímků, H.264 v 1920 × 1080 při 30 fps a poměr stran 16:9.
Zvuk je AAC, 48 kHz, stereo. Samostatná titulková stopa ani hlasový komentář
nejsou přidané. Parametry popisují současný soubor; po novém střihu ověřte
nový export.
