# Amazon S3 — bucket de fotos

Bucket privado com dois prefixos:

| Prefixo | Quem grava | Quem lê | Quem apaga |
| --- | --- | --- | --- |
| `originals/{photoId}.{ext}` | navegador do fotógrafo (URL pré-assinada gerada pela API) | worker (ECS) e API | API, quando o dono apaga a foto |
| `watermarked/{photoId}.jpg` | worker (ECS) | API | API, quando o dono apaga a foto |

O `photoId` é o id da foto no RDS: Lambda e worker encontram o registro só pela chave.

**Criar:** S3 → Create bucket → nome único (ex. `tracemark-fotos-xyz`) → *Block all public access* **ligado** →
versioning desligado → criptografia SSE-S3.

**CORS:** Permissions → CORS → colar [`cors.json`](cors.json) com a origem real do front.

**Gatilho da Lambda:** Event type *All object create events*, prefixo **`originals/`** (é o que impede loop, pois o worker grava em `watermarked/`).
