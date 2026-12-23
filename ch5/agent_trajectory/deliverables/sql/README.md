# sql 目录说明

本项目不使用关系型数据库，无 SQL 脚本。

- 数据存储采用本地 JSON 文件（schema v1.0）：
  - 内置示例数据：`deliverables/backend/data/samples/dataset.json`（只读）
  - 导入数据：`deliverables/backend/data/imported/<importId>.json`（运行时写入）
- 存储设计详见 `design/03-database-design.md`；
- 本目录仅保留说明文件，不放置任何 DDL / DML 脚本。
