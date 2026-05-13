# 寻根溯源族谱管理系统（Django版）

本项目对应课程实验《“寻根溯源”族谱管理系统设计与实现》，技术栈采用：

- Django 5
- PostgreSQL（生产/实验库）
- SQL 递归 CTE
- Python 数据生成脚本（10万级）

## 1. 功能覆盖

- 用户注册/登录/退出
- 用户只可访问：自己创建或受邀协作的族谱
- Dashboard：家族总人数、男女比例、平均寿命最长辈分
- 族谱管理：增删改查、邀请协作者
- 成员管理：增删改查、姓名模糊查询
- 婚姻关系维护
- 树形预览：按根成员展示后代层级树
- 祖先查询：输入成员ID，递归查询父辈以上祖先
- 亲缘关系查询：输入两成员ID，查询亲缘通路并展示链路

## 2. 快速启动

### 2.1 安装依赖

```bash
pip install -r requirements.txt
```

### 2.2 配置环境变量

```bash
copy .env.example .env
```

编辑 `.env`（PostgreSQL 示例）：

```env
DEBUG=true
ALLOWED_HOSTS=127.0.0.1,localhost
SECRET_KEY=replace-with-random-secret

DB_HOST=localhost
DB_PORT=5432
DB_NAME=family_tree
DB_USER=postgres
DB_PASSWORD=postgres
```
![1778685894724](image/README/1778685894724.png)
### 2.3 执行迁移并运行

```bash
python manage.py migrate
python manage.py runserver
```

浏览器访问：`http://127.0.0.1:8000/`

## 3. 本地无 PostgreSQL 的调试模式

```bash
# Windows PowerShell
$env:USE_SQLITE='true'
python manage.py migrate
python manage.py runserver
```

## 4. 数据生成（10万级）

```bash
python scripts/generate_mock_data.py
```

生成文件位于 `exports/`：

- `auth_users.csv`
- `genealogies.csv`
- `genealogy_collaborators.csv`
- `members.csv`
- `marriages.csv`

## 5. CSV 导入与分支导出

### 5.1 导入

```bash
$env:DB_PASSWORD='你的数据库密码'
./scripts/import_to_postgres.ps1 -HostName localhost -Port 5432 -Database family_tree -Username postgres
```

如需覆盖旧数据可加 `-Reset`：

```bash
$env:DB_PASSWORD='你的数据库密码'
./scripts/import_to_postgres.ps1 -HostName localhost -Port 5432 -Database family_tree -Username postgres -Reset
```

### 5.2 导出某分支

```bash
$env:DB_PASSWORD='你的数据库密码'
./scripts/export_branch.ps1 -RootMemberId 123
```

## 6. SQL 与报告文件

- 建模与约束：`sql/01_schema_postgresql.sql`
- 核心查询：`sql/02_core_queries.sql`
- 索引与性能：`sql/03_indexes_and_performance.sql`
- COPY 导入导出：`sql/04_copy_import_export.sql`
- ER 图：`docs/er_diagram.mmd`、`docs/er_diagram.svg`
- 实验报告模板：`docs/report.md`

## 7. 导入后测试账号

执行导入与密码初始化后，可用以下账号登录：

- 用户名：`user1`（或 `user2` ... `user20`）
- 密码：`![1778691892435](image/README/1778691892435.png)`
