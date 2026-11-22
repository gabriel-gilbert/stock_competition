import { redirect } from "next/navigation";
import { getUser } from "@/lib/data";
import { login } from "@/lib/actions";
import { AuthShell } from "@/components/auth-shell";
import { ActionForm, Submit } from "@/components/form";
import { Field, TextLink, field } from "@/components/ui";

export const metadata = { title: "Log in" };

export default async function Login({ searchParams }: { searchParams: Promise<{ next?: string }> }) {
  const { next } = await searchParams;
  if (await getUser()) redirect(next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard");
  return (
    <AuthShell title="Log in" sub="Use the email and password you signed up with."
      footer={<>New here? <TextLink href="/signup">Create an account</TextLink></>}>
      <ActionForm action={login} className="space-y-4">
        <input type="hidden" name="next" value={next ?? ""} />
        <Field label="Email" htmlFor="email">
          <input id="email" name="email" type="email" autoComplete="email" required className={field.input} />
        </Field>
        <Field label="Password" htmlFor="password">
          <input id="password" name="password" type="password" autoComplete="current-password" required className={field.input} />
        </Field>
        <Submit className="w-full" pendingText="Logging in…">Log in</Submit>
      </ActionForm>
    </AuthShell>
  );
}
