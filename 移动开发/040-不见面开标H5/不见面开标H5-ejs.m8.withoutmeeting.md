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

### 3.2 待改风险

- 详情页返回依赖 `commonmqtt.stopMQ(..., 'gohome')`，而它只在 `client` 存在时才执行 `router.go(-1)`。如果 MQ 或 socket 没连上，**返回按钮会点了没反应**。
- 页面启动链（见 1.2）没有失败分支，任何一个 EJS 回调失败都会白屏、没有提示。建议加上 error 回调和提示。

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

- **Node 14**。`node-sass@4` 不支持 Node 16 及以上，装不上；也可以把 `node-sass` 换成 dart-sass（`sass`），scss 同样能编译。
- 在 Linux 虚拟机里：Node 14 在 `~/devtools/node14`，**必须在本地盘构建**（例如 `~/localbuild/ejs.m8.withoutmeeting`）。共享盘 `/mnt/hgfs` 不支持软链接，`npm install` 会报 `ENOTSUP`，而 `~/workspace` 实际也指向共享盘。
- 命令：`npm install` → `npm run build`，产物在 `dist/`（`publicPath: './'`）。
- 构建时 eslint 会报一批其他页面的旧问题（allbid、askbid、quote 等），属于 lintOnSave 警告，不影响产物。

### 4.3 产物与部署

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

1. 打开 vConsole 的 Console，看有没有报错，以及 `用户数据：：：` 这条日志有没有打印（它打印出来说明 `getUserInfo` 成功了）。
2. 打开 vConsole 的 Network，看 `index.html` 引用的 `static/js/*.js` 是否返回 200，排除漏传文件的可能。
3. 核对 `chunk-vendors.*.js` 里的依赖版本是否和 4.1 一致。
4. 检查 URL 里有没有 `roleName`，以及 EMP8 里 `bidopening-*` 这些平台参数有没有配置。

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
