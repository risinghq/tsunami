/** A form's problems by field name, in the order the fields appear. An empty object means valid. */
export type Problems = Record<string, string>;

export const PASSWORD_MIN = 8;
export const PASSWORD_MAX = 128;

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/u;

function emailProblem(email: string): string | undefined {
  if (email === "") return "Escriba su correo";
  if (!EMAIL.test(email)) return "Escriba el correo completo, como nombre@ejemplo.com";
  return undefined;
}

function newPasswordProblem(password: string): string | undefined {
  if (password === "") return "Escriba una contraseña";
  if (password.length < PASSWORD_MIN) {
    return `La contraseña necesita al menos ${PASSWORD_MIN} caracteres`;
  }
  if (password.length > PASSWORD_MAX) {
    return `La contraseña puede tener hasta ${PASSWORD_MAX} caracteres`;
  }
  return undefined;
}

/** Keeps the fields that have a problem. */
function present(checks: Record<string, string | undefined>): Problems {
  const problems: Problems = {};
  for (const [field, text] of Object.entries(checks)) {
    if (text !== undefined) problems[field] = text;
  }
  return problems;
}

export function signInProblems(email: string, password: string): Problems {
  return present({
    email: emailProblem(email),
    password: password === "" ? "Escriba su contraseña" : undefined,
  });
}

export function signUpProblems(name: string, email: string, password: string): Problems {
  return present({
    name: name === "" ? "Escriba su nombre" : undefined,
    email: emailProblem(email),
    password: newPasswordProblem(password),
  });
}

export function emailProblems(email: string): Problems {
  return present({ email: emailProblem(email) });
}

export function newPasswordProblems(password: string): Problems {
  return present({ password: newPasswordProblem(password) });
}

/** The error summary's list: one link per problem, in field order. */
export function problemList(problems: Problems | undefined): { id: string; text: string }[] {
  return Object.entries(problems ?? {}).map(([id, text]) => ({ id, text }));
}
