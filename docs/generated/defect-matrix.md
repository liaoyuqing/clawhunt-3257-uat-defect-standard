<!-- 本文件由 scripts/render_matrix.py 从 catalog/*.json 生成；请勿手工编辑。 -->

# 判定矩阵（机器生成）

本文件与 `docs/defect-severity-standard.md` 中的三张判定表由同一份 catalog 渲染，
因此「判定条件、级别、例子、闸门」四处不存在手改漂移；改动请改 catalog 后重跑渲染。

## 严重程度判定表

| 编号 | 级别 | 判定条件 | 机器谓词（catalog 原文） | 例子 |
| --- | --- | --- | --- | --- |
| S1 | 阻断 | 满足任一：① 影响面为资金金额或权限越权；② 产生数据丢失、损坏或越权可见；③ 功能完全不可用且无绕行方案。 | `impact_area in ['money','authz'] or data_risk in ['loss','corruption','exposure'] or (functional == 'blocked' and workaround == 'none')` | B1、B2 |
| S2 | 严重 | 不满足阻断，且满足任一：① 功能完全不可用但存在绕行；② 必须人工修数或人工重建关系才能恢复；③ 功能可用但结果或路径不对，且影响 ≥30 家会员企业或落在核心流程、对接集成。 | `functional == 'blocked' or manual_repair or (functional == 'degraded' and (affected_orgs >= 30 or impact_area in ['core_flow','integration']))` | C1、C2 |
| S3 | 一般 | 不满足以上两级，且满足任一：① 功能可用但结果或路径不对；② 报表、导出或性能问题影响 ≥30 家会员企业。 | `functional == 'degraded' or (affected_orgs >= 30 and impact_area in ['report','performance'])` | M1、M2 |
| S4 | 轻微 | 不满足以上三级：功能结果正确，只影响观感、文案、默认值或操作习惯。 | `true` | N1、N2 |

## 优先级判定表

| 优先级 | 判定条件 | 响应与时限 | 与严重程度的关系 | 与影响会员企业数的关系 | 与绕行方案的关系 |
| --- | --- | --- | --- | --- | --- |
| P0 | `severity == '阻断' and workaround == 'none'` | 2 小时内响应，当日（≤8 小时）修复并回归 | 只可能来自「阻断」级；严重及以下即使影响全部会员企业也不会进入 P0。 | 通常覆盖全部 100 家会员企业；若阻断级只影响少数企业，仍因资金、权限或数据性质判 P0。 | 要求无可用绕行；存在低成本绕行时降为 P1，但严重程度仍是阻断、仍阻止上线。 |
| P1 | `severity == '阻断' or (severity == '严重' and affected_orgs >= 30 and workaround != 'full')` | 4 小时内响应，3 个工作日内修复；上线前必须有回归结论 | 来自「阻断」级（有绕行）或「严重」级（影响 ≥30 家且绕行不完整）；一般与轻微不可能进入 P1。 | 严重级要求 ≥30 家会员企业；阻断级不受影响家数限制，1 家也算。 | 严重级要求绕行不完整（none 或 partial）；有完整绕行时降为 P2。 |
| P2 | `severity == '严重' or (severity == '一般' and affected_orgs >= 50)` | 当个迭代内排期，随版本发布修复 | 严重级的最低优先级；一般级的影响面足够大时也可进入 P2。 | 一般级需要 ≥50 家会员企业才升到 P2；不足 50 家留在 P3。 | 绕行方案不影响本级的判定，只影响修复紧迫度描述。 |
| P3 | `true` | 进入技术债台账，随版本批量修复 | 轻微级的唯一去处；一般级在影响面不足 50 家时也落在这里。 | 影响家数不改变结论；轻微级即使是全部会员可见也不升级。 | 绕行方案不影响本级的判定。 |

## 优先级矩阵（严重程度 × 绕行方案）

| 严重程度 | 无绕行方案 | 部分绕行 | 完整绕行 |
| --- | --- | --- | --- |
| 阻断 | P0 | P1 | P1 |
| 严重 | <30 家 P2；≥30 家 P1 | <30 家 P2；≥30 家 P1 | P2 |
| 一般 | <50 家 P3；≥50 家 P2 | <50 家 P3；≥50 家 P2 | <50 家 P3；≥50 家 P2 |
| 轻微 | P3 | P3 | P3 |

## 阻止上线闸门

| 编号 | 级别 | 触发条件 | 豁免 | 需要的证据 |
| --- | --- | --- | --- | --- |
| B-01 | 阻断 | 只要存在任一未关闭的「阻断」级缺陷，一律阻止上线；优先级高低不参与该判定。 | 不可豁免 | 复现步骤与截图或录屏；受影响会员企业清单；修复后的回归记录 |
| B-02 | P0 | 任一未关闭的 P0 缺陷（阻断且无绕行）阻止上线；这是独立于 B-01 的第二道闸，防止等级被手工下调后漏网。 | 不可豁免 | P0 缺陷单与处理记录；绕行方案不存在的说明；修复后的回归记录 |
| B-03 | 严重 | 严重级且影响 ≥30 家会员企业、绕行不完整时阻止上线；只有满足三条豁免材料并经验收负责人批准才可例外。 | 可豁免（附条件） | 影响会员企业数量与抽样清单；绕行方案与验收用例；豁免批准记录与修复日期 |
| B-04 | 阻断 | 涉及资金金额、权限越权、数据丢失/损坏/泄露的任何缺陷一律阻止上线；这是领域红线，即使被误判为一般级也照样拦下。 | 不可豁免 | 资金或权限影响的核对记录；数据修复与复核记录；回归用例执行结果 |
| B-05 | 一般 | 未关闭的「一般」级缺陷累计超过 15 条时阻止上线：单条可以带缺陷上线，但成片的一般缺陷说明质量闸没过。 | 不可豁免 | 技术债台账导出；修复里程碑与责任人 |

## 例子明细

| 例子 | 级别 | 场景 | 实际结果 | 判定事实 | 结论 |
| --- | --- | --- | --- | --- | --- |
| B1 | 阻断 | 招商业务员为会员企业 M-014 生成「年度场地服务包」报价单，基础服务费录入 100000 元 | 报价单总额显示 10000000 元，比录入值大 100 倍；数据库 amount_cents 存 10000000 分，展示层又乘了 100 | impact_area=money；functional=degraded；workaround=none；affected_orgs=100；data_risk=none；manual_repair=False | 阻断 / P0 |
| B2 | 阻断 | 会员企业 M-031 的管理员先在小程序会员端登录，30 分钟内再打开工作台 | 页面在登录页与控制台之间反复跳转，浏览器提示重定向次数过多，工作台无法进入 | impact_area=core_flow；functional=blocked；workaround=none；affected_orgs=100；data_risk=none；manual_repair=False | 阻断 / P0 |
| C1 | 严重 | 会员企业 M-057 的商机在签约后被业务员误操作回退状态，驾驶舱签约数与 CRM 详情不一致（同批共 45 家会员企业出现同类回退） | 状态回退成功，但驾驶舱仍按已签约计数，两侧数字相差 1；需要人工核对后改数 | impact_area=data_integrity；functional=degraded；workaround=partial；affected_orgs=45；data_risk=none；manual_repair=True | 严重 / P1 |
| C2 | 严重 | 运营人员在 Safari 16 打开知识库 SOP 文档的 PDF 附件预览（该批 25 家会员企业中约 18 名运营使用 Safari） | 预览区域空白且无报错提示；下载到本地后可以正常打开 | impact_area=integration；functional=degraded；workaround=full；affected_orgs=25；data_risk=none；manual_repair=False | 严重 / P2 |
| M1 | 一般 | 运营负责人每周导出会员活跃度报表给 55 家会员企业的对接人 | CSV 列头与数值一一对应、内容正确，但列顺序为「企业、活跃度、最近登录」，页面为「企业、最近登录、活跃度」 | impact_area=report；functional=intact；workaround=none；affected_orgs=55；data_risk=none；manual_repair=False | 一般 / P2 |
| M2 | 一般 | 会员用 iPhone SE（375×667）在小程序会员端浏览「资源对接」列表（涉及 12 家会员企业的小屏用户） | 标题被截断为一行并显示省略号，底部「立即对接」按钮压住卡片最后一行文字 | impact_area=ui；functional=degraded；workaround=partial；affected_orgs=12；data_risk=none；manual_repair=False | 一般 / P3 |
| N1 | 轻微 | 访客浏览官网任意页面底部 | 显示「© 2024 会员空间平台」，实际当前年份为 2026 | impact_area=ui；functional=intact；workaround=none；affected_orgs=100；data_risk=none；manual_repair=False | 轻微 / P3 |
| N2 | 轻微 | 运营每天多次进入后台会员列表，习惯按「最近登录」排序（约 30 家会员企业的对接运营） | 排序回到默认的「创建时间倒序」，需要每次重新选择 | impact_area=ui；functional=intact；workaround=full；affected_orgs=30；data_risk=none；manual_repair=False | 轻微 / P3 |
