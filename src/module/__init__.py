"""依赖层（module）：各函数共用的公共依赖（不是基础函数、不进控制台）。

    logger/        统一日志系统（getLogger / logCall → data/logs/run.log + 终端）
    response.py    统一返回格式（ok / fail）
    config.py      配置常量（PROJECT_ROOT / HOME_URL / DATA_DIR / PORTS_PATH / PROFILES_DIR / ...）
"""
