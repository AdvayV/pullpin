// The one piece of Node's crypto module the gateway uses. Workers provide it (nodejs_compat).
declare module "node:crypto" {
  export function createHash(algorithm: "sha256"): { update(text: string): { digest(form: "hex"): string } };
}
