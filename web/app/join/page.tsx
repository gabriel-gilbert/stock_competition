import Link from "next/link";
import { redirect } from "next/navigation";
import { getCompetitions, getUser } from "@/lib/data";
import { joinCompetition, logout } from "@/lib/actions";
import { AuthShell } from "@/components/auth-shell";
import { ActionForm, Submit } from "@/components/form";
import { Field, btn, field } from "@/components/ui";

export const metadata = { title: "Join a competition" };

export default async function Join() {
  const user = await getUser();
  if (!user) redirect("/login?next=/join");
  const comps = await getCompetitions();
  return (
    <AuthShell title="Join a competition"
      sub="Enter the invite code from the organizers. They approve each participant before trading starts."
      footer={comps.length > 0
        ? <Link href="/dashboard" className="font-medium text-accent hover:underline">Back to the dashboard</Link>
        : <form action={logout}><button type="submit" className="font-medium text-accent hover:underline">Log out ({user.email})</button></form>}>
      <ActionForm action={joinCompetition} className="space-y-4">
        <Field label="Invite code" htmlFor="code">
          <input id="code" name="code" required autoComplete="off" autoCapitalize="off" spellCheck={false} className={field.input} />
        </Field>
        <Field label="Display name" htmlFor="name" hint="Shown to classmates on the leaderboard. 1 to 40 characters.">
          <input id="name" name="name" required maxLength={40} autoComplete="name" className={field.input} />
        </Field>
        <Submit className="w-full" pendingText="Sending…">Request to join</Submit>
      </ActionForm>
      {comps.length > 0 && <Link href="/dashboard" className={btn.secondary + " mt-3 w-full"}>Continue to dashboard</Link>}
    </AuthShell>
  );
}
