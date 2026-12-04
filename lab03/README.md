> ## ⚠️ 2026-12 更新：QQ邮箱改版了，采集方式已换
>
> QQ邮箱现在跳转到**微信版**（`wx.mail.qq.com`），是 React 单页应用。
> 本项目改为直接调它前端的 **JSON 接口**取数据，不再依赖 CSS 类名。
>
> **接口全是 POST + form-urlencoded，参数必须和前端完全一致**
> （下面是实测抓前端真实请求得到的，2026-12）：
>
> | 接口 | 请求参数 |
> |---|---|
> | `POST /list/folderlist` | `sid` `language` |
> | `POST /list/maillist` | `sid` `language` `dir` `dirid` `func=1` `sort_type=1` `sort_direction=1` `page_now` `page_size` `enable_topmail=true` |
> | `POST /read/readmail` | `sid` `language` `mailid` `func=1` |
>
> 响应结构：`head.ret == 0` 表示成功；文件夹在 `body.list.sys_list[]`
> （**ID 字段叫 `dirid`**，不是 `id`）；邮件数组在 `body.list[]`，
> 每条有 `emailid` / `subject` / `senders.item[0].email` / `.nick` /
> `totime`（**Unix 时间戳**，要自己转）；正文在 `body.item.info.maildigest`。
>
> **另一个坑**：登录成功后 URL 立刻变成 `/home/index?sid=…`，
> 但前端还要几秒才渲染出列表。**登录后必须等列表渲染完再做体检**，
> 否则所有选择器都是 0，会被误判成"改版了"。
>
> 请求在**页面上下文**里用 `fetch` 发出，浏览器自动带登录 Cookie。

# 实验三：QQ邮箱采集（Playwright版）— 操作说明

本目录是课程实验三的工作区。已经完成的准备工作和接下来要做什么，都写在下面。

---

## 一、环境已经就绪（不用重装）

| 项目 | 状态 | 位置 / 版本 |
|---|---|---|
| 课程容器 | ✅ 运行中 healthy | `smartpark-student-course-workspace-1` |
| 可视化显示服务 | ✅ 运行中 healthy | `course-pwvisual-31bd36f880a4-display`，`127.0.0.1:16080` |
| Playwright | ✅ 1.62.0 | 容器内 |
| Chromium | ✅ Chrome for Testing 151.0.7922.34 | `/ms-playwright/chromium-1234/chrome-linux64/chrome` |
| pandas | ✅ 3.0.5 | 容器内 |
| JupyterLab | ✅ | <http://127.0.0.1:8888/lab>（token: `bigdata-course`） |
| 浏览器画面（noVNC） | ✅ | <http://127.0.0.1:16080/vnc.html> |
| `L07_L08_visual` 辅助目录 | ✅ 已安装 | `workspace/L07_L08_visual/` |

可视化增量包用**离线镜像**安装完成，`playwright-visual-amd64.tar` 的 SHA-256
与 `image-manifest.json` 完全一致，原课程容器没有被替换。

> 如果 Docker 重启过，双击
> `大数据采集与处理-学生实验环境\L07_L08_Playwright_Visual_Addon\start-course-visual.bat`
> 重新拉起显示服务即可，不要删容器、卷或重装 Docker。

---

## 二、文件清单

| 文件 | 作用 |
|---|---|
| `qqmail_lab03_playwright.ipynb` | **主交付物**。四阶段全部代码已补全，按单元顺序跑（报告截图来源） |
| `run_lab03.py` | **一键跑完整流程**：开浏览器→扫码登录→爬列表→爬正文。答辩演示用 |
| `preflight_check.py` | **跑之前先自检**：显示服务/浏览器/网络/二维码，30秒出结果 |
| `make_public_csv.py` | 生成脱敏CSV到 `data/`，原始数据留在 `private_data/` |
| `data/` | 三份脱敏CSV（`*_public.csv`）放这里 |
| `images/` | 脱敏截图放这里 |
| `private_data/` | **本地私有**：原始CSV、附件。已被 `.gitignore` 排除，不要上传 |
| `真实验收操作手册.md` | 一步步操作手册（每步都有"该看到什么输出"） |
| `如何查看阶段4结果.md` | 打开 CSV 的三种方式 + 答辩话术 |
| `答辩准备-逐题指导.md` | 老师四道阅读题的逐题答案与代码位置 |
| `实验报告-Playwright版.md` | 实验报告模板，按实测结果填写 |
| `实验指导书-Playwright版.md` | 原始指导书（留档对照） |

### 最快跑法（答辩演示用）

在 JupyterLab 的 **Terminal 1** 里：

```bash
cd /workspace/lab03
python run_lab03.py        # 自动开浏览器 → 扫码登录 → 爬列表 → 爬正文
python make_public_csv.py  # 生成脱敏副本（提交用）
```

**唯一需要你动手的**是在 noVNC 窗口里用手机 QQ邮箱 App 扫码，其余全自动。
详见 `真实验收操作手册.md` 开头的「【最快路径】一键跑完整流程」。

---

## 三、跑法（重要）

### 3.0 第一步：先自检，别直接扫码

在**容器终端**里跑一次（不是 JupyterLab）：

```bash
cd /workspace/lab03
python preflight_check.py
```

它会依次检查四件事并打印 PASS/FAIL：

| 检查项 | 通过意味着 |
|---|---|
| `course_visual.prepare()` | 可视化显示服务已就绪，DISPLAY 拿到了 |
| `Xauthority` 文件存在 | 浏览器能连上显示服务（否则 noVNC 里是黑屏） |
| chromium 有头启动 | Playwright 能把浏览器窗口画到 noVNC 画面里 |
| HTTP 200 + 标题正确 | 容器能访问 mail.qq.com |
| 二维码已加载 | 登录页能渲染出可扫的码 |

**全部 PASS 再去扫码**，否则你可能扫码扫了 10 分钟才发现是黑屏或断网。
（已实测：4 项全过，登录页二维码来自 `xui.ptlogin2.qq.com` 的 iframe。）

### 3.1 打开两个窗口

1. **JupyterLab**：<http://127.0.0.1:8888/lab>（token `bigdata-course`）→ 左侧文件树进入 `workspace/lab03/` → 打开 `qqmail_lab03_playwright.ipynb`
2. **浏览器画面**：<http://127.0.0.1:16080/vnc.html> — 扫码登录要用它

> 这两个窗口是**分工**的：Notebook 在 JupyterLab 里跑，浏览器窗口画在 noVNC 里。
> 你在 noVNC 里扫码，代码在 JupyterLab 里跑，两边不要搞混。

### 3.2 一定要在网页上建 Notebook？

不用。**直接用已经生成好的 `qqmail_lab03_playwright.ipynb`** 即可，它就在
`workspace/lab03/` 下，在 JupyterLab 里双击打开就能跑。

### 3.3 单元顺序

单元 0 → 1 → 2 → **诊断** → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11 → 12
（13 选做，14 收尾）

**单元0 和单元2 之间要人工介入**：单元2会打印"请在浏览器画面中扫码"，
你拿手机扫 noVNC 窗口里的二维码。扫完程序会自己往下走。

> 单元2 找不到"收件箱"时会先打印`已定位"收件箱"，容器 = xxx`，
> 告诉你用的是哪个候选；一个都没命中就打印`暂未找到"收件箱"，进入等待模式`，
> 这时扫码后会自动继续 —— 不会因为类名改版就白等10分钟。

### 3.4 关键一步：单元0 的选择器诊断

登录后、跑单元3之前，**先跑单元0末尾的 `await diagnose_selectors()`**。

它会打印：

- 每个候选选择器的命中数量
- 页面里真正带 `data-mailid` 的元素及其 class → 这就是 `ROW_CSS` 的正确值
- 列表首行的完整 HTML 和内部 class 清单 → 用来核对 `SUBJECT_CSS` / `TIME_CSS`
- 悬停发件人后账号卡片里出现的字段 → 用来核对 `EMAIL_CSS`
- 各滚动容器的 `scrollTop/clientHeight/scrollHeight` 实测值

**照着它打印的结果改单元3的常量。** 指导书里留白的选择器就是靠这一步确定的。
如果所有候选命中数都是 0，说明页面结构和预期不同 —— 把它打印的内容发出来，
或者直接在开发者工具里找到正确类名填进去。

---

## 四、四阶段对应关系

| 阶段 | 课时 | Notebook单元 | 产出（本地 private_data/） |
|---|---|---|---|
| 一 扫码登录 | 1—2 | 1—2 + 诊断 | — |
| 二 采集10封 | 3—4 | 3—6 | `mail_basic.csv` |
| 三 滚动去重 | 5—6 | 7—9 | `mail_pages.csv` |
| 四 详情正文 | 7—8 | 10—12 | `mail_details.csv` |
| 选做 附件 | — | 13 | `mail_attachments_trial.csv` + `attachments/` |

---

## 五、提交前必做

### 5.1 生成脱敏CSV

```bash
# 在容器内 /workspace/lab03 下执行
python make_public_csv.py
```

会生成 `data/mail_basic_public.csv`、`data/mail_pages_public.csv`、
`data/mail_details_public.csv`。原始CSV**留在 `private_data/` 不上传**。

脱敏规则：
- 发件人 → 首字保留，其余 `*`
- 邮箱 → 首字 + `*` + 原域名
- 主题 → `[脱敏主题NNN字]前6字***`
- 正文 → 只保留字符数/行数/汉字数/字母数/数字数，不留一个字
- 邮件ID → 换成稳定的短哈希，三份CSV之间仍可对应

### 5.2 截图脱敏

放到 `images/`，**打码**：
- 收件箱列表里的发件人、主题、正文
- 详情页正文
- 浏览器地址栏（可能带token）
- noVNC 的连接密码

建议命名：`01_login.png` `02_inbox.png` `03_diagnose.png` `04_basic_csv.png`
`05_batches.png` `06_dedup.png` `07_detail_trial.png` `08_detail_final.png`

### 5.3 检查Notebook输出

Notebook里如果有输出单元格，确认输出里没有真实邮箱、真实主题、正文。
不确定的就把该单元的输出清掉。

### 5.4 确认没上传敏感文件

`.gitignore` 已经排除了：

```
private_data/  attachments/  attachments_playwright/  .env  config.ini
.auth/  playwright/.auth/  auth.json  state.json  *storage_state*.json
user-data/  __pycache__/  .ipynb_checkpoints/  *.crdownload
```

上传前再 `git status` 看一遍，确认 `private_data/` 和 `attachments/` 没进暂存区。

### 5.5 提交

```bash
cd D:\BigDataCourse\github-work\repo2
# 把 lab03/ 放进去（private_data/ 和 attachments/ 不要放）
git add lab03
git commit -m "Complete Lab 3 - QQ Mail collection (Playwright)"
git push
```

学习通提交**原仓库链接**：`https://github.com/wangMoFan1124yan/bigdata-collection-labs-112411090213`

---

## 六、下课收尾

1. 先保存 Notebook
2. 跑单元14（关闭浏览器）
3. 双击 `stop-course-visual.bat`
4. 下次课按顺序执行已补全的单元（不用从头重来）

---

## 七、常见问题

| 现象 | 原因 | 怎么办 |
|---|---|---|
| 单元2等10分钟超时 | `inbox` 选择器没命中 | 跑单元0诊断，看左侧菜单真实类名 |
| 诊断里全是 `--` 命中0 | QQ邮箱改版了 | 开发者工具里找新类名，改单元3的常量 |
| `没有取得有效邮件ID` | `ROW_CSS` 没命中 | 诊断的 B 段会直接打印正确的 class |
| 采集数不到10 | 有广告行被跳过（正常） | 打印里会显示跳过了几条 |
| 悬停拿不到邮箱 | 卡片选择器不对 | 诊断的 D 段会列出卡片字段 |
| 滚动后一直等超时 | 列表到末尾 | 日志会打印"已到列表末尾"，属于正常停止 |
| 进了详情就卡住，后面全是超时 | "返回"点到了隐藏的同名节点 | `back_to_list()` 已只点可见的"返回"；若仍卡住，跑诊断看详情页真实返回控件类名，补进 `BACK_SELECTORS` |
| 单元10 报"正文容器找不到" | `BODY_CSS` 不对 | 诊断里"详情正文"那组看哪个命中，改单元10的 `BODY_CSS` |

---

## 八、代码逻辑已经过模拟验证

四个阶段的代码都用自建的 **mock DOM**（复刻 QQ 邮箱的虚拟列表：只渲染一屏、
滚动换窗口、悬停出邮箱卡片、点主题进详情页）跑通过一遍，不用等真邮箱也能确认
逻辑正确：

| 检查项 | 结果 |
|---|---|
| 单元5 采集10封 | 10 条，含发件人/邮箱/主题/时间 |
| 单元7/8 滚动3批 | 49 条，唯一ID 49，重复ID **0** |
| 单元9 重放去重 | 新增 **0**，CSV 内容未变 |
| 单元11 试采3封正文 | 3 条，正文长度均 > 10 字 |
| 单元12 正式采3批正文 | 49 条，重复ID **0**，正文非空 |
| 单元13 附件 | 3 条（mock 无附件卡，返回空串，符合预期） |
| Notebook 语法/API 校验 | 18 个代码单元全部通过，**0 错误** |
| `run_lab03.py` 一键脚本 | mock 页跑通：列表 12 条/唯一ID 12/重复 0；正文 3 条全部有可见文字 |
| `make_public_csv.py` 脱敏 | 3 份 public CSV 生成成功；敏感值扫描 **0 泄漏** |

模拟测试暴露并修掉了这些真实问题（照抄指导书会踩）：

1. `wait_for(state="hidden")` 等滚动结束 → 滚动容器始终可见，必然超时。
   改成采样 `scrollTop`，连续两次相同即视为滚动停止。
2. `scroll_into_view_if_needed()` 触发整表重绘 → 行节点失效。
   改成自己算目标 `scrollTop` 直接赋值。
3. 虚拟列表异步重绘：设完 `scrollTop` 立刻读ID会读到旧节点。
   加了"等ID列表真的变了"的判断。
4. 详情页里列表是隐藏的 → `get_box().wait_for()` 超时。
   改成 `state="attached"`，并单独等可见元素。
5. **"返回"按钮有隐藏的同名干扰项** → `.first` 点中隐藏节点，
   页面不切回列表，后续全部超时。改成只点可见的"返回"，
   并用"列表行重新可见"作为成功判据。

> 模拟测试文件不随作业提交，放在课程环境的 `workspace/_dev_lab03/` 里，
> 想复跑可以看那里的 `_mock_test.py`。
