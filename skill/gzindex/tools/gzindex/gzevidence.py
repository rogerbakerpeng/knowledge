"""取证：列出某业务域范围内 Java 文件的 规则提示语+触发条件(if)、配置项、短信/外部调用，用于核实/编写功能卡"业务规则"。
用法: python tools/gzindex/gzevidence.py <域名> [最大条数]   （域名见 _docs/features/domains.json）"""
import sys, os, re, json, gzip
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import gzcard
RULE = re.compile(r'"[^"\n]*(' + gzcard.RULE_WORDS.pattern + r')[^"\n]*"')
COND = re.compile(r'^\s*(\}\s*)?(else\s+)?if\s*\(|^\s*else\b|case\s')
CONF = re.compile(r"(getConfigValue|ConfigUtil\.\w+|getFrameConfig\w*|getConfig\w*|SysParam\w*)\s*\(\s*((?:\"[^\"]*\"\s*,?\s*)+)")
SIDE = re.compile(r'(sendSms|SmsUtil|MessagesSendUtil|sendMessage|PhoneMessage|HttpUtil\.\w+|HttpClient|doPost|doGet|RestTemplate|\.post\(|pushData|push\w*\(|addOperationLog|EpointWorkflow|workflowApi\.\w+)')
dom_name = sys.argv[1]
maxn = int(sys.argv[2]) if len(sys.argv) > 2 else 400
doms = json.load(open(ROOT + '/_docs/features/domains.json', encoding='utf-8'))['domains']
dom = [d for d in doms if d['name'] == dom_name][0]
cache = json.load(gzip.open(ROOT + '/_docs/index/.cache.json.gz', 'rt', encoding='utf-8'))['files']
files = sorted(rp for rp in gzcard.domain_files(cache, dom, doms) if rp.endswith('.java') and '/entity/' not in rp)
out = 0
for rp in files:
    try:
        lines = open(os.path.join(ROOT, rp), encoding='utf-8', errors='replace').read().split('\n')
    except OSError:
        continue
    items = []
    seen = set()
    for i, l in enumerate(lines):
        if l.strip().startswith('//') or 'logger' in l or 'log.' in l:
            continue
        m = RULE.search(l)
        if m and m.group(0) not in seen:
            seen.add(m.group(0))
            cond = ''
            for j in range(i - 1, max(i - 8, -1), -1):
                if COND.search(lines[j]):
                    cond = lines[j].strip()[:150]
                    break
            items.append('  %d: %s  <= %s' % (i + 1, m.group(0)[:80], cond))
        c = CONF.search(l)
        if c:
            items.append("  %d: [配置] %s" % (i + 1, c.group(2).strip().rstrip(",")))
        s = SIDE.search(l)
        if s and not l.strip().startswith(('import', '*')):
            items.append('  %d: [调用] %s' % (i + 1, l.strip()[:120]))
    if items:
        print('## ' + os.path.basename(rp))
        # 调用类去重：同一行模式只保留前 6 条
        nside = 0
        for it in items:
            if '[调用]' in it:
                nside += 1
                if nside > 6:
                    continue
            print(it)
            out += 1
    if out > maxn:
        print('...截断'); break
