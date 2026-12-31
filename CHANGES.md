# What was changed from MiniSkydive

Start: [MiniSkydive](https://github.com/MiG-NJU/MiniSkydive) at commit `ea8252910b`. To see every line: `git diff ea8252910b`. Up to 30 December 2026 it was changed piece by piece; on 31 December most of it was written anew around what had proved itself. The steps between are not published.

**What it does differently**
- **The model decides** (`agent/brain.py`, `agent/steps.py`). It has the whole conversation (up to 200,000 tokens), the screen and what macOS reports after each step. Only a short black list asks first (`actions/guard.py`).
- **Nothing goes out before the user has said so** (`sending.py`): whether a sentence is an order to send is asked of the model, about that sentence alone.
- **Whoever touches the mouse or keyboard has it** (`actions/hands.py`); Ariel stops.
- **It asks macOS instead of guessing from a picture**: which control is under the pointer, what stands in the field and where the caret is (`actions/mac.py`, `actions/fields.py`), whether something plays (`actions/media.py`), which windows and displays there are (`actions/screens.py`).
- **It waits by watching** (`Steps._watch`): only the window that matters, and always how it was beside how it is.
- **It works while you still speak** (`agent/ahead.py`): it listens, looks and thinks, and does nothing before the sentence is over (`endpoint.py`, `api/voice_turn.py`).
- **A second, more exact speech model** checks the quick one's draft (`audio/asr.py`, `audio/qwen_worker.py`); only the learned voice counts (`audio/voice_id.py`); your own words and names in `my_words.json` (`local_words.py`).
- **The user's own commands** (`actions/commands.py`, `my_commands.txt`, a window in the menu): the model chooses one, and never writes one.
- **Dictation into Codex** with ⌘D (`api/dictation.py`, `proofread.py`).
- **Local Qwen or Claude Haiku** as the brain (`llm/client.py`, `llm/claude.py`), or the model of another Mac of yours. `OPENAI_BASE_URL` and `OPENAI_API_KEY` are not read, since they are usually set for another program.
- **The Mac app** (`app/`): a small ball instead of the bar, a new icon and name, its own bundle identifier, a microphone and screen capture that survive device changes, muting while another app records, opening at login. Typed text goes out as text, without any key that is held (fn+A used to give the keyboard to the Dock).
- `bench/`, `tests/`, `docs/`, `config.toml`: new or written anew.

**What the original has and this has not**: Windows, Linux and Android, the phone page, live voice models, the plugin and the MCP interface, SkyDive-Arena, a model that draws on the screen (you still can), the shell tool, several modes. Please use [the original](https://github.com/MiG-NJU/MiniSkydive) for them.
