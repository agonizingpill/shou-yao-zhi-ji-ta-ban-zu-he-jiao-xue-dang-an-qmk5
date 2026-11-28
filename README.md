# 手摇织机踏板组合教学档案

织野技师课堂以纸本录下踏板规律，复核容易混淆的纹样后在不同织架之间安全替换课程示范。

## 现场工作与联系人

模拟客户为织野工艺技师课堂。机型线位、动作样段、判别轴纠混、示范动作替换；不同机型脚位映射未签约禁止替换。

- 织架与踏板对照 `looms`，字段为 `machine`（机型）、`pedal_count`（踏板数）、`mapping_signed`（脚位映射已签）。模型约束位于 `backend/domain/looms_model.py`，规则位于 `looms_service.py`。
- 动作样段 `segments`，字段为 `loom`（织架）、`pattern`（物料纹样）、`right_rate`（右脚频次）、`left_rate`（左脚频次）、`pause`（踏间停顿 s）、`checked`（已对拍）。模型约束位于 `backend/domain/segments_model.py`，规则位于 `segments_service.py`。
- 判别纠混签注 `axes`，字段为 `segment`（待辨动作）、`suggestion`（判别纹样）、`confidence`（模型概率）、`holdout`（留出正确率）、`token`（计算号）。模型约束位于 `backend/domain/axes_model.py`，规则位于 `axes_service.py`。
- 课堂示范册 `lesson_demos`，字段为 `axis`（判别依据）、`loom`（示范织架）、`lesson`（节次）、`state`（状态）。模型约束位于 `backend/domain/lesson_demos_model.py`，规则位于 `lesson_demos_service.py`。
- 节拍组合 `beats`，字段为 `code`（组合号）、`loom`（织架）、`right_rate`（右脚频次）、`left_rate`（左脚频次）、`pause`（踏间停顿 s）、`signed`（已签认）、`revision`（签认版次）、`note`（凭据）。模型约束位于 `backend/domain/beats_model.py`，规则位于 `beats_service.py`。
- 练法路线 `practice_runs`，字段为 `loom`、`start_beat`、`target_pattern`、`state`、`plan`（路线与判定）、`model`（开算时冻结的同架模型）、`beats`（开算时的签认组合快照）、`pending`（续跑上下文）、`completed`（已确认步数）、`explanation`。模型约束位于 `backend/domain/practice_model.py`，规则位于 `practice_service.py`，寻路算法位于 `backend/domain/learning.py`。

团队为模拟的4 人工艺课堂，维护多架手摇织机的工艺教学例片。

技师用脚位图、动作片段和课堂讲义手工核对。不同织架的脚位号容易混用，平纹和斜纹节奏难肉眼判别，旧示范替换后难追到来源。

上游是机型脚位签记和对拍动作，授课技师拿到有版次关联的新示范。

### 一天的业务操作

1. 08:40 查看 LM-EAST 与 LM-WEST 的脚位对照。
2. 09:00 在 LM-EAST 上录制 SEG-A，右频 1.88。
3. 09:30 复核员对拍确认 SEG-A。
4. 10:30 用同织架分层留出八个样段，绘出判别轴。
5. 11:00 AXIS-02 签认斜纹。
6. 13:45 缺少目标织架签约，保留 LESSON-01。
7. 14:20 脚位图 A-219 双签后替换，保有可回退版本。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

打开 `http://127.0.0.1:18309`。FastAPI OpenAPI 在 `http://127.0.0.1:19309/docs`。
Compose 运行 Nginx、Python FastAPI、独立 Redis 消费进程、SQL 数据库和 Redis，SQL 与 Redis 使用命名卷。
本机开发时，在 Python 3.11 环境安装 `backend/requirements.txt` 后从 backend 目录运行 `uvicorn core.app:app`。须提供 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`，`SEED_DEMO` 控制演示初始化。

| 演示账号 | 权限 |
|---|---|
| operator@demo.test | 提交领域记录和计算请求 |
| reviewer@demo.test | 提交记录并执行有业务约束的复核操作 |
| viewer@demo.test | 浏览业务台账 |

三个本地演示账号均使用 `DemoC0de!2026`。角色在 `backend/core/roles.py` 和 `frontend/src/store.js` 中声明。计算状态在 worker、queueing、API 和同一前端 store 中使用。

## 页面与接口

| 业务任务 | FastAPI 路由 | 页面 |
|---|---|---|
| 织架与踏板对照 | `/looms` /looms/sign-mapping | `frontend/src/pages/looms.js` |
| 动作样段 | `/segments` /segments/record-segment，/segments/verify-segment | `frontend/src/pages/segments.js` |
| 判别纠混签注 | `/axes` /axes/fit-axes，/axes/record-axis | `frontend/src/pages/axes.js` |
| 课堂示范册 | `/lesson_demos` /lesson_demos/replace-demo，/lesson_demos/restore-demo | `frontend/src/pages/lesson_demos.js` |
| 节拍组合签认 | `/beats` /beats/sign-beat | `frontend/src/pages/beats.js` |
| 平纹转斜纹练法 | `/practice_runs` /practice_runs/find-route，/practice_runs/resume-route，/practice_runs/replan-route，/practice_runs/release-route，/practice_runs/confirm-step | `frontend/src/pages/practice.js` |

## 练法路线

复核员先签认可踩的节拍组合。找路时用同织架模型从起始节拍出发，节点是已签认的组合，相邻表示只改一边脚频或停顿，广度优先保证步数最少；判成缎纹的组合绕开，走不通时在说明里给出能落脚的组合。

- 开算时把同架模型与签到组合快照冻结进练法。找路中断后「续跑」只重放这份快照，不重新拟合。
- 「重签并发放」把重签与发放一并提交。重签按织架、组合的顺序加锁并递增版次，先办妥就会让旧练法的版次对不上而被拦下；发放先办妥则重签会停练或从当前节拍重找。
- 开练后撤掉当前节拍即停练；撤掉后面的组合则从当前节拍照开算时的模型重找，已确认的步保留。
- 工作台按路线顺序逐步确认，不能越过前一步；全部确认后练法标记为已完成。

`backend/tests` 下以 fakeredis 和 SQLite 覆盖寻路、发放拦截、撤除停练与重找、续跑快照等场景：

```sh
cd backend && pip install fakeredis httpx pytest && python -m pytest tests -q
```

SQL 实体与约束在 `backend/domain` 下维护。前端使用原生 ES modules。核心算子为 LinearDiscriminantAnalysis。训练集上拟合 StandardScaler 与 LDA。按纹样分层留出 1/3，固定随机种子 24，返回二维坐标和模型分值。

动作数据为课堂模拟样段。当前版本采用结构化记录和判别坐标，课堂短片保留在线下。

[MIT](LICENSE)
