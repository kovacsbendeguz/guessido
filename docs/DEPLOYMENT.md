# Éles üzemeltetés és deploy — guessido.com

Utolsó frissítés: 2026-12-01 (első éles indítás).

> A repó **publikus**. Ide nem kerül IP-cím, jelszó, kulcs vagy személyes adat.
> Ezek a GitHub secretekben, a szerver `.env` fájljában és a helyi, gitignore-olt
> `.local/OPS_PRIVATE.md` jegyzetben vannak.

## Áttekintés

```
Látogató ──HTTPS──▶ Cloudflare (proxy, Full strict) ──HTTPS──▶ Hetzner VPS
                                                               ├─ caddy (80/443, Let's Encrypt)
                                                               │    └─ shared-proxy háló
                                                               ├─ wedding-platform-app (gunicorn :8000)
                                                               └─ guessido-db-1 (Postgres 16)
```

| Elem | Hol | Megjegyzés |
|---|---|---|
| Domain | Hostinger (regisztrátor) | Nameserverek: `ace.ns.cloudflare.com`, `kristin.ns.cloudflare.com` |
| DNS, proxy, e-mail fogadás | Cloudflare (Free) | A és `www` CNAME proxied; SSL/TLS: **Full (strict)** |
| Szerver | Hetzner Cloud, Ubuntu, 4 GB, hel1 | IP: GitHub secret `SSH_HOST` |
| Kód | `github.com/kovacsbendeguz/guessido` (publikus) | `main` push → automatikus deploy |

## Szerver felépítése

- **Felhasználók:** `root` (a fejlesztő SSH-kulcsával), `deploy` (docker csoport tagja; a fejlesztő kulcsa + a külön GitHub Actions deploy kulcs).
- **Tűzfal (ufw):** csak 22/tcp, 80/tcp, 443/tcp, 443/udp. Az app nem publikál portot, csak a Caddy éri el.
- **App:** `/home/deploy/guessido` (git clone, a `deploy` user tulajdona).
  - `.env` (chmod 600): véletlen `SECRET_KEY` és `POSTGRES_PASSWORD` (a szerveren generálva), `BASE_URL=https://guessido.com`, `COOKIE_SECURE=1`, `SEED_DEMO_EVENT=1`.
  - `COMPOSE_FILE=docker-compose.yml:docker-compose.proxy.yml` a `.env`-ben, így a sima `docker compose ...` automatikusan a proxy-hálós változatot használja (az app nem kap host portot, a `shared-proxy` hálóra kerül).
- **Caddy:** `/opt/caddy/` (`docker-compose.yml` + `Caddyfile`), `caddy:2` konténer, a `shared-proxy` külső Docker hálón.
  - A Caddyfile a repó `deploy/Caddyfile.platform` tartalma + globális `email` blokk a Let's Encrypthez.
  - `flush_interval -1` **kötelező** a Kivetítő élő SSE streamje (`/kivetito/<token>/stream`) miatt.
  - `www.guessido.com` → 301 → `https://guessido.com`.

## Automatikus deploy (GitHub Actions)

`.github/workflows/deploy.yml`: minden `main` push után SSH-val belép `deploy` userként, és lefuttatja:

```bash
cd /home/deploy/guessido && git pull --ff-only && ./scripts/deploy.sh
```

`scripts/deploy.sh`: `docker compose up -d --build`, majd max. 60 mp-ig újrapróbálja a `/health` ellenőrzést (hiba esetén kiírja az app logot és piros lesz a futás).

**GitHub secretek** (Settings → Secrets → Actions): `SSH_HOST`, `SSH_USER=deploy`, `SSH_PORT=22`, `SSH_PRIVATE_KEY`.
- A `SSH_PRIVATE_KEY` egy **csak erre készült** ed25519 kulcs (`github-actions-guessido-deploy` kommenttel a szerver `authorized_keys`-ében). Helyi másolata nincs; ha cserélni kell: új kulcspár, publikus fele a `deploy` user `authorized_keys`-ébe, privát fele `gh secret set SSH_PRIVATE_KEY < key`, a régi sort töröld.
- Opcionális repo változó: `DEPLOY_PATH` (alapértelmezés `/home/deploy/guessido`).

**Fontos:** a szerveren a munkakönyvtárat ne módosítsd kézzel (pl. `scp`-vel), mert a `git pull --ff-only` elhasal. Minden változás commit + push úton menjen.

## Kézi műveletek a szerveren

```bash
ssh deploy@<SSH_HOST>
cd ~/guessido
docker compose ps
docker compose logs -f app          # app log
./scripts/deploy.sh                 # kézi újradeploy
make test-docker                    # tesztek a konténerben
make loadtest                       # 200 vendéges terhelésteszt (127.0.0.1:8020 helyett most nincs host port!)

# Caddy
cd /opt/caddy && docker compose logs -f caddy
docker compose restart caddy        # Caddyfile módosítás után
```

Root-ként a repóban futtatott git parancsokra a git „dubious ownership” hibát ad — használd a `deploy` usert (`su - deploy`).

## Cloudflare beállítások

- **DNS:** `A guessido.com → <SSH_HOST>` (proxied), `CNAME www → guessido.com` (proxied), `TXT _dmarc "v=DMARC1; p=reject"`, plusz az Email Routing MX/SPF/DKIM rekordjai (lásd lent).
- **SSL/TLS:** Full (strict). A Caddy érvényes Let's Encrypt tanúsítványt tart fenn az originen.
- **Tanúsítvány-megújítás:** a Caddy HTTP-01 challenge-et használ, ami a Cloudflare proxyn keresztül is működik. Ha valaha 526-os hiba jön, ideiglenesen tedd a rekordokat „DNS only”-ra, nézd meg a `caddy` logot.
- **Email Routing:** `hello@guessido.com` → a tulajdonos Gmail címe (ellenőrzött cél). Rekordok: `route1/2/3.mx.cloudflare.net` MX, `v=spf1 include:_spf.mx.cloudflare.net ~all`, `cf2024-1._domainkey` DKIM. A catch-all szabály kikapcsolva (Drop).
  - Ez csak **fogadás**. Küldéshez (magic link, értesítők) Resend kell — lásd teendők.

## Hostinger

- A domain regisztrációja kész, a tulajdonosi e-mail ellenőrizve (enélkül nem lehet nameservert váltani).
- Domain lejárat / automatikus megújítás: hPanel → Domains → guessido.com. Ellenőrizd, hogy az auto-renewal be van-e kapcsolva.
- DNS-t **nem** itt kezeljük, hanem a Cloudflare-ben.

## Ellenőrzés indítás után

```bash
curl -s https://guessido.com/health                       # {"status":"ok"}
curl -sI https://www.guessido.com/ | grep -i location      # https://guessido.com/
curl -sN -m 5 https://guessido.com/kivetito/demo-kivetito-2027/stream | head -c 200   # SSE "event: state"
dig +short MX guessido.com                                 # route*.mx.cloudflare.net
```

Az első induláskor mind a négy ellenőrzés zöld volt, és a landing, `/demo`, demó Kivetítő, demó Bíró, `/partnerek` oldalak 200-at adtak.

## Nyitott teendők

Élesítés előtt, az első valódi ügyfél előtt:

- [ ] **E-mail küldés:** Resend fiók + domain ellenőrzés (DNS rekordok a Cloudflare-be), majd a szerver `.env`-ben `MAIL_PROVIDER=resend`, `RESEND_API_KEY=...`.
- [ ] **Fizetés (Barion):** Teszt és éles Barion fiók + elfogadóhely, majd a szerver `.env`-ben:
  - `BILLING_PROVIDER=barion`
  - `BARION_ENV=test` (teszteléshez) → `live` (jóváhagyás után)
  - `BARION_POS_KEY=...`
  - `BARION_PAYEE_EMAIL=...` (a Barion üzleti tárcád e-mail címe)
  - `BARION_PIXEL_ID=BP-...` (kötelező Base Barion Pixel)
  - Tipp: ha a Barion auditálója kéri, az `app/static/barion-payments.svg` fájlt lecserélheted a Barion hivatalos arculati csomagjából letöltött kártyalogó sávra.
- [ ] **Számlázás (Számlázz.hu):** Számla Agent kulcs a szerver `.env`-ben:
  - `SZAMLAZZ_AGENT_KEY=...`
  - `SZAMLAZZ_ESZAMLA=1` (`1` = e-számla `#start` csomagtól, `0` = PDF számla)
  - `SZAMLAZZ_VAT_KEY=AAM` (alanyi adómentes EV; ÁFA-körösként `27`)
  - `SZAMLAZZ_PREFIX=` (opcionális, üresen a fiók alapértelmezett előtagját használja)
- [ ] **Jogi szövegek:** Impresszum EV adatok kitöltése, ÁSZF, adatkezelési és süti tájékoztató véglegesítése (VirtualJog / ügyvéd).
- [ ] **Backup cron:** `scripts/backup.sh` naponta (+ Cloudflare R2 off-site `rclone`-nal). Figyelem: a szkript a `POSTGRES_USER`/`POSTGRES_DB` környezeti változókat várja, különben `wedding_platform` alapértéket használ — élesben ezek `guessido`, tehát a cron sorban exportálni kell őket, vagy a szkriptet javítani.
- [ ] **GDPR törlés cron:** `make purge` (lejárt események) naponta.
- [ ] **Uptime figyelés:** UptimeRobot / Better Stack a `https://guessido.com/health` végpontra.
- [ ] **Hetzner backup / snapshot** bekapcsolása a konzolban (olcsó biztosíték).
- [ ] Közösségi fiókok lefoglalása (`@guessido`).
