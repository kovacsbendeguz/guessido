# Esküvői tippjáték – termék roadmap

Nov 30, 2026 · @Bendegúz

## Összefoglaló

A cél egy magyar nyelvű, önkiszolgáló esküvői tippjáték, amit a pár pénzért megvesz, a vendégek pedig ingyen, letöltés nélkül játszanak. A játék már egy valódi esküvőn működött, ezért a feladat nem a kitalálás, hanem a termékké alakítás: új név, önkiszolgáló beállítás, fizetés, és értékesítési csatornák.

- **Vevő:** a jegyespár (néha a tanú vagy a szervező).
- **Felhasználó:** a vendégek, telefonról, QR-kóddal.
- **Partnerek:** vőfélyek, DJ-k, esküvőszervezők, helyszínek.
- **Fő előny a külföldi versenytársakkal szemben:** magyar nyelv, magyar esküvői szokásokra írt kérdések (menyasszonytánc, vőfély, éjféli menü), magyar fizetés és számla.

A roadmap négy szakaszból áll: **0. alapok**, **1. eladható MVP**, **2. piacra lépés**, **3. bővítés**. Ami döntés nélkül elvégezhető, az a fázisokban teendőként szerepel; ami döntést kíván, az a következő szakaszban van, javaslattal.

## Döntést igénylő kérdések

Ezt a 13 kérdést neked kell eldöntened. Az első öt blokkolja a 0–1. fázist, ezért azokat érdemes a héten lezárni.

| # | Döntés | Opciók | Javaslatom | Mit blokkol |
| --- | --- | --- | --- | --- |
| 1 | Céldátum, időkeret | „minden hétvégén” / félállás / teljes munkaidő | Élesítés 2027. február végéig: a párok télen-tavasszal választanak szolgáltatót, a szezon május–szeptember | Ütemezés |
| 2 | Terméknév és domain | Magyar, játékos név / semleges angol név | Rövid magyar név, ami nem szerencsejátékra, hanem játékra utal; .hu domain + Instagram név egyszerre szabad legyen | Arculat, landing, hirdetés |
| 3 | Token-modell | Csak ingyenes játékpénz / tokent pénzért lehet venni | Csak ingyenes játékpénz, a pár fizet a szolgáltatásért | Jogi kockázat, fizetési logika |
| 4 | Van-e nyeremény | Nincs, csak dicsőség / a pár ad jelképes ajándékot / te adsz | Nincs vagy a pár ad jelképeset; az app nem kezel nyereményt | Jogi kockázat |
| 5 | Vállalkozási forma | Egyéni vállalkozó (átalányadó) / Kft. | Indulásnak egyéni vállalkozás, könyvelővel egyeztetve | Számlázás, fizetés |
| 6 | Árazás | Egyszeri díj / freemium / csomagok | Ingyenes 20 vendégig, utána egyszeri díj két szinten (pl. 9 990 és 14 990 Ft) | Fizetés, landing |
| 7 | Fizetési szolgáltató | Stripe / Barion / SimplePay | Stripe (gyors bevezetés) vagy Barion (magyar); mindkettőhöz kell számlázó-integráció | Fizetés |
| 8 | Platform | Webapp (PWA) / natív app | Webapp, letöltés nélkül; natív app nem kell | Fejlesztés |
| 9 | Meglévő kód | Továbbfejleszted / újraírod | A kód ismerete nélkül nem eldönthető; nézzük át együtt | Fejlesztés |
| 10 | Célpiac | Csak magyar / magyar + angol / nemzetközi | Magyar piac, de a vendégfelület legyen angolul is (külföldi vendégek) | Szövegek, marketing |
| 11 | Esküvői weboldal | Beágyazható modul / saját esküvői oldal / partnerség meglévő oldalépítővel | Először beágyazható modul, a saját oldal a 3. fázisban | 3. fázis |
| 12 | Partnerjutalék | 0 / 15–20% / 30% + ingyen fiók | 20% jutalék + ingyenes bemutató fiók vőfélyeknek, DJ-knek | 2. fázis |
| 13 | Más eseménytípusok | Csak esküvő / legénybúcsú, céges buli, születésnap is | Induláskor csak esküvő, a többi a 3. fázisban | 3. fázis |

A 3–4. és az 5. pontnál ügyvéd és könyvelő véleménye kell. Én nem vagyok egyik sem, a javaslataim kiindulópontok.

## 0. fázis – Alapok (december)

Ezek a teendők már most, döntés nélkül elkezdhetők; amelyik egy döntésre vár, ott a szám a fenti táblázatra utal.

**Tapasztalatok rögzítése**

- [ ] A múltkori esküvő adatainak összegyűjtése: hány vendég játszott, hány tippet raktak, mely kérdések mentek a legjobban.
- [ ] 3–5 rövid visszajelzés kérése a vendégektől és a pártól (ez lesz az első vélemény a landing oldalon, a hozzájárulásukkal).
- [ ] Fotók, videók összeszedése a játékról (kivetítő, telefonok, nevető vendégek), engedéllyel.
- [ ] Lista arról, mi akadt el vagy mit kellett kézzel csinálnod az esküvőn: ezek lesznek az önkiszolgáló funkciók.

**Kérdésbank**

- [ ] Az eddigi kérdések kigyűjtése, majd bővítés legalább 80 kérdésre kategóriánként: szertartás, beszédek, menyasszonytánc, zene, étel, ital, éjféli menü, vőfély, vicces.
- [ ] Minden kérdéshez típus: igen/nem, időpont, szám, választás a listából, vendég neve.

**Jogi és pénzügyi előkészítés**

- [ ] Egy rövid ügyvédi konzultáció kérdéslistájának megírása (szerencsejáték-törvény, ÁSZF, GDPR, a „tipp” és „fogadás” szavak használata).
- [ ] Könyvelő keresése, egyeztetés a vállalkozási formáról (5. döntés).
- [ ] A régi név kivezetésének terve: kód, felület, domain (a 2. döntés után).

**Piac megismerése**

- [ ] A versenytársak kipróbálása vendégként, képernyőképek gyűjtése (lásd lent).
- [ ] 10 friss jegyespár megkérdezése: fizetnének-e érte, mennyit, mit tartanak benne kínosnak.
- [ ] 3–5 vőfély vagy DJ megkérdezése: beépítenék-e a műsorba, mi kellene nekik.

## 1. fázis – Eladható MVP (január–február)

Az MVP akkor kész, ha egy idegen pár tőled függetlenül regisztrál, fizet, beállítja a játékot, és lefut vele egy esküvő. Ezek a funkciók döntés nélkül tervezhetők; a fizetés a 6–7. döntésre vár.

**Pár (admin) felület**

- [ ] Regisztráció e-maillel vagy Google-fiókkal, esemény létrehozása (név, dátum, helyszín, vendéglétszám).
- [ ] Varázsló 3–4 lépésben: kérdések kiválasztása a bankból, saját kérdések, kezdő tokenmennyiség, megjelenés.
- [ ] Testreszabás: a pár nevei, fotó, színséma (3–4 kész téma).
- [ ] Beállítható határidő kérdésenként (pl. a szertartásos kérdések a szertartás kezdetén zárulnak).
- [ ] Nyomtatható QR-kód és asztali kártya PDF-ben.
- [ ] Próbamód: a pár kipróbálhatja vendégként, mielőtt élesíti.

**Bíró mód (tanú, vőfély)**

- [ ] Külön link a bírónak, jelszó nélkül, de egyedi kóddal.
- [ ] Eredmények rögzítése egy kattintással, telefonról, közben is.
- [ ] Automatikus kiértékelés és pontszámítás, visszavonási lehetőséggel.

**Vendégfelület**

- [ ] Belépés QR-kóddal, csak egy névvel, letöltés nélkül.
- [ ] Visszatérés másik eszközről vagy lemerült telefon után (kód vagy link).
- [ ] Tippek listája, tokenegyenleg, saját helyezés.
- [ ] Magyar és angol nyelv.

**Kivetítő nézet**

- [ ] Teljes képernyős élő ranglista, épp nyitott kérdések, friss eredmények animációval.
- [ ] Projektoron és TV-n is jól olvasható legyen, távolról.

**Esküvő után**

- [ ] Összefoglaló oldal: nyertesek, legjobb tippek, statisztikák; megosztható kép a közösségi médiára (a termék nevével).
- [ ] E-mail a párnak az összefoglalóval és egy értékelés-kéréssel.

**Üzemeltetés és jog**

- [ ] ÁSZF, adatkezelési tájékoztató, sütitájékoztató (az ügyvédi konzultáció után).
- [ ] Vendégadatok automatikus törlése az esküvő után pl. 90 nappal.
- [ ] Terhelésteszt: 200 egyidejű vendég gyenge térerejű teremben is működjön.
- [ ] Hibafigyelés és egy „segítség” gomb, ami elér téged az esküvő napján.

**Fizetés (a 6–7. döntés után)**

- [ ] Fizetés a varázsló végén vagy az ingyenes vendégkeret elérésekor.
- [ ] Automatikus számla, kuponkód (partnereknek és kampányokhoz).

## 2. fázis – Piacra lépés (február–június)

A cél az első szezonban 30–50 fizető esküvő és 10 aktív partner. A legtöbb vevőt várhatóan a partnerek és a vendégek hozzák: minden esküvőn 80–150 ember látja a terméket.

**Landing oldal**

- [ ] Egyoldalas weboldal: mi ez, 30 másodperces videó, három lépés (beállítod – QR-kód – játszanak), árak, GYIK, vélemények.
- [ ] „Próbáld ki” demo esküvő, regisztráció nélkül.
- [ ] Partnereknek külön aloldal.
- [ ] Google Analytics vagy Plausible, Meta pixel (a sütitájékoztatóval együtt).

**Tartalom és közösségi média**

- [ ] Instagram és TikTok fiók; 10 rövid videó előre legyártva az első esküvő anyagaiból.
- [ ] Visszatérő formátumok: „Mire tippeltek a vendégek?”, „A leggyakoribb rossz tipp”, „5 kérdés, ami mindig bejön”.
- [ ] Blog vagy cikk: „Esküvői játékok vendégeknek” – erre keresnek a párok, jó Google-találat lehet.
- [ ] Ingyenes letölthető kérdéslista PDF e-mail-címért (hírlevél-lista építése).

**Partnerek**

- [ ] Lista 50 vőfélyről, DJ-ről, esküvőszervezőről, helyszínről (Facebook, Instagram, esküvői katalógusok).
- [ ] Egyoldalas partnerajánlat és 2 perces bemutató videó.
- [ ] Ingyenes bemutató fiók partnereknek, saját kuponkóddal a jutalék követéséhez (12. döntés).

**Fizetett hirdetés**

- [ ] Meta (Facebook + Instagram) hirdetés jegyes célközönségre, kis tesztköltségvetéssel; csak a landing oldal és 3–4 videó után.
- [ ] Hirdetési szabályok ellenőrzése: a „fogadás”, „tipp”, „szorzó” szavak miatt a Meta szerencsejátéknak minősítheti a hirdetést. A szövegben a „játék”, „joslat”, „kvíz” szavak biztonságosabbak.
- [ ] Google keresőhirdetés néhány kulcsszóra („esküvői játék”, „játék vendégeknek”).

**Offline**

- [ ] Esküvői kiállítások feltérképezése (általában január–februárban vannak), próbalehetőséggel a standnál.
- [ ] Menyasszonyi Facebook-csoportok: nem reklámmal, hanem hasznos tartalommal megjelenni.

**Minden esküvőn beépített terjeszkedés**

- [ ] Ranglista és összefoglaló alján: „Ti is ilyet szeretnétek? → [domain]”.
- [ ] Ajánló kupon a vendégeknek, akik később maguk házasodnak.

## 3. fázis – Bővítés (2027 őszétől)

A bővítést az első szezon adatai döntik el. Az alábbiak közül általában egy-kettő éri meg a szezonok közötti téli fejlesztést.

**Esküvői weboldal integráció (11. döntés)**

1. Beágyazható modul: egy sor kód vagy link, amit bármelyik esküvői oldalba (Wix, WordPress, Canva-oldal, esküvői oldalépítők) be lehet tenni. Ez már az MVP után kis munka.
2. Partnerség egy meglévő esküvőiweboldal-készítővel vagy -szolgáltatóval: ők kínálják kiegészítőként, bevételmegosztással.
3. Saját mini esküvői oldal prémium csomagként: infók, menetrend, térkép, részvételi visszajelzés, ajándéklista-link, majd a játék. A vendéglista így már az esküvő előtt bent van, a játék napokkal korábban indulhat.

**További prémium funkciók**

- Csapatverseny (asztalok vagy a menyasszony és a vőlegény oldala egymás ellen).
- Fotós kérdések és közös fotófal.
- Élő szavazás (pl. ki legyen a következő dal), kvíz a párról.
- Leánybúcsú, legénybúcsú, évforduló, céges buli csomagok (13. döntés).
- Partnerfelület: a vőfély vagy DJ több esküvőt kezel egy fiókból, saját logóval.

**Nemzetközi lépés**

- Német, osztrák, romániai és szlovákiai magyar közösségek, majd más nyelvek; csak ha a magyar piacon működik az értékesítés, és országonként újra kell nézni a szerencsejáték-szabályokat.

## Versenytársak és árazási referencia

Magyar nyelvű versenytársat nem találtam; a meglévők amerikaiak, angol nyelvűek, és mindegyik hangsúlyozza, hogy nincs benne valódi pénz.

| Termék | Modell | Ár | Amit átérdemes venni |
| --- | --- | --- | --- |
| [Wedding Pool](https://apps.apple.com/us/app/wedding-pool/id1531822756) | iPhone app, eseménycsomagok | kb. 35–100 EUR csomagonként | Bíró szerep: csak a létrehozó vagy a kijelölt személy fedi fel az eredményt |
| [WedWager](https://www.producthunt.com/products/wedwager/makers) | Webapp, letöltés nélkül | 29 USD egyszeri, korlátlan vendég | Változó szorzók a tippek alapján, egyszerű árazás |
| [Betting on the Wedding](https://apps.apple.com/app/id6447250181) | App + link/QR-kód | Ingyenes, alkalmazáson belüli vásárlás | Esküvő előtt és után is játszható, sajtómegjelenések (The Knot) |
| [Picksy](https://www.producthunt.com/products/picksy-2) | Webapp | – | Esküvő mellett legénybúcsú és más események |
| Etsy-sablonok | Nyomtatható tippszelvény | néhány dollár | A legolcsóbb alternatíva: a te értéked az automatikus pontozás és az élő ranglista |

A trend láthatóan nő: 2026 júliusában a [Boston Globe](https://bostonglobe.com/2026/07/20/lifestyle/wedding-bets) is írt az esküvői tippjátékokról. A magyar árat a 0. fázis párinterjúi alapján érdemes véglegesíteni.

## Mérőszámok és kockázatok

Az első szezon végén három szám dönti el, hogy megéri-e folytatni: a fizető esküvők száma, az egy esküvőre jutó új érdeklődők száma és a partnerektől jövő vásárlások aránya.

**Amit mérni kell**

- Látogató → regisztráció → fizetés aránya.
- A vendégek hány százaléka csatlakozik és tippel (cél: 60% felett).
- Új látogatók az esküvők után (a ranglista és az összefoglaló linkjéről).
- Partnerenkénti értékesítés (kuponkódokból).
- A párok értékelése, és hogy ajánlanák-e.

| Kockázat | Mi történhet | Kezelés |
| --- | --- | --- |
| Szerencsejáték-jog | A hatóság vagy a hirdetési platform szerencsejátéknak minősíti | Csak ingyenes token, nincs nyeremény az appban, ügyvédi vélemény, óvatos szóhasználat |
| Védjegy | A „Tippmix” név miatt felszólítás érkezik | Új név az első nyilvános megjelenés előtt |
| Hiba az esküvő napján | Nem tölt be, elveszett tippek, rossz térerő | Terhelésteszt, offline-barát felület, elérhető támogatás szombatonként |
| Szezonalitás | Télen alig van bevétel | A vásárlás hónapokkal az esküvő előtt történik; télen fejlesztés és kiállítások |
| Kis piac | Magyarországon évente néhány tucat ezer esküvő van, ebből csak töredék fizet | Alacsony üzemeltetési költség, később más eseménytípusok és nyelvek |
| Másolás | Egy nagyobb esküvői szolgáltató sajátot készít | Gyors piacra lépés, partnerhálózat, magyar kérdésbank mint előny |
