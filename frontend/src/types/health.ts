export type ComponentStatus = "ok" | "unavailable" | "not_configured";

export interface ComponentHealth {
  status: ComponentStatus;
  detail: string | null;
}

export interface ServicesHealth {
  configuration: ComponentHealth;
  database: ComponentHealth;
  database_backend: "postgresql" | "sqlite" | "other";
  storage: ComponentHealth;
  google_oauth: ComponentHealth;
  nvidia_ai: ComponentHealth;
  email: ComponentHealth;
  geocoding: ComponentHealth;
  routing: ComponentHealth;
}

export interface Liveness {
  status: "ok";
  service: string;
  version: string;
  environment: string;
}
