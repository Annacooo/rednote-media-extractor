from __future__ import annotations

import re


_URL_RE = re.compile(r"(https?://|www\.|xhslink\.com/)\S+", re.IGNORECASE)
_EMOJI_RE = re.compile(
    "["
    "\U0001f300-\U0001f5ff"
    "\U0001f600-\U0001f64f"
    "\U0001f680-\U0001f6ff"
    "\U0001f700-\U0001f77f"
    "\U0001f780-\U0001f7ff"
    "\U0001f800-\U0001f8ff"
    "\U0001f900-\U0001f9ff"
    "\U0001fa00-\U0001fa6f"
    "\U0001fa70-\U0001faff"
    "\u2600-\u27bf"
    "]+"
)

_DROP_LINE_PHRASES = (
    "链接在评论区",
    "链接在主页",
    "主页橱窗",
    "看我橱窗",
    "去橱窗",
    "进直播间",
    "直播间拍",
    "下方链接",
    "点击链接",
    "戳链接",
    "领券下单",
    "私信领取",
    "需要私信",
    "需要的私",
    "加我微信",
    "加微信",
    "加v",
    "加vx",
    "扫码领取",
    "进群领取",
    "评论区见",
    "需要的私信我",
)

_AD_MARKERS = (
    "链接",
    "评论区",
    "主页",
    "橱窗",
    "直播间",
    "下单",
    "领券",
    "优惠券",
    "私信",
    "微信",
    "vx",
    "扫码",
    "进群",
    "返现",
    "包邮",
    "客服",
)

_LEADING_FILLERS = re.compile(
    r"(^|[。！？；\n])\s*"
    r"(家人们|姐妹们|宝子们|宝宝们|友友们|就是说|怎么说呢|咋说呢|然后呢|"
    r"嗯+|呃+|额+|em+|emm+|这个|那个|就是|然后)"
    r"[，,、\s]*",
    re.IGNORECASE,
)
_SOFT_FILLERS = (
    "真的真的",
    "特别特别",
    "非常非常",
    "超级超级",
    "巨巨巨",
)
_CTA_RE = re.compile(r"(记得)?(点赞|收藏|关注|转发|三连)[一下呀呢吧哦啦\s]*")


def light_clean_text(text: str) -> str:
    """Lightly clean extracted copy without rewriting its meaning."""
    text = _normalize_text(text)
    if not text:
        return ""

    cleaned_lines: list[str] = []
    last_line = ""
    for raw_line in text.splitlines():
        line = _clean_line(raw_line)
        if not line:
            if cleaned_lines and cleaned_lines[-1] != "":
                cleaned_lines.append("")
            continue
        if _looks_like_ad_line(line):
            continue
        line = _light_reflow(line)
        if line and line != last_line:
            cleaned_lines.append(line)
            last_line = line

    result = "\n".join(cleaned_lines)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def _normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u3000", " ")
    text = text.translate(
        str.maketrans(
            {
                "（": "(",
                "）": ")",
                "【": "[",
                "】": "]",
                "“": '"',
                "”": '"',
                "‘": "'",
                "’": "'",
            }
        )
    )
    text = _URL_RE.sub("", text)
    text = _EMOJI_RE.sub("", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def _clean_line(line: str) -> str:
    line = line.strip(" \t-—_·•")
    for phrase in sorted(_DROP_LINE_PHRASES, key=len, reverse=True):
        line = line.replace(phrase, "")
    line = _CTA_RE.sub("", line)
    previous = None
    while previous != line:
        previous = line
        line = _LEADING_FILLERS.sub(r"\1", line)
    for phrase in _SOFT_FILLERS:
        line = line.replace(phrase, phrase[:2])
    line = re.sub(r"(哈){3,}", "哈哈", line)
    line = re.sub(r"([啊呀呢吧啦嘛哦])\1{1,}", r"\1", line)
    line = re.sub(r"([。！？；，、,.!?])\1{1,}", r"\1", line)
    line = re.sub(r"\s*([，。！？；：、])\s*", r"\1", line)
    line = re.sub(r"\s+", " ", line)
    line = re.sub(r"^[，。！？；：、,.!?]+", "", line)
    line = re.sub(r"[，、；：,;:\s]+$", "", line)
    return line.strip()


def _looks_like_ad_line(line: str) -> bool:
    compact = re.sub(r"\s+", "", line).lower()
    if not compact:
        return True
    if compact in {"私我", "信我", "私信我"}:
        return True
    if len(compact) <= 32 and any(phrase in compact for phrase in _DROP_LINE_PHRASES):
        return True
    marker_count = sum(1 for marker in _AD_MARKERS if marker in compact)
    if marker_count >= 2 and len(compact) <= 80:
        return True
    if "小红书" in compact and ("打开" in compact or "复制" in compact):
        return True
    if "优惠" in compact and ("领取" in compact or "下单" in compact):
        return True
    return False


def _light_reflow(line: str) -> str:
    if len(line) <= 120:
        return line
    line = re.sub(r"([。！？])\s*", r"\1\n", line)
    line = re.sub(r"\n{2,}", "\n", line)
    return line.strip()
