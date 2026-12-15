import pytest

from prsweep.config import ConfigError, load_config


def test_defaults_without_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = load_config()
    assert config.include_owned is True
    assert config.include_authored is True
    assert config.stale_after_days == 7
    assert config.watchers == {}


def test_settings_and_watch_entry(tmp_path):
    path = tmp_path / "prsweep.toml"
    path.write_text(
        """
[settings]
include_authored = false
stale_after_days = 14

[[watch]]
repo = "PyCalendar/icalendar"
pr = 2208
paused = true
note = "ai-suspicion"
""",
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.include_authored is False
    assert config.stale_after_days == 14
    watcher = config.watchers[("pycalendar/icalendar", 2208)]
    assert watcher.paused is True
    assert watcher.note == "ai-suspicion"
    assert config.path == path


@pytest.mark.parametrize(
    "content",
    [
        "this is = [not toml",
        "[settings]\nstale_after_days = 'soon'\n",
        "[settings]\nstale_after_days = -1\n",
        "[[watch]]\npr = 2208\n",
        "settings = 5\n",
    ],
)
def test_invalid_config_raises_config_error(tmp_path, content):
    path = tmp_path / "prsweep.toml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)
