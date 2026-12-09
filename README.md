# dispatch · 分级调度

一个 Claude Code 插件：先判断任务有多复杂，再决定走多重的流程。小事直接做，大事才请出提问、规格文档和子 agent。

与技术栈无关。项目特有的内容（构建和验证命令）由 `/dispatch:setup` 写进各项目自己的 CLAUDE.md，不放在插件里。

## 五个级别

| 级别 | 什么样的任务 | 流程 |
|---|---|---|
| L0 直做 | 一句话能说清的改动 | 直接改，跑最小验证 |
| L1 快修 | 位置明确的 bug 或小功能，不超过 3 个文件 | 三行意图 → 修 bug 先写复现测试 → 改 → 验证 |
| L2 标准 | 跨模块、需求有歧义、新依赖，或碰到公共接口、数据模型、并发、删除 | scout（按需）→ 最多一轮提问 → Plan 模式 → 测试先行 → 验证 → reviewer 审一次 |
| L3 特性 | 一个会话做不完；改公共接口、持久化格式；新增完整能力 | grill-me → OpenSpec 提案 → spec-checker 查缺口 → 生成 HTML 审阅页 → 你审阅 → 分任务组执行，每组审一次并在 tasks.md 记进度 → Opus 终审 → 归档 |
| L4 史诗 | 新子系统或大改造 | 先定架构决策 → 拆成多个 L3；在 Orca 里，相互独立的子 L3 派给 worker 并行做 |

- 级别按**风险最高的那个信号**定，不按平均值。
- L1 起，回复第一行会写判定和依据，例如 `〔L2 · 新增依赖 + 跨两个模块〕`。L0 和非开发类请求（问答、调研、写文档、脑暴）不写判定行。
- 要脑暴时说「脑暴一下……」或执行 `/dispatch:brainstorm`：先框定问题，发散 8–12 个不同角度的想法，归成 3–4 个方向对比价值、成本和风险，再收敛到 1–2 个推荐方向；要落地就转入对应级别的流程，要留存就写成笔记或 HTML 文档。
- L0–L2 判定后直接执行；L3 以上先征得你同意。
- 执行中发现任务变大或变小，会升级或降级，并说明原因。完整规则见 [`router/ROUTER.md`](router/ROUTER.md)；L3、L4 的细则在 [`skills/l3-flow/SKILL.md`](skills/l3-flow/SKILL.md)，定为 L3 以上、你同意开工时才加载。

**手动指定级别**：在消息里任意位置写 `#L0`–`#L4`，例如 `#L1 修一下分页越界`。你指定的级别是下限：不会降到它以下；执行中出现升级信号时，会先停下说明原因和建议级别，你回复 `#L3` 这样的标记确认后才升级，判定行写成 `〔L1→L3 · 用户确认〕`。

## 模型与子 agent

设计目标是省 token：只有在能节省主会话上下文、或需要独立判断时，才派子 agent。

| 角色 | 模型 | 什么时候用 |
|---|---|---|
| 主会话 | 由你的设置决定 | 所有任务 |
| `dispatch:scout` | Haiku（固定为 `claude-haiku-5-5`），只读，不加载 CLAUDE.md | 要读 5 个以上文件，或进入不熟悉的区域 |
| `dispatch:reviewer` | Sonnet；L3 终审时指定为 Opus | L2 验证通过后一次；L3 每个任务组一次、交付前终审一次。只看改动差异，只报正确性问题和遗漏的需求 |
| `dispatch:spec-checker` | Sonnet，只读 | L3 规格交给你之前一次：站在将来实现者的角度读规格，列出开工前还得问的问题 |
| `dispatch:builder` | Sonnet | 规格明确的机械性任务组，或 L4 的并行分支 |
| Orca worker（可选） | 跟主会话相同，除非你点名 | 只在 Orca 里：L4 相互独立的子 L3、L3 里文件不重叠的任务组，各占一个 worktree 并行做；L3 规格批准后的执行也交给一个 worker。见下面「Orca 编排」 |
| 验证 | 不用模型 | `dispatch-verify` 脚本 |

Sonnet、Opus 写的是别名（`sonnet`、`opus`），跟随 Claude Code 当前对应的版本，模型升级后不用改插件。

`dispatch-verify <命令>` 执行验证命令，把完整日志写入临时文件，只回显退出码、报错行和末尾几行。构建和测试的长输出不进入上下文。命令里要用 `&&`、管道或重定向时，把整条命令放进一对引号。

各模型方案的相对消耗（2026 年 9 月按当时的模型和 API 价格估算，之后模型已经更新，没有重算；只用来比较高低）：

| 主会话 | 子 agent | 相对消耗 |
|---|---|---|
| Fable 5.1 xhigh | 全部继承主模型 | 100% |
| Opus 5 xhigh | 本插件的编制 | 约 28% |
| Opus 5 medium | 本插件的编制，builder 常用 | 约 23% |
| Sonnet 5 | 本插件的编制 | 约 12% |

### 建议的全局设置（可选，插件不会替你改）

- 主会话模型和 thinking 强度是最大的消耗来源，用 `/model` 和 `/effort` 调整。Pro 订阅的官方默认模型是 Sonnet。
- 主会话用 Sonnet 时，L3 规划前可以切到 `/model opusplan`：规划用 Opus，执行用 Sonnet。
- 在 `~/.claude/settings.json` 的 `env` 里加 `"CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"`。Claude Code 内置的 Explore、Plan 等 agent 默认继承主模型，加了这一条，即使主会话用 Opus 或 Fable，它们也不会跟着变贵。本插件的 agent 在各自文件里写明了模型，优先级更高，不受影响。
- 不要同时启用另一套"每个任务都强制走流程"的插件（例如 superpowers）。两套路由规则同时运行会互相冲突，也会重复占用上下文。

## 安装

**本机开发用（改动立即生效）**：把仓库软链到 skills 目录，然后在会话里执行 `/reload-plugins`。

```bash
ln -s ~/workbench/claude-dispatch ~/.claude/skills/dispatch
```

**其他机器**：通过插件市场安装。完整步骤（个人配置、项目启用、检查、更新）见 [dispatch 接入指南](https://lhanman.github.io/p/dispatch-setup/)。

```bash
claude plugin marketplace add git@github.com:Lhanman/claude-dispatch.git   # 或其他仓库地址、本地路径
claude plugin install dispatch@claude-dispatch
```

两种方式只能选一种，否则同一个插件会加载两次。

## 在一个项目里启用

在项目目录下执行 `/dispatch:setup`。它会：

1. 探测项目的构建方式，拟出 L0–L3 各级的验证命令，给你确认；
2. 把「dispatch 验证矩阵」写进项目的 CLAUDE.md；
3. 检查项目是不是 git 仓库（reviewer 要看改动差异，L4 并行要用 worktree）；
4. 检查 OpenSpec 是否就绪（L3 以上用到）。没有的话，L3 会退回到把方案写进 `docs/plans/`。

不执行 setup 也能用：路由规则会从构建文件推断验证命令。

## 个人知识库（可选）

可以把一个按目录组织的 Markdown 笔记库（例如 Obsidian 库）接进工作流：动手前先查已有的方案和踩坑记录，做完后把值得保留的内容沉淀回去。插件直接读写文件，不需要 Obsidian 在运行，也不经过 MCP。

**配置**：写在本机的 `~/.claude/dispatch/config` 里，不放在插件中。`/dispatch:setup` 会问你要不要配置。

```ini
kb_dir=~/notes            # 知识库目录
kb_exclude=copilot,assets # 不参与检索的顶层目录（可选）
```

每个项目在各自的 CLAUDE.md 里写明自己对应的子目录，由 setup 写入：`## dispatch 知识库` 下面一行 `目录：<子目录>/`。

**查**：L2 以上开工前执行。为了少占上下文，分三步逐层打开：

```bash
dispatch-kb search 导出 内存 -d 订单系统   # 每篇笔记一行：路径 │ 类型 │ 日期 │ 摘要
dispatch-kb outline 订单系统/订单导出改为分批流式写出.md  # 摘要 + 带行号的标题大纲
# 然后只读需要的那一节
```

检索的规则：

- 同一个概念的几种说法用 `|` 连成一个词，例如 `报错|故障|异常`，任一说法命中都算；
- 只列命中词数最多、分数不低于第一名 1/4 的结果；长笔记按篇幅打折，不因篇幅长而靠前；
- 同一篇的多个版本（简版、修订版、v2、终版……）只显示最新的一篇并注明「另有 N 个版本」，加 `--all` 查看全部。

另有 `dispatch-kb dirs`（顶层目录和笔记数）和 `dispatch-kb list [子目录]`。

**写**：L3 归档后，或 L2 得出值得保留的方案、决策、根因时，会提议执行 `/dispatch:note`。写入前一定先给你看路径和要点，你确认后才写。笔记格式固定，方便检索：

- frontmatter 包含 `title`、`type`（方案 / 决策 / 踩坑 / 指南）、`project`、一句话 `summary`、`tags`、`created`、`updated` 和 `source: dispatch`；
- 正文第一节是「结论」，其余小节按类型固定；
- 每篇不超过 150 行，超出就拆；代码只写 `路径:行号`，不贴大段代码。

没有配置知识库时，这部分规则不会注入会话，不占上下文。

### 个人笔记库（可选，与知识库分开）

同一套机制也能用来记跟人有关的事——经历、习惯、计划、学习、复盘。它和上面那个知识库是**两个互不检索的库**，分开配置，这样工程检索里不会混进生活笔记：

```ini
personal_dir=~/notes-personal   # 个人笔记库目录（按主题分二级目录）
```

配置后会话里会多一段个人区的规则：用户问起他自己的事时先 `dispatch-kb search <关键词> --personal`，说「记一下」时按 `dispatch:note` 写入。类型是 `记录` / `计划` / `学习` / `复盘`，frontmatter 里用 `topic` 代替 `project`。

所有 `dispatch-kb` 子命令都接受 `--personal`（另有 `dispatch-kb personal-path`），其余用法和上面一致。个人库不参与文档站同步——`dispatch-pages kb-sync` 只读 `kb_dir`，所以个人库的目录即使写进 `kb_public` 也不会被发布。

不配置 `personal_dir` 时，这段规则不注入会话，不占上下文。

## 文档模板

`dispatch:doc` 让所有项目写出来的交付文档长一个样。覆盖产品全链路的 16 类文档：产品调研、访谈纪要、需求理解、PRD、埋点调研、交互说明、技术方案、Diff 变更文档、测试报告、发布说明、使用手册、运营方案、推广方案、定价方案、销售手册、数据复盘。

- **固定骨架**：一句话结论 → 文档卡（阶段、负责人、读者、状态、更新日期、上下游）→ 一张手绘图 → 正文 3–4 节（小标题写成结论句）→ 风险与待决 → 下一步（谁、何时、做什么）。
- **默认出 HTML**：复制 `skills/doc/kit.html` 改内容。版式是「一页纸」，画风是手账彩铅，图用 rough.js 手绘，图里的字用站酷快乐体，带 16 种现成图的画法。
- **也能出 Markdown**：`skills/doc/templates/` 下每类一份，〔方括号〕是待填内容。

路由里只有一句话提到它，正文在写文档时才加载。完整样例见 https://lhanman.github.io/p/doc-templates/ 。

## 文档站（可选）

把生成的 HTML 文档（包括 Artifact 页面）发布到一个静态站点，例如 GitHub Pages，积累成一套可以浏览、搜索的文档库。站点首页按 `catalog.json` 和 `kb.json` 自动生成，支持搜索、按类别和标签筛选。

**配置**：写在 `~/.claude/dispatch/config`。

```ini
pages_repo=~/sites/me.github.io   # 站点仓库的本地目录（需要配置好 git 远程地址）
pages_url=https://me.github.io    # 站点网址
pages_title=我的文档               # 目录页标题
pages_deny=公司名,内部项目名         # 发布前拦截的敏感词
pages_docs_dir=文档                # 文档根目录（可选，默认「文档」）
pages_misc=其他                    # 没有项目时放的目录（可选，默认「其他」）
orca_artifacts=off                # 在 Orca 里也不发 Orca 产物（可选，默认发）
```

**发布**：

```bash
dispatch-pages publish page.html --slug my-page --desc "一句话摘要" --tags 标签1,标签2 --project 项目
```

脚本会依次：做敏感检查 → 补全 HTML 外壳（Artifact 页面没有 `<head>`）→ 写入 `文档/<项目>/<标题>.html` → 更新 `catalog.json`、目录页和仓库 README → 提交并推送。

文件按项目分目录、用中文标题命名，在本地也能一眼找到；不属于任何项目的放在 `文档/其他/`。slug 是每篇文档不变的英文标识，同一个 slug 再次发布就是更新；标题或项目变了，文件会跟着改名或换目录。

**网址用英文**：线上网址一律是 `<站点>/p/<slug>/`，不会出现中文路径。脚本会在站点仓库里生成 `.github/workflows/pages.yml` 和 `.github/build-site.py`，推送后由 GitHub Actions 按 `catalog.json` 把中文路径的文档复制成 `p/<slug>/index.html` 再上线。第一次使用前，要在站点仓库的 Settings → Pages → Source 选择 **GitHub Actions**。

**敏感检查**：本机绝对路径、邮箱、疑似密钥、`pages_deny` 里的词，以及用到 Artifact 专属能力（`claude.use`）的页面，命中就不发布，退出码 3。确认无妨后用 `--allow 词,词` 放行。私有 Artifact 链接只提醒，不拦截。

**触发**：发布 Artifact 页面后，PostToolUse hook 会提示主会话执行上面的命令，并带上文件路径和 slug；已经发布过的页面会提示按更新处理。

其他命令：`dispatch-pages list`、`search <词>`、`check <文件>`、`remove <slug>`、`rebuild`。

> GitHub Pages 站点是公开的，即使仓库是私有的也一样。发布之前，靠敏感检查把关。

## 知识库中心（可选）

配置了知识库和文档站之后，还可以把知识库里**指定目录**的笔记同步到同一个站点，和 HTML 文档共用一个首页，并生成一张知识图谱。默认什么都不同步，必须显式列出允许公开的顶层目录：

```ini
kb_public=个人项目,技术笔记   # 只有这些顶层目录里的笔记会上站；没有这一行就不同步
```

```bash
dispatch-pages kb-sync --dry-run   # 先看会同步哪些、哪些被拦下
dispatch-pages kb-sync             # 全量同步：写入、更新、下线，然后提交推送
```

公开范围是多重把关的，顺序是：

1. **目录白名单**。白名单外的目录根本不会被读取，也没有任何放行开关——公司内容因此在结构上就不可能上站。
2. **单篇退出**。笔记 frontmatter 写 `publish: false` 就不同步（已经上线的会在下次同步时下线）。
3. **敏感检查**。笔记原文和渲染出来的 HTML 各查一遍本机路径、邮箱、疑似密钥和 `pages_deny` 里的词，命中就整篇跳过，报告里列出篇名和命中的词。`kb-sync` 不支持 `--allow`，也不会为了上传而替换敏感词。
4. **链接不泄露**。指向未公开笔记的 `[[链接]]` 整体换成「（未公开）」，连别名都不保留；未公开笔记的标题、标签不会出现在首页、搜索和图谱里。
5. **本地图片不上传**。图片内容无法检查，页面上显示「（图片未公开）」，同步报告里列出是哪几篇。

每次同步都是全量的：笔记改名、删除、改成不公开，下一次同步会自动下线。笔记的网址是 `<站点>/kb/<slug>/`：slug 取 frontmatter 里的 `slug`，没有就沿用上次的（改名也不换网址），再没有就按标题的英文部分或内容哈希生成。

缺 frontmatter 的老笔记不会被改写：标题取一级标题或文件名，摘要取第一段，项目取二级目录名。

**知识图谱**在 `<站点>/graph/`：笔记之间的 `[[链接]]` 连实线，共同标签和所属项目通过标签节点、项目节点连虚线。没有 JavaScript 时，页面会退回到按项目和标签分组的列表。

`/dispatch:note` 写完一篇笔记后，如果它在白名单目录里，会自动执行一次同步。

> **下线只是从当前版本移除。**站点仓库是公开的 git 仓库，曾经公开过的内容在历史提交里仍然翻得到；真要彻底抹掉得重写历史再强推。所以把一个目录加进 `kb_public` 之前，先确认里面的每一篇都可以公开。

## Orca 编排（可选）

在 Orca 里使用时，dispatch 会多出一层并行能力：把相互独立的工作派给 Orca worker。每个 worker 是一个完整的会话，有自己的 git worktree，做完由 Orca 把结果送回主会话。不在 Orca 里时，这部分规则不注入，流程和原来一样。

**不用配置**。hook 看到 Orca 的环境变量（`ORCA_CLI_COMMAND` 等）就追加 `router/ORCA.md`；想关掉，在环境里设 `DISPATCH_ORCA=off`（编排规则和下面的产物出口一起关）。Orca 命令本身由 Orca 自带的 `orchestration` skill 负责，dispatch 只规定什么时候派、派之前和收回来之后要做什么。

**两种并行手段怎么分工**：

| | 进程内子 agent（scout、reviewer、spec-checker、builder） | Orca worker |
|---|---|---|
| 是什么 | 主会话里的一次调用，当轮返回 | 独立会话，独立 worktree，异步汇报 |
| 适合 | 只读检索、规格检查、审查、机械性的小任务组 | 要写不少代码、彼此独立、值得各占一个分支的工作 |
| 代价 | 一次调用的 token | 十几秒启动 + 一份完整上下文 + 一次合并 |
| 什么时候用 | L2 以上按流程用 | L4 的独立子 L3；L3 里文件不重叠的任务组；L3 规格批准后的执行；你点名要另一种 agent（如 Codex）时 |

**流程**（细则在 `dispatch:parallel`）：

1. 先证明独立：列出每一路会改的文件，有交集的不并行；共用的接口先写进规格。
2. 规格提交、工作区干净之后才派，同时最多 3 路，每路一个子 worktree。
3. 派出后在 tasks.md 记下 dispatch 编号，主会话结束这一轮；worker 提问或做完时 Orca 会叫醒它。
4. 逐路收口：合并 → 合并后重新验证 → reviewer 审这一路的差异 → 勾 tasks.md。
5. 全部合完再跑完整验证和终审。清理 worktree 之前会先问你。

**文档多一个出口**：在 Orca 里执行 `dispatch-pages publish` 时，文档照常发到文档站，同时把同一份文件发成 Orca 产物（`orca artifacts`），输出里两个链接都有。两个出口共用一次敏感检查，检查没过就都不发；同一篇再次发布是更新同一个产物，`remove` 时一并删除。Orca 产物这一步失败只提示，不影响文档站。产物链接有有效期（实测是最后一次更新后 30 天），长期保存仍以文档站为准。不想要这个出口，在配置里写 `orca_artifacts=off`。知识库笔记的同步（`kb-sync`）不走这个出口。

**L3 的交接**：L3 的规格批准后，原来要你 `/clear` 再回来执行，好让执行从干净的上下文开始。在 Orca 里改成派一个 worker 在新的子 worktree 里执行整个变更，主会话留着讨论时的结论，等它回来做合并、终审和归档。想留在当前会话做，说一声就仍然走 `/clear`。

L3 的规格审阅页在 Orca 聊天里直接显示在回复中，不再另开浏览器。

主会话始终是协调者：定级、规格、和你确认、合并、验证、审查、写知识库和发文档站都不外包。被派出的 worker 也会加载 dispatch，但规则要求它不重新定级、不碰知识库和文档站、不再往下派，有歧义就回头问协调者。

## 常驻开销

每个会话固定增加的上下文：`ROUTER.md` 全文（约 1.7k token；配置了知识库时再加 `KB.md` 约 500，配置了个人笔记库再加 `PERSONAL.md` 约 500，配置了文档站再加 `PAGES.md` 约 400，在 Orca 里再加 `ORCA.md` 约 700；全开约 3.9k，不在 Orca 里约 3.1k。这些数是按实测比例换算的：开、关 `ORCA.md` 各跑一次最小会话，输入相差 717 token），加上各 skill 和 agent 的一行描述。查看实测值：

```bash
claude plugin details dispatch
```

skill 的正文只在被调用时才加载。没有 `#L` 标记时，hook 不输出任何内容。两个 hook 都是本地脚本，不调用模型。

## 目录

```
.claude-plugin/   plugin.json、marketplace.json
router/           ROUTER.md 路由规则；KB.md、PERSONAL.md、PAGES.md 知识库、个人笔记库和文档站规则（配置了才注入）；ORCA.md 编排规则（在 Orca 里才注入）
hooks/            hooks.json；session-start.sh 注入规则；prompt-submit.sh 识别 #L0–#L4；Artifact 发布后提示同步到文档站
bin/              dispatch-verify、dispatch-kb、dispatch-pages，插件启用期间自动加入 PATH
lib/              config.py（读配置）、markdown_lite.py（笔记渲染）、kbsite.py（知识库同步、笔记页、知识图谱）；dispatch-pages 的四个模块：pages_check.py（敏感检查）、pages_site.py（页面落位、目录、首页）、pages_git.py（提交和推送）、orca_outlet.py（Orca 产物出口）
agents/           scout、reviewer、spec-checker、builder
skills/           setup、note、brainstorm、grill-me、grilling、spec-check、spec-page、doc、code-review、l3-flow、parallel、test-driven-development、systematic-debugging
tests/            脚本和 hook 的测试：`python3 -m unittest discover -s tests`
```

## 依赖

- bash；python3（解析 hook 输入和 `dispatch-kb` 用到；没有 python3 时，hook 退回到文本匹配，知识库和文档站功能不启用）。
- Orca（可选）：在 Orca 里运行时自动启用并行编排，需要项目是 git 仓库。
- [OpenSpec](https://github.com/Fission-AI/OpenSpec)（可选，L3 以上用到）：`npm i -g @fission-ai/openspec`，在项目里执行 `openspec init --tools claude`。
- [Humanizer-zh](https://github.com/op7418/Humanizer-zh)（可选）：`npx skills add https://github.com/op7418/Humanizer-zh.git -g -a claude-code`。装了以后，`dispatch:note` 起草的笔记和发布到文档站的页面正文会先用它润色一遍。
- [Impeccable](https://github.com/pbakaus/impeccable)（可选）：`npx skills add https://github.com/pbakaus/impeccable -g -a claude-code`。装了以后，L2/L3 改到前端界面时多一次 `audit`，文档站页面发布前多一次 `critique`，都只修 P0/P1。

## 许可

MIT。包含的第三方 skill 见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
