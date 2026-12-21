from canopy import contracts, python_routes


def python(**files: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    served, called = python_routes.scan({f"{name}.py": text for name, text in files.items()})
    return sorted((m, contracts.clean(p)) for m, p, *_ in served), sorted((m, contracts.clean(p)) for m, p, *_ in called)


def test_fastapi_routes_keep_the_prefixes_of_every_file() -> None:
    routes, _ = python(
        app="from fastapi import FastAPI\nfrom users import router\napp = FastAPI()\napp.include_router(router, prefix='/api')\n",
        users="from fastapi import APIRouter\nPRE = '/users'\nrouter = APIRouter(prefix=PRE)\n"
        "@router.get('/{user_id}')\ndef one(user_id): ...\n",
    )
    assert routes == [("GET", "/api/users/{}")]


def test_flask_routes_with_methods() -> None:
    routes, _ = python(
        app="from flask import Flask\napp = Flask(__name__)\n@app.route('/a/<int:x>', methods=['POST'])\ndef a(x): ...\n"
    )
    assert routes == [("POST", "/a/{}")]


def test_python_calls_through_a_client() -> None:
    _, calls = python(use="import httpx\ndef load(i):\n    return httpx.get(f'https://shop.example.com/api/users/{i}')\n")
    assert calls == [("GET", "/api/users/{}")]


def test_spring_routes() -> None:
    text = """
@RestController
@RequestMapping("/api/users")
class Users {
  @GetMapping("/{id}")
  User one(@PathVariable String id) { return null; }
  @DeleteMapping("/{id}")
  void drop(@PathVariable String id) {}
}
"""
    served, _ = contracts.java(text, "Users.java")
    assert sorted((s.method, contracts.clean(s.path)) for s in served) == [("DELETE", "/api/users/{}"), ("GET", "/api/users/{}")]


def test_calls_in_a_page() -> None:
    text = (
        "export const load = (id) => fetch(`/api/users/${id}?full=1`, { method: 'PUT' })\n"
        "export const all = () => axios.get('/api/users')\n"
    )
    _, called = contracts.javascript(text, "api.ts")
    assert sorted((c.method, contracts.clean(c.path)) for c in called) == [("GET", "/api/users"), ("PUT", "/api/users/{}")]


def test_broken_code_is_skipped() -> None:
    assert python(bad="def (:") == ([], [])
