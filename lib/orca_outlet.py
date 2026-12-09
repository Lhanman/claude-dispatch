"""dispatch-pages 的第二个出口：在 Orca 里运行时，把文档站里的那份文件同步成 Orca 产物。

CFG 由 bin/dispatch-pages 读完配置后注入；环境变量在每次调用时读取。
"""
import json
import os
import subprocess

CFG = {}

OFF = ("off", "false", "0", "no")


def orca_cli():
    """在 Orca 里、且没有关掉时，返回 orca 可执行文件的路径；否则返回 None。"""
    if os.environ.get("DISPATCH_ORCA", "").lower() in OFF or CFG.get("orca_artifacts", "").lower() in OFF:
        return None
    return os.environ.get("ORCA_CLI_COMMAND") or None


def orca_artifact(verb, path):
    """执行 orca artifacts <verb> <文件>。返回 (成功与否, 结果或报错信息)；任何异常都算失败，不向外抛。"""
    try:
        r = subprocess.run([orca_cli(), "artifacts", verb, path, "--json"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
        data = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return False, str(e) or type(e).__name__
    if data.get("ok"):
        return True, data.get("result") or {}
    return False, (data.get("error") or {}).get("message", "") or r.stderr.strip()[-200:]


def orca_publish(path):
    """把文档站里的那份文件同步成 Orca 产物，返回要打印的一行；不在 Orca 里时返回空串。

    同一个文件先 update，没分享过再 share：share 每次都会新建一个产物，直接 share 会越发越多。
    这是附带的出口，失败只提示，不影响文档站发布的结果和退出码。
    """
    if not orca_cli():
        return ""
    ok, res = orca_artifact("update", path)
    if not ok:
        ok, res = orca_artifact("share", path)
    if not ok:
        return f"\n  Orca 产物未更新：{res or '未知错误'}（文档站不受影响）"
    expires = ((res.get("artifact") or {}).get("expiresAt") or "")[:10]
    return f"\n  Orca 产物：{res.get('shareUrl', '')}" + (f"（有效期到 {expires}，再次发布会顺延）" if expires else "")


def orca_unshare(path):
    """文件要被移走或删除之前调用：删掉它对应的 Orca 产物。没分享过就什么也不做。"""
    if not orca_cli():
        return False
    return orca_artifact("unshare", path)[0]
