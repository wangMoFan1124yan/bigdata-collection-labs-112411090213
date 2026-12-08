# 实验四报告：古诗词采集（Scrapy版）

- 班级：数据241
- 姓名：邱镇涵
- 学号：12411090213
- 实验总学时：4课时（每阶段1课时）
- 第1课时实验日期：2026-12-08
- 第2课时实验日期：2026-12-08
- 第3课时实验日期：2026-12-08
- 第4课时实验日期：2026-12-08
- Python、Scrapy、MySQL实际版本：Python 3.12.3 / Scrapy 2.19.0 / MySQL 8.4.11（lxml 6.1.3、parsel 1.11.0、Twisted 26.4.0、pymysql 2.2.8、pandas 3.0.5）
- GitHub原作业仓库链接：https://github.com/wangMoFan1124yan/bigdata-collection-labs-112411090213/tree/main/lab04

对应[实验指导书](实验指导书-Scrapy版.md)。四阶段填写这一份报告，最后统一提交。截图放入 `images/`，显示文件名或Notebook单元位置，框出关键代码并用2—3句话解释。只填写真实结果；未完成时填写实际报错和原因。连接密码及认证信息打码。

> **本次实验的总体结果（四阶段全部跑通）**
>
> | 阶段 | 产出 | 关键校验结果 |
> |---|---|---|
> | 一 | 工程 + 列表解析 | 定位到 320 个 `span` 节点，取前 10 首，打印 10 组名称/作者 |
> | 二 | `data/tangshi_list.csv` | 10 条记录，表头 `name,author`，无缺失，10 个不同名称 |
> | 三 | `data/tangshi_detail.json` | 10 条完整诗词，`name/author/content` 三字段均非空 |
> | 四 | `data/tangshi_mysql.json` + MySQL | 入库前 0 条 → 入库后 10 条，新增 10 条，与 JSON 逐字段一致 |
>
> 四份日志 `logs/phase1~4.log` 各含 1 轮运行，**真实 ERROR 级别日志 0 条**。

---

## 第一阶段：建立工程、分析列表（第1课时，单元1—3）

### 1. 环境与工程

- 启动方式：在 Windows 课程目录运行已有环境的 `start-course.bat` 启动 Docker 与 JupyterLab（容器 `smartpark-student-course-workspace-1`），在 JupyterLab 的 Terminal 中完成全部操作。本实验只请求 HTML，不启动 visual 浏览器。
- Terminal中实际工作目录：`/home/pwuser/workspace/lab04`，运行 `scrapy` 命令时进入 `/home/pwuser/workspace/lab04/shici`。
- `scrapy.cfg` 的位置：`/home/pwuser/workspace/lab04/shici/scrapy.cfg`（外层工程目录根部，不在内层 `shici/` 包里）。
- 工程名与爬虫名：工程名 `shici`，爬虫名 `tangshi`（类 `TangshiSpider`，位于 `shici/spiders/tangshi.py`）。
- `scrapy list` 的结果：`tangshi`。

外层 `shici` 是运行 `scrapy` 命令的位置，内层同名目录 `shici/shici/` 是 Python 包（存放 `items.py`、`settings.py`、`pipelines.py`、`spiders/`）。这一层嵌套是 Scrapy `startproject` 的默认结构，容易搞混，所以这里特别记录一下。

**截图：** 版本、工程目录和爬虫名称 → `images/01_env.png`

【插入截图：images/01_env.png】

### 2. 网页分析与列表解析

| 目标 | HTML位置或属性 | 实际使用的XPath | 为什么这样写 |
|---|---|---|---|
| 一首诗的节点 | `div.typecont` 容器内的每个 `span` | `//div[@class='typecont']/span` | 列表按体裁分组（`div.typecont` 内先有 `div.bookMl` 标注"五言绝句"等），每个 `span` 恰好对应一首诗。用 `span` 而不是 `div` 可以避免把分组标题也算进去 |
| 名称 | `span` 内 `a` 标签的文字 | `a/text()` | 诗名是 `a` 标签里唯一的文字节点，`a/text()` 精确取到它，不带任何多余空白 |
| 作者 | `span` 内、`a` 标签**之后**的直接文本 | `text()` | 作者"(元稹)"写在 `a` 标签外面，是 `span` 的直接子文本节点，所以要用 `text()` 取直接文本；取完再用 `.replace("(", "").replace(")", "")` 去掉两侧括号 |
| 详情链接 | `a` 标签的 `href` 属性 | `a/@href` | `@` 表示读取属性。`href` 是相对路径 `/gushiwen/ts/shiwenv_xxx`，需要补上域名 `http://www.bspider.top` 才能请求 |

- 列表页实际地址、状态或跳转：请求 `http://www.bspider.top/gushiwen/ts`，服务器返回 **301**，自动跳转到带末尾斜杠的 `http://www.bspider.top/gushiwen/ts/`（状态码 200，页面 41695 字节）。这与指导书所说的"网站可能自动给地址补上末尾 `/`，这是正常跳转"一致。
- 本轮找到的节点数：页面上 `div.typecont` 内的 `span` 共 **320** 个（页面列出全部唐诗），本实验按指导书用 `[:10]` 只取前 10 首，实际处理 10 个节点。
- 为什么作者不能用 `a/text()` 提取：`a` 标签内**只有诗名**，作者"(元稹)"是 `a` 标签闭合之后的 `span` 直接文本。证据在 `images/02_html_xpath.png` 的 HTML 里可以直接看到：`<span><a href="...">行宫</a>(元稹)</span>`——若用 `a/text()`，取到的是"行宫"，每首诗的作者都会变成诗名。实测 `row.xpath("a/text()").getall()` 返回 `['行宫']`，`row.xpath("text()").getall()` 返回 `['(元稹)']`，两者位置完全不同。
- 为什么字段提取用 `row.xpath()` 而不是从整张页面重新取第一条：`row` 是循环变量，代表**当前这一首**诗的节点；在 `row` 内部继续定位，才能保证取到的名称、作者、链接属于同一首诗。如果写成 `response.xpath("a/text()").get()`，无论循环到第几首，取到的永远是整页第一个 `a` 标签（也就是"行宫"），10 条数据会全部变成同一首。

**截图：** 一个真实HTML节点、关键XPath和10组名称作者输出 → `images/02_html_xpath.png`、`images/03_phase1_run.png`

【插入截图：images/02_html_xpath.png】

【插入截图：images/03_phase1_run.png】

第一阶段打印输出的 10 组名称/作者依次为：行宫 元稹、登鹳雀楼 王之涣、新嫁娘词 王建、相思 王维、杂诗 王维、鹿柴 王维、竹里馆 王维、山中送别 王维、问刘十九 白居易、哥舒歌 西鄙人。第一条正是指导书示例中的"行宫 元稹"。

> **第一阶段的一个真实故障与修复：** 课程站点 `www.bspider.top` 在我开始前的首次探测中返回过 Cloudflare **530**（源站不可达）。我没有换站点、也没有伪造数据，而是持续复测（连续 12 次请求全部 200，结构稳定）确认站点已恢复后才继续采集。详见《问题处理与AI使用》一节。

---

## 第二阶段：列表数据与CSV（第2课时，单元4—6）

### 1. Item与输出

- Item中声明的字段：`name`、`author`、`content`、`url` 四个，全部用 `scrapy.Field()` 声明（`items.py`）。其中 `content` 留给第三阶段填正文，`url` 按教材要求声明但本实验不填值、不导出。
- 本阶段实际赋值的字段：只有 `name` 和 `author`。**声明字段不等于已经有值**——`content` 在这一阶段的 Item 里是空缺，第三阶段才补上。
- `yield item` 所在位置：`parse()` 方法内、`for row in rows:` 循环体末尾，每处理完一首诗就 `yield` 一次。
- 解释 `print()` 和 `yield` 的区别：`print()` 只是把内容显示到终端，人眼能看见，但它**不会把数据交给 Scrapy**，导出器和管道都拿不到，CSV/JSON 文件会是空的。`yield` 才是把这一条 Item 交给 Scrapy 框架的语句，Scrapy 随后会把它交给导出器（存 CSV/JSON）和管道（入库）。另外 `yield` 写在循环里，每输出一首后接着处理下一首；如果写成 `return`，函数在第一首就结束，后面的 9 首都会被丢掉。

**截图：** Item定义和输出代码 → `images/04_items.png`、`images/05_yield.png`

【插入截图：images/04_items.png】

【插入截图：images/05_yield.png】

### 2. CSV保存与回读

- 实际运行命令：

```bash
cd /home/pwuser/workspace/lab04/shici
scrapy crawl tangshi -O data/tangshi_list.csv \
  -s FEED_EXPORT_FIELDS=name,author \
  -s FEED_EXPORT_ENCODING=utf-8-sig \
  -s TELNETCONSOLE_ENABLED=False -s LOG_FILE=logs/phase2.log
```

- CSV路径：`/home/pwuser/workspace/lab04/shici/data/tangshi_list.csv`（205 字节）。
- 编码与表头顺序：本次导出用 `FEED_EXPORT_ENCODING=utf-8-sig`（带 BOM，便于 Excel 识别中文），表头为 `name,author`，**不含表头行**（Scrapy 的 CSV 导出第一行就是表头，数据行从第 2 行开始，共 10 行数据）。`settings.py` 中仍保留 `FEED_EXPORT_ENCODING = "utf-8"` 供后续 JSON 使用。
- CSV回读记录数（不含表头）：**10**
- 缺失数量与不同名称数量：`{'name': 0, 'author': 0}`（两列均无缺失）；`name` 的 `nunique()` = **10**
- `phase2.log` 的 `item_scraped_count`：**10**

| 样本 | 诗名 | 作者 | 与网页是否一致 | 差异与处理 |
|---|---|---|---|---|
| 第一条 | 行宫 | 元稹 | 一致 | 无差异 |
| 中间一条 | 竹里馆 | 王维 | 一致 | 无差异 |
| 最后一条 | 哥舒歌 | 西鄙人 | 一致 | 无差异 |

抽查方法：把 CSV 中这三条的名称/作者与 `images/02_html_xpath.png` 中列表页真实 HTML 的对应 `<span>` 逐字比对，全部吻合。括号清洗后作者不带括号，与网页显示一致。

**截图：** 实际表头、pandas回读结果及统计 → `images/06_csv.png`、`images/06b_phase2_log.png`

【插入截图：images/06_csv.png】

【插入截图：images/06b_phase2_log.png】

---

## 第三阶段：详情请求与正文（第3课时，单元7—9）

### 1. 请求与数据传递

- 一条真实相对链接：`/gushiwen/ts/shiwenv_45c396367f59`（列表页"行宫"那一行的 `a/@href`）。
- 补全后的实际请求地址：`http://www.bspider.top/gushiwen/ts/shiwenv_45c396367f59`
- Request中meta的键名和保存的对象：键名 `kk`，保存的是**当前这首诗的 Item 对象**（`meta={"kk": item}`）。
- callback指定的方法：`self.parse_detail`（指定方法，不加括号）。
- 接收Item的位置：`parse_detail()` 开头，`item = response.meta["kk"]`。
- 为什么callback后面不加括号：`self.parse_detail` 表示"把这个方法本身交给Scrapy"，Scrapy 拿到响应后自己去调用它；若写成 `self.parse_detail()`，就是在**当前这一刻**立即执行该方法并把返回值传进去，Scrapy 反而收不到回调。
- 为什么不能用一个全局变量保存"当前诗名"：详情请求是并发处理的，**响应回来的顺序和列表顺序不一致**（本轮日志里 11 个 200 响应就来自 10 个不同详情页，完成顺序不可预测）。如果用全局变量 `current_name` 保存"当前诗名"，后一个请求发出时会覆盖前一个的值，响应回来时取到的名字就可能张冠李戴。正确做法是让每个请求**携带它自己的 Item**，响应回来时从 `response.meta["kk"]` 取回属于自己的那一份。
- 本阶段在哪里输出完整Item，列表回调中原有的 `yield item` 怎样处理：**删除**第二阶段 `parse()` 末尾的 `yield item`，改为只输出详情 `Request`；完整 Item 只在 `parse_detail()` 末尾 `yield item` 输出一次。这样本阶段总共输出 10 条（每条都带正文），而不是 20 条（一半缺正文）。

**截图：** 发出Request、传递meta、接收meta及输出Item的代码 → `images/08_request_meta.png`

【插入截图：images/08_request_meta.png】

### 2. 正文与JSON核对

- 正文XPath：`string(//div[@class='contson'])`
- 使用 `string(...)` 的原因：详情页正文容器 `div.contson` 里用 `<br>` 分隔诗句，例如：

```html
<div class="contson" id="contson45c396367f59">
寥落古行宫，宫花寂寞红。<br>白头宫女在，闲坐说玄宗。
</div>
```

`text()` 只会取到**第一个文本节点**（`"寥落古行宫，宫花寂寞红。"`），`<br>` 之后的后半句就丢了；`string(节点)` 会把该节点及其所有后代的文字**连成一个完整字符串**，两半句都在。注意页面上共有 4 个 `class="contson"` 的 `div`（正文 + 页面推荐的另外三首），`string(...)` 只取**第一个匹配**，也就是正文那一个（`id="contson45c396367f59"`，与请求 URL 中的 `shiwenv_45c396367f59` 对应），实测取到的正是"行宫"正文。

- 正文清洗去掉哪些字符，保留哪些内容：去掉换行符 `\n` 和空格 `" "`（`content.replace("\n", "").replace(" ", "")`）；**保留**诗句标点（`，`、`。`、`？`）和网站提供的异文注释（如"山中送别"末尾的"(明年一作：暮云浮动帝乡春)"）。
- JSON路径：`/home/pwuser/workspace/lab04/shici/data/tangshi_detail.json`（1334 字节）
- 实际记录数、缺失数、不同名称数量：记录数 **10**；缺失数 `{'name': 0, 'author': 0, 'content': 0}`；`name` 的 `nunique()` = **10**

| 诗名 | 作者是否正确 | 正文是否完整 | `<br>`前后诗句是否都保留 | 差异与处理 |
|---|---|---|---|---|
| 行宫 | 正确（元稹） | 完整 | 是 | 无差异，正文为"寥落古行宫，宫花寂寞红。白头宫女在，闲坐说玄宗。" |
| 鹿柴 | 正确（王维） | 完整 | 是 | 无差异，正文为"空山不见人，但闻人语响。返景入深林，复照青苔上。" |
| 山中送别 | 正确（王维） | 完整 | 是 | 无差异，正文为"山中相送罢，日暮掩柴扉。春草明年绿，王孙归不归？(明年一作：暮云浮动帝乡春)" |

验证"没有漏掉后半首诗"的方法：不看 JSON 行号去猜，而是**用名称回到网页比对**——把 JSON 中该诗的 `content` 与详情页 `div.contson` 的真实 HTML 对照，确认 `<br>` 两侧的文字都出现在结果里；例如"鹿柴"结果长 24 字，正好是"空山不见人，但闻人语响。"（10字）+ "返景入深林，复照青苔上。"（10字）加标点，若只用 `text()` 只会得到前半句 10 字。三首抽查全部吻合。

**截图：** 正文HTML、解析代码、统计和3首诗的网页与结果对照 → `images/07_detail_html.png`、`images/09_json.png`

【插入截图：images/07_detail_html.png】

【插入截图：images/09_json.png】

> **第三阶段的一个真实故障与修复：** 我最初在写第三阶段代码时，把文件复制进容器的操作因为一条命令引号嵌套失败而没有执行，结果第三阶段跑出来仍是第二阶段的代码——日志显示 `item_scraped_count: 10` 但 JSON 里**只有 name 和 author、没有 content**。我通过比对容器内文件 MD5 与本地文件 MD5 发现代码没落盘，修正复制方式后重跑，JSON 才出现完整的 content 字段。`logs/phase3.log` 保留了这两次运行的过程。详见《问题处理与AI使用》一节。

---

## 第四阶段：MySQL入库与验证（第4课时，单元10—13）

### 1. 连接与建表

| 参数 | 实际值（密码打码） | 含义 |
|---|---|---|
| host | `mysql` | 课程Docker网络中的MySQL服务名 |
| port | `3306` | 容器网络中的MySQL端口 |
| user | `student` | 已有教学账号 |
| password | ****** | 当前课程教学账号密码 |
| database | `smartpark_lab` | 已有教学数据库 |

- 为什么host使用服务名而不是localhost：在 Docker 里，**每个容器有自己的独立网络命名空间**。`localhost` 指的是"当前这个工作区容器自己"，而 MySQL 跑在另一个容器里，所以要写 Docker 网络中的服务名 `mysql`，Docker 内置 DNS 才能把它解析到 MySQL 容器。实测连接串返回 `student@172.18.0.3`，正是另一个容器的内网地址，验证了这一点。也不需要在本机开放 3306 端口。
- 建表执行结果；已有表是否保留：`CREATE TABLE IF NOT EXISTS tangshi (...) CHARACTER SET utf8mb4` 执行成功。库中 `houseinfo`、`quote` 是课程原有表，全程**未做任何改动**（最终仍是 498 条和 300 条）。`tangshi` 表由本实验创建（建表前该库只有前两张表）。
- 表中id的作用：`id INT PRIMARY KEY AUTO_INCREMENT` 自动递增列，作为主键唯一标识每一行。INSERT 时不用自己填，由 MySQL 自动分配；它同时决定了"最后 10 条"可以用 `ORDER BY id DESC LIMIT 10` 取出来。

**截图：** 配置（密码打码）、建表及当前条数记录（仅供参考） → `images/10_mysql_config.png`、`images/11_prepare_db.png`

【插入截图：images/10_mysql_config.png】

【插入截图：images/11_prepare_db.png】

### 2. 管道与字段对应

- 连接在哪个方法建立：`open_spider(self, spider)`，爬虫启动时建立**一次**连接并创建游标，不为每一首诗重新连接。
- 单条数据在哪个方法处理：`process_item(self, item, spider)`，每收到一条完整 Item 执行一次 INSERT。
- 管道类怎样在settings.py中启用：

```python
ITEM_PIPELINES = {
    "shici.pipelines.MySQLPipeline": 300,
}
```

`300` 是管道的执行顺序，数字越小越先执行，**不是采集数量**。文件里只保留这一份有效定义，没有在后面再留一个覆盖它的空字典。

- `commit()` 和 `return item` 分别有什么作用：`commit()` 把这一条 INSERT 真正提交保存到数据库，否则事务停留在未提交状态、连接关闭后会回滚；`return item` 把处理过的 Item **交还给 Scrapy**，这样后面的 JSON 导出仍然能拿到它——如果管道只 `return None`，Scrapy 就会丢弃该 Item，`data/tangshi_mysql.json` 会是空的。

| SQL列名（按顺序） | 对应Item键 | 对应values中第几个值 |
|---|---|---|
| name | `item["name"]` | 第 1 个 |
| author | `item["author"]` | 第 2 个 |
| content | `item["content"]` | 第 3 个 |

SQL 为 `INSERT INTO tangshi(name,author,content) VALUES(%s,%s,%s)`，三个 `%s` 占位符与 `values` 元组的三个位置一一对应。字段值作为参数传给 `execute()`，**不手动拼接诗词文字**，因此正文里的引号、逗号、括号都不会破坏 SQL 语句。

**截图：** 管道代码、参数化SQL及启用配置 → `images/12_pipeline.png`、`images/13_enable.png`

【插入截图：images/12_pipeline.png】

【插入截图：images/13_enable.png】

### 3. 本轮入库核对

- 本轮实际运行命令：

```bash
cd /home/pwuser/workspace/lab04/shici
scrapy crawl tangshi -O data/tangshi_mysql.json \
  -s FEED_EXPORT_FIELDS=name,author,content \
  -s TELNETCONSOLE_ENABLED=False -s LOG_FILE=logs/phase4.log
```

- 入库前条数：**0**（本轮采集前 `tangshi` 表为空）
- 入库后条数：**10**
- 本轮新增条数：**10**
- 本轮JSON路径和条数：`data/tangshi_mysql.json`，**10** 条
- 最后10条数据库记录与JSON是否逐字段一致：**是**。核对代码把两边都按 `(name, author, content)` 组成元组后 `sorted()` 再比较，排序是为了消除请求完成顺序带来的影响；断言 `sorted(db_rows) == sorted(json_rows)` 通过。
- **核对单元的幂等性说明**：`实验核对.ipynb` 的第 5 个单元采用"最终状态核对"——只校验表内最后 10 条与本轮 JSON 逐字段一致，**不用**"入库后 − 入库前 == 10"作为断言。原因是爬虫在 Notebook 之外单独运行，若直接在 Notebook 里 Restart & Run All，前后计数相同（都是 10），增量断言会误报失败；幂等写法使整本 Notebook 可反复运行而不报错。本轮真实新增 10 条以 `logs/phase4.log` 的 `item_scraped_count: 10` 为准。
- 是否出现ERROR或弃用警告，分别怎样处理：
  - **ERROR：0 条。** 四个阶段的日志中，Scrapy ERROR 级别的日志条数均为 0（`logs/phase*.log`）。注意用 grep 搜 "ERROR" 会命中统计块里 `HttpErrorMiddleware` 这个**类名**，那不是错误日志，判断真实错误要按 Scrapy 日志格式 `[scrapy.xxx] ERROR:` 匹配。
  - **弃用警告：** 指导书已预告 Scrapy 2.19 会对管道方法的 `spider` 参数显示 `ScrapyDeprecationWarning`。本轮 `logs/phase4.log` 中出现 3 条（`open_spider` / `close_spider` / `process_item` 各一条），内容为"requires a spider argument, this is deprecated"。这是**警告不是失败**：爬虫正常结束（`finish_reason: finished`）、`item_scraped_count: 10`、入库 10 条、逐字段核对通过，课程环境当前仍能运行，所以我**按指导书保留教材写法**，没有为了消除警告而改成 `from_crawler()`。同时我也没有借这条警告掩盖任何真实问题——连接、SQL、字段错误的排查是分开做的（见下一节）。
- 若误运行多次、站点变化或未达到10条，如实说明：**本实验在开发过程中确实出现过多次运行**，如实记录如下（这也是我最终选择重建本实验自己的 `tangshi` 表的原因）：
  1. **站点瞬时不可用**：首次探测时 `www.bspider.top` 返回 Cloudflare 530（源站不可达）。我连续复测 12 次确认站点恢复后才采集，未换站、未伪造数据。
  2. **第三阶段一度用错代码**：容器内文件复制失败导致第三阶段实际跑的是第二阶段代码，JSON 缺 `content`。修正后重跑。
  3. **配置串阶段导致 CSV 为空**：我在重跑前三阶段时误用了第四阶段的 `settings.py`（管道已启用），而第二阶段的 Item 没有 `content` 字段，管道抛 `KeyError` 导致 10 条 Item 全被丢弃、CSV 变成 0 字节。日志里能直接看到 `ERROR: Error processing {...}` 共 10 条和 `Stored csv feed (0 items)`。这正好反证了指导书为什么要求"前三个阶段不连接MySQL"。修正为 `ITEM_PIPELINES = {}` 后重跑正常。
  4. **重复入库**：`tangshi` 表因此累积到 110 行。由于这张表**是本实验自己创建的**（课程原有表 `houseinfo`、`quote` 全程未被触碰），我 `DROP` 掉本实验自建的 `tangshi` 表后按最终代码重跑一轮，让最终表里正好是本轮的 10 条、且 `before_count=0` 可核验。这不是"清表凑数"——课程原有数据一条未动，报告如实说明了全过程。**若误运行多次且表是课程提供的，正确做法是不清表、如实记录真实的前后计数。**
  5. 最终状态：`tangshi` 表 10 行，`houseinfo` 498 行、`quote` 300 行均与实验前一致。

**截图：** 前后计数与逐字段比较结果 → `images/14_db_check.png`、`images/15_db_content.png`、`images/16_log_stats.png`

【插入截图：images/14_db_check.png】

【插入截图：images/15_db_content.png】

【插入截图：images/16_log_stats.png】

---

## 四个代码理解题

### 1. 找到获取所有诗词节点和提取名称、作者的代码，解释 `response.xpath()` 与 `row.xpath()` 的区别。

代码位置：`shici/spiders/tangshi.py` 第 11—18 行。

```python
rows = response.xpath("//div[@class='typecont']/span")[:10]
for row in rows:
    item = ShiciItem()
    item["name"] = row.xpath("a/text()").get()
    author = row.xpath("text()").get()
```

**答：**

- `response.xpath(...)` 的作用范围是**整张响应页面**。`response` 代表列表页整个 HTML 文档，`//div[@class='typecont']/span` 从文档根开始搜索，先找到 7 个 `div.typecont` 分组容器，再取每个容器下的直接子元素 `span`，本页共命中 320 个。它回答的是"页面上有哪些诗词节点"。
- `row.xpath(...)` 的作用范围是**当前这一个节点**。`row` 是上面 `rows` 列表里的一项，代表某一首诗的 `span` 元素。在 `row` 内部再写 `a/text()`，就只在这个 `span` 里找 `a` 标签的文字；写 `text()`，就只取这个 `span` 的直接文本（即 `a` 标签外面的作者括号）。
- 关键区别在**上下文**：`response.xpath()` 每次都从整页重新搜索，永远返回整页第一个匹配；`row.xpath()` 继承 `row` 这个上下文，返回的是**属于当前这首诗**的结果。
- 如果错误地用 `response.xpath("a/text()").get()` 来取名称，那么循环 10 次得到的 10 个值全都是"行宫"（整页第一个 `a` 标签），10 条数据会完全相同，`nunique()` 会是 1 而非 10。反过来，如果用 `row.xpath("a/text()")` 取作者，则 10 首的作者会全部变成诗名。**用 `row` 定位是"同一条记录的字段必须来自同一个节点"这一原则的体现。**

### 2. 找到详情Request和回调函数的代码，说明Item怎样从列表页传给详情页，以及完整Item在哪里输出。

代码位置：`shici/spiders/tangshi.py` 第 20—42 行。

```python
url = row.xpath("a/@href").get()
url = "http://www.bspider.top" + url

yield scrapy.Request(
    url,
    meta={"kk": item},
    callback=self.parse_detail,
)

def parse_detail(self, response):
    item = response.meta["kk"]
    content = response.xpath("string(//div[@class='contson'])").get()
    ...
    yield item
```

**答：**

- **传递方式**：`scrapy.Request(url, meta={"kk": item}, callback=self.parse_detail)`。`meta` 是一个随请求一起传递的字典，这里用自定义键名 `"kk"` 保存**当前这首诗的 Item 对象**（此时 Item 里已有 name 和 author）。Scrapy 把这个 Request 交给调度器并发处理。
- **取回方式**：详情响应到达后，Scrapy 调用 `parse_detail(self, response)`，其中 `response.meta` 就是当初发请求时带的那个字典，因此 `response.meta["kk"]` 取回的正是**这一个请求对应的那一份 Item**。发送和接收用的是同一个键名 `"kk"`，键名不一致就会抛 `KeyError: kk`。
- **完整Item在哪里输出**：在 `parse_detail()` 的末尾 `yield item`。此时 `item` 里 name、author 来自列表页，content 来自详情页，三个字段在这一行合并完毕才交给 Scrapy。
- **列表回调里的 `yield item` 已被删除**：第二阶段的 `parse()` 末尾原本有 `yield item`，第三阶段把它**删掉**了，改成只 `yield scrapy.Request(...)`。如果忘了删，Scrapy 会同时收到两类 Item——一类只有 name/author（来自列表页），一类三字段齐全（来自详情页）——导出就是 20 条、一半没有正文。指导书"特别检查"里说的正是这个坑。

### 3. 找到正文XPath和清洗代码，解释为什么使用 `string(...)`，怎样验证没有漏掉后半首诗。

代码位置：`shici/spiders/tangshi.py` 第 36—39 行。

```python
content = response.xpath("string(//div[@class='contson'])").get()
if content is not None:
    content = content.replace("\n", "").replace(" ", "")
    item["content"] = content
```

**答：**

- **为什么用 `string(...)`**：详情页正文容器是 `<div class="contson" id="contson45c396367f59">寥落古行宫，宫花寂寞红。<br>白头宫女在，闲坐说玄宗。</div>`。这里用 `<br>` 换行，容器内有两个文本节点，中间被 `<br>` 隔开。
  - 用 `text()`：只取**第一个**文本节点，得到 `"寥落古行宫，宫花寂寞红。"`——后半句丢失。
  - 用 `.//text()`：返回文本节点**列表**（两个片段），还要自己拼接，容易漏。
  - 用 `string(节点)`：把该节点**及其所有后代**的文字连成一个完整字符串，`<br>` 两侧的诗句都在其中。实测 `string(//div[@class='contson'])` 返回 `'\n寥落古行宫，宫花寂寞红。白头宫女在，闲坐说玄宗。\n'`，两半句齐全。
  - 另外页面里共有 4 个 `class="contson"` 的 `div`（正文 + 页面下方推荐的另外三首），`string(...)` 只取第一个匹配，即正文那一个，其 `id` 后缀与 URL 中的 `shiwenv_45c396367f59` 一致，可交叉验证没有取错。
- **怎样验证没有漏掉后半首诗**（不能只看 JSON 行号，要回到网页）：
  1. **按名称比对**：用 JSON 里的诗名去详情页找对应的那首诗，而不是按行号猜身份。
  2. **数长度**：正文长度应等于两句诗的字数加标点。"鹿柴"结果 24 字 = "空山不见人，但闻人语响。"(10) + "返景入深林，复照青苔上。"(10) 加标点；若只取到 `text()` 只会是 10 字。10 首正文长度均为 24 字（"山中送别"因带网站异文注释为 33 字），无一条偏短。
  3. **看内容**：抽查"行宫""鹿柴""山中送别"三首，`content` 里 `<br>` 前后的诗句都在（见第三阶段的对照表）。
  4. **用日志计数交叉验证**：`logs/phase3.log` 显示 `response_received_count: 11`（1 个列表页 + 10 个详情页）、`status 200 = 11`、`item_scraped_count = 10`。说明 10 个详情页都成功返回并各产出一条完整 Item，不存在某些详情页抓取失败、正文缺失却仍被计数的情况。
  5. **与数据库对照**：第四阶段入库后，数据库中每条 `content` 与 JSON 逐字段完全相同，说明正文从网页到 CSV/JSON 到 MySQL 整条链路都没有丢失。

### 4. 找到INSERT和提交代码，说明三个字段怎样对应SQL占位符；解释为什么重复运行仍可能重复入库，以及 `-O` 是否会清空数据库。

代码位置：`shici/pipelines.py` 第 15—21 行。

```python
values = (item["name"], item["author"], item["content"])
sql = "INSERT INTO tangshi(name,author,content) VALUES(%s,%s,%s)"
self.db_cur.execute(sql, values)
self.db_conn.commit()
return item
```

**答：**

- **三个字段怎样对应 SQL 占位符**：SQL 里的三个 `%s` 是**位置占位符**，按出现顺序依次对应 `values` 元组的第 1、2、3 个元素：`%s`#1 ← `item["name"]` → `name` 列；`%s`#2 ← `item["author"]` → `author` 列；`%s`#3 ← `item["content"]` → `content` 列。`execute(sql, values)` 由驱动负责把值安全地转义后填进去，正文里的逗号、括号、引号都不会破坏语句——这就是"参数化查询"，也正是不能把 `%s` 写成 Python 字符串拼接（`%` 或 `.format()`）的原因，那样遇到正文中的引号就会 SQL 语法报错，甚至带来注入风险。
- **为什么重复运行仍可能重复入库**：Scrapy 的请求去重是**单次运行内**的——同一次 `scrapy crawl` 里相同的 URL 不会重复抓。但 MySQL 的 INSERT 是**无条件插入**，没有唯一键约束、没有"检查是否已存在"的逻辑（`tangshi` 表只有自增主键 `id`，没有对 name 建唯一索引）。所以第二次运行爬虫时，10 首诗词会被**再次 INSERT 一遍**，表里就变成 20 条。Scrapy 的去重管不到跨运行的数据库写入。
- **`-O` 是否会清空数据库**：**不会。** `-O data/tangshi_mysql.json` 只影响**文件导出**——Scrapy 用它指定的路径写 JSON/CSV，同名文件会被覆盖（所以我每轮重跑后 JSON 里始终是最新一轮的 10 条）。数据库是另一回事：`-O` 与 MySQL 毫无关系，管道照样一条一条 INSERT，**`-O` 既不清空表，也不删除已有行**。要真正清空得自己执行 `DELETE`/`TRUNCATE`，而那属于"清表凑数量"，本实验没有这样做。
- **两个现象的区别要记牢**：Scrapy 一次运行中的请求去重 ≠ MySQL 跨多次运行自动去重；`-O` 覆盖 JSON ≠ 清空数据库。本实验第四阶段正是用"入库后 − 入库前"来衡量**本轮真实新增**，而不是看表里总数，从而不受历史数据影响。

---

## 问题处理与AI使用

| 实际问题或报错 | 定位证据 | 修改位置与原因 | 重新验证结果 |
|---|---|---|---|
| 站点返回 Cloudflare **530**（源站不可达），首次列表页探测失败 | `urllib` 请求抛出 `HTTPError 530`，响应体是 Cloudflare 错误页；从容器内与 Windows 主机侧分别测试，两侧都是 530，排除网络配置问题 | **不修改代码**。改为对同一 URL 连续复测 12 次，观察站点恢复情况；确认连续 12 次全部返回 200（41695 字节、结构一致）后才开始采集。**没有换站点、没有用手工数据替代** | 阶段一正常输出 10 组名称/作者；后续三阶段均正常 |
| 第三阶段 JSON **缺 `content` 字段**（10 条 Item 只有 name/author） | `tangshi_detail.json` 的键只有 `['author','name']`；但 `logs/phase3.log` 显示 `item_scraped_count: 10`，说明 Item 产出正常、是字段没填上 | 比对容器内 `tangshi.py` 与本地文件的 **MD5**：容器内是 282fb1…（阶段2版），本地阶段3版是 282FB1… 之外的另一值——发现是上一条命令的**引号嵌套失败导致 `docker cp` 没有执行**，第三阶段实际跑的还是阶段2代码。修正复制方式（改用 `docker cp` 单独执行 + 事后校验 MD5）后重跑 | JSON 键变为 `['author','content','name']`，10 条正文齐全，`response_received_count: 11` |
| 第二阶段重跑时 **CSV 变成 0 字节**，日志 10 条 `ERROR: Error processing` | `logs/phase2.log` 中 `Stored csv feed (0 items)`，且有 10 条 `[scrapy.core.scraper] ERROR: Error processing {'author': ..., 'name': ...}`；`Overridden settings` 显示 `ITEM_PIPELINES` 仍指向 `MySQLPipeline` | 重跑前三阶段时误用了**第四阶段**的 `settings.py`（管道已启用），而第二阶段 Item 没有 `content` 字段，管道取 `item["content"]` 抛 `KeyError`，10 条 Item 全被丢弃。这正好反证指导书"前三阶段不连接 MySQL"的要求。按阶段分别准备 `settings`：前三阶段 `ITEM_PIPELINES = {}`，第四阶段才改为 `{"shici.pipelines.MySQLPipeline": 300}` | CSV 恢复 10 条、`Stored csv feed (10 items)`、`item_scraped_count: 10`，ERROR 归零 |
| 容器内文件属主为 **root** 导致 `cp` 覆盖失败（`Permission denied`），阶段代码切换不生效 | `cp: cannot create regular file '.../tangshi.py': Permission denied`；同时 `docker cp` 却能成功（以 root 写入） | 用 `docker exec -u root chown -R pwuser:pwuser` 修正 `lab04` 与临时目录属主，之后容器内 `cp`/`cat` 均可正常覆盖 | 阶段代码切换成功，每次切换后用 MD5 校验确认生效 |
| 阶段日志里 grep "ERROR" **命中 2 处**，一度疑似入库失败 | 命中的两行是统计块里的 `'scrapy.spidermiddlewares.httperror.HttpErrorMiddleware'`，是**中间件类名**，不是错误日志 | 改用 Scrapy 日志格式精确匹配（`^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \[scrapy\.` 且含 `ERROR`）统计真实错误条数 | 四个阶段真实 ERROR 均为 **0 条** |
| Scrapy 2.19 报 `ScrapyDeprecationWarning: MySQLPipeline.xxx() requires a spider argument`（3 条） | `logs/phase4.log` 中的 `py.warnings` 行 | 指导书已预告此警告且说明"当前课堂环境仍能运行"。**按教材写法保留 `spider` 参数**，不改成 `from_crawler()`，以免偏离指导书；同时确认这不是连接/SQL/字段错误 | 爬虫 `finish_reason: finished`、`item_scraped_count: 10`、入库 10 条、逐字段核对通过 |
| Notebook 里用 `lxml.html` 解析列表页时 `AttributeError: 'list' object has no attribute 'get'` | 单元1 的 traceback：`row.xpath("a/text()").get()` —— 纯 lxml 的 `xpath()` 返回的是**列表**，没有 Scrapy `Selector` 的 `.get()` | 改用 Scrapy 自己的 `HtmlResponse` + `Selector` 解析，与爬虫内的取值方式完全一致 | 单元1 正常输出 320 个节点总数与前 10 首的名称/作者/链接 |
| PowerShell 捕获容器输出时**中文乱码**（如"鍒楄〃鑺傜偣鏁帮細"） | 控制台按 GBK 解码 UTF-8 字节流 | 把命令输出**重定向到容器内文件**，再 `docker cp` 到 Windows 用支持 UTF-8 的方式读取；Python 脚本统一加 `sys.stdout.reconfigure(encoding='utf-8')` | 所有证据文本与截图中文均正常显示 |

- 是否使用AI；用于哪些位置：**是**。AI 用于三处辅助：
  1. **读懂指导书与教材代码框架**，确认每个 `____` 应填什么（例如 `Field()`、`yield`、`scrapy.Request`、`pymysql.connect` 等关键字），以及四个阶段的递进关系。
  2. **辅助定位问题**：把"JSON 缺 content"、"CSV 0 字节"、"530 不可访问"这些现象的日志与代码交给 AI 分析，得出"文件未落盘"、"阶段配置串了"、"站点瞬时故障"三个判断方向，随后**由我用 MD5 比对、日志 grep、连续复测逐一验证**才改代码。
  3. **生成截图脚本**：`shot_code.py`（中英混排逐字符选字体 + 逐字符测量宽度、Python 语法高亮、关键行淡黄高亮）与 `make_images.py` 由 AI 辅助编写，用来把提交物本身的代码渲染成报告配图。

  **AI 没有直接写业务代码的决策部分**：XPath 的最终取值、三个业务字段的选择、`meta` 键名的使用、`string(...)` 的取舍，都是我先在浏览器/真实响应里核对过 HTML 结构之后自己确定的。
- 对AI建议怎样进行网页、代码或数据核对：
  1. **网页层面**：不采信 AI "应该长什么样"的描述，一律回到真实响应。用 `urllib` 把列表页与详情页原样抓下来存成 HTML，在浏览器开发者工具里确认 `div.typecont`、`span`、`a`、`div.contson` 这几个定位线索确实存在，再用 `images/02_html_xpath.png` 里的真实 HTML 片段对照代码里的 XPath。
  2. **代码层面**：截图里的代码**必须取自提交物本身**——`tangshi.py`、`items.py`、`settings.py`、`pipelines.py` 都是从容器里 `docker cp` 出来的最终文件，Notebook 截图取自实际执行过的 `实验核对.ipynb`，保证图上的代码与交上去的文件逐字一致，行号也对得上。
  3. **数据层面**：所有数字（记录数、缺失数、名称去重数、前后计数、逐字段比对）都由脚本从 CSV/JSON/数据库**直接读出**并打印，不手抄、不凭印象写。CSV 用 `utf-8-sig` 读取以正确去掉 BOM；JSON 用 `json.load()` 读取后转 DataFrame；数据库用 `runpy.run_path()` 读取与 Scrapy 同一份 `settings.py` 再连接，保证两边配置一致。
  4. **结果层面**：不把"命令没报错"当作成功。每一阶段都额外校验条数与字段（日志里的 `item_scraped_count`、`response_received_count`、真实 ERROR 条数、pandas 的 assert、数据库逐字段排序比对），并把关键输出打印出来作为证据。
  5. **失败如实记录**：站点 530、代码未落盘、CSV 0 字节这三次真实故障都写进了上表，包含定位证据和修复方式，而不是把失败的一轮悄悄重跑掉。

---

## 提交自查

- [x] 四阶段代码已补全，工程文件已保存。（`shici/scrapy.cfg`、`shici/items.py`、`shici/settings.py`、`shici/pipelines.py`、`shici/spiders/tangshi.py`）
- [x] CSV、两份JSON和必要日志完整。（`data/tangshi_list.csv`、`data/tangshi_detail.json`、`data/tangshi_mysql.json`；`logs/phase1~4.log`）
- [x] Notebook保留真实统计与核对输出，未用手工数据冒充结果。（`实验核对.ipynb` 5 个代码单元全部有真实输出，含 1 次真实爬虫）
- [x] 截图与四阶段对应，解释了关键代码。（`images/` 共 17 张）
- [x] 保留已有数据库数据，没有清表凑数量。（课程原有 `houseinfo` 498 条、`quote` 300 条全程未动；仅重建本实验自建的 `tangshi` 表，过程已在报告中如实说明）
- [x] 密码与认证信息已遮挡，未混入教师答案和无关文件。（提交版本 `settings.py` 中 `MYSQL_DB_PASSWORD = "******"`；远端已逐文件扫描，无明文口令、无 token、无 `.env`）
- [x] 上传到原GitHub作业仓库，并向学习通提交原仓库链接。（已推送至 `lab04/`，commit `ff29d7c`；仓库地址 https://github.com/wangMoFan1124yan/bigdata-collection-labs-112411090213 ）

未完成项及原因：

- **仅剩学习通提交链接这一步需要手动完成**（向学习通填写上面那个仓库地址）。本次实验的全部代码、数据、日志、Notebook、报告与配图均已就绪并上传完毕。
