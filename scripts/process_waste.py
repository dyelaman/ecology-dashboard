#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Отходы: образование и переработка (НБД СОС) + вывоз по маршрутным листам («Жасыл Даму»).

Источники:
  выгрузки по НБД СОС/nbd_sos_waste_by_region.csv        регион × год (итог страны берётся отсюда)
  выгрузки по НБД СОС/nbd_sos_waste_by_district.csv      район × год
  выгрузки по НБД СОС/nbd_sos_waste_by_organization.csv  предприятие × год (БИН в выход НЕ попадает)
  выгрузки по Жасыл Даму/zhasyl_damu_waste_routes_by_region.csv  регион, без периода;
      итоговая строка region_name = 'result' не суммируется, а используется для самопроверки
Выход: public/data/waste_regions.json

Доля утилизации и переработки считается из сумм, а не усреднением долей источника.
Запуск: python3 scripts/process_waste.py   (стандартная библиотека, pandas не нужен)
"""
import csv, json, os, re, sys
from collections import defaultdict
from datetime import datetime

ROOT = "/Users/alprasalam/Desktop/проекты/Кейс по экологии"
NBD = f"{ROOT}/выгрузки по НБД СОС"
ZD = f"{ROOT}/выгрузки по Жасыл Даму/zhasyl_damu_waste_routes_by_region.csv"
OUT = os.path.join(os.path.dirname(__file__), "..", "public", "data", "waste_regions.json")

RULES = [(r"абай", "Абайская"), (r"акмол", "Акмолинская"), (r"актюб", "Актюбинская"), (r"алматинск", "Алматинская"),
         (r"атырау", "Атырауская"), (r"восточно", "ВКО"), (r"жамбыл", "Жамбылская"), (r"жет[ыі]су", "Жетысуская"),
         (r"западно", "ЗКО"), (r"караганд", "Карагандинская"), (r"костанай", "Костанайская"), (r"кызылорд", "Кызылординская"),
         (r"мангист", "Мангистауская"), (r"павлодар", "Павлодарская"), (r"северо", "СКО"), (r"туркестан", "Туркестанская"),
         (r"[уұ]лытау", "Улытауская"), (r"астан", "Астана"), (r"алматы", "Алматы"), (r"шымкент", "Шымкент")]


def reg(s):
    v = (s or "").strip().lower()
    for rx, name in RULES:
        if re.search(rx, v):
            return name
    return "Не указан"


def fl(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def pct(a, b):
    return round(a / b * 100, 1) if b else 0.0


def title(s):
    s = " ".join((s or "").split())
    return s[:1].upper() + s[1:].lower() if s.isupper() else s


def main():
    R = rows(f"{NBD}/nbd_sos_waste_by_region.csv")
    D = rows(f"{NBD}/nbd_sos_waste_by_district.csv")
    O = rows(f"{NBD}/nbd_sos_waste_by_organization.csv")
    years = sorted({int(r["year"]) for r in R if r["year"]})
    out_years = {}
    for key in ["all"] + [str(y) for y in years]:
        pick = lambda r: key == "all" or r["year"] == key
        reg_acc = defaultdict(lambda: [0.0, 0.0, 0.0])
        for r in filter(pick, R):
            a = reg_acc[reg(r["region"])]
            a[0] += fl(r["waste_generated"]); a[1] += fl(r["waste_recovered"]); a[2] += fl(r["waste_recycled"])
        g = sum(a[0] for a in reg_acc.values()); rv = sum(a[1] for a in reg_acc.values()); rc = sum(a[2] for a in reg_acc.values())
        dist_acc = defaultdict(lambda: [0.0, 0.0])
        for r in filter(pick, D):
            a = dist_acc[(reg(r["region"]), title(r["district"]))]
            a[0] += fl(r["waste_generated"]); a[1] += fl(r["waste_recovered_and_recycled"])
        org_acc = {}
        for r in filter(pick, O):                      # ключ — БИН, наружу отдаётся только название
            a = org_acc.setdefault(r["bin"] or r["organization_name"], [r["organization_name"], reg(r["region"]), 0.0, 0.0])
            a[2] += fl(r["waste_generated"]); a[3] += fl(r["waste_recovered_and_recycled"])
        orgs = sorted(org_acc.values(), key=lambda a: -a[3])[:15]
        out_years[key] = {
            "generated": round(g, 1), "recovered": round(rv, 1), "recycled": round(rc, 1), "rr": round(rv + rc, 1),
            "rate": pct(rv + rc, g), "orgs": len(org_acc),
            "regions": sorted(({"name": n, "generated": round(a[0], 1), "rr": round(a[1] + a[2], 1), "rate": pct(a[1] + a[2], a[0])}
                               for n, a in reg_acc.items()), key=lambda x: -x["generated"]),
            "districts": sorted(({"region": k[0], "name": k[1], "generated": round(a[0], 1), "rr": round(a[1], 1)}
                                 for k, a in dist_acc.items()), key=lambda x: -x["generated"])[:15],
            "top_orgs": [{"name": " ".join((a[0] or "").split()), "region": a[1], "generated": round(a[2], 1), "rr": round(a[3], 1)} for a in orgs],
        }
    yearly = [{"year": y, "generated": out_years[str(y)]["generated"], "rr": out_years[str(y)]["rr"], "rate": out_years[str(y)]["rate"]} for y in years]

    Z = rows(ZD)
    total_row = next((r for r in Z if r["region_name"].strip().lower() == "result"), None)
    zr = []
    for r in Z:
        if r is total_row:
            continue
        plan, fact = int(fl(r["plan_count"])), int(fl(r["fact_done_count"]))
        zr.append({"name": reg(r["region_name"]), "sheets": int(fl(r["route_sheet_count"])), "plan": plan, "fact": fact,
                   "pct": pct(fact, plan), "delivered": int(fl(r["delivered_count"])), "weight_t": round(fl(r["total_waste_weight_kg"]) / 1000, 1)})
    zr.sort(key=lambda x: -x["weight_t"])
    zt = {k: sum(x[k] for x in zr) for k in ("sheets", "plan", "fact", "delivered")}
    zt["weight_t"] = round(sum(fl(r["total_waste_weight_kg"]) for r in Z if r is not total_row) / 1000, 1)
    zt["pct"] = pct(zt["fact"], zt["plan"])
    zt["regions"] = len(zr)
    if total_row:                                       # самопроверка с итоговой строкой источника
        chk = {"sheets": "route_sheet_count", "plan": "plan_count", "fact": "fact_done_count", "delivered": "delivered_count"}
        bad = [k for k, c in chk.items() if zt[k] != int(fl(total_row[c]))]
        if abs(zt["weight_t"] - fl(total_row["total_waste_weight_kg"]) / 1000) > 0.1:
            bad.append("weight")
        if bad:
            sys.exit(f"Жасыл Даму: сумма по регионам не сходится с итоговой строкой источника: {bad}")
    out = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "nbd": {"loaded": max(r["sdu_load_date"] for r in R)[:10], "years": years, "by_year": out_years, "yearly": yearly},
        "zhasyl": {"loaded": max(r["sdu_load_date"] for r in Z)[:10], "total": zt, "regions": zr},
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    a = out_years["all"]
    print(f"waste_regions.json → {os.path.getsize(OUT)//1024} KB · НБД СОС {years[0]}–{years[-1]}: образовано {a['generated']:,.0f} т, "
          f"утилизировано и переработано {a['rr']:,.0f} т ({a['rate']} %), предприятий {a['orgs']:,}")
    print(f"Жасыл Даму: {zt['regions']} регионов, {zt['weight_t']:,.1f} т, выполнено {zt['fact']:,} из {zt['plan']:,} ({zt['pct']} %) — сверено с итоговой строкой")


if __name__ == "__main__":
    main()
