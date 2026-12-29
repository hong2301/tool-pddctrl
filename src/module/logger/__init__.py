"""日志模块（logger）：统一日志输出（文件 + 终端）与函数调用记录。

两条输出同时生效：日志文件 `data/logs/run.log`（轮转）+ 终端 stdout，格式一致：

    2026-12-29 14:00:00 | INFO  | atoms.login | login → args=() kwargs={'port': 10000}
    2026-12-29 14:00:05 | INFO  | atoms.login | login ← 5.10s | 0 | 已登录：端口 10000 | result=dict(...)

用法
    from module.logger import getLogger, logCall

    @logCall
    def login(...):
        ...
        log = getLogger(__name__)
        log.info('1 xxx：%.2fs', cost)

环境变量
    PDD_LOG_LEVEL   覆盖默认级别（如 DEBUG）
    PDD_LOG_DIR     覆盖日志目录
"""
import os

from .core import (DEFAULT_LOG_DIR, DEFAULT_LOG_FILE, ROOT_LOGGER_NAME, getLogger,
                   logFilePath, setup)
from .decorator import logCall, summarize

setup(
    log_dir=os.environ.get('PDD_LOG_DIR') or DEFAULT_LOG_DIR,
    level=os.environ.get('PDD_LOG_LEVEL') or 'INFO',
)

__all__ = [
    'setup', 'getLogger', 'logCall', 'summarize', 'logFilePath',
    'DEFAULT_LOG_DIR', 'DEFAULT_LOG_FILE', 'ROOT_LOGGER_NAME',
]
