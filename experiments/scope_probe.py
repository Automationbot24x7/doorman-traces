"""Compare conversation grouping on manual spans, entirely in memory.

No models, external services, files or real keys. The SDK writes actual span
envelopes into a Transport that never opens a network connection.
"""

import json
from importlib.metadata import version

import sentry_sdk
from sentry_sdk import traces
from sentry_sdk.transport import Transport

CID = "gen_ai.conversation.id"


class Recorder(Transport):
    def __init__(self):
        super().__init__()
        self.spans = []

    def capture_envelope(self, envelope):
        for item in envelope.items:
            if item.headers.get("type") == "span":
                self.spans.extend(json.loads(item.get_bytes())["items"])


def local_client():
    out = Recorder()
    sentry_sdk.init(
        dsn="http://local@127.0.0.1/1",
        transport=out,
        default_integrations=False,
        traces_sample_rate=1.0,
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},
        server_name="offline",
    )
    return out


def attributes(span):
    return {k: v["value"] for k, v in span["attributes"].items()}


def probe(current):
    out = local_client()
    with sentry_sdk.isolation_scope() as isolated:
        target = sentry_sdk.get_current_scope() if current else isolated
        target.set_conversation_id("lantern")
        traces.new_trace()
        with traces.start_span("any news?", parent_span=None, attributes={"sentry.op": "turn"}):
            with traces.start_span(
                "invoke_agent doorman",
                attributes={
                    CID: "lantern",
                    "sentry.op": "gen_ai.invoke_agent",
                    "gen_ai.operation.name": "invoke_agent",
                    "gen_ai.agent.name": "doorman",
                },
            ):
                for op in ("execute_tool", "chat"):
                    with sentry_sdk.start_span(
                        name=op, attributes={"sentry.op": "gen_ai." + op, "gen_ai.operation.name": op}
                    ):
                        pass
    sentry_sdk.flush()
    return {
        s["name"]: attributes(s).get(CID) for s in out.spans if attributes(s).get("gen_ai.operation.name")
    }


if __name__ == "__main__":
    print("sentry-sdk", version("sentry-sdk"))
    for mode in (False, True):
        table = probe(mode)
        print("current" if mode else "isolation", table)
        if mode:
            assert len(table) == 3 and all(v == "lantern" for v in table.values())
