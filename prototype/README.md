# Prototyp měření přesnosti AR na iPadu

První experiment pro iPad s LiDARem. Aplikace porovná skutečné značky na běžném bezpečném místě s jejich obrazem v AR. Změří chybu nezávislých kontrolních bodů před chůzí a po ní. Nezobrazuje skutečná radiační data, neurčuje bezpečnost místa a nenahrazuje dozimetr.

Verze aplikace je `0.1.1` v `App/Info.plist`. Jde o první implementaci. Sestavení a automatické testy nenahrazují ověření na skutečném zařízení; výsledky terénních měření zatím nemáme.

## Proč začít tímto experimentem

[Rešerše](../docs/research/README.md) doporučuje známé body na okraji a vzdálený cíl. Nejdříve ale potřebujeme změřit chybu samotného zaměření a sledování ARKitu. Pokud současně použijeme nepřesné souřadnice z mapy, nepoznáme, odkud chyba pochází.

Pro první experiment použijeme lokální souřadnice skutečně změřených značek. Aplikace nevyžaduje GPS, kompas, účet, síť ani externí služby. Geografické zarovnání, vzdálený cíl, import radiačních vrstev a odhad bezpečnostní rezervy budou další kroky podle výsledků testu.

Oproti shrnutí rešerše upřesňujeme:

- Při zarovnání dopočítáme jen rotaci a posun. Měřítko zůstává přesně 1:1. Poměr měřítek zobrazujeme pouze jako diagnostiku.
- Kontrolní body nikdy nevstupují do výpočtu zarovnání. Po výpočtu se kalibrace zmrazí; kontrolní měření ji neupravují.
- Pět vzorků stejného bodu omezuje náhodné výkyvy, ale není to pět nezávislých měření absolutní přesnosti.
- Malá chyba na kalibračních bodech nedokazuje malou chybu v celé ploše. Proto kontrolujeme i body dál od nich.
- Chyba se vzdáleností počítá od skutečného umístění kalibračních bodů. U čtverce 100 × 100 m je vzdálenost středu od rohu 70,7 m, celá úhlopříčka 141,4 m.
- Faktor 2 v jednoduchém modelu nejistoty sám nezaručuje 95% pokrytí v prostoru. Prototyp proto žádnou takovou pravděpodobnost ani povolení vstupu nezobrazuje.

## Předání vývojáři s Macem

Požadavky: Mac s Xcode 16 nebo novějším a nainstalovaným iOS SDK, iPad Pro s LiDARem a iPadOS 17 nebo novějším, kabel nebo nastavené bezdrátové připojení, účet pro podepisování. Simulátor nestačí k měření hloubky.

1. Otevřít `prototype/FieldAccuracy.xcodeproj`. Nejsou potřeba CocoaPods, XcodeGen ani externí knihovny.
2. Vybrat target `FieldAccuracy`, v `Signing & Capabilities` nastavit vlastní tým a případně jedinečný `Bundle Identifier`. Změny podepisování a osobní nastavení necommitovat.
3. Na iPadu zapnout vývojářský režim, spárovat jej s Macem a vybrat jej jako cílové zařízení.
4. Spustit schéma `FieldAccuracy` pomocí Run a povolit kameru. Ověřit zobrazenou verzi `0.1.1`.
5. Přenést připravený JSON do aplikace Soubory na iPadu. V aplikaci zvolit `Import measured layout`.
6. Před terénním experimentem ověřit, že na rovném povrchu funguje snímání značky, export a zahájení nového běhu.

Instalace musí být ověřena tímto vývojářem na zařízení. Nezasílejte přihlašovací údaje, certifikáty ani provisioning profily do repozitáře.

## Příprava zkušebního místa

Vybrat rovné, bezpečné místo s viditelnou strukturou povrchu. Vyhnout se lesklým, průhledným a pohyblivým povrchům. Měřit za různých světelných podmínek, protože venkovní LiDAR může mít nedostatečnou odezvu. Veřejná cesta nebo okraj neznámé plochy nejsou automaticky bezpečné místo.

Připravit nejméně tři kalibrační a jeden nezávislý kontrolní bod. Doporučujeme pět nebo více značek a kontrolní body v různých vzdálenostech. Při prvním pokusu stačí přibližně 20 × 20 m; teprve potom zvětšit rozestupy na 50–100 m.

`Fixtures/site.example.json` obsahuje ideální čtverec se značkami A, B, C pro kalibraci a D, E pro kontrolu. Soubor není zaměřením skutečného místa. Buď umístěte značky podle něj, nebo vytvořte vlastní soubor ze skutečných měření. Pravý úhel neodhadujte pohledem; ověřte délky stran a úhlopříček. Ještě lépe použijte nezávislé geodetické zaměření. Přesnost značek a měřidla si zaznamenejte odděleně.

Lokální počátek je libovolný. `x` a `y` jsou souřadnice v metrech ve vodorovné rovině, nemusí mířit na východ a sever. Použijte malá lokální čísla, nikoli absolutní UTM souřadnice.

Formát příkladu:

```json
{
  "schemaVersion": 1,
  "points": [
    {"id": "A", "role": "calibration", "position": {"x": 0, "y": 0}},
    {"id": "B", "role": "calibration", "position": {"x": 20, "y": 0}},
    {"id": "C", "role": "calibration", "position": {"x": 0, "y": 20}},
    {"id": "D", "role": "check", "position": {"x": 20, "y": 20}}
  ]
}
```

Limity importu: nejvýše 100 000 bajtů, 4–50 bodů, unikátní neprázdné `id` do 40 znaků, nejméně tři body `calibration` a jeden `check`, konečné souřadnice s absolutní hodnotou nejvýše 1 000 m. Kalibrační body musí mít rozestup alespoň 2 m. Pro užitečné výsledky volte výrazně delší rozestupy a body na více stranách.

## Postup venku

1. Importovat vlastní změřený soubor. Pomalým pohybem iPadu nad členitým povrchem dosáhnout stavu `Tracking: Normal`.
2. Vybrat kalibrační bod a namířit středový křížek na jeho střed. Být 0,2–3 m od bodu; mířit šikmo dolů na zem. Orientaci iPadu lze měnit, ale během jednoho snímání držet křížek na stejném místě.
3. Stisknout `Capture five samples`. Vzorky se odebírají nejméně 0,2 s od sebe. Aplikace vyžaduje dostatečnou hloubkovou odezvu a odmítne vzorky s rozptylem přes 5 cm.
4. Postup opakovat pro všechny kalibrační body. Přesuny mezi body už zahrnují drift ARKitu a jsou součástí testovaného postupu.
5. Zvolit `Fit and freeze alignment`. Oranžové značky odpovídají kalibračním bodům, azurové kontrolním. Výška překryvu je medián výšek kalibračních bodů; experiment předpokládá rovnou plochu.
6. Změřit každý nezávislý kontrolní bod několikrát z podobné vzdálenosti a z více směrů. První série je výchozí stav. Kontrolní body se do kalibrace nepřidávají.
7. Ujít předem změřenou trasu, například 25, 50 a 100 m, a opakovat kontrolní měření. Vrátit se i ke stejnému bodu. Mezi sériemi neprovádět novou kalibraci.
8. Zvolit `Export measurements…` a uložit soubor do zvolené lokální složky. Před restartem vždy exportovat. Potom opakovat celý experiment jako nový běh, ideálně nejméně pětkrát.

Při zhoršení sledování po prvním zaměření, přerušení relace, přechodu aplikace do pozadí nebo skoku polohy aplikace zarovnání zneplatní a odstraní překryv. Původní měření zůstanou dostupná pro export. Po návratu z importu nebo exportu může být nutné spustit nový běh. Nespolehlivé relace nespojujte s novou kalibrací do jednoho výsledku.

## Jak číst výsledky

- `Fit RMS` a `Worst fit residual` popisují shodu kalibračních bodů. Nejsou odhadem chyby nezávislých bodů.
- `Scale diagnostic` je odhad podobnostního měřítka pouze pro kontrolu. Hodnota mimo 0,99–1,01 vyvolá upozornění; vykreslování měřítko nemění.
- Nezávislá vodorovná chyba je vzdálenost mezi předpovězenou polohou značky a jejím novým zaměřením. Zahrnuje i chybu referenčních souřadnic a nového hloubkového měření.
- Změna podepsaného vektoru chyby téhož bodu oproti první sérii pomáhá odhadnout drift. Srovnávat stejný bod, podobnou vzdálenost a způsob zaměření. Změna může obsahovat i chybu nového zaměření.
- Odhad ušlé vzdálenosti pochází z ARKitu a obsahuje šum a pohyb rukou. Nejde o nezávislou pravdu; trasu změřte zvlášť.
- Sledujte medián, RMS, 95. percentil a maximum kontrolních chyb napříč opakovanými běhy. Zvlášť počítejte selhané a přerušené běhy. Malý počet vzorků nestačí k tvrzení o spolehlivosti.

První rozhodnutí: je rozptyl opakovaného zaměření výrazně menší než cílových 0,5 m? Pak ověřit chybu po kalibraci na nezávislých bodech a její růst s délkou trasy. Teprve poté přidávat vzdálený cíl a geografické souřadnice. Zaměření věže může opravit směr, ale samo neodstraní nahromaděnou chybu posunu.

## Soukromí a export

Aplikace nepožaduje polohu, neukládá snímky kamery ani video a neodesílá vlastní telemetrii. Měření jsou pouze v paměti do výslovného exportu; ukončení aplikace je ztratí. Export obsahuje lokální souřadnice, identifikátory bodů, relativní časy, odhad délky trasy, parametry kalibrace a chyby. Neobsahuje GPS, absolutní datum, sériové číslo ani obrazová data. Samotné identifikátory a rozložení bodů přesto mohou být citlivé: používejte neutrální označení. Export do cloudové složky může být synchronizován poskytovatelem systému.

Výstup `schemaVersion: 1` obsahuje `site`, `fit`, `records`, `appVersion` a `invalidated`. Vektory `observed` a `signedError` jsou v horizontální soustavě AR (`x`, `-z`), nikoli v mapových osách. `height` je lokální výška AR, ne nadmořská výška. `horizontalErrorMetres` a `signedError` jsou u kalibračních vzorků `null`, u kontrolních vzorků vypočítané vůči zmrazenému fitu. Záznamy posledních 12 kontrol jsou viditelné na obrazovce, export zahrnuje všechny záznamy.

## Ověření bez skutečných dat

Na Macu spustit z kořene repozitáře:

```bash
swift test --package-path prototype --scratch-path prototype/.build/core
python3 prototype/tools/check_project.py
plutil -lint prototype/App/Info.plist prototype/FieldAccuracy.xcodeproj/project.pbxproj
xcodebuild -project prototype/FieldAccuracy.xcodeproj -scheme FieldAccuracy \
  -configuration Release -destination 'generic/platform=iOS' \
  -derivedDataPath prototype/.build/ipad CODE_SIGNING_ALLOWED=NO build analyze
```

Testy používají pouze syntetické souřadnice a kontrolují rotaci, posun, zachování měřítka, vadnou geometrii a validaci vstupů. CI na macOS navíc sestaví a analyzuje aplikaci pro iPad a porovná verzi v sestavené aplikaci se zdrojovým souborem. Apple frameworky lze ověřit jen s iOS SDK; Linux neověří kameru, RealityKit ani instalaci.

Izolované testování výpočetního jádra v Dockeru, bez zápisu do checkoutu a bez přístupu ke skutečným datům:

```bash
docker pull swift:6.0.3-bookworm
bash prototype/tools/test-isolated.sh
```

Kontejner nemá síť, zdroje připojuje pouze pro čtení, zápisy a sestavení probíhají v dočasné paměti kontejneru. Po ukončení se odstraní. První stažení obrazu vyžaduje síť a volné místo v Dockeru. CI a ruční testy na Macu mají samostatné složky pro výstupy; žádný test nemění dodaný dataset ani skutečná měření.

## Zdroje a další ověřování

Následující odkazy Apple jsou výchozí dokumentace API pro vývojáře, nikoli nově provedené externí ověření přesnosti. Při přípravě prototypu přímé požadavky na Apple a vyhledávač vracely HTTP 403. Přístup přes GitHub API fungoval: porovnali jsme postup zpětného promítnutí hloubky, použití intrinzických parametrů kamery a mapy důvěry s veřejným příkladem níže. Tento příklad nedokládá přesnost našeho řešení.

- [ARWorldTrackingConfiguration](https://developer.apple.com/documentation/arkit/arworldtrackingconfiguration)
- [ARFrame.sceneDepth](https://developer.apple.com/documentation/arkit/arframe/scenedepth)
- [ARCamera.intrinsics](https://developer.apple.com/documentation/arkit/arcamera/intrinsics)
- [ARFrame.displayTransform(for:viewportSize:)](https://developer.apple.com/documentation/arkit/arframe/displaytransform(for:viewportsize:))
- [ARCamera.TrackingState](https://developer.apple.com/documentation/arkit/arcamera/trackingstate-swift.enum)
- [Visualizing a Point Cloud Using Scene Depth, veřejná kopie příkladu spojeného s WWDC20](https://github.com/isakdiaz/arkit-scenedepth-pointcloud): části `Renderer.swift` a `Shaders.metal`. Ověřeno čtením zdrojů přes GitHub API, bez převzetí souborů do prototypu.

Priorita dalšího vývoje podle výsledků: ověření registrace hloubky na displeji v obou orientacích; dlouhé rozestupy a nezávislé zaměření; vzdálený cíl s kontrolou posunu; teprve potom import ČÚZK, převody souřadnic a geografické vrstvy. Nepřebírat odhadované pokrytí lokalit ani „0,5 m všude“ jako splněný požadavek.
