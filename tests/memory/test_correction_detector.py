from __future__ import annotations

from app.memory.correction_detector import (
    detect_correction,
    detect_reinforcement,
    get_correction_type,
)


def test_detect_correction_vietnamese():
    assert detect_correction("không đúng")
    assert detect_correction("sai rồi")
    assert detect_correction("cái đó không phải")
    assert detect_correction("bỏ qua cái này")
    assert detect_correction("thay đổi kết quả")


def test_detect_correction_english():
    assert detect_correction("that's wrong")
    assert detect_correction("that is wrong")
    assert detect_correction("you misunderstood")
    assert detect_correction("not quite")
    assert detect_correction("this is incorrect")
    assert detect_correction("please change this")


def test_detect_reinforcement_vietnamese():
    assert detect_reinforcement("đúng rồi")
    assert detect_reinforcement("chính xác")
    assert detect_reinforcement("tốt lắm")
    assert detect_reinforcement("perfect")


def test_detect_reinforcement_english():
    assert detect_reinforcement("yes exactly")
    assert detect_reinforcement("that's right")
    assert detect_reinforcement("that is correct")
    assert detect_reinforcement("good job")
    assert detect_reinforcement("perfect")


def test_no_match():
    assert not detect_correction("xin chào")
    assert not detect_reinforcement("xin chào")
    assert not detect_correction("hello world")
    assert not detect_reinforcement("hello world")


def test_empty_string():
    assert not detect_correction("")
    assert not detect_reinforcement("")


def test_get_correction_type():
    assert get_correction_type("không đúng") == "correction"
    assert get_correction_type("đúng rồi") == "reinforcement"
    assert get_correction_type("xin chào") is None


def test_mixed_language():
    assert detect_correction("That is không đúng")
    assert get_correction_type("That is không đúng") == "correction"
    assert detect_reinforcement("perfect lắm")
    assert get_correction_type("perfect lắm") == "reinforcement"
