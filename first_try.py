"""First try, kept because it failed: a small agent that plans for itself.

It gets two tools (read the last page, look at a source), a clear instruction, and has to say in its own words
whether anything is new. See the post for what its traces showed. The version that works is doorman.py.
"""

import os
from dataclasses import dataclass, field

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

MODEL = os.environ.get("DOORMAN_MODEL", "qwen3.5-4b")
URL = os.environ.get("DOORMAN_URL", "http://127.0.0.1:8093/v1")


@dataclass
class Door:
    last_page: str  # what the big agent told the person before it went quiet
    sources: dict = field(default_factory=dict)  # name -> text, or name -> function that fetches the text
    looked: list = field(default_factory=list)


class Verdict(BaseModel):
    new: bool = Field(description="true if something happened that the person does not know yet")
    line: str = Field(description="one short sentence for the person")


RULES = """You are the doorman of a big AI agent. The big agent is asleep and very expensive to wake.
A person comes back after some hours and asks a short question like "any news?".
1. Read the last page: it says what the person already knows.
2. Look at every source.
3. Decide: did anything happen that the person does not know yet?
Then give your verdict: new = false and "Nothing new.", or new = true and one short sentence that names the new thing."""


def build(rules=RULES):
    model = OpenAIChatModel(MODEL, provider=OpenAIProvider(base_url=URL, api_key="none"))
    agent = Agent(
        model,
        name="doorman",
        instructions=rules,
        output_type=Verdict,
        deps_type=Door,
        retries=2,
        model_settings=dict(
            temperature=0.1,
            seed=7,
            max_tokens=int(os.environ.get("DOORMAN_MAX", "4000")),
            extra_body=dict(top_k=50, repeat_penalty=1.1),
        ),
    )

    @agent.tool
    def read_last_page(ctx: RunContext[Door]) -> str:
        """Read the last page the big agent left: what the person already knows."""
        return ctx.deps.last_page

    @agent.tool
    def look(ctx: RunContext[Door], source: str) -> str:
        """Look at one source right now and return its text."""
        ctx.deps.looked.append(source)
        s = ctx.deps.sources[source]
        return s() if callable(s) else s

    return agent


def ask(agent, question, door):
    names = ", ".join(door.sources)
    return agent.run_sync(f"{question}\n\n(Sources you can look at: {names})", deps=door)


def trace(dsn):
    """Model and tool spans from the Pydantic AI integration alone."""
    import sentry_sdk
    from sentry_sdk.integrations.openai import OpenAIIntegration
    from sentry_sdk.integrations.pydantic_ai import PydanticAIIntegration

    sentry_sdk.init(
        dsn=dsn or "",
        traces_sample_rate=1,
        environment="first-try",
        release="doorman@0.1",
        server_name="laptop",
        default_integrations=False,
        integrations=[PydanticAIIntegration()],
        disabled_integrations=[OpenAIIntegration()],
        data_collection={"gen_ai": {"inputs": False, "outputs": False}},
    )


if __name__ == "__main__":
    from urllib.parse import urlsplit

    import sentry_sdk

    import demo

    if urlsplit(URL).hostname not in {"localhost", "::1", "127.0.0.1"}:
        raise ValueError("Use a local model for this example")
    demo.ready()
    trace(os.environ.get("SENTRY_DSN"))
    # Fictional inputs. A new run need not reproduce the historical failure.
    state = Door(last_page=demo.BASE, sources={"board": demo.BASE + "\n" + demo.JUNK, "mail": demo.NEWS})
    try:
        print(ask(build(), "any news?", state).output)
    finally:
        print("Requested sources:", state.looked)
        sentry_sdk.flush(10)
