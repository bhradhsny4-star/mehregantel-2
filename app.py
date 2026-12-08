from __future__ import annotations

import base64
import hashlib
import hmac
import re
import json
import os
import secrets
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
ENV_PATH = BASE_DIR / ".env"


def load_simple_env() -> None:
    """Load a local .env file. Never create development defaults on hosted servers."""
    if ENV_PATH.exists():
        for raw in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    elif os.getenv("RENDER") != "true":
        ENV_PATH.write_text(
            "# فقط برای اجرای محلی؛ این فایل را در GitHub منتشر نکنید\n"
            "ADMIN_USERNAME=admin\n"
            "ADMIN_PASSWORD=ChangeThis123!\n"
            "SESSION_HTTPS_ONLY=false\n",
            encoding="utf-8",
        )
        load_simple_env()


load_simple_env()
IS_RENDER = os.getenv("RENDER", "").lower() == "true"
PERSISTENT_DATA_CONFIGURED = bool(os.getenv("MEHREGAN_DATA_DIR"))
DATA_DIR = Path(os.getenv("MEHREGAN_DATA_DIR", str(BASE_DIR / "data"))).expanduser()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "mehregan.db"

# محلی: عکس‌ها در static/uploads می‌مانند. در Render با تعیین MEHREGAN_DATA_DIR
# عکس‌ها روی دیسک پایدار ذخیره می‌شوند، ولی آدرس عمومی /static/uploads/... ثابت می‌ماند.
LEGACY_UPLOAD_DIR = STATIC_DIR / "uploads"
UPLOAD_DIR = DATA_DIR / "uploads" if PERSISTENT_DATA_CONFIGURED else LEGACY_UPLOAD_DIR
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

if PERSISTENT_DATA_CONFIGURED and LEGACY_UPLOAD_DIR.exists():
    for old_image in LEGACY_UPLOAD_DIR.iterdir():
        if old_image.is_file():
            destination = UPLOAD_DIR / old_image.name
            if not destination.exists():
                shutil.copy2(old_image, destination)

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "ChangeThis123!")
HTTPS_ONLY = os.getenv("SESSION_HTTPS_ONLY", "false").lower() == "true"

secret_from_env = os.getenv("SECRET_KEY", "").strip()
secret_file = BASE_DIR / ".secret"
if secret_from_env:
    SECRET_KEY = secret_from_env
elif IS_RENDER:
    raise RuntimeError("SECRET_KEY در Environment Variables تنظیم نشده است.")
else:
    if not secret_file.exists():
        secret_file.write_text(secrets.token_urlsafe(48), encoding="utf-8")
    SECRET_KEY = secret_file.read_text(encoding="utf-8").strip()

if IS_RENDER and (not os.getenv("ADMIN_USERNAME") or not os.getenv("ADMIN_PASSWORD")):
    raise RuntimeError("ADMIN_USERNAME و ADMIN_PASSWORD باید در Environment Variables تنظیم شوند.")
if IS_RENDER and len(ADMIN_PASSWORD) < 12:
    raise RuntimeError("رمز مدیریت در Render باید حداقل ۱۲ نویسه باشد.")
if IS_RENDER and len(SECRET_KEY) < 32:
    raise RuntimeError("SECRET_KEY باید حداقل ۳۲ نویسه باشد.")

app = FastAPI(title="Mehregan Tel", version="1.1.1")
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    session_cookie="mehregan_session",
    same_site="lax",
    https_only=HTTPS_ONLY,
    max_age=60 * 60 * 10,
)
# این mount باید قبل از /static باشد تا تصاویر روی دیسک پایدار از مسیر قبلی سرو شوند.
app.mount("/static/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def now_text() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@contextmanager
def db_conn():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db_conn() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'لوازم جانبی',
                description TEXT NOT NULL DEFAULT '',
                price INTEGER NOT NULL DEFAULT 0,
                cost_price INTEGER NOT NULL DEFAULT 0,
                stock INTEGER NOT NULL DEFAULT 0,
                image_url TEXT NOT NULL DEFAULT '',
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL UNIQUE,
                city TEXT NOT NULL DEFAULT '',
                address TEXT NOT NULL DEFAULT '',
                postal_code TEXT NOT NULL DEFAULT '',
                marketing_consent INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS repairs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                customer_name TEXT NOT NULL,
                customer_phone TEXT NOT NULL,
                phone_model TEXT NOT NULL DEFAULT '',
                issue TEXT NOT NULL,
                work_done TEXT NOT NULL DEFAULT '',
                part TEXT NOT NULL DEFAULT '',
                amount INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'دریافت‌شده',
                created_at TEXT NOT NULL,
                FOREIGN KEY(customer_id) REFERENCES customers(id) ON DELETE SET NULL
            );
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                customer_name TEXT NOT NULL DEFAULT '',
                customer_phone TEXT NOT NULL DEFAULT '',
                items_json TEXT NOT NULL,
                total INTEGER NOT NULL,
                cost_total INTEGER NOT NULL DEFAULT 0,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(customer_id) REFERENCES customers(id) ON DELETE SET NULL
            );
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'عمومی',
                amount INTEGER NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_number TEXT NOT NULL UNIQUE,
                customer_name TEXT NOT NULL,
                customer_phone TEXT NOT NULL,
                city TEXT NOT NULL,
                address TEXT NOT NULL,
                postal_code TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                items_json TEXT NOT NULL,
                subtotal INTEGER NOT NULL,
                shipping INTEGER NOT NULL DEFAULT 0,
                total INTEGER NOT NULL,
                payment_method TEXT NOT NULL,
                payment_status TEXT NOT NULL DEFAULT 'pending',
                status TEXT NOT NULL DEFAULT 'ثبت‌شده',
                tracking_code TEXT NOT NULL DEFAULT '',
                stock_released INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS app_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS customer_rewards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                tier_name TEXT NOT NULL,
                reward_title TEXT NOT NULL,
                reward_value INTEGER NOT NULL DEFAULT 0,
                selection TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'در انتظار انتخاب',
                created_at TEXT NOT NULL,
                used_at TEXT NOT NULL DEFAULT '',
                UNIQUE(customer_id, tier_name),
                FOREIGN KEY(customer_id) REFERENCES customers(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS sms_outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                customer_name TEXT NOT NULL,
                customer_phone TEXT NOT NULL,
                message TEXT NOT NULL,
                reason TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'پیش‌نویس؛ ارسال واقعی فعال نیست',
                created_at TEXT NOT NULL,
                FOREIGN KEY(customer_id) REFERENCES customers(id) ON DELETE SET NULL
            );
            CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone);
            CREATE INDEX IF NOT EXISTS idx_orders_created ON orders(created_at);
            CREATE INDEX IF NOT EXISTS idx_sales_created ON sales(created_at);
            """
        )
        # افزوده‌های نسخه ۱.۱؛ روی پایگاه داده قدیمی هم بدون حذف اطلاعات اعمال می‌شوند.
        migrations = {
            "customers": {
                "display_name": "TEXT NOT NULL DEFAULT ''",
                "avatar_url": "TEXT NOT NULL DEFAULT ''",
                "password_hash": "TEXT NOT NULL DEFAULT ''",
                "loyalty_tier": "TEXT NOT NULL DEFAULT 'تازه‌وارد'",
            },
            "sales": {
                "loyalty_discount": "INTEGER NOT NULL DEFAULT 0",
                "reward_discount": "INTEGER NOT NULL DEFAULT 0",
                "reward_id": "INTEGER",
            },
            "orders": {
                "customer_id": "INTEGER",
                "reward_id": "INTEGER",
                "reward_discount": "INTEGER NOT NULL DEFAULT 0",
                "loyalty_discount": "INTEGER NOT NULL DEFAULT 0",
            },
        }
        for table, columns in migrations.items():
            existing = {row["name"] for row in db.execute(f"PRAGMA table_info({table})").fetchall()}
            for column, definition in columns.items():
                if column not in existing:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        db.execute("CREATE INDEX IF NOT EXISTS idx_rewards_customer ON customer_rewards(customer_id,status)")
        db.execute("UPDATE orders SET customer_id=(SELECT id FROM customers WHERE customers.phone=orders.customer_phone) WHERE customer_id IS NULL AND EXISTS (SELECT 1 FROM customers WHERE customers.phone=orders.customer_phone)")
        default_tiers = [
            {"level": 0, "name": "تازه‌وارد", "min_purchases": 0, "min_repairs": 0, "discount_percent": 0, "reward_title": "", "reward_value": 0},
            {"level": 1, "name": "مشتری آشنا", "min_purchases": 4, "min_repairs": 1, "discount_percent": 0, "reward_title": "۱ گلس رایگان", "reward_value": 0},
            {"level": 2, "name": "مشتری وفادار", "min_purchases": 8, "min_repairs": 2, "discount_percent": 3, "reward_title": "", "reward_value": 0},
            {"level": 3, "name": "مشتری ویژه", "min_purchases": 14, "min_repairs": 4, "discount_percent": 5, "reward_title": "", "reward_value": 0},
            {"level": 4, "name": "مشتری VIP", "min_purchases": 22, "min_repairs": 6, "discount_percent": 5, "reward_title": "یک قاب رایگان از مدل‌های موجود", "reward_value": 0},
        ]
        db.execute("INSERT OR IGNORE INTO app_settings(setting_key,setting_value) VALUES('loyalty_tiers',?)", (json.dumps(default_tiers, ensure_ascii=False),))
        default_content = {
            "store_name": "فروشگاه مهرگان تل", "hero_title": "خرید راحت، از مهرگان تل",
            "hero_text": "لوازم جانبی و محصولات موبایل را ببینید، به سبد خرید اضافه کنید و سفارش خود را آنلاین ثبت کنید.",
            "hero_button": "مشاهده محصولات", "products_title": "محصولات فروشگاه",
            "footer_text": "فروشگاه اینترنتی مهرگان تل · برای راهنمایی درباره سفارش با فروشگاه تماس بگیرید.",
            "hero_image": ""
        }
        db.execute("INSERT OR IGNORE INTO app_settings(setting_key,setting_value) VALUES('store_content',?)", (json.dumps(default_content, ensure_ascii=False),))


init_db()


class LoginBody(BaseModel):
    username: str
    password: str


class CustomerRegisterBody(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=5, max_length=30)
    password: str = Field(min_length=8, max_length=128)


class CustomerLoginBody(BaseModel):
    phone: str = Field(min_length=5, max_length=30)
    password: str = Field(min_length=8, max_length=128)


class CustomerProfileBody(BaseModel):
    display_name: str = Field(min_length=2, max_length=60)
    avatar_data: str = Field(default="", max_length=3000000)


class RewardChoiceBody(BaseModel):
    choice: str


class LoyaltyTiersBody(BaseModel):
    tiers: list[dict]


class ImageUploadBody(BaseModel):
    data_url: str = Field(min_length=20, max_length=3000000)
    kind: str = "product"


class SiteContentBody(BaseModel):
    store_name: str = Field(default="فروشگاه مهرگان تل", max_length=100)
    hero_title: str = Field(default="", max_length=150)
    hero_text: str = Field(default="", max_length=700)
    hero_button: str = Field(default="مشاهده محصولات", max_length=60)
    products_title: str = Field(default="محصولات فروشگاه", max_length=100)
    footer_text: str = Field(default="", max_length=300)
    hero_image: str = Field(default="", max_length=500)


class ProductBody(BaseModel):
    id: Optional[int] = None
    name: str = Field(min_length=1, max_length=150)
    category: str = "لوازم جانبی"
    description: str = ""
    price: int = Field(ge=0)
    cost_price: int = Field(default=0, ge=0)
    stock: int = Field(default=0, ge=0)
    image_url: str = ""


class CustomerBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=5, max_length=30)
    city: str = ""
    address: str = ""
    postal_code: str = ""
    marketing_consent: bool = False
    notes: str = ""


class RepairBody(BaseModel):
    customer_name: str
    customer_phone: str
    phone_model: str = ""
    issue: str
    work_done: str = ""
    part: str = ""
    amount: int = Field(default=0, ge=0)
    status: str = "دریافت‌شده"


class RepairUpdateBody(BaseModel):
    status: str


class SaleBody(BaseModel):
    customer_name: str = "مشتری حضوری"
    customer_phone: str = ""
    product_id: int
    quantity: int = Field(ge=1, le=1000)
    note: str = ""


class ExpenseBody(BaseModel):
    title: str
    category: str = "عمومی"
    amount: int = Field(gt=0)
    note: str = ""


class OrderBody(BaseModel):
    customer_name: str = Field(min_length=1, max_length=120)
    customer_phone: str = Field(min_length=5, max_length=30)
    city: str = Field(min_length=1, max_length=80)
    address: str = Field(min_length=5, max_length=500)
    postal_code: str = ""
    note: str = ""
    payment_method: str
    items: list[dict]


class OrderUpdateBody(BaseModel):
    status: Optional[str] = None
    payment_status: Optional[str] = None
    tracking_code: Optional[str] = None
    shipping: Optional[int] = Field(default=None, ge=0)


def require_admin(request: Request) -> None:
    if not request.session.get("admin"):
        raise HTTPException(status_code=401, detail="برای دسترسی وارد پنل مدیریت شوید.")


def require_customer(request: Request) -> int:
    customer_id = request.session.get("customer_id")
    if not customer_id:
        raise HTTPException(status_code=401, detail="برای ادامه ابتدا وارد حساب مشتری شوید.")
    return int(customer_id)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240000)
    return base64.b64encode(salt).decode() + ":" + base64.b64encode(digest).decode()


def verify_password(password: str, encoded: str) -> bool:
    try:
        salt_b64, digest_b64 = encoded.split(":", 1)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def get_loyalty_tiers(db: sqlite3.Connection) -> list[dict]:
    row = db.execute("SELECT setting_value FROM app_settings WHERE setting_key='loyalty_tiers'").fetchone()
    try:
        tiers = json.loads(row["setting_value"]) if row else []
        tiers = sorted(tiers, key=lambda x: int(x.get("level", 0)))
        return tiers
    except Exception:
        return []


def get_store_content(db: sqlite3.Connection) -> dict:
    row = db.execute("SELECT setting_value FROM app_settings WHERE setting_key='store_content'").fetchone()
    try:
        return json.loads(row["setting_value"]) if row else {}
    except Exception:
        return {}


def customer_activity(db: sqlite3.Connection, customer_id: int) -> dict:
    sales = int(db.execute("SELECT COUNT(*) c FROM sales WHERE customer_id=?", (customer_id,)).fetchone()["c"])
    repairs = int(db.execute("SELECT COUNT(*) c FROM repairs WHERE customer_id=? AND status='تحویل‌شده'", (customer_id,)).fetchone()["c"])
    orders = int(db.execute("SELECT COUNT(*) c FROM orders WHERE customer_id=? AND status='تحویل‌شده'", (customer_id,)).fetchone()["c"])
    return {"purchases": sales + orders, "repairs": repairs}


def sync_customer_loyalty(db: sqlite3.Connection, customer_id: int) -> None:
    customer = db.execute("SELECT loyalty_tier FROM customers WHERE id=?", (customer_id,)).fetchone()
    if not customer:
        return
    tiers = get_loyalty_tiers(db)
    activity = customer_activity(db, customer_id)
    eligible = [t for t in tiers if activity["purchases"] >= int(t.get("min_purchases", 0)) and activity["repairs"] >= int(t.get("min_repairs", 0))]
    if not eligible:
        return
    target = max(eligible, key=lambda x: int(x.get("level", 0)))
    current_name = customer["loyalty_tier"] or "تازه‌وارد"
    current = next((t for t in tiers if t.get("name") == current_name), tiers[0] if tiers else {"level": 0})
    old_level = int(current.get("level", 0))
    new_level = int(target.get("level", 0))
    if new_level <= old_level:
        return
    for tier in tiers:
        level = int(tier.get("level", 0))
        reward_title = str(tier.get("reward_title", "")).strip()
        if old_level < level <= new_level and reward_title:
            db.execute(
                "INSERT OR IGNORE INTO customer_rewards(customer_id,tier_name,reward_title,reward_value,status,created_at) VALUES(?,?,?,?,?,?)",
                (customer_id, str(tier.get("name", "سطح جدید")), reward_title, max(0, int(tier.get("reward_value", 0))), "در انتظار انتخاب", now_text()),
            )
    db.execute("UPDATE customers SET loyalty_tier=? WHERE id=?", (str(target.get("name", "تازه‌وارد")), customer_id))


def customer_profile_data(db: sqlite3.Connection, customer_id: int) -> dict:
    customer = db.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
    if not customer:
        raise HTTPException(status_code=404, detail="حساب مشتری پیدا نشد.")
    sync_customer_loyalty(db, customer_id)
    customer = db.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
    tiers = get_loyalty_tiers(db)
    activity = customer_activity(db, customer_id)
    current = next((t for t in tiers if t.get("name") == customer["loyalty_tier"]), tiers[0] if tiers else {"level": 0, "name": "تازه‌وارد"})
    next_tier = next((t for t in tiers if int(t.get("level", 0)) > int(current.get("level", 0))), None)
    rewards = [dict(r) for r in db.execute("SELECT * FROM customer_rewards WHERE customer_id=? ORDER BY id DESC", (customer_id,)).fetchall()]
    return {
        "id": int(customer["id"]), "name": customer["name"],
        "display_name": customer["display_name"] or customer["name"],
        "phone": customer["phone"], "avatar_url": customer["avatar_url"],
        "city": customer["city"], "address": customer["address"], "postal_code": customer["postal_code"],
        "tier": current, "next_tier": next_tier, "activity": activity,
        "discount_percent": int(current.get("discount_percent", 0)), "rewards": rewards,
    }


def customer_upsert(db: sqlite3.Connection, name: str, phone: str, city: str = "", address: str = "", postal_code: str = "") -> Optional[int]:
    phone = phone.strip()
    if not phone:
        return None
    db.execute(
        "INSERT INTO customers(name,phone,city,address,postal_code,created_at) VALUES(?,?,?,?,?,?) "
        "ON CONFLICT(phone) DO UPDATE SET name=excluded.name, "
        "city=CASE WHEN excluded.city<>'' THEN excluded.city ELSE customers.city END, "
        "address=CASE WHEN excluded.address<>'' THEN excluded.address ELSE customers.address END, "
        "postal_code=CASE WHEN excluded.postal_code<>'' THEN excluded.postal_code ELSE customers.postal_code END",
        (name.strip() or "مشتری", phone, city, address, postal_code, now_text()),
    )
    row = db.execute("SELECT id FROM customers WHERE phone=?", (phone,)).fetchone()
    return int(row["id"]) if row else None


def row_dicts(rows):
    return [dict(row) for row in rows]


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots_txt():
    """Allow search engines to crawl public pages and point them to the sitemap."""
    return (
        "User-agent: *\\n"
        "Allow: /\\n"
        "Disallow: /admin\\n"
        "Disallow: /api/\\n"
        "Sitemap: https://mehregantel-2.onrender.com/sitemap.xml\\n"
    )


@app.get("/sitemap.xml")
def sitemap():
    """XML sitemap for the public storefront."""
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://mehregantel-2.onrender.com/</loc>
  </url>
</urlset>
"""
    return Response(content=xml, media_type="application/xml")


@app.get("/")
def store_page():
    return FileResponse(STATIC_DIR / "store.html")


@app.get("/admin")
def admin_page():
    return FileResponse(STATIC_DIR / "admin.html")


@app.get("/health")
def health():
    return {"status": "ok", "app": "Mehregan Tel"}


@app.get("/api/me")
def me(request: Request):
    customer_id = request.session.get("customer_id")
    return {"authenticated": bool(request.session.get("admin")), "username": ADMIN_USERNAME if request.session.get("admin") else None, "customer_authenticated": bool(customer_id)}


@app.post("/api/login")
def login(body: LoginBody, request: Request):
    user_ok = hmac.compare_digest(body.username.encode(), ADMIN_USERNAME.encode())
    pass_ok = hmac.compare_digest(body.password.encode(), ADMIN_PASSWORD.encode())
    if not (user_ok and pass_ok):
        raise HTTPException(status_code=401, detail="نام کاربری یا رمز عبور اشتباه است.")
    request.session.clear()
    request.session["admin"] = True
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@app.post("/api/customer/register")
def customer_register(body: CustomerRegisterBody, request: Request):
    phone = re.sub(r"\s+", "", body.phone)
    if not phone or not re.fullmatch(r"[+0-9۰-۹-]{5,30}", phone):
        raise HTTPException(status_code=400, detail="شماره موبایل معتبر نیست.")
    with db_conn() as db:
        existing = db.execute("SELECT * FROM customers WHERE phone=?", (phone,)).fetchone()
        if existing and existing["password_hash"]:
            raise HTTPException(status_code=409, detail="برای این شماره قبلاً حساب ساخته شده است؛ وارد شوید.")
        if existing:
            db.execute("UPDATE customers SET name=?,display_name=?,password_hash=? WHERE id=?", (body.name.strip(), body.name.strip(), hash_password(body.password), existing["id"]))
            customer_id = int(existing["id"])
        else:
            cur = db.execute("INSERT INTO customers(name,display_name,phone,password_hash,created_at) VALUES(?,?,?,?,?)", (body.name.strip(), body.name.strip(), phone, hash_password(body.password), now_text()))
            customer_id = int(cur.lastrowid)
        sync_customer_loyalty(db, customer_id)
    request.session.clear()
    request.session["customer_id"] = customer_id
    return {"ok": True, "profile": customer_profile_data_after_commit(customer_id)}


def customer_profile_data_after_commit(customer_id: int) -> dict:
    with db_conn() as db:
        return customer_profile_data(db, customer_id)


@app.post("/api/customer/login")
def customer_login(body: CustomerLoginBody, request: Request):
    phone = re.sub(r"\s+", "", body.phone)
    with db_conn() as db:
        customer = db.execute("SELECT id,password_hash FROM customers WHERE phone=?", (phone,)).fetchone()
        if not customer or not customer["password_hash"] or not verify_password(body.password, customer["password_hash"]):
            raise HTTPException(status_code=401, detail="شماره موبایل یا رمز عبور اشتباه است.")
        customer_id = int(customer["id"])
        sync_customer_loyalty(db, customer_id)
    request.session.clear()
    request.session["customer_id"] = customer_id
    return {"ok": True, "profile": customer_profile_data_after_commit(customer_id)}


@app.post("/api/customer/logout")
def customer_logout(request: Request):
    request.session.pop("customer_id", None)
    return {"ok": True}


@app.get("/api/customer/profile")
def customer_profile(request: Request):
    customer_id = require_customer(request)
    return customer_profile_data_after_commit(customer_id)


@app.patch("/api/customer/profile")
def update_customer_profile(body: CustomerProfileBody, request: Request):
    customer_id = require_customer(request)
    avatar_url = ""
    if body.avatar_data:
        match = re.fullmatch(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)", body.avatar_data)
        if not match:
            raise HTTPException(status_code=400, detail="فرمت عکس باید PNG، JPG یا WebP باشد.")
        try:
            raw = base64.b64decode(match.group(2), validate=True)
        except Exception:
            raise HTTPException(status_code=400, detail="فایل عکس معتبر نیست.")
        if len(raw) > 2 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="حجم عکس باید کمتر از ۲ مگابایت باشد.")
        mime = match.group(1)
        signatures = {"png": b"\x89PNG\r\n\x1a\n", "jpeg": b"\xff\xd8\xff", "webp": b"RIFF"}
        if not raw.startswith(signatures[mime]) or (mime == "webp" and raw[8:12] != b"WEBP"):
            raise HTTPException(status_code=400, detail="محتوای فایل با نوع عکس هم‌خوانی ندارد.")
        ext = "jpg" if mime == "jpeg" else mime
        filename = f"customer_{customer_id}_{secrets.token_hex(8)}.{ext}"
        (UPLOAD_DIR / filename).write_bytes(raw)
        avatar_url = f"/static/uploads/{filename}"
    with db_conn() as db:
        if avatar_url:
            db.execute("UPDATE customers SET display_name=?,avatar_url=? WHERE id=?", (body.display_name.strip(), avatar_url, customer_id))
        else:
            db.execute("UPDATE customers SET display_name=? WHERE id=?", (body.display_name.strip(), customer_id))
    return customer_profile_data_after_commit(customer_id)


@app.post("/api/customer/rewards/{reward_id}/choose")
def choose_customer_reward(reward_id: int, body: RewardChoiceBody, request: Request):
    customer_id = require_customer(request)
    if body.choice not in {"gift", "discount"}:
        raise HTTPException(status_code=400, detail="انتخاب جایزه معتبر نیست.")
    with db_conn() as db:
        reward = db.execute("SELECT * FROM customer_rewards WHERE id=? AND customer_id=?", (reward_id, customer_id)).fetchone()
        if not reward or reward["status"] != "در انتظار انتخاب":
            raise HTTPException(status_code=404, detail="این جایزه در انتظار انتخاب نیست.")
        if body.choice == "discount" and int(reward["reward_value"]) <= 0:
            raise HTTPException(status_code=400, detail="مدیریت هنوز ارزش نقدی این هدیه را مشخص نکرده است.")
        status = "اعتبار تخفیف آماده استفاده" if body.choice == "discount" else "هدیه آماده دریافت"
        db.execute("UPDATE customer_rewards SET selection=?,status=? WHERE id=?", (body.choice, status, reward_id))
    return customer_profile_data_after_commit(customer_id)


@app.get("/api/customer/orders")
def customer_orders(request: Request):
    customer_id = require_customer(request)
    with db_conn() as db:
        rows = db.execute("SELECT order_number,total,payment_status,status,tracking_code,created_at FROM orders WHERE customer_id=? ORDER BY id DESC", (customer_id,)).fetchall()
    return row_dicts(rows)


@app.get("/api/store/products")
def store_products():
    with db_conn() as db:
        rows = db.execute("SELECT id,name,category,description,price,stock,image_url FROM products WHERE active=1 AND stock>0 ORDER BY id DESC").fetchall()
    return row_dicts(rows)


@app.get("/api/store/content")
def store_content():
    with db_conn() as db:
        return get_store_content(db)


@app.post("/api/admin/upload-image")
def admin_upload_image(body: ImageUploadBody, request: Request):
    require_admin(request)
    match = re.fullmatch(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)", body.data_url)
    if not match:
        raise HTTPException(status_code=400, detail="فرمت عکس باید PNG، JPG یا WebP باشد.")
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="فایل عکس معتبر نیست.")
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="حجم عکس باید کمتر از ۲ مگابایت باشد.")
    mime = match.group(1)
    signatures = {"png": b"\x89PNG\r\n\x1a\n", "jpeg": b"\xff\xd8\xff", "webp": b"RIFF"}
    if not raw.startswith(signatures[mime]) or (mime == "webp" and raw[8:12] != b"WEBP"):
        raise HTTPException(status_code=400, detail="محتوای فایل با نوع عکس هم‌خوانی ندارد.")
    if body.kind not in {"product", "banner"}:
        raise HTTPException(status_code=400, detail="نوع تصویر نامعتبر است.")
    ext = "jpg" if mime == "jpeg" else mime
    filename = f"{body.kind}_{secrets.token_hex(10)}.{ext}"
    (UPLOAD_DIR / filename).write_bytes(raw)
    return {"ok": True, "url": f"/static/uploads/{filename}"}


@app.get("/api/admin/content")
def admin_get_content(request: Request):
    require_admin(request)
    with db_conn() as db:
        return get_store_content(db)


@app.put("/api/admin/content")
def admin_save_content(body: SiteContentBody, request: Request):
    require_admin(request)
    content = body.model_dump()
    image = content.get("hero_image", "").strip()
    local_upload = bool(re.fullmatch(r"/static/uploads/[A-Za-z0-9_-]+\.(png|jpg|jpeg|webp)", image))
    remote_url = image.startswith(("http://", "https://")) and not any(ch in image for ch in "\\\"'<>\n")
    if image and not (local_upload or remote_url):
        raise HTTPException(status_code=400, detail="تصویر باید از فایل‌های بارگذاری‌شده یا یک آدرس http/https معتبر باشد.")
    with db_conn() as db:
        db.execute("INSERT INTO app_settings(setting_key,setting_value) VALUES('store_content',?) ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value", (json.dumps(content, ensure_ascii=False),))
    return {"ok": True, "content": content}


@app.post("/api/store/orders")
def create_order(body: OrderBody, request: Request):
    customer_id = require_customer(request)
    if body.payment_method not in {"zarinpal", "snappay", "cod"}:
        raise HTTPException(status_code=400, detail="روش پرداخت نامعتبر است.")
    if not body.items:
        raise HTTPException(status_code=400, detail="سبد خرید خالی است.")
    normalized = []
    subtotal = 0
    with db_conn() as db:
        customer = db.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
        if not customer:
            raise HTTPException(status_code=401, detail="حساب مشتری پیدا نشد؛ دوباره وارد شوید.")
        for item in body.items:
            try:
                product_id = int(item.get("product_id"))
                qty = int(item.get("quantity"))
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="اطلاعات یکی از کالاها نامعتبر است.")
            if qty < 1 or qty > 100:
                raise HTTPException(status_code=400, detail="تعداد کالا نامعتبر است.")
            product = db.execute("SELECT * FROM products WHERE id=? AND active=1", (product_id,)).fetchone()
            if not product:
                raise HTTPException(status_code=400, detail="یکی از کالاها دیگر در فروشگاه موجود نیست.")
            if int(product["stock"]) < qty:
                raise HTTPException(status_code=400, detail=f"موجودی «{product['name']}» کافی نیست.")
            line_total = int(product["price"]) * qty
            subtotal += line_total
            normalized.append({"product_id": product_id, "name": product["name"], "quantity": qty, "unit_price": int(product["price"]), "unit_cost": int(product["cost_price"]), "line_total": line_total})
        sync_customer_loyalty(db, customer_id)
        current_customer = db.execute("SELECT loyalty_tier FROM customers WHERE id=?", (customer_id,)).fetchone()
        tiers = get_loyalty_tiers(db)
        current_tier = next((t for t in tiers if t.get("name") == current_customer["loyalty_tier"]), {})
        loyalty_discount = subtotal * max(0, min(100, int(current_tier.get("discount_percent", 0)))) // 100
        reward = db.execute("SELECT * FROM customer_rewards WHERE customer_id=? AND status='اعتبار تخفیف آماده استفاده' AND selection='discount' ORDER BY id LIMIT 1", (customer_id,)).fetchone()
        reward_discount = min(max(0, subtotal - loyalty_discount), int(reward["reward_value"])) if reward else 0
        reward_id = int(reward["id"]) if reward and reward_discount > 0 else None
        shipping = 0  # هزینه ارسال را مغازه پس از مشخص شدن مقصد اعلام می‌کند.
        total = max(0, subtotal - loyalty_discount - reward_discount + shipping)
        order_number = "MT" + datetime.now().strftime("%y%m%d") + secrets.token_hex(2).upper()
        payment_status = "در انتظار اتصال درگاه" if body.payment_method in {"zarinpal", "snappay"} else "پرداخت هنگام تحویل"
        status = "در انتظار پرداخت" if body.payment_method in {"zarinpal", "snappay"} else "ثبت‌شده؛ پرداخت هنگام تحویل"
        name = customer["name"]
        phone = customer["phone"]
        db.execute(
            "INSERT INTO orders(order_number,customer_name,customer_phone,city,address,postal_code,note,items_json,subtotal,shipping,total,payment_method,payment_status,status,created_at,customer_id,reward_id,reward_discount,loyalty_discount) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (order_number, name, phone, body.city, body.address, body.postal_code, body.note, json.dumps(normalized, ensure_ascii=False), subtotal, shipping, total, body.payment_method, payment_status, status, now_text(), customer_id, reward_id, reward_discount, loyalty_discount),
        )
        for item in normalized:
            db.execute("UPDATE products SET stock=stock-? WHERE id=?", (item["quantity"], item["product_id"]))
        db.execute("UPDATE customers SET city=CASE WHEN ?<>'' THEN ? ELSE city END,address=CASE WHEN ?<>'' THEN ? ELSE address END,postal_code=CASE WHEN ?<>'' THEN ? ELSE postal_code END WHERE id=?", (body.city, body.city, body.address, body.address, body.postal_code, body.postal_code, customer_id))
        if reward_id:
            db.execute("UPDATE customer_rewards SET status='استفاده‌شده',used_at=? WHERE id=?", (now_text(), reward_id))
    message = "سفارش ثبت شد. پرداخت اینترنتی هنوز فعال نیست؛ فروشگاه برای هماهنگی با شما تماس می‌گیرد." if body.payment_method in {"zarinpal", "snappay"} else "سفارش شما ثبت شد. فروشگاه برای هماهنگی ارسال و پرداخت هنگام تحویل با شما تماس می‌گیرد."
    return {"ok": True, "order_number": order_number, "message": message, "payment_live": False, "subtotal": subtotal, "loyalty_discount": loyalty_discount, "reward_discount": reward_discount, "total": total}


@app.get("/api/admin/summary")
def admin_summary(request: Request):
    require_admin(request)
    with db_conn() as db:
        products = db.execute("SELECT COUNT(*) c FROM products WHERE active=1").fetchone()["c"]
        customers = db.execute("SELECT COUNT(*) c FROM customers").fetchone()["c"]
        repairs = db.execute("SELECT COUNT(*) c FROM repairs WHERE status NOT IN ('تحویل‌شده','لغوشده')").fetchone()["c"]
        orders = db.execute("SELECT COUNT(*) c FROM orders WHERE status NOT IN ('تحویل‌شده','لغوشده')").fetchone()["c"]
        sales_sum = db.execute("SELECT COALESCE(SUM(total),0) s FROM sales").fetchone()["s"]
        sales_cost = db.execute("SELECT COALESCE(SUM(cost_total),0) s FROM sales").fetchone()["s"]
        paid_order_rows = db.execute("SELECT total,items_json FROM orders WHERE payment_status='پرداخت‌شده'").fetchall()
        paid_orders = sum(int(r["total"]) for r in paid_order_rows)
        paid_order_cost = 0
        for order_row in paid_order_rows:
            try:
                paid_order_cost += sum(int(i.get("unit_cost", 0)) * int(i.get("quantity", 0)) for i in json.loads(order_row["items_json"]))
            except Exception:
                pass
        expense_sum = db.execute("SELECT COALESCE(SUM(amount),0) s FROM expenses").fetchone()["s"]
        low_stock = db.execute("SELECT COUNT(*) c FROM products WHERE active=1 AND stock<=3").fetchone()["c"]
    revenue = int(sales_sum) + int(paid_orders)
    costs = int(sales_cost) + int(paid_order_cost)
    return {"products": products, "customers": customers, "repairs_open": repairs, "orders_open": orders, "revenue": revenue, "expenses": int(expense_sum), "costs": costs, "difference": revenue - costs - int(expense_sum), "low_stock": low_stock}


@app.get("/api/admin/products")
def admin_products(request: Request):
    require_admin(request)
    with db_conn() as db:
        rows = db.execute("SELECT * FROM products WHERE active=1 ORDER BY id DESC").fetchall()
    return row_dicts(rows)


@app.post("/api/admin/products")
def save_product(body: ProductBody, request: Request):
    require_admin(request)
    with db_conn() as db:
        if body.id:
            exists = db.execute("SELECT id FROM products WHERE id=?", (body.id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="کالا پیدا نشد.")
            db.execute("UPDATE products SET name=?,category=?,description=?,price=?,cost_price=?,stock=?,image_url=? WHERE id=?", (body.name, body.category, body.description, body.price, body.cost_price, body.stock, body.image_url, body.id))
            product_id = body.id
        else:
            cur = db.execute("INSERT INTO products(name,category,description,price,cost_price,stock,image_url,created_at) VALUES(?,?,?,?,?,?,?,?)", (body.name, body.category, body.description, body.price, body.cost_price, body.stock, body.image_url, now_text()))
            product_id = cur.lastrowid
    return {"ok": True, "id": product_id}


@app.delete("/api/admin/products/{product_id}")
def delete_product(product_id: int, request: Request):
    require_admin(request)
    with db_conn() as db:
        db.execute("UPDATE products SET active=0 WHERE id=?", (product_id,))
    return {"ok": True}


@app.get("/api/admin/customers")
def admin_customers(request: Request):
    require_admin(request)
    with db_conn() as db:
        rows = db.execute("SELECT * FROM customers ORDER BY id DESC").fetchall()
        result = []
        for row in rows:
            customer = dict(row)
            customer.pop("password_hash", None)
            activity = customer_activity(db, int(row["id"]))
            customer["purchases_count"] = activity["purchases"]
            customer["repairs_count"] = activity["repairs"]
            result.append(customer)
    return result


@app.get("/api/admin/loyalty")
def admin_loyalty(request: Request):
    require_admin(request)
    with db_conn() as db:
        return {"tiers": get_loyalty_tiers(db)}


@app.put("/api/admin/loyalty")
def save_loyalty(body: LoyaltyTiersBody, request: Request):
    require_admin(request)
    if len(body.tiers) < 2 or len(body.tiers) > 10:
        raise HTTPException(status_code=400, detail="تعداد سطح‌ها باید بین ۲ تا ۱۰ باشد.")
    cleaned = []
    names = set()
    for index, tier in enumerate(body.tiers):
        name = str(tier.get("name", "")).strip()[:40]
        if not name or name in names:
            raise HTTPException(status_code=400, detail="نام سطح‌ها باید خالی نباشد و تکراری نباشد.")
        names.add(name)
        purchases = max(0, min(1000000, int(tier.get("min_purchases", 0))))
        repairs_count = max(0, min(1000000, int(tier.get("min_repairs", 0))))
        discount = max(0, min(100, int(tier.get("discount_percent", 0))))
        value = max(0, min(100000000000, int(tier.get("reward_value", 0))))
        cleaned.append({"level": index, "name": name, "min_purchases": purchases, "min_repairs": repairs_count, "discount_percent": discount, "reward_title": str(tier.get("reward_title", "")).strip()[:120], "reward_value": value})
    if cleaned[0]["min_purchases"] != 0 or cleaned[0]["min_repairs"] != 0:
        raise HTTPException(status_code=400, detail="سطح اول باید از صفر خرید و صفر تعمیر شروع شود.")
    with db_conn() as db:
        db.execute("INSERT INTO app_settings(setting_key,setting_value) VALUES('loyalty_tiers',?) ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value", (json.dumps(cleaned, ensure_ascii=False),))
        customer_ids = [int(r["id"]) for r in db.execute("SELECT id FROM customers").fetchall()]
        for cid in customer_ids:
            sync_customer_loyalty(db, cid)
    return {"ok": True, "tiers": cleaned}


@app.post("/api/admin/customers")
def save_customer(body: CustomerBody, request: Request):
    require_admin(request)
    with db_conn() as db:
        db.execute(
            "INSERT INTO customers(name,phone,city,address,postal_code,marketing_consent,notes,created_at) VALUES(?,?,?,?,?,?,?,?) "
            "ON CONFLICT(phone) DO UPDATE SET name=excluded.name,city=excluded.city,address=excluded.address,postal_code=excluded.postal_code,marketing_consent=excluded.marketing_consent,notes=excluded.notes",
            (body.name, body.phone.strip(), body.city, body.address, body.postal_code, int(body.marketing_consent), body.notes, now_text()),
        )
    return {"ok": True}


@app.get("/api/admin/repairs")
def admin_repairs(request: Request):
    require_admin(request)
    with db_conn() as db:
        rows = db.execute("SELECT * FROM repairs ORDER BY id DESC").fetchall()
    return row_dicts(rows)


@app.post("/api/admin/repairs")
def save_repair(body: RepairBody, request: Request):
    require_admin(request)
    with db_conn() as db:
        customer_id = customer_upsert(db, body.customer_name, body.customer_phone)
        db.execute("INSERT INTO repairs(customer_id,customer_name,customer_phone,phone_model,issue,work_done,part,amount,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)", (customer_id, body.customer_name, body.customer_phone, body.phone_model, body.issue, body.work_done, body.part, body.amount, body.status, now_text()))
        if customer_id and body.status == "تحویل‌شده":
            sync_customer_loyalty(db, customer_id)
        # یک پیش‌نویس پیامک فقط برای مشتریانی ساخته می‌شود که رضایت داده‌اند؛ ارسال خودکار انجام نمی‌شود.
        customer = db.execute("SELECT marketing_consent FROM customers WHERE id=?", (customer_id,)).fetchone() if customer_id else None
        repair_text = (body.part + " " + body.work_done + " " + body.issue).lower()
        lcd_related = any(word in repair_text for word in ["ال سی دی", "ال‌سی‌دی", "lcd", "نمایشگر"])
        if customer and customer["marketing_consent"] and lcd_related:
            msg = "مشتری گرامی، از انتخاب مهرگان تل سپاسگزاریم. در مراجعه بعدی، یک عدد گلس به‌عنوان هدیه تقدیم شما می‌شود. برای لغو پیامک‌های تبلیغاتی، درخواست خود را به فروشگاه اعلام کنید."
            db.execute("INSERT INTO sms_outbox(customer_id,customer_name,customer_phone,message,reason,created_at) VALUES(?,?,?,?,?,?)", (customer_id, body.customer_name, body.customer_phone, msg, "پیشنهاد پس از تعمیر ال‌سی‌دی", now_text()))
    return {"ok": True, "sms_draft_created": bool(customer and customer["marketing_consent"] and lcd_related)}


@app.patch("/api/admin/repairs/{repair_id}")
def update_repair(repair_id: int, body: RepairUpdateBody, request: Request):
    require_admin(request)
    allowed = {"دریافت‌شده", "در حال تعمیر", "آماده تحویل", "تحویل‌شده", "لغوشده"}
    if body.status not in allowed:
        raise HTTPException(status_code=400, detail="وضعیت تعمیر معتبر نیست.")
    with db_conn() as db:
        repair = db.execute("SELECT customer_id FROM repairs WHERE id=?", (repair_id,)).fetchone()
        cur = db.execute("UPDATE repairs SET status=? WHERE id=?", (body.status, repair_id))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="تعمیر پیدا نشد.")
        if repair and repair["customer_id"]:
            sync_customer_loyalty(db, int(repair["customer_id"]))
    return {"ok": True}


@app.get("/api/admin/sales")
def admin_sales(request: Request):
    require_admin(request)
    with db_conn() as db:
        rows = db.execute("SELECT * FROM sales ORDER BY id DESC LIMIT 200").fetchall()
    return row_dicts(rows)


@app.post("/api/admin/sales")
def save_sale(body: SaleBody, request: Request):
    require_admin(request)
    with db_conn() as db:
        product = db.execute("SELECT * FROM products WHERE id=? AND active=1", (body.product_id,)).fetchone()
        if not product:
            raise HTTPException(status_code=404, detail="کالا پیدا نشد.")
        if product["stock"] < body.quantity:
            raise HTTPException(status_code=400, detail="موجودی کالا کافی نیست.")
        base_total = int(product["price"]) * body.quantity
        cost = int(product["cost_price"]) * body.quantity
        customer_id = customer_upsert(db, body.customer_name, body.customer_phone)
        loyalty_discount = 0
        reward_discount = 0
        reward_id = None
        if customer_id:
            sync_customer_loyalty(db, customer_id)
            customer = db.execute("SELECT loyalty_tier FROM customers WHERE id=?", (customer_id,)).fetchone()
            tiers = get_loyalty_tiers(db)
            tier = next((t for t in tiers if t.get("name") == customer["loyalty_tier"]), {})
            loyalty_discount = base_total * max(0, min(100, int(tier.get("discount_percent", 0)))) // 100
            reward = db.execute("SELECT * FROM customer_rewards WHERE customer_id=? AND status='اعتبار تخفیف آماده استفاده' AND selection='discount' ORDER BY id LIMIT 1", (customer_id,)).fetchone()
            if reward:
                reward_discount = min(max(0, base_total - loyalty_discount), int(reward["reward_value"]))
                if reward_discount:
                    reward_id = int(reward["id"])
        total = max(0, base_total - loyalty_discount - reward_discount)
        item = [{"product_id": product["id"], "name": product["name"], "quantity": body.quantity, "unit_price": int(product["price"]), "line_total": base_total}]
        db.execute("INSERT INTO sales(customer_id,customer_name,customer_phone,items_json,total,cost_total,note,created_at,loyalty_discount,reward_discount,reward_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)", (customer_id, body.customer_name, body.customer_phone, json.dumps(item, ensure_ascii=False), total, cost, body.note, now_text(), loyalty_discount, reward_discount, reward_id))
        db.execute("UPDATE products SET stock=stock-? WHERE id=?", (body.quantity, body.product_id))
        if reward_id:
            db.execute("UPDATE customer_rewards SET status='استفاده‌شده',used_at=? WHERE id=?", (now_text(), reward_id))
        if customer_id:
            sync_customer_loyalty(db, customer_id)
    return {"ok": True, "total": total, "loyalty_discount": loyalty_discount, "reward_discount": reward_discount}


@app.get("/api/admin/expenses")
def admin_expenses(request: Request):
    require_admin(request)
    with db_conn() as db:
        rows = db.execute("SELECT * FROM expenses ORDER BY id DESC LIMIT 200").fetchall()
    return row_dicts(rows)


@app.post("/api/admin/expenses")
def save_expense(body: ExpenseBody, request: Request):
    require_admin(request)
    with db_conn() as db:
        db.execute("INSERT INTO expenses(title,category,amount,note,created_at) VALUES(?,?,?,?,?)", (body.title, body.category, body.amount, body.note, now_text()))
    return {"ok": True}


@app.get("/api/admin/orders")
def admin_orders(request: Request):
    require_admin(request)
    with db_conn() as db:
        rows = db.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 300").fetchall()
    result = []
    for row in rows:
        item = dict(row)
        try:
            item["items"] = json.loads(item.pop("items_json"))
        except Exception:
            item["items"] = []
            item.pop("items_json", None)
        result.append(item)
    return result


@app.patch("/api/admin/orders/{order_id}")
def update_order(order_id: int, body: OrderUpdateBody, request: Request):
    require_admin(request)
    allowed_status = {"ثبت‌شده؛ پرداخت هنگام تحویل", "در انتظار پرداخت", "در حال آماده‌سازی", "تحویل به پست", "تحویل‌شده", "لغوشده"}
    allowed_payment = {"در انتظار اتصال درگاه", "پرداخت هنگام تحویل", "پرداخت‌شده", "ناموفق", "عودت‌شده"}
    with db_conn() as db:
        order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="سفارش پیدا نشد.")
        new_status = body.status if body.status is not None else order["status"]
        new_payment = body.payment_status if body.payment_status is not None else order["payment_status"]
        if new_status not in allowed_status or new_payment not in allowed_payment:
            raise HTTPException(status_code=400, detail="وضعیت انتخاب‌شده معتبر نیست.")
        stock_released = int(order["stock_released"])
        if new_status == "لغوشده" and order["status"] != "لغوشده":
            if not stock_released:
                for item in json.loads(order["items_json"]):
                    db.execute("UPDATE products SET stock=stock+? WHERE id=?", (int(item["quantity"]), int(item["product_id"])))
                stock_released = 1
            if order["reward_id"] and int(order["reward_discount"] or 0) > 0:
                db.execute("UPDATE customer_rewards SET status='اعتبار تخفیف آماده استفاده',used_at='' WHERE id=? AND status='استفاده‌شده'", (order["reward_id"],))
        elif order["status"] == "لغوشده" and new_status != "لغوشده":
            # هنگام بازگرداندن سفارش لغوشده، موجودی و اعتبار قبلی دوباره رزرو می‌شوند.
            for item in json.loads(order["items_json"]):
                product = db.execute("SELECT stock FROM products WHERE id=?", (int(item["product_id"]),)).fetchone()
                qty = int(item["quantity"])
                if not product or int(product["stock"]) < qty:
                    raise HTTPException(status_code=400, detail="موجودی کافی برای فعال‌سازی دوباره سفارش وجود ندارد.")
            for item in json.loads(order["items_json"]):
                db.execute("UPDATE products SET stock=stock-? WHERE id=?", (int(item["quantity"]), int(item["product_id"])))
            stock_released = 0
            if order["reward_id"] and int(order["reward_discount"] or 0) > 0:
                reward = db.execute("SELECT status FROM customer_rewards WHERE id=?", (order["reward_id"],)).fetchone()
                if not reward or reward["status"] != "اعتبار تخفیف آماده استفاده":
                    raise HTTPException(status_code=400, detail="اعتبار تخفیف این سفارش قبلاً در خرید دیگری مصرف شده است.")
                db.execute("UPDATE customer_rewards SET status='استفاده‌شده',used_at=? WHERE id=?", (now_text(), order["reward_id"]))
        new_shipping = body.shipping if body.shipping is not None else int(order["shipping"])
        loyalty_discount = int(order["loyalty_discount"] or 0)
        reward_discount = int(order["reward_discount"] or 0)
        new_total = max(0, int(order["subtotal"]) - loyalty_discount - reward_discount + int(new_shipping))
        db.execute("UPDATE orders SET status=?,payment_status=?,tracking_code=?,shipping=?,total=?,stock_released=? WHERE id=?", (new_status, new_payment, body.tracking_code if body.tracking_code is not None else order["tracking_code"], new_shipping, new_total, stock_released, order_id))
        if order["customer_id"]:
            sync_customer_loyalty(db, int(order["customer_id"]))
    return {"ok": True}


@app.get("/api/admin/sms")
def admin_sms(request: Request):
    require_admin(request)
    with db_conn() as db:
        rows = db.execute("SELECT * FROM sms_outbox ORDER BY id DESC LIMIT 200").fetchall()
    return row_dicts(rows)


@app.get("/api/admin/export")
def export_data(request: Request):
    require_admin(request)
    data = {}
    with db_conn() as db:
        for table in ["products", "customers", "repairs", "sales", "expenses", "orders", "sms_outbox", "customer_rewards", "app_settings"]:
            data[table] = row_dicts(db.execute(f"SELECT * FROM {table}").fetchall())
        for customer in data.get("customers", []):
            customer.pop("password_hash", None)
    data["exported_at"] = now_text()
    return data
