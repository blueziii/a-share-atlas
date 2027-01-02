# -*- coding: utf-8 -*-
"""A股图鉴 · 个股公告数据层（P5）

数据源（官方披露渠道；2027-01-01 实测可用，实测细节见 docs/p5-announce.md）：
  · 巨潮资讯网 cninfo.com.cn —— **主源**：`POST /new/hisAnnouncement/query`（按股票查全部历史 + PDF 链接，约 0.1s/页）
    组织码用 `POST /new/information/topSearch/query?keyWord=` 查（深市 gssz / 沪市 gssh / 科创板 gshk / 北交所 gfbj）
  · 上交所 sse.com.cn —— 辅源（仅沪市）：`GET query.sse.com.cn/security/stock/queryCompanyBulletin.do`（jsonp，~1.2s）
  · 深交所 szse.cn —— 辅源（仅深市）：`POST www.szse.cn/api/disc/announcement/annList`（channelCode=listedNotice_disc，~2s）
  · 北交所 bse.cn —— 官网接口要 companyCd + disclosureType + xxfcbj 等内部参数，本轮不接；北交所公告用巨潮（orgId 前缀 gfbj）覆盖

存储（全部在 data/announce/，data/ 已 gitignore，不进仓库）：
  data/announce/<code>.json   {v, code, code6, name, orgId, updated, sources{...}, items[...], summaries{...}}
     items 按 published_at 倒序；同一公告跨来源合并成一条（ids 里记各来源的 id）
  PDF 不落盘：按需下载到内存 → pypdf 抽文本 → 规则摘要 → 摘要（含原文逐字引用）存进 summaries[id]

约定：
  · 缺数据就是 null / 空，不补 0；抓取/解析失败都写进 sources[src].error 或 summary.status，不伪造
  · 分类是「按公告类型的关键词规则」——不是利好利空判断
  · 摘要 = 抽取式（逐字引用原文句子 + 数字），方法名 method='extract-v1'，一切以原文为准
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data", "announce")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

_LOCK = threading.RLock()
_SESSION = None

# 审计修复 #2：per-code 事务锁 —— 包住整个 load→网络→merge→save，
# 防止 refresh 与 summary_for（或两个 refresh）并发时互相整库覆盖。
_CODE_LOCKS: dict[str, threading.RLock] = {}
_CODE_LOCKS_GUARD = threading.Lock()

# 审计修复 #7：公告时间一律按东八区解释/输出，不依赖机器时区。
_TZ8 = timezone(timedelta(hours=8))


def _code_lock(code: str) -> threading.RLock:
    with _CODE_LOCKS_GUARD:
        lk = _CODE_LOCKS.get(code)
        if lk is None:
            lk = _CODE_LOCKS[code] = threading.RLock()
        return lk


def _sess():
    global _SESSION
    with _LOCK:
        if _SESSION is None:
            s = requests.Session()
            s.headers.update({"User-Agent": UA})
            _SESSION = s
    return _SESSION


def _now():
    return datetime.now(_TZ8).isoformat(timespec="seconds")


def _today():
    return datetime.now(_TZ8).strftime("%Y-%m-%d")


# =====================================================================
# 1) 分类：按公告标题的关键词规则（顺序 = 优先级）
# =====================================================================
CATS = {
    "fin": "财务与业绩",
    "biz": "重大经营",
    "equity": "股权与资本运作",
    "dividend": "分红与股本",
    "gov": "公司治理",
    "risk": "风险事项",
    "other": "其他重要事项",
}
CAT_ORDER = ["fin", "biz", "equity", "dividend", "gov", "risk", "other"]
# 「重要程度」只是按公告类型分组：重大类 vs 例行类。不是好坏判断，也不是推荐。
TIER_MAJOR_CATS = {"fin", "biz", "equity", "dividend", "risk"}

# (category, subtype, regex)。**按顺序匹配，先命中先得**：风险在最前（立案/问询/质押…），
# 其次分红、股权资本、财务、经营、治理，最后 other。
# 审计修复 #11：风险规则挪到 fin 之前（与上面的优先级注释一致）；删除后面重复的「审计报告」死规则。
_RULES = [
    ("risk", "立案/处罚/监管", r"立案|行政处罚|处罚决定|警示函|监管函|问询函|关注函|监管工作函|纪律处分|通报批评|公开谴责|监管措施|监管警示"),
    ("risk", "诉讼/仲裁", r"诉讼|仲裁|判决|裁定"),
    ("risk", "违约/逾期", r"债务违约|违约|逾期|无法兑付|不能偿付"),
    ("risk", "冻结/拍卖", r"冻结|司法拍卖|司法处置"),
    ("risk", "退市/风险警示", r"退市|终止上市|风险警示|暂停上市"),
    ("risk", "股份质押", r"质押"),
    ("risk", "风险提示", r"风险提示|重大风险|风险公告"),
    ("risk", "资金占用/违规", r"资金占用|违规担保|非经营性资金|违规"),
    ("risk", "诉讼保全/失信", r"失信|限制消费|被执行"),
    ("fin", "审计/专项说明", r"审计报告|审阅报告|鉴证报告|专项说明|汇总表|内部控制评价|内部控制审计"),
    ("dividend", "利润分配/分红", r"利润分配|现金分红|分红|派息|送红股|送股|权益分派|权益分配"),
    ("dividend", "资本公积转增", r"资本公积|转增"),
    ("dividend", "股权登记/除权除息", r"股权登记|除权除息"),
    ("dividend", "限售解禁", r"限售股.*上市流通|限售股份上市流通|解除限售|限售股解禁|解禁"),
    ("dividend", "股本变动", r"股本变动|股份变动|注册资本.*变更|总股本.*变更"),
    ("equity", "增持", r"增持"),
    ("equity", "减持", r"减持"),
    ("equity", "股份回购", r"回购"),
    ("equity", "定向增发/发行股份", r"向特定对象发行|非公开发行|定向增发|发行股份|向不特定对象发行"),
    ("equity", "可转债/可交换债", r"可转换公司债券|可交换公司债券|可转债"),
    ("equity", "债券融资", r"中期票据|超短期融资券|短期融资券|公司债券|债券发行|债券.*发行结果"),
    ("equity", "股权转让/收购", r"股权转让|协议转让|收购|要约收购|权益变动|股份转让"),
    ("equity", "资产重组", r"重大资产重组|资产重组|资产置换|发行股份购买资产|分拆上市|分拆"),
    ("equity", "股权激励/员工持股", r"股权激励|员工持股|限制性股票|股票期权"),
    ("equity", "对外投资", r"对外投资|投资进展|对外投资进展|设立.*公司|增资|出资"),
    ("equity", "出售资产", r"出售资产|转让.*股权|挂牌转让"),
    ("fin", "年度报告", r"年度报告|年报"),
    ("fin", "半年度报告", r"半年度报告|半年报"),
    ("fin", "季度报告", r"季度报告|季报"),
    ("fin", "业绩预告", r"业绩预告|业绩预增|业绩预减|业绩预亏|业绩预盈"),
    ("fin", "业绩快报", r"业绩快报"),
    ("fin", "业绩修正", r"业绩修正|业绩更正|业绩预告修正"),
    ("fin", "业绩说明会", r"业绩说明会"),
    ("fin", "减值/计提", r"计提.*减值|资产减值|商誉减值|减值准备|计提"),
    ("fin", "会计政策/差错", r"会计政策|会计差错|会计估计"),
    ("fin", "财务预决算", r"财务预算|财务决算"),
    ("fin", "主要财务数据", r"主要财务数据|财务数据"),
    ("biz", "重大合同/中标", r"重大合同|中标|重大中标|合同|订单"),
    ("biz", "项目/产能", r"项目|产能|投产|扩产|生产基地|建设项目"),
    ("biz", "客户/供应商", r"客户|供应商"),
    ("biz", "战略合作", r"战略合作|框架协议|合作协议"),
    ("biz", "经营数据", r"经营数据|主要经营数据|产销|销售情况|经营情况|经营简报"),
    ("biz", "产品/注册/获批", r"注册证|获得注册|注册申请|获批|批准|许可证|资质|专利|临床|药品|医疗器械|新品"),
    ("biz", "关联交易", r"关联交易"),
    ("gov", "股东大会", r"股东大会|股东会"),
    ("gov", "董事会/监事会", r"董事会|监事会"),
    ("gov", "人事变动", r"辞职|离任|聘任|聘用|选举|换届|提名|任职|高级管理人员|总经理|财务负责人|董事会秘书|证券事务代表|独立董事"),
    ("gov", "章程/制度", r"章程|议事规则|管理制度|内幕信息|投资者关系|信息披露.*制度"),
    ("gov", "控制权/实控人", r"实际控制人|控股股东.*变更|控制权"),
    ("gov", "中介机构", r"会计师事务所|审计机构|保荐机构|持续督导"),
    ("other", "募集资金", r"募集资金"),
    ("other", "政府补助", r"政府补助|财政补贴|补助"),
    ("other", "理财/现金管理", r"现金管理|理财产品|委托理财|自有资金"),
    ("other", "会计/其他", r"其他"),
]
_RULES_C = [(c, s, re.compile(p)) for c, s, p in _RULES]
# 例外的「重大」：公司治理里的控制权变更也不算例行
_MAJOR_SUBTYPES = {"控制权/实控人"}


def classify(title: str) -> dict:
    """公告标题 → {category, category_cn, subtype, tier}。纯规则，不做利好利空判断。"""
    t = re.sub(r"\s+", "", str(title or ""))
    for cat, sub, rx in _RULES_C:
        if rx.search(t):
            tier = "major" if (cat in TIER_MAJOR_CATS or sub in _MAJOR_SUBTYPES) else "routine"
            return {"category": cat, "category_cn": CATS[cat], "subtype": sub, "tier": tier}
    return {"category": "other", "category_cn": CATS["other"], "subtype": "其他", "tier": "routine"}


# =====================================================================
# 2) 时间
# =====================================================================
def _ts_to_iso(ms) -> str:
    """cninfo 的 announcementTime 是 epoch 毫秒。→ 'YYYY-MM-DDTHH:MM:SS+08:00'（固定东八区）。"""
    try:
        dt = datetime.fromtimestamp(float(ms) / 1000.0, tz=_TZ8)
        return dt.isoformat(timespec="seconds")
    except Exception:  # noqa: BLE001
        return ""


def _norm_time(s: str) -> str:
    """'2025-12-30 19:12:53' → '2025-12-30T19:12:53+08:00'；只有日期 → T00:00:00。
    上游给的都是北京时间，固定按东八区解释（审计修复 #7）。"""
    s = str(s or "").strip()
    if not s:
        return ""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(s[:19] if " " in s or "T" in s else s, fmt).replace(tzinfo=_TZ8)
            return dt.isoformat(timespec="seconds")
        except ValueError:
            continue
    return ""


def _date_of(iso: str) -> str:
    return (iso or "")[:10]


# =====================================================================
# 3) 存储
# =====================================================================
# 审计修复 #1（纵深防御）：code 会拼进文件路径，拒绝任何路径分隔符 / .. / 控制字符。
_CODE_SAFE_RE = re.compile(r"[A-Za-z0-9.\-]+")


def code_key(code: str) -> str:
    """统一成 'sz300979' / 'sh600519' / 'usAAPL' 这种全码。
    含路径分隔符或 '..' 的输入直接抛 ValueError（防路径穿越）。"""
    c = str(code or "").strip()
    if not c:
        return ""
    if "/" in c or "\\" in c or ".." in c or not _CODE_SAFE_RE.fullmatch(c):
        raise ValueError("非法股票代码：%r" % c[:40])
    low = c.lower()
    if low.startswith(("sh", "sz", "bj", "us")):
        return ("us" if low.startswith("us") else low[:2]) + c[2:]
    if c.isdigit() and len(c) == 6:
        if c.startswith(("6", "9")):
            return "sh" + c
        if c.startswith(("0", "2", "3")):
            return "sz" + c
    return c


def code6(code: str) -> str:
    c = code_key(code)
    return c[2:] if c[:2] in ("sh", "sz", "bj") else c


def path_of(code: str) -> str:
    c = code_key(code)
    return os.path.join(DATA, c + ".json")


def load(code: str) -> dict | None:
    p = path_of(code)
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as fh:
            j = json.load(fh)
        if isinstance(j, dict) and isinstance(j.get("items"), list):
            return j
    except Exception:  # noqa: BLE001
        pass
    return None


def save(store: dict) -> None:
    os.makedirs(DATA, exist_ok=True)
    p = path_of(store["code"])
    tmp = p + ".tmp"
    with _LOCK:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(store, fh, ensure_ascii=False)
        os.replace(tmp, p)


def _empty_store(code: str, name: str = "") -> dict:
    c = code_key(code)
    return {"v": 1, "code": c, "code6": code6(c), "name": name or "", "orgId": "",
            "updated": "", "sources": {}, "items": [], "summaries": {}}


# =====================================================================
# 4) 抓取：巨潮（主）/ 上交所 / 深交所（辅）
# =====================================================================
_ORG_CACHE: dict = {}
_ORG_CACHE_MTIME = None
_ORG_PATH = os.path.join(DATA, "_org.json")


def _org_load():
    """orgId 缓存：按 _org.json 的 mtime 失效（审计修复 #14）。"""
    global _ORG_CACHE_MTIME
    path = os.path.join(DATA, "_org.json")   # DATA 可能被测试替换，动态拼
    try:
        mt = os.stat(path).st_mtime
    except OSError:
        mt = None
    if not _ORG_CACHE or mt != _ORG_CACHE_MTIME:
        try:
            with open(path, encoding="utf-8") as fh:
                j = json.load(fh)
            with _LOCK:
                _ORG_CACHE.clear()
                _ORG_CACHE.update(j)
        except Exception:  # noqa: BLE001
            pass
        _ORG_CACHE_MTIME = mt
    return _ORG_CACHE


def cninfo_org(code: str) -> str:
    """6 位代码 → 巨潮 orgId（topSearch/query）；查不到返回 ''。"""
    c6 = code6(code)
    org = _org_load().get(c6)
    if org:
        return org
    try:
        r = _sess().post("https://www.cninfo.com.cn/new/information/topSearch/query",
                         data={"keyWord": c6, "maxSecNum": 10},
                         headers={"Referer": "https://www.cninfo.com.cn/", "X-Requested-With": "XMLHttpRequest"},
                         timeout=20)
        arr = r.json() or []
        hit = None
        for it in arr:
            if str(it.get("code")) == c6:
                hit = it
                break
        if hit:
            with _LOCK:
                _ORG_CACHE[c6] = hit.get("orgId") or ""
                try:
                    os.makedirs(DATA, exist_ok=True)
                    path = os.path.join(DATA, "_org.json")
                    tmp = path + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as fh:
                        json.dump(_ORG_CACHE, fh, ensure_ascii=False)
                    os.replace(tmp, path)   # 审计修复 #14：原子写
                except Exception:  # noqa: BLE001
                    pass
                return _ORG_CACHE[c6]
    except Exception:  # noqa: BLE001
        pass
    return ""


def _cninfo_one(code: str, org: str, page: int, page_size: int = 30, se_date: str = "") -> dict:
    col = "sse" if code.startswith("sh") else ("bj" if code.startswith("bj") else "szse")
    data = {"pageNum": page, "pageSize": page_size, "column": col, "tabName": "fulltext", "plate": "",
            "stock": "%s,%s" % (code6(code), org), "searchkey": "", "secDate": "", "tdate": "",
            "type": "", "trade": "", "seDate": se_date, "sortName": "", "sortType": "", "isHLtitle": "true"}
    r = _sess().post("https://www.cninfo.com.cn/new/hisAnnouncement/query", data=data,
                     headers={"Referer": "https://www.cninfo.com.cn/new/commonUrl?url=disclosure/list/notice",
                              "X-Requested-With": "XMLHttpRequest"}, timeout=25)
    j = r.json() or {}
    return j


def _cninfo_items(j: dict, code: str, name: str) -> list[dict]:
    out = []
    for a in (j.get("announcements") or []):
        try:
            aid = str(a.get("announcementId") or "")
            if not aid:
                continue
            title = str(a.get("announcementTitle") or "").strip()
            iso = _ts_to_iso(a.get("announcementTime"))
            adj = str(a.get("adjunctUrl") or "")
            c = classify(title)
            out.append({
                "id": "cn:" + aid, "src": "cninfo", "ids": {"cninfo": aid},
                "code": code, "code6": code6(code), "name": name or str(a.get("secName") or ""),
                "title": title, "published_at": iso, "published_date": _date_of(iso),
                "category": c["category"], "category_cn": c["category_cn"],
                "subtype": c["subtype"], "tier": c["tier"],
                "type_codes": str(a.get("announcementType") or ""),
                "event_date": None,
                "url": ("https://static.cninfo.com.cn/" + adj) if adj else "",
                "page_url": ("https://www.cninfo.com.cn/new/disclosure/detail?stockCode=%s&announcementId=%s&orgId=%s"
                             % (code6(code), aid, a.get("orgId") or "")),
                "size_kb": a.get("adjunctSize"),
            })
        except Exception:  # noqa: BLE001
            continue
    return out


def fetch_cninfo(code: str, name: str = "", org: str = "", pages: int = 2, page_size: int = 30,
                 se_date: str = "", max_total_pages: int = 200, cover_date: str = "") -> dict:
    """巨潮：抓 1..pages 页（增量只要前几页）。返回 {ok, items, total, pages_fetched, error, covered}。

    审计修复 #10（补洞）：给 cover_date（库里已有的最新公告日）时，页数自动递增，
    直到抓到的条目覆盖到该日期（含），上限 max_total_pages 防失控；
    covered=False 表示到达上限仍未接上，中间可能有缺口。
    """
    code = code_key(code)
    org = org or cninfo_org(code)
    if not org:
        return {"ok": False, "items": [], "total": 0, "pages": 0, "error": "巨潮查不到这只股票的 orgId（可能不是 A 股）",
                "covered": False}
    items, total, page, fetched = [], 0, 1, 0
    covered = not cover_date
    limit = max(pages, max_total_pages) if cover_date else pages
    try:
        while page <= limit:
            j = _cninfo_one(code, org, page, page_size, se_date)
            total = int(j.get("totalAnnouncement") or 0)
            got = j.get("announcements") or []
            new_items = _cninfo_items(j, code, name)
            items.extend(new_items)
            fetched += 1
            if cover_date and new_items:
                oldest = min((x.get("published_date") or "9999") for x in new_items)
                if oldest <= cover_date:
                    covered = True
                    break
            if not got or page >= int(j.get("totalpages") or 1) or page >= max_total_pages:
                # 抓完了全部历史也算覆盖（首次建档 / 历史不足一页）
                if cover_date and (not got or page >= int(j.get("totalpages") or 1)):
                    covered = True
                break
            page += 1
        return {"ok": True, "items": items, "total": total, "pages": fetched, "error": "", "covered": covered}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "items": items, "total": total, "pages": fetched, "error": str(e)[:160],
                "covered": covered}


_SSE_TYPES = "0101%2C120100%2C020100%2C020200%2C120200"


def _safe_http_url(u: str) -> str:
    """审计修复 #15：入库 URL 只放行 http(s)（上游字段不可信，防 javascript: 等注入）。"""
    u = str(u or "").strip()
    return u if u.lower().startswith(("http://", "https://")) else ""


def fetch_sse(code: str, begin: str, end: str, page_size: int = 100, max_pages: int = 2) -> dict:
    """上交所（仅沪市 6xxxxx / 688xxx）：queryCompanyBulletin.do（jsonp）。只用来交叉核对 / 补漏。"""
    code = code_key(code)
    c6 = code6(code)
    if not code.startswith("sh"):
        return {"ok": False, "items": [], "n": 0, "error": "不是沪市股票"}
    items, total = [], 0
    try:
        for pg in range(1, max_pages + 1):
            u = ("https://query.sse.com.cn/security/stock/queryCompanyBulletin.do?jsonCallBack=jsonpCallback"
                 "&isPagination=true&productId=%s&keyWord=&securityType=%s&reportType2=&reportType=ALL"
                 "&beginDate=%s&endDate=%s&pageHelp.pageSize=%d&pageHelp.pageCount=50&pageHelp.pageNo=%d"
                 "&pageHelp.beginPage=1&pageHelp.cacheSize=1&pageHelp.endPage=%d"
                 % (c6, _SSE_TYPES, begin, end, page_size, pg, pg))
            r = _sess().get(u, headers={"Referer": "https://www.sse.com.cn/"}, timeout=30)
            t = r.text
            i, j = t.find("("), t.rfind(")")
            payload = json.loads(t[i + 1:j])
            ph = payload.get("pageHelp") or {}
            rows = ph.get("data") or []
            total = int(ph.get("total") or 0)
            for x in rows:
                title = str(x.get("TITLE") or "").strip()
                if not title:
                    continue
                url = str(x.get("URL") or "")
                c = classify(title)
                # 上交所：SSEDATE = 披露日期，ADDDATE = 发布时间 → 用 SSEDATE 当「披露日期」（与巨潮对齐）
                _ad = str(x.get("ADDDATE") or "")
                _sd = str(x.get("SSEDATE") or "")[:10] or _date_of(_norm_time(_ad))
                _tp = _ad[11:19] if len(_ad) >= 19 else "00:00:00"
                iso = _norm_time("%s %s" % (_sd, _tp)) if _sd else "" 
                items.append({
                    "id": "sse:" + (url or (c6 + "|" + title)), "src": "sse",
                    "ids": {"sse": url or (c6 + "|" + title)},
                    "code": code, "code6": c6, "name": str(x.get("SECURITY_NAME") or ""),
                    "title": title, "published_at": iso, "published_date": _sd or _date_of(iso),
                    "category": c["category"], "category_cn": c["category_cn"], "subtype": c["subtype"], "tier": c["tier"],
                    "type_codes": str(x.get("BULLETIN_HEADING") or ""), "event_date": None,
                    "url": _safe_http_url(("https://www.sse.com.cn" + url) if url.startswith("/") else url),
                    "page_url": "", "size_kb": None,
                })
            if not rows or pg * page_size >= total:
                break
        return {"ok": True, "items": items, "n": total, "error": ""}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "items": items, "n": total, "error": str(e)[:160]}


def fetch_szse(code: str, begin: str, end: str, page_size: int = 50, max_pages: int = 2) -> dict:
    """深交所（仅深市 0/3 开头）：annList，channelCode=listedNotice_disc（全部临时公告）。"""
    code = code_key(code)
    c6 = code6(code)
    if not code.startswith("sz"):
        return {"ok": False, "items": [], "n": 0, "error": "不是深市股票"}
    items, total = [], 0
    try:
        for pg in range(1, max_pages + 1):
            body = {"seDate": [begin, end], "stock": [c6], "channelCode": ["listedNotice_disc"],
                    "pageSize": page_size, "pageNum": pg}
            r = _sess().post("https://www.szse.cn/api/disc/announcement/annList?random=0.5", json=body,
                             headers={"Referer": "https://www.szse.cn/disclosure/listed/notice/index.html",
                                      "Content-Type": "application/json"}, timeout=30)
            j = r.json() or {}
            rows = j.get("data") or []
            total = int(j.get("announceCount") or 0)
            for x in rows:
                title = str(x.get("title") or "").strip()
                if not title:
                    continue
                sn = x.get("secName") or ""
                sn = sn[0] if isinstance(sn, list) and sn else (sn if isinstance(sn, str) else "")
                if sn and title.startswith(sn) and title[len(sn):len(sn) + 1] in ("：", ":"):
                    title = title[len(sn) + 1:].strip()      # 深交所标题带「平安银行：」前缀 → 去掉，和巨潮对齐
                ap = str(x.get("attachPath") or "")
                c = classify(title)
                iso = _norm_time(x.get("publishTime") or "")
                items.append({
                    "id": "szse:%s" % (x.get("annId") or ""), "src": "szse",
                    "ids": {"szse": str(x.get("annId") or "")},
                    "code": code, "code6": c6, "name": (x.get("secName") or [""])[0] if isinstance(x.get("secName"), list) else str(x.get("secName") or ""),
                    "title": title, "published_at": iso, "published_date": _date_of(iso),
                    "category": c["category"], "category_cn": c["category_cn"], "subtype": c["subtype"], "tier": c["tier"],
                    "type_codes": "", "event_date": None,
                    "url": ("https://disc.static.szse.cn/download" + ap) if ap else "",
                    "page_url": "", "size_kb": x.get("attachSize"),
                })
            if not rows or pg * page_size >= total:
                break
        return {"ok": True, "items": items, "n": total, "error": ""}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "items": items, "n": total, "error": str(e)[:160]}


# =====================================================================
# 5) 合并 / 去重
# =====================================================================
def _norm_title(t: str) -> str:
    return re.sub(r"[\s:：\-—－()（）\[\]【】《》\"'“”‘’、,，.。]", "", str(t or ""))


def _find_existing(items: list[dict], new: dict) -> dict | None:
    """同一公告的判定：① 任一来源 id 相同 ② 同披露日 + 标题（去掉公司名前缀 / 空白标点）相同。"""
    ids = new.get("ids") or {}
    for it in items:
        i2 = it.get("ids") or {}
        for k, v in ids.items():
            if v and i2.get(k) == v:
                return it
    nt = _norm_title(new.get("title"))
    nd = new.get("published_date") or ""
    for it in items:
        if (it.get("published_date") or "") == nd and _norm_title(it.get("title")) == nt:
            return it
    # 深交所标题常带「平安银行：」前缀、巨潮不带 → 同一天里「一方是另一方后缀」也算同一条（两边都 ≥8 字才认）
    for it in items:
        if (it.get("published_date") or "") != nd:
            continue
        a = _norm_title(it.get("title"))
        b = nt
        if a and b and min(len(a), len(b)) >= 8 and (a.endswith(b) or b.endswith(a)):
            return it
    return None


def merge_items(store: dict, new_items: list[dict]) -> dict:
    """把抓到的条目并进 store['items']。返回 {added, dup, total}。"""
    items = store.setdefault("items", [])
    added, dup = 0, 0
    for n in new_items:
        hit = _find_existing(items, n)
        if hit is not None:
            dup += 1
            hit.setdefault("ids", {})
            for k, v in (n.get("ids") or {}).items():
                if v and not hit["ids"].get(k):
                    hit["ids"][k] = v
            # 缺的字段补上（不覆盖已有的）
            for k in ("url", "page_url", "published_at", "size_kb", "type_codes"):
                if not hit.get(k) and n.get(k):
                    hit[k] = n[k]
            if not hit.get("published_at") and n.get("published_at"):
                hit["published_at"] = n["published_at"]
            # 审计修复 #12：标题不同却被判同一条（后缀合并等启发式）→ 保留原标题备查，不静默丢
            nt, ht = (n.get("title") or "").strip(), (hit.get("title") or "").strip()
            if nt and ht and nt != ht:
                alt = hit.setdefault("alt_titles", [])
                if nt not in alt and nt != ht and len(alt) < 8:
                    alt.append(nt)
            continue
        items.append(n)
        added += 1
    items.sort(key=lambda x: (x.get("published_at") or "", x.get("id") or ""), reverse=True)
    return {"added": added, "dup": dup, "total": len(items)}


# =====================================================================
# 6) 更新一只股票（增量）
# =====================================================================
def refresh(code: str, name: str = "", pages: int = 2, also_secondary: bool = True,
            begin: str = "", end: str = "") -> dict:
    """抓一只股票的公告并合并进缓存。

    · 增量：默认抓巨潮第 1..pages 页；库里有更新过的历史时自动递增页数补洞（上限 10 页，审计修复 #10）
    · 辅源：沪市问上交所、深市问深交所（时间窗默认近 400 天），只为交叉核对 / 补漏
    · 失败不抛：结果写进 store['sources'][src] = {ok, at, error, ...}
    · 并发：per-code 锁包住整个 load→抓取→merge→save 事务（审计修复 #2）；
      同 code 的第二个请求会等第一个完成后按新鲜度短路，不重复抓。
    """
    code = code_key(code)
    if not (code.startswith("sh") or code.startswith("sz")):
        return {"ok": False, "error": "目前只支持 A 股（sh / sz）"}
    lk = _code_lock(code)
    waited = not lk.acquire(blocking=False)   # 没立刻拿到锁 = 有同 code 刷新在跑
    if waited:
        lk.acquire()
    try:
        store = load(code) or _empty_store(code, name)
        # 并发去重：等锁期间别人刚刷新过（10 分钟内）→ 直接用现成结果，不重复抓。
        # 注意只对「等过锁」的请求短路；单独的 ?refresh=1 强制刷新不受影响。
        if waited:
            try:
                age = time.time() - datetime.fromisoformat(store.get("updated") or "").timestamp()
            except (TypeError, ValueError):
                age = None
            if age is not None and 0 <= age < 600:
                return {"ok": True, "code": code, "total": len(store.get("items") or []),
                        "added": 0, "cached": True, "sources": store.get("sources") or {}}
        if name and not store.get("name"):
            store["name"] = name
        org = store.get("orgId") or cninfo_org(code)
        store["orgId"] = org or ""

        # 补洞：库里已有条目时，抓到覆盖已有最新公告日为止（上限 10 页）
        cover = ""
        if store.get("items"):
            cover = max((x.get("published_date") or "") for x in store["items"])
        r1 = fetch_cninfo(code, store.get("name") or name, org, pages=pages,
                          cover_date=cover, max_total_pages=10)
        m1 = merge_items(store, r1["items"])
        store["sources"]["cninfo"] = {
            "ok": bool(r1["ok"]), "at": _now(), "error": r1.get("error") or "",
            "total": r1.get("total"), "fetched": len(r1["items"]), "pages": r1.get("pages"),
            "added": m1["added"], "dup": m1["dup"],
            "covered": bool(r1.get("covered", True)),
            "note": "" if r1.get("covered", True) else "增量抓取到达页数上限仍未接上已有历史，中间可能有缺口",
        }
        if not store.get("history_complete"):
            store["sources"]["cninfo"]["note"] = ((store["sources"]["cninfo"].get("note") or "") +
                                                  "；历史仅回溯部分（首次建档抓最新几页，非全部历史）").strip("；")
        # 名字兜底：从条目里回填
        if not store.get("name"):
            for it in store["items"]:
                if it.get("name"):
                    store["name"] = it["name"]
                    break

        if also_secondary and r1["ok"]:
            end = end or _today()
            begin = begin or (datetime.now(_TZ8) - timedelta(days=400)).strftime("%Y-%m-%d")
            if code.startswith("sh"):
                r2 = fetch_sse(code, begin, end)
                m2 = merge_items(store, r2["items"])
                store["sources"]["sse"] = {"ok": bool(r2["ok"]), "at": _now(), "error": r2.get("error") or "",
                                           "n": r2.get("n"), "fetched": len(r2["items"]), "added": m2["added"], "dup": m2["dup"]}
            elif code.startswith("sz"):
                r2 = fetch_szse(code, begin, end)
                m2 = merge_items(store, r2["items"])
                store["sources"]["szse"] = {"ok": bool(r2["ok"]), "at": _now(), "error": r2.get("error") or "",
                                            "n": r2.get("n"), "fetched": len(r2["items"]), "added": m2["added"], "dup": m2["dup"]}

        store["updated"] = _now()
        save(store)
        return {"ok": bool(r1["ok"]), "code": code, "total": len(store["items"]), "added": m1["added"],
                "sources": store["sources"]}
    finally:
        lk.release()


# =====================================================================
# 7) 查询：分页 / 分类 / 关键词 / 时间范围 / 日期锚点
# =====================================================================
def list_items(store: dict, page: int = 1, page_size: int = 20, category: str = "", q: str = "",
               date_from: str = "", date_to: str = "", date: str = "", anchor: str = "", tier: str = "") -> dict:
    """内存里过滤 + 分页。返回 {total, page, page_size, pages, items, counts}。"""
    items = store.get("items") or []
    counts = {"all": len(items)}
    for k in CAT_ORDER:
        counts[k] = 0
    for it in items:
        c = it.get("category") or "other"
        counts[c] = counts.get(c, 0) + 1
    sel = items
    if category and category != "all":
        sel = [x for x in sel if x.get("category") == category]
    if tier in ("major", "routine"):
        sel = [x for x in sel if x.get("tier") == tier]
    if date_from:
        sel = [x for x in sel if (x.get("published_date") or "") >= date_from]
    if date_to:
        sel = [x for x in sel if (x.get("published_date") or "") <= date_to]
    if date:
        sel = [x for x in sel if x.get("published_date") == date]
    if q:
        qq = q.strip().lower()
        sel = [x for x in sel if qq in (x.get("title") or "").lower() or qq in (x.get("subtype") or "").lower()
               or qq in (x.get("category_cn") or "")]
    total = len(sel)
    page_size = max(1, min(100, int(page_size or 20)))
    pages = max(1, (total + page_size - 1) // page_size)
    page = max(1, int(page or 1))
    if anchor:
        for i, x in enumerate(sel):
            if x.get("id") == anchor:
                page = i // page_size + 1
                break
    page = min(page, pages)
    start = (page - 1) * page_size
    return {"total": total, "page": page, "page_size": page_size, "pages": pages,
            "items": sel[start:start + page_size], "counts": counts}


def markers(store: dict, major_only: bool = True) -> list[dict]:
    """K 线标记用：按日期聚合的公告（默认只要 tier=major）。"""
    out: dict = {}
    for it in (store.get("items") or []):
        if major_only and it.get("tier") != "major":
            continue
        d = it.get("published_date") or ""
        if not d:
            continue
        o = out.setdefault(d, {"date": d, "n": 0, "major": 0, "ids": [], "titles": []})
        o["n"] += 1
        if it.get("tier") == "major":
            o["major"] += 1
        if len(o["ids"]) < 5:
            o["ids"].append(it.get("id"))
            o["titles"].append(it.get("title"))
    return [out[k] for k in sorted(out)]


# =====================================================================
# 8) 摘要：下载 PDF → pypdf 抽文本 → 抽取式摘要（逐字引用原文）
# =====================================================================
_PDF_MAX_BYTES = 30 * 1024 * 1024   # 审计修复 #13：PDF 下载上限 30MB


def _pdf_text(url: str, timeout: int = 40, max_pages: int = 12) -> dict:
    """下载 PDF 并抽文本。返回 {ok, text, pages, error}。
    stream 下载 + Content-Length 预检 + 累计字节上限（防超大文件撑爆内存）。"""
    if not url:
        return {"ok": False, "text": "", "pages": 0, "error": "没有原文链接"}
    if not url.lower().startswith(("http://", "https://")):
        return {"ok": False, "text": "", "pages": 0, "error": "原文链接不是 http(s)"}
    try:
        r = _sess().get(url, headers={"Referer": "https://www.cninfo.com.cn/"}, timeout=timeout, stream=True)
        try:
            if r.status_code != 200:
                return {"ok": False, "text": "", "pages": 0, "error": "下载失败 HTTP %s" % r.status_code}
            try:
                clen = int(r.headers.get("content-length") or 0)
            except (TypeError, ValueError):
                clen = 0
            if clen > _PDF_MAX_BYTES:
                return {"ok": False, "text": "", "pages": 0,
                        "error": "PDF 过大（%.0fMB > 30MB 上限）" % (clen / 1048576)}
            buf, size = bytearray(), 0
            for chunk in r.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                size += len(chunk)
                if size > _PDF_MAX_BYTES:
                    return {"ok": False, "text": "", "pages": 0, "error": "PDF 超过 30MB 上限，已中止下载"}
                buf.extend(chunk)
            content = bytes(buf)
        finally:
            r.close()
        ct = (r.headers.get("content-type") or "").lower()
        if "pdf" not in ct and not content[:4].startswith(b"%PDF"):
            return {"ok": False, "text": "", "pages": 0, "error": "返回的不是 PDF（%s）" % (ct[:40] or "?")}
        try:
            from pypdf import PdfReader  # noqa: PLC0415
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "text": "", "pages": 0, "error": "缺少 pypdf：" + str(e)[:60]}
        import io
        rd = PdfReader(io.BytesIO(content))
        n = len(rd.pages)
        txt = []
        for i in range(min(n, max_pages)):
            try:
                txt.append(rd.pages[i].extract_text() or "")
            except Exception:  # noqa: BLE001
                continue
        text = "\n".join(txt)
        if len(re.sub(r"\s+", "", text)) < 40:
            return {"ok": False, "text": text, "pages": n, "error": "PDF 抽不到文字（可能是扫描件）"}
        return {"ok": True, "text": text, "pages": n, "error": ""}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "text": "", "pages": 0, "error": str(e)[:160]}


_BOILER = re.compile(r"不存在任何虚假记载|不存在虚假记载|保证公告内容|保证信息披露|真实、准确、完整|重要内容提示|特别提示|本公司及董事会全体成员")
_AMOUNT_RE = re.compile(r"(?:人民币)?\s*([0-9][0-9,，]*(?:\.[0-9]+)?|\.[0-9]+)\s*(亿元人民币|亿元|万元|千元|元|亿美元|万美元|亿股|万股|股|份)")
_PCT_RE = re.compile(r"(-?[0-9]+(?:\.[0-9]+)?)\s*%")
_PERIOD_RE = re.compile(r"([0-9]+)\s*(个交易日|个月|年|日|天)")
_DATE_RE = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")
_MD_RE = re.compile(r"(?<![\d年])(\d{1,2})\s*月\s*(\d{1,2})\s*日")
_PARTIES = ["控股股东", "实际控制人", "一致行动人", "公司", "本公司", "全资子公司", "控股子公司", "子公司",
            "参股公司", "董事", "监事", "高级管理人员", "持股5%以上股东", "股东", "客户", "供应商", "保荐机构",
            "会计师事务所", "交易对方", "收购方", "转让方"]

_STAGE_RULES = [
    ("已完成", r"已实施完毕|实施完成|实施完毕|已完成|已办理完毕|已办理完成|已过户|完成过户|已登记完成|已注销完成"),
    ("已签署", r"已签署|已签订|签署了|签订了"),
    ("已生效", r"已生效|正式生效|生效"),
    ("已审议通过 / 获批准", r"获准|核准|同意注册|注册批复|获批|批准|通过审核|审议通过"),
    ("董事会审议通过", r"董事会审议通过|董事会审议|董事会通过了|经公司董事会"),
    ("尚需审议/批准", r"尚需.*审议|尚需.*批准|尚需.*核准|尚需.*同意|需.*股东大会审议|需经.*审议|待.*审批"),
    ("筹划/拟开展", r"筹划|拟|计划|意向|框架"),
]
_UNCERTAIN_RE = re.compile(r"不确定|尚需|能否|存在.{0,6}风险|不构成承诺|不代表|以实际|可能存在|能否实施|能否完成|是否能够")


def _sentences(text: str) -> list[str]:
    """按句号/分号/问号切句；PDF 折行（行尾没有标点）先并回同一句。"""
    t = re.sub(r"[ \t\u3000]+", " ", text or "")
    lines = [ln.strip() for ln in t.split("\n") if ln.strip()]
    merged, buf = [], ""
    for ln in lines:
        buf = (buf + " " + ln).strip() if buf else ln
        if re.search(r"[。；;！？]$", ln):
            merged.append(buf); buf = ""
    if buf:
        merged.append(buf)
    out = []
    for para in merged:
        for s in re.split(r"(?<=[。；;！？])", para):
            s = s.strip()
            if len(s) >= 8:
                out.append(s)
    return out


def summarize_text(text: str, title: str = "") -> dict:
    """抽取式摘要（规则 v1）。所有 quote 都是原文逐字片段；不推测、不补全。"""
    sents = _sentences(text)
    # 关键数字
    figs = []
    seen = set()

    def add_fig(kind, val, quote):
        key = (kind, val)
        if key in seen:
            return
        seen.add(key)
        figs.append({"kind": kind, "value": val, "quote": quote[:160]})

    for s in sents:
        for m in _AMOUNT_RE.finditer(s):
            v = (m.group(1) + m.group(2)).replace(" ", "")
            add_fig("金额" if m.group(2) not in ("股", "万股", "亿股", "份") else "数量", v, s)
        for m in _PCT_RE.finditer(s):
            add_fig("比例", m.group(1) + "%", s)
        s_nodate = _MD_RE.sub(" ", _DATE_RE.sub(" ", s))   # 先把日期挖掉，免得「23 日」被当成期限
        for m in _PERIOD_RE.finditer(s_nodate):
            n, unit = m.group(1), m.group(2)
            if unit == "年" and int(n) > 100:
                continue
            if unit in ("日", "天") and int(n) > 365:
                continue
            add_fig("期限", n + unit, s)
        for m in _DATE_RE.finditer(s):
            add_fig("日期", "%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3))), s)
        if len(figs) >= 24:
            break
    # 阶段
    stage, stage_q = "", ""
    for name, rx in _STAGE_RULES:
        r = re.compile(rx)
        for s in sents:
            if r.search(s):
                stage, stage_q = name, s[:160]
                break
        if stage:
            break
    # 涉及主体
    parties = [p for p in _PARTIES if p in (text or "")]
    # 要点：按「含数字/阶段词」打分挑 3~4 句（跳过套话）
    scored = []
    for s in sents[:400]:
        if _BOILER.search(s):
            continue
        sc = 0
        if _AMOUNT_RE.search(s) or _PCT_RE.search(s):
            sc += 3
        if _DATE_RE.search(s) or _PERIOD_RE.search(s):
            sc += 1
        if any(re.search(rx, s) for _, rx in _STAGE_RULES):
            sc += 2
        if len(s) > 170:
            sc -= 1
        if sc > 0:
            scored.append((sc, s))
    scored.sort(key=lambda x: -x[0])
    highlights = []
    for _, s in scored:
        if len(highlights) >= 4:
            break
        if any(s[:30] in h for h in highlights):
            continue
        highlights.append(s[:220])
    # 尚未确定
    unc = []
    for s in sents:
        if _UNCERTAIN_RE.search(s) and s not in unc:
            unc.append(s[:180])
        if len(unc) >= 3:
            break
    # 事件日期线索（截至…日）
    ev = None
    for s in sents:
        m = re.search(r"截至\s*(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", s)
        if m:
            ev = "%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3)))
            break
    return {"method": "extract-v1", "generated": "rule", "title": title,
            "highlights": highlights, "figures": figs[:10], "parties": parties[:8],
            "stage": stage, "stage_quote": stage_q, "uncertain": unc, "event_date": ev,
            "chars": len(text or "")}


def summary_for(code: str, ann_id: str, force: bool = False) -> dict:
    """取/生成某条公告的摘要。结果写回 store['summaries'][id]（含 status）。
    per-code 锁包住整个 load→下载→摘要→save 事务（审计修复 #2），不会被并发 refresh 覆盖。"""
    code = code_key(code)
    with _code_lock(code):
        store = load(code)
        if not store:
            return {"ok": False, "status": "no-store", "reason": "还没有这只股票的公告缓存"}
        it = None
        for x in store.get("items") or []:
            if x.get("id") == ann_id:
                it = x
                break
        if not it:
            return {"ok": False, "status": "not-found", "reason": "没有这条公告"}
        sm = (store.get("summaries") or {}).get(ann_id)
        if sm and not force and sm.get("status") in ("ok", "pdf_failed", "no_text"):
            return {"ok": sm.get("status") == "ok", "status": sm.get("status"), "summary": sm, "item": it}
        url = it.get("url") or ""
        r = _pdf_text(url)
        if not r["ok"]:
            sm = {"status": "pdf_failed", "error": r.get("error") or "解析失败", "at": _now(), "url": url}
            store.setdefault("summaries", {})[ann_id] = sm
            store["updated"] = store.get("updated") or _now()
            save(store)
            return {"ok": False, "status": "pdf_failed", "reason": sm["error"], "summary": sm, "item": it}
        s = summarize_text(r["text"], it.get("title") or "")
        sm = {"status": "ok", "at": _now(), "pages": r.get("pages"), "url": url, **s}
        store.setdefault("summaries", {})[ann_id] = sm
        if sm.get("event_date") and not it.get("event_date"):
            it["event_date"] = sm["event_date"]
        save(store)
        return {"ok": True, "status": "ok", "summary": sm, "item": it}


# =====================================================================
# 9) 自选股公告汇总（/watch 公告动态）
# =====================================================================
def digest(codes: list[str], limit: int = 60, days: int = 120) -> dict:
    """读已有缓存，汇总这些股票最近的「重要」公告。不发起抓取（missing 里返回没有缓存的代码）。"""
    since = (datetime.now(_TZ8) - timedelta(days=int(days or 120))).strftime("%Y-%m-%d")
    out, missing, have = [], [], []
    for c in codes:
        ck = code_key(c)
        st = load(ck)
        if not st:
            missing.append(ck)
            continue
        have.append(ck)
        nm = st.get("name") or ""
        for it in st.get("items") or []:
            if it.get("tier") != "major":
                continue
            if (it.get("published_date") or "") < since:
                continue
            out.append({"code": ck, "name": nm or it.get("name") or "", "id": it.get("id"), "title": it.get("title"),
                        "published_at": it.get("published_at"), "published_date": it.get("published_date"),
                        "category": it.get("category"), "category_cn": it.get("category_cn"), "subtype": it.get("subtype"),
                        "tier": it.get("tier"), "url": it.get("url"), "page_url": it.get("page_url")})
    out.sort(key=lambda x: (x.get("published_at") or "", x.get("id") or ""), reverse=True)
    return {"ok": True, "n": len(out), "items": out[:max(1, min(200, int(limit or 60)))], "missing": missing,
            "have": have, "since": since}


def status(code: str) -> dict:
    st = load(code)
    if not st:
        return {"cached": False}
    return {"cached": True, "updated": st.get("updated"), "n": len(st.get("items") or []),
            "sources": st.get("sources") or {}}
