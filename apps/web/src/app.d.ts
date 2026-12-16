import type { User, Session } from "better-auth";

declare global {
  interface Body {
    json(): Promise<unknown>;
  }

  interface JSON {
    parse(text: string): unknown;
  }

  namespace App {
    interface Locals {
      user?: User;
      session?: Session;
    }
  }
}

export {};
