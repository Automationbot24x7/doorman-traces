# Doorman

**I asked “Any news?”** The reply began “Nothing new, bro.” In Sentry, the first model call showed **524,959 tokens written to cache**.

[Watch the 74-second film](https://automationbot24x7.github.io/doorman-traces/?watch) · [Replay the four checks](https://automationbot24x7.github.io/doorman-traces/#desk) · [Explore 80 measured chats](https://automationbot24x7.github.io/doorman-traces/#test) · [Read the methods](METHODS.md)

[![The visitor, the doorman, and the sleeping giant](docs/cover.png)](https://automationbot24x7.github.io/doorman-traces/)

Doorman is a small local agent for checking a few known sources after a long pause. Python checks every configured source. Qwen3.5-4B assigns one of nine categories to each unfamiliar item. The program ranks and quotes those items. If a source is missing, it says **Check incomplete.** The person decides whether to ask the main agent.

This is a [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02) project. The public demo needs no login. Its interactive replay uses [recorded output](docs/data/session.json) from the real model with a fictional mailbox. The story animation is an illustration.

## What to try first

1. [Open the desk](https://automationbot24x7.github.io/doorman-traces/#desk) and select **Ask again**. There are still two lookups, but nothing needs ranking.
2. Select **Lose mail access**. Both this turn and the previous one used zero model tokens. Only one was a complete check.
3. Select **Restore mail**. The change in the results date reaches the reader.
4. Compare the [before](docs/evidence/conversation-before.jpg) and [after](docs/evidence/conversation-after.jpg) views in Sentry. An instrumentation bug originally hid both model calls from Conversations.

| Recorded turn | Model input + output | Agent time | Result |
| --- | ---: | ---: | --- |
| [Arrival](docs/evidence/trace-arrival.jpg) | 559 + 9 | 2.135 s | Shortlist notice |
| [Repeat](docs/evidence/trace-repeat.jpg) | 0 + 0 | 0.011 s | No changes detected |
| [Missing mailbox](docs/evidence/trace-outage.jpg) | 0 + 0 | 0.006 s | Incomplete |
| [Recovery](docs/evidence/trace-recovery.jpg) | 537 + 5 | 0.747 s | New date |

Click a row label to see the matching Sentry trace. These are local check times on one laptop with the server ready. The clock includes setting up the trace around the agent span, so it runs slightly longer than the agent alone. A cold model load, reading a real conversation log and sending the trace can take additional time. Local inference used no hosted model API. Hardware and electricity still have a cost.

## Try the two zero-token checks

Use Python 3.12 or later. The first command needs only the standard library.

```sh
python experiments/verify.py
python -m venv .venv
```

Activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in a POSIX shell. From the repository root, run the following.

```sh
python -m pip install -r requirements.txt
python demo.py --proof
```

This runs the actual Doorman code on two temporary files. Both sources are familiar. Then the mailbox is removed and the same question is asked again. There is no model download, account, or upload. The [checker](experiments/two_zeros.py) reads the Sentry Python SDK's output in memory. It checks the conversation ID, tool parents, errors and agent outcome against what the caller saw.

```text
Case     Board   Mail                Chats   Tokens   Outcome
repeat   ok      ok                  0       0        unchanged
outage   ok      FileNotFoundError   0       0        incomplete
```

Use `python demo.py --proof --json` to see the fresh trace IDs and results. [Compare the recorded pair](https://automationbot24x7.github.io/doorman-traces/?turn=outage#compare) to the new run.

## Check the instrumentation and tests

```sh
python experiments/scope_probe.py
python -m unittest discover -s tests -v
```

The probe uses the actual Sentry SDK and an in-memory transport. On 3.1.0 the first run lacks the conversation ID on the manual tool and chat spans. The second run puts the ID on the current scope. All three agent-related spans carry it.

For the optional browser tests, use a recent Node.js version with native ES modules and Web Streams. No npm install is needed.

```sh
node --test tests/reader.test.mjs
python -m http.server 8080 --bind 127.0.0.1 --directory docs
```

Open [the local site](http://127.0.0.1:8080/) or [the local log reader](http://127.0.0.1:8080/check.html). The reader accepts one Claude Code JSONL conversation and includes a fictional sample. Its scripts have no network access.

## Run the real model

Get [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13683) and [the Q4_K_M GGUF](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/blob/main/Qwen3.5-4B-Q4_K_M.gguf). The recording used the Vulkan build on Windows. The weights are about 2.74 GB and are separate from the repository. Use a trusted local machine.

```sh
llama-server -m Qwen3.5-4B-Q4_K_M.gguf --host 127.0.0.1 --port 8093 --alias qwen3.5-4b --no-ui --cors-origins localhost -c 24576 -np 1 -t 6 -ngl 99 --jinja
```

Adjust GPU offload for your machine. In a second terminal with the virtual environment active, run the four-turn test.

```sh
python demo.py
python demo.py --json
python demo.py --case outage
```

The model endpoint defaults to `http://127.0.0.1:8093/v1`. To change the local port, set `DOORMAN_URL`. The model alias is `DOORMAN_MODEL`. The server must support the grammar and log probabilities used by llama.cpp.

### Send a run to your own Sentry project

Set `SENTRY_DSN` in the environment for this shell and run `python demo.py`. Leave it unset to work offline. The demo prints its conversation ID and trace IDs. In Sentry, select the `lantern-demo` environment, find the conversation, then open the model and tool spans. Expect four traces, eight `look` calls and two chat calls when both changed items are detected. A missing mailbox should produce a red tool and a red agent.

![A fresh Sentry conversation with the child spans attached](docs/evidence/conversation-after.jpg)

To try the earlier free-form agent, install `requirements-first-try.txt` in your environment and run `python first_try.py`. It uses Pydantic AI and its Sentry integration. The example uses fictional inputs. A rerun can choose different tools and words.

## Connect a real conversation, optionally

The demo never installs a hook or edits any account settings. The [setup guide](METHODS.md#optional-local-hook) covers the input format, trusted home configuration, local state, timeouts and how to bypass the hook.

[watch.py](watch.py) reads local JSONL logs. With your own DSN set, point it at **one log you have permission to trace**.

```sh
python watch.py path/to/your.jsonl --since 2 --env history
python watch.py path/to/your.jsonl --live --hours 1 --remind
```

The first command imports turns whose prompts were in the past two days. The second follows new activity for an hour and optionally prints a local notice near minute 50. No keep-alive requests are sent. Inspect the [data sent to Sentry](METHODS.md#privacy) before using either.

## Where the work lives

- [doorman.py](doorman.py) checks the sources, calls the local model and emits manual agent, tool and model spans.
- [door.py](door.py) is the optional prompt hook. [demo.py](demo.py) is the isolated runnable example.
- [experiments](experiments) contains the SDK probe, the book experiment, the display scorer and the public data checks.
- [docs](docs) contains the no-build site, original canvas scenes, [narrated film](docs/doorman.mp4), [transcript](https://automationbot24x7.github.io/doorman-traces/transcript.html), data and cropped Sentry captures.

## Credits and scope

Work on this entry began December 24, 2026. The coding agent and earlier chat logs were existing inputs. The watcher, Doorman, experiment, replay study and illustrated demo were made for this challenge. The idea and review were mine. I used AI assistance for coding and drafting. The narration is synthetic.

See [methods and attribution](METHODS.md#sources-and-attribution) for the model, harnesses, rates, book and font. The data in this repository excludes personal messages and the original private source material.
