---
title: Authentication and roles
description: Verify JWTs from your identity provider and map their roles to datasets.
---

Amatl does not issue tokens or store users. It verifies RS256 JWTs from an external issuer, such as Keycloak, Auth0, Entra ID or your own service, and reads a list of roles from them.

```toml
[auth]
jwks_url = "https://identity.example.com/realms/geo/protocol/openid-connect/certs"
issuer = "https://identity.example.com/realms/geo"
audience = "amatl"
roles_claim = "realm_access.roles"
```

- Use either `jwks_url` (HTTPS, OIDC key set) or `public_key_file` (a local PEM public key).
- Tokens must carry `sub`, `iss`, `aud` and `exp`. With JWKS they also need a `kid`.
- `roles_claim` is a dotted path to an array of strings. Role names are compared exactly, case included.
- With JWKS, keys are refreshed when an unknown `kid` arrives (at most once a minute) and every hour. If the provider is down, known keys stay valid for up to 24 hours.

Send the token in the `Authorization: Bearer` header, never in the query string. A request without a token is anonymous and sees only public datasets. A request with an invalid token gets `401`, even for public data.

## Roles

| Role | Grants |
|---|---|
| `amatl-admin` | the admin API, not data |
| anything in `view_roles` | seeing the dataset in the catalog |
| anything in `query_roles` | items, query, tiles and TileJSON |
| anything in `download_roles` | the export |

A role is just a string in the token. You decide the names in your identity provider and list them in each publication.
