# 建设工程 H5 改造（jsgc）

| 项 | 内容 |
|---|---|
| 分析对象 | 广州交易 App「广州建设工程（内部版）」中由 PC 页面改造成的 H5 页面（`ejs.m8.gzggzy/src/pages/jsgc/`）及其后端 `app-jsgc-gz` |
| 源码位置 | D:\git\GuangZhouCodeNewRefactInternal\ejs.m8.gzggzy、D:\git\GuangZhouCodeNewRefactInternal\app-project\app-jsgc-gz |
| 部署位置 | H5 → `ejs.m7.bidding.v3(_cs)/pages/h5/`；jar → `tpframe_cs` / `tpframe` 的 `WEB-INF/lib/` |
| 入库日期 | 2026-12-15 |

## 文件清单

| 文件 | 说明 |
|---|---|
| 建设工程H5改造-jsgc打包发布与菜单切换.md | 主文档：前后端编译打包、部署顺序与环境开关、EMP8 菜单从 PC 链接切到 H5 的操作步骤、路由对照表、中心端菜单页的两种跳转 |

## 一句话结论

**PC 页面改成 H5 后，App 里的链接在 EMP8 后台改**：在「移动APP管理 → 广州建设工程（内部版）→ 应用中心 → 应用」里把菜单的 H5 地址改成 `<pages/h5 根地址>/index.html#/jsgc/<路由>`，保存后在 App 里重新登录生效，代码不用改。

## 最有复用价值的结论

- **先部署后端 jar，再部署前端 H5**；测试环境发 H5 时不覆盖 `config.js`；jar 要保持原文件名，避免 `WEB-INF/lib` 里有两个版本。
- **`isFormal` 已经改成按域名自动判断**（`ywtb-test.gzggzy.cn` 为测试），不再写死为生产。
- **接口走真实还是 Mock，优先看 `Config.jsgcLiveActions`**，在服务器的 `config.js` 里改就能热切换。
- **H5 中心端菜单页**：菜单显不显示继承 EMP8 下发；带 `path` 的菜单走站内路由，不读 `h5url`。

## 相关条目

- [交易APP移动端架构分析](../030-交易APP移动端架构分析/index.md)：EMP8 菜单配置链路、M8.2 构建与发布防坑。
- [不见面开标H5](../040-不见面开标H5/index.md)：同一个 App 中另一个独立 H5 工程（移动开标大厅）。

返回[移动开发索引](../index.md)。
