"""Tests for voice commands: spoken forms, skills, and the Command Key."""
import importlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy  # noqa: E402,F401  (loaded before sys.modules is patched: it can't load twice)
from test_recording import FakeKeyboard  # noqa: E402
from voicecore import config, router, skills  # noqa: E402
from voicecore.ui_server import COMMAND_KEYS, TRIGGER_PRESETS, UiBridge  # noqa: E402

CFG = {"cdp_port": 1}


class Commands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.browser = mock.Mock()
        self.browser.tabs.return_value = [{"id": "1", "title": "t", "url": "u"}]
        self.browser.eval_js.return_value = "ok"
        self.apps = []
        for p in (mock.patch.object(config, "APPDATA", Path(tmp.name)),
                  mock.patch.object(router, "browser", self.browser),
                  mock.patch.object(router, "_last_url", ""),
                  mock.patch.object(skills, "open_app", self.apps.append)):
            p.start()
            self.addCleanup(p.stop)

    def say(self, heard, **kw):
        return router.run(router.from_speech(heard), CFG, **kw)

    def opened(self):
        return self.browser.new_tab.call_args.args[1]

    def add_skill(self, name, text):
        skills.user_dir().mkdir(exist_ok=True)
        (skills.user_dir() / name).write_text(text, encoding="utf-8")


class SpokenFormTests(Commands):
    def test_english_with_whisper_punctuation(self):
        for heard in ("Next tab.", "Go back.", "Volume up!", "What time is it?", "Scroll down."):
            self.assertTrue(self.say(heard).ok, heard)

    def test_hindi_in_devanagari(self):
        for heard in ("अगला टैब", "पिछला टैब।", "नया टैब", "टैब बंद करो", "वापस जाओ", "ऊपर", "सबसे ऊपर", "सबसे नीचे",
                      "आवाज़ बढ़ाओ", "आवाज कम करो", "गाना चलाओ", "कितने बजे हैं", "बड़ा करो", "छोटा करो", "ढूँढो पायथन"):
            self.assertTrue(self.say(heard).ok, heard)
        self.say("यूट्यूब खोल दो")
        self.assertEqual(self.opened(), "https://www.youtube.com")
        self.say("कैलकुलेटर खोलो")
        self.assertEqual(self.apps, ["calculator"])
        self.say("हैकर न्यूज़ खोलो")
        self.assertEqual(self.opened(), "https://news.ycombinator.com")

    def test_open_again(self):
        self.assertFalse(self.say("Open that again.").ok)
        self.say("Open GitHub.")
        self.say("new tab")
        for heard in ("Open that again.", "वापस खोलो"):
            self.browser.new_tab.reset_mock()
            self.assertTrue(self.say(heard).ok, heard)
            self.assertEqual(self.opened(), "https://github.com")


class SkillTests(Commands):
    def test_built_in(self):
        self.say("Open Notepad.")
        self.assertEqual(self.apps, ["notepad"])
        self.say("stack overflow kholo")
        self.assertEqual(self.opened(), "https://stackoverflow.com")
        self.say("hacker news rust & go")
        self.assertEqual(self.opened(), "https://hn.algolia.com/?q=rust%20%26%20go")
        self.assertFalse(self.say("notepad is a nice app").ok)

    def test_built_in_triggers_leave_other_commands_alone(self):
        triggers = {t for s in skills.BUILTIN for t in s.triggers}
        self.assertFalse(triggers & set(router.SITES))
        self.say("settings kholo")
        self.assertEqual(self.opened(), "chrome://settings")

    def test_dictation_does_not_use_skills(self):
        self.assertFalse(self.say("Hacker news is down today.", use_skills=False).ok)
        self.browser.new_tab.assert_not_called()

    def test_user_skill_wins_and_bad_files_are_reported(self):
        self.add_skill("a.toml", '\ufefftriggers = ["Open Notepad"]\n[action]\ntype = "speak"\nspoken = "mine"\n')
        self.add_skill("off.toml", 'enabled = false\ntriggers = ["calculator"]\n[action]\ntype = "speak"\n')
        self.add_skill("exec.toml", 'triggers = ["zzz"]\n[action]\ntype = "exec"\ntarget = "cmd.exe"\n')
        self.add_skill("app.toml", 'triggers = ["zzz"]\n[action]\ntype = "open_app"\napp = "cmd.exe"\n')
        self.add_skill("file.toml", 'triggers = ["zzz"]\n[action]\nurl = "file:///C:/x.exe"\n')
        self.add_skill("broken.toml", "not toml")
        self.assertEqual(self.say("open notepad").spoken, "mine")
        self.assertEqual(self.apps, [])
        self.say("calculator")
        self.assertEqual(self.apps, ["calculator"])
        problems = skills.load_user()[1]
        self.assertEqual([p.split(":")[0] for p in problems], ["app.toml", "broken.toml", "exec.toml", "file.toml"])
        self.assertFalse(self.say("zzz").ok)

    def test_example_in_the_docs_is_valid(self):
        doc = (Path(__file__).resolve().parents[2] / "docs/COMMANDS.md").read_text(encoding="utf-8")
        skill = skills.parse(doc.split("```toml\n")[1].split("```")[0])
        self.assertEqual(skill.match("cricket score today"), "today")


class CommandKeySettingTests(Commands):
    def test_change_and_turn_off(self):
        cfg = config.load("t")
        self.assertEqual(cfg["command_hotkey"], "ctrl+alt+b")
        changed = mock.Mock()
        bridge = UiBridge("t", cfg, on_hotkey_change=changed)
        self.assertEqual(bridge.handle("set_command_key", {"key": "ctrl+alt+r"})["label"], "Ctrl+Alt+R")
        bridge.handle("set_command_key", {"key": ""})
        self.assertEqual(config.load("t")["command_hotkey"], "")
        self.assertEqual(changed.call_count, 2)
        with self.assertRaises(ValueError):
            bridge.handle("set_command_key", {"key": 'x"\nmode = "cloud'})

    def test_presets_do_not_clash(self):
        self.assertFalse({k["key"] for k in COMMAND_KEYS} & {k["key"] for k in TRIGGER_PRESETS})


class CommandKeyTests(Commands):
    """The real remii.py handlers, with a fake keyboard, microphone and tray."""

    def setUp(self):
        super().setUp()
        kb = self.kb = FakeKeyboard()
        self.down = {"ctrl", "alt"}
        kb.is_pressed = lambda k: k in self.down
        pil = {m: types.ModuleType(m) for m in ("PIL", "PIL.Image", "PIL.ImageDraw", "pystray")}
        pil["PIL"].Image, pil["PIL"].ImageDraw = pil["PIL.Image"], pil["PIL.ImageDraw"]
        pil["PIL.Image"].Image = object
        with mock.patch.dict(sys.modules, {**pil, "keyboard": kb}):
            for m in ("remii", "voicecore.app"):
                sys.modules.pop(m, None)
            self.remii = r = importlib.import_module("remii")
        self.addCleanup(sys.modules.pop, "remii", None)
        self.addCleanup(sys.modules.pop, "voicecore.app", None)
        self.mic = mock.Mock()
        self.mic.stop_and_read.return_value = b"\x00\x10" * 16000
        r._state["mic"] = self.mic
        self.now = 0.0
        self.tray = r.TrayApp.__new__(r.TrayApp)
        self.tray._hooks = []
        self.tray._dispatch = types.SimpleNamespace(submit=lambda fn, *a: fn(*a))
        self.tray.set_state = self.tray.notify = mock.Mock()
        cfg = self.cfg = {**config.DEFAULTS, **CFG, "voice_feedback": False, "max_recording_seconds": 0}
        for kind, name in (("dictation", "key"), ("command", "command")):
            setattr(self.tray, f"on_{name}_press",
                    lambda at, k=kind: r.on_press_gesture(self.tray, cfg, at=self.now, kind=k))
            setattr(self.tray, f"on_{name}_release",
                    lambda at, k=kind: r.on_release_gesture(self.tray, cfg, at=self.now, kind=k))
        self.tray.on_escape = lambda: r.on_escape_gesture(self.tray, cfg)
        self.tray._bind_hotkey("ctrl+alt+space", "ctrl+alt+b")
        self.heard, self.typed, self.log = "Open YouTube.", [], []
        delivery = types.SimpleNamespace(set_clipboard=lambda t: None, type_text=self.typed.append)
        import voicecore
        for p in (mock.patch.object(r, "_transcribe", lambda *a: self.heard),
                  mock.patch.object(r, "load_dictionary", lambda: []),
                  mock.patch.object(r.history, "append", lambda app, e: self.log.append(e)),
                  mock.patch.object(r.threading, "Thread",
                                    lambda target, args=(), daemon=None: types.SimpleNamespace(start=lambda: target(*args))),
                  mock.patch.object(voicecore, "delivery", delivery, create=True),
                  mock.patch.dict(sys.modules, {"voicecore.delivery": delivery})):
            p.start()
            self.addCleanup(p.stop)

    def hold(self, key):
        self.kb.send(key, "down")
        self.now += 1
        self.kb.send(key, "up")
        self.now += 1

    def test_each_key_does_its_own_job(self):
        self.hold("b")
        self.assertEqual(self.opened(), "https://www.youtube.com")
        self.assertEqual(self.typed, [])
        self.hold("space")
        self.assertEqual(self.typed, ["Open YouTube."])
        self.assertEqual(self.browser.new_tab.call_count, 1)

    def test_unknown_command_is_not_typed(self):
        self.heard = "Please write to my boss."
        self.hold("b")
        self.heard = "Mera kaam karo."
        self.hold("b")
        self.assertEqual(self.typed, [])
        self.assertFalse(self.log[-1]["ok"])

    def test_plain_b_does_nothing(self):
        self.down = set()
        self.hold("b")
        self.mic.start.assert_not_called()

    def test_other_key_is_ignored_during_a_recording(self):
        self.kb.send("space", "down")
        self.now += 1
        self.hold("b")
        self.mic.start.assert_called_once()
        self.assertEqual(self.typed, [])
        self.kb.send("space", "up")
        self.assertEqual(self.typed, ["Open YouTube."])

    def test_hands_free_and_escape(self):
        self.kb.send("b", "down"); self.kb.send("b", "up")
        self.kb.send("b", "down"); self.kb.send("b", "up")
        self.now += 5
        self.kb.send("esc", "down")
        self.assertIsNone(self.remii._state["capturing"])
        self.browser.new_tab.assert_not_called()
        self.hold("b")
        self.browser.new_tab.assert_called_once()

    def test_off_and_shared_trigger_key(self):
        self.tray.set_hotkeys("ctrl+alt+space", "")
        self.hold("b")
        self.mic.start.assert_not_called()
        self.tray.set_hotkeys("ctrl+space", "ctrl+alt+space")  # hand-edited config
        self.hold("space")
        self.assertEqual(self.browser.new_tab.call_count, 1)
        self.tray.set_hotkeys("ctrl+alt+space", "ctrl+alt+b")
        self.assertEqual(len(self.kb.store["space"]), 1)


if __name__ == "__main__":
    unittest.main()
