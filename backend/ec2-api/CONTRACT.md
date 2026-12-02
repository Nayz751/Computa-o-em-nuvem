# Contrato da API — backend ↔ frontend

A fonte da verdade é o [`openapi.json`](openapi.json), gerado a partir do código. Este documento explica as
convenções e os fluxos que o OpenAPI não mostra bem (upload em duas etapas e WebSocket).

Com a API rodando, a documentação interativa fica em `http://HOST:8000/docs`.

## Convenções

| Tema | Regra |
| --- | --- |
| Formato | JSON, campos em **camelCase** (`createdAt`, `imageUrl`) |
| Enums | Mesmos valores do banco e do enunciado: perfil `FOTOGRAFO` \| `USUARIO`; status `PENDENTE` \| `PUBLICAVEL` \| `ERRO` |
| Datas | Data-hora em ISO 8601 com fuso (`2026-11-29T16:52:50Z`); data do evento em `yyyy-mm-dd` |
| IDs | UUID em texto |
| Preço | número em reais (`19.9`) |
| Autenticação | `Authorization: Bearer <token>` (JWT de 24 h, devolvido no cadastro e no login) |
| Erros | Sempre `{"code": "...", "message": "..."}`; `message` já vem em português para exibir |
| Edição (`PATCH`) | Parcial: só os campos enviados mudam. Corpo vazio → `422`. Campos obrigatórios (nome, título, preço) não aceitam `null` |

**Códigos de erro**

| HTTP | `code` | Quando |
| --- | --- | --- |
| 401 | `UNAUTHENTICATED` | sem token, token inválido/expirado, login errado |
| 403 | `FORBIDDEN` | perfil sem permissão (ex.: corredor publicando foto, apagar foto de outro) |
| 404 | `NOT_FOUND` | recurso inexistente **ou** que você não pode ver (foto pendente de outro fotógrafo) |
| 409 | `DUPLICATE` | e-mail já cadastrado |
| 422 | `VALIDATION` | campo inválido, extensão não aceita ou arquivo acima de 10 MB |
| 502 | `UNKNOWN` | o S3 não confirmou a exclusão dos arquivos; nada foi apagado, pode tentar de novo |

## Rotas

| Método e rota | Acesso | Resposta |
| --- | --- | --- |
| `POST /auth/register` | público | `201 AuthResponse` |
| `POST /auth/login` | público | `AuthResponse` |
| `GET /auth/me` | logado | `UserOut` |
| `PATCH /users/me` | logado | `UserOut` — edita `name` e/ou `bio` |
| `POST /photos` | fotógrafo | `201 CreatePhotosResponse` |
| `GET /photos?q=&eventId=&mine=&limit=&offset=` | público | `PhotoOut[]` |
| `GET /photos/{id}` | público | `PhotoOut` |
| `PATCH /photos/{id}` | dono da foto | `PhotoOut` — edita `title` e/ou `price` |
| `DELETE /photos/{id}` | dono da foto | `204` sem corpo |
| `GET /photos/{id}/comments` | público | `CommentOut[]` |
| `POST /photos/{id}/comments` | logado | `201 CommentOut` |
| `GET /events/mine` | fotógrafo | `EventSummary[]` |
| `GET /health` | público | `{"status": "ok"}` |
| `WS /ws?token=` | público (token opcional) | mensagens abaixo |

## Quem vê o quê

| Quem pede | Fotos listadas | `imageUrl` |
| --- | --- | --- |
| Visitante ou outro usuário | só `PUBLICAVEL` | versão com marca d'água (`watermarked/`) |
| Dono da foto | as suas em qualquer status + `PUBLICAVEL` dos outros | **original** (`originals/`) nas suas |

`imageUrl` é uma URL pré-assinada do S3 válida por **15 min**: busque o mural de novo para renovar.
`errorMessage` só vem preenchido para o dono. `isOwner` indica se quem pede é o dono.

## Fluxo de publicação (duas etapas)

```text
1. POST /photos  {eventName, city, date, price, files: [{filename, contentType, size}]}
   ← 201 {event, uploads: [{photo (PENDENTE), uploadUrl, contentType}]}

2. Para cada upload:  PUT <uploadUrl>   header Content-Type: <contentType>   corpo: o arquivo
   ← 200 do S3   (a URL vale 5 min)

3. Pipeline assíncrono: S3 → Lambda → SQS → worker ECS → status PUBLICAVEL ou ERRO no RDS
   ← o WebSocket avisa (photo.published / photo.error)
```

- Arquivos aceitos: `.jpg`, `.jpeg`, `.png` (`contentType` `image/jpeg` ou `image/png`), até 30 por envio e
  10 MB cada. `size` é o tamanho em bytes (`File.size` no navegador). A API recusa antes de gerar a URL, e a
  Lambda confere de novo o tamanho real: se passar de 10 MB, a foto vira `ERRO` com o motivo em `errorMessage`.
- O `Content-Type` do PUT tem que ser **idêntico** ao `contentType` devolvido; senão o S3 responde 403.
- Se o PUT falhar, a foto fica `PENDENTE`. O fotógrafo a vê em `GET /photos?mine=true`.
- Eventos são reaproveitados: mesmo fotógrafo, mesmo nome (sem diferenciar maiúsculas) e mesma data → mesmo `event.id`.

## WebSocket `/ws`

Conectar em `ws://HOST:8000/ws?token=<JWT>` (ou sem `token`, como visitante). Token inválido → conexão
fechada com código `1008`. O cliente não precisa enviar nada; pode mandar `"ping"` para manter a conexão viva.

| `type` | Quem recebe | Quando |
| --- | --- | --- |
| `photo.published` | todos | o worker publicou a foto: atualize o mural; para o dono, é a notificação de publicação |
| `photo.error` | só o dono | o processamento falhou |
| `photo.deleted` | todos | o fotógrafo apagou a foto: remova do mural (e saia da página da foto, se estiver nela) |

```json
{ "type": "photo.published", "data": { "photoId": "…", "ownerId": "…", "status": "PUBLICAVEL" } }
{ "type": "photo.deleted",   "data": { "photoId": "…", "ownerId": "…" } }
```

A mensagem traz só os ids: em `photo.published`/`photo.error`, o front busca `GET /photos/{photoId}` para obter a
foto com a URL certa para quem está vendo.

## Editar

- `PATCH /users/me {name?, bio?}`: nome com 2 a 100 caracteres; `bio` até 240, e `""` ou `null` apagam a bio.
  E-mail e perfil não mudam por esta rota (campos extras são ignorados).
- `PATCH /photos/{id} {title?, price?}`: só o dono, em qualquer status. Editar não reprocessa a foto nem muda o
  status. Outro usuário recebe `403` (ou `404`, se a foto não está publicada).
- Edições não geram evento no WebSocket: quem já está com a foto aberta vê o valor novo ao recarregar.

## Apagar foto

`DELETE /photos/{id}` apaga o registro, os comentários e os dois arquivos no S3 (original e marca d'água).
Primeiro o registro é removido sem commit; o commit só acontece depois de o S3 confirmar. Se o S3 falhar, a resposta
é `502` e nada é apagado.

## Mudando o contrato

1. Altere a rota ou o schema em `app/`.
2. `python -m app.export_openapi` (regera o `openapi.json`).
3. Faça commit dos dois juntos. O teste `tests/test_contract.py` falha se o `openapi.json` estiver desatualizado.
4. No front, regenere os tipos: `npx openapi-typescript ../backend/ec2-api/openapi.json -o src/api/schema.d.ts`.
