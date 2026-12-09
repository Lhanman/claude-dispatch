# claude-dispatch

Claude Code 插件：规则是 Markdown（`router/`、`skills/`、`agents/`），脚本是 bash 和只用标准库的 python3（`hooks/`、`bin/`、`lib/`）。不引入第三方依赖。

- 改 `router/*.md` 就是改每个会话的常驻上下文，按字计较；细则放进 skill，按需加载。
- 改了行为要同步 README，并在 `.claude-plugin/plugin.json` 里升版本号。
- 脚本和 hook 的改动要有测试，放在 `tests/`，用子进程当黑盒跑。

## dispatch 验证矩阵

验证命令一律通过 `dispatch-verify <命令>` 执行。

| 级别 | 命令 |
|---|---|
| L0 | `"for f in hooks/*.sh bin/dispatch-verify; do bash -n $f \|\| exit 1; done"` |
| L1 | `python3 -m unittest discover -s tests` |
| L2 | 同上一级 |
| L3 以上 | 同上一级 |
