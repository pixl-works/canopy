from pathlib import Path

from canopy import contracts, js_addresses, python_routes
from canopy.bundle import Bundle, File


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


ANGULAR = """
export class OwnerService {
  entityUrl = environment.REST_API_URL + 'owners';
  all() { return this.http.get<Owner[]>(this.entityUrl).pipe(take(1)); }
  one(id: number) { return this.http.get<Owner>((this.entityUrl + '/' + id)); }
  pets(id: number) {
    const petsUrl = environment.REST_API_URL + `owners/${id}/pets`;
    return this.http.post<Pet>(petsUrl, {});
  }
  other(petsUrl: string) { return this.http.delete(petsUrl); }
}
"""


def calls(text: str, **settings: str) -> list[tuple[str, str]]:
    return [(c.method, c.path) for c in contracts.javascript(text, "a.ts", settings)[1]]


def test_addresses_built_from_fields_and_settings() -> None:
    settings = js_addresses.shared(
        {"env.ts": "export const environment = {\n  REST_API_URL: 'http://localhost:9966/clinic/api/'\n};\n"}
    )
    assert settings == {"REST_API_URL": "/clinic/api/"}
    found = calls(ANGULAR, **settings)
    assert found == [("GET", "/clinic/api/owners"), ("GET", "/clinic/api/owners/{}"), ("POST", "/clinic/api/owners/{}/pets")]


def test_an_unknown_base_leaves_the_rest_of_the_address() -> None:
    assert calls(ANGULAR) == [("GET", "/owners"), ("GET", "/owners/{}"), ("POST", "/owners/{}/pets")]


def test_a_fallback_address_and_a_plus() -> None:
    text = "const BASE = import.meta.env.API ?? '/api'\nexport const load = (id) => axios.get(BASE + '/users/' + id)\n"
    assert calls(text) == [("GET", "/api/users/{}")]


def test_addresses_from_a_small_helper_or_a_choice() -> None:
    text = """
const at = (project: string) => `/projects/${encodeURIComponent(project)}`
export function user(id: number): string {
  return '/users/' + id
}
const a = () => api(at(p), 'DELETE')
const b = (key) => api(key === null ? `${at(p)}/read` : `${at(p)}/repos/${enc(key)}/read`, 'POST')
const c = () => http.get(user(3) + '/pets')
const d = () => api(unknown(p), 'DELETE')
"""
    _, called = contracts.javascript(text, "a.ts")
    assert {(c.method, c.path) for c in called} == {
        ("DELETE", "/projects/{}"),
        ("POST", "/projects/{}/read"),
        ("POST", "/projects/{}/repos/{}/read"),
        ("GET", "/users/{}/pets"),
    }


def test_a_helper_uses_the_address_it_is_given() -> None:
    text = """
const ORDERS = '/api/orders'
function listPath(base: string, shop: string, limit: number): string {
  return `${base}?shop=${encodeURIComponent(shop)}&limit=${limit}`
}
const onePath = (base: string, id: string): string => `${base}/${encodeURIComponent(id)}`
const a = () => fetch(listPath(ORDERS, shop, 20))
const b = () => fetch(`${onePath(ORDERS, id)}/items`, { method: 'POST' })
const c = () => fetch(listPath(props.base, shop, 20))
"""
    assert sorted(calls(text)) == [("GET", "/api/orders"), ("POST", "/api/orders/{}/items")]


def test_calls_through_the_helpers_of_a_repo() -> None:
    client = """
const WRITE_METHOD = 'POST'
export function isReadPath(path: string): boolean {
  return path.startsWith('/api/')
}
export async function readJson<T>(path: string, options?: Options): Promise<T> {
  const fetchImpl = options?.fetchImpl ?? ((url, init) => globalThis.fetch(url, init))
  return fetchImpl(path, { signal: options?.signal })
}
async function send(path: string, text: string): Promise<Result> {
  const init: RequestInit = { method: WRITE_METHOD, body: text }
  return fetch(path, init)
}
export async function save(path: string, body?: unknown): Promise<Result> {
  return send(path, encode(body))
}
export const remove = async (url: string) => request(url, { method: 'DELETE' })
export function show(path: string) {
  return render(path)
}
"""
    page = """
const ORDERS = '/api/orders'
const a = await readJson<Order[]>(ORDERS, { signal })
const b = await save(`/api/orders/${encodeURIComponent(id)}/close`, body)
const c = remove('/api/orders/7')
const d = isReadPath('/api/nothing')
const e = show('/orders')
"""
    own = contracts.senders({"client.ts": client, "page.ts": page})
    assert own == {"readJson": "", "send": "POST", "save": "POST", "remove": "DELETE"}
    _, called = contracts.javascript(page, "page.ts", {}, own)
    assert sorted((c.method, contracts.clean(c.path)) for c in called) == [
        ("DELETE", "/api/orders/7"),
        ("GET", "/api/orders"),
        ("POST", "/api/orders/{}/close"),
    ]
    assert not contracts.javascript(client, "client.ts", {}, own)[1]


def test_a_helper_knows_its_own_names_only() -> None:
    def paths(text: str) -> list[str]:
        return [c.path for c in sorted(contracts.javascript(text, "a.ts")[1], key=lambda c: (c.line, c.path))]

    assert paths("const id = 'admin'\nconst at = id => `/users/${id}` // prefix\nfetch(at('guest'))") == ["/users/guest"]
    two = "function a() {\n  const at = id => `/users/${id}`\n  fetch(at(1))\n}\n"
    assert paths(two + two.replace("a()", "b()").replace("users", "teams")) == ["/users/{}", "/teams/{}"]
    assert paths("fetch(a ? b ? '/one' : '/two' : '/three')") == ["/one", "/three", "/two"]
    assert paths("fetch((live ? '/live' : '/old'))") == ["/live", "/old"]
    assert paths("fetch(a?.b ?? '/plain')") == ["/plain"]


def test_a_prefix_is_read_before_it_is_assigned_again() -> None:
    text = "prefix = '/v1'\nprefix, router = '/v2', APIRouter(prefix=prefix)\n@router.get('/users')\ndef users(): pass\n"
    assert [r[:2] for r in python_routes.scan({"a.py": text})[0]] == [("GET", "/v1/users")]


def test_a_map_or_a_form_is_not_a_route() -> None:
    assert calls("const key = 'name'\nform.get(key); cache.get('a/b'); params.delete(id); get(key)\n") == []


SPEC = """
openapi: 3.0.1
servers: [{url: "http://localhost:9966/clinic/api"}]
paths:
  /owners/{ownerId}:
    get: {operationId: getOwner, tags: [owners]}
    delete: {operationId: delete_owner, tags: [owners]}
  /v2/owners/{ownerId}:
    get: {operationId: getOwner, tags: [owner-v2]}
  /nobody:
    get: {operationId: nobody, tags: [owners]}
"""


def test_controllers_that_implement_a_generated_interface(tmp_path: Path) -> None:
    body = "@RestController\npublic class {0} implements {1} {{\n"
    body += "  @Override\n  public ResponseEntity<OwnerDto> getOwner(Integer id) {{ return null; }}\n{2}}}\n"
    extra = "  public ResponseEntity<Void> deleteOwner(Integer id) { return null; }\n"
    files = {"openapi.yml": SPEC, "A.java": body.format("A", "OwnersApi", extra), "B.java": body.format("B", "OwnerV2Api", "")}
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    bundle = Bundle("clinic", "", "", "", "", files=[File("A.java", "java", False), File("B.java", "java", False)])
    contracts.scan(tmp_path, bundle)
    assert sorted((r.method, r.path, r.file) for r in bundle.routes) == [
        ("DELETE", "/clinic/api/owners/{}", 0),
        ("GET", "/clinic/api/owners/{}", 0),
        ("GET", "/clinic/api/v2/owners/{}", 1),
    ]
