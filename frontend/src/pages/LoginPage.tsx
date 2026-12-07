import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { session } from "../api/client";
import { auth } from "../api/endpoints";
import { Button } from "../components/ui/Button";
import { ErrorText, Field, formValues } from "../components/ui/Field";

export function LoginPage() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState<string>();
  const nav = useNavigate();
  const submit = async (e: React.FormEvent<HTMLFormElement>) => {
    const { username, password } = formValues(e) as Record<string, string>;
    try {
      session.set((await auth[mode](username, password)).token);
      nav("/");
    } catch (x) { setError((x as Error).message); }
  };
  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-br from-emerald-900 to-stone-900 p-4">
      <div className="w-full max-w-sm rounded-2xl bg-white p-8 shadow-xl dark:bg-stone-900">
        <h1 className="text-2xl font-bold text-emerald-800 dark:text-emerald-400">Counts_for_me</h1>
        <p className="mb-6 text-sm text-stone-500">Audit du cheptel par drone et intelligence artificielle</p>
        <form onSubmit={submit} className="space-y-3">
          <Field label="Identifiant" name="username" autoComplete="username" required />
          <Field label="Mot de passe" name="password" type="password" autoComplete="current-password" required />
          <ErrorText>{error}</ErrorText>
          <Button className="w-full">{mode === "login" ? "Se connecter" : "Créer mon compte"}</Button>
        </form>
        <button className="mt-4 text-sm text-emerald-700 hover:underline dark:text-emerald-400" onClick={() => setMode(mode === "login" ? "register" : "login")}>
          {mode === "login" ? "Pas encore de compte ? Créer un compte" : "J'ai déjà un compte"}
        </button>
        <p className="mt-6 rounded-lg bg-stone-100 p-3 text-xs text-stone-600 dark:bg-stone-800 dark:text-stone-400">
          Démonstration : identifiant <b>demo</b>, mot de passe <b>demo1234</b> (après <code>manage.py seed_demo</code>).
        </p>
      </div>
    </div>
  );
}
