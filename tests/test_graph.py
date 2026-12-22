from canopy import ask
from canopy.bundle import Bundle, File, Symbol
from canopy.graph import Graph
from canopy.shapes import Answer
from conftest import api, web


def names(answer: Answer) -> list[str]:
    return [hit["name"] for hit in answer["hits"]]


def test_a_change_reaches_the_other_repo_through_the_route(graph: Graph) -> None:
    found = ask.answer(graph, "What breaks if I change load_user?")
    assert names(found) == ["get_user", "useUser", "Profile"]
    assert [hit["route"] for hit in found["hits"]] == ["", "GET /api/users/{}", ""]
    assert [(group["repo"], group["count"]) for group in found["groups"]] == [("web", 2), ("api", 1)]


def test_the_same_place_can_be_named_in_many_ways(graph: Graph) -> None:
    for text in ("GET /api/users/{id}", "get_user", "src/users.py", "users.py:12", "api:src/users.py:10-11", "users"):
        target = graph.resolve(text)
        assert target, text
        assert 0 in target.roots, text


def test_who_uses_it_stops_at_the_first_step(graph: Graph) -> None:
    assert names(ask.answer(graph, "who uses load_user?")) == ["get_user"]


def test_the_way_between_two_things(graph: Graph) -> None:
    found = ask.answer(graph, "How does Profile reach load_user?")
    assert found["kind"] == "path"
    assert names(found) == ["get_user", "useUser", "Profile"]


def test_an_unknown_name_says_so(graph: Graph) -> None:
    found = ask.answer(graph, "What breaks if I change flux_capacitor?")
    assert found["kind"] == "none"
    assert not found["hits"]


def test_routes_without_a_caller(graph: Graph) -> None:
    assert [row["label"] for row in ask.answer(graph, "Which routes does nobody call?")["rows"]] == ["GET /health"]


def test_questions_the_way_agents_ask_them(graph: Graph) -> None:
    """Taken from real runs. Each of these once got an answer about something else."""
    for question in (
        "call chain from Profile to load_user",
        "Trace the path between Profile and load_user, with file and line",
        "How does Profile eventually end up in load_user?",
        "Profile -> load_user",
    ):
        assert names(ask.answer(graph, question)) == ["get_user", "useUser", "Profile"], question
    for question in (
        "Which REST endpoints are never called by the web app?",
        "routes without any callers",
        "is there an uncalled endpoint",
    ):
        assert ask.answer(graph, question)["title"].startswith("1 route nothing"), question
    assert "useUser" in names(ask.answer(graph, "Which files call load_user, directly or through a service?"))


def test_a_lost_end_is_named(graph: Graph) -> None:
    found = ask.answer(graph, "call chain from Profile to flux_capacitor")
    assert (found["kind"], found["title"]) == ("none", "I could not find flux_capacitor in the map")


def test_an_ordinary_word_in_a_long_sentence_is_not_a_function() -> None:
    files = [File("a.py", "python", False)]
    symbols = [Symbol("worker", 0, 1, 9, "function"), Symbol("finish_lease", 0, 10, 19, "function")]
    graph = Graph([Bundle("one", "", "", "", "", files=files, symbols=symbols)])
    found = ask.answer(graph, "Which code does a worker call when the lease is complete?")
    assert found["kind"] == "list"
    assert "finish_lease" in [row["label"] for row in found["rows"]]
    assert ask.answer(graph, "who calls worker?")["label"] == "worker"
    assert ask.answer(graph, "who calls `worker` when some lease is complete?")["label"] == "worker"


def test_strange_questions_do_not_crash(graph: Graph) -> None:
    for question in (
        "",
        "?",
        "   ",
        "((((",
        "how does reach",
        "what breaks if I change",
        "\\",
        "GET",
        "/",
        ".:1",
        "x" * 5000,
        "ä" * 40,
    ):
        assert ask.answer(graph, question)["title"]
        assert ask.answer(Graph([]), question)["title"]


def test_a_bundle_survives_the_disk() -> None:
    assert Bundle.load(api().dump()) == api()


def test_a_path_question_tries_everything_with_that_name() -> None:
    files = [File("a.py", "python", False), File("b.py", "python", False), File("c.py", "python", False)]
    symbols = [Symbol("start", 0, 1, 9, "function"), Symbol("Keeper", 1, 1, 9, "class"), Symbol("Keeper", 2, 1, 9, "class")]
    popular = [Symbol(f"other{i}", 1, 20 + i, 20 + i, "function") for i in range(3)]
    bundle = Bundle("one", "", "", "", "", files=files, symbols=symbols + popular, edges=[(0, 2), (3, 1), (4, 1), (5, 1)])
    found = ask.answer(Graph([bundle]), "how does start reach Keeper?")
    assert (found["kind"], names(found)) == ("path", ["start"])
    assert found["roots"][0]["path"] == "c.py"


def test_an_address_with_another_base_path_is_found_and_says_so(graph: Graph) -> None:
    for typed in ("GET /v1/api/users/{id}", "/users/{id}"):
        found = ask.answer(graph, f"What breaks if I change {typed}?")
        assert found["title"].startswith("Changing GET /api/users/{}")
        assert f"The map has no {typed}" in found["text"]
        assert graph.resolve(typed) is None, "comparing work must not guess"
    assert ask.answer(graph, "GET /v1/{id}")["kind"] in ("list", "none")


def test_links_that_are_not_sure_explain_themselves() -> None:
    twin = api()
    twin.repo = "api-two"
    found = ask.answer(Graph([api(), twin, web()]), "how does web connect to api?")
    assert [row["sure"] for row in found["rows"]] == [False]
    assert "several repos serve the same address" in found["text"]
