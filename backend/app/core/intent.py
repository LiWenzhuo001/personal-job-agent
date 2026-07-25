"""轻量意图识别（确定性关键词规则，不引入 LLM 调用，符合"固定架构"原则）。

当前只识别"生成简历"这一意图。规则说明：
- 必须包含「简历」；
- 且包含明确的"产出"动作词，或输入极短（如"简历"）；
- 排除"评价/优化/看看"等并非要新生成简历的表述。
"""

# 明确的"产出简历"动作
_ACTIONS = (
    "生成", "制作", "撰写", "整理", "输出", "准备",
    "做一份", "做一", "写一份", "写一", "做份", "写份",
    "帮我做", "帮我写", "帮我生成", "帮我弄", "帮我准备",
    "给我", "来一份", "出一份", "弄一份", "一份简历",
    "做简历", "写简历", "生成简历", "制作简历",
)

# 这些词出现说明用户不是要"新生成"，而是评价/修改已有简历
_NEGATIVE = (
    "怎么样", "如何", "评价", "评估", "修改", "优化",
    "润色", "看看", "分析", "检查", "点评", "打分", "改一改",
)


def is_resume_request(message: str) -> bool:
    """判断用户输入是否为"生成一份简历"的诉求。"""
    m = (message or "").strip()
    if not m:
        return False
    if "简历" not in m and "resume" not in m.lower() and "cv" not in m.lower():
        return False
    if any(n in m for n in _NEGATIVE):
        return False
    if any(a in m for a in _ACTIONS):
        return True
    # 极短输入（如"简历"、"做简历"）也视为生成诉求
    return len(m) <= 6
