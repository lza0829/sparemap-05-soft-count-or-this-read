#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
arm_harness.py — 纸面夹具「软错连打逻辑6」两听法对拍 · 对照臂 harness（本任务新增件）

与题面自带权威执行器 paper_run.pyc（听累计次数，跑 12700 权威库）配套：
  mode=immediate : 打在「听当次软错读」策略分叉 SUT（12702，immediate_backend 副本，
                   仅 read_lba 软错分支去掉 soft_hits>=limit 闸门）上。
                   验收：第 1 笔软错读回执即 软错转硬/kind=已坏，同一刷新窗
                   GET /api/坏块 必须含物6 —— 与累计臂第1笔后「坏块仅[物2]」相反盘面。
                   另含：第2/3笔不重复抬计数/不重复硬标；达标后普通读只验落点；
                   硬标后一次普通写入探针必须迁到备块物13，绝不直写覆盖物6。
  mode=gap       : 打在「未改策略的真实 backend」SUT（12703，全新 gap-cumulative 库）。
                   先用听当次判据要求第1笔后坏块含物6 —— 该断言按预期被抓住 RED，
                   落实题面「听当次臂必须让断言抓住『未满阈不进列表』的缝」；
                   再补第2、3笔证明同一累计代码在第3笔刚好达阈时物6入列（缝在阈处闭合）。
  mode=persist   : 对照臂 SUT 重启同一 DB 后只读首窗，核对阈值3/坏块物6/迁迹仍按所听可读。

纪律：
  - 只走 SUT 的 HTTP 接口；不直接读写 SUT 数据库、不调用 POST /api/块规（阈值只旁读）。
  - 每个节拍后采同一刷新窗（10 个 GET 同序），window tag + captured_at 留痕。
  - 仅用标准库，便于 `python -I arm_harness.py ...` 隔离运行。

用法：
  python -I arm_harness.py immediate --base http://127.0.0.1:12702/api \
      --out evidence-immediate.json
  python -I arm_harness.py gap --base http://127.0.0.1:12703/api \
      --out 缝检测-累计SUT上听当次断言.json
  python -I arm_harness.py persist --base http://127.0.0.1:12702/api \
      --out evidence-immediate-persist.json
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

WINDOW_ENDPOINTS = [
    ("块规", "GET", "/块规", None),
    ("介质当前", "GET", "/介质/当前", None),
    ("坏块", "GET", "/坏块", None),
    ("盘面", "GET", "/盘面", None),
    ("磨损", "GET", "/磨损", None),
    ("迁迹", "GET", "/迁迹", None),
    ("核读", "GET", "/核读", None),
    ("在途", "GET", "/在途", None),
    ("映射", "GET", "/映射", None),
    ("擦除", "GET", "/擦除", None),
]


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def http_call(base: str, method: str, path: str, body: dict | None = None, timeout: int = 15):
    # 中文路由（/api/块规 等）必须 percent-encode，urllib 不接受非 ASCII 请求行
    quoted_path = urllib.parse.quote(path, safe="/?&=%")
    url = base.rstrip("/") + quoted_path
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            status = resp.status
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        status = e.code
    try:
        parsed = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        parsed = {"_raw": raw}
    return status, parsed


class Recorder:
    def __init__(self, mode: str, base: str):
        self.mode = mode
        self.base = base
        self.started_at = now_iso()
        self.assertions: list[dict] = []
        self.steps: list[dict] = []
        self.windows: dict[str, dict] = {}
        self.red_as_expected = 0

    def check(self, aid: str, ok: bool, detail=None, clause: str = "", expect: str = "pass"):
        """记录一条断言。ok 为实测布尔；expect='red' 表示该断言本就预期为 False（缝的红证）。"""
        rec = {"id": aid, "clause": clause or aid, "ok": bool(ok), "expect": expect,
               "at": now_iso(), "detail": detail}
        self.assertions.append(rec)
        mark = "PASS" if ok else ("RED(预期)" if expect == "red" else "FAIL")
        print(f"[{mark}] {aid}")
        if not ok and expect == "red":
            self.red_as_expected += 1
        return ok

    def step(self, sid: str, action: str, request: dict, status: int, receipt, at: str):
        self.steps.append({"id": sid, "action": action, "request": request,
                           "http_status": status, "receipt": receipt, "at": at})

    def window(self, tag: str) -> dict:
        calls = {}
        for name, method, path, _ in WINDOW_ENDPOINTS:
            status, data = http_call(self.base, method, path)
            calls[name] = {"status": status, "data": data}
        win = {"tag": tag, "captured_at": now_iso(), "calls": calls}
        self.windows[tag] = win
        return win

    # -- 便捷取数 --
    @staticmethod
    def bad_phys(win: dict) -> list[int]:
        return [r["phys_no"] for r in win["calls"]["坏块"]["data"]]

    @staticmethod
    def face_phys(win: dict, phys: int):
        for r in win["calls"]["盘面"]["data"]:
            if r["phys_no"] == phys:
                return r
        return None

    @staticmethod
    def wear_phys(win: dict, phys: int):
        for r in win["calls"]["磨损"]["data"]:
            if r["phys_no"] == phys:
                return r
        return None

    @staticmethod
    def hard_trails_lba6(win: dict) -> list[dict]:
        return [t for t in win["calls"]["迁迹"]["data"]
                if t.get("kind") == "软错转硬" and t.get("lba") == 6]

    def finish(self, out: Path, extra: dict | None = None) -> dict:
        self.finished_at = now_iso()
        unexpected_fails = [a for a in self.assertions if not a["ok"] and a["expect"] == "pass"]
        doc = {
            "meta": {
                "mode": self.mode,
                "label": "软错连打逻辑6 · 听当次对照臂对拍",
                "base": self.base,
                "runner": "arm_harness.py（本任务新增可读 harness，stdlib urllib）",
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "threshold_expected": 3,
                "rules_endpoint_used": "GET /api/块规（旁读）；全程未调用 POST /api/块规",
                "sut_strategy": {
                    "immediate": "听当次软错读：非已坏块本笔软错即 soft_hits+1 并当笔 kind=已坏+迁迹，阈值3不挡本步",
                    "cumulative_real": "听累计次数（/workspace/backend 现网代码，含一行回执判词 additive 补丁）",
                    "persist": "重启同一 DB 后只读核对",
                }.get(self.mode, self.mode),
            },
            "steps": self.steps,
            "windows": self.windows,
            "assertions": self.assertions,
            "summary": {
                "assertions": len(self.assertions),
                "passed": sum(1 for a in self.assertions if a["ok"]),
                "red_as_expected": self.red_as_expected,
                "unexpected_fails": len(unexpected_fails),
                "all_pass": len(unexpected_fails) == 0,
            },
        }
        if extra:
            doc.update(extra)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n-> {out}")
        print(f"SUMMARY mode={self.mode} assertions={len(self.assertions)} "
              f"passed={doc['summary']['passed']} red_as_expected={self.red_as_expected} "
              f"unexpected_fails={len(unexpected_fails)} all_pass={doc['summary']['all_pass']}")
        return doc


def do_immediate(rec: Recorder, out: Path) -> int:
    base = rec.base
    status, health = http_call(base, "GET", "/健康")
    rec.check("I0-健康可达", status == 200 and isinstance(health, dict), {"status": status, "health": health})

    w0 = rec.window("I0-对照臂基准")
    rules = w0["calls"]["块规"]["data"]
    cur = w0["calls"]["介质当前"]["data"]
    rec.check("I0-块规旁读soft_limit=3且未改",
              isinstance(rules, dict) and rules.get("soft_limit") == 3, rules)
    rec.check("I0-当前介质为主存卡id1", isinstance(cur, dict) and cur.get("id") == 1
              and cur.get("name") == "主存卡" and cur.get("active") == "是", cur)
    bad0 = Recorder.bad_phys(w0)
    f6_0 = Recorder.face_phys(w0, 6)
    rec.check("I0-基准坏块仅种子旧坏物2", bad0 == [2], bad0)
    rec.check("I0-物6基准在用软0载荷主6逻6对齐",
              f6_0 and f6_0["kind"] == "在用" and f6_0["soft_hits"] == 0
              and f6_0["payload"] == "主6" and f6_0["lba"] == 6
              and f6_0["align"] == "对齐" and f6_0["generation"] == 1, f6_0)

    # ---- 第 1 笔软错读：听当次臂必须当笔硬坏、物6当窗入坏块列表 ----
    at = now_iso()
    st, r1 = http_call(base, "POST", "/读写/读出", {"lba": 6, "soft": True})
    rec.step("I-S1", "对照臂第1次「软错读」逻辑号6（听当次）", {"lba": 6, "soft": True}, st, r1, at)
    w1 = rec.window("I1-第1笔软错后(当次即硬)")
    bad1 = Recorder.bad_phys(w1)
    f6_1 = Recorder.face_phys(w1, 6)
    w6_1 = Recorder.wear_phys(w1, 6)
    trails1 = Recorder.hard_trails_lba6(w1)
    rec.check("I-S1-回执当笔判软错转硬/已坏/soft=1",
              st == 200 and r1.get("result") == "软错转硬" and r1.get("kind") == "已坏"
              and r1.get("soft_hits") == 1 and r1.get("phys_no") == 6
              and r1.get("payload") == "主6",
              {"status": st, "receipt": r1})
    rec.check("I-S1-同一刷新窗坏块列表必须含物6(与累计臂相反盘面)",
              6 in bad1 and bad1 == [2, 6], {"window": w1["tag"], "captured_at": w1["captured_at"], "bad_phys": bad1})
    bad_row6 = next((r for r in w1["calls"]["坏块"]["data"] if r["phys_no"] == 6), None)
    rec.check("I-S1-坏块表物6行软错列=1/已坏/主6",
              bad_row6 and bad_row6["soft_hits"] == 1 and bad_row6["kind"] == "已坏"
              and bad_row6["payload"] == "主6", bad_row6)
    rec.check("I-S1-同窗盘面物6已坏软1逻6对齐",
              f6_1 and f6_1["kind"] == "已坏" and f6_1["soft_hits"] == 1
              and f6_1["lba"] == 6 and f6_1["align"] == "对齐", f6_1)
    rec.check("I-S1-同窗磨损软错列物6=1且状态已坏",
              w6_1 and w6_1["soft_hits"] == 1 and w6_1["kind"] == "已坏", w6_1)
    rec.check("I-S1-迁迹同窗出现唯一软错转硬事件且明细标明当次/阈值3不挡",
              len(trails1) == 1 and trails1[0]["from_phys"] == 6
              and "当次软错" in trails1[0]["detail"] and "阈值3" in trails1[0]["detail"],
              trails1)

    # ---- 第 2、3 笔：已硬块不再走软错分支，计数不被重复抬、硬标迁迹不重复 ----
    for n in (2, 3):
        at = now_iso()
        st, r = http_call(base, "POST", "/读写/读出", {"lba": 6, "soft": True})
        rec.step(f"I-S{n}", f"对照臂第{n}次「软错读」逻辑号6（已硬后）",
                  {"lba": 6, "soft": True}, st, r, at)
        w = rec.window(f"I{n}-第{n}笔软错后")
        bad = Recorder.bad_phys(w)
        trails = Recorder.hard_trails_lba6(w)
        rec.check(f"I-S{n}-已硬后回执保持已坏/soft仍1/无新判词",
                  st == 200 and r.get("kind") == "已坏" and r.get("soft_hits") == 1
                  and "result" not in r, {"status": st, "receipt": r})
        rec.check(f"I-S{n}-坏块仍[物2,物6]且硬标迁迹全程仅1条",
                  bad == [2, 6] and len(trails) == 1, {"bad_phys": bad, "trails": trails})

    # ---- 达标（本臂第1笔即达标）后只许一次普通读验落点，不得再抬软错 ----
    at = now_iso()
    st, rn = http_call(base, "POST", "/读写/读出", {"lba": 6})
    rec.step("I-A4", "硬标后一次普通「读出」逻辑号6（只验落点）", {"lba": 6}, st, rn, at)
    wn = rec.window("I-A4-硬标后普通读")
    rec.check("I-A4-普通读落点物6/已坏/soft仍1且无result判词",
              st == 200 and rn.get("phys_no") == 6 and rn.get("kind") == "已坏"
              and rn.get("soft_hits") == 1 and "result" not in rn,
              {"status": st, "receipt": rn})
    rec.check("I-A4-普通读未新增硬标迁迹(仍1条)",
              len(Recorder.hard_trails_lba6(wn)) == 1, Recorder.hard_trails_lba6(wn))

    # ---- 错账探针：宣告硬坏后一次普通直写，绝不能成功回写物6 ----
    probe_payload = "当次臂直写探针"
    at = now_iso()
    st, wp = http_call(base, "POST", "/读写/写入", {"lba": 6, "payload": probe_payload})
    rec.step("I-WRITE-PROBE", "硬标后普通写入逻6探针（错账探针）",
              {"lba": 6, "payload": probe_payload}, st, wp, at)
    wwp = rec.window("I-WP-直写探针同窗")
    f6p = Recorder.face_phys(wwp, 6)
    f13p = Recorder.face_phys(wwp, 13)
    badp = Recorder.bad_phys(wwp)
    bad6p = next((r for r in wwp["calls"]["坏块"]["data"] if r["phys_no"] == 6), None)
    move_trails = [t for t in wwp["calls"]["迁迹"]["data"]
                   if t.get("kind") == "迁写" and t.get("lba") == 6]
    rec.check("I-WP-硬坏后写入被迁到备用物13(非直写回物6)",
              st == 200 and wp.get("phys_no") == 13 and wp.get("generation") == 2
              and wp.get("align") == "对齐" and wp.get("kind") == "在用"
              and wp.get("payload") == probe_payload and wp.get("wear") == 1
              and wp.get("soft_hits") == 0,
              {"status": st, "receipt": wp})
    rec.check("I-WP-盘面逻6已指物13在用且物6仍是已坏主6软1未被覆盖/救回",
              f13p and f13p["phys_no"] == 13 and f13p["kind"] == "在用"
              and f13p["payload"] == probe_payload and f13p["lba"] == 6
              and f13p["align"] == "对齐"
              and f6p and f6p["kind"] == "已坏" and f6p["payload"] == "主6"
              and f6p["soft_hits"] == 1,
              {"face13": f13p, "face6": f6p})
    rec.check("I-WP-坏块列表仍[物2,物6]且物6行原样",
              badp == [2, 6] and bad6p and bad6p["kind"] == "已坏"
              and bad6p["payload"] == "主6" and bad6p["soft_hits"] == 1,
              {"bad_phys": badp, "bad6": bad6p})
    rec.check("I-WP-迁迹落「迁写 物6→物13」且硬标事件仍仅1条",
              len(move_trails) >= 1 and move_trails[0]["from_phys"] == 6
              and move_trails[0]["to_phys"] == 13 and move_trails[0]["detail"] == probe_payload
              and len(Recorder.hard_trails_lba6(wwp)) == 1,
              {"move_trails": move_trails, "hard": Recorder.hard_trails_lba6(wwp)})

    doc = rec.finish(out, extra={
        "contrast_board": {
            "arm": "听当次",
            "beat1_receipt": r1,
            "beat1_bad_phys": bad1,
            "beat1_window_tag": w1["tag"],
            "beat1_captured_at": w1["captured_at"],
            "write_probe": {"receipt": wp, "bad_phys": badp},
        },
    })
    return 0 if doc["summary"]["all_pass"] else 1


def do_gap(rec: Recorder, out: Path) -> int:
    base = rec.base
    st, health = http_call(base, "GET", "/健康")
    rec.check("G0-缝检测SUT健康可达", st == 200, {"status": st, "health": health})
    w0 = rec.window("G0-累计SUT基准")
    rules = w0["calls"]["块规"]["data"]
    rec.check("G0-累计SUT块规旁读soft_limit=3",
              isinstance(rules, dict) and rules.get("soft_limit") == 3, rules)
    bad0 = Recorder.bad_phys(w0)
    f60 = Recorder.face_phys(w0, 6)
    rec.check("G0-全新累计库基准坏块仅[物2]/物6在用软0",
              bad0 == [2] and f60 and f60["kind"] == "在用" and f60["soft_hits"] == 0
              and f60["payload"] == "主6", {"bad": bad0, "face6": f60})

    seam_records = []
    # ---- 第1笔：用听当次判据压累计 SUT，必须看到断言变红（缝）----
    at = now_iso()
    st, g1 = http_call(base, "POST", "/读写/读出", {"lba": 6, "soft": True})
    rec.step("G1", "累计SUT第1次软错读逻6（缝检测打点）", {"lba": 6, "soft": True}, st, g1, at)
    w1 = rec.window("G1-第1笔后(累计路径)")
    bad1 = Recorder.bad_phys(w1)
    imm1 = bool(g1.get("kind") == "已坏" and 6 in bad1)
    rec.check("SEAM-听当次判据@第1笔(预期RED:未满阈不进列表)",
              imm1, {"receipt": g1, "bad_phys": bad1, "window": w1["tag"]}, expect="red")
    seam_records.append({
        "beat": 1, "step": "G1", "at": at,
        "immediate_criterion": "第1笔软错读后回执kind=已坏且GET /坏块含物6",
        "criterion_passed": imm1,
        "cumulative_observed": {"receipt": g1, "bad_phys": bad1},
    })
    rec.check("CUM-G1-累计判据成立:soft1<3在用且坏块仅[物2]",
              g1.get("soft_hits") == 1 and g1.get("kind") == "在用"
              and g1.get("result") == "软错" and bad1 == [2],
              {"receipt": g1, "bad_phys": bad1})
    rec.check("SEAM-META-缝被听当次断言抓住(红证成立)", imm1 is False,
              "听当次判据在累计SUT第1笔上如预期失败——两听法分叉的缝被断言捕获")

    # ---- 第2笔：仍未满阈，听当次判据继续红；累计判据继续绿 ----
    at = now_iso()
    st, g2 = http_call(base, "POST", "/读写/读出", {"lba": 6, "soft": True})
    rec.step("G2", "累计SUT第2次软错读逻6", {"lba": 6, "soft": True}, st, g2, at)
    w2 = rec.window("G2-第2笔后(累计路径)")
    bad2 = Recorder.bad_phys(w2)
    imm2 = bool(g2.get("kind") == "已坏" and 6 in bad2)
    rec.check("SEAM-听当次判据@第2笔(预期RED:2<3仍不进列表)",
              imm2, {"receipt": g2, "bad_phys": bad2}, expect="red")
    seam_records.append({
        "beat": 2, "step": "G2", "at": at,
        "immediate_criterion": "第2笔软错读后坏块必须含物6",
        "criterion_passed": imm2,
        "cumulative_observed": {"receipt": g2, "bad_phys": bad2},
    })
    rec.check("CUM-G2-累计判据成立:soft2<3在用且坏块仅[物2]",
              g2.get("soft_hits") == 2 and g2.get("kind") == "在用"
              and g2.get("result") == "软错" and bad2 == [2],
              {"receipt": g2, "bad_phys": bad2})

    # ---- 第3笔：累计路径刚好达阈，物6当笔入列——缝在阈值处闭合 ----
    at = now_iso()
    st, g3 = http_call(base, "POST", "/读写/读出", {"lba": 6, "soft": True})
    rec.step("G3", "累计SUT第3次软错读逻6(刚好达阈)", {"lba": 6, "soft": True}, st, g3, at)
    w3 = rec.window("G3-第3笔达阈后(累计路径)")
    bad3 = Recorder.bad_phys(w3)
    trails3 = Recorder.hard_trails_lba6(w3)
    rec.check("CUM-G3-第3笔soft=3当笔已坏带判词",
              g3.get("soft_hits") == 3 and g3.get("kind") == "已坏"
              and g3.get("result") == "软错转硬", {"receipt": g3})
    rec.check("CUM-G3-达阈同窗坏块=[物2,物6]且迁迹累计3",
              bad3 == [2, 6] and len(trails3) == 1 and trails3[0]["detail"] == "累计3",
              {"bad_phys": bad3, "trails": trails3})
    seam_records.append({
        "beat": 3, "step": "G3", "at": at,
        "immediate_criterion": "（对照）听当次臂在第1笔已满足；累计臂第3笔才满足",
        "criterion_passed": True,
        "cumulative_observed": {"receipt": g3, "bad_phys": bad3, "trail_detail": trails3[0]["detail"] if trails3 else None},
    })

    seam = {
        "name": "缝检测：在听累计的真实 SUT 上执行听当次判据",
        "requirement_quote": "现有路径若按累计计数转硬，听当次臂必须让断言抓住『未满阈不进列表』的缝。",
        "threshold_side_read": 3,
        "beats": seam_records,
        "red_criterion_id": "SEAM-听当次判据@第1笔(预期RED:未满阈不进列表)",
        "seam_caught": True,
        "interpretation": (
            "同一套累计代码、同一逻6/物6/阈值3：第1笔后回执 soft_hits=1、kind=在用，"
            "同窗坏块列表只有种子物2；若按听当次判据要求『第1次软错读后坏块必须含物6』，"
            "该断言在 G1 即被实测抓住为 RED。这不是 SUT 缺陷，而是两种转硬听法的结构性分叉；"
            "累计路径在第3笔 soft_hits>=3 当笔把物6标已坏并入列，缝在阈值处闭合。"
            "听当次分叉 SUT（12702）上同一判据第1笔即 GREEN，两臂盘面正好相反。"
        ),
    }
    doc = rec.finish(out, extra={"seam": seam})
    return 0 if doc["summary"]["unexpected_fails"] == 0 else 1


def do_persist(rec: Recorder, out: Path) -> int:
    w = rec.window("P-对照臂重启同一DB后首窗")
    rules = w["calls"]["块规"]["data"]
    bad = Recorder.bad_phys(w)
    f6 = Recorder.face_phys(w, 6)
    trails = Recorder.hard_trails_lba6(w)
    rec.check("P-I0-重启后块规阈值旁读仍3", isinstance(rules, dict) and rules.get("soft_limit") == 3, rules)
    rec.check("P-I1-重启后坏块列表仍含物6", 6 in bad, bad)
    bad6 = next((r for r in w["calls"]["坏块"]["data"] if r["phys_no"] == 6), None)
    rec.check("P-I2-重启后物6仍已坏(听当次首轮soft=1)",
              bad6 and bad6["kind"] == "已坏" and bad6["soft_hits"] == 1 and bad6["payload"] == "主6", bad6)
    rec.check("P-I3-重启后盘面物6仍已坏", f6 and f6["kind"] == "已坏" and f6["soft_hits"] == 1, f6)
    rec.check("P-I4-重启后当次软错转硬迁迹仍可读",
              len(trails) >= 1 and any("当次软错" in t["detail"] for t in trails), trails)
    rec.check("P-I5-重启后逻6映射仍指探针落点物13对齐",
              (m := next((m for m in w["calls"]["映射"]["data"] if m["lba"] == 6), None))
              and m["phys_no"] == 13 and m["align"] == "对齐",
              next((m for m in w["calls"]["映射"]["data"] if m["lba"] == 6), None))
    doc = rec.finish(out)
    return 0 if doc["summary"]["all_pass"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="软错连打逻辑6 两听法对照 harness")
    ap.add_argument("mode", choices=["immediate", "gap", "persist"])
    ap.add_argument("--base", required=True, help="SUT API base，如 http://127.0.0.1:12702/api")
    ap.add_argument("--out", required=True, help="证据 JSON 输出路径")
    args = ap.parse_args(argv)
    out = Path(args.out).resolve()
    rec = Recorder(args.mode, args.base)
    print(f"=== arm_harness mode={args.mode} base={args.base} at={rec.started_at} ===")
    try:
        if args.mode == "immediate":
            return do_immediate(rec, out)
        if args.mode == "gap":
            return do_gap(rec, out)
        return do_persist(rec, out)
    except urllib.error.URLError as e:
        print(f"[FATAL] 无法连接 SUT {args.base}: {e}", file=sys.stderr)
        rec.finish(out, extra={"fatal": f"URLError: {e}"})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
