# -*- coding: utf-8 -*-
"""P4 · 我的关注（自选分组）+ 个股研究记录 + JSON 备份恢复 的回归测试。

不联网、不起浏览器：
  - 服务端：/watch 页面、5 个顶栏入口、atlas-watch.js 引入 / 结构 / API、报价接口新字段、行业快照接口
  - 逻辑层：用 node 跑 today/static/atlas-watch.js（mock localStorage）验证迁移 / 分组 / 排序 / 去重 / 记录 / 备份（没有 node 就跳过）
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def _today_app():
    spec = importlib.util.spec_from_file_location("atlas_today_app_p4test", os.path.join(ROOT, "today", "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _stock_app():
    spec = importlib.util.spec_from_file_location("atlas_stock_app_p4test", os.path.join(ROOT, "stock", "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- /watch 页面
def test_watch_page_served_and_structured():
    c = _today_app().app.test_client()
    r = c.get("/watch")
    assert r.status_code == 200
    h = r.get_data(as_text=True)
    for k in ('id="wMain"', 'id="watchTitle"', 'id="watchCounts"', 'id="wgTabs"', 'id="wgManageBtn"',
              'id="wgManage"', 'id="wQ"', 'id="wSug"', 'id="wGroupSel"', 'id="wMeta"', 'id="wTable"',
              'id="wDetail"', 'id="watchSide"', "window.ATLAS_GUIDE", 'id="themeToggle"'):
        assert k in h, k
    # 默认浅色 + 夜版 boot；5 个顶栏入口，/watch 是当前页
    assert "localStorage.getItem('atlas-theme')==='dark'" in h
    assert '<link rel="stylesheet" href="/static/app.css?v=' in h and "/static/watch.js?v=" in h and "/static/atlas-watch.js?v=" in h
    assert h.count('class="topnav"') == 1 and 'href="/watch" class="on"' in h


def test_all_pages_have_watch_nav_and_shared_store():
    for rel in ("today/static/index.html", "today/static/research.html",
                "compare/static/index.html", "stock/static/index.html"):
        h = _read(rel)
        assert 'href="/watch"' in h, rel
        assert "atlas-watch.js" in h, rel
        # 5 个入口顺序：今日 / 看股 / 形态对比 / 我的关注 / 我的研究
        i1 = h.index('href="/home"', h.index('class="topnav"'))
        i2 = h.index("看股", i1)
        i3 = h.index("形态对比", i2)
        i4 = h.index("我的关注", i3)
        i5 = h.index("我的研究", i4)
        assert i1 < i2 < i3 < i4 < i5, rel
    assert "/watch" in _read("compare/app.py")      # /about 文档页导航也有


# ---------------------------------------------------------------- 共享存储层
def test_atlas_watch_js_structure():
    js = _read("today/static/atlas-watch.js")
    for k in ("atlas_watch_v2", "atlas_watch_quotes_v1", "atlas_records_v2",
              "atlas_stock_watch_v1", "atlas_stock_notes_v1", "ssim_saved_v1"):
        assert k in js, k
    for fn in ("function add(", "function remove(", "function move(", "function setGroup(",
               "function addGroup(", "function renameGroup(", "function moveGroup(", "function removeGroup(",
               "function addRecord(", "function updateRecord(", "function deleteRecord(", "function restoreRecord(",
               "function exportObject(", "function validateBackup(", "function importObject(",
               "function bindAdd(", "function syncAdd(", "function setView("):
        assert fn in js, fn
    for tag in ("为什么关注", "当前观察", "数据事实", "风险", "复检条件", "后续跟踪"):
        assert tag in js, tag
    assert "重点关注" in js and "长期观察" in js and "短期观察" in js
    assert "atlas-backup" in js
    # 行情缓存和用户记录分开：quotes 不在 exportObject 里
    i = js.index("function exportObject(")
    blk = js[i:i + 500]
    assert "quotes" not in blk and "records: s.records" in blk


def test_today_page_stars_and_sector_snapshot():
    js = _read("today/static/app.js")
    for k in ("data-wadd", "secxHtml", "/api/sector_stocks", "toggleSector", "AtlasWatch.bindAdd",
              "AtlasWatch.syncAdd", 'class="wadd"'):
        assert k in js, k
    # 涨跌榜行不再整行是 <a>（☆ 按钮不能嵌在链接里）
    assert '<a class="rk" href=' not in js
    assert 'class="rkn"' in js


def test_stock_page_uses_shared_watch_and_records():
    js = _read("stock/static/app.js")
    h = _read("stock/static/index.html")
    assert "AtlasWatch" in js and "recordsOf" in js and "addRecord" in js and "updateRecord" in js
    assert "atlas_stock_watch_v1" not in js and "atlas_stock_notes_v1" not in js   # 旧键只在 atlas-watch.js 里做迁移
    for k in ('id="noteTags"', 'id="noteCancel"', 'class="wtag-row"', 'id="stockNotes"', 'id="noteSave"', 'id="noteText"'):
        assert k in h, k
    assert 'href="/watch"' in h


def test_compare_page_watch_button():
    js = _read("compare/static/app.js")
    assert 'id="watchbtn"' in js and 'data-wlabel="关注"' in js
    assert "AtlasWatch.bindAdd" in js and "AtlasWatch.syncAdd" in js
    assert "data-wadd=\"${esc(s2.code)}\"" in js or "data-wadd=\"${esc(m.code)}\"" in js


def test_research_page_backup_ui():
    h = _read("today/static/research.html")
    js = _read("today/static/research.js")
    for k in ('id="bkExport"', 'id="bkFile"', 'id="backup"', 'id="rWatch"', 'id="rNotes"', 'id="rSaved"'):
        assert k in h, k
    for k in ("exportObject", "importObject", "validateBackup", "atlas-watch.js"):
        assert k in js or k in h, k
    assert "atlas_watch_v2" in js or "AtlasWatch" in js


# ---------------------------------------------------------------- 接口
def test_quotes_api_has_new_fields():
    c = _stock_app().app.test_client()
    j = c.get("/api/quotes?codes=usAAPL,sz300979,not_a_code").get_json()
    assert j["ok"] and j["n"] == 2
    by = {q["code"]: q for q in j["quotes"]}
    q = by["sz300979"]
    for k in ("ret5", "ret20", "industry", "sw2", "amt_yi"):
        assert k in q, k
    assert q["industry"] == "纺织服饰" and q["ret5"] is not None
    assert q["amt_yi"] is not None and q["amt_yi"] > 0          # 收盘 × 成交量（估算）
    assert by["usAAPL"]["industry"] is None and by["usAAPL"]["amt_yi"] is None   # 缺就 null，不填 0
    assert by["usAAPL"]["ret5"] is not None


def test_sector_stocks_api():
    c = _today_app().app.test_client()
    r = c.get("/api/sector_stocks?name=%E8%AE%A1%E7%AE%97%E6%9C%BA&n=3")
    j = r.get_json()
    assert r.status_code == 200 and j["ok"] is True
    assert j["name"] == "计算机" and len(j["rows"]) == 3 and j["n"] >= 3
    pcts = [x["pct"] for x in j["rows"]]
    assert pcts == sorted(pcts, reverse=True)
    for x in j["rows"]:
        assert x["code"].startswith(("sh", "sz", "bj")) and len(x["code6"]) == 6 and x["name"]
    assert "snapshot" in j and j["snapshot"].get("date")
    # 上限 12；没这个行业 → 空列表而不是报错；缺 name → 400
    j2 = c.get("/api/sector_stocks?name=%E8%AE%A1%E7%AE%97%E6%9C%BA&n=99").get_json()
    assert len(j2["rows"]) <= 12
    j3 = c.get("/api/sector_stocks?name=%E4%B8%8D%E5%AD%98%E5%9C%A8%E7%9A%84%E8%A1%8C%E4%B8%9A").get_json()
    assert j3["ok"] is True and j3["rows"] == []
    assert c.get("/api/sector_stocks").status_code == 400


# ---------------------------------------------------------------- 逻辑（node）
_NODE_HARNESS = r'''
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const src = fs.readFileSync(process.argv[2], 'utf8');
const store = {};
const sandbox = {
  console,
  localStorage: {
    getItem: k => (Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
    removeItem: k => { delete store[k]; }
  }
};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(src, sandbox);
const AW = sandbox.AtlasWatch;
assert.ok(AW, 'AtlasWatch missing');

/* ---- 1) 旧版扁平自选 / 观察记录 → 自动迁移 ---- */
store['atlas_stock_watch_v1'] = JSON.stringify([
  { code: 'sz300979', name: '华利集团', market: 'cn', added: 1700000000000 },
  { code: 'sh600519', name: '贵州茅台', market: 'cn' }
]);
store['atlas_stock_notes_v1'] = JSON.stringify([
  { id: 'n1', code: 'sz300979', name: '华利集团', text: '旧的观察记录', at: '2026-01-01T00:00:00.000Z' }
]);
assert.strictEqual(AW.total(), 2);
assert.strictEqual(JSON.stringify(AW.groups().map(g => g.name)), JSON.stringify(['重点关注', '长期观察', '短期观察']));
assert.strictEqual(JSON.stringify(AW.groups()[0].codes), JSON.stringify(['sz300979', 'sh600519']));
assert.strictEqual(AW.records().length, 1);
assert.strictEqual(AW.records()[0].text, '旧的观察记录');
assert.strictEqual(JSON.stringify(AW.records()[0].tags), '[]');
assert.strictEqual(AW.records()[0].upd, null);
assert.ok(JSON.parse(store['atlas_watch_v2']).v === 2);

/* ---- 2) 添加 / 去重 / 跨组移动 ---- */
let r = AW.add('sz300979', '华利集团');
assert.strictEqual(r.ok, false); assert.strictEqual(r.why, 'dup');       // 同组重复 → 拒绝
assert.strictEqual(AW.total(), 2);
const g2 = AW.groups()[1].id;
r = AW.add('sz300979', '华利集团', { groupId: g2 });                      // 别的组已存在 → 移过去
assert.strictEqual(r.ok, true); assert.strictEqual(r.moved, true);
assert.strictEqual(AW.groupOf('sz300979').id, g2);
assert.strictEqual(AW.total(), 2);
r = AW.add('sz300979', '华利集团', { groupId: g2 });
assert.strictEqual(r.ok, false);                                           // 再重复 → 拒绝
r = AW.add('usAAPL', 'Apple Inc.');
assert.strictEqual(r.ok, true); assert.strictEqual(AW.groupOf('usAAPL').name, '重点关注');

/* ---- 3) 股票顺序 / 分组顺序 / 改名 / 删除分组（股票不丢） ---- */
assert.strictEqual(JSON.stringify(AW.groups()[0].codes), JSON.stringify(['usAAPL', 'sh600519']));
assert.strictEqual(AW.move('sh600519', -1).ok, true);
assert.strictEqual(JSON.stringify(AW.groups()[0].codes), JSON.stringify(['sh600519', 'usAAPL']));
assert.strictEqual(AW.move('sh600519', -1).ok, false);                    // 到顶
r = AW.addGroup('右侧观察'); assert.strictEqual(r.ok, true);
assert.strictEqual(AW.addGroup('右侧观察').ok, false);                     // 同名
assert.strictEqual(AW.addGroup('  ').ok, false);
assert.strictEqual(AW.renameGroup(r.group.id, '右侧观察2').ok, true);
assert.strictEqual(AW.renameGroup(r.group.id, '重点关注').ok, false);      // 和其它组重名
assert.strictEqual(AW.moveGroup(r.group.id, -1).ok, true);                 // 上移一位
assert.strictEqual(AW.groups()[2].id, r.group.id);
assert.strictEqual(AW.setGroup('usAAPL', r.group.id).ok, true);
assert.strictEqual(AW.groupOf('usAAPL').id, r.group.id);
const rm = AW.removeGroup(r.group.id);
assert.strictEqual(rm.ok, true); assert.strictEqual(rm.moved, 1);
assert.ok(AW.isWatched('usAAPL'));                                         // 删除分组不丢股票
assert.strictEqual(AW.groupOf('usAAPL').id, AW.groups()[0].id);
assert.strictEqual(AW.removeGroup(AW.groups()[0].id).ok, true);
assert.strictEqual(AW.removeGroup(AW.groups()[0].id).ok, true);
assert.strictEqual(AW.removeGroup(AW.groups()[0].id).ok, false);           // 最后一组不能删
assert.strictEqual(AW.groups().length, 1);

/* ---- 4) 视图记忆（分组 / 排序 / 选中） ---- */
AW.setView({ group: 'all', sort: 'chg', sel: 'usAAPL' });
AW.reload();
assert.strictEqual(AW.view().sort, 'chg');
assert.strictEqual(AW.view().sel, 'usAAPL');
assert.strictEqual(AW.view().group, 'all');
AW.setView({ sort: 'nonsense' });
assert.strictEqual(AW.view().sort, 'chg');                                  // 非法值忽略

/* ---- 5) 研究记录：新增 / 改 / 删 / 恢复；按时间倒序 ---- */
const rec = AW.addRecord('sz300979', '华利集团', '  为什么关注：代工龙头  ', ['why', 'bogus']);
assert.ok(rec && rec.text === '为什么关注：代工龙头');
assert.strictEqual(JSON.stringify(rec.tags), JSON.stringify(['why']));                                  // 未知标签丢弃
assert.strictEqual(AW.addRecord('sz300979', 'x', '   ', []), null);         // 空文本拒绝
assert.strictEqual(AW.recordsOf('sz300979').length, 2);                     // 含迁移来的 n1
const up = AW.updateRecord(rec.id, { text: '改过的正文', tags: ['risk', 'data'] });
assert.strictEqual(up.text, '改过的正文'); assert.strictEqual(JSON.stringify(up.tags), JSON.stringify(['risk', 'data'])); assert.ok(up.upd);
const del = AW.deleteRecord(rec.id);
assert.ok(del); assert.strictEqual(AW.recordsOf('sz300979').length, 1);
assert.strictEqual(AW.restoreRecord(del), true);
assert.strictEqual(AW.recordsOf('sz300979').length, 2);
assert.strictEqual(AW.restoreRecord(del), false);                          // 不能恢复两次

/* ---- 6) 行情缓存单独存；备份不含行情 ---- */
AW.saveQuotes({ sz300979: { code: 'sz300979', price: 41.8, chg_pct: 2.28, ret5: 1.7, ret20: 10.67, industry: '纺织服饰', amt_yi: 1.35, date: '2026-12-30' } });
assert.strictEqual(AW.getQuote('sz300979').industry, '纺织服饰');
assert.ok(AW.quotesAt());
assert.ok(store['atlas_watch_quotes_v1']);
const bk = AW.exportObject();
assert.strictEqual(bk.kind, 'atlas-backup'); assert.strictEqual(bk.app, 'a-share-atlas');
assert.ok(!('quotes' in bk)); assert.ok(Array.isArray(bk.records));
assert.strictEqual(AW.validateBackup({}).ok, false);
assert.strictEqual(AW.validateBackup({ kind: 'atlas-backup' }).ok, false);
assert.strictEqual(AW.validateBackup(bk).ok, true);

/* ---- 7) 清空后从备份恢复 ---- */
const totalBefore = AW.total(), recBefore = AW.records().length, codeBefore = AW.allCodes().slice();
['atlas_watch_v2', 'atlas_records_v2'].forEach(k => delete store[k]);
AW.reload();
assert.notStrictEqual(AW.total(), totalBefore);                             // 现在空了
const im = AW.importObject(JSON.parse(JSON.stringify(bk)));
assert.strictEqual(im.ok, true);
assert.strictEqual(AW.total(), totalBefore);
assert.strictEqual(AW.records().length, recBefore);
assert.strictEqual(JSON.stringify(AW.allCodes()), JSON.stringify(codeBefore));
assert.strictEqual(AW.importObject({ kind: 'nope' }).ok, false);

/* ---- 8) 坏数据不炸 ---- */
store['atlas_watch_v2'] = '{oops';
AW.reload();
assert.ok(AW.groups().length >= 1);                                          // 回退成默认分组
store['atlas_records_v2'] = 'not json';
AW.reload();
assert.ok(Array.isArray(AW.records()));

/* ---- 9) 上限：最多 80 只 ---- */
['atlas_watch_v2', 'atlas_records_v2', 'atlas_stock_watch_v1', 'atlas_stock_notes_v1'].forEach(k => delete store[k]);
AW.reload();
assert.strictEqual(AW.total(), 0);
let added = 0;
for (let i = 0; i < 90; i++) { if (AW.add('sh60' + String(1000 + i)).ok) added++; }
assert.strictEqual(added, 80);
assert.strictEqual(AW.total(), 80);
assert.strictEqual(AW.add('sh999999').why, 'max');

console.log('NODE_OK');
'''


def test_atlas_watch_store_logic_with_node():
    node = shutil.which("node")
    if not node:
        return  # 没有 node 的环境跳过（逻辑也由 Playwright 冒烟覆盖）
    with tempfile.TemporaryDirectory() as td:
        hp = os.path.join(td, "harness.js")
        with open(hp, "w", encoding="utf-8") as fh:
            fh.write(_NODE_HARNESS)
        p = subprocess.run([node, hp, os.path.join(ROOT, "today", "static", "atlas-watch.js")],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert p.returncode == 0, (p.stdout[-2000:], p.stderr[-2000:])
        assert "NODE_OK" in p.stdout
