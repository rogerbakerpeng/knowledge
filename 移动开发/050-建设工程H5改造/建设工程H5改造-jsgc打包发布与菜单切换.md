# 建设工程 H5 改造（jsgc）：打包发布与 EMP8 菜单切换

广州交易 App「广州建设工程（内部版）」里有些菜单原来嵌的是 PC 页面，现在逐个改成 H5 页面。本文记录这类改造从编译打包、部署，到把 EMP8 菜单从 PC 地址切到 H5 地址的完整做法。以「场地占用情况查询」（2026-12-14 完成）为范例。

## 1. 代码在哪里

| 部分 | 位置 | 部署到 |
|---|---|---|
| H5 页面 | `ejs.m8.gzggzy/src/pages/jsgc/`（M8.2：Vue 2.6 + vue-router + Vant 2，`router.js` 自动加载） | eCloud 容器 `ejs.m7.bidding.v3(_cs)` 的 `pages/h5/` |
| 后端接口 | `app-project/app-jsgc-gz`（`/frameztbv8/appJsgc/*`，jar 包） | 建设工程中心端 `tpframe_cs`（测试）/ `tpframe`（正式）的 `WEB-INF/lib/` |
| 接口契约 | `ejs.m8.gzggzy/docs/jsgc-api.md` + `docs/jsgc-mock/*.json` | — |
| 改造流程技能 | 工作区 `.claude/skills/epoint-m8-pc-to-h5/SKILL.md` | — |

后端独立成包，**不放进**一网通办的 `app-bid-gz` / `app-bid-another-gz`（那些发布到 `tspbidder`）。原因是建设工程的业务表和工作流都在建设工程库，详见模块 `README.md`。

## 2. 编译打包

### 2.1 前端 H5（`ejs.m8.gzggzy`）

```bash
cd ejs.m8.gzggzy
npx jest tests/unit/jsgc.spec.js   # jsgc 单测（package.json 的 test 带 --watchAll，不要直接用）
npm run build                      # 产物在 h5/，不是 dist/
```

- 2026-12-15 在本机 Node 24 上直接运行 `npm run build` 成功，日志只有 Sass 弃用警告。如果遇到 `lodash.template` 报 `assignWith is not defined`，按[架构分析 1.0.2 第 3 条](../030-交易APP移动端架构分析/cs0822-移动端架构分析.md)处理。
- 打 zip 时，zip 的根目录直接放 `h5/` 里面的内容（`index.html`、`config.js`、`static/`、`lib/`），**不要外面再套一层 `h5/` 文件夹**。历史包放在 `ejs.m8.gzggzy/dist/`，命名为 `h5-jsgc-<日期-时间>.zip`。
- 打包后在 `h5/static/js` 里 grep 一下新页面的关键字（例如接口名 `siteList`），确认改动已经编进去。

### 2.2 后端 jar（`app-jsgc-gz`）

```bash
cd app-project/app-jsgc-gz
mvn clean package   # 会跑单测；产物是 target/app-jsgc-gz-<版本>.jar，JDK 1.8
```

- 部署到服务器时，**文件名要保持 `app-jsgc-gz-<版本>.jar`**。如果为了区分加了日期后缀，要先删掉旧 jar，避免 `WEB-INF/lib` 里同时有两个版本导致类冲突。换完 jar 要重启 `tpframe_cs`。

## 3. 部署顺序与环境开关

1. **先部署后端，再部署前端。** 前端已经切到真实接口，后端没更新的话，新页面会报接口不存在。
2. **测试环境发 H5 时不覆盖 `config.js`**，只覆盖 `index.html`、`static/` 等，并且 `index.html` 和 `static/` 要一起覆盖。
3. 怎么判断当前是测试还是正式（以 `src/shared/config.js` 的 `configReady` 为准，2026-12-15 核对源码）：
   - `isFormal` 按域名自动判断：部署在 `ywtb-test.gzggzy.cn` 上就是测试，其他域名都是正式；也可以在构建时用 `VUE_APP_IS_FORMAL=false` 强制指定。（早期版本写死为 `true`，现在已经不是了。）
   - 建设工程接口的基址是 `Config.jsgcApiUrl`：测试为 `https://ywtb-test.gzggzy.cn/tpframe_cs/rest/`，正式为 `https://ywtb.gzggzy.cn/tpframe/rest/`。
   - 走真实接口还是 Mock：**优先看 `Config.jsgcLiveActions` 白名单**。`['*']` 表示全部走真实接口，也可以只填部分 action，其余走 Mock。这个配置在服务器的 `h5/config.js` 里改就能热切换，不用重新打包。只有没配白名单时，才看构建时的 `VUE_APP_JSGC_MOCK`（`.env.production.local`）。
   - `VUE_APP_JSGC_MOCK=true` 还会让部分页面的返回按钮回到演示首页（`demoBack`）。正式联调时建议改成 `false` 后重新打包。

## 4. EMP8 菜单：从 PC 链接切到 H5（核心步骤）

App 菜单的跳转地址**全部在 EMP8 后台配置**，H5 代码里不用改。App 点菜单时，只要菜单有 `h5url` 就用 EJS 打开 H5（原理见[架构分析 1.3](../030-交易APP移动端架构分析/cs0822-移动端架构分析.md)）。

### 4.1 操作步骤

1. 登录 EMP8 后台：测试 `https://ywtb-test.gzggzy.cn/emp831_cs`，正式 `https://ywtb.gzggzy.cn/EMP831`。
2. 进左侧「移动APP管理」，在 APP 列表里点 **广州建设工程**（clientid 尾号 `…fb95`），不要选错成一网通办（`…fb92`）。
3. 在「应用中心 → 应用管理」左侧选角色分类（中心端菜单在「集团业务人员」下），找到菜单（例如「场地占用情况查询」），点「查看」→ 右上角「修改」，「H5应用地址设置」保持「自定义设置」，把 **H5应用地址** 从 PC 页面地址（形如 `…/tpframe_cs/jsgc/…`）改成 H5 地址，保存。卡片挂载和角色授权都不用动。
4. App 退出后重新登录。菜单缓存在 `tab_list_<登录名>`，不重新登录还是旧链接。

每一步的后台截图见 [EMP8 后台操作图解](../030-交易APP移动端架构分析/EMP8后台操作图解.md)。

### 4.2 H5 地址格式

```
<H5 部署根地址>/index.html#/jsgc/<路由>
```

- 根地址就是 `pages/h5/` 对外的访问地址。**最可靠的办法是照抄后台里已经能用的 H5 菜单**（例如交易服务宫格），只把 `#/` 后面的部分换掉。
- 改后台之前，先在手机浏览器或 Chrome 手机模拟里打开拼好的地址，确认页面能出来。浏览器里会先跳到登录页，这是正常的；App 里会直接带上登录信息。
- 只切换后端接口已经部署好的菜单；还没改 H5 的菜单保留原来的 PC 地址。

### 4.3 路由对照表（以 `src/pages/jsgc/router.js`、`catalog.js` 为准）

| 菜单 / 页面 | 路由 | 角色 |
|---|---|---|
| 建设工程总入口（按角色自动分流） | `/jsgc` | 全部 |
| 中心端菜单页 | `/jsgc/center` | 集团业务人员 |
| 场地占用情况查询 | `/jsgc/center/sites` | 集团业务人员 |
| 专家费首页 / 申请 / 重新支付 | `/jsgc/expert`、`/jsgc/expert/applications`、`/jsgc/expert/repay` | 专家 |
| 投标人 / 代理菜单页 | `/jsgc/index` | 投标人、代理 |
| 基本户及交易明细查询 | `/jsgc/account` | 投标人 |
| 中标通知书列表 | `/jsgc/awards` | 投标人 |
| 交易服务费支付通知书列表 | `/jsgc/fees` | 投标人 |
| 投标保证金绑定 | `/jsgc/deposits` | 投标人 |
| 标书递交回执 | `/jsgc/receipts` | 投标人 |
| 保函查看 | `/jsgc/guarantees` | 投标人 |
| 网上提问 | `/jsgc/questions` | 投标人 |
| 异议管理（招标阶段 / 定标阶段） | `/jsgc/objections?stage=zbwj`、`/jsgc/objections?stage=zbjg` | 投标人 |

### 4.4 中心端菜单页的两种跳转

H5 中心端菜单页（`/jsgc/center`，`Menu.vue` + `emp8-menu.js`）会调用 EMP8 的 `system/tablist → getportal → getcardbyprotalguid` 接口，拉取「集团业务人员」的卡片，再和设计稿（`center-menu-data.js`）合并：

- **菜单显不显示由 EMP8 决定**：EMP8 没下发给当前账号的菜单会自动隐藏；EMP8 新增、设计稿里没有的菜单会用默认图标追加显示。
- **设计稿里带 `path` 的菜单**（例如场地占用情况查询 → `/jsgc/center/sites`）在 H5 菜单页里点击时走站内路由，**不读 EMP8 的 `h5url`**。
- **其他菜单**用 EMP8 的 `h5url` 新开 WebView（自动拼上 `roleName` 参数）。
- 所以一个页面改成 H5 后有两个入口要处理：App 原生首页卡片要改 EMP8 的 `h5url`；H5 菜单页要在 `center-menu-data.js` 里给该菜单加 `path`。

## 5. 上线后验证

1. 在 App 里点菜单，确认打开的是 H5 页面而不是 PC 页面。打不开或还是旧页面，先确认是否重新登录过（`tab_list` 缓存）。
2. 页面打开后看列表能不能加载出来。报接口错误时，先确认 `tpframe_cs` 里的 jar 版本、服务是否已重启，再看 `config.js` 里的 `jsgcLiveActions`。
3. 菜单不出现：排查角色授权、是否挂错门户、是否选错了应用（内部版还是公众版）。
