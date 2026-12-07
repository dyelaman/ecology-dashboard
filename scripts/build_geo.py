#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Свои карты без внешних плиток: границы районов и подложка.

  1. public/districts.geojson — 228 районов из «границы/District_boundaries_RK2.csv», упрощённые (Дуглас — Пекер),
     со свойствами: region (короткое имя региона, как в фильтре gReg), name, name_kz, keys — написания этого района
     в обращениях (appeals_raion.json), сопоставленные внутри региона по схожести.
  2. public/basemap_kz.jpg — подложка: снимок NASA Blue Marble (общественное достояние) в рамке 46,2–87,69° в. д.,
     40,3–55,75° с. ш., перепроецированный в Web Mercator и осветлённый. Внешние сервисы карт не используются,
     поэтому подписи на картах не нужны.

Запуск: /usr/bin/python3 scripts/build_geo.py   (нужны PIL и numpy — есть у системного Python)
"""
import csv, difflib, json, math, os, re, sys
from collections import Counter, defaultdict

csv.field_size_limit(10**9)
ROOT = "/Users/alprasalam/Desktop/проекты/Кейс по экологии"
SRC = f"{ROOT}/границы/District_boundaries_RK2.csv"
SAT = f"{ROOT}/eco-monitor/frontend/src/assets/layers/sat.jpg"
PUB = os.path.join(os.path.dirname(__file__), "..", "public")
BOUNDS = (46.2, 40.3, 87.69, 55.75)          # запад, юг, восток, север — рамка снимка
TOL = 0.004                                   # допуск упрощения, градусы (~400 м)

RULES = [(r"абай", "Абайская"), (r"акмол", "Акмолинская"), (r"актюб", "Актюбинская"), (r"алматинск", "Алматинская обл."),
         (r"атырау", "Атырауская"), (r"восточно", "ВКО"), (r"жамбыл", "Жамбылская"), (r"жет[ыі]су", "Жетысуская"),
         (r"западно", "ЗКО"), (r"караганд", "Карагандинская"), (r"костанай", "Костанайская"), (r"кызылорд", "Кызылординская"),
         (r"манг[иы]ст", "Мангистауская"), (r"павлод", "Павлодарская"), (r"северо", "СКО"), (r"туркестан", "Туркестанская"),
         (r"[уұ]лытау", "Улытауская"), (r"астан", "Астана"), (r"алматы", "Алматы"), (r"шымкент", "Шымкент")]


def reg(s):
    v = (s or "").strip().lower()
    for rx, name in RULES:
        if re.search(rx, v):
            return name
    return ""


def stem(s):
    """Основа названия района без «район», «р.а.», «г.а.», «г.» и окончаний — для сопоставления написаний."""
    v = (s or "").lower().replace("ё", "е")
    v = re.sub(r"\b(район|р\.а\.|г\.а\.|г\.|город|ауданы|қаласы)", " ", v)
    v = re.sub(r"[^a-zа-яәіңғүұқөһ]", "", v)
    v = v.replace("дж", "ж").replace("ы", "и").replace("й", "и")
    return re.sub(r"(ински|ски|цки|ии|и)$", "", v)


def dp(pts, tol):
    """Упрощение ломаной (Дуглас — Пекер), без рекурсии."""
    if len(pts) < 5:
        return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        (x1, y1), (x2, y2) = pts[a], pts[b]
        dx, dy = x2 - x1, y2 - y1; L = dx * dx + dy * dy
        best, bi = -1.0, -1
        for i in range(a + 1, b):
            x, y = pts[i]
            if L == 0:
                d = (x - x1) ** 2 + (y - y1) ** 2
            else:
                t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L))
                d = (x - x1 - t * dx) ** 2 + (y - y1 - t * dy) ** 2
            if d > best:
                best, bi = d, i
        if best > tol * tol:
            keep[bi] = True; stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]


def districts():
    ac = json.load(open(f"{PUB}/data/appeals_compact.json", encoding="utf-8"))
    ra = json.load(open(f"{PUB}/data/appeals_raion.json", encoding="utf-8"))
    w, n, data = ac["w"], ac["n"], ac["data"]
    by_reg = defaultdict(Counter)                       # регион → {написание района в обращениях: число}
    for i in range(n):
        d = ra["districts"][ra["idx"][i]]
        if d:
            by_reg[ac["regions"][data[i * w + 1]]][d] += 1
    feats, used = [], defaultdict(set)
    src = list(csv.DictReader(open(SRC, encoding="utf-8-sig", newline="")))
    for r in src:
        g = json.loads(r["geojson"])["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        out = []
        for poly in polys:
            rings = []
            for ring in poly:
                s = dp([(round(x, 4), round(y, 4)) for x, y, *_ in ring], TOL)
                if len(s) >= 4:
                    rings.append([[x, y] for x, y in s])
            if rings:
                out.append(rings)
        if not out:
            continue
        region = reg(r["NAMEOBL"]); name = r["NAMER"].strip()
        feats.append({"type": "Feature", "properties": {"region": region, "name": name, "name_kz": r["NAMEK"].strip(), "keys": []},
                      "geometry": {"type": "MultiPolygon", "coordinates": out}})
    # сопоставление написаний из обращений с районами файла — внутри региона
    matched = total = 0
    for region, names in by_reg.items():
        cand = [f for f in feats if f["properties"]["region"] == region]
        stems = {id(f): stem(f["properties"]["name"]) for f in cand}
        for nm, cnt in names.items():
            total += cnt
            s = stem(nm); best, bf = 0.0, None
            for f in cand:
                q = 1.0 if stems[id(f)] == s else difflib.SequenceMatcher(None, stems[id(f)], s).ratio()
                if q > best:
                    best, bf = q, f
            if bf is not None and best >= 0.8:
                bf["properties"]["keys"].append(nm); matched += cnt
    json.dump({"type": "FeatureCollection", "features": feats}, open(f"{PUB}/districts.geojson", "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    pts = sum(len(ring) for f in feats for poly in f["geometry"]["coordinates"] for ring in poly)
    print(f"districts.geojson → {os.path.getsize(f'{PUB}/districts.geojson')//1024} KB · районов {len(feats)} · точек {pts:,} · "
          f"без региона {sum(1 for f in feats if not f['properties']['region'])}")
    print(f"обращений с районом {total:,}, привязано к границам {matched:,} ({matched/total*100:.1f} %)")
    print("районов по регионам:", dict(Counter(f["properties"]["region"] for f in feats)))


def basemap():
    import numpy as np
    from PIL import Image, ImageEnhance
    w0, s0, e0, n0 = BOUNDS
    im = Image.open(SAT).convert("RGB"); W, H = im.size
    a = np.asarray(im)
    merc = lambda lat: math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
    yn, ys = merc(n0), merc(s0)
    OW = 2200; OH = round(OW * (yn - ys) / math.radians(e0 - w0))
    lats = [math.degrees(2 * math.atan(math.exp(yn - (yn - ys) * (j + 0.5) / OH)) - math.pi / 2) for j in range(OH)]
    rows = np.clip(np.array([(n0 - la) / (n0 - s0) * H for la in lats]).astype(int), 0, H - 1)
    cols = np.clip((np.arange(OW) + 0.5) / OW * W, 0, W - 1).astype(int)
    out = Image.fromarray(a[rows][:, cols])
    # Естественные цвета снимка, лишь слегка высветленные: рельеф, вода и снег читаются, «тумана» нет.
    out = ImageEnhance.Color(out).enhance(0.9)
    out = ImageEnhance.Brightness(out).enhance(1.25)
    out = ImageEnhance.Contrast(out).enhance(1.08)
    out = Image.blend(out, Image.new("RGB", out.size, (255, 255, 255)), 0.30)
    out.save(f"{PUB}/basemap_kz.jpg", quality=70, optimize=True, progressive=True)
    b = np.asarray(out); edge = np.concatenate([b[0], b[-1], b[:, 0], b[:, -1]]).mean(axis=0)
    print("средний цвет края (фон карты): #%02x%02x%02x" % tuple(int(x) for x in edge))
    print(f"basemap_kz.jpg → {os.path.getsize(f'{PUB}/basemap_kz.jpg')//1024} KB · {OW}×{OH} · рамка {BOUNDS}")


def regions_simplify():
    """Границы 20 регионов: исходник 3,2 МБ (202 тыс. точек) → упрощённый файл для всех карт."""
    src = f"{ROOT}/границы/border_regions_full.geojson"
    g = json.load(open(src, encoding="utf-8"))
    for f in g["features"]:
        geo = f["geometry"]; polys = geo["coordinates"] if geo["type"] == "MultiPolygon" else [geo["coordinates"]]
        out = []
        for poly in polys:
            rings = [[[x, y] for x, y in s] for s in (dp([(round(x, 4), round(y, 4)) for x, y, *_ in ring], TOL) for ring in poly) if len(s) >= 4]
            if rings:
                out.append(rings)
        f["geometry"] = {"type": "MultiPolygon", "coordinates": out}
    json.dump(g, open(f"{PUB}/border_regions.geojson", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    pts = sum(len(r) for f in g["features"] for poly in f["geometry"]["coordinates"] for r in poly)
    print(f"border_regions.geojson → {os.path.getsize(f'{PUB}/border_regions.geojson')//1024} KB · регионов {len(g['features'])} · точек {pts:,}")


if __name__ == "__main__":
    regions_simplify()
    districts()
    basemap()
