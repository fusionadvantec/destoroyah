"""
รูปแบบ target ที่ sqlmap ต้องใช้ (URL + query) ต้องผ่าน whitelist
และ flag ที่ขยายเป้าหมายต้องถูกปฏิเสธก่อนถึง Kali
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest  # noqa: E402
from kali_executor import (  # noqa: E402
    KaliExecutionError,
    _validate_flags,
    _validate_target_format,
)


def test_sqlmap_query_url_is_accepted():
    assert _validate_target_format("http://example.com/item?id=1")
    assert _validate_target_format("http://example.com/item?id=1%20")
    assert _validate_target_format("http://example.com/search?q=a+b")


def test_shell_metacharacters_still_rejected():
    assert not _validate_target_format("http://example.com/item?id=1;id")
    assert not _validate_target_format("http://example.com/item?id=1&x=2")
    assert not _validate_target_format("example.com`id`")
    assert not _validate_target_format("example.com$(id)")


def test_plain_host_still_accepted():
    assert _validate_target_format("scanme.nmap.org")
    assert _validate_target_format("10.0.0.5")
    assert _validate_target_format("http://example.com/path")


def test_scope_expanding_flags_raise():
    with pytest.raises(KaliExecutionError):
        _validate_flags("nmap", "-iR 1000")
    with pytest.raises(KaliExecutionError):
        _validate_flags("nmap", "-iL /etc/hosts")


def test_intensity_flags_pass_through():
    assert _validate_flags("nmap", "-sV --open -T3") == "-sV --open -T3"
    assert _validate_flags("nmap", "") == ""
