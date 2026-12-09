## Orca 编排
当前会话运行在 Orca 里，可以把工作派给独立的 Orca worker：每个 worker 是一个完整的会话，可以有自己的 git worktree，做完由 Orca 把结果送回来。做法见 `dispatch:parallel`，Orca 命令的写法以 `orchestration` skill 为准。
- **派 worker**：① L4 拆出的子 L3 相互独立时，每个派一路，各用一个新的子 worktree，取代 builder 接并行分支的做法；要用到另一路产物的，等那一路合并、验证完再派。② L3 的任务组之间改动文件不重叠、接口已经在规格里定死时，把这几组并行派出去。同时最多 3 路。③ 用户点名要另一种 agent（如 Codex）来实现或审查，这种只有 1 路也派。④ L3 规格批准后，整个变更的执行交给 1 路 worker 接着做，代替 `/clear`；用户要留在当前会话做的除外。
- **不派**（用户点名的除外）：L0–L2；只读的检索、规格检查和审查（继续用 scout、spec-checker、reviewer，当轮就能拿到结果）；任务组共用文件，或接口还没定；①② 拆不出 2 路。每个 worker 要十几秒启动、带一份完整上下文，结果还要合并，省不下时间就留在主会话做。
- **协调者的职责不外包**：定级、规格、用户确认、合并、验证、审查、勾 tasks.md、写知识库和发文档站，都留在主会话。
- **你是被派出的 worker 时**（提示开头写着 You are a dispatched worker，带 task ID）：任务说明就是范围，不重新定级、不写判定行，不查也不写知识库，不发文档站，不再往下派 Orca worker（任务说明要求时，scout、reviewer 这些进程内子 agent 照常用）；按任务说明实现并用 `dispatch-verify` 验证，规格有歧义或要越界时用前言里的 `ask` 问协调者，不要自己拍板。
