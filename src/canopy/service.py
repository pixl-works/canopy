"""The one place that answers. The page, the command and agents all come through here."""

from __future__ import annotations

import hashlib
import threading
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

from canopy import ask, decide, git, review
from canopy.graph import Graph
from canopy.reader import read

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from canopy.rows import Suggestion
    from canopy.shapes import Answer, ChangeList, FileInfo, MapData, MapFile, MapRepo, Parallel
    from canopy.store import Source, Store

CHANGES = 60  # more open changes than this are cut, newest first


class Canopy:
    def __init__(self, store: Store) -> None:
        self.store = store
        self._graphs: dict[str, tuple[str, Graph]] = {}
        self._lock = threading.Lock()

    # ---- reading repos ----

    def add(self, project: str, address: str) -> list[Source]:
        """Add a git address, a repo folder, or every repo below a folder."""
        clean = git.check_address(address)
        folder = Path(clean)
        if not folder.is_dir() or (folder / ".git").exists():
            return [self.store.add_source(project, git.name_of(clean), clean)]
        found = git.find_repos(folder)
        if not found:
            raise ValueError(f"No git repo found in {clean} or up to three folders below it.")
        return [self.store.add_source(project, path.name, str(path)) for path in found]

    def read(self, project: str, key: str) -> Source:
        """Read one repo. Never raises: the state and the raw error end up in the source."""
        source = self.store.source(project, key)

        def say(step: str) -> None:
            source.state, source.note = "reading", step
            self.store.save_source(project, source)

        try:
            say("Starting")
            bundle = read(source.name, source.address, self.store.folder, say)
            self.store.save_bundle(project, key, bundle)
            source.state, source.note, source.read_at = "ready", " ".join(bundle.notes), bundle.read_at
        except Exception as err:  # noqa: BLE001 - runs in the background, so nothing else would show it
            source.state, source.note = "failed", str(err) or type(err).__name__
        try:
            self.store.source(project, key)
            self.store.save_source(project, source)
        except KeyError:
            pass  # removed while it was being read
        return source

    # ---- answers ----

    def version(self, project: str) -> str:
        return hashlib.sha256(repr(self.store.stamp(project)).encode()).hexdigest()[:12]

    def graph(self, project: str) -> Graph:
        version = self.version(project)
        with self._lock:
            known = self._graphs.get(project)
            if known and known[0] == version:
                return known[1]
            graph = Graph(self.store.bundles(project))
            self._graphs[project] = (version, graph)
            return graph

    def map(self, project: str) -> MapData:
        graph = self.graph(project)
        repos: list[MapRepo] = []
        for i, b in enumerate(graph.bundles):
            languages = Counter(f.language for f in b.files if not f.test)
            repos.append(
                {
                    "name": b.repo,
                    "branch": b.branch,
                    "commit": b.commit[:10],
                    "read_at": b.read_at,
                    "files": len(b.files),
                    "symbols": sum(s.kind != "file" for s in b.symbols),
                    "routes": sum(r.repo == i for r in graph.routes),
                    "languages": [name for name, _ in languages.most_common(4)],
                    "notes": b.notes,
                }
            )
        files: list[MapFile] = [
            {"repo": graph.repo_of[i], "path": f.path, "height": graph.height[i], "test": f.test}
            for i, f in enumerate(graph.files)
        ]
        return {"version": self.version(project), "repos": repos, "files": files, "between": graph.between()}

    def ask(self, project: str, question: str) -> Answer:
        return {**ask.answer(self.graph(project), question), "version": self.version(project)}

    def file(self, project: str, number: int) -> FileInfo:
        graph = self.graph(project)
        if not 0 <= number < len(graph.files):
            raise KeyError("That file is not in the map any more.")
        own = [s for s in graph.inside[number] if graph.symbols[s].kind not in ("file", "parameter", "variable")]
        repo = graph.bundles[graph.repo_of[number]]
        changes, fixes = repo.history.get(graph.files[number].path, (0, 0))
        return {
            "repo": repo.repo,
            "path": graph.files[number].path,
            "test": graph.files[number].test,
            "height": graph.height[number],
            "changes": changes,
            "fixes": fixes,
            "symbols": [{**graph.about(s), "users": len(graph.users[s])} for s in own[:200]],
        }

    def search(self, project: str, text: str) -> list[Suggestion]:
        return self.graph(project).search(text)

    def hotspots(self, project: str) -> list[str]:
        kept = self.store.options(project).get("hotspots")
        return [str(x) for x in kept] if isinstance(kept, list) else decide.HOTSPOTS

    def _open(self, project: str) -> list[tuple[decide.Work, review.Look]]:
        graph, hotspots = self.graph(project), self.hotspots(project)
        listed = [(repo, change) for repo, bundle in enumerate(graph.bundles) for change in bundle.changes]
        listed = sorted(listed, key=lambda x: -x[1].updated)[:CHANGES]
        names = Counter(change.id for _, change in listed)
        out = []
        for repo, change in listed:
            work = decide.from_change(graph, repo, change)
            look = review.look_at(graph, repo, change, work, hotspots)
            if names[change.id] > 1:
                work.id = look.id = f"{graph.bundles[repo].repo}: {change.id}"
            out.append((work, look))
        return out

    def changes(self, project: str) -> ChangeList:
        """Open changes with the reasons to look at them, and the pairs that affect each other."""
        found = self._open(project)
        verdicts = decide.compare_all(self.graph(project), [w for w, _ in found], self.hotspots(project))
        looks = [look for _, look in sorted(found, key=lambda x: -x[1].lines)]
        return {
            "version": self.version(project),
            "changes": looks,
            "pairs": [v for v in verdicts if v.verdict in ("clash", "linked")],
            "cut": max(0, sum(len(b.changes) for b in self.graph(project).bundles) - CHANGES),
        }

    def parallel(self, project: str, plans: Mapping[str, Sequence[str]], changes: Sequence[str] = ()) -> Parallel:
        """Compare planned work, open changes, or both."""
        graph = self.graph(project)
        works = [decide.from_targets(graph, name, targets) for name, targets in plans.items() if targets]
        if changes:
            wanted = set(changes)
            works += [work for work, _ in self._open(project) if work.id in wanted]
        if len(works) < 2:
            raise ValueError("Name at least two pieces of work to compare.")
        if len(works) > CHANGES:
            raise ValueError(f"That is too much at once. Compare up to {CHANGES}.")
        verdicts = decide.compare_all(graph, works, self.hotspots(project))
        return {
            "version": self.version(project),
            "works": [
                {
                    "id": w.id,
                    "title": w.title,
                    "kind": w.kind,
                    "unknown": w.unknown,
                    "files": sorted(
                        {graph.symbols[s].file for s in w.roots} | {graph.file_at.get(p, -1) for p in w.paths} - {-1}
                    ),
                    "places": len(w.roots),
                }
                for w in works
            ],
            "verdicts": verdicts,
            "waves": decide.waves(works, verdicts),
            "by_hand": [w.id for w in works if w.blind],
            "commits": {b.repo: b.commit[:10] for b in graph.bundles},
        }
