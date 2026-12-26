# What the numbers mean

## One historical turn

On November 30 a status question came **175.41 minutes** after the previous model response. [The call](docs/evidence/write.jpg) and [the opening of the reply](docs/evidence/answer.jpg) have the same trace ID, `6871a02bc9b6427ab49119785443dd64`. They come from a historical log imported with original timestamps.

```text
turn
├─ human.wait                         175.41 min away
└─ gen_ai.invoke_agent                58.42 s of agent work
   ├─ gen_ai.chat                     7.70 s for the first model call
   ├─ gen_ai.execute_tool             one span per completed lookup
   └─ …                               5 model and 5 tool calls in total
```

I deduplicate streamed response fragments by message ID and use the last cumulative usage record. Calls get start times from client request events when available. A missing start falls back to the turn start or the observation time. Tool time is measured from the recorded start or request until its result. The first call took only part of the 58.42 seconds.

The first call on Opus 5.5 used 4 fresh input tokens, 49,407 cache reads and 524,959 cache writes. That makes 574,370 inputs, plus 330 outputs. With standard list rates in USD per million, the write component is `524959 × 8 / 1000000 = 4.199672`. The full first call rounds to $4.22 and the full turn to $4.75. My plan is flat rate. These are estimates of list value. Neither the bill nor a counterfactual saving can be inferred.

I call a first model call cold if a previous time is known, its total input is over 20,000 and fewer than half of those inputs are cache reads. The historical call still read part of its cache. A model change, prefix change or eviction can also trigger the flag. The early [Sentry chart](docs/evidence/hour.jpg) uses “started from zero” as shorthand for this flag. Its y-axis is the average of `memory.cold` in one rolling chat. This observation motivated a controlled test.

## Timing experiment

On December 24 I started independent tool-free CLI sessions with Haiku 5.5. Each had a UUID at the front of its system prompt, the same book text and one follow-up. Each opening asked for a one-word acknowledgment. Each follow-up asked “any news?”. I used the reported input, cache read, cache write, output and API duration fields. Each conversation got exactly one follow-up, so earlier samples could not refresh later ones within the same session.

Round 1 swept 54 chats across a broad interval. Round 2 added 26, with finer spacing. Sessions ran concurrently and starts were staggered. [timings.json](docs/data/timings.json) has one row per follow-up. `planned` and `wait` are decimal minutes. The latter approximates API start using client completion minus reported API duration, bounded below by the time the client was invoked. It is measured from the end of the opening request. The provider's internal cache clock is unknown.

| Setting | Warm / cold | Last warm / first cold, estimated minutes | Median writes, warm / cold | Median reported API ms, warm / cold |
| --- | ---: | ---: | ---: | ---: |
| 1 hour | 22 / 28 | 60.13 / 60.18 | 34 / 53,745 | 2,221.5 / 2,178.5 |
| 5 minutes | 14 / 16 | 5.14 / 5.17 | 34 / 53,746 | 2,982.5 / 2,383 |

In this experiment all cold rows had zero cache reads and warm rows had a majority of input served by cache. The one-hour chart in Sentry filters `environment:book-test span.op:turn test.setting:1h test.round:2` and groups `avg(cache.written)` by `test.plan`. Its [18 trials](docs/evidence/book-hour.jpg) include two at 60.10 minutes with 34 writes each and two at 60.15 with 53,747 and 53,741. Group means are 34 and 53,744. Three seconds separate the **planned waits**. This does not measure exact expiration, establish causation for the historical response time or guarantee a result on another service.

[run_book.py](experiments/run_book.py) is the single-trial adaptation. Give it a UTF-8 text you have permission to send. This command is a **dry run**.

```sh
python experiments/run_book.py book.txt --ttl 1h --minutes 60.15
```

Adding `--live` uses your authenticated Claude Code CLI and sends the supplied text. It may incur charges. The runner checks the resolved model and observed cache duration and stops on a mismatch. It appends measured fields to `trials.jsonl`. You can send your own measurements to Sentry with `python experiments/book.py trials.jsonl` and a configured DSN. Passing several logs assigns one round per file. The original CLI session material stays private.

## The replay

I found 103 broad status-question candidates in historical cold turns after long gaps. Seven were unsuitable or had no usable answer. I labeled the remaining 96 and excluded 13 without usable external evidence for a replay. For each of the final 83, I used stored source excerpts and a snapshot of what was already known. Live websites would have introduced information from the future.

There are 60 update cases and 23 quiet cases. A per-case expression checks whether a visible excerpt contains a clue to the update. The quiet-case question is whether the agent marked anything as a priority. The two measures are different. This is a single-user retrospective with subjective labels, correlated questions and selected cases. A matching phrase can appear in misleading text.

| Display | Clues visible out of 60 | Quiet cases with a priority out of 23 |
| --- | ---: | ---: |
| Initial free-form agent | 11 | 18 |
| Unranked first 15 candidates, 300 characters | 51 | No priority feature |
| Sorter with short previews | 52 | 15 |
| Same sort, 300 characters per item | 59 | 15 |

The first agent had two errors, one on each type of case. The model could decide where to look. [Case 21](docs/evidence/failed-tool.jpg) failed in `look`. Only the private exception revealed the requested source was “Promotions page” instead of the offered “contest pages.” The [revised lookup](docs/evidence/fixed-tool.jpg) succeeded, but the ranking was still a false positive.

The revised code checks configured sources itself. It filters previously seen text, deduplicates, and sorts up to 60 candidates in batches of 20. A grammar constrains Qwen to nine category letters. An expected weight over available label probabilities gives a ranking score. The cutoff is 0.70, with at most three priorities and twelve other displayed items. Lower-ranked items can still contain the update.

The first scorer mistakenly inspected full strings. I corrected it to check the actual visible prefixes, 260 characters for a priority and 70 for other items. Then I rescored the **same rankings** with both widths set to 300. That surfaced seven more clues. Of the 59, 33 appeared in priorities and 26 elsewhere. The remaining clue was filtered as already known.

The unranked comparison uses the same unfamiliar candidates in source order. All eight gains over this baseline were among the 59 development cases. On the 24 other cases, both plain order and the expanded digest surfaced 16 of 16 update clues. I inspected results and changed display widths, so I make no blind-test or generalization claim. The replay measures a digest, not live source access. Medians of 14.4 s for the first agent and 1.6 s for the sorter exclude preparing the snapshots. They do different work.

[The public case rows](docs/data/replay.json) are anonymous projections. [The scorer](experiments/grade.py) shows the method. The private text and per-case keys are omitted. [verify.py](experiments/verify.py) checks the counts and timing summaries, but cannot independently relabel private history.

## The Conversations fix

The first [trace](docs/evidence/demo.jpg) contained a local model call that did not appear in [Conversations](docs/evidence/conversation-before.jpg). I had explicitly tagged the agent and set the ID on an isolation scope. With the Python SDK version used here, my manual child spans read the current scope when they end.

```python
with sentry_sdk.isolation_scope():
    sentry_sdk.get_current_scope().set_conversation_id(cid)
    # Start and finish this turn's spans here.
```

[scope_probe.py](experiments/scope_probe.py) compares both placements through a local SDK transport. The [new four-turn run](docs/evidence/conversation-after.jpg) reconciles to 568 + 542 = 1,110 tokens. The two red spans are the agent and the tool reporting the same [missing file](docs/evidence/mailbox-down.jpg). The recorded CLI events are in [session.json](docs/data/session.json). The site plays the delays relative to each question, excluding model startup. The obsolete hook shortcut footer was omitted. Output, tool counts, trace IDs and timing values otherwise retain the recording.

## Optional local hook

You can run the fictional demo without installing anything in the main agent. For the optional [UserPromptSubmit hook](https://code.claude.com/docs/en/hooks#userpromptsubmit), create your own `~/.doorman/config.json`. Replace the example paths with absolute paths you control. Never put the configuration file inside a project supplied by someone else.

```json
{
  "projects": ["/absolute/path/to/my-project"],
  "min_tokens": 50000,
  "files": {"mail": "/absolute/path/to/my-export.txt"},
  "pages": {"board": "https://example.org/"},
  "about": "I’m waiting for a shortlist and any change to the results date."
}
```

Use UTF-8 exports with one item per line. Pages are read as static HTML over HTTPS. Each feed has a 2 MB limit. Use only trusted URLs and keep exports current. A reachable login screen or stale export can still be misleading. The tool does not sign in to a mail service.

After testing the demo, merge a command hook like this into your existing user settings if desired. Use the absolute path of your virtual environment's Python executable and your own reviewed copy of `door.py`. Quote paths for the shell you use.

```json
{
  "hooks": {
    "UserPromptSubmit": [{
      "hooks": [{
        "type": "command",
        "command": "/absolute/path/to/.venv/bin/python /absolute/path/to/door.py",
        "timeout": 120
      }]
    }]
  }
}
```

Only registered working directories, a sufficiently large previous input, an elapsed cache interval and an exact short status phrase can trigger it. The last log page is a proxy. A previous five-minute write sets the shorter interval. An eligible prompt returns a block decision and displays the digest locally. Other prompts, including **Check for news in depth**, pass to the main agent. A nonblocking hook failure or timeout may also pass the prompt through. Remove only this command entry to disable it.

The local book stores hashes of four-word runs in your own home directory. A 60% overlap usually marks a line known. New recognized month-and-day dates can override this, but changes to digits, URLs or short phrases can be missed. Incomplete checks do not mark items read. A failed source, unreadable material, an unavailable sorter or overflow results in an explicit incomplete status. Use the main agent for anything consequential.

## Privacy

- Raw excerpts are sent to the local model. Doorman only accepts a loopback HTTP model endpoint, disables system proxies for model calls and refuses model redirects.
- With a Sentry DSN, the new agent emits counts, timing, model name, outcome, error type and a conversation ID. Its chat content fields hold count summaries. Source names, files, URLs and raw inbox contents are omitted. The optional watcher also sends bounded tool names, a hashed path identifier, usage, estimated values and selected status phrases. Choose a neutral value if you use `--person`.
- Earlier historical captures include a short approved answer opening. The released watcher sends a generic marker or length for replies. Hashed IDs can link turns. Treat local state and the Sentry project as private.
- The browser reader works independently of the hook. It processes an individual log in memory, skips malformed or oversized lines and reports totals. Use the local copy offline if you handle sensitive logs.

## Sources and attribution

- [Sentry Python SDK and Agent Tracing](https://docs.sentry.io/platforms/python/agent-tracing/) and [Conversations](https://docs.sentry.io/product/agents/conversations/). Screenshots are crops of the project's own Sentry traces and dashboards.
- [Pydantic AI](https://ai.pydantic.dev/), [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B), [Unsloth's GGUF](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF) and [llama.cpp](https://github.com/ggml-org/llama.cpp).
- [Model pricing](https://platform.claude.com/docs/en/about-claude/pricing). The project records the rates used for this experiment. The offline reader prices the two 5.5 models used in the story.
- [Alice’s Adventures in Wonderland by Lewis Carroll](https://www.gutenberg.org/ebooks/11), Project Gutenberg text, used for the timing study. The book and model weights are not redistributed.
- [Bricolage Grotesque](https://github.com/ateliertriay/bricolage), licensed under the [SIL Open Font License](docs/font/OFL.txt). The illustration and scenes use the project's Canvas code. The film uses an original script and synthetic narration.
