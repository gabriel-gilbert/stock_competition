import { cookies } from "next/headers";
import Link from "next/link";
import { getCompetitions, getUser } from "@/lib/data";
import { logout } from "@/lib/actions";
import { UpDownChoice } from "@/components/updown-choice";
import { UPDOWN_COOKIE, parseUpDown } from "@/lib/updown";
import { Card, PageHeader, btn } from "@/components/ui";

export const metadata = { title: "Settings" };

export default async function Settings() {
  const [user, comps] = await Promise.all([getUser(), getCompetitions()]);
  const current = parseUpDown((await cookies()).get(UPDOWN_COOKIE)?.value);

  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Gain and loss colours">
          <p className="-mt-1 mb-4 text-sm text-muted">Choose which colour means a price went up. A + or − sign is always shown too.</p>
          <UpDownChoice current={current} />
        </Card>

        <Card title="Account">
          <dl className="space-y-3 text-sm">
            <div><dt className="text-muted">Email</dt><dd className="font-medium text-ink">{user?.email}</dd></div>
            <div>
              <dt className="text-muted">Competitions</dt>
              <dd>
                <ul className="mt-1 space-y-1">
                  {comps.map((c) => (
                    <li key={c.id} className="text-ink">
                      {c.name}
                      <span className="text-muted">
                        {" · "}{c.participant ? (c.participant.status === "APPROVED" ? `playing as ${c.participant.display_name}` : "waiting for approval") : ""}
                        {c.isAdmin ? `${c.participant ? ", " : ""}organizer` : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              </dd>
            </div>
          </dl>
          <div className="mt-5 flex flex-wrap gap-2">
            <Link href="/join" className={btn.secondary}>Join another competition</Link>
            <form action={logout}><button type="submit" className={btn.ghost}>Log out</button></form>
          </div>
        </Card>
      </div>
    </>
  );
}
