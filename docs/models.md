# The models

Ariel uses three. Only the first has to be set up by hand.

| What for | Model | Where it runs |
|---|---|---|
| Thinking and looking at the screen | [Qwen4-35B-A3B GSQ-RCO](https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF), IQ3_S | your own server, or an API |
| Quick speech recognition | SenseVoice-Small | on the Mac; downloaded at the first start (228 MB) |
| Exact speech recognition (optional) | [Qwen3-ASR-1.7B 8-bit](https://huggingface.co/mlx-community/Qwen3-ASR-1.7B-8bit) | `scripts/setup_models.sh`, Apple silicon only |

## The thinking model

Any server with the OpenAI chat interface, pictures and tool calls will do. Set `base_url`, `model` and `dialect` under `[llm]` in `config.toml`. The prompts were tuned for Qwen4, so expect to adjust them for another model.

What it was built and measured with:

- [oMLX](https://github.com/jundot/omlx) 0.8.6rc1 on port 8000, with [Splash](https://github.com/incoai/splash) 1.9.1 as its engine
- the IQ3_S file, the BF16 n-gram table and the BF16 `mmproj` from the page above
- the draft model [Qwen4-35B-A3B-DFlash2](https://huggingface.co/incoai/Qwen4-35B-A3B-DFlash2), which makes writing faster

**Memory:** the weights take about 18 GB. Splash also keeps old conversations in memory; here it stood at 44 to 46 GB, on a Mac with 96 GB. Set a lower limit if you have less. The n-gram table (41 GB) stays on the disk. The speech models take another 5 GB or so.

If `base_url` is `http://127.0.0.1:8000…` and no key is set, Ariel reads the key of your local oMLX from `~/.omlx/settings.json` (or `~/oMLX/state/settings.json`) and sends it to that local address only. For another server, put the key in `.env.local` (see `.env.example`).

Not tried: Macs with less than 96 GB, other engines.

## The model on another Mac of yours

A laptop can run all of Ariel and leave only the thinking to the Mac at home, for example over [Tailscale](https://tailscale.com). **Written and tested with made-up servers, not yet used on a real laptop.**

- At home: put `scripts/image_dedup_proxy.py` before the model server, so that each picture is sent only once: `.venv/bin/python scripts/image_dedup_proxy.py --host <the address of this Mac in your own network> --port 8002`. Never open the port to the internet.
- On the laptop, in `config.toml`: the same address of home in `base_url` and in `own_server`, `start_command` empty.

## Claude Haiku instead

```bash
scripts/switch_brain.sh haiku    # back again: scripts/switch_brain.sh qwen
```

It needs `ANTHROPIC_API_KEY`, or a key in the login keychain under the name `ariel-anthropic` (`security add-generic-password -s ariel-anthropic -a ariel -w` asks for it). **Every request then sends a picture of your screen to Anthropic, with the names of open apps and windows, the text in the box and the talk since you switched, and costs money** (about $0.002 a job in our tests). While Ariel waits for something on the screen, each change there is such a request. What was said to the local model before is forgotten when you switch, not sent. Your voice stays on the Mac.
