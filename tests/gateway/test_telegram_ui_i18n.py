"""Telegram-native UI localization and callback-contract tests."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agent import i18n
from gateway.config import Platform, PlatformConfig
import gateway.run as gateway_run
import plugins.platforms.telegram.adapter as telegram_adapter
from plugins.platforms.telegram.adapter import TelegramAdapter


def _make_adapter() -> TelegramAdapter:
    adapter = TelegramAdapter(PlatformConfig(enabled=True, token="test-token"))
    adapter._bot = AsyncMock()
    adapter._app = MagicMock()
    return adapter


def _button_rows(markup) -> list[list[tuple[str, str]]]:
    rows = getattr(markup, "inline_keyboard", markup)
    return [
        [(getattr(button, "text", None), getattr(button, "callback_data", None)) for button in row]
        for row in rows
    ]


@pytest.fixture(autouse=True)
def _reset_i18n(monkeypatch):
    monkeypatch.delenv("HERMES_LANGUAGE", raising=False)
    i18n.reset_language_cache()
    monkeypatch.setattr(
        telegram_adapter,
        "InlineKeyboardButton",
        lambda text, callback_data: SimpleNamespace(
            text=text, callback_data=callback_data
        ),
    )
    monkeypatch.setattr(telegram_adapter, "InlineKeyboardMarkup", lambda rows: rows)
    yield
    i18n.reset_language_cache()


@pytest.mark.asyncio
async def test_russian_exec_approval_localizes_html_chrome_and_keeps_callback_data(monkeypatch):
    monkeypatch.setenv("HERMES_LANGUAGE", "ru")
    adapter = _make_adapter()
    adapter._bot.send_message = AsyncMock(return_value=SimpleNamespace(message_id=42))

    result = await adapter.send_exec_approval(
        chat_id="12345",
        command='echo "<unsafe>"',
        session_key="session-key",
        description="dangerous <reason>",
    )

    assert result.success is True
    kwargs = adapter._bot.send_message.call_args.kwargs
    assert "Требуется подтверждение команды" in kwargs["text"]
    assert "&lt;unsafe&gt;" in kwargs["text"]
    assert "&lt;reason&gt;" in kwargs["text"]
    assert _button_rows(kwargs["reply_markup"]) == [
        [("✅ Разрешить один раз", "ea:once:1"), ("✅ Разрешить для сеанса", "ea:session:1")],
        [("✅ Разрешать всегда", "ea:always:1"), ("❌ Отклонить", "ea:deny:1")],
    ]


@pytest.mark.asyncio
async def test_russian_slash_confirm_localizes_buttons_without_changing_callbacks(monkeypatch):
    monkeypatch.setenv("HERMES_LANGUAGE", "ru")
    adapter = _make_adapter()
    adapter._bot.send_message = AsyncMock(return_value=SimpleNamespace(message_id=43))

    result = await adapter.send_slash_confirm(
        chat_id="12345",
        title="ignored by Telegram renderer",
        message="/reload-mcp [expensive]",
        session_key="session-key",
        confirm_id="confirm-1",
    )

    assert result.success is True
    rows = _button_rows(adapter._bot.send_message.call_args.kwargs["reply_markup"])
    assert rows == [
        [("✅ Одобрить один раз", "sc:once:confirm-1"), ("🔒 Всегда одобрять", "sc:always:confirm-1")],
        [("❌ Отменить", "sc:cancel:confirm-1")],
    ]


@pytest.mark.asyncio
async def test_russian_slash_confirm_localizes_prompt_body(monkeypatch):
    monkeypatch.setenv("HERMES_LANGUAGE", "ru")
    captured = {}

    async def request_slash_confirm(**kwargs):
        captured.update(kwargs)
        return None

    runner = SimpleNamespace(
        _read_user_config=lambda: {"approvals": {"destructive_slash_confirm": True}},
        _session_key_for_source=lambda _source: "session-key",
        _typed_command_prefix_for=lambda _platform: "/",
        _request_slash_confirm=request_slash_confirm,
    )
    event = SimpleNamespace(
        source=SimpleNamespace(platform=Platform.TELEGRAM),
    )

    await gateway_run.GatewayRunner._maybe_confirm_destructive_slash(
        runner,
        event=event,
        command="clear",
        title="Clear conversation",
        detail="This discards history.",
        execute=AsyncMock(),
    )

    assert "Подтвердите /clear" in captured["message"]
    assert "Одобрить один раз" in captured["message"]
    assert "Always Approve" not in captured["message"]


@pytest.mark.asyncio
async def test_russian_update_prompt_localizes_heading_default_and_buttons(monkeypatch):
    monkeypatch.setenv("HERMES_LANGUAGE", "ru")
    adapter = _make_adapter()
    adapter._bot.send_message = AsyncMock(return_value=SimpleNamespace(message_id=44))

    result = await adapter.send_update_prompt(
        chat_id="12345",
        prompt="Restore [changes]",
        default="yes",
    )

    assert result.success is True
    kwargs = adapter._bot.send_message.call_args.kwargs
    assert "Для обновления требуется ваш ответ" in kwargs["text"]
    assert "по умолчанию: yes" in kwargs["text"]
    assert "Restore \\[changes\\]" in kwargs["text"]
    assert _button_rows(kwargs["reply_markup"]) == [
        [("✓ Да", "update_prompt:y"), ("✗ Нет", "update_prompt:n")]
    ]


@pytest.mark.asyncio
async def test_russian_clarify_localizes_other_button_and_escapes_html(monkeypatch):
    monkeypatch.setenv("HERMES_LANGUAGE", "ru")
    adapter = _make_adapter()
    adapter._bot.send_message = AsyncMock(return_value=SimpleNamespace(message_id=45))

    result = await adapter.send_clarify(
        chat_id="12345",
        question="<Pick one>",
        choices=["one"],
        clarify_id="clarify-1",
        session_key="session-key",
    )

    assert result.success is True
    kwargs = adapter._bot.send_message.call_args.kwargs
    assert "&lt;Pick one&gt;" in kwargs["text"]
    assert _button_rows(kwargs["reply_markup"])[-1] == [
        ("✏️ Другой вариант (введите ответ)", "cl:clarify-1:other")
    ]


def test_russian_model_picker_pagination_controls_are_localized(monkeypatch):
    monkeypatch.setenv("HERMES_LANGUAGE", "ru")
    adapter = _make_adapter()
    providers = [
        {
            "slug": f"provider_{index}",
            "name": f"Provider {index}",
            "models": [],
            "total_models": 1,
        }
        for index in range(11)
    ]

    keyboards = [adapter._build_provider_keyboard(providers, page)[0] for page in (0, 1)]
    labels = [
        label
        for keyboard in keyboards
        for row in _button_rows(keyboard)
        for label, _ in row
    ]

    assert "◀ Назад" in labels
    assert "Далее ▶" in labels
    assert "✗ Отмена" in labels


@pytest.mark.asyncio
async def test_russian_model_picker_localizes_static_copy_but_not_model_identifiers(monkeypatch):
    monkeypatch.setenv("HERMES_LANGUAGE", "ru")
    adapter = _make_adapter()
    adapter._bot.send_message = AsyncMock(return_value=SimpleNamespace(message_id=46))

    result = await adapter.send_model_picker(
        chat_id="12345",
        providers=[
            {
                "slug": "provider_one",
                "name": "Provider One",
                "models": ["provider_one/model_v1"],
                "total_models": 1,
                "is_current": True,
            }
        ],
        current_model="provider_one/model_v1",
        current_provider="provider_one",
        session_key="session-key",
        on_model_selected=AsyncMock(),
    )

    assert result.success is True
    text = adapter._bot.send_message.call_args.kwargs["text"]
    assert "Настройки модели" in text
    assert "Выберите провайдера" in text
    assert "`provider_one/model_v1`" in text


def test_russian_reasoning_choice_labels_are_localized(monkeypatch):
    monkeypatch.setenv("HERMES_LANGUAGE", "ru")
    runner = object.__new__(gateway_run.GatewayRunner)

    choices = runner._reasoning_picker_choices("medium")

    assert choices[0]["label"] == "none — отключить рассуждения"
    assert choices[-3]["label"] == "reset — сбросить переопределение сессии"
    assert choices[-2]["label"] == "показывать рассуждения в ответах"
    assert choices[-1]["label"] == "скрывать рассуждения в ответах"


@pytest.mark.asyncio
async def test_russian_choice_picker_callback_localizes_toast(monkeypatch):
    monkeypatch.setenv("HERMES_LANGUAGE", "ru")
    adapter = _make_adapter()
    query = AsyncMock()

    await adapter._handle_choice_picker_callback(query, "cp:0", "12345")

    query.answer.assert_awaited_once_with(text="Срок выбора истёк — снова выполните команду.")


@pytest.mark.asyncio
async def test_russian_approval_callback_localizes_toast_and_message(monkeypatch):
    monkeypatch.setenv("HERMES_LANGUAGE", "ru")
    adapter = _make_adapter()
    adapter._approval_state[1] = "session-key"

    query = AsyncMock()
    query.data = "ea:once:1"
    query.message = MagicMock()
    query.message.chat_id = 12345
    query.from_user = MagicMock()
    query.from_user.id = "123"
    query.from_user.first_name = "Алиса_1"
    update = SimpleNamespace(callback_query=query)

    with patch.dict(os.environ, {"TELEGRAM_ALLOWED_USERS": "*"}, clear=False):
        with patch("tools.approval.resolve_gateway_approval", return_value=1):
            await adapter._handle_callback_query(update, MagicMock())

    assert query.answer.await_args.kwargs["text"] == "✅ Разрешено один раз"
    edit_text = query.edit_message_text.await_args.kwargs["text"]
    assert "Разрешено один раз" in edit_text
    assert "Алиса\\_1" in edit_text


def test_profile_runtime_scope_binds_language_to_the_routed_profile(tmp_path, monkeypatch):
    """Gateway profile scopes make t() resolve the routed profile's language."""
    monkeypatch.delenv("HERMES_LANGUAGE", raising=False)
    profile_home = tmp_path / "profile"
    profile_home.mkdir()
    (profile_home / "config.yaml").write_text(
        "display:\n  language: ru\n", encoding="utf-8"
    )

    from gateway.run import _profile_runtime_scope

    with _profile_runtime_scope(profile_home):
        assert i18n.get_language() == "ru"
        assert i18n.t("telegram_ui.model.select_provider") == "Выберите провайдера:"


def test_owner_profile_language_does_not_leak_between_telegram_adapters(tmp_path, monkeypatch):
    """Secondary adapter callbacks use their owner profile, not cached language."""
    ru_home = tmp_path / "ru-profile"
    en_home = tmp_path / "en-profile"
    ru_home.mkdir()
    en_home.mkdir()
    (ru_home / "config.yaml").write_text("display:\n  language: ru\n", encoding="utf-8")
    (en_home / "config.yaml").write_text("display:\n  language: en\n", encoding="utf-8")

    homes = {"ru-profile": ru_home, "en-profile": en_home}
    monkeypatch.setattr("hermes_cli.profiles.get_profile_dir", homes.__getitem__)

    ru_adapter = _make_adapter()
    ru_adapter._owner_profile = "ru-profile"
    en_adapter = _make_adapter()
    en_adapter._owner_profile = "en-profile"

    assert ru_adapter._telegram_ui_text("model.select_provider") == "Выберите провайдера:"
    assert en_adapter._telegram_ui_text("model.select_provider") == "Select a provider:"


def test_russian_approval_text_fallback_localizes_only_telegram_chrome(monkeypatch):
    monkeypatch.setenv("HERMES_LANGUAGE", "ru")

    text = gateway_run._format_exec_approval_fallback(
        "echo [safe]",
        "dangerous <reason>",
        "/",
        platform=Platform.TELEGRAM,
    )

    assert "Для выполнения опасной команды требуется подтверждение" in text
    assert "Ответьте `/approve`" in text
    assert "dangerous <reason>" in text


def test_missing_russian_telegram_ui_key_falls_back_to_english(tmp_path, monkeypatch):
    locales = tmp_path / "locales"
    locales.mkdir()
    (locales / "en.yaml").write_text(
        "telegram_ui:\n  example: English fallback\n", encoding="utf-8"
    )
    (locales / "ru.yaml").write_text(
        "telegram_ui: {}\n", encoding="utf-8"
    )
    monkeypatch.setattr(i18n, "_locales_dir", lambda: locales)
    i18n.reset_language_cache()

    assert i18n.t("telegram_ui.example", lang="ru") == "English fallback"


def test_english_is_the_explicit_default_for_telegram_ui(monkeypatch):
    monkeypatch.setenv("HERMES_LANGUAGE", "en")
    adapter = _make_adapter()

    assert adapter._telegram_ui_text("model.header") == "⚙ *Model Configuration*"
    assert adapter._telegram_ui_text("approval.allow_once") == "✅ Allow Once"
