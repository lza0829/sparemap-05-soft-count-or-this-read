#!/usr/bin/env bash
# run_arm_evidence.sh — 软错连打逻辑6「听当次臂 + 缝检测」一键复跑
#
# 做的事：
#   1) 用 pidfile 停掉本脚本此前启动的 12702/12703 实例（只杀显式 PID，不用 pkill/进程扫描）；
#   2) 删除两个臂的独立库，得到全新种子（块规 soft_limit=3）；
#   3) 启动 12702=听当次策略分叉（听当次臂/immediate_backend），12703=真实累计代码；
#   4) 依次跑 immediate / gap harness，写出三份证据 JSON；
#   5) 重启 12702（同一 DB 不删）跑 persist。
#
# 安全纪律：只经 HTTP 打 SUT；不直接改库；不调用 POST /api/块规。
# 用法：bash run_arm_evidence.sh
set -u

FIX="/workspace/纸面夹具-软错连打逻辑6"
VENV="/workspace/backend/.venv/bin/python"
DBDIR="/tmp/arm-dbs"
LOGDIR="/tmp/rev"
PID12702="$LOGDIR/arm12702.pid"
PID12703="$LOGDIR/arm12703.pid"

mkdir -p "$DBDIR" "$LOGDIR"

stop_pidfile() {
  local pf="$1"
  if [ -f "$pf" ]; then
    local pid
    pid="$(cat "$pf" 2>/dev/null || true)"
    if [ -n "${pid:-}" ] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      for _ in 1 2 3 4 5; do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
      kill -9 "$pid" 2>/dev/null || true
    fi
    rm -f "$pf"
  fi
}

echo "== [1/6] 清理旧臂进程与库 =="
stop_pidfile "$PID12702"
stop_pidfile "$PID12703"
rm -f "$DBDIR/immediate.db" "$DBDIR/immediate.db-wal" "$DBDIR/immediate.db-shm" \
      "$DBDIR/gap-cumulative.db" "$DBDIR/gap-cumulative.db-wal" "$DBDIR/gap-cumulative.db-shm"

echo "== [2/6] 启动 12702 听当次分叉 SUT =="
cd "$FIX/听当次臂/immediate_backend" || exit 1
SPAREMAP_DB="$DBDIR/immediate.db" nohup "$VENV" -I -m uvicorn app.main:app \
  --host 127.0.0.1 --port 12702 > "$LOGDIR/arm12702.log" 2>&1 &
echo $! > "$PID12702"

echo "== [3/6] 启动 12703 累计缝检测 SUT（真实 backend 代码） =="
cd /workspace/backend || exit 1
SPAREMAP_DB="$DBDIR/gap-cumulative.db" nohup "$VENV" -I -m uvicorn app.main:app \
  --host 127.0.0.1 --port 12703 > "$LOGDIR/arm12703.log" 2>&1 &
echo $! > "$PID12703"

echo "== 等待健康检查 =="
for i in $(seq 1 30); do
  h2="$(curl -sS --max-time 3 http://127.0.0.1:12702/api/健康 2>/dev/null || true)"
  h3="$(curl -sS --max-time 3 http://127.0.0.1:12703/api/健康 2>/dev/null || true)"
  if [ -n "$h2" ] && [ -n "$h3" ]; then echo "both SUTs up after ${i}s"; break; fi
  sleep 1
done
curl -sS http://127.0.0.1:12702/api/坏块 >/dev/null && echo "12702 坏块可读"
curl -sS http://127.0.0.1:12703/api/坏块 >/dev/null && echo "12703 坏块可读"

echo "== [4/6] 听当次臂 harness（期望 21/21） =="
"$VENV" -I "$FIX/听当次臂/arm_harness.py" immediate \
  --base http://127.0.0.1:12702/api \
  --out "$FIX/听当次臂/evidence-immediate.json" \
  2>&1 | tee "$LOGDIR/arm-immediate.log"
IMM_RC=${PIPESTATUS[0]}

echo "== [5/6] 缝检测 harness（期望 2 个预期 RED 被抓住，退出码 0） =="
"$VENV" -I "$FIX/听当次臂/arm_harness.py" gap \
  --base http://127.0.0.1:12703/api \
  --out "$FIX/听当次臂/缝检测-累计SUT上听当次断言.json" \
  2>&1 | tee "$LOGDIR/arm-gap.log"
GAP_RC=${PIPESTATUS[0]}

echo "== [6/6] 重启 12702（同一 DB）跑持久核对（期望 6/6） =="
stop_pidfile "$PID12702"
cd "$FIX/听当次臂/immediate_backend" || exit 1
SPAREMAP_DB="$DBDIR/immediate.db" nohup "$VENV" -I -m uvicorn app.main:app \
  --host 127.0.0.1 --port 12702 > "$LOGDIR/arm12702-restart.log" 2>&1 &
echo $! > "$PID12702"
for i in $(seq 1 30); do
  h2="$(curl -sS --max-time 3 http://127.0.0.1:12702/api/健康 2>/dev/null || true)"
  [ -n "$h2" ] && { echo "12702 restarted after ${i}s"; break; }
  sleep 1
done
"$VENV" -I "$FIX/听当次臂/arm_harness.py" persist \
  --base http://127.0.0.1:12702/api \
  --out "$FIX/听当次臂/evidence-immediate-persist.json" \
  2>&1 | tee "$LOGDIR/arm-immediate-persist.log"
PERS_RC=${PIPESTATUS[0]}

# 重新生成两听法对拍总表（从三份证据派生）
"$VENV" -I "$FIX/听当次臂/build_compare_table.py"
BUILD_RC=$?

echo
echo "DONE: immediate_rc=$IMM_RC gap_rc=$GAP_RC persist_rc=$PERS_RC build_rc=$BUILD_RC"
echo "证据目录：$FIX/听当次臂/"
echo "服务保留运行：12702 pid=$(cat "$PID12702" 2>/dev/null)，12703 pid=$(cat "$PID12703" 2>/dev/null)"
exit $(( IMM_RC != 0 || GAP_RC != 0 || PERS_RC != 0 || BUILD_RC != 0 ))
