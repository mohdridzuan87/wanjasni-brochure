#!/usr/bin/env python3
"""E-brochure Toyota Malaysia untuk wanjasni.my/brochure.

Baca senarai brochure rasmi (window.data_model_brochures di laman model-brochures Toyota Malaysia),
kumpulkan varian ikut model, tukar setiap PDF UNIK kepada gambar muka surat (PDF yang dikongsi beberapa
varian/model hanya disimpan sekali), dan tulis data.js. Model yang Toyota buang turut dibuang (gambar dipadam).
Dijalankan oleh GitHub Actions pada 1-4hb, 7, 15, 22 dan 28hb (brochure.yml). Perlu: pip install pymupdf pillow
Jika laman gagal dibaca atau terlalu sedikit model, skrip berhenti dan data lama dikekalkan."""
import datetime, hashlib, io, json, re, sys, urllib.parse, urllib.request
from pathlib import Path
import pymupdf
from PIL import Image

pymupdf.TOOLS.mupdf_display_errors(False)
ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "img"
DATA = ROOT / "data.js"
SITE = "https://www.toyota.com.my"
PAGE = SITE + "/en/price-and-model-tools/model-brochures.html"
UA = {"User-Agent": "Mozilla/5.0 (wanjasni toyota site updater)"}
RENDER_V = 1            # naikkan jika tetapan gambar berubah (jana semula semua)
LONG_SIDE, QUALITY = 1600, 58   # ±75 KB setiap muka surat; semua brochure ±28 MB
THUMB_W = 480
SIDE_W = 600
MIN_MODELS = 10
ORDER = ["vios", "yaris", "yaris-cross", "corolla", "corolla-cross", "camry", "veloz", "innova-zenix", "fortuner", "hilux", "hiace", "harrier", "bz4x", "urban-cruiser", "alphard", "vellfire", "gr86", "gr-yaris", "gr-corolla"]
SPECIAL = {"SUV": "SUV", "MPV": "MPV", "HEV": "HEV", "BEV": "BEV", "GR": "GR", "SLWB": "SLWB", "BZ4X": "bZ4X", "GR86": "GR86", "S": "S"}
FAMILY_SUFFIX = re.compile(r"\s+(HEV GR SPORT|GR SPORT|HEV|BEV|SLWB)$")
# Satu PDF Toyota untuk beberapa varian yang Toyota tak namakan dalam senarai brochure (Wan 7 Dis 2026):
# pecah jadi butang varian berasingan (semua buka PDF yang sama) supaya pelanggan jumpa brochure Rogue / 2.4.
SPLIT = {"hilux-gr-s-rogue-e-brochure.pdf": [("hilux", ["Hilux GR Sport"]), ("hilux-rogue", ["Hilux Rogue"]),
                                             ("hilux-2-4", ["Hilux 2.4V", "Hilux 2.4E"]), ("hilux-single-cab", ["Hilux Single Cab 2.4"])]}

# Model yang Toyota tak senaraikan di laman model-brochures (Camry, Dis 2026): ambil pautan brochure rasmi daripada
# laman Compare Models Toyota supaya laman brochure tetap lengkap (Wan 7 Dis 2026). Hanya ditambah jika Toyota
# masih tiada model itu di laman brochure. {SERIES: (jenis, [(id varian Compare Models, nama varian)])}
COMPARE = SITE + "/en/price-and-model-tools/compare-models.html"
FROM_COMPARE = {"CAMRY": ("Sedan", [("camry", "CAMRY"), ("camry-2-5-hev", "CAMRY HEV")])}


def fetch(url):
    url = urllib.parse.quote(url, safe=":/()%?=&,.-_~")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


def read_json_var(html, name):
    m = re.search(r"window\.%s\s*=\s*(?=[\[{])" % re.escape(name), html)
    if not m:
        sys.exit("%s tiada (struktur laman berubah?); data lama dikekalkan." % name)
    return json.JSONDecoder().raw_decode(html, m.end())[0]


def nice(s):
    return " ".join(SPECIAL.get(w, w.capitalize() if w.isalpha() else w) for w in s.split())


def norm_series(s):
    s = " ".join(re.sub(r"<[^>]+>", " ", s).split()).upper()
    s = re.sub(r"^(ALL-NEW|NEW)\s+", "", s)
    return s.replace("HYBRID ELECTRIC", "HEV")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def render(page):
    z = LONG_SIDE / max(page.rect.width, page.rect.height)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    buf = io.BytesIO()
    img.save(buf, "WEBP", quality=QUALITY, method=6)
    return buf.getvalue(), img.width, img.height


def load_previous():
    try:
        return json.loads(DATA.read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
    except Exception:
        return {}


def main():
    html = fetch(PAGE).decode("utf-8", "replace")
    data = read_json_var(html, "data_model_brochures")
    # gambar sisi kereta dari menu "Models" Toyota Malaysia (window.data_global_nav_models, ada untuk semua model)
    sides = {}
    def walk(o):
        if isinstance(o, list):
            for x in o: walk(x)
        elif isinstance(o, dict):
            name = o.get("header") or o.get("title") or o.get("label") or o.get("name")
            img = next((v for v in o.values() if isinstance(v, str) and re.search(r"\.(png|webp)$", v, re.I) and re.search(r"explore|navi|thumbnail", v, re.I)), None)
            if name and img:
                sides.setdefault(norm_series(str(name)), img)
            for v in o.values(): walk(v)
    try:
        walk(read_json_var(html, "data_global_nav_models"))
    except SystemExit:
        pass
    tabs = data.get("listContents") or []
    tabs = [t for t in tabs if t.get("id") != "gr"] + [t for t in tabs if t.get("id") == "gr"]  # GR lineup paling akhir
    families, seen = {}, set()
    for tab in tabs:
        for it in tab.get("lists") or []:
            url = ((it.get("pdf") or {}).get("url") or "").strip()
            if not url.lower().endswith(".pdf"):
                continue
            series = norm_series(it.get("series") or "")
            lang = re.search(r"\((English|Bahasa Malaysia)\)", it.get("desc") or "")
            key = (series, url)
            if not series or key in seen:
                continue
            seen.add(key)
            fam = FAMILY_SUFFIX.sub("", series)
            f = families.setdefault(fam, {"id": slug(fam), "name": nice(fam), "type": nice(re.sub(r"<[^>]+>.*", "", it.get("desc") or "").strip()),
                                         "thumb": "", "variants": []})
            if not f["thumb"] or (it.get("img") and series == fam):
                f["thumb"] = it.get("img") or f["thumb"]
            label = nice(series)
            # brochure bahasa lain (cth. Veloz English / Bahasa Malaysia) = varian SAMA, bukan varian baru
            same = next((x for x in f["variants"] if label in x["names"]), None)
            if same and lang:
                same["langs"].append({"lang": lang.group(1), "pdf": url})
                continue
            v = next((x for x in f["variants"] if x["pdf"] == url), None)  # varian yang berkongsi brochure digabung
            if v:
                v["names"].append(label)
            else:
                f["variants"].append({"names": [label], "pdf": url, "langs": [{"lang": lang.group(1), "pdf": url}] if lang else []})
    missing = {k: v for k, v in FROM_COMPARE.items() if k not in families}
    if missing:
        try:
            cm = read_json_var(fetch(COMPARE).decode("utf-8", "replace"), "data_model_comparison_models")
            cv = {v.get("id"): v for g in (cm.get("Toyota") or {}).get("models") or [] for v in g.get("variants") or []}
            for fam, (typ, wanted) in missing.items():
                f = {"id": slug(fam), "name": nice(fam), "type": typ, "thumb": "", "variants": []}
                for vid, series in wanted:
                    v = cv.get(vid) or {}
                    url = (((v.get("details") or [{}])[0].get("summary") or {}).get("downloadBrochureLink") or "").strip()
                    if not url.lower().endswith(".pdf"):
                        continue
                    f["thumb"] = f["thumb"] or ((v.get("img") or {}).get("left") or "")
                    same = next((x for x in f["variants"] if x["pdf"] == url), None)
                    if same:
                        same["names"].append(nice(series))
                    else:
                        f["variants"].append({"names": [nice(series)], "pdf": url, "langs": []})
                if f["variants"]:
                    families[fam] = f
                    print("Tambahan daripada Compare Models: %s (%d brochure)" % (f["name"], len(f["variants"])))
        except (Exception, SystemExit) as e:
            print("::warning::Compare Models tak dapat dibaca untuk %s (%s)" % (", ".join(missing), e))
    if len(families) < MIN_MODELS:
        sys.exit("Hanya %d model dijumpai (struktur laman berubah?); data lama dikekalkan." % len(families))

    prev = load_previous()
    old = prev.get("docs", {}) if prev.get("renderV") == RENDER_V else {}
    old_by_url = {d["pdf"]: (k, d) for k, d in old.items()}
    IMG.mkdir(parents=True, exist_ok=True)
    docs, changed, failed = {}, [], []
    for url in sorted({p for f in families.values() for v in f["variants"] for p in [v["pdf"]] + [x["pdf"] for x in v["langs"]]}):
        base = slug(url.rsplit("/", 1)[-1][:-4])
        before = old_by_url.get(url)
        try:
            blob = fetch(SITE + url)
            if blob[:4] != b"%PDF":
                raise ValueError("bukan PDF")
            sha = hashlib.sha256(blob).hexdigest()[:10]
            doc_id = "%s-%s" % (base, sha[:6])
            if before and before[1]["sha"] == sha and all((IMG / p["img"].split("/", 1)[1]).exists() for p in before[1]["pages"]):
                docs[before[0]] = before[1]
                continue
            pdf = pymupdf.open(stream=blob, filetype="pdf")
            pages = []
            for i, page in enumerate(pdf):
                b, w, h = render(page)
                name = "%s-%02d.webp" % (doc_id, i + 1)
                (IMG / name).write_bytes(b)
                pages.append({"img": "img/" + name, "w": w, "h": h})
            if not pages:
                raise ValueError("PDF kosong")
            docs[doc_id] = {"pdf": url, "sha": sha, "mb": round(len(blob) / 1048576, 1), "pages": pages}
            changed.append(url.rsplit("/", 1)[-1])
        except Exception as e:  # kekalkan versi lama jika ada
            if before:
                docs[before[0]] = before[1]
            failed.append("%s (%s)" % (url.rsplit("/", 1)[-1], e))
    by_url = {d["pdf"]: k for k, d in docs.items()}

    models = []
    for fam, f in families.items():
        variants = []
        for v in f["variants"]:
            if v["pdf"] not in by_url:
                continue
            x = {"id": slug(v["names"][0]), "names": v["names"], "doc": by_url[v["pdf"]]}
            langs = [{"lang": l["lang"], "doc": by_url[l["pdf"]]} for l in v["langs"] if l["pdf"] in by_url]
            if len(langs) > 1:
                x["langs"] = langs  # pilihan bahasa brochure dalam varian yang sama
            split = SPLIT.get(v["pdf"].rsplit("/", 1)[-1].lower())
            if split:
                variants.extend({**x, "id": sid, "names": names} for sid, names in split)
                continue
            variants.append(x)
        if not variants:
            continue
        side = ""
        names = [fam] + [norm_series(n) for v in f["variants"] for n in v["names"]]
        src = next((sides[n] for n in names if n in sides), None) or next((u for n, u in sides.items() if FAMILY_SUFFIX.sub("", n) == fam), None)
        if src:
            try:
                im = Image.open(io.BytesIO(fetch(SITE + src))).convert("RGBA")
                im = im.crop(im.getbbox() or (0, 0, im.width, im.height))
                if im.width > SIDE_W:
                    im = im.resize((SIDE_W, round(im.height * SIDE_W / im.width)), Image.LANCZOS)
                side = "img/side-%s.webp" % f["id"]
                im.save(IMG / side.split("/", 1)[1], "WEBP", quality=85, method=6)
            except Exception as e:
                old_m = next((m for m in prev.get("models", []) if m["id"] == f["id"]), None)
                side = old_m.get("side", "") if old_m and (ROOT / (old_m.get("side") or "x")).exists() else ""
                failed.append("side %s (%s)" % (f["name"], e))
        else:
            failed.append("side %s (tiada dalam menu Models)" % f["name"])
        thumb = ""
        if f["thumb"]:
            try:
                im = Image.open(io.BytesIO(fetch(SITE + f["thumb"]))).convert("RGB")
                im = im.resize((THUMB_W, round(im.height * THUMB_W / im.width)), Image.LANCZOS)
                thumb = "img/thumb-%s.webp" % f["id"]
                im.save(IMG / thumb.split("/", 1)[1], "WEBP", quality=72, method=6)
            except Exception as e:
                old_m = next((m for m in prev.get("models", []) if m["id"] == f["id"]), None)
                thumb = old_m["thumb"] if old_m and (ROOT / old_m.get("thumb", "x")).exists() else ""
                failed.append("thumb %s (%s)" % (f["name"], e))
        models.append({"id": f["id"], "name": f["name"], "type": f["type"], "side": side, "thumb": thumb, "variants": variants})
    models.sort(key=lambda m: ORDER.index(m["id"]) if m["id"] in ORDER else len(ORDER))  # model baru di hujung
    if len(models) < MIN_MODELS:
        sys.exit("Terlalu banyak brochure gagal (%d model); data lama dikekalkan." % len(models))

    used_docs = {v["doc"] for m in models for v in m["variants"]} | {l["doc"] for m in models for v in m["variants"] for l in v.get("langs", [])}
    docs = {k: d for k, d in docs.items() if k in used_docs}
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date().isoformat()
    out = {"renderV": RENDER_V, "checkedAt": now, "source": PAGE, "models": models, "docs": docs}
    DATA.write_text("// Dijana oleh scripts/brochure.py — jangan sunting tangan\nwindow.BROCHURES = " +
                    json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8", newline="\n")
    keep = {p["img"].split("/", 1)[1] for d in docs.values() for p in d["pages"]} | {m[k].split("/", 1)[1] for m in models for k in ("thumb", "side") if m.get(k)}
    for f in IMG.glob("*.webp"):
        if f.name not in keep:
            f.unlink()  # model/brochure yang Toyota buang
    total = sum(f.stat().st_size for f in IMG.glob("*.webp")) / 1048576
    print("Brochure: %d model, %d brochure unik, %d muka surat, %.1f MB, dikemas kini: %s" % (
        len(models), len(docs), sum(len(d["pages"]) for d in docs.values()), total, ", ".join(changed) or "tiada"))
    if failed:
        print("::warning::Gagal (versi lama dikekalkan jika ada): " + "; ".join(failed))
    for m in models:
        print("  %-16s %-14s %s" % (m["name"], m["type"], " | ".join(" + ".join(v["names"]) + " -> " + (" / ".join(l["lang"] + ":" + l["doc"] for l in v["langs"]) if v.get("langs") else v["doc"]) for v in m["variants"])))


if __name__ == "__main__":
    main()
