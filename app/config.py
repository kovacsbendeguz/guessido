from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MIGRATIONS_DIR = BASE_DIR / "migrations"
I18N_DIR = BASE_DIR / "app" / "i18n"


PLANS = {
    "free": {
        "code": "free",
        "name_hu": "Próba / Kis esküvő",
        "name_en": "Free Starter",
        "price_huf": 0,
        "max_guests": 20,
        "allow_projector": True,
        "allow_pdf": True,
        "allow_embed": False,
        "allow_custom_photo": False,
        "allow_english": True,
        "tagline_hu": "20 vendégig teljesen ingyenes, kipróbáláshoz ideális.",
    },
    "standard": {
        "code": "standard",
        "name_hu": "Lagzi csomag",
        "name_en": "Wedding Pack",
        "price_huf": 9990,
        "max_guests": 300,
        "allow_projector": True,
        "allow_pdf": True,
        "allow_embed": False,
        "allow_custom_photo": True,
        "allow_english": True,
        "tagline_hu": "Egyszeri díj, korlátlan vendég, kivetítő nézet, bíró mód, nyomtatható QR-kártya.",
    },
    "plus": {
        "code": "plus",
        "name_hu": "Prémium csomag",
        "name_en": "Premium Pack",
        "price_huf": 14990,
        "max_guests": 1000,
        "allow_projector": True,
        "allow_pdf": True,
        "allow_embed": True,
        "allow_custom_photo": True,
        "allow_english": True,
        "tagline_hu": "Minden funkció + esküvői weboldalba beágyazható modul és kiemelt szombati támogatás.",
    },
    "partner_demo": {
        "code": "partner_demo",
        "name_hu": "Partner bemutató",
        "name_en": "Partner Demo",
        "price_huf": 0,
        "max_guests": 50,
        "allow_projector": True,
        "allow_pdf": True,
        "allow_embed": True,
        "allow_custom_photo": True,
        "allow_english": True,
        "tagline_hu": "Vőfélyeknek, DJ-knek és szervezőknek szóló bemutató fiók.",
    },
}


THEMES = {
    "terracotta": {
        "key": "terracotta",
        "name_hu": "Terrakotta & Krém",
        "name_en": "Terracotta & Cream",
        "description_hu": "Meleg, mediterrán esküvői hangulat (alapértelmezett).",
        "accent": "#C4502F",
        "ink": "#7A2E1A",
        "paper": "#FFF8EA",
        "surface": "#FFFBF3",
    },
    "botanical": {
        "key": "botanical",
        "name_hu": "Botanikus Zsálya",
        "name_en": "Botanical Sage",
        "description_hu": "Természetközeli, kerti esküvőkhöz.",
        "accent": "#3B6E52",
        "ink": "#1F3B2C",
        "paper": "#F6F8F3",
        "surface": "#FFFFFF",
    },
    "classic": {
        "key": "classic",
        "name_hu": "Klasszikus Pezsgő",
        "name_en": "Classic Champagne",
        "description_hu": "Elegáns pezsgő-arany és antracit stílus.",
        "accent": "#9A6B2F",
        "ink": "#2B2623",
        "paper": "#FAF7F2",
        "surface": "#FFFFFF",
    },
    "midnight": {
        "key": "midnight",
        "name_hu": "Éjféli Bársony",
        "name_en": "Midnight Velvet",
        "description_hu": "Mélykék és meleg arany esti hangulat.",
        "accent": "#D4A345",
        "ink": "#F6F1E7",
        "paper": "#121A2B",
        "surface": "#1B263D",
    },
}


SCHEDULE_PHASES = [
    ("ceremony_start", "Szertartás kezdete", "Ceremony start", "16:00"),
    ("dinner_start", "Vacsora kezdete", "Dinner start", "18:30"),
    ("speeches_start", "Beszédek / pohárköszöntők", "Speeches & toasts", "19:15"),
    ("first_dance", "Nyitótánc", "First dance", "21:00"),
    ("cake_cutting", "Tortavágás", "Cake cutting", "22:30"),
    ("midnight_dance", "Menyasszonytánc / éjfél", "Bride's dance / midnight", "23:55"),
]


def load_config() -> dict:
    return {
        "BRAND_NAME": os.environ.get("BRAND_NAME", "Guess I Do"),
        "BRAND_DOMAIN": os.environ.get("BRAND_DOMAIN", "guessido.com"),
        "BASE_URL": os.environ.get("BASE_URL", "http://127.0.0.1:8020").rstrip("/"),
        "SUPPORT_EMAIL": os.environ.get("SUPPORT_EMAIL", "hello@guessido.com"),
        "SUPPORT_PHONE": os.environ.get("SUPPORT_PHONE", "+36 30 000 0000"),
        "DATABASE_URL": os.environ.get("DATABASE_URL", ""),
        "SECRET_KEY": os.environ.get("SECRET_KEY", "dev-insecure-change-me"),
        "APP_TIMEZONE": os.environ.get("APP_TIMEZONE", "Europe/Budapest"),
        "UPLOAD_DIR": os.environ.get("UPLOAD_DIR", str(BASE_DIR / "uploads")),
        "MAX_CONTENT_LENGTH": 5 * 1024 * 1024,  # 5 MB cover photo upload limit
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": os.environ.get("COOKIE_SECURE", "0") == "1",
        "PERMANENT_SESSION_LIFETIME": 60 * 60 * 24 * 30,
        "BILLING_PROVIDER": os.environ.get("BILLING_PROVIDER", "manual"),
        "STRIPE_SECRET_KEY": os.environ.get("STRIPE_SECRET_KEY", ""),
        "STRIPE_WEBHOOK_SECRET": os.environ.get("STRIPE_WEBHOOK_SECRET", ""),
        "BARION_POS_KEY": os.environ.get("BARION_POS_KEY", ""),
        "BARION_PAYEE_EMAIL": os.environ.get("BARION_PAYEE_EMAIL", ""),
        "BARION_ENV": os.environ.get("BARION_ENV", "test"),
        "BARION_PIXEL_ID": os.environ.get("BARION_PIXEL_ID", ""),
        "SZAMLAZZ_AGENT_KEY": os.environ.get("SZAMLAZZ_AGENT_KEY", ""),
        "SZAMLAZZ_ESZAMLA": os.environ.get("SZAMLAZZ_ESZAMLA", "1") == "1",
        "SZAMLAZZ_VAT_KEY": os.environ.get("SZAMLAZZ_VAT_KEY", "AAM"),
        "SZAMLAZZ_PREFIX": os.environ.get("SZAMLAZZ_PREFIX", ""),
        "MAIL_PROVIDER": os.environ.get("MAIL_PROVIDER", "console"),
        "MAIL_FROM": os.environ.get("MAIL_FROM", "Guess I Do <hello@guessido.com>"),
        "RESEND_API_KEY": os.environ.get("RESEND_API_KEY", ""),
        "SEED_DEMO_EVENT": os.environ.get("SEED_DEMO_EVENT", "1") == "1",
        "GDPR_RETENTION_DAYS": int(os.environ.get("GDPR_RETENTION_DAYS", "90")),
    }
