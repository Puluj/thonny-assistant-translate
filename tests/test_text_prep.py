import sys

import pytest


def test_prepare_assistant_boilerplate_lines_contract_is_exact_and_headless() -> None:
    from thonnycontrib.assistant_translate.text_prep import (
        ASSISTANT_BOILERPLATE_LINES,
    )

    assert type(ASSISTANT_BOILERPLATE_LINES) is tuple
    assert ASSISTANT_BOILERPLATE_LINES == (
        "Was it helpful or confusing?",
        "General advice on dealing with errors.",
        "Analyzing your code ...",
    )
    assert "tkinter" not in sys.modules


def test_prepare_assistant_text_removes_boilerplate_normalizes_crlf_and_preserves_indentation() -> (
    None
):
    from thonnycontrib.assistant_translate.text_prep import prepare_assistant_text

    raw_text = (
        "   \r\n"
        "Analyzing your code ...\r\n"
        "\r\n"
        "NameError: name 'total' is not defined\r\n"
        "\r\n"
        "    def compute():\r\n"
        "        return total + 1\r\n"
        "\r\n"
        "  Was it helpful or confusing?  \r\n"
        "\tGeneral advice on dealing with errors.\t\r\n"
        "   \r\n"
    )

    result = prepare_assistant_text(raw_text)

    assert result == (
        "NameError: name 'total' is not defined\n"
        "\n"
        "    def compute():\n"
        "        return total + 1"
    )
    assert "tkinter" not in sys.modules


def test_prepare_assistant_text_normalizes_cr_trims_edges_and_drops_middle_boilerplate() -> (
    None
):
    from thonnycontrib.assistant_translate.text_prep import prepare_assistant_text

    raw_text = (
        "  \t SyntaxError: invalid syntax\r"
        "  Was it helpful or confusing?  \r"
        "    print(value)\r"
        "Check missing colon. \t "
    )

    result = prepare_assistant_text(raw_text)

    assert result == (
        "SyntaxError: invalid syntax\n"
        "    print(value)\n"
        "Check missing colon."
    )


def test_prepare_assistant_text_preserves_utf8_and_non_exact_boilerplate_substrings() -> (
    None
):
    from thonnycontrib.assistant_translate.text_prep import prepare_assistant_text

    raw_text = (
        "Помилка у модулі: значення π не визначене\n"
        '    print("Was it helpful or confusing?")\n'
        "    # General advice on dealing with errors.\n"
        '    status = "Analyzing your code ..."\n'
        "Was it helpful or confusing?\n"
    )

    result = prepare_assistant_text(raw_text)

    assert result == (
        "Помилка у модулі: значення π не визначене\n"
        '    print("Was it helpful or confusing?")\n'
        "    # General advice on dealing with errors.\n"
        '    status = "Analyzing your code ..."'
    )


@pytest.mark.parametrize(
    "raw_text",
    [
        pytest.param("", id="empty"),
        pytest.param("   \t   ", id="spaces-and-tabs-only"),
        pytest.param("\r\n\n\r  \t \r\n", id="newlines-and-whitespace-only"),
        pytest.param("Analyzing your code ...", id="boilerplate-analyzing-only"),
        pytest.param(
            "Was it helpful or confusing?",
            id="boilerplate-helpful-only",
        ),
        pytest.param(
            "General advice on dealing with errors.",
            id="boilerplate-general-advice-only",
        ),
        pytest.param(
            "  \t Was it helpful or confusing? \t \r\n",
            id="boilerplate-with-surrounding-whitespace-and-crlf",
        ),
        pytest.param(
            "\r\n  Analyzing your code ...  \r\n\n"
            "Was it helpful or confusing?\r"
            "  General advice on dealing with errors.\t\n\n",
            id="all-boilerplate-combined-with-mixed-newlines",
        ),
    ],
)
def test_prepare_assistant_text_returns_none_for_empty_whitespace_or_boilerplate_only(
    raw_text: str,
) -> None:
    from thonnycontrib.assistant_translate.text_prep import prepare_assistant_text

    result = prepare_assistant_text(raw_text)

    assert result is None


def test_validate_text_length_max_text_length_contract_is_exact_and_headless() -> None:
    from thonnycontrib.assistant_translate.text_prep import MAX_TEXT_LENGTH

    assert type(MAX_TEXT_LENGTH) is int
    assert MAX_TEXT_LENGTH == 16000
    assert "tkinter" not in sys.modules


@pytest.mark.parametrize(
    ("text", "expected_length"),
    [
        pytest.param(
            "NameError: name 'total' is not defined",
            38,
            id="short-ascii",
        ),
        pytest.param(
            "Помилка у модулі: значення π не визначене",
            41,
            id="short-utf8-cyrillic",
        ),
        pytest.param(
            "a" * 16000,
            16000,
            id="exact-limit-ascii-16000",
        ),
        pytest.param(
            "ї" * 16000,
            16000,
            id="exact-limit-utf8-cyrillic-16000",
        ),
    ],
)
def test_validate_text_length_returns_text_unchanged_up_to_default_limit(
    text: str,
    expected_length: int,
) -> None:
    from thonnycontrib.assistant_translate.text_prep import validate_text_length

    result = validate_text_length(text)

    assert result == text
    assert len(result) == expected_length
    assert "tkinter" not in sys.modules


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("a" * 16001, id="above-limit-ascii-16001"),
        pytest.param("ї" * 16001, id="above-limit-utf8-cyrillic-16001"),
    ],
)
def test_validate_text_length_raises_limit_error_without_truncating_above_default_limit(
    text: str,
) -> None:
    from thonnycontrib.assistant_translate.errors import (
        AssistantTranslateError,
        TextLengthLimitError,
    )
    from thonnycontrib.assistant_translate.text_prep import validate_text_length

    with pytest.raises(TextLengthLimitError) as exc_info:
        validate_text_length(text)

    exc = exc_info.value
    assert isinstance(exc, AssistantTranslateError)
    assert type(exc.actual_length) is int
    assert exc.actual_length == 16001
    assert type(exc.max_length) is int
    assert exc.max_length == 16000

    message = str(exc)
    assert message.strip() != ""
    assert message.isascii()
    assert any(ch.isalpha() for ch in message)
    assert "16001" in message
    assert "16000" in message


def test_validate_text_length_respects_custom_max_length_for_valid_boundary() -> None:
    from thonnycontrib.assistant_translate.text_prep import validate_text_length

    result = validate_text_length("hello", max_length=5)

    assert result == "hello"


def test_validate_text_length_raises_limit_error_for_custom_max_length() -> None:
    from thonnycontrib.assistant_translate.errors import (
        AssistantTranslateError,
        TextLengthLimitError,
    )
    from thonnycontrib.assistant_translate.text_prep import validate_text_length

    with pytest.raises(TextLengthLimitError) as exc_info:
        validate_text_length("hello!", max_length=5)

    exc = exc_info.value
    assert isinstance(exc, AssistantTranslateError)
    assert type(exc.actual_length) is int
    assert exc.actual_length == 6
    assert type(exc.max_length) is int
    assert exc.max_length == 5

    message = str(exc)
    assert message.strip() != ""
    assert message.isascii()
    assert any(ch.isalpha() for ch in message)
    assert "6" in message
    assert "5" in message


def test_extract_assistant_payload_combines_exception_and_warnings_without_duplicate_prelude() -> None:
    from types import SimpleNamespace

    from thonnycontrib.assistant_translate.text_prep import extract_assistant_payload

    prelude = ".. default-role:: code\n\n.. role:: light\n\n.. role:: remark\n\n"
    view = SimpleNamespace(
        _current_snapshot={
            "exception_rst": prelude + "NameError: x\n============\n\n.. note::\n    Hi\n",
            "warnings_rst": prelude + "Warnings\n========\n:remark:`1 warning`\n",
        },
        text=SimpleNamespace(get=lambda *_: "plain fallback"),
    )

    payload = extract_assistant_payload(view)

    assert payload is not None
    text, content_format = payload
    assert content_format == "rst"
    assert text.count(".. default-role:: code") == 1
    assert text.count(".. role:: light") == 1
    assert text.count(".. role:: remark") == 1
    assert "NameError: x" in text
    assert "Warnings\n========" in text


def test_extract_assistant_payload_single_rst_and_plain_fallback() -> None:
    from types import SimpleNamespace

    from thonnycontrib.assistant_translate.text_prep import extract_assistant_payload

    # Лише warnings_rst
    view_warnings = SimpleNamespace(
        _current_snapshot={"warnings_rst": ".. default-role:: code\n\nWarnings\n========\n"},
        text=SimpleNamespace(get=lambda *_: "plain"),
    )
    assert extract_assistant_payload(view_warnings) == (
        ".. default-role:: code\n\nWarnings\n========\n",
        "rst",
    )

    # Порожній snapshot -> fallback тексту як rst
    view_plain = SimpleNamespace(
        _current_snapshot={},
        text=SimpleNamespace(get=lambda *_: "Was it helpful or confusing?\nProgram looks good!\n"),
    )
    assert extract_assistant_payload(view_plain) == ("Program looks good!", "rst")

    # Порожні поля в snapshot -> fallback тексту як rst
    view_empty_snapshot_fields = SimpleNamespace(
        _current_snapshot={"exception_rst": "  ", "warnings_rst": None},
        text=SimpleNamespace(get=lambda *_: "The code in main.py looks good"),
    )
    assert extract_assistant_payload(view_empty_snapshot_fields) == (
        "The code in main.py looks good",
        "rst",
    )

    # Немає тексту -> None
    view_empty = SimpleNamespace(
        _current_snapshot=None,
        text=SimpleNamespace(get=lambda *_: "Was it helpful or confusing?"),
    )
    assert extract_assistant_payload(view_empty) is None
