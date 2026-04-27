from __future__ import annotations
import re

_CORRECTION_PATTERNS: list[re.Pattern] = [
    re.compile(r"không\s+đúng", re.IGNORECASE),
    re.compile(r"sai\s+rồi", re.IGNORECASE),
    re.compile(r"không\s+phải", re.IGNORECASE),
    re.compile(r"bỏ\s+qua", re.IGNORECASE),
    re.compile(r"thay\s+đổi", re.IGNORECASE),
    re.compile(r"that('?s| is)\s+wrong", re.IGNORECASE),
    re.compile(r"you\s+misunderstood", re.IGNORECASE),
    re.compile(r"not\s+quite", re.IGNORECASE),
    re.compile(r"\bincorrect\b", re.IGNORECASE),
    re.compile(r"change\s+this", re.IGNORECASE),
]

_REINFORCEMENT_PATTERNS: list[re.Pattern] = [
    re.compile(r"đúng\s+rồi", re.IGNORECASE),
    re.compile(r"chính\s+xác", re.IGNORECASE),
    re.compile(r"tốt\s+lắm", re.IGNORECASE),
    re.compile(r"\bperfect\b", re.IGNORECASE),
    re.compile(r"yes\s+exactly", re.IGNORECASE),
    re.compile(r"that'?s\s+right", re.IGNORECASE),
    re.compile(r"\bcorrect\b", re.IGNORECASE),
    re.compile(r"\bgood\b", re.IGNORECASE),
]


def detect_correction(message: str) -> bool:
    return any(p.search(message) for p in _CORRECTION_PATTERNS)


def detect_reinforcement(message: str) -> bool:
    return any(p.search(message) for p in _REINFORCEMENT_PATTERNS)


def get_correction_type(message: str) -> str | None:
    if detect_correction(message):
        return "correction"
    if detect_reinforcement(message):
        return "reinforcement"
    return None
