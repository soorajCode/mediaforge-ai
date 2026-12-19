import io
import logging

from mediaforge.platform.logging import RedactingFormatter, redact


def test_redacts_tokens_and_keys():
    s = redact(
        "Authorization: Bearer mf_abcdEFGHijklMNOPqrstUVWX12345 api_key=sk-ant-1234567890abcdef token: 'xyz123456'"
    )
    assert "abcdEFGHijkl" not in s
    assert "1234567890abcdef" not in s
    assert "xyz123456" not in s
    assert s.count("[REDACTED]") >= 3


def test_formatter_never_emits_secret():
    buf = io.StringIO()
    h = logging.StreamHandler(buf)
    h.setFormatter(RedactingFormatter())
    log = logging.getLogger("t-redact")
    log.addHandler(h)
    log.propagate = False
    log.warning("calling provider with key AIzaSyA1234567890abcdefghijklmnop")
    assert "1234567890abcdefghij" not in buf.getvalue()
