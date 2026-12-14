# 不见面开标 H5（ejs.m8.withoutmeeting）

| 项 | 内容 |
|---|---|
| 分析对象 | 广州交易 App「建设工程 → 移动开标大厅」背后的 H5 工程 `ejs.m8.withoutmeeting`（Vue2 + EJS v4，M8 模板 8.2.8） |
| 源码位置 | D:\git\GuangZhouCodeNewRefactInternal\ejs.m8.withoutmeeting |
| 部署位置 | 测试环境 `ejs.m7.bidding.v3_cs/pages/withoutmeeting/`（SVN 管理） |
| 入库日期 | 2026-12-11（2026-12-14 更新） |

## 文件清单

| 文件 | 说明 |
|---|---|
| 不见面开标H5-ejs.m8.withoutmeeting.md | 主文档：技术路线、启动链路、目录路由、已知问题与修复、Webpack 混用 CJS/ESM 白屏复盘、构建发布与 3 道防白屏门禁 |

## 一句话结论

**独立 H5 工程 + 开标大厅独立后端（BidOpening），与建设工程 H5（ejs.m8.gzggzy）分开编译、分开发布，共用同一个 App 壳的 token，没有二次单点登录**；入口由 ejs8 菜单用 `ejs.page.open` 新开 WebView，并带上 `roleName` 参数。

## 最有复用价值的结论

- **启动链没有失败分支**：`ejs.ready → getUserInfo → getPlatformParam → initVue`，任何一步失败都会白屏（灰底、标题为空）。
- **依赖版本必须锁定**：工程没有 lockfile。升级到 ejsv4 4.2.22 / vue 2.7.16 后 App 内白屏；线上版本为 ejsv4 **4.0.2-d**、vue **2.6.12**、vue-router **3.4.9**、vuex **3.6.0**，已在 package.json 中精确锁定。ejsv4 没有版本字符串，是用 145 个 EJS 接口做指纹比对确定的。
- **严禁在 `src/` 业务文件混用 `module.exports`**：Webpack 4 + Babel（`useBuiltIns: 'usage'`）会自动注入 ES `core-js` import，导致 `module.exports` 被冻结并抛出 `Cannot assign to read only property 'exports'` 整页白屏（2026-12-14 实测踩坑）。业务模块一律纯 ESM，单测用动态 `import()`。
- **发版前必过 3 道门禁**：① 运行 `node tests/verify-dist.js` 校验依赖指纹/无 CJS 混用/产物完整；② 编译日志不得有 `"export 'default' ... was not found"` 告警；③ 发 zip 前必须用无头浏览器实测新 `dist/` 确认 `pageerror === 0`。
- **进详情是同一 WebView 内的路由跳转**（`ejs.page.open` + `useRouter:true` → `$router.push`），首页 `keepAlive:false`，返回时组件重建。筛选条件已改为存放在 vuex 的 `homepage` 模块（2026-12 修复「返回后列表变空」）；进入标段默认显示「流程回溯」总览页（2026-12-14）。
- **构建**：标准为 Node 14（`node-sass@4`，本地盘构建）；Windows 高版本 Node 可在独立临时目录替换为 `sass@1.35.1` + `lodash.template@4.4.0` + `NODE_OPTIONS='--openssl-legacy-provider'` 构建（不动仓库 `package.json`，二次构建前清 `node_modules/.cache`）。`*.worker.js`（PDF.js worker）必须随产物一起上传；发布时保留 `config.js`、最后覆盖 `index.html`。

## 相关条目

- [交易APP移动端架构分析](../030-交易APP移动端架构分析/index.md)：原生壳 BJM 模块（BJMEJSApi、MQTT、直播）。
- [020-ejsv4框架包源码](../020-ejsv4框架包源码/index.md)：`page.open` 的 `useRouter` 行为见 ejs.native。

返回[移动开发索引](../index.md)。
