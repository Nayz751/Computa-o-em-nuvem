/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Endereço da API (EC2). Ex.: http://localhost:8000 ou http://IP_DA_EC2:8000 */
  readonly VITE_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
