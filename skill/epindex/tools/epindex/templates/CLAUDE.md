@AGENTS.md

# 快速定位（Claude Code 补充规则）

- 排查问题、在已有需求上修改时，使用 skill `ep-locate`：先用 `tools/epindex/epindex.py trace|q` 查 `_docs/index/` 索引定位文件，再按行号细读；**禁止全量扫描源码**。
- 定位到的文件先 `epindex.py check <文件>` 校验是否变更；已变更以源码为准。
- 改完代码：`epindex.py build` 增量刷新索引，并在 `_docs/features/<业务域>.md` 追加变更记录。
- 搜索一律排除 `target/`、`node_modules/`。
