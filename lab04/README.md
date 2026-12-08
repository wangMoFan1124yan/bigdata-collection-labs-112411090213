# Lab 4：古诗词采集（Scrapy）

- 姓名：邱镇涵
- 学号：12411090213
- 班级：数据241

## 目录

```text
lab04/
├── 实验核对.ipynb          回读 CSV/JSON + 连接 MySQL 逐字段核对（5 个单元，已实际执行，保留真实输出）
├── 实验报告-Scrapy版.md    实验报告（四阶段填写，配图 17 张）
├── images/                 报告配图 17 张（真实截图，代码取自本目录工程文件）
└── shici/                  Scrapy 工程（scrapy 命令的运行位置）
    ├── scrapy.cfg
    ├── data/
    │   ├── tangshi_list.csv     第二阶段：列表页 10 条（name,author，utf-8-sig）
    │   ├── tangshi_detail.json  第三阶段：10 条完整诗词（name,author,content）
    │   └── tangshi_mysql.json   第四阶段：本轮入库导出的同一批 10 条
    ├── logs/                    四个阶段的运行日志（phase1~4.log，各 1 轮运行）
    └── shici/                   内层 Python 包
        ├── items.py              ShiciItem：name / author / content / url
        ├── settings.py           ROBOTSTXT_OBEY=False / ITEM_PIPELINES / MySQL 连接参数
        ├── pipelines.py          MySQLPipeline：参数化 INSERT + 逐条 commit
        └── spiders/tangshi.py    列表解析 + 详情 Request + 正文提取
```

## 快速复现

```bash
cd lab04/shici

# 第一阶段：只解析列表，打印 10 组名称/作者
scrapy crawl tangshi -s TELNETCONSOLE_ENABLED=False -s LOG_FILE=logs/phase1.log

# 第二阶段：导出列表 CSV
scrapy crawl tangshi -O data/tangshi_list.csv \
  -s FEED_EXPORT_FIELDS=name,author -s FEED_EXPORT_ENCODING=utf-8-sig \
  -s TELNETCONSOLE_ENABLED=False -s LOG_FILE=logs/phase2.log

# 第三阶段：请求详情页并导出完整诗词 JSON
scrapy crawl tangshi -O data/tangshi_detail.json \
  -s FEED_EXPORT_FIELDS=name,author,content \
  -s TELNETCONSOLE_ENABLED=False -s LOG_FILE=logs/phase3.log

# 第四阶段：启用 MySQLPipeline，同时写库并导出 JSON
# （需先启动课程 MySQL，并在 settings.py 中填好连接参数）
scrapy crawl tangshi -O data/tangshi_mysql.json \
  -s FEED_EXPORT_FIELDS=name,author,content \
  -s TELNETCONSOLE_ENABLED=False -s LOG_FILE=logs/phase4.log
```

## 关键结果

- 数据来源：<http://www.bspider.top/gushiwen/ts>（教材练习站点，状态码 200）
- 列表定位：`//div[@class='typecont']/span`，页面共 320 个节点，取前 10 首
- 名称 `a/text()`；作者 `text()`（是 `span` 的直接文本，在 `a` 标签之外）；链接 `a/@href`
- 正文：`string(//div[@class='contson'])`——必须用 `string(...)` 才能拿到 `<br>` 两侧的完整诗句
- 列表 CSV：10 条，两列无缺失，10 个不同名称
- 详情 JSON：10 条完整诗词，`name/author/content` 三字段均非空
- MySQL：入库前 **0** 条 → 入库后 **10** 条，本轮新增 **10** 条，与 JSON **逐字段一致**
- 四个阶段日志中**真实 ERROR 级别日志均为 0 条**

## 说明

- `settings.py` 中的数据库密码已按要求打码为 `******`；在课程容器中运行时填教师分配的教学账号密码（指导书单元10 的参数表）。
- `data/` 与 `images/` 均为实验真实产物，未使用任何示例或占位数据。
- 仓库内不含 `.env`、个人账号凭据或教师答案。
- 报告中的问题与 AI 使用情况如实记录了开发过程中遇到的三次真实故障（站点瞬时 530、第三阶段代码未落盘、阶段配置串用导致 CSV 为空）及各自的定位与修复方式。
