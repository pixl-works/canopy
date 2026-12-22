from canopy import ask
from canopy.bundle import Bundle, Call, File, Route, Symbol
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
    for text in (
        "GET /api/users/{id}",
        "get_user",
        "src/users.py",
        "users.py:12",
        "api:src/users.py:10-11",
        "users",
        "src\\users.py:12",
    ):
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
        assert ask.answer(graph, question)["title"].startswith("1 route without a caller"), question
    assert "useUser" in names(ask.answer(graph, "Which files call load_user, directly or through a service?"))


def test_what_a_thing_calls_is_the_other_direction(graph: Graph) -> None:
    for question in (
        "what does get_user call?",
        "What does get_user depend on",
        "which functions does get_user use?",
        "what is called by get_user",
    ):
        found = ask.answer(graph, question)
        assert [row["label"] for row in found["rows"]] == ["load_user"], question
        assert found["title"] == "get_user calls or uses 1 thing"
    assert names(ask.answer(graph, "who calls load_user?")) == ["get_user"]
    assert "GET /api/users/{}" in ask.answer(graph, "what does useUser call")["rows"][0]["sub"]


def test_other_ways_to_ask_what_a_thing_calls(graph: Graph) -> None:
    for question in (
        "what does get_user directly call?",
        "what does get_user call directly?",
        "what functions does get_user call?",
        "what does get_user call in this project?",
        "what does get_user lean on?",
        "what does the get_user function use?",
        "show me what get_user calls",
        "Tell me what the function get_user uses",
        "What does the Python function get_user call?",
        "What does the helper get_user in users.py call?",
        "what would the method get_user in this project need?",
        "get_user calls what?",
        "What does get_user really depend upon?",
    ):
        assert ask.answer(graph, question)["title"].endswith("get_user calls or uses 1 thing"), question
    for question in (
        "who calls load_user?",
        "what code calls load_user?",
        "where do we use load_user?",
        "what does anyone call load_user for?",
        "which functions can call load_user?",
        "who uses load_user in store.py?",
        "does anything call load_user?",
    ):
        assert names(ask.answer(graph, question)) == ["get_user"], question
    assert ask.answer(graph, "what do most files lean on?")["title"].startswith("The files most others")


def test_the_class_somebody_names_wins_over_a_folder_of_that_name() -> None:
    one = Bundle("one", "", "", "", "", files=[File(f"src/shop/{n}.py", "python", False) for n in ("service", "words")])
    one.symbols = [Symbol("Shop", 0, 1, 20, "class"), Symbol("read", 0, 5, 9, "method")]
    one.symbols += [Symbol("Words", 1, 1, 20, "class"), Symbol("read", 1, 5, 9, "method"), Symbol("scan", 1, 30, 39, "function")]
    one.edges = [(4, 3)]
    graph = Graph([one])
    for name, file in (("Shop.read", "service"), ("shop.read", "service"), ("Words.read", "words"), ("service.read", "service")):
        target = graph.resolve(name)
        assert target
        assert graph.about(target.roots[0])["path"] == f"src/shop/{file}.py", name
    for name in ("ervice.read", "Missing.service.read"):
        assert graph.resolve(name) is None, name
        for question in (f"who calls {name}?", f"what does {name} call?", f"how does {name} reach scan?"):
            assert f"The map has no {name}" in ask.answer(graph, question)["text"], question


def test_an_owner_nobody_knows_is_not_swallowed(graph: Graph) -> None:
    found = ask.answer(graph, "who calls MissingClass.load_user?")
    assert found["label"] == "load_user"
    assert found["text"].startswith("The map has no MissingClass.load_user, so this is load_user")
    assert graph.resolve("MissingClass.load_user") is None, "comparing work never guesses"
    assert graph.resolve("store.load_user")


def test_a_guess_stays_a_guess_in_every_answer() -> None:
    api = Bundle("api", "", "", "", "", files=[File("api.py", "python", False)], symbols=[Symbol("pay", 0, 1, 9, "function")])
    api.routes = [Route("GET", "/v1/shop/payments", 0, 0, 1)]
    web = Bundle("web", "", "", "", "", files=[File("web.ts", "typescript", False)])
    web.symbols = [Symbol("usePay", 0, 1, 9, "function"), Symbol("Page", 0, 10, 19, "function")]
    web.calls = [Call("GET", "/shop/payments", 0, 0, 2)]
    web.edges = [(1, 0)]
    found = ask.answer(Graph([api, web]), "what breaks if I change pay?")
    assert [(h["name"], h.get("sure", True)) for h in found["hits"]] == [("usePay", False), ("Page", False)]
    outwards = ask.answer(Graph([api, web]), "what does usePay call?")
    assert [row.get("sure") for row in outwards["rows"]] == [False]
    assert "This is not sure" in outwards["text"]
    assert "All of them are not sure: an address fits only in part, or more than one repo serves it." in found["text"]


def test_a_named_owner_is_never_swapped_for_a_namesake() -> None:
    one = Bundle("one", "", "", "", "", files=[File(f"{n}.py", "python", False) for n in ("app", "cli", "service")])
    one.symbols = [Symbol("main", 0, 1, 9, "function"), Symbol("ask", 1, 1, 9, "function"), Symbol("ask", 2, 1, 9, "function")]
    one.symbols += [Symbol("other", 0, 20, 29, "function")]
    one.edges = [(0, 2), (3, 1)]
    graph = Graph([one])
    assert ask.answer(graph, "how does main reach cli.ask?")["title"] == "No known path between main and cli.ask"
    for start, file in (("main", "service.py"), ("other", "cli.py")):
        found = ask.answer(graph, f"how does {start} reach ask?")
        assert found["roots"][0]["path"] == file
    swapped = [ask.answer(graph, f"how does {start} reach ask?")["text"] for start in ("main", "other")]
    assert sum("Several things share these names." in text for text in swapped) == 1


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
