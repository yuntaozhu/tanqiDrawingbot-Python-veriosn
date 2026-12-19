from typing import Any, Dict, List, Optional


def parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.lower().strip() in ("true", "1", "yes", "y", "requires_drawing", "requires_painting")
    if isinstance(val, (int, float)):
        return bool(val)
    return False


def check_assistant_drawing_trigger(text: str) -> bool:
    """Only true for clear AI promises that drawing has started (not invitations)."""
    if not text:
        return False
    text_lower = text.lower()
    if any(q in text_lower for q in [
        "你想画", "你要画", "画什么", "要不要画", "想不想画", "画出来呀", "画出来吗", "画出来不"
    ]):
        return False
    direct_triggers = [
        "我们一起来画", "我为你画", "我画了", "为你画了", "开始画",
        "这就画", "这就给你画", "正在画", "准备画", "开始为你画",
        "画好啦", "画好了", "马上画", "马上为你画", "马上帮你画", "帮宝贝画"
    ]
    return any(trig in text_lower for trig in direct_triggers)


def _is_preview_lookback_request(user_text: str) -> bool:
    """Child is asking where the previous drawing is — not a new draw command."""
    if not user_text:
        return False
    lookback = [
        "没看到", "看不到", "看不见", "哪里的画", "画呢", "画在哪",
        "刚才的画", "刚刚的画", "画好了吗", "画好了没", "图片呢", "画出来了吗"
    ]
    return any(k in user_text for k in lookback)


def _is_short_affirmation(user_text: str) -> bool:
    """True only for short yes-answers, not greetings like 你好."""
    if not user_text:
        return False
    trimmed = user_text.strip("。，！？.!? ～~、 ")
    exact = {
        "好", "好的", "好呀", "好啊", "好哦", "好嘞", "行", "行啊", "行呀",
        "要", "要的", "要呀", "要啊", "想", "想画", "想要", "可以", "可以呀",
        "嗯", "嗯嗯", "对", "对呀", "对啊", "是", "是的", "画吧", "画呀",
        "画出来", "画一个", "画", "来吧", "喜欢"
    }
    if trimmed in exact:
        return True
    if len(trimmed) <= 6 and any(
        trimmed.startswith(p) for p in ("好", "要", "想", "行", "对", "嗯", "画", "可以")
    ):
        return True
    return False


EXPLICIT_DRAW_KEYWORDS = [
    "画画", "画一个", "画一只", "画一条", "画一张", "画一幅", "画一画",
    "画一朵", "画一辆", "画一座", "画一只小",
    "画只", "画张", "画条", "画个", "画出",
    "想要画", "帮我画", "可以画", "想画", "给我画", "开始画",
    "画出来", "画出来吧", "把它画出来", "再画",
    "画小猫", "画小狗", "画小兔", "画小鱼", "画只小", "画条鱼", "画鱼", "一条小鱼",
]

COMPLETE_DRAW_PHRASES = {
    "画出来", "画出来吧", "把它画出来", "开始画", "给我画", "帮我画",
    "画画", "画一张", "画一幅", "画一画",
}

THINKING_TOKENS = {
    "嗯", "啊", "呃", "额", "那个", "嗯嗯", "啊啊", "然后", "就是", "这个", "唔",
}


def _has_explicit_draw_intent(user_text: str) -> bool:
    if not user_text:
        return False
    return any(kw in user_text for kw in EXPLICIT_DRAW_KEYWORDS)


def _is_complete_draw_command(user_text: str) -> bool:
    """True when the child wants to render the accumulated draft, with no new subject."""
    if not user_text:
        return False
    trimmed = user_text.strip("。，！？.!? ～~、 ")
    return trimmed in COMPLETE_DRAW_PHRASES


def _is_thinking_utterance(user_text: str) -> bool:
    if not user_text:
        return True
    trimmed = user_text.strip("。，！？.!? ～~、 ")
    if not trimmed:
        return True
    return trimmed in THINKING_TOKENS or (len(trimmed) <= 2 and trimmed in THINKING_TOKENS)


def _draft_subject(draft_prompt: str) -> str:
    text = (draft_prompt or "").strip()
    if not text:
        return "它"
    return text[:8]


def _followup_question(draft_prompt: str, history: Optional[List[Dict[str, Any]]] = None) -> str:
    """Ask one concrete question from the current draft — no extra LLM call."""
    draft = (draft_prompt or "").strip()
    color_marks = ("红", "黄", "蓝", "绿", "橙", "粉", "白", "黑", "紫", "彩色", "橘色", "金色")
    place_marks = ("公园", "家里", "天上", "海里", "森林", "草地", "学校", "河边", "花园")
    if draft:
        subject = _draft_subject(draft)
        if not any(c in draft for c in color_marks):
            return f"{subject}是什么颜色的呀？"
        if not any(p in draft for p in place_marks):
            return f"{subject}在哪里玩呀？"
        return f"那{subject}在干什么呢？想好了也可以说画出来。"
    last_user = ""
    for msg in reversed(history or []):
        last_user = ((msg or {}).get("user_text") or "").strip()
        if last_user:
            break
    if last_user:
        snippet = last_user[:10]
        return f"你刚说的「{snippet}」，再给小探宝讲一点好不好？"
    return "想好了跟小探宝说呀，我们慢慢聊。"


def _merge_draft_prompt(existing: str, incoming: str) -> str:
    incoming = (incoming or "").strip()
    existing = (existing or "").strip()
    vague = {"", "画", "画画", "画出来", "好的", "好的画出来", "画出来吧"}
    compact = incoming.replace("，", "").replace("。", "").replace(" ", "")
    if incoming and compact not in vague:
        return incoming[:80]
    return existing


def _is_print_intent(user_text: str) -> bool:
    """Voice/text confirmation to print the latest ready drawing. Not a new draw."""
    if not user_text:
        return False
    trimmed = user_text.strip("。，！？.!? ～~、 ")
    if any(n in trimmed for n in ("不要打印", "别打印", "先不打印", "不用打印")):
        return False
    if "画" in trimmed and "打印" in trimmed:
        return False
    exact = {
        "打印", "打印出来", "打印吧", "打印呀", "打印啊", "帮我打印", "打印这张",
        "请打印", "出纸", "打出来", "印出来", "印一下", "我要打印",
    }
    if trimmed in exact:
        return True
    if any(k in trimmed for k in ("打印出来", "帮我打印", "打印这张", "打印一下")):
        return True
    if trimmed.endswith("打印") and len(trimmed) <= 8:
        return True
    return False


def _extract_robot_command(user_text: str) -> Optional[Dict[str, Any]]:
    """Extract structured robot control command for TQRobot intent_parser compatibility."""
    t = (user_text or "").strip()
    if not t:
        return None
    rules = [
        (("往前走", "向前走", "前进"), {"command": "walk_forward", "speed": 0.3, "turn": 0.0}),
        (("往后退", "向后退", "后退"), {"command": "walk_backward", "speed": -0.3, "turn": 0.0}),
        (("往左转", "向左转", "左转"), {"command": "turn_left", "speed": 0.0, "turn": 0.5}),
        (("往右转", "向右转", "右转"), {"command": "turn_right", "speed": 0.0, "turn": -0.5}),
        (("停下", "停止", "别动", "立正"), {"command": "stop"}),
        (("跳个舞", "跳舞"), {"command": "dance"}),
        (("挥挥手", "挥手", "打招呼"), {"command": "wave"}),
        (("握个手", "握手"), {"command": "shake"}),
        (("站起来", "起立"), {"command": "stand_up"}),
        (("坐下", "趴下"), {"command": "sit_down"}),
        (("欢呼", "好耶", "太棒了"), {"command": "cheer"}),
    ]
    for keywords, cmd in rules:
        if any(k in t for k in keywords):
            return dict(cmd)
    return None
