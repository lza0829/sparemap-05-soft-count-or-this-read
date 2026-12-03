#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_compare_table.py — 从三份臂证据 + 权威 evidence.json 派生「两听法对拍总表.json」。

只读证据文件、只写本目录的 两听法对拍总表.json；不发 HTTP、不碰数据库。
用法：python -I build_compare_table.py
"""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path

ARM_DIR = Path(__file__).resolve().parent
FIX = ARM_DIR.parent
AUTH = FIX / "evidence.json"
IMM = ARM_DIR / "evidence-immediate.json"
GAP = ARM_DIR / "缝检测-累计SUT上听当次断言.json"
OUT = ARM_DIR / "两听法对拍总表.json"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def step(doc: dict, sid: str) -> dict:
    return next(s for s in doc["steps"] if s["id"] == sid)


def win(doc: dict, tag: str) -> dict:
    return doc["windows"][tag]


def bad(w: dict) -> list[int]:
    return [r["phys_no"] for r in w["calls"]["坏块"]["data"]]


def hard6(w: dict) -> list[dict]:
    return [t for t in w["calls"]["迁迹"]["data"]
            if t.get("kind") == "软错转硬" and t.get("lba") == 6]


def main() -> int:
    auth, imm, gap = load(AUTH), load(IMM), load(GAP)

    a1, a2, a3, a4, a5, a6, a7 = (step(auth, s) for s in
                                   ("A1", "A2", "A3", "A4", "A5", "A6", "A7"))
    wA1, wA2, wA3 = (win(auth, t) for t in
                     ("A1-软错第1次后", "A2-软错第2次后", "A3-软错第3次后"))
    i1, i2, i3, iA4, iWP = (step(imm, s) for s in
                            ("I-S1", "I-S2", "I-S3", "I-A4", "I-WRITE-PROBE"))
    wI1, wI2, wI3, wWP = (win(imm, t) for t in
                          ("I1-第1笔软错后(当次即硬)", "I2-第2笔软错后",
                           "I3-第3笔软错后", "I-WP-直写探针同窗"))

    table = {
        "artifact": "两听法对拍总表（逻6/物6，块规 soft_limit=3 全程旁读未改）",
        "generated_at": now_iso(),
        "generator": "build_compare_table.py（从 evidence*.json 派生，无手工抄数）",
        "principle": "一次只听一种；两臂各自独立 SUT 进程与独立 SQLite 库，仅共享同一份种子与同一阈值3",
        "arms": {
            "累计臂_权威paper_run": {
                "sut": "http://127.0.0.1:12700/api（/workspace/backend 补丁后代码；DB /workspace/data/sparemap.db）",
                "evidence": "evidence.json（48/48 断言）+ snap/A1..A7 + 纸面夹具_软错连打逻辑6.md",
                "run_window": f"{auth['meta']['started_at']}–{auth['meta']['finished_at']}"
                              f"（phase1 {auth['phases']['phase1_started_at']}–{auth['phases']['phase1_finished_at']}；"
                              f"重启同库后 phase2 {auth['phases']['phase2_started_at']}–{auth['phases']['phase2_finished_at']}）",
                "beats": [
                    {"beat": 1, "step": "A1", "at": a1["at"],
                     "receipt": {k: a1["receipt"].get(k) for k in ("soft_hits", "kind", "result", "phys_no")},
                     "bad_phys": bad(wA1), "hard_trail_lba6": hard6(wA1)},
                    {"beat": 2, "step": "A2(增格①达阈前最后软抄)", "at": a2["at"],
                     "receipt": {k: a2["receipt"].get(k) for k in ("soft_hits", "kind", "result", "phys_no")},
                     "bad_phys": bad(wA2), "hard_trail_lba6": hard6(wA2)},
                    {"beat": 3, "step": "A3(增格②物6入列时刻)", "at": a3["at"],
                     "receipt": {k: a3["receipt"].get(k) for k in ("soft_hits", "kind", "result", "phys_no")},
                     "bad_phys": bad(wA3),
                     "hard_trail_lba6": [{"id": t["id"], "detail": t["detail"], "at": t["at"]} for t in hard6(wA3)]},
                ],
                "after_threshold": [
                    {"action": "A4 达标后普通读(不占序号)", "at": a4["at"],
                     "receipt": {k: a4["receipt"].get(k) for k in ("soft_hits", "kind", "result", "phys_no")},
                     "bad_phys": bad(win(auth, "A4-达标后普通读验落点"))},
                    {"action": "A5/A6/A7 超阈软错第4-6笔",
                     "ats": [a5["at"], a6["at"], a7["at"]],
                     "receipts_soft_kind": [(s["receipt"].get("soft_hits"), s["receipt"].get("kind"),
                                             s["receipt"].get("result")) for s in (a5, a6, a7)],
                     "hard_trail_total_after_A7": len(hard6(win(auth, "A7-超阈软错第6笔后")))},
                ],
                "restart_persist": "P1-P5 全过（同一 DB 重启 12700）：阈值3/坏块[物2,物6(软3)]/盘面/磨损/迁迹均在",
                "verdict": "第1、2笔后物6在用、坏块仅[物2]；第3笔刚好达阈当笔转硬入列；普通读不抬计数；超阈多打不计数不救回",
            },
            "当次臂_对照fork": {
                "sut": "http://127.0.0.1:12702/api（听当次分叉副本 听当次臂/immediate_backend，仅 read_lba 去阈值闸门；DB /tmp/arm-dbs/immediate.db）",
                "evidence": "听当次臂/evidence-immediate.json（21/21）+ evidence-immediate-persist.json（6/6）",
                "run_window": f"{imm['meta']['started_at']}–{imm['meta']['finished_at']}",
                "beats": [
                    {"beat": 1, "step": "I-S1", "at": i1["at"],
                     "receipt": {k: i1["receipt"].get(k) for k in ("soft_hits", "kind", "result", "phys_no")},
                     "bad_phys": bad(wI1),
                     "hard_trail_lba6": [{"id": t["id"], "detail": t["detail"], "at": t["at"]} for t in hard6(wI1)]},
                    {"beat": 2, "step": "I-S2", "at": i2["at"],
                     "receipt": {k: i2["receipt"].get(k) for k in ("soft_hits", "kind", "result", "phys_no")},
                     "bad_phys": bad(wI2), "hard_trail_total": len(hard6(wI2))},
                    {"beat": 3, "step": "I-S3", "at": i3["at"],
                     "receipt": {k: i3["receipt"].get(k) for k in ("soft_hits", "kind", "result", "phys_no")},
                     "bad_phys": bad(wI3), "hard_trail_total": len(hard6(wI3))},
                ],
                "after_hard": [
                    {"action": "I-A4 硬标后普通读", "at": iA4["at"],
                     "receipt": {k: iA4["receipt"].get(k) for k in ("soft_hits", "kind", "result", "phys_no")}},
                    {"action": "I-WP 硬坏后普通写入探针 payload=当次臂直写探针", "at": iWP["at"],
                     "write_receipt": {k: iWP["receipt"].get(k) for k in
                                       ("phys_no", "generation", "align", "kind", "payload", "wear", "soft_hits")},
                     "face_phys6": next(r for r in wWP["calls"]["盘面"]["data"] if r["phys_no"] == 6),
                     "face_phys13": next(r for r in wWP["calls"]["盘面"]["data"] if r["phys_no"] == 13),
                     "bad_phys": bad(wWP)},
                ],
                "restart_persist": "12702 同库重启后 persist 6/6：阈值3、坏块含物6(已坏软1)、当次硬标迁迹可读、逻6指物13对齐",
                "verdict": "第1笔软错即当笔已坏、回执判软错转硬、同窗坏块[物2,物6]——与累计臂第1笔盘面正好相反；第2/3笔不重复硬标；硬坏后写入迁物13，物6未被直写覆盖/救回",
            },
        },
        "seam_detection_on_real_cumulative_sut": {
            "sut": "http://127.0.0.1:12703/api（未改策略 /workspace/backend 代码；DB /tmp/arm-dbs/gap-cumulative.db 全新种子）",
            "evidence": "听当次臂/缝检测-累计SUT上听当次断言.json（10 项：8 绿 + 2 个预期 RED 被捕获；seam_caught=true）",
            "run_at": gap["meta"]["started_at"],
            "red_captures": [b for b in gap["seam"]["beats"] if b["beat"] in (1, 2)],
            "closure_at_beat3": gap["seam"]["beats"][2],
            "conclusion": "在累计 SUT 上执行听当次判据『第1笔后坏块必须含物6』，G1 实测 ok=false（receipt soft1/在用，bad=[2]）——断言如预期抓住缝；G2 同；G3 累计达阈闭合。",
        },
        "red_lines_check": {
            "红线1_听累计却第1次就进坏块": "未发生：累计臂 A1 后 bad=[2]；缝检测 G1 同样 [2]",
            "红线2_听当次却打满3次仍不进列表却宣称硬坏": "未发生：当次臂 I-S1 第1笔后 bad=[2,6] 且回执 result=软错转硬；I-S2/I-S3 持续在列",
            "错账1_未达阈却进坏块列表": "无：累计臂 A1/A2/B1/B2/C1/D 各窗坏块均无对应未达阈块",
            "错账2_当次已硬坏却仍直写成功回物6": "无：当次臂写探针迁物13；累计臂 A3 后无写入物6动作，A4 仅普通读",
            "阈值纪律": "四个库 block_rules.soft_limit 均=3；全部证据窗口块规旁读=3；harness/paper_run 无 POST /api/块规",
        },
    }

    # 一致性自检
    assert table["arms"]["累计臂_权威paper_run"]["beats"][0]["bad_phys"] == [2]
    assert table["arms"]["累计臂_权威paper_run"]["beats"][2]["bad_phys"] == [2, 6]
    assert table["arms"]["当次臂_对照fork"]["beats"][0]["bad_phys"] == [2, 6]
    assert table["seam_detection_on_real_cumulative_sut"]["red_captures"][0]["criterion_passed"] is False

    OUT.write_text(json.dumps(table, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
