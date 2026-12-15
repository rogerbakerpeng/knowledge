# -*- coding: utf-8 -*-
"""
epcard - 由 epindex 索引生成业务功能卡的自动部分（入口/调用链/表/接口/影响面/提示文案线索）。

  python epindex.py card                 # 按 _docs/features/domains.json 生成全部域
  python epindex.py card 客房管理 订餐管理  # 只生成指定域
  python epindex.py card --list          # 列出各域命中的文件数

功能卡中 <!-- AUTO:BEGIN --> ... <!-- AUTO:END --> 之间由脚本覆盖，其余（业务规则、疑点、变更记录）人工维护，重新生成不会丢失。
"""
import gzip
import json
import os
import re
import time

AUTO_B, AUTO_E = "<!-- AUTO:BEGIN -->", "<!-- AUTO:END -->"
RULE_WORDS = re.compile(r"不能|不可|不允许|请先|请选择|请上传|请填写|必须|仅|只能|超过|不足|未完成|未审核|尚未|已存在|已经|失败|不存在|为空|重复|禁止|无法|不符合|须|应当|不得|不一致|过期|截止|逾期")

MANUAL_TPL = """
## 业务规则（读代码核实）

> 每条注明代码位置 `类.java:行`；✅ 已核实 / ⚠️ 待核实

## 疑点 / 待确认

## 变更记录

| 日期 | 需求/问题 | 改动文件 | 说明 |
|---|---|---|---|
| {date} | 建卡 | — | epindex card 生成 |
"""


# 模块名显示时去掉的前缀、包分组时跳过的目录名：可在 epindex.json 用 module_strip / pkg_skip 覆盖或追加
MODULE_STRIP = []


def apply_cfg(cfg):
    global MODULE_STRIP
    if "module_strip" in cfg:
        MODULE_STRIP = list(cfg["module_strip"])
    SKIP_SEG.update(cfg.get("pkg_skip", []))


def short(rp):
    """把长路径压成 模块:包路径 便于阅读"""
    mod = ""
    m = re.search(r"/([\w.-]+)/src/main/", rp)
    if m:
        mod = m.group(1)
        for pre in MODULE_STRIP:
            if mod.startswith(pre):
                mod = mod[len(pre):]
                break
    for k in ("/java/com/epoint/", "META-INF/resources/"):
        i = rp.rfind(k)
        if i >= 0:
            return "%s:%s" % (mod, rp[i + len(k):]) if mod else rp[i + len(k):]
    return rp


def in_scope(rp, rules):
    for r in rules:
        if r["module"] not in rp:
            continue
        pk = r.get("pkgs") or []
        if pk and not any("/%s/" % p in rp for p in pk):
            continue
        ex = r.get("exclude")
        if ex and re.search(ex, rp):
            continue
        return True
    return False


def domain_files(cache, dom, doms):
    """域命中的文件；fallback 域 = 不属于其他任何域的 Java/页面/SQL"""
    if dom.get("fallback"):
        others = [d for d in doms if not d.get("fallback")]
        return {rp for rp in cache if rp.endswith((".java", ".html"))
                and not any(in_scope(rp, d["rules"]) for d in others)}
    return {rp for rp in cache if in_scope(rp, dom["rules"])}


def gen(cfg, read_tsv, cache, dom, files=None):
    out = cfg["_out"]
    T = lambda n: read_tsv(os.path.join(out, n + ".tsv"))
    rules = dom["rules"]
    if files is None:
        files = {rp for rp in cache if in_scope(rp, rules)}
    fbase = lambda f: f.split(":")[0]
    L = []
    w = L.append
    classes = [r for r in T("class") if fbase(r["file"]) in files]
    pages = [r for r in T("page") if r["file"] in files and r["file"].endswith(".html")]
    actions = {r["bean"]: r for r in T("action") if r["file"] in files}
    allact = {r["bean"]: r for r in T("action")}
    if dom.get("fallback"):
        rules = [{"module": "（兜底：不属于其他任何业务域的代码）"}]
    w("> 范围：%s　文件 %d（Java 类 %d，页面 %d）　生成 %s　刷新：`python tools/epindex/epindex.py card %s`"
      % ("; ".join("%s%s" % (r["module"], ("[" + ",".join(r["pkgs"]) + "]") if r.get("pkgs") else "") for r in rules),
         len(files), len(classes), len(pages), time.strftime("%Y-%m-%d"), dom["name"]))
    w("> 路径格式 `模块:包路径`（模块名已省略 epindex.json 中 module_strip 配置的前缀）；用 `epindex.py trace <类名>` 可得完整路径。\n")

    # 1 入口
    pf = {p["file"] for p in pages}
    menus = [m for m in T("menu") if any(f in pf for f in m["page_file"].split(",") if f)]
    w("## 1. 菜单入口\n")
    if menus:
        w("| 菜单 | 编码 | URL |\n|---|---|---|")
        seen = set()
        for m in sorted(menus, key=lambda x: (x["menu"], x["url"])):
            k = (m["menu"], m["modulecode"], m["url"])
            if k not in seen:
                seen.add(k)
                w("| %s | %s | %s |" % k)
    else:
        w("（菜单导出中未匹配到本域页面；可能为弹窗/工作流页面或菜单导出未覆盖）")
    w("")

    # 2 页面 -> Action
    w("## 2. 页面 → Action → cmd\n")
    w("| 页面 | 标题 | Action 类 | cmd |\n|---|---|---|---|")
    for p in sorted(pages, key=lambda x: x["url"]):
        cls = []
        for b in [b for b in p["beans"].split(",") if b]:
            a = actions.get(b) or allact.get(b)
            cls.append(a["class"] + ("" if b in actions else "（域外）") if a else b + "（未索引/产品jar）")
        w("| %s | %s | %s | %s |" % (short(p["file"]), p["title"], "<br>".join(cls), p["cmds"].replace(",", ", ")))
    w("")

    # 3 类清单
    w("## 3. 类清单\n")
    order = ["action", "service", "repository", "entity", "feign", "interface", "class", ""]
    groups = {}
    for c in classes:
        groups.setdefault(c["role"] or c["kind"], []).append(c)
    for role in sorted(groups, key=lambda r: order.index(r) if r in order else 99):
        lst = sorted(groups[role], key=lambda c: c["file"])
        w("**%s**（%d）" % (role or "other", len(lst)))
        for c in lst:
            ext = (" extends " + c["extends"]) if c["extends"] else ""
            w("- `%s`%s — %s" % (c["name"], ext, short(c["file"])))
        w("")

    # 4 表 / 工作流
    w("## 4. 表与工作流\n")
    ents = {r["table"]: r for r in T("entity") if r["file"] in files}
    trefs = {}
    for r in T("table"):
        if fbase(r["file"]) in files:
            trefs.setdefault(r["table"], set()).add(r["class"] or os.path.basename(fbase(r["file"])))
    wf = [r for r in T("workflow") if r["file"] in files]
    wft = {}
    for r in wf:
        wft.setdefault(r["table"], []).append("%s(%s)" % (r["taskcode"] or "-", r["taskname"]))
    w("| 表 | 实体(本域) | 工作流 TaskCode | 读写类 |\n|---|---|---|---|")
    for t in sorted(set(trefs) | set(ents), key=lambda t: (t not in ents, t)):
        users = sorted(trefs.get(t, []))
        w("| %s | %s | %s | %s |" % (t, ents[t]["class"] if t in ents else "", ", ".join(sorted(set(wft.get(t, [])))),
                                     ", ".join(users[:6]) + (" …共%d" % len(users) if len(users) > 6 else "")))
    w("")

    # 5 接口 / 定时任务
    eps = [r for r in T("endpoint") if fbase(r["file"]) in files]
    jobs = [c for c in classes if c["name"].endswith("Job") or "Job" in c["implements"].split(",")]
    if eps or jobs:
        w("## 5. 接口与定时任务\n")
        for e in eps:
            w("- %s `%s` %s.%s" % (e["kind"], e["path"], e["class"], e["method"]))
        for j in jobs:
            w("- 定时任务 `%s` — %s" % (j["name"], short(j["file"])))
        w("")

    # 6 影响面
    w("## 6. 影响面（域外调用本域的类）\n")
    cls_file = {fbase(c["file"]): c for c in classes}
    imp = {}
    for r in T("dep"):
        tg = r.get("target", "")
        if tg in files and r["file"] not in files and r["how"] != "import":
            c = cls_file.get(tg)
            if c and c["role"] not in ("entity",):
                imp.setdefault(c["name"], set()).add("%s（%s）" % (r["class"], short(r["file"]).split(":")[0]))
    if imp:
        for k in sorted(imp, key=lambda k: -len(imp[k])):
            v = sorted(imp[k])
            w("- `%s` ← %d 处：%s%s" % (k, len(v), "、".join(v[:12]), " …" if len(v) > 12 else ""))
    else:
        w("（无域外直接依赖）")
    w("")

    # 7 提示文案线索
    w("## 7. 提示文案 → 代码位置（规则线索）\n")
    n = 0
    for rp in sorted(files):
        d = cache[rp]["d"]
        if d.get("t") != "java":
            continue
        ms, seen = [], set()
        for s, ln in d.get("msgs", []):
            s2 = s.replace('\\"', '"')
            if 4 <= len(s2) <= 70 and RULE_WORDS.search(s2) and s2 not in seen:
                seen.add(s2)
                ms.append("%s(:%s)" % (s2, ln))
        if ms:
            w("- `%s`：%s" % (d.get("name", os.path.basename(rp)), "；".join(ms[:8]) + (" …" if len(ms) > 8 else "")))
            n += 1
        if n >= 60:
            w("- …（更多用 `epindex.py q <关键字>` 查询）")
            break
    if not n:
        w("（无）")
    return "\n".join(L), len(files)


def run(cfg, read_tsv, cache_path, names, list_only=False):
    root = cfg["_root"]
    spec_p = os.path.join(root, "_docs/features/domains.json")
    with open(spec_p, encoding="utf-8") as f:
        doms = json.load(f)["domains"]
    alld = doms
    if names:
        doms = [d for d in doms if d["name"] in names]
    with gzip.open(cache_path, "rt", encoding="utf-8") as f:
        cache = json.load(f)["files"]
    done = []
    for dom in doms:
        files = domain_files(cache, dom, alld)
        if list_only:
            print("%-28s %5d" % (dom["name"], len(files)))
            continue
        body, nf = gen(cfg, read_tsv, cache, dom, files)
        p = os.path.join(root, "_docs/features", dom["name"] + ".md")
        auto = "%s\n%s\n%s" % (AUTO_B, body, AUTO_E)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                old = f.read()
            if AUTO_B in old and AUTO_E in old:
                new = old[:old.index(AUTO_B)] + auto + old[old.index(AUTO_E) + len(AUTO_E):]
            else:
                print("跳过（已有手工卡片且无 AUTO 标记）：%s" % p)
                continue
        else:
            new = "# %s\n\n%s\n%s" % (dom["name"], auto, MANUAL_TPL.format(date=time.strftime("%Y-%m-%d")))
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
        print("生成 %-28s 文件 %4d  → %s" % (dom["name"], nf, os.path.relpath(p, root)))
        done.append(dom["name"])
    if done and not list_only:
        mark_done(cfg, cache_path, done)


SKIP_SEG = {"action", "service", "api", "impl", "entity", "dao", "repository", "common", "util", "utils",
            "pages", "page", "rest", "vo", "dto"}


def cover(cfg, cache_path, min_n=1):
    """列出未归属任何业务域的 Java/页面，按 模块 → 包 汇总，用于发现漏建的功能卡/新模块"""
    import collections
    root = cfg["_root"]
    with open(os.path.join(root, "_docs/features/domains.json"), encoding="utf-8") as f:
        doms = [d for d in json.load(f)["domains"] if not d.get("fallback")]
    with gzip.open(cache_path, "rt", encoding="utf-8") as f:
        cache = json.load(f)["files"]
    print("（不含 fallback 通用域；未归属的代码由通用域兜底）")
    tot, unc, pk = collections.Counter(), collections.Counter(), collections.defaultdict(collections.Counter)
    for rp in cache:
        if not rp.endswith((".java", ".html")):
            continue
        m = re.search(r"/([\w.-]+)/src/main/", rp)
        mod = m.group(1) if m else rp.split("/")[0]
        tot[mod] += 1
        if any(in_scope(rp, d["rules"]) for d in doms):
            continue
        unc[mod] += 1
        m2 = re.search(r"(?:java/com/epoint/|META-INF/resources/)(.*)/[^/]+$", rp)
        segs = [s for s in (m2.group(1).split("/") if m2 else []) if s not in SKIP_SEG]
        pk[mod]["/".join(segs[:2]) or "(根)"] += 1
    a, b = sum(tot.values()), sum(unc.values())
    print("Java+页面 %d，已归属业务域 %d（%.0f%%），未归属 %d" % (a, a - b, 100.0 * (a - b) / max(a, 1), b))
    for mod in sorted(unc, key=lambda k: -unc[k]):
        if unc[mod] < min_n:
            continue
        print("%-50s 未归属 %4d / %4d" % (mod, unc[mod], tot[mod]))
        print("    " + ", ".join("%s(%d)" % kv for kv in pk[mod].most_common(10)))


# ---------------- 变更提示（hook 调用）与人工触发的刷新 ----------------
# 状态文件记录"上次生成卡片时"各域文件的 sha；hook 只比对并提示，不改卡片。
STATE_NAME = "_docs/features/.card_state.json"


def _load(cfg, cache_path):
    root = cfg["_root"]
    with open(os.path.join(root, "_docs/features/domains.json"), encoding="utf-8") as f:
        doms = json.load(f)["domains"]
    with gzip.open(cache_path, "rt", encoding="utf-8") as f:
        cache = json.load(f)["files"]
    return root, doms, cache


def _state(root):
    p = os.path.join(root, STATE_NAME)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return None


def _save_state(root, st):
    with open(os.path.join(root, STATE_NAME), "w", encoding="utf-8", newline="\n") as f:
        json.dump(st, f, ensure_ascii=False, indent=0, sort_keys=True)


def _snap(cache, files):
    return {rp: cache[rp].get("sha", "") for rp in files if rp in cache}


def _group(rp):
    """未归属文件按 模块/包 分组，作为"新模块"识别单位"""
    m = re.search(r"/([\w.-]+)/src/main/", rp)
    mod = m.group(1) if m else rp.split("/")[0]
    m2 = re.search(r"(?:java/com/epoint/|META-INF/resources/)(.*)/[^/]+$", rp)
    segs = [s for s in (m2.group(1).split("/") if m2 else []) if s not in SKIP_SEG]
    return "%s/%s" % (mod, "/".join(segs[:2]) or "(根)")


def _groups(cache, doms):
    import collections
    fb = [d for d in doms if d.get("fallback")]
    files = domain_files(cache, fb[0], doms) if fb else set()
    g = collections.Counter(_group(rp) for rp in files)
    return g


def _baseline(root, doms, cache):
    st = {"domains": {d["name"]: _snap(cache, domain_files(cache, d, doms)) for d in doms},
          "known_groups": sorted(_groups(cache, doms)), "created": time.strftime("%Y-%m-%d %H:%M")}
    _save_state(root, st)
    return st


def mark_done(cfg, cache_path, names):
    """卡片生成后记录该域当前文件快照"""
    root, doms, cache = _load(cfg, cache_path)
    st = _state(root) or _baseline(root, doms, cache)
    for d in doms:
        if d["name"] in names:
            st["domains"][d["name"]] = _snap(cache, domain_files(cache, d, doms))
    _save_state(root, st)


def pending(cfg, cache_path, min_n=5, hook=False):
    """检测：哪些域的代码自上次生成卡片后有变化；有没有未建卡的新模块/包。只提示，不修改。"""
    root, doms, cache = _load(cfg, cache_path)
    st = _state(root)
    if st is None:
        _baseline(root, doms, cache)
        if not hook:
            print("已建立卡片基线（%s），之后的代码变更会被提示。" % STATE_NAME)
        return 0
    stale = []
    for d in doms:
        now = _snap(cache, domain_files(cache, d, doms))
        old = st["domains"].get(d["name"])
        if old is None:
            stale.append((d["name"], ["（新域，尚未生成卡片）"]))
            continue
        ch = [rp for rp in now if old.get(rp) != now[rp]]
        gone = [rp for rp in old if rp not in now]
        if ch or gone:
            stale.append((d["name"], ["%s%s" % ("+" if rp not in old else "~", os.path.basename(rp)) for rp in ch]
                          + ["-" + os.path.basename(rp) for rp in gone]))
    known = set(st.get("known_groups", []))
    newg = [(g, n) for g, n in _groups(cache, doms).most_common() if n >= min_n and g not in known]
    if not stale and not newg:
        if not hook:
            print("功能卡与代码一致，无需更新。")
        return 0
    print("【epindex 功能卡提示】以下内容自上次生成卡片后有变化（仅提示，未修改任何卡片）：")
    if stale:
        print("■ %d 个业务域的代码有变更，卡片自动部分可能过期：" % len(stale))
        for n, fs in stale[:15]:
            print("  - %s：%s%s" % (n, "、".join(fs[:6]), " …共%d个" % len(fs) if len(fs) > 6 else ""))
        print("  → 刷新：python tools/epindex/epindex.py card --sync          （全部过期域）")
        print("          python tools/epindex/epindex.py card --sync <域名>   （指定域）")
        print("    若业务规则有变，刷新后人工更新卡片的\"业务规则/变更记录\"。")
    if newg:
        print("■ 发现 %d 个未建卡的新模块/包（目前只落在\"通用\"兜底卡）：" % len(newg))
        for g, n in newg[:10]:
            print("  - %s（%d 个文件）" % (g, n))
        print("  → 建卡：python tools/epindex/epindex.py card --add <域名> <模块片段> [包名 ...]")
        print("          然后 python tools/epindex/epevidence.py <域名> 取证，读代码补\"业务规则\"")
        print("  → 不建卡（归通用）：python tools/epindex/epindex.py card --ignore <上面列出的 模块/包>")
    if hook:
        print("（AI 助手：请把以上提示告知用户，并询问是否执行；用户未同意前不要执行刷新或建卡。）")
    return len(stale) + len(newg)


def sync(cfg, read_tsv, cache_path, names):
    """人工触发：刷新过期域（或指定域）的自动部分"""
    root, doms, cache = _load(cfg, cache_path)
    st = _state(root) or _baseline(root, doms, cache)
    if not names:
        names = []
        for d in doms:
            old = st["domains"].get(d["name"])
            if old != _snap(cache, domain_files(cache, d, doms)):
                names.append(d["name"])
    if not names:
        print("没有过期的卡片。")
        return
    run(cfg, read_tsv, cache_path, names)


def add_domain(cfg, read_tsv, cache_path, args):
    """人工触发：新增业务域并生成卡片骨架。args = 域名 模块片段 [包名...]"""
    if len(args) < 2:
        raise SystemExit("用法：card --add <域名> <模块片段> [包名 ...]   例：card --add 档案归档 tpjob-service achive")
    name, module, pkgs = args[0], args[1], args[2:]
    root = cfg["_root"]
    p = os.path.join(root, "_docs/features/domains.json")
    with open(p, encoding="utf-8") as f:
        spec = json.load(f)
    if any(d["name"] == name for d in spec["domains"]):
        raise SystemExit("域已存在：%s（要扩大范围请直接编辑 domains.json）" % name)
    rule = {"module": module}
    if pkgs:
        rule["pkgs"] = pkgs
    fb = [d for d in spec["domains"] if d.get("fallback")]
    spec["domains"].insert(len(spec["domains"]) - len(fb), {"name": name, "rules": [rule]})
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
    _, doms, cache = _load(cfg, cache_path)
    nf = len(domain_files(cache, [d for d in doms if d["name"] == name][0], doms))
    if nf == 0:
        print("警告：范围未命中任何文件，请检查模块片段/包名。")
    run(cfg, read_tsv, cache_path, [name] + [d["name"] for d in fb])
    st = _state(root) or _baseline(root, doms, cache)
    st["known_groups"] = sorted(set(st.get("known_groups", [])) | set(_groups(cache, doms)))
    _save_state(root, st)
    print("已新增域 %s（%d 个文件）。下一步：python tools/epindex/epevidence.py %s 取证，读代码补\"业务规则\"，"
          "并在 _docs/features/README.md 卡片列表加一行。" % (name, nf, name))


def ignore(cfg, cache_path, groups):
    root, doms, cache = _load(cfg, cache_path)
    st = _state(root) or _baseline(root, doms, cache)
    if not groups:
        raise SystemExit("用法：card --ignore <模块/包> ...（取自 --pending 的输出）")
    st["known_groups"] = sorted(set(st.get("known_groups", [])) | set(groups))
    _save_state(root, st)
    print("已忽略（归通用兜底卡）：%s" % "、".join(groups))
