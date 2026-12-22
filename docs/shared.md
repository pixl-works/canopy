# One Canopy for a team

On your own machine Canopy needs no login. `canopy serve --shared` is for a server: people sign in with the login provider of your company, and every project has its own roles.

It was tested with a stand-in login provider, a stand-in Bitbucket and a container with a random user and a read-only file system. It has not run against a real Entra tenant or on a real OpenShift cluster yet. If something is off, please open an [issue](https://github.com/pixl-works/canopy/issues).

## 1. Build the image

```sh
podman build -t registry.example.com/team/canopy:0.3.0 .
podman push registry.example.com/team/canopy:0.3.0
```

Behind a company mirror, name your own base images: `--build-arg NODE_IMAGE=... --build-arg PYTHON_IMAGE=...`. The build also fetches packages from PyPI, npm and Debian. The code parser is part of the image, so the running container fetches nothing.

## 2. Register Canopy with your login provider

Any provider that speaks OpenID Connect should work. In Microsoft Entra:

1. App registrations, New registration. Accounts in this directory only.
2. Redirect URI: type Web, `https://canopy.apps.example.com/login/back`.
3. Certificates & secrets: create a client secret.
4. Copy the directory (tenant) id and the application (client) id.

The issuer is `https://login.microsoftonline.com/TENANT-ID/v2.0`. Canopy refuses the shared addresses `common`, `organizations` and `consumers`, because people of any company could sign in there. It asks for name and mail only, and does not read groups.

## 3. Start it

[deploy/openshift.yaml](../deploy/openshift.yaml) has everything for OpenShift. Change the marked lines and run `oc apply -f deploy/openshift.yaml`.

| Variable | Meaning |
|---|---|
| `CANOPY_URL` | The address people type, with https and without a path |
| `CANOPY_LOGIN_ISSUER` | Address of the login provider |
| `CANOPY_LOGIN_CLIENT_ID`, `CANOPY_LOGIN_CLIENT_SECRET` | From the registration |
| `CANOPY_SECRET` | At least 32 characters, from `openssl rand -hex 32`. It encrypts the saved git tokens. If it changes, save the tokens again |
| `CANOPY_ADMINS` | Ids of the first admins, separated by commas |
| `CANOPY_GIT_HOSTS` | The only git hosts this Canopy may talk to, separated by commas |
| `CANOPY_SESSION_HOURS` | How long a sign-in lasts. Default: 10 |
| `CANOPY_MODEL_URL`, `CANOPY_MODEL_NAME`, `CANOPY_MODEL_KEY` | Optional, see [Connect a model](guide.md#connect-a-model) |
| `SSL_CERT_FILE`, `GIT_SSL_CAINFO` | A file with the public certificates and those of your company, if you need the latter |

If a setting is missing or wrong, Canopy does not start and names all of them at once.

**The first admin.** Sign in once. The page shows your id. Put it into `CANOPY_ADMINS` and restart. After that you can make other people admins on the page.

## Roles

People appear in the list after their first sign-in. Until somebody gives them a role, they see no project at all. Every admin of a project sees the names and mail addresses of all people in that list.

| Role in a project | May |
|---|---|
| Look and ask | See the map, ask, compare work, make a key for a coding agent |
| Manage repos | Also add, read and remove repos |
| Admin | Also save git tokens, give roles, allow the model, delete the project |

Admins of the whole Canopy may do everything everywhere and create projects.

## Git tokens

A token belongs to one project. It is saved encrypted, and nobody can read it back, admins included. Use a token of the Bitbucket project that may only read, not one of a person: everybody with a role sees what the token can see.

Addresses that start with `ssh://` or `git@` need a key inside the container, so https is the easier way here.

## Coding agents

Under Settings, everybody can make a personal key. It may only look and ask, only in the projects of that person, and it ends after 90 days.

```sh
claude mcp add --transport http canopy https://canopy.apps.example.com/mcp --header "Authorization: Bearer KEY"
```

## Good to know

- Run exactly one copy. The data is in files, and sign-ins are kept in memory.
- A restart signs everybody out. Projects, roles and keys stay.
- Somebody who leaves the company can no longer sign in, and a running sign-in ends after `CANOPY_SESSION_HOURS`. Their agent key works until it ends, so remove the person on the page as well.
- Back up the `/data` folder and keep `CANOPY_SECRET` somewhere else.
