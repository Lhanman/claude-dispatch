"""dispatch-pages 的 git 操作：提交站点仓库并推送。fail 是整个命令共用的报错退出。"""
import subprocess
import sys


def fail(msg, code=1):
    sys.stdout.flush()
    print(msg, file=sys.stderr)
    sys.exit(code)


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)


def unpushed(repo):
    """本地有提交还没推上去（上次推送失败时会这样）。没有上游分支时按「有」处理，交给 push 去判断。"""
    r = git(repo, "rev-list", "--count", "@{u}..HEAD")
    if r.returncode != 0:
        return bool(git(repo, "log", "-1", "--oneline").stdout.strip())
    return r.stdout.strip() not in ("", "0")


def push_head(repo):
    if not git(repo, "remote").stdout.strip():
        fail("已提交到本地，但仓库没有配置远程地址，未推送。", 4)
    r = git(repo, "push", "-u", "origin", "HEAD")
    if r.returncode != 0:
        fail("已提交到本地，推送失败：" + (r.stderr or r.stdout).strip()[-400:], 4)


def commit_and_push(repo, message, push):
    git(repo, "add", "-A")
    if git(repo, "diff", "--cached", "--quiet").returncode == 0:
        if push and unpushed(repo):
            print("没有新变化，但有未推送的提交，补推一次。")
            push_head(repo)
            return
        print("没有变化，无需提交。")
        return
    r = git(repo, "commit", "-m", message)
    if r.returncode != 0:
        fail("提交失败：" + (r.stderr or r.stdout).strip()[-400:])
    if not push:
        print("已提交到本地（--no-push，未推送）。")
        return
    push_head(repo)
