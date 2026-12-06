# Prezentační video Nuclei GO

Čtyřiatřicetisekundový sestřih pro prezentaci projektu Strážci měsíčního svitu
na HackFJFI 2026. Vznikl ze záznamu 3D prohlížeče a ze tří snímků z iPadu.
Zdrojové záznamy, fotografie, střih, vizuální styl a hudba zůstávají stejné.
Prezentace používá název **Nuclei GO**, v průběžné značce verzálkami.
Tato změna neupravuje aplikaci.

Na žádost týmu v [PR #137](https://github.com/DavidHovorka/strazci-mesicniho-svitu/pull/137)
video neobsahuje vodorovné radiační plochy: ani plošný rastr dávky,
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

Přehrávač má vlastní kopii MP4 na větvi `gh-pages`; úprava release ji sama
neaktualizuje. Publikační změna proto musí upravit oba soubory `index.html`
a `video/index.html` a nahradit `video/hotspot-ar.mp4` ověřenou kopií videa.
Adresy přehrávače i původní název MP4 zůstávají platné. Plakát
`docs/img/video-poster.jpg` a jeho kopie `video/poster.jpg` starý název
neobsahují a není potřeba je měnit.

## Obsah a styl

1. 0–16 s: 3D hotspoty, dávkový příkon a izolinie.
2. 16–28 s: zaměření kontrolního bodu, svislé stěny radionuklidů v AR a detail
   stěny s izolinií (snímky z iPadu, výslovně označené jako snímky).
3. 28–34 s: návrat k 3D přehledu a závěrečný titulek Nuclei GO.

Tmavý vizuál s limetkovými a fialovými akcenty, české titulky bez teček na
konci řádků, krátké prolínačky a původní syntetizovaná instrumentální hudba.
Zdrojový zvuk není použit. Obraz aplikace zachovává poměr stran; u desktopového
záznamu je odstraněna horní lišta mimo aplikaci. Návrh se při přejmenování
nemění.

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

## Ověření přejmenované verze

- Obě MP4 přílohy release jsou totožné: 10 501 052 bajtů.
- Délka videa i zvuku: 34,000 s; 1 020 videosnímků.
- Obraz: H.264, 1920 × 1080, 30 fps, poměr stran 16:9.
- Zvuk: AAC, 48 kHz, stereo; maximální úroveň −3,8 dBFS.
- Úplné dekódování obrazu i audia pomocí FFmpeg s `-xerror` proběhlo bez chyb.
- Zkontrolováno 17 snímků v dvousekundových rozestupech a samostatně první
  snímek, závěr před prolínačkou a poslední snímek. Všech sedm scén má značku
  Nuclei GO, závěrečná scéna i nový titulek. Na konci obraz i hudba doznívají.
- Video nemá samostatnou titulkovou stopu. Zvuk po dekódování přesně odpovídá
  původnímu sestřihu; korelace s původní hudbou po aplikaci závěrečného
  zeslabení je 0,99988. Nový hlasový komentář nebyl přidán.
- HTML a exportní skript v novém ZIP odpovídají repozitáři, všechna vstupní
  média jsou po bajtech shodná s původním balíčkem. Kontrola `--check`
  ověřila sedm scén o celkové délce 34,000 s.

SHA-256 obou MP4:

```text
c4b9a8eaf951930aceb3f8e35ae2cc6b056ef41e58d786a08d0b9606653d2657
```

SHA-256 obou kopií upravitelného ZIP:

```text
29c130e9d2eba9ad25ac62775640d6f94c742c7060d8b44fc8a04bd27a2b90a8
```

## Zachované technické názvy

Audit zahrnul varianty `Hotspot AR`, `Hotspots AR`, `Hostpot AR`, `Hostpots AR`,
spojený zápis `HotspotAR` i rozdíly ve velikosti písmen. Uživatelský název
aplikace a dokumentace na `main` už používají Nuclei GO.

Cesty projektu, schéma Xcode, typ `HotspotARApp`, identifikátor balíčku
`cz.hackfjfi.hotspotar`, názvy diagnostických front a HTTP `User-Agent`
jsou zachované technické identifikátory. Stejně tak zůstává tag release,
původní adresy médií a výchozí název souboru v exportním skriptu;
nový název exportu se volí přes `--output`. Slova „hotspot“, „hotspoty“
a modul `hotspots` označují radiační jev či analytickou pipeline,
nikoli starou značku. Historické odkazy na PR a zadání se nemění.

Historický snímek `docs/img/field/survey-mark-aim.jpg` zachycuje v horní liště
původní název aplikace. Zůstává beze změny jako záznam tehdejšího rozhraní;
výběr a výměna terénních fotografií se řeší samostatně. Ve videu tento
snímek použitý není.
