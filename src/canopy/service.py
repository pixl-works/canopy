"""The one place that answers. The page, the command and agents all come through here."""

from __future__ import annotations

import contextlib
import hashlib
import threading
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from canopy import ask, decide, git, hosts, review
from canopy import model as models
from canopy.access import Box
from canopy.graph import Graph
from canopy.hosts import Host, HostError, Hosts
from canopy.reader import read

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from canopy.access import Setup
    from canopy.rows import Suggestion
    from canopy.shapes import Answer, ChangeList, FileInfo, HostRow, Login, MapData, MapFile, MapRepo, ModelRow, Parallel, Told
    from canopy.store import Source, Store

CHANGES = 60  # more open changes than this are cut, newest first


def _row(host: Host) -> HostRow:
    return {"address": host.address, "kind": host.kind, "user": host.user, "ca": host.ca}


class Canopy:
    def __init__(self, store: Store, setup: Setup | None = None) -> None:
        self.store = store
        self.setup = setup  # only on a shared Canopy
        self._box = Box(setup.secret) if setup else None
        self._graphs: dict[str, tuple[str, Graph]] = {}
        self._lock = threading.Lock()

    # ---- logins for git hosts ----

    def hosts_of(self, project: str) -> Hosts:
        """On a shared Canopy a token belongs to one project. Otherwise its people could read what the token of another may."""
        return Hosts(self.store.place(project), self._box) if self.setup else Hosts(self.store.folder)

    def _known_host(self, address: str) -> None:
        """A shared Canopy only talks to the git hosts in its setup, so nobody can point it at other places on the network."""
        if self.setup is None:
            return
        if not any(address == h or address.startswith(h + ("/" if "://" in h else ":")) for h in self.setup.git_hosts):
            known = ", ".join(self.setup.git_hosts) or "none. Whoever runs this Canopy sets them with CANOPY_GIT_HOSTS"
            raise ValueError(f"This Canopy does not talk to that host. Allowed: {known}.")

    def logins(self, project: str = "") -> list[HostRow]:
        """Every saved login, without its token."""
        return [_row(h) for h in self.hosts_of(project).all()]

    def login(self, address: str, token: str, user: str = "", ca: str = "", project: str = "") -> Login:
        """Try a token and save it. A token the host refuses is not saved. A host nobody can ask right now is."""
        secret = token.strip()
        if not secret or not secret.isprintable() or " " in secret:
            raise ValueError("This does not look like a token. Paste it without spaces or line breaks.")
        self._known_host(hosts.clean_host(address))
        if ca and self.setup:
            raise ValueError("On a shared Canopy, whoever runs it sets the certificate, with SSL_CERT_FILE and GIT_SSL_CAINFO.")
        if ca and not Path(ca).expanduser().is_file():
            raise ValueError(f"There is no certificate file at {ca}.")
        file = str(Path(ca).expanduser().resolve()) if ca else ""
        host = hosts.recognise(Host(hosts.clean_host(address), secret, user=user.strip(), ca=file))
        try:
            tested, said = hosts.try_login(host)
        except HostError as err:
            if err.status in (401, 403):
                raise ValueError(f"The host refused this token, so it was not saved.\n{err}") from err
            tested, said = False, f"Saved, but not tested. {err}"
        self.hosts_of(project).save(host)
        return {"host": _row(host), "tested": tested, "said": said}

    def logout(self, address: str, project: str = "") -> None:
        self.hosts_of(project).remove(hosts.clean_host(address))

    # ---- reading repos ----

    def add(self, project: str, address: str) -> list[Source]:
        """Add a git address, a repo folder, every repo below a folder, or every repo of a Bitbucket project."""
        clean = git.check_address(address, folders=self.setup is None)
        self._known_host(clean)
        whole = hosts.project_of(clean)
        if whole:
            return self._add_whole(project, *whole)
        folder = Path(clean)
        if self.setup or not folder.is_dir() or (folder / ".git").exists():
            return [self.store.add_source(project, git.name_of(clean), clean)]
        found = git.find_repos(folder)
        if not found:
            raise ValueError(f"No git repo found in {clean} or up to three folders below it.")
        return [self.store.add_source(project, path.name, str(path)) for path in found]

    def _add_whole(self, project: str, base: str, owner: str) -> list[Source]:
        known = self.hosts_of(project).of(base)
        host = replace(known, address=base) if known else Host(base, "", "bitbucket")
        try:
            found = hosts.repos_of(host, owner)
        except HostError as err:
            hint = "" if known else f"\nIf it needs a login, add a token under Settings, or run: canopy login {base}"
            raise ValueError(f"Could not list the repos of {owner}. {err}{hint}") from err
        if not found:
            raise ValueError(f"{owner} has no repos that this login may read.")
        return [self.store.add_source(project, git.name_of(a), a) for a in found]

    def _host_for(self, project: str, address: str) -> Host | None:
        """The login for an address. A shared Canopy follows no redirects, not even without a login."""
        found = self.hosts_of(project).of(address)
        return found or (Host("/".join(address.split("/")[:3]), "") if self.setup and address.startswith("http") else None)

    def read(self, project: str, key: str, changed: bool = False) -> Source:
        """Read one repo. Never raises: the state and the raw error end up in the source.

        With `changed`, a repo whose main line has not moved keeps its map.
        """
        source = self.store.source(project, key)
        known = self.store.commit(project, key) if changed and source.state == "ready" else ""
        before = source.note

        def say(step: str) -> None:
            source.state, source.note = "reading", step
            self.store.save_source(project, source)

        try:
            say("Starting")
            bundle = read(source.name, source.address, self.store.folder, say, self._host_for(project, source.address), known)
            if bundle:
                self.store.save_bundle(project, key, bundle)
                source.note, source.read_at = " ".join(bundle.notes), bundle.read_at
            else:
                source.note = before
            source.state = "ready"
        except Exception as err:  # noqa: BLE001 - runs in the background, so nothing else would show it
            source.state, source.note = "failed", str(err) or type(err).__name__
        with contextlib.suppress(KeyError):  # removed while it was being read
            self.store.save_source(project, source)
        return source

    # ---- the model ----

    def _model(self) -> models.Model | None:
        return self.setup.model if self.setup else models.load(self.store.folder)

    def model(self) -> ModelRow:
        found = self._model()
        fixed = self.setup is not None or models.from_env() is not None
        return {"name": found.name if found else "", "address": found.address if found else "", "fixed": fixed}

    def _changeable(self) -> None:
        if self.model()["fixed"]:
            raise ValueError(
                "Whoever runs this Canopy sets the model, with CANOPY_MODEL_URL, CANOPY_MODEL_NAME and CANOPY_MODEL_KEY."
            )

    def set_model(self, address: str, name: str, key: str = "", ca: str = "") -> ModelRow:
        """Ask the model one tiny thing first. If that fails, nothing is saved."""
        self._changeable()
        if ca and not Path(ca).expanduser().is_file():
            raise ValueError(f"There is no certificate file at {ca}.")
        secret = key.strip()
        if not secret.isprintable() or " " in secret:
            raise ValueError("This does not look like a key. Paste it without spaces or line breaks.")
        file = str(Path(ca).expanduser().resolve()) if ca else ""
        new = models.Model(*models.clean(address, name), secret, file)
        models.attempt(new)
        models.save(self.store.folder, new)
        return self.model()

    def drop_model(self) -> None:
        self._changeable()
        models.save(self.store.folder, None)

    def model_for(self, project: str) -> models.Model | None:
        """On a shared Canopy an admin of the project has to allow it first, because names then leave the house."""
        allowed = self.setup is None or self.store.options(project).get("model") is True
        return self._model() if allowed else None

    def allow_model(self, project: str, on: bool) -> None:
        self.store.set_options(project, model=on)

    def explain(self, project: str, question: str) -> Told:
        found = self.model_for(project)
        if not found:
            raise ValueError("No model is connected for this project. See Settings.")
        return models.explain(self, project, found, question)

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
