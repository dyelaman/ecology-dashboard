#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Новые витрины НБД СОС (*_local.csv, получены 06.12.2026) → public/data/nbd_local.json.

Что это за данные (сверено с прежними витринами, см. CONTEXT.md, раздел 11):
  air_emission_local     — тот же поток автоматических замеров, что в mepr_nbdsos_air_emissions:
                           emission_volume = среднее г/с × число замеров за месяц (сумма мгновенных показаний,
                           НЕ масса). Половина предприятий, зато по ноябрь 2026. Числа превышений нет.
  water_emission_local   — средние за месяц (pH, расход, мутность…) по тем же выпускам; много нулей.
  fire_emission_local    — объём газа по факелам; до октября 2026 почти нули, затем резкий скачок.
  storage_waste_local    — те же записи, что accumulation_waste (совпадают по id и значениям), но с регионом,
                           районом и предприятием. Лимит хранения содержит заглушки 1e30 — не показывается.
  burial_waste_local     — захоронение отходов, 2026 год: образовано, захоронено, лимит.
  waste_water_local      — сбросы сточных вод, 2 кв. 2026: лимит и факт по веществам.

Хешированный БИН (org_bin) в выход не попадает. Запуск: python3 scripts/process_nbd_local.py
"""
import csv, json, os, re, statistics, sys
from collections import Counter, defaultdict
from datetime import datetime

csv.field_size_limit(10**9)
SRC = "/Users/alprasalam/Desktop/проекты/Кейс по экологии/НБД СОС local 2026-12-06"
OLD_AIR = "/Users/alprasalam/Desktop/проекты/Кейс по экологии/НБД СОС актуальное/mepr_nbdsos_air_emissions dd.csv"
OUT = os.path.join(os.path.dirname(__file__), "..", "public", "data", "nbd_local.json")
RULES = [(r"абай", "Абайская"), (r"акмол", "Акмолинская"), (r"актюб", "Актюбинская"), (r"алматинск", "Алматинская обл."),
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
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) != float("inf") else None


def rows(name):
    with open(f"{SRC}/{name}", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def is_test(n):
    return "тест" in (n or "").lower() or "test" == (n or "").strip().lower()


def clean(s, lim=90):
    s = " ".join((s or "").replace('""', '"').split())
    s = re.sub(r"(?i)товарищество с ограниченной ответственностью", "ТОО", s)
    s = re.sub(r"(?i)акционерное общество", "АО", s)
    s = re.sub(r"(?i)программа производственного экологического контроля( для| на)?", "ПЭК:", s)
    return s[:lim]


def top(d, n=12, digits=1):
    return [{"name": k, "value": round(v, digits)} for k, v in sorted(d.items(), key=lambda x: -x[1])[:n] if v > 0]


norm = lambda s: re.sub(r"[^a-zа-яё0-9]", "", clean(s, 400).lower())


def air():
    R = [r for r in rows("air_emission_local.csv") if not is_test(r["org_name"])]
    with open(OLD_AIR, encoding="utf-8-sig", newline="") as f:
        old = list(csv.DictReader(f, delimiter="`"))
    old_orgs = {norm(r["org"]) for r in old}
    old_last = max(r["month"] for r in old)[:7]
    old_keys = {(norm(r["org"]), norm(r["source"]), norm(r["pollutant"]), r["month"][:7]): r for r in old}
    data = [r for r in R if r["report_month"] and fl(r["emission_volume"]) is not None]
    # сверка: объём = среднее × число замеров
    ratios = []
    for r in data:
        for on in (norm(r["filial_name"]), norm(r["org_name"])):
            o = old_keys.get((on, norm(r["device_name"]), norm(r["emission_name"]), r["report_month"]))
            if o:
                a, n, v = fl(o["avg_emissions_g_s"]), fl(o["n_measurements"]), fl(r["emission_volume"])
                if a and n and v and a > 0:
                    ratios.append(v / (a * n))
                break
    # аномалии: отрицательные и строки, в 50+ раз превышающие медиану того же источника и вещества
    series = defaultdict(list)
    for r in data:
        series[(r["filial_name"], r["device_name"], r["emission_name"])].append(fl(r["emission_volume"]))
    med = {k: statistics.median([x for x in v if x > 0] or [0]) for k, v in series.items()}
    anomalies, good = [], []
    for r in data:
        v = fl(r["emission_volume"]); m = med[(r["filial_name"], r["device_name"], r["emission_name"])]
        if v < 0 or (m > 0 and v > 50 * m and v > 1e6):
            anomalies.append({"org": clean(r["filial_name"], 70), "region": reg(r["filial_region"]), "substance": r["emission_name"],
                              "month": r["report_month"], "value": v if abs(v) < 1e15 else None, "times": round(v / m) if m > 0 and v > 0 else None,
                              "kind": "отрицательное значение" if v < 0 else "скачок"})
        else:
            good.append(r)
    months = sorted({r["report_month"] for r in data})
    by_m = []
    for m in months:
        mm = [r for r in data if r["report_month"] == m]
        by_m.append({"m": m, "orgs": len({r["filial_name"] for r in mm}), "sources": len({(r["filial_name"], r["device_name"]) for r in mm}),
                     "rows": len(mm), "new": m > old_last})
    new_orgs = sorted({clean(r["filial_name"], 80) for r in R if norm(r["filial_name"]) not in old_orgs and norm(r["org_name"]) not in old_orgs})
    reg_orgs = defaultdict(set); sub_rows = Counter(); act = defaultdict(set)
    for r in data:
        reg_orgs[reg(r["filial_region"])].add(r["filial_name"]); sub_rows[r["emission_name"]] += 1; act[r["org_activity_type"] or "Не указан"].add(r["filial_name"])
    last = months[-1]
    return {
        "period": [months[0], last], "old_last": old_last, "rows": len(data), "orgs": len({r["filial_name"] for r in data}),
        "sources": len({(r["filial_name"], r["device_name"]) for r in data}), "old_orgs": len(old_orgs),
        "match_ratio_median": round(statistics.median(ratios), 4) if ratios else None, "matched_rows": len(ratios),
        "new_months": [m for m in months if m > old_last], "new_orgs": new_orgs,
        "by_month": by_m[-30:],
        "by_region": top({k: len(v) for k, v in reg_orgs.items()}, 20, 0),
        "by_activity": top({k: len(v) for k, v in act.items()}, 10, 0),
        "by_substance": top(dict(sub_rows), 10, 0),
        "anomalies": sorted(anomalies, key=lambda a: (a["kind"] != "скачок", -(a["times"] or 0)))[:15], "anomalies_n": len(anomalies),
        "loaded": max(r["sdu_load_date"] for r in R)[:10],
    }


def water_fire():
    W = [r for r in rows("water_emission_local.csv") if r["report_month"] and not is_test(r["org_name"])]
    ph = [fl(r["hydrogen_index"]) for r in W if fl(r["hydrogen_index"]) is not None]
    F = [r for r in rows("fire_emission_local.csv") if r["report_month"]]
    fm = defaultdict(float)
    for r in F:
        fm[r["report_month"]] += fl(r["gas_volume"]) or 0
    return {
        "water": {"rows": len(W), "orgs": len({r["filial_name"] for r in W}), "period": [min(r["report_month"] for r in W), max(r["report_month"] for r in W)],
                  "ph_filled": len(ph), "ph_in_norm": sum(1 for x in ph if 6 <= x <= 9), "ph_zero_or_negative": sum(1 for x in ph if x <= 0)},
        "fire": {"rows": len(F), "orgs": len({r["org_name"] for r in F}), "period": [min(fm), max(fm)],
                 "by_month": [{"m": m, "value": round(v)} for m, v in sorted(fm.items())]},
    }


def storage():
    seen, R = set(), []
    for r in rows("storage_waste_local.csv"):
        if not r["accummulation_id"] or r["accummulation_id"] in seen or r["report_year"] not in ("2023", "2024", "2025"):
            continue
        seen.add(r["accummulation_id"]); R.append(r)
    out = {}
    for key in ["all", "2023", "2024", "2025"]:
        P = [r for r in R if key == "all" or r["report_year"] == key]
        g = lambda r, c: max(fl(r[c]) or 0, 0)
        reg_g, reg_a, org_g, typ_g = defaultdict(float), defaultdict(float), defaultdict(float), defaultdict(float)
        for r in P:
            reg_g[reg(r["region_name"])] += g(r, "waste_generated"); reg_a[reg(r["region_name"])] += g(r, "waste_actual")
            org_g[clean(r["org_name"], 80)] += g(r, "waste_generated"); typ_g[(r["waste_name"] or "Не указан").strip()] += g(r, "waste_generated")
        out[key] = {"records": len(P), "orgs": len({r["org_id"] for r in P}), "generated": round(sum(reg_g.values())), "actual": round(sum(reg_a.values())),
                    "transferred": round(sum(g(r, "waste_transferred") for r in P)),
                    "regions": [{"name": k, "generated": round(v), "actual": round(reg_a[k])} for k, v in sorted(reg_g.items(), key=lambda x: -x[1])],
                    "top_orgs": top(org_g, 12, 0), "types": top(typ_g, 10, 0)}
    q = Counter((r["report_year"], r["report_kvartal"]) for r in R)
    return {"years": ["2023", "2024", "2025"], "by_year": out, "quarters": [{"q": f"{k} кв. {y}", "records": n} for (y, k), n in sorted(q.items())],
            "loaded": max(r["sdu_load_date"] for r in rows("storage_waste_local.csv"))[:10]}


def burial():
    seen, R = set(), []
    for r in rows("burial_waste_local.csv"):
        if not r["burial_id"] or r["burial_id"] in seen or r["report_year"] != "2026":
            continue
        seen.add(r["burial_id"]); R.append(r)
    g = lambda r, c: max(fl(r[c]) or 0, 0)
    reg_b, org_b, typ_b = defaultdict(float), defaultdict(float), defaultdict(float)
    over = []
    for r in R:
        b, lim = g(r, "waste_burial"), g(r, "waste_burial_limit")
        reg_b[reg(r["region_name"])] += b; org_b[clean(r["org_name"], 80)] += b; typ_b[(r["waste_name"] or "Не указан").strip()] += b
        if lim > 0 and b > lim:
            over.append({"org": clean(r["org_name"], 70), "region": reg(r["region_name"]), "waste": (r["waste_name"] or "")[:60], "burial": round(b), "limit": round(lim), "times": round(b / lim, 1)})
    return {"records": len(R), "orgs": len({r["org_id"] for r in R}), "generated": round(sum(g(r, "waste_generated") for r in R)),
            "burial": round(sum(reg_b.values())), "limit": round(sum(g(r, "waste_burial_limit") for r in R)),
            "with_limit": sum(1 for r in R if g(r, "waste_burial_limit") > 0), "over_limit": len(over),
            "quarters": [{"q": f"{k} кв. 2026", "records": n} for k, n in sorted(Counter(r["report_kvartal"] for r in R).items())],
            "regions": top(reg_b, 20, 0), "top_orgs": top(org_b, 12, 0), "types": top(typ_b, 8, 0),
            "over_by_region": top(Counter(o["region"] for o in over), 20, 0),
            "over": sorted(over, key=lambda x: -x["times"])[:12], "median_burial": round(statistics.median([g(r, "waste_burial") for r in R]), 1), "loaded": max(r["sdu_load_date"] for r in R)[:10]}


def discharge():
    R = rows("waste_water_local.csv")
    g = lambda r, c: max(fl(r[c]) or 0, 0)
    pol_a, pol_l, org_a, org_l = defaultdict(float), defaultdict(float), defaultdict(float), defaultdict(float)
    for r in R:
        p, o = r["pollutant_name"].strip(), clean(r["org_name"], 80)
        pol_a[p] += g(r, "actual_volume_ton"); pol_l[p] += g(r, "limit_volume_ton"); org_a[o] += g(r, "actual_volume_ton"); org_l[o] += g(r, "limit_volume_ton")
    conc_over = [{"org": clean(r["org_name"], 70), "source": r["waste_water_source"], "pollutant": r["pollutant_name"], "actual": g(r, "actual_volume"), "limit": g(r, "limit_volume")}
                 for r in R if g(r, "actual_volume") > g(r, "limit_volume") > 0]
    return {"period": f"{R[0]['report_kvartal']} кв. {R[0]['report_year']}", "rows": len(R), "orgs": len({r["org_id"] for r in R}),
            "outlets": len({(r["org_id"], r["waste_water_source"]) for r in R}), "pollutants": len(pol_a),
            "actual_t": round(sum(pol_a.values()), 1), "limit_t": round(sum(pol_l.values()), 1),
            "over_tons": sum(1 for r in R if g(r, "actual_volume_ton") > g(r, "limit_volume_ton") > 0), "over_conc": conc_over,
            "by_pollutant": [{"name": k, "actual": round(v, 2), "limit": round(pol_l[k], 2)} for k, v in sorted(pol_a.items(), key=lambda x: -x[1])[:12]],
            "by_org": [{"name": k, "actual": round(v, 1), "limit": round(org_l[k], 1), "region": ""} for k, v in sorted(org_a.items(), key=lambda x: -x[1])],
            "regions": top(Counter(reg(r["region_name"]) for r in {(r["org_id"], r["region_name"]): r for r in R}.values()), 20, 0),
            "loaded": max(r["sdu_load_date"] for r in R)[:10]}


def main():
    out = {"generated": datetime.now().isoformat(timespec="seconds"), "air": air(), **water_fire(), "storage": storage(), "burial": burial(), "discharge": discharge()}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    a, s, b, d = out["air"], out["storage"]["by_year"]["all"], out["burial"], out["discharge"]
    print(f"nbd_local.json → {os.path.getsize(OUT)//1024} KB")
    print(f"воздух: {a['orgs']} предприятий, {a['period'][0]} → {a['period'][1]}, новых месяцев {len(a['new_months'])}, объём/(среднее×замеры) медиана {a['match_ratio_median']} по {a['matched_rows']} строкам, аномалий {a['anomalies_n']}, новых предприятий {len(a['new_orgs'])}")
    print(f"накопление: {s['records']:,} записей, {s['orgs']:,} предприятий, образовано {s['generated']:,} т, факт {s['actual']:,} т, передано {s['transferred']:,} т")
    print(f"захоронение: {b['records']:,} записей, {b['orgs']} предприятий, захоронено {b['burial']:,} т при лимите {b['limit']:,} т, выше лимита {b['over_limit']} из {b['with_limit']}")
    print(f"сбросы: {d['period']}, {d['orgs']} предприятий, факт {d['actual_t']} т из лимита {d['limit_t']} т, превышений по тоннам {d['over_tons']}, по концентрации {len(d['over_conc'])}")
    print("вода:", out["water"]); print("факел:", out["fire"]["by_month"][-4:])


if __name__ == "__main__":
    main()
