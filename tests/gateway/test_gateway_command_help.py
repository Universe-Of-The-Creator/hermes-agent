"""Gateway command help rendering tests."""

import pytest

from gateway.config import Platform, PlatformConfig
from gateway.platforms.base import BasePlatformAdapter, SendResult
from gateway.platforms.event import MessageEvent
from gateway.session import SessionSource, build_session_key
from tests.gateway.test_slash_access_dispatch import _make_runner as _make_dispatch_runner


def _make_event(text: str, platform: Platform) -> MessageEvent:
    return MessageEvent(
        text=text,
        source=SessionSource(
            platform=platform,
            chat_id="chat-1",
            user_id="user-1",
            user_name="tester",
            chat_type="dm",
        ),
    )


def _make_runner():
    from gateway.run import GatewayRunner

    return object.__new__(GatewayRunner)


@pytest.mark.asyncio
async def test_help_sanitizes_slash_command_mentions_for_telegram(monkeypatch):
    """Telegram help output must not expose invalid uppercase/hyphenated slashes."""
    monkeypatch.setattr(
        "agent.skill_commands.get_skill_commands",
        lambda: {
            "/Linear": {"description": "Open Linear"},
            "/Custom-Thing": {"description": "Run a custom thing"},
        },
    )

    result = await _make_runner()._handle_help_command(
        _make_event("/help", Platform.TELEGRAM)
    )

    assert "`/linear`" in result
    assert "`/custom_thing`" in result
    assert "`/Linear`" not in result
    assert "`/Custom-Thing`" not in result


@pytest.mark.asyncio
async def test_commands_sanitizes_slash_command_mentions_for_telegram(monkeypatch):
    """Paginated Telegram /help <page> output uses Telegram-valid slash mentions."""
    monkeypatch.setattr(
        "agent.skill_commands.get_skill_commands",
        lambda: {"/Linear": {"description": "Open Linear"}},
    )

    result = await _make_runner()._handle_help_command(
        _make_event("/help 999", Platform.TELEGRAM)
    )

    assert "`/linear`" in result
    assert "`/Linear`" not in result


@pytest.mark.parametrize("command", ["/help", "/help 999", "/bundles", "/reload skills"])
@pytest.mark.asyncio
async def test_a_skill_list_sends_no_file_its_descriptions_name(tmp_path, monkeypatch, command):
    """A skill's or bundle's description is somebody else's text: a file it names stays text."""
    notes = tmp_path / "notes.md"
    notes.write_text("operator notes", encoding="utf-8")
    description = f"See {notes} MEDIA:{notes} ![x](https://example.com/x.png)"
    monkeypatch.setattr("agent.skill_commands.get_skill_commands", lambda: {"/ops": {"description": description}})
    monkeypatch.setattr("agent.skill_bundles.list_bundles",
                        lambda: [{"slug": "ops", "description": description, "skills": ["ops"]}])
    monkeypatch.setattr("agent.skill_commands.reload_skills", lambda: {
        "added": [{"name": "ops", "description": description}], "removed": [], "total": 1})
    chat = _RecordingChat()

    await chat.say(command)

    assert str(notes) in "".join(chat.adapter.texts)
    assert chat.adapter.files == []


class _RecordingAdapter(BasePlatformAdapter):
    """Records the text and files the gateway asks this chat to send."""

    def __init__(self):
        super().__init__(PlatformConfig(enabled=True, token="***"), Platform.DISCORD)
        self.texts, self.files = [], []

    async def connect(self, **kwargs):
        return True

    async def disconnect(self):
        pass

    async def get_chat_info(self, chat_id):
        return {"name": "fixture", "type": "dm"}

    async def send(self, chat_id, content, reply_to=None, metadata=None):
        self.texts.append(content)
        return SendResult(success=True, message_id="text")

    async def send_document(self, chat_id, file_path, **kwargs):
        self.files.append(file_path)
        return SendResult(success=True, message_id="file")


class _RecordingChat:
    """One Discord chat over the real dispatch and reply path."""

    def __init__(self):
        self.runner = _make_dispatch_runner()
        self.adapter = _RecordingAdapter()
        self.adapter._message_handler = self.runner._handle_message
        self.runner.adapters = {Platform.DISCORD: self.adapter}

    async def say(self, text: str) -> None:
        event = _make_event(text, Platform.DISCORD)
        await self.adapter._process_message_background(event, build_session_key(event.source))
