"""测试公共配置：在导入任何 app 模块前设置测试期环境变量。"""

import os

# 关闭 reranker 预热（避免测试首次运行下载 ~400MB 模型，契约测试不依赖重排）
os.environ.setdefault("ENABLE_RERANKER", "false")
# 测试日志用文本格式，便于排查
os.environ.setdefault("LOG_FORMAT", "text")
