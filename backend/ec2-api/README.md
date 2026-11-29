# Amazon EC2 — API principal (FastAPI)

> Em construção. Próximo passo do projeto.

Rotas previstas:

| Módulo | Rotas |
| --- | --- |
| auth | `POST /auth/register`, `POST /auth/login` (JWT) |
| photos | `POST /photos` (cria PENDENTE + URL de upload), `GET /photos` (mural), `GET /photos/{id}` |
| comments | `GET` e `POST /photos/{id}/comments` |
| realtime | WebSocket `/ws` — eventos `photo.published` e `photo.error` |
