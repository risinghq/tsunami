/**
 * The message for an `error` code Better Auth appends when a provider sign-in
 * fails, or null when the URL has none.
 */
export function signInErrorMessage(code: string | null): string | null {
  if (code === null || code === "") return null;
  switch (code) {
    case "account_not_linked":
      return "Ya existe una cuenta con ese correo y el proveedor no lo verificó. Verifíquelo allí o inicie sesión con su contraseña.";
    case "email_not_found":
      return "La cuenta no comparte un correo. Hágalo visible en el proveedor o use correo y contraseña.";
    case "access_denied":
      return "Se canceló el inicio de sesión.";
    default:
      return "No se pudo iniciar sesión con esa cuenta. Intente de nuevo.";
  }
}
