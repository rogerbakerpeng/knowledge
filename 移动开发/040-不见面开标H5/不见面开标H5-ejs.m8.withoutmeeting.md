# 不见面开标 H5（ejs.m8.withoutmeeting）

> 广州交易 App「建设工程 → 移动开标大厅」背后的 H5 工程。本文结论来自源码、线上产物比对和 2026-12 的一次修复与发布。
> 源码：`D:\git\GuangZhouCodeNewRefactInternal\ejs.m8.withoutmeeting`

---

## 1. 定位与技术路线

| 项 | 结论 |
|---|---|
| 工程形态 | **独立 H5 工程**：Vue 2 + vue-router + vuex + vant 2 + EJS v4。`package.json` 中工程名为 `ejs.m8.mobileframe` 8.2.8，基于 M8 模板 |
| 与建设工程 H5（`ejs.m8.gzggzy`）的关系 | **两个工程，分开编译、分开发布**，只部署在同一个站点目录下 |
| 部署位置 | `https://ywtb-test.gzggzy.cn/ejs.m7.bidding.v3_cs/pages/withoutmeeting/`。测试服务器目录：`E:\svnTest\ejs_m7_bidding_v3_cs\pages\withoutmeeting\`，用 SVN 管理 |
| 后端 | **开标大厅独立系统**（BidOpening）。测试地址：`https://ywtb-test.gzggzy.cn/BidOpening_cs/rest` |
| 登录 / 身份 | **没有二次单点登录**。在 App 内直接复用原生壳登录后的 token（`ejs.auth.getToken`），一次登录，两套 H5 共用 |
| 合并建议 | **不建议合并进 ejs8**。开标大厅依赖 MQ 实时消息、直播（TcPlayer）、CA 解密、`bjmejsapi` 等原生能力，跟随不见面产品线独立升级成本最低 |

### 1.1 入口链路

```
ejs8 建设工程菜单  ejs.m8.gzggzy/src/pages/jsgc/menu-data.js
  └─ 「移动开标大厅」 href = .../ejs.m7.bidding.v3_cs/pages/withoutmeeting/index.html#/homepage/list
     requiresRoleName: true → 追加 ?roleName=投标人（emp8-menu.js appendRoleName）
  └─ openExternalMenuUrl → ejs.page.open({ pageUrl, useRouter:false })   ← 原生壳新开一个 WebView
        └─ withoutmeeting 首页 #/homepage/list?roleName=投标人
```

注意：`roleName` 拼在 hash 后面（`#/homepage/list?roleName=...`），只能通过 `$route.query.roleName` 读取。缺少这个参数时，首页会提示「未获取到用户身份，请从身份选择页进入」并停止加载（`homepage/list.vue` 的 `dealLogin`）。

### 1.2 启动链路（白屏排查的关键）

`src/pages/main.js`：

```
ejs.config({ jsApiList:[{ moduleName: android ? 'com.epoint.app.project.plugin.BJMEJSApi' : 'BIDEJSApi' }] })
ejs.ready
  → ejs.auth.getUserInfo                      // 写入 Config.getUserInfo
    → ejs.storage.getPlatformParam([bidopening-mock, bidopening-business-rest-url,
                                    bidopening-vue-image-url, bidopening-mqtt-url/-username/-pwd])
      → ejs.storage.setItem({ isMock })
        → initVue()                           // 到这一步 Vue 才挂载
```

- **这条链上任何一步失败或没有回调，页面都会白屏**，而且代码里没有写失败处理。现象是：灰色背景、vConsole 按钮可见、标题栏为空（标题在路由钩子里设置，Vue 没挂载就不会执行）。
- `Config.serverUrl` 在 `src/shared/config.js` 里写死，由 `isFormal` 开关切换测试 / 正式地址。`main.js` 里从 EMP8 读取 `bidopening-business-rest-url` 的那一行**已被注释掉**，所以在 EMP8 里改这个参数对 H5 不起作用。

### 1.3 token 与接口

| 环节 | 位置 | 说明 |
|---|---|---|
| 是否用子 token | `homepage/list.vue` 中 `ejs.storage.setItem({ useSubToken:false })` | 本入口**不使用**子 token |
| 取 token | `utils/request.js` 的 `getToken()` | `useSubToken != 'true'` 时，App 内走 `ejs.auth.getToken` 取 `access_token` |
| 大厅配置 | `utils/request.subtoken.js` 的 `getAppConfig('GZTP')` → `/bidopeninghall/getAppConfig` | 结果写入 storage 的 `bidOpeningParams`（MQ、好视通等参数） |
| 大厅用户 | `getUserInfo()` → `/getuserinfo_guid_v7` | 结果写入 storage 的 `userInfo` |
| 子 token 模式 | `pages/getsubtoken`、`request.subtoken.js` | 给标证通、第三方接入预留，**当前未启用** |

`Config.initParams`：`platformCode: 'GZTP'`，`envConfirm: 0`（交易 App），`socketType: 1`（socket.io；为 0 时走 paho-mqtt）。

### 1.4 原生侧（cs0822 App 壳）

- `BJMApiCall`（反编译后的 `c/e/a/j/d/a.java`）读取 EMP8 APP 参数 `ejs_bidopening-business-rest-url`，带上壳的 `SecurityParam` 直接调用大厅后端。
- `BJMEJSApi`（H5 中模块名为 `bjmejsapi`）提供 MQTT 服务、直播、好视通视频会议、解密等原生能力。`BJMMqEjsWebLoader` 把 MQ 消息通过 `javascript:onReceiveMsg(msg, topic)` 推给 H5。
- 详见 [cs0822 移动端架构分析](../030-交易APP移动端架构分析/cs0822-移动端架构分析.md) 第 6.2 节。

---

## 2. 目录与路由速查

```
src/
├─ pages/main.js              启动入口（见 1.2）
├─ pages/index.vue            根视图：meta.keepAlive 为 true 时缓存，否则不缓存
├─ pages/homepage/            首页列表 /homepage/list（筛选、搜索、进入标段）
│   ├─ list.vue
│   └─ store.js               vuex 模块 homepage（筛选条件持久化，见 3.1）
├─ pages/detail/              标段详情 /detail/index 及其子页
│   ├─ index.vue              详情外壳，backNavigator 负责返回
│   ├─ page-route.js          接口返回 waitbid_index 时统一改写为 bidderdecrypt/decrypt_list
│   └─ waitbid / bidderdecrypt / tendererdecrypt / singbid / bidend / seebidder /
│      askbid / objectionview / recordview / quote / pdf / fileimport / gzbidreport / ...
├─ pages/getsubtoken/         子 token 模式（未启用）
├─ assets/commonmqtt.js       MQ：startMQ / stopMQ（stopMQ(..., 'gohome') 内部执行 router.go(-1)）
├─ shared/config.js           serverUrl、platformCode、socketType、env='ejs_h5'
├─ shared/ejs/ejsloader.vue   window.ejs = require('@epoint-mrc/ejsv4')[Config.env]
└─ utils/request*.js          ajax、token、getAppConfig、getUserInfo
```

**页面跳转方式**：首页进入标段（`list.vue` 的 `getBidInfo`）调用的是 `ejs.page.open({ pageUrl:'/detail/index', useRouter:true })`。ejsv4 遇到 `useRouter:true` 且存在 `window.vm.$router` 时，会直接执行 `$router.push`，也就是**在同一个 WebView 内做路由跳转，不会新开原生页面**。

---

## 3. 已知问题与修复记录

### 3.1 从详情页返回后列表变空（已修，2026-12）

- **现象**：选「历史开标 + 时间范围」查到数据，点进某个项目，再点返回，列表显示「没有更多了」。
- **原因**：
  1. 进入详情用的是同一 WebView 内的 `$router.push`；
  2. 首页路由配置为 `keepAlive:false`，离开时组件被销毁；
  3. 返回时 `router.go(-1)` 重新创建组件，`data()` 恢复成默认值「今日开标」，筛选条件 `dataObj` 原本只存在组件内存里，随之丢失；
  4. 于是按「今日开标」重新查询，结果为空。
- **修复（方案 A）**：
  - 在 `homepage/store.js` 增加 `listFilter`、`listKeyword` 两个状态，以及 `setListFilter`、`setListKeyword` 两个 mutation。
  - `list.vue` 中：点「确定」时保存筛选条件，点「重置」时清空，搜索时保存关键字。`data()` 中先从 vuex 恢复筛选条件；`getInitDetail` 拿到交易类型列表后，如果保存的交易类型仍在可选项里，就恢复选中。
- **范围**：每次从 App 菜单重新进入都是新的 WebView，vuex 会重新初始化，因此仍是默认的「今日开标」。滚动位置不恢复，如需恢复要改成 keepAlive（方案 B，改动面更大）。
- **验收**：历史开标 → 进入项目 → 返回，列表保留原查询结果，筛选面板停在「历史开标」。

### 3.2 进入项目默认显示「流程回溯」与悬浮图标左置（2026-12-14）

- **默认入口**：进入标段后 `detail/index.vue` 的 `dealInitData()` 仍初始化当前活跃阶段到 Vuex（保障聊天、异议、询标、心跳上下文），但默认路由改为子页 `/detail/index/process_traceability/process_index`（标题「开标流程」），不再直接跳入具体阶段页。
- **异常状态不阻断回看**：已结束（`1`）、暂停（`9`）、终止开标（`-1`）在流程回溯页顶部以状态提示条展示，不再弹出不可关闭的 `bidPopShow` 遮罩；点击任意已完成/进行中步骤可自由查看，按返回键回到流程回溯页，再按返回退回首页列表。
- **MQ 推送与返回栈**：收到 `DriveToNextFlowStep` / `RestorePreviousFlowStep` 仍自动跳转新阶段（从流程页跳入用 `push`，阶段间切换用 `replace`），保持 `currentPage` 固定为流程回溯页。
- **悬浮图标默认左侧**：`all_icondrag.vue` 中操作菜单（四宫格，在上）和消息气泡（在下）默认传 `:left="10"`，气泡默认 `placement='right-end'`，并按拖拽后的 `currentLeft` 动态切换弹出方向。
- **顺带修复**：
  - `commonmqtt.js` 的 `stopMQ` 在 `client` 为空时兜底执行 `router.go(-1)`，消除断连/历史项目点返回无响应问题；
  - `all_processback.vue` 补齐 `normalizeDetailPageUrl()` 路由纠偏及时间戳幂等格式化。

### 3.3 Webpack 4 + Babel 混用 `module.exports` 导致整页白屏（2026-12-14 踩坑复盘）

- **现象**：构建退出码为 0、`chunk-vendors` 依赖版本指纹全部正确、所有静态资源均返回 200，但手机/MuMu 打开页面仍整页白屏（标题为空、仅见 vConsole 按钮）。
- **报错**：`TypeError: Cannot assign to read only property 'exports' of object '#<Object>'`（发生在 `page-route.js` 模块初始化阶段，导致入口脚本崩溃、Vue 未挂载）。
- **根因**：`src/` 下业务文件写成 CommonJS `module.exports`，当文件里使用了 `.find()`、`Object.assign()` 等需要 polyfill 的 API 时，`@vue/babel-preset-app`（`useBuiltIns: 'usage'`）会自动往该文件顶部注入 ES `import "core-js/modules/..."`；Webpack 4 检测到 ES `import` 后会将模块标记为严格 ES Module 并冻结 `module.exports`，运行时赋值即抛出上述异常。编译日志里同时会出现 `"export 'default' ... was not found"` 告警。
- **铁律**：
  1. `src/pages/`、`src/components/`、`src/assets/`、`src/utils/`、`src/router/`、`src/store/` 下**严禁使用 `module.exports`**，一律使用纯 ES Module（`export` / `export default`）；
  2. Node 单元测试如需引入 `src/` 模块，使用动态 `import()` 即可，不要为了兼容 `require()` 在 `src/` 里写 `module.exports`；
  3. 编译日志中凡出现 `"export 'default' ... was not found"` 告警，一律视为阻断性错误，禁止直接发包。

### 3.4 待改风险

- 页面启动链（见 1.2）没有失败分支，任何一个 EJS 回调失败都会白屏、没有提示。建议后续补上 error 回调和提示。

---

## 4. 构建与发布（重点：必须锁定依赖版本）

### 4.1 依赖版本必须和线上一致

工程**没有 lockfile**。如果写成 `^` 范围版本，`npm install` 会装到最新版本：ejsv4 4.2.22、vue 2.7.16、vue-router 3.6.5。2026-12 按这套最新版本打包上线后，**App 内整页白屏**（症状同 1.2）。

线上正常运行的版本是从线上 `chunk-vendors.e813f322.js` 中反查得到的；ejsv4 没有版本号，是用 145 个 EJS 接口做指纹比对确定的。现已在 `package.json` 里**精确锁定**：

| 依赖 | 锁定版本 |
|---|---|
| `@epoint-mrc/ejsv4` | **4.0.2-d** |
| `vue` / `vue-template-compiler` | **2.6.12** |
| `vue-router` | **3.4.9** |
| `vuex` | **3.6.0** |

> 以后升级 ejsv4 或 vue 必须**单独**评估，并在 App 里实机验证，不要跟着业务修复一起顺带升级。
> 想核对产物里的版本，可以在 `chunk-vendors.*.js` 中搜索 `.version="`：Vue 为 2.6.12、vue-router 为 3.4.9、vuex 的 `version:"3.6.0"`，ejsv4 4.0.2-d 的产物里没有 `version="4.x"` 字样。

### 4.2 构建环境

- **标准环境（Node 14）**：`node-sass@4` 不支持 Node 16 及以上；在 Linux 虚拟机里 Node 14 位于 `~/devtools/node14`，**必须在本地盘构建**（例如 `~/localbuild/ejs.m8.withoutmeeting`），共享盘 `/mnt/hgfs` 不支持软链接会导致 `ENOTSUP`。
- **Windows 高版本 Node（实测 Node 24 可用）临时构建方案**：
  1. 将工程复制到独立临时目录（**不改动仓库 `package.json`**，严格保留 4.1 锁定的 4 个运行时依赖版本）；
  2. 仅在临时目录的 `package.json` 中把 `node-sass` 替换为 `sass: "1.35.1"`（与 `ejs.m8.gzggzy` 同款 dart-sass）；
  3. 执行 `npm install --legacy-peer-deps`；若拉到有缺陷的 `lodash.template@4.18.0`（构建时报错 `ReferenceError: assignWith is not defined`），替换为 `4.4.0`（可从 `ejs.m8.gzggzy/node_modules/lodash.template` 拷贝）；
  4. 执行 `$env:NODE_OPTIONS='--openssl-legacy-provider'; .\node_modules\.bin\vue-cli-service.cmd build`；
  5. **二次构建前务必清空临时目录的 `node_modules/.cache`**（`hard-source-webpack-plugin` 在高版本 Node 下读缓存可能卡死）。
- 构建时 eslint 会报一批其他旧页面的 lintOnSave 警告（allbid、askbid、quote 等），不影响产物，但**不得忽略 `"export 'default' ... was not found"` 等模块导出告警**。

### 4.3 产物、发版前 3 道门禁与部署

**发版前必须通过 3 道门禁（缺一不可，杜绝白屏上线）：**

1. **自动化静态门禁**：运行 `node tests/verify-dist.js`，自动校验：
   - `src/` 业务目录无 `module.exports` 混用；
   - `chunk-vendors.*.js` 命中 `2.6.12` / `3.4.9` / `3.6.0` / `4.0.2` 且不含 `4.2.` / `version="4.`；
   - `dist/index.html` 引用的所有本地脚本/样式（含 `lib/hall-download.js`）及根目录 `*.worker.js` 均存在；
   - 主包与 vendor 语法合法，且无 Harmony 严格模式写入只读 `exports` 的白屏隐患。
2. **编译日志复核**：确认本次改动文件无 Webpack `"export 'default' ... was not found"` 导出告警。
3. **浏览器端到端实测**：发 zip 前必须用 Chrome 手机视口 / Playwright 拦截 `pages/withoutmeeting/*` 指向本地新 `dist/`，实际登录测试环境走完「开标大厅首页 → 历史开标 → 进入标段 → 操作悬浮菜单与阶段跳转/返回」，确认 **`withoutmeeting` 零 `pageerror`** 且渲染正常，再打 `handover/` 发布包（包内排除 `config.js`）。

```
dist/
├─ index.html                 引用带哈希的 static/js 和 css（chunk-vendors.*、index.*）
├─ config.js                  与服务器现有的一致，一般沿用服务器版本
├─ <hash>.worker.js           vue-pdf 的 PDF.js worker，文件名随构建变化，PDF 预览页按名字加载，必须一起上传
├─ lib/                       paho-mqtt、socket.io、vconsole、TcPlayer 等
├─ images/
└─ static/{js,css,img}
```

发布步骤（测试环境 SVN 目录）：

1. **先备份**服务器上当前的 `index.html`。
2. 先上传 `static/` 和根目录的 `*.worker.js`，**最后**再覆盖 `index.html`。新旧带哈希的文件可以共存，旧文件留着方便回滚。
3. 实机验证：首页列表能正常加载 → 按 3.1 的步骤验收 → 打开带 PDF 预览的页面检查。
4. **回滚**：对 `index.html` 执行 SVN Revert，或换回备份，它会重新引用旧的 js/css。

### 4.4 白屏排查顺序

1. **优先用手机视口 Chrome / Playwright 抓首屏 `pageerror`**（比手机上点 vConsole 更快）：
   - 若报 `Cannot assign to read only property 'exports'` → 检查是否把 `module.exports` 混进了 `src/` 业务模块（见 3.3）。
2. 打开 vConsole 的 Console，看有没有报错，以及 `用户数据：：：` 这条日志有没有打印（它打印出来说明 `getUserInfo` 成功了）。
3. 打开 vConsole 的 Network，看 `index.html` 引用的 `static/js/*.js` 是否返回 200，排除漏传文件的可能。
4. 核对 `chunk-vendors.*.js` 里的依赖版本是否和 4.1 一致（直接跑 `node tests/verify-dist.js`）。
5. 检查 URL 里有没有 `roleName`，以及 EMP8 里 `bidopening-*` 这些平台参数有没有配置。

---

## 5. 相关文件索引

| 用途 | 路径 |
|---|---|
| ejs8 入口配置 | `ejs.m8.gzggzy/src/pages/jsgc/menu-data.js`、`emp8-menu.js` |
| 不见面启动 | `ejs.m8.withoutmeeting/src/pages/main.js` |
| 首页列表与筛选持久化 | `ejs.m8.withoutmeeting/src/pages/homepage/list.vue`、`store.js` |
| 详情返回 | `ejs.m8.withoutmeeting/src/pages/detail/index.vue`（`backNavigator`）、`src/assets/commonmqtt.js` |
| 环境与地址 | `ejs.m8.withoutmeeting/src/shared/config.js` |
| EJS 加载 | `ejs.m8.withoutmeeting/src/shared/ejs/ejsloader.vue` |
| 原生不见面模块 | `cs0822-src/sources/c/e/a/j/d/a.java`（BJMApiCall）、`com/epoint/app/bjm/view/BJMMqEjsWebLoader.java` |
| 移动端架构总览 | [cs0822 移动端架构分析](../030-交易APP移动端架构分析/cs0822-移动端架构分析.md) |

返回[条目说明](index.md)。
