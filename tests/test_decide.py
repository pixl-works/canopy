from canopy import decide
from canopy.bundle import Change, Touched
from canopy.graph import Graph
from canopy.service import Canopy


def verdict(graph: Graph, one: list[str], two: list[str]) -> decide.Verdict:
    return decide.compare(graph, decide.from_targets(graph, "one", one), decide.from_targets(graph, "two", two))


def test_the_same_function_is_a_clash(graph: Graph) -> None:
    assert verdict(graph, ["load_user"], ["src/store.py:7"]).verdict == "clash"


def test_a_link_through_a_route_says_who_builds_on_whom(graph: Graph) -> None:
    found = verdict(graph, ["Profile"], ["GET /api/users/{}"])
    assert (found.verdict, found.steps, found.first) == ("linked", 2, "two")
    assert "GET /api/users/{}" in found.why


def test_nothing_in_common_is_never_called_safe(graph: Graph) -> None:
    found = verdict(graph, ["Profile"], ["unrelated"])
    assert found.verdict == "none"
    assert "safe" not in found.why.lower()


def test_work_the_map_cannot_place_is_unknown_and_in_no_wave(graph: Graph) -> None:
    works = [decide.from_targets(graph, "new", ["new_thing.py"]), decide.from_targets(graph, "old", ["load_user"])]
    found = decide.compare_all(graph, works)
    assert [v.verdict for v in found] == ["unknown"]
    assert decide.waves(works, found) == [["old"]]


def test_what_others_build_on_comes_first(graph: Graph) -> None:
    works = [
        decide.from_targets(graph, name, [target])
        for name, target in (("page", "Profile"), ("api", "get_user"), ("other", "unrelated"))
    ]
    waves = decide.waves(works, decide.compare_all(graph, works))
    assert waves[0] == ["api", "other"]
    assert waves[1] == ["page"]


def test_every_piece_of_work_lands_in_exactly_one_wave_even_in_a_circle(graph: Graph) -> None:
    works = [decide.from_targets(graph, name, ["load_user"]) for name in "abcd"]
    circle = [decide.Verdict(a, b, "linked", "", 1, a) for a, b in ("ab", "bc", "cd", "da")]
    waves = decide.waves(works, circle)
    assert sorted(name for wave in waves for name in wave) == list("abcd")
    assert not any({v.a, v.b} <= set(wave) for wave in waves for v in circle)


def test_two_migrations_clash_in_one_repo_only(graph: Graph) -> None:
    def add(repo: int, name: str) -> decide.Work:
        file = Touched(f"db/migrations/{name}.sql", 5, 0, "new", [])
        return decide.from_change(graph, repo, Change(name, name, "branch", 0, [file]))

    assert decide.compare(graph, add(0, "001"), add(0, "002")).verdict == "clash"
    assert decide.compare(graph, add(0, "001"), add(1, "002")).verdict != "clash"


def test_open_changes_are_sorted_by_size_and_carry_facts(canopy: Canopy) -> None:
    found = canopy.changes("shop")
    assert [look.lines for look in found["changes"]] == sorted((look.lines for look in found["changes"]), reverse=True)
    first = found["changes"][0]
    assert first.id == "store-rewrite"
    assert any("Bigger" in fact for fact in first.facts)
    pairs = {frozenset((p.a, p.b)): p.verdict for p in found["pairs"]}
    assert pairs[frozenset(("store-rewrite", "store-fix"))] == "clash"
    assert pairs[frozenset(("store-rewrite", "new-profile"))] == "linked"
    assert frozenset(("tidy", "new-profile")) not in pairs
