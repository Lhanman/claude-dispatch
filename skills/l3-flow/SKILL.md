---
name: l3-flow
description: L3（特性）和 L4（史诗）任务的完整流程：拷问、规格、规格检查、审阅页、分任务组执行并逐组审查记账、终审、归档。任务定为 L3 或 L4、用户同意开工时加载；`/clear` 或压缩之后要继续一个 L3 任务时也先加载它。L0–L2 不用。
---

L3 的流程长，所以不放在常驻规则里。加载之后照下面的顺序走，不跳步。每一步用到的 skill 各自有细则，这里只管顺序和交接。

## 先看是不是接着做

`/clear`、压缩或新开会话之后：先读规格目录里的 `tasks.md`（没有 OpenSpec 时是 `docs/plans/` 里方案的任务清单）。已勾掉的任务组不重做；从第一个没勾的组接着走第 6 步。清单里记着「进行中 · dispatch <编号>」的，是派给 Orca worker 还没收口的，按 `dispatch:parallel` 找回它。

## L3 的步骤

1. **拷问**：`/dispatch:grill-me`，把需求里没定的事问清。
2. **写规格**：`/opsx:propose`。proposal.md 开头先用两三句大白话写清要解决什么、打算怎么做、代价或风险是什么，不懂代码的人也能看懂。规格末尾列「审查重点」：至多 5 条需求隐含、却没有测试覆盖的输入或失败模式。
3. **规格检查**：`dispatch:spec-check`，派 spec-checker 读规格，补缺口。
4. **审阅页**：`dispatch:spec-page`，生成 HTML 审阅页，用大白话和示意图讲改动与影响范围。
5. **用户审规格**。批准后 `/clear`，再回来加载本 skill。在 Orca 里不用 `/clear`：按 `dispatch:parallel` 的「L3 交接」把第 6 步整个派给一个 worker，主会话留着拷问时的结论，等它回来做合并、终审和收尾。用户想留在当前会话做时，仍然走 `/clear`。
6. **按任务组执行**：`/opsx:apply`。每个任务组：
   - 按 `dispatch:test-driven-development` 实现，`dispatch-verify` 验证通过。
   - 按 `dispatch:code-review` 审一次，「审查重点」随任务组原文交给 reviewer。
   - 通过后先提交该组代码；再在 tasks.md 勾掉该组，注明提交 SHA、审查结论和中途的裁决，勾选单独提交一次。
   - 在 Orca 里，文件不重叠、接口已定的几组可以按 `dispatch:parallel` 并行。
7. **终审**：reviewer 对整个变更审一次，调用时指定 `model: opus`。
8. **收尾**：`/opsx:verify` → `/opsx:archive`。归档后按知识库规则提议用 `dispatch:note` 沉淀。

改到前端界面时，在第 6 步的审查之外，再按 ROUTER 的「界面改动」跑一次 `impeccable` 的 `audit`。

## 没有 OpenSpec 时

项目没有 `openspec/` 目录：建议用户运行 `/dispatch:setup`；或者把方案写到 `docs/plans/<名字>.md`，结构同上（大白话摘要、任务清单、审查重点），进度同样记在方案里的任务清单上。其余步骤不变，`/opsx:*` 的几步换成直接读写这份方案。

## L4

1. `/opsx:explore` 定架构决策。
2. 拆成多个 L3，每个从上面的第 1 步走到第 8 步，各自有规格、规格检查和审阅页。
3. 真正独立的部分才并行，最多 3 路，需要 git worktree。在 Orca 里按 `dispatch:parallel` 派 worker；不在 Orca 里就逐个串行做。

## 红线

- 用户没批准规格就开始实现。
- 任务组做完不审查，或审查没过就进下一组。
- 代码提交了却没在 tasks.md 记账，下次恢复时分不清做到哪。
- 跳过终审直接归档。
