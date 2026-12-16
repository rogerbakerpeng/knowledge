# 编码通用规范

适用于广州交易集团 / 新点 F9 二次开发、自研 Java Web 与配套前端工程的新增与改造代码。本页规则默认生效，不写「本次不做」即视为必须遵守；确有例外，在设计说明或 PR 描述里写明原因与替代方案，否则按缺陷处理。

## 默认规则

| # | 规则 | 判定标准 |
|---|---|---|
| 1 | **调用第三方接口必须写入数据库日志** | 每一次外部系统调用（CA/标证通、电子签章、支付/结算、公共服务平台、征信、短信、OCR/AI、对象存储、地图、外部查询等）都要在数据库日志表留一条记录，含请求、响应、结果码、耗时。**只按 `logger.info` 打文件日志不算数** |
| 2 | 日志失败不能影响主流程 | 写日志必须 `try/catch` 兜住，用独立事务（`REQUIRES_NEW`）或异步线程池，不得因其回滚业务、抛异常或拖慢响应 |
| 3 | 敏感字段必须脱敏 | 密码、token、secret、私钥/证书、身份证、手机号、银行账号按掩码存；库表里不出现可直接使用的凭据 |
| 4 | 一次调用一条记录，重试也单独记 | 用 `trace_id` + `biz_no` 把同一笔业务的多次调用串起来，能看出「第几次重试、哪次成功」 |
| 5 | 失败与超时同样要落库 | 连接超时、读超时、对端 5xx、业务码非成功，都要记录 `success=0` 与错误摘要，不能只在异常分支打日志 |

## 为什么必须落库（而不是只打文件日志）

- **查得动**：出问题往往是几天后客户来问「这笔签章/支付为什么没成功」，文件日志已滚动或分散在多个容器实例里，按单号查不到。
- **对得上**：与第三方对账要按时间段拉明细，SQL 一条 `select` 就能出，文件日志做不到。
- **说得清**：责任界定和审计要证明「我们发了什么、对方回了什么」，数据库记录才具备可追溯性。
- **可统计**：失败率、慢接口 TOP、重试次数这些指标只有结构化落库才能聚合。

## 必须记录的字段

建议表名 `<系统>_third_api_log`（如 `ztb_third_api_log`），字段至少覆盖：

| 字段 | 说明 |
|---|---|
| `log_id` / `trace_id` | 日志主键；`trace_id` 贯穿一次业务请求，便于串联 |
| `scene` / `biz_type` | 业务场景，如 `cert_sign`、`sms_send`、`pay_query`、`ocr_idcard` |
| `biz_no` | 业务单号：项目编号、标段编号、投标单位、合同号等，**必须有**，否则查不了 |
| `provider` / `api_name` | 第三方名称与接口名，如 `EpQzFileServer`、`/rest/sign/p7` |
| `url` / `method` | 实际调用的地址与 HTTP 方法（GET/POST） |
| `req_body` | 请求体，脱敏后存；超长截断并记 `req_length` |
| `resp_body` | 响应体，截断到 8KB 以内并记 `resp_length`，保留前部关键字段 |
| `http_status` / `biz_code` / `biz_msg` | HTTP 状态码、对方业务返回码与消息 |
| `success` | 0/1，超时、异常、业务码失败均为 0 |
| `cost_ms` | 耗时毫秒，用于慢接口分析 |
| `retry_no` | 第几次尝试，首次为 0 |
| `instance` / `caller_ip` | 服务实例标识与调用方 IP，多实例部署时定位问题必需 |
| `create_time` | 调用开始或结束时间，建索引 |

索引至少建在 `trace_id`、`biz_no`、`create_time`、`(provider, success)` 上；数据量大时按 `create_time` 月分区，并约定保留期（默认 6 个月，审计要求更长的按合同/制度执行）。

## 落地方式

### 统一入口，业务代码不散写

不要在每处调用点手写 insert，收敛到一个工具类或切面，业务侧只关心调用本身：

```java
public final class ThirdApiLogger {
    private final JdbcTemplate jdbc;      // 或项目统一的 Dao
    private final ExecutorService pool;   // 独立线程池，容量小、队列有界

    /** 统一记录到数据库，失败只降级输出，不影响业务 */
    public void log(ThirdApiLog entry) {
        try {
            entry.mask();                 // 脱敏：password/token/secret/私钥
            entry.truncate(8 * 1024);     // 截断超长报文，保留长度
            pool.submit(() -> {
                try {
                    jdbc.update(INSERT_SQL, entry.toArgs()); // REQUIRES_NEW / 独立数据源
                } catch (Exception e) {
                    log.warn("third api log insert failed, traceId={}", entry.getTraceId(), e);
                }
            });
        } catch (Exception e) {
            log.warn("third api log prepare failed, traceId={}", entry.getTraceId(), e);
        }
    }
}
```

包装调用时把四个分支都盖住：**成功、业务失败、异常、超时**。

```java
ThirdApiLog entry = ThirdApiLog.start("cert_sign", bizNo, "EpQzFileServer", "/rest/sign/p7", req);
long begin = System.currentTimeMillis();
try {
    Resp resp = client.post(url, req);
    entry.finish(resp, 200, resp.getCode(), resp.getMsg(), System.currentTimeMillis() - begin);
} catch (SocketTimeoutException e) {
    entry.fail("TIMEOUT", e, System.currentTimeMillis() - begin);
    throw new BizException("签章服务超时，请稍后重试");
} catch (Exception e) {
    entry.fail("EXCEPTION", e, System.currentTimeMillis() - begin);
    throw e;
} finally {
    ThirdApiLogger.log(entry);   // 无论成功失败都会落一条
}
```

### 几个容易踩的点

- **事务隔离**：日志写入不要和业务写在同一个事务里，否则业务回滚会把日志一起回滚，正好丢证据；用 `REQUIRES_NEW` 或独立数据源/异步线程。
- **异步不能丢**：线程池要有界队列 + 丢弃策略；队列满时降级写 error 文件日志并计数，绝不能阻塞主线程。
- **报文过大**：附件、Base64、OFD/PDF 内容不要整段入库，只存摘要和长度；需要原件时存文件路径或对象存储 key。
- **重试与幂等**：外部系统重试要带 `retry_no`，业务侧配合幂等键，日志里能看出同一笔请求被发了几次。
- **前后端一致**：H5/PC 调后端自研接口不算「三方接口」，但后端转发给三方时必须落库；前端不要直接把三方的 key/secret 放到页面。

## 复查怎么用（SQL 模板）

```sql
-- 1. 一笔业务调了哪些三方接口、哪次失败
select create_time, provider, api_name, success, biz_code, cost_ms, retry_no, resp_body
from ztb_third_api_log
where biz_no = '${项目编号或标段编号}'
order by create_time;

-- 2. 某时间窗失败率与慢接口 TOP
select provider, api_name, count(*) cnt, sum(case when success = 0 then 1 else 0 end) fail,
       round(avg(cost_ms)) avg_ms, max(cost_ms) max_ms
from ztb_third_api_log
where create_time >= ? and create_time < ?
group by provider, api_name
order by fail desc, avg_ms desc;

-- 3. 对账：按时间段导出明细与第三方账单比对
select trace_id, biz_no, api_name, req_body, resp_body, create_time
from ztb_third_api_log
where provider = 'CA_SIGN' and create_time >= ? and create_time < ?
order by create_time;
```

## 例外情形

以下可以放宽，但要在设计说明里写明：

- 同系统模块之间的内部调用（不跨系统、无外部依赖），不强制落库。
- 高频轮询/心跳类调用（MQTT 重连、状态探活）允许采样或按状态变化记录，避免日志表爆量；**状态变化与异常必须记录**。
- 确因合规不允许落库的报文，保存哈希 + 长度 + 结果码，原件走受控文件存储。

## 自查清单

- [ ] 每个第三方 client 调用点都接到统一日志入口（不是散在各处的 `logger.info`）
- [ ] 日志表已建，`trace_id`/`biz_no`/`create_time` 索引齐全
- [ ] 脱敏函数覆盖 password、token、secret、私钥、身份证、手机号、银行账号
- [ ] 写日志失败有降级路径，业务不因此回滚或报错
- [ ] 成功、业务失败、异常、超时四条分支都有记录
- [ ] 能用一个 `biz_no` 查出这笔业务涉及的全部三方调用
- [ ] 有保留期与清理策略，不会无限增长

返回[流程规范索引](../index.md)。
