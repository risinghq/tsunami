import { describe, expect, it } from "vitest";

import {
  emailProblems,
  newPasswordProblems,
  problemList,
  signInProblems,
  signUpProblems,
} from "./auth-form";

describe("sign-in form", () => {
  it.each([
    { name: "accepts a full email and a password", email: "ana@dhn.pe", password: "x", fields: [] },
    {
      name: "asks for both when both are empty",
      email: "",
      password: "",
      fields: ["email", "password"],
    },
    {
      name: "rejects an email without a domain",
      email: "ana@dhn",
      password: "x",
      fields: ["email"],
    },
  ])("$name", ({ email, password, fields }) => {
    expect(Object.keys(signInProblems(email, password))).toEqual(fields);
  });
});

describe("sign-up form", () => {
  it.each([
    { name: "accepts a valid sign-up", values: ["Ana", "ana@dhn.pe", "12345678"], fields: [] },
    {
      name: "lists problems in field order",
      values: ["", "", ""],
      fields: ["name", "email", "password"],
    },
    {
      name: "rejects a 7-character password",
      values: ["Ana", "ana@dhn.pe", "1234567"],
      fields: ["password"],
    },
    {
      name: "rejects a password over 128 characters",
      values: ["Ana", "ana@dhn.pe", "x".repeat(129)],
      fields: ["password"],
    },
  ])("$name", ({ values: [name, email, password], fields }) => {
    expect(Object.keys(signUpProblems(name, email, password))).toEqual(fields);
  });
});

describe("recovery forms", () => {
  it("checks the email alone", () => {
    expect(emailProblems("")).toEqual({ email: "Escriba su correo" });
    expect(emailProblems("ana@dhn.pe")).toEqual({});
  });

  it("checks the new password alone", () => {
    expect(newPasswordProblems("corta")).toEqual({
      password: "La contraseña necesita al menos 8 caracteres",
    });
  });
});

describe("error summary list", () => {
  it("links each problem to its field and treats no problems as an empty list", () => {
    expect(problemList({ email: "Escriba su correo" })).toEqual([
      { id: "email", text: "Escriba su correo" },
    ]);
    expect(problemList(undefined)).toEqual([]);
  });
});
