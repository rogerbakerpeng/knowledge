#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gzindex - 新点 F9/miniUI 项目轻量定位索引（纯标准库，Python 3.7+，Windows/Linux 通用）

链路：菜单 -> 页面URL -> html/js -> action bean(cmd) -> Action类 -> Service/API -> Entity/表

用法（在任意目录执行均可，项目根由 gzindex.json 的 root 决定）:
  python gzindex.py build            增量更新索引（只重新解析变化的文件）
  python gzindex.py build --full     全量重建
  python gzindex.py trace <关键字>   按链路追踪：菜单名/URL/bean/类名/表名
  python gzindex.py q <关键字>       在全部索引中搜索
  python gzindex.py check <文件...>  检查文件相对索引是否已变更（不传则检查全部）
  python gzindex.py card [域名...]   按 _docs/features/domains.json 生成业务功能卡自动部分（见 gzcard.py）
  通用参数: --config <gzindex.json>  --roots a,b  --out <目录>
"""
import argparse
import functools
import gzip
import hashlib
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_VER = 3

DEFAULT_CFG = {
    "root": "../..",
    "roots": ["."],
    "out": "_docs/index",
    "menu_csv": [],
    "exclude_dirs": ["target", "node_modules", ".git", ".idea", ".svn", "bin", "out",
                     ".codegraph", ".claude", ".codex", "bak", "tmp", "_tmp_viewer"],
    "exclude_path_contains": ["/frame/fui/", "/js/lib/", "/plugins/", "/static/lib/"],
    "exts": [".java", ".html", ".js", ".sql", ".properties", ".yml", ".yaml"],
    "max_file_kb": 1024,
    "framework_notes": "_docs/framework-notes.md",  # 框架基类行为速查（手工维护），trace/q 会引用
}

# ----------------------------------------------------------------- utils

def read_text(path):
    with open(path, "rb") as f:
        b = f.read()
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return b.decode(enc), b
        except UnicodeDecodeError:
            pass
    return b.decode("utf-8", "replace"), b


def load_cfg(args):
    cfg_path = args.config or os.path.join(HERE, "gzindex.json")
    cfg = dict(DEFAULT_CFG)
    base = HERE
    if os.path.exists(cfg_path):
        with open(cfg_path, encoding="utf-8") as f:
            cfg.update(json.load(f))
        base = os.path.dirname(os.path.abspath(cfg_path))
    root = os.path.normpath(os.path.join(base, cfg["root"]))
    if args.roots:
        cfg["roots"] = [r.strip() for r in args.roots.split(",") if r.strip()]
    if args.out:
        cfg["out"] = args.out
    cfg["_root"] = root
    cfg["_out"] = os.path.normpath(os.path.join(root, cfg["out"]))
    return cfg


def rel(root, p):
    return os.path.relpath(p, root).replace("\\", "/")


def tsv_cell(v):
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        v = ",".join(str(x) for x in v)
    return str(v).replace("\t", " ").replace("\r", " ").replace("\n", " ")


def write_tsv(path, header, rows):
    rows = sorted(set(tuple(tsv_cell(c) for c in r) for r in rows))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(header) + "\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    return len(rows)


def read_tsv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    head = lines[0].split("\t")
    return [dict(zip(head, l.split("\t"))) for l in lines[1:] if l]

# ----------------------------------------------------------------- scan

def scan(cfg):
    """返回 {relpath: (size, mtime)} 以及 pom 目录集合"""
    root = cfg["_root"]
    ex_dirs = set(cfg["exclude_dirs"])
    ex_out = os.path.normcase(cfg["_out"])
    exts = tuple(cfg["exts"])
    ex_contains = cfg["exclude_path_contains"]
    maxb = cfg["max_file_kb"] * 1024
    files, poms = {}, set()
    for r in cfg["roots"]:
        start = os.path.normpath(os.path.join(root, r))
        stack = [start]
        while stack:
            d = stack.pop()
            if os.path.normcase(d) == ex_out:
                continue
            try:
                it = list(os.scandir(d))
            except OSError:
                continue
            for e in it:
                name = e.name
                try:
                    if e.is_dir(follow_symlinks=False):
                        if name not in ex_dirs:
                            stack.append(e.path)
                        continue
                except OSError:
                    continue
                if name == "pom.xml":
                    poms.add(rel(root, d))
                    continue
                if not name.endswith(exts) or name.endswith(".min.js"):
                    continue
                rp = rel(root, e.path)
                if any(x in "/" + rp for x in ex_contains):
                    continue
                try:
                    st = e.stat()
                except OSError:
                    continue
                if st.st_size > maxb:
                    continue
                files[rp] = (st.st_size, int(st.st_mtime))
    return files, poms


def module_of(rp, poms):
    d = os.path.dirname(rp)
    while d:
        if d in poms:
            return d.split("/")[-1]
        d = os.path.dirname(d)
    return ""

# ----------------------------------------------------------------- parsers

CJK = re.compile(r"[一-鿿]")
STR_LIT = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
SQL_TBL = re.compile(r"\b(?:from|join|update|into|table|exists)\s+`?([A-Za-z][A-Za-z0-9_]{2,60})`?", re.I)
SQL_STOP = {"select", "where", "set", "values", "dual", "the", "table", "if", "not", "exists", "as", "on",
            "and", "or", "null", "temporary", "ignore", "low_priority", "only", "now", "when", "case"}
TYPE_DECL = re.compile(
    r"^[ \t]*(?:public\s+|protected\s+|private\s+)?(?:abstract\s+|final\s+|static\s+)*"
    r"(class|interface|enum|@interface)\s+([A-Z]\w*)(\s*<[^{]*?>)?\s*"
    r"(?:extends\s+([\w.<>,\s?]+?))?\s*(?:implements\s+([\w.<>,\s?]+?))?\s*\{", re.M)
PKG = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.M)
IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)\s*;", re.M)
ANNO_VAL = r'@{name}\s*\(\s*(?:value\s*=\s*)?"([^"]*)"'
PUB_METHOD = re.compile(r"^[ \t]*public\s+(?:static\s+|final\s+|synchronized\s+)*[\w<>\[\],.? ]+?\s+([a-z]\w*)\s*\(", re.M)
INJECT = re.compile(r"@(?:Autowired|Resource|Inject)\b(?:\([^)]*\))?\s+(?:@\w+(?:\([^)]*\))?\s+)*"
                    r"(?:private|protected|public)?\s*(?:static\s+)?(?:final\s+)?([A-Z]\w*)(?:<[^>]*>)?\s+\w+\s*[;=]")
GET_COMP = re.compile(r"getComponent\(\s*([A-Z]\w*)\.class")
STATIC_CALL = re.compile(r"(?<![\w.])([A-Z]\w*[a-z]\w*)\.[a-z]\w*\s*\(")
NEW_OBJ = re.compile(r"\bnew\s+([A-Z]\w*)\s*(?:<[^>]*>)?\s*\(")
DEP_SUFFIX = re.compile(r"(Service|Api|API|Context|Repository|Dao|DAO|Util|Utils|Helper|Manager|Client|Handler|Impl)$")
MAPPING = re.compile(r'@(Request|Get|Post|Put|Delete)Mapping\s*\(\s*(?:(?:value|path)\s*=\s*)?\{?\s*"([^"]*)"')
FEIGN = re.compile(r"@FeignClient\s*\(([^)]*)\)")
ENTITY = re.compile(r'@Entity\s*\(([^)]*)\)')
TASKCFG = re.compile(r"@TaskConfig\s*\(([^)]*)\)", re.S)
KV = re.compile(r'(\w+)\s*=\s*(?:\{\s*)?"?([^",}]*)"?')
SCHED = re.compile(r'@Scheduled\s*\(([^)]*)\)')


def strip_generic(t):
    return re.sub(r"<.*", "", t or "").strip().split(".")[-1]


def parse_kv(s):
    return {k: v.strip() for k, v in KV.findall(s)}


def parse_java(text):
    d = {"t": "java"}
    m = PKG.search(text)
    pkg = m.group(1) if m else ""
    m = TYPE_DECL.search(text)
    if not m:
        return d
    name = m.group(2)
    head = text[:m.start()]
    d.update({
        "pkg": pkg, "name": name, "fqcn": (pkg + "." + name) if pkg else name,
        "kind": m.group(1),
        "extends": [strip_generic(x) for x in re.split(r",(?![^<]*>)", m.group(4) or "") if x.strip()],
        "implements": [strip_generic(x) for x in re.split(r",(?![^<]*>)", m.group(5) or "") if x.strip()],
        "line": text.count("\n", 0, m.start()) + 1,
    })
    annos = {}
    for an in ("RestController", "Controller", "Service", "Component", "Repository"):
        mm = re.search(ANNO_VAL.format(name=an), head)
        if mm:
            annos[an] = mm.group(1)
        elif re.search(r"@%s\b" % an, head):
            annos[an] = ""
    d["annos"] = annos
    mm = ENTITY.search(head)
    if mm:
        kv = parse_kv(mm.group(1))
        d["entity"] = {"table": kv.get("table", ""), "id": kv.get("id", "")}
    mm = TASKCFG.search(head)
    if mm:
        d["task"] = parse_kv(mm.group(1))
    mm = FEIGN.search(head)
    if mm:
        d["feign"] = parse_kv(mm.group(1))
    base_map = ""
    mm = MAPPING.search(head)
    if mm:
        base_map = mm.group(2)
    d["base_map"] = base_map
    body = text[m.end():]
    body_off = text.count("\n", 0, m.end())
    eps = []
    for mm in MAPPING.finditer(body):
        after = body[mm.end():mm.end() + 600]
        mn = re.search(r"\b([a-z]\w*)\s*\(", re.sub(r"@\w+(\([^)]*\))?", "", after.split("{")[0]))
        eps.append([mm.group(1), base_map + mm.group(2), mn.group(1) if mn else "",
                    body_off + body.count("\n", 0, mm.start()) + 1])
    for mm in SCHED.finditer(body):
        eps.append(["Scheduled", mm.group(1).strip(), "", body_off + body.count("\n", 0, mm.start()) + 1])
    d["eps"] = eps
    meths = []
    for mm in PUB_METHOD.finditer(body):
        if mm.group(1) != name:
            meths.append([mm.group(1), body_off + body.count("\n", 0, mm.start()) + 1])
    d["methods"] = meths
    deps = {}
    for rx, how in ((INJECT, "inject"), (GET_COMP, "getComponent"), (NEW_OBJ, "new")):
        for mm in rx.finditer(text):
            t = mm.group(1)
            if t == name:
                continue
            if how == "new" and not DEP_SUFFIX.search(t):
                continue
            deps.setdefault(t, how)
    d["deps"] = sorted(deps.items())
    d["statics"] = sorted(set(STATIC_CALL.findall(text)) - {name} - set(deps))
    imports = {}
    for imp in IMPORT.findall(text):
        imports[imp.split(".")[-1]] = imp
    d["imports"] = imports
    tables, msgs = {}, []
    for mm in STR_LIT.finditer(text):
        s = mm.group(1)
        ln = text.count("\n", 0, mm.start()) + 1
        for t in SQL_TBL.findall(s):
            tl = t.lower()
            if tl not in SQL_STOP and "_" in tl or tl in ("project", "frame_user"):
                tables.setdefault(tl, ln)
        if CJK.search(s) and 2 <= len(s) <= 80:
            msgs.append([s, ln])
    d["tables"] = sorted(tables.items())
    d["msgs"] = msgs[:300]
    return d


INIT_PAGE = re.compile(r"""(?:initPage|initDataGrid|epoint\.init\w*)\s*\(\s*['"]([A-Za-z0-9_]+)['"]""")
INIT_VAR = re.compile(r"""initPage\s*\(\s*([A-Za-z_]\w*)\s*,""")
SCRIPT_SRC = re.compile(r"""<script[^>]+src\s*=\s*["']([^"']+\.js)["']""", re.I)
ACTION_URL = re.compile(r"""\b([a-z][a-z0-9_]*action)\.action(?:\?cmd=([A-Za-z0-9_]+))?""", re.I)
EXEC_CMD = re.compile(r"""epoint\.(?:execute|executeWithParam|post)\s*\(\s*['"]([A-Za-z0-9_.?=]+)['"]""")
ACTION_ATTR = re.compile(r"""\baction\s*=\s*["']([A-Za-z0-9_]+)["']""")
OPEN_URL = re.compile(r"""(?:open\w*Dialog|openDialog|openTopDialog|openNewTab|addTab|openWindow|window\.open|location\.href\s*=)\s*\(?\s*(?:["'][^"']*["']\s*,\s*)?["']([./A-Za-z0-9_\-]+)""")
JS_MSG = re.compile(r"""(?:alert|confirm|showTips|toast|tips|alertAndRefresh)\s*\(\s*["']([^"'\n]*[一-鿿][^"'\n]*)["']""")
TITLE = re.compile(r"<title>\s*([^<]{1,80}?)\s*</title>", re.I)


def page_url(rp):
    i = rp.rfind("META-INF/resources/")
    if i < 0:
        i2 = rp.find("/webapp/")
        if i2 < 0:
            return ""
        u = rp[i2 + 8:]
    else:
        u = rp[i + len("META-INF/resources/"):]
    return re.sub(r"\.(html|js)$", "", u)


def parse_page(text, rp):
    d = {"t": "page", "url": page_url(rp)}
    beans = set(INIT_PAGE.findall(text))
    for var in INIT_VAR.findall(text):  # initPage(initAction) 变量形式
        for b in re.findall(r"\b%s\s*=\s*['\"]([A-Za-z0-9_]+)['\"]" % re.escape(var), text):
            beans.add(b.lower())
    cmds = set()
    for b, c in ACTION_URL.findall(text):
        beans.add(b.lower())
        if c:
            cmds.add(c)
    for c in EXEC_CMD.findall(text):
        cmds.add(c.split("?")[0])
    for c in ACTION_ATTR.findall(text):
        cmds.add(c)
    d["beans"] = sorted(beans)
    d["cmds"] = sorted(cmds)
    base = os.path.dirname(rp)
    opens = set()
    for u in OPEN_URL.findall(text):
        if u.startswith((".", "/")) or "/" in u:
            if u.startswith("."):
                u = rel(".", os.path.normpath(os.path.join(base, u)))
            opens.add(page_url(u) or u.split("?")[0])
    d["opens"] = sorted(opens)[:50]
    scripts = []
    for u in SCRIPT_SRC.findall(text):
        if "frame/" in u or "rest/resource" in u or u.startswith("http"):
            continue
        scripts.append(rel(".", os.path.normpath(os.path.join(base, u.split("?")[0]))))
    d["scripts"] = scripts
    m = TITLE.search(text)
    d["title"] = m.group(1) if m else ""
    msgs = []
    for mm in JS_MSG.finditer(text):
        msgs.append([mm.group(1), text.count("\n", 0, mm.start()) + 1])
    d["msgs"] = msgs[:100]
    return d


DDL = re.compile(r"\b(create\s+table(?:\s+if\s+not\s+exists)?|alter\s+table|drop\s+table(?:\s+if\s+exists)?)\s+`?([A-Za-z][A-Za-z0-9_]*)`?", re.I)


def parse_sql(text):
    t = {}
    for op, name in DDL.findall(text):
        t.setdefault(name.lower(), op.split()[0].lower())
    return {"t": "sql", "ddl": sorted(t.items())}


def parse_props(text, rp):
    keys = []
    if rp.endswith(".properties"):
        for i, l in enumerate(text.split("\n"), 1):
            m = re.match(r"\s*([A-Za-z0-9_.\-\[\]]+)\s*[=:]", l)
            if m and not l.lstrip().startswith(("#", "!")):
                keys.append([m.group(1), i])
    else:
        stack = []
        for i, l in enumerate(text.split("\n"), 1):
            if not l.strip() or l.lstrip().startswith(("#", "-")):
                continue
            m = re.match(r"(\s*)([A-Za-z0-9_.\-]+)\s*:", l)
            if not m:
                continue
            ind = len(m.group(1))
            while stack and stack[-1][0] >= ind:
                stack.pop()
            stack.append((ind, m.group(2)))
            keys.append([".".join(k for _, k in stack), i])
    return {"t": "conf", "keys": keys[:2000]}


def parse_file(rp, text):
    if rp.endswith(".java"):
        return parse_java(text)
    if rp.endswith((".html", ".js")):
        return parse_page(text, rp)
    if rp.endswith(".sql"):
        return parse_sql(text)
    return parse_props(text, rp)

# ----------------------------------------------------------------- build

def cache_path(cfg):
    return os.path.join(cfg["_out"], ".cache.json.gz")


def load_cache(cfg):
    p = cache_path(cfg)
    if not os.path.exists(p):
        return {}
    try:
        with gzip.open(p, "rt", encoding="utf-8") as f:
            c = json.load(f)
        return c.get("files", {}) if c.get("ver") == CACHE_VER else {}
    except Exception:
        return {}


def build(cfg, full=False, quiet=False):
    t0 = time.time()
    root = cfg["_root"]
    os.makedirs(cfg["_out"], exist_ok=True)
    cache = {} if full else load_cache(cfg)
    # 只保留本次 roots 范围内的旧缓存
    files, poms = scan(cfg)
    t_scan = time.time() - t0
    new_cache, n_parsed, n_same = {}, 0, 0
    for rp, (size, mtime) in files.items():
        old = cache.get(rp)
        if old and old["size"] == size and old["mtime"] == mtime:
            new_cache[rp] = old
            continue
        try:
            text, raw = read_text(os.path.join(root, rp))
        except OSError:
            continue
        sha = hashlib.sha1(raw).hexdigest()[:12]
        if old and old["sha"] == sha:
            old.update(size=size, mtime=mtime)
            new_cache[rp] = old
            n_same += 1
            continue
        try:
            data = parse_file(rp, text)
        except Exception as e:  # 解析失败不影响整体
            data = {"t": "err", "err": str(e)}
        new_cache[rp] = {"size": size, "mtime": mtime, "sha": sha, "d": data}
        n_parsed += 1
    removed = len(set(cache) - set(new_cache))
    for rp, c in new_cache.items():
        c["mod"] = module_of(rp, poms)
    with gzip.open(cache_path(cfg), "wt", encoding="utf-8") as f:
        json.dump({"ver": CACHE_VER, "root": root, "built": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "files": new_cache}, f, ensure_ascii=False)
    stats = emit(cfg, new_cache)
    print("gzindex: 扫描 %d 文件(%.1fs)，重新解析 %d，内容未变 %d，删除 %d，总耗时 %.1fs"
          % (len(files), t_scan, n_parsed, n_same, removed, time.time() - t0))
    if quiet:
        return
    for k, v in stats.items():
        print("  %-14s %6d 行" % (k, v))


def emit(cfg, cache):
    out = cfg["_out"]
    classes, actions, pages, entities, tasks, eps, deps, tblref, msgs, confs, impls = ([] for _ in range(11))
    known, known_fq, fq2rp = {}, set(), {}
    for rp, c in cache.items():
        d = c["d"]
        if d.get("t") == "java" and d.get("name"):
            known.setdefault(d["name"], []).append(rp)
            known_fq.add(d.get("fqcn", ""))
            fq2rp[d.get("fqcn", "")] = rp
    for rp, c in cache.items():
        d, mod = c["d"], c.get("mod", "")
        t = d.get("t")
        if t == "java" and d.get("name"):
            name = d["name"]
            annos = d.get("annos", {})
            role = ("action" if "RestController" in annos or "Controller" in annos else
                    "entity" if "entity" in d else
                    "feign" if "feign" in d else
                    "service" if "Service" in annos or "Component" in annos else
                    "repository" if "Repository" in annos else
                    "interface" if d["kind"] == "interface" else "")
            classes.append([name, d["fqcn"], d["kind"], role, d["extends"], d["implements"], mod, "%s:%s" % (rp, d["line"])])
            for i in d["implements"] + d["extends"]:
                if d["kind"] == "class":
                    impls.append([i, name, rp])
            if "RestController" in annos or "Controller" in annos:
                bean = annos.get("RestController") or annos.get("Controller") or (name[0].lower() + name[1:])
                actions.append([bean.lower(), name, mod, d["extends"],
                                [m for m, _ in d.get("methods", [])], [t_ for t_, _ in d.get("deps", [])], rp])
            if "entity" in d:
                entities.append([d["entity"]["table"].lower(), d["entity"]["id"], name, mod, rp])
                tblref.append([d["entity"]["table"].lower(), "entity", name, rp])
            if "task" in d:
                tk = d["task"]
                tasks.append([tk.get("TaskCode", ""), tk.get("TaskName", "") or tk.get("Description", ""), tk.get("TableName", "").lower(), name, rp])
            if "feign" in d:
                eps.append(["Feign", d["feign"].get("contextId", "") or d["feign"].get("name", ""), d.get("base_map", ""), name, rp])
            for kind, path, meth, ln in d.get("eps", []):
                eps.append([kind, path, meth, name, "%s:%s" % (rp, ln)])
            seen_dep = set()
            imps = d.get("imports", {})

            def target(dep):
                """按 import > 同包 > 唯一同名 解析依赖的确切文件"""
                fq = imps.get(dep) or ((d.get("pkg", "") + "." + dep) if d.get("pkg") else dep)
                if fq in fq2rp:
                    return fq2rp[fq]
                if dep in imps:  # 显式 import 了项目外的同名类
                    return ""
                cands = known.get(dep, [])
                return cands[0] if len(cands) == 1 else ""

            for dep, how in d.get("deps", []):
                seen_dep.add(dep)
                tg = target(dep)
                deps.append([name, dep, how, "y" if tg else "", rp, tg])
            for dep in d.get("statics", []):  # 静态调用：只保留本项目类
                if dep in known and dep not in seen_dep:
                    seen_dep.add(dep)
                    tg = target(dep)
                    if tg:
                        deps.append([name, dep, "static", "y", rp, tg])
            for simple, fq in imps.items():  # import 了本项目类
                if fq in known_fq and simple not in seen_dep and simple != name:
                    deps.append([name, simple, "import", "y", rp, fq2rp[fq]])
            for tb, ln in d.get("tables", []):
                tblref.append([tb, "sql", name, "%s:%s" % (rp, ln)])
            for s, ln in d.get("msgs", []):
                msgs.append([s, "java", "%s:%s" % (rp, ln)])
        elif t == "page":
            if rp.endswith(".html") and d.get("scripts"):  # 合并页面引用的本地js
                d = dict(d)
                bs, cs = set(d.get("beans", [])), set(d.get("cmds", []))
                for sp in d["scripts"]:
                    js = cache.get(sp, {}).get("d", {})
                    bs.update(js.get("beans", []))
                    cs.update(js.get("cmds", []))
                d["beans"], d["cmds"] = sorted(bs), sorted(cs)
            d = dict(d, url=page_url(rp))
            if d.get("beans") or d.get("cmds") or rp.endswith(".html"):
                pages.append([d["url"], d.get("title", ""), d.get("beans", []), d.get("cmds", []),
                              d.get("opens", []), mod, rp])
            for s, ln in d.get("msgs", []):
                msgs.append([s, "page", "%s:%s" % (rp, ln)])
        elif t == "sql":
            for tb, op in d.get("ddl", []):
                tblref.append([tb, "ddl-" + op, "", rp])
        elif t == "conf":
            for k, ln in d.get("keys", []):
                confs.append([k, mod, "%s:%s" % (rp, ln)])
    st = {}
    st["class.tsv"] = write_tsv(os.path.join(out, "class.tsv"),
                                ["name", "fqcn", "kind", "role", "extends", "implements", "module", "file"], classes)
    st["impl.tsv"] = write_tsv(os.path.join(out, "impl.tsv"), ["super_or_interface", "impl_class", "file"], impls)
    st["action.tsv"] = write_tsv(os.path.join(out, "action.tsv"),
                                 ["bean", "class", "module", "extends", "methods", "deps", "file"], actions)
    st["page.tsv"] = write_tsv(os.path.join(out, "page.tsv"),
                               ["url", "title", "beans", "cmds", "opens", "module", "file"], pages)
    st["entity.tsv"] = write_tsv(os.path.join(out, "entity.tsv"), ["table", "id", "class", "module", "file"], entities)
    st["workflow.tsv"] = write_tsv(os.path.join(out, "workflow.tsv"),
                                   ["taskcode", "taskname", "table", "class", "file"], tasks)
    st["endpoint.tsv"] = write_tsv(os.path.join(out, "endpoint.tsv"), ["kind", "path", "method", "class", "file"], eps)
    st["dep.tsv"] = write_tsv(os.path.join(out, "dep.tsv"), ["class", "uses", "how", "in_project", "file", "target"], deps)
    st["table.tsv"] = write_tsv(os.path.join(out, "table.tsv"), ["table", "how", "class", "file"], tblref)
    st["msg.tsv"] = write_tsv(os.path.join(out, "msg.tsv"), ["text", "src", "file"], msgs)
    st["conf.tsv"] = write_tsv(os.path.join(out, "conf.tsv"), ["key", "module", "file"], confs)
    st["menu.tsv"] = emit_menu(cfg, pages)
    write_tsv(os.path.join(out, "manifest.tsv"), ["file", "size", "mtime", "sha1", "module"],
              [[rp, c["size"], c["mtime"], c["sha"], c.get("mod", "")] for rp, c in cache.items()])
    return st


def emit_menu(cfg, pages):
    rows = []
    url_files = {}
    for p in pages:
        if p[6].endswith(".html") and p[0]:
            url_files.setdefault(p[0].split("/")[-1].lower(), []).append((p[0].lower(), p[6]))
    for csvp in cfg.get("menu_csv", []):
        path = os.path.join(cfg["_root"], csvp)
        if not os.path.exists(path):
            continue
        import csv
        import io
        text, _ = read_text(path)
        rd = csv.reader(io.StringIO(text))
        next(rd, None)
        for r in rd:
            if len(r) < 3:
                continue
            r += [""] * (7 - len(r))
            for u in r[2].split(";"):
                u0 = re.sub(r"^\{\w+\}/", "", u.split("?")[0].strip().lstrip("/"))  # 去掉 {tpframe}/ 等占位前缀
                if not u0:
                    continue
                u0 = u0.lower()
                hit = [f for (pu, f) in url_files.get(u0.split("/")[-1], []) if pu == u0 or pu.endswith("/" + u0)]
                rows.append([r[1], r[0], u.strip(), r[3].lower(), r[4], r[5].lower(), r[6], hit])
    return write_tsv(os.path.join(cfg["_out"], "menu.tsv"),
                     ["menu", "modulecode", "url", "main_table", "main_table_cn", "sub_table", "sub_table_cn", "page_file"],
                     rows)

# ----------------------------------------------------------------- query

class Idx:
    def __init__(self, cfg):
        o = cfg["_out"]
        self.cfg = cfg
        self.t = {n: read_tsv(os.path.join(o, n + ".tsv")) for n in
                  ("menu", "page", "action", "class", "impl", "dep", "entity", "table", "workflow", "endpoint", "msg", "conf")}
        self.cls = {}
        for r in self.t["class"]:
            self.cls.setdefault(r["name"], []).append(r)
        self.act = {}
        for r in self.t["action"]:
            self.act.setdefault(r["bean"], []).append(r)
        self.act_by_cls = {r["class"]: r for r in self.t["action"]}
        self.dep = {}
        for r in self.t["dep"]:
            self.dep.setdefault(r["class"], []).append(r)
        self.impl = {}
        for r in self.t["impl"]:
            self.impl.setdefault(r["super_or_interface"], []).append(r)
        self.tbl = {}
        for r in self.t["table"]:
            self.tbl.setdefault(r["class"], set()).add(r["table"])


# framework-notes.md：框架基类行为速查（手工维护、不在索引内）。trace/q 把命中的条目号指给使用者。
_FN_ID = re.compile(r"^\|\s*(\d+\.\d+)\s*\|")          # 表格条目行：| 1.2 | ...
_FN_HEAD = re.compile(r"^#{2,3}\s+(附\s*\d+|\d+[a-z]*)")  # ## 1. / ## 1b. / ### 附 1：
_NOT_IDENT = "(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])"


@functools.lru_cache(maxsize=None)
def _fw_rows(path):
    if not os.path.exists(path):
        return ()
    rows, label = [], "说明"
    for i, line in enumerate(read_text(path)[0].splitlines(), 1):
        h = _FN_HEAD.match(line)
        if h:
            g = h.group(1).replace(" ", "")
            label = g if g.startswith("附") else "§" + g
        m = _FN_ID.match(line)
        rows.append((i, m.group(1) if m else label, line))
    return tuple(rows)


def fw_rows(cfg):
    """[(行号, 标签, 文本)]；标签 = 条目号 1.2 / 附1 / §3，首个小节前为"说明"。文件不存在返回空。"""
    return _fw_rows(os.path.join(cfg["_root"], cfg["framework_notes"]))


def fw_hint(cfg, names):
    """framework-notes 中整词提到这些类名的条目（跳过"说明"），返回 ' → 先查 ...：1.1,1.2' 或空串。"""
    pats = [re.compile(_NOT_IDENT % re.escape(n)) for n in names if n]
    refs = []
    for _, label, line in fw_rows(cfg):
        if label != "说明" and label not in refs and any(p.search(line) for p in pats):
            refs.append(label)
    if not refs:
        return ""
    return " → 先查 %s：%s%s" % (cfg["framework_notes"], ",".join(refs[:10]),
                               " 等 %d 处" % len(refs) if len(refs) > 10 else "")


def fw_snip(line, kwl, width=110):
    t = _FN_ID.sub("", line).strip(" |>")
    a = max(0, t.lower().find(kwl) - 30)
    return ("…" if a else "") + t[a:a + width] + ("…" if a + width < len(t) else "")


def q(cfg, kw):
    kwl = kw.lower()
    fw = [r for r in fw_rows(cfg) if kwl in r[2].lower()]
    if fw:
        print("== framework-notes (%d)  %s（框架基类已确证行为，不在索引内）" % (len(fw), cfg["framework_notes"]))
        for i, label, line in fw[:15]:
            print("  L%d [%s] %s" % (i, label, fw_snip(line, kwl)))
        if len(fw) > 15:
            print("  ... 共 %d 处，直接打开文档查看" % len(fw))
    ix = Idx(cfg)
    for name, rows in ix.t.items():
        hits = [r for r in rows if any(kwl in (v or "").lower() for v in r.values())]
        if not hits:
            continue
        print("== %s (%d)" % (name, len(hits)))
        for r in hits[:30]:
            print("  " + " | ".join(v for v in r.values() if v))
        if len(hits) > 30:
            print("  ... 共 %d 条，请缩小关键字" % len(hits))


def trace(cfg, kw, depth=2):
    ix = Idx(cfg)
    kwl = kw.lower()
    seen = set()

    def p(lvl, s):
        print("  " * lvl + s)

    hinted = set()

    def framework_hint(c, lvl):
        """继承链（项目内中间类 → 首个项目外基类）或本类在 framework-notes 中有条目时提示。"""
        chain, s = [], c["extends"].split(",")[0].rsplit(".", 1)[-1]
        while s and s not in chain and len(chain) < 6:
            chain.append(s)
            r = ix.cls.get(s)
            if not r:
                break
            s = r[0]["extends"].split(",")[0].rsplit(".", 1)[-1]
        h = fw_hint(cfg, chain)
        if h:
            tail = "" if chain[-1] in ix.cls else " [项目外/框架类]"
            if chain[-1] in hinted:
                p(lvl, "继承 %s%s（框架说明见上）" % (" → ".join(chain), tail))
            else:
                hinted.add(chain[-1])
                p(lvl, "继承 %s%s%s" % (" → ".join(chain), tail, h))
        h = fw_hint(cfg, [c["name"]])
        if h:
            p(lvl, "framework-notes 提到本类%s" % h)

    def show_class(name, lvl, d, tfile=""):
        key = ("c", tfile or name)
        if key in seen:
            p(lvl, "%s (见上)" % name)
            return
        seen.add(key)
        rows = ix.cls.get(name)
        if not rows:
            p(lvl, "%s  [项目外/框架类]%s" % (name, fw_hint(cfg, [name])))
            return
        if tfile:
            rows = [r for r in rows if r["file"].split(":")[0] == tfile] or rows
        elif len(rows) > 1:
            p(lvl, "%s  [同名类 %d 个，未能确定，列出前 3]" % (name, len(rows)))
        for c in rows[:3]:
            tb = sorted(ix.tbl.get(name, []))
            p(lvl, "%s [%s] %s%s" % (name, c["role"] or c["kind"], c["file"],
                                    ("  表:" + ",".join(tb[:12])) if tb else ""))
        if c["kind"] != "interface":
            framework_hint(c, lvl + 1)
        else:
            for im in ix.impl.get(name, [])[:5]:
                show_class(im["impl_class"], lvl + 1, d)
        if d <= 0:
            return
        cfile = c["file"].split(":")[0]
        for dr in ix.dep.get(name, []):
            if dr["in_project"] and (len(rows) == 1 or dr["file"] == cfile):
                show_class(dr["uses"], lvl + 1, d - 1, dr.get("target", ""))

    def show_bean(bean, lvl, cmds=""):
        for a in ix.act.get(bean.lower(), []):
            p(lvl, "Action %s  cmd[%s]" % (bean, cmds) if cmds else "Action %s" % bean)
            show_class(a["class"], lvl + 1, depth, a["file"])
        if bean.lower() not in ix.act:
            p(lvl, "Action %s  [未在索引中找到，可能在产品jar中]" % bean)

    def show_page(pg, lvl):
        key = ("p", pg["file"])
        if key in seen:
            return
        seen.add(key)
        p(lvl, "页面 %s  %s  %s" % (pg["url"], pg["title"], pg["file"]))
        for b in [b for b in pg["beans"].split(",") if b]:
            show_bean(b, lvl + 1, pg["cmds"])

    found = False
    # 1 菜单（无本仓库页面的菜单在产品 jar 中，只汇总不展开）
    ms = [m for m in ix.t["menu"] if kwl in m["menu"].lower() or kwl == m["modulecode"]]
    outside = [m for m in ms if not m["page_file"]]
    if len(ms) > 30:
        ms = [m for m in ms if m["page_file"]]
    if outside:
        print("（%d 条菜单地址不在本仓库，属产品 jar：%s）" % (len(outside), "; ".join(sorted(set(m["menu"] for m in outside))[:10])))
    for m in ms:
        if m["page_file"] or len(ms) <= 30:
            found = True
            p(0, "菜单 %s(%s) %s  主表:%s 子表:%s" % (m["menu"], m["modulecode"], m["url"], m["main_table"], m["sub_table"]))
            for f in [f for f in m["page_file"].split(",") if f]:
                for pg in ix.t["page"]:
                    if pg["file"] == f:
                        show_page(pg, 1)
    # 2 页面URL
    if not found:
        pgs = [pg for pg in ix.t["page"] if kwl in pg["url"].lower() or kwl in pg["title"].lower()]
        for pg in pgs[:20]:
            found = True
            show_page(pg, 0)
    # 3 bean / 类
    if not found and kwl in ix.act:
        found = True
        show_bean(kwl, 0)
        for pg in ix.t["page"]:
            if kwl in pg["beans"].split(","):
                p(1, "<- 被页面引用 %s" % pg["file"])
    if not found and kw in ix.cls:
        found = True
        show_class(kw, 0, depth)
        users = [r for r in ix.t["dep"] if r["uses"] == kw]
        for u in users[:40]:
            a = ix.act_by_cls.get(u["class"])
            p(1, "<- 被使用 %s (%s)%s" % (u["class"], u["how"], ("  bean:" + a["bean"]) if a else ""))
    # 4 表
    if not found:
        rows = [r for r in ix.t["table"] if r["table"] == kwl]
        if rows:
            found = True
            p(0, "表 %s" % kwl)
            for r in rows:
                p(1, "%s %s %s" % (r["how"], r["class"], r["file"]))
            for w in ix.t["workflow"]:
                if w["table"] == kwl:
                    p(1, "工作流 %s %s %s" % (w["taskcode"], w["taskname"], w["file"]))
            for m in ix.t["menu"]:
                if kwl in (m["main_table"], m["sub_table"]):
                    p(1, "菜单 %s %s" % (m["menu"], m["url"]))
    if not found:
        print("trace 未命中，改用全文索引搜索：")
        q(cfg, kw)


def check(cfg, files):
    root = cfg["_root"]
    man = {r["file"]: r for r in read_tsv(os.path.join(cfg["_out"], "manifest.tsv"))}
    targets = files or list(man)
    changed = 0
    for f in targets:
        f = f.replace("\\", "/").split(":")[0]
        if os.path.isabs(f):
            f = rel(root, f)
        r = man.get(f)
        ap = os.path.join(root, f)
        if not os.path.exists(ap):
            print("已删除  " + f)
            changed += 1
            continue
        if not r:
            print("未索引  " + f)
            changed += 1
            continue
        st = os.stat(ap)
        if st.st_size == int(r["size"]) and int(st.st_mtime) == int(r["mtime"]):
            if files:
                print("未变更  " + f)
            continue
        _, raw = read_text(ap)
        if hashlib.sha1(raw).hexdigest()[:12] != r["sha1"]:
            print("已变更  " + f)
            changed += 1
        elif files:
            print("未变更  " + f)
    print("变更文件 %d 个%s" % (changed, "，建议执行 build" if changed else ""))


def auto_refresh(cfg, max_age=300):
    """查询前自动增量更新：与具体 agent/harness 无关。
    仅 Windows 本地盘执行（约 2 秒）；索引 5 分钟内更新过则跳过；GZINDEX_NO_AUTO=1 可关闭。"""
    if os.name != "nt" or os.environ.get("GZINDEX_NO_AUTO") == "1":
        return False
    cp = cache_path(cfg)
    if os.path.exists(cp) and time.time() - os.path.getmtime(cp) < max_age:
        return False
    build(cfg, quiet=True)
    return True


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build", "q", "trace", "check", "card"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--config")
    ap.add_argument("--roots")
    ap.add_argument("--out")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--list", action="store_true", help="card: 只列出各域命中文件数")
    ap.add_argument("--cover", nargs="?", type=int, const=1, help="card: [N] 列出未归属文件数>=N的未归属任何业务域的模块/包（发现漏建的卡）")
    ap.add_argument("--init", action="store_true", help="card: 初始化 _docs/features/domains.json（从 templates 复制）")
    ap.add_argument("--pending", action="store_true", help="card: 检查哪些卡片过期/有无未建卡新模块（只提示）")
    ap.add_argument("--sync", action="store_true", help="card: [域名...] 刷新过期卡片的自动部分（人工触发）")
    ap.add_argument("--add", action="store_true", help="card: <域名> <模块片段> [包...] 新增业务域并生成卡片")
    ap.add_argument("--ignore", action="store_true", help="card: <模块/包...> 新模块不建卡，归通用域")
    ap.add_argument("--auto", action="store_true", help="会话钩子用：非 Windows 跳过，输出精简")
    a = ap.parse_intermixed_args()
    cfg = load_cfg(a)
    if a.cmd in ("q", "trace") and not " ".join(a.args).strip():
        sys.exit("关键字为空（若 PowerShell 中文参数异常，请先执行 [Console]::InputEncoding=[Text.Encoding]::UTF8 或改用英文类名/表名）")
    if a.cmd == "build":
        if a.auto and os.name != "nt":
            print("gzindex: 非 Windows 环境跳过自动 build（定位后用 check 校验文件）")
        else:
            build(cfg, a.full, quiet=a.auto)
        if a.auto and os.environ.get("GZINDEX_NO_CARD_HINT") != "1":
            sys.path.insert(0, HERE)
            import gzcard
            gzcard.apply_cfg(cfg)
            if not os.path.exists(os.path.join(cfg["_root"], "_docs/features/domains.json")):
                return  # 未启用功能卡：静默
            try:
                gzcard.pending(cfg, cache_path(cfg), hook=True)
            except Exception as e:  # 提示失败不影响会话
                print("gzindex: 功能卡检查跳过（%s）" % e)
    elif a.cmd == "q":
        auto_refresh(cfg)
        q(cfg, " ".join(a.args))
    elif a.cmd == "trace":
        auto_refresh(cfg)
        trace(cfg, " ".join(a.args), a.depth)
    elif a.cmd == "card":
        sys.path.insert(0, HERE)
        import gzcard
        gzcard.apply_cfg(cfg)
        spec = os.path.join(cfg["_root"], "_docs/features/domains.json")
        if a.init:
            if os.path.exists(spec):
                sys.exit("已存在：%s" % spec)
            os.makedirs(os.path.dirname(spec), exist_ok=True)
            import shutil
            shutil.copy(os.path.join(HERE, "templates", "domains.json"), spec)
            rd = os.path.join(os.path.dirname(spec), "README.md")
            if not os.path.exists(rd):
                shutil.copy(os.path.join(HERE, "templates", "features-README.md"), rd)
            print("已创建 %s：请把\"示例业务域\"改成实际业务域（或用 card --add 逐个添加后删掉示例），再执行 card 生成卡片。" % spec)
            return
        if not os.path.exists(spec):
            sys.exit("尚未启用功能卡：先执行 python tools/gzindex/gzindex.py card --init")
        if a.cover:
            gzcard.cover(cfg, cache_path(cfg), a.cover)
        elif a.pending:
            gzcard.pending(cfg, cache_path(cfg), int(a.args[0]) if a.args else 5)
        elif a.sync:
            gzcard.sync(cfg, read_tsv, cache_path(cfg), a.args)
        elif a.add:
            gzcard.add_domain(cfg, read_tsv, cache_path(cfg), a.args)
        elif a.ignore:
            gzcard.ignore(cfg, cache_path(cfg), a.args)
        else:
            gzcard.run(cfg, read_tsv, cache_path(cfg), a.args, a.list)
    else:
        check(cfg, a.args)


if __name__ == "__main__":
    main()
