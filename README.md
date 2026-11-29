# 舞台旋转台空载模式

观浦剧院机械检测组的纯后端工作流。从空载扫频提取振幅、边带占比和相位差，用邻域密度区分稳定工况与离群轨迹。输出代表扫频点、模式成员和人工复测的边界工作点。

## 本机启动

```bash
cp .env.example .env
docker compose up -d --build --wait
curl --fail http://127.0.0.1:18245/healthz
curl --fail http://127.0.0.1:18245/api/workflow
```

直接访问 API 使用端口 19245，通过网关使用 18245，PostgreSQL 映射至 17745。所有对外端口绑定到回环地址。`/openapi.json` 提供请求与响应结构。Redis、PostgreSQL、API、后台作业和 Nginx 网关各自带健康检查。

首次启动会按 `SEED_DEMO=true` 准备 `stage-turntable-T3.csv` 的合成观测及三种角色。可在容器里执行 `docker compose exec -T backend python -m scripts.seed_demo` 重跑装载。密码 `Local-motor-2026!` 仅供本地演示。非演示部署应设置独立的 `JWT_SECRET` 和 `POSTGRES_PASSWORD`，禁用 `SEED_DEMO`，并按部署环境配置 TLS。手工清理使用 `docker compose down`。只有明确要清除本地数据时才加 `-v`。

| 用户 | 角色权限 |
|---|---|
| analyst | 导入观测、合批去重、提交计算、登记/撤回复测、浏览并下载已发布产物 |
| reviewer | 审核门槛、记录最终结论、对通过审核的运行派检修单、读取审计、下载已发布产物 |
| reader | 查看观测、运行摘要、检修单和已发布产物 |

## 按班次交接

1. 分析员在 08:30 从 `POST /api/auth/login` 获得令牌。
2. 值班员通过 `GET /api/motor-sweeps` 定位 `stage-turntable-T3.csv`。自有批次通过 `POST /api/motor-sweeps` 以名称和 JSON 行导入。CSV 文件通过 `POST /api/motor-sweeps/csv?name=<文件名>` 上传，请求类型为 `text/csv`。
3. 通过 `POST /api/runs` 提交 `dataset_id` 及可选 `parameters`。重复请求复用 `Idempotency-Key`。
4. 运行从 `queued` 进入 `running`，最终保存 `succeeded` 或 `failed`。使用 `GET /api/runs/{id}` 获取结果。通过 `GET /api/runs/{id}/triage` 分页取得待复核项。
5. 审核员检查 DBSCAN 密度聚类 指标 `noise_fraction`。门槛为 ≤ 0.22，低质量输出只能拒绝。
6. 审核员向 `PUT /api/runs/{id}/review` 写入 `approve` 或 `reject` 及说明。
7. 下游从 `GET /api/runs/{id}/release` 取带输入 SHA-256 的发布清单，并从同前缀的 `release.csv` 获取观测级或特征级交付。

## 合批、复测与检修派单

各班只对已登记的空载工况派检修单。派单前需把多个扫频批次合批，并在合批尺度上重跑密度聚类。

1. 分析员通过 `POST /api/motor-sweeps/combine` 提交名称和至少两个 `dataset_id`。合批按实测点 `id` 去重，同一 `id` 由后序批次的复测读数覆盖；响应返回去重点数 `row_count`、覆盖数 `duplicate_points` 与来源谱系 `sources`。谱系可经 `GET /api/motor-sweeps/{id}/composition` 回读。
2. 对合批后的批次照常 `POST /api/runs`，在合批尺度上重跑 DBSCAN，并按既有门槛完成 `review`。
3. 分析员用 `POST /api/runs/{id}/retests` 登记人工复测，`verdict` 取 `same` 或 `different`，请求必须带 `Idempotency-Key`；同键同载荷重放不重复建单，同键异载荷返回 409。复测按 `(run_id, cluster_id)` 分组，同一连通块内只要存在一条生效的 `different`，派单时只暂停该块，其余块照发。
4. 审核员对通过审核的运行调用 `POST /api/runs/{id}/dispatch`。每个非噪声连通块至多一张检修单：旧检修单的代表点若落在当前运行的同一核心连通块，则其 `order_no` 可传递复用；否则生成新编号。响应逐块给出 `paused`、`order_no` 与 `transferred_from`。重复调用不会重复派单，已存在的块计入 `skipped_existing`。
5. 撤回冲突复测用 `POST /api/runs/{id}/retests/{retest_id}/withdraw`，撤回后再次派单即恢复该块；撤回已撤回的复测返回 409。
6. 已发检修单通过 `GET /api/maintenance-orders/by-number/{order_no}` 按原编号回读，返回派单当时冻结的 `evidence`（输入 SHA-256、参数、代表点、成员数、复测编号与传递来源）。带 `run_id` 查询时沿 `transferred_from` 谱系定位该编号在指定运行的原始依据；另有 `GET /api/maintenance-orders` 列表与 `GET /api/maintenance-orders/{id}` 详情。

检修单编号形如 `JX-YYYYMMDD-NNNN`，由数据库序列生成，保证不重号。

登录请求样例

```bash
curl --fail http://127.0.0.1:18245/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"analyst","password":"Local-motor-2026!"}'
```

后续请求需提供 `Authorization: Bearer <access_token>`。读接口使用 `limit`、`offset` 分页。数据名称在同一工程内唯一，重复上传相同内容返回同一批次 ID。

## 观测与算法

每行均需提供批次内唯一的 `id`。范围、参数默认值和错误由 `/api/workflow` 与 API 共同约束。

| 字段 | 输入范围 |
|---|---|
| `rms_mm_s` | 0–24 |
| `sideband_ratio` | 0–1 |
| `phase_deg` | -180–180 |

调优字段为 `epsilon`。可查阅 `backend/src/domain/algorithm.py` 中的拟合、指标和导出字段。`fixture.py` 固定模拟数据随机种子，作业保存输入哈希及算法参数。演示数据用于验证代码和交接流程，门槛为该模拟团队的验收设置。

## 源码

- `backend/src/domain/` 定义观测、算法、复核门槛和样本；`merge.py` 负责合批按实测点去重，`dispatch.py` 负责连通块派单、暂停与编号传递的纯逻辑。
- `backend/src/routes/`、`schemas/`、`services/`、`models/` 分别处理 HTTP、数据结构、业务和查询；合批谱系在 `batch_compositions`，复测在 `retests`，检修单在 `maintenance_orders`（见 `migrations/003_maintenance.sql`）。
- `backend/src/worker.py` 执行后台任务。PostgreSQL 保存队列和领取租约，Redis 加速唤醒并执行请求配额。
- `backend/migrations/` 保存数据库约束。角色、作业状态及审核枚举同时见 `backend/src/enums.py`。

本地开发可在宿主机运行 Python 3.11。安装 `backend/requirements.txt` 并设置 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET` 后，在 `backend/` 执行 `uvicorn src.app:app` 及 `python -m src.worker`。也可以直接通过 Compose 验证完整工作流。

License: MIT
