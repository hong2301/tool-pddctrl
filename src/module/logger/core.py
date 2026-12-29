"""日志模块 · 初始化与获取 logger。

统一用 `pdd` 作为 logger 名前缀，方便过滤；同时挂两个 handler：

    文件   data/logs/run.log（按大小轮转，默认 5MB × 5 份）
    终端   stdout（跟文件同样的格式，跑脚本时能实时看到）

日志文件放在项目根的 data/logs/ 目录（data/ 已 gitignore，不会提交）。
"""
import logging
import logging.handlers
import os
import sys


def _findProjectRoot(start):
    """向上查找含 AGENTS.md 或 .git 的目录作为项目根（目录结构调整后仍然有效）。"""
    cur = start
    while True:
        if (os.path.exists(os.path.join(cur, 'AGENTS.md'))
                or os.path.exists(os.path.join(cur, '.git'))):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return start
        cur = parent


_ROOT = _findProjectRoot(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_LOG_DIR = os.path.join(_ROOT, 'data', 'logs')
DEFAULT_LOG_FILE = 'run.log'

ROOT_LOGGER_NAME = 'pdd'
_FORMAT = '%(asctime)s | %(levelname)-5s | %(name)-28s | %(message)s'
DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

_initialized = False
_logFilePath = ''


def logFilePath():
    """当前日志文件路径（未启用文件日志时为空串）。"""
    return _logFilePath


def setup(log_dir=None, filename=DEFAULT_LOG_FILE, level='INFO', console=True, file=True,
          max_bytes=5 * 1024 * 1024, backup_count=5, force=False):
    """初始化日志系统（文件 + 终端）。

    重复调用会被忽略（除非 force=True），所以各模块里随便调 getLogger() 都安全。
    返回根 logger。
    """
    global _initialized, _logFilePath
    logger = logging.getLogger(ROOT_LOGGER_NAME)
    if _initialized and not force:
        return logger

    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)

    formatter = logging.Formatter(_FORMAT, DATE_FORMAT)

    if file:
        directory = log_dir or DEFAULT_LOG_DIR
        try:
            os.makedirs(directory, exist_ok=True)
            _logFilePath = os.path.join(directory, filename)
            file_handler = logging.handlers.RotatingFileHandler(
                _logFilePath, maxBytes=max_bytes, backupCount=backup_count, encoding='utf-8')
            file_handler.setFormatter(formatter)
            file_handler.setLevel(getattr(logging, str(level).upper(), logging.INFO))
            logger.addHandler(file_handler)
        except OSError:
            _logFilePath = ''

    if console:
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(formatter)
        stream_handler.setLevel(getattr(logging, str(level).upper(), logging.INFO))
        logger.addHandler(stream_handler)

    _initialized = True
    return logger


def getLogger(name=''):
    """取一个 logger；name 一般传 __name__。"""
    setup()
    short = (name or '').replace('modules.', '').replace('modules', '').strip('.')
    return logging.getLogger(f'{ROOT_LOGGER_NAME}.{short}' if short else ROOT_LOGGER_NAME)
