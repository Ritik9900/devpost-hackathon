/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_APP_NAME?: string;
  readonly VITE_WAKE_PHRASE?: string;
  readonly VITE_FROM_NUMBER?: string;
  readonly VITE_TO_NUMBER?: string;
  readonly VITE_WITNESS_NUMBER?: string;
  readonly VITE_CALLBACKS_ENABLED?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
