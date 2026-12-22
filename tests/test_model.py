"""The connected model: what it gets, what it may look up, and which of its sentences survive."""

import contextlib
import json
import stat
import subprocess
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from canopy import access, model
from canopy.model import Model, ModelError
from canopy.service import Canopy
from canopy.store import Store


class StandIn:
    """Speaks chat completions and says what a test wants, in order. The last reply repeats."""

    def __init__(self) -> None:
        self.replies: list[Any] = []
        self.heard: list[dict[str, Any]] = []
        self.headers: list[dict[str, str]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                outer.heard.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                outer.headers.append({**dict(self.headers.items()), "path": self.path})
                reply = outer.replies.pop(0) if len(outer.replies) > 1 else outer.replies[0]
                status, body = reply if isinstance(reply, tuple) else (200, {"choices": [{"message": reply}]})
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", body)
                self.end_headers()
                self.wfile.write(body.encode() if isinstance(body, str) else json.dumps(body).encode())

            def log_message(self, *_: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_port}/v1"


@pytest.fixture
def standin(monkeypatch: pytest.MonkeyPatch) -> Iterator[StandIn]:
    for name in ("URL", "NAME", "KEY"):
        monkeypatch.delenv(f"CANOPY_MODEL_{name}", raising=False)
    one = StandIn()
    threading.Thread(target=one.server.serve_forever, daemon=True).start()
    yield one
    one.server.shutdown()


def say(text: str) -> dict[str, Any]:
    return {"role": "assistant", "content": text}


def call(name: str, **given: object) -> dict[str, Any]:
    function = {"name": name, "arguments": json.dumps(given)}
    return {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": function}]}


def connected(canopy: Canopy, standin: StandIn) -> Canopy:
    model.save(canopy.store.folder, Model(standin.address, "test-model", "very-secret"))
    return canopy


def test_it_looks_things_up_and_points_at_places(canopy: Canopy, standin: StandIn) -> None:
    standin.replies = [
        call("look", question="what breaks if I change load_user?"),
        say("Only get_user [2] calls load_user [1] directly. The page reaches it through GET /api/users/{}."),
    ]
    told = connected(canopy, standin).explain("shop", "Who needs load_user?")
    assert told["looked"] == ["what breaks if I change load_user?"]
    assert told["left_out"] == 0
    assert told["lines"][0].startswith("Only get_user [1] calls load_user [2]")
    assert [p["label"] for p in told["places"]] == ["get_user", "load_user"]
    assert told["places"][0]["sub"] == "api, src/users.py:10"
    result = standin.heard[1]["messages"][-1]
    assert result["role"] == "tool"
    assert result["tool_call_id"] == "c1"


def test_invented_names_and_numbers_are_left_out(canopy: Canopy, standin: StandIn) -> None:
    standin.replies = [
        call("look", question="who uses load_user?"),
        say(
            "It starts in get_user [2]. Then charge_card() takes over. The file src/billing.py matters too. "
            "See also [99]. OrderService listens. POST /api/pay is next. That is all."
        ),
    ]
    told = connected(canopy, standin).explain("shop", "Who needs load_user?")
    assert told["lines"] == ["It starts in get_user [1]. That is all."]
    assert told["left_out"] == 5


def test_a_path_glued_together_from_known_words_is_not_known() -> None:
    shown = model.Shown()
    shown.add("[1] load_user | api, src/users.py:5 GET /api/users/{}")
    for name in ("src/users.py", "users.py", "GET /api/users/{id}.", "/api/users/{}", "load_user()", "Node.js"):
        assert name in shown, name
    for name in ("src/api.py", "src/load_user.py", "/users/src", "user", "GET /api/users/{id}/api", "load_user_api"):
        assert name not in shown, name


def test_a_name_from_a_failed_lookup_is_not_known(canopy: Canopy, standin: StandIn) -> None:
    standin.replies = [call("look", question="who uses charge_card?"), say("The function charge_card is used everywhere.")]
    told = connected(canopy, standin).explain("shop", "How do people pay?")
    assert told["lines"] == []
    assert told["left_out"] == 1


def test_no_source_code_and_no_folder_leaves(canopy: Canopy, standin: StandIn, tmp_path: Path) -> None:
    """Even if the repo lies on this machine, where agents get the calling lines."""
    (tmp_path / "api" / "src").mkdir(parents=True)
    (tmp_path / "api" / "src" / "users.py").write_text("x = load_user('hidden line')\n" * 30)
    source = canopy.store.sources("shop")[0]
    source.address = str(tmp_path / "api")
    canopy.store.save_source("shop", source)
    standin.replies = [
        call("look", question="what breaks if I change load_user?"),
        call("compare", work=[{"name": "one", "changes": ["load_user"]}, {"name": "two", "changes": ["get_user"]}]),
        call("open_changes"),
        call("search", word="user"),
        say("Done."),
    ]
    connected(canopy, standin).explain("shop", "Everything?")
    sent = json.dumps(standin.heard)
    assert "load_user" in sent
    assert "hidden line" not in sent
    assert str(tmp_path) not in sent


def test_a_number_means_exactly_that_place(canopy: Canopy, standin: StandIn) -> None:
    standin.replies = [
        call("search", word="load_user"),
        call("look", question="who uses load_user() [1] in src/store.py?"),
        call("look", question="who uses [77]?"),
        call("compare", work=[{"name": "a", "changes": ["[1]"]}, {"name": "b", "changes": ["get_user"]}]),
        say("Done."),
    ]
    told = connected(canopy, standin).explain("shop", "Who?")
    assert told["looked"][1] == "who uses api:src/store.py:5?"
    assert told["looked"][2] == "who uses [77]?"
    assert "get_user" in standin.heard[2]["messages"][-1]["content"]


def test_questions_with_numbers_stay_questions(canopy: Canopy) -> None:
    lookups = model.Lookups(canopy, "shop", "")
    lookups.places = [
        {"label": "GET /api/users/{}", "sub": "api, src/users.py", "ask": "GET /api/users/{}", "file": 0},
        {"label": "Vet.java", "sub": "api, src/Vet.java", "ask": "api:src/Vet.java", "file": 1},
    ]
    for written, wanted in {
        "who uses GET /api/users/{id} [1]?": "who uses GET /api/users/{} ?",
        "what does [2] call": "what does api:src/Vet.java call",
        "what breaks if I change vet [2]": "what breaks if I change api:src/Vet.java",
        "how does VetPage.show [1] reach [2]": "how does GET /api/users/{} reach api:src/Vet.java",
        "who uses load_user?": "who uses load_user?",
    }.items():
        assert lookups._exact(written).replace(" ?", "?") == wanted.replace(" ?", "?")


def test_numbers_in_a_row_are_checked_too() -> None:
    shown = model.Shown()
    assert model.check("Three of them [1, 3]. More [2-9]. All [1-3].", 3, shown) == (["Three of them [1][3]. All [1][2][3]."], 1)


def test_folders_can_be_opened(canopy: Canopy, standin: StandIn) -> None:
    standin.replies = [
        call("folder", repo="api", path=""),
        call("folder", repo="api", path="/src/"),
        call("folder", repo="nope", path=""),
        say("Look at users.py [1]."),
    ]
    told = connected(canopy, standin).explain("shop", "Where?")
    assert told["places"][0]["ask"] == "api:src/users.py"
    results = [m["content"] for m in standin.heard[-1]["messages"] if m["role"] == "tool"]
    assert "load_user" in results[0]
    assert "load_user" in results[1]
    assert "no files there" in results[2]


def test_it_only_sees_the_project_it_was_asked_in(canopy: Canopy, standin: StandIn) -> None:
    canopy.store.add_project("Secret")
    standin.replies = [call("look", question="who uses load_user?", project="shop", project_name="shop"), say("Nothing here.")]
    connected(canopy, standin).explain("secret", "What is in the shop?")
    assert "users.py" not in json.dumps(standin.heard)


def test_it_has_to_come_to_an_end(canopy: Canopy, standin: StandIn) -> None:
    standin.replies = [call("search", word="user")]
    with pytest.raises(ModelError, match="gave no answer"):
        connected(canopy, standin).explain("shop", "Loop?")
    assert len(standin.heard) == model.ROUNDS + 1
    assert standin.heard[-1]["tool_choice"] == "none"
    assert standin.heard[-1]["messages"][-1] == {"role": "user", "content": model.LAST}


@pytest.mark.parametrize("bad", ["{", "[]", '{"work": 3}', '{"work": [{"name": "x"}]}'])
def test_a_bad_lookup_goes_back_as_text(canopy: Canopy, standin: StandIn, bad: str) -> None:
    broken = call("compare")
    broken["tool_calls"][0]["function"]["arguments"] = bad
    standin.replies = [broken, say("Sorry.")]
    assert connected(canopy, standin).explain("shop", "Compare?")["lines"] == ["Sorry."]


def test_text_in_parts(canopy: Canopy, standin: StandIn) -> None:
    standin.replies = [{"role": "assistant", "content": [{"type": "reasoning", "text": "hm"}, {"type": "text", "text": "Fine."}]}]
    assert connected(canopy, standin).explain("shop", "Parts?")["lines"] == ["Fine."]


def test_the_key_stays_out_of_errors(canopy: Canopy, standin: StandIn) -> None:
    standin.replies = [(401, {"error": {"message": "Wrong key very-secret"}})]
    with pytest.raises(ModelError, match="401") as problem:
        connected(canopy, standin).explain("shop", "Hello?")
    assert "very-secret" not in str(problem.value)
    assert "Wrong key (key)" in str(problem.value)
    assert standin.headers[0]["Authorization"] == "Bearer very-secret"
    assert standin.headers[0]["path"] == "/v1/chat/completions"


def test_the_key_does_not_follow_a_redirect(canopy: Canopy, standin: StandIn) -> None:
    other = StandIn()
    other.replies = [say("Got it.")]
    threading.Thread(target=other.server.serve_forever, daemon=True).start()
    standin.replies = [(302, other.address)]
    with pytest.raises(ModelError, match="302"):
        connected(canopy, standin).explain("shop", "Hello?")
    other.server.shutdown()
    assert other.heard == []


def test_only_a_model_that_answers_is_saved(canopy: Canopy, standin: StandIn) -> None:
    standin.replies = [(400, "tools are not supported")]
    with pytest.raises(ModelError, match="tools are not supported"):
        canopy.set_model(standin.address, "test-model", "very-secret")
    assert canopy.model()["name"] == ""
    standin.replies = [say("ready")]
    with pytest.raises(ModelError, match="did not use the tool"):
        canopy.set_model(standin.address, "test-model", "very-secret")
    standin.replies = [call("search", word="ready")]
    assert canopy.set_model(standin.address, "test-model", "very-secret") == {
        "name": "test-model",
        "address": standin.address,
        "fixed": False,
    }
    assert stat.S_IMODE((canopy.store.folder / "model.json").stat().st_mode) == 0o600 or model.os.name == "nt"
    canopy.drop_model()
    with pytest.raises(ValueError, match="No model"):
        canopy.explain("shop", "Hello?")


@pytest.mark.parametrize(
    ("address", "name", "wanted"),
    [
        ("https://api.openai.com", "m", ("https://api.openai.com/v1", "m")),
        ("https://gateway.example.com/llm/v1/chat/completions", "m", ("https://gateway.example.com/llm/v1", "m")),
        ("https://adb-1.2.azuredatabricks.net", "m", ("https://adb-1.2.azuredatabricks.net/serving-endpoints", "m")),
        (
            "https://one.cloud.databricks.com/serving-endpoints/my-model/invocations",
            "",
            ("https://one.cloud.databricks.com/serving-endpoints", "my-model"),
        ),
        ("http://localhost:11434/v1/", "m", ("http://localhost:11434/v1", "m")),
    ],
)
def test_addresses_people_copy(address: str, name: str, wanted: tuple[str, str]) -> None:
    assert model.clean(address, name) == wanted


@pytest.mark.parametrize(
    "address",
    ["", "file:///etc/passwd", "http://gateway.example.com/v1", "https://key@example.com/v1", "https://x.example/v1?key=1"],
)
def test_addresses_that_are_refused(address: str) -> None:
    with pytest.raises(ValueError, match="https://"):
        model.clean(address, "m")


def test_a_shared_canopy_takes_its_model_from_the_setup_only(canopy: Canopy, standin: StandIn) -> None:
    needed = {
        "CANOPY_URL": "https://canopy.example.com",
        "CANOPY_LOGIN_ISSUER": "https://id.example.com",
        "CANOPY_LOGIN_CLIENT_ID": "c",
        "CANOPY_LOGIN_CLIENT_SECRET": "s",
        "CANOPY_SECRET": "x" * 32,
        "CANOPY_MODEL_URL": standin.address,
    }
    with pytest.raises(ValueError, match="CANOPY_MODEL_NAME"):
        access.setup(needed)
    setup = access.setup({**needed, "CANOPY_MODEL_NAME": "test-model", "CANOPY_MODEL_KEY": "very-secret"})
    assert "very-secret" not in repr(setup)
    shared = Canopy(canopy.store, setup)
    standin.replies = [say("Fine.")]
    with pytest.raises(ValueError, match="No model"):
        shared.explain("shop", "Hello?")
    shared.allow_model("shop", True)
    assert shared.explain("shop", "Hello?")["lines"] == ["Fine."]
    for change in (lambda: shared.set_model("https://evil.example/v1", "m"), shared.drop_model):
        with pytest.raises(ValueError, match="Whoever runs this Canopy"):
            change()


def test_what_the_check_lets_through_and_what_not() -> None:
    shown = model.Shown()
    shown.add("[1] load_user | api, src/users.py:5")
    shown.add("[2] Vet.save | rest, src/main/Vet.java:40 GET /api/users/{}")
    good = [
        "It lives in src/users.py:5, on line 5.",
        "Vet.save() writes it, see Vet.java.",
        "The API is built with FastAPI, Next.js and MongoDB.",
        "Das ist z.B. bei load_user so, d.h. nur dort.",
        "About 1.5x more, i.e. not much.",
        "The route GET /api/users/{id} reaches it.",
    ]
    made_up = [
        "See [here](https://evil.example/login).",
        "Es ruft http://evil.example/x auf.",
        "Visit www.evil.example now.",
        "It touches src/users.py:99.",
        "Look at src/users.py, line 999.",
        "It needs MY_SECRET_KEY.",
        "Payment.charge does it.",
        "Payments::charge does it.",
        "The class com.acme.billing.Invoice does it.",
        "It calls payments.charge() first.",
    ]
    assert [s for s in good if model.check(s, 2, shown) != ([s], 0)] == []
    assert [s for s in made_up if model.check(s, 2, shown) != ([], 1)] == []


def test_hearing_its_own_words_does_not_make_them_known(canopy: Canopy, standin: StandIn) -> None:
    work = [{"name": "charge_card", "changes": ["src/billing.py", "OrderService.pay"]}, {"name": "b", "changes": ["load_user"]}]
    standin.replies = [
        call("compare", work=work),
        say("Check src/billing.py first. OrderService.pay is next. Then charge_card. And load_user is real."),
    ]
    told = connected(canopy, standin).explain("shop", "Which first?")
    assert told["lines"] == ["And load_user is real."]
    assert told["left_out"] == 3


@pytest.mark.parametrize("calls", [["x"], "abc", 5, {"a": 1}, [{"function": {"name": "search", "arguments": "{}"}}]])
def test_broken_calls_do_not_break_canopy(canopy: Canopy, standin: StandIn, calls: object) -> None:
    standin.replies = [{"role": "assistant", "content": "Fine.", "tool_calls": calls}, say("Fine.")]
    assert connected(canopy, standin).explain("shop", "Hello?")["lines"] == ["Fine."]


@pytest.mark.parametrize("piece", ["a/", "a-", "a.", "`a", "[1"])
def test_a_huge_answer_is_checked_quickly(piece: str) -> None:
    start = time.monotonic()
    model.check(piece * 200_000, 3, model.Shown())
    model.check(f"{piece * 140} " * 2_000, 3, model.Shown())
    assert time.monotonic() - start < 2


def test_a_dripping_service_runs_out_of_time(canopy: Canopy, standin: StandIn, monkeypatch: pytest.MonkeyPatch) -> None:
    def drip(handler: Any) -> None:  # noqa: ANN401
        handler.send_response(200)
        handler.end_headers()
        with contextlib.suppress(OSError):
            for _ in range(100):
                handler.wfile.write(b" ")
                handler.wfile.flush()
                time.sleep(0.1)

    monkeypatch.setattr(standin.server.RequestHandlerClass, "do_POST", drip)
    monkeypatch.setattr(model, "WAIT", 1)
    start = time.monotonic()
    with pytest.raises(ModelError, match="too long"):
        connected(canopy, standin).explain("shop", "Hello?")
    assert time.monotonic() - start < 4


def test_a_cut_error_does_not_keep_half_a_key(canopy: Canopy, standin: StandIn) -> None:
    for length in range(840, 900, 5):
        standin.replies = [(400, "x" * length + "very-secret")]
        with pytest.raises(ModelError) as problem:
            connected(canopy, standin).explain("shop", "Hello?")
        assert "very" not in str(problem.value)


def test_a_place_with_spaces_can_be_asked_about(tmp_path: Path) -> None:
    folder = tmp_path / "my repo"
    (folder / "src").mkdir(parents=True)
    (folder / "src/my file.py").write_text("def load():\n    return 1\n\n\ndef show():\n    return load()\n")
    for args in (["init", "-q"], ["add", "."], ["-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-qm", "x"]):
        subprocess.run(["git", *args], cwd=folder, check=True)
    canopy = Canopy(Store(tmp_path / "home"))
    project = canopy.store.add_project("Spaces")
    source = canopy.add(project, str(folder))[0]
    assert canopy.read(project, source.key).state == "ready"
    answer = canopy.ask(project, "who uses my repo:src/my file.py:1?")
    assert [r["name"] for r in answer["roots"]] == ["load"]
    assert [h["name"] for h in answer["hits"]] == ["show"]
