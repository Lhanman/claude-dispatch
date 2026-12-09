"""dispatch 的配置读取：bin/dispatch-kb、bin/dispatch-pages 共用。只用标准库。

配置文件路径取环境变量 DISPATCH_CONFIG，没有就用 ~/.claude/dispatch/config。
逐行解析 key=value：key 只认小写字母和下划线，两侧空白去掉，值里可以带 =；
# 开头的行（前面可有空白）是注释，空行和不成形的行跳过。值原样保留，不展开 ~。
"""
import os
import re

DEFAULT_PATH = "~/.claude/dispatch/config"
_LINE = re.compile(r"\s*([a-z_]+)\s*=\s*(.*?)\s*$")
_ENV_OVERRIDES = (("DISPATCH_KB_DIR", "kb_dir"), ("DISPATCH_PERSONAL_DIR", "personal_dir"))


def config_path():
    return os.environ.get("DISPATCH_CONFIG") or os.path.expanduser(DEFAULT_PATH)


def load_config(env_overrides=True):
    """读配置文件；env_overrides 为真时再用 DISPATCH_KB_DIR、DISPATCH_PERSONAL_DIR 覆盖对应项。"""
    cfg = {}
    path = config_path()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = _LINE.match(line)
                if m and not line.lstrip().startswith("#"):
                    cfg[m.group(1)] = m.group(2)
    if env_overrides:
        for env, key in _ENV_OVERRIDES:
            if os.environ.get(env):
                cfg[key] = os.environ[env]
    return cfg
