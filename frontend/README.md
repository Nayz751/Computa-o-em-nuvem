# TraceMark — Frontend

React + TypeScript + Vite. Consome a API principal (EC2) seguindo o contrato em
[`backend/ec2-api/CONTRACT.md`](../backend/ec2-api/CONTRACT.md).

## Rodar

Requer Node.js 18+ (o npm já vem junto). A API precisa estar no ar (local: `docker compose --profile local up`
em `backend/ec2-api`).

```bash
cd frontend
cp .env.example .env.local   # VITE_API_URL=http://localhost:8000 (ou o endereço da EC2)
npm install
npm run dev                  # http://localhost:5173
npm run build                # typecheck + build de produção em dist/
```

## Organização

```text
src/
  api/
    schema.d.ts     tipos GERADOS do openapi.json da API (não editar: `npm run api:types`)
    types.ts        nomes curtos para os tipos do contrato + mensagens do WebSocket
    client.ts       fetch com token JWT e erros {code, message}
    index.ts        uma função por rota + upload direto para o S3
    realtime.ts     conexão WebSocket com reconexão automática
  context/
    AuthContext     sessão: token no localStorage, usuário restaurado por GET /auth/me
    RealtimeContext WebSocket do mural + notificações do fotógrafo (sino)
    ToastContext    avisos na tela
  hooks/useApi.ts   busca dados da API com loading/erro/recarregar
  pages/            uma página por rota
  components/       componentes visuais reutilizáveis
  utils/            formatação, regras de upload (mesmos limites da API)
  styles/           tokens e CSS
```

## Fluxos principais

| Tela | O que acontece |
| --- | --- |
| Mural (`/`) | `GET /photos?q=`; o WebSocket insere fotos publicadas e remove as apagadas, sem recarregar |
| Foto (`/foto/:id`) | `GET /photos/{id}` + comentários; dono vê o original, status, editar e excluir |
| Enviar (`/admin/enviar`) | `POST /photos` → `PUT` de cada arquivo direto no S3 → pipeline assíncrono avisa pelo WebSocket |
| Pastas (`/admin/fotos`) | `GET /events/mine` com contagem por status; detalhe com `GET /photos?mine=true&eventId=` |
| Perfil (`/perfil`) | `PATCH /users/me` (nome e bio) |

Quando a API mudar: `npm run api:types` regenera `src/api/schema.d.ts` e o `npm run build` aponta o que quebrou.
