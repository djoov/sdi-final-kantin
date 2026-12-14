"""Fitur bisnis kantin: lihat menu, buat pesanan, tandai siap, ringkasan.

Aturan bisnis:
- nama pemesan 1-40 karakter, jumlah porsi bilangan bulat 1-10;
- menu yang tidak tersedia (habis) tidak dapat dipesan  -> 422;
- status hanya boleh berpindah diproses -> siap, sekali  -> 409 bila diulang;
- total dihitung server dari harga menu x jumlah (tidak dipercaya dari client).
"""
from flask import Blueprint, current_app, flash, g, jsonify, redirect, render_template, request, url_for

from . import db

bp = Blueprint("bisnis", __name__)


class BusinessError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def _int(value, field):
    try:
        if isinstance(value, bool):
            raise ValueError
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise BusinessError(400, field + " harus bilangan bulat")
    return number


def validate_pesanan(data):
    if not isinstance(data, dict):
        raise BusinessError(400, "body harus objek JSON")
    nama = str(data.get("nama_pemesan") or "").strip()
    if not 1 <= len(nama) <= 40:
        raise BusinessError(400, "nama pemesan wajib diisi, maksimal 40 karakter")
    menu_id = _int(data.get("menu_id"), "menu_id")
    jumlah = _int(data.get("jumlah"), "jumlah")
    if not 1 <= jumlah <= 10:
        raise BusinessError(400, "jumlah porsi harus 1 sampai 10")
    return nama, menu_id, jumlah


def parse_status(value):
    """Filter status opsional dari query `?status=`. Kosong/tidak ada = semua status."""
    status = (value or "").strip().lower()
    if not status:
        return None
    if status not in db.STATUS:
        raise BusinessError(400, "status harus salah satu dari: " + ", ".join(db.STATUS))
    return status


def status_aman(value):
    """Filter status untuk redirect: nilai tidak valid diabaikan (tidak jadi 400)."""
    try:
        return parse_status(value)
    except BusinessError:
        return None


def buat_pesanan(data):
    nama, menu_id, jumlah = validate_pesanan(data)
    menu = db.get_menu(menu_id)
    if menu is None:
        raise BusinessError(404, "menu tidak ditemukan")
    if not menu["tersedia"]:
        raise BusinessError(422, "menu '%s' sedang habis" % menu["nama"])
    return db.get_pesanan(db.insert_pesanan(nama, menu, jumlah))


def tandai_siap(pesanan_id):
    pesanan = db.get_pesanan(pesanan_id)
    if pesanan is None:
        raise BusinessError(404, "pesanan tidak ditemukan")
    if db.mark_siap(pesanan_id) == 0:
        raise BusinessError(409, "pesanan #%d sudah berstatus siap" % pesanan_id)
    return db.get_pesanan(pesanan_id)


def _json(body, status=200):
    return jsonify({**body, "request_id": g.request_id}), status


# ---------- API JSON ----------

@bp.errorhandler(BusinessError)
def _business_error(err):
    if request.path.startswith("/api/"):
        return _json({"error": err.message}, err.status)
    flash(err.message, "error")
    if request.endpoint == "bisnis.form_pesan":
        return render_template("menu.html", menu=db.list_menu(), form=request.form), err.status
    if request.endpoint == "bisnis.halaman_pesanan":
        return render_template("pesanan.html", **_konteks_pesanan(None)), err.status
    if request.endpoint == "bisnis.form_siap":
        return redirect(url_for("bisnis.halaman_pesanan", status=status_aman(request.form.get("status")))), 303
    return redirect(url_for("bisnis.halaman_menu")), 303


@bp.get("/api/menu")
def api_menu():
    return _json({"menu": db.list_menu()})


@bp.get("/api/pesanan")
def api_list_pesanan():
    status = parse_status(request.args.get("status"))
    pesanan = db.list_pesanan(status=status)
    return _json({"pesanan": pesanan, "filter": {"status": status}, "jumlah": len(pesanan)})


@bp.post("/api/pesanan")
def api_buat_pesanan():
    data = request.get_json(silent=True)
    return _json({"pesanan": buat_pesanan(data)}, 201)


@bp.get("/api/pesanan/<int:pesanan_id>")
def api_get_pesanan(pesanan_id):
    pesanan = db.get_pesanan(pesanan_id)
    if pesanan is None:
        raise BusinessError(404, "pesanan tidak ditemukan")
    return _json({"pesanan": pesanan})


@bp.post("/api/pesanan/<int:pesanan_id>/siap")
def api_tandai_siap(pesanan_id):
    return _json({"pesanan": tandai_siap(pesanan_id)})


@bp.get("/api/ringkasan")
def api_ringkasan():
    return _json({"ringkasan": db.ringkasan()})


# ---------- Layar HTML (3 layar inti) ----------

@bp.get("/")
def halaman_menu():
    return render_template("menu.html", menu=db.list_menu(), form={})


@bp.post("/pesan")
def form_pesan():
    pesanan = buat_pesanan(request.form.to_dict())
    flash("Pesanan #%d (%s x%d) dibuat, total %s" % (
        pesanan["id"], pesanan["menu"], pesanan["jumlah"], rupiah(pesanan["total"])), "ok")
    return redirect(url_for("bisnis.halaman_pesanan")), 303


def _konteks_pesanan(status):
    """Variabel templat pesanan.html. UI filter (v1.1.0) cukup memakai status_filter,
    status_options dan jumlah_per_status; tautan filter: url_for('bisnis.halaman_pesanan', status=...)."""
    return {"pesanan": db.list_pesanan(status=status), "status_filter": status,
            "status_options": db.STATUS, "jumlah_per_status": db.jumlah_per_status()}


@bp.get("/pesanan")
def halaman_pesanan():
    return render_template("pesanan.html", **_konteks_pesanan(parse_status(request.args.get("status"))))


@bp.post("/pesanan/<int:pesanan_id>/siap")
def form_siap(pesanan_id):
    tandai_siap(pesanan_id)
    flash("Pesanan #%d ditandai siap" % pesanan_id, "ok")
    return redirect(url_for("bisnis.halaman_pesanan", status=status_aman(request.form.get("status")))), 303


@bp.get("/ringkasan")
def halaman_ringkasan():
    return render_template("ringkasan.html", r=db.ringkasan())


@bp.app_template_filter("rupiah")
def rupiah(value):
    return "Rp" + format(int(value), ",").replace(",", ".")


@bp.app_context_processor
def _inject():
    cfg = current_app.config
    return {"app_env": cfg["APP_ENV"], "app_version": cfg["APP_VERSION"],
            "git_commit": cfg["GIT_COMMIT"][:12], "request_id": g.get("request_id")}
