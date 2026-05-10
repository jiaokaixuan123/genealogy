# 《寻根溯源》族谱管理系统实验报告（Django + PostgreSQL）

## 一、实验目标

实现多用户族谱管理系统，覆盖：

1. 用户登录与注册
2. 族谱与成员管理（增删改查、协作邀请、姓名模糊查询）
3. 树形预览、祖先查询、亲缘链路查询
4. 数据库建模规范化（3NF）
5. 10万级模拟数据生成与 CSV 批量导入导出
6. 索引策略与性能对比

---

## 二、环境说明

- 开发语言：Python 3.13
- Web 框架：Django 5.0.6
- 数据库：PostgreSQL 18.3
- 依赖：`requirements.txt`

数据库版本实测结果（2026-05-10）：

`PostgreSQL 18.3 on x86_64-windows, compiled by msvc-19.44.35225, 64-bit`

---

## 三、系统功能实现

### 3.1 登录与用户管理

- 用户注册：`/register/`
- 用户登录：`/login/`
- 用户退出：`/logout/`
- 权限控制：仅显示“我创建”或“我被邀请协作”的族谱数据

### 3.2 Dashboard

- 显示当前选中族谱：
  - 总人数
  - 男女人数及比例
  - 平均寿命最长辈分（基于生卒年）

### 3.3 族谱与成员管理

- 族谱 CRUD
- 邀请协作者（按用户名）
- 成员 CRUD
- 成员姓名模糊查询（`icontains` + 数据库索引）
- 婚姻关系录入

### 3.4 树形与关系查询

- 树形预览：输入根成员ID，展示后代层级（递归 CTE）
- 祖先查询：输入成员ID，向上追溯历代祖先（递归 CTE）
- 亲缘链路查询：输入两成员ID，查找亲缘通路（递归 CTE 图搜索）

---

## 四、E-R 图与关系模型

### 4.1 ER 图

- Mermaid 源文件：`docs/er_diagram.mmd`
- 导出图：`docs/er_diagram.svg`

### 4.2 关系模式

1. `auth_user(id, username, email, ... )`
2. `genealogy_genealogy(id, title, surname, compiled_at, creator_id, created_at)`
3. `genealogy_genealogycollaborator(id, genealogy_id, user_id, invited_by_id, role, created_at)`
4. `genealogy_member(id, genealogy_id, name, gender, birth_year, death_year, bio, generation, father_id, mother_id, created_by_id, created_at)`
5. `genealogy_marriage(id, genealogy_id, spouse1_id, spouse2_id, marriage_year, divorced_year)`

### 4.3 联系类型

- 用户 : 族谱 = 1:N（创建）
- 用户 : 族谱 = M:N（协作，通过 `genealogy_genealogycollaborator`）
- 族谱 : 成员 = 1:N
- 成员 : 成员 = 1:N（父子/母子自关联）
- 成员 : 成员 = M:N（婚姻，通过 `genealogy_marriage`）

---

## 五、规范化分析（3NF）

### 5.1 1NF

- 所有表字段均为原子属性，无重复组。

### 5.2 2NF

- 主键为单列（`id`）或通过唯一约束明确复合业务键。
- 非主属性完全依赖主键，不存在部分依赖。

### 5.3 3NF

- 各业务表中，非主属性不依赖于其他非主属性。
- 如协作关系中的 `role`、`created_at` 仅依赖于当前关系实体主键。
- 婚姻表中婚姻属性仅依赖婚姻关系，不依赖成员非主属性。

结论：关系模型满足 3NF；核心业务部分可视为近 BCNF 结构。

---

## 六、约束设计

### 6.1 主键与外键

见 `sql/01_schema_postgresql.sql`：

- 主键：各表 `id`
- 外键：`creator_id`、`genealogy_id`、`father_id`、`mother_id`、`spouse1_id`、`spouse2_id`

### 6.2 CHECK 约束

- `gender IN ('M','F','U')`
- `birth_year <= death_year`（允许任一为空）
- `father_id <> id`
- `mother_id <> id`
- `spouse1_id <> spouse2_id`
- `marriage_year <= divorced_year`（允许为空）

### 6.3 触发器约束

因为“父母出生年份必须早于子女”属于跨行校验，使用触发器 `fn_check_member_parent_integrity()` 实现：

- 父/母必须同族谱
- 父/母出生年必须早于子女

---

## 七、数据生成与导入导出

### 7.1 模拟数据生成方法

脚本：`scripts/generate_mock_data.py`

设计要点：

- 生成 10 个族谱
- 成员规模：`[50000, 7000, 7000, 6000, 6000, 5000, 5000, 5000, 5000, 4000]`
- 总成员数：100,000
- 每个族谱至少 30 代
- 每个成员至少与一个成员存在亲缘/婚姻关系

一次执行输出示例：

- Users: 20
- Genealogies: 10
- Members: 100000
- Marriages: 28209

导入数据库后的校验结果（2026-05-10）：

- 族谱总数：10
- 成员总数：100000
- 单族谱最大成员数：50000（genealogy_id=1）
- 每个族谱最大代际：30
- 游离成员数：0（每个成员均至少存在一种亲缘/婚姻关系）

### 7.2 批量导入与导出

- 导入脚本：`scripts/import_to_postgres.ps1`
- 分支导出脚本：`scripts/export_branch.ps1`
- SQL 示例：`sql/04_copy_import_export.sql`

---

## 八、SQL 核心功能

对应文件：`sql/02_core_queries.sql`

1. 给定成员ID查询其配偶与全部子女（单 SQL）
2. 递归 CTE 查询祖先链
3. 统计平均寿命最长辈分
4. 年龄超过 50 且无配偶男性查询
5. 查询出生年早于本代平均出生年的成员

核心 SQL 执行样例（2026-05-10）：

- Q1 输入成员 `id=1`：查询到配偶与子女共 26 条关系记录（其中 `spouse=2`，并存在多名子女）。
- Q2 输入成员 `id=59`：祖先递归结果共 59 行（深度从 0 到 29，样例输出已验证）。
- Q3 输入 `genealogy_id=1`：平均寿命最长辈分为第 1 代，`avg_lifespan=77.00`。
- Q4 全库查询：年龄 > 50 且无配偶男性成员共 `3789` 人。
- Q5 输入 `genealogy_id=1`：出生年早于本代平均出生年的成员共 `24660` 人。

---

## 九、物理优化与性能对比

对应文件：`sql/03_indexes_and_performance.sql`

### 9.1 索引策略

- 姓名模糊查询：`GIN + pg_trgm` 索引
- 父/母到子节点查询：`father_id`、`mother_id` B-Tree 索引

### 9.2 四代查询性能测试模板

测试 SQL：见 `sql/03_indexes_and_performance.sql`

建议记录：

| 场景 | 执行时间 | 说明 |
|---|---:|---|
| 无索引 | 2826.775 ms | 删除 `father_id/mother_id` 相关索引后测试 |
| 有索引 | 3.236 ms | 启用 `father_id/mother_id` 索引后测试 |

性能结论：在 10 万成员规模下，四代查询有索引比无索引快约 **873 倍**。

附录中粘贴两次执行计划截图。

---

## 十、个人工作说明

本人完成内容：

1. 需求分析与技术选型（Django + PostgreSQL）
2. 全部数据模型设计、约束和迁移
3. 认证、权限、族谱/成员/婚姻管理页面实现
4. 递归 CTE（祖先/后代/亲缘通路）查询实现
5. 10万级模拟数据生成脚本
6. COPY 导入导出脚本
7. 索引与性能测试 SQL
8. ER 图与实验报告整理

---

## 十一、截图清单（验收必备）

请补充以下截图：

1. 用户注册/登录页面
2. Dashboard 统计页面
3. 族谱管理页面
4. 成员管理 + 模糊查询页面
5. 树形预览结果
6. 祖先查询结果
7. 亲缘链路查询结果
8. 5 条核心 SQL 及执行结果
9. EXPLAIN 性能对比结果
10. `SELECT version();` 数据库版本截图

---

## 十二、附件列表

- 源码目录（Django 项目）
- `sql/` 下全部 SQL 文件
- `scripts/generate_mock_data.py`
- `exports/*.csv`（模拟数据）
- 数据库导出备份文件（执行导出脚本生成）
