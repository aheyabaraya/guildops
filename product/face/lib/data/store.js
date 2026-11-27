import { getFixtureStore } from "./fixture.js";
import { getPostgresStore } from "./postgres.js";
import { backendName } from "./session.js";

export function getStore() {
  if (backendName() === "postgres") return getPostgresStore();
  return getFixtureStore();
}
