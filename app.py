
import os
import json
import uuid
import time
import sqlite3
from datetime import datetime

from flask import (Flask, abort, jsonify, redirect, render_template,
                   request, session, url_for)
from PIL import Image

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# На Netrun данные живут в /data и не теряются при обновлениях.
DATA_DIR = "/data" if os.path.isdir("/data") else os.path.join(BASE_DIR, "instance")
IMG_DIR = os.path.join(BASE_DIR, "static", "images")
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(IMG_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "menu.db")

TAGS = {"О": "острое", "В": "вегетарианское", "БГ": "без глютена"}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
app.secret_key = os.environ.get("SECRET_KEY", "smeni-menyu-etot-sekret")


def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS sections(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            pos INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS dishes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            price INTEGER NOT NULL DEFAULT 0,
            weight TEXT DEFAULT '',
            tags TEXT DEFAULT '',
            image TEXT DEFAULT '',
            visible INTEGER NOT NULL DEFAULT 1,
            pos INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created TEXT NOT NULL,
            table_name TEXT DEFAULT '',
            customer TEXT DEFAULT '',
            comment TEXT DEFAULT '',
            items TEXT NOT NULL,
            total INTEGER NOT NULL DEFAULT 0,
            accepted INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS calls(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created TEXT NOT NULL,
            table_name TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS settings(
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """)
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('password', 'admin123')")
        if con.execute("SELECT COUNT(*) FROM sections").fetchone()[0] == 0:
            seed = [
                ("Салаты", [
                    ("Цезарь с курицей", "Курица гриль, салат романо, пармезан, гренки, соус цезарь", 450, "220 г", ""),
                    ("Греческий", "Огурцы, томаты, болгарский перец, фета, маслины, оливковое масло", 390, "240 г", "В"),
                ]),
                ("Супы", [
                    ("Том ям с креветками", "Кокосовое молоко, креветки, лайм, галангал, шампиньоны", 520, "300 мл", "О"),
                    ("Крем-суп из тыквы", "Тыква, сливки, тыквенные семечки", 320, "300 мл", "В"),
                ]),
                ("Горячее", [
                    ("Стейк из лосося", "Соус из белого вина, овощи гриль, лимон", 890, "180 г", "БГ"),
                    ("Паста карбонара", "Спагетти, панчетта, сливки, пармезан, желток", 540, "280 г", ""),
                    ("Плов с бараниной", "Рис девзира, баранина, морковь, зира, чеснок", 590, "320 г", ""),
                ]),
                ("Гриль", [
                    ("Шашлык из свиной шейки", "Маринад из лука и специй, лаваш, соус томатный", 560, "250 г", ""),
                    ("Овощи гриль", "Цукини, баклажан, перец, черри, бальзамик", 350, "260 г", "В"),
                ]),
                ("Десерты", [
                    ("Чизкейк Нью-Йорк", "Классический чизкейк с ягодным соусом", 350, "140 г", ""),
                    ("Медовик", "Тонкие коржи, крем на сметане, грецкий орех", 290, "150 г", ""),
                ]),
                ("Напитки", [
                    ("Лимонад домашний", "Лайм, мята, газированная вода", 220, "400 мл", "В"),
                    ("Фреш апельсиновый", "Свежевыжатый", 280, "300 мл", "В"),
                    ("Капучино", "Двойной эспрессо и молочная пена", 190, "250 мл", ""),
                ]),
            ]
            for i, (sname, dishes) in enumerate(seed):
                con.execute("INSERT INTO sections(name, pos) VALUES (?, ?)", (sname, i))
                sid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
                for j, (name, desc, price, weight, tags) in enumerate(dishes):
                    con.execute(
                        "INSERT INTO dishes(section_id, name, description, price, weight, tags, pos) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (sid, name, desc, price, weight, tags, j))


def is_admin():
    return session.get("admin") is True


def save_image(file):
    if not file or not file.filename:
        return ""
    try:
        img = Image.open(file.stream).convert("RGB")
        img.thumbnail((1200, 1200))
        name = str(int(time.time())) + "_" + uuid.uuid4().hex[:6] + ".jpg"
        img.save(os.path.join(IMG_DIR, name), "JPEG", quality=85)
        return name
    except Exception:
        return ""


# ---------------- Гостевая часть ----------------

@app.route("/")
def index():
    with db() as con:
        secs = con.execute("SELECT * FROM sections ORDER BY pos, id").fetchall()
        dishes = con.execute("SELECT * FROM dishes WHERE visible=1 ORDER BY pos, id").fetchall()
    grouped = []
    for s in secs:
        items = [d for d in dishes if d["section_id"] == s["id"]]
        if items:
            grouped.append({"id": s["id"], "name": s["name"], "dishes": items})
    return render_template("index.html", sections=grouped, tagmap=TAGS)


@app.route("/order", methods=["POST"])
def make_order():
    data = request.get_json(silent=True) or {}
    raw = data.get("items") or []
    if not isinstance(raw, list) or not raw:
        return jsonify(ok=False), 400
    cleaned, total = [], 0
    with db() as con:
        for it in raw:
            try:
                did = int(it.get("id"))
                qty = max(1, min(20, int(it.get("qty", 1))))
            except Exception:
                continue
            row = con.execute("SELECT name, price FROM dishes WHERE id=? AND visible=1", (did,)).fetchone()
            if not row:
                continue
            cleaned.append({"id": did, "name": row["name"], "price": row["price"], "qty": qty})
            total += row["price"] * qty
        if not cleaned:
            return jsonify(ok=False), 400
        con.execute(
            "INSERT INTO orders(created, table_name, customer, comment, items, total) VALUES (?, ?, ?, ?, ?, ?)",
            (datetime.now().strftime("%d.%m.%Y %H:%M"),
             str(data.get("table", ""))[:50],
             str(data.get("name", ""))[:100],
             str(data.get("comment", ""))[:500],
             json.dumps(cleaned, ensure_ascii=False), total))
        oid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    return jsonify(ok=True, order_id=oid)


@app.route("/call-waiter", methods=["POST"])
def call_waiter():
    data = request.get_json(silent=True) or {}
    with db() as con:
        con.execute("INSERT INTO calls(created, table_name) VALUES (?, ?)",
                    (datetime.now().strftime("%d.%m.%Y %H:%M"), str(data.get("table", ""))[:50]))
    return jsonify(ok=True)


# ---------------- Админка ----------------

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        pw = request.form.get("password", "")
        with db() as con:
            real = con.execute("SELECT value FROM settings WHERE key='password'").fetchone()[0]
        if pw == real:
            session["admin"] = True
            return redirect(url_for("admin"))
        return redirect(url_for("admin", wrong=1))
    if not is_admin():
        return render_template("login.html", wrong=request.args.get("wrong") == "1")
    with db() as con:
        secs = con.execute("SELECT * FROM sections ORDER BY pos, id").fetchall()
        dishes = con.execute("SELECT * FROM dishes ORDER BY section_id, pos, id").fetchall()
        calls = con.execute("SELECT * FROM calls ORDER BY id DESC LIMIT 30").fetchall()
        orders = con.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 100").fetchall()
    orders_view = []
    for o in orders:
        d = dict(o)
        try:
            d["items_list"] = json.loads(d["items"])
        except Exception:
            d["items_list"] = []
        orders_view.append(d)
    groups = [{"section": s, "dishes": [d for d in dishes if d["section_id"] == s["id"]]} for s in secs]
    return render_template("admin.html", groups=groups, orders=orders_view, calls=calls)


@app.route("/admin/logout")
def logout():
    session.pop("admin", None)
    return redirect(url_for("admin"))


@app.route("/admin/password", methods=["POST"])
def change_password():
    if not is_admin():
        abort(403)
    new = (request.form.get("password") or "").strip()
    if len(new) >= 5:
        with db() as con:
            con.execute("UPDATE settings SET value=? WHERE key='password'", (new,))
    return redirect(url_for("admin"))


@app.route("/admin/section/add", methods=["POST"])
def section_add():
    if not is_admin():
        abort(403)
    name = (request.form.get("name") or "").strip()[:60]
    if name:
        with db() as con:
            pos = con.execute("SELECT COALESCE(MAX(pos), -1) + 1 FROM sections").fetchone()[0]
            con.execute("INSERT INTO sections(name, pos) VALUES (?, ?)", (name, pos))
    return redirect(url_for("admin"))


@app.route("/admin/section/rename/<int:sid>", methods=["POST"])
def section_rename(sid):
    if not is_admin():
        abort(403)
    name = (request.form.get("name") or "").strip()[:60]
    if name:
        with db() as con:
            con.execute("UPDATE sections SET name=? WHERE id=?", (name, sid))
    return redirect(url_for("admin"))


@app.route("/admin/section/delete/<int:sid>", methods=["POST"])
def section_delete(sid):
    if not is_admin():
        abort(403)
    with db() as con:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("DELETE FROM sections WHERE id=?", (sid,))
    return redirect(url_for("admin"))


@app.route("/admin/section/move/<int:sid>/<direction>", methods=["POST"])
def section_move(sid, direction):
    if not is_admin():
        abort(403)
    with db() as con:
        ids = [r["id"] for r in con.execute("SELECT id FROM sections ORDER BY pos, id")]
        if sid in ids:
            i = ids.index(sid)
            j = i - 1 if direction == "up" else i + 1
            if 0 <= j < len(ids):
                ids[i], ids[j] = ids[j], ids[i]
                for k, id_ in enumerate(ids):
                    con.execute("UPDATE sections SET pos=? WHERE id=?", (k, id_))
    return redirect(url_for("admin"))


@app.route("/admin/dish/add", methods=["POST"])
def dish_add():
    if not is_admin():
        abort(403)
    f = request.form
    try:
        sid = int(f.get("section_id", 0))
        price = max(0, int(f.get("price") or 0))
    except Exception:
        abort(400)
    name = (f.get("name") or "").strip()[:120]
    if not name:
        return redirect(url_for("admin"))
    tags = ",".join(t.strip().upper() for t in (f.get("tags") or "").split(",") if t.strip())
    with db() as con:
        pos = con.execute("SELECT COALESCE(MAX(pos), -1) + 1 FROM dishes WHERE section_id=?", (sid,)).fetchone()[0]
        con.execute(
            "INSERT INTO dishes(section_id, name, description, price, weight, tags, image, pos) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (sid, name, (f.get("description") or "").strip()[:500], price,
             (f.get("weight") or "").strip()[:30], tags, save_image(request.files.get("image")), pos))
    return redirect(url_for("admin"))


@app.route("/admin/dish/edit/<int:did>", methods=["GET", "POST"])
def dish_edit(did):
    if not is_admin():
        abort(403)
    with db() as con:
        dish = con.execute("SELECT * FROM dishes WHERE id=?", (did,)).fetchone()
        if not dish:
            abort(404)
        if request.method == "POST":
            f = request.form
            try:
                price = max(0, int(f.get("price") or 0))
            except Exception:
                price = dish["price"]
            tags = ",".join(t.strip().upper() for t in (f.get("tags") or "").split(",") if t.strip())
            image = dish["image"]
            if f.get("remove_image") and image:
                try:
                    os.remove(os.path.join(IMG_DIR, image))
                except OSError:
                    pass
                image = ""
            if request.files.get("image") and request.files["image"].filename:
                new_img = save_image(request.files.get("image"))
                if new_img:
                    if image:
                        try:
                            os.remove(os.path.join(IMG_DIR, image))
                        except OSError:
                            pass
                    image = new_img
            con.execute(
                "UPDATE dishes SET section_id=?, name=?, description=?, price=?, weight=?, tags=?, image=?, visible=? WHERE id=?",
                (int(f.get("section_id", dish["section_id"])),
                 (f.get("name") or "").strip()[:120],
                 (f.get("description") or "").strip()[:500],
                 price, (f.get("weight") or "").strip()[:30], tags, image,
                 1 if f.get("visible") else 0, did))
            return redirect(url_for("admin"))
        sections = con.execute("SELECT * FROM sections ORDER BY pos, id").fetchall()
    return render_template("dish_edit.html", dish=dish, sections=sections)


@app.route("/admin/dish/delete/<int:did>", methods=["POST"])
def dish_delete(did):
    if not is_admin():
        abort(403)
    with db() as con:
        row = con.execute("SELECT image FROM dishes WHERE id=?", (did,)).fetchone()
        if row and row["image"]:
            try:
                os.remove(os.path.join(IMG_DIR, row["image"]))
            except OSError:
                pass
        con.execute("DELETE FROM dishes WHERE id=?", (did,))
    return redirect(url_for("admin"))


@app.route("/admin/dish/toggle/<int:did>", methods=["POST"])
def dish_toggle(did):
    if not is_admin():
        abort(403)
    with db() as con:
        con.execute("UPDATE dishes SET visible = 1 - visible WHERE id=?", (did,))
    return redirect(url_for("admin"))


@app.route("/admin/dish/move/<int:did>/<direction>", methods=["POST"])
def dish_move(did, direction):
    if not is_admin():
        abort(403)
    with db() as con:
        row = con.execute("SELECT section_id FROM dishes WHERE id=?", (did,)).fetchone()
        if row:
            ids = [r["id"] for r in con.execute(
                "SELECT id FROM dishes WHERE section_id=? ORDER BY pos, id", (row["section_id"],))]
            if did in ids:
                i = ids.index(did)
                j = i - 1 if direction == "up" else i + 1
                if 0 <= j < len(ids):
                    ids[i], ids[j] = ids[j], ids[i]
                    for k, id_ in enumerate(ids):
                        con.execute("UPDATE dishes SET pos=? WHERE id=?", (k, id_))
    return redirect(url_for("admin"))


@app.route("/admin/orders/accept/<int:oid>", methods=["POST"])
def accept_order(oid):
    if not is_admin():
        abort(403)
    with db() as con:
        con.execute("UPDATE orders SET accepted=1 WHERE id=?", (oid,))
    return redirect(url_for("admin"))


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
