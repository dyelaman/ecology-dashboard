#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Актуальность источников — public/data/freshness.json для строки «Данные обновлены» в шапке.
Даты берутся из уже собранных JSON (последняя дата события или дата загрузки), а не пишутся руками.
Запускать последним: python3 scripts/make_freshness.py"""
import json, os
from datetime import date

D = os.path.join(os.path.dirname(__file__), "..", "public", "data")
load = lambda name: json.load(open(os.path.join(D, name), encoding="utf-8"))
ymd = lambda v: f"{v // 10000:04d}-{v // 100 % 100:02d}-{v % 100:02d}"


def last(compact):
    w, n, data = compact["w"], compact["n"], compact["data"]
    return ymd(max(data[i * w] for i in range(n)))


ap, ik, tz, nbd, ws = load("appeals_compact.json"), load("ikomek_compact.json"), load("taza_compact.json"), load("nbd_2025.json")["metadata"], load("waste_regions.json")
mon = lambda p: p.split("→")[-1].strip()            # '2023-09 → 2026-07' → '2026-07'
src = [
    {"name": "Е-Өтініш — обращения", "to": last(ap), "n": ap["n"], "unit": "обращений"},
    {"name": "iKomek 109 — звонки", "to": last(ik), "n": ik["n"], "unit": "звонков"},
    {"name": "Таза Қазақстан — заявки", "to": last(tz), "n": tz["n"], "unit": "заявок"},
    {"name": "Жасыл Даму — вывоз отходов", "to": ws["zhasyl"]["loaded"], "n": ws["zhasyl"]["total"]["sheets"], "unit": "маршрутных листов", "kind": "загрузка"},
    {"name": "НБД СОС — отходы по регионам", "to": ws["nbd"]["loaded"], "n": ws["nbd"]["by_year"]["all"]["orgs"], "unit": "предприятий", "kind": "загрузка",
     "note": f"годы {ws['nbd']['years'][0]}–{ws['nbd']['years'][-1]}"},
    {"name": "НБД СОС — воздух", "to": mon(nbd["air"]["period"]), "n": nbd["air"]["rows"], "unit": "замеров"},
    {"name": "НБД СОС — сточные воды", "to": mon(nbd["water"]["period"]), "n": nbd["water"]["rows"], "unit": "замеров"},
    {"name": "НБД СОС — факелы", "to": mon(nbd["fire"]["period"]), "n": nbd["fire"]["rows"], "unit": "замеров"},
]
try:                                                # новые витрины НБД СОС (*_local), если собраны
    nl = load("nbd_local.json")
    src[5:5] = [
        {"name": "НБД СОС — накопление отходов по регионам", "to": nl["storage"]["loaded"], "n": nl["storage"]["by_year"]["all"]["records"], "unit": "записей", "kind": "загрузка", "note": "годы 2023–2025"},
        {"name": "НБД СОС — захоронение отходов", "to": nl["burial"]["loaded"], "n": nl["burial"]["records"], "unit": "записей", "kind": "загрузка", "note": "2026 год"},
        {"name": "НБД СОС — сбросы сточных вод", "to": nl["discharge"]["loaded"], "n": nl["discharge"]["rows"], "unit": "строк", "kind": "загрузка", "note": nl["discharge"]["period"]},
    ]
    for s in src:
        if s["name"] == "НБД СОС — воздух":
            s["note"] = f"превышения — по {s['to'][5:7]}.{s['to'][:4]}; данные о работе источников — по {nl['air']['period'][1][5:7]}.{nl['air']['period'][1][:4]}"
except FileNotFoundError:
    pass
today = date.today()
for s in src:
    t = s["to"] if len(s["to"]) == 10 else s["to"] + "-28"
    s["fresh"] = (today - date.fromisoformat(t)).days <= 14
out = {"updated": today.isoformat(), "sources": src}
json.dump(out, open(os.path.join(D, "freshness.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
for s in src:
    print(("✓ " if s["fresh"] else "· ") + f"{s['name']}: {s['to']} · {s['n']:,} {s['unit']}")
