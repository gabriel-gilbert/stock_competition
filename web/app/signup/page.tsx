import { signup } from "@/lib/actions";
import { AuthShell } from "@/components/auth-shell";
import { ActionForm, Submit } from "@/components/form";
import { Field, TextLink, field } from "@/components/ui";

export const metadata = { title: "Create account" };

export default function Signup() {
  return (
    <AuthShell title="Create your account"
      sub="Then join your competition with the invite code from the organizers."
      footer={<>Already have an account? <TextLink href="/login">Log in</TextLink></>}>
      <ActionForm action={signup} className="space-y-4">
        <Field label="Email" htmlFor="email">
          <input id="email" name="email" type="email" autoComplete="email" required className={field.input} />
        </Field>
        <Field label="Password" htmlFor="password" hint="At least 8 characters.">
          <input id="password" name="password" type="password" autoComplete="new-password" minLength={8} required className={field.input} />
        </Field>
        <Submit className="w-full" pendingText="Creating account…">Create account</Submit>
      </ActionForm>
    </AuthShell>
  );
}
