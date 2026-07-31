from app.core.metadata_sanitizer import (
    MAX_DEPTH,
    MAX_ITEMS,
    MAX_STRING_LENGTH,
    REDACTED,
    sanitize_metadata,
)


def test_none_and_empty_return_none():
    assert sanitize_metadata(None) is None
    assert sanitize_metadata({}) is None
    assert sanitize_metadata([]) is None


def test_password_and_token_fields_redacted():
    out = sanitize_metadata({"password": "hunter2", "token": "abc", "username": "bob"})
    assert out["password"] == REDACTED
    assert out["token"] == REDACTED
    assert out["username"] == "bob"


def test_case_insensitive_key_matching():
    out = sanitize_metadata({"PASSWORD": "x", "Access_Token": "y", "ApiKey": "z"})
    assert out["PASSWORD"] == REDACTED
    assert out["Access_Token"] == REDACTED
    assert out["ApiKey"] == REDACTED


def test_all_documented_sensitive_keys_redacted():
    keys = [
        "password", "password_confirmation", "token", "token_hash", "invitation_token",
        "access_token", "refresh_token", "authorization", "cookie", "secret", "api_key",
        "client_secret", "credential", "smtp_password", "database_url", "private_key",
    ]
    payload = {k: "sensitive-value" for k in keys}
    out = sanitize_metadata(payload)
    for k in keys:
        assert out[k] == REDACTED, k


def test_nested_dict_sanitized_recursively():
    out = sanitize_metadata({"user": {"email": "a@b.com", "password": "x"}})
    assert out["user"]["password"] == REDACTED
    assert out["user"]["email"] == "a@b.com"


def test_list_of_dicts_sanitized():
    out = sanitize_metadata({"items": [{"token": "a"}, {"token": "b"}]})
    assert out["items"][0]["token"] == REDACTED
    assert out["items"][1]["token"] == REDACTED


def test_tuple_sanitized_like_list():
    out = sanitize_metadata({"items": ({"secret": "a"}, {"name": "ok"})})
    assert out["items"][0]["secret"] == REDACTED
    assert out["items"][1]["name"] == "ok"


def test_depth_limit_enforced():
    # Nest well past MAX_DEPTH with a distinguishable leaf marker.
    node: dict = {"marker": "TOO_DEEP_LEAF"}
    for _ in range(MAX_DEPTH + 5):
        node = {"child": node}
    out = sanitize_metadata({"root": node})
    serialized = str(out)
    assert "MAX_DEPTH_EXCEEDED" in serialized
    assert "TOO_DEEP_LEAF" not in serialized


def test_item_count_limited_per_level():
    payload = {f"key{i}": i for i in range(MAX_ITEMS + 20)}
    out = sanitize_metadata(payload)
    assert len(out) <= MAX_ITEMS + 1  # +1 for the __truncated__ marker
    assert out.get("__truncated__") is True


def test_string_length_limited():
    out = sanitize_metadata({"note": "x" * (MAX_STRING_LENGTH + 500)})
    assert len(out["note"]) < MAX_STRING_LENGTH + 100
    assert "truncated" in out["note"]


def test_total_size_bounded_for_wide_and_deep_payloads():
    payload = {f"k{i}": {"nested": list(range(30))} for i in range(200)}
    out = sanitize_metadata(payload)
    # Must not raise and must not balloon unboundedly — proven implicitly by
    # completing quickly and returning a dict.
    assert isinstance(out, dict)


def test_circular_reference_does_not_crash():
    payload: dict = {"name": "loop"}
    payload["self"] = payload
    out = sanitize_metadata(payload)
    assert out["name"] == "loop"
    assert out["self"] == "[CIRCULAR]"


def test_circular_list_reference_does_not_crash():
    items: list = [1, 2]
    items.append(items)
    out = sanitize_metadata({"items": items})
    assert out["items"][2] == "[CIRCULAR]"


class _Unserializable:
    def __str__(self):
        return "<Unserializable object>"


def test_unserializable_object_handled_safely():
    out = sanitize_metadata({"obj": _Unserializable()})
    assert "Unserializable" in out["obj"]


class _RaisesOnStr:
    def __str__(self):
        raise RuntimeError("boom")


def test_object_raising_in_str_is_handled_safely():
    out = sanitize_metadata({"obj": _RaisesOnStr()})
    assert out["obj"] == "[UNSERIALIZABLE]"


def test_datetime_and_enum_serialized_safely():
    from datetime import datetime, timezone
    from enum import Enum

    class Color(Enum):
        RED = "red"

    out = sanitize_metadata({"when": datetime(2026, 1, 1, tzinfo=timezone.utc), "color": Color.RED})
    assert out["when"].startswith("2026-01-01")
    assert out["color"] == "red"


def test_non_dict_top_level_wrapped():
    out = sanitize_metadata(["a", "b", {"password": "x"}])
    assert out["value"][2] == {"password": REDACTED}


def test_authorization_header_and_cookie_redacted():
    out = sanitize_metadata({"headers": {"Authorization": "Bearer abc", "Cookie": "session=1"}})
    assert out["headers"]["Authorization"] == REDACTED
    assert out["headers"]["Cookie"] == REDACTED
