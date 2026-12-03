# UI 对拍记录与截图 · 软错连打逻辑6

> 题面 UI 前置红项：**「软错读按钮与普通读文案/请求必须可区分；若软错读按钮文案与普通读无法区分，未达阈前对拍先红。」**
> 本记录汇总本轮（2026-12-03 UTC）四层 UI 证据：源码锚点 → 构建产物文案 → 经真实 Web 代理链的同款请求对拍 → 固定口径 PNG/HTML/核对 JSON。
> 所有数字与时间戳抄自 `ui_crosscheck.json`、`截图/截图口径核对.json`、`截图/同窗快照-达阈后.json` 与 `ui_serve.js` 访问日志，未手工估时。

## 0. 链路拓扑（UI 证据与权威库严格隔离）

```
浏览器应访问的前端构建产物（无浏览器沙箱，由脚本按按钮请求体发请求）
  /workspace/frontend/dist  (React 构建：index.html + assets/index-RQf0e9C_.js + index-Bov8xDP8.css)
        │  静态文件 + /api 反向代理（零依赖 Node）
        ▼
  ui_serve.js  监听 127.0.0.1:7700  （本会话重建件，源码见 ../ui_serve.js）
        │  http.request 原样转发 method/headers/body/query
        ▼
  备块楔 API  127.0.0.1:12701  （/workspace/backend 代码，SPAREMAP_DB=/tmp/ui-demo/sparemap.db）
        ▼
  独立演示库 /tmp/ui-demo/sparemap.db（与权威 12700 的 /workspace/data/sparemap.db 完全隔离）
```

- 7700 进程 PID 673（`node ui_serve.js 7700 http://127.0.0.1:12701`，pidfile `/tmp/rev/ui_serve.pid`）；
  12701 进程为本会话用全新种子库拉起（PID 737）。
- 链路自检：`GET http://127.0.0.1:7700/` 返回 dist `index.html`；`GET /assets/index-RQf0e9C_.js` 200；
  `GET /api/块规` 经代理返回 `soft_limit=3`（UI-R0）。`/tmp/rev/ui_serve.log` 留有逐请求 `PROXY/STATIC` 行。

## 1. 第一层：源码双按钮、双文案、请求体可分（U1）

`/workspace/frontend/src/pages/Io.jsx:26-30` 按钮行原文（`nl -ba` 核对）：

```jsx
26  <button onClick={() => run("/读写/写入", { lba: Number(lba), payload })}>写入</button>
27  <button className="ghost" onClick={() => run("/读写/半截", { lba: Number(lba), payload })}>写到一半</button>
28  <button className="ghost" onClick={() => run("/读写/读出", { lba: Number(lba) })}>读出</button>
29  <button className="ghost" onClick={() => run("/读写/读出", { lba: Number(lba), soft: true })}>软错读</button>
30  <button className="ghost" onClick={() => run("/读写/读回", { lba: Number(lba) })}>读回校验</button>
```

- 普通读按钮文案锚点：`>读出</button>`（第 28 行），请求体 **`{lba:Number(lba)}`**（无 soft）。
- 软错读按钮文案锚点：`>软错读</button>`（第 29 行），请求体 **`{lba:Number(lba), soft:true}`**。
- 二者**共用端点 `POST /api/读写/读出`**，但以 `soft` 布尔字段区分，且按钮文案独立、
  回执行渲染 `last.result` tag（`Io.jsx:38`，`软错` / `软错转硬` 以彩色 tag 区分）。
- 结论：文案与请求都可区分，**不触发「共用无法区分→未达阈前对拍先红」**。
  权威执行器 `evidence.json → ui_check.source` 四项布尔（ordinary_button/soft_button/soft_flag/shared_endpoint）
  与断言 U1 同为真。

## 2. 第二层：构建产物同时含两段文案（U2）

线上实际被服务的产物 `frontend/dist/assets/index-RQf0e9C_.js`（177,729 字节，构建时间 2026-12-03 00:03）：

| 字面量 | 出现次数（grep -o） | 含义 |
|---|---|---|
| `软错读` | 1 | 软错读按钮文案被打包进 bundle |
| `读出` | 3 | 普通读按钮文案及相关字面量（含按钮标签）在 bundle 中 |

`ui_crosscheck.json` 的 `UI-R1-构建产物含独立「读出」「软错读」文案` 检查 `ok=true`
（其 `evidence.ui_check.bundle[0]` 记录 `{file:"assets/index-RQf0e9C_.js", 软错读:true, 读出:true}`）。
即：不是只在源码里区分——**部署产物里两个按钮文案都在**。

## 3. 第三层：经 7700 真实 Web 链的 UI 入口对拍（10/10）

执行器：题面自带 `ui_proxy_crosscheck.pyc`（复制为夹具根 `ui_proxy_crosscheck.pyc` 后用
`/workspace/backend/.venv/bin/python -I` 运行；其请求序列严格按 Io.jsx 按钮的真实请求体构造，
Base=`http://127.0.0.1:7700/api`）。产物：**`../ui_crosscheck.json`，`all_ok=true`，
at=2026-12-03T02:55:10Z，finished_at=2026-12-03T02:55:11Z，10 项 checks 全 true**，日志
`/tmp/rev/ui-crosscheck.log` 末行 `UI_CROSSCHECK ALL_PASS`。

| 检查 id | 内容 | 实测关键值 | 结果 |
|---|---|---|---|
| UI-R0 | 代理链可达且阈值=3 | `GET /api/块规 → soft_limit=3`（经 7700→12701） | ✅ |
| UI-R1 | 构建产物含独立「读出」「软错读」文案 | bundle 双文案 | ✅ |
| UI-S1 | 第1次软错读回执（按钮体 `{lba:6,soft:true}`） | `soft_hits=1, kind=在用, result=软错, phys_no=6` @02:55:11Z | ✅ |
| UI-S2 | 第2次 | `soft_hits=2, kind=在用, result=软错` | ✅ |
| UI-S3 | 第3次 | `soft_hits=3, kind=已坏, result=软错转硬` | ✅ |
| UI-S3-坏块 | 达阈后经代理回采坏块全表 | `[物2(旧样2,软0), 物6(主6,软3)]` | ✅ |
| UI-W | 磨损页软错列物6 | `soft_hits=3`（同窗 `/磨损`） | ✅ |
| UI-F | 盘面页物6 | `已坏 · 软3 · lba6 · 对齐 · 主6` | ✅ |
| UI-T | 迁迹页硬标事件 | 首条 `软错转硬 逻6 物6→∅ detail=累计3` | ✅ |
| UI-A4 | 达标后普通「读出」`{lba:6}`（不占软抄序号） | 落点物6、`kind=已坏`、**soft 仍 3**、无 result 判词 | ✅ |

该轮打在当时的全新演示库上；跑完后为满足渲染器「全新演示库再跑同源序列」的前提，
**将 `/tmp/ui-demo/sparemap.db` 重置为全新种子并重启 12701**，再跑第四层。

## 4. 第四层：固定口径同窗采集 + 六张 PNG + HTML + 核对 JSON（13/13）

执行器：题面自带 `render_shots.pyc`（夹具根副本，`python -I` + venv Pillow）。
它在全新 12701 上**经同一个 7700 代理链**重跑 S1/S2/S3 + A4 同源序列，并按固定口径
同窗采集六面、用 Pillow 重绘中文口径图。运行日志 `/tmp/rev/render-shots.log`：

```
COLLECT ALL_PASS (13/13)
RENDER 01-达阈瞬间-坏块列表-固定口径.png 1480x675
RENDER 02-磨损旁读-软错列.png          1480x1148
RENDER 03-盘面-物6格子.png             1560x667
RENDER 04-读写回执-连打按次.png         1480x1199
RENDER 05-迁迹-软错转硬.png            1480x489
RENDER 06-核读-册面投影.png            1480x937
RENDER 达阈固定口径-同窗六面.html
SHOTS_DONE ALL_PASS
```

- 核对产物 **`截图/截图口径核对.json`：`all_ok=true`，at=2026-12-03T02:55:57Z，13 项 G0…G-A4 全 true**：
  G0 题头阈值旁读=3 且未改、G0 基线坏块仅物2；G-S1/S2/S3 回执 1/2/3（第3笔 `已坏·软错转硬`）；
  G-BAD 同窗坏块 `[物2,物6]` 且物6 软3；G-WEAR 磨损物6 软3/已坏；G-FACE 盘面物6
  `已坏/软3/逻6/对齐/gen1/主6`；G-TRAIL 硬标事件唯一（trail id=2，`累计3`，@02:55:56Z）；
  G-VERIFY 核读逻6 投影 `物6·对齐·主6`、12 条投影中含「已坏」字样的 **0** 条；
  G-A4 普通读落点物6 软3 无判词；G-W4 普通读后坏块与 W3 一致；G-TRAIL4 普通读未新增迁迹（仍 1 条）。
- 原始同窗数据：`截图/同窗快照-达阈后.json`（at 02:55:55Z / finished 02:55:57Z；
  `web_origin=http://127.0.0.1:7700`，`upstream=http://127.0.0.1:12701`）。
- 可浏览器打开的同数据页面：`截图/达阈固定口径-同窗六面.html`（13.8 KB，暗色口径排版，
  数据与 PNG/核对 JSON 同源）。
- 六张 PNG 的口径与题面「同一刷新窗对拍」一一对应：
  1. `01-达阈瞬间-坏块列表-固定口径.png` —— 固定口径图①：A3 回执说明 + 坏块全表（物2/物6 同窗），
     红框标注「物6 软3 ← 阈值3 达阈当笔」，并写明两条错账均未发生；
  2. `02-磨损旁读-软错列.png` —— 磨损页全表软错列，物6 行抄 3（与坏块同窗，禁止隔页估时）；
  3. `03-盘面-物6格子.png` —— 盘面块格，物6 = 已坏/主6/逻6/对齐；
  4. `04-读写回执-连打按次.png` —— S1/S2/S3 + 普通读四笔回执逐笔时间戳抄录，
     顶部画出 Io.jsx 五个按钮并高亮「软错读」，标注增格①（第2笔 count=2）与增格②（第3笔达阈）；
  5. `05-迁迹-软错转硬.png` —— 迁迹页硬标事件与种子迁写等；
  6. `06-核读-册面投影.png` —— 核读册面投影，证明只写 `物号·对齐·载荷`、无一把块画成已坏。
- 已用图像读取目检 01、04 两张 PNG：中文无豆腐块、数值与 JSON 一致、配色与前端深色风格同口径。

## 5. 字体与「无浏览器」限制的如实说明

- 沙箱内**没有浏览器二进制**，Playwright 驱动缺少 `libatomic.so.1`，系统也无任何中文字体；
  因此本轮**没有浏览器像素级截图**。题面/夹具自带的 `render_shots.pyc` 本身采用
  「按真实接口 JSON + 前端样式色板用 Pillow 重绘口径图」的方式产出固定口径 PNG
  （图脚注亦如此声明），这是夹具既定的证据形式，不是会话偷换。
- 渲染器要求字体位于 `截图/SimHei.ttf`（首次运行因缺该文件在采集前退出，日志
  `/tmp/rev/render-shots.log` 留有 `缺少字体 .../截图/SimHei.ttf`）。字体从 jsDelivr 镜像
  `https://cdn.jsdelivr.net/gh/StellarCN/scp_zh@master/fonts/SimHei.ttf` 下载，
  先落独立空目录 `/tmp/untrusted-font/`（9,751,960 字节，TrueType magic `00 01 00 00`，
  PIL `ImageFont.truetype` 加载返回 `('SimHei','Regular')` 验证可用），
  再复制到夹具根 `SimHei.ttf` 与 `截图/SimHei.ttf`（后者即渲染实际使用路径，随截图目录留存）。
- 因此 UI 区分度的证据强度为四层叠加：**源码双按钮（可点性与请求体）＋ 部署产物双文案
  （真实 dist）＋ 经 7700 静态/代理链对独立演示库的真实 HTTP 对拍 10/10 ＋ 真实 JSON
  重绘的固定口径图与 13/13 核对**。若后续环境有浏览器，可用 `截图/达阈固定口径-同窗六面.html`
  或直接打开 `http://127.0.0.1:7700/`（服务仍在运行）补拍像素截图，请求序列与本记录相同。

## 6. 关于权威纸面 §9 中两个旧时间戳的说明（防误读）

`../纸面夹具_软错连打逻辑6.md` §9 由 `paper_run.pyc` 渲染，其叙述括号里写的
`ui_crosscheck.json，2026-12-02T16:18:30Z 轮` 与
`截图口径核对.json，2026-12-02T16:28:10Z 轮` 是 **pyc 模板内夹带的夹具作者参考轮次字面量**
（该 md 的表格数据本身是本轮 02:52 真实跑出的）。本轮被引用的两个真实产物时间戳是：

- `ui_crosscheck.json`：`at=2026-12-03T02:55:10Z`，`finished_at=2026-12-03T02:55:11Z`；
- `截图/截图口径核对.json`：`at=2026-12-03T02:55:57Z`（采集窗 02:55:55–57Z）。

一切裁决以 JSON 产物内时间戳与 `/tmp/rev/` 日志为准；旧字面量不影响任何断言结果
（10/10、13/13 均为本轮实跑）。

## 7. 复跑 UI 链

```bash
# 1) 独立演示库 + API（全新种子；勿与 12700 权威库混用）
rm -f /tmp/ui-demo/sparemap.db*
SPAREMAP_DB=/tmp/ui-demo/sparemap.db /workspace/backend/.venv/bin/python -I \
  -m uvicorn app.main:app --host 127.0.0.1 --port 12701 \
  --app-dir /workspace/backend > /tmp/rev/api12701-rerun.log 2>&1 &
# 2) 静态+代理（本目录上级的 ui_serve.js 是重建件，零依赖）
node "/workspace/纸面夹具-软错连打逻辑6/ui_serve.js" 7700 http://127.0.0.1:12701 &
# 3) 入口对拍 10/10
/workspace/backend/.venv/bin/python -I "/workspace/纸面夹具-软错连打逻辑6/ui_proxy_crosscheck.pyc"
# 4) 固定口径图 13/13（需 截图/SimHei.ttf，已随目录提供）
/workspace/backend/.venv/bin/python -I "/workspace/纸面夹具-软错连打逻辑6/render_shots.pyc"
```
